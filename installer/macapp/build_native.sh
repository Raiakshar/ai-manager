#!/usr/bin/env bash
# Build the native macOS window binary for Sonu.app.
#
# Compiles installer/macapp/native/main.swift (AppKit + WebKit) into the app
# bundle's MacOS folder as `Sonu`, so double-clicking Sonu.app opens a real
# native window (with dock icon + menu bar) instead of a browser tab.
#
# Requires: macOS + Xcode Command Line Tools (clang/swift). This is native,
# no Electron, so the resulting app is lightweight.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HERE/Sonu.app"
BIN="$APP/Contents/MacOS/Sonu"
SRC="$HERE/native/main.swift"

if [ ! -d "$APP" ]; then
    echo "❌ $APP not found. Run build_app.sh (or build_native.sh) from the app dir first."
    exit 1
fi

echo "🔨 Compiling native Sonu window (Swift + AppKit + WebKit)…"
mkdir -p "$APP/Contents/MacOS"

# Compile against the macOS SDK (webkit framework lives in the OS SDK).
# --swift-version stable to avoid swift version warnings.
xcrun swiftc \
    -sdk "$(xcrun --show-sdk-path)" \
    -framework AppKit -framework WebKit \
    -o "$BIN" "$SRC"

chmod +x "$BIN"
echo "✅ Native window binary: $BIN"
