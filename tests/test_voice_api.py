from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sonu_core import app as app_module
from sonu_core.business import BusinessStore
from sonu_core.intent import Action

client = TestClient(app_module.app)


class FakeTTS:
    def __init__(self):
        self.spoken = []

    def speak(self, text):
        self.spoken.append(text)
        return True

    def available(self):
        return True


@pytest.fixture(autouse=True)
def fake_tts(monkeypatch):
    tts = FakeTTS()
    monkeypatch.setattr(app_module, "_tts", tts)
    return tts


@pytest.fixture
def store(tmp_path, monkeypatch):
    b = BusinessStore(tmp_path / "business.json")
    monkeypatch.setattr(app_module, "_business", b)
    return b


def test_voice_command_routes_to_business(store, monkeypatch, fake_tts):
    monkeypatch.setattr(
        app_module.intent, "route",
        lambda text: Action("business.sale", {"amount": 500}),
    )
    res = client.post("/api/voice/command", json={"text": "log a sale of 500"})
    assert res.status_code == 200
    body = res.json()
    assert body["tool"] == "business.sale"
    assert "500" in body["reply"]
    assert len(store.transactions()) == 1
    assert fake_tts.spoken == [body["reply"]]


def test_voice_command_routes_to_task(monkeypatch, tmp_path):
    from sonu_core.tasks import TaskStore
    monkeypatch.setattr(app_module, "_store", TaskStore(tmp_path / "tasks.json"))
    monkeypatch.setattr(
        app_module.intent, "route",
        lambda text: Action("tasks.add", {"title": "call supplier"}),
    )
    res = client.post("/api/voice/command", json={"text": "remind me to call supplier"})
    assert res.status_code == 200
    assert "call supplier" in res.json()["reply"].lower()


def test_voice_command_empty_text():
    res = client.post("/api/voice/command", json={"text": ""})
    assert res.status_code == 400


def test_business_sale_endpoint(store):
    res = client.post("/api/business/sale", json={"amount": 250, "category": "coffee"})
    assert res.status_code == 200
    assert res.json()["amount"] == 250.0


def test_business_sale_invalid(store):
    res = client.post("/api/business/sale", json={"amount": -10})
    assert res.status_code == 400


def test_business_summary_endpoint(store):
    client.post("/api/business/sale", json={"amount": 400})
    client.post("/api/business/expense", json={"amount": 100})
    res = client.get("/api/business/summary?period=day")
    body = res.json()
    assert body["revenue"] == 400.0
    assert body["profit"] == 300.0


def test_listener_status_default():
    res = client.get("/api/voice/listener/status")
    assert res.status_code == 200
    assert "running" in res.json()


def test_voice_command_web_price(monkeypatch):
    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("web.price", {"item": "iPhone"}))
    monkeypatch.setattr(app_module.web, "available", lambda: True)
    monkeypatch.setattr(app_module.web, "price",
                        lambda item, **kw: {"answer": "Rs 79900", "confident": True, "results": [], "query": item})
    res = client.post("/api/voice/command", json={"text": "price of iphone"})
    assert res.status_code == 200
    assert "79900" in res.json()["reply"]


def test_voice_command_web_price_opens_browser(monkeypatch):
    opened = {}
    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("web.price", {"item": "iPhone"}))
    monkeypatch.setattr(app_module.web, "available", lambda: True)
    monkeypatch.setattr(app_module.web, "price",
                        lambda item, **kw: {"answer": "reviews", "confident": False, "results": [], "query": item})
    monkeypatch.setattr(app_module.web, "open_page", lambda q: opened.setdefault("q", q) or True)
    client.post("/api/voice/command", json={"text": "price of iphone"})
    assert opened["q"] == "iPhone"


def test_voice_command_music_play(monkeypatch):
    class FakeMusic:
        def play(self, query):
            return {"ok": True, "playing": "Song"}

    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("music.play", {"query": "Song"}))
    monkeypatch.setattr(app_module, "_get_music", lambda: FakeMusic())
    res = client.post("/api/voice/command", json={"text": "play song"})
    assert "Song" in res.json()["reply"]


def test_voice_command_music_unconfigured(monkeypatch):
    class FakeMusic:
        def play(self, query):
            return {"ok": False, "error": "Spotify isn't set up yet."}

    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("music.play", {"query": "Song"}))
    monkeypatch.setattr(app_module, "_get_music", lambda: FakeMusic())
    res = client.post("/api/voice/command", json={"text": "play song"})
    assert "Spotify" in res.json()["reply"]

def test_voice_command_web_missing_dependency(monkeypatch):
    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("web.search", {"query": "telephone"}))
    monkeypatch.setattr(app_module.web, "available", lambda: False)
    res = client.post("/api/voice/command", json={"text": "search telephone"})
    assert res.status_code == 200
    assert "isn't set up" in res.json()["reply"]


def test_voice_command_web_search_network_error(monkeypatch):
    def boom(query, **kw):
        raise RuntimeError("net down")
    monkeypatch.setattr(app_module.intent, "route",
                        lambda text: Action("web.search", {"query": "telephone"}))
    monkeypatch.setattr(app_module.web, "available", lambda: True)
    monkeypatch.setattr(app_module.web, "search", boom)
    res = client.post("/api/voice/command", json={"text": "search telephone"})
    assert res.status_code == 200
    assert "internet" in res.json()["reply"]
