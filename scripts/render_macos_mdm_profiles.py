#!/usr/bin/env python3
"""Render macOS MDM profiles for ClassMonitor Student deployment."""

from __future__ import annotations

import argparse
import plistlib
import uuid
from pathlib import Path


def payload_base(identifier: str, display_name: str, organization: str) -> dict:
    return {
        "PayloadDisplayName": display_name,
        "PayloadIdentifier": identifier,
        "PayloadOrganization": organization,
        "PayloadRemovalDisallowed": False,
        "PayloadScope": "System",
        "PayloadType": "Configuration",
        "PayloadUUID": str(uuid.uuid4()).upper(),
        "PayloadVersion": 1,
    }


def default_code_requirement(bundle_id: str, team_id: str | None) -> str:
    if team_id:
        return (
            f'identifier "{bundle_id}" and anchor apple generic and '
            f'certificate leaf[subject.OU] = "{team_id}"'
        )
    return f'identifier "{bundle_id}"'


def write_plist(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        plistlib.dump(value, handle, sort_keys=False)


def managed_preferences_profile(
    *,
    bundle_id: str,
    organization: str,
    profile_identifier: str,
    server_url: str,
    registration_token: str,
) -> dict:
    profile = payload_base(
        f"{profile_identifier}.managed-preferences",
        "ClassMonitor Student Managed Preferences",
        organization,
    )
    profile["PayloadContent"] = [
        {
            "PayloadDisplayName": "ClassMonitor Student Preferences",
            "PayloadEnabled": True,
            "PayloadIdentifier": f"{profile_identifier}.managed-preferences.payload",
            "PayloadType": "com.apple.ManagedClient.preferences",
            "PayloadUUID": str(uuid.uuid4()).upper(),
            "PayloadVersion": 1,
            "PayloadContent": {
                bundle_id: {
                    "Forced": [
                        {
                            "mcx_preference_settings": {
                                "serverURL": server_url,
                                "registrationToken": registration_token,
                            }
                        }
                    ]
                }
            },
        }
    ]
    return profile


def managed_login_item_profile(
    *,
    bundle_id: str,
    organization: str,
    profile_identifier: str,
    team_id: str | None,
) -> dict:
    rule = {
        "RuleType": "BundleIdentifier",
        "RuleValue": bundle_id,
        "Comment": "Allow and lock ClassMonitor Student as a managed login item.",
    }
    if team_id:
        rule["TeamIdentifier"] = team_id

    profile = payload_base(
        f"{profile_identifier}.managed-login-item",
        "ClassMonitor Student Managed Login Item",
        organization,
    )
    profile["PayloadContent"] = [
        {
            "PayloadDisplayName": "ClassMonitor Student Login Item",
            "PayloadEnabled": True,
            "PayloadIdentifier": f"{profile_identifier}.managed-login-item.payload",
            "PayloadType": "com.apple.servicemanagement",
            "PayloadUUID": str(uuid.uuid4()).upper(),
            "PayloadVersion": 1,
            "Rules": [rule],
        }
    ]
    return profile


def pppc_screen_recording_profile(
    *,
    bundle_id: str,
    organization: str,
    profile_identifier: str,
    code_requirement: str,
) -> dict:
    profile = payload_base(
        f"{profile_identifier}.pppc-screen-recording",
        "ClassMonitor Student Screen Recording",
        organization,
    )
    profile["PayloadContent"] = [
        {
            "PayloadDisplayName": "ClassMonitor Student Screen Recording",
            "PayloadIdentifier": f"{profile_identifier}.pppc-screen-recording.payload",
            "PayloadType": "com.apple.TCC.configuration-profile-policy",
            "PayloadUUID": str(uuid.uuid4()).upper(),
            "PayloadVersion": 1,
            "Services": {
                "ScreenCapture": [
                    {
                        "Authorization": "AllowStandardUserToSetSystemService",
                        "CodeRequirement": code_requirement,
                        "Comment": (
                            "Allow a standard user to grant Screen Recording "
                            "to ClassMonitor Student. macOS does not allow PPPC "
                            "profiles to silently grant ScreenCapture access."
                        ),
                        "Identifier": bundle_id,
                        "IdentifierType": "bundleID",
                        "StaticCode": False,
                    }
                ]
            },
        }
    ]
    return profile


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render MDM profiles for ClassMonitor Student."
    )
    parser.add_argument("--bundle-id", default="edu.example.classmonitor.student")
    parser.add_argument("--team-id", default="")
    parser.add_argument("--organization", default="ClassMonitor")
    parser.add_argument("--profile-identifier", default="edu.example.classmonitor.student")
    parser.add_argument("--server-url", default="https://classmonitor.schoolname.edu")
    parser.add_argument("--registration-token", default="REPLACE_WITH_DEPLOYMENT_TOKEN")
    parser.add_argument("--code-requirement", default="")
    parser.add_argument("--output-dir", default="dist/mdm")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output_dir)
    team_id = args.team_id.strip() or None
    code_requirement = args.code_requirement.strip() or default_code_requirement(
        args.bundle_id, team_id
    )

    profiles = {
        "ClassMonitorStudent-managed-preferences.mobileconfig": managed_preferences_profile(
            bundle_id=args.bundle_id,
            organization=args.organization,
            profile_identifier=args.profile_identifier,
            server_url=args.server_url,
            registration_token=args.registration_token,
        ),
        "ClassMonitorStudent-managed-login-item.mobileconfig": managed_login_item_profile(
            bundle_id=args.bundle_id,
            organization=args.organization,
            profile_identifier=args.profile_identifier,
            team_id=team_id,
        ),
        "ClassMonitorStudent-pppc-screen-recording.mobileconfig": pppc_screen_recording_profile(
            bundle_id=args.bundle_id,
            organization=args.organization,
            profile_identifier=args.profile_identifier,
            code_requirement=code_requirement,
        ),
    }

    for filename, profile in profiles.items():
        path = output_dir / filename
        write_plist(path, profile)
        print(path)


if __name__ == "__main__":
    main()
