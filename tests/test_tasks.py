import tempfile
import threading
import time
from pathlib import Path

from sonu_core.tasks import TaskStore


def _store():
    tmp = tempfile.mkdtemp()
    return TaskStore(Path(tmp) / "tasks.json")


def test_create_and_list():
    s = _store()
    t = s.create("buy milk", priority="high")
    tasks = s.list()
    assert len(tasks) == 1
    assert tasks[0]["id"] == t["id"]
    assert tasks[0]["priority"] == "high"
    assert tasks[0]["status"] == "todo"


def test_get_update_delete():
    s = _store()
    t = s.create("write report")
    assert s.get(t["id"])["title"] == "write report"

    upd = s.update(t["id"], status="done", title="write report final")
    assert upd["status"] == "done"
    assert upd["title"] == "write report final"
    assert s.get(t["id"])["updated_at"] >= upd["created_at"]

    assert s.delete(t["id"]) is True
    assert s.delete(t["id"]) is False
    assert s.list() == []


def test_persistence():
    tmp = tempfile.mkdtemp()
    p = Path(tmp) / "tasks.json"
    s1 = TaskStore(p)
    s1.create("task a")
    s2 = TaskStore(p)
    assert len(s2.list()) == 1
    assert s2.list()[0]["title"] == "task a"


def test_concurrent_create():
    s = _store()
    errors = []

    def worker():
        for _ in range(20):
            try:
                s.create("x")
            except Exception as e:  # noqa: BLE001
                errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert len(s.list()) == 100
