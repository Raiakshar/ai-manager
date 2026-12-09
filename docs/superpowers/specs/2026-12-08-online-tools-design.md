# Sonu Online Tools (Design)

**Date:** 2026-12-08
**Status:** Approved
**Version:** 0.3.0

## Overview

Add **online capabilities** to the local Sonu voice manager: web search / price
lookup and full Spotify playback control. These become new tools in the existing
intent router, so the user can say "what's the price of X", "search the web for Y",
or "play <song> on Spotify" by voice and get a spoken result.

This is additive to v0.2 (voice manager). Sonu stays local-first: only these new
tools make outbound network calls (the search text / Spotify request). Email and
personal memory remain on the machine, and the server still binds to
`127.0.0.1` only.

## Requirements (confirmed)

1. **Web search + price lookup** — answer aloud from DuckDuckGo results (free,
   no API key). For price, speak the best price found and also open the shopping
   link in the browser when unsure ("Both" behavior).
2. **Spotify Premium, full control** — search and actually start/stop playback
   via the Spotify Web API (OAuth), needs a one-time developer-app setup.
3. **Voice-activated** — works through the existing wake-word/hotkey listener and
   `/api/voice/command`, same as other tools.
4. **Privacy** — only search queries / Spotify requests leave the laptop; email
   credentials and personal memory stay local; server stays localhost-only.
5. **Graceful degradation** — missing libraries or Spotify login never break the
   rest of Sonu; it explains what's needed.

## Architecture

```
 Voice / chat ──► IntentRouter ──► _run_action ──► existing tools (business/tasks/email/pc/chat)
                                                ├ web.search / web.price        (new, online)
                                                └ music.play/pause/next/resume  (new, Spotify)
```

Two new modules, plus small edits to `intent.py` (new tools + rules) and
`app.py` (new branches in `_run_action`).

## Components

### 1. Web tool — `sonu_core/web.py`
- `search(query: str, max_results: int = 5) -> list[dict]` → results
  `{title, snippet, url}` using DuckDuckGo (`ddgs` library).
- `price(item: str) -> dict` → `{query, answer, results, confident: bool}`:
  runs `search(f"{item} price")`, extracts a best-effort price summary from
  snippets, sets `confident` if a currency-like value is found.
- `open_page(query: str) -> bool` → opens a shopping/search URL in the browser
  (`webbrowser.open`).
- Injected `searcher` callable so tests use a fake (no network).

### 2. Music tool — `sonu_core/music.py`
- `SpotifyClient(config_store)` wrapping `spotipy`:
  - OAuth Authorization Code flow with a local redirect and cached token
    (`~/.sonu/spotify_cache`), one-time browser approval.
  - `play(query) -> dict` — search track, start playback of the top result on the
    active device (transfer if needed).
  - `pause()`, `resume()`, `next()`.
  - `available() -> bool` / clear error strings when not configured.
- Credentials + token under `~/.sonu/` (gitignored).
- Injected `sp` (spotipy client) so tests use a fake.

### 3. Intent router — `sonu_core/intent.py` (modify)
- Add tools to `TOOLS`: `web.search`, `web.price`, `music.play`, `music.pause`,
  `music.next`, `music.resume`.
- Extend `SYSTEM` prompt arg hints.
- Extend `_rule_route` (order matters so business "how much did I make" still
  routes to `business.report`):
  - `play|song|music|spotify` → `music.play` (unless `pause`/`stop`/`next`/`resume`)
  - `pause` + music → `music.pause`; `next`/`skip` + music → `music.next`
  - `price|cost|how much is|how much does` → `web.price`
  - `search|look up|who is|what is|news about|tell me about` → `web.search`

### 4. App wiring — `sonu_core/app.py` (modify)
- New branches in `_run_action`:
  - `web.price`: `res = web.price(item)`; reply spoken answer; if `not confident`
    call `web.open_page(item)`. Return a short spoken string.
  - `web.search`: `web.search(query)`; speak top 1-2 snippet summaries; if empty,
    open browser.
  - `music.play/pause/next/resume`: call `music` client; return spoken status.
- Instantiate `SpotifyClient` lazily; guard import errors.

### 5. Dependencies — `requirements-online.txt` (new)
```
ddgs>=6
spotipy>=2.23
```

## Setup (one-time, Spotify)

1. Create an app at `developer.spotify.com` → add redirect URI
   `http://127.0.0.1:8888/callback`.
2. Save Client ID/Secret into `~/.sonu/spotify.json`
   (`{"client_id": "...", "client_secret": "...", "redirect_uri": "..."}`).
3. First "play" command opens the browser once to approve; token is cached.
4. Keep the Spotify app open on a device as the active player.

## Data flow (examples)

- "what's the price of iPhone 15" → route `web.price` → DuckDuckGo → speak best
  price + open link if unsure.
- "search who invented the telephone" → `web.search` → speak top result.
- "play Shape of You on Spotify" → `music.play` → search track → start playback →
  "Playing Shape of You."
- "pause the music" / "next song" → `music.pause` / `music.next`.

## Error handling

- `ddgs` not installed → "Online search isn't set up. Install requirements-online."
- No results → "I couldn't find that; opening the browser." + `open_page`.
- Spotify not configured / not logged in → "Spotify isn't set up yet — run setup."
- No active Spotify device → "Open Spotify on a device first."
- Network error / timeout → spoken "Couldn't reach the internet right now."
- All exceptions caught in `_run_action`; the app never crashes.

## Testing

- `tests/test_web.py` — `search`/`price` with an injected fake searcher (confident
  and not-confident price cases); `open_page` with mocked `webbrowser`.
- `tests/test_music.py` — `SpotifyClient` with a fake spotipy client: play/pause/
  next/resume map to correct API calls; not-configured path returns a clear error.
- `tests/test_intent.py` — new rules: price, search, play, pause/next; ensure
  "how much did I make this week" still routes to `business.report`.
- `tests/test_voice_api.py` — `/api/voice/command` routes `web.price` and
  `music.play` with monkeypatched modules; graceful when unconfigured.
- Existing 57 tests must continue to pass.

## Non-goals (v1)

- Scraping Amazon/Flipkart directly; purchasing.
- Spotify volume/queue/playlist management (play/pause/next/resume only).
- Authenticating the local API (still localhost-only; auth is a future step
  before any remote/mobile exposure).

## Success criteria

- "what's the price of <item>" speaks a price and opens a link when unsure.
- "search / who is / latest news on X" speaks a short answer from the web.
- "play <song>" starts playback on Spotify; "pause"/"next"/"resume" work.
- Missing deps or Spotify not set up → clear spoken message, app keeps working.
- Email/personal data never leave the machine; only search text/Spotify calls do.
