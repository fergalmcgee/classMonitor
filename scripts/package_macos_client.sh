#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLIENT_DIR="$ROOT_DIR/student-macos"
DIST_DIR="$ROOT_DIR/dist"
APP_NAME="ClassMonitor Student"
APP_DIR="$DIST_DIR/$APP_NAME.app"
CONTENTS_DIR="$APP_DIR/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"
EXECUTABLE_NAME="ClassMonitorStudent"
BUNDLE_ID="edu.example.classmonitor.student"
APP_VERSION="0.1.0"
BUILD_NUMBER="1"
SERVER_URL="http://127.0.0.1:1210"
REGISTRATION_TOKEN=""
SIGNING_IDENTITY="-"
ENTITLEMENTS_PATH=""
ENABLE_HARDENED_RUNTIME="auto"
ENABLE_TIMESTAMP="auto"

usage() {
  cat <<'USAGE'
Usage: scripts/package_macos_client.sh [options]

Options:
  --bundle-id ID             macOS bundle identifier for the packaged app.
  --app-version VERSION      CFBundleShortVersionString value.
  --build-number NUMBER      CFBundleVersion value.
  --output-dir PATH          Output directory for the packaged app bundle.
  --server-url URL            Default backend URL for packaged clients.
  --registration-token TOKEN  Optional device registration token.
  --signing-identity NAME     codesign identity. Use - for ad-hoc signing.
  --entitlements PATH         Optional entitlements plist passed to codesign.
  --hardened-runtime          Enable hardened runtime for Developer ID signing.
  --no-hardened-runtime       Disable hardened runtime even for real signing.
  --timestamp                 Request a secure signing timestamp.
  --no-timestamp              Disable secure timestamping.
  --skip-sign                 Skip codesign entirely.
  -h, --help                  Show this help.
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --bundle-id)
      BUNDLE_ID="${2:-}"
      shift 2
      ;;
    --app-version)
      APP_VERSION="${2:-}"
      shift 2
      ;;
    --build-number)
      BUILD_NUMBER="${2:-}"
      shift 2
      ;;
    --output-dir)
      DIST_DIR="${2:-}"
      shift 2
      ;;
    --server-url)
      SERVER_URL="${2:-}"
      shift 2
      ;;
    --registration-token)
      REGISTRATION_TOKEN="${2:-}"
      shift 2
      ;;
    --signing-identity)
      SIGNING_IDENTITY="${2:-}"
      shift 2
      ;;
    --entitlements)
      ENTITLEMENTS_PATH="${2:-}"
      shift 2
      ;;
    --hardened-runtime)
      ENABLE_HARDENED_RUNTIME="yes"
      shift
      ;;
    --no-hardened-runtime)
      ENABLE_HARDENED_RUNTIME="no"
      shift
      ;;
    --timestamp)
      ENABLE_TIMESTAMP="yes"
      shift
      ;;
    --no-timestamp)
      ENABLE_TIMESTAMP="no"
      shift
      ;;
    --skip-sign)
      SIGNING_IDENTITY=""
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ -z "$SERVER_URL" ]]; then
  echo "--server-url cannot be empty" >&2
  exit 1
fi

if [[ -z "$BUNDLE_ID" || -z "$APP_VERSION" || -z "$BUILD_NUMBER" ]]; then
  echo "Bundle identifier, app version, and build number must be non-empty" >&2
  exit 1
fi

if [[ -n "$ENTITLEMENTS_PATH" && ! -f "$ENTITLEMENTS_PATH" ]]; then
  echo "Entitlements file not found: $ENTITLEMENTS_PATH" >&2
  exit 1
fi

APP_DIR="$DIST_DIR/$APP_NAME.app"
CONTENTS_DIR="$APP_DIR/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"

mkdir -p "$DIST_DIR"

echo "Building $EXECUTABLE_NAME release binary..."
swift build \
  --package-path "$CLIENT_DIR" \
  -c release \
  --product "$EXECUTABLE_NAME"

BIN_DIR="$(swift build --package-path "$CLIENT_DIR" -c release --show-bin-path)"
BIN_PATH="$BIN_DIR/$EXECUTABLE_NAME"

if [[ ! -x "$BIN_PATH" ]]; then
  echo "Build output not found: $BIN_PATH" >&2
  exit 1
fi

rm -rf "$APP_DIR"
mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

cp "$BIN_PATH" "$MACOS_DIR/$EXECUTABLE_NAME"
cp "$CLIENT_DIR/Packaging/Info.plist" "$CONTENTS_DIR/Info.plist"
printf "APPL????" > "$CONTENTS_DIR/PkgInfo"
INFO_PLIST_PATH="$CONTENTS_DIR/Info.plist"
INFO_PLIST_PATH="$INFO_PLIST_PATH" \
BUNDLE_ID="$BUNDLE_ID" \
APP_NAME="$APP_NAME" \
EXECUTABLE_NAME="$EXECUTABLE_NAME" \
APP_VERSION="$APP_VERSION" \
BUILD_NUMBER="$BUILD_NUMBER" \
python3 - <<'PY'
import os
import plistlib
from pathlib import Path

path = Path(os.environ["INFO_PLIST_PATH"])
with path.open("rb") as handle:
    info = plistlib.load(handle)

info["CFBundleDisplayName"] = os.environ["APP_NAME"]
info["CFBundleExecutable"] = os.environ["EXECUTABLE_NAME"]
info["CFBundleIdentifier"] = os.environ["BUNDLE_ID"]
info["CFBundleName"] = os.environ["APP_NAME"]
info["CFBundleShortVersionString"] = os.environ["APP_VERSION"]
info["CFBundleVersion"] = os.environ["BUILD_NUMBER"]

with path.open("wb") as handle:
    plistlib.dump(info, handle)
PY
CONFIG_PATH="$RESOURCES_DIR/ClassMonitorStudentConfig.json"
SERVER_URL="$SERVER_URL" REGISTRATION_TOKEN="$REGISTRATION_TOKEN" python3 - <<'PY' > "$CONFIG_PATH"
import json
import os

print(json.dumps({
    "serverURL": os.environ["SERVER_URL"],
    "registrationToken": os.environ["REGISTRATION_TOKEN"],
}, indent=2))
PY

if [[ -n "$SIGNING_IDENTITY" ]] && command -v codesign >/dev/null 2>&1; then
  if [[ "$SIGNING_IDENTITY" == "-" ]]; then
    echo "Applying ad-hoc signature..."
    SHOULD_ENABLE_HARDENED_RUNTIME="no"
    SHOULD_ENABLE_TIMESTAMP="no"
  else
    echo "Signing app bundle with identity: $SIGNING_IDENTITY"
    SHOULD_ENABLE_HARDENED_RUNTIME="$ENABLE_HARDENED_RUNTIME"
    SHOULD_ENABLE_TIMESTAMP="$ENABLE_TIMESTAMP"
    if [[ "$SHOULD_ENABLE_HARDENED_RUNTIME" == "auto" ]]; then
      SHOULD_ENABLE_HARDENED_RUNTIME="yes"
    fi
    if [[ "$SHOULD_ENABLE_TIMESTAMP" == "auto" ]]; then
      SHOULD_ENABLE_TIMESTAMP="yes"
    fi
  fi

  CODESIGN_ARGS=(
    --force
    --sign "$SIGNING_IDENTITY"
  )

  if [[ "$SHOULD_ENABLE_HARDENED_RUNTIME" == "yes" ]]; then
    CODESIGN_ARGS+=(--options runtime)
  fi

  if [[ "$SHOULD_ENABLE_TIMESTAMP" == "yes" ]]; then
    CODESIGN_ARGS+=(--timestamp)
  fi

  if [[ -n "$ENTITLEMENTS_PATH" ]]; then
    CODESIGN_ARGS+=(--entitlements "$ENTITLEMENTS_PATH")
  fi

  codesign "${CODESIGN_ARGS[@]}" "$APP_DIR" >/dev/null
  codesign --verify --deep --strict --verbose=2 "$APP_DIR" >/dev/null
elif [[ -n "$SIGNING_IDENTITY" ]]; then
  echo "codesign not found; leaving app unsigned"
else
  echo "Skipping codesign"
fi

echo "Packaged app:"
echo "$APP_DIR"
echo "Bundle identifier:"
echo "$BUNDLE_ID"
echo "Version:"
echo "$APP_VERSION ($BUILD_NUMBER)"
echo "Server URL:"
echo "$SERVER_URL"

if [[ "$SIGNING_IDENTITY" == "-" ]]; then
  echo "Security note:"
  echo "This ad-hoc build is for local testing only and will usually be blocked by Gatekeeper on another Mac."
elif [[ -n "$SIGNING_IDENTITY" ]]; then
  echo "Security note:"
  echo "Developer ID signing is applied. For another Mac, distribute a signed .pkg and notarize + staple it before installation."
fi
