from __future__ import annotations

from sonu_core import web


def test_search_with_fake():
    fake = lambda q, max_results=5: [{"title": "A", "snippet": "s", "url": "u"}]
    res = web.search("phone", searcher=fake)
    assert res[0]["title"] == "A"


def test_price_confident():
    fake = lambda q, max_results=5: [
        {"title": "iPhone", "snippet": "Price Rs 79,900 at StoreX", "url": "u"}
    ]
    r = web.price("iPhone", searcher=fake)
    assert r["confident"] is True
    assert "79" in r["answer"]


def test_price_not_confident():
    fake = lambda q, max_results=5: [
        {"title": "iPhone", "snippet": "Latest reviews and specs", "url": "u"}
    ]
    r = web.price("iPhone", searcher=fake)
    assert r["confident"] is False


def test_search_handles_error():
    def boom(q, max_results=5):
        raise RuntimeError("net down")
    assert web.search("x", searcher=boom) == []


def test_open_page_uses_browser(monkeypatch):
    called = {}

    def fake_open(url):
        called["url"] = url
        return True

    monkeypatch.setattr(web.webbrowser, "open", fake_open)
    assert web.open_page("iphone price") is True
    assert "iphone+price" in called["url"]

def test_price_uses_title_when_price_is_there():
    fake = lambda q, max_results=5: [
        {"title": "iPhone 15 Price Rs 79,900", "snippet": "Latest reviews", "url": "u"}
    ]
    r = web.price("iPhone 15", searcher=fake)
    assert r["confident"] is True
    assert "79" in r["answer"]
    assert "reviews" not in r["answer"].lower()


def test_search_raises_when_requested():
    def boom(q, max_results=5):
        raise RuntimeError("net down")
    import pytest
    with pytest.raises(RuntimeError):
        web.search("x", searcher=boom, raise_errors=True)
