"""Regression tests for robust answer-back: negatives, corrections, retractions."""
from briefready import answerback, service


def _apply(request, reply):
    r = service.analyze(request)
    res = answerback.apply_reply(
        {"request": request},
        {"items": r["items"], "project_types": r["project_types"]},
        "reply-1", reply,
    )
    return r, res


def _items(res, category):
    return [i for i in res["analysis"]["items"] if i["category"] == category]


def _change(res, category):
    matches = [c for c in res["changes"] if c["category"] == category]
    assert len(matches) == 1, "expected exactly one %s change, got %r" % (category, matches)
    return matches[0]


# ------------------------------------------------------------- negative answers
def test_negative_answer_resolves_missing_budget():
    _, res = _apply("I need a website for my bakery.", "There is no budget limit.")
    ch = _change(res, "budget")
    assert (ch["previous_label"], ch["new_label"]) == ("missing", "confirmed")
    assert ch["new_value"] == "no budget limit"
    assert "negative answer" in ch["reason"]
    budget = _items(res, "budget")[0]
    assert budget["label"] == "confirmed" and budget["kind"] == "negative"
    assert budget["doc"] == "reply-1" and budget["verified"] is True


def test_negative_answer_about_brand_guidelines_is_not_positive_branding():
    _, res = _apply("I need a logo for my cafe. Budget $50.", "No, we don't have brand guidelines.")
    ch = _change(res, "design_branding")
    assert (ch["previous_label"], ch["new_label"]) == ("missing", "confirmed")
    assert ch["new_value"] == "we don't have brand guidelines"
    design = _items(res, "design_branding")
    assert len(design) == 1 and design[0]["kind"] == "negative"
    assert not [i for i in design if i["kind"] == "design"]


def test_negative_feature_answer_resolves_open_features():
    _, res = _apply("I need a website for my bakery. Budget $50.", "No, we don't need a contact form.")
    ch = _change(res, "features")
    assert (ch["previous_label"], ch["new_label"]) == ("missing", "confirmed")
    assert "contact form" in ch["new_value"].lower()
    features = _items(res, "features")
    assert any(i["kind"] in ("negative", "exclusion") and "contact form" in i["quote"].lower() for i in features)
    assert not any(i["kind"] == "feature" for i in features)


def test_negative_answer_does_not_overwrite_confirmed_without_correction_cue():
    _, res = _apply("I need a logo. Budget $500.", "There is no budget limit.")
    assert res["changes"] == []
    assert _items(res, "budget")[0]["label"] == "confirmed"
    assert _items(res, "budget")[0]["quote"] == "$500"
    assert any("no budget limit" == u["quote"] for u in res["unmatched"])


# ---------------------------------------------------------------- corrections
def test_correction_replaces_confirmed_deadline_and_drops_old_value():
    _, res = _apply("I need a website for my bakery. Deadline is May 10.",
                    "Actually, the deadline is May 20, not May 10.")
    ch = _change(res, "deadline_milestones")
    assert (ch["previous_label"], ch["new_label"]) == ("confirmed", "confirmed")
    assert ch["previous_value"] == "May 10" and ch["new_value"] == "May 20"
    assert "corrected" in ch["reason"]
    deadline = _items(res, "deadline_milestones")
    assert len(deadline) == 1 and deadline[0]["quote"] == "May 20"
    assert deadline[0]["history"][-1]["quote"] == "May 10"
    assert res["analysis"]["verification"]["ok"] is True


def test_correction_replaces_confirmed_budget_without_stale_claim_check():
    _, res = _apply("I need a logo. Budget $500.", "Actually, the budget is $900, not $500.")
    ch = _change(res, "budget")
    assert ch["previous_value"] == "$500" and ch["new_value"] == "$900"
    budget = _items(res, "budget")[0]
    assert budget["label"] == "confirmed" and budget["quote"] == "$900" and budget["verified"] is True
    assert budget["history"][-1]["quote"] == "$500"
    assert res["analysis"]["verification"]["ok"] is True


def test_correction_reads_from_to_as_replacement_not_addition():
    _, res = _apply("I need a website for my bakery. Deadline is May 10.",
                    "Actually, move the deadline from May 10 to May 20.")
    ch = _change(res, "deadline_milestones")
    assert (ch["previous_value"], ch["new_value"]) == ("May 10", "May 20")
    deadline = _items(res, "deadline_milestones")
    assert len(deadline) == 1 and deadline[0]["quote"] == "May 20"
    assert any(u["quote"] == "from May 10" for u in res["unmatched"])


def test_correction_needs_an_explicit_cue():
    _, res = _apply("I need a logo. Budget $500.", "The budget is $900.")
    assert res["changes"] == []
    assert _items(res, "budget")[0]["quote"] == "$500"
    assert any(u["quote"] == "$900" for u in res["unmatched"])


def test_correction_targets_the_matching_known_feature():
    _, res = _apply("I need a website with a contact form and payments.", "Actually, no payments.")
    ch = _change(res, "features")
    assert ch["previous_value"] == "payments" and ch["new_value"] == "no payments"
    quotes = {i["quote"] for i in _items(res, "features")}
    assert "contact form" in quotes and "no payments" in quotes


# ---------------------------------------------------------------- retractions
def test_retraction_reopens_decision_and_removes_brief_entry():
    _, res = _apply("I need a website. Budget $500. Deadline is May 10.",
                    "Ignore the deadline I mentioned.")
    ch = _change(res, "deadline_milestones")
    # The change is recorded as a retraction (not silently as "missing"), and the decision reopens.
    assert (ch["previous_label"], ch["new_label"]) == ("confirmed", "retracted")
    assert ch["previous_quote"] == "May 10" and ch["previous_doc"] == "request"
    assert ch["quote"] == "Ignore the deadline I mentioned" and ch["doc"] == "reply-1"
    deadline = _items(res, "deadline_milestones")[0]
    assert deadline["label"] == "missing" and deadline["quote"] is None
    assert deadline["id"] in res["brief_ops"]["remove_item_ids"]
    assert not [op for op in res["brief_ops"]["add"] if op["item"]["item_id"] == deadline["id"]]
    assert any(q["category"] == "deadline_milestones" for q in
               res["analysis"]["questions"] + res["analysis"]["deferred_questions"])
    assert _items(res, "budget")[0]["label"] == "confirmed"


def test_retraction_can_name_the_value_to_withdraw():
    _, res = _apply("I need a website. Budget $500.", "Scratch the $500 budget.")
    ch = _change(res, "budget")
    assert (ch["previous_label"], ch["new_label"]) == ("confirmed", "retracted")
    assert _items(res, "budget")[0]["label"] == "missing"
    assert _items(res, "budget")[0]["id"] in res["brief_ops"]["remove_item_ids"]


def test_dont_forget_is_not_a_retraction():
    _, res = _apply("I need a website. Deadline is May 10.", "Don't forget the deadline.")
    assert res["changes"] == []
    assert _items(res, "deadline_milestones")[0]["quote"] == "May 10"
    assert res["analysis"]["verification"]["ok"] is True


# ------------------------------------------------------------------- integrity
def test_answer_signals_are_quoted_exactly_from_the_reply():
    replies = [
        "There is no budget limit.",
        "Actually, the deadline is May 20, not May 10.",
        "Ignore the deadline I mentioned.",
    ]
    requests = [
        "I need a website for my bakery.",
        "I need a website for my bakery. Deadline is May 10.",
        "I need a website. Budget $500. Deadline is May 10.",
    ]
    for request, reply in zip(requests, replies):
        _, res = _apply(request, reply)
        for item in res["analysis"]["items"]:
            if item.get("doc") == "reply-1" and item.get("quote"):
                assert reply[item["start"]:item["end"]] == item["quote"]
                assert item["verified"] is True or item["label"] == "missing"


# ------------------------------------------------- spec examples (Feature 2 audit)
STORE = ("Hi, we need a web application for our store with user registration, social login, a payment gateway "
         "and a mobile application. Our budget is ₹30,000. The deadline is 10 January. "
         "It should integrate with our existing inventory system.")


def _ids(res):
    return {i["id"]: i for i in res["analysis"]["items"]}


def _unchanged_except(before, res, allowed_ids):
    """Every original Confirmed item not in ``allowed_ids`` is still there with the same quote."""
    after = _ids(res)
    for it in before["items"]:
        if it["label"] == "confirmed" and it["id"] not in allowed_ids:
            assert after.get(it["id"], {}).get("quote") == it["quote"], it


import pytest  # noqa: E402


@pytest.mark.parametrize("reply, category, quote", [
    ("No budget limit.", "budget", "No budget limit"),
    ("There is no deadline.", "deadline_milestones", "no deadline"),
    ("We do not need user registration.", "features", "do not need user registration"),
    ("No external integration is required.", "integrations", "No external integration is required"),
    ("There is no existing system.", "technical_requirements", "no existing system"),
])
def test_explicit_negative_answers_are_recorded_as_negatives(reply, category, quote):
    _, res = _apply("I need a website for my bakery.", reply)
    ch = _change(res, category)
    assert (ch["previous_label"], ch["new_label"]) == ("missing", "confirmed")
    assert ch["new_value"] == quote and ch["doc"] == "reply-1"
    item = _items(res, category)
    assert len(item) == 1 and item[0]["kind"] in ("negative", "exclusion"), item
    # a negative answer is never turned into a positive requirement
    assert not any(i["kind"] in ("feature", "budget", "date", "timeline", "technology") for i in item)
    assert res["analysis"]["verification"]["ok"] is True


@pytest.mark.parametrize("reply, category, kept", [
    ("No budget limit.", "budget", "₹30,000"),
    ("There is no deadline.", "deadline_milestones", "10 January"),
    ("Our budget is ₹40,000.", "budget", "₹30,000"),
])
def test_conflicting_answer_without_correction_cue_is_flagged_not_applied(reply, category, kept):
    before, res = _apply(STORE, reply)
    assert res["changes"] == []
    assert [i["quote"] for i in _items(res, category)] == [kept]
    flagged = [u for u in res["unmatched"] if u.get("review")]
    assert len(flagged) == 1 and "contradicts" in flagged[0]["reason"] and kept in flagged[0]["reason"]
    _unchanged_except(before, res, set())


def test_negative_with_correction_cue_corrects_and_keeps_both_sources():
    before, res = _apply(STORE, "Actually, there is no budget limit.")
    ch = _change(res, "budget")
    assert (ch["previous_value"], ch["new_value"]) == ("₹30,000", "no budget limit")
    budget = _items(res, "budget")[0]
    assert budget["status"] == "corrected" and budget["doc"] == "reply-1" and budget["kind"] == "negative"
    old = budget["history"][-1]
    assert old["event"] == "corrected" and old["doc"] == "request" and STORE[old["start"]:old["end"]] == "₹30,000"


def test_correction_of_budget_preserves_original_and_new_evidence_separately():
    reply = "Actually, the budget is ₹50,000, not ₹30,000."
    before, res = _apply(STORE, reply)
    ch = _change(res, "budget")
    assert (ch["previous_value"], ch["new_value"]) == ("₹30,000", "₹50,000")
    assert ch["previous_doc"] == "request" and STORE[ch["previous_start"]:ch["previous_end"]] == "₹30,000"
    assert ch["doc"] == "reply-1" and reply[ch["start"]:ch["end"]] == "₹50,000"
    _unchanged_except(before, res, {ch["item_id"]})


def test_correction_of_deadline_with_earlier_was_incorrect():
    before, res = _apply(STORE, "The earlier deadline was incorrect. The correct date is 15 January.")
    ch = _change(res, "deadline_milestones")
    assert (ch["previous_value"], ch["new_value"]) == ("10 January", "15 January")
    _unchanged_except(before, res, {ch["item_id"]})


def test_change_of_mind_adding_requirement_does_not_touch_unrelated_items():
    before, res = _apply(STORE, "We changed our mind. The application should support mobile devices too.")
    assert all(c["previous_label"] != "confirmed" for c in res["changes"])  # nothing confirmed was rewritten
    _unchanged_except(before, res, set())


@pytest.mark.parametrize("reply, withdrawn, kept", [
    ("Ignore the previous payment gateway requirement.", "payment", ["registration", "social login"]),
    ("We no longer need the mobile application.", "mobile application", ["web application"]),
    ("Please remove the earlier request for social login.", "social login", ["registration", "payment"]),
    ("We don't need the social login any more.", "social login", ["registration", "payment"]),
    ("We do not need user registration.", "registration", ["social login", "payment"]),
])
def test_retraction_withdraws_one_item_and_keeps_its_evidence(reply, withdrawn, kept):
    before, res = _apply(STORE, reply)
    assert len(res["changes"]) == 1
    ch = res["changes"][0]
    assert (ch["previous_label"], ch["new_label"], ch["previous_value"]) == ("confirmed", "retracted", withdrawn)
    assert ch["doc"] == "reply-1" and reply[ch["start"]:ch["end"]] == ch["quote"]
    quotes = {i.get("quote") for i in res["analysis"]["items"]}
    assert withdrawn not in quotes and all(k in quotes for k in kept)
    rec = [r for r in res["analysis"]["retracted"] if r["id"] == ch["item_id"]]
    assert len(rec) == 1
    orig, sig = rec[0]["original"], rec[0]["retraction"]
    assert orig["doc"] == "request" and STORE[orig["start"]:orig["end"]] == withdrawn
    assert sig["doc"] == "reply-1" and reply[sig["start"]:sig["end"]] == sig["quote"]
    assert ch["item_id"] in res["brief_ops"]["remove_item_ids"]
    assert not any(op["item"]["item_id"] == ch["item_id"] for op in res["brief_ops"]["add"])
    _unchanged_except(before, res, {ch["item_id"]})


def test_retracting_one_feature_does_not_reopen_the_whole_decision():
    _, res = _apply(STORE, "Ignore the previous payment gateway requirement.")
    assert not [i for i in _items(res, "features") if i["label"] == "missing"]


@pytest.mark.parametrize("reply", [
    "Yes that's fine.", "Sounds good, go ahead with all of it.", "Change it.", "OK.", "Not sure yet.",
])
def test_vague_replies_change_nothing(reply):
    before, res = _apply(STORE, reply)
    assert res["changes"] == []
    _unchanged_except(before, res, set())


def test_retraction_that_names_nothing_is_flagged_for_review():
    before, res = _apply(STORE, "Ignore the previous requirement.")
    assert res["changes"] == []
    assert any(u.get("review") and u["category_label"] == "Retraction" for u in res["unmatched"])
    _unchanged_except(before, res, set())


def test_one_reply_mixing_answer_correction_and_retraction_resolves_each_once():
    reply = ("Actually, the budget is ₹50,000, not ₹30,000. "
             "Ignore the previous payment gateway requirement. There is no existing system.")
    _, res = _apply(STORE, reply)
    kinds = sorted((c["category"], c["new_label"]) for c in res["changes"])
    assert ("budget", "confirmed") in kinds and ("features", "retracted") in kinds
    assert len({c["item_id"] for c in res["changes"]}) == len(res["changes"])
    for c in res["changes"]:
        assert reply[c["start"]:c["end"]] == c["quote"]


def _apply_again(request, first, second):
    r = service.analyze(request)
    one = answerback.apply_reply({"request": request}, {"items": r["items"], "project_types": r["project_types"]},
                                 "reply-1", first)
    a = one["analysis"]
    two = answerback.apply_reply({"request": request, "reply-1": first},
                                 {"items": a["items"], "project_types": a["project_types"], "retracted": a["retracted"]},
                                 "reply-2", second)
    return one, two


def test_retraction_records_and_correction_history_survive_later_replies():
    one, two = _apply_again(STORE, "Ignore the previous payment gateway requirement.",
                            "Actually, the budget is ₹50,000, not ₹30,000.")
    assert [r["original"]["quote"] for r in two["analysis"]["retracted"]] == ["payment"]
    budget = _items(two, "budget")[0]
    assert budget["history"][-1]["quote"] == "₹30,000" and budget["history"][-1]["verified"] is True


def test_forged_retraction_records_and_history_are_not_trusted():
    r = service.analyze(STORE)
    items = [dict(i) for i in r["items"]]
    budget = next(i for i in items if i["category"] == "budget")
    budget["history"] = [{"label": "confirmed", "quote": "₹9,99,999", "start": 0, "end": 9, "doc": "request"}]
    forged = [{"id": "c99", "category": "features", "original": {"quote": "blockchain", "start": 0, "end": 10, "doc": "request"},
               "retraction": {"quote": "drop it", "start": 0, "end": 7, "doc": "request"}}]
    res = answerback.apply_reply({"request": STORE}, {"items": items, "project_types": r["project_types"], "retracted": forged},
                                 "reply-1", "OK.")
    assert res["analysis"]["retracted"] == []
    hist = _items(res, "budget")[0]["history"]
    assert hist and hist[0]["verified"] is False
    assert _items(res, "budget")[0]["quote"] == "₹30,000"


def test_new_items_never_reuse_a_retracted_id():
    request = "I need a website with a contact form and payments."
    r = service.analyze(request)
    first = "Ignore the previous payments requirement."
    one = answerback.apply_reply({"request": request}, {"items": r["items"], "project_types": r["project_types"]},
                                 "reply-1", first)
    gone = one["analysis"]["retracted"][0]["id"]
    a = one["analysis"]
    two = answerback.apply_reply({"request": request, "reply-1": first},
                                 {"items": a["items"], "project_types": a["project_types"], "retracted": a["retracted"]},
                                 "reply-2", "It should have 5 pages: Home, About, Menu and Contact pages.")
    assert any(c["item_id"].startswith("c") and c["previous_label"] is None for c in two["changes"]), two["changes"]
    assert gone not in {i["id"] for i in two["analysis"]["items"]}


def test_api_round_trip_keeps_retractions_and_correction_status():
    import app as flask_app

    c = flask_app.app.test_client()
    h = {"Content-Type": "application/json", "X-BriefReady": "1"}
    a = c.post("/api/analyze", json={"text": STORE}, headers=h).get_json()
    first = "Ignore the previous payment gateway requirement. Actually, the budget is ₹50,000, not ₹30,000."
    one = c.post("/api/answer", headers=h, json={
        "documents": {"request": STORE}, "doc_id": "reply-1", "reply": first,
        "analysis": {"items": a["items"], "project_types": a["project_types"]}}).get_json()
    an = one["analysis"]
    items = an["items"] + []
    # junk in round-tripped history must be dropped or neutralised, never trusted
    for it in items:
        if it["category"] == "budget":
            it["history"] = it["history"] + ["junk", {"quote": 5, "start": "x", "doc": "../etc"}]
    two = c.post("/api/answer", headers=h, json={
        "documents": {"request": STORE, "reply-1": first}, "doc_id": "reply-2", "reply": "OK.",
        "analysis": {"items": items, "project_types": an["project_types"], "retracted": an["retracted"]}})
    assert two.status_code == 200
    res = two.get_json()
    assert [r["original"]["quote"] for r in res["analysis"]["retracted"]] == ["payment"]
    budget = _items(res, "budget")[0]
    assert budget["status"] == "corrected" and budget["quote"] == "₹50,000"
    assert budget["history"][0]["quote"] == "₹30,000" and budget["history"][0]["verified"] is True
    assert all(h_["verified"] is False for h_ in budget["history"][1:])
    bad = c.post("/api/answer", headers=h, json={
        "documents": {"request": STORE}, "doc_id": "reply-1", "reply": "OK.",
        "analysis": {"items": a["items"], "project_types": a["project_types"], "retracted": "nope"}})
    assert bad.status_code == 400
