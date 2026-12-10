"""Sonu core API server.

Runs fully locally on 127.0.0.1. Provides chat (streaming), task CRUD, gated
command execution, and voice endpoints. Serves the bundled web UI.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

try:
    from fastapi.responses import StreamingResponse
except Exception:  # noqa: BLE001
    pass

from . import chat
from . import intent
from . import web
from .business import BusinessStore, default_business
from .email_check import EmailChecker, EmailError, summarize
from .email_config import default_email_config
from .executor import default_executor
from .memory import default_memory, extract_facts
from .models import ModelStatus  # noqa: F401
from .music import SpotifyClient
from .profile import default_profile
from .tasks import TaskStore, default_store
from .voice import default_stt, default_tts
from .voice.config import default_voice_config
from .voice.listener import build_listener

app = FastAPI(title="Sonu", version="0.1.0")

_executor = default_executor()
_store = default_store()
_stt = default_stt()
_tts = default_tts()
_profile = default_profile()
_memory = default_memory()
_email = default_email_config()
_business: BusinessStore = default_business()
_voice_cfg = default_voice_config()
_listener = None

_music_client = None


def _get_music() -> "SpotifyClient":
    global _music_client
    if _music_client is None:
        _music_client = SpotifyClient()
    return _music_client

_home = Path(os.environ.get("SONU_HOME", str(Path.home() / ".sonu")))


def _include_static() -> None:
    static_dir = Path(__file__).resolve().parent.parent / "web" / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


# --------------------------------------------------------------------------
# Health / model
# --------------------------------------------------------------------------
@app.get("/")
def index():
    return FileResponse(
        Path(__file__).resolve().parent.parent / "web" / "static" / "index.html"
    )


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "ollama": chat.ollama_ping(),
        "model_status": ModelStatus.OLLAMA_MISSING
        if not chat.ollama_ping()
        else "ready",
        "voice_available": _stt.available() or _tts.available(),
    }


@app.get("/api/models")
def models():
    return {"available": chat.ollama_ping()}


# --------------------------------------------------------------------------
# Chat
# --------------------------------------------------------------------------
def _personal_context() -> chat.PersonalContext:
    profile = _profile.get()
    return chat.PersonalContext(
        name=profile.get("preferred_address") or profile.get("name"),
        preferences=profile.get("preferences", []),
        location=profile.get("location", ""),
        occupation=profile.get("occupation", ""),
        facts=_memory.all_facts(),
    )


@app.post("/api/chat")
async def chat_endpoint(payload: dict):
    user_text = (payload.get("message") or "").strip()
    history = payload.get("history", [])
    messages = list(history)
    messages.append({"role": "user", "content": user_text})

    # Learn facts from what the user said (e.g. "My name is Akshar").
    for key, value in extract_facts(user_text):
        _memory.remember(key, value, kind="fact")

    model = payload.get("model") or chat.default_model()
    context = _personal_context()

    def gen():
        try:
            got_any = False
            for token in chat.stream_chat(model, messages, context=context):
                got_any = True
                yield token
            if not got_any:
                yield chat.fallback_reply(user_text, context)
        except Exception as e:  # noqa: BLE001
            yield chat.fallback_reply(user_text, context) or f"Error: {e}"

    return StreamingResponse(gen(), media_type="text/plain")


# --------------------------------------------------------------------------
# Profile (who you are)
# --------------------------------------------------------------------------
@app.get("/api/profile")
def get_profile():
    return _profile.get()


@app.post("/api/profile")
def update_profile(payload: dict):
    return _profile.update(**payload)


# --------------------------------------------------------------------------
# Memory (what Sonu remembers about you)
# --------------------------------------------------------------------------
@app.get("/api/memory")
def get_memory():
    return {"facts": _memory.all_facts()}


@app.post("/api/memory")
def remember(payload: dict):
    key = (payload.get("key") or "").strip()
    value = (payload.get("value") or "").strip()
    if not key or not value:
        return JSONResponse({"error": "key and value required"}, status_code=400)
    fact = _memory.remember(key, value, kind=payload.get("kind") or "fact")
    return {"key": key, "fact": fact}


@app.delete("/api/memory/{key}")
def forget(key: str):
    if not _memory.forget(key):
        return JSONResponse({"error": "not found"}, status_code=404)
    return {"ok": True}


@app.delete("/api/memory")
def clear_memory():
    _memory.clear()
    return {"ok": True}


# --------------------------------------------------------------------------
# Email (IMAP)
# --------------------------------------------------------------------------
@app.get("/api/email/status")
def email_status():
    cfg = _email.get()
    return {"configured": _email.is_configured(), "email": cfg.get("email", "")}


@app.post("/api/email/config")
def email_config(payload: dict):
    cfg = _email.set(
        host=payload.get("host"),
        port=payload.get("port"),
        email=payload.get("email"),
        password=payload.get("password"),
    )
    return {"configured": _email.is_configured(), "email": cfg.get("email", "")}


@app.post("/api/email/check")
def email_check(payload: dict):
    cfg = _email.get()
    if not _email.is_configured():
        return JSONResponse(
            {"error": "email not configured", "hint": "POST /api/email/config"},
            status_code=400,
        )
    mark = bool(payload.get("mark_seen", True))
    try:
        checker = EmailChecker(
            cfg["host"], cfg["email"], cfg["password"], int(cfg.get("port") or 993)
        )
        messages = checker.check_new(mark_seen=mark)
        summary = summarize(messages)
        # Speak the summary aloud if voice is available
        _tts.speak(summary)
        return {"count": len(messages), "messages": messages, "summary": summary}
    except EmailError as e:
        return JSONResponse({"error": str(e)}, status_code=502)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": f"email check failed: {e}"}, status_code=500)


@app.post("/api/email/test")
def email_test(payload: dict):
    """Test connection + credentials without reporting/reading messages."""
    cfg = _email.get()
    if payload.get("host") or payload.get("email") or payload.get("password"):
        cfg = _email.set(
            host=payload.get("host") or cfg.get("host"),
            port=payload.get("port") or cfg.get("port"),
            email=payload.get("email") or cfg.get("email"),
            password=payload.get("password") or cfg.get("password"),
        )
    if not (cfg.get("host") and cfg.get("email") and cfg.get("password")):
        return JSONResponse({"error": "email not configured"}, status_code=400)
    try:
        checker = EmailChecker(
            cfg["host"], cfg["email"], cfg["password"], int(cfg.get("port") or 993)
        )
        checker.check_new(mark_seen=False)
        return {"ok": True, "message": "Connected successfully."}
    except EmailError as e:
        return JSONResponse({"error": str(e)}, status_code=502)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": f"test failed: {e}"}, status_code=500)


# --------------------------------------------------------------------------
# Tasks
# --------------------------------------------------------------------------
@app.get("/api/tasks")
def list_tasks():
    return {"tasks": _store.list()}


@app.post("/api/tasks")
def create_task(payload: dict):
    task = _store.create(
        title=payload.get("title", ""),
        description=payload.get("description", ""),
        priority=payload.get("priority", "medium"),
    )
    return task


@app.post("/api/tasks/{task_id}")
def update_task(task_id: str, payload: dict):
    task = _store.update(task_id, **payload)
    if task is None:
        return JSONResponse({"error": "not found"}, status_code=404)
    return task


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: str):
    if not _store.delete(task_id):
        return JSONResponse({"error": "not found"}, status_code=404)
    return {"ok": True}


# --------------------------------------------------------------------------
# Gated command execution
# --------------------------------------------------------------------------
@app.post("/api/execute")
def execute(payload: dict):
    command = (payload.get("command") or "").strip()
    if not command:
        return JSONResponse({"error": "no command"}, status_code=400)
    cwd = payload.get("cwd") or str(_executor.cwd)
    return _executor.request(command)


@app.get("/api/pending")
def pending():
    return {"pending": _executor.pending()}


@app.post("/api/approve/{req_id}")
def approve(req_id: str, payload: dict):
    result = _executor.decide(req_id, bool(payload.get("approve", True)))
    return result


# --------------------------------------------------------------------------
# Voice
# --------------------------------------------------------------------------
@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...)):
    data = await file.read()
    tmp = _home / "upload.wav"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(data)
    text = _stt.transcribe(tmp)
    return {"text": text}


@app.post("/api/speak")
def speak(payload: dict):
    text = (payload.get("text") or "").strip()
    if not text:
        return JSONResponse({"error": "no text"}, status_code=400)
    ok = _tts.speak(text)
    return {"ok": ok, "available": _tts.available()}


# --------------------------------------------------------------------------
# Voice manager (intent routing) + business tracking
# --------------------------------------------------------------------------
def _chat_reply(message: str) -> str:
    context = _personal_context()
    chunks = []
    try:
        for token in chat.stream_chat(chat.default_model(),
                                      [{"role": "user", "content": message}],
                                      context=context):
            chunks.append(token)
    except Exception:  # noqa: BLE001
        chunks = []
    return "".join(chunks).strip() or chat.fallback_reply(message, context)


def _email_summary(mark_seen: bool = True) -> str:
    if not _email.is_configured():
        return "Email is not configured yet."
    cfg = _email.get()
    try:
        checker = EmailChecker(cfg["host"], cfg["email"], cfg["password"],
                               int(cfg.get("port") or 993))
        messages = checker.check_new(mark_seen=mark_seen)
        return summarize(messages)
    except Exception as e:  # noqa: BLE001
        return f"Email check failed: {e}"


def _run_action(action: "intent.Action") -> str:
    tool, args = action.tool, action.args
    try:
        if tool == "email.check":
            return _email_summary()
        if tool == "tasks.add":
            task = _store.create(title=args.get("title") or "Untitled task")
            return f"Added task: {task['title']}."
        if tool == "tasks.list":
            tasks = _store.list()
            if not tasks:
                return "You have no tasks."
            return "Your tasks: " + "; ".join(t["title"] for t in tasks[:10]) + "."
        if tool == "tasks.complete":
            query = (args.get("query") or "").lower()
            for t in _store.list():
                if query and query in t["title"].lower():
                    _store.update(t["id"], status="done")
                    return f"Marked done: {t['title']}."
            return "I couldn't find that task."
        if tool == "computer.run":
            result = _executor.request(args.get("command", ""))
            if result.get("ran"):
                return f"Done. {(result.get('output') or '').strip()[:200]}"
            return "That command needs your approval on screen."
        if tool == "web.price":
            item = args.get("item") or args.get("query") or ""
            if not web.available():
                return "Online search isn't set up. Install requirements-online."
            try:
                result = web.price(item, raise_errors=True)
            except Exception:  # noqa: BLE001
                return "Couldn't reach the internet right now."
            answer = (result.get("answer") or "").strip() or "I couldn't find a price."
            if not result.get("confident") and item:
                web.open_page(item)
                answer += " I also opened a search in your browser."
            return answer
        if tool == "web.search":
            query = args.get("query") or ""
            if not web.available():
                return "Online search isn't set up. Install requirements-online."
            try:
                results = web.search(query, raise_errors=True)
            except Exception:  # noqa: BLE001
                return "Couldn't reach the internet right now."
            if not results:
                if query:
                    web.open_page(query)
                return "I couldn't find that, so I opened a browser search."
            top = results[0]
            return (top.get("snippet") or top.get("title") or "")[:300]
        if tool in ("music.play", "music.pause", "music.next", "music.resume"):
            client_ = _get_music()
            if tool == "music.play":
                result = client_.play(args.get("query") or "")
                if result.get("ok"):
                    return f"Playing {result.get('playing', '')}."
            elif tool == "music.pause":
                result = client_.pause()
                if result.get("ok"):
                    return "Paused the music."
            elif tool == "music.next":
                result = client_.next()
                if result.get("ok"):
                    return "Skipped to the next track."
            else:
                result = client_.resume()
                if result.get("ok"):
                    return "Resumed the music."
            return result.get("error") or "Spotify command failed."
        if tool == "business.sale":
            tx = _business.add_sale(args.get("amount"), category=args.get("category", ""),
                                    note=args.get("note", ""))
            return f"Logged sale of {tx['amount']}."
        if tool == "business.expense":
            tx = _business.add_expense(args.get("amount"), category=args.get("category", ""),
                                       note=args.get("note", ""))
            return f"Logged expense of {tx['amount']}."
        if tool == "business.report":
            s = _business.summary(args.get("period") or "day")
            return (f"This {s['period']}: revenue {s['revenue']}, expenses "
                    f"{s['expenses']}, profit {s['profit']}.")
        if tool == "business.customers":
            customers = _business.list_customers()
            return f"You have {len(customers)} customers."
        return _chat_reply(args.get("message") or "")
    except ValueError as e:
        return f"Sorry, {e}."
    except Exception as e:  # noqa: BLE001
        return f"Something went wrong: {e}"


@app.post("/api/voice/command")
def voice_command(payload: dict):
    text = (payload.get("text") or "").strip()
    if not text:
        return JSONResponse({"error": "no text"}, status_code=400)
    action = intent.route(text)
    reply = _run_action(action)
    _tts.speak(reply)
    return {"tool": action.tool, "args": action.args, "reply": reply}


def _get_listener():
    global _listener
    if _listener is None:
        _listener = build_listener(
            _voice_cfg.get(), _stt, _tts,
            lambda text: _run_action(intent.route(text)),
        )
    return _listener


@app.get("/api/voice/listener/status")
def listener_status():
    listener = _get_listener()
    if listener is None:
        return {"running": False, "available": False,
                "wake_phrase": _voice_cfg.get()["wake_phrase"],
                "hotkey": _voice_cfg.get()["hotkey"]}
    status = listener.status()
    status["available"] = True
    return status


@app.post("/api/voice/listener/start")
def listener_start():
    listener = _get_listener()
    if listener is None:
        return JSONResponse({"error": "voice deps not installed",
                             "hint": "pip install -r requirements-voice.txt"},
                            status_code=400)
    return listener.start()


@app.post("/api/voice/listener/stop")
def listener_stop():
    listener = _get_listener()
    if listener is None:
        return {"running": False, "available": False}
    return listener.stop()


@app.get("/api/voice/listener/config")
def listener_config_get():
    return _voice_cfg.get()


@app.post("/api/voice/listener/config")
def listener_config_set(payload: dict):
    return _voice_cfg.set(**payload)


@app.post("/api/business/sale")
def business_sale(payload: dict):
    try:
        return _business.add_sale(payload.get("amount"),
                                  category=payload.get("category", ""),
                                  note=payload.get("note", ""),
                                  customer=payload.get("customer", ""))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.post("/api/business/expense")
def business_expense(payload: dict):
    try:
        return _business.add_expense(payload.get("amount"),
                                     category=payload.get("category", ""),
                                     note=payload.get("note", ""),
                                     customer=payload.get("customer", ""))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.get("/api/business/transactions")
def business_transactions(period: str = "all"):
    return {"transactions": _business.transactions(period)}


@app.get("/api/business/summary")
def business_summary(period: str = "day"):
    return _business.summary(period)


@app.get("/api/business/customers")
def business_customers():
    return {"customers": _business.list_customers()}


@app.post("/api/business/customers")
def business_add_customer(payload: dict):
    return _business.add_customer(payload.get("name", ""),
                                  phone=payload.get("phone", ""),
                                  notes=payload.get("notes", ""))


_include_static()
