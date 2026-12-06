"""Golden corpus: a repeatable benchmark of 30 synthetic requests.

This measures whether the rules behave as designed on *synthetic* text. It is not
evidence of real-world accuracy, which would need a corpus of real client messages.
"""
import json
import os

import pytest

from briefready import brief, service, verifier

with open(os.path.join(os.path.dirname(__file__), "golden_corpus.json"), encoding="utf-8") as fh:
    CORPUS = json.load(fh)


def _has(substrings, quotes):
    return [s for s in substrings if not any(s.lower() in q.lower() for q in quotes)]


def test_corpus_has_30_requests_across_required_categories():
    assert len(CORPUS) == 30
    cats = {c["category"] for c in CORPUS}
    for needed in ["website", "logo", "mobile app", "e-commerce", "video editing", "content creation", "SEO", "design", "contradictory", "ambiguous"]:
        assert needed in cats


@pytest.mark.parametrize("case", CORPUS, ids=[c["id"] for c in CORPUS])
def test_expectations(case):
    r = service.analyze(case["text"])
    exp = case["expect"]
    items = r["items"]
    confirmed = [i["quote"] for i in items if i["label"] == "confirmed"]
    unclear = [i["quote"] for i in items if i["label"] == "unclear"]
    missing = {i["category"] for i in items if i["label"] == "missing"}
    assert not _has(exp.get("confirmed", []), confirmed), "confirmed missing: %s (got %s)" % (_has(exp.get("confirmed", []), confirmed), confirmed)
    assert not _has(exp.get("unclear", []), unclear), "unclear missing: %s (got %s)" % (_has(exp.get("unclear", []), unclear), unclear)
    assert set(exp.get("missing", [])) <= missing, "missing expected %s got %s" % (exp.get("missing"), missing)
    assert not (set(exp.get("not_missing", [])) & missing), "wrongly missing: %s" % (set(exp["not_missing"]) & missing)
    assert not (set(exp.get("not_applicable", [])) & missing), "not applicable but missing: %s" % (set(exp["not_applicable"]) & missing)
    tension_ids = {t["id"] for t in r["tensions"]}
    assert set(exp.get("tensions", [])) <= tension_ids, "tensions expected %s got %s" % (exp.get("tensions"), tension_ids)
    for tid in exp.get("contradictions", []):
        assert next(t for t in r["tensions"] if t["id"] == tid)["type"] == "contradiction"
    if exp.get("no_confirmed_deliverable"):
        assert not [i for i in items if i["label"] == "confirmed" and i["category"] == "deliverables"]
    if exp.get("no_pii_in_quotes"):
        assert all("@" not in q and "415" not in q for q in confirmed + unclear)


# ----- critical acceptance invariants, checked on every corpus request -----
@pytest.mark.parametrize("case", CORPUS, ids=[c["id"] for c in CORPUS])
def test_invariants(case):
    text = case["text"]
    r = service.analyze(text)
    assert r["mode"] == "rules"  # works without any API key
    assert r["verification"]["ok"], r["verification"]["failures"]
    for it in r["items"]:
        if it["label"] == "confirmed":  # zero fabricated facts; 100% carry a verified quotation
            assert it["verified"] is True
            assert it["quote"] and text[it["start"]:it["end"]] == it["quote"]
        if it["label"] == "unclear":
            assert text[it["start"]:it["end"]] == it["quote"]
            assert it["explanation"] and it["why_it_matters"] and it["question"]
        if it["label"] == "missing":
            assert it["quote"] is None and it["start"] is None
    for t in r["tensions"]:  # tension evidence is never invented
        for e in t["evidence"]:
            assert text[e["start"]:e["end"]] == e["quote"]
    assert len(r["questions"]) <= 8
    # An independent re-verification of the final output must find nothing to fix.
    _, again = verifier.verify_items(text, r["items"])
    assert again["ok"]


@pytest.mark.parametrize("case", CORPUS, ids=[c["id"] for c in CORPUS])
def test_brief_only_contains_verified_quotes_and_tbc(case):
    text = case["text"]
    r = service.analyze(text)
    for sec in r["brief"]["sections"]:
        if sec["key"] in ("unresolved", "notes"):
            continue
        for b in sec["items"]:
            assert b["label"] == "confirmed" and b["verified"] is True
            assert text[b["start"]:b["end"]] == b["quote"] == b["text"]
    _, content = brief.render_export(r["brief"]["sections"], r["checklist"], [], {}, "md")
    empty = [s["title"] for s in r["brief"]["sections"] if not s["items"]]
    for _ in empty:
        assert "To be confirmed" in content
    # Never invented: typical/assumed values must not appear.
    for banned in ("typically", "assumed", "approximately 5 pages"):
        assert banned not in content.lower()
