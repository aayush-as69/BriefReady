"""Orchestration: preprocess -> analyse -> (optional AI) -> verify -> brief/questions."""
from . import ai as ai_mod
from . import brief as brief_mod
from . import engine, interpret, questions as questions_mod, taxonomy, tension, verifier
from .preprocess import detect_contacts

MODE_LABELS = {
    "rules": "Rules-only mode",
    "hybrid": "Hybrid mode (rules + AI suggestions, verifier is the authority)",
    "rules_fallback": "Rules-only fallback after an AI failure",
}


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


def analyze(text, use_ai=False, ai_transport=None, reference_date=None):
    """Run the complete analysis for ``text`` and return a JSON-serialisable dict.

    ``reference_date`` is an ISO date string (normally the user's local date, sent by the
    browser). Relative dates are explained against it; it never makes one Confirmed.
    """
    ref = interpret.parse_reference_date(reference_date)
    rule_items, types, sentences = engine.extract_items(text, "request", ref)
    mode, note, warnings = "rules", "All results come from the deterministic rules engine. No AI was used.", []
    masked_for_ai = False

    items = _assemble(list(rule_items), types)
    verified, report = verifier.verify_items(text, items)

    if use_ai:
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
    }
