"""Local business tracker (sales, expenses, customers) backed by JSON."""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

PERIOD_SECONDS = {"day": 86400, "week": 7 * 86400, "month": 30 * 86400}
DEFAULT_CURRENCY = "INR"


def _validate_amount(amount: Any) -> float:
    try:
        value = float(amount)
    except (TypeError, ValueError):
        raise ValueError("amount must be a number")
    if value <= 0:
        raise ValueError("amount must be a positive number")
    return round(value, 2)


def _cutoff(period: str | None) -> float | None:
    if not period or period == "all":
        return None
    secs = PERIOD_SECONDS.get(period)
    if secs is None:
        raise ValueError(f"unknown period: {period}")
    return time.time() - secs


class BusinessStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self._write({"transactions": [], "customers": []})

    def _read(self) -> dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            data.setdefault("transactions", [])
            data.setdefault("customers", [])
            return data
        except (json.JSONDecodeError, FileNotFoundError):
            return {"transactions": [], "customers": []}

    def _write(self, data: dict[str, Any]) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, default=str)

    def _add_tx(self, tx_type: str, amount: Any, category: str = "",
                note: str = "", customer: str = "") -> dict[str, Any]:
        value = _validate_amount(amount)
        tx = {
            "id": uuid.uuid4().hex[:12],
            "type": tx_type,
            "amount": value,
            "currency": DEFAULT_CURRENCY,
            "category": category or ("sales" if tx_type == "sale" else "general"),
            "note": note,
            "customer": customer,
            "ts": time.time(),
        }
        with self._lock:
            data = self._read()
            data["transactions"].append(tx)
            self._write(data)
        return tx

    def add_sale(self, amount: Any, category: str = "", note: str = "",
                 customer: str = "") -> dict[str, Any]:
        return self._add_tx("sale", amount, category, note, customer)

    def add_expense(self, amount: Any, category: str = "", note: str = "",
                    customer: str = "") -> dict[str, Any]:
        return self._add_tx("expense", amount, category, note, customer)

    def transactions(self, period: str = "all") -> list[dict[str, Any]]:
        cutoff = _cutoff(period)
        with self._lock:
            txs = self._read()["transactions"]
        if cutoff is None:
            return txs
        return [t for t in txs if t["ts"] >= cutoff]

    def summary(self, period: str = "day") -> dict[str, Any]:
        txs = self.transactions(period)
        revenue = sum(t["amount"] for t in txs if t["type"] == "sale")
        expenses = sum(t["amount"] for t in txs if t["type"] == "expense")
        cats: dict[tuple[str, str], float] = {}
        for t in txs:
            key = (t["type"], t["category"])
            cats[key] = cats.get(key, 0.0) + t["amount"]
        top = [
            {"type": k[0], "category": k[1], "amount": round(v, 2)}
            for k, v in sorted(cats.items(), key=lambda kv: kv[1], reverse=True)[:5]
        ]
        return {
            "period": period,
            "revenue": round(revenue, 2),
            "expenses": round(expenses, 2),
            "profit": round(revenue - expenses, 2),
            "count": len(txs),
            "top_categories": top,
        }

    def add_customer(self, name: str, phone: str = "", notes: str = "") -> dict[str, Any]:
        customer = {
            "id": uuid.uuid4().hex[:12],
            "name": (name or "").strip(),
            "phone": phone,
            "notes": notes,
            "created_at": time.time(),
        }
        with self._lock:
            data = self._read()
            data["customers"].append(customer)
            self._write(data)
        return customer

    def list_customers(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()["customers"]


def default_business() -> BusinessStore:
    home = os.environ.get("SONU_HOME", str(Path.home() / ".sonu"))
    return BusinessStore(Path(home) / "business.json")
