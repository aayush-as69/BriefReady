"""Deterministic extraction of dates, numbers, quantities and budget amounts.

Every function returns spans with exact offsets into the text it was given, so
each result can be quoted verbatim.
"""
import re

NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
}
_NUM_WORD_RE = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
NUM_TOKEN = r"(?:\d[\d,]*(?:\.\d+)?|(?:%s)(?:[- ](?:one|two|three|four|five|six|seven|eight|nine))?)" % _NUM_WORD_RE

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]
MONTH_RE = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:\.(?=\s*\d))?"
WEEKDAY_RE = r"(?:mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
UNIT_RE = r"(?:hours?|days?|weeks?|months?|business days?|working days?)"


def parse_number(token):
    """Parse '1,200', '2.5', 'five', 'twenty-five' into a number, else None."""
    t = token.strip().lower().replace(",", "")
    if re.fullmatch(r"\d+(?:\.\d+)?", t):
        return float(t) if "." in t else int(t)
    parts = re.split(r"[- ]", t)
    if parts and all(p in NUMBER_WORDS for p in parts) and len(parts) <= 2:
        total = sum(NUMBER_WORDS[p] for p in parts)
        return total
    return None


def _month_index(token):
    t = token.lower().strip(".")
    for i, m in enumerate(MONTHS):
        if m.startswith(t[:3]):
            return i + 1
    return None


# ---------------------------------------------------------------- dates
_DATE_PATTERNS = [
    ("iso", re.compile(r"(?<![\w/])(\d{4})-(\d{2})-(\d{2})(?![\w/])")),
    ("numeric", re.compile(r"(?<![\w/.-])(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})(?![\w/-])(?!\.\d)")),
    ("absolute", re.compile(r"(?<![\w-])(?:(?:by|before|until|on|due|from)\s+)?(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(%s)(?:\s*,?\s*(\d{4}))?(?![\w-])" % MONTH_RE, re.I)),
    ("absolute", re.compile(r"(?<![\w-])(?:(?:by|before|until|on|due|from)\s+)?(%s)\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*,?\s*(\d{4}))?(?![\w-])" % MONTH_RE, re.I)),
    ("month_year", re.compile(r"(?<![\w-])(?:(?:by|before|until|in|end of|early|mid|late)\s+)?(%s)\s+(\d{4})(?![\w-])" % MONTH_RE, re.I)),
    ("period_end", re.compile(r"(?<![\w-])(?:by\s+)?(?:the\s+)?(?:end|middle|start|beginning) of (?:the\s+)?(?:(%s)|week|month|quarter|year|day)(?![\w-])" % MONTH_RE, re.I)),
    ("weekday", re.compile(r"(?<![\w-])(?:(?:by|before|until|on|this|next|coming|every)\s+)?(%s)(?![\w-])" % WEEKDAY_RE, re.I)),
    ("relative", re.compile(r"(?<![\w-])(?:by\s+)?(?:today|tonight|tomorrow|day after tomorrow|next week|this week|next month|this month|next quarter|this weekend|next weekend|over the weekend|eod|end of day|first thing tomorrow)(?![\w-])", re.I)),
    ("duration", re.compile(r"(?<![\w-])(?:(within|in|over|after|by|for|under)\s+(?:the next\s+|about\s+|around\s+|approximately\s+)?)?(%s)(?:\s*(?:-|to)\s*(%s))?[- ]+(%s)(?![\w-])" % (NUM_TOKEN, NUM_TOKEN, UNIT_RE), re.I)),
]
_DEADLINE_PREFIX = re.compile(r"^(?:by|before|until|due|within|in|under)\b", re.I)


def _normalise_date(kind, m, quote):
    q = quote.lower()
    if kind == "iso":
        return "%s-%s-%s" % (m.group(1), m.group(2), m.group(3))
    if kind == "numeric":
        a, b, y = int(m.group(1)), int(m.group(2)), m.group(3)
        year = int(y) + (2000 if len(y) == 2 else 0)
        if a > 12 and b <= 12:
            return "%04d-%02d-%02d" % (year, b, a)
        if b > 12 and a <= 12:
            return "%04d-%02d-%02d" % (year, a, b)
        return "ambiguous:%s" % m.group(0)  # 03/04/2026 - day-first or month-first?
    if kind == "absolute":
        g = m.groups()
        if g[0] and g[0].isdigit():
            day, month, year = int(g[0]), _month_index(g[1]), g[2]
        else:
            month, day, year = _month_index(g[0]), int(g[1]), g[2]
        if not month or not 1 <= day <= 31:
            return None
        return ("%s-%02d-%02d" % (year, month, day)) if year else "--%02d-%02d" % (month, day)
    if kind == "month_year":
        month = _month_index(m.group(1))
        return "%s-%02d" % (m.group(2), month) if month else None
    if kind == "period_end":
        return re.sub(r"^(?:by\s+)?(?:the\s+)?", "", q).strip()
    if kind == "weekday":
        return _month_free_weekday(m.group(1))
    if kind == "relative":
        return re.sub(r"^by\s+", "", q).strip()
    if kind == "duration":
        low = parse_number(m.group(2))
        high = parse_number(m.group(3)) if m.group(3) else None
        unit = re.sub(r"s$", "", m.group(4).lower())
        if low is None:
            return None
        return "%s%s %s" % (low, ("-%s" % high) if high else "", unit)
    return None


def _month_free_weekday(token):
    t = token.lower()[:3]
    return {"mon": "monday", "tue": "tuesday", "wed": "wednesday", "thu": "thursday",
            "fri": "friday", "sat": "saturday", "sun": "sunday"}[t]


def find_dates(text):
    """Find dates and time frames.

    Returns dicts ``{quote, start, end, type, value, is_deadline}``. ``value`` is a
    normalised form (ISO date, weekday, relative phrase or '2 week'); dates that
    cannot be read unambiguously are flagged ``ambiguous:...`` rather than guessed.
    """
    found = []
    for kind, rx in _DATE_PATTERNS:
        for m in rx.finditer(text):
            quote = text[m.start():m.end()]
            value = _normalise_date(kind, m, quote)
            if value is None:
                continue
            if kind == "weekday" and re.fullmatch(r"(?:sat|sun|mon|wed|fri|thu|tue)", quote.lower().strip()) and quote[:1].islower():
                continue  # e.g. 'sun' / 'sat' as ordinary words
            is_deadline = bool(_DEADLINE_PREFIX.match(quote)) or kind in ("relative", "iso", "period_end", "absolute", "month_year", "numeric", "weekday")
            if kind == "duration":
                is_deadline = bool(m.group(1) and m.group(1).lower() in ("within", "in", "by", "under", "over"))
            found.append({"quote": quote, "start": m.start(), "end": m.end(), "type": kind, "value": value, "is_deadline": is_deadline})
    found.sort(key=lambda d: (d["start"], -(d["end"] - d["start"])))
    out, last_end = [], -1
    for d in found:
        if d["start"] < last_end:
            continue
        out.append(d)
        last_end = d["end"]
    return out


# -------------------------------------------------------------- numbers
def find_numbers(text):
    """Numbers written as digits, '2k' or words. Returns ``{quote,start,end,value}``."""
    out = []
    rx = re.compile(r"(?<![\w.#$\u20ac\u00a3\u20b9-])(\d[\d,]*(?:\.\d+)?)\s?([kKmM])?(?![\w])|(?<![\w-])(%s)(?![\w-])" % _NUM_WORD_RE, re.I)
    for m in rx.finditer(text):
        raw = m.group(1) or m.group(3)
        value = parse_number(raw)
        if value is None:
            continue
        suffix = (m.group(2) or "").lower()
        if suffix == "k":
            value *= 1000
        elif suffix == "m":
            value *= 1_000_000
        out.append({"quote": text[m.start():m.end()].rstrip(), "start": m.start(), "end": m.start() + len(text[m.start():m.end()].rstrip()), "value": value})
    return out


QUANTITY_UNITS = {
    "pages": "pages_screens", "page": "pages_screens", "screens": "pages_screens", "screen": "pages_screens",
    "sections": "pages_screens", "section": "pages_screens",
    "products": "deliverables", "product": "deliverables", "items": "deliverables", "categories": "deliverables",
    "posts": "deliverables", "articles": "deliverables", "videos": "deliverables", "logos": "deliverables",
    "concepts": "deliverables", "reels": "deliverables", "emails": "deliverables", "keywords": "deliverables",
    "banners": "deliverables", "designs": "deliverables", "images": "deliverables", "photos": "deliverables",
    "variations": "deliverables", "pieces": "deliverables", "logo": "deliverables", "video": "deliverables",
    "revisions": "acceptance_criteria", "revision": "acceptance_criteria", "rounds": "acceptance_criteria", "round": "acceptance_criteria",
    "languages": "technical_requirements", "users": "technical_requirements",
    "features": "features", "options": "features", "functions": "features",
}
_QTY_RE = re.compile(
    r"(?<![\w.$\u20ac\u00a3\u20b9-])(?P<num>%s|unlimited)(?:\s*(?:-|to)\s*(?:%s))?\s+(?:(?!(?:days?|weeks?|months?|hours?|the|a|an|to|of|and|for|in|by|with|on|at|is|are|will|per|usd|eur|gbp|inr|dollars?|euros?|pounds?|rupees?|bucks|each)\b)[\w'-]+\s+){0,2}?(?P<unit>%s)(?![\w-])"
    % (NUM_TOKEN, NUM_TOKEN, "|".join(sorted(QUANTITY_UNITS, key=len, reverse=True))), re.I)


def find_quantities(text):
    """Counted things: '5 pages', 'two rounds of revisions', '25 advanced features'."""
    out = []
    for m in _QTY_RE.finditer(text):
        num = m.group("num")
        value = "unlimited" if num.lower() == "unlimited" else parse_number(num)
        if value is None:
            continue
        unit = m.group("unit").lower()
        out.append({"quote": text[m.start():m.end()], "start": m.start(), "end": m.end(),
                    "value": value, "unit": unit, "category": QUANTITY_UNITS[unit]})
    return out


# --------------------------------------------------------------- budget
_CUR = r"(?:USD|US\$|AUD|CAD|EUR|GBP|INR|PKR|AED|NGN|Rs\.?|\$|\u20ac|\u00a3|\u20b9)"
_AMT = r"\d[\d,]*(?:\.\d+)?\s?(?:k|K|m|M|lakhs?|thousand|million)?(?![\w])"
_BUDGET_PATTERNS = [
    re.compile(r"(?<![\w])%s\s?%s(?:\s?(?:-|\u2013|to)\s?%s?%s)?" % (_CUR, _AMT, _CUR, _AMT), re.I),
    re.compile(r"(?<![\w$])%s(?:\s?(?:-|\u2013|to)\s?%s)?\s?(?:USD|dollars?|euros?|pounds?|rupees?|INR|EUR|GBP|bucks)(?![\w])" % (_AMT, _AMT), re.I),
    re.compile(r"(?<![\w])budget\s*(?:is|of|:|around|about|approximately|up to|under|max(?:imum)?|limit(?: is)?)?\s*(?:of\s+)?\d[\d,]*(?:\.\d+)?\s?[kKmM]?(?![\w])", re.I),
]
_BUDGET_CONTEXT = re.compile(r"\b(?:budget|pay|paying|price|cost|spend|afford|fee|rate|charge|quote|under|up to|upto|max|maximum|around|approximately|total|fixed|flat|worth)\b", re.I)
_CODES = {"$": "USD", "usd": "USD", "us$": "USD", "\u20ac": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR", "\u00a3": "GBP", "gbp": "GBP",
          "pound": "GBP", "pounds": "GBP", "\u20b9": "INR", "inr": "INR", "rs": "INR", "rs.": "INR", "rupee": "INR", "rupees": "INR",
          "aud": "AUD", "cad": "CAD", "pkr": "PKR", "aed": "AED", "ngn": "NGN", "dollar": "USD", "dollars": "USD", "bucks": "USD"}
_MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "lakh": 1e5, "lakhs": 1e5}


def _amounts(quote):
    vals = []
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s?(k|m|lakhs?|thousand|million)?(?![a-z])", quote, re.I):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        v *= _MULT.get((m.group(2) or "").lower(), 1)
        vals.append(int(v) if v == int(v) else v)
    return vals


def _currency(quote):
    for tok in re.findall(r"US\$|[$\u20ac\u00a3\u20b9]|[A-Za-z]+\.?", quote):
        code = _CODES.get(tok.lower())
        if code:
            return code
    return None


def find_budget(text, sentences=None):
    """Find explicit money amounts.

    ``context`` is True when the sentence also contains a budget/price word, in
    which case the amount can be treated as the stated budget. Otherwise the
    caller should treat the amount as unclear (we do not know what it refers to).
    """
    from .preprocess import split_sentences, sentence_at
    sentences = sentences if sentences is not None else split_sentences(text)
    found = []
    for rx in _BUDGET_PATTERNS:
        for m in rx.finditer(text):
            found.append((m.start(), m.end()))
    found.sort()
    merged = []
    for s, e in found:  # overlapping matches ('Budget 100' + '100 dollars') become one span
        if merged and s < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    out = []
    for s, e in merged:
        quote = text[s:e].rstrip(" ,")
        e = s + len(quote)
        sent = sentence_at(sentences, s)
        vals = _amounts(re.sub(r"^budget", "", quote, flags=re.I))
        if not vals:
            continue
        ctx = bool(sent and _BUDGET_CONTEXT.search(sent["text"])) or quote.lower().startswith("budget")
        out.append({"quote": quote, "start": s, "end": e, "min": min(vals), "max": max(vals),
                    "currency": _currency(re.sub(r"^budget", "", quote, flags=re.I)), "context": ctx})
    return out
