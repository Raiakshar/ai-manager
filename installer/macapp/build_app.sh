#!/usr/bin/env bash
# Build the Sonu macOS app bundle (Sonu.app).
#
#   ./installer/macapp/build_app.sh
#
# Produces a self-contained Sonu.app: assembles the bundle from the committed
# templates (Info.plist + launcher), bundles the whole project into
# Contents/Resources/project, and generates the icon. The result can be dragged
# anywhere (e.g. /Applications).
#
# Requires: macOS (for the .app format); Pillow + iconutil for the icon
# (best-effort, not fatal).

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="$(cd "$HERE/../.." && pwd)"
APP="$HERE/Sonu.app"

echo "🛠️  Building Sonu.app for macOS…"
echo "   Project: $PROJECT"

# 1. Fresh bundle skeleton from the committed templates.
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$HERE/templates/Info.plist" "$APP/Contents/Info.plist"
cp "$HERE/templates/sonu-launch" "$APP/Contents/MacOS/sonu-launch"
chmod +x "$APP/Contents/MacOS/sonu-launch"

# 2. Bundle the project (including a prebuilt venv so first-run needs no
#    install; excludes runtime data, git, and the .app itself).
mkdir -p "$APP/Contents/Resources/project"
rsync -a --delete --delete-excluded \
  --exclude '__pycache__' \
  --exclude '.git' \
  --exclude '.sonu' \
  --exclude '*.log' \
  --exclude 'Sonu.app' \
  --exclude '.DS_Store' \
  "$PROJECT/" "$APP/Contents/Resources/project/"

# 3. Generate the icon (best-effort).
ICON_PY="$PROJECT/.venv/bin/python"
if [ ! -x "$ICON_PY" ]; then
  ICON_PY="$(command -v python3 || echo python3)"
fi
if [ -f "$HERE/make_icon.py" ]; then
  "$ICON_PY" "$HERE/make_icon.py" || true
fi

# 4. Compile the native window binary (best-effort; falls back to browser).
if [ -f "$HERE/build_native.sh" ]; then
  "$HERE/build_native.sh" || echo "   (native window not compiled — Sonu will open in your browser.)"
fi

echo "✅ Built: $APP"
echo ""
echo "   To install:"
echo "     cp -R \"$APP\" /Applications/"
echo "   Then open Sonu from Launchpad or /Applications."
echo ""
echo "   First launch installs the local Python env + Ollama model, so it may"
echo "   take a few minutes and requires an internet connection that one time."
