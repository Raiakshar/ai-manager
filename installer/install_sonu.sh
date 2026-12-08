#!/usr/bin/env bash
#
# Sonu — one-command local AI assistant installer
#
#   curl -fsSL YOUR_URL/install_sonu.sh | bash
#   # or, for a local source:
#   bash install_sonu.sh
#   bash install_sonu.sh /path/to/sonu              # install from a local copy
#   bash install_sonu.sh git@github.com:you/sonu.git # install from a git repo
#
# This is a STANDALONE bootstrap: it fetches the Sonu project (from a git repo,
# a local path, or a zip), then runs the real installer which sets up the
# Python venv + Ollama model and launches Sonu.
#
# Fully local after setup: no cloud, no API keys, no subscriptions.
#
set -euo pipefail

INSTALL_DIR="${SONU_INSTALL_DIR:-$HOME/sonu}"
DEFAULT_SOURCE="${SONU_SOURCE:-}"

echo "🤖 Installing Sonu — fully local AI assistant"
echo "   (no cloud, no API keys, no subscriptions)"

SOURCE="${1:-$DEFAULT_SOURCE}"

# git for cloning a repo source
have_git()  { command -v git >/dev/null 2>&1; }
have_curl() { command -v curl >/dev/null 2>&1; }

# If no source and we're already inside the project, just run the installer.
HERE_INSTALLER="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)/install.sh"
if [ -z "$SOURCE" ] && [ -f "$HERE_INSTALLER" ]; then
  echo "🚀 Running Sonu installer (found in-place)…"
  bash "$HERE_INSTALLER"
  exit 0
fi

if [ -z "$SOURCE" ]; then
  echo "❌ No source given. Pass a local path/zip, a git repo URL, or set" \
       "SONU_SOURCE / DEFAULT_SOURCE."; exit 1
fi

fetch_source() {
  local src="$1"
  if [ -d "$src" ]; then
    # Local directory: copy it.
    mkdir -p "$INSTALL_DIR"
    cp -R "$src/." "$INSTALL_DIR/"
    echo "📁 Copied source from $src"
    return 0
  fi
  if [ -f "$src" ] && [[ "$src" == *.zip ]]; then
    command -v unzip >/dev/null 2>&1 || { echo "❌ unzip needed"; exit 1; }
    mkdir -p "$INSTALL_DIR"
    unzip -q "$src" -d "$INSTALL_DIR"
    echo "📦 Unzipped source from $src"
    return 0
  fi
  # Else: treat as a git repo URL.
  if ! have_git; then
    echo "❌ git not found. Install git or pass a local path/zip."; exit 1
  fi
  rm -rf "$INSTALL_DIR"
  git clone --depth 1 "$src" "$INSTALL_DIR"
  echo "📡 Cloned source from $src"
}

# Fetch the source (local dir, zip, or git URL).
fetch_source "$SOURCE"

# The real installer lives at installer/install.sh. Handle both layouts.
if [ -f "$INSTALL_DIR/installer/install.sh" ]; then
  SCRIPT="$INSTALL_DIR/installer/install.sh"
elif [ -d "$INSTALL_DIR/sonu" ] && [ -f "$INSTALL_DIR/sonu/installer/install.sh" ]; then
  SCRIPT="$INSTALL_DIR/sonu/installer/install.sh"
else
  echo "❌ Could not find the Sonu installer in $INSTALL_DIR"; ls -la "$INSTALL_DIR"; exit 1
fi

echo ""
echo "🚀 Running Sonu installer…"
bash "$SCRIPT"
