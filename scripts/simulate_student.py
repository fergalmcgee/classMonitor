#!/usr/bin/env python3
"""Tiny transparent student-client simulator for local testing.

It registers a stable device UUID, heartbeats, joins any active class session for
its assigned student, uploads a generated preview image, and prints delivered
commands. It does not capture the real screen.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import platform
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


ONE_PIXEL_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAwMBAdW5An8AAAAASUVORK5CYII="
)


def request_json(
    base_url: str,
    path: str,
    payload: dict | None = None,
    headers: dict[str, str] | None = None,
) -> dict:
    raw = json.dumps(payload or {}).encode("utf-8")
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=raw,
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def read_state(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"device_uuid": str(uuid.uuid4())}


def write_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def stream_commands(base_url: str, state: dict) -> None:
    request = urllib.request.Request(
        f"{base_url}/api/devices/events",
        headers={
            "X-Device-UUID": state["device_uuid"],
            "X-Device-Secret": state["device_secret"],
        },
    )
    with urllib.request.urlopen(request, timeout=65) as response:
        event = "message"
        for raw_line in response:
            line = raw_line.decode("utf-8").strip()
            if line.startswith("event:"):
                event = line.removeprefix("event:").strip()
            elif line.startswith("data:") and event == "command":
                print(f"command: {line.removeprefix('data:').strip()}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a local student-device simulator")
    parser.add_argument("--base-url", default="http://127.0.0.1:1210")
    parser.add_argument("--state", type=Path, default=Path.home() / ".classmonitor-sim.json")
    parser.add_argument("--device-name", default=platform.node() or "Simulated Mac")
    parser.add_argument("--register", action="store_true", help="Force registration and rotate device secret")
    args = parser.parse_args()

    state = read_state(args.state)
    if args.register or "device_secret" not in state:
        response = request_json(
            args.base_url,
            "/api/devices/register",
            {
                "device_uuid": state["device_uuid"],
                "device_name": args.device_name,
                "os_type": "macOS",
                "os_version": platform.mac_ver()[0] or platform.platform(),
                "app_version": "simulator-0.1",
            },
            {"X-Registration-Token": os.getenv("CLASSMONITOR_REGISTRATION_TOKEN", "")},
        )
        state.update(response)
        write_state(args.state, state)
        print(f"registered device {state['device_uuid']} with id {state['device_id']}")

    headers = {
        "X-Device-UUID": state["device_uuid"],
        "X-Device-Secret": state["device_secret"],
    }
    while True:
        try:
            heartbeat = request_json(args.base_url, "/api/devices/heartbeat", {}, headers)
            session = heartbeat.get("session")
            print(f"heartbeat ok; session={session['id'] if session else 'none'}")
            if session:
                request_json(
                    args.base_url,
                    "/api/devices/frame",
                    {
                        "session_id": session["id"],
                        "mime_type": "image/png",
                        "image_base64": ONE_PIXEL_PNG,
                    },
                    headers,
                )
                stream_commands(args.base_url, state)
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"connection issue: {exc}; retrying")
        time.sleep(5)


if __name__ == "__main__":
    raise SystemExit(main())

