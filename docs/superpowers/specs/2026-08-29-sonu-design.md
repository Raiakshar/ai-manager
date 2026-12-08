# Sonu — Fully Local AI Personal Assistant (Design)

**Date:** 2026-08-29
**Status:** Approved
**Version:** 0.1.0

## Overview

Sonu is a personal AI assistant that runs 100% locally on the user's own
machine — no cloud, no API keys, no subscriptions. It controls the PC hands-free,
writes and edits code, and manages tasks. It is the local equivalent of a hosted
assistant ("Umi"), renamed to **Sonu**, with a cross-platform installer for any
desktop/lab machine.

## Requirements (confirmed)

1. **Fully local** intelligence — powered by the Ollama runtime; no external APIs.
2. **Hands-free voice** — speech-to-text input and text-to-speech output, local.
3. **Controls the PC** — runs shell commands / manages files, **with a
   confirmation gate** before anything destructive (full-control mode).
4. **Writes and edits code** — reads projects, edits files, executes with approval.
5. **Task management** — local CRUD for todos.
6. **Cross-platform desktop install** — macOS, Windows, Linux, one-command
   installer.
7. **Personal "knows you" layer** — a profile (name, preferences), long-term
   memory that learns facts from conversation, and time/machine awareness,
   injected into every chat so Sonu addresses the user by name.
8. **Native macOS app** — a real window with dock icon + menu bar (AppKit +
   WebKit, no Electron), not a browser tab.
9. **Email checking** — connect to the user's inbox over IMAP, find new/unread
   messages, and announce them (voice + app). Credentials stored locally.

## Architecture

FastAPI server (Sonu Core) on `127.0.0.1`, a voice layer, a task manager, a gated
executor, a personal (profile + memory) layer, and a web UI rendered either in a
browser or a native macOS AppKit+WebKit window. The LLM "brain" is served by a
local Ollama runtime; when no model is configured, Sonu falls back to a built-in
offline responder so the UI stays functional.

## Components

### Sonu Core (FastAPI) — `sonu_core/app.py`
- `POST /api/chat` — streams assistant tokens from Ollama (or fallback),
  injecting the user's personal context (name, preferences, memories, time).
- Profile: `GET/POST /api/profile`.
- Memory: `GET/POST /api/memory`, `DELETE /api/memory/{key}`, `DELETE /api/memory`.
- Email: `GET /api/email/status`, `POST /api/email/config`,
  `POST /api/email/check`, `POST /api/email/test`.
- Task CRUD: `GET/POST /api/tasks`, `POST/DELETE /api/tasks/{id}`.
- `POST /api/execute` — classifies commands (safe vs unsafe).
- `GET /api/pending`, `POST /api/approve/{id}` — the confirmation gate.
- `POST /api/transcribe`, `POST /api/speak` — speech in/out.
- Serves the bundled `web/static` UI.

### Personal layer — `sonu_core/profile.py`, `sonu_core/memory.py`
- `ProfileStore`: who you are, persisted under `~/.sonu/profile.json`.
- `MemoryStore`: key/value facts with kinds, persisted under `~/.sonu/memory.json`.
- `extract_facts()` learns facts from free text ("my name is X", "I work as Y",
  general "my <thing> is <value>").
- `chat.PersonalContext` composes name/preferences/facts/current time into the
  system prompt; the offline fallback greets the user by name.

### Native macOS app — `installer/macapp/native/main.swift`, `build_native.sh`
- Swift + AppKit + WebKit window (dock icon, menu bar, Quit).
- `build_native.sh` compiles it into `Sonu.app/Contents/MacOS/Sonu`.
- Launcher (`templates/sonu-launch`) starts the server then opens the native
  window instead of a browser tab.

### Email — `sonu_core/email_config.py`, `sonu_core/email_check.py`
- `EmailConfig`: stores IMAP host/email/password locally under
  `~/.sonu/email_config.json` (no upload; only reaches the mail server).
- `EmailChecker`: connects over IMAP/SSL on port 993, fetches UNSEEN messages,
  extracts sender + subject, optionally marks them Seen.
- `summarize()` builds the voice/UI announcement.
- Providers: Gmail `imap.gmail.com`, iCloud `imap.mail.me.com`, Outlook
  `outlook.office365.com`, Yahoo `imap.mail.yahoo.com` — app password required.

### Task Manager — `sonu_core/tasks.py`
Thread-safe JSON store under `~/.sonu/tasks.json`. Fields: id, title,
description, status, priority, timestamps.

### Gated Executor — `sonu_core/executor/__init__.py`
Classifies commands:
- **Safe** (read-only, e.g. `ls`, `git status`, `echo`): auto-approved.
- **Unsafe** (e.g. `rm`, installs, downloads+execute): queued for explicit
  Approve/Deny before running.

### Voice — `sonu_core/voice/`
- STT via `faster-whisper` (local) when installed; graceful fallback.
- TTS via `piper`/macOS `say`/`espeak`.

### Web UI — `web/static/index.html`
Single-page vanilla HTML/JS: chat stream, task sidebar, and inline
Approve/Deny prompts for pending commands.

### Installers — `installer/`
- `install.sh` (macOS/Linux) and `install.ps1` (Windows): create a venv, install
  deps, install Ollama + pull a default model (`qwen2.5:7b`), launch Sonu.

## Data Flow
User (voice/text) → Sonu Core → Ollama → streamed reply + TTS.
If Sonu needs to touch the PC/code, it emits a tool call → UI shows it → safe
commands auto-run, destructive ones wait for Approve/Deny → result feeds back.

## State
Local-only under `~/.sonu/`: `tasks.json`, config. Nothing transmitted anywhere.

## Security
- Server binds to `127.0.0.1` only (no network exposure by default).
- Destructive commands require explicit user approval.
- The fallback reply never fabricates model output when Ollama is unavailable.

## Testing
Pytest suite in `tests/`:
- `test_tasks.py` — CRUD, persistence, multi-thread concurrency.
- `test_executor.py` — safe/unsafe classification, approve/deny flow.
- `test_chat.py` — offline fallback behavior.
- `test_profile_memory.py` — profile CRUD, memory recall/forget, fact extraction.
- `test_email.py` — email config CRUD, MIME decoding, message summarization.
- `test_smoke.py` — import sanity.

## Run
- `python -m sonu_core` (or `python -m sonu`) from the project dir; `--headless`
  to skip opening the browser; `--port` to change port.
- `./installer/install.sh` for one-command setup.
