# 🤖 Sonu

**A fully local AI personal assistant.** No cloud, no API keys, no subscriptions. It runs 100% on your machine.

![Sonu UI](docs/screenshot.png)

Sonu:
- **Knows you** — remembers your name, preferences, and facts you tell it (private long-term memory), and greets you personally.
- **Talks to you hands-free** — voice in (speech-to-text) and voice out (text-to-speech), fully local.
- **Controls your PC** — runs shell commands and manages files, with a **confirmation gate** before anything destructive.
- **Writes and edits code** — reads your projects, writes/edits files, executes with your approval.
- **Manages your tasks** — create, edit, delete, and list todos locally.
- **Is a voice-activated manager** — call it by wake word or hotkey, speak, and it does the work and answers aloud (email, tasks, computer control, and business tracking).
- **Is a native macOS app** — with its own window, dock icon, and menu bar (no browser tab), plus a one-command installer for any desktop / lab machine.

### Voice Manager (v0.2)

Call Sonu by voice and let it do the work. Say the wake phrase (default
"Hey Sonu") or press the hotkey (`Cmd+Shift+S` on macOS), then speak:

- "check my email" — reads/summarizes unread mail
- "remind me to call the supplier" — creates a task
- "log a sale of 500 for coffee" — records a business transaction
- "how much did I make this week?" — revenue/expenses/profit
- "open Chrome" — runs the action (unsafe commands still go through the gate)

Enable the always-on listener with:

    curl -X POST localhost:8000/api/voice/listener/start

Install optional voice deps first: `pip install -r requirements-voice.txt`.
Without them, Sonu still runs; only wake word/hotkey are disabled.

### Online Tools (v0.3)

With `pip install -r requirements-online.txt` installed, you can ask by voice:

- "what's the price of <item>" — speaks the best price found and opens a browser
  search when unsure
- "search / look up / who is / latest news on <topic>" — speaks a short answer
- "play <song> on Spotify" / "pause the music" / "next song" — controls Spotify

**Spotify setup (one time):**
1. Create an app at https://developer.spotify.com and add redirect URI
   `http://127.0.0.1:8888/callback`.
2. Save credentials to `~/.sonu/spotify.json`:
   `{"client_id": "...", "client_secret": "...", "redirect_uri": "http://127.0.0.1:8888/callback"}`
3. Keep Spotify open on a device; the first "play" opens a browser to approve.

Only search text / Spotify requests leave the machine. Email and personal data
stay local. Missing deps or no Spotify login degrade gracefully.

---

## How it works

```
You (voice or text)
        │
        ▼
 Sonu Core (FastAPI, runs locally on 127.0.0.1)
   ├─ Voice layer (local STT + TTS)
   ├─ Task manager (local JSON store)
   └─ Gated command/code executor  ──► APPROVE / DENY prompts
        │
        ▼
 Ollama (local LLM "brain", runs on your machine)
```

- The **chat brain** is a local model served by [Ollama](https://ollama.com). If no model is installed yet, Sonu falls back to a built-in offline responder so the UI never breaks.
- Nothing leaves your computer.

---

## Installation

### One-command install (terminal)

> Status: the bootstrap (`installer/install_sonu.sh`) is ready. Point its
> `DEFAULT_SOURCE` at your git repo (or pass a local path) to go fully live.

From any machine with a copy of the Sonu project (or a git repo URL), install
with **one command**:

```bash
# from inside the sonu project:
bash installer/install_sonu.sh

# from a local project path:
bash installer/install_sonu.sh /path/to/sonu

# from a git repo (once you set your URL):
curl -fsSL YOUR_URL/install_sonu.sh | bash
# or: bash install_sonu.sh git@github.com:you/sonu.git
```

`install_sonu.sh` fetches the project (copies a local path, or clones a git
repo/zip), then hands off to the real installer.

### Standard install (macOS / Linux)

```bash
cd sonu
chmod +x installer/install.sh
./installer/install.sh
```

The installer:
1. Creates a Python virtual environment and installs dependencies.
2. Installs Ollama (if missing) and pulls a default local model (`qwen2.5:7b` by default).
3. Launches Sonu and opens the UI in your browser.

### Windows

```powershell
cd sonu
powershell -ExecutionPolicy Bypass -File installer\install.ps1
```

---

## Usage

Open `http://127.0.0.1:8140/` in your browser. Type or speak to Sonu in the chat box.

- **Commands that are read-only** (like `ls`, `git status`) run automatically.
- **Commands that could change your system** (like `rm`, installs) pause for your **Approve / Deny** in the chat.
- Use the sidebar to add and manage tasks.

### Important: install a model

For real intelligence (not just fallback replies), install a local model:

```bash
ollama pull qwen2.5:7b
```

To pick a different model, set the `SONU_MODEL` env var before installing/launching.

---

## Run manually

```bash
cd sonu
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m sonu_core                 # opens browser
.venv/bin/python -m sonu_core --headless      # server only, no browser
.venv/bin/python -m sonu_core --port 9000     # custom port
```

### Voice (optional)
macOS `say` works out of the box for speech output. For full local speech **recognition**:

```bash
.venv/bin/pip install -r requirements-voice.txt
```

---

## macOS app (Sonu.app)

Get a real macOS app — **a native window with its own dock icon and menu bar**
(built on AppKit + WebKit, no Electron), plus an icon you can double-click and
keep in your Applications folder.

### Build it
```bash
cd sonu
.venv/bin/pip install Pillow      # for the app icon (one-time)
./installer/macapp/build_app.sh
```

`build_app.sh` assembles a **self-contained** `Sonu.app` (the whole project is
bundled inside it, the icon is generated, and the native window binary is
compiled), so you can move it anywhere. To install:

```bash
cp -R installer/macapp/Sonu.app /Applications/
```

Then open **Sonu** from Launchpad or `/Applications`.

> On **first launch**, the app runs the one-command installer to set up the
> local Python env + Ollama model. This one-time step needs internet; after
> that Sonu is 100% local.

---

## Personal touch — Sonu knows you

Sonu is a **personal** assistant that belongs to you only. It speaks to you by
name, remembers what you tell it, and answers with time/machine awareness —
all fully local, stored under `~/.sonu/`.

Three pieces:

1. **Profile** — who you are (name, preferred address, preferences, location,
   occupation). Set it from the **⚙️ Profile** button in the app, or it
   auto-learns when you say "my name is X".
2. **Long-term memory** — Sonu remembers facts you tell it ("my project is
   SiteSync", "my wife is Priya") and recalls them in later chats. View/edit
   from the **🧠 What Sonu knows** button.
3. **Time + machine awareness** — Sonu greets you with the right
   good-morning/afternoon/evening using *your* name, and includes the current
   date/time in its context.

These are injected into every chat prompt, so when a local model is loaded
Sonu uses them to answer personally.

---

## Email — Sonu checks your inbox

Sonu can connect to your mail server over **IMAP**, check for new/unread
messages, and tell you about them by voice and in the app ("You have 2 new
emails. One is from Priya..."). Your email login is stored **locally** on your
Mac at `~/.sonu/email_config.json` (never uploaded anywhere). It only reaches
the internet to contact your mail server, the same way any email client does.

To set it up, use the **📧 Email** button in the app, or fill
`installer/email_config.example.json` / the API:

```
host: imap.gmail.com (Gmail) · imap.mail.me.com (iCloud)
      outlook.office365.com (Outlook) · imap.mail.yahoo.com (Yahoo)
port: 993
```

> ⚠️ **App password required** for Gmail/Outlook/iCloud/Yahoo — not your
> regular password. Create one in your account's security settings.

---

## API

Sonu serves a small local REST API on `127.0.0.1`:

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Server status, ollama/model/voice state |
| `POST` | `/api/chat` | Send a message, stream a reply |
| `GET` | `/api/profile` | Who you are |
| `POST` | `/api/profile` | Update profile (name, prefs, etc.) |
| `GET` | `/api/memory` | What Sonu remembers about you |
| `POST` | `/api/memory` | Add a memory fact |
| `DELETE` | `/api/memory/{key}` | Forget one fact |
| `GET` | `/api/email/status` | Is email configured |
| `POST` | `/api/email/config` | Set IMAP host/email/password |
| `POST` | `/api/email/check` | Check for + announce new mail |
| `POST` | `/api/email/test` | Test credentials (no messages read) |
| `GET` | `/api/tasks` | List tasks |
| `POST` | `/api/tasks` | Create a task |
| `POST` | `/api/tasks/{id}` | Update a task |
| `DELETE` | `/api/tasks/{id}` | Delete a task |
| `POST` | `/api/execute` | Run a command (safe runs now; unsafe waits for approval) |
| `GET` | `/api/pending` | List commands awaiting approval |
| `POST` | `/api/approve/{id}` | Approve (`{"approve": true}`) or deny a pending command |
| `POST` | `/api/transcribe` | Speech-to-text (multipart audio) |
| `POST` | `/api/speak` | Text-to-speech |

---

## Tests

```bash
.venv/bin/python -m pytest tests/ -q
```

Covers: task CRUD + concurrency, the approval-gate classifier, and chat fallbacks.

---

## Project layout

```
sonu/
├── installer/          # cross-platform installers (macOS/Linux/Windows)
├── sonu_core/          # the local API server
│   ├── app.py          # FastAPI app (chat, tasks, execute, voice)
│   ├── chat.py         # Ollama chat bridge + offline fallback
│   ├── models.py       # Ollama model discovery/pull
│   ├── tasks.py        # local task store (JSON)
│   ├── executor/       # gated command/code execution (safety!)
│   └── voice/          # local STT + TTS
├── tests/              # pytest suite
├── web/static/         # browser UI
└── installer/
```

---
<p align="center"><em>Sonu — your fully local assistant. No cloud, no keys, no subscriptions.</em></p>
