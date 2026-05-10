"""Dependency-light ClassMonitor MVP backend.

The server intentionally uses HTTP + Server-Sent Events for the first scaffold so
it can run on a fresh macOS install with Python only. The routing model is the
important part: teachers target active class sessions, and the server fans
commands out to connected devices by stable device identity.
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import mimetypes
import os
import re
import signal
import ssl
import sys
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .security import hash_password, new_token, sign_session, verify_password, verify_session
from .storage import Store


ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_ROOT = ROOT / "teacher-dashboard"
DEFAULT_DB = ROOT / "data" / "classmonitor.sqlite3"
DEFAULT_SECRET = "dev-only-change-me"
SESSION_SECONDS = 12 * 60 * 60
OFFLINE_AFTER_SECONDS = 20
MAX_JSON_BYTES = 6 * 1024 * 1024


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class ClassMonitorHandler(SimpleHTTPRequestHandler):
    store: Store
    session_secret: str
    registration_token: str | None

    server_version = "ClassMonitorMVP/0.1"

    def log_message(self, format: str, *args: Any) -> None:
        if os.getenv("CLASSMONITOR_VERBOSE_HTTP") == "1":
            super().log_message(format, *args)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        try:
            if self.path == "/" or self.path.startswith("/dashboard"):
                self._serve_dashboard()
                return
            route = urlparse(self.path).path
            if route == "/health":
                self._json({"ok": True, "service": "classmonitor"})
            elif route == "/api/me":
                self._json({"user": self._require_user()})
            elif route == "/api/classes":
                self._json({"classes": self._classes_for_user(self._require_user())})
            elif route == "/api/students":
                self._require_role({"admin"})
                self._json(
                    {
                        "students": self.store.all(
                            "SELECT * FROM students ORDER BY name, school_id"
                        )
                    }
                )
            elif route == "/api/device-enrollments":
                self._require_role({"admin"})
                self._json(
                    {
                        "enrollments": self.store.all(
                            """
                            SELECT device_enrollments.*,
                                   students.name AS student_name,
                                   students.school_id AS student_school_id
                            FROM device_enrollments
                            JOIN students ON students.id = device_enrollments.student_id
                            ORDER BY device_enrollments.device_name, device_enrollments.device_uuid
                            """
                        )
                    }
                )
            elif route == "/api/class-memberships":
                self._require_role({"admin"})
                self._json(
                    {
                        "memberships": self.store.all(
                            """
                            SELECT class_memberships.class_id,
                                   class_memberships.student_id,
                                   classes.class_name,
                                   users.name AS teacher_name,
                                   users.email AS teacher_email,
                                   students.name AS student_name,
                                   students.school_id AS student_school_id
                            FROM class_memberships
                            JOIN classes ON classes.id = class_memberships.class_id
                            LEFT JOIN users ON users.id = classes.teacher_id
                            JOIN students ON students.id = class_memberships.student_id
                            ORDER BY classes.class_name, students.name
                            """
                        )
                    }
                )
            elif route == "/api/devices":
                self._require_role({"admin"})
                self._expire_offline_devices()
                self._json(
                    {
                        "devices": self.store.all(
                            """
                            SELECT devices.*,
                                   students.name AS assigned_student_name,
                                   students.school_id AS assigned_student_school_id
                            FROM devices
                            LEFT JOIN students ON students.id = devices.assigned_student_id
                            ORDER BY devices.approved, devices.last_seen DESC, devices.device_name
                            """
                        )
                    }
                )
            elif route == "/api/audit-logs":
                self._require_role({"admin"})
                self._json(
                    {
                        "logs": self.store.all(
                            """
                            SELECT audit_logs.*, users.email AS actor_email
                            FROM audit_logs
                            LEFT JOIN users ON users.id = audit_logs.actor_user_id
                            ORDER BY audit_logs.id DESC
                            LIMIT 200
                            """
                        )
                    }
                )
            elif match := re.fullmatch(r"/api/sessions/(\d+)/devices", route):
                user = self._require_user()
                session = self._require_session_access(int(match.group(1)), user)
                self._expire_offline_devices()
                self._json({"session": session, "devices": self._session_devices(session["id"])})
            elif match := re.fullmatch(r"/api/devices/sessions/(\d+)/broadcast-frame", route):
                self._device_broadcast_frame(int(match.group(1)))
            elif match := re.fullmatch(r"/api/sessions/(\d+)/events", route):
                user = self._require_user()
                session = self._require_session_access(int(match.group(1)), user)
                self._stream_session_events(session)
            elif route == "/api/devices/events":
                device = self._require_device()
                self._stream_device_commands(device)
            else:
                self._static_file(route)
        except ApiError as exc:
            self._error(exc.status, exc.message)
        except BrokenPipeError:
            return
        except Exception as exc:  # pragma: no cover - defensive for local server use.
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def do_POST(self) -> None:
        try:
            route = urlparse(self.path).path
            if route == "/api/auth/login":
                self._login()
            elif route == "/api/devices/register":
                self._register_device()
            elif route == "/api/devices/heartbeat":
                self._device_heartbeat()
            elif route == "/api/devices/frame":
                self._device_frame()
            elif route == "/api/classes":
                self._create_class()
            elif route == "/api/students":
                self._create_student()
            elif route == "/api/device-enrollments":
                self._create_device_enrollment()
            elif route == "/api/import-roster":
                self._import_roster_csv()
            elif route == "/api/classes/memberships":
                self._add_class_membership()
            elif match := re.fullmatch(r"/api/devices/(\d+)/approve", route):
                self._approve_device(int(match.group(1)))
            elif match := re.fullmatch(r"/api/devices/(\d+)/assign", route):
                self._assign_device(int(match.group(1)))
            elif route == "/api/sessions":
                self._start_session()
            elif match := re.fullmatch(r"/api/sessions/(\d+)/end", route):
                self._end_session(int(match.group(1)))
            elif match := re.fullmatch(r"/api/sessions/(\d+)/commands", route):
                self._send_command(int(match.group(1)))
            elif match := re.fullmatch(r"/api/sessions/(\d+)/broadcast-frame", route):
                self._teacher_broadcast_frame(int(match.group(1)))
            else:
                self._error(HTTPStatus.NOT_FOUND, "Route not found")
        except ApiError as exc:
            self._error(exc.status, exc.message)
        except Exception as exc:  # pragma: no cover - defensive for local server use.
            self._error(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))

    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Device-UUID, X-Device-Secret, X-Registration-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")
        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _error(self, status: HTTPStatus, message: str) -> None:
        self._json({"error": message}, status)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_JSON_BYTES:
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request body is too large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Invalid JSON") from exc
        if not isinstance(payload, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "JSON body must be an object")
        return payload

    def _serve_dashboard(self) -> None:
        route = urlparse(self.path).path
        if route in {"/", "/dashboard", "/dashboard/"}:
            target = DASHBOARD_ROOT / "index.html"
        else:
            target = DASHBOARD_ROOT / route.removeprefix("/dashboard/")
        self._send_file(target)

    def _static_file(self, route: str) -> None:
        target = DASHBOARD_ROOT / route.removeprefix("/")
        if target.exists():
            self._send_file(target)
            return
        self._error(HTTPStatus.NOT_FOUND, "Route not found")

    def _send_file(self, target: Path) -> None:
        try:
            resolved = target.resolve()
            if not str(resolved).startswith(str(DASHBOARD_ROOT.resolve())):
                raise ApiError(HTTPStatus.FORBIDDEN, "Forbidden")
            raw = resolved.read_bytes()
        except FileNotFoundError:
            raise ApiError(HTTPStatus.NOT_FOUND, "File not found")
        content_type = mimetypes.guess_type(str(resolved))[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self._cors_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _authorization_token(self) -> str | None:
        header = self.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            return header.removeprefix("Bearer ").strip()
        return None

    def _require_user(self) -> dict[str, Any]:
        token = self._authorization_token()
        if not token:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Missing bearer token")
        payload = verify_session(token, self.session_secret)
        if not payload:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Invalid or expired session")
        user = self.store.one(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (int(payload["sub"]),),
        )
        if not user:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "User not found")
        return user

    def _require_role(self, roles: set[str]) -> dict[str, Any]:
        user = self._require_user()
        if user["role"] not in roles:
            raise ApiError(HTTPStatus.FORBIDDEN, "Insufficient permissions")
        return user

    def _require_device(self) -> dict[str, Any]:
        uuid = self.headers.get("X-Device-UUID", "").strip()
        secret = self.headers.get("X-Device-Secret", "").strip()
        if not uuid or not secret:
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Missing device credentials")
        device = self.store.one("SELECT * FROM devices WHERE device_uuid = ?", (uuid,))
        if not device or not verify_password(secret, device["device_secret_hash"]):
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Invalid device credentials")
        return device

    def _login(self) -> None:
        payload = self._read_json()
        email = str(payload.get("email", "")).lower().strip()
        password = str(payload.get("password", ""))
        user = self.store.one("SELECT * FROM users WHERE lower(email) = ?", (email,))
        if not user or not verify_password(password, user["password_hash"]):
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Invalid email or password")
        token = sign_session({"sub": user["id"], "role": user["role"]}, self.session_secret, SESSION_SECONDS)
        self.store.log("teacher_login" if user["role"] == "teacher" else "admin_login", user["id"])
        public_user = {key: user[key] for key in ("id", "name", "email", "role")}
        self._json({"token": token, "user": public_user})

    def _classes_for_user(self, user: dict[str, Any]) -> list[dict[str, Any]]:
        params: tuple[Any, ...] = ()
        teacher_filter = ""
        if user["role"] == "teacher":
            teacher_filter = "WHERE classes.teacher_id = ?"
            params = (user["id"],)
        return self.store.all(
            f"""
            SELECT classes.*,
                   users.name AS teacher_name,
                   (
                     SELECT count(*)
                     FROM class_memberships
                     WHERE class_memberships.class_id = classes.id
                   ) AS student_count,
                   (
                     SELECT id FROM class_sessions
                     WHERE class_sessions.class_id = classes.id
                       AND class_sessions.status = 'active'
                     ORDER BY id DESC LIMIT 1
                   ) AS active_session_id
            FROM classes
            LEFT JOIN users ON users.id = classes.teacher_id
            {teacher_filter}
            ORDER BY class_name
            """,
            params,
        )

    def _create_class(self) -> None:
        user = self._require_role({"admin"})
        payload = self._read_json()
        name = str(payload.get("class_name", "")).strip()
        teacher_id = payload.get("teacher_id")
        if not name:
            raise ApiError(HTTPStatus.BAD_REQUEST, "class_name is required")
        class_id = self.store.execute(
            "INSERT INTO classes (class_name, teacher_id) VALUES (?, ?)",
            (name, teacher_id),
        )
        self.store.log("class_created", user["id"], class_id, {"class_name": name})
        self._json({"id": class_id}, HTTPStatus.CREATED)

    def _create_student(self) -> None:
        user = self._require_role({"admin"})
        payload = self._read_json()
        name = str(payload.get("name", "")).strip()
        school_id = str(payload.get("school_id", "")).strip() or None
        if not name:
            raise ApiError(HTTPStatus.BAD_REQUEST, "name is required")
        student_id = self.store.execute(
            "INSERT INTO students (school_id, name) VALUES (?, ?)",
            (school_id, name),
        )
        self.store.log("student_created", user["id"], student_id, {"name": name})
        self._json({"id": student_id}, HTTPStatus.CREATED)

    def _add_class_membership(self) -> None:
        user = self._require_role({"admin"})
        payload = self._read_json()
        class_id = int(payload.get("class_id", 0))
        student_id = int(payload.get("student_id", 0))
        self.store.execute(
            "INSERT OR IGNORE INTO class_memberships (class_id, student_id) VALUES (?, ?)",
            (class_id, student_id),
        )
        self.store.log("class_membership_added", user["id"], class_id, {"student_id": student_id})
        self._json({"ok": True})

    def _import_roster_csv(self) -> None:
        user = self._require_role({"admin"})
        payload = self._read_json()
        import_type = str(payload.get("import_type", "")).strip()
        csv_text = str(payload.get("csv_text", ""))
        if not csv_text.strip():
            raise ApiError(HTTPStatus.BAD_REQUEST, "csv_text is required")
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        if not rows:
            raise ApiError(HTTPStatus.BAD_REQUEST, "CSV has no data rows")

        if import_type == "teachers":
            result = self._import_teacher_rows(rows, str(payload.get("default_password", "changeme")))
        elif import_type == "students":
            result = self._import_student_rows(rows)
        elif import_type == "memberships":
            result = self._import_membership_rows(rows)
        elif import_type == "device_enrollments":
            result = self._import_device_enrollment_rows(rows)
        else:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Unsupported import_type")

        self.store.log(
            "browser_csv_imported",
            user["id"],
            None,
            {"import_type": import_type, **result},
        )
        self._json({"ok": True, **result})

    def _import_teacher_rows(self, rows: list[dict[str, str]], default_password: str) -> dict[str, int]:
        count = 0
        for index, row in enumerate(rows, start=2):
            name = self._required_csv_value(row, "name", index)
            email = self._required_csv_value(row, "email", index).lower()
            password = str(row.get("password", "")).strip() or default_password
            existing = self.store.one("SELECT id FROM users WHERE lower(email) = ?", (email,))
            password_hash = hash_password(password)
            if existing:
                self.store.execute(
                    "UPDATE users SET name = ?, role = 'teacher', password_hash = ? WHERE id = ?",
                    (name, password_hash, existing["id"]),
                )
            else:
                self.store.execute(
                    "INSERT INTO users (name, email, role, password_hash) VALUES (?, ?, 'teacher', ?)",
                    (name, email, password_hash),
                )
            count += 1
        return {"imported": count}

    def _import_student_rows(self, rows: list[dict[str, str]]) -> dict[str, int]:
        count = 0
        for index, row in enumerate(rows, start=2):
            school_id = self._required_csv_value(row, "school_id", index)
            name = self._required_csv_value(row, "name", index)
            existing = self.store.one("SELECT id FROM students WHERE school_id = ?", (school_id,))
            if existing:
                self.store.execute("UPDATE students SET name = ? WHERE id = ?", (name, existing["id"]))
            else:
                self.store.execute(
                    "INSERT INTO students (school_id, name) VALUES (?, ?)",
                    (school_id, name),
                )
            count += 1
        return {"imported": count}

    def _import_membership_rows(self, rows: list[dict[str, str]]) -> dict[str, int]:
        count = 0
        for index, row in enumerate(rows, start=2):
            class_id = self._upsert_import_class(
                self._required_csv_value(row, "class_name", index),
                self._required_csv_value(row, "teacher_email", index),
                index,
            )
            school_id = self._required_csv_value(row, "student_school_id", index)
            student = self.store.one("SELECT id FROM students WHERE school_id = ?", (school_id,))
            if not student:
                raise ApiError(HTTPStatus.BAD_REQUEST, f"Row {index}: unknown student_school_id {school_id}")
            self.store.execute(
                "INSERT OR IGNORE INTO class_memberships (class_id, student_id) VALUES (?, ?)",
                (class_id, student["id"]),
            )
            count += 1
        return {"imported": count}

    def _import_device_enrollment_rows(self, rows: list[dict[str, str]]) -> dict[str, int]:
        count = 0
        for index, row in enumerate(rows, start=2):
            device_uuid = str(row.get("device_uuid", "")).strip() or None
            device_name = str(row.get("device_name", "")).strip() or None
            if not device_uuid and not device_name:
                raise ApiError(HTTPStatus.BAD_REQUEST, f"Row {index}: device_uuid or device_name is required")
            school_id = self._required_csv_value(row, "student_school_id", index)
            student = self.store.one("SELECT id FROM students WHERE school_id = ?", (school_id,))
            if not student:
                raise ApiError(HTTPStatus.BAD_REQUEST, f"Row {index}: unknown student_school_id {school_id}")
            auto_approve = 1 if self._csv_bool(str(row.get("auto_approve", "true"))) else 0
            notes = str(row.get("notes", "")).strip() or None
            existing = self._find_device_enrollment(device_uuid, device_name)
            if existing:
                self.store.execute(
                    """
                    UPDATE device_enrollments
                    SET device_uuid = ?, device_name = ?, student_id = ?, auto_approve = ?,
                        notes = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (device_uuid, device_name, student["id"], auto_approve, notes, existing["id"]),
                )
            else:
                self.store.execute(
                    """
                    INSERT INTO device_enrollments (
                        device_uuid, device_name, student_id, auto_approve, notes
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (device_uuid, device_name, student["id"], auto_approve, notes),
                )
            count += 1
        return {"imported": count}

    def _upsert_import_class(self, class_name: str, teacher_email: str, row_index: int) -> int:
        teacher = self.store.one(
            "SELECT id FROM users WHERE lower(email) = lower(?)",
            (teacher_email,),
        )
        if not teacher:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"Row {row_index}: unknown teacher_email {teacher_email}")
        existing = self.store.one("SELECT id FROM classes WHERE class_name = ?", (class_name,))
        if existing:
            self.store.execute(
                "UPDATE classes SET teacher_id = ? WHERE id = ?",
                (teacher["id"], existing["id"]),
            )
            return int(existing["id"])
        return self.store.execute(
            "INSERT INTO classes (class_name, teacher_id) VALUES (?, ?)",
            (class_name, teacher["id"]),
        )

    def _required_csv_value(self, row: dict[str, str], key: str, row_index: int) -> str:
        value = str(row.get(key, "")).strip()
        if not value:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"Row {row_index}: {key} is required")
        return value

    def _csv_bool(self, value: str) -> bool:
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}

    def _create_device_enrollment(self) -> None:
        user = self._require_role({"admin"})
        payload = self._read_json()
        device_uuid = str(payload.get("device_uuid", "")).strip() or None
        device_name = str(payload.get("device_name", "")).strip() or None
        student_id = int(payload.get("student_id", 0))
        auto_approve = 1 if payload.get("auto_approve", True) else 0
        notes = str(payload.get("notes", "")).strip() or None
        if not device_uuid and not device_name:
            raise ApiError(HTTPStatus.BAD_REQUEST, "device_uuid or device_name is required")
        student = self.store.one("SELECT id FROM students WHERE id = ?", (student_id,))
        if not student:
            raise ApiError(HTTPStatus.BAD_REQUEST, "student_id is unknown")
        existing = self._find_device_enrollment(device_uuid, device_name)
        if existing:
            self.store.execute(
                """
                UPDATE device_enrollments
                SET device_uuid = ?, device_name = ?, student_id = ?, auto_approve = ?,
                    notes = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (device_uuid, device_name, student_id, auto_approve, notes, existing["id"]),
            )
            enrollment_id = existing["id"]
        else:
            enrollment_id = self.store.execute(
                """
                INSERT INTO device_enrollments (
                    device_uuid, device_name, student_id, auto_approve, notes
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (device_uuid, device_name, student_id, auto_approve, notes),
            )
        self.store.log(
            "device_enrollment_saved",
            user["id"],
            enrollment_id,
            {
                "device_uuid": device_uuid,
                "device_name": device_name,
                "student_id": student_id,
                "auto_approve": bool(auto_approve),
            },
        )
        self._json({"id": enrollment_id}, HTTPStatus.CREATED)

    def _register_device(self) -> None:
        if self.registration_token:
            supplied = self.headers.get("X-Registration-Token", "")
            if supplied != self.registration_token:
                raise ApiError(HTTPStatus.UNAUTHORIZED, "Invalid registration token")

        payload = self._read_json()
        device_uuid = str(payload.get("device_uuid", "")).strip()
        if not device_uuid:
            raise ApiError(HTTPStatus.BAD_REQUEST, "device_uuid is required")
        secret = new_token()
        metadata = (
            device_uuid,
            hash_password(secret),
            str(payload.get("device_name", "Unnamed Mac")).strip() or "Unnamed Mac",
            str(payload.get("os_type", "macOS")).strip() or "macOS",
            str(payload.get("os_version", "unknown")).strip() or "unknown",
            str(payload.get("app_version", "0.1.0")).strip() or "0.1.0",
        )
        existing = self.store.one("SELECT id FROM devices WHERE device_uuid = ?", (device_uuid,))
        if existing:
            self.store.execute(
                """
                UPDATE devices
                SET device_secret_hash = ?, device_name = ?, os_type = ?, os_version = ?,
                    app_version = ?, status = 'offline'
                WHERE device_uuid = ?
                """,
                (metadata[1], metadata[2], metadata[3], metadata[4], metadata[5], metadata[0]),
            )
            device_id = existing["id"]
            event_type = "device_reregistered"
        else:
            device_id = self.store.execute(
                """
                INSERT INTO devices (
                    device_uuid, device_secret_hash, device_name, os_type, os_version, app_version
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                metadata,
            )
            event_type = "device_registered"
        enrollment = self._apply_device_enrollment(
            device_id=device_id,
            device_uuid=device_uuid,
            device_name=metadata[2],
        )
        self.store.log(
            event_type,
            None,
            device_id,
            {"device_uuid": device_uuid, "auto_enrolled": bool(enrollment)},
        )
        self._json(
            {
                "device_id": device_id,
                "device_uuid": device_uuid,
                "device_secret": secret,
                "auto_enrolled": bool(enrollment),
            },
            HTTPStatus.CREATED,
        )

    def _find_device_enrollment(
        self, device_uuid: str | None, device_name: str | None
    ) -> dict[str, Any] | None:
        if device_uuid:
            enrollment = self.store.one(
                "SELECT * FROM device_enrollments WHERE device_uuid = ?",
                (device_uuid,),
            )
            if enrollment:
                return enrollment
        if device_name:
            return self.store.one(
                """
                SELECT * FROM device_enrollments
                WHERE device_name IS NOT NULL AND lower(device_name) = lower(?)
                """,
                (device_name,),
            )
        return None

    def _apply_device_enrollment(
        self, device_id: int, device_uuid: str, device_name: str
    ) -> dict[str, Any] | None:
        enrollment = self._find_device_enrollment(device_uuid, device_name)
        if not enrollment:
            return None
        self.store.execute(
            """
            UPDATE devices
            SET approved = CASE WHEN ? THEN 1 ELSE approved END,
                assigned_student_id = ?
            WHERE id = ?
            """,
            (int(enrollment["auto_approve"]), enrollment["student_id"], device_id),
        )
        self.store.log(
            "device_auto_enrolled",
            None,
            device_id,
            {
                "device_uuid": device_uuid,
                "device_name": device_name,
                "enrollment_id": enrollment["id"],
                "student_id": enrollment["student_id"],
                "auto_approve": bool(enrollment["auto_approve"]),
            },
        )
        return enrollment

    def _approve_device(self, device_id: int) -> None:
        user = self._require_role({"admin"})
        self.store.execute("UPDATE devices SET approved = 1 WHERE id = ?", (device_id,))
        self.store.log("device_approved", user["id"], device_id)
        self._json({"ok": True})

    def _assign_device(self, device_id: int) -> None:
        user = self._require_role({"admin"})
        payload = self._read_json()
        student_id = payload.get("student_id")
        self.store.execute(
            "UPDATE devices SET assigned_student_id = ? WHERE id = ?",
            (int(student_id) if student_id else None, device_id),
        )
        self.store.log(
            "device_assigned",
            user["id"],
            device_id,
            {"student_id": int(student_id) if student_id else None},
        )
        self._json({"ok": True})

    def _device_heartbeat(self) -> None:
        device = self._require_device()
        self.store.execute(
            """
            UPDATE devices
            SET status = 'online', last_seen = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (device["id"],),
        )
        session = self._join_active_session_for_device(device)
        self._json({"ok": True, "session": session})

    def _join_active_session_for_device(self, device: dict[str, Any]) -> dict[str, Any] | None:
        if not device["approved"] or not device["assigned_student_id"]:
            return None
        session = self.store.one(
            """
            SELECT class_sessions.*
            FROM class_sessions
            JOIN class_memberships ON class_memberships.class_id = class_sessions.class_id
            WHERE class_sessions.status = 'active'
              AND class_memberships.student_id = ?
            ORDER BY class_sessions.id DESC
            LIMIT 1
            """,
            (device["assigned_student_id"],),
        )
        if not session:
            return None
        self.store.execute(
            """
            UPDATE session_devices
            SET left_at = CURRENT_TIMESTAMP
            WHERE device_id = ? AND session_id != ? AND left_at IS NULL
            """,
            (device["id"], session["id"]),
        )
        self.store.execute(
            """
            INSERT INTO session_devices (session_id, device_id)
            VALUES (?, ?)
            ON CONFLICT(session_id, device_id) DO UPDATE SET left_at = NULL
            """,
            (session["id"], device["id"]),
        )
        return session

    def _device_frame(self) -> None:
        device = self._require_device()
        payload = self._read_json()
        session_id = int(payload.get("session_id", 0))
        mime_type = str(payload.get("mime_type", "image/jpeg")).strip()
        image_base64 = str(payload.get("image_base64", "")).strip()
        if mime_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Unsupported image type")
        try:
            base64.b64decode(image_base64, validate=True)
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "image_base64 must be valid base64") from exc
        member = self.store.one(
            """
            SELECT 1 FROM session_devices
            WHERE session_id = ? AND device_id = ? AND left_at IS NULL
            """,
            (session_id, device["id"]),
        )
        if not member:
            raise ApiError(HTTPStatus.FORBIDDEN, "Device is not in that active session")
        self.store.execute(
            """
            INSERT INTO preview_frames (device_id, session_id, mime_type, image_base64, captured_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(device_id) DO UPDATE SET
                session_id = excluded.session_id,
                mime_type = excluded.mime_type,
                image_base64 = excluded.image_base64,
                captured_at = CURRENT_TIMESTAMP
            """,
            (device["id"], session_id, mime_type, image_base64),
        )
        self.store.execute(
            "UPDATE devices SET status = 'online', last_seen = CURRENT_TIMESTAMP WHERE id = ?",
            (device["id"],),
        )
        self._json({"ok": True})

    def _teacher_broadcast_frame(self, session_id: int) -> None:
        user = self._require_user()
        session = self._require_session_access(session_id, user)
        if session["status"] != "active":
            raise ApiError(HTTPStatus.BAD_REQUEST, "Session is not active")
        payload = self._read_json()
        mime_type = str(payload.get("mime_type", "image/jpeg")).strip()
        image_base64 = str(payload.get("image_base64", "")).strip()
        self._validate_frame(mime_type, image_base64)
        self.store.execute(
            """
            INSERT INTO broadcast_frames (session_id, mime_type, image_base64, captured_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(session_id) DO UPDATE SET
                mime_type = excluded.mime_type,
                image_base64 = excluded.image_base64,
                captured_at = CURRENT_TIMESTAMP
            """,
            (session_id, mime_type, image_base64),
        )
        self._json({"ok": True})

    def _device_broadcast_frame(self, session_id: int) -> None:
        device = self._require_device()
        member = self.store.one(
            """
            SELECT 1
            FROM session_devices
            JOIN class_sessions ON class_sessions.id = session_devices.session_id
            WHERE session_devices.session_id = ?
              AND session_devices.device_id = ?
              AND session_devices.left_at IS NULL
              AND class_sessions.status = 'active'
            """,
            (session_id, device["id"]),
        )
        if not member:
            raise ApiError(HTTPStatus.FORBIDDEN, "Device is not in that active session")
        frame = self.store.one(
            """
            SELECT mime_type, image_base64, captured_at
            FROM broadcast_frames
            WHERE session_id = ?
            """,
            (session_id,),
        )
        if not frame:
            raise ApiError(HTTPStatus.NOT_FOUND, "No broadcast frame is available")
        self.store.execute(
            "UPDATE devices SET status = 'online', last_seen = CURRENT_TIMESTAMP WHERE id = ?",
            (device["id"],),
        )
        self._json({"frame": frame})

    def _validate_frame(self, mime_type: str, image_base64: str) -> None:
        if mime_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Unsupported image type")
        try:
            base64.b64decode(image_base64, validate=True)
        except ValueError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "image_base64 must be valid base64") from exc

    def _start_session(self) -> None:
        user = self._require_user()
        payload = self._read_json()
        class_id = int(payload.get("class_id", 0))
        klass = self.store.one("SELECT * FROM classes WHERE id = ?", (class_id,))
        if not klass:
            raise ApiError(HTTPStatus.NOT_FOUND, "Class not found")
        if user["role"] != "admin" and klass["teacher_id"] != user["id"]:
            raise ApiError(HTTPStatus.FORBIDDEN, "Teacher can only start assigned classes")
        self.store.execute(
            "UPDATE class_sessions SET status = 'ended', end_time = CURRENT_TIMESTAMP WHERE class_id = ? AND status = 'active'",
            (class_id,),
        )
        session_id = self.store.execute(
            "INSERT INTO class_sessions (class_id, teacher_id, status) VALUES (?, ?, 'active')",
            (class_id, user["id"]),
        )
        self.store.log("class_session_started", user["id"], session_id, {"class_id": class_id})
        self._json({"id": session_id}, HTTPStatus.CREATED)

    def _end_session(self, session_id: int) -> None:
        user = self._require_user()
        session = self._require_session_access(session_id, user)
        self.store.execute(
            "UPDATE class_sessions SET status = 'ended', end_time = CURRENT_TIMESTAMP WHERE id = ?",
            (session_id,),
        )
        self.store.execute(
            "UPDATE session_devices SET left_at = CURRENT_TIMESTAMP WHERE session_id = ? AND left_at IS NULL",
            (session_id,),
        )
        self.store.log("class_session_ended", user["id"], session_id)
        self._json({"ok": True, "session": session})

    def _send_command(self, session_id: int) -> None:
        user = self._require_user()
        session = self._require_session_access(session_id, user)
        if session["status"] != "active":
            raise ApiError(HTTPStatus.BAD_REQUEST, "Session is not active")
        payload = self._read_json()
        command_type = str(payload.get("command_type", "")).strip()
        if command_type not in {"blank", "unblank", "start_broadcast", "stop_broadcast"}:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Unsupported command_type")
        target = str(payload.get("target", "selected")).strip()
        requested_ids = {int(value) for value in payload.get("device_ids", [])}
        candidates = self.store.all(
            """
            SELECT devices.id
            FROM session_devices
            JOIN devices ON devices.id = session_devices.device_id
            WHERE session_devices.session_id = ? AND session_devices.left_at IS NULL
            """,
            (session_id,),
        )
        candidate_ids = {row["id"] for row in candidates}
        if target == "all":
            selected_ids = candidate_ids
        else:
            selected_ids = candidate_ids.intersection(requested_ids)
        if not selected_ids:
            raise ApiError(HTTPStatus.BAD_REQUEST, "No active session devices selected")
        command_payload = {
            "message": str(payload.get("message", "Please look at the front")),
            "created_at": now_iso(),
        }
        for device_id in sorted(selected_ids):
            self.store.execute(
                """
                INSERT INTO command_queue (session_id, device_id, command_type, payload_json, created_by)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, device_id, command_type, json.dumps(command_payload), user["id"]),
            )
        self.store.log(
            f"{command_type}_command_sent",
            user["id"],
            session_id,
            {"device_ids": sorted(selected_ids), "target": target},
        )
        self._json({"ok": True, "device_ids": sorted(selected_ids)})

    def _require_session_access(self, session_id: int, user: dict[str, Any]) -> dict[str, Any]:
        session = self.store.one(
            """
            SELECT class_sessions.*, classes.class_name
            FROM class_sessions
            JOIN classes ON classes.id = class_sessions.class_id
            WHERE class_sessions.id = ?
            """,
            (session_id,),
        )
        if not session:
            raise ApiError(HTTPStatus.NOT_FOUND, "Session not found")
        if user["role"] != "admin" and session["teacher_id"] != user["id"]:
            raise ApiError(HTTPStatus.FORBIDDEN, "Teacher can only access assigned sessions")
        return session

    def _session_devices(self, session_id: int) -> list[dict[str, Any]]:
        return self.store.all(
            """
            SELECT devices.id,
                   devices.device_uuid,
                   devices.device_name,
                   devices.os_type,
                   devices.os_version,
                   devices.app_version,
                   devices.status,
                   devices.last_seen,
                   students.name AS student_name,
                   preview_frames.mime_type,
                   preview_frames.image_base64,
                   preview_frames.captured_at
            FROM session_devices
            JOIN devices ON devices.id = session_devices.device_id
            LEFT JOIN students ON students.id = devices.assigned_student_id
            LEFT JOIN preview_frames ON preview_frames.device_id = devices.id
            WHERE session_devices.session_id = ? AND session_devices.left_at IS NULL
            ORDER BY students.name, devices.device_name
            """,
            (session_id,),
        )

    def _stream_session_events(self, session: dict[str, Any]) -> None:
        self.send_response(HTTPStatus.OK)
        self._cors_headers()
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        last_status: dict[int, str] = {}
        while session["status"] == "active":
            self._expire_offline_devices()
            devices = self._session_devices(session["id"])
            for device in devices:
                old = last_status.get(device["id"])
                if old and old != "offline" and device["status"] == "offline":
                    self.store.log("student_client_offline", session["teacher_id"], device["id"], {"session_id": session["id"]})
                last_status[device["id"]] = device["status"]
            self._write_sse("snapshot", {"session": session, "devices": devices})
            time.sleep(2)
            fresh = self.store.one("SELECT status FROM class_sessions WHERE id = ?", (session["id"],))
            if not fresh or fresh["status"] != "active":
                break
        self._write_sse("ended", {"session_id": session["id"]})

    def _stream_device_commands(self, device: dict[str, Any]) -> None:
        self.send_response(HTTPStatus.OK)
        self._cors_headers()
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        while True:
            self.store.execute(
                "UPDATE devices SET status = 'online', last_seen = CURRENT_TIMESTAMP WHERE id = ?",
                (device["id"],),
            )
            commands = self.store.all(
                """
                SELECT command_queue.*, class_sessions.status AS session_status
                FROM command_queue
                JOIN class_sessions ON class_sessions.id = command_queue.session_id
                WHERE command_queue.device_id = ?
                  AND command_queue.delivered_at IS NULL
                  AND class_sessions.status = 'active'
                ORDER BY command_queue.id
                """,
                (device["id"],),
            )
            for command in commands:
                payload = {
                    "id": command["id"],
                    "session_id": command["session_id"],
                    "command_type": command["command_type"],
                    "payload": json.loads(command["payload_json"]),
                }
                self._write_sse("command", payload)
                self.store.execute(
                    "UPDATE command_queue SET delivered_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (command["id"],),
                )
            self._write_sse("heartbeat", {"at": now_iso()})
            time.sleep(2)

    def _write_sse(self, event: str, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, separators=(",", ":"), default=str)
        self.wfile.write(f"event: {event}\n".encode("utf-8"))
        self.wfile.write(f"data: {raw}\n\n".encode("utf-8"))
        self.wfile.flush()

    def _expire_offline_devices(self) -> None:
        self.store.execute(
            """
            UPDATE devices
            SET status = 'offline'
            WHERE status = 'online'
              AND last_seen IS NOT NULL
              AND last_seen < datetime('now', ?)
            """,
            (f"-{OFFLINE_AFTER_SECONDS} seconds",),
        )


def now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


def build_server(
    host: str,
    port: int,
    db_path: Path,
    secret: str,
    cert_file: Path | None = None,
    key_file: Path | None = None,
) -> ThreadingHTTPServer:
    handler_class = ClassMonitorHandler
    handler_class.store = Store(db_path)
    handler_class.session_secret = secret
    handler_class.registration_token = os.getenv("CLASSMONITOR_REGISTRATION_TOKEN")
    server = ThreadingHTTPServer((host, port), handler_class)
    if cert_file or key_file:
        if not cert_file or not key_file:
            raise ValueError("--cert-file and --key-file must be provided together")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certfile=cert_file, keyfile=key_file)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the ClassMonitor MVP backend")
    parser.add_argument("--host", default=os.getenv("CLASSMONITOR_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("CLASSMONITOR_PORT", "1210")))
    parser.add_argument("--db", type=Path, default=Path(os.getenv("CLASSMONITOR_DB", DEFAULT_DB)))
    parser.add_argument("--cert-file", type=Path, default=os.getenv("CLASSMONITOR_CERT_FILE"))
    parser.add_argument("--key-file", type=Path, default=os.getenv("CLASSMONITOR_KEY_FILE"))
    args = parser.parse_args(argv)

    secret = os.getenv("CLASSMONITOR_SESSION_SECRET", DEFAULT_SECRET)
    if secret == DEFAULT_SECRET:
        print("warning: using development CLASSMONITOR_SESSION_SECRET", file=sys.stderr)

    server = build_server(args.host, args.port, args.db, secret, args.cert_file, args.key_file)

    def shutdown(signum: int, _frame: Any) -> None:
        print(f"received signal {signum}; shutting down")
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        try:
            signal.signal(signal.SIGTERM, shutdown)
        except (AttributeError, ValueError):
            pass
    scheme = "https" if args.cert_file else "http"
    print(f"ClassMonitor backend listening on {scheme}://{args.host}:{args.port}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
