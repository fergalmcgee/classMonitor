#!/usr/bin/env python3
"""Exercise the local API against a running backend."""

from __future__ import annotations

import argparse
import base64
import json
import sys
import ssl
import uuid
import urllib.request


ONE_PIXEL_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAwMBAdW5An8AAAAASUVORK5CYII="
)


URL_OPENER = urllib.request.urlopen


def post(base_url: str, path: str, payload: dict, headers: dict | None = None) -> dict:
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with URL_OPENER(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def get(base_url: str, path: str, headers: dict | None = None) -> dict:
    request = urllib.request.Request(f"{base_url}{path}", headers=headers or {})
    with URL_OPENER(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a local ClassMonitor API smoke test")
    parser.add_argument("--base-url", default="http://127.0.0.1:1210")
    parser.add_argument("--insecure", action="store_true", help="Disable TLS verification for dev self-signed certs")
    args = parser.parse_args()
    if args.insecure:
        context = ssl._create_unverified_context()

        def insecure_urlopen(request, timeout=10):
            return urllib.request.urlopen(request, timeout=timeout, context=context)

        global URL_OPENER
        URL_OPENER = insecure_urlopen

    login = post(
        args.base_url,
        "/api/auth/login",
        {"email": "teacher@example.edu", "password": "teacherpass"},
    )
    auth = {"Authorization": f"Bearer {login['token']}"}
    classes = get(args.base_url, "/api/classes", auth)["classes"]
    class_id = classes[0]["id"]
    session = post(args.base_url, "/api/sessions", {"class_id": class_id}, auth)

    device = post(
        args.base_url,
        "/api/devices/register",
        {
            "device_uuid": "smoke-device-001",
            "device_name": "Smoke Mac",
            "os_type": "macOS",
            "os_version": "14.0",
            "app_version": "smoke",
        },
    )
    admin = post(
        args.base_url,
        "/api/auth/login",
        {"email": "admin@example.edu", "password": "adminpass"},
    )
    admin_auth = {"Authorization": f"Bearer {admin['token']}"}
    imported_school_id = f"SMOKE-{uuid.uuid4()}"
    import_result = post(
        args.base_url,
        "/api/import-roster",
        {
            "import_type": "students",
            "csv_text": f"school_id,name\n{imported_school_id},Smoke Imported Student\n",
        },
        admin_auth,
    )
    if import_result["imported"] != 1:
        raise SystemExit("browser student CSV import failed")
    membership_import = post(
        args.base_url,
        "/api/import-roster",
        {
            "import_type": "memberships",
            "csv_text": (
                "class_name,teacher_email,student_school_id\n"
                f"Smoke Imported Class,teacher@example.edu,{imported_school_id}\n"
            ),
        },
        admin_auth,
    )
    if membership_import["imported"] != 1:
        raise SystemExit("browser membership CSV import failed")
    memberships = get(args.base_url, "/api/class-memberships", admin_auth)["memberships"]
    if not memberships:
        raise SystemExit("admin class memberships endpoint returned no rows")
    post(args.base_url, f"/api/devices/{device['device_id']}/approve", {}, admin_auth)
    post(args.base_url, f"/api/devices/{device['device_id']}/assign", {"student_id": 1}, admin_auth)

    device_auth = {
        "X-Device-UUID": device["device_uuid"],
        "X-Device-Secret": device["device_secret"],
    }
    heartbeat = post(args.base_url, "/api/devices/heartbeat", {}, device_auth)
    if not heartbeat.get("session"):
        raise SystemExit("device did not join active session")
    post(
        args.base_url,
        "/api/devices/frame",
        {
            "session_id": heartbeat["session"]["id"],
            "mime_type": "image/png",
            "image_base64": ONE_PIXEL_PNG,
        },
        device_auth,
    )
    devices = get(args.base_url, f"/api/sessions/{session['id']}/devices", auth)["devices"]
    if len(devices) != 1 or not devices[0].get("image_base64"):
        raise SystemExit("session devices did not include uploaded frame")
    command = post(
        args.base_url,
        f"/api/sessions/{session['id']}/commands",
        {
            "command_type": "blank",
            "target": "selected",
            "device_ids": [device["device_id"]],
            "message": "Please look at the front",
        },
        auth,
    )
    post(
        args.base_url,
        f"/api/sessions/{session['id']}/broadcast-frame",
        {
            "mime_type": "image/png",
            "image_base64": ONE_PIXEL_PNG,
        },
        auth,
    )
    broadcast_frame = get(
        args.base_url,
        f"/api/devices/sessions/{session['id']}/broadcast-frame",
        device_auth,
    )["frame"]
    if broadcast_frame["image_base64"] != ONE_PIXEL_PNG:
        raise SystemExit("device could not fetch the latest broadcast frame")

    auto_device_name = f"Smoke Auto Mac {uuid.uuid4()}"
    post(
        args.base_url,
        "/api/device-enrollments",
        {
            "device_name": auto_device_name,
            "student_id": 2,
            "auto_approve": True,
            "notes": "smoke test auto enrollment",
        },
        admin_auth,
    )
    auto_device = post(
        args.base_url,
        "/api/devices/register",
        {
            "device_uuid": str(uuid.uuid4()),
            "device_name": auto_device_name,
            "os_type": "macOS",
            "os_version": "14.0",
            "app_version": "smoke-auto",
        },
    )
    devices_payload = get(args.base_url, "/api/devices", admin_auth)["devices"]
    matched = next(
        item for item in devices_payload if item["id"] == auto_device["device_id"]
    )
    if not auto_device["auto_enrolled"] or not matched["approved"] or matched["assigned_student_id"] != 2:
        raise SystemExit("auto enrollment did not approve and assign the matching device")

    print(
        json.dumps(
            {
                "teacher": login["user"]["email"],
                "class_id": class_id,
                "session_id": session["id"],
                "membership_rows": len(memberships),
                "imported_rows": import_result["imported"] + membership_import["imported"],
                "device_ids": command["device_ids"],
                "auto_enrolled_device_id": auto_device["device_id"],
                "frame_bytes": len(base64.b64decode(devices[0]["image_base64"])),
                "broadcast_frame_bytes": len(base64.b64decode(broadcast_frame["image_base64"])),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
