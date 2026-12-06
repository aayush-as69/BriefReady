"""Independent quote-integrity verifier.

This module does not trust whoever produced an item (rules engine, AI model or a
client round-trip). For every Confirmed or Unclear item it checks that the quote
is an exact substring of the source document, that the stored offsets point at
that substring, and that the claim is supported by the quote. Failed Confirmed
items are demoted to Unclear (quote still exact) or discarded; nothing is ever
promoted.
"""
import re

LABELS = ("confirmed", "unclear", "missing")
_WORD = re.compile(r"[a-z0-9][a-z0-9'.-]*", re.I)
_STOPWORDS = {"the", "and", "for", "with", "that", "this", "are", "will", "have", "has", "from", "your", "our", "you",
              "can", "its", "any", "all", "not"}


def _docs(docs):
    return {"request": docs} if isinstance(docs, str) else dict(docs)


def claim_supported(claim, quote):
    """Is the claim text derivable from its quotation?

    Every number in the claim must appear in the quote, and at least 60% of the
    claim's content words must appear (prefix match) in the quote.
    """
    claim, quote = (claim or "").lower(), (quote or "").lower()
    if not claim.strip():
        return True
    q_digits = re.sub(r",", "", quote)
    for num in re.findall(r"\d[\d,]*(?:\.\d+)?", claim):
        if num.replace(",", "") not in q_digits:
            return False
    words = [w for w in _WORD.findall(claim) if len(w) >= 3 and w not in _STOPWORDS]
    if not words:
        return True
    q_stems = {w[:5] for w in _WORD.findall(quote)}
    hit = sum(1 for w in words if w[:5] in q_stems)
    return hit / len(words) >= 0.6


def _fail(report, kind, item, reason):
    report["failures"].append({"item_id": item.get("id"), "outcome": kind, "reason": reason, "quote": item.get("quote")})
    report[kind] += 1


def verify_items(docs, items):
    """Verify ``items`` against ``docs`` (a string or ``{doc_id: text}``).

    Returns ``(verified_items, report)``. The input list is not modified.
    """
    docs = _docs(docs)
    out = []
    report = {"checked": 0, "verified": 0, "demoted": 0, "discarded": 0, "repaired": 0, "failures": []}
    for original in items:
        item = dict(original)
        label = item.get("label")
        if label not in LABELS:
            _fail(report, "discarded", item, "Unknown classification.")
            continue
        if label == "missing":
            if item.get("quote") or item.get("start") is not None:
                _fail(report, "discarded", item, "A Missing item must not carry a quotation.")
                continue
            item["verification"] = {"status": "not_applicable", "reason": "Missing items carry no quotation by design."}
            item["verified"] = None
            out.append(item)
            continue

        report["checked"] += 1
        text = docs.get(item.get("doc") or "request")
        quote, start, end = item.get("quote"), item.get("start"), item.get("end")
        if text is None or not isinstance(quote, str) or len(quote.strip()) < 2:
            _fail(report, "discarded", item, "No usable quotation or source document.")
            continue
        exact = (isinstance(start, int) and isinstance(end, int) and not isinstance(start, bool)
                 and 0 <= start < end <= len(text) and text[start:end] == quote)
        repaired = False
        if not exact:
            pos = text.find(quote)
            if pos < 0:
                _fail(report, "discarded", item, "Quotation is not an exact substring of the source text.")
                continue
            item["start"], item["end"] = pos, pos + len(quote)
            repaired = True

        supported = claim_supported(item.get("text"), quote) and all(
            s.lower() in quote.lower() for s in item.get("must_contain", []) or [])
        demote_reason = None
        if repaired:
            demote_reason = "Stored offsets did not match the quotation and were repaired."
            report["repaired"] += 1
        elif not supported:
            demote_reason = "The claim is not fully supported by its quotation."

        if demote_reason and label == "confirmed":
            item.update({
                "label": "unclear", "text": quote, "priority": item.get("priority") or "medium",
                "explanation": "Automatically demoted from Confirmed: %s" % demote_reason,
                "why_it_matters": item.get("why_it_matters") or "It could not be verified as an explicit, checkable statement.",
                "question": item.get("question") or "Could you confirm exactly what you meant by \u201c%s\u201d?" % quote,
            })
            item["verification"] = {"status": "demoted", "reason": demote_reason}
            report["demoted"] += 1
            report["failures"].append({"item_id": item.get("id"), "outcome": "demoted", "reason": demote_reason, "quote": quote})
            item["verified"] = True  # the (exact) quote itself is verified; the claim is not Confirmed
        else:
            item["verification"] = {"status": "verified", "reason": "Quote is an exact substring at the stored offsets."}
            item["verified"] = True
            report["verified"] += 1
        out.append(item)
    report["ok"] = report["demoted"] == 0 and report["discarded"] == 0 and report["repaired"] == 0
    return out, report
