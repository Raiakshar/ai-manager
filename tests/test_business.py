from __future__ import annotations

import json

import pytest

from sonu_core.business import BusinessStore


def test_add_sale_and_expense(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    sale = store.add_sale(500, category="coffee")
    assert sale["type"] == "sale"
    assert sale["amount"] == 500.0
    store.add_expense(120.5, category="supplies")
    txs = store.transactions()
    assert len(txs) == 2


def test_summary_totals(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    store.add_sale(500)
    store.add_sale(300)
    store.add_expense(200)
    s = store.summary("day")
    assert s["revenue"] == 800.0
    assert s["expenses"] == 200.0
    assert s["profit"] == 600.0
    assert s["count"] == 3


def test_invalid_amount_raises(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    with pytest.raises(ValueError):
        store.add_sale(-5)
    with pytest.raises(ValueError):
        store.add_sale("not money")


def test_period_filter_excludes_old(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    store.add_sale(100)
    data = json.loads((tmp_path / "business.json").read_text())
    data["transactions"][0]["ts"] = 0
    (tmp_path / "business.json").write_text(json.dumps(data))
    assert store.transactions("day") == []
    assert len(store.transactions("all")) == 1


def test_customers(tmp_path):
    store = BusinessStore(tmp_path / "business.json")
    c = store.add_customer("Ravi", phone="999")
    assert c["name"] == "Ravi"
    assert store.list_customers()[0]["id"] == c["id"]
