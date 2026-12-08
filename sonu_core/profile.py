"""Personal profile store.

Persists who the user is (name, preferred address, preferences) so Sonu can
speak to them personally. Stored as JSON under SONU_HOME (~/.sonu/profile.json).
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

DEFAULT_PROFILE: dict[str, Any] = {
    "name": "",
    "preferred_address": "",   # e.g. "Akshar", "Mr. Rai", "Boss"
    "preferences": [],         # list of preference strings
    "location": "",
    "occupation": "",
    "updated_at": 0.0,
}


class ProfileStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self._write(DEFAULT_PROFILE.copy())

    def _read(self) -> dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            profile = DEFAULT_PROFILE.copy()
            profile.update(data or {})
            return profile
        except (json.JSONDecodeError, FileNotFoundError):
            return DEFAULT_PROFILE.copy()

    def _write(self, profile: dict[str, Any]) -> None:
        profile["updated_at"] = time.time()
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(profile, fh, indent=2, default=str)

    def get(self) -> dict[str, Any]:
        with self._lock:
            return self._read()

    def update(self, **changes: Any) -> dict[str, Any]:
        with self._lock:
            profile = self._read()
            for key in (
                "name", "preferred_address", "preferences",
                "location", "occupation",
            ):
                if key in changes and changes[key] is not None:
                    profile[key] = changes[key]
            self._write(profile)
            return profile

    def display_name(self) -> str:
        profile = self.get()
        return profile.get("preferred_address") or profile.get("name") or "friend"


def default_profile() -> ProfileStore:
    home = os.environ.get("SONU_HOME", str(Path.home() / ".sonu"))
    return ProfileStore(Path(home) / "profile.json")
