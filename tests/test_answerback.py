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
    assert (ch["previous_label"], ch["new_label"]) == ("confirmed", "missing")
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
    assert (ch["previous_label"], ch["new_label"]) == ("confirmed", "missing")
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
