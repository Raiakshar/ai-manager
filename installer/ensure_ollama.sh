#!/usr/bin/env bash
# ensure_ollama.sh — Make sure the local Ollama server (Sonu's AI brain) is
# running, starting it in the background if it isn't. Fully self-contained so
# Sonu never depends on the user opening the Ollama app or launching anything.
#
# Notes:
#  - On macOS the reliable way to bring Ollama up is to launch Ollama.app, which
#    runs the persistent daemon on 127.0.0.1:11434. The bundled `ollama` CLI
#    does NOT support `serve` in this install, so we always launch the app.
#  - On Linux we fall back to `ollama serve` in the background.
#
# Called automatically by the Sonu launcher before the server starts.

set -u

OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:11434}"

ping_ollama() {
  curl -s --max-time 3 "$OLLAMA_URL/api/version" >/dev/null 2>&1
}

# Already running? Nothing to do.
if ping_ollama; then
  exit 0
fi

# 1) macOS: launch the native Ollama app (starts the persistent daemon).
if [ "$(uname -s)" = "Darwin" ] && [ -d "/Applications/Ollama.app" ]; then
  open -g "/Applications/Ollama.app" 2>/dev/null || true
  for _ in $(seq 1 20); do
    ping_ollama && exit 0
    sleep 1
  done
fi

# 2) Linux / app absent: find the CLI and start `serve` in the background.
OLLAMA=""
for c in "$(command -v ollama 2>/dev/null)" "$HOME/bin/ollama" \
         "/opt/homebrew/bin/ollama" "/usr/local/bin/ollama"; do
  if [ -n "$c" ] && [ -x "$c" ]; then
    OLLAMA="$c"
    break
  fi
done
if [ -n "$OLLAMA" ]; then
  if "$OLLAMA" serve --help >/dev/null 2>&1; then
    nohup "$OLLAMA" serve >/dev/null 2>&1 &
    for _ in $(seq 1 20); do
      ping_ollama && exit 0
      sleep 1
    done
  else
    # `serve` not supported by this wrapper; try to start via the app path.
    if [ -d "/Applications/Ollama.app" ]; then
      open -g "/Applications/Ollama.app" 2>/dev/null || true
      for _ in $(seq 1 20); do
        ping_ollama && exit 0
        sleep 1
      done
    fi
  fi
fi

# Last resort: clear hint, don't block Sonu (it will use offline fallback).
echo "⚠️  Could not start Ollama. Sonu will run in offline fallback mode." >&2
exit 1
