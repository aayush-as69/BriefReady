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
    parts = [p for p in re.split(r"[- ]+", t) if p and p != "and"]
    if not parts or len(parts) > 4 or not all(p in NUMBER_WORDS for p in parts):
        return None
    # "two hundred fifty-five": hundred multiplies what came before it; other words add.
    total, seen_hundred = 0, False
    for p in parts:
        if p == "hundred":
            if seen_hundred or total >= 100:
                return None
            total, seen_hundred = (total or 1) * 100, True
        else:
            total += NUMBER_WORDS[p]
    return total


def _month_index(token):
    t = token.lower().strip(".")
    for i, m in enumerate(MONTHS):
        if m.startswith(t[:3]):
            return i + 1
    return None


# ---------------------------------------------------------------- dates
_HOLIDAYS = (r"diwali|deepavali|holi|eid|ramadan|navratri|dussehra|ganesh chaturthi|raksha bandhan|rakhi|christmas|xmas|"
             r"new year(?:'s)?|easter|thanksgiving|black friday|cyber monday|chinese new year|lunar new year|hanukkah|"
             r"valentine'?s(?: day)?|mother'?s day|father'?s day|halloween")
_HI_UNITS = {"din": "day", "dino": "day", "dinon": "day", "hafte": "week", "hafta": "week", "hafton": "week",
             "mahina": "month", "mahine": "month", "mahino": "month", "mahinon": "month", "ghanta": "hour", "ghante": "hour"}
_DATE_PATTERNS = [
    ("iso", re.compile(r"(?<![\w/])(\d{4})-(\d{2})-(\d{2})(?![\w/])")),
    ("numeric", re.compile(r"(?<![\w/.-])(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})(?![\w/-])(?!\.\d)")),
    ("absolute", re.compile(r"(?<![\w-])(?:(?:by|before|until|on|due|from)\s+)?(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(%s)(?:\s*,?\s*(\d{4}))?(?![\w-])" % MONTH_RE, re.I)),
    ("absolute", re.compile(r"(?<![\w-])(?:(?:by|before|until|on|due|from)\s+)?(%s)\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*,?\s*(\d{4}))?(?![\w-])" % MONTH_RE, re.I)),
    ("month_year", re.compile(r"(?<![\w-])(?:(?:by|before|until|in|end of|early|mid|late)\s+)?(%s)\s+(\d{4})(?![\w-])" % MONTH_RE, re.I)),
    ("period_end", re.compile(r"(?<![\w-])(?:by\s+)?(?:the\s+)?(?:end|middle|start|beginning) of (?:the\s+)?(?:(%s)|week|month|quarter|year|day)(?![\w-])" % MONTH_RE, re.I)),
    ("weekday", re.compile(r"(?<![\w-])(?:(?:by|before|until|on|this|next|coming|every)\s+)?(%s)(?![\w-])" % WEEKDAY_RE, re.I)),
    ("quarter", re.compile(r"(?<![\w-])(?:(?:by|before|in|until|end of|during)\s+)?(?:the\s+)?(?:Q[1-4]|(?:first|second|third|fourth|1st|2nd|3rd|4th) quarter)(?:\s+(?:of\s+)?(\d{4}))?(?![\w-])", re.I)),
    ("holiday", re.compile(r"(?<![\w-])(?:by|before|until|for|ahead of|in time for)\s+(?:the\s+)?(?:%s)(?:\s+(\d{4}))?(?![\w-])" % _HOLIDAYS, re.I)),
    # Hinglish: "Diwali se pehle" (before Diwali), "Holi tak" (by Holi), "Eid ke liye" (for Eid)
    ("holiday", re.compile(r"(?<![\w-])(?:%s)(?:\s+(\d{4}))?\s+(?:se\s+(?:pehle|pahle|pehele|phle)|ke\s+(?:pehle|pahle|pehele|phle)|tak|ke\s+liye)(?![\w-])" % _HOLIDAYS, re.I)),
    ("relative", re.compile(r"(?<![\w-])(?:by\s+)?(?:today|tonight|tomorrow|day after tomorrow|next week|this week|next month|this month|next quarter|this weekend|next weekend|over the weekend|eod|end of day|first thing tomorrow)(?![\w-])", re.I)),
    # Hinglish durations: "10 din mein" (within 10 days), "2-3 hafte mein", "1 mahine ke andar"
    ("duration_hi", re.compile(r"(?<![\w-])(\d{1,3})(?:\s*(?:-|to)\s*(\d{1,3}))?\s+(%s)\s+(?:mein|me|mai|ke\s+andar|tak)(?![\w-])" % "|".join(_HI_UNITS), re.I)),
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
    if kind in ("quarter", "holiday"):
        q = re.sub(r"\s+(?:se|ke)\s+(?:pehle|pahle|pehele|phle)$|\s+tak$|\s+ke\s+liye$", "", q)
        return re.sub(r"^(?:by|before|in|until|end of|during|for|ahead of|in time for)\s+(?:the\s+)?", "", q).strip()
    if kind == "duration_hi":
        unit = _HI_UNITS[m.group(3).lower()]
        return "%s%s %s" % (int(m.group(1)), ("-%s" % int(m.group(2))) if m.group(2) else "", unit)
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
            is_deadline = bool(_DEADLINE_PREFIX.match(quote)) or kind in ("relative", "iso", "period_end", "absolute", "month_year", "numeric", "weekday", "quarter", "holiday")
            if kind == "duration":
                is_deadline = bool(m.group(1) and m.group(1).lower() in ("within", "in", "by", "under", "over"))
            if kind == "duration_hi":
                kind, is_deadline = "duration", True  # "mein" / "ke andar" / "tak" all bound the delivery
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
    r"(?<![\w.$\u20ac\u00a3\u20b9\u2013\u2014-])(?P<num>%s|unlimited)(?:\s*(?:-|\u2013|\u2014|to)\s*(?P<num2>%s))?(?:-(?=(?:%s)(?![\w-]))|\s+(?:(?!(?:days?|weeks?|months?|hours?|the|a|an|to|of|and|for|in|by|with|on|at|is|are|will|per|usd|eur|gbp|inr|dollars?|euros?|pounds?|rupees?|bucks|each)\b)[\w'-]+\s+){0,2}?)(?P<unit>%s)(?![\w-])"
    % (NUM_TOKEN, NUM_TOKEN, "|".join(sorted(QUANTITY_UNITS, key=len, reverse=True)), "|".join(sorted(QUANTITY_UNITS, key=len, reverse=True))), re.I)


def find_quantities(text):
    """Counted things: '5 pages', 'two rounds of revisions', '25 advanced features'."""
    out = []
    for m in _QTY_RE.finditer(text):
        num = m.group("num")
        value = "unlimited" if num.lower() == "unlimited" else parse_number(num)
        if value is None:
            continue
        unit = m.group("unit").lower()
        high = parse_number(m.group("num2")) if m.group("num2") else None
        out.append({"quote": text[m.start():m.end()], "start": m.start(), "end": m.end(),
                    "value": value, "max": high, "unit": unit, "category": QUANTITY_UNITS[unit]})
    return out


# --------------------------------------------------------------- budget
_CUR = r"(?:USD|US\$|AUD|CAD|EUR|GBP|INR|PKR|AED|NGN|Rs\.?|\$|\u20ac|\u00a3|\u20b9)"
_AMT = r"\d[\d,]*(?:\.\d+)?\s?(?:k|K|m|M|lakhs?|crores?|thousand|million|hazaa?r|hajaa?r)?(?![\w])"
_INDIAN_UNIT = r"(?:lakhs?|lacs?|crores?)"
_BUDGET_PATTERNS = [
    re.compile(r"(?<![\w])%s\s?%s(?:\s?(?:-|\u2013|to)\s?%s?%s)?" % (_CUR, _AMT, _CUR, _AMT), re.I),
    re.compile(r"(?<![\w$])%s(?:\s?(?:-|\u2013|to)\s?%s)?\s?(?:USD|dollars?|euros?|pounds?|rupees?|rupaye|rupay|rupiye|rupiya|INR|EUR|GBP|bucks)(?![\w])" % (_AMT, _AMT), re.I),
    re.compile(r"(?<![\w])budget\s*(?:is|of|:|around|about|approximately|up to|under|max(?:imum)?|limit(?: is)?)?\s*(?:of\s+)?\d[\d,]*(?:\.\d+)?\s?(?:[kKmM]|thousand|million|hazaa?r|hajaa?r)?(?![\w])", re.I),
    # "1-2 lakhs", "5 crore", "between 1 and 2 lakhs": units that only ever mean money.
    re.compile(r"(?<![\w$])(?:between\s+)?\d[\d,]*(?:\.\d+)?(?:\s?(?:-|\u2013|to|and)\s?\d[\d,]*(?:\.\d+)?)?\s?%s(?![\w])" % _INDIAN_UNIT, re.I),
    # "I can pay 800", "we can spend up to 2k": a money verb right before a bare number
    re.compile(r"(?:(?<=\bpay\s)|(?<=\bspend\s)|(?<=\bafford\s)|(?<=\boffer\s))\d[\d,]*(?:\.\d+)?\s?[kKmM]?(?![\w%])", re.I),
    # "between $1,000 and $2,000" / "between 1k and 2k" (kept only with budget context, see find_budget)
    re.compile(r"(?<![\w])between\s+%s?\s?\d[\d,]*(?:\.\d+)?\s?[kKmM]?\s+and\s+%s?\s?\d[\d,]*(?:\.\d+)?\s?[kKmM]?(?![\w])" % (_CUR, _CUR), re.I),
]
_NEEDS_CONTEXT = len(_BUDGET_PATTERNS) - 1  # index of the bare "between X and Y" pattern
_BUDGET_CONTEXT = re.compile(r"\b(?:budget|pay|paying|price|cost|spend|afford|fee|rate|charge|quote|under|up to|upto|max|maximum|around|approximately|total|fixed|flat|worth|"
                             r"kharcha|kharch|daam|paisa|paise|lagbhag|takriban)\b", re.I)
_CODES = {"$": "USD", "usd": "USD", "us$": "USD", "\u20ac": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR", "\u00a3": "GBP", "gbp": "GBP",
          "pound": "GBP", "pounds": "GBP", "\u20b9": "INR", "inr": "INR", "rs": "INR", "rs.": "INR", "rupee": "INR", "rupees": "INR",
          "rupaye": "INR", "rupay": "INR", "rupiye": "INR", "rupiya": "INR",
          "aud": "AUD", "cad": "CAD", "pkr": "PKR", "aed": "AED", "ngn": "NGN", "dollar": "USD", "dollars": "USD", "bucks": "USD"}
_MULT = {"k": 1e3, "thousand": 1e3, "hazar": 1e3, "hazaar": 1e3, "hajar": 1e3, "hajaar": 1e3, "m": 1e6, "million": 1e6, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
         "crore": 1e7, "crores": 1e7}


def _amounts(quote):
    raw = []
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s?(k|m|lakhs?|lacs?|crores?|thousand|million|hazaa?r|hajaa?r)?(?![a-z])", quote, re.I):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        raw.append([v, _MULT.get((m.group(2) or "").lower())])
    # "1 and 2 lakhs" / "2-3k": a unit written once applies to the whole range.
    if len(raw) == 2 and raw[1][1] and not raw[0][1] and raw[0][0] <= raw[1][0]:
        raw[0][1] = raw[1][1]
    vals = []
    for v, mult in raw:
        v *= mult or 1
        if not 0 <= v < 1e15:  # "99999...9" or inf: not a budget anyone wrote on purpose
            continue
        vals.append(int(v) if v == int(v) else v)
    return vals


def _currency(quote):
    for tok in re.findall(r"US\$|[$\u20ac\u00a3\u20b9]|[A-Za-z]+\.?", quote):
        code = _CODES.get(tok.lower())
        if code:
            return code
    return None


# ------------------------------------------------ answer-back signals
# Explicit negative answers ("no budget limit", "no deadline") are statements
# the client made, not absences of information. Each pattern is deliberately
# narrow: it must name both the decision area and a negative form.
_NEGATIVE_PATTERNS = [
    ("budget", r"(?<![\w-])no\s+(?:fixed|set|specific|particular|strict|hard)?\s*budget\s+(?:limit|cap|ceiling|constraint|restriction)(?![\w-])"),
    ("budget", r"(?<![\w-])(?:the\s+)?budget\s+is\s+(?:flexible|open|unlimited|not\s+fixed|not\s+set)(?![\w-])"),
    ("budget", r"(?<![\w-])no\s+limit\s+on\s+(?:the\s+)?budget(?![\w-])"),
    ("budget", r"(?<![\w-])money\s+is\s+no\s+object(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])no\s+(?:specific\s+|fixed\s+|set\s+|hard\s+|strict\s+|particular\s+|real\s+)?(?:deadline|due\s+date|timeline|delivery\s+date|date\s+in\s+mind)(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])no\s+rush(?:\s+at\s+all)?(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])not\s+(?:in\s+a\s+|in\s+any\s+)?rush(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])(?:the\s+)?deadline\s+is\s+(?:flexible|open|not\s+fixed|not\s+set)(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])flexible\s+(?:on|with)\s+(?:the\s+)?(?:deadline|timeline|date|schedule)(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])whenever\s+(?:works|is\s+fine|you\s+can|you(?:'re|\u2019re|\s+are)\s+ready)(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])no\s+time\s+(?:limit|constraint|pressure)(?![\w-])"),
    ("design_branding", r"(?<![\w-])no\s+(?:(?:specific|particular|real|existing)\s+)?(?:design|brand|colour|color|style)\s+(?:preferences?|guidelines?)(?![\w-])"),
    ("design_branding", r"(?<![\w-])no\s+(?:existing\s+)?brand\s+(?:guidelines?|identity)(?![\w-])"),
    ("design_branding", r"(?<![\w-])(?:we|i)\s+(?:do\s+not|don't|don\u2019t)\s+have\s+(?:any\s+)?(?:brand\s+guidelines?|brand\s+identity|design\s+preferences?|existing\s+logo)(?![\w-])"),
    ("features", r"(?<![\w-])no\s+(?:specific\s+|particular\s+|extra\s+|additional\s+|special\s+)?(?:features?|functionality|functions?)(?![\w-])"),
    ("content_ownership", r"(?<![\w-])(?:we|i)\s+(?:do\s+not|don't|don\u2019t)\s+have\s+(?:any\s+)?(?:content|copy|images?|photos?|brand\s+assets?|footage)(?![\w-])"),
    ("technical_requirements", r"(?<![\w-])no\s+(?:specific\s+|particular\s+|special\s+)?(?:technical\s+)?(?:requirements?|stack|technology)(?:\s+preferences?)?(?![\w-])"),
    ("technical_requirements", r"(?<![\w-])no\s+(?:technology|tech)\s+preference(?![\w-])"),
    ("platform_deployment", r"(?<![\w-])no\s+(?:specific\s+|particular\s+)?(?:platform|hosting|domain)\s+(?:preferences?|requirements?)(?![\w-])"),
    ("integrations", r"(?<![\w-])no\s+(?:specific\s+|particular\s+|external\s+|outside\s+|third[- ]party\s+)?(?:integrations?|external\s+services|third[- ]party\s+services)(?:\s+(?:is|are)\s+(?:required|needed|necessary))?(?![\w-])"),
    ("technical_requirements", r"(?<![\w-])(?:no|(?:we|i)\s+(?:do\s+not|don't|don\u2019t)\s+have\s+(?:an?|any))\s+existing\s+(?:system|software|website|site|app|application|platform|database)s?(?![\w-])"),
    ("dependencies", r"(?<![\w-])no\s+(?:third[- ]party\s+)?dependencies(?![\w-])"),
    ("acceptance_criteria", r"(?<![\w-])no\s+(?:specific\s+)?(?:acceptance\s+criteria|revisions?|revision\s+rounds?)(?![\w-])"),
    # Hinglish: "koi jaldi nahi hai" (no rush), "koi deadline nahi", "budget flexible hai", "budget ki koi limit nahi"
    ("deadline_milestones", r"(?<![\w-])(?:koi\s+)?(?:jaldi|jaldbazi|rush|hurry)\s+(?:nahi|nahin|nai)(?:\s+hai)?(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])koi\s+(?:fixed\s+|specific\s+|pakki\s+)?(?:deadline|date)\s+(?:nahi|nahin|nai)(?:\s+hai)?(?![\w-])"),
    ("deadline_milestones", r"(?<![\w-])deadline\s+(?:flexible|fix\s+(?:nahi|nahin)|fixed\s+(?:nahi|nahin))(?:\s+hai)?(?![\w-])"),
    ("budget", r"(?<![\w-])budget\s+(?:flexible|fix\s+(?:nahi|nahin)|fixed\s+(?:nahi|nahin))(?:\s+hai)?(?![\w-])"),
    ("budget", r"(?<![\w-])budget\s+(?:ki|ka)\s+(?:koi\s+)?(?:limit|tension|chinta|problem)\s+(?:nahi|nahin|nai)(?:\s+hai)?(?![\w-])"),
]
_NEGATIVE_RX = [(cat, re.compile(src, re.I)) for cat, src in _NEGATIVE_PATTERNS]

_RETRACT_CUE = re.compile(
    r"(?<![\w-])(?:please\s+)?(?:ignore|disregard|forget|scratch|drop|cancel|remove|retract|withdraw|strike)\b", re.I)
_RETRACT_STATE = re.compile(
    r"(?<![\w-])(?:(?:the|my|our|that|this)\s+)?(?P<target>[^.;!?\n]{1,80}?)\s+"
    r"(?:no\s+longer\s+(?:applies|matters|relevant)|does(?:n't|n\u2019t| not)\s+apply|"
    r"is\s+(?:cancelled|canceled|withdrawn|retracted|off))(?![\w-])", re.I)

# "We no longer need the mobile app" / "we don't need the login any more": withdraws an earlier request.
# A plain "we do not need X" is an exclusion, handled by the answer-back loop, not a retraction.
_RETRACT_NEED = re.compile(
    r"(?<![\w-])(?:we|i)\s+(?:no\s+longer\s+(?:need|want|require)|(?:do\s+not|don't|don\u2019t)\s+(?:need|want|require)"
    r"(?=[^.;!?\n]{1,80}?\s+any\s*more\b))\s+(?:(?:the|a|an|that|this|our|my)\s+)?"
    r"(?P<target>[^.;!?\n]{1,80}?)(?=\s+any\s*more\b|\s*[.;!?\n]|\s*$)", re.I)

_CORRECTION_RX = re.compile(
    r"(?<![\w-])(?:actually|in\s+fact|correction|correct|to\s+correct|i\s+(?:meant|mean)|rather\s+than|"
    r"instead(?:\s+of)?|changed?\s+(?:my|our)\s+minds?|incorrect|change\s+(?:the|my|our|it)|update\s+(?:the|my|our|it)|"
    r"revis(?:e|ed)\s+(?:the|my|our|it)|move\s+(?:the|my|our|it)|make\s+it|sorry|my\s+mistake|"
    r"mistake|wrong|no\s+longer)(?![\w-])", re.I)


def find_negative_answers(text):
    """Find explicit negative answers such as "no budget limit" or "no deadline".

    Returns ``{quote, start, end, category}`` dicts with exact offsets. Overlapping
    matches for the same category keep the longest span; matches for different
    categories are kept separately so the caller can decide.
    """
    found, seen = [], set()
    for cat, rx in _NEGATIVE_RX:
        for m in rx.finditer(text):
            key = (cat, m.start(), m.end())
            if key in seen:
                continue
            seen.add(key)
            found.append({"quote": text[m.start():m.end()], "start": m.start(), "end": m.end(), "category": cat})
    found.sort(key=lambda r: (r["start"], -(r["end"] - r["start"])))
    out, last = [], {}
    for r in found:
        prev = last.get(r["category"])
        if prev and r["start"] < prev["end"]:
            if (r["end"] - r["start"]) > (prev["end"] - prev["start"]):
                out[out.index(prev)] = r
                last[r["category"]] = r
            continue
        out.append(r)
        last[r["category"]] = r
    return sorted(out, key=lambda r: r["start"])


def find_retractions(text):
    """Find retractions such as "ignore the deadline I mentioned".

    Returns ``{quote, start, end, target, target_start, target_end}``. The quote
    is always an exact slice of ``text``; ``target`` identifies what the client
    wants withdrawn so the caller can match it to an existing item.
    """
    out, spans = [], []
    from .preprocess import clause_end

    def add(start, end, target_start, target_end):
        if any(start < e and s < end for s, e in spans):
            return
        spans.append((start, end))
        out.append({"quote": text[start:end], "start": start, "end": end,
                    "target": text[target_start:target_end].strip(),
                    "target_start": target_start, "target_end": target_end})

    for m in _RETRACT_CUE.finditer(text):
        before = text[max(0, m.start() - 20):m.start()].lower()
        if re.search(r"(?:don'?t|do\s+not|never)\s*$", before):
            continue  # "don't forget the deadline" is a reminder, not a retraction
        end = clause_end(text, m.end(), 90)
        target_start = m.end()
        while target_start < end and text[target_start].isspace():
            target_start += 1
        lead = re.match(r"(?:the|my|our|that|this|any|previous|earlier|last|whole)\s+", text[target_start:end], re.I)
        if lead:
            target_start += lead.end()
        if target_start < end:
            add(m.start(), end, target_start, end)
    for m in _RETRACT_NEED.finditer(text):
        add(m.start(), m.end(), m.start("target"), m.end("target"))
    for m in _RETRACT_STATE.finditer(text):
        add(m.start(), m.end(), m.start("target"), m.end("target"))
    return sorted(out, key=lambda r: r["start"])


def find_correction_cues(text):
    """Return spans of phrases that signal the client is correcting something."""
    return [{"start": m.start(), "end": m.end(), "quote": text[m.start():m.end()]} for m in _CORRECTION_RX.finditer(text)]


def is_old_value(text, start, end):
    """Does the span look like the *old* value in a correction?

    Handles "not $500", "instead of May 10" and "from May 10 to May 20".
    """
    span = text[start:end].lower()
    if span.startswith("from ") and re.search(r"\bto\b", text[end:end + 40], re.I):
        return True
    prefix = text[max(0, start - 24):start].lower()
    if re.search(r"(?:not|instead\s+of|rather\s+than|no\s+longer|isn'?t|wasn'?t|aren'?t|weren'?t)\s*$", prefix):
        return True
    if re.search(r"\bfrom\s*$", prefix) and re.search(r"\bto\b", text[end:end + 30], re.I):
        return True
    return False


def find_budget(text, sentences=None):
    """Find explicit money amounts.

    ``context`` is True when the sentence also contains a budget/price word, in
    which case the amount can be treated as the stated budget. Otherwise the
    caller should treat the amount as unclear (we do not know what it refers to).
    """
    from .preprocess import split_sentences, sentence_at
    sentences = sentences if sentences is not None else split_sentences(text)
    found = []
    for idx, rx in enumerate(_BUDGET_PATTERNS):
        for m in rx.finditer(text):
            if idx == _NEEDS_CONTEXT:
                sent = sentence_at(sentences, m.start())
                # "between 2 and 3" needs a budget word nearby; "between £300 and £500" names money itself.
                if not (sent and _BUDGET_CONTEXT.search(sent["text"])) and not _currency(m.group(0)):
                    continue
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
