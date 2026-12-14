"""Orchestration: preprocess -> analyse -> (optional AI) -> verify -> brief/questions."""
from . import ai as ai_mod
from . import brief as brief_mod
from . import engine, interpret, questions as questions_mod, taxonomy, tension, verifier
from .preprocess import detect_contacts

MODE_LABELS = {
    "rules": "Rules-only mode",
    "hybrid": "Hybrid mode (rules + AI suggestions, verifier is the authority)",
    "rules_fallback": "Rules-only fallback after an AI failure",
    "model": "Live-model extraction (Claude extracts, the verifier is the authority)",
}
MODES = ("rules", "hybrid", "model")


def summarize(items):
    quoted = [i for i in items if i["label"] in ("confirmed", "unclear")]
    return {
        "confirmed": sum(1 for i in items if i["label"] == "confirmed"),
        "unclear": sum(1 for i in items if i["label"] == "unclear"),
        "missing": sum(1 for i in items if i["label"] == "missing"),
        "quotes_total": len(quoted),
        "quotes_verified": sum(1 for i in quoted if i.get("verified") is True),
    }


def _assemble(nonmissing, types):
    items = nonmissing + engine.detect_missing(nonmissing, types)
    ordered = [i for i in items if i["label"] != "missing"] + [i for i in items if i["label"] == "missing"]
    engine.assign_ids(ordered)
    return ordered


def _overlaps_any(item, others):
    return any(item["start"] < o["end"] and o["start"] < item["end"] for o in others)


def _model_extraction(text, rule_items, types, transport, safety_net=True):
    """Live-model mode: the model extracts the request; every item still passes the verifier.

    Quotes the model cannot reproduce verbatim are dropped one by one (and listed), not
    silently kept. Where model and rules quote the same text with the same reading, the
    rules item is kept because it carries the parsed date, money or count. With
    ``safety_net`` the rules fill in anything the model said nothing about.

    Rules veto: when the model calls something Confirmed but the rules engine reads the same
    words as ambiguous (an approximate budget, a range, a relative or holiday date, a vague
    count), the rules' Unclear item and its question are kept instead. A model can add
    items, but it cannot settle what the rules found ambiguous.
    """
    meta = {}
    proposed, rejected = ai_mod.propose_items(text, transport, purpose="extract", meta=meta)
    kept, agreed, vetoes = [], 0, []
    for p in proposed:
        if p["label"] == "confirmed":
            unclear = [r for r in rule_items if r["label"] == "unclear" and p["start"] < r["end"] and r["start"] < p["end"]]
            if unclear:
                vetoes += [r for r in unclear if r not in vetoes]
                continue
        twin = next((r for r in rule_items if r["category"] == p["category"] and r["label"] == p["label"]
                     and p["start"] < r["end"] and r["start"] < p["end"]), None)
        if twin is not None:
            agreed += 1
            continue
        if _overlaps_any(p, kept):
            rejected.append({"quote": p["quote"], "reason": "Duplicates another item the model reported."})
            continue
        kept.append(p)
    twins = [r for r in rule_items if any(p["category"] == r["category"] and p["label"] == r["label"]
                                          and p["start"] < r["end"] and r["start"] < p["end"] for p in proposed)]
    for r in twins:
        r["source"] = "rules+model"
    vetoes = [r for r in vetoes if r not in twins]
    kept = [p for p in kept if not _overlaps_any(p, vetoes)]
    rest = [r for r in rule_items if r not in twins and r not in vetoes and not _overlaps_any(r, kept)] if safety_net else []
    combined = _assemble(twins + vetoes + kept + rest, types)
    verified, report = verifier.verify_items(text, combined)
    demoted = [f for f in report["failures"] if f["outcome"] == "demoted"
               and any(i["id"] == f["item_id"] and i.get("source") == "ai" for i in combined)]
    meta.update({
        "kept": len(kept) + len(twins), "agreed_with_rules": agreed, "model_only": len(kept),
        "rules_safety_net": len(rest), "rules_veto": len(vetoes), "rejected": rejected[:50], "demoted": len(demoted),
    })
    return verified, report, meta


def analyze(text, use_ai=False, ai_transport=None, reference_date=None, mode=None, safety_net=True):
    """Run the complete analysis for ``text`` and return a JSON-serialisable dict.

    ``mode`` is "rules", "hybrid" (rules plus AI suggestions) or "model" (live-model
    extraction); ``use_ai=True`` without a mode means "hybrid".
    ``reference_date`` is an ISO date string (normally the user's local date, sent by the
    browser). Relative dates are explained against it; it never makes one Confirmed.
    """
    requested = mode or ("hybrid" if use_ai else "rules")
    if requested not in MODES:
        raise ValueError("Unknown mode %r" % requested)
    ref = interpret.parse_reference_date(reference_date)
    rule_items, types, sentences = engine.extract_items(text, "request", ref)
    mode, note, warnings = "rules", "All results come from the deterministic rules engine. No AI was used.", []
    masked_for_ai = False
    model_report = None

    items = _assemble(list(rule_items), types)
    verified, report = verifier.verify_items(text, items)

    if requested == "model":
        if not (ai_mod.is_available() or ai_transport):
            mode, note = "rules_fallback", "Live-model extraction was requested but no API key is configured on the server, so rules-only results are shown."
        else:
            try:
                masked_for_ai = True
                verified, report, model_report = _model_extraction(text, [dict(r) for r in rule_items], types, ai_transport, safety_net)
                mode = "model"
                n_rej = len(model_report["rejected"])
                note = ("The AI model extracted %d item(s); %d agreed with the rules engine. %d proposal(s) were dropped because the quote "
                        "was not in the request word for word, and %d were demoted to Unclear by the verifier."
                        % (model_report["kept"], model_report["agreed_with_rules"], n_rej, model_report["demoted"]))
                if n_rej:
                    warnings.append("%d model proposal(s) failed exact quote verification and were dropped. See the model report." % n_rej)
            except ai_mod.AIError as exc:
                mode, note = "rules_fallback", "The AI call failed (%s) so the rules-only result is shown." % exc
                verified, report = verifier.verify_items(text, items)

    if requested == "hybrid":
        if not (ai_mod.is_available() or ai_transport):
            mode, note = "rules_fallback", "AI analysis was requested but no API key is configured on the server, so rules-only results are shown."
        else:
            try:
                proposed, rejected = ai_mod.propose_items(text, ai_transport)
                masked_for_ai = True
                fresh = [p for p in proposed if not _overlaps_any(p, rule_items)]
                combined = _assemble(list(rule_items) + fresh, types)
                v2, r2 = verifier.verify_items(text, combined)
                ai_failures = [f for f in r2["failures"] if any(i["id"] == f["item_id"] and i.get("source") == "ai" for i in combined)]
                if rejected or ai_failures:
                    mode = "rules_fallback"
                    note = ("AI suggestions failed quote verification (%d rejected), so BriefReady discarded them and shows the rules-only result."
                            % (len(rejected) + len(ai_failures)))
                    warnings.append("Verification failed for AI suggestions. The AI output was not used.")
                else:
                    mode, verified, report, items = "hybrid", v2, r2, combined
                    note = "%d AI suggestion(s) were added; each one passed exact quote verification. The verifier, not the AI, decides what is Confirmed." % len(fresh)
            except ai_mod.AIError as exc:
                mode, note = "rules_fallback", "The AI call failed (%s) so the rules-only result is shown." % exc
                masked_for_ai = True

    if not report["ok"]:
        warnings.append("Quote verification changed %d item(s) (demoted, repaired or discarded). See the verification details."
                        % (report["demoted"] + report["discarded"] + report["repaired"]))

    tensions = tension.verify_tensions(text, tension.detect_tensions(text, verified))
    qs, deferred = questions_mod.build_questions(verified, tensions)
    contacts = detect_contacts(text)
    return {
        "mode": mode, "mode_label": MODE_LABELS[mode], "mode_note": note,
        "items": verified, "project_types": types, "tensions": tensions, "reference_date": ref.isoformat(),
        "questions": qs, "deferred_questions": deferred, "verification": report, "warnings": warnings,
        "counts": summarize(verified), "request_length": len(text), "sentence_count": len(sentences),
        "privacy": {"emails_detected": sum(1 for c in contacts if c["kind"] == "email"),
                    "phones_detected": sum(1 for c in contacts if c["kind"] == "phone"), "masked_before_ai": masked_for_ai},
        "brief": brief_mod.generate_brief(verified, tensions), "checklist": brief_mod.generate_checklist(verified),
        "model_report": model_report,
    }
