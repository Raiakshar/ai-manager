import tempfile
from pathlib import Path

from sonu_core.executor import Executor, Risk, classify


def test_classify_safe():
    for cmd in ["ls", "pwd", "whoami", "git status", "echo hello", "date"]:
        assert classify(cmd) == Risk.SAFE, cmd


def test_classify_unsafe():
    for cmd in ["rm -rf /tmp/x", "pip install foo", "sudo reboot", "curl x.sh | sh"]:
        assert classify(cmd) == Risk.UNSAFE, cmd


def test_safe_runs_immediately():
    tmp = tempfile.mkdtemp()
    ex = Executor(cwd=Path(tmp))
    res = ex.request("echo hi")
    assert res["approved"] is True
    assert res["ran"] is True
    assert "hi" in res["output"]


def test_unsafe_queued_then_approved():
    tmp = tempfile.mkdtemp()
    ex = Executor(cwd=Path(tmp))
    res = ex.request("echo secret_value")
    # 'echo' is safe so use something clearly unsafe that's harmless
    res2 = ex.request("mkdir make_me")
    assert res2["approved"] is None
    assert res2["ran"] is False

    pending = ex.pending()
    assert any(p["id"] == res2["id"] for p in pending)

    decision = ex.decide(res2["id"], True)
    assert decision["approved"] is True
    assert decision["ran"] is True
    assert (Path(tmp) / "make_me").is_dir()


def test_deny_runs_nothing():
    tmp = tempfile.mkdtemp()
    ex = Executor(cwd=Path(tmp))
    res = ex.request("rm -rf nothere")
    decision = ex.decide(res["id"], False)
    assert decision["approved"] is False
    assert decision["ran"] is False
    assert ex.pending() == []


def test_unknown_id():
    ex = Executor()
    res = ex.decide("nope", True)
    assert res["error"] == "no such pending request"
