#!/usr/bin/env bash
# Sonu installer — macOS / Linux
# One command: installs Python deps + Ollama (if missing), pulls a default
# local model, and launches Sonu. Designed to work on any desktop/lab machine.
set -euo pipefail

SONU_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL="${SONU_MODEL:-qwen2.5:7b}"
PORT="${SONU_PORT:-8140}"

echo "🤖 Installing Sonu — fully local AI assistant"
echo "   (no cloud, no API keys, no subscriptions)"
echo

# 1. Python
if ! command -v python3 >/dev/null 2>&1; then
  echo "❌ python3 not found. Install Python 3.11+ first."; exit 1
fi

# 2. Virtual env
VENV="$SONU_DIR/.venv"
if [ ! -d "$VENV" ]; then
  echo "🔧 Creating virtual environment…"
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install --quiet --upgrade pip
echo "📦 Installing Python dependencies…"
"$VENV/bin/pip" install --quiet -r "$SONU_DIR/requirements.txt"

# 3. Ollama + local model
if ! command -v ollama >/dev/null 2>&1; then
  echo "🔧 Installing Ollama (local model runtime)…"
  if [[ "$(uname -s)" == "Darwin" ]]; then
    curl -fsSL https://ollama.com/install.sh | sh
  elif command -v apt-get >/dev/null 2>&1; then
    curl -fsSL https://ollama.com/install.sh | sh
  else
    echo "⚠️  Please install Ollama manually: https://ollama.com/download"
    echo "   Then run: ollama pull $MODEL"
  fi
fi

if command -v ollama >/dev/null 2>&1; then
  # Make sure the Ollama server is up before we ever query it (avoid hangs).
  if ! curl -s --max-time 3 "http://127.0.0.1:11434/api/version" >/dev/null 2>&1; then
    echo "🔧 Starting Ollama server…"
    if [ "$(uname -s)" = "Darwin" ] && [ -d "/Applications/Ollama.app" ]; then
      open -g "/Applications/Ollama.app" 2>/dev/null || true
    else
      nohup ollama serve >/dev/null 2>&1 &
    fi
    for _ in $(seq 1 20); do
      curl -s --max-time 3 "http://127.0.0.1:11434/api/version" >/dev/null 2>&1 && break
      sleep 1
    done
  fi
  if ! ollama list 2>/dev/null | grep -q "$MODEL"; then
    echo "⬇️  Pulling local model $MODEL (this may take a while)…"
    ollama pull "$MODEL"
  fi
fi

echo
echo "✅ Sonu installed. Launching…"
exec "$VENV/bin/python" -m sonu_core --port "$PORT"
