"""Sonu email configuration store.

Holds the user's IMAP login (host, email, app password) so Sonu can check the
inbox. Stored locally under SONU_HOME (~/.sonu/email_config.json).

NOTE: the password is stored in plain JSON locally on the user's machine. That
is the same trust model as many local tools; if tighter security is desired,
switch to the macOS Keychain (future enhancement).
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any


class EmailConfig:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self._write({})

    def _read(self) -> dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                return json.load(fh) or {}
        except (json.JSONDecodeError, FileNotFoundError):
            return {}

    def _write(self, cfg: dict[str, Any]) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, default=str)

    def get(self) -> dict[str, Any]:
        with self._lock:
            return self._read()

    def set(self, **changes: Any) -> dict[str, Any]:
        allowed = {"host", "port", "email", "password", "last_checked"}
        with self._lock:
            cfg = self._read()
            for key in allowed:
                if key in changes and changes[key] is not None:
                    cfg[key] = changes[key]
            self._write(cfg)
            return cfg

    def clear(self) -> None:
        with self._lock:
            self._write({})

    def is_configured(self) -> bool:
        cfg = self.get()
        return bool(cfg.get("host") and cfg.get("email") and cfg.get("password"))


def default_email_config() -> EmailConfig:
    home = os.environ.get("SONU_HOME", str(Path.home() / ".sonu"))
    return EmailConfig(Path(home) / "email_config.json")
