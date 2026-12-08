"""Local task manager backed by a JSON file.

Stores tasks under SONU_HOME (default ~/.sonu). Each task has an id, title,
description, status, priority, and created/updated timestamps.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any


class TaskStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self._write([])

    def _read(self) -> list[dict[str, Any]]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data.get("tasks", [])
        except (json.JSONDecodeError, FileNotFoundError):
            return []

    def _write(self, tasks: list[dict[str, Any]]) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"tasks": tasks}, fh, indent=2, default=str)

    def create(self, title: str, description: str = "", priority: str = "medium") -> dict[str, Any]:
        now = time.time()
        task = {
            "id": uuid.uuid4().hex[:12],
            "title": title,
            "description": description,
            "status": "todo",
            "priority": priority,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            tasks = self._read()
            tasks.append(task)
            self._write(tasks)
        return task

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()

    def get(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            for t in self._read():
                if t["id"] == task_id:
                    return t
        return None

    def update(self, task_id: str, **changes: Any) -> dict[str, Any] | None:
        with self._lock:
            tasks = self._read()
            for t in tasks:
                if t["id"] == task_id:
                    for key, val in changes.items():
                        if key in ("title", "description", "status", "priority"):
                            t[key] = val
                    t["updated_at"] = time.time()
                    self._write(tasks)
                    return t
        return None

    def delete(self, task_id: str) -> bool:
        with self._lock:
            tasks = self._read()
            remaining = [t for t in tasks if t["id"] != task_id]
            if len(remaining) == len(tasks):
                return False
            self._write(remaining)
            return True


def default_store() -> TaskStore:
    home = os.environ.get("SONU_HOME", str(Path.home() / ".sonu"))
    return TaskStore(Path(home) / "tasks.json")
