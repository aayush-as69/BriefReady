"""Tension detector.

Finds requirements that may compete with each other and reports the verbatim
evidence for both sides. Two kinds are reported and kept apart:

* ``contradiction`` - the client wrote two statements that directly oppose each
  other (for example "no login" and "user accounts").
* ``potential_tension`` - two requirements that are *often* hard to combine
  (for example "tomorrow" and a large scope). These are never called impossible.

Evidence is always taken from spans that exist in the source text.
"""
import re

from .extract import parse_number

_NEG_BEFORE = re.compile(r"\b(?:no|without|not|never|don'?t need|do not need|isn'?t|except|skip)\b[\w\s,'-]{0,14}$", re.I)
_SHORT_RELATIVE = {"today", "tonight", "tomorrow", "day after tomorrow", "this week", "next week", "eod", "end of day", "this weekend",
                   "first thing tomorrow"}
_MILESTONE_WORDS = re.compile(r"\b(?:draft|first|milestone|phase|review|preview|mock-?up|prototype|beta|stage|step|then|before that|initial)\b", re.I)
_DEADLINE_CUES = re.compile(r"\b(?:deadline|due|deliver(?:y|ed)?|launch|go live|ready|final)\b", re.I)

PAIRS = [
    ("single_vs_multi_page", "contradiction",
     r"(?:single|one)[- ]page(?:\s+(?:website|site|app))?|one[- ]pager|\b1[- ]page\b",
     r"\b(?:[2-9]|[1-9]\d+)\s+(?:\w+\s+)?pages\b|multi[- ]?page|multiple pages|several pages",
     "One statement asks for a single page, the other for several pages."),
    ("no_login_vs_login", "contradiction",
     r"no (?:login|log[- ]?in|sign[- ]?up|registration|user accounts?|accounts?)|without (?:a )?(?:login|sign[- ]?up|registration|user accounts?|accounts?)|no authentication",
     r"log[- ]?in|sign[- ]?up|user accounts?|registration|authentication|members? area|customer accounts?",
     "One statement rules out accounts or login, the other asks for them."),
    ("no_payments_vs_payments", "contradiction",
     r"no (?:online )?(?:payments?|checkout|e-?commerce|shop)|without (?:online )?(?:payments?|checkout|e-?commerce)",
     r"(?:online )?payments?|checkout|shopping cart|accept (?:credit )?cards|e-?commerce|online (?:store|shop)",
     "One statement rules out payments or a shop, the other asks for them."),
    ("ios_only_vs_android", "contradiction",
     r"\bios[- ]only\b|only (?:for )?ios|\biphone only\b", r"\bandroid\b",
     "One statement limits the work to iOS, the other mentions Android."),
    ("android_only_vs_ios", "contradiction",
     r"\bandroid[- ]only\b|only (?:for )?android", r"\bios\b|\biphone\b",
     "One statement limits the work to Android, the other mentions iOS."),
    ("no_animation_vs_animation", "contradiction",
     r"no animations?|without animations?|no motion", r"animations?|animated|motion graphics|parallax",
     "One statement rules out animation, the other asks for it."),
    ("monochrome_vs_colourful", "contradiction",
     r"black (?:and|&) white|monochrome|gr[ae]yscale", r"colou?rful|vibrant colou?rs|bright colou?rs|multi[- ]?colou?r",
     "One statement asks for black-and-white, the other for colour."),
    ("no_revisions_vs_revisions", "contradiction",
     r"no revisions?|without revisions?", r"unlimited revisions?|\b\d+\s+(?:rounds? of )?revisions?|rounds? of revisions?",
     "One statement excludes revisions, the other includes them."),
    ("static_vs_dynamic", "potential_tension",
     r"static (?:website|site|pages?)", r"\bcms\b|admin (?:panel|dashboard|area)|user accounts?|database|content management",
     "A static site usually has no admin area or database; the other statement may need one."),
    ("no_images_vs_gallery", "potential_tension",
     r"no (?:images|photos|pictures)|text[- ]only", r"gallery|photo gallery|photography",
     "One statement excludes images, the other mentions a gallery."),
]
_PAIR_RX = [(i, k, re.compile(a, re.I), re.compile(b, re.I), why) for i, k, a, b, why in PAIRS]


def _evidence_from_item(it):
    return {"quote": it["quote"], "start": it["start"], "end": it["end"], "doc": it.get("doc") or "request", "item_id": it.get("id")}


def _is_short(value):
    v = value or {}
    if not v.get("is_deadline"):
        return False
    norm = (v.get("normalized") or "").lower()
    if v.get("type") == "relative":
        return norm in _SHORT_RELATIVE
    if v.get("type") == "duration":
        m = re.match(r"([\d.]+)(?:-([\d.]+))? (hour|day|week|month|business day|working day)$", norm)
        if not m:
            return False
        n = float(m.group(2) or m.group(1))
        unit = m.group(3)
        return (unit == "hour" and n <= 168) or (unit == "day" and n <= 7) or (unit in ("business day", "working day") and n <= 5) or (unit == "week" and n <= 1)
    return False


# Features that are each a project of their own; three or more together make a large scope.
_HEAVY = re.compile(r"chat ?bot|live chat|payments?|payment gateway|checkout|admin|dashboard|user accounts?|customer accounts?|"
                    r"log[- ]?in|sign[- ]?(?:up|in)|authentication|multi[- ]?language|multilingual|booking|inventory|subscriptions?|"
                    r"memberships?|messaging|order tracking|notifications?|online order", re.I)
# A stated total below this, in a major currency, is small for a scope like that. Only ever a *potential* tension.
_SMALL_BUDGET = {"USD": 1000, "EUR": 1000, "GBP": 800, "AUD": 1500, "CAD": 1400}


def _signals(items):
    s = {"urgent_hard": [], "urgent_vague": [], "complex": [], "simple": [], "low_budget": [], "substantial": [], "small_amount": []}
    heavy = [i for i in items if i["label"] == "confirmed" and i["kind"] == "feature" and _HEAVY.search(i["quote"])]
    if len(heavy) >= 3:
        s["complex"].append(heavy[0])
    for it in items:
        if it["label"] == "confirmed":
            if it["kind"] == "timeline" and _is_short(it.get("value")):
                s["urgent_hard"].append(it)
            elif it["kind"] == "quantity" and (it.get("value") or {}).get("unit") in ("features", "functions", "options"):
                n = (it["value"] or {}).get("number")
                if isinstance(n, (int, float)) and n >= 15:
                    s["complex"].append(it)
            elif it["kind"] == "deliverable" and it.get("project_type") in ("ecommerce", "mobile_app", "web_app", "app"):
                s["substantial"].append(it)
            elif it["kind"] == "budget":
                v = it.get("value") or {}
                limit = _SMALL_BUDGET.get(v.get("currency"))
                if limit and isinstance(v.get("max"), (int, float)) and v["max"] < limit and v.get("budget_type") != "rate":
                    s["small_amount"].append(it)
        elif it["label"] == "unclear" and it["kind"] == "vague":
            vid = it.get("vague_id")
            if vid == "timing":
                s["urgent_vague"].append(it)
            elif vid == "scope_size":
                s["complex"].append(it)
            elif vid == "simple":
                s["simple"].append(it)
            elif vid == "budget_vague" and not re.search(r"flexible|reasonable|competitive|good price|best price", it["quote"], re.I):
                s["low_budget"].append(it)
    for k in s:
        s[k].sort(key=lambda i: (i["doc"] != "request", i["start"]))
    return s


def _mk(tid, kind, title, a, b, why, question):
    return {"id": tid, "type": kind, "title": title, "evidence": [a, b], "why": why, "question": question}


def _item_tensions(items):
    s, out = _signals(items), []
    big = s["complex"]

    def first(lst, avoid=None):
        return next((i for i in lst if i is not avoid), None)

    if s["urgent_hard"]:
        a = s["urgent_hard"][0]
        b = first(big) or first(s["substantial"])
        if b:
            out.append(_mk("t-deadline-scope", "potential_tension", "Short deadline and large scope",
                           _evidence_from_item(a), _evidence_from_item(b),
                           "A delivery time of \u201c%s\u201d together with \u201c%s\u201d may be hard to reconcile, because short deadlines usually limit how much can be built and reviewed. This is a potential tension, not a statement that it is impossible." % (a["quote"], b["quote"]),
                           "Is \u201c%s\u201d a fixed date? If so, which parts of \u201c%s\u201d are essential for a first delivery, and could the rest follow later?" % (a["quote"], b["quote"])))
    elif s["urgent_vague"] and big:
        a, b = s["urgent_vague"][0], big[0]
        out.append(_mk("t-urgency-scope", "potential_tension", "Urgency and large scope",
                       _evidence_from_item(a), _evidence_from_item(b),
                       "\u201c%s\u201d suggests speed while \u201c%s\u201d suggests a large scope. Both are vague, so it is unclear whether they can be combined." % (a["quote"], b["quote"]),
                       "Which matters more - finishing quickly or covering everything \u201c%s\u201d implies? What is the real date?" % b["quote"]))
    if s["simple"] and big:
        a = s["simple"][0]
        b = first(big, a)
        if b:
            out.append(_mk("t-simple-complex", "potential_tension", "Simple and advanced at the same time",
                           _evidence_from_item(a), _evidence_from_item(b),
                           "\u201c%s\u201d asks for something small, while \u201c%s\u201d points to a large or sophisticated scope. They may describe different projects." % (a["quote"], b["quote"]),
                           "Could you list the must-have capabilities? That helps us decide whether the project is closer to \u201c%s\u201d or to \u201c%s\u201d." % (a["quote"], b["quote"])))
    if s["small_amount"] and big and not s["low_budget"]:
        a, b = s["small_amount"][0], big[0]
        out.append(_mk("t-budget-scope", "potential_tension", "Small budget and large scope",
                       _evidence_from_item(a), _evidence_from_item(b),
                       "A budget of \u201c%s\u201d together with \u201c%s\u201d may not fit together: features like this usually take "
                       "far more time than that amount covers. This is a potential tension, not a statement that it is impossible." % (a["quote"], b["quote"]),
                       "Is \u201c%s\u201d the total for everything? If so, which features matter most for a first version?" % a["quote"]))
    if s["low_budget"] and big:
        a, b = s["low_budget"][0], big[0]
        out.append(_mk("t-budget-scope", "potential_tension", "Low budget and large scope",
                       _evidence_from_item(a), _evidence_from_item(b),
                       "\u201c%s\u201d together with \u201c%s\u201d may not fit together: large scopes generally need more time and money. No amount has been stated, so this is only a potential tension." % (a["quote"], b["quote"]),
                       "What amount or range do you have in mind, and which features matter most within it?"))
    return out


def _explicit_pairs(doc, text):
    out = []
    for pid, kind, rx_a, rx_b, why in _PAIR_RX:
        for ma in rx_a.finditer(text):
            mb = next((m for m in rx_b.finditer(text)
                       if not (m.start() < ma.end() and ma.start() < m.end())
                       and not _NEG_BEFORE.search(text[max(0, m.start() - 16):m.start()])), None)
            if mb:
                a = {"quote": text[ma.start():ma.end()], "start": ma.start(), "end": ma.end(), "doc": doc, "item_id": None}
                b = {"quote": text[mb.start():mb.end()], "start": mb.start(), "end": mb.end(), "doc": doc, "item_id": None}
                ordered = sorted([a, b], key=lambda e: e["start"])
                is_c = kind == "contradiction"
                out.append(_mk("t-%s" % pid, kind, "Direct contradiction" if is_c else "Potential tension", ordered[0], ordered[1],
                               why + (" The client wrote both." if is_c else " This may be fine, but it should be confirmed."),
                               "You wrote \u201c%s\u201d and also \u201c%s\u201d. Which one should we follow?" % (ordered[0]["quote"], ordered[1]["quote"])))
                break
    return out


def _date_conflict(items, docs):
    dated = [i for i in items if i["label"] == "confirmed" and i["kind"] == "timeline" and (i.get("value") or {}).get("is_deadline")
             and not str((i["value"] or {}).get("normalized", "")).startswith("ambiguous")]
    usable = []
    for i in dated:
        text = docs.get(i.get("doc") or "request", "")
        sent_start = max(text.rfind(".", 0, i["start"]), text.rfind("\n", 0, i["start"])) + 1
        sent_end_candidates = [p for p in (text.find(".", i["end"]), text.find("\n", i["end"])) if p >= 0]
        sentence = text[sent_start:min(sent_end_candidates) if sent_end_candidates else len(text)]
        if _DEADLINE_CUES.search(sentence) and not _MILESTONE_WORDS.search(sentence):
            usable.append(i)
    values = {}
    for i in usable:
        values.setdefault(i["value"]["normalized"], i)
    if len(values) >= 2:
        a, b = list(values.values())[:2]
        return [_mk("t-two-deadlines", "potential_tension", "Two different deadlines", _evidence_from_item(a), _evidence_from_item(b),
                    "Two different dates (\u201c%s\u201d and \u201c%s\u201d) are given for delivery. They may be separate milestones, or one may be a mistake." % (a["quote"], b["quote"]),
                    "You mentioned \u201c%s\u201d and \u201c%s\u201d. Which is the final delivery date, and what is due on the other one?" % (a["quote"], b["quote"]))]
    return []


def detect_tensions(docs, items, limit=6):
    """Detect tensions across the verified ``items`` and the source ``docs``."""
    docs = {"request": docs} if isinstance(docs, str) else docs
    found = _item_tensions(items)
    for doc_id, text in docs.items():
        found.extend(_explicit_pairs(doc_id, text))
    found.extend(_date_conflict(items, docs))
    seen, out = set(), []
    for t in found:
        if t["id"] not in seen:
            seen.add(t["id"])
            out.append(t)
    return out[:limit]


def verify_tensions(docs, tensions):
    """Drop any tension whose evidence is not an exact substring of its document."""
    docs = {"request": docs} if isinstance(docs, str) else docs
    ok = []
    for t in tensions:
        good = all(
            isinstance(e.get("quote"), str) and isinstance(e.get("start"), int) and isinstance(e.get("end"), int)
            and docs.get(e.get("doc") or "request", "")[e["start"]:e["end"]] == e["quote"] and e["quote"].strip()
            for e in t.get("evidence", []))
        if good and len(t.get("evidence", [])) == 2:
            t = dict(t)
            t["verified"] = True
            ok.append(t)
    return ok
