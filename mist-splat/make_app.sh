#!/usr/bin/env bash
# Build "Mist Splat Viewer.app": a double-clickable launcher that asks which splat
# folder to open and starts the interactive viewer in your browser.
#
# The repo path is baked in at build time, so the app works from anywhere — it is
# installed into ~/Applications (launch it from Spotlight, or drag it to the Dock)
# and also left at the repo root. Re-run this script if the repo ever moves:
#   mist-splat/make_app.sh
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="Mist Splat Viewer.app"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cat > "$TMP/launcher.applescript" <<'EOF'
on run
  set repo to "__REPO__"
  set runsDir to repo & "/.context/mist-runs"
  try
    set defaultLoc to (POSIX file runsDir) as alias
  on error
    set defaultLoc to (POSIX file repo) as alias
  end try
  -- Without this, AppleScript's default 2-minute event timeout silently kills the
  -- dialog if the user takes their time picking a folder.
  with timeout of 86400 seconds
    set chosen to choose folder with prompt "Pick a run folder, or its splats / splats_cut subfolder:" default location defaultLoc
  end timeout
  set py to repo & "/.context/ml-sharp/.venv/bin/python"
  set viewerPy to repo & "/mist-splat/view_splats.py"
  -- -u: unbuffered, so /tmp/mist-viewer.log fills while the server runs, not at exit.
  do shell script "nohup " & quoted form of py & " -u " & quoted form of viewerPy & " " & quoted form of (POSIX path of chosen) & " --auto-quit > /tmp/mist-viewer.log 2>&1 &"
end run
EOF
sed -i '' "s|__REPO__|$REPO|" "$TMP/launcher.applescript"

rm -rf "$REPO/$APP_NAME"
osacompile -o "$REPO/$APP_NAME" "$TMP/launcher.applescript"

mkdir -p "$HOME/Applications"
rm -rf "$HOME/Applications/$APP_NAME"
cp -R "$REPO/$APP_NAME" "$HOME/Applications/$APP_NAME"

echo "built:     $REPO/$APP_NAME"
echo "installed: $HOME/Applications/$APP_NAME"
echo "open it from Spotlight (type 'Mist Splat Viewer') or drag it to the Dock."
