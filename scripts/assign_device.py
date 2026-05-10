#!/usr/bin/env python3
"""Approve a local test device and assign it to a rostered student."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.classmonitor.storage import Store  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Assign a registered device to a student")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "classmonitor.sqlite3")
    parser.add_argument("--device-uuid", required=True)
    parser.add_argument("--student-school-id", required=True)
    args = parser.parse_args()

    store = Store(args.db)
    device = store.one("SELECT id, device_name FROM devices WHERE device_uuid = ?", (args.device_uuid,))
    if not device:
        raise SystemExit(f"unknown device_uuid: {args.device_uuid}")
    student = store.one("SELECT id, name FROM students WHERE school_id = ?", (args.student_school_id,))
    if not student:
        raise SystemExit(f"unknown student school_id: {args.student_school_id}")
    store.execute(
        "UPDATE devices SET approved = 1, assigned_student_id = ? WHERE id = ?",
        (student["id"], device["id"]),
    )
    store.log(
        "device_assigned_by_script",
        None,
        device["id"],
        {"student_id": student["id"], "student_name": student["name"]},
    )
    print(f"Assigned {device['device_name']} to {student['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

