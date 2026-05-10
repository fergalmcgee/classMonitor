#!/usr/bin/env python3
"""Seed a small demo roster for local ClassMonitor development."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.classmonitor.security import hash_password  # noqa: E402
from backend.classmonitor.storage import Store  # noqa: E402


def upsert_user(store: Store, name: str, email: str, role: str, password: str) -> int:
    existing = store.one("SELECT id FROM users WHERE lower(email) = lower(?)", (email,))
    password_hash = hash_password(password)
    if existing:
        store.execute(
            "UPDATE users SET name = ?, role = ?, password_hash = ? WHERE id = ?",
            (name, role, password_hash, existing["id"]),
        )
        return int(existing["id"])
    return store.execute(
        "INSERT INTO users (name, email, role, password_hash) VALUES (?, ?, ?, ?)",
        (name, email, role, password_hash),
    )


def upsert_student(store: Store, school_id: str, name: str) -> int:
    existing = store.one("SELECT id FROM students WHERE school_id = ?", (school_id,))
    if existing:
        store.execute("UPDATE students SET name = ? WHERE id = ?", (name, existing["id"]))
        return int(existing["id"])
    return store.execute(
        "INSERT INTO students (school_id, name) VALUES (?, ?)",
        (school_id, name),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed demo users, class, and students")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "classmonitor.sqlite3")
    parser.add_argument("--admin-password", default="adminpass")
    parser.add_argument("--teacher-password", default="teacherpass")
    args = parser.parse_args()

    store = Store(args.db)
    admin_id = upsert_user(store, "Admin User", "admin@example.edu", "admin", args.admin_password)
    teacher_id = upsert_user(store, "Ms Carter", "teacher@example.edu", "teacher", args.teacher_password)

    klass = store.one("SELECT id FROM classes WHERE class_name = ?", ("Year 8 Science",))
    if klass:
        class_id = int(klass["id"])
        store.execute("UPDATE classes SET teacher_id = ? WHERE id = ?", (teacher_id, class_id))
    else:
        class_id = store.execute(
            "INSERT INTO classes (class_name, teacher_id) VALUES (?, ?)",
            ("Year 8 Science", teacher_id),
        )

    students = [
        ("S1001", "Avery Chen"),
        ("S1002", "Mia O'Neill"),
        ("S1003", "Noah Patel"),
        ("S1004", "Zoe Williams"),
        ("S1005", "Leo Martin"),
    ]
    for school_id, name in students:
        student_id = upsert_student(store, school_id, name)
        store.execute(
            "INSERT OR IGNORE INTO class_memberships (class_id, student_id) VALUES (?, ?)",
            (class_id, student_id),
        )

    store.log("demo_seeded", admin_id, class_id, {"student_count": len(students)})
    print(f"Seeded database: {args.db}")
    print("Admin login:   admin@example.edu / adminpass")
    print("Teacher login: teacher@example.edu / teacherpass")
    print(f"Demo class id: {class_id}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except sqlite3.Error as exc:
        print(f"database error: {exc}", file=sys.stderr)
        raise SystemExit(1)

