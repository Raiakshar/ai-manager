#!/usr/bin/env bash
# Detached Sonu setup completer.
# Waits for the in-progress model pull to finish, then verifies the model and
# confirms the Sonu server sees it. Logs to /tmp/sonu-setup.log.
export PATH="$HOME/bin:$PATH"
LOG=/tmp/sonu-setup.log
echo "[$(date)] Sonu setup completer started" >> "$LOG"

# Wait for the pull (curl) to finish and the success marker to appear.
for i in $(seq 1 600); do  # ~10 hours max
  if grep -q '"status":"success"' /tmp/ollama-api-pull.log 2>/dev/null; then
    echo "[$(date)] Model pull completed with success marker." >> "$LOG"
    break
  fi
  if ! pgrep -f "api/pull" >/dev/null 2>&1; then
    # Pull process gone; check whether it succeeded or not
    if grep -q '"status":"success"' /tmp/ollama-api-pull.log 2>/dev/null; then
      echo "[$(date)] Model pull completed (process ended)." >> "$LOG"
    else
      echo "[$(date)] WARNING: pull process ended without success marker." >> "$LOG"
    fi
    break
  fi
  sleep 60
done

# Verify the model is available.
sleep 2
echo "[$(date)] Verifying model…" >> "$LOG"
MODELS="$(curl -s --max-time 6 http://127.0.0.1:11434/api/tags 2>&1)"
echo "$MODELS" >> "$LOG"
if echo "$MODELS" | grep -q "qwen2.5"; then
  echo "[$(date)] ✅ Sonu model qwen2.5:7b is ready." >> "$LOG"
else
  echo "[$(date)] ❌ qwen2.5 not found in available models." >> "$LOG"
fi

echo "[$(date)] Done." >> "$LOG"
