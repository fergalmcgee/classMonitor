# ClassMonitor

ClassMonitor is a transparent classroom monitoring MVP for school-managed Macs.
The first scaffold focuses on the shared backend model: stable device identity,
teacher/admin authentication, class sessions, device presence, low-latency
preview frames, and session-scoped commands.

This repository currently contains:

- a dependency-light Python backend using SQLite
- a browser teacher dashboard
- a native SwiftUI macOS student client scaffold
- CSV roster import tooling
- a transparent student-client simulator for local testing

For a full install, run, student-device setup, teacher workflow, and admin guide,
start with [docs/user-guide.md](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/docs/user-guide.md).
For running the backend on Windows Server, use
[docs/windows-server-backend.md](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/docs/windows-server-backend.md).
That guide now includes both the quick-start Windows path and the recommended
pilot/production-style layout for TLS, startup, backups, and future database
growth.

The simulator does not capture a real screen. It uploads a tiny generated image
so the class/session flow can be tested safely. The native macOS client captures
local preview frames when macOS Screen Recording permission is granted.

## Quick Start

Use Python 3.11 or newer.

```bash
python3 scripts/seed_demo.py
python3 -m backend.classmonitor.app --host 127.0.0.1 --port 1210
```

Open:

```text
http://127.0.0.1:1210
```

Demo accounts:

```text
Teacher: teacher@example.edu / teacherpass
Admin:   admin@example.edu / adminpass
```

## Local Student Simulator

In a second terminal, register a simulator device:

```bash
python3 scripts/simulate_student.py --register
```

The command prints the generated `device_uuid`. Assign that device to a demo
student:

```bash
python3 scripts/assign_device.py \
  --device-uuid <printed-device-uuid> \
  --student-school-id S1001
```

Then sign in as the teacher, start `Year 8 Science`, and restart or wait for
the simulator heartbeat. The device will join the active session, upload a
preview frame, and receive blank/unblank/broadcast commands through the device
event stream.

## Native macOS Student Client

Build the SwiftUI client:

```bash
cd student-macos
swift build
swift run ClassMonitorStudent
```

Package it as a local `.app` bundle:

```bash
scripts/package_macos_client.sh --server-url https://10.20.100.26:1210
open "dist/ClassMonitor Student.app"
```

For multi-device LAN testing, start the backend so other Macs can reach it:

```bash
scripts/generate_dev_cert.sh 10.20.100.26
python3 -m backend.classmonitor.app \
  --host 0.0.0.0 \
  --port 1210 \
  --cert-file certs/classmonitor-dev.crt \
  --key-file certs/classmonitor-dev.key
```

Then package the student app with the server URL that student Macs should use.
For this setup:

```text
https://10.20.100.26:1210
```

Build the package with:

```bash
scripts/package_macos_client.sh --server-url https://10.20.100.26:1210
```

The client stores its stable device UUID and server-issued secret in Keychain.
Use the app window to register the device, then assign the displayed device UUID
to a rostered student:

```bash
python3 scripts/assign_device.py \
  --device-uuid <device-uuid-shown-in-the-app> \
  --student-school-id S1001
```

Start the client after assignment. When the teacher starts the class session,
the Mac will heartbeat into that session, upload preview frames, and receive
blank/unblank/broadcast commands.

Teacher broadcast uses browser screen sharing. Browsers generally require HTTPS
for screen sharing from another machine, so LAN teacher access should use
`https://10.20.100.26:1210`. Trust `certs/classmonitor-dev.crt` on teacher and
student test Macs for local development.

For local SwiftPM runs, macOS may treat the launching terminal as the process
that needs Screen Recording permission. If previews are unavailable, grant
permission in System Settings, then restart the client. A packaged `.app` should
be used before any managed-device pilot so the permission prompt belongs to
ClassMonitor Student itself.

For deployment-oriented builds, the package script also supports bundle metadata
and signing options:

```bash
scripts/package_macos_client.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)"
```

To wrap the app in a `.pkg` installer for MDM or pilot installs:

```bash
scripts/build_macos_installer.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)" \
  --installer-signing-identity "Developer ID Installer: School Name (TEAMID1234)"
```

For student rollout, distribute the signed, notarized `.pkg` or push it through
MDM. Students should not need Terminal or a manually copied `.app` bundle.

See [deployment/macos/README.md](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/deployment/macos/README.md)
for the deployment path, managed-preferences templates, and MDM rollout notes.
It also includes profile generation for managed login items and Screen Recording
PPPC setup:

```bash
scripts/render_macos_mdm_profiles.py \
  --bundle-id edu.schoolname.classmonitor.student \
  --team-id TEAMID1234 \
  --organization "School Name" \
  --profile-identifier edu.schoolname.classmonitor.student \
  --server-url https://classmonitor.schoolname.edu \
  --registration-token REPLACE_WITH_DEPLOYMENT_TOKEN
```

The Screen Recording profile uses macOS's standard-user approval flow rather
than pretending screen capture can be silently granted by MDM.

## CSV Import

CSV import is intentionally explicit for the MVP.

Admins can import CSV files in the browser from the admin dashboard. Supported
types are teachers, students, class memberships, and device enrollments. The
script remains useful for repeatable local setup:

```bash
python3 scripts/import_roster.py \
  --teachers examples/teachers.csv \
  --students examples/students.csv \
  --memberships examples/class_memberships.csv \
  --devices examples/device_enrollments.csv
```

Expected columns:

- `teachers.csv`: `name,email,password`
- `students.csv`: `school_id,name`
- `class_memberships.csv`: `class_name,teacher_email,student_school_id`
- `classes.csv`: `class_name,teacher_email,student_school_ids`
- `device_enrollments.csv`: `device_name,device_uuid,student_school_id,auto_approve,notes`

Use `class_memberships.csv` for real rosters. It has one row per student-class
membership, so the same student can appear naturally in multiple classes:

```csv
class_name,teacher_email,student_school_id
Year 8 Science,science@example.edu,S1001
Year 8 Maths,maths@example.edu,S1001
Year 8 English,english@example.edu,S1001
```

The older `classes.csv` format is still supported for compact demo data. It uses
semicolons in `student_school_ids`, for example `S1001;S1002;S1003`.

Device enrollment rows can match by `device_uuid` when the UUID is already
known, or by `device_name` when devices are named predictably through MDM. When
a matching Mac registers, the server automatically assigns it to the mapped
student and approves it if `auto_approve` is true. Manual admin approval remains
available for loaners, replacements, and mismatches.

## Backend API Shape

Teacher/admin auth:

- `POST /api/auth/login`
- `GET /api/me`

Class/session workflow:

- `GET /api/classes`
- `POST /api/sessions`
- `POST /api/sessions/{id}/end`
- `GET /api/sessions/{id}/devices`
- `POST /api/sessions/{id}/commands`

Device workflow:

- `POST /api/devices/register`
- `POST /api/devices/heartbeat`
- `POST /api/devices/frame`
- `GET /api/devices/events`

Admin workflow:

- `POST /api/students`
- `POST /api/classes`
- `POST /api/classes/memberships`
- `GET /api/class-memberships`
- `GET /api/device-enrollments`
- `POST /api/device-enrollments`
- `GET /api/devices`
- `POST /api/devices/{id}/approve`
- `POST /api/devices/{id}/assign`
- `GET /api/audit-logs`

## Security Notes

The current server is a local MVP scaffold. Before any school pilot:

- run only behind HTTPS
- set `CLASSMONITOR_SESSION_SECRET` to a long random value
- set `CLASSMONITOR_REGISTRATION_TOKEN` for device registration
- replace the development admin/teacher passwords
- review retention policy for `preview_frames`
- add deployment-specific MDM and macOS privacy-permission handling

## Native macOS Client Status

The current SwiftUI client includes:

- stable device UUID and server-issued secret stored in Keychain
- visible monitoring and connection status
- backend registration, heartbeat, and automatic reconnect
- ScreenCaptureKit-first preview capture with CoreGraphics fallback
- JPEG preview upload
- Screen Recording permission status and request button
- launch-at-login status with enable/disable controls for local app-bundle testing
- full-screen blank overlay with teacher message
- full-screen teacher broadcast frame viewer
- command stream handling for blank, unblank, start broadcast, and stop broadcast

Still to add before a pilot:

- streaming capture pipeline for lower overhead than repeated screenshots
- lower-latency teacher broadcast transport than repeated frame polling
- final MDM validation with the school's real signing identity and provider
