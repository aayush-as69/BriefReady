"""Brief organisation: priorities and section moves are exported with the entry's original evidence."""
import app as flask_app

from briefready import brief as brief_mod, service

H = {"Content-Type": "application/json", "X-BriefReady": "1"}


def _brief():
    return service.analyze(
        "I need a 5-page website for my bakery by 10 March 2027. Budget is $3,000. It must have an online menu.")["brief"]


def test_importance_is_exported_in_markdown_and_text():
    b = _brief()
    feat = next(s for s in b["sections"] if s["key"] == "deliverables")
    feat["items"][0]["importance"] = "must"
    secs = brief_mod.sanitize_brief(b)
    _, md = brief_mod.render_export(secs, fmt="md")
    _, txt = brief_mod.render_export(secs, fmt="txt")
    assert "✔ Client-stated · Must have**" in md and "[MUST HAVE]" in txt


def test_unknown_importance_is_dropped():
    b = _brief()
    b["sections"][0]["items"].append({"text": "x", "label": "user", "importance": "<b>urgent</b>"})
    secs = brief_mod.sanitize_brief(b)
    assert secs[0]["items"][-1]["importance"] is None
    assert "urgent" not in brief_mod.render_export(secs)[1]


def test_moved_and_edited_entry_keeps_its_source_quote_and_offsets():
    text = "I need a 5-page website for my bakery by 10 March 2027. Budget is $3,000."
    b = service.analyze(text)["brief"]
    src = next(s for s in b["sections"] if s["key"] == "timeline")
    item = src["items"].pop(0)
    assert text[item["start"]:item["end"]] == item["quote"] == "by 10 March 2027"
    item["text"], item["edited"] = "Launch before the spring menu", True
    next(s for s in b["sections"] if s["key"] == "notes")["items"].append(item)
    out = brief_mod.render_export(brief_mod.sanitize_brief(b), fmt="md")[1]
    notes = out.split("Additional notes")[1]
    assert "Launch before the spring menu (edited)" in notes
    assert "Source: “%s” (original request, chars %d–%d)" % (item["quote"], item["start"], item["end"]) in notes


def test_export_api_accepts_importance():
    b = _brief()
    b["sections"][2]["items"].append({"text": "Hosting", "label": "user", "importance": "could"})
    r = flask_app.app.test_client().post("/api/export", headers=H, json={"format": "md", "brief": b})
    assert r.status_code == 200 and "✎ User-added · Could have** Hosting" in r.get_json()["content"]
