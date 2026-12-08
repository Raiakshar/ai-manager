"""Sonu IMAP email checker.

Connects to the user's mail server over IMAP, finds messages that are new /
unread since the last check, extracts sender + subject, and optionally marks
them as seen so they aren't reported again.
"""

from __future__ import annotations

import email
import imaplib
from email.header import decode_header
from email.utils import parseaddr
from typing import Any


def _decode(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            try:
                text = text.decode(enc or "utf-8", errors="replace")
            except (LookupError, TypeError):
                text = text.decode("utf-8", errors="replace")
        out.append(str(text))
    return "".join(out)


def _sender(msg: Any) -> str:
    raw = msg.get("From", "")
    name, addr = parseaddr(raw)
    return _decode(name) or addr or raw


class EmailError(Exception):
    pass


class EmailChecker:
    def __init__(self, host: str, email_addr: str, password: str, port: int = 993):
        self.host = host
        self.email = email_addr
        self.password = password
        self.port = port

    def check_new(self, mark_seen: bool = True) -> list[dict[str, Any]]:
        """Return a list of new/unread messages: {sender, subject}."""
        try:
            conn = imaplib.IMAP4_SSL(self.host, self.port, timeout=30)
        except Exception as e:  # noqa: BLE001
            raise EmailError(f"could not connect to {self.host}: {e}") from e
        try:
            conn.login(self.email, self.password)
            conn.select("INBOX")
            typ, data = conn.search(None, "UNSEEN")
            if typ != "OK":
                return []
            ids = data[0].split()
            results: list[dict[str, Any]] = []
            for num in ids:
                typ2, msg_data = conn.fetch(num, "(RFC822)")
                if typ2 != "OK" or not msg_data or not msg_data[0]:
                    continue
                raw = msg_data[0][1]
                msg = email.message_from_bytes(raw)
                results.append({
                    "sender": _sender(msg),
                    "subject": _decode(msg.get("Subject", "")),
                })
                if mark_seen:
                    try:
                        conn.store(num, "+FLAGS", "\\Seen")
                    except Exception:  # noqa: BLE001
                        pass
            conn.logout()
            return results
        except EmailError:
            raise
        except Exception as e:  # noqa: BLE001
            try:
                conn.logout()
            except Exception:  # noqa: BLE001
                pass
            raise EmailError(f"IMAP error: {e}") from e


def summarize(messages: list[dict[str, Any]]) -> str:
    """Turn fetched messages into a short voice-friendly summary."""
    n = len(messages)
    if n == 0:
        return "You have no new emails."
    if n == 1:
        m = messages[0]
        return f"You have 1 new email. From {m['sender']}." + (
            f" Subject: {m['subject']}." if m["subject"] else ""
        )
    return (
        f"You have {n} new emails. "
        + " ".join(
            f"From {m['sender']}" + (f", about {m['subject']}." if m["subject"] else ".")
            for m in messages[:5]
        )
        + ("." if n > 5 else "")
    )
