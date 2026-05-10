# ClassMonitor User Guide

This guide explains how to install, run, set up, and operate the ClassMonitor
MVP for a small macOS pilot.

ClassMonitor has three main parts:

- **Backend server**: authentication, rosters, classes, device registration,
  active sessions, commands, and audit logs.
- **Teacher/admin dashboard**: browser interface for teachers and admins.
- **Student Mac app**: visible native macOS client that registers the laptop,
  sends preview frames, receives classroom commands, and shows overlays.

The current pilot server address used in this project is:

```text
https://10.20.100.26:1210
```

For single-Mac local testing, use:

```text
http://127.0.0.1:1210
```

## 1. Before You Start

You need:

- a Mac to run the backend server
- Python 3.11 or newer
- Apple Command Line Tools or Xcode for building the Mac client
- student Macs on the same network for LAN testing
- a browser for the teacher/admin dashboard

For LAN screen broadcast from the teacher dashboard, use HTTPS. Browser screen
sharing generally does not work from another machine over plain HTTP.

## 2. First Local Run

From the repository root:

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
Admin:   admin@example.edu / adminpass
Teacher: teacher@example.edu / teacherpass
```

Use the local run to confirm the dashboard opens before moving to LAN testing.

## 3. LAN Server Setup With HTTPS

For classroom testing from other Macs, run the backend on all interfaces and use
HTTPS.

Generate a development certificate for the server IP:

```bash
scripts/generate_dev_cert.sh 10.20.100.26
```

Start the backend:

```bash
python3 -m backend.classmonitor.app \
  --host 0.0.0.0 \
  --port 1210 \
  --cert-file certs/classmonitor-dev.crt \
  --key-file certs/classmonitor-dev.key
```

Open the dashboard from another Mac:

```text
https://10.20.100.26:1210
```

For development certificates, trust `certs/classmonitor-dev.crt` on teacher and
student Macs:

1. Copy `certs/classmonitor-dev.crt` to the Mac.
2. Open Keychain Access.
3. Import the certificate into the System keychain.
4. Open the certificate details.
5. Set SSL trust to `Always Trust`.

For production, use a real trusted certificate and DNS name, for example:

```text
https://classmonitor.schoolname.edu
```

If the backend will be hosted on Windows Server, use
[docs/windows-server-backend.md](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/docs/windows-server-backend.md)
for the Windows-native run scripts, startup approach, TLS guidance, backup
notes, and recommended deployment shape.

## 4. Backend Security Setup

Before a real pilot, set these environment variables when starting the backend:

```bash
export CLASSMONITOR_SESSION_SECRET="replace-with-a-long-random-secret"
export CLASSMONITOR_REGISTRATION_TOKEN="replace-with-a-device-registration-token"
```

Then start the server as usual.

The registration token protects device registration. If it is set on the server,
student clients must send the same token when registering.

## 5. Admin Login

Open the dashboard:

```text
https://10.20.100.26:1210
```

Log in as admin:

```text
admin@example.edu
adminpass
```

The admin dashboard is used for:

- importing teachers
- importing students
- importing class memberships
- importing device enrollments
- approving devices
- assigning devices to students
- checking class membership data

Replace the demo admin password before any real pilot.

## 6. CSV Files

The recommended real-world roster import format uses one row per record.

### Teachers

File: `teachers.csv`

```csv
name,email,password
Ms Carter,teacher@example.edu,teacherpass
```

### Students

File: `students.csv`

```csv
school_id,name
S1001,Avery Chen
S1002,Sam Patel
```

### Class Memberships

File: `class_memberships.csv`

```csv
class_name,teacher_email,student_school_id
Year 8 Science,teacher@example.edu,S1001
Year 8 Science,teacher@example.edu,S1002
Year 8 Maths,teacher@example.edu,S1001
```

This format allows a student to belong to many classes. The laptop is assigned
to the student, not to a class.

### Device Enrollments

File: `device_enrollments.csv`

```csv
device_name,device_uuid,student_school_id,auto_approve,notes
MacBook-Air-042,,S1001,true,MDM preload
MacBook-Air-043,,S1002,true,MDM preload
```

Use `device_name` when devices are named predictably by MDM. Use `device_uuid`
only when you already know the generated ClassMonitor device UUID.

## 7. Importing Rosters in the Browser

In the admin dashboard:

1. Go to **CSV Roster Import**.
2. Choose the import type.
3. Select the CSV file.
4. Click import.
5. Check the result message.
6. Refresh or inspect the **Class Memberships** section.

Suggested order:

1. Import teachers.
2. Import students.
3. Import class memberships.
4. Import device enrollments.

If a membership import says a teacher or student is unknown, import the teacher
or student CSV first.

## 8. Importing Rosters by Script

For repeatable local setup, use:

```bash
python3 scripts/import_roster.py \
  --teachers examples/teachers.csv \
  --students examples/students.csv \
  --memberships examples/class_memberships.csv \
  --devices examples/device_enrollments.csv
```

This is useful for development and reset testing. School admins should normally
use the browser import once the system is deployed.

## 9. Build the Student Mac App

For local development:

```bash
cd student-macos
swift run ClassMonitorStudent
```

For a packaged app bundle:

```bash
scripts/package_macos_client.sh \
  --server-url https://10.20.100.26:1210
```

Open it:

```bash
open "dist/ClassMonitor Student.app"
```

For pilot packaging with a real signing identity:

```bash
scripts/package_macos_client.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --registration-token REPLACE_WITH_DEPLOYMENT_TOKEN \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)"
```

## 10. Build a Student Installer Package

For MDM or manual pilot installs:

```bash
scripts/build_macos_installer.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --registration-token REPLACE_WITH_DEPLOYMENT_TOKEN \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)" \
  --installer-signing-identity "Developer ID Installer: School Name (TEAMID1234)"
```

This creates:

```text
dist/ClassMonitorStudent-0.1.0.pkg
```

Use the `.pkg` for MDM upload or controlled test installs. This is the
student-facing install artifact; students should not use Terminal.

## 11. MDM Profiles

Render MDM profiles after you know the final bundle ID, signing team ID, server
URL, and registration token:

```bash
scripts/render_macos_mdm_profiles.py \
  --bundle-id edu.schoolname.classmonitor.student \
  --team-id TEAMID1234 \
  --organization "School Name" \
  --profile-identifier edu.schoolname.classmonitor.student \
  --server-url https://classmonitor.schoolname.edu \
  --registration-token REPLACE_WITH_DEPLOYMENT_TOKEN \
  --output-dir dist/mdm
```

This creates:

```text
dist/mdm/ClassMonitorStudent-managed-preferences.mobileconfig
dist/mdm/ClassMonitorStudent-managed-login-item.mobileconfig
dist/mdm/ClassMonitorStudent-pppc-screen-recording.mobileconfig
```

The managed preferences profile sets:

- `serverURL`
- `registrationToken`

The managed login-item profile helps keep the student app enabled at login.

The PPPC profile uses macOS's standard-user approval flow for Screen Recording.
macOS does not allow MDM to silently grant Screen Recording to an app.

## 12. Student Device Setup

For each student Mac:

1. Install the signed, notarized `.pkg`, or push it through MDM.
2. Open the app.
3. Confirm the server URL is correct.
4. If using a registration token, confirm it is present or managed by MDM.
5. Click **Register Device**.
6. Grant or prepare Screen Recording permission.
7. Click **Enable Login Launch** for local testing, or use MDM for managed login.
8. Click **Start Client**.

The app displays:

- connection status
- registration state
- device UUID
- Screen Recording permission status
- launch-at-login status
- last heartbeat
- last preview upload
- last command received

The student app is intentionally visible. It is not a hidden monitoring tool.

Avoid handing students a loose `.app` bundle or any Terminal-based install
steps. The normal rollout path is a double-clickable installer package.

## 13. Device Approval and Assignment

If device enrollment rules are already imported and match the Mac, registration
can auto-approve and auto-assign the device.

If a device does not auto-match:

1. Log in as admin.
2. Go to **Device Approvals**.
3. Find the device by name or UUID.
4. Click **Approve**.
5. Choose the assigned student.
6. Click **Save**.

The mapping should be:

```text
physical Mac -> device identity -> student
student -> class memberships
teacher session -> active class
```

Do not assign devices directly to classes. Students can belong to multiple
classes, and the active class session decides which teacher can see/control the
device at that time.

## 14. Teacher Workflow

Open:

```text
https://10.20.100.26:1210
```

Log in as teacher:

```text
teacher@example.edu
teacherpass
```

Daily workflow:

1. Select the class.
2. Click **Start session**.
3. Wait for student devices to appear in the grid.
4. Use thumbnails to monitor the active class.
5. Select one or more students when needed.
6. Use **Blank selected** or **Blank class** for attention.
7. Use **Unblank** to remove the blank overlay.
8. Use **Broadcast selected** or **Broadcast class** to share the teacher screen.
9. Stop broadcast when finished.
10. End the session at the end of class.

Commands are scoped to the active session. A teacher should only see and control
devices for students in the selected active class.

## 15. Teacher Broadcast Notes

Teacher broadcast uses browser screen sharing.

For best results:

- use HTTPS
- trust the development certificate during LAN testing
- use a modern browser
- choose the intended screen or window when prompted
- keep broadcast quality modest on busy Wi-Fi

The current MVP sends periodic frames rather than a full WebRTC stream. That is
simple and reliable for a pilot, but it is not yet optimized for very smooth
video.

## 16. Offline Alerts and Presence

Student Macs heartbeat to the server. If a heartbeat stops beyond the timeout,
the device becomes offline.

A device may show offline when:

- the student app is closed
- the laptop sleeps
- Wi-Fi drops
- the server URL is wrong
- the HTTPS certificate is not trusted
- the registration token does not match
- the backend server is down

The client automatically retries while it is running.

## 17. Audit and Admin Review

The backend records key events such as:

- teacher/admin login
- class session start/end
- device registration
- device join/leave
- blank commands
- broadcast commands
- offline events
- roster imports

Admin-facing audit visibility is part of the backend and should be reviewed
during pilot hardening so schools can inspect classroom actions from the
browser, not only from the database.

## 18. Common Troubleshooting

### Dashboard Does Not Open

Check the server is running:

```bash
python3 -m backend.classmonitor.app --host 0.0.0.0 --port 1210
```

For HTTPS, include the cert and key:

```bash
python3 -m backend.classmonitor.app \
  --host 0.0.0.0 \
  --port 1210 \
  --cert-file certs/classmonitor-dev.crt \
  --key-file certs/classmonitor-dev.key
```

Check that the URL uses the right protocol:

```text
https://10.20.100.26:1210
```

### Student App Cannot Register

Check:

- server URL is correct
- backend is reachable from the student Mac
- HTTPS certificate is trusted
- registration token matches `CLASSMONITOR_REGISTRATION_TOKEN`
- firewall allows port `1210`

### Student Does Not Appear in the Teacher Grid

Check:

- device is registered
- device is approved
- device is assigned to the correct student
- student is in the teacher's selected class
- teacher has started the class session
- student app is running and heartbeating

### Thumbnail Is Blank

Check:

- Screen Recording permission is granted to `ClassMonitor Student.app`
- the app was restarted after permission changed
- the app is launched from the packaged `.app`, not only Terminal

When using `swift run`, macOS may attach Screen Recording permission to Terminal
instead of the student app.

### Teacher Broadcast Does Not Start

Check:

- teacher dashboard is opened over HTTPS
- browser has permission for screen sharing
- HTTPS certificate is trusted
- teacher selected a screen or window in the browser prompt

### Blank Screen Does Not Clear

Use **Unblank** from the teacher dashboard. If the client lost connection while
blanked, reconnect the client and send unblank again. During development,
closing the student app also removes the local overlay.

## 19. Pilot Checklist

Before using this with real students:

1. Replace demo passwords.
2. Use HTTPS with a trusted certificate.
3. Set `CLASSMONITOR_SESSION_SECRET`.
4. Set `CLASSMONITOR_REGISTRATION_TOKEN`.
5. Confirm roster import data.
6. Confirm device naming or device enrollment rules.
7. Build and sign the student app.
8. Build the installer package.
9. Deploy managed preferences through MDM.
10. Deploy managed login-item settings through MDM.
11. Prepare the Screen Recording approval workflow.
12. Test one student Mac end to end.
13. Test a small class group.
14. Review audit logs and offline behavior.
15. Confirm staff understand when monitoring is active.

## 20. Key Concept Summary

ClassMonitor does not target devices by IP address.

The model is:

```text
device UUID identifies the installed client
device assignment maps the Mac to a student
class memberships map students to classes
active class session decides which devices the teacher can control
```

This is why one student can belong to many classes while still using one laptop.
