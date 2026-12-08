"""Safe command/code execution with a confirmation gate.

Commands are classified as SAFE (auto-approved) or UNSAFE (require explicit
approval). UNSAFE inputs enter a pending queue; the caller must approve them
before they actually run.
"""

from __future__ import annotations

import subprocess
import tempfile
import threading
import time
import uuid
from enum import Enum
from pathlib import Path
from typing import Any


class Risk(str, Enum):
    SAFE = "safe"
    UNSAFE = "unsafe"


# Command prefixes treated as safe (read-only / no side effects on the system).
SAFE_PREFIXES = [
    "ls", "dir", "pwd", "whoami", "date", "echo", "cat", "git status",
    "git diff", "git log", "git branch", "python --version", "python3 --version",
    "node --version", "npm --version", "uname", "hostname", "pwd",
]


def classify(command: str) -> Risk:
    cmd = command.strip()
    low = cmd.lower()
    if any(low.startswith(p.lower()) for p in SAFE_PREFIXES):
        return Risk.SAFE
    # If the whole thing is clearly informational, treat as safe.
    if low in ("", "ls", "dir", "pwd", "whoami"):
        return Risk.SAFE
    return Risk.UNSAFE


class Executor:
    def __init__(self, cwd: str | Path | None = None):
        self.cwd = Path(cwd or ".")
        self._pending: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def request(self, command: str) -> dict[str, Any]:
        """Classify and if unsafe queue for approval; if safe run immediately."""
        risk = classify(command)
        if risk == Risk.SAFE:
            ok, output = self._run(command)
            return {"id": None, "risk": risk.value, "approved": True,
                    "ran": True, "ok": ok, "output": output}
        with self._lock:
            req_id = uuid.uuid4().hex[:12]
            self._pending[req_id] = {
                "id": req_id,
                "command": command,
                "risk": risk.value,
                "approved": None,
                "created_at": time.time(),
            }
        return {"id": req_id, "risk": risk.value, "approved": None, "ran": False,
                "ok": None, "output": None}

    def pending(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._pending.values())

    def decide(self, req_id: str, approve: bool) -> dict[str, Any]:
        with self._lock:
            req = self._pending.pop(req_id, None)
        if req is None:
            return {"id": req_id, "error": "no such pending request"}
        if not approve:
            return {"id": req_id, "approved": False, "ran": False, "ok": False,
                    "output": "Denied by user."}
        ok, output = self._run(req["command"])
        return {"id": req_id, "approved": True, "ran": True, "ok": ok, "output": output}

    def _run(self, command: str) -> tuple[bool, str]:
        try:
            proc = subprocess.run(
                command, shell=True, cwd=str(self.cwd), capture_output=True,
                text=True, timeout=120,
            )
            output = (proc.stdout or "") + (proc.stderr or "")
            return proc.returncode == 0, output
        except subprocess.TimeoutExpired:
            return False, "Command timed out."
        except Exception as e:  # noqa: BLE001
            return False, str(e)


def run_python(code: str, cwd: str | Path) -> tuple[bool, str]:
    """Execute a snippet of python safely-ish in a temp file, inside cwd."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fh:
        fh.write(code)
        tmp = fh.name
    try:
        proc = subprocess.run(
            [getattr(subprocess, "_in_python", "python3") or "python3", tmp],
            cwd=str(cwd), capture_output=True, text=True, timeout=120,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        return proc.returncode == 0, output
    except Exception as e:  # noe: BLE001
        return False, str(e)
    finally:
        import os
        try:
            os.unlink(tmp)
        except OSError:
            pass


def default_executor() -> Executor:
    return Executor(cwd=Path.cwd())
