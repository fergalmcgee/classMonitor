# macOS Student Client

The student client lives in `student-macos/` as a Swift Package executable. It
is intentionally small and direct for the MVP:

- SwiftUI status window
- Keychain-backed stable device identity
- registration with `POST /api/devices/register`
- heartbeat with `POST /api/devices/heartbeat`
- ScreenCaptureKit-first preview capture
- preview frame upload with `POST /api/devices/frame`
- command stream from `GET /api/devices/events`
- full-screen blank overlay through AppKit windows
- full-screen teacher broadcast frame viewer
- launch-at-login controls through ServiceManagement

## Running Locally

This section is for development on the build Mac. Students should not use
Terminal to install the app.

Start the backend first:

```bash
python3 scripts/seed_demo.py
python3 -m backend.classmonitor.app --host 127.0.0.1 --port 1210
```

Run the student app:

```bash
cd student-macos
swift run ClassMonitorStudent
```

Or package and launch a local app bundle from the repository root:

```bash
scripts/package_macos_client.sh --server-url https://10.20.100.26:1210
open "dist/ClassMonitor Student.app"
```

The packaged app is written to `dist/ClassMonitor Student.app`. The packaging
script uses the Swift release build, copies the executable into a standard macOS
bundle layout, installs `Info.plist`, stamps bundle metadata, and signs the app
when `codesign` is available. For local testing, the default is still an ad-hoc
signature. That ad-hoc build is only for testing on the build Mac and will
usually be blocked by Gatekeeper on a different Mac. For a pilot-oriented build,
supply your real bundle identifier and Developer ID Application certificate:

```bash
scripts/package_macos_client.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)"
```

To produce an installer package for manual installs or MDM upload:

```bash
scripts/build_macos_installer.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)" \
  --installer-signing-identity "Developer ID Installer: School Name (TEAMID1234)"
```

`--server-url` is the full backend address the student app should connect to. It
does not need to be a public DNS name. If your server is reached by IP, use the
IP-based URL instead, for example:

```bash
scripts/build_macos_installer.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://10.20.100.26:1210 \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)" \
  --installer-signing-identity "Developer ID Installer: School Name (TEAMID1234)"
```

For other Macs on the network, prefer `https://<ip>:<port>` and make sure the
certificate is trusted on the student devices.

For distribution to another Mac, do not stop at a copied `.app`. Build the
signed `.pkg`, notarize it, then staple the notarization ticket:

```bash
xcrun notarytool store-credentials classmonitor-notary
scripts/notarize_macos_installer.sh \
  --pkg dist/ClassMonitorStudent-0.1.0.pkg \
  --keychain-profile classmonitor-notary
```

## Student Install Experience

Students should receive one of these:

- a notarized `ClassMonitorStudent-<version>.pkg` to double-click
- an MDM-pushed install with no student action

Students should not run Terminal commands, copy `.app` bundles by hand, or
bypass Gatekeeper manually as part of the normal rollout.

The intended student flow is:

1. Double-click the signed, notarized `.pkg`.
2. Follow the standard macOS installer prompts.
3. Open `ClassMonitor Student` from Applications.
4. Approve Screen Recording when macOS asks.

If you need a pilot artifact for non-technical users, the `.pkg` is the only
artifact you should hand out.

The packaging script writes `Contents/Resources/ClassMonitorStudentConfig.json`
with the default backend URL. The app loads settings in this order:

1. forced managed preference
2. saved in-app server URL
3. bundled package config
4. `http://127.0.0.1:1210`

For LAN packages, use `https://10.20.100.26:1210` after trusting the development
certificate on the test Mac.

For LAN testing with a server at `10.20.100.26`, create and trust a development
certificate, then run the backend with TLS:

```bash
scripts/generate_dev_cert.sh 10.20.100.26
python3 -m backend.classmonitor.app \
  --host 0.0.0.0 \
  --port 1210 \
  --cert-file certs/classmonitor-dev.crt \
  --key-file certs/classmonitor-dev.key
```

Then build the client package:

```bash
scripts/package_macos_client.sh --server-url https://10.20.100.26:1210
```

In the app:

1. Confirm the server URL is `https://10.20.100.26:1210` for LAN testing, or `http://127.0.0.1:1210` for single-Mac local testing.
2. Click `Register Device`.
3. Copy the displayed device UUID.
4. Assign it to a student from the repository root:

```bash
python3 scripts/assign_device.py \
  --device-uuid <device-uuid> \
  --student-school-id S1001
```

5. Start `Year 8 Science` in the teacher dashboard.
6. Click `Start Client` in the student app.

## Current Capture Approach

The scaffold uses ScreenCaptureKit's screenshot API on macOS 14 and newer to
capture the main display at thumbnail size, then uploads a JPEG preview. It
falls back to `CGDisplayCreateImage` for local development if the ScreenCaptureKit
path is unavailable.

Before a pilot, replace or extend repeated screenshots with a streaming
ScreenCaptureKit pipeline for lower overhead under a full classroom load.

## Permission Notes

When launched through `swift run`, macOS may associate Screen Recording
permission with Terminal rather than the student client. If preview capture is
unavailable, grant Screen Recording permission to the launching terminal and
restart the app.

For app-bundle testing, launch `dist/ClassMonitor Student.app` and grant Screen
Recording permission to ClassMonitor Student. For deployment, use a stable
Developer ID signature so permissions remain attached across app updates and can
be handled through school-managed deployment.

The student app now shows Screen Recording status and includes a request button.
After changing Screen Recording permission in System Settings, restart the app so
macOS applies the new permission state.

## Gatekeeper Notes

If a build works on the Mac that created it but will not open on another Mac,
the usual cause is distribution security rather than app logic:

- ad-hoc signatures are for local testing only
- Developer ID builds should use hardened runtime and a secure timestamp
- the installer package should be notarized and stapled before you distribute it

Typical Gatekeeper symptoms are messages like `cannot be opened because Apple
cannot check it for malicious software` or `developer cannot be verified`.

For a one-off internal test, you can sometimes confirm the app is expected by
control-clicking the app and choosing `Open`. For student rollout, do not rely
on that workaround. Use a signed, notarized `.pkg` instead.

## Launch At Login

The student app includes development controls for launching the main app at
login:

- `Launch at login` status in the app window
- `Enable Login Launch`
- `Disable Login Launch`

This uses Apple's `ServiceManagement` main-app login item API and is intended for
local app-bundle testing. Run it from `dist/ClassMonitor Student.app`; `swift run`
is not representative for login-item behavior.

For a school deployment, prefer managed login items through MDM so startup is
enforced centrally and cannot depend on a student-controlled toggle.

## Managed Preferences

The client now honors forced managed preferences for:

- `serverURL`
- `registrationToken`

If MDM sets either of those values as managed, the app uses them ahead of any
saved local settings and disables that field in the UI. Template payloads live
under [deployment/macos](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/deployment/macos/README.md).

The same deployment folder also includes profile generation for:

- managed login-item approval through `com.apple.servicemanagement`
- Screen Recording PPPC setup through `com.apple.TCC.configuration-profile-policy`

Apple treats Screen Recording differently from ordinary allow/deny privacy
permissions. The generated PPPC profile lets a standard user approve Screen
Recording for the signed app, but it does not silently grant screen capture.
That keeps the rollout aligned with macOS privacy behavior and the transparent
classroom-use goal.

## Command Behavior

The client currently handles:

- `blank`: shows a full-screen overlay on every display
- `unblank`: removes the overlay
- `start_broadcast`: shows a full-screen teacher broadcast viewer and polls frames
- `stop_broadcast`: removes the overlay
