"""Online web search and price lookup via DuckDuckGo (optional dependency)."""

from __future__ import annotations

import re
import webbrowser
from urllib.parse import quote_plus

_PRICE_RE = re.compile(
    r"(?:₹|rs\.?|inr|\$|usd|€|eur|£|gbp)\s?\d[\d,]*(?:\.\d+)?", re.I
)


def _default_searcher(query: str, max_results: int = 5) -> list[dict]:
    from ddgs import DDGS

    results = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=max_results):
            results.append({
                "title": r.get("title", ""),
                "snippet": r.get("body", ""),
                "url": r.get("href", ""),
            })
    return results


def search(query: str, max_results: int = 5, searcher=None, *,
           raise_errors: bool = False) -> list[dict]:
    if not query:
        return []
    fn = searcher or _default_searcher
    try:
        return fn(query, max_results=max_results)
    except Exception:  # noqa: BLE001
        if raise_errors:
            raise
        return []


def price(item: str, searcher=None, *, raise_errors: bool = False) -> dict:
    if not item.strip():
        return {"query": item, "answer": "", "results": [], "confident": False}
    results = search(f"{item} price", max_results=5, searcher=searcher,
                     raise_errors=raise_errors)
    answer = ""
    confident = False
    for r in results:
        snippet = r.get("snippet", "")
        title = r.get("title", "")
        if _PRICE_RE.search(snippet):
            answer, confident = snippet, True
            break
        if _PRICE_RE.search(title):
            answer, confident = title, True
            break
    if not answer and results:
        answer = results[0].get("snippet") or results[0].get("title") or ""
    return {"query": item, "answer": answer, "results": results, "confident": confident}


def open_page(query: str) -> bool:
    url = "https://duckduckgo.com/?q=" + quote_plus(query)
    try:
        return bool(webbrowser.open(url))
    except Exception:  # noqa: BLE001
        return False


def available() -> bool:
    try:
        import ddgs  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False
