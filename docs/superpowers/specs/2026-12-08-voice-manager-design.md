# Sonu Voice Manager (Design)

**Date:** 2026-12-08
**Status:** Approved
**Version:** 0.2.0

## Overview

Extend the existing **Sonu** local AI assistant into a **voice-activated manager**
for work and business. The user "calls" Sonu by a wake word (or a global hotkey),
speaks a command, and Sonu — running 100% locally on the laptop — does the work
and replies out loud.

This is an **upgrade of Sonu**, not a rewrite. Sonu already provides: the Ollama
"brain", local STT/TTS, task CRUD, gated command execution, chat with personal
memory, and IMAP email checking. We add three new pieces on top:

1. **Voice listener** — always-on wake word + global hotkey + microphone capture.
2. **Intent router** — turns a spoken sentence into one concrete action.
3. **Business tracking** — sales/expenses/customers with spoken reports.

The HTTP API remains clean and JSON-based so a **phone client can be added
later** over a secure tunnel (out of scope for this version).

## Requirements (confirmed)

1. **Laptop-first.** Runs on the user's computer. Mobile is a future option only.
2. **Call it by voice.** Always-on wake word *and* a press-to-talk hotkey.
   On being called it acknowledges, listens, does the work, and answers aloud.
3. **Voice can do any of:** ask anything (chat), check email, tasks & reminders,
   control the computer, and business tracking.
4. **Fully local.** No cloud, no API keys. New deps are optional and offline;
   missing deps degrade gracefully so the UI/API never break.
5. **Mobile-ready seam.** All actions live behind plain JSON HTTP endpoints.

## Architecture

```
 You speak ──► Wake-word engine (Vosk, streaming, offline)
              Global hotkey (pynput) ──► same path
                        │ wake phrase / hotkey detected
                        ▼
              Acknowledge (beep / short TTS) + record command
                        ▼
              STT: faster-whisper transcribes the command
                        ▼
              IntentRouter: transcript -> {tool, args}  (default: chat)
                        ▼
   ┌──────────┬──────────┬───────────┬───────────────┬───────────────┐
  chat     email.check  tasks.*    computer.run   business.* (new)
   └──────────┴──────────┴───────────┴───────────────┴───────────────┘
                        ▼
              Reply text -> TTS speaks it + returned to UI
```

The router, business store, and listener are plain Python modules wrapped by a few
new FastAPI endpoints. The listener runs in a background thread owned by the app.

## Components

### 1. Voice listener — `sonu_core/voice/listener.py`
- `WakeEngine`: streams microphone audio to **Vosk** (small offline model) and
  fires when a partial transcript contains the configured wake phrase
  (default: "hey sonu"). Fully offline, no access key.
- `HotkeyListener`: `pynput` global hotkey (default `<cmd>+<shift>+s` on macOS)
  starts a command capture directly (skips the wake word).
- `CommandRecorder`: records microphone audio (via `sounddevice`/`numpy`) after
  activation until ~1.2 s of silence or a max duration, writes a temp WAV.
- `VoiceListener`: orchestrates wake/hotkey -> acknowledge -> record -> STT ->
  `IntentRouter.route()` -> TTS. Runs in a daemon thread with start/stop and a
  status snapshot. Failures are caught, logged, and the loop restarts.
- All of the above are dependency-injected so they can be unit-tested with a
  fake audio source and fake transcripts (no real microphone in tests).

### 2. Intent router — `sonu_core/intent.py`
- `route(transcript, *, llm=None) -> Action`.
- `Action` = `{tool: str, args: dict, say: str}`.
- Primary path: ask the local Ollama model to return **strict JSON**
  `{"tool": ..., "args": {...}}` from a fixed tool list, then validate.
- Fallback path (no model / bad JSON): deterministic keyword rules so the
  feature still works offline, e.g. "email" -> `email.check`,
  "remind|task|todo" -> `tasks.add`, "sale|sold" -> `business.sale`,
  "spent|expense|bought" -> `business.expense`, "open|run|launch" ->
  `computer.run`, otherwise `chat`.
- Tools: `chat`, `email.check`, `tasks.add`, `tasks.list`, `tasks.complete`,
  `computer.run`, `business.sale`, `business.expense`, `business.report`,
  `business.customers`.

### 3. Business tracking — `sonu_core/business.py`
- `BusinessStore(path)` backed by JSON at `SONU_HOME/business.json`,
  thread-locked, atomic writes (mirrors `TaskStore` style).
- Entities:
  - `transaction`: `{id, type: "sale"|"expense", amount: float, currency,
    category, note, customer, ts}`.
  - `customer`: `{id, name, phone, notes, created_at}`.
- Methods: `add_sale`, `add_expense`, `transactions(period)`,
  `summary(period)` (revenue, expenses, profit, count, top categories),
  `add_customer`, `list_customers`.
- `period` in `{day, week, month, all}` (rolling windows from now).
- Amounts validated: must be a positive number; invalid input raises a clear
  `ValueError` surfaced as a spoken/JSON error.

### 4. API additions — `sonu_core/app.py`
- `POST /api/voice/command` — body `{text}`; routes and executes, returns
  `{tool, args, reply, confirmation?}` and speaks `reply`.
- `GET  /api/voice/listener/status` — `{running, wake_phrase, hotkey, available}`.
- `POST /api/voice/listener/start` / `POST /api/voice/listener/stop`.
- `GET/POST /api/voice/listener/config` — `{wake_phrase, hotkey, enabled}`.
- `POST /api/business/sale`, `POST /api/business/expense` — `{amount,
  category?, note?, customer?}`.
- `GET  /api/business/transactions?period=`, `GET /api/business/summary?period=`.
- `GET/POST /api/business/customers`.

### 5. Configuration — `sonu_core/voice/config.py`
- Persist listener settings under `SONU_HOME/voice.json`
  (`wake_phrase`, `hotkey`, `enabled`), defaults if absent.

## Interaction flows

- **Wake word:** user says "Hey Sonu" -> short ack beep/TTS ("Yes?") -> record ->
  transcribe -> route -> execute -> speak reply -> resume listening.
- **Hotkey:** press hotkey -> same capture path immediately.
- **Unsafe computer commands** reuse the existing confirmation gate: they enter
  `/api/pending` and Sonu says aloud "I need your approval on screen" instead of
  running silently.
- **Ambiguous/no amount** for a sale: Sonu asks aloud for the missing amount
  rather than guessing.

## Error handling

- Missing optional deps (vosk/sounddevice/pynput/faster-whisper): listener
  reports `available: false`; wake/hotkey are inert; the rest of Sonu works.
- STT returns nothing: Sonu says "I didn't catch that" and resumes listening.
- Router/LLM invalid JSON: fall back to keyword rules, then to `chat`.
- Business invalid amount: `ValueError` -> 400 with a spoken hint.
- Listener thread crash: caught, logged, auto-restarts (with backoff).

## Testing

- `tests/test_business.py` — sale/expense/customer CRUD and `summary` math for
  day/week/month windows.
- `tests/test_intent.py` — routing with a fake LLM returning valid JSON, invalid
  JSON, and the keyword fallback; asserts correct `tool`/`args`.
- `tests/test_voice_api.py` — FastAPI `TestClient` for `/api/voice/command`
  (routes to business + tasks), listener start/stop/status using an injected
  fake listener, and business endpoints.
- `tests/test_listener.py` — wake detection from an injected transcript stream
  and hotkey -> capture path, with fake recorder/STT/TTS (no real mic).

## Dependencies

Add to `requirements-voice.txt` (all optional/offline): `vosk`, `sounddevice`,
`numpy`, `pynput`. If absent, Sonu still runs with wake/hotkey disabled.

## Non-goals (this version)

- Mobile phone client and secure tunnel (future; API seam is kept ready).
- Cloud sync, multi-user accounts.
- Custom-trained "Sonu" wake-word model (uses configurable phrase via Vosk).

## Success criteria

- Saying "Hey Sonu, check my email" reads/summarizes unread mail aloud.
- "Hey Sonu, remind me to call the supplier" creates a task.
- "Log a sale of 500 for coffee" records a business transaction.
- "How much did I make this week?" answers with revenue/profit.
- "Open Chrome" performs the action (unsafe commands go through the gate).
- Pressing the hotkey does the same without the wake word.
- With no optional voice deps installed, Sonu's existing UI/API still work.
