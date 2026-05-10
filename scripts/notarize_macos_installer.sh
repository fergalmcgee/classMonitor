#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
PKG_PATH=""
KEYCHAIN_PROFILE=""
WAIT_FOR_RESULT="yes"
STAPLE_RESULT="yes"

usage() {
  cat <<'USAGE'
Usage: scripts/notarize_macos_installer.sh [options]

Options:
  --pkg PATH                 Signed installer package to submit.
  --keychain-profile NAME    notarytool keychain profile to use.
  --no-wait                  Submit without waiting for completion.
  --no-staple                Skip stapling after a successful notarization wait.
  -h, --help                 Show this help.
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --pkg)
      PKG_PATH="${2:-}"
      shift 2
      ;;
    --keychain-profile)
      KEYCHAIN_PROFILE="${2:-}"
      shift 2
      ;;
    --no-wait)
      WAIT_FOR_RESULT="no"
      shift
      ;;
    --no-staple)
      STAPLE_RESULT="no"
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

if ! command -v xcrun >/dev/null 2>&1; then
  echo "xcrun is required for notarization." >&2
  exit 1
fi

if [[ -z "$PKG_PATH" ]]; then
  latest_pkg="$(find "$DIST_DIR" -maxdepth 1 -type f -name '*.pkg' | sort | tail -n 1 || true)"
  PKG_PATH="$latest_pkg"
fi

if [[ -z "$PKG_PATH" || ! -f "$PKG_PATH" ]]; then
  echo "Signed installer package not found. Pass --pkg PATH." >&2
  exit 1
fi

if [[ -z "$KEYCHAIN_PROFILE" ]]; then
  echo "--keychain-profile is required. Create one with 'xcrun notarytool store-credentials <name>' first." >&2
  exit 1
fi

NOTARY_SUBMIT_ARGS=(
  notarytool
  submit "$PKG_PATH"
  --keychain-profile "$KEYCHAIN_PROFILE"
)

if [[ "$WAIT_FOR_RESULT" == "yes" ]]; then
  NOTARY_SUBMIT_ARGS+=(--wait)
fi

echo "Submitting installer for notarization:"
echo "$PKG_PATH"
xcrun "${NOTARY_SUBMIT_ARGS[@]}"

if [[ "$WAIT_FOR_RESULT" == "yes" && "$STAPLE_RESULT" == "yes" ]]; then
  echo "Stapling notarization ticket..."
  xcrun stapler staple "$PKG_PATH"

  if command -v spctl >/dev/null 2>&1; then
    echo "Verifying stapled installer with Gatekeeper..."
    spctl -a -vv -t install "$PKG_PATH"
  fi
fi

echo "Notarization step complete."
