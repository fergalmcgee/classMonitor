# Windows Server Backend Guide

This guide explains how to run the **ClassMonitor backend and browser dashboard
on Windows Server**.

The current architecture supports this well because the backend is:

- Python-based
- SQLite-backed
- browser-delivered for teachers and admins
- not dependent on macOS APIs

Only the **student client** is currently macOS-specific.

## 1. Deployment Levels

There are really two Windows deployment levels for this project.

### Small Pilot

Use this when you want to test with a teacher or a small class quickly:

- Windows Server host
- Python backend directly on the server
- SQLite database
- HTTPS if teachers will use broadcast
- startup scheduled task

This is the best fit for a first real pilot.

### Larger Rollout

Use this when the system is becoming an actual school service:

- Windows Server host
- stable DNS name
- trusted TLS certificate
- reverse proxy or formal service host
- server database such as PostgreSQL
- backup/restore process
- Windows event/log monitoring

The current repo supports the **small pilot** shape directly and points toward
the larger rollout shape.

## 2. What Runs on Windows

Windows Server can host:

- the backend API
- the teacher/admin dashboard
- the SQLite database for MVP use
- HTTPS termination inside the Python server for testing, or behind a Windows
  reverse proxy for a more polished deployment

Windows Server does **not** currently run:

- the native student client
- macOS packaging or MDM deployment tooling

## 3. Recommended Windows Production Shape

If I were putting this into a real school pilot on Windows, I would recommend:

1. **Backend host**
   - Windows Server machine with a stable LAN IP or DNS name

2. **Run model**
   - Python backend started by scheduled task at boot for MVP
   - move to a dedicated service wrapper or reverse-proxy-backed service later

3. **TLS**
   - trusted certificate
   - DNS name preferred over raw IP for teacher/browser use

4. **Database**
   - SQLite for small pilot
   - PostgreSQL for larger rollout

5. **Teacher/admin access**
   - browser-based
   - HTTPS only once teachers are using broadcast

6. **Operational basics**
   - Windows Firewall rule for `1210`
   - documented restart procedure
   - backup plan for the database
   - monitoring/log review

## 4. Recommended MVP Shape on Windows

For the MVP, the simplest path is:

1. install Python 3.11 or newer
2. copy the ClassMonitor repository onto the server
3. seed or import roster data
4. run the backend with PowerShell
5. optionally register it as a startup scheduled task

For a larger school rollout, the next upgrade would be moving from SQLite to a
server database such as PostgreSQL.

## 5. Install Python

Install Python 3.11 or newer on the Windows Server.

Confirm it works:

```powershell
py -3 --version
```

If `py` is unavailable, you can use a full `python.exe` path in the helper
scripts.

## 6. Put the Project on the Server

Copy the repository to a stable path, for example:

```text
C:\ClassMonitor
```

Examples in this guide assume the project lives there.

## 7. Seed Demo Data

Open PowerShell in the repository root and run:

```powershell
.\scripts\windows\Seed-ClassMonitorDemo.ps1
```

This creates the SQLite database and demo users.

Default demo accounts:

```text
Admin:   admin@example.edu / adminpass
Teacher: teacher@example.edu / teacherpass
```

## 8. Start the Backend

For HTTP on the local server:

```powershell
.\scripts\windows\Start-ClassMonitorBackend.ps1
```

That starts the backend on:

```text
http://0.0.0.0:1210
```

If the server firewall is open, users can browse to:

```text
http://<server-ip>:1210
```

Example:

```text
http://10.20.100.26:1210
```

## 9. Start the Backend With HTTPS

If you already have a certificate and key in PEM format:

```powershell
.\scripts\windows\Start-ClassMonitorBackend.ps1 `
  -BindHost 0.0.0.0 `
  -Port 1210 `
  -CertFile C:\ClassMonitor\certs\classmonitor.crt `
  -KeyFile C:\ClassMonitor\certs\classmonitor.key
```

The backend then serves:

```text
https://<server-ip>:1210
```

This is especially important if teachers will use browser broadcast from another
machine, because browser screen sharing typically requires HTTPS.

For a school pilot, prefer a DNS name and trusted certificate, for example:

```text
https://classmonitor.schoolname.edu
```

Raw IP HTTPS is acceptable for an internal pilot, but a real certificate on a
real name is cleaner for staff browsers and device trust.

## 10. Set Security Secrets

Before a real pilot, set:

- `CLASSMONITOR_SESSION_SECRET`
- `CLASSMONITOR_REGISTRATION_TOKEN`

Example:

```powershell
.\scripts\windows\Start-ClassMonitorBackend.ps1 `
  -SessionSecret "replace-with-a-long-random-secret" `
  -RegistrationToken "replace-with-a-device-registration-token"
```

You can also set them at the machine level in Windows and then run the script
without passing them each time.

## 11. Import Rosters on Windows

Use the PowerShell wrapper:

```powershell
.\scripts\windows\Import-ClassMonitorRoster.ps1 `
  -TeachersCsv .\examples\teachers.csv `
  -StudentsCsv .\examples\students.csv `
  -MembershipsCsv .\examples\class_memberships.csv `
  -DevicesCsv .\examples\device_enrollments.csv
```

Or use the admin dashboard browser import once the server is running.

## 12. Open the Dashboard

Teachers and admins use a browser. They do not need Python on their own
machines.

Open:

```text
http://<server-ip>:1210
```

or with HTTPS:

```text
https://<server-ip>:1210
```

If you move to a DNS name, teachers and admins should use that DNS name
consistently instead of mixing hostnames and IP addresses.

## 13. Open the Firewall Port

If the dashboard cannot be reached from other machines, open TCP port `1210` in
Windows Defender Firewall.

Example command:

```powershell
New-NetFirewallRule `
  -DisplayName "ClassMonitor Backend 1210" `
  -Direction Inbound `
  -Protocol TCP `
  -LocalPort 1210 `
  -Action Allow
```

## 14. Run at Server Startup

The easiest built-in Windows option is a scheduled task that starts at boot.

Register it:

```powershell
.\scripts\windows\Register-ClassMonitorStartupTask.ps1 `
  -TaskName "ClassMonitorBackend" `
  -BindHost 0.0.0.0 `
  -Port 1210 `
  -DbPath C:\ClassMonitor\data\classmonitor.sqlite3 `
  -SessionSecret "replace-with-a-long-random-secret" `
  -RegistrationToken "replace-with-a-device-registration-token"
```

This creates a startup task that runs the backend through the PowerShell wrapper.

For environments that require a true Windows service, you can later swap this
for a service wrapper such as NSSM or a dedicated service host. The scheduled
task approach is the lowest-friction built-in option for the MVP.

## 15. Suggested Windows Pilot Layout

Example folder layout:

```text
C:\ClassMonitor\
  backend\
  certs\
  data\
  docs\
  examples\
  scripts\
  teacher-dashboard\
```

Suggested operational choices:

- keep the SQLite database under `C:\ClassMonitor\data\`
- keep certificates under `C:\ClassMonitor\certs\`
- keep the repo in a path without spaces if possible
- use HTTPS for teacher use across the network
- prefer browser CSV import for admin users once the server is up

## 16. Reverse Proxy Option

For the MVP, serving HTTPS directly from the Python process is acceptable.

For a more polished Windows deployment, you may prefer:

- IIS with reverse proxy to `http://127.0.0.1:1210`
- another internal reverse proxy

That gives you:

- central TLS certificate handling
- cleaner DNS/HTTPS setup
- simpler certificate renewal
- better separation between the public listener and the Python app

Recommended shape:

```text
teachers/admins -> https://classmonitor.schoolname.edu
reverse proxy on Windows Server -> http://127.0.0.1:1210
ClassMonitor backend -> SQLite or PostgreSQL
```

If you use a reverse proxy, keep the Python backend bound to localhost unless
student devices need to reach it directly without the proxy.

## 17. Database Recommendation

For a **small pilot**, SQLite is still reasonable:

- simple setup
- one file to back up
- already supported by the project

For a **larger deployment**, SQLite becomes less attractive because:

- it is file-based
- backup/restore coordination matters more
- concurrent write pressure grows
- operational visibility is limited compared with a server database

The recommended upgrade path is PostgreSQL.

That is not implemented in this repo yet, but it is the right next step once
the backend is serving more than a modest pilot.

## 18. Backups and Restore

For the SQLite-backed MVP, the critical file is:

```text
C:\ClassMonitor\data\classmonitor.sqlite3
```

Minimum backup recommendations:

1. schedule regular copies of the database file
2. keep at least one daily backup
3. keep the roster CSV source files used for imports
4. keep a copy of TLS cert/key material where appropriate
5. document how to restore the database onto a fresh server

For restore testing, a simple validation loop is:

1. stop the backend
2. replace the database file with the backup copy
3. start the backend
4. confirm admin login, classes, and devices still appear

If the school moves beyond the MVP, database backups should become part of the
standard server backup policy rather than a manual file-copy habit.

## 19. Logging and Monitoring

For Windows hosting, I recommend watching these things at minimum:

- whether the scheduled task is still running
- whether port `1210` is listening
- whether the dashboard loads over HTTP/S
- whether the database file is still being updated
- whether teachers report delayed thumbnails or dropped devices

ClassMonitor already stores audit information in the application database.
Operationally, you should also capture:

- backend stdout/stderr logs if possible
- Windows Task Scheduler history for startup failures
- certificate expiry dates
- available disk space on the server

## 20. Operational Checklist

For a real Windows-backed pilot, I would use this checklist:

1. Put the repo in a stable path such as `C:\ClassMonitor`.
2. Install Python 3.11+.
3. Seed demo data or import real rosters.
4. Set `CLASSMONITOR_SESSION_SECRET`.
5. Set `CLASSMONITOR_REGISTRATION_TOKEN`.
6. Open firewall port `1210`.
7. Configure HTTPS.
8. Start the backend manually once and test the dashboard.
9. Register the startup scheduled task.
10. Reboot the server and confirm the backend comes back.
11. Confirm teacher login from another machine.
12. Confirm student device registration from another machine.
13. Test teacher broadcast over HTTPS.
14. Confirm a backup of the SQLite database exists.

## 21. What Still Needs Attention for a Bigger Windows Rollout

Windows Server is a strong backend host for this architecture, but for a larger
deployment I would still plan these upgrades:

1. move from SQLite to PostgreSQL
2. use a trusted certificate and stable DNS name
3. replace demo passwords and secrets
4. formalize backup and restore for the database
5. decide whether to run directly in Python or behind a reverse proxy
6. add Windows-specific monitoring and log collection

## 22. Summary

Yes: the backend is meant to be able to run on Windows Server.

The core pieces are already cross-platform:

- Python backend
- SQLite storage
- web teacher/admin dashboard
- class/session/device/auth model

What I added for Windows support in this repo:

- PowerShell backend start script
- PowerShell demo-seed script
- PowerShell roster-import script
- PowerShell startup-task registration script
- this Windows Server guide
