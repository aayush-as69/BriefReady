"""Answer-back loop: turn an explicit client reply into verified updates.

The reply is analysed with the same extraction rules as the original request.
Only reply items that (a) pass quote verification against the *reply* text and
(b) belong to the same taxonomy category as an unresolved item may change that
item. Each reply item resolves at most one unresolved item, unanswered decisions
stay as they were, and every change is returned for the change log.
"""
import datetime

from . import brief as brief_mod
from . import engine, questions as questions_mod, taxonomy, tension, verifier


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _value_text(item):
    if item is None:
        return None
    return item.get("quote") if item["label"] != "missing" else "(not mentioned)"


def apply_reply(docs, analysis, reply_doc_id, reply_text):
    """Apply a client reply to ``analysis`` (a dict with ``items`` and ``project_types``).

    ``docs`` maps document ids to text (must contain ``request`` and earlier replies).
    Returns a result dict with the updated analysis, the changes and brief operations.
    """
    docs = dict(docs)
    docs[reply_doc_id] = reply_text
    items, _ = verifier.verify_items(docs, analysis["items"])  # never trust round-tripped items
    types = list(analysis.get("project_types", []))

    reply_items, _t, _s = engine.extract_items(reply_text, reply_doc_id)
    reply_items, reply_report = verifier.verify_items({reply_doc_id: reply_text}, reply_items)
    answers = [r for r in reply_items if r.get("verified") is True and r["label"] in ("confirmed", "unclear")]

    unresolved = [i for i in items if i["label"] in ("missing", "unclear")]
    unresolved.sort(key=lambda i: (taxonomy.PRIORITY_RANK.get(i.get("priority") or "medium", 2), i["label"] != "missing"))

    used, changes, brief_remove, brief_add = set(), [], [], []
    counters = _counters(items)
    by_id = {i["id"]: i for i in items}

    def log(item, prev, reason):
        changes.append({
            "at": _now(), "item_id": item["id"], "category": item["category"],
            "category_label": taxonomy.label_for(item["category"]),
            "previous_label": prev["label"] if prev else None, "new_label": item["label"],
            "previous_value": _value_text(prev) if prev else None, "new_value": item.get("quote"),
            "quote": item.get("quote"), "start": item.get("start"), "end": item.get("end"), "doc": item.get("doc"),
            "reason": reason,
        })

    # Confirmed answers first so a precise answer wins over a vague one.
    for ans in sorted(answers, key=lambda a: (a["label"] != "confirmed", a["start"])):
        target = next((u for u in unresolved if u["id"] not in used and u["category"] == ans["category"]
                       and not (ans["label"] == "unclear" and u["label"] == "unclear")
                       and not (ans.get("kind") == "exclusion" and u["label"] == "unclear")), None)
        if target is None:
            continue
        used.add(target["id"])
        prev = dict(target)
        new = dict(target)
        new.update({k: ans.get(k) for k in ("quote", "start", "end", "doc", "kind", "value", "text")})
        new.update({"label": ans["label"], "verified": True, "verification": ans["verification"], "source": "answer",
                    "history": (target.get("history") or []) + [{"label": prev["label"], "quote": prev.get("quote")}]})
        if ans["label"] == "unclear":
            for k in ("explanation", "why_it_matters", "question", "priority"):
                new[k] = ans.get(k) or target.get(k)
            reason = "The client replied, but the answer is still vague, so the decision is Unclear rather than Missing."
        else:
            for k in ("explanation", "question"):
                new.pop(k, None)
            reason = ("The client explicitly answered this decision; the quotation was verified against the reply."
                      if prev["label"] == "missing" else
                      "The client replaced a vague statement with an explicit, verified answer.")
        by_id[target["id"]] = new
        log(new, prev, reason)

    # Further explicit answers in a category with an open question become new items.
    answered_cats = {by_id[i]["category"] for i in used}
    for ans in sorted(answers, key=lambda a: a["start"]):
        if ans["label"] != "confirmed" or ans["category"] not in answered_cats:
            continue
        if any(c["quote"] == ans["quote"] and c["doc"] == ans["doc"] for c in changes):
            continue
        counters["c"] += 1
        new = dict(ans)
        new.update({"id": "c%d" % counters["c"], "source": "answer", "category_label": taxonomy.label_for(ans["category"])})
        by_id[new["id"]] = new
        log(new, None, "Additional explicit answer in a category the client was asked about.")

    unmatched = [{"quote": a["quote"], "start": a["start"], "end": a["end"], "category_label": taxonomy.label_for(a["category"]),
                  "label": a["label"]}
                 for a in answers if not any(c["quote"] == a["quote"] and c["doc"] == a["doc"] for c in changes)]

    new_items = [by_id[i["id"]] if i["id"] in by_id else i for i in items] + [v for k, v in by_id.items() if k not in {i["id"] for i in items}]
    engine.decorate(new_items)

    # A reply may reveal the deliverable type, which can make more decisions applicable.
    for it in new_items:
        pt = it.get("project_type")
        if it["label"] == "confirmed" and it["kind"] == "deliverable" and pt and pt not in types:
            types.append(pt)
    present = {i["category"] for i in new_items if i["label"] != "missing"} | {i["category"] for i in new_items if i["label"] == "missing"}
    for d in taxonomy.DECISIONS:
        if d["id"] not in present and taxonomy.applies(d, types):
            m = engine.make_missing(d, types)
            counters["m"] += 1
            m["id"] = "m%d" % counters["m"]
            m["category_label"] = d["label"]
            new_items.append(m)

    # Keep still-missing items only if they remain applicable and unresolved.
    resolved_cats = {i["category"] for i in new_items if i["label"] in ("confirmed", "unclear")}
    new_items = [i for i in new_items if not (i["label"] == "missing" and i["category"] in resolved_cats)]

    for ch in changes:
        it = next(i for i in new_items if i["id"] == ch["item_id"])
        brief_remove.append(it["id"])
        if it["label"] != "missing":
            brief_add.append({"section": brief_mod.section_for(it), "item": brief_mod.brief_item(it)})

    new_items, report = verifier.verify_items(docs, new_items)
    tensions = tension.verify_tensions(docs, tension.detect_tensions(docs, new_items))
    qs, deferred = questions_mod.build_questions(new_items, tensions)
    return {
        "analysis": {**analysis, "items": new_items, "project_types": types, "tensions": tensions,
                     "questions": qs, "deferred_questions": deferred, "verification": report},
        "changes": changes, "unmatched": unmatched, "doc_id": reply_doc_id,
        "brief_ops": {"remove_item_ids": brief_remove, "add": brief_add},
        "unresolved_remaining": sum(1 for i in new_items if i["label"] in ("missing", "unclear")),
        "reply_verification": reply_report,
    }


def _counters(items):
    counters = {"c": 0, "u": 0, "m": 0}
    for it in items:
        try:
            counters[it["id"][0]] = max(counters.get(it["id"][0], 0), int(it["id"][1:]))
        except (ValueError, KeyError, IndexError):
            pass
    return counters
