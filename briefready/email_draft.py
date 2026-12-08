"""Client-ready clarification e-mail, built deterministically from the open questions.

No API key, no network, nothing is sent: the result is a subject and a plain-text body
for the user to edit and copy. Questions keep their wording (the user may have edited
them); only the grouping, the order and the framing around them are generated.
"""
import re

MAX_QUESTIONS = 30

# Client-friendly group titles, in the order they appear in the e-mail.
GROUPS = [
    ("scope", "What you need", {"project_objective", "deliverables", "pages_screens", "features"}),
    ("money_time", "Budget and timing", {"budget", "deadline_milestones"}),
    ("look", "Look, feel and content", {"design_branding", "content_ownership"}),
    ("tech", "Technical details", {"technical_requirements", "platform_deployment", "integrations"}),
    ("together", "How we’ll work together", {"responsibilities", "dependencies", "acceptance_criteria", "definition_of_done"}),
    ("check", "A couple of things to double-check", {"tension"}),
]
OTHER = ("other", "Other questions", set())
_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _clean_name(value, limit=60):
    value = re.sub(r"[\r\n\t]+", " ", str(value or "")).strip()
    return re.sub(r"[<>]", "", value)[:limit]


def _question_text(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if text and text[-1] not in "?.!":
        text += "?"
    return text


def _subject_topic(deliverable):
    d = _clean_name(deliverable, 60)
    if not d or len(d) > 40:
        return "your project"
    return "your " + d.lower() if not d.lower().startswith(("your ", "a ", "an ", "the ")) else d


def build_email(questions, deliverable=None, client_name=None, sender_name=None):
    """Return ``{"subject", "body", "groups", "count"}`` for the given open questions.

    ``questions`` are dicts with ``text`` and optionally ``category``, ``priority`` and
    ``answered``. Answered or empty questions are left out; duplicates are merged.
    """
    seen, picked = set(), []
    for q in questions or []:
        if not isinstance(q, dict) or q.get("answered"):
            continue
        text = _question_text(q.get("text"))
        key = re.sub(r"[^a-z0-9]", "", text.lower())
        if len(key) < 3 or key in seen:
            continue
        seen.add(key)
        picked.append({"text": text, "category": q.get("category") or "", "priority": q.get("priority") or "medium"})
        if len(picked) >= MAX_QUESTIONS:
            break

    grouped = []
    for gid, title, cats in GROUPS + [OTHER]:
        members = [q for q in picked if (q["category"] in cats) or (gid == "other" and not any(q["category"] in c for _, _, c in GROUPS))]
        if members:
            members.sort(key=lambda q: _RANK.get(q["priority"], 2))  # stable: keeps the user's order within a priority
            grouped.append({"id": gid, "title": title, "questions": [q["text"] for q in members]})
    # Groups with the most urgent question come first; "double-check" and "other" stay last.
    grouped.sort(key=lambda g: (g["id"] in ("check", "other"),
                                min(_RANK.get(q["priority"], 2) for q in picked if q["text"] in g["questions"])))

    topic = _subject_topic(deliverable)
    n = sum(len(g["questions"]) for g in grouped)
    subject = "A few questions before we start on %s" % topic if n else "Next steps for %s" % topic
    hello = "Hi %s," % _clean_name(client_name) if _clean_name(client_name) else "Hi,"
    lines = [hello, ""]
    if n:
        lines.append("Thanks for sending over the details%s. Before I put together a timeline and quote, I have %s so "
                     "we agree on exactly what’s included:" % (
                         " about %s" % topic if topic != "your project" else "", "one quick question" if n == 1 else "%d quick questions" % n))
        number = 0
        for g in grouped:
            lines += ["", g["title"]] if len(grouped) > 1 else [""]
            for text in g["questions"]:
                number += 1
                lines.append("%d. %s" % (number, text))
        lines += ["", "If something isn’t decided yet, that’s completely fine – just let me know and we can work it out together."]
    else:
        lines.append("Thanks for the details. I have everything I need for now and will follow up with next steps shortly.")
    lines += ["", "Thanks,", _clean_name(sender_name) or "[Your name]"]
    return {"subject": subject, "body": "\n".join(lines), "groups": grouped, "count": n}
