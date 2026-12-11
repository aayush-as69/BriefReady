"""Unit tests: pre-processing, extraction, classification, taxonomy."""
from briefready import engine, extract, lexicon, taxonomy
from briefready.preprocess import (clause_end, detect_contacts, map_masked_range, mask_sensitive, normalize_whitespace,
                                   split_sentences)


# ---------------------------------------------------------------- preprocess
def test_normalize_whitespace_keeps_offset_map_and_original():
    original = "Hello   world \n\n  again"
    norm, idx = normalize_whitespace(original)
    assert norm == "Hello world again"
    assert all(original[idx[i]] == norm[i] for i, ch in enumerate(norm) if ch != " ")
    assert original == "Hello   world \n\n  again"  # never altered


def test_sentences_preserve_original_offsets_and_skip_bullets():
    text = "I need a site. It must be fast!\n- 5 pages\n2) Blog e.g. weekly posts."
    for s in split_sentences(text):
        assert text[s["start"]:s["end"]] == s["text"]
    texts = [s["text"] for s in split_sentences(text)]
    assert texts[:3] == ["I need a site.", "It must be fast!", "5 pages"]
    assert "Blog e.g. weekly posts." in texts


def test_contact_detection_and_masking_roundtrip():
    text = "Mail me at jo@example.com or call +44 7700 900123. Budget $5,000."
    kinds = [c["kind"] for c in detect_contacts(text)]
    assert kinds == ["email", "phone"]
    masked, spans = mask_sensitive(text)
    assert "jo@example.com" not in masked and "7700" not in masked
    assert "[EMAIL]" in masked and "[PHONE]" in masked and "$5,000" in masked
    pos = masked.index("Budget $5,000")
    start, end = map_masked_range(pos, pos + len("Budget $5,000"), spans)
    assert text[start:end] == "Budget $5,000"
    pos = masked.index("[EMAIL]")
    assert map_masked_range(pos, pos + 3, spans) is None  # touches a placeholder


def test_money_is_not_mistaken_for_a_phone_number():
    assert detect_contacts("Budget is $1,000,000 or 2026-05-01") == []


def test_clause_end_stops_at_sentence_punctuation():
    text = "I will provide the logo. Then more."
    assert text[0:clause_end(text, 0)] == "I will provide the logo"


# ------------------------------------------------------------------- extract
def test_date_parsing_variants():
    cases = {
        "by March 15": ("absolute", "--03-15"),
        "on 3 April 2026": ("absolute", "2026-04-03"),
        "due 2026-05-01": ("iso", "2026-05-01"),
        "by Friday": ("weekday", "friday"),
        "tomorrow": ("relative", "tomorrow"),
        "within 2 weeks": ("duration", "2 week"),
        "in three days": ("duration", "3 day"),
        "by the end of June": ("period_end", "end of june"),
        "15/03/2026": ("numeric", "2026-03-15"),
    }
    for text, (kind, value) in cases.items():
        found = extract.find_dates("Deliver " + text + ".")
        assert found, text
        d = found[0]
        assert d["type"] == kind and d["value"] == value, (text, d)
        assert ("Deliver " + text)[d["start"]:d["end"]] == d["quote"]


def test_ambiguous_numeric_date_is_flagged_not_guessed():
    d = extract.find_dates("Due 03/04/2026")[0]
    assert d["value"].startswith("ambiguous:")


def test_number_parsing_digits_words_and_suffixes():
    assert extract.parse_number("1,200") == 1200
    assert extract.parse_number("twenty-five") == 25
    assert extract.parse_number("two") == 2
    assert extract.parse_number("banana") is None
    # hundreds multiply instead of adding ("one hundred" used to give 101)
    assert extract.parse_number("one hundred") == 100
    assert extract.parse_number("two hundred") == 200
    assert extract.parse_number("hundred") == 100
    assert extract.parse_number("three hundred and twenty-five") == 325
    assert extract.parse_number("hundred hundred") is None
    assert extract.parse_number("one two three four five") is None
    assert [n["value"] for n in extract.find_numbers("We need 5 pages, ten posts and 2k users")] == [5, 10, 2000]


def test_quantities_map_to_categories():
    q = {x["quote"]: x["category"] for x in extract.find_quantities("5 pages, 25 advanced features, two rounds of revisions, 3 days")}
    assert q["5 pages"] == "pages_screens"
    assert q["25 advanced features"] == "features"
    assert q["two rounds"] == "acceptance_criteria"
    assert not any("days" in k for k in q)


def test_budget_extraction_amounts_currency_and_context():
    b = extract.find_budget("My budget is $500-$800 for this.")[0]
    assert (b["min"], b["max"], b["currency"], b["context"]) == (500, 800, "USD", True)
    b = extract.find_budget("Paying 40 USD per video.")[0]
    assert b["min"] == 40 and b["currency"] == "USD"
    assert extract.find_budget("Budget is 2k")[0]["min"] == 2000
    assert extract.find_budget("I saw a site for $500 once.")[0]["context"] is False
    assert extract.find_budget("No money mentioned") == []


# --------------------------------------------------------------------- vague
def test_vague_terms_are_recognised_with_exact_offsets():
    text = "We want it ASAP, modern and user-friendly, with a few pages."
    found = {v["quote"]: v["category"] for v in lexicon.find_vague(text)}
    assert found["ASAP"] == "deadline_milestones"
    assert found["modern"] == "design_branding"
    assert found["user-friendly"] == "acceptance_criteria"
    assert found["a few pages"] == "pages_screens"
    for v in lexicon.find_vague(text):
        assert text[v["start"]:v["end"]] == v["quote"]


def test_lexicon_has_explanations_for_every_entry():
    for e in lexicon.LEXICON:
        assert all(e[k] for k in ("explanation", "why", "question", "category", "priority"))
        assert e["category"] in taxonomy.DECISION_BY_ID


# ------------------------------------------------------------ classification
def _classify(text):
    items, types, _ = engine.extract_items(text)
    return items, types


def test_confirmed_items_are_exact_quotes_with_offsets():
    text = "Build a website with 5 pages by March 15. Budget $500."
    items, types = _classify(text)
    confirmed = {i["quote"]: i for i in items if i["label"] == "confirmed"}
    assert {"website", "5 pages", "by March 15", "$500"} <= set(confirmed)
    for i in confirmed.values():
        assert text[i["start"]:i["end"]] == i["quote"]
    assert types == ["website"]


def test_quickly_is_unclear_never_a_deadline():
    items, _ = _classify("Build a website quickly.")
    assert any(i["label"] == "unclear" and i["quote"] == "quickly" for i in items)
    assert not any(i["label"] == "confirmed" and i["category"] == "deadline_milestones" for i in items)
    r = engine.analyse_rules("Build a website quickly.")
    missing = {i["category"] for i in r["items"] if i["label"] == "missing"}
    assert "deadline_milestones" not in missing  # timing is Unclear, not Missing, and no date is invented


def test_stated_deadline_is_not_marked_missing():
    r = engine.analyse_rules("I need a logo by 1 June.")
    assert "deadline_milestones" not in {i["category"] for i in r["items"] if i["label"] == "missing"}


def test_missing_items_have_no_quote_and_respect_applicability():
    r = engine.analyse_rules("Design a logo for my cafe.")
    missing = {i["category"]: i for i in r["items"] if i["label"] == "missing"}
    assert all(m["quote"] is None and m["start"] is None for m in missing.values())
    assert "pages_screens" not in missing and "features" not in missing  # not applicable to a logo
    assert "budget" in missing and "deadline_milestones" in missing


def test_nothing_recognised_yields_deliverables_missing_and_no_confirmed():
    r = engine.analyse_rules("Hello, can you help me?")
    assert not [i for i in r["items"] if i["label"] == "confirmed"]
    assert any(i["label"] == "missing" and i["category"] == "deliverables" and i["priority"] == "critical" for i in r["items"])


def test_duplicate_detection_merges_identical_quotes():
    text = "Needs a modern look. Very modern. We love modern."
    items, _ = _classify(text)
    modern = [i for i in items if i["quote"].lower() == "modern"]
    assert len(modern) == 1 and modern[0]["occurrences"] == 3
    assert len(modern[0]["other_spans"]) == 2


def test_negated_features_are_recorded_as_exclusions_not_features():
    items, _ = _classify("Please build a website with no animations.")
    ex = [i for i in items if i["kind"] == "exclusion"]
    assert ex and ex[0]["quote"].lower() == "no animations"
    assert not [i for i in items if i["kind"] == "feature" and i["quote"].lower() == "animations"]


def test_existing_assets_are_not_deliverables():
    items, _ = _classify("I will provide the content and you build the website. I already have a logo.")
    deliverables = [i["quote"].lower() for i in items if i["category"] == "deliverables"]
    assert "website" in deliverables and "content" not in deliverables and "logo" not in deliverables


def test_responsibility_dependency_objective_clauses():
    text = "I will provide the photos. Start after the logo is approved. We want to sell cakes online."
    items, _ = _classify(text)
    cats = {i["category"]: i["quote"] for i in items if i["label"] == "confirmed"}
    assert cats["content_ownership"] == "I will provide the photos"
    assert cats["dependencies"] == "after the logo is approved"
    assert cats["project_objective"] == "want to sell cakes online"


def test_generic_requirement_without_specifics_is_unclear():
    items, _ = _classify("It should reflect our values.")
    u = [i for i in items if i["label"] == "unclear" and i["kind"] == "requirement"]
    assert u and u[0]["quote"] == "should reflect our values"


# ------------------------------------------------------------------ taxonomy
def test_taxonomy_is_valid_and_complete():
    assert taxonomy.validate_taxonomy() == []
    assert len(taxonomy.DECISIONS) == 15
    bad = [{"id": "x", "label": "X", "priority": "urgent", "applies_to": "all", "why": "w", "question": "q"}]
    assert taxonomy.validate_taxonomy(bad)  # invalid priority is reported


def test_priority_by_type_raises_priority():
    features = taxonomy.DECISION_BY_ID["features"]
    assert taxonomy.priority_for(features, ["website"]) == "high"
    assert taxonomy.priority_for(features, ["ecommerce"]) == "critical"
