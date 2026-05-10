#!/usr/bin/env python3
"""Import users, students, classes, memberships, and device enrollments from CSV."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.classmonitor.security import hash_password  # noqa: E402
from backend.classmonitor.storage import Store  # noqa: E402


def import_teachers(store: Store, path: Path, default_password: str) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            email = row["email"].strip().lower()
            existing = store.one("SELECT id FROM users WHERE lower(email) = ?", (email,))
            values = (
                row["name"].strip(),
                email,
                "teacher",
                hash_password(row.get("password") or default_password),
            )
            if existing:
                store.execute(
                    "UPDATE users SET name = ?, role = ?, password_hash = ? WHERE id = ?",
                    (values[0], values[2], values[3], existing["id"]),
                )
            else:
                store.execute(
                    "INSERT INTO users (name, email, role, password_hash) VALUES (?, ?, ?, ?)",
                    values,
                )


def import_students(store: Store, path: Path) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            school_id = row["school_id"].strip()
            name = row["name"].strip()
            existing = store.one("SELECT id FROM students WHERE school_id = ?", (school_id,))
            if existing:
                store.execute("UPDATE students SET name = ? WHERE id = ?", (name, existing["id"]))
            else:
                store.execute(
                    "INSERT INTO students (school_id, name) VALUES (?, ?)",
                    (school_id, name),
                )


def import_classes(store: Store, path: Path) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            class_id = upsert_class(
                store,
                class_name=row["class_name"],
                teacher_email=row["teacher_email"],
            )
            for school_id in row.get("student_school_ids", "").split(";"):
                school_id = school_id.strip()
                if not school_id:
                    continue
                add_membership(store, class_id, school_id)


def import_memberships(store: Store, path: Path) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            class_id = upsert_class(
                store,
                class_name=row["class_name"],
                teacher_email=row["teacher_email"],
            )
            add_membership(store, class_id, row["student_school_id"])


def upsert_class(store: Store, class_name: str, teacher_email: str) -> int:
    teacher = store.one(
        "SELECT id FROM users WHERE lower(email) = lower(?)",
        (teacher_email.strip(),),
    )
    if not teacher:
        raise SystemExit(f"unknown teacher: {teacher_email}")
    clean_class_name = class_name.strip()
    if not clean_class_name:
        raise SystemExit("class_name is required")
    existing = store.one("SELECT id FROM classes WHERE class_name = ?", (clean_class_name,))
    if existing:
        class_id = existing["id"]
        store.execute(
            "UPDATE classes SET teacher_id = ? WHERE id = ?",
            (teacher["id"], class_id),
        )
        return int(class_id)
    return store.execute(
        "INSERT INTO classes (class_name, teacher_id) VALUES (?, ?)",
        (clean_class_name, teacher["id"]),
    )


def add_membership(store: Store, class_id: int, student_school_id: str) -> None:
    school_id = student_school_id.strip()
    if not school_id:
        raise SystemExit("student_school_id is required")
    student = store.one("SELECT id FROM students WHERE school_id = ?", (school_id,))
    if not student:
        raise SystemExit(f"unknown student: {school_id}")
    store.execute(
        "INSERT OR IGNORE INTO class_memberships (class_id, student_id) VALUES (?, ?)",
        (class_id, student["id"]),
    )


def import_device_enrollments(store: Store, path: Path) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            device_uuid = row.get("device_uuid", "").strip() or None
            device_name = row.get("device_name", "").strip() or None
            school_id = row["student_school_id"].strip()
            auto_approve = parse_bool(row.get("auto_approve", "true"))
            notes = row.get("notes", "").strip() or None
            if not device_uuid and not device_name:
                raise SystemExit("device enrollment row needs device_uuid or device_name")
            student = store.one("SELECT id FROM students WHERE school_id = ?", (school_id,))
            if not student:
                raise SystemExit(f"unknown student: {school_id}")
            existing = find_device_enrollment(store, device_uuid, device_name)
            if existing:
                store.execute(
                    """
                    UPDATE device_enrollments
                    SET device_uuid = ?, device_name = ?, student_id = ?, auto_approve = ?,
                        notes = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (
                        device_uuid,
                        device_name,
                        student["id"],
                        1 if auto_approve else 0,
                        notes,
                        existing["id"],
                    ),
                )
            else:
                store.execute(
                    """
                    INSERT INTO device_enrollments (
                        device_uuid, device_name, student_id, auto_approve, notes
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        device_uuid,
                        device_name,
                        student["id"],
                        1 if auto_approve else 0,
                        notes,
                    ),
                )


def find_device_enrollment(
    store: Store, device_uuid: str | None, device_name: str | None
) -> dict | None:
    if device_uuid:
        existing = store.one(
            "SELECT id FROM device_enrollments WHERE device_uuid = ?",
            (device_uuid,),
        )
        if existing:
            return existing
    if device_name:
        return store.one(
            """
            SELECT id FROM device_enrollments
            WHERE device_name IS NOT NULL AND lower(device_name) = lower(?)
            """,
            (device_name,),
        )
    return None


def parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Import ClassMonitor roster CSV files")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "classmonitor.sqlite3")
    parser.add_argument("--teachers", type=Path)
    parser.add_argument("--students", type=Path)
    parser.add_argument("--classes", type=Path)
    parser.add_argument("--memberships", type=Path)
    parser.add_argument("--devices", type=Path)
    parser.add_argument("--default-teacher-password", default="changeme")
    args = parser.parse_args()

    store = Store(args.db)
    if args.teachers:
        import_teachers(store, args.teachers, args.default_teacher_password)
    if args.students:
        import_students(store, args.students)
    if args.classes:
        import_classes(store, args.classes)
    if args.memberships:
        import_memberships(store, args.memberships)
    if args.devices:
        import_device_enrollments(store, args.devices)
    store.log(
        "csv_roster_imported",
        None,
        None,
        {
            "teachers": str(args.teachers) if args.teachers else None,
            "students": str(args.students) if args.students else None,
            "classes": str(args.classes) if args.classes else None,
            "memberships": str(args.memberships) if args.memberships else None,
            "devices": str(args.devices) if args.devices else None,
        },
    )
    print("CSV import complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
