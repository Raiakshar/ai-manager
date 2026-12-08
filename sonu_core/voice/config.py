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
