# Sonu Voice Manager Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an always-on, locally-run voice manager to Sonu: wake word + hotkey, spoken intent routing, and a business tracker (sales/expenses/reports).

**Architecture:** Three new modules (`business.py`, `intent.py`, `voice/listener.py`) plus a small config store, wired into the existing FastAPI `app.py`. Everything degrades gracefully when optional audio deps are absent. All actions sit behind JSON endpoints so a phone client can attach later.

**Tech Stack:** Python 3, FastAPI, pytest, Ollama (local LLM), JSON-file stores. Optional: vosk, sounddevice, numpy, pynput, faster-whisper (already used).

## Global Constraints

- Fully local: no cloud, no API keys, no network calls except localhost Ollama.
- Graceful degradation: missing optional audio deps must never break existing UI/API.
- Stores live under `SONU_HOME` (default `~/.sonu`), thread-locked, JSON.
- Follow existing patterns in `sonu_core/tasks.py` (lock + `_read`/`_write`) and `app.py` (`JSONResponse` errors).
- Money amounts are positive floats rounded to 2 decimals; invalid -> `ValueError`.
- Do NOT add code comments unless required for clarity.
- Run tests with `python -m pytest -q` from the `sonu` project root.

---

### Task 1: Business tracker store

**Files:**
- Create: `sonu_core/business.py`
- Test: `tests/test_business.py`

**Interfaces:**
- Produces: `BusinessStore(path)`, `default_business()`, `BusinessStore.add_sale(amount, category="", note="", customer="") -> dict`, `add_expense(...) -> dict`, `transactions(period="all") -> list[dict]`, `summary(period="day") -> dict`, `add_customer(name, phone="", notes="") -> dict`, `list_customers() -> list[dict]`.

- [ ] **Step 1: Write the failing test** — `tests/test_business.py`

```python
from __future__ import annotations

import json

import pytest

from sonu_core.business import BusinessStore


def test_add_sale_and_expense(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    sale = store.add_sale(500, category="coffee")
    assert sale["type"] == "sale"
    assert sale["amount"] == 500.0
    store.add_expense(120.5, category="supplies")
    txs = store.transactions()
    assert len(txs) == 2


def test_summary_totals(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    store.add_sale(500)
    store.add_sale(300)
    store.add_expense(200)
    s = store.summary("day")
    assert s["revenue"] == 800.0
    assert s["expenses"] == 200.0
    assert s["profit"] == 600.0
    assert s["count"] == 3


def test_invalid_amount_raises(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    with pytest.raises(ValueError):
        store.add_sale(-5)
    with pytest.raises(ValueError):
        store.add_sale("not money")


def test_period_filter_excludes_old(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    store.add_sale(100)
    data = json.loads((tmp_path / "business.json").read_text())
    data["transactions"][0]["ts"] = 0  # long ago
    (tmp_path / "business.json").write_text(json.dumps(data))
    assert store.transactions("day") == []
    assert len(store.transactions("all")) == 1


def test_customers(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    c = store.add_customer("Ravi", phone="999")
    assert c["name"] == "Ravi"
    assert store.list_customers()[0]["id"] == c["id"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_business.py -q`
Expected: FAIL (ModuleNotFoundError: sonu_core.business)

- [ ] **Step 3: Write minimal implementation** — `sonu_core/business.py`

```python
"""Local business tracker (sales, expenses, customers) backed by JSON."""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

PERIOD_SECONDS = {"day": 86400, "week": 7 * 86400, "month": 30 * 86400}
DEFAULT_CURRENCY = "INR"


def _validate_amount(amount: Any) -> float:
    try:
        value = float(amount)
    except (TypeError, ValueError):
        raise ValueError("amount must be a number")
    if value <= 0:
        raise ValueError("amount must be a positive number")
    return round(value, 2)


def _cutoff(period: str | None) -> float | None:
    if not period or period == "all":
        return None
    secs = PERIOD_SECONDS.get(period)
    if secs is None:
        raise ValueError(f"unknown period: {period}")
    return time.time() - secs


class BusinessStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self._write({"transactions": [], "customers": []})

    def _read(self) -> dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            data.setdefault("transactions", [])
            data.setdefault("customers", [])
            return data
        except (json.JSONDecodeError, FileNotFoundError):
            return {"transactions": [], "customers": []}

    def _write(self, data: dict[str, Any]) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, default=str)

    def _add_tx(self, tx_type: str, amount: Any, category: str = "",
                note: str = "", customer: str = "") -> dict[str, Any]:
        value = _validate_amount(amount)
        tx = {
            "id": uuid.uuid4().hex[:12],
            "type": tx_type,
            "amount": value,
            "currency": DEFAULT_CURRENCY,
            "category": category or ("sales" if tx_type == "sale" else "general"),
            "note": note,
            "customer": customer,
            "ts": time.time(),
        }
        with self._lock:
            data = self._read()
            data["transactions"].append(tx)
            self._write(data)
        return tx

    def add_sale(self, amount: Any, category: str = "", note: str = "",
                 customer: str = "") -> dict[str, Any]:
        return self._add_tx("sale", amount, category, note, customer)

    def add_expense(self, amount: Any, category: str = "", note: str = "",
                    customer: str = "") -> dict[str, Any]:
        return self._add_tx("expense", amount, category, note, customer)

    def transactions(self, period: str = "all") -> list[dict[str, Any]]:
        cutoff = _cutoff(period)
        with self._lock:
            txs = self._read()["transactions"]
        if cutoff is None:
            return txs
        return [t for t in txs if t["ts"] >= cutoff]

    def summary(self, period: str = "day") -> dict[str, Any]:
        txs = self.transactions(period)
        revenue = sum(t["amount"] for t in txs if t["type"] == "sale")
        expenses = sum(t["amount"] for t in txs if t["type"] == "expense")
        cats: dict[tuple[str, str], float] = {}
        for t in txs:
            key = (t["type"], t["category"])
            cats[key] = cats.get(key, 0.0) + t["amount"]
        top = [
            {"type": k[0], "category": k[1], "amount": round(v, 2)}
            for k, v in sorted(cats.items(), key=lambda kv: kv[1], reverse=True)[:5]
        ]
        return {
            "period": period,
            "revenue": round(revenue, 2),
            "expenses": round(expenses, 2),
            "profit": round(revenue - expenses, 2),
            "count": len(txs),
            "top_categories": top,
        }

    def add_customer(self, name: str, phone: str = "", notes: str = "") -> dict[str, Any]:
        customer = {
            "id": uuid.uuid4().hex[:12],
            "name": (name or "").strip(),
            "phone": phone,
            "notes": notes,
            "created_at": time.time(),
        }
        with self._lock:
            data = self._read()
            data["customers"].append(customer)
            self._write(data)
        return customer

    def list_customers(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()["customers"]


def default_business() -> BusinessStore:
    home = os.environ.get("SONU_HOME", str(Path.home() / ".sonu"))
    return BusinessStore(Path(home) / "business.json")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_business.py -q`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add sonu_core/business.py tests/test_business.py
git commit -m "feat(business): local sales/expenses/customers tracker"
```

---

### Task 2: Intent router

**Files:**
- Create: `sonu_core/intent.py`
- Test: `tests/test_intent.py`

**Interfaces:**
- Produces: `Action(tool: str, args: dict)`, `route(transcript: str, *, llm=None, model=None, url=...) -> Action`, `contains_wake(phrase: str, text: str) -> bool`, `TOOLS: list[str]`.
- Consumes: nothing from earlier tasks.

- [ ] **Step 1: Write the failing test** — `tests/test_intent.py`

```python
from __future__ import annotations

from sonu_core.intent import Action, route


def _fake_llm(reply):
    def _call(transcript, model, url):
        return reply
    return _call


def test_llm_routes_to_tool():
    action = route("log a sale of five hundred",
                   llm=_fake_llm('{"tool": "business.sale", "args": {"amount": 500}}'))
    assert action.tool == "business.sale"
    assert action.args["amount"] == 500


def test_invalid_json_falls_back_to_rules():
    action = route("check my email", llm=_fake_llm("not json at all"))
    assert action.tool == "email.check"


def test_rule_routes_sale_with_amount():
    action = route("log a sale of 250 for coffee", llm=_fake_llm("{}"))
    assert action.tool == "business.sale"
    assert action.args["amount"] == 250.0


def test_rule_routes_task():
    action = route("remind me to call the supplier", llm=_fake_llm("{}"))
    assert action.tool == "tasks.add"
    assert "supplier" in action.args["title"]


def test_rule_routes_report_period():
    action = route("how much did I make this week", llm=_fake_llm("{}"))
    assert action.tool == "business.report"
    assert action.args["period"] == "week"


def test_defaults_to_chat():
    action = route("tell me a joke", llm=_fake_llm("{}"))
    assert action.tool == "chat"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_intent.py -q`
Expected: FAIL (ModuleNotFoundError: sonu_core.intent)

- [ ] **Step 3: Write minimal implementation** — `sonu_core/intent.py`

```python
"""Turn a spoken sentence into one concrete action (tool + args).

Primary path asks the local Ollama model for strict JSON; on any failure it
falls back to deterministic keyword rules so the feature still works offline.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:7b"

TOOLS = [
    "chat", "email.check", "tasks.add", "tasks.list", "tasks.complete",
    "computer.run", "business.sale", "business.expense", "business.report",
    "business.customers",
]

SYSTEM = (
    "You are Sonu's intent router. Convert the user's spoken command into ONE "
    "tool call. Tools: " + ", ".join(TOOLS) + ". "
    "Reply with ONLY minified JSON of the form {\"tool\": \"<tool>\", \"args\": {}} "
    "and nothing else. Args per tool: tasks.add {title}; tasks.complete {query}; "
    "business.sale {amount, category?, note?}; business.expense {amount, "
    "category?, note?}; business.report {period?}; computer.run {command}; "
    "for general questions use chat {message}."
)


@dataclass
class Action:
    tool: str
    args: dict = field(default_factory=dict)


def contains_wake(phrase: str, text: str) -> bool:
    if not phrase or not text:
        return False
    return phrase.lower().strip() in text.lower()


def _llm_json(transcript: str, model: str | None, url: str) -> str:
    body = json.dumps({
        "model": model or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": transcript},
        ],
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        url + "/api/chat", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.loads(res.read().decode())
    return data.get("message", {}).get("content", "")


def _parse(text: str) -> Action | None:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None
    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    tool = obj.get("tool")
    if tool not in TOOLS:
        return None
    args = obj.get("args") or {}
    if not isinstance(args, dict):
        args = {}
    return Action(tool, args)


def _first_number(text: str) -> float | None:
    match = re.search(r"\d+(?:\.\d+)?", text.replace(",", ""))
    return float(match.group(0)) if match else None


def _period(text: str) -> str:
    if "month" in text:
        return "month"
    if "week" in text:
        return "week"
    if "year" in text or "all time" in text:
        return "all"
    return "day"


def _rule_route(text: str) -> Action:
    low = text.lower()
    if "email" in low or "mail" in low or "inbox" in low:
        return Action("email.check", {})
    if any(w in low for w in ("remind", "task", "todo", "to do")):
        title = re.sub(
            r"^(hey sonu[, ]*)?(please )?(remind me to|add (a )?task|todo)[:\s]*",
            "", low,
        ).strip()
        return Action("tasks.add", {"title": title or text})
    if any(w in low for w in ("sale", "sold")):
        amount = _first_number(low)
        return Action("business.sale", {"amount": amount} if amount else {})
    if any(w in low for w in ("spent", "expense", "bought", "paid")):
        amount = _first_number(low)
        return Action("business.expense", {"amount": amount} if amount else {})
    if any(w in low for w in ("how much", "report", "profit", "earn", "made", "revenue")):
        return Action("business.report", {"period": _period(low)})
    if any(low.startswith(w) or f" {w}" in low for w in ("open ", "run ", "launch ", "start ")):
        return Action("computer.run", {"command": text})
    return Action("chat", {"message": text})


def route(transcript: str, *, llm=None, model: str | None = None,
          url: str = DEFAULT_URL) -> Action:
    caller = llm or _llm_json
    try:
        action = _parse(caller(transcript, model, url))
        if action is not None:
            return action
    except Exception:  # noqa: BLE001
        pass
    return _rule_route(transcript)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_intent.py -q`
Expected: PASS (6 passed)

- [ ] **Step 5: Commit**

```bash
git add sonu_core/intent.py tests/test_intent.py
git commit -m "feat(intent): voice command -> tool router with rule fallback"
```

---

### Task 3: Voice config store

**Files:**
- Create: `sonu_core/voice/config.py`
- Test: `tests/test_voice_config.py`

**Interfaces:**
- Produces: `VoiceConfig(path)`, `default_voice_config()`, `VoiceConfig.get() -> dict`, `VoiceConfig.set(**changes) -> dict`. Keys: `enabled` (bool), `wake_phrase` (str), `hotkey` (str), `model_path` (str).

- [ ] **Step 1: Write the failing test** — `tests/test_voice_config.py`

```python
from __future__ import annotations

from sonu_core.voice.config import VoiceConfig


def test_defaults(tmp_path):
    cfg = VoiceConfig(tmp_path / "voice.json").get()
    assert cfg["wake_phrase"] == "hey sonu"
    assert cfg["enabled"] is False


def test_set_persists(tmp_path):
    store = VoiceConfig(tmp_path / "voice.json")
    store.set(wake_phrase="jarvis", enabled=True)
    again = VoiceConfig(tmp_path / "voice.json").get()
    assert again["wake_phrase"] == "jarvis"
    assert again["enabled"] is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_voice_config.py -q`
Expected: FAIL (ImportError)

- [ ] **Step 3: Write minimal implementation** — `sonu_core/voice/config.py`

```python
"""Persisted voice-listener settings (wake phrase, hotkey, enabled)."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

DEFAULTS = {
    "enabled": False,
    "wake_phrase": "hey sonu",
    "hotkey": "<cmd>+<shift>+s",
    "model_path": "",
}


class VoiceConfig:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _read(self) -> dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {}
        merged = dict(DEFAULTS)
        merged.update({k: v for k, v in data.items() if k in DEFAULTS})
        return merged

    def get(self) -> dict[str, Any]:
        with self._lock:
            return self._read()

    def set(self, **changes: Any) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            for key, value in changes.items():
                if key in DEFAULTS and value is not None:
                    data[key] = value
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, default=str)
            return data


def default_voice_config() -> VoiceConfig:
    home = os.environ.get("SONU_HOME", str(Path.home() / ".sonu"))
    return VoiceConfig(Path(home) / "voice.json")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_voice_config.py -q`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add sonu_core/voice/config.py tests/test_voice_config.py
git commit -m "feat(voice): persisted listener config"
```

---

### Task 4: Voice listener (wake word + hotkey) with injectable engines

**Files:**
- Create: `sonu_core/voice/listener.py`
- Test: `tests/test_listener.py`

**Interfaces:**
- Produces: `VoiceListener(wake_engine, recorder, stt, tts, command_handler, hotkey=None)`, methods `start() -> dict`, `stop() -> dict`, `status() -> dict`, `trigger() -> str | None`, `_capture_once() -> str | None`, `contains_wake(phrase, text) -> bool`, `build_listener(config, stt, tts, command_handler) -> VoiceListener | None`, `voice_deps_available() -> bool`.
- Consumes: `contains_wake` may be re-exported here; `config` dict has `wake_phrase`, `hotkey`, `enabled`, `model_path`.

- [ ] **Step 1: Write the failing test** — `tests/test_listener.py`

```python
from __future__ import annotations

from sonu_core.voice.listener import VoiceListener, contains_wake


class FakeRecorder:
    def record(self):
        return "fake.wav"


class FakeSTT:
    def transcribe(self, path):
        return "check my email"


class FakeTTS:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)
        return True


class FakeWake:
    def __init__(self):
        self.closed = False

    def wait_for_wake(self, timeout=None):
        return False

    def close(self):
        self.closed = True


def _listener(replies=None):
    tts = FakeTTS()
    handler = lambda text: "You have 3 new emails."
    return (
        VoiceListener(
            wake_engine=FakeWake(), recorder=FakeRecorder(), stt=FakeSTT(),
            tts=tts, command_handler=handler,
        ),
        tts,
    )


def test_contains_wake():
    assert contains_wake("hey sonu", "Hey Sonu check mail")
    assert not contains_wake("hey sonu", "hello there")


def test_capture_once_speaks_reply():
    listener, tts = _listener()
    reply = listener._capture_once()
    assert reply == "You have 3 new emails."
    assert tts.spoken == ["You have 3 new emails."]


def test_capture_once_handles_silence():
    listener, tts = _listener()

    class EmptySTT:
        def transcribe(self, path):
            return ""

    listener._stt = EmptySTT()
    reply = listener._capture_once()
    assert reply is None
    assert tts.spoken and "catch" in tts.spoken[0].lower()


def test_start_stop_status():
    listener, _ = _listener()
    listener.start()
    assert listener.status()["running"] is True
    listener.stop()
    assert listener.status()["running"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_listener.py -q`
Expected: FAIL (ImportError)

- [ ] **Step 3: Write minimal implementation** — `sonu_core/voice/listener.py`

```python
"""Always-on voice listener: wake word + hotkey -> record -> STT -> handler.

Real audio engines (vosk/sounddevice/pynput) are optional. They are imported
lazily in build_listener so the rest of Sonu works when they are absent. The
core VoiceListener is dependency-injected and unit-tested with fakes.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path


def contains_wake(phrase: str, text: str) -> bool:
    if not phrase or not text:
        return False
    return phrase.lower().strip() in text.lower()


class VoiceListener:
    def __init__(self, *, wake_engine, recorder, stt, tts, command_handler,
                 hotkey=None, wake_phrase: str = "hey sonu"):
        self._wake_engine = wake_engine
        self._recorder = recorder
        self._stt = stt
        self._tts = tts
        self._command_handler = command_handler
        self._hotkey = hotkey
        self._wake_phrase = wake_phrase
        self._running = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def status(self) -> dict:
        return {
            "running": self._running,
            "wake_phrase": self._wake_phrase,
            "hotkey": getattr(self._hotkey, "combo", None),
        }

    def start(self) -> dict:
        if self._running:
            return self.status()
        self._running = True
        self._stop.clear()
        if self._hotkey is not None:
            self._hotkey.start(self.trigger)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self.status()

    def stop(self) -> dict:
        self._running = False
        self._stop.set()
        if self._hotkey is not None:
            self._hotkey.stop()
        if self._wake_engine is not None:
            self._wake_engine.close()
        return self.status()

    def trigger(self) -> str | None:
        try:
            return self._capture_once()
        except Exception:  # noqa: BLE001
            return None

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if self._wake_engine.wait_for_wake(timeout=1.0):
                    self._capture_once()
            except Exception:  # noqa: BLE001
                time.sleep(0.5)

    def _capture_once(self) -> str | None:
        path = self._recorder.record()
        text = self._stt.transcribe(path)
        if not text:
            self._tts.speak("I didn't catch that.")
            return None
        reply = self._command_handler(text)
        if reply:
            self._tts.speak(reply)
        return reply


class _VoskWakeEngine:
    def __init__(self, wake_phrase: str, model_path: str = ""):
        import json
        import queue

        import numpy as np  # noqa: F401
        import sounddevice as sd
        from vosk import KaldiRecognizer, Model

        self._sd = sd
        self._queue = queue
        self._wake = wake_phrase.lower().strip()
        model = Model(model_path) if model_path else Model(lang="en-us")
        self._rec = KaldiRecognizer(model, 16000)

    def wait_for_wake(self, timeout=None) -> bool:
        import json

        q = self._queue.Queue()

        def _cb(indata, frames, time_info, status):  # noqa: ANN001
            q.put(bytes(indata))

        with self._sd.RawInputStream(samplerate=16000, blocksize=8000,
                                     dtype="int16", channels=1, callback=_cb):
            while True:
                data = q.get()
                if self._rec.AcceptWaveform(data):
                    text = json.loads(self._rec.Result()).get("text", "")
                    if self._wake in text:
                        return True
                else:
                    partial = json.loads(self._rec.PartialResult()).get("partial", "")
                    if self._wake in partial:
                        return True

    def close(self) -> None:
        return None


class _MicRecorder:
    def __init__(self, max_seconds: float = 8.0, silence_seconds: float = 1.2):
        self.max_seconds = max_seconds
        self.silence_seconds = silence_seconds

    def record(self) -> Path:
        import wave

        import numpy as np
        import sounddevice as sd

        fs = 16000
        frames = []
        silent = 0
        total = 0
        block = int(fs * 0.1)
        with sd.InputStream(samplerate=fs, channels=1, dtype="int16") as stream:
            while total < self.max_seconds * fs:
                data, _ = stream.read(block)
                frames.append(data.copy())
                total += block
                if float(np.abs(data).mean()) < 200:
                    silent += block
                    if silent > self.silence_seconds * fs and total > fs:
                        break
                else:
                    silent = 0
        path = Path.home() / ".sonu" / "command.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(fs)
            for frame in frames:
                wf.writeframes(frame.tobytes())
        return path


class _Hotkey:
    def __init__(self, combo: str):
        self.combo = combo

    def start(self, callback) -> None:
        from pynput import keyboard

        self._listener = keyboard.GlobalHotKeys({self.combo: callback})
        self._listener.start()

    def stop(self) -> None:
        listener = getattr(self, "_listener", None)
        if listener is not None:
            listener.stop()


def voice_deps_available() -> bool:
    try:
        import numpy  # noqa: F401
        import sounddevice  # noqa: F401
        import vosk  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def build_listener(config: dict, stt, tts, command_handler):
    if not voice_deps_available():
        return None
    try:
        wake = _VoskWakeEngine(config.get("wake_phrase", "hey sonu"),
                               config.get("model_path", ""))
        recorder = _MicRecorder()
        hotkey = None
        try:
            import pynput  # noqa: F401
            hotkey = _Hotkey(config.get("hotkey", "<cmd>+<shift>+s"))
        except Exception:  # noqa: BLE001
            hotkey = None
        return VoiceListener(
            wake_engine=wake, recorder=recorder, stt=stt, tts=tts,
            command_handler=command_handler, hotkey=hotkey,
            wake_phrase=config.get("wake_phrase", "hey sonu"),
        )
    except Exception:  # noqa: BLE001
        return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_listener.py -q`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add sonu_core/voice/listener.py tests/test_listener.py
git commit -m "feat(voice): wake-word/hotkey listener with injectable engines"
```

---

### Task 5: Wire API endpoints + action executor

**Files:**
- Modify: `sonu_core/app.py` (imports at top; new helper `_run_action`, `_email_summary`, `_chat_reply`; new endpoints before `_include_static()`)
- Test: `tests/test_voice_api.py`

**Interfaces:**
- Consumes: `BusinessStore`/`default_business` (Task 1), `intent.route`/`Action` (Task 2), `VoiceConfig`/`default_voice_config` (Task 3), `build_listener` (Task 4). Existing `_store`, `_executor`, `_email`, `_tts`, `_stt`, `_profile`, `_memory`.
- Produces endpoints: `POST /api/voice/command`, `GET /api/voice/listener/status`, `POST /api/voice/listener/start`, `POST /api/voice/listener/stop`, `GET/POST /api/voice/listener/config`, `POST /api/business/sale`, `POST /api/business/expense`, `GET /api/business/transactions`, `GET /api/business/summary`, `GET/POST /api/business/customers`.

- [ ] **Step 1: Write the failing test** — `tests/test_voice_api.py`

```python
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sonu_core import app as app_module
from sonu_core.business import BusinessStore
from sonu_core.intent import Action

client = TestClient(app_module.app)


@pytest.fixture
def store(tmp_path, monkeypatch):
    b = BusinessStore(tmp_path / "business.json")
    monkeypatch.setattr(app_module, "_business", b)
    return b


def test_voice_command_routes_to_business(store, monkeypatch):
    monkeypatch.setattr(
        app_module.intent, "route",
        lambda text: Action("business.sale", {"amount": 500}),
    )
    res = client.post("/api/voice/command", json={"text": "log a sale of 500"})
    assert res.status_code == 200
    body = res.json()
    assert body["tool"] == "business.sale"
    assert "500" in body["reply"]
    assert len(store.transactions()) == 1


def test_voice_command_routes_to_task(monkeypatch, tmp_path):
    from sonu_core.tasks import TaskStore
    monkeypatch.setattr(app_module, "_store", TaskStore(tmp_path / "tasks.json"))
    monkeypatch.setattr(
        app_module.intent, "route",
        lambda text: Action("tasks.add", {"title": "call supplier"}),
    )
    res = client.post("/api/voice/command", json={"text": "remind me to call supplier"})
    assert res.status_code == 200
    assert "call supplier" in res.json()["reply"].lower() or "task" in res.json()["reply"].lower()


def test_business_sale_endpoint(store):
    res = client.post("/api/business/sale", json={"amount": 250, "category": "coffee"})
    assert res.status_code == 200
    assert res.json()["amount"] == 250.0


def test_business_summary_endpoint(store):
    client.post("/api/business/sale", json={"amount": 400})
    client.post("/api/business/expense", json={"amount": 100})
    res = client.get("/api/business/summary?period=day")
    body = res.json()
    assert body["revenue"] == 400.0
    assert body["profit"] == 300.0


def test_listener_status_default():
    res = client.get("/api/voice/listener/status")
    assert res.status_code == 200
    assert "running" in res.json()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_voice_api.py -q`
Expected: FAIL (404 on /api/voice/command)

- [ ] **Step 3: Add imports + instances** — top of `sonu_core/app.py`

```python
from . import intent
from .business import BusinessStore, default_business
from .voice.config import default_voice_config
from .voice.listener import build_listener
```

After the existing singleton block (`_email = default_email_config()`):

```python
_business: BusinessStore = default_business()
_voice_cfg = default_voice_config()
_listener = None
```

- [ ] **Step 4: Add helpers + endpoints** — before `_include_static()` at end of `sonu_core/app.py`

```python
# --------------------------------------------------------------------------
# Voice manager (intent routing) + business tracking
# --------------------------------------------------------------------------
def _chat_reply(message: str) -> str:
    context = _personal_context()
    chunks = []
    try:
        for token in chat.stream_chat(chat.default_model(),
                                      [{"role": "user", "content": message}],
                                      context=context):
            chunks.append(token)
    except Exception:  # noqa: BLE001
        chunks = []
    return "".join(chunks).strip() or chat.fallback_reply(message, context)


def _email_summary(mark_seen: bool = True) -> str:
    if not _email.is_configured():
        return "Email is not configured yet."
    cfg = _email.get()
    try:
        checker = EmailChecker(cfg["host"], cfg["email"], cfg["password"],
                               int(cfg.get("port") or 993))
        messages = checker.check_new(mark_seen=mark_seen)
        return summarize(messages)
    except Exception as e:  # noqa: BLE001
        return f"Email check failed: {e}"


def _run_action(action: "intent.Action") -> str:
    tool, args = action.tool, action.args
    try:
        if tool == "email.check":
            return _email_summary()
        if tool == "tasks.add":
            task = _store.create(title=args.get("title") or "Untitled task")
            return f"Added task: {task['title']}."
        if tool == "tasks.list":
            tasks = _store.list()
            if not tasks:
                return "You have no tasks."
            return "Your tasks: " + "; ".join(t["title"] for t in tasks[:10]) + "."
        if tool == "tasks.complete":
            query = (args.get("query") or "").lower()
            for t in _store.list():
                if query and query in t["title"].lower():
                    _store.update(t["id"], status="done")
                    return f"Marked done: {t['title']}."
            return "I couldn't find that task."
        if tool == "computer.run":
            result = _executor.request(args.get("command", ""))
            if result.get("ran"):
                return f"Done. {(result.get('output') or '').strip()[:200]}"
            return "That command needs your approval on screen."
        if tool == "business.sale":
            tx = _business.add_sale(args.get("amount"), category=args.get("category", ""),
                                    note=args.get("note", ""))
            return f"Logged sale of {tx['amount']}."
        if tool == "business.expense":
            tx = _business.add_expense(args.get("amount"), category=args.get("category", ""),
                                       note=args.get("note", ""))
            return f"Logged expense of {tx['amount']}."
        if tool == "business.report":
            s = _business.summary(args.get("period") or "day")
            return (f"This {s['period']}: revenue {s['revenue']}, expenses "
                    f"{s['expenses']}, profit {s['profit']}.")
        if tool == "business.customers":
            customers = _business.list_customers()
            return f"You have {len(customers)} customers."
        return _chat_reply(args.get("message") or "")
    except ValueError as e:
        return f"Sorry, {e}."
    except Exception as e:  # noqa: BLE001
        return f"Something went wrong: {e}"


@app.post("/api/voice/command")
def voice_command(payload: dict):
    text = (payload.get("text") or "").strip()
    if not text:
        return JSONResponse({"error": "no text"}, status_code=400)
    action = intent.route(text)
    reply = _run_action(action)
    _tts.speak(reply)
    return {"tool": action.tool, "args": action.args, "reply": reply}


def _get_listener():
    global _listener
    if _listener is None:
        _listener = build_listener(
            _voice_cfg.get(), _stt, _tts,
            lambda text: _run_action(intent.route(text)),
        )
    return _listener


@app.get("/api/voice/listener/status")
def listener_status():
    listener = _get_listener()
    if listener is None:
        return {"running": False, "available": False,
                "wake_phrase": _voice_cfg.get()["wake_phrase"],
                "hotkey": _voice_cfg.get()["hotkey"]}
    status = listener.status()
    status["available"] = True
    return status


@app.post("/api/voice/listener/start")
def listener_start():
    listener = _get_listener()
    if listener is None:
        return JSONResponse({"error": "voice deps not installed",
                             "hint": "pip install -r requirements-voice.txt"},
                            status_code=400)
    return listener.start()


@app.post("/api/voice/listener/stop")
def listener_stop():
    listener = _get_listener()
    if listener is None:
        return {"running": False, "available": False}
    return listener.stop()


@app.get("/api/voice/listener/config")
def listener_config_get():
    return _voice_cfg.get()


@app.post("/api/voice/listener/config")
def listener_config_set(payload: dict):
    return _voice_cfg.set(**payload)


@app.post("/api/business/sale")
def business_sale(payload: dict):
    try:
        return _business.add_sale(payload.get("amount"),
                                  category=payload.get("category", ""),
                                  note=payload.get("note", ""),
                                  customer=payload.get("customer", ""))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.post("/api/business/expense")
def business_expense(payload: dict):
    try:
        return _business.add_expense(payload.get("amount"),
                                     category=payload.get("category", ""),
                                     note=payload.get("note", ""),
                                     customer=payload.get("customer", ""))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.get("/api/business/transactions")
def business_transactions(period: str = "all"):
    return {"transactions": _business.transactions(period)}


@app.get("/api/business/summary")
def business_summary(period: str = "day"):
    return _business.summary(period)


@app.get("/api/business/customers")
def business_customers():
    return {"customers": _business.list_customers()}


@app.post("/api/business/customers")
def business_add_customer(payload: dict):
    return _business.add_customer(payload.get("name", ""),
                                  phone=payload.get("phone", ""),
                                  notes=payload.get("notes", ""))
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python -m pytest tests/test_voice_api.py -q`
Expected: PASS (5 passed)

- [ ] **Step 6: Run full suite**

Run: `python -m pytest -q`
Expected: all pass (existing + new)

- [ ] **Step 7: Commit**

```bash
git add sonu_core/app.py tests/test_voice_api.py
git commit -m "feat(voice): wire intent routing, listener, and business API"
```

---

### Task 6: Optional voice deps + docs

**Files:**
- Modify: `requirements-voice.txt`
- Modify: `README.md` (add a "Voice Manager" section)

**Interfaces:** none (docs/config only).

- [ ] **Step 1: Append optional deps** — `requirements-voice.txt`

```
# Wake word + hotkey + microphone (optional, fully offline)
vosk>=0.3
sounddevice>=0.4
numpy>=1.24
pynput>=1.7
```

- [ ] **Step 2: Add README section**

Add under the existing feature list:

```markdown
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
```

- [ ] **Step 3: Verify nothing broke**

Run: `python -m pytest -q`
Expected: all pass

- [ ] **Step 4: Commit**

```bash
git add requirements-voice.txt README.md
git commit -m "docs(voice): manager usage + optional voice deps"
```

---

## Self-Review

**Spec coverage:**
- Wake word + hotkey -> Task 4 (`VoiceListener`, `_VoskWakeEngine`, `_Hotkey`).
- Intent routing of all five areas -> Task 2 + Task 5 `_run_action`.
- Business tracker + reports -> Task 1 + Task 5 endpoints.
- Email check reuse -> Task 5 `_email_summary`.
- Computer control + confirmation gate -> Task 5 `computer.run` branch.
- Graceful degradation -> Tasks 4/5 (`build_listener` returns None, status available=False).
- Mobile-ready seam -> all actions behind JSON endpoints (Task 5).
- Local-only -> no external calls (Ollama localhost only).
- Tests -> Tasks 1-5 each add tests.

**Placeholder scan:** no TBD/TODO; every step has concrete code/commands.

**Type consistency:** `Action(tool, args)`, `route(transcript, *, llm, model, url)`, `BusinessStore.add_sale/expense/transactions/summary/add_customer/list_customers`, `VoiceListener.start/stop/status/_capture_once`, `build_listener(config, stt, tts, command_handler)` are used consistently across tasks.
