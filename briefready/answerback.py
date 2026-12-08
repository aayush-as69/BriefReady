"""Answer-back loop: turn an explicit client reply into verified updates.

The reply is analysed with the same extraction rules as the original request.
Only reply items that (a) pass quote verification against the *reply* text and
(b) belong to the same taxonomy category as an unresolved item may change that
item. Each reply item resolves at most one unresolved item, unanswered decisions
stay as they were, and every change is returned for the change log.
"""
import datetime
import re

from . import brief as brief_mod
from . import engine, extract as extract_mod, interpret, questions as questions_mod, taxonomy, tension, verifier
from .preprocess import sentence_at, split_sentences

_WORD = re.compile(r"[a-z0-9][a-z0-9'.-]*", re.I)
_STOP = {"the", "and", "for", "with", "that", "this", "from", "your", "our", "you", "can", "any", "all",
         "not", "but", "was", "were", "are", "has", "have", "had", "will", "would", "should", "about",
         "mentioned", "said", "previous", "earlier", "last", "one", "its", "into", "over"}

_CATEGORY_HINTS = [
    ("budget", re.compile(r"\b(?:budget|price|cost|fee|rate|money|amount|spend)\b", re.I)),
    ("deadline_milestones", re.compile(r"\b(?:deadline|due\s+date|timeline|delivery|launch|schedule|date)\b", re.I)),
    ("pages_screens", re.compile(r"\b(?:pages?|screens?)\b", re.I)),
    ("features", re.compile(r"\b(?:features?|functionality|login|payments?|search|contact\s+form|booking|cart|faq|chat)\b", re.I)),
    ("design_branding", re.compile(r"\b(?:design|logo|branding|brand|colou?rs?|fonts?|style)\b", re.I)),
    ("content_ownership", re.compile(r"\b(?:content|copy|images?|photos?|assets?|footage)\b", re.I)),
    ("technical_requirements", re.compile(r"\b(?:technical|technology|stack|responsive|browsers?)\b", re.I)),
    ("platform_deployment", re.compile(r"\b(?:hosting|host|domain|deploy|platform|app\s+store)\b", re.I)),
    ("integrations", re.compile(r"\b(?:integrations?|stripe|paypal|analytics|mailchimp|third[- ]party)\b", re.I)),
    ("responsibilities", re.compile(r"\b(?:responsibilit(?:y|ies)|who\s+(?:will|provides?|handles?)|approv\w*)\b", re.I)),
    ("dependencies", re.compile(r"\b(?:dependenc(?:y|ies)|approvals?|waiting)\b", re.I)),
    ("acceptance_criteria", re.compile(r"\b(?:acceptance|revisions?|criteria)\b", re.I)),
    ("definition_of_done", re.compile(r"\b(?:handover|source\s+files?|documentation|training)\b", re.I)),
]


def _tokens(text):
    return {w.lower() for w in _WORD.findall(text or "") if len(w) >= 3 and w.lower() not in _STOP}


def _norm(text):
    return re.sub(r"[^a-z0-9 ]", "", (text or "").lower())


def _hint_categories(text):
    found = []
    for cat, rx in _CATEGORY_HINTS:
        m = rx.search(text or "")
        if m:
            found.append((m.start(), cat))
    found.sort()
    return [c for _, c in found]


def _match_retraction_target(signal, items):
    """Pick the earlier statement a retraction refers to, or ``None`` if unclear."""
    target = signal.get("target") or signal.get("quote") or ""
    candidates = [i for i in items if i["label"] in ("confirmed", "unclear")]
    if not candidates:
        return None
    target_norm = _norm(target)
    value_matches = [i for i in candidates if i.get("quote") and _norm(i["quote"]) and _norm(i["quote"]) in target_norm]
    if value_matches:
        value_matches.sort(key=lambda i: len(i["quote"]), reverse=True)
        if len(value_matches) == 1 or _norm(value_matches[0]["quote"]) != _norm(value_matches[1]["quote"]):
            return value_matches[0]
    hints = _hint_categories(target)
    if hints:
        hinted = [i for i in candidates if i["category"] in hints]
        if len(hinted) == 1:
            return hinted[0]
        if hinted:
            candidates = hinted
        else:
            return None
    wanted = _tokens(target)
    scored = [(len(wanted & _tokens(i.get("quote"))), i) for i in candidates]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return candidates[0] if len(candidates) == 1 else None


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _evidence(item):
    """The source evidence of ``item`` as a separate record (quote plus exact location)."""
    return {"label": item.get("label"), "kind": item.get("kind"), "quote": item.get("quote"),
            "start": item.get("start"), "end": item.get("end"), "doc": item.get("doc")}


def _quote_holds(docs, ev):
    """Is ``ev`` an exact quotation of its document? History is round-tripped through the browser."""
    text = docs.get(ev.get("doc") or "")
    start, end, quote = ev.get("start"), ev.get("end"), ev.get("quote")
    return (isinstance(text, str) and isinstance(quote, str) and isinstance(start, int) and isinstance(end, int)
            and not isinstance(start, bool) and not isinstance(end, bool) and 0 <= start < end <= len(text)
            and text[start:end] == quote)


def _check_history(docs, items):
    """Mark each history entry as verified or not; history never feeds back into Confirmed."""
    for it in items:
        hist = []
        for ev in it.get("history") or []:
            if not isinstance(ev, dict):
                continue
            ev = dict(ev)
            ev["verified"] = bool(ev.get("quote")) and _quote_holds(docs, ev)
            hist.append(ev)
        if hist or "history" in it:
            it["history"] = hist


def _check_retracted(docs, records):
    """Keep only retraction records whose original and retraction quotes are both exact."""
    out = []
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        orig, sig = rec.get("original"), rec.get("retraction")
        if isinstance(orig, dict) and isinstance(sig, dict) and _quote_holds(docs, orig) and _quote_holds(docs, sig):
            out.append(rec)
    return out


# Categories that normally hold a single value: a second, different value is a conflict.
_SINGLE_VALUE_KINDS = {"budget": {"budget"}, "deadline_milestones": {"date", "timeline", "deadline"}}
_NEGATIVE_KINDS = ("negative", "exclusion")


def _conflicting_item(ans, items):
    """The confirmed earlier statement that ``ans`` contradicts, if any (no correction cue given)."""
    same = [i for i in items if i["category"] == ans["category"] and i["label"] == "confirmed"
            and i.get("quote") and not (i.get("doc") == ans.get("doc") and i.get("start") == ans.get("start"))]
    if not same:
        return None
    if ans.get("kind") in _NEGATIVE_KINDS:
        positive = [i for i in same if i.get("kind") not in _NEGATIVE_KINDS]
        if ans["category"] in ("features", "integrations", "deliverables"):
            # "no payments" only contradicts a statement about payments.
            wanted = _tokens(ans.get("quote"))
            positive = [i for i in positive if wanted & _tokens(i.get("quote"))]
        return positive[0] if positive else None
    kinds = _SINGLE_VALUE_KINDS.get(ans["category"])
    if kinds and ans.get("kind") in kinds:
        clash = [i for i in same if i.get("kind") in kinds and _norm(i.get("quote")) != _norm(ans.get("quote"))]
        return clash[0] if clash else None
    return None


def _named_exclusion_target(ans, items):
    """For "we do not need user registration": the one confirmed item the exclusion names."""
    if ans.get("kind") not in _NEGATIVE_KINDS:
        return None
    said = _norm(ans.get("quote"))
    named = [i for i in items if i["label"] in ("confirmed", "unclear") and i.get("kind") not in _NEGATIVE_KINDS
             and i["category"] in ("features", "integrations", "deliverables", ans["category"])
             and i.get("quote") and len(_norm(i["quote"])) >= 3 and re.search(r"\b%s\b" % re.escape(_norm(i["quote"])), said)]
    if not named:
        return None
    named.sort(key=lambda i: len(i["quote"]), reverse=True)
    longest = _norm(named[0]["quote"])
    # One target only: the longest named item, and every other match is part of it ("social login" vs "login").
    others = [_norm(n["quote"]) for n in named[1:]]
    if all(o in longest and o != longest for o in others):
        return named[0]
    return None


def _value_text(item):
    if item is None:
        return None
    return item.get("quote") if item["label"] != "missing" else "(not mentioned)"


def apply_reply(docs, analysis, reply_doc_id, reply_text):
    """Apply a client reply to ``analysis`` (a dict with ``items`` and ``project_types``).

    ``docs`` maps document ids to text (must contain ``request`` and earlier replies).
    Returns a result dict with the updated analysis, the changes and brief operations.

    Besides ordinary answers, a reply may contain explicit negative answers
    ("no budget limit"), corrections ("actually, the deadline is May 20") and
    retractions ("ignore the deadline I mentioned"). Each one must pass quote
    verification against the reply before it can change anything.
    """
    docs = dict(docs)
    docs[reply_doc_id] = reply_text
    items, _ = verifier.verify_items(docs, analysis["items"])  # never trust round-tripped items
    _check_history(docs, items)
    retracted = _check_retracted(docs, analysis.get("retracted"))
    types = list(analysis.get("project_types", []))

    ref = interpret.parse_reference_date(analysis.get("reference_date"))
    reply_items, _t, _s = engine.extract_items(reply_text, reply_doc_id, ref)
    signals, signal_report = verifier.verify_items(
        {reply_doc_id: reply_text}, engine.extract_reply_signals(reply_text, reply_doc_id))
    retractions = [r for r in signals if r.get("verified") is True and r["kind"] == "retraction"]
    retract_spans = [(r["start"], r["end"]) for r in retractions]
    reply_items = [i for i in reply_items if not any(s <= i["start"] < e for s, e in retract_spans)]
    reply_items, reply_report = verifier.verify_items({reply_doc_id: reply_text}, reply_items)
    answers = [r for r in reply_items if r.get("verified") is True and r["label"] in ("confirmed", "unclear")]

    correction_spans = extract_mod.find_correction_cues(reply_text)
    sentences = split_sentences(reply_text)

    def is_correction(answer):
        sent = sentence_at(sentences, answer["start"])
        return bool(sent and any(c["start"] >= sent["start"] and c["end"] <= sent["end"] for c in correction_spans))

    def is_old(answer):
        return answer.get("kind") not in ("negative", "exclusion") and extract_mod.is_old_value(
            reply_text, answer["start"], answer["end"])

    superseded = [a for a in answers if is_old(a)]
    answers = [a for a in answers if not is_old(a)]

    by_id = {i["id"]: i for i in items}
    counters = _counters(items + [{"id": r["id"]} for r in retracted if isinstance(r.get("id"), str)])  # never reuse a retracted id
    changes, brief_remove, brief_add, unmatched = [], [], [], []
    blocked = set()  # answer offsets that must not become new items
    removed = set()  # ids withdrawn by a retraction (kept only in ``retracted``)
    used = set()

    def log(item, prev, reason, change_type):
        changes.append({
            "at": _now(), "item_id": item["id"], "category": item["category"], "change_type": change_type,
            "category_label": taxonomy.label_for(item["category"]),
            "previous_label": prev["label"] if prev else None, "new_label": item["label"],
            "previous_value": _value_text(prev) if prev else None, "new_value": item.get("quote"),
            "quote": item.get("quote"), "start": item.get("start"), "end": item.get("end"), "doc": item.get("doc"),
            "previous_quote": prev.get("quote") if prev else None, "previous_start": prev.get("start") if prev else None,
            "previous_end": prev.get("end") if prev else None, "previous_doc": prev.get("doc") if prev else None,
            "reason": reason,
        })
        return changes[-1]

    def review(ans, reason, kind="conflict"):
        blocked.add((ans["start"], ans["end"]))
        unmatched.append({"quote": ans["quote"], "start": ans["start"], "end": ans["end"], "doc": reply_doc_id,
                          "category": ans["category"], "category_label": taxonomy.label_for(ans["category"]), "label": ans["label"],
                          "review": True, "kind": kind, "reason": reason})

    def retract(target, sig, reason, change_type="retracted"):
        """Withdraw ``target`` without deleting its evidence; reopen the decision only if nothing else answers it."""
        prev = dict(target)
        retracted.append({
            "id": target["id"], "category": target["category"], "category_label": taxonomy.label_for(target["category"]),
            "original": _evidence(prev), "at": _now(),
            "retraction": {"quote": sig["quote"], "start": sig["start"], "end": sig["end"], "doc": sig["doc"]},
        })
        others = [i for i in by_id.values() if i["id"] != target["id"] and i["category"] == target["category"]
                  and i["label"] in ("confirmed", "unclear")]
        decision = taxonomy.DECISION_BY_ID.get(target["category"])
        if others or decision is None:
            del by_id[target["id"]]
            removed.add(target["id"])
            note = " Other statements about this decision still stand."
        else:
            new = dict(target)
            new.update({
                "label": "missing", "kind": "decision", "decision_id": decision["id"], "text": decision["label"],
                "quote": None, "start": None, "end": None, "doc": None, "source": "answer",
                "priority": taxonomy.priority_for(decision, types), "why_it_matters": decision["why"],
                "question": taxonomy.question_for(decision, types), "verified": None,
                "verification": {"status": "not_applicable", "reason": "The client retracted the earlier statement."},
                "history": (target.get("history") or []) + [dict(_evidence(prev), event="retracted")],
            })
            for key in ("explanation", "value", "must_contain", "project_type", "vague_id", "status"):
                new.pop(key, None)
            by_id[target["id"]] = new
            note = " The decision is open again; no replacement was assumed."
        entry = log({"id": target["id"], "category": target["category"], "label": "retracted", "quote": sig["quote"],
                     "start": sig["start"], "end": sig["end"], "doc": sig["doc"]}, prev, reason + note, change_type)
        entry["new_value"] = None

    # 1. Retractions come first: a later replacement in the same reply can then
    #    resolve the decision again as an ordinary answer.
    for sig in retractions:
        target = _match_retraction_target(sig, list(by_id.values()))
        if target is None:
            unmatched.append({"quote": sig["quote"], "start": sig["start"], "end": sig["end"], "doc": reply_doc_id,
                              "category": None, "category_label": "Retraction", "label": "confirmed", "review": True,
                              "kind": "ambiguous_retraction",
                              "reason": "This retraction did not clearly name an earlier statement, so nothing was withdrawn. "
                                        "Check with the client which requirement they mean."})
            continue
        retract(target, sig, "The client retracted this statement. The original quotation is kept in the retraction record.")

    # 1b. "We do not need user registration" names an earlier requirement: withdraw that one.
    for ans in sorted(answers, key=lambda a: a["start"]):
        if is_correction(ans):
            continue  # "Actually, no payments" is handled as a correction below
        target = _named_exclusion_target(ans, list(by_id.values()))
        if target is None:
            continue
        blocked.add((ans["start"], ans["end"]))
        retract(target, ans, "The client said this is not needed. The original quotation is kept in the retraction record.",
                "removed")

    # 2. An explicit correction replaces a statement that was already Confirmed.
    #    Without a correction cue it stays unmatched (never silently rewritten).
    candidates = list(by_id.values())
    for ans in sorted(answers, key=lambda a: (a["label"] != "confirmed", a["start"])):
        if not is_correction(ans):
            continue
        targets = [i for i in candidates if i["category"] == ans["category"] and i["label"] == "confirmed"
                   and i["id"] not in used]
        if not targets:
            continue
        same_kind = [i for i in targets if i.get("kind") == ans.get("kind")]
        if same_kind:
            targets = same_kind
        if len(targets) > 1:
            wanted = _tokens(ans.get("quote"))
            scored = [(len(wanted & _tokens(i.get("quote"))), i) for i in targets]
            scored.sort(key=lambda pair: pair[0], reverse=True)
            if scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
                targets = [scored[0][1]]
            else:
                blocked.add((ans["start"], ans["end"]))
                unmatched.append({"quote": ans["quote"], "start": ans["start"], "end": ans["end"], "doc": reply_doc_id,
                                  "category": ans["category"], "category_label": taxonomy.label_for(ans["category"]),
                                  "label": ans["label"], "review": True, "kind": "ambiguous_correction",
                                  "reason": "The correction could refer to more than one earlier statement, so it was not applied. "
                                            "Check with the client which one they mean."})
                continue
        target = targets[0]
        prev = dict(target)
        new = dict(target)
        new.update({k: ans.get(k) for k in ("quote", "start", "end", "doc", "kind", "value", "text")})
        new.update({
            "label": ans["label"], "verified": True, "verification": ans["verification"], "source": "answer",
            "history": (target.get("history") or []) + [dict(_evidence(prev), event="corrected")],
            "status": "corrected",
        })
        if ans["label"] == "unclear":
            for k in ("explanation", "why_it_matters", "question", "priority"):
                new[k] = ans.get(k) or target.get(k)
        else:
            for k in ("explanation", "question"):
                new.pop(k, None)
        if ans.get("must_contain"):
            new["must_contain"] = ans["must_contain"]
        else:
            new.pop("must_contain", None)
        by_id[target["id"]] = new
        candidates = [i for i in candidates if i["id"] != target["id"]] + [new]
        used.add(target["id"])
        log(new, prev, "The client explicitly corrected an earlier statement; the new quotation was verified against the reply.",
            "corrected")

    # 3. Answers resolve decisions that are still Missing or Unclear.
    unresolved = [i for i in by_id.values() if i["label"] in ("missing", "unclear")]
    unresolved.sort(key=lambda i: (taxonomy.PRIORITY_RANK.get(i.get("priority") or "medium", 2), i["label"] != "missing"))

    for ans in sorted(answers, key=lambda a: (a["label"] != "confirmed", a["start"])):
        if (ans["start"], ans["end"]) in blocked:
            continue
        if not is_correction(ans):
            clash = _conflicting_item(ans, list(by_id.values()))
            if clash is not None:
                review(ans, "This contradicts the earlier statement \u201c%s\u201d and the client did not say it is a "
                            "correction, so nothing was changed. Ask the client which one is right." % clash["quote"])
                continue
        target = next((u for u in unresolved if u["id"] not in used and u["category"] == ans["category"]
                       and not (ans["label"] == "unclear" and u["label"] == "unclear")), None)
        if target is None:
            continue
        used.add(target["id"])
        prev = dict(target)
        new = dict(target)
        new.update({k: ans.get(k) for k in ("quote", "start", "end", "doc", "kind", "value", "text")})
        new.update({"label": ans["label"], "verified": True, "verification": ans["verification"], "source": "answer",
                    "history": (target.get("history") or []) + [dict(_evidence(prev), event="answered")]})
        new.pop("status", None)
        if ans["label"] == "unclear":
            for k in ("explanation", "why_it_matters", "question", "priority"):
                new[k] = ans.get(k) or target.get(k)
            reason = "The client replied, but the answer is still vague, so the decision is Unclear rather than Missing."
            change_type = "still_unclear"
        else:
            for k in ("explanation", "question"):
                new.pop(k, None)
            if ans.get("kind") in ("negative", "exclusion"):
                reason = "The client gave an explicit negative answer; the quotation was verified against the reply."
                change_type = "negative"
            elif prev["label"] == "missing":
                reason = "The client explicitly answered this decision; the quotation was verified against the reply."
                change_type = "answered"
            else:
                reason = "The client replaced a vague statement with an explicit, verified answer."
                change_type = "clarified"
        if ans.get("must_contain"):
            new["must_contain"] = ans["must_contain"]
        else:
            new.pop("must_contain", None)
        by_id[target["id"]] = new
        log(new, prev, reason, change_type)

    # 4. Further explicit answers in a category that was answered become new items.
    answered_cats = {by_id[i]["category"] for i in used if i in by_id and by_id[i]["label"] == "confirmed"}
    for ans in sorted(answers, key=lambda a: a["start"]):
        if (ans["start"], ans["end"]) in blocked:
            continue
        if ans["label"] != "confirmed" or ans["category"] not in answered_cats:
            continue
        if _conflicting_item(ans, list(by_id.values())) is not None:
            continue
        if any(c["quote"] == ans["quote"] and c["doc"] == ans["doc"] for c in changes):
            continue
        counters["c"] += 1
        new = dict(ans)
        new.update({"id": "c%d" % counters["c"], "source": "answer", "category_label": taxonomy.label_for(ans["category"])})
        by_id[new["id"]] = new
        log(new, None, "Additional explicit answer in a category the client was asked about.", "added")

    applied = {(c["quote"], c["doc"]) for c in changes}
    for a in answers:
        if (a["quote"], a["doc"]) in applied:
            continue
        if (a["start"], a["end"]) in blocked:
            continue
        unmatched.append({"quote": a["quote"], "start": a["start"], "end": a["end"], "doc": reply_doc_id,
                          "category": a["category"], "category_label": taxonomy.label_for(a["category"]), "label": a["label"],
                          "kind": "unmatched", "section": brief_mod.section_for(a),
                          "reason": "This statement did not resolve an open decision, so it was not applied."})
    for a in superseded:
        if (a["quote"], a["doc"]) in applied:
            continue
        unmatched.append({"quote": a["quote"], "start": a["start"], "end": a["end"], "doc": reply_doc_id,
                          "category": a["category"], "category_label": taxonomy.label_for(a["category"]), "label": a["label"],
                          "kind": "superseded",
                          "reason": "This looks like the old value in a correction, so it was not applied."})

    new_items = [by_id.get(i["id"], i) for i in items if i["id"] not in removed] + [v for k, v in by_id.items() if k not in {i["id"] for i in items}]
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
        brief_remove.append(ch["item_id"])
        it = next((i for i in new_items if i["id"] == ch["item_id"]), None)
        if it is not None and it["label"] != "missing" and ch["new_label"] != "retracted":
            brief_add.append({"section": brief_mod.section_for(it), "item": brief_mod.brief_item(it)})

    new_items, report = verifier.verify_items(docs, new_items)
    _check_history(docs, new_items)
    tensions = tension.verify_tensions(docs, tension.detect_tensions(docs, new_items))
    qs, deferred = questions_mod.build_questions(new_items, tensions)
    return {
        "analysis": {**analysis, "items": new_items, "project_types": types, "tensions": tensions, "retracted": retracted,
                     "reference_date": ref.isoformat(),
                     "questions": qs, "deferred_questions": deferred, "verification": report},
        "changes": changes, "unmatched": unmatched, "doc_id": reply_doc_id,
        "brief_ops": {"remove_item_ids": brief_remove, "add": brief_add},
        "unresolved_remaining": sum(1 for i in new_items if i["label"] in ("missing", "unclear")),
        "reply_verification": reply_report,
        "signal_verification": signal_report,
    }


def _counters(items):
    counters = {"c": 0, "u": 0, "m": 0}
    for it in items:
        try:
            counters[it["id"][0]] = max(counters.get(it["id"][0], 0), int(it["id"][1:]))
        except (ValueError, KeyError, IndexError):
            pass
    return counters
