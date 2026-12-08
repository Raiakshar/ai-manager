from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from enum import Enum
from pathlib import Path
from typing import Optional

DEFAULT_MODEL = "qwen2.5:7b"


class ModelStatus(str, Enum):
    OLLAMA_MISSING = "ollama_missing"
    NO_MODEL = "no_model"
    READY = "ready"


def _find_ollama() -> Optional[str]:
    for cand in ["ollama", "ollama.exe"]:
        p = Path(os.environ.get("OLLAMA_PATH", cand))
        import shutil

        if shutil.which(cand):
            return shutil.which(cand)
        if p.exists():
            return str(p)
    return None


def ollama_available() -> bool:
    return _find_ollama() is not None


def list_local_models() -> list[str]:
    ollama = _find_ollama()
    if not ollama:
        return []
    try:
        out = subprocess.run(
            [ollama, "list"], capture_output=True, text=True, timeout=30
        )
        models = []
        for line in out.stdout.splitlines()[1:]:
            if line.strip():
                models.append(line.split()[0])
        return models
    except Exception:
        return []


def pull_model(model: str) -> tuple[bool, str]:
    ollama = _find_ollama()
    if not ollama:
        return False, "ollama not found; run the installer."
    try:
        proc = subprocess.run(
            [ollama, "pull", model], capture_output=True, text=True, timeout=60 * 60
        )
        if proc.returncode == 0:
            return True, proc.stdout
        return False, proc.stderr
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def status() -> ModelStatus:
    if not ollama_available():
        return ModelStatus.OLLAMA_MISSING
    if not list_local_models():
        return ModelStatus.NO_MODEL
    return ModelStatus.READY
