"""Early Hinglish support: romanised Hindi mixed with English, as clients write on WhatsApp.

Scope is deliberately small (no Devanagari, no full Hindi). The verifier rules do not change:
an item is Confirmed only with an exact quote, and a vague Hinglish phrase is never Confirmed.
"""
import datetime

import pytest

from briefready import engine, extract, service, verifier

REF = datetime.date(2026, 12, 14)


def items(text):
    found, _, _ = engine.extract_items(text, reference_date=REF)
    return found


def find(text, quote, label=None):
    return [i for i in items(text) if i["quote"] == quote and (label is None or i["label"] == label)]


@pytest.mark.parametrize("text,quote,category", [
    ("Website chahiye, jaldi se.", "jaldi se", "deadline_milestones"),
    ("Logo jaldi chahiye.", "jaldi", "deadline_milestones"),
    ("Ye kaam jald se jald karna hai.", "jald se jald", "deadline_milestones"),
    ("App turant chahiye.", "turant", "deadline_milestones"),
    ("Design kuch modern sa hona chahiye.", "kuch modern sa", "design_branding"),
    ("Logo achha sa chahiye.", "achha sa", "design_branding"),
    ("Website simple sa ho.", "simple sa", "design_branding"),
    ("Poster ekdum badhiya chahiye.", "badhiya", "design_branding"),
    ("App achhe se chalni chahiye.", "achhe se chalni", "acceptance_criteria"),
])
def test_vague_hinglish_is_unclear(text, quote, category):
    hits = find(text, quote)
    assert hits and all(h["label"] == "unclear" for h in hits)
    assert hits[0]["category"] == category
    assert quote in hits[0]["question"]


@pytest.mark.parametrize("text,quote", [
    ("Diwali se pehle chahiye.", "Diwali se pehle"),
    ("Holi tak ready hona chahiye.", "Holi tak"),
    ("Diwali ke pahle launch.", "Diwali ke pahle"),
    ("Eid ke liye banner.", "Eid ke liye"),
])
def test_hinglish_festival_deadline_is_unclear(text, quote):
    hit = find(text, quote, "unclear")
    assert hit and hit[0]["category"] == "deadline_milestones"
    assert hit[0]["value"]["date_kind"] == "holiday"
    assert "lie" not in hit[0]["value"]["normalized"] and "pehle" not in hit[0]["value"]["normalized"]


def test_hinglish_duration_is_a_relative_deadline():
    hit = find("5 page ki website, 2-3 hafte mein chahiye.", "2-3 hafte mein", "confirmed")
    assert hit and hit[0]["value"]["normalized"] == "2-3 week" and hit[0]["value"]["is_deadline"]
    assert hit[0]["value"]["date_kind"] == "relative_duration"


def test_lakh_without_currency_stays_unclear():
    hit = find("Budget 2-3 lakh hai.", "Budget 2-3 lakh", "unclear")
    assert hit and hit[0]["value"]["min"] == 200000 and hit[0]["value"]["max"] == 300000
    assert hit[0]["value"]["budget_type"] == "range"


def test_hazaar_and_rupaye():
    b = extract.find_budget("Budget 40 hazaar rupaye.")
    assert b[0]["quote"] == "Budget 40 hazaar rupaye" and b[0]["min"] == 40000 and b[0]["currency"] == "INR"
    # the English unit is no longer cut off either ("Budget 50" was quoted before)
    assert extract.find_budget("Budget 50 thousand for a logo.")[0]["quote"] == "Budget 50 thousand"


@pytest.mark.parametrize("text,quote,btype", [
    ("Budget lagbhag 5000 rupees.", "lagbhag 5000 rupees", "estimate"),
    ("Budget ₹15,000 tak.", "₹15,000", "maximum"),
    ("Budget approx ₹20,000.", "approx ₹20,000", "estimate"),
])
def test_budget_qualifiers(text, quote, btype):
    hit = [i for i in items(text) if i["category"] == "budget"]
    assert hit[0]["quote"] == quote and hit[0]["value"]["budget_type"] == btype


def test_lagbhag_count_is_approximate():
    hit = find("App mein lagbhag 10 screens chahiye.", "lagbhag 10 screens", "confirmed")
    assert hit and hit[0]["value"]["count_kind"] == "approximate"


@pytest.mark.parametrize("text,quote,category", [
    ("Online payment nahi chahiye.", "payment nahi chahiye", "features"),
    ("Chatbot ki zarurat nahi hai.", "Chatbot ki zarurat nahi hai", "features"),
    ("Mobile app nahi chahiye.", "Mobile app nahi chahiye", "deliverables"),
    ("Website bina login ke chahiye.", "bina login", "features"),
    ("We don't need a mobile app.", "don't need a mobile app", "deliverables"),
])
def test_exclusions(text, quote, category):
    hit = find(text, quote, "confirmed")
    assert hit and hit[0]["kind"] == "exclusion" and hit[0]["category"] == category
    # the excluded thing itself is never Confirmed as wanted
    ex = hit[0]
    assert not [i for i in items(text) if i["label"] == "confirmed" and i["kind"] in ("feature", "deliverable")
                and i["start"] < ex["end"] and ex["start"] < i["end"]]


def test_excluded_deliverable_does_not_set_project_type():
    _, types, _ = engine.extract_items("Mobile app nahi chahiye, sirf website.", reference_date=REF)
    assert types == ["website"]


def test_chahiye_is_a_request_verb_for_deliverables():
    found = items("Hello. Mujhe ek logo chahiye.")
    assert any(i["kind"] == "deliverable" and i["quote"] == "logo" for i in found)


def test_requirement_marker_without_specifics_is_unclear():
    hit = find("Har page fast hona chahiye.", "Har page fast hona chahiye", "unclear")
    assert hit and hit[0]["kind"] == "requirement"
    # "nahi chahiye" is never a requirement
    assert not [i for i in items("Pop-ups bilkul nahi chahiye.") if i["kind"] == "requirement"]
    # a specific item inside the clause wins over the generic requirement
    assert not [i for i in items("Website mein admin panel hona chahiye.") if i["kind"] == "requirement"]


@pytest.mark.parametrize("text,category", [
    ("Koi jaldi nahi hai.", "deadline_milestones"),
    ("Koi deadline nahi hai.", "deadline_milestones"),
    ("Budget flexible hai.", "budget"),
    ("Budget ki koi limit nahi.", "budget"),
])
def test_negative_answers(text, category):
    neg = extract.find_negative_answers(text)
    assert neg and neg[0]["category"] == category
    assert not [i for i in items(text) if i["label"] == "unclear" and i["category"] == "deadline_milestones" and "jaldi" in i["quote"].lower()]


@pytest.mark.parametrize("text", ["Acha, website chahiye.", "Hamare paas logo already hai. Website chahiye.",
                                  "Mujhe alag se login page chahiye."])
def test_no_false_alarms(text):
    found = items(text)
    assert not [i for i in found if i["label"] == "unclear" and i["quote"].lower() in ("acha", "alag se")]
    assert not [i for i in found if i["label"] == "confirmed" and i["quote"] == "logo"]


def test_full_analysis_keeps_quotes_exact_and_verified():
    text = ("Bhai mujhe apni bakery ke liye website chahiye. Budget 2-3 lakh hai. Diwali se pehle chahiye, jaldi se. "
            "Design kuch modern sa hona chahiye. Online payment nahi chahiye.")
    r = service.analyze(text)
    quoted = [i for i in r["items"] if i["label"] != "missing"]
    assert all(text[i["start"]:i["end"]] == i["quote"] for i in quoted)
    assert all(i["verified"] is True for i in quoted if i["label"] == "confirmed")
    assert verifier.verify_items(text, r["items"])[1]["ok"]
    confirmed = {i["quote"] for i in quoted if i["label"] == "confirmed"}
    assert not confirmed & {"Budget 2-3 lakh", "Diwali se pehle", "jaldi se", "kuch modern sa", "payment"}


def test_page_list_with_aur():
    found = items("5 pages chahiye: Home, About, Menu aur Contact.")
    assert {"Home", "About", "Menu", "Contact"} <= {i["quote"] for i in found if i["kind"] == "page" and i["label"] == "confirmed"}


def test_hinglish_sample_and_reply():
    from briefready import answerback
    from briefready.samples import SAMPLES
    sample = next(s for s in SAMPLES if s["id"] == "hinglish")
    r = service.analyze(sample["text"])
    res = answerback.apply_reply({"request": sample["text"]}, {"items": r["items"], "project_types": r["project_types"]},
                                 "reply-1", sample["reply"])
    changed = {c["category"]: c["new_label"] for c in res["changes"]}
    assert changed.get("budget") == "confirmed" and changed.get("deadline_milestones") == "confirmed"
