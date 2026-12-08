import tempfile
from pathlib import Path

from sonu_core.email_config import EmailConfig
from sonu_core.email_check import EmailChecker, summarize, _decode


def _cfg():
    tmp = tempfile.mkdtemp()
    return EmailConfig(Path(tmp) / "email_config.json")


def test_config_default_empty():
    c = _cfg()
    assert c.get() == {}
    assert c.is_configured() is False


def test_config_set_get():
    c = _cfg()
    c.set(host="imap.gmail.com", email="me@x.com", password="secret")
    assert c.is_configured() is True
    assert c.get()["host"] == "imap.gmail.com"

    # persists to disk
    c2 = EmailConfig(c.path)
    assert c2.get()["email"] == "me@x.com"


def test_config_clear():
    c = _cfg()
    c.set(host="h", email="e", password="p")
    c.clear()
    assert c.is_configured() is False


def test_decode_mime_encoding():
    # UTF-8 encoded subject
    assert "café" in _decode("=?utf-8?b?Y2Fmw6k=?=")
    # plain
    assert _decode("hello") == "hello"


def test_summarize_empty():
    assert "no new emails" in summarize([]).lower()


def test_summarize_one():
    s = summarize([{"sender": "Priya", "subject": "Meeting"}])
    assert "1 new email" in s
    assert "Priya" in s
    assert "Meeting" in s


def test_summarize_many():
    msgs = [{"sender": f"Sender{i}", "subject": f"Sub{i}"} for i in range(3)]
    s = summarize(msgs)
    assert "3 new emails" in s


def test_email_checker_ctor():
    ec = EmailChecker("imap.gmail.com", "a@b.c", "pw")
    assert ec.port == 993
