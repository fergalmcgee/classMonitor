# Architecture

## Targeting Model

Teachers never send commands to an IP address. Commands are scoped to an active
`class_sessions` row, and the server expands the target to devices currently
joined through `session_devices`.

The identity boundaries are separate:

- `devices.device_uuid` identifies an installed client
- `students.id` identifies a learner
- `class_sessions.id` identifies the active teaching context

This keeps device movement, IP address changes, and future Windows support away
from the classroom command model.

## MVP Transport

The first scaffold uses:

- JSON HTTP for auth, registration, heartbeat, frame upload, and commands
- Server-Sent Events for the device command stream
- authenticated polling in the browser dashboard for class snapshots

The backend can later replace the snapshot polling and device event stream with
WebSockets without changing the database model.

## Presence

Student clients heartbeat through `POST /api/devices/heartbeat`. The server
marks devices offline when `last_seen` exceeds the configured timeout. The
teacher dashboard polls the active session and raises a visible alert when a
previously online device becomes offline.

## Preview Frames

The student client uploads compressed image frames through
`POST /api/devices/frame`. The server stores only the latest preview per device
in `preview_frames`. This avoids long-term video storage by default.

## Commands

The supported MVP commands are:

- `blank`
- `unblank`
- `start_broadcast`
- `stop_broadcast`

Commands are inserted into `command_queue` for the selected session devices.
The device SSE stream delivers pending commands and marks them delivered.

## Teacher Broadcast

The MVP broadcast path uses periodic frame push rather than WebRTC:

- the teacher browser captures the selected screen with `getDisplayMedia`
- the dashboard uploads a JPEG frame to `broadcast_frames`
- the backend stores only the latest frame for the active class session
- selected student clients receive `start_broadcast`
- student clients poll the latest frame while the broadcast is active

This keeps broadcast scoped to class-session membership and avoids long-term
recording. Browsers require a secure context for `getDisplayMedia`: localhost is
acceptable for development, while remote teacher dashboards need HTTPS.

## Roster Import

CSV import is implemented as an offline admin script so the server remains small
for the first pass. The import writes the same tables used by the API and logs a
`csv_roster_imported` audit event.

The admin dashboard also supports browser CSV upload. The browser reads the
selected file as text and posts it to `POST /api/import-roster` with an import
type. The backend accepts teachers, students, class memberships, and device
enrollments. This keeps setup usable for non-technical admins while preserving
the command-line importer for repeatable development data.

The preferred class roster format is one row per membership:

```csv
class_name,teacher_email,student_school_id
Year 8 Science,science@example.edu,S1001
Year 8 Maths,maths@example.edu,S1001
```

This directly represents students who belong to multiple classes. The compact
demo format with semicolon-separated `student_school_ids` is still supported,
but it is less suitable for SIS exports.

The admin dashboard can inspect the same membership data in both directions:
class-to-students and student-to-classes. That makes it easier to debug why a
device appears in a class session: device assignment identifies the student,
while `class_memberships` decides which active class sessions the student can
join.

## Bulk Device Enrollment

Schools should not approve hundreds of laptops one at a time. The
`device_enrollments` table stores preloaded mappings from either `device_uuid`
or `device_name` to a student. During registration, the backend applies the
matching enrollment rule:

- exact `device_uuid` match first
- case-insensitive `device_name` match second
- assign the device to the mapped student
- approve the device when `auto_approve` is enabled

This supports MDM-style deployment where laptops are named predictably before
the student client first contacts the server. Manual approval still handles
loaners, repairs, and devices that do not match an imported rule.

## Later Windows Client

A Windows client can reuse:

- device registration
- heartbeat
- class-session join rules
- preview frame upload
- command stream
- teacher/admin auth and dashboard

The platform-specific work remains in screen capture, overlay/broadcast display,
launch-at-login, and managed deployment.
