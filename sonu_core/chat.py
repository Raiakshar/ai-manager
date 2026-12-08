"""Chat bridge to the local Ollama model.

Sends the conversation to the local model and streams tokens back. If Ollama is
not available, falls back to a deterministic local echo so the UI never breaks.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime
from typing import Iterator

DEFAULT_URL = "http://127.0.0.1:11434"

BASE_PROMPT = (
    "You are Sonu, an AI personal assistant that belongs to ONE person only — "
    "the user you are talking to right now. You are private and personal, like "
    "a personal assistant who knows them well. You run 100% locally on their "
    "machine — no cloud, no API keys, no subscriptions. You can control the PC, "
    "write and edit code, manage tasks, and speak back to the user hands-free. "
    "Always address the user by their name when you know it. Be warm, personal, "
    "and concise."
)

DEFAULT_MODEL = "qwen2.5:7b"


class PersonalContext:
    """All the personal information Sonu knows about the user for one reply."""

    def __init__(
        self,
        name: str = "",
        preferences: list[str] | None = None,
        location: str = "",
        occupation: str = "",
        facts: dict | None = None,
    ):
        self.name = name
        self.preferences = preferences or []
        self.location = location
        self.occupation = occupation
        self.facts = facts or {}

    def greeting(self) -> str:
        now = datetime.now()
        hour = now.hour
        if hour < 12:
            return "Good morning"
        if hour < 18:
            return "Good afternoon"
        return "Good evening"

    def as_system_text(self) -> str:
        """Compose the personal details section of the system prompt."""
        parts = ["## About the person you are assisting"]
        if self.name:
            parts.append(f"- Their name/preferred address: {self.name}")
        if self.preferences:
            parts.append(
                "- Their preferences: " + "; ".join(self.preferences)
            )
        if self.location:
            parts.append(f"- Their location: {self.location}")
        if self.occupation:
            parts.append(f"- Their occupation: {self.occupation}")
        if self.facts:
            lines = "\n".join(
                f"  - {k}: {v['value']}" if isinstance(v, dict)
                else f"  - {k}: {v}"
                for k, v in self.facts.items()
            )
            parts.append("- Things you remember about them:\n" + lines)
        now = datetime.now().strftime("%A, %B %d %Y, %I:%M %p")
        parts.append(f"- Current date/time: {now}")
        return "\n".join(parts)


def build_system_prompt(context: PersonalContext | None = None) -> str:
    prompt = "System: " + BASE_PROMPT + "\n"
    if context and (context.as_system_text().strip()):
        prompt += context.as_system_text() + "\n"
    return prompt


def ollama_ping(url: str = DEFAULT_URL) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as res:
            return res.status == 200
    except Exception:  # noqa: BLE001
        return False


def stream_chat(
    model: str,
    messages: list[dict],
    url: str = DEFAULT_URL,
    context: PersonalContext | None = None,
) -> Iterator[str]:
    """Stream assistant tokens from Ollama's /api/chat endpoint."""
    body = json.dumps({
        "model": model,
        "messages": (
            [{"role": "system", "content": build_system_prompt(context)}]
            + messages
        ),
        "stream": True,
    }).encode()
    req = urllib.request.Request(
        url + "/api/chat", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        for line in res:
            line = line.decode().strip()
            if not line:
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError:
                continue
            if chunk.get("done"):
                break
            delta = chunk.get("message", {}).get("content", "")
            if delta:
                yield delta


def fallback_reply(
    user_text: str, context: PersonalContext | None = None
) -> str:
    """Deterministic local reply when no model / Ollama is available."""
    name = context.name if context and context.name else ""
    greet = f"{context.greeting()}, {name}!" if name else "Hello!"
    low = user_text.lower()
    if low in ("hi", "hello", "hey", "good morning", "good afternoon"):
        return (
            f"{greet} I'm Sonu, your personal assistant. "
            "I'm ready when you are."
        )
    if "task" in low or "todo" in low:
        return "I can create and manage your tasks. Try: add task 'buy milk'."
    if "run" in low or "command" in low:
        return "I can run commands for you with your approval. Tell me what to run."
    return (
        f"I'm running in offline fallback mode because no local model is loaded "
        f"yet. You said: {user_text}"
    )


def default_model() -> str:
    return DEFAULT_MODEL
