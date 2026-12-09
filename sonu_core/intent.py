"""Turn a spoken sentence into one concrete action (tool + args).

Primary path asks the local Ollama model for strict JSON; on any failure it
falls back to deterministic keyword rules so the feature still works offline.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:7b"

TOOLS = [
    "chat", "email.check", "tasks.add", "tasks.list", "tasks.complete",
    "computer.run", "business.sale", "business.expense", "business.report",
    "business.customers", "web.search", "web.price",
    "music.play", "music.pause", "music.next", "music.resume",
]

SYSTEM = (
    "You are Sonu's intent router. Convert the user's spoken command into ONE "
    "tool call. Tools: " + ", ".join(TOOLS) + ". "
    "Reply with ONLY minified JSON of the form {\"tool\": \"<tool>\", \"args\": {}} "
    "and nothing else. Args per tool: tasks.add {title}; tasks.complete {query}; "
    "business.sale {amount, category?, note?}; business.expense {amount, "
    "category?, note?}; business.report {period?}; computer.run {command}; "
    "for general questions use chat {message}."
    " web.search {query}; web.price {item}; music.play {query}; "
    "music.pause {}; music.next {}; music.resume {}."
)


@dataclass
class Action:
    tool: str
    args: dict = field(default_factory=dict)


def contains_wake(phrase: str, text: str) -> bool:
    if not phrase or not text:
        return False
    return phrase.lower().strip() in text.lower()


def _llm_json(transcript: str, model: str | None, url: str) -> str:
    body = json.dumps({
        "model": model or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": transcript},
        ],
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        url + "/api/chat", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        data = json.loads(res.read().decode())
    return data.get("message", {}).get("content", "")


def _parse(text: str) -> Action | None:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None
    try:
        obj = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    tool = obj.get("tool")
    if tool not in TOOLS:
        return None
    args = obj.get("args") or {}
    if not isinstance(args, dict):
        args = {}
    return Action(tool, args)


def _first_number(text: str) -> float | None:
    match = re.search(r"\d+(?:\.\d+)?", text.replace(",", ""))
    return float(match.group(0)) if match else None


def _period(text: str) -> str:
    if "month" in text:
        return "month"
    if "week" in text:
        return "week"
    if "year" in text or "all time" in text:
        return "all"
    return "day"


def _clean_query(text: str, prefixes: str) -> str:
    q = re.sub(
        r"^(hey sonu[, ]*)?(please )?(" + prefixes + r")\s+", "", text.lower()
    ).strip()
    return q or text


def _rule_route(text: str) -> Action:
    low = text.lower()
    music_words = any(w in low for w in ("music", "song", "spotify", "track"))

    if music_words and any(w in low for w in ("pause", "stop", "resume", "continue")):
        if any(w in low for w in ("resume", "continue")):
            return Action("music.resume", {})
        return Action("music.pause", {})
    if music_words and any(w in low for w in ("next", "skip")):
        return Action("music.next", {})
    if any(w in low for w in ("play ", "song", "music", "spotify")) and "play" in low:
        query = _clean_query(text, r"play( the song)?")
        query = re.sub(r"\s+on spotify.*$", "", query).strip() or query
        return Action("music.play", {"query": query})

    if "email" in low or "mail" in low or "inbox" in low:
        return Action("email.check", {})
    if "customer" in low:
        return Action("business.customers", {})
    if any(w in low for w in ("remind", "task", "todo", "to do")):
        title = re.sub(
            r"^(hey sonu[, ]*)?(please )?(remind me to|add (a )?task|todo)[:\s]*",
            "", low,
        ).strip()
        return Action("tasks.add", {"title": title or text})
    if (
        any(w in low for w in ("report", "revenue", "profit", "income",
                               "earnings", "sales total"))
        or (("how much" in low or "how many" in low)
            and re.search(r"\b(make|made|earn|earned)\b", low))
    ):
        return Action("business.report", {"period": _period(low)})
    if any(w in low for w in ("price", "cost", "how much is", "how much does", "rate of")):
        item = _clean_query(
            text,
            r"(what'?s the price of|what is the price of|price of|how much is|"
            r"how much does|how much are|cost of|rate of)",
        )
        return Action("web.price", {"item": item})
    if any(w in low for w in ("sale", "sold")):
        amount = _first_number(low)
        return Action("business.sale", {"amount": amount} if amount else {})
    if any(w in low for w in ("spent", "expense", "bought", "paid")):
        amount = _first_number(low)
        return Action("business.expense", {"amount": amount} if amount else {})
    if any(w in low for w in ("search", "look up", "lookup", "who is", "who was",
                              "what is", "what's", "news about", "news on",
                              "tell me about")):
        query = _clean_query(
            text,
            r"(search for|search|look up|lookup|who is|who was|what is|what'?s|"
            r"news about|news on|tell me about)",
        )
        return Action("web.search", {"query": query})
    if any(low.startswith(w) or f" {w}" in low for w in ("open ", "run ", "launch ", "start ")):
        return Action("computer.run", {"command": text})
    return Action("chat", {"message": text})


def route(transcript: str, *, llm=None, model: str | None = None,
          url: str = DEFAULT_URL) -> Action:
    caller = llm or _llm_json
    try:
        action = _parse(caller(transcript, model, url))
        if action is not None:
            return action
    except Exception:  # noqa: BLE001
        pass
    return _rule_route(transcript)
