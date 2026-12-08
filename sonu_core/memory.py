"""Long-term memory store.

Sonu learns facts about the user over time (e.g. "my name is Akshar",
"my project is SiteSync") and recalls them in later conversations. Stored as
JSON under SONU_HOME (~/.sonu/memory.json).

Each memory is a key/value fact plus a source timestamp, so Sonu can inject
what it knows into context and answers personally.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

DEFAULT_MEMORY: dict[str, Any] = {
    "facts": {},   # key -> {"value": str, "kind": str, "updated_at": float}
}


class MemoryStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self._write(DEFAULT_MEMORY.copy())

    def _read(self) -> dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            memory = DEFAULT_MEMORY.copy()
            memory.update(data or {})
            memory.setdefault("facts", {})
            return memory
        except (json.JSONDecodeError, FileNotFoundError):
            return DEFAULT_MEMORY.copy()

    def _write(self, memory: dict[str, Any]) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(memory, fh, indent=2, default=str)

    def remember(self, key: str, value: str, kind: str = "fact") -> dict[str, Any]:
        with self._lock:
            memory = self._read()
            memory["facts"][key] = {
                "value": value,
                "kind": kind,
                "updated_at": time.time(),
            }
            self._write(memory)
            return memory["facts"][key]

    def recall(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            return self._read()["facts"].get(key)

    def all_facts(self) -> dict[str, Any]:
        with self._lock:
            return self._read()["facts"]

    def forget(self, key: str) -> bool:
        with self._lock:
            memory = self._read()
            if key not in memory["facts"]:
                return False
            del memory["facts"][key]
            self._write(memory)
            return True

    def clear(self) -> None:
        with self._lock:
            self._write(DEFAULT_MEMORY.copy())


# ---- Lightweight fact extraction from a user message ------------------------
TRIGGERS = {
    "my name is": ("name", "name"),
    "my name's": ("name", "name"),
    "call me": ("preferred_address", "name"),
    "i am": ("occupation", "occupation"),
    "i'm a": ("occupation", "occupation"),
    "i work as": ("occupation", "occupation"),
    "i am from": ("location", "location"),
    "name is": ("name", "name"),
}


def extract_facts(message: str) -> list[tuple[str, str]]:
    """Return [(key, value), ...] facts guessed from free text.

    Handles known triggers ("my name is X", "I work as Y") plus a general
    "my <thing> is <value>" pattern so Sonu can remember project names, pets,
    hobbies, etc. Keeps the store useful even when running offline.
    """
    low = message.lower()
    facts: list[tuple[str, str]] = []
    for phrase, (key, _kind) in TRIGGERS.items():
        idx = low.find(phrase)
        if idx >= 0:
            value = message[idx + len(phrase):].strip()
            value = _clean_value(value)
            if value:
                facts.append((key, value))

    # General pattern: "my <thing> is|are <value>" -> remember <thing> = <value>
    # Use regex so we skip matches that begin inside a word/quote.
    import re
    for m in re.finditer(
        r"\bmy\s+([a-z][\w ]*?)\s+(?:is|are)\s+(.+?)(?:\s+and\s+|[.!?]|$)",
        low,
    ):
        thing = clean_thing(m.group(1))
        value = _clean_value(m.group(2))
        if thing and value and thing not in {
            "name", "preferred_address", "occupation", "location",
        }:
            facts.append((thing, value))

    return facts


def clean_thing(text: str) -> str:
    text = text.strip().lower().replace("_", " ")
    # drop common filler that would pollute the key
    for stop in ("favourite", "favorite", "most", "main", "best"):
        if text.startswith(stop + " "):
            text = text[len(stop) + 1:]
            break
    return text.strip()


def _clean_value(value: str) -> str:
    value = value.split(",")[0].split(" and ")[0].strip(" .!?\"'")
    for article in ("a ", "an ", "the "):
        if value.lower().startswith(article):
            value = value[len(article):].strip()
            break
    return value.strip()


def default_memory() -> MemoryStore:
    home = os.environ.get("SONU_HOME", str(Path.home() / ".sonu"))
    return MemoryStore(Path(home) / "memory.json")
