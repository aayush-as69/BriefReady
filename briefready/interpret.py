"""Interpretation of dates, money and counts, without inventing certainty.

The extractors in ``extract.py`` find spans. This module decides what each span
does and does not say:

* explicit dates versus relative ones ("next Friday", "within two weeks"), which
  only mean something against a reference date;
* date formats that read differently day-first and month-first ("05/06/2027");
* times without a time zone;
* budgets without a currency, estimates versus fixed amounts, ranges, caps;
* approximate or vague counts ("about 500 users", "a few hundred users").

Nothing here guesses. Where the reading depends on an assumption, the assumption
is written into ``interpretation`` and, if the client should settle it, the item
becomes Unclear with a question. Every function is pure and deterministic: the
reference date is always passed in.
"""
import datetime
import re

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December"]
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_reference_date(value, today=None):
    """Return a ``datetime.date`` for an ISO ``YYYY-MM-DD`` string within two years of today, else today."""
    today = today or datetime.date.today()
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            d = datetime.date.fromisoformat(value)
        except ValueError:
            return today
        if abs((d - today).days) <= 731:
            return d
    return today


def human(d):
    return "%d %s %d" % (d.day, MONTH_NAMES[d.month - 1], d.year)


def _ref_note(ref):
    return "reference date %s (%s)" % (ref.isoformat(), WEEKDAYS[ref.weekday()].capitalize())


# ------------------------------------------------------------------ dates
_TIME = re.compile(r"(?<![\w:])(?:at\s+|by\s+|before\s+)?(\d{1,2})(?::(\d{2}))?\s?(am|pm|a\.m\.|p\.m\.)|(?<![\w:])(\d{1,2}):(\d{2})(?![\w:])", re.I)
_TZ = re.compile(r"(?<![\w])(?:UTC|GMT|IST|EST|EDT|CST|CDT|MST|MDT|PST|PDT|BST|CET|CEST|AEST|AEDT|JST|SGT|"
                 r"(?:UTC|GMT)\s?[+-]\s?\d{1,2}(?::?\d{2})?|[A-Z][a-z]+/[A-Z][A-Za-z_]+|"
                 r"(?:indian|eastern|pacific|central|mountain|british|european|australian)\s+(?:standard\s+|daylight\s+)?time|"
                 r"my\s+time|your\s+time|local\s+time|our\s+time)(?![\w])", re.I)


def find_time_near(text, start, end):
    """A time of day within a few characters after a date, and whether a time zone was stated with it."""
    window_end = min(len(text), end + 30)
    m = _TIME.search(text, end, window_end)
    if not m or text[end:m.start()].strip(" ,") not in ("", "at", "by", "before"):
        return None
    tz = _TZ.search(text, m.end(), min(len(text), m.end() + 30))
    tz_ok = bool(tz and not text[m.end():tz.start()].strip(" ,()"))
    return {"time": text[m.start():m.end()].strip(), "end": m.end(),
            "time_zone": text[tz.start():tz.end()] if tz_ok else None}


def _next_weekday(ref, index, skip_this_week=False):
    days = (index - ref.weekday()) % 7
    if days == 0:
        days = 7
    d = ref + datetime.timedelta(days=days)
    if skip_this_week:
        d += datetime.timedelta(days=7)
    return d


def _end_of_month(d):
    nxt = d.replace(day=28) + datetime.timedelta(days=4)
    return nxt - datetime.timedelta(days=nxt.day)


_WEEKDAY_WORDS = {w: i for i, name in enumerate(WEEKDAYS)
                  for w in (name, name[:3], {"tuesday": "tues", "thursday": "thurs"}.get(name, name[:3]), name[:4] if name == "thursday" else name[:3])}


def _relative_candidates(phrase, ref):
    """Calendar dates a relative phrase could mean, given ``ref``. Several when the phrase itself is ambiguous."""
    p = phrase.lower()
    wd = None
    for word in re.findall(r"[a-z]+", p):
        if word in _WEEKDAY_WORDS:
            wd = _WEEKDAY_WORDS[word]
            break
    if wd is not None:
        this = _next_weekday(ref, wd)
        if "next" in p:
            # "next Friday" is read as the coming Friday by some and the one after by others.
            return [this, this + datetime.timedelta(days=7)]
        return [this]
    if "day after tomorrow" in p:
        return [ref + datetime.timedelta(days=2)]
    if "tomorrow" in p:
        return [ref + datetime.timedelta(days=1)]
    if re.search(r"\b(?:today|tonight|eod|end of day)\b", p):
        return [ref]
    if "end of" in p and "month" in p:
        return [_end_of_month(ref)]
    if "end of" in p and "week" in p:
        return [ref + datetime.timedelta(days=(6 - ref.weekday()) or 7)]
    if "end of" in p and "year" in p:
        return [datetime.date(ref.year, 12, 31)]
    return []


_DURATION_DAYS = {"hour": 0, "day": 1, "business day": 1, "working day": 1, "week": 7, "month": 30}


def interpret_date(d, text, ref):
    """Classify one ``extract.find_dates`` result.

    Returns ``{label, interpretation, explanation?, question?, why?, priority?, end?}``.
    """
    kind, value, quote = d["type"], str(d["value"]), d["quote"]
    out = {"label": "confirmed", "interpretation": {"date_kind": "explicit", "reference_date": ref.isoformat()}}
    interp = out["interpretation"]

    def unclear(explanation, question, priority="high"):
        out.update(label="unclear", explanation=explanation, question=question, priority=priority,
                   why="A date the client and you read differently means a missed deadline. BriefReady will not guess it.")

    if kind == "numeric" and value.startswith("ambiguous:"):
        m = re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", quote.strip())
        a, b, y = int(m.group(1)), int(m.group(2)), m.group(3)
        year = int(y) + (2000 if len(y) == 2 else 0)
        options = []
        for day, month in ((a, b), (b, a)):
            try:
                options.append(datetime.date(year, month, day))
            except ValueError:
                pass
        interp.update(date_kind="ambiguous_format", candidates=[o.isoformat() for o in options])
        readings = " or ".join(human(o) for o in options)
        unclear("“%s” can be read day-first or month-first: %s." % (quote, readings),
                "When you wrote “%s”, did you mean %s?" % (quote, readings))
    elif kind == "numeric" and len(re.sub(r"\D", "", quote.split("/")[-1].split("-")[-1].split(".")[-1])) == 2:
        interp.update(date_kind="explicit", normalized=value, assumption="Two-digit year read as 20%s." % value[2:4])
    elif kind == "absolute" and value.startswith("--"):
        month, day = int(value[2:4]), int(value[5:7])
        year = ref.year
        try:
            when = datetime.date(year, month, day)
            if when < ref:
                when = datetime.date(year + 1, month, day)
        except ValueError:
            when = None
        interp.update(date_kind="explicit_no_year")
        if when:
            interp.update(assumed=when.isoformat(), assumption="No year given; the next %s after the %s is %s." % (
                quote.strip(), _ref_note(ref), human(when)))
    elif kind in ("weekday", "relative", "period_end"):
        cands = _relative_candidates(quote, ref)
        interp.update(date_kind="relative", candidates=[c.isoformat() for c in cands])
        if len(cands) > 1:
            # "next Friday": two common readings. Ask rather than pick one.
            unclear("“%s” is relative and is read two ways. Counted from the %s it could mean %s."
                    % (quote, _ref_note(ref), " or ".join(human(c) for c in cands)),
                    "What exact calendar date do you mean by “%s”?" % quote)
        elif cands:
            interp["assumption"] = ("Relative date: counted from the %s it is %s. Confirm the calendar date if the "
                                    "message was written on another day." % (_ref_note(ref), human(cands[0])))
        else:
            interp["assumption"] = "Relative time frame with no single calendar date."
    elif kind == "duration" and d.get("is_deadline"):
        m = re.match(r"([\d.]+)(?:-([\d.]+))? (.+)", value)
        interp.update(date_kind="relative_duration")
        cand = ""
        if m and m.group(3) in _DURATION_DAYS and _DURATION_DAYS[m.group(3)]:
            days = float(m.group(2) or m.group(1)) * _DURATION_DAYS[m.group(3)]
            when = ref + datetime.timedelta(days=int(days))
            interp["candidates"] = [when.isoformat()]
            cand = " Counted from the %s it would end around %s." % (_ref_note(ref), human(when))
        interp["assumption"] = ("A length of time, not a date: the start (today, project start or approval) is not "
                                "stated.%s" % cand)
    elif kind == "month_year":
        interp.update(date_kind="month_only", normalized=value)
    elif kind == "quarter":
        interp.update(date_kind="quarter", normalized=value)
        has_year = re.search(r"\d{4}", quote)
        unclear("“%s” is a three-month window%s, not a date." % (quote.strip(), "" if has_year else " and gives no year"),
                "Which date in “%s” do you need it by%s?" % (quote.strip(), "" if has_year else ", and in which year"), priority="medium")
    elif kind == "holiday":
        interp.update(date_kind="holiday", normalized=value)
        unclear("“%s” names an occasion, not a date. Its date can vary by year, region or tradition, and work usually has to be "
                "finished days before it." % quote.strip(),
                "Which exact date do you need everything finished by for “%s”?" % quote.strip())
    else:
        interp.update(normalized=value)

    t = find_time_near(text, d["start"], d["end"])
    if t:
        interp.update(time=t["time"], time_zone=t["time_zone"])
        if not t["time_zone"]:
            out["time_end"] = t["end"]
            if out["label"] == "confirmed":
                unclear("“%s” gives a time of day but no time zone. BriefReady does not assume one." % text[d["start"]:t["end"]],
                        "Which time zone is “%s” in?" % text[d["start"]:t["end"]], priority="medium")
            else:
                out["explanation"] += " No time zone is given for “%s” either." % t["time"]
    return out


# ----------------------------------------------------------------- money
_ESTIMATE = re.compile(r"\b(?:around|about|approximately|approx\.?|roughly|circa|ca\.|ballpark|estimated|est\.|or\s+so|ish|give\s+or\s+take|tentative(?:ly)?|flexible|"
                       r"lagbhag|lag\s+bhag|takriban|kareeb|karib|aas\s*paas)\b|~|-ish\b", re.I)
_MAXIMUM = re.compile(r"\b(?:max(?:imum)?|up\s*to|upto|under|below|no\s+more\s+than|not\s+(?:to\s+)?(?:exceed|more\s+than)|at\s+most|cap(?:ped)?|ceiling|limit)\b", re.I)
_MINIMUM = re.compile(r"\b(?:at\s+least|minimum|min\.?|starting\s+(?:at|from)|from)\b", re.I)
_FIXED = re.compile(r"\b(?:fixed|exactly|flat|firm|final|set)\b", re.I)
_QUALIFIER_BEFORE = re.compile(r"(?:(?:around|about|approximately|approx\.?|roughly|circa|lagbhag|takriban|max(?:imum)?|up\s*to|upto|under|"
                               r"at\s+least|at\s+most|no\s+more\s+than|minimum|between)\s+|~\s?)$", re.I)


_TAK_AFTER = re.compile(r"\s*(?:rupees?|rupaye|rs\.?)?\s*(?:tak|max)\b", re.I)  # Hinglish "50k tak" = up to 50k


def widen_with_qualifier(text, start):
    """Move ``start`` back over a qualifier word ("around $500") so the quote keeps the client's hedge."""
    m = _QUALIFIER_BEFORE.search(text[max(0, start - 24):start])
    return start - (len(m.group(0))) if m else start


_PER_UNIT = re.compile(r"\s*(?:per|an|a|each|/)\s*(hour|hr|day|week|month|year|video|post|page|word|article|item|image|photo|logo|design|episode|reel|session)s?\b", re.I)


def interpret_budget(b, text, sentence_text):
    """Classify one ``extract.find_budget`` result (with budget context)."""
    quote = b["quote"]
    around = text[max(0, b["start"] - 30):min(len(text), b["end"] + 20)]
    if b["min"] != b["max"]:
        btype = "range"
    elif _ESTIMATE.search(around):
        btype = "estimate"
    elif _MAXIMUM.search(around) or _TAK_AFTER.match(text, b["end"]):
        btype = "maximum"
    elif _MINIMUM.search(text[max(0, b["start"] - 20):b["start"]]):
        btype = "minimum"
    elif _FIXED.search(sentence_text or around):
        btype = "fixed"
    else:
        btype = "stated"
    interp = {"budget_type": btype, "currency": b["currency"], "approximate": btype == "estimate" or bool(_ESTIMATE.search(around))}
    per = _PER_UNIT.match(text, b["end"])
    if per and btype in ("stated", "estimate", "fixed"):
        interp.update(budget_type="rate", rate_per=per.group(1).lower())
    out = {"label": "confirmed", "interpretation": interp}
    sep = re.search(r"(?<![\d,.])\d{1,3}(?:\.\d{3})+(?![\d,])", quote)
    if sep and "," not in quote:
        whole = sep.group(0).replace(".", ",")
        out.update(label="unclear", priority="high",
                   explanation="“%s” uses a dot before three digits. In many countries that separates thousands (%s), "
                               "elsewhere it is a decimal point (%s)." % (quote, whole, sep.group(0)),
                   why="Reading the separator the wrong way changes the budget a thousandfold.",
                   question="Does “%s” mean %s?" % (quote, whole))
        return out
    if not b["currency"]:
        hint = " (“lakh” suggests Indian rupees, but that is not stated)" if re.search(r"lakh|crore", quote, re.I) else ""
        out.update(label="unclear", priority="high",
                   explanation="“%s” gives an amount but no currency%s. BriefReady does not assume one." % (quote, hint),
                   why="The same number means very different budgets in different currencies.",
                   question="Which currency is “%s” in%s?" % (
                       quote, ", and is it a fixed budget or an estimate" if btype == "stated" else ""))
    return out


# ---------------------------------------------------------------- counts
_VAGUE_COUNT = re.compile(r"(?:a\s+few|few|several|some|many|a\s+couple\s+of|a\s+handful\s+of|hundreds\s+of|thousands\s+of|"
                          r"dozens\s+of|lots\s+of|a\s+lot\s+of|tons\s+of|numerous|countless|a\s+bunch\s+of)\s+$", re.I)
_APPROX_COUNT = re.compile(r"(?:about|around|approximately|approx\.?|roughly|lagbhag|takriban|nearly|almost|over|more\s+than|less\s+than|"
                           r"fewer\s+than|under|up\s+to|at\s+least|at\s+most|maximum\s+of|max\.?|~)\s*$", re.I)


def interpret_quantity(q, text):
    """Classify one ``extract.find_quantities`` result; may move ``start`` back over a qualifier."""
    before = text[max(0, q["start"] - 24):q["start"]]
    vague = _VAGUE_COUNT.search(before)
    if vague:
        start = q["start"] - len(vague.group(0))
        phrase = text[start:q["end"]]
        return {"label": "unclear", "start": start, "priority": "medium",
                "interpretation": {"count_kind": "vague", "number": None},
                "explanation": "“%s” is not a number anyone can plan against. BriefReady does not turn it into one." % phrase,
                "why": "Capacity and effort depend on the actual count.",
                "question": "Roughly how many %s do you mean by “%s” (a number or a range)?" % (q["unit"], phrase)}
    approx = _APPROX_COUNT.search(before)
    if approx:
        return {"label": "confirmed", "start": q["start"] - len(approx.group(0)),
                "interpretation": {"count_kind": "approximate", "qualifier": approx.group(0).strip()}}
    if q.get("max") is not None and q["max"] != q["value"]:
        return {"label": "confirmed", "interpretation": {"count_kind": "range", "min": q["value"], "max": q["max"]}}
    return {"label": "confirmed", "interpretation": {"count_kind": "exact"}}
