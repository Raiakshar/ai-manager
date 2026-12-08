# Sonu — Session Checkpoint

Saved: 2026-08-30 (final)

## ✅ COMPLETE — Sonu is fully functional

- ✅ Ollama server + `qwen2.5:7b` model installed and verified (real chat test passed)
- ✅ Sonu knows you — greets by name, remembers facts, time-aware
- ✅ Email check feature (IMAP) built
- ✅ Native macOS app (`/Applications/Sonu.app`)
- ✅ 32 tests passing, all committed

Run Sonu:
```
open /Applications/Sonu.app
```

## Email feature (built)
Sonu checks your inbox via IMAP and announces new mail by voice.
- Use the **📧 Email** button in the app to configure.
- Requires an **App Password** for Gmail/Outlook/iCloud/Yahoo.
- Credentials stored locally at `~/.sonu/email_config.json`.
- Template: `installer/email_config.example.json`

## Optional items (not done, only if you want)
- Codesign `Sonu.app` so macOS doesn't warn on first launch (it's unsigned).
- Set the `DEFAULT_SOURCE`/URL in `installer/install_sonu.sh` for a hosted
  `curl | bash` one-liner (would need pushing the repo to GitHub).

## How to run Sonu
```
open /Applications/Sonu.app
```
Or from a terminal: `cd /Users/aksharrai/MINEAPI/sonu && .venv/bin/python -m sonu_core`
