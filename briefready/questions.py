"""Prioritised client questions.

Questions come from Missing decisions, Unclear items and detected tensions. They
are de-duplicated per decision, ranked by blocking impact and capped (default 8).
"""
import re

from . import taxonomy

PRIORITY_MEANING = {
    "critical": "Work cannot be properly scoped without this.",
    "high": "Important for estimating effort or deliverables.",
    "medium": "Important for implementation.",
    "low": "Useful additional clarification.",
}


def _norm(text):
    return re.sub(r"[^a-z0-9 ]", "", (text or "").lower())


def build_questions(items, tensions=(), max_questions=8):
    """Return ``(questions, deferred)``; ``deferred`` holds lower-priority overflow."""
    groups = {}
    for it in items:
        if it["label"] not in ("missing", "unclear") or not it.get("question"):
            continue
        key = "cat:%s" % it["category"]
        prio = it.get("priority") or "medium"
        cur = groups.get(key)
        if cur is None:
            groups[key] = {"key": key, "text": it["question"], "priority": prio, "category": it["category"],
                           "covers": [it["id"]], "origin": it["label"]}
        else:
            cur["covers"].append(it["id"])
            better = taxonomy.PRIORITY_RANK[prio] < taxonomy.PRIORITY_RANK[cur["priority"]]
            if better or (it["label"] == "unclear" and cur["origin"] == "missing"):
                cur.update({"text": it["question"], "priority": prio if better else cur["priority"], "origin": it["label"]})
    cands = list(groups.values())
    for t in tensions:
        cands.append({"key": "tension:%s" % t["id"], "text": t["question"],
                      "priority": "critical" if t["type"] == "contradiction" else "high",
                      "category": "tension", "covers": [t["id"]], "origin": "tension"})

    def order(q):
        return (taxonomy.PRIORITY_RANK[q["priority"]], -1 if q["origin"] == "tension" else taxonomy.DECISION_ORDER.get(q["category"], 99))

    cands.sort(key=order)
    seen, unique = set(), []
    for q in cands:
        n = _norm(q["text"])
        if n in seen:
            continue
        seen.add(n)
        unique.append(q)
    for i, q in enumerate(unique, 1):
        q["id"] = "q%d" % i
        q["meaning"] = PRIORITY_MEANING[q["priority"]]
    return unique[:max_questions], unique[max_questions:]
