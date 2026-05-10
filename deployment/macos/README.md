# macOS Deployment Path

This folder turns the local `swift run` prototype into a deployment-shaped path
for school-managed Macs.

What is included here:

- a signed-app packaging flow through `scripts/package_macos_client.sh`
- an installer package flow through `scripts/build_macos_installer.sh`
- a profile renderer through `scripts/render_macos_mdm_profiles.py`
- managed-preference, managed-login-item, and PPPC Screen Recording templates

## 1. Build a Deployment App Bundle

For local testing, ad-hoc signing is still fine:

```bash
scripts/package_macos_client.sh \
  --server-url https://10.20.100.26:1210
```

Ad-hoc builds are expected to be blocked by Gatekeeper on another Mac. Use them
only on the machine that built the app.

For a school pilot, use your real bundle identifier and Developer ID
Application certificate:

```bash
scripts/package_macos_client.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)"
```

That produces:

```text
dist/ClassMonitor Student.app
```

The package script stamps the chosen bundle identifier, version, and build
number into the app bundle so the same script can be used for local testing and
for a real signed deployment build.

## 2. Build an Installer Package

Wrap the signed `.app` in a `.pkg` that installs into `/Applications`:

```bash
scripts/build_macos_installer.sh \
  --bundle-id edu.schoolname.classmonitor.student \
  --app-version 0.1.0 \
  --build-number 1 \
  --server-url https://classmonitor.schoolname.edu \
  --signing-identity "Developer ID Application: School Name (TEAMID1234)" \
  --installer-signing-identity "Developer ID Installer: School Name (TEAMID1234)"
```

That produces:

```text
dist/ClassMonitorStudent-0.1.0.pkg
```

The installer script is the best handoff artifact for:

- manual test installs
- MDM package uploads
- notarization prep

If the goal is "double-clicks cleanly on another Mac", the `.pkg` is the right
artifact to notarize and distribute.

Student devices should never need Terminal for installation. The command-line
steps in this repo are for the admin or release machine only. The student-facing
artifact is the notarized `.pkg`, or an MDM-pushed install with no student
interaction beyond normal macOS prompts.

## 3. Managed Preferences

The student app now honors **forced** managed preferences for these keys:

- `serverURL`
- `registrationToken`

If either value is forced by MDM, the app uses it ahead of anything typed in the
window and disables that field in the UI.

Use one of these templates:

- [edu.example.classmonitor.student.plist](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/deployment/macos/templates/edu.example.classmonitor.student.plist)
- [ClassMonitorStudent-managed-preferences.mobileconfig.template.plist](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/deployment/macos/templates/ClassMonitorStudent-managed-preferences.mobileconfig.template.plist)
- [ClassMonitorStudent-managed-login-item.mobileconfig.template.plist](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/deployment/macos/templates/ClassMonitorStudent-managed-login-item.mobileconfig.template.plist)
- [ClassMonitorStudent-pppc-screen-recording.mobileconfig.template.plist](/Users/fergal.mcgee/Documents/Projects/ClassMonitor/deployment/macos/templates/ClassMonitorStudent-pppc-screen-recording.mobileconfig.template.plist)

Typical MDM approaches:

- **Custom Settings payload** using the app-domain plist
- **Configuration Profile** using the example mobileconfig

Example values:

```plist
<key>serverURL</key>
<string>https://classmonitor.schoolname.edu</string>
<key>registrationToken</key>
<string>REPLACE_WITH_DEPLOYMENT_TOKEN</string>
```

## 4. Render MDM Profiles

Use the renderer once your final bundle identifier, server URL, and signing team
ID are known:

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

This writes:

```text
dist/mdm/ClassMonitorStudent-managed-preferences.mobileconfig
dist/mdm/ClassMonitorStudent-managed-login-item.mobileconfig
dist/mdm/ClassMonitorStudent-pppc-screen-recording.mobileconfig
```

The generated PPPC profile uses the `ScreenCapture` service with
`AllowStandardUserToSetSystemService`. Apple documents ScreenCapture as a
service whose access cannot be silently granted by a profile. This profile makes
it possible for a standard user to approve the signed app in Privacy & Security,
but it does not secretly turn screen capture on.

For the final pilot, verify the code requirement against the signed app:

```bash
codesign -dr - "dist/ClassMonitor Student.app"
```

If your MDM requires the exact designated requirement, pass it with:

```bash
scripts/render_macos_mdm_profiles.py \
  --bundle-id edu.schoolname.classmonitor.student \
  --code-requirement 'identifier "edu.schoolname.classmonitor.student" and anchor apple generic and certificate leaf[subject.OU] = "TEAMID1234"'
```

## 5. MDM Rollout Checklist

For a small pilot, this is the order I’d use:

1. Build a real signed app bundle.
2. Build a signed installer package.
3. Render MDM profiles for the final bundle ID and team ID.
4. Upload the installer to MDM.
5. Push a managed preference payload with `serverURL` and `registrationToken`.
6. Push a managed login-item payload for the installed app.
7. Push the PPPC Screen Recording profile.
8. Push a trusted TLS certificate if you are using an internal CA.
9. Verify device naming conventions if you plan to auto-assign by `device_name`.

The MDM payloads depend on the exact signed bundle identifier and code
requirement of the production app, so they should be created after signing is
finalized rather than copied from an early prototype.

## 6. Notarization Notes

This repo does not attempt notarization automatically during packaging because
it requires Apple credentials that should stay outside source control. The
intended flow is:

1. build the signed `.app`
2. build the signed `.pkg`
3. submit the installer to Apple notarization
4. staple the notarization ticket

Store notarization credentials in the local keychain once:

```bash
xcrun notarytool store-credentials classmonitor-notary
```

Then submit and staple with the helper script:

```bash
scripts/notarize_macos_installer.sh \
  --pkg dist/ClassMonitorStudent-0.1.0.pkg \
  --keychain-profile classmonitor-notary
```

Equivalent manual shape:

```bash
xcrun notarytool submit dist/ClassMonitorStudent-0.1.0.pkg --wait
xcrun stapler staple dist/ClassMonitorStudent-0.1.0.pkg
```

Keep notarization credentials in the macOS keychain or your CI secret store, not
in repository scripts.
