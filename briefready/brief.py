"""Brief and checklist generation, plus Markdown / plain-text export.

Only verified Confirmed items populate factual fields. Any section without
supporting statements renders as "To be confirmed". Nothing is assumed.
"""
import re

from . import taxonomy

TBC = "To be confirmed"
TBC_LONG = "To be confirmed \u2014 no supporting statement found."

SECTIONS = [
    ("overview", "Project overview"),
    ("objective", "Project objective"),
    ("deliverables", "Confirmed deliverables"),
    ("features", "Confirmed features"),
    ("constraints", "Confirmed constraints"),
    ("timeline", "Confirmed timeline"),
    ("budget", "Confirmed budget"),
    ("responsibilities", "Confirmed responsibilities"),
    ("unresolved", "Unresolved decisions"),
    ("acceptance", "Acceptance criteria"),
    ("notes", "Additional notes"),
]
SECTION_TITLES = dict(SECTIONS)

_CATEGORY_SECTION = {
    "context": "overview", "project_objective": "objective", "deliverables": "deliverables",
    "pages_screens": "features", "features": "features",
    "design_branding": "constraints", "technical_requirements": "constraints", "platform_deployment": "constraints",
    "integrations": "constraints", "deadline_milestones": "timeline", "budget": "budget",
    "responsibilities": "responsibilities", "content_ownership": "responsibilities", "dependencies": "responsibilities",
    "acceptance_criteria": "acceptance", "definition_of_done": "acceptance",
}
LABEL_TAG_MD = {"confirmed": "\u2714 Client-stated", "unclear": "\u25d0 Unclear", "missing": "\u2716 Missing",
                "user": "\u270e User-added", "tension": "\u26a0 Potential tension", "reply": "\u2714 Client-stated (reply)"}
IMPORTANCE = {"must": "Must have", "should": "Should have", "could": "Could have"}
LABEL_TAG_TXT = {"confirmed": "[CLIENT-STATED]", "unclear": "[UNCLEAR]", "missing": "[MISSING]", "user": "[USER-ADDED]",
                 "tension": "[POTENTIAL TENSION]", "reply": "[CLIENT-STATED, FROM REPLY]"}


def section_for(item):
    if item["label"] in ("unclear", "missing"):
        return "unresolved"
    return _CATEGORY_SECTION.get(item["category"], "notes")


def brief_item(item):
    """Convert an analysis item into an editable, source-backed brief entry."""
    base = {
        "id": "b-%s" % item["id"], "item_id": item["id"], "source": "extracted", "label": item["label"],
        "quote": item.get("quote"), "start": item.get("start"), "end": item.get("end"), "doc": item.get("doc"),
        "verified": item.get("verified"), "edited": False,
    }
    cat = taxonomy.label_for(item["category"])
    if item["label"] == "confirmed":
        base["text"] = item["quote"]
        if item.get("doc") and item["doc"] != "request":
            base["label"] = "reply"
    elif item["label"] == "unclear":
        base["text"] = "%s: \u201c%s\u201d \u2014 unclear" % (cat, item["quote"])
        base["priority"] = item.get("priority")
    else:
        base["text"] = "%s \u2014 %s" % (cat, TBC)
        base["priority"] = item.get("priority")
    return base


def generate_brief(items, tensions=()):
    """Build the brief from verified items only."""
    sections = {k: [] for k, _ in SECTIONS}
    for it in items:
        if it["label"] == "confirmed" and it.get("verified") is not True:
            continue  # never use unverified Confirmed information
        sections[section_for(it)].append(brief_item(it))
    for t in tensions:
        a, b = t["evidence"]
        sections["notes"].append({
            "id": "b-%s" % t["id"], "item_id": t["id"], "source": "extracted", "label": "tension", "edited": False,
            "text": "%s: \u201c%s\u201d vs. \u201c%s\u201d" % (t["title"], a["quote"], b["quote"]),
            "quote": a["quote"], "start": a["start"], "end": a["end"], "doc": a["doc"], "verified": True,
            "evidence": t["evidence"],
        })
    for key, lst in sections.items():
        lst.sort(key=lambda b: (b["start"] is None, b["doc"] or "", b["start"] or 0))
    return {"sections": [{"key": k, "title": title, "items": sections[k]} for k, title in SECTIONS]}


def generate_checklist(items):
    """Checklist built only from verified Confirmed deliverables."""
    out = []
    for it in items:
        if it["label"] == "confirmed" and it["category"] == "deliverables" and it.get("verified") is True:
            out.append({"id": "k-%s" % it["id"], "item_id": it["id"], "name": it["quote"], "quote": it["quote"],
                        "start": it["start"], "end": it["end"], "doc": it.get("doc"), "description": "",
                        "done": False, "source": "extracted"})
    return out


# ------------------------------------------------------------------ export
def _s(value, limit=600):
    return str(value if value is not None else "")[:limit]


def sanitize_brief(brief):
    """Whitelist and clamp a client-supplied brief before formatting."""
    clean = []
    seen = set()
    for sec in (brief or {}).get("sections", [])[:20]:
        key = sec.get("key")
        if key not in SECTION_TITLES or key in seen:
            continue
        seen.add(key)
        items = []
        for it in (sec.get("items") or [])[:200]:
            label = it.get("label") if it.get("label") in LABEL_TAG_MD else "user"
            items.append({
                "text": _s(it.get("text")), "label": label, "source": "user" if label == "user" else "extracted",
                "quote": _s(it.get("quote")) if it.get("quote") else None,
                "start": it.get("start") if isinstance(it.get("start"), int) else None,
                "end": it.get("end") if isinstance(it.get("end"), int) else None,
                "doc": _s(it.get("doc"), 20) if it.get("doc") else None, "edited": bool(it.get("edited")),
                "importance": it.get("importance") if it.get("importance") in IMPORTANCE else None,
            })
        clean.append({"key": key, "title": SECTION_TITLES[key], "items": items})
    return clean


def sanitize_checklist(checklist):
    out = []
    for it in (checklist or [])[:100]:
        out.append({
            "name": _s(it.get("name"), 300), "description": _s(it.get("description"), 600),
            "quote": _s(it.get("quote")) if it.get("quote") else None,
            "start": it.get("start") if isinstance(it.get("start"), int) else None,
            "end": it.get("end") if isinstance(it.get("end"), int) else None,
            "done": bool(it.get("done")), "source": "user" if it.get("source") == "user" else "extracted",
        })
    return out


def sanitize_questions(questions):
    out = []
    for q in (questions or [])[:30]:
        prio = q.get("priority") if q.get("priority") in taxonomy.PRIORITIES else "medium"
        out.append({"text": _s(q.get("text"), 500), "priority": prio})
    return out


def _source_line(it, md):
    if it.get("quote") and it["label"] != "user":
        loc = ""
        if it.get("start") is not None and it.get("end") is not None:
            loc = " (%s, chars %d\u2013%d)" % ("client reply" if (it.get("doc") or "request") != "request" else "original request", it["start"], it["end"])
        return "Source: \u201c%s\u201d%s" % (it["quote"], loc)
    if it["label"] == "user":
        return "Added by the user (no client statement)."
    if it["label"] == "missing":
        return "No supporting statement found."
    return None


def _render_section(sec, md):
    lines = []
    tags = LABEL_TAG_MD if md else LABEL_TAG_TXT
    if not sec["items"]:
        lines.append(("- " if md else "  * ") + TBC_LONG)
        return lines
    for it in sec["items"]:
        edited = " (edited)" if it.get("edited") and it["label"] != "user" else ""
        imp = IMPORTANCE.get(it.get("importance"))
        tag = tags[it["label"]] + (" \u00b7 %s" % imp if imp and md else "")
        if imp and not md:
            tag += " [%s]" % imp.upper()
        lines.append(("- **%s** %s%s" % (tag, it["text"], edited)) if md else "  * %s %s%s" % (tag, it["text"], edited))
        src = _source_line(it, md)
        if src:
            lines.append(("  - _%s_" % src) if md else "      %s" % src)
    return lines


def render_export(brief_sections, checklist=(), questions=(), meta=None, fmt="md", section=None):
    """Render the brief as Markdown (``md``) or plain text (``txt``).

    ``section`` limits output to one section key. Returns ``(filename, content)``.
    """
    md = fmt == "md"
    meta = meta or {}
    by_key = {s["key"]: s for s in brief_sections}
    for key, title in SECTIONS:  # every section is present, even if empty
        by_key.setdefault(key, {"key": key, "title": title, "items": []})
    out = []
    if section:
        sec = by_key[section]
        out.append(("## %s" % sec["title"]) if md else sec["title"].upper())
        out.extend(_render_section(sec, md))
        return "briefready-%s.%s" % (section, fmt), "\n".join(out) + "\n"

    mode = meta.get("mode_label") or "Rules-only mode"
    vq = meta.get("verified_quotes")
    out.append("# Project Brief" if md else "PROJECT BRIEF")
    if not md:
        out.append("=" * 13)
    out.append("")
    note = "Generated by BriefReady \u2014 %s." % mode
    if vq:
        note += " Verified quotes: %s." % vq
    out.append(("_%s_" % note) if md else note)
    legend = ("Legend: \u2714 Client-stated (verified quotation) \u00b7 \u25d0 Unclear \u00b7 \u2716 Missing \u00b7 \u270e User-added. "
              "Anything not stated by the client is marked \u201c%s\u201d." % TBC)
    out.append(("> %s" % legend) if md else legend)
    out.append("")
    for n, (key, _) in enumerate(SECTIONS, 1):
        sec = by_key[key]
        out.append(("## %d. %s" % (n, sec["title"])) if md else "%d. %s" % (n, sec["title"].upper()))
        out.extend(_render_section(sec, md))
        out.append("")
    out.append("## Deliverables checklist" if md else "DELIVERABLES CHECKLIST")
    if not checklist:
        out.append(("- " if md else "  * ") + "None \u2014 no confirmed deliverables to track.")
    for it in checklist:
        box = "[x]" if it["done"] else "[ ]"
        out.append(("- %s %s" % (box, it["name"])) if md else "  %s %s" % (box, it["name"]))
        pad = "  " if md else "      "
        if it.get("quote"):
            out.append("%s%s" % (pad + ("- " if md else ""), "Source: \u201c%s\u201d" % it["quote"]))
        elif it["source"] == "user":
            out.append("%s%s" % (pad + ("- " if md else ""), "Added by the user."))
        if it.get("description"):
            out.append("%s%s" % (pad + ("- " if md else ""), "Note: %s" % it["description"]))
    out.append("")
    if questions:
        out.append("## Questions for the client" if md else "QUESTIONS FOR THE CLIENT")
        for i, q in enumerate(questions, 1):
            out.append("%d. [%s] %s" % (i, q["priority"].capitalize(), q["text"]))
        out.append("")
    return "briefready-brief.%s" % fmt, "\n".join(out).rstrip() + "\n"
