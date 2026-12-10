"""Unit tests: verifier, tensions, questions, brief, export and answer-back."""
import copy

from briefready import answerback, brief, engine, questions, service, tension, verifier

REQUEST = "I need a modern website for my bakery. Deadline is tomorrow. Budget $500."


def _item(label="confirmed", quote="website", text=None, start=None, end=None, **extra):
    start = REQUEST.index(quote) if start is None else start
    it = {"id": "c1", "label": label, "category": "deliverables", "kind": "deliverable", "text": text or quote,
          "quote": quote, "start": start, "end": start + len(quote) if end is None else end, "doc": "request", "source": "rules",
          "verified": False, "verification": None}
    it.update(extra)
    return it


# ------------------------------------------------------------------ verifier
def test_exact_quote_and_offsets_verify():
    out, rep = verifier.verify_items(REQUEST, [_item()])
    assert out[0]["verified"] is True and out[0]["label"] == "confirmed" and rep["ok"]


def test_paraphrased_quote_is_rejected():
    out, rep = verifier.verify_items(REQUEST, [_item(quote="web site", start=9, end=17)])
    assert out == [] and rep["discarded"] == 1 and not rep["ok"]


def test_quote_not_in_input_is_rejected():
    out, rep = verifier.verify_items(REQUEST, [_item(quote="mobile app", start=0, end=10)])
    assert out == [] and rep["discarded"] == 1


def test_wrong_offsets_demote_confirmed_to_unclear_never_promote():
    out, rep = verifier.verify_items(REQUEST, [_item(start=0, end=7)])
    assert out[0]["label"] == "unclear" and out[0]["start"] == REQUEST.index("website")
    assert out[0]["verification"]["status"] == "demoted" and rep["demoted"] == 1
    # an Unclear item is never promoted, even when everything checks out
    out, _ = verifier.verify_items(REQUEST, [_item(label="unclear", explanation="e", why_it_matters="w", question="q")])
    assert out[0]["label"] == "unclear"


def test_unsupported_claim_is_demoted():
    bad = _item(text="Website with 12 pages and Stripe payments")
    out, rep = verifier.verify_items(REQUEST, [bad])
    assert out[0]["label"] == "unclear" and rep["demoted"] == 1


def test_missing_item_with_quote_is_discarded():
    m = engine.make_missing(engine.taxonomy.DECISIONS[1], [])
    m["id"] = "m1"
    m["quote"] = "invented"
    out, rep = verifier.verify_items(REQUEST, [m])
    assert out == [] and rep["discarded"] == 1


def test_unknown_document_or_label_is_discarded():
    assert verifier.verify_items(REQUEST, [_item(doc="reply-9")])[0] == []
    assert verifier.verify_items(REQUEST, [dict(_item(), label="maybe")])[0] == []


def test_claim_supported_rules():
    assert verifier.claim_supported("5 pages", "5 pages")
    assert not verifier.claim_supported("6 pages", "5 pages")
    assert not verifier.claim_supported("Stripe payments enabled", "a website")
    # different words that share a five-letter prefix no longer support each other
    assert not verifier.claim_supported("construction site", "constraint on the site")
    assert not verifier.claim_supported("integrity audit", "integration audit")
    # inflections of the same word still do
    assert verifier.claim_supported("website designer", "we design websites")
    assert verifier.claim_supported("delivery date", "deliver by that date")
    assert verifier.claim_supported("payment integration", "integrate payments")


# ------------------------------------------------------------------- tension
def test_potential_tension_has_verified_evidence_and_is_not_called_impossible():
    text = "Need a complex e-commerce platform delivered tomorrow."
    r = service.analyze(text)
    t = next(t for t in r["tensions"] if t["id"] == "t-deadline-scope")
    assert t["type"] == "potential_tension"
    assert "not a statement that it is impossible" in t["why"]
    assert [e["quote"] for e in t["evidence"]] == ["tomorrow", "complex"]
    assert all(text[e["start"]:e["end"]] == e["quote"] for e in t["evidence"])


def test_direct_contradiction_is_distinguished():
    t = tension.detect_tensions("One page site. We need 5 pages.", [])
    assert t and t[0]["type"] == "contradiction"


def test_no_tension_without_evidence_and_negation_is_respected():
    assert tension.detect_tensions("A simple website for my bakery.", []) == []
    assert tension.detect_tensions("No login. Also no user accounts.", []) == []


def test_verify_tensions_drops_invented_evidence():
    fake = {"id": "t-x", "type": "potential_tension", "title": "x", "why": "w", "question": "q",
            "evidence": [{"quote": "invented", "start": 0, "end": 8, "doc": "request"}, {"quote": "Budget", "start": 0, "end": 6, "doc": "request"}]}
    assert tension.verify_tensions(REQUEST, [fake]) == []


# ----------------------------------------------------------------- questions
def test_questions_prioritised_deduplicated_and_capped():
    r = service.analyze("Build an advanced e-commerce platform. Make it modern and professional, quickly, ASAP.")
    qs = r["questions"]
    assert len(qs) <= 8
    ranks = [questions.taxonomy.PRIORITY_RANK[q["priority"]] for q in qs]
    assert ranks == sorted(ranks)
    assert qs[0]["priority"] == "critical"
    texts = [q["text"] for q in qs]
    assert len(texts) == len(set(texts))
    design = [q for q in qs if q["category"] == "design_branding"]
    assert len(design) == 1 and len(design[0]["covers"]) >= 2  # modern + professional share one question
    assert len(qs) + len(r["deferred_questions"]) >= len(qs)


def test_questions_empty_when_nothing_unresolved():
    assert questions.build_questions([], [])[0] == []


# ----------------------------------------------------------- brief + export
def test_brief_uses_only_verified_confirmed_and_marks_tbc():
    r = service.analyze(REQUEST)
    sec = {s["key"]: s for s in r["brief"]["sections"]}
    assert [b["text"] for b in sec["deliverables"]["items"]] == ["website"]
    assert sec["budget"]["items"][0]["text"] == "$500"
    assert sec["features"]["items"] == []
    # unverified Confirmed items must never reach the brief
    unverified = _item()
    unverified["verified"] = False
    assert brief.generate_brief([unverified])["sections"][2]["items"] == []


def test_export_preserves_classification_and_tbc():
    r = service.analyze(REQUEST)
    checklist = r["checklist"]
    checklist[0]["done"] = True
    _, md = brief.render_export(r["brief"]["sections"], checklist, r["questions"], {"mode_label": "Rules-only mode", "verified_quotes": "5/5"}, "md")
    assert "# Project Brief" in md and "## 3. Confirmed deliverables" in md
    assert "**\u2714 Client-stated** website" in md and "Source: \u201cwebsite\u201d" in md
    assert "To be confirmed \u2014 no supporting statement found." in md
    assert "\u25d0 Unclear" in md and "\u2716 Missing" in md
    assert "- [x] website" in md and "Verified quotes: 5/5" in md
    fname, txt = brief.render_export(r["brief"]["sections"], checklist, r["questions"], {}, "txt")
    assert fname.endswith(".txt") and "[CLIENT-STATED] website" in txt and "[MISSING]" in txt and "**" not in txt


def test_export_labels_user_added_and_single_section():
    r = service.analyze(REQUEST)
    secs = copy.deepcopy(r["brief"]["sections"])
    next(s for s in secs if s["key"] == "features")["items"].append({"text": "Dark mode", "label": "user", "source": "user"})
    _, md = brief.render_export(brief.sanitize_brief({"sections": secs}), [], [], {}, "md")
    assert "**\u270e User-added** Dark mode" in md and "Added by the user" in md
    name, only = brief.render_export(brief.sanitize_brief({"sections": secs}), [], [], {}, "txt", section="budget")
    assert name == "briefready-budget.txt" and "$500" in only and "Dark mode" not in only


def test_sanitize_brief_rejects_unknown_sections_and_forged_labels():
    clean = brief.sanitize_brief({"sections": [{"key": "evil", "items": []}, {"key": "notes", "items": [{"text": "x" * 5000, "label": "confirmed<script>"}]}]})
    assert [s["key"] for s in clean] == ["notes"]
    assert clean[0]["items"][0]["label"] == "user" and len(clean[0]["items"][0]["text"]) == 600


# ---------------------------------------------------------------- answer-back
def _answer(reply, text=REQUEST):
    r = service.analyze(text)
    return r, answerback.apply_reply({"request": text}, {"items": r["items"], "project_types": r["project_types"]}, "reply-1", reply)


def test_reply_updates_only_explicitly_answered_decisions():
    r, res = _answer("It needs 5 pages. We will pay $600.", REQUEST.replace("Budget $500.", ""))
    cats = {c["category"]: c for c in res["changes"]}
    assert cats["pages_screens"]["new_label"] == "confirmed" and cats["pages_screens"]["new_value"] == "5 pages"
    assert cats["budget"]["previous_label"] == "missing" and cats["budget"]["new_value"] == "$600"
    after = {i["category"]: i["label"] for i in res["analysis"]["items"]}
    assert after["features"] == "missing" and after["responsibilities"] == "missing"  # unanswered stay unresolved
    for c in res["changes"]:
        assert c["reason"] and c["quote"] and c["doc"] == "reply-1"


def test_reply_quote_is_verified_against_reply_and_original_untouched():
    reply = "Please use 5 pages."
    _, res = _answer(reply)
    for it in res["analysis"]["items"]:
        if it.get("doc") == "reply-1":
            assert reply[it["start"]:it["end"]] == it["quote"] and it["verified"] is True
        if it.get("doc") == "request":
            assert REQUEST[it["start"]:it["end"]] == it["quote"]


def test_unrelated_reply_changes_nothing():
    before, res = _answer("Thanks, talk soon! Have a lovely day.")
    assert res["changes"] == []
    assert [i["label"] for i in res["analysis"]["items"]] == [i["label"] for i in before["items"]]


def test_vague_reply_makes_missing_unclear_not_confirmed():
    _, res = _answer("We would like it quickly please.", "I need a logo for my cafe. Budget $50.")
    ch = next(c for c in res["changes"] if c["category"] == "deadline_milestones")
    assert (ch["previous_label"], ch["new_label"]) == ("missing", "unclear")


def test_one_answer_does_not_resolve_unrelated_decisions():
    _, res = _answer("Our budget is $900.", "I need a website for my bakery.")
    assert [c["category"] for c in res["changes"]] == ["budget"]


def test_forged_analysis_items_are_reverified():
    r = service.analyze(REQUEST)
    forged = copy.deepcopy(r["items"])
    forged[0]["quote"], forged[0]["label"] = "forged evidence", "confirmed"
    res = answerback.apply_reply({"request": REQUEST}, {"items": forged, "project_types": r["project_types"]}, "reply-1", "Thanks")
    assert all(i.get("quote") != "forged evidence" for i in res["analysis"]["items"])


def test_resolved_questions_disappear_after_reply():
    r, res = _answer("The budget is $400.", "I need a website for my bakery.")
    assert any(q["category"] == "budget" for q in r["questions"] + r["deferred_questions"])
    assert not any(q["category"] == "budget" for q in res["analysis"]["questions"] + res["analysis"]["deferred_questions"])
