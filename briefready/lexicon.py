"""Custom vague-term lexicon.

Each entry describes a family of phrases that sound like requirements but are
not checkable. A match always becomes an *Unclear* item, never a Confirmed one.
Templates use ``{term}`` which is replaced by the exact phrase the client wrote.
"""
import re

_WRAP = r"(?<![\w-])(?:%s)(?![\w-])"

QUANTITY_NOUN_CATEGORY = {
    "page": "pages_screens", "screen": "pages_screens", "section": "pages_screens",
    "feature": "features", "option": "features", "function": "features", "language": "technical_requirements",
    "product": "deliverables", "post": "deliverables", "video": "deliverables", "logo": "deliverables",
    "design": "deliverables", "concept": "deliverables", "article": "deliverables", "revision": "acceptance_criteria",
}


def _quantity_resolver(match, types):
    noun = (match.groupdict().get("noun") or "").lower().rstrip("s")
    return QUANTITY_NOUN_CATEGORY.get(noun, "features")


def _e(id, kind, patterns, category, priority, explanation, why, question,
       raw=False, flags=re.I, by_type=None, resolver=None):
    source = patterns if raw else _WRAP % "|".join(patterns)
    return {
        "id": id, "kind": kind, "category": category, "priority": priority,
        "explanation": explanation, "why": why, "question": question,
        "regex": re.compile(source, flags), "by_type": by_type or {}, "resolver": resolver,
    }


LEXICON = [
    _e("timing", "timing",
       ["as soon as possible", "as early as possible", "asap", "urgent(?:ly)?", "quick(?:ly)?", "soon", "immediately",
        "right away", "at the earliest", "rush(?:ed)?", "(?:quick|fast|rapid) turnaround", "fast delivery",
        "in no time", "shortly", "without delay", "at your earliest convenience", "the sooner the better",
        "(?:before|by|in|during|around) (?:the )?(?:summer|spring|autumn|fall|winter|holidays?|new year|christmas)",
        "(?:in|within|by) (?:a|the next) (?:few|couple of) (?:days|weeks|months)", "sometime (?:soon|this (?:week|month|year))"],
       "deadline_milestones", "high",
       "\u201c{term}\u201d signals urgency but gives no date or time frame that anyone could check.",
       "Without a date the work cannot be scheduled, and \u201c{term}\u201d may mean tomorrow to the client and next month to you.",
       "You mentioned \u201c{term}\u201d. What exact date do you need the final delivery by?"),
    _e("design_style", "design",
       ["modern", "contemporary", "trendy", "sleek", "clean", "fresh", "stylish", "elegant", "beautiful", "attractive",
        "eye[- ]catching", "nice(?:[- ]looking)?", "good[- ]looking", "cool", "catchy", "premium", "luxur(?:y|ious)",
        "creative", "unique", "professional(?:[- ]looking)?", "polished", "minimal(?:ist|istic)?", "aesthetic",
        "visually appealing", "stunning", "impressive", "wow factor", "high[- ]end", "fun", "playful", "bold", "engaging", "fast[- ]paced", "dynamic", "punchy", "exciting",
        "captivating", "memorable", "energetic", "friendly", "casual", "conversational", "witty"],
       "design_branding", "medium",
       "\u201c{term}\u201d is a matter of taste. Two people can picture completely different results.",
       "Style words are the most common source of 'this is not what I imagined' feedback after the first draft.",
       "You described the design as \u201c{term}\u201d. Could you share two or three examples you like, or preferred colours and styles?"),
    _e("simple", "scope",
       ["simple", "basic", "easy", "straightforward", "lightweight", "bare[- ]bones", "nothing fancy",
        "not too complicated", "not complicated"],
       "features", "high",
       "\u201c{term}\u201d says the scope should be small but not what is in it or what is left out.",
       "'Simple' to a client often still includes features a developer would count as significant work.",
       "You asked for something \u201c{term}\u201d. What should it include - and what should it deliberately leave out?",
       by_type={"logo": "design_branding", "design": "design_branding", "video": "design_branding", "content": "design_branding"}),
    _e("usability", "usability",
       ["user[- ]friendly", "easy[- ]to[- ](?:use|navigate|manage|update|edit)", "intuitive", "seamless(?:ly)?",
        "smooth(?:ly)?", "convenient", "hassle[- ]free", "effortless"],
       "acceptance_criteria", "medium",
       "\u201c{term}\u201d describes an experience, not a requirement that can be tested.",
       "It cannot be checked at hand-over, so it invites disagreement about whether the work is finished.",
       "When you say \u201c{term}\u201d, what should a user be able to do easily - and how would we know it works for them?"),
    _e("scope_size", "scope",
       ["advanced", "complex", "complicated", "sophisticated", "robust", "powerful", "comprehensive", "full[- ]featured",
        "full[- ]fledged", "fully[- ]functional", "feature[- ]rich", "enterprise[- ](?:level|grade|class)",
        "state[- ]of[- ]the[- ]art", "cutting[- ]edge", "next[- ]gen(?:eration)?", "everything", "all the features",
        "all features", "whatever it takes", "large[- ]scale"],
       "features", "critical",
       "\u201c{term}\u201d can mean a handful of extras or a platform that takes months to build.",
       "It hides the real size of the project. Estimates based on it are guesses.",
       "\u201c{term}\u201d can mean very different things. Which specific capabilities do you need?"),
    _e("quality", "quality",
       ["high[- ]quality", "top[- ]quality", "top[- ]notch", "world[- ]class", "best", "perfect", "flawless", "amazing",
        "awesome", "excellent", "outstanding", "good[- ]quality", "quality work", "better"],
       "acceptance_criteria", "medium",
       "\u201c{term}\u201d is a quality claim with no standard to measure against.",
       "Without a measurable standard, 'good enough' will be decided by whoever reviews it last.",
       "What would \u201c{term}\u201d look like for you, and how will we know it has been achieved?"),
    _e("technical_quality", "technical",
       ["scalable", "secure", "reliable", "high[- ]performance", "seo[- ]friendly", "mobile[- ]friendly",
        "fast[- ]loading", "lightning[- ]fast", "blazing[- ]fast", "optimi[sz]ed", "stable",
        "(?:latest|modern|newest) (?:tech(?:nology)?|technologies|stack)", "up[- ]to[- ]date technology"],
       "technical_requirements", "medium",
       "\u201c{term}\u201d is a technical wish without numbers or a named standard.",
       "'Secure', 'scalable' or 'fast' can mean very different engineering work depending on the target.",
       "\u201c{term}\u201d - which specific requirement does this stand for (for example expected number of users, security standard or load time)?"),
    _e("outcome", "outcome",
       [r"rank(?:ing)? (?:#1|number one|first|top|higher|better) (?:on|in) google", "first page of google",
        "top of google", "go(?:ing)? viral", "viral",
        "(?:get|have|generate|bring|attract) more (?:traffic|sales|customers|followers|leads|engagement|clients|visitors)",
        "(?:increase|grow|boost) (?:my |our |the )?(?:traffic|sales|followers|leads|engagement|visibility|revenue)",
        "improve (?:my |our |the )?(?:ranking|rankings|visibility|traffic|sales|conversion)"],
       "acceptance_criteria", "high",
       "\u201c{term}\u201d is a hoped-for outcome, not a deliverable. No number or time frame is attached.",
       "Nobody can promise or verify an outcome without a measurable target and a deadline.",
       "You mentioned \u201c{term}\u201d. What measurable result would count as success (for example a target number within a time frame)?"),
    _e("reference", "reference",
       r"(?i:similar to|just like|same as|something like|like|inspired by|based on)\s+(?:the\s+)?(?!I\b)[A-Z][\w&.-]*(?:\s+[A-Z][\w&.-]*)?",
       "design_branding", "high",
       "\u201c{term}\u201d points at an existing product but not at which parts of it should be copied.",
       "A reference can mean the look, the features or the whole business model. Those are very different workloads.",
       "You mentioned \u201c{term}\u201d. Which parts of it should we follow - the look, specific features, or the overall idea?",
       raw=True, flags=0, by_type={t: "features" for t in ["website", "ecommerce", "mobile_app", "web_app", "app"]}),
    _e("open_ended", "scope",
       r"(?<!\w)(?:etc\.?|and so on|and more|and stuff|things like that|whatever else|and similar|anything else|and the like)(?!\w)",
       "features", "medium",
       "\u201c{term}\u201d leaves the list open-ended.",
       "Anything that is not listed cannot be estimated, yet the client may expect it.",
       "\u201c{term}\u201d leaves the list open. Could you list everything that must be included?", raw=True),
    _e("length", "scope",
       ["(?:short|long|brief|quick) (?:video|reel|clip|animation|article|blog post|post|document|script)s?"],
       "technical_requirements", "medium",
       "\u201c{term}\u201d does not say how long it should actually be.",
       "Length drives production time directly and is easy to state in minutes or words.",
       "How long should it be (for example minutes, seconds or number of words)?"),
    _e("budget_vague", "budget",
       ["cheap(?:ly)?", "affordable", "low[- ]cost", "(?:low|minimal|small|tight|limited|modest|flexible) budget",
        "reasonable (?:price|budget|cost|rate)s?", "budget[- ]friendly", "inexpensive", "competitive (?:price|rate)s?",
        "good price", "best price", "not too expensive", "low price"],
       "budget", "high",
       "\u201c{term}\u201d expresses a price expectation but no amount.",
       "Cheap for one person is expensive for another. The amount decides what approach is realistic.",
       "You mentioned \u201c{term}\u201d. Do you have an amount or range in mind?"),
    _e("quantity_vague", "scope",
       r"(?<![\w-])(?:a few|few|some|several|many|a lot of|lots of|multiple|numerous|various|a couple of|a number of)\s+(?:[\w-]+\s+){0,2}?(?P<noun>pages?|screens?|sections?|features?|options?|products?|posts?|videos?|logos?|designs?|concepts?|articles?|languages?)(?![\w-])",
       "features", "high",
       "\u201c{term}\u201d is a quantity without a number.",
       "Quantity is the main driver of effort and price. 'Several' could be 3 or 30.",
       "You mentioned \u201c{term}\u201d. How many exactly?", raw=True, resolver=_quantity_resolver),
]

# Early Hinglish support (romanised Hindi mixed with English, as clients write it on WhatsApp).
# Devanagari script and full Hindi are not covered. "koi jaldi nahi" (no rush) is a negative
# answer in extract.py, so the timing pattern refuses "jaldi" right after "koi" or before "nahi".
_HI_STYLE_ADJ = (r"modern|achh?a|accha|badhiya|badiya|simple|clean|premium|stylish|classy|fancy|sundar|mast|"
                 r"professional|unique|attractive|cool|sleek|elegant|minimal|trendy|colou?rful|fresh")
LEXICON += [
    _e("hi_timing", "timing",
       r"(?<![\w-])(?<!koi )(?:jald\s+se\s+jald|jaldi\s+se\s+jaldi|jitna\s+jaldi\s+ho\s+sake|jaldi(?:\s+se)?|"
       r"turant|fatafat|abhi\s+ke\s+abhi)(?![\w-])(?!\s+(?:nahi|nahin|nai)\b)",
       "deadline_milestones", "high",
       "“{term}” signals urgency but gives no date or time frame that anyone could check.",
       "Without a date the work cannot be scheduled, and “{term}” may mean tomorrow to the client and next month to you.",
       "You mentioned “{term}”. What exact date do you need the final delivery by?", raw=True),
    _e("hi_style", "design",
       r"(?<![\w-])(?:kuch\s+|ekdum\s+|thoda\s+|bahut\s+)?(?:%s)\s+(?:sa|si|se)(?![\w-])|(?<![\w-])(?:badhiya|badiya|zabardast|jhakaas|sundar)(?![\w-])" % _HI_STYLE_ADJ,
       "design_branding", "medium",
       "“{term}” is a matter of taste. Two people can picture completely different results.",
       "Style words are the most common source of 'this is not what I imagined' feedback after the first draft.",
       "You described it as “{term}”. Could you share two or three examples you like, or preferred colours and styles?",
       raw=True),
    _e("hi_usability", "usability",
       r"(?<![\w-])(?:achh?e|acche|badhiya|sahi|smooth(?:ly)?|aaram)\s+se(?:\s+(?:chal(?:na|ni|ne|e|ega|egi)|kaam\s+kar(?:na|e|ega|egi)|use\s+ho))?(?![\w-])",
       "acceptance_criteria", "medium",
       "“{term}” describes an experience, not a requirement that can be tested.",
       "It cannot be checked at hand-over, so it invites disagreement about whether the work is finished.",
       "When you say “{term}”, what should a user be able to do easily - and how would we know it works for them?",
       raw=True),
]

LEXICON_BY_ID = {e["id"]: e for e in LEXICON}


_SIGN_OFF = re.compile(r"[ \t]*(?:all the |with )?(?:best|kind|warm|warmest)(?: regards| wishes)?[ \t]*[,!.]?[ \t]*(?:\r?\n|$)", re.I)


def find_vague(text, types=()):
    """Find vague phrases. Returns a list of dicts with exact offsets.

    Overlapping matches are resolved by keeping the earliest, then longest.
    """
    found = []
    for entry in LEXICON:
        for m in entry["regex"].finditer(text):
            if m.end() > m.start():
                found.append((m.start(), m.end(), entry, m))
    found = [f for f in found if not _SIGN_OFF.match(text, text.rfind("\n", 0, f[0]) + 1)]
    found.sort(key=lambda t: (t[0], -(t[1] - t[0])))
    out, last_end = [], -1
    for start, end, entry, m in found:
        if start < last_end:
            continue
        last_end = end
        category = entry["category"]
        if entry["resolver"]:
            category = entry["resolver"](m, types)
        else:
            for t in types:
                if t in entry["by_type"]:
                    category = entry["by_type"][t]
                    break
        quote = text[start:end]
        out.append({"start": start, "end": end, "quote": quote, "entry": entry, "category": category})
    return out
