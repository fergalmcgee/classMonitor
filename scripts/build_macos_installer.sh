#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
APP_NAME="ClassMonitor Student"
BUNDLE_ID="edu.example.classmonitor.student"
APP_VERSION="0.1.0"
BUILD_NUMBER="1"
SERVER_URL="http://127.0.0.1:1210"
REGISTRATION_TOKEN=""
APP_SIGNING_IDENTITY="-"
INSTALLER_SIGNING_IDENTITY=""
INSTALL_LOCATION="/Applications"
PACKAGE_SCRIPT="$ROOT_DIR/scripts/package_macos_client.sh"

usage() {
  cat <<'USAGE'
Usage: scripts/build_macos_installer.sh [options]

Options:
  --bundle-id ID                   macOS bundle identifier for the app.
  --app-version VERSION            Version for the app bundle and installer.
  --build-number NUMBER            Build number for the app bundle.
  --output-dir PATH                Output directory for the app bundle and pkg.
  --server-url URL                 Default backend URL for packaged clients.
  --registration-token TOKEN       Optional device registration token.
  --signing-identity NAME          codesign identity for the app bundle.
  --skip-sign                      Skip app bundle signing.
  --installer-signing-identity ID  pkgbuild signing identity for the .pkg.
  --install-location PATH          Install location inside the pkg.
  -h, --help                       Show this help.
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
      APP_SIGNING_IDENTITY="${2:-}"
      shift 2
      ;;
    --skip-sign)
      APP_SIGNING_IDENTITY=""
      shift
      ;;
    --installer-signing-identity)
      INSTALLER_SIGNING_IDENTITY="${2:-}"
      shift 2
      ;;
    --install-location)
      INSTALL_LOCATION="${2:-}"
      shift 2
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

if ! command -v pkgbuild >/dev/null 2>&1; then
  echo "pkgbuild is required to create a macOS installer package." >&2
  exit 1
fi

mkdir -p "$DIST_DIR"

PACKAGE_ARGS=(
  --bundle-id "$BUNDLE_ID"
  --app-version "$APP_VERSION"
  --build-number "$BUILD_NUMBER"
  --output-dir "$DIST_DIR"
  --server-url "$SERVER_URL"
  --registration-token "$REGISTRATION_TOKEN"
)

if [[ -n "$APP_SIGNING_IDENTITY" ]]; then
  PACKAGE_ARGS+=(--signing-identity "$APP_SIGNING_IDENTITY")
else
  PACKAGE_ARGS+=(--skip-sign)
fi

"$PACKAGE_SCRIPT" "${PACKAGE_ARGS[@]}"

APP_DIR="$DIST_DIR/$APP_NAME.app"
PKG_NAME="ClassMonitorStudent-${APP_VERSION}.pkg"
PKG_PATH="$DIST_DIR/$PKG_NAME"

PKGBUILD_ARGS=(
  --component "$APP_DIR"
  --install-location "$INSTALL_LOCATION"
  --identifier "$BUNDLE_ID"
  --version "$APP_VERSION"
)

if [[ -n "$INSTALLER_SIGNING_IDENTITY" ]]; then
  PKGBUILD_ARGS+=(--sign "$INSTALLER_SIGNING_IDENTITY")
fi

pkgbuild "${PKGBUILD_ARGS[@]}" "$PKG_PATH" >/dev/null

echo "Installer package:"
echo "$PKG_PATH"
echo "Install location:"
echo "$INSTALL_LOCATION"

if [[ -n "$INSTALLER_SIGNING_IDENTITY" ]]; then
  echo "Security note:"
  echo "Installer signing is applied. Notarize and staple this .pkg before distributing it to another Mac."
else
  echo "Security note:"
  echo "This installer is not signed with a Developer ID Installer identity, so Gatekeeper may still block it on another Mac."
fi
