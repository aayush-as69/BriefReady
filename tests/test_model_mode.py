"""Live-model extraction: evidence rules, fallbacks, the API switch and the quality report harness."""
import json

import pytest

import app as flask_app
from briefready import ai, api, model_eval, service
from scripts import evaluate_model

HEADERS = {"Content-Type": "application/json", "X-BriefReady": "1"}
TEXT = "I run a bakery in Leeds. I need a website with an online menu. Budget $500. It should feel modern."


def _response(items, **extra):
    return dict({"content": [{"type": "text", "text": "Here are the items."},
                             {"type": "tool_use", "name": "report_items", "input": {"items": items}}],
                 "usage": {"input_tokens": 300, "output_tokens": 90}, "model": "claude-opus-5-5"}, **extra)


def _transport(items, **extra):
    return lambda payload: _response(items, **extra)


def test_without_key_model_mode_falls_back_to_rules(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = service.analyze(TEXT, mode="model")
    assert r["mode"] == "rules_fallback" and "no API key" in r["mode_note"] and r["model_report"] is None
    assert r["items"] == service.analyze(TEXT)["items"]


def test_model_items_kept_one_by_one_and_fabrications_dropped():
    items = [
        {"label": "confirmed", "category": "features", "text": "Online menu", "quote": "online menu"},
        {"label": "confirmed", "category": "budget", "text": "Budget $900", "quote": "Budget $900"},  # not in the text
        {"label": "confirmed", "category": "context", "text": "Bakery in Leeds", "quote": "I run a bakery in Leeds"},
    ]
    r = service.analyze(TEXT, mode="model", ai_transport=_transport(items))
    assert r["mode"] == "model"
    rep = r["model_report"]
    assert rep["proposed"] == 3 and [x["quote"] for x in rep["rejected"]] == ["Budget $900"]
    menu = [i for i in r["items"] if i["quote"] == "online menu"]
    assert menu and menu[0]["label"] == "confirmed" and menu[0]["source"] == "ai" and menu[0]["verified"] is True
    assert not any("$900" in (i.get("quote") or "") for i in r["items"])
    assert all(TEXT[i["start"]:i["end"]] == i["quote"] for i in r["items"] if i["label"] != "missing")
    assert r["warnings"] and "dropped" in r["warnings"][0]


def test_agreement_keeps_the_rules_item_and_marks_it():
    rules = service.analyze(TEXT)["items"]
    budget = next(i for i in rules if i["category"] == "budget" and i["label"] == "confirmed")
    r = service.analyze(TEXT, mode="model", ai_transport=_transport(
        [{"label": "confirmed", "category": "budget", "text": "Budget $500", "quote": budget["quote"]}]))
    got = next(i for i in r["items"] if i["category"] == "budget" and i["label"] == "confirmed")
    assert got["source"] == "rules+model" and got.get("value") == budget.get("value")
    assert r["model_report"]["agreed_with_rules"] == 1


def test_unsupported_claim_is_demoted_never_confirmed():
    r = service.analyze(TEXT, mode="model", ai_transport=_transport(
        [{"label": "confirmed", "category": "features", "text": "A 12 page website with Stripe", "quote": "I need a website"}]))
    item = next(i for i in r["items"] if i["quote"] == "I need a website")
    assert item["label"] == "unclear" and item["verification"]["status"] == "demoted"
    assert r["model_report"]["demoted"] == 1


def test_invalid_item_is_dropped_without_losing_the_rest():
    r = service.analyze(TEXT, mode="model", ai_transport=_transport([
        {"label": "confirmed", "category": "nonsense", "text": "x", "quote": "Leeds"},
        {"label": "confirmed", "category": "features", "text": "Online menu", "quote": "online menu"}]))
    assert r["mode"] == "model" and len(r["model_report"]["rejected"]) == 1
    assert any(i["quote"] == "online menu" for i in r["items"])


def test_safety_net_off_shows_the_model_alone():
    with_net = service.analyze(TEXT, mode="model", ai_transport=_transport([]))
    alone = service.analyze(TEXT, mode="model", ai_transport=_transport([]), safety_net=False)
    assert [i for i in with_net["items"] if i["label"] != "missing"] and not [i for i in alone["items"] if i["label"] != "missing"]


@pytest.mark.parametrize("raw", [_response([], stop_reason="refusal"), _response([], stop_reason="max_tokens"), {"content": []}])
def test_refusal_truncation_and_missing_tool_call_fall_back(raw):
    r = service.analyze(TEXT, mode="model", ai_transport=lambda p: raw)
    assert r["mode"] == "rules_fallback" and r["items"] == service.analyze(TEXT)["items"]


def test_payload_uses_current_model_without_forced_tool_choice(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    p = ai.build_payload("hello", "extract")
    assert p["model"] == "claude-opus-5-5" and p["tool_choice"] == {"type": "auto"} and p["fallbacks"] == "default"
    assert "EVERY requirement" in p["system"] and "{task}" not in p["system"]
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-haiku-4-5")
    assert "fallbacks" not in ai.build_payload("hello")


def test_api_mode_switch(monkeypatch):
    flask_app.app.config["TESTING"] = True
    api.API_LIMITER.hits.clear()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    client = flask_app.app.test_client()
    bad = client.post("/api/analyze", data=json.dumps({"text": TEXT, "mode": "magic"}), headers=HEADERS)
    assert bad.status_code == 400
    res = client.post("/api/analyze", data=json.dumps({"text": TEXT, "mode": "model"}), headers=HEADERS).get_json()
    assert res["mode"] == "rules_fallback"
    monkeypatch.setattr(api, "AI_LIMITER", api.RateLimiter(1, 60))
    codes = [client.post("/api/analyze", data=json.dumps({"text": TEXT, "mode": "model"}), headers=HEADERS).status_code for _ in range(2)]
    assert codes == [200, 429]
    assert client.post("/api/analyze", data=json.dumps({"text": TEXT, "mode": "rules"}), headers=HEADERS).status_code == 200


# ----------------------------------------------------------------- report harness
CASES = [{"id": "t1", "category": "website", "text": TEXT, "expect": {"confirmed": ["Budget $500"], "unclear": ["modern"]}}]


def test_simulated_run_keeps_every_evidence_invariant():
    res = model_eval.run(evaluate_model._load("golden_corpus.json")[:12], model_eval.simulated_model)
    integ = res["integrity"]
    assert integ["requests"] == 12 and not res["errors"]
    assert integ["rejected"] > 0 and integ["confirmed_exact"] == integ["confirmed"] and integ["reverify_clean"] == 12
    report = model_eval.build_report(res, "simulated", "simulated", "2026-12-09", "1.0.0", 12)
    assert "No live model was used" in report and "Cost of this run" not in report


def test_recorded_answers_replay_to_the_same_report(tmp_path):
    path = tmp_path / "run.jsonl"
    rec = model_eval.Recorder(model_eval.simulated_model, str(path))
    first = model_eval.build_report(model_eval.run(CASES, rec), "replay", "m", "d", "v", 1)
    second = model_eval.build_report(model_eval.run(CASES, model_eval.Replay(str(path))), "replay", "m", "d", "v", 1)
    assert first == second and len(path.read_text().splitlines()) == 1


def test_replay_never_guesses_an_unrecorded_answer(tmp_path):
    path = tmp_path / "empty.jsonl"
    path.write_text("")
    res = model_eval.run(CASES, model_eval.Replay(str(path)))
    assert res["errors"] and res["integrity"]["requests"] == 0


def test_live_report_without_key_sends_nothing(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert evaluate_model.main(["--live"]) == 2
    assert "nothing was sent" in capsys.readouterr().err


def test_rules_veto_keeps_ambiguous_values_unclear():
    text = "Logo and business cards. Budget around 2-3 lakhs. Need it before Diwali."
    items = [{"label": "confirmed", "category": "budget", "text": "Budget 2-3 lakhs", "quote": "2-3 lakhs"},
             {"label": "confirmed", "category": "deadline_milestones", "text": "Before Diwali", "quote": "before Diwali"},
             {"label": "confirmed", "category": "deliverables", "text": "Business cards", "quote": "business cards"}]
    for net in (True, False):
        r = service.analyze(text, mode="model", ai_transport=_transport(items), safety_net=net)
        conf = [i["quote"] for i in r["items"] if i["label"] == "confirmed"]
        assert not any("lakhs" in q or "Diwali" in q for q in conf)
        unclear = [i for i in r["items"] if i["label"] == "unclear"]
        assert any("lakhs" in i["quote"] for i in unclear) and any("Diwali" in i["quote"] for i in unclear)
        assert all(i["question"] for i in unclear)
        assert "business cards" in conf
        assert r["model_report"]["rules_veto"] >= 2


def test_rules_veto_never_touches_clear_facts():
    items = [{"label": "confirmed", "category": "features", "text": "Online menu", "quote": "online menu"}]
    r = service.analyze(TEXT, mode="model", ai_transport=_transport(items))
    assert r["model_report"]["rules_veto"] == 0
    assert any(i["quote"] == "online menu" and i["label"] == "confirmed" for i in r["items"])
