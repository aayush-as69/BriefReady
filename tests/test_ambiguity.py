"""Dates, currency and numbers: explicit versus relative, estimates versus fixed, ranges versus exact values.

Every test pins the reference date, so nothing depends on the day the suite runs.
"""
import datetime

import pytest

from briefready import extract, interpret, service

REF = "2026-12-08"  # a Tuesday
PREFIX = "I need a website for my bakery. "


def _items(sentence, category, label=None):
    text = PREFIX + sentence
    r = service.analyze(text, reference_date=REF)
    out = [i for i in r["items"] if i["category"] == category and i["label"] != "missing" and i["start"] >= len(PREFIX)]
    if label:
        out = [i for i in out if i["label"] == label]
    for i in out:  # the original wording is always preserved verbatim
        assert text[i["start"]:i["end"]] == i["quote"]
    return out


def _one(sentence, category):
    found = _items(sentence, category)
    assert len(found) == 1, found
    return found[0]


# -------------------------------------------------------------------- dates
def test_explicit_iso_date_is_confirmed_and_marked_explicit():
    it = _one("Deadline is 2027-01-15.", "deadline_milestones")
    assert it["label"] == "confirmed" and it["value"]["date_kind"] == "explicit"


def test_unambiguous_day_first_numeric_date_is_explicit():
    it = _one("We need it by 15/01/2027.", "deadline_milestones")
    assert it["label"] == "confirmed" and it["value"]["normalized"] == "2027-01-15"


@pytest.mark.parametrize("sentence, quote, readings", [
    ("Deadline: by 05/06/2027.", "05/06/2027", ("5 June 2027", "6 May 2027")),
    ("Launch on 03.04.27.", "03.04.27", ("3 April 2027", "4 March 2027")),
])
def test_day_month_ambiguous_dates_are_unclear_with_both_readings(sentence, quote, readings):
    it = _one(sentence, "deadline_milestones")
    assert it["label"] == "unclear" and it["quote"] == quote
    assert it["value"]["date_kind"] == "ambiguous_format" and len(it["value"]["candidates"]) == 2
    for r in readings:
        assert r in it["explanation"] and r in it["question"]


def test_next_friday_is_relative_and_ambiguous():
    it = _one("We need it by next Friday.", "deadline_milestones")
    assert it["label"] == "unclear" and it["value"]["date_kind"] == "relative"
    assert it["value"]["candidates"] == ["2026-12-11", "2026-12-18"]
    assert REF in it["explanation"] and "calendar date" in it["question"]


@pytest.mark.parametrize("sentence, expected", [
    ("Need it delivered tomorrow.", "2026-12-09"),
    ("Launch by end of month.", "2026-12-31"),
    ("Can you finish by Thursday?", "2026-12-10"),
])
def test_single_reading_relative_dates_record_the_assumption(sentence, expected):
    it = _one(sentence, "deadline_milestones")
    assert it["value"]["date_kind"] == "relative" and it["value"]["candidates"] == [expected]
    assert REF in it["value"]["assumption"]


def test_within_two_weeks_is_a_duration_not_a_date():
    it = _one("Deliver within two weeks.", "deadline_milestones")
    v = it["value"]
    assert v["date_kind"] == "relative_duration" and "start" in v["assumption"]
    assert v["candidates"] == ["2026-12-22"]


def test_date_without_year_documents_the_assumed_year():
    it = _one("Deadline is 10 January.", "deadline_milestones")
    assert it["label"] == "confirmed" and it["value"]["date_kind"] == "explicit_no_year"
    assert it["value"]["assumed"] == "2027-01-10" and "No year given" in it["value"]["assumption"]


def test_time_without_time_zone_is_flagged():
    it = _one("Deadline is 2027-01-15 at 5pm.", "deadline_milestones")
    assert it["label"] == "unclear" and it["quote"] == "2027-01-15 at 5pm"
    assert it["value"]["time_zone"] is None and "time zone" in it["question"]


def test_time_with_time_zone_is_kept_not_assumed():
    it = _one("Deadline is 2027-01-15 at 5pm EST.", "deadline_milestones")
    assert it["label"] == "confirmed" and it["value"]["time_zone"] == "EST"


def test_reference_date_changes_the_explanation_not_the_label():
    a = service.analyze(PREFIX + "Need it tomorrow.", reference_date="2027-03-01")
    it = next(i for i in a["items"] if i["category"] == "deadline_milestones")
    assert it["value"]["candidates"] == ["2027-03-02"] and a["reference_date"] == "2027-03-01"


def test_invalid_reference_date_falls_back_to_today():
    today = datetime.date.today()
    assert interpret.parse_reference_date("not-a-date") == today
    assert interpret.parse_reference_date("2026-02-30") == today
    assert interpret.parse_reference_date("1999-01-01") == today  # implausibly far away


# ------------------------------------------------------------------- budget
def test_budget_without_currency_is_unclear_not_assumed():
    it = _one("Budget around 50k.", "budget")
    assert it["label"] == "unclear" and it["value"]["currency"] is None
    assert "no currency" in it["explanation"] and "currency" in it["question"]
    assert it["value"]["budget_type"] == "estimate" and it["value"]["approximate"] is True


def test_lakh_range_is_a_range_and_does_not_assume_rupees():
    it = _one("Our budget is between 1 and 2 lakhs.", "budget")
    assert it["quote"] == "between 1 and 2 lakhs"
    assert (it["value"]["min"], it["value"]["max"]) == (100000, 200000)
    assert it["value"]["budget_type"] == "range" and it["value"]["currency"] is None
    assert it["label"] == "unclear" and "suggests Indian rupees" in it["explanation"]


def test_dollar_amount_is_confirmed_with_currency():
    it = _one("Budget is $5,000.", "budget")
    assert it["label"] == "confirmed" and it["value"]["currency"] == "USD" and it["value"]["budget_type"] == "stated"


@pytest.mark.parametrize("sentence, quote, btype", [
    ("Budget is ₹50,000 fixed.", "₹50,000", "fixed"),
    ("Budget max 3000 dollars.", "Budget max 3000 dollars", "maximum"),
    ("Budget is roughly $2k-3k.", "roughly $2k-3k", "range"),
    ("We can spend around $800.", "around $800", "estimate"),
])
def test_budget_type_distinguishes_fixed_estimate_cap_and_range(sentence, quote, btype):
    it = _one(sentence, "budget")
    assert it["quote"] == quote and it["value"]["budget_type"] == btype


def test_estimate_keeps_its_hedge_in_the_quotation():
    it = _one("We can spend around $800.", "budget")
    assert it["quote"].startswith("around") and it["value"]["approximate"] is True


def test_range_unit_is_shared_only_when_it_makes_sense():
    assert extract._amounts("2-3k") == [2000, 3000]
    assert extract._amounts("$500-1k") == [500, 1000]
    assert extract._amounts("1 and 2 lakhs") == [100000, 200000]


def test_between_amounts_need_budget_context():
    assert not [b for b in extract.find_budget("Between 2 and 3 pages are fine.")]


# ------------------------------------------------------------------ numbers
def test_vague_count_is_unclear_and_not_converted_to_a_number():
    it = _one("It will have a few hundred users.", "technical_requirements")
    assert it["label"] == "unclear" and it["quote"] == "a few hundred users"
    assert it["value"]["number"] is None and it["value"]["count_kind"] == "vague"


def test_en_dash_range_is_a_range_not_an_exact_value():
    it = _one("It must support 10–15 concurrent users.", "technical_requirements")
    assert it["quote"] == "10–15 concurrent users"
    assert it["value"]["count_kind"] == "range" and (it["value"]["min"], it["value"]["max"]) == (10, 15)


def test_approximate_count_keeps_the_qualifier():
    it = _one("We expect about 500 users.", "technical_requirements")
    assert it["quote"] == "about 500 users" and it["value"]["count_kind"] == "approximate"


def test_exact_count_is_marked_exact():
    it = _one("It should have 5 pages.", "pages_screens")
    assert it["label"] == "confirmed" and it["value"]["count_kind"] == "exact"


# ---------------------------------------------------------------------- API
def test_api_uses_the_browser_reference_date():
    import app as flask_app

    c = flask_app.app.test_client()
    h = {"Content-Type": "application/json", "X-BriefReady": "1"}
    r = c.post("/api/analyze", headers=h, json={"text": PREFIX + "Need it tomorrow.", "reference_date": "2027-03-01"}).get_json()
    assert r["reference_date"] == "2027-03-01"
    bad = c.post("/api/analyze", headers=h, json={"text": PREFIX + "Need it tomorrow.", "reference_date": "<script>"}).get_json()
    assert bad["reference_date"] == datetime.date.today().isoformat()


def test_reply_dates_use_the_analysis_reference_date():
    from briefready import answerback

    text = "I need a website for my bakery."
    a = service.analyze(text, reference_date="2027-03-01")
    res = answerback.apply_reply({"request": text}, {"items": a["items"], "project_types": a["project_types"],
                                                    "reference_date": a["reference_date"]}, "reply-1", "We need it by next Friday.")
    it = next(i for i in res["analysis"]["items"] if i["category"] == "deadline_milestones")
    assert it["label"] == "unclear" and it["value"]["candidates"] == ["2027-03-05", "2027-03-12"]


def test_absurdly_long_numbers_do_not_crash_budget_parsing():
    assert extract._amounts("₹" + "9" * 400) == []
    assert service.analyze("Budget ₹" + "9" * 4000)["items"] is not None


def test_range_with_currency_on_both_sides_is_one_unclear_budget():
    from briefready import service
    r = service.analyze("Looking for a logo and business cards. Somewhere between £300 and £500. Need it in 2 weeks.")
    budget = [i for i in r["items"] if i["category"] == "budget" and i["label"] != "missing"]
    assert [(i["label"], i["quote"]) for i in budget] == [("unclear", "between £300 and £500")]
    # without money in the words and without a budget word, "between" stays a count, not a budget
    r = service.analyze("We need between 2 and 3 pages.")
    assert not [i for i in r["items"] if i["category"] == "budget" and i["label"] != "missing"]
