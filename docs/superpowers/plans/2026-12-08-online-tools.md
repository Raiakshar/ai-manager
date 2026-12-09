# Sonu Online Tools Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add voice-driven web search / price lookup and full Spotify playback control to Sonu as new intent-routed tools.

**Architecture:** Two new modules — `sonu_core/web.py` (DuckDuckGo search/price via `ddgs`) and `sonu_core/music.py` (`SpotifyClient` over `spotipy`). Wire them as new tools in `sonu_core/intent.py` and new branches in `sonu_core/app.py::_run_action`. Everything is dependency-injected so tests need no network or keys.

**Tech Stack:** Python 3, FastAPI, pytest, `ddgs`, `spotipy` (optional). Ollama stays the local brain.

## Global Constraints

- Local-first: only the new web/music tools make outbound network calls (search text / Spotify request). Email and personal memory stay local. Server keeps binding `127.0.0.1`.
- Graceful degradation: missing `ddgs`/`spotipy` or missing Spotify config must never break existing UI/API; return a clear spoken error.
- All exceptions are caught inside `_run_action`; the app never crashes.
- Spotify creds/token live under `~/.sonu/` and stay gitignored.
- Test command: `.venv/bin/python -m pytest tests -q --import-mode=importlib` (run from the `sonu` project root).
- Follow existing store/module patterns; no code comments unless required for clarity.

---

### Task 1: Web search + price module

**Files:**
- Create: `sonu_core/web.py`
- Test: `tests/test_web.py`

**Interfaces:**
- Produces:
  - `search(query: str, max_results: int = 5, searcher=None) -> list[dict]` (dicts: `{title, snippet, url}`)
  - `price(item: str, searcher=None) -> dict` (`{query, answer, results, confident}`)
  - `open_page(query: str) -> bool`
  - `available() -> bool`
- `searcher` signature: `searcher(query, max_results=5) -> list[dict]`.

- [ ] **Step 1: Write the failing test** — `tests/test_web.py`

```python
from __future__ import annotations

from sonu_core import web


def test_search_with_fake():
    fake = lambda q, max_results=5: [{"title": "A", "snippet": "s", "url": "u"}]
    res = web.search("phone", searcher=fake)
    assert res[0]["title"] == "A"


def test_price_confident():
    fake = lambda q, max_results=5: [
        {"title": "iPhone", "snippet": "Price Rs 79,900 at StoreX", "url": "u"}
    ]
    r = web.price("iPhone", searcher=fake)
    assert r["confident"] is True
    assert "79" in r["answer"]


def test_price_not_confident():
    fake = lambda q, max_results=5: [
        {"title": "iPhone", "snippet": "Latest reviews and specs", "url": "u"}
    ]
    r = web.price("iPhone", searcher=fake)
    assert r["confident"] is False


def test_search_handles_error():
    def boom(q, max_results=5):
        raise RuntimeError("net down")
    assert web.search("x", searcher=boom) == []


def test_open_page_uses_browser(monkeypatch):
    called = {}

    def fake_open(url):
        called["url"] = url
        return True

    monkeypatch.setattr(web.webbrowser, "open", fake_open)
    assert web.open_page("iphone price") is True
    assert "iphone+price" in called["url"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_web.py -q --import-mode=importlib`
Expected: FAIL (ModuleNotFoundError: sonu_core.web)

- [ ] **Step 3: Write minimal implementation** — `sonu_core/web.py`

```python
"""Online web search and price lookup via DuckDuckGo (optional dependency)."""

from __future__ import annotations

import re
import webbrowser
from urllib.parse import quote_plus

_PRICE_RE = re.compile(
    r"(?:₹|rs\.?|inr|\$|usd|€|eur|£|gbp)\s?\d[\d,]*(?:\.\d+)?", re.I
)


def _default_searcher(query: str, max_results: int = 5) -> list[dict]:
    from ddgs import DDGS

    results = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=max_results):
            results.append({
                "title": r.get("title", ""),
                "snippet": r.get("body", ""),
                "url": r.get("href", ""),
            })
    return results


def search(query: str, max_results: int = 5, searcher=None) -> list[dict]:
    if not query:
        return []
    fn = searcher or _default_searcher
    try:
        return fn(query, max_results=max_results)
    except Exception:  # noqa: BLE001
        return []


def price(item: str, searcher=None) -> dict:
    results = search(f"{item} price", max_results=5, searcher=searcher)
    answer = ""
    confident = False
    for r in results:
        text = f"{r.get('title', '')} {r.get('snippet', '')}"
        if _PRICE_RE.search(text):
            answer = r.get("snippet") or r.get("title") or ""
            confident = True
            break
    if not answer and results:
        answer = results[0].get("snippet") or results[0].get("title") or ""
    return {"query": item, "answer": answer, "results": results, "confident": confident}


def open_page(query: str) -> bool:
    url = "https://duckduckgo.com/?q=" + quote_plus(query)
    try:
        return bool(webbrowser.open(url))
    except Exception:  # noqa: BLE001
        return False


def available() -> bool:
    try:
        import ddgs  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_web.py -q --import-mode=importlib`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add sonu_core/web.py tests/test_web.py
git commit -m "feat(web): DuckDuckGo search + price lookup with browser fallback"
```

---

### Task 2: Spotify music module

**Files:**
- Create: `sonu_core/music.py`
- Test: `tests/test_music.py`

**Interfaces:**
- Produces: `SpotifyClient(sp=None)` with `available() -> bool`, `play(query) -> dict`, `pause() -> dict`, `resume() -> dict`, `next() -> dict`. All return `{"ok": bool, ...}`; failures include `error`.
- Consumes: config JSON at `~/.sonu/spotify.json` (`client_id`, `client_secret`, `redirect_uri`).

- [ ] **Step 1: Write the failing test** — `tests/test_music.py`

```python
from __future__ import annotations

from sonu_core.music import SpotifyClient


class FakeSp:
    def __init__(self):
        self.calls = []

    def search(self, q, type, limit):
        return {"tracks": {"items": [{"uri": "spotify:track:1", "name": "Song"}]}}

    def devices(self):
        return {"devices": [{"id": "dev1", "is_active": True}]}

    def start_playback(self, **kwargs):
        self.calls.append(("start", kwargs))

    def pause_playback(self):
        self.calls.append(("pause",))

    def next_track(self):
        self.calls.append(("next",))


def test_play_starts_track():
    sp = FakeSp()
    client = SpotifyClient(sp=sp)
    result = client.play("Song")
    assert result["ok"] is True
    assert result["playing"] == "Song"
    assert sp.calls[0][0] == "start"
    assert sp.calls[0][1]["uris"] == ["spotify:track:1"]


def test_pause_next_resume():
    sp = FakeSp()
    client = SpotifyClient(sp=sp)
    assert client.pause()["ok"] is True
    assert client.next()["ok"] is True
    assert client.resume()["ok"] is True
    assert [c[0] for c in sp.calls] == ["pause", "next", "start"]


def test_unconfigured_is_graceful(monkeypatch, tmp_path):
    monkeypatch.setenv("SONU_HOME", str(tmp_path))
    client = SpotifyClient()
    assert client.available() is False
    result = client.play("anything")
    assert result["ok"] is False
    assert "error" in result
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_music.py -q --import-mode=importlib`
Expected: FAIL (ModuleNotFoundError: sonu_core.music)

- [ ] **Step 3: Write minimal implementation** — `sonu_core/music.py`

```python
"""Spotify playback control via the Spotify Web API (spotipy, optional)."""

from __future__ import annotations

import json
import os
from pathlib import Path

SCOPE = "user-modify-playback-state user-read-playback-state"


def _home() -> Path:
    return Path(os.environ.get("SONU_HOME", str(Path.home() / ".sonu")))


def load_config() -> dict:
    try:
        return json.loads((_home() / "spotify.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


class SpotifyClient:
    def __init__(self, sp=None):
        if sp is not None:
            self._sp = sp
            self._error = None
            return
        self._sp, self._error = self._build()

    def _build(self):
        cfg = load_config()
        if not (cfg.get("client_id") and cfg.get("client_secret")):
            return None, "Spotify isn't set up yet."
        try:
            from spotipy import Spotify
            from spotipy.oauth2 import SpotifyOAuth

            auth = SpotifyOAuth(
                client_id=cfg["client_id"],
                client_secret=cfg["client_secret"],
                redirect_uri=cfg.get("redirect_uri", "http://127.0.0.1:8888/callback"),
                scope=SCOPE,
                cache_path=str(_home() / "spotify_cache"),
            )
            return Spotify(auth_manager=auth), None
        except Exception as e:  # noqa: BLE001
            return None, f"Spotify setup error: {e}"

    def available(self) -> bool:
        return self._sp is not None

    def _device(self):
        try:
            devices = self._sp.devices().get("devices", [])
            for d in devices:
                if d.get("is_active"):
                    return d["id"]
            if devices:
                return devices[0]["id"]
        except Exception:  # noqa: BLE001
            return None
        return None

    def play(self, query: str) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            res = self._sp.search(q=query, type="track", limit=1)
            items = res.get("tracks", {}).get("items", [])
            if not items:
                return {"ok": False, "error": "No track found."}
            track = items[0]
            kwargs = {"uris": [track["uri"]]}
            device = self._device()
            if device:
                kwargs["device_id"] = device
            self._sp.start_playback(**kwargs)
            return {"ok": True, "playing": track.get("name", "")}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"Spotify playback failed: {e}"}

    def pause(self) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            self._sp.pause_playback()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def resume(self) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            self._sp.start_playback()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def next(self) -> dict:
        if not self._sp:
            return {"ok": False, "error": self._error}
        try:
            self._sp.next_track()
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_music.py -q --import-mode=importlib`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add sonu_core/music.py tests/test_music.py
git commit -m "feat(music): Spotify playback client with graceful unconfigured path"
```

---

### Task 3: Intent routing for online tools

**Files:**
- Modify: `sonu_core/intent.py` (TOOLS list, SYSTEM prompt, `_rule_route`)
- Test: `tests/test_intent.py` (append tests)

**Interfaces:**
- Consumes: existing `Action`, `route`, `_rule_route`.
- Produces: new tools `web.search`, `web.price`, `music.play`, `music.pause`, `music.next`, `music.resume`; rule args `{item}` for `web.price`, `{query}` for `web.search`/`music.play`.

- [ ] **Step 1: Append failing tests** — add to `tests/test_intent.py`

```python
def test_rule_routes_price():
    action = route("what is the price of iPhone 15", llm=_fake_llm("{}"))
    assert action.tool == "web.price"
    assert "iphone" in action.args["item"].lower()


def test_rule_routes_search():
    action = route("search who invented the telephone", llm=_fake_llm("{}"))
    assert action.tool == "web.search"
    assert "telephone" in action.args["query"].lower()


def test_rule_routes_music_play():
    action = route("play Shape of You on Spotify", llm=_fake_llm("{}"))
    assert action.tool == "music.play"
    assert "shape of you" in action.args["query"].lower()


def test_rule_routes_music_controls():
    assert route("pause the music", llm=_fake_llm("{}")).tool == "music.pause"
    assert route("next song", llm=_fake_llm("{}")).tool == "music.next"


def test_report_still_wins_over_price():
    action = route("how much did I make this week", llm=_fake_llm("{}"))
    assert action.tool == "business.report"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_intent.py -q --import-mode=importlib`
Expected: FAIL (new rules not present; e.g. returns wrong tool)

- [ ] **Step 3: Update `TOOLS`** — replace the `TOOLS = [...]` block

```python
TOOLS = [
    "chat", "email.check", "tasks.add", "tasks.list", "tasks.complete",
    "computer.run", "business.sale", "business.expense", "business.report",
    "business.customers", "web.search", "web.price",
    "music.play", "music.pause", "music.next", "music.resume",
]
```

- [ ] **Step 4: Extend `SYSTEM` prompt** — append these hints to the existing `SYSTEM` string (before the closing paren):

```python
    " web.search {query}; web.price {item}; music.play {query}; "
    "music.pause {}; music.next {}; music.resume {}."
```

- [ ] **Step 5: Replace `_rule_route`** with the ordered version

```python
def _clean_query(text: str, prefixes: str) -> str:
    q = re.sub(
        r"^(hey sonu[, ]*)?(please )?(" + prefixes + r")\s+", "", text.lower()
    ).strip()
    return q or text


def _rule_route(text: str) -> Action:
    low = text.lower()
    music_words = any(w in low for w in ("music", "song", "spotify", "track"))

    if music_words and any(w in low for w in ("pause", "stop", "resume", "continue")):
        if any(w in low for w in ("resume", "continue")):
            return Action("music.resume", {})
        return Action("music.pause", {})
    if music_words and any(w in low for w in ("next", "skip")):
        return Action("music.next", {})
    if any(w in low for w in ("play ", "song", "music", "spotify")) and "play" in low:
        query = _clean_query(text, r"play( the song)?")
        query = re.sub(r"\s+on spotify.*$", "", query).strip() or query
        return Action("music.play", {"query": query})

    if "email" in low or "mail" in low or "inbox" in low:
        return Action("email.check", {})
    if "customer" in low:
        return Action("business.customers", {})
    if any(w in low for w in ("remind", "task", "todo", "to do")):
        title = re.sub(
            r"^(hey sonu[, ]*)?(please )?(remind me to|add (a )?task|todo)[:\s]*",
            "", low,
        ).strip()
        return Action("tasks.add", {"title": title or text})
    if any(w in low for w in ("report", "revenue", "profit", "earn", "made", "income")):
        return Action("business.report", {"period": _period(low)})
    if any(w in low for w in ("price", "cost", "how much is", "how much does", "rate of")):
        item = _clean_query(
            text,
            r"(what'?s the price of|what is the price of|price of|how much is|"
            r"how much does|how much are|cost of|rate of)",
        )
        return Action("web.price", {"item": item})
    if any(w in low for w in ("sale", "sold")):
        amount = _first_number(low)
        return Action("business.sale", {"amount": amount} if amount else {})
    if any(w in low for w in ("spent", "expense", "bought", "paid")):
        amount = _first_number(low)
        return Action("business.expense", {"amount": amount} if amount else {})
    if any(w in low for w in ("search", "look up", "lookup", "who is", "who was",
                              "what is", "what's", "news about", "news on",
                              "tell me about")):
        query = _clean_query(
            text,
            r"(search for|search|look up|lookup|who is|who was|what is|what'?s|"
            r"news about|news on|tell me about)",
        )
        return Action("web.search", {"query": query})
    if any(low.startswith(w) or f" {w}" in low for w in ("open ", "run ", "launch ", "start ")):
        return Action("computer.run", {"command": text})
    return Action("chat", {"message": text})
```

- [ ] **Step 6: Run intent tests**

Run: `.venv/bin/python -m pytest tests/test_intent.py -q --import-mode=importlib`
Expected: PASS (all intent tests, including pre-existing)

- [ ] **Step 7: Commit**

```bash
git add sonu_core/intent.py tests/test_intent.py
git commit -m "feat(intent): route web search/price and Spotify commands"
```

---

### Task 4: Wire online tools into the API

**Files:**
- Modify: `sonu_core/app.py` (imports, `_get_music`, `_run_action` branches)
- Test: `tests/test_voice_api.py` (append tests)

**Interfaces:**
- Consumes: `web.price`/`web.search`/`web.open_page` (Task 1), `SpotifyClient` (Task 2), `intent.route`/`Action` (Task 3).
- Produces: `_get_music()` returning a `SpotifyClient`; `_run_action` handles `web.*` and `music.*`.

- [ ] **Step 1: Append failing tests** — add to `tests/test_voice_api.py`

```python
def test_voice_command_web_price(monkeypatch):
    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("web.price", {"item": "iPhone"}))
    monkeypatch.setattr(app_module.web, "price",
                        lambda item: {"answer": "Rs 79900", "confident": True,
                                      "results": [], "query": item})
    res = client.post("/api/voice/command", json={"text": "price of iphone"})
    assert res.status_code == 200
    assert "79900" in res.json()["reply"]


def test_voice_command_web_price_opens_browser(monkeypatch):
    opened = {}
    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("web.price", {"item": "iPhone"}))
    monkeypatch.setattr(app_module.web, "price",
                        lambda item: {"answer": "reviews", "confident": False,
                                      "results": [], "query": item})
    monkeypatch.setattr(app_module.web, "open_page", lambda q: opened.setdefault("q", q) or True)
    client.post("/api/voice/command", json={"text": "price of iphone"})
    assert opened["q"] == "iPhone"


def test_voice_command_music_play(monkeypatch):
    class FakeMusic:
        def play(self, query):
            return {"ok": True, "playing": "Song"}

    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("music.play", {"query": "Song"}))
    monkeypatch.setattr(app_module, "_get_music", lambda: FakeMusic())
    res = client.post("/api/voice/command", json={"text": "play song"})
    assert "Song" in res.json()["reply"]


def test_voice_command_music_unconfigured(monkeypatch):
    class FakeMusic:
        def play(self, query):
            return {"ok": False, "error": "Spotify isn't set up yet."}

    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("music.play", {"query": "Song"}))
    monkeypatch.setattr(app_module, "_get_music", lambda: FakeMusic())
    res = client.post("/api/voice/command", json={"text": "play song"})
    assert "Spotify" in res.json()["reply"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_voice_api.py -q --import-mode=importlib`
Expected: FAIL (no `web` attr on app module / no `_get_music`)

- [ ] **Step 3: Add imports** — in `sonu_core/app.py`, extend the import block

```python
from . import chat
from . import intent
from . import web
from .business import BusinessStore, default_business
from .music import SpotifyClient
```

- [ ] **Step 4: Add the lazy Spotify getter** — after the `_listener = None` line

```python
_music_client = None


def _get_music() -> "SpotifyClient":
    global _music_client
    if _music_client is None:
        _music_client = SpotifyClient()
    return _music_client
```

- [ ] **Step 5: Add `_run_action` branches** — inside `_run_action`, immediately after the `computer.run` block and before the `business.sale` block

```python
        if tool == "web.price":
            item = args.get("item") or args.get("query") or ""
            result = web.price(item)
            answer = (result.get("answer") or "").strip() or "I couldn't find a price."
            if not result.get("confident") and item:
                web.open_page(item)
                answer += " I also opened a search in your browser."
            return answer
        if tool == "web.search":
            query = args.get("query") or ""
            results = web.search(query)
            if not results:
                if query:
                    web.open_page(query)
                return "I couldn't find that, so I opened a browser search."
            top = results[0]
            return (top.get("snippet") or top.get("title") or "")[:300]
        if tool in ("music.play", "music.pause", "music.next", "music.resume"):
            client_ = _get_music()
            if tool == "music.play":
                result = client_.play(args.get("query") or "")
                if result.get("ok"):
                    return f"Playing {result.get('playing', '')}."
            elif tool == "music.pause":
                result = client_.pause()
                if result.get("ok"):
                    return "Paused the music."
            elif tool == "music.next":
                result = client_.next()
                if result.get("ok"):
                    return "Skipped to the next track."
            else:
                result = client_.resume()
                if result.get("ok"):
                    return "Resumed the music."
            return result.get("error") or "Spotify command failed."
```

- [ ] **Step 6: Run voice API tests**

Run: `.venv/bin/python -m pytest tests/test_voice_api.py -q --import-mode=importlib`
Expected: PASS (all voice API tests)

- [ ] **Step 7: Run full suite**

Run: `.venv/bin/python -m pytest tests -q --import-mode=importlib`
Expected: all pass (existing + new)

- [ ] **Step 8: Commit**

```bash
git add sonu_core/app.py tests/test_voice_api.py
git commit -m "feat(voice): route web search/price and Spotify through _run_action"
```

---

### Task 5: Optional deps + docs

**Files:**
- Create: `requirements-online.txt`
- Modify: `README.md` (Online tools + Spotify setup section)

**Interfaces:** none (config/docs only).

- [ ] **Step 1: Create `requirements-online.txt`**

```
# Optional online tools. Install only if you want web search + Spotify.
ddgs>=6
spotipy>=2.23
```

- [ ] **Step 2: Add a README section** — after the "Voice Manager (v0.2)" section

```markdown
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
```

- [ ] **Step 3: Verify nothing broke**

Run: `.venv/bin/python -m pytest tests -q --import-mode=importlib`
Expected: all pass

- [ ] **Step 4: Commit**

```bash
git add requirements-online.txt README.md
git commit -m "docs: online tools usage + Spotify setup; optional deps"
```

---

## Self-Review

**Spec coverage:**
- Web search + price + browser fallback → Task 1 + Task 4 branches.
- Spotify full control (play/pause/next/resume) → Task 2 + Task 4 branches.
- Voice routing for all new tools, business-report precedence preserved → Task 3.
- Privacy/local-first + graceful degradation → Tasks 1, 2, 4 constraints.
- Optional deps + setup instructions → Task 5.
- Tests (no network/keys) → Tasks 1-4 use injected fakes; existing tests preserved.

**Placeholder scan:** no TBD/TODO; every step has concrete code/commands.

**Type consistency:** `web.search(query, max_results, searcher)`, `web.price(item, searcher)`, `web.open_page(query)`, `SpotifyClient.play/pause/resume/next`, `_get_music()`, and intent args `{item}`/`{query}` are used consistently across tasks.
