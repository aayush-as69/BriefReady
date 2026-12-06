"""Pre-processing: whitespace normalisation, sentence splitting, contact masking.

The original text is never modified. Every helper either works on the original
string directly (so offsets are original offsets) or returns an explicit offset
map back to it.
"""
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE_RE = re.compile(r"(?<![\w$])(?:\+?\d[\d\s().-]{7,}\d)(?![\w])")
_BULLET_RE = re.compile(r"^\s*(?:[-*\u2022\u25cf]+|\d{1,2}[.)])\s+")
_ABBREV = ("e.g", "i.e", "vs", "approx", "no", "mr", "mrs", "ms", "dr", "inc", "ltd", "co")


def normalize_whitespace(text):
    """Collapse runs of whitespace to one space.

    Returns ``(normalized, index_map)`` where ``index_map[i]`` is the offset in
    ``text`` of character ``i`` of ``normalized``. The original is untouched.
    """
    out, idx, prev_space = [], [], True
    for i, ch in enumerate(text):
        if ch.isspace():
            if not prev_space:
                out.append(" ")
                idx.append(i)
            prev_space = True
        else:
            out.append(ch)
            idx.append(i)
            prev_space = False
    if out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def split_sentences(text):
    """Split into sentence-like segments keeping original offsets.

    Newlines always split. Bullet markers are skipped but offsets stay exact.
    Returns a list of ``{"start", "end", "text"}`` where ``text == original[start:end]``.
    """
    segments = []
    for line in re.finditer(r"[^\n]+", text):
        l_start, l_text = line.start(), line.group(0)
        pieces, cur = [], 0
        for m in re.finditer(r"[.!?]+(?=\s|$)", l_text):
            end = m.end()
            before = l_text[max(0, m.start() - 6):m.start()].lower()
            if any(before.endswith(a) for a in _ABBREV) and m.group(0) == ".":
                continue
            pieces.append((cur, end))
            cur = end
        if cur < len(l_text):
            pieces.append((cur, len(l_text)))
        for a, b in pieces:
            chunk = l_text[a:b]
            lead = len(chunk) - len(chunk.lstrip())
            chunk2 = chunk.lstrip()
            bm = _BULLET_RE.match(chunk2)
            if bm:
                lead += bm.end()
                chunk2 = chunk2[bm.end():]
            chunk2 = chunk2.rstrip()
            if not chunk2.strip():
                continue
            s = l_start + a + lead
            segments.append({"start": s, "end": s + len(chunk2), "text": text[s:s + len(chunk2)]})
    return segments


def sentence_at(sentences, pos):
    for s in sentences:
        if s["start"] <= pos < s["end"] or (pos == s["end"] and s is sentences[-1]):
            return s
    return None


def detect_contacts(text):
    """Find e-mail addresses and phone numbers. Returns sorted spans."""
    spans = [{"kind": "email", "start": m.start(), "end": m.end()} for m in EMAIL_RE.finditer(text)]
    for m in PHONE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 9 <= len(digits) <= 15 and not any(s["start"] <= m.start() < s["end"] for s in spans):
            spans.append({"kind": "phone", "start": m.start(), "end": m.end()})
    return sorted(spans, key=lambda s: s["start"])


def mask_sensitive(text):
    """Replace contact details by placeholders (used before any external call).

    Returns ``(masked, spans)``; each span records original and masked offsets so
    positions in the masked text can be mapped back with ``map_masked_range``.
    """
    out, spans, pos, delta = [], [], 0, 0
    for c in detect_contacts(text):
        out.append(text[pos:c["start"]])
        token = "[EMAIL]" if c["kind"] == "email" else "[PHONE]"
        masked_start = c["start"] + delta
        out.append(token)
        spans.append({
            "kind": c["kind"], "orig_start": c["start"], "orig_end": c["end"],
            "masked_start": masked_start, "masked_end": masked_start + len(token),
        })
        delta += len(token) - (c["end"] - c["start"])
        pos = c["end"]
    out.append(text[pos:])
    return "".join(out), spans


def map_masked_range(start, end, spans):
    """Map [start, end) in masked text to original offsets.

    Returns ``None`` if the range touches a masked placeholder, because such a
    range has no faithful counterpart in the original text.
    """
    delta_start = delta_end = 0
    for s in spans:
        if start < s["masked_end"] and end > s["masked_start"]:
            return None
        shift = (s["orig_end"] - s["orig_start"]) - (s["masked_end"] - s["masked_start"])
        if s["masked_end"] <= start:
            delta_start += shift
        if s["masked_end"] <= end:
            delta_end += shift
    return start + delta_start, end + delta_end


def clause_end(text, start, max_len=110):
    """Offset where the clause beginning at ``start`` ends (exclusive).

    Stops at sentence punctuation, newline or semicolon; also cut at ' but ' and
    capped at ``max_len`` characters on a word boundary.
    """
    limit = min(len(text), start + max_len)
    i = start
    while i < limit:
        ch = text[i]
        if ch in "\n;!?":
            break
        if ch == "." and (i + 1 >= len(text) or text[i + 1].isspace()):
            break
        i += 1
    seg = text[start:i]
    cut = re.search(r"\s+(?:but|however|although)\s", seg, re.I)
    if cut:
        i = start + cut.start()
    elif i >= limit and i < len(text) and not text[i].isspace():
        sp = text.rfind(" ", start, i)
        if sp > start:
            i = sp
    while i > start and text[i - 1] in " ,:-\u2013\t":
        i -= 1
    return i
