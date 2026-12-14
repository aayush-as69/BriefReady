"""Deterministic rules engine.

``extract_items`` finds Confirmed and Unclear items, each carrying an exact quote
(a verbatim slice of the input) and offsets. ``detect_missing`` compares the
result against the decision taxonomy. Nothing here is inferred from outside the
text: if a phrase cannot be quoted, it is not reported as Confirmed.
"""
import re

from . import extract, interpret, lexicon, taxonomy
from .preprocess import clause_end, detect_contacts, sentence_at, split_sentences

_WRAP = r"(?<![\w-])(?:%s)(?![\w-])"
_STOP_BETWEEN = {"days", "day", "weeks", "week", "months", "month", "hours", "the", "a", "an", "to", "of", "and",
                 "for", "in", "by", "with", "on", "at", "is", "are", "will", "or", "per", "usd", "eur", "gbp", "inr", "dollars",
                 "euros", "pounds", "rupees", "each"}

DELIVERABLE_TYPES = [
    ("ecommerce", r"e-?commerce(?:\s+(?:web)?(?:site|store|shop|platform|app|solution))?|online\s+(?:store|shop|marketplace)|web\s?shop|(?:shopify|woocommerce|wix|magento|bigcommerce)\s+(?:store|shop)|marketplace"),
    ("mobile_app", r"(?:mobile|android|ios|iphone|ipad|cross[- ]platform|native)\s+app(?:lication)?s?"),
    ("web_app", r"web[- ]?(?:based\s+)?app(?:lication)?s?|saas|crm|portal|intranet|extranet"),
    ("app", r"app(?:lication)?s?|software|platform"),
    ("website", r"web\s?sites?|web\s?pages?|landing\s+pages?|one[- ]pager|portfolio\s+(?:web)?site|online\s+presence|blog\s+(?:web)?site|site"),
    ("logo", r"logos?|brand(?:ing)?\s+(?:identity|kit|package)|brand\s+guidelines|business\s+cards?|letterheads?|wordmark"),
    ("design", r"posters?|flyers?|brochures?|banners?|infographics?|mock-?ups?|wireframes?|ui/ux(?:\s+design)?|ui\s+design|ux\s+design|presentations?|pitch\s+decks?|slide\s+decks?|packaging|thumbnails?|social\s+media\s+graphics?|illustrations?|icons?|menu\s+design|invitations?|branding"),
    ("video", r"videos?|reels?|youtube\s+shorts?|tiktoks?|trailers?|promos?|explainers?|motion\s+graphics|footage|montage"),
    ("seo", r"seo|search\s+engine\s+optimi[sz]ation|keyword\s+research|link\s+building|backlinks?"),
    ("content", r"blog\s+posts?|articles?|copywriting|copy|captions?|newsletters?|social\s+media\s+(?:posts?|content|calendar|management)|content|product\s+descriptions?|scripts?|e-?books?|white\s?papers?|case\s+studies|press\s+releases?|website\s+copy|posts?"),
]
_DELIV_RX = [(t, re.compile(_WRAP % src, re.I)) for t, src in DELIVERABLE_TYPES]
_REQUEST_VERBS = re.compile(
    r"\b(?:build|create|design|develop|make|need|needs|want|wants|looking|require|requires|edit|write|produce|set up|setup|launch|"
    r"redesign|revamp|do|work on|deliver|prepare|craft|get|order|help|improve|optimi[sz]e|fix|update|manage|run|shoot|film|record|"
    r"cut|animate|translate|migrate|wanted|needed|required|can you|could you|please|would like|interested in|hire|hiring|"
    r"chahiye|chaiye|chahie|banana|banwana|banwani|banwane|bana|banao|banaiye|banwa|karwana|chahte|chahta|chahti|zarurat|zaroorat)\b", re.I)
_PROVIDER_BEFORE = re.compile(
    r"(?:provide|supply|send|share|have|has|own|give|upload|attach|existing|current|old|already|my own|our own|got|access to|access|paas)\W+(?:\w+\W+){0,3}$", re.I)
_QTY_BEFORE = re.compile(r"(%s)\s+((?:[\w'-]+\s+){0,2})$" % extract.NUM_TOKEN, re.I)

_FEATURES = (r"log[- ]?in|sign[- ]?(?:up|in)|user accounts?|customer accounts?|registration|authentication|member(?:s)? area|"
             r"payments?|payment gateway|checkout|shopping cart|cart|wish ?list|coupons?|discount codes?|product search|"
             r"search(?: bar| function(?:ality)?)?|filters?|admin (?:panel|dashboard|area)|dashboard|content management|"
             r"contact form|booking(?: system)?|appointments?|reservations?|calendar|blog|newsletter(?: signup)?|email subscription|"
             r"chat ?bot|live chat|chat widget|(?:push )?notifications?|reviews?|ratings?|testimonials|gallery|google maps?|"
             r"multi[- ]?language|multilingual|dark mode|analytics|invoic(?:e|es|ing)|subscriptions?|memberships?|file uploads?|"
             r"comments|social (?:media )?(?:sharing|links|login)|share buttons|favou?rites|messaging|order tracking|"
             r"inventory(?: management)?|video player|faq|reporting|animations?|parallax|online order(?:ing)?(?: (?:facility|system|feature))?")
_FEATURE_RX = re.compile(_WRAP % _FEATURES, re.I)
_CONNECT = re.compile(r"(?<![\w-])(?:connect(?:s|ed|ing)?|integrat(?:e|es|ed|ing|ion)|sync(?:s|ed|ing|hroni[sz]e)?|link(?:s|ed)?|hook(?:s|ed)? (?:up|into)|plug(?:s|ged)? into|pull(?:s|ing)? (?:data )?from|import(?:s|ing)? from|export(?:s|ing)? to|talk(?:s)? to|work(?:s)? with|feed(?:s)? into)\b[^.!?\n]*$", re.I)
_EXISTING_SYSTEM = re.compile(
    r"(?<![\w-])(?:our|my|their|the|an?)\s+(?:existing|current|old|legacy|in-house)\s+(?:[\w-]+\s+){0,2}?"
    r"(?:system|software|platform|database|erp|crm|pos|point of sale|tool|app|api)(?![\w-])", re.I)

_TECH = [
    ("platform_deployment", r"wordpress|woocommerce|shopify|wix|squarespace|webflow|magento|bigcommerce|drupal|joomla|ios|android|ipad|iphone|windows|macos|linux|app store|play store|google play|hosting|domain(?: name)?|vercel|netlify|heroku|aws|azure|google cloud|digitalocean|youtube|tiktok|instagram|facebook|linkedin|twitter"),
    ("technical_requirements", r"react(?: native)?|next\.?js|vue(?:\.js)?|angular|svelte|flutter|swift(?:ui)?|kotlin|django|flask|node\.?js|laravel|php|python|javascript|typescript|ruby on rails|\.net|html5?|css3?|tailwind|bootstrap|firebase|supabase|mongodb|mysql|postgres(?:ql)?|rest api|graphql|api|ssl|https|wcag(?: ?\d(?:\.\d)?)?(?: ?(?:aaa|aa))?|gdpr|responsive(?: design| layout)?|mobile[- ]responsive|cms|figma|adobe xd|sketch|photoshop|illustrator|premiere(?: pro)?|after effects|final cut(?: pro)?|davinci resolve|canva|capcut|png|svg|jpe?g|pdf|eps|mp4|mov|mp3|wav|gif|psd|1080p|720p|4k|9:16|16:9|\d+[- ]?(?:seconds?|secs?|minutes?|mins?)(?:[- ]long)?|\d[\d,]*\s+words?|english|spanish|french|german|hindi|arabic|urdu|portuguese|italian|chinese|japanese"),
    ("integrations", r"stripe|paypal|razorpay|square|klarna|apple pay|google pay|paytm|mailchimp|hubspot|salesforce|zapier|google analytics|ga4|google tag manager|twilio|sendgrid|slack|zoom|calendly|quickbooks|whatsapp|google ads|facebook ads|search console|semrush|ahrefs|zendesk|intercom"),
]
_TECH_RX = [(cat, re.compile(_WRAP % src, re.I)) for cat, src in _TECH]
_SOCIAL = {"youtube", "tiktok", "instagram", "facebook", "linkedin", "twitter"}

_PAGE_NAMES = (r"home|about(?: us)?|contact(?: us)?|services|pricing|blog|faq|shop|gallery|portfolio|team|testimonials|"
               r"products|menu|booking|checkout|cart|login|dashboard|profile|settings|search|careers|news|events|privacy policy")
_PAGE_NAME_RX = re.compile(_WRAP % _PAGE_NAMES, re.I)
_PAGE_LIST_BEFORE = re.compile(r"(?<![\w-])(?:%s)(?:\s*(?:,|and|&)\s*(?:%s))+\s+(?:pages?|screens?)(?![\w-])" % (_PAGE_NAMES, _PAGE_NAMES), re.I)
_PAGE_LIST_AFTER = re.compile(r"(?<![\w-])(?:pages?|screens?)(?:\s+chahiye)?(?:\s+for\s+(?:the|my|our)\s+\w+)?\s*(?:like|such as|including|:)\s*(?P<names>(?:%s)(?:\s*(?:,|and|aur|&)\s*(?:%s))*)(?![\w-])" % (_PAGE_NAMES, _PAGE_NAMES), re.I)
_NEGATION = re.compile(r"(?<![\w-])(?:no|without|not|never|don'?t need|do not need|bina)\s+(?:(?:a|an|any|the|online|user)\s+)?$", re.I)
# Hinglish puts the negation after the thing: "online payment nahi chahiye", "login ki zarurat nahi hai".
_NEG_AFTER = re.compile(
    r"\s+(?:(?:option|feature|system|section|wala|waala|wali|waali|ka|ki|ke)\s+)?(?:"
    r"(?:koi\s+)?(?:zarurat|zaroorat|jarurat|need)\s+(?:nahi|nahin|nai)(?:\s+hai)?|"
    r"(?:nahi|nahin|nai)\s+(?:chahiye|chaiye|chahie|hona\s+chahiye|chahte|chahta|chahti|chahenge|dalna|lagana|rakhna)|"
    r"mat\s+(?:dalna|lagana|rakhna|banana|dalo|lagao|rakho))(?![\w-])", re.I)
# English "don't need a mobile app" in front of a deliverable (bare "no" is left alone: "no website yet").
_DELIV_NEGATION = re.compile(r"(?<![\w-])(?:don'?t|do\s+not|doesn'?t|does\s+not)\s+need\s+(?:(?:a|an|any|the)\s+)?$", re.I)
_REQ_HI = re.compile(
    r"(?<![\w-])(?:(?:hona|honi|hone|karna|chalna|dikhna|aana|milna)\s+)?(?:chahiye|chaiye|chahie)(?![\w-])"
    r"|(?<![\w-])(?:zaruri|zaroori|jaruri)\s+hai(?![\w-])", re.I)
_NAMED_PAGE_RX = re.compile(r"(?<![\w-])(?:%s)\s+(?:page|screen)s?(?![\w-])" % _PAGE_NAMES, re.I)

_LIST_TRIGGER = re.compile(
    r"(?<![\w-])(?:including|includes?|features?\s*:|features? (?:like|such as)|should (?:have|include)|must (?:have|include)|"
    r"needs? to (?:have|include)|functionality (?:like|such as|for))\s*:?", re.I)
_BULLET = re.compile(r"[ \t]*(?:[-*\u2022\u25cf]+|\d{1,2}[.)])[ \t]+")
_SPLIT_LIST = re.compile(r"\s*(?:,|;|\band\b|\baur\b|&|\+|/)\s*", re.I)

_CONTENT_NOUNS = re.compile(
    r"\b(?:content|text|copy|copywriting|images?|photos?|pictures?|footage|videos?|logo|brand|assets?|script|descriptions?|"
    r"photography|graphics|music|voiceover|articles?|written|writing|product (?:data|info))\b", re.I)
_ASSET_NOUNS = re.compile(
    r"\b(?:content|text|copy|images?|photos?|pictures?|footage|videos?|logo|brand|assets?|guidelines|colou?rs?|script|descriptions?|"
    r"hosting|domain|website|site|accounts?|files?|designs?|samples?|data|products?|list|photography|music|voiceover|credentials|"
    r"access|budget|materials?|wireframes?|mock-?ups?|templates?)\b", re.I)
_RESP_RX = re.compile(
    r"(?<![\w-])(?:(?:(?:i|we|you|client|the client|they|my team|our team)(?:'ll|\u2019ll| will| shall| can| should| must| have to| need to| are going to| am going to)\s+(?:also\s+|then\s+)?"
    r"(?:provide|supply|send|share|give|write|handle|manage|host|review|approve|prepare|upload|deliver|take care of|be responsible for|create|shoot|record|take|set up|source|own|supervise|cover)\b)"
    r"|(?:(?:i|we)\s+(?:already\s+)?(?:have|got|own)\b)"
    r"|(?:(?:[\w'-]+\s+){1,4}(?:will be |is |are |to be )?(?:provided|supplied|written|handled|hosted|approved|reviewed|paid|shot|recorded) by (?:me|us|you|the client|client)\b))",
    re.I)
_DEP_RX = re.compile(
    r"(?<![\w-])(?:after|once|until|depends? on|dependent on|depending on|subject to|provided that|as long as|waiting (?:for|on)|waiting until|pending)\s+", re.I)
_OBJ_RX = re.compile(
    r"(?<![\w-])(?:so that|so we can|so i can|in order to|goal is(?: to)?|aim is(?: to)?|objective is(?: to)?|purpose is(?: to)?|"
    r"want(?:s)? to (?:sell|promote|showcase|attract|increase|generate|launch|grow|reach|rank|educate|inform|collect|accept|take|book|market|advertise|present|display|share)|"
    r"to (?:sell|promote|showcase|attract|increase|generate|launch|grow|reach|educate|inform|collect|accept|take|book|market|advertise|present|display|represent|help|allow|let|enable))(?![\w-])", re.I)
_CONTEXT_RX = re.compile(
    r"(?<![\w-])for (?:my|our|a|the)\s+(?:[\w'-]+\s+){0,3}?(?:business|company|startup|shop|store|bakery|caf[e\u00e9]|restaurant|clinic|agency|brand|channel|podcast|salon|gym|school|studio|firm|practice|nonprofit|charity|organi[sz]ation|team|event|wedding|product launch|launch|course|app)(?![\w-])(?!\s+cards?\b)", re.I)
_REQ_RX = re.compile(r"(?<![\w-])(?:must|has to|have to|needs? to|should|required to|is required|mandatory|make sure|ensure)(?![\w-])", re.I)
_ACCEPT = [
    re.compile(r"(?<![\w-])(?:acceptance criteria|accepted when|approved when|will be accepted|sign[- ]?off)", re.I),
    re.compile(r"(?<![\w-])load(?:s|ing)?\s+(?:in|under|within|in under)\s+\d+\s*(?:s|sec|seconds?|ms)(?![\w-])", re.I),
    re.compile(r"(?<![\w-])(?:work|works|working|tested|compatible)\s+(?:on|in|with)\s+(?:all\s+)?(?:major\s+)?(?:browsers|chrome|safari|firefox|edge|devices)(?![\w-])", re.I),
]
_DONE = re.compile(
    r"(?<![\w-])(?:source files?|source code|editable files?|project files?|working files?|raw files?|hand[- ]?over|documentation|"
    r"training session|walkthrough|final files|go[- ]live|(?:done|complete|finished) when|considered (?:done|complete|finished))(?![\w-])", re.I)
_COLOUR = re.compile(
    r"(?<![\w-])(?:(?:light|dark|navy|sky|royal|baby|forest|pastel|neon|deep|bright|pale|hot|burnt|dusty)[- ])?"
    r"(?:blue|red|green|yellow|orange|purple|violet|pink|black|white|grey|gray|gold|golden|silver|brown|beige|teal|turquoise|maroon|navy|burgundy|magenta|cyan|coral|olive|lavender|mint)(?![\w-])|#[0-9a-fA-F]{6}\b", re.I)
_FONT = re.compile(r"\b(?:Helvetica|Arial|Roboto|Montserrat|Open Sans|Poppins|Lato|Times New Roman|Georgia|Garamond|Futura|Playfair Display|Calibri)\b")
_STYLE = re.compile(
    r"(?<![\w-])(?:flat design|material design|vintage|retro|hand[- ]drawn|monochrome|black and white|wordmark|lettermark|mascot|icon only|"
    r"isometric|line art|watercolou?r|dark theme|light theme|brand guidelines?|brand (?:book|kit|colou?rs?)|style guide)(?![\w-])", re.I)


class _Collector:
    def __init__(self, text, doc):
        self.text, self.doc, self.items = text, doc, []

    def add(self, label, category, kind, start, end, **extra):
        quote = self.text[start:end]
        item = {
            "label": label, "category": category, "kind": kind, "text": quote, "quote": quote,
            "start": start, "end": end, "doc": self.doc, "source": "rules",
            "verified": False, "verification": None, "occurrences": 1,
        }
        item.update(extra)
        self.items.append(item)
        return item


def _overlaps(a, b):
    return a["start"] < b["end"] and b["start"] < a["end"]


# ------------------------------------------------------------ deliverables
def find_deliverables(text, sentences):
    cands = []
    for order, (t, rx) in enumerate(_DELIV_RX):
        for m in rx.finditer(text):
            s, e = m.span()
            sent = sentence_at(sentences, s)
            if not sent:
                continue
            if t == "content" and m.group(0).lower() in ("post", "posts") and not _QTY_BEFORE.search(text[max(0, s - 40):s]):
                continue
            if _PROVIDER_BEFORE.search(text[sent["start"]:s]):
                continue
            if m.group(0).lower() == "site" and not _REQUEST_VERBS.search(sent["text"]):
                continue
            base = max(0, s - 40)
            qm = _QTY_BEFORE.search(text[base:s])
            if qm:
                words = [w.lower() for w in qm.group(2).split()]
                new_s = base + qm.start()
                if not any(w in _STOP_BETWEEN for w in words) and (new_s == 0 or text[new_s - 1] not in "$\u20ac\u00a3\u20b9.-" and not text[new_s - 1].isalnum()):
                    s = new_s
            if not (_REQUEST_VERBS.search(sent["text"]) or sent is sentences[0] or s == sent["start"]):
                continue  # a bare mention ('use it on packaging') is not a request for that deliverable
            neg, after = _DELIV_NEGATION.search(text[max(0, s - 30):s]), _NEG_AFTER.match(text, e)
            if neg:
                cands.append((max(0, s - 30) + neg.start(), e, t, order, True))
                continue
            if after:
                cands.append((s, after.end(), t, order, True))
                continue
            cands.append((s, e, t, order, False))
    cands.sort(key=lambda c: (c[0], -(c[1] - c[0]), c[3]))
    out, last_end = [], -1
    for s, e, t, _, excluded in cands:
        if s < last_end:
            continue
        out.append({"start": s, "end": e, "type": t, "excluded": excluded})
        last_end = e
    return out


def _trim_leading(text, start, end):
    """Strip articles/filler from the beginning of [start, end) (offsets stay exact)."""
    piece = text[start:end]
    m = re.match(r"\s*(?:(?:a|an|the|some|any|also|or|and|then|maybe|plus)\s+)*", piece, re.I)
    start += m.end()
    piece = text[start:end]
    return start, start + len(piece.rstrip(" .,:;-"))


def _quality_category(clause):
    c = clause.lower()
    if re.search(r"design|look|logo|colou?r|font|style|brand", c):
        return "design_branding"
    if re.search(r"host|deploy|publish|domain|app store", c):
        return "platform_deployment"
    if re.search(r"work|support|browser|device|mobile|speed|load|compatible|integrat|system", c):
        return "technical_requirements"
    if re.search(r"pay|login|search|account|feature|include", c):
        return "features"
    return "acceptance_criteria"


# --------------------------------------------------------------- extraction
def extract_items(text, doc="request", reference_date=None):
    """Return ``(items, project_types, sentences)`` for Confirmed and Unclear items.

    ``reference_date`` (a ``datetime.date``) is the "today" that relative dates are
    explained against; it defaults to the current date and is never used to
    turn a relative date into a Confirmed one.
    """
    ref = reference_date or interpret.parse_reference_date(None)
    sentences = split_sentences(text)
    c = _Collector(text, doc)

    delivs = find_deliverables(text, sentences)
    types = []
    for d in delivs:
        if d["excluded"]:  # "app nahi chahiye" / "we don't need a mobile app": a statement, not a deliverable
            c.add("confirmed", "deliverables", "exclusion", d["start"], d["end"])
            continue
        if d["type"] not in types:
            types.append(d["type"])
        c.add("confirmed", "deliverables", "deliverable", d["start"], d["end"], project_type=d["type"])

    for q in extract.find_quantities(text):
        r = interpret.interpret_quantity(q, text)
        value = {"number": q["value"], "unit": q["unit"], **r["interpretation"]}
        extra = {k: r[k] for k in ("explanation", "why_it_matters", "question", "priority") if k in r}
        if "why" in r:
            extra["why_it_matters"] = r["why"]
        c.add(r["label"], q["category"], "quantity", r.get("start", q["start"]), q["end"], value=value, **extra)

    for d in extract.find_dates(text):
        r = interpret.interpret_date(d, text, ref)
        value = {"type": d["type"], "normalized": d["value"], "is_deadline": d["is_deadline"], **r["interpretation"]}
        extra = {"explanation": r["explanation"], "question": r["question"], "priority": r["priority"],
                 "why_it_matters": r["why"]} if r["label"] == "unclear" else {}
        c.add(r["label"], "deadline_milestones", "timeline", d["start"], r.get("time_end", d["end"]), value=value, **extra)

    for b in extract.find_budget(text, sentences):
        if b["context"]:
            sent = sentence_at(sentences, b["start"])
            r = interpret.interpret_budget(b, text, sent["text"] if sent else "")
            start = interpret.widen_with_qualifier(text, b["start"])
            value = {"min": b["min"], "max": b["max"], "currency": b["currency"], **r["interpretation"]}
            extra = {"explanation": r["explanation"], "question": r["question"], "priority": r["priority"],
                     "why_it_matters": r["why"]} if r["label"] == "unclear" else {}
            c.add(r["label"], "budget", "budget", start, b["end"], value=value,
                  must_contain=[re.sub(r"[^\d]", "", str(b["min"]))[:1] or "0"], **extra)
        else:
            c.add("unclear", "budget", "amount", b["start"], b["end"], priority="high",
                  explanation="An amount (\u201c%s\u201d) is mentioned, but not what it refers to - total budget, price per item or something else." % b["quote"],
                  why_it_matters="A number without a label cannot be treated as the budget. Guessing could badly mis-price the work.",
                  question="You mentioned \u201c%s\u201d. Is that your total budget for the project, or does it refer to something else?" % b["quote"])

    for cat, rx in _TECH_RX:
        for m in rx.finditer(text):
            category = cat
            if m.group(0).lower() in _SOCIAL and any(t in taxonomy.SOFTWARE for t in types):
                category = "integrations"
            neg = _NEGATION.search(text[max(0, m.start() - 22):m.start()])
            after = _NEG_AFTER.match(text, m.end())
            if neg:
                c.add("confirmed", category, "exclusion", max(0, m.start() - 22) + neg.start(), m.end())
            elif after:
                c.add("confirmed", category, "exclusion", m.start(), after.end())
            else:
                c.add("confirmed", category, "technology", m.start(), m.end())

    for m in _EXISTING_SYSTEM.finditer(text):
        # "connect to our existing inventory system" is an integration; a bare mention only raises the question
        if _CONNECT.search(text[max(0, m.start() - 45):m.start()]):
            c.add("confirmed", "integrations", "technology", m.start(), m.end())
        else:
            c.add("unclear", "integrations", "existing_system", m.start(), m.end(), priority="high",
                  explanation="An existing system (\u201c%s\u201d) is mentioned, but not whether the new work has to connect to it." % m.group(0),
                  why_it_matters="Connecting to another system is often the largest and least predictable part of the work.",
                  question="You mentioned \u201c%s\u201d. Does the new work need to connect to it, and if so, which data has to move between them?" % m.group(0))
    for m in _FEATURE_RX.finditer(text):
        if any(s.start() <= m.start() and m.end() <= s.end() for s in _EXISTING_SYSTEM.finditer(text)):
            continue
        neg = _NEGATION.search(text[max(0, m.start() - 22):m.start()])
        after = _NEG_AFTER.match(text, m.end())
        if neg:  # an explicit exclusion is a checkable statement of its own
            c.add("confirmed", "features", "exclusion", max(0, m.start() - 22) + neg.start(), m.end())
        elif after:
            c.add("confirmed", "features", "exclusion", m.start(), after.end())
        else:
            c.add("confirmed", "features", "feature", m.start(), m.end())

    for n in extract.find_negative_answers(text):
        c.add("confirmed", n["category"], "negative", n["start"], n["end"], negative=True)

    for m in _NAMED_PAGE_RX.finditer(text):
        c.add("confirmed", "pages_screens", "page", m.start(), m.end())
    for lm in _PAGE_LIST_BEFORE.finditer(text):
        for m in _PAGE_NAME_RX.finditer(lm.group(0)):
            c.add("confirmed", "pages_screens", "page", lm.start() + m.start(), lm.start() + m.end())
    for lm in _PAGE_LIST_AFTER.finditer(text):
        for m in _PAGE_NAME_RX.finditer(lm.group("names")):
            c.add("confirmed", "pages_screens", "page", lm.start("names") + m.start(), lm.start("names") + m.end())

    _extract_lists(c, text)
    _extract_clauses(c, text)

    for m in _COLOUR.finditer(text):
        c.add("confirmed", "design_branding", "design", m.start(), m.end())
    for m in _FONT.finditer(text):
        c.add("confirmed", "design_branding", "design", m.start(), m.end())
    for m in _STYLE.finditer(text):
        c.add("confirmed", "design_branding", "design", m.start(), m.end())
    for rx in _ACCEPT:
        for m in rx.finditer(text):
            end = clause_end(text, m.end(), 80) if "criteria" in m.group(0).lower() or "accepted" in m.group(0).lower() or "approved" in m.group(0).lower() or "sign" in m.group(0).lower() else m.end()
            c.add("confirmed", "acceptance_criteria", "acceptance", m.start(), max(end, m.end()))
    for m in _DONE.finditer(text):
        c.add("confirmed", "definition_of_done", "done", m.start(), m.end())

    for v in lexicon.find_vague(text, types):
        e = v["entry"]
        quote = v["quote"]
        c.add("unclear", v["category"], "vague", v["start"], v["end"], priority=e["priority"], vague_id=e["id"],
              explanation=e["explanation"].format(term=quote), why_it_matters=e["why"].format(term=quote),
              question=e["question"].format(term=quote))

    items = dedupe(c.items)
    return items, types, sentences


def extract_reply_signals(text, doc="reply"):
    """Retraction instructions in a client reply.

    These are not analysis items: they tell the answer-back loop which earlier
    statement to withdraw. They still go through the normal verifier, so every
    instruction must be an exact quotation of the reply.
    """
    out = []
    for r in extract.find_retractions(text):
        out.append({
            "label": "confirmed", "category": "retraction", "kind": "retraction",
            "text": r["quote"], "quote": r["quote"], "start": r["start"], "end": r["end"],
            "doc": doc, "source": "rules", "verified": False, "verification": None,
            "occurrences": 1, "target": r["target"],
        })
    return out


def _extract_lists(c, text):
    """Items listed after triggers such as 'including ...' or 'features:' (weak evidence)."""
    for m in _LIST_TRIGGER.finditer(text):
        pieces = []
        end = clause_end(text, m.end(), 220)
        tail = text[m.end():end]
        if tail.strip():
            pos = m.end()
            for part in _SPLIT_LIST.split(tail):
                idx = tail.find(part, pos - m.end())
                if idx >= 0 and part.strip():
                    pieces.append((m.end() + idx, m.end() + idx + len(part)))
                    pos = m.end() + idx + len(part)
        else:
            nl = text.find("\n", m.end())
            cur = nl + 1 if nl >= 0 else len(text)
            while cur < len(text):
                line_end = text.find("\n", cur)
                line_end = len(text) if line_end < 0 else line_end
                bm = _BULLET.match(text[cur:line_end])
                if not bm:
                    break
                pieces.append((cur + bm.end(), line_end))
                cur = line_end + 1
        for s, e in pieces:
            s, e = _trim_leading(text, s, e)
            piece = text[s:e]
            words = piece.split()
            if not piece or len(words) > 5 or len(piece) < 3 or re.search(r"\d", piece):
                continue
            if re.match(r"(?:my|our|your|me|you|we|i|it|this|that)\b", piece, re.I):
                continue
            if re.search(r"\b(?:is|are|will|can|should|would|to|be|have|has)\b", piece, re.I):
                continue
            if lexicon.find_vague(piece):
                continue
            c.add("confirmed", "features", "feature", s, e, weak=True)


def _extract_clauses(c, text):
    for m in _RESP_RX.finditer(text):
        end = clause_end(text, m.start(), 110)
        clause = text[m.start():end]
        lead = m.group(0).lower()
        if re.match(r"(?:i|we)\s+(?:already\s+)?(?:have|got|own)\b", lead) and not _ASSET_NOUNS.search(clause):
            continue
        if len(clause.split()) < 3 or lexicon.find_vague(clause):
            continue
        category = "content_ownership" if _CONTENT_NOUNS.search(clause) else "responsibilities"
        c.add("confirmed", category, "responsibility", m.start(), end)

    for m in _DEP_RX.finditer(text):
        word = m.group(0).strip().lower()
        if word == "once" and text[max(0, m.start() - 3):m.start()].lower() == "at ":
            continue
        end = clause_end(text, m.end(), 90)
        tail = text[m.end():end]
        if len(tail.split()) < 2 or re.match(r"\s*(?:\d|possible)", tail) or lexicon.find_vague(tail):
            continue
        c.add("confirmed", "dependencies", "dependency", m.start(), end)

    for m in _OBJ_RX.finditer(text):
        end = clause_end(text, m.start(), 110)
        clause = text[m.start():end]
        if len(clause.split()) < 3 or lexicon.find_vague(clause):
            continue
        c.add("confirmed", "project_objective", "objective", m.start(), end)

    for m in _CONTEXT_RX.finditer(text):
        c.add("confirmed", "context", "context", m.start(), m.end())

    for m in _REQ_RX.finditer(text):
        end = clause_end(text, m.start(), 110)
        clause = text[m.start():end]
        if len(clause.split()) < 3 or lexicon.find_vague(clause):
            continue
        c.add("unclear", _quality_category(clause), "requirement", m.start(), end, priority="medium",
              explanation="This is phrased as a requirement, but nothing in it is specific enough to be checked.",
              why_it_matters="A requirement that cannot be checked cannot be accepted or rejected objectively.",
              question="You wrote \u201c%s\u201d. Could you describe what this means in practice, so we can check it?" % clause)


    for m in _REQ_HI.finditer(text):
        if re.search(r"(?:nahi|nahin|nai|mat)\s+$", text[max(0, m.start() - 7):m.start()], re.I):
            continue  # "nahi chahiye" is an exclusion, never a requirement
        start = max(text.rfind(ch, 0, m.start()) for ch in ".!?\n;,") + 1
        start = max(start, m.start() - 110)
        while start < m.start() and text[start].isspace():
            start += 1
        clause = text[start:m.end()]
        if len(clause.split()) < 3 or lexicon.find_vague(clause):
            continue
        c.add("unclear", _quality_category(clause), "requirement", start, m.end(), priority="medium",
              explanation="This is phrased as a requirement, but nothing in it is specific enough to be checked.",
              why_it_matters="A requirement that cannot be checked cannot be accepted or rejected objectively.",
              question="You wrote “%s”. Could you describe what this means in practice, so we can check it?" % clause)


# ------------------------------------------------------------------ dedupe
def dedupe(items):
    """Remove duplicates and redundant items.

    * generic requirement clauses are dropped when they contain a more specific item;
    * list-derived (weak) items are dropped when they overlap a stronger item;
    * for the same label and category, overlapping spans keep the longer one;
    * identical quotes (case-insensitive) are merged into one item with ``occurrences``.
    """
    items = sorted(items, key=lambda i: (i["start"], -(i["end"] - i["start"])))
    kept = []
    for it in items:
        if it["kind"] == "requirement" and any(o is not it and o["kind"] != "requirement" and _overlaps(o, it) for o in items):
            continue
        # (a generic requirement clause such as "must have an online menu" is dropped above in favour of the
        # list item inside it, so it must not also remove that item: both would vanish)
        if it.get("weak") and any(o is not it and not o.get("weak") and o["kind"] != "requirement" and _overlaps(o, it) for o in items):
            continue
        if it["kind"] == "feature" and any(o["kind"] in ("deliverable", "page", "technology") and o["start"] <= it["start"] and it["end"] <= o["end"] and o is not it for o in items):
            continue  # e.g. 'blog' inside '5 blog posts'
        if it["kind"] == "feature" and any(o["kind"] == "quantity" and o["category"] == "deliverables" and o["start"] <= it["start"] and it["end"] <= o["end"] for o in items):
            continue
        kept.append(it)
    step = []
    for it in kept:
        dup = next((o for o in step if o["label"] == it["label"] and o["category"] == it["category"] and _overlaps(o, it)), None)
        if dup is None:
            step.append(it)
        elif (it["end"] - it["start"]) > (dup["end"] - dup["start"]):
            step[step.index(dup)] = it
    merged = []
    for it in step:
        key = (it["label"], it["category"], it["quote"].strip().lower())
        first = next((o for o in merged if (o["label"], o["category"], o["quote"].strip().lower()) == key), None)
        if first is None:
            merged.append(it)
        else:
            first["occurrences"] += 1
            first.setdefault("other_spans", []).append({"start": it["start"], "end": it["end"]})
    for it in merged:
        it.pop("weak", None)
    return merged


# ----------------------------------------------------------------- missing
def detect_missing(items, types):
    """Decisions in the taxonomy that apply to this request and are not touched at all."""
    resolved = {i["category"] for i in items if i["label"] in ("confirmed", "unclear")}
    missing = []
    for d in taxonomy.DECISIONS:
        if d["id"] in resolved or not taxonomy.applies(d, types):
            continue
        missing.append(make_missing(d, types))
    return missing


def make_missing(decision, types):
    return {
        "label": "missing", "category": decision["id"], "kind": "decision", "decision_id": decision["id"],
        "text": decision["label"], "quote": None, "start": None, "end": None, "doc": None, "source": "rules",
        "priority": taxonomy.priority_for(decision, types), "why_it_matters": decision["why"],
        "question": taxonomy.question_for(decision, types), "verified": None,
        "verification": {"status": "not_applicable", "reason": "Missing items carry no quotation by design."},
        "occurrences": 1,
    }


def assign_ids(items, counters=None):
    counters = counters if counters is not None else {"c": 0, "u": 0, "m": 0}
    for it in items:
        if it.get("id"):
            continue
        p = it["label"][0]
        counters[p] += 1
        it["id"] = "%s%d" % (p, counters[p])
        it["category_label"] = taxonomy.label_for(it["category"])
    return counters


def decorate(items):
    for it in items:
        it["category_label"] = taxonomy.label_for(it["category"])
    return items


def analyse_rules(text):
    """Full deterministic analysis of ``text`` (before verification)."""
    items, types, sentences = extract_items(text, "request")
    items = items + detect_missing(items, types)
    ordered = [i for i in items if i["label"] != "missing"] + [i for i in items if i["label"] == "missing"]
    assign_ids(ordered)
    contacts = detect_contacts(text)
    return {
        "items": ordered, "project_types": types, "sentence_count": len(sentences),
        "contacts_detected": {"email": sum(1 for c in contacts if c["kind"] == "email"),
                              "phone": sum(1 for c in contacts if c["kind"] == "phone")},
    }
