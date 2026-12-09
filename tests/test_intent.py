from __future__ import annotations

from sonu_core.intent import route


def _fake_llm(reply):
    def _call(transcript, model, url):
        return reply
    return _call


def test_llm_routes_to_tool():
    action = route("log a sale of five hundred",
                   llm=_fake_llm('{"tool": "business.sale", "args": {"amount": 500}}'))
    assert action.tool == "business.sale"
    assert action.args["amount"] == 500


def test_invalid_json_falls_back_to_rules():
    action = route("check my email", llm=_fake_llm("not json at all"))
    assert action.tool == "email.check"


def test_rule_routes_sale_with_amount():
    action = route("log a sale of 250 for coffee", llm=_fake_llm("{}"))
    assert action.tool == "business.sale"
    assert action.args["amount"] == 250.0


def test_rule_routes_task():
    action = route("remind me to call the supplier", llm=_fake_llm("{}"))
    assert action.tool == "tasks.add"
    assert "supplier" in action.args["title"]


def test_rule_routes_report_period():
    action = route("how much did I make this week", llm=_fake_llm("{}"))
    assert action.tool == "business.report"
    assert action.args["period"] == "week"


def test_rule_routes_customers():
    action = route("list my customers", llm=_fake_llm("{}"))
    assert action.tool == "business.customers"


def test_defaults_to_chat():
    action = route("tell me a joke", llm=_fake_llm("{}"))
    assert action.tool == "chat"


def test_rule_routes_price():
    action = route("what is the price of iPhone 15", llm=_fake_llm("{}"))
    assert action.tool == "web.price"
    assert "iphone" in action.args["item"].lower()


def test_rule_routes_search():
    action = route("search who invented the telephone", llm=_fake_llm("{}"))
    assert action.tool == "web.search"
    assert "telephone" in action.args["query"].lower()


def test_rule_routes_music_play():
    action = route("play Shape of You on Spotify", llm=_fake_llm("{}"))
    assert action.tool == "music.play"
    assert "shape of you" in action.args["query"].lower()


def test_rule_routes_music_controls():
    assert route("pause the music", llm=_fake_llm("{}")).tool == "music.pause"
    assert route("next song", llm=_fake_llm("{}")).tool == "music.next"


def test_report_still_wins_over_price():
    action = route("how much did I make this week", llm=_fake_llm("{}"))
    assert action.tool == "business.report"


def test_make_reservation_not_report():
    action = route("make a reservation for two", llm=_fake_llm("{}"))
    assert action.tool != "business.report"
