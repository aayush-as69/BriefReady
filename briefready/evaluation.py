"""Check BriefReady against the synthetic evaluation corpora (tests/golden_corpus.json, tests/eval_corpus.json).

Used by ``tests/test_eval_corpus.py`` and ``scripts/evaluate.py``. Every check is a plain
expectation a careful reviewer would write down; nothing here tunes the engine.
"""
import re

from . import answerback, service, verifier

_CONTACT = re.compile(r"@|(?:\d[\s-]?){7,}")


def check_kind(check):
    """The report bucket a check name belongs to."""
    for prefix, label in (("finds confirmed", "Finds stated facts"), ("flags unclear", "Flags vague or ambiguous wording"),
                          ("never confirms", "Never confirms what it should not"), ("does not flag", "No false alarms"),
                          ("reads ", "Right category"), ("reports missing", "Reports missing decisions"),
                          ("not missing", "Does not call stated decisions missing"), ("tension", "Finds tensions"),
                          ("contradiction", "Finds contradictions"), ("budget read", "Reads budget type")):
        if check.startswith(prefix) and not check.startswith("every "):
            return label
    return "Integrity invariants (exact quotes, verification)"



def _found(expected, quotes):
    return [e for e in expected if any(e.lower() in q.lower() for q in quotes)]


def check_request(case, analyze=None):
    """Return ``[(check_name, passed, detail)]`` for one request case.

    ``analyze`` replaces ``service.analyze`` (used to evaluate live-model extraction).
    """
    text, exp = case["text"], case["expect"]
    r = (analyze or service.analyze)(text)
    items = r["items"]
    conf = [i["quote"] for i in items if i["label"] == "confirmed"]
    uncl = [i["quote"] for i in items if i["label"] == "unclear"]
    missing = {i["category"] for i in items if i["label"] == "missing"}
    out = []

    def add(name, ok, detail=""):
        out.append((name, bool(ok), detail))

    for e in exp.get("confirmed", []):
        add("finds confirmed: %s" % e, _found([e], conf), "confirmed quotes: %s" % conf)
    for e in exp.get("unclear", []):
        add("flags unclear: %s" % e, _found([e], uncl), "unclear quotes: %s" % uncl)
    for e in exp.get("not_confirmed", []):
        add("never confirms: %s" % e, not any(e.lower() == q.lower() or e.lower() in q.lower() for q in conf), "confirmed quotes: %s" % conf)
    for quote, cat in exp.get("confirmed_as", {}).items():
        add("reads %s as %s" % (quote, cat), any(i["label"] == "confirmed" and i["category"] == cat and quote.lower() in i["quote"].lower() for i in items),
            "confirmed: %s" % [(i["category"], i["quote"]) for i in items if i["label"] == "confirmed"])
    for e in exp.get("not_unclear", []):
        add("does not flag: %s" % e, not _found([e], uncl), "unclear quotes: %s" % uncl)
    for cat in exp.get("missing", []):
        add("reports missing: %s" % cat, cat in missing, "missing: %s" % sorted(missing))
    for cat in exp.get("not_missing", []) + exp.get("not_applicable", []):
        add("not missing: %s" % cat, cat not in missing, "missing: %s" % sorted(missing))
    tids = {t["id"]: t for t in r["tensions"]}
    for tid in exp.get("tensions", []):
        add("tension: %s" % tid, tid in tids, "tensions: %s" % sorted(tids))
    for tid in exp.get("contradictions", []):
        add("contradiction: %s" % tid, tid in tids and tids[tid]["type"] == "contradiction", "tensions: %s" % sorted(tids))
    if exp.get("no_confirmed_deliverable"):
        add("no invented deliverable", not [i for i in items if i["label"] == "confirmed" and i["category"] == "deliverables"])
    if exp.get("no_pii_in_quotes"):
        add("no contact details in quotes", not any(_CONTACT.search(q) for q in conf + uncl), "quotes: %s" % (conf + uncl))
    if exp.get("budget_type"):
        types = [(i.get("value") or {}).get("budget_type") for i in items if i["category"] == "budget" and i["label"] == "confirmed"]
        add("budget read as: %s" % exp["budget_type"], exp["budget_type"] in types, "budget types: %s" % types)
    # invariants that hold for every request
    ok_quotes = all(text[i["start"]:i["end"]] == i["quote"] for i in items if i["label"] != "missing")
    add("every quote is exact", ok_quotes)
    add("every confirmed item is verified", all(i["verified"] is True for i in items if i["label"] == "confirmed"))
    add("re-verification finds nothing to fix", verifier.verify_items(text, items)[1]["ok"])
    add("every tension quote is exact", all(text[e["start"]:e["end"]] == e["quote"] for t in r["tensions"] for e in t["evidence"]))
    return out


def check_reply(case):
    r = service.analyze(case["request"])
    res = answerback.apply_reply({"request": case["request"]}, {"items": r["items"], "project_types": r["project_types"]},
                                 "reply-1", case["reply"])
    exp, out = case["expect"], []
    changes = res["changes"]
    by_cat = {}
    for c in changes:
        by_cat.setdefault(c["category"], []).append(c)
    for cat, label in exp.get("changed", {}).items():
        out.append(("%s becomes %s" % (cat, label), any(c["new_label"] == label for c in by_cat.get(cat, [])), "changes: %s" % [(c["category"], c["new_label"]) for c in changes]))
    for q in exp.get("corrected", []):
        items = res["analysis"]["items"]
        out.append(("corrected to: %s" % q, any(i.get("status") == "corrected" and q in i["quote"] for i in items), ""))
    for q in exp.get("retracted", []):
        rec = res["analysis"].get("retracted") or []
        quotes = [(x.get("original") or {}).get("quote") or "" for x in rec]
        out.append(("retracts: %s" % q, any(q.lower() in x.lower() for x in quotes), "retracted: %s" % quotes))
    for cat in exp.get("unchanged", []):
        out.append(("%s unchanged" % cat, cat not in by_cat, "changes: %s" % sorted(by_cat)))
    for cat in exp.get("not_confirmed", []):
        out.append(("%s not confirmed from an ambiguous reply" % cat, not any(c["new_label"] == "confirmed" for c in by_cat.get(cat, [])), ""))
    docs = {"request": case["request"], "reply-1": case["reply"]}
    out.append(("every reply quote is exact", all(docs[i["doc"]][i["start"]:i["end"]] == i["quote"]
                                                   for i in res["analysis"]["items"] if i["label"] != "missing" and i.get("doc") in docs), ""))
    return out
