"""Write the brief as a PDF with the standard library only.

Uses the PDF base fonts (Helvetica family), which every PDF reader has, so nothing is embedded
and no external tool is called. Those fonts only cover Western European text (Windows-1252). A
brief with any other character (for example ₹ or text in another script) is refused with
``UnsupportedText`` rather than drawn with substitutes: the browser then offers its own
"Save as PDF", which keeps every character of the client's wording.
"""
import zlib

from .document import blocks

PAGE_W, PAGE_H = 595.28, 841.89  # A4 in points
MARGIN, BOTTOM = 56, 60
WIDTH = PAGE_W - 2 * MARGIN


class UnsupportedText(ValueError):
    def __init__(self, chars):
        self.chars = chars
        super().__init__("The PDF writer cannot draw: %s" % " ".join(chars))


# Helvetica advance widths (1/1000 em) for ASCII 32..126, from the standard font metrics.
_ASCII = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
          556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
          1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
          667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
          333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
          556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]
_EXTRA = {"“": 333, "”": 333, "‘": 222, "’": 222, "—": 1000, "–": 556, "•": 350,
          "·": 278, "…": 1000, "€": 556, " ": 278}
FONTS = {"R": "Helvetica", "B": "Helvetica-Bold", "I": "Helvetica-Oblique"}


def _width(text, font, size):
    w = 0
    for c in text:
        o = ord(c)
        w += _ASCII[o - 32] if 32 <= o < 127 else _EXTRA.get(c, 600)
    # bold glyphs are wider; 8% over the regular metrics keeps every line inside the margin
    return w * size / 1000 * (1.08 if font == "B" else 1.0)


def _check(all_text):
    bad = []
    for c in all_text:
        if c in "\n\t":
            continue
        try:
            c.encode("cp1252")
        except UnicodeEncodeError:
            if c not in bad:
                bad.append(c)
    if bad:
        raise UnsupportedText(bad[:8])


def _pdf_str(text):
    raw = text.encode("cp1252")
    return b"(" + raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


class _Layout:
    def __init__(self):
        self.pages = [[]]
        self.y = PAGE_H - MARGIN

    def _need(self, h):
        if self.y - h < BOTTOM:
            self.pages.append([])
            self.y = PAGE_H - MARGIN

    def para(self, runs, size=10.5, indent=0, hang=0, color=(0.06, 0.09, 0.16), before=0, after=4, keep=0):
        """Lay out ``runs`` ([(font, text)] or [(font, text, rgb)]) with word wrap. ``keep`` reserves room for following lines."""
        lead = size * 1.35
        self.y -= before
        self._need(lead * (1 + keep))
        words = []
        for run in runs:
            font, text, rgb = run[0], run[1], (run[2] if len(run) > 2 else color)
            for i, part in enumerate(text.replace("\t", " ").replace("\n", " ").split(" ")):
                words.append((font, ("" if i == 0 else " ") + part, rgb))
        lines, cur, cur_w = [], [], 0
        avail = WIDTH - indent
        for font, word, rgb in words:
            w = _width(word, font, size)
            if cur and cur_w + w > avail:
                lines.append(cur)
                cur, cur_w = [], 0
                word = word.lstrip(" ")
                w = _width(word, font, size)
                avail = WIDTH - indent - hang
            while w > avail and len(word) > 1:  # a single word longer than the line is split
                cut = len(word)
                while cut > 1 and _width(word[:cut], font, size) > avail:
                    cut -= 1
                lines.append(cur + [(font, word[:cut], rgb)])
                cur, cur_w, word = [], 0, word[cut:]
                w = _width(word, font, size)
                avail = WIDTH - indent - hang
            cur.append((font, word, rgb))
            cur_w += w
        if cur:
            lines.append(cur)
        for n, line in enumerate(lines):
            self._need(lead)
            self.y -= lead
            x = MARGIN + indent + (hang if n else 0)
            self.pages[-1].append((x, self.y, size, line))
        self.y -= after


def render_pdf(brief_sections, checklist=(), questions=(), meta=None):
    content = blocks(brief_sections, checklist, questions, meta)
    _check("".join(str(v) for _, d in content for v in (d.values() if isinstance(d, dict) else [d]) if v is not None))
    grey, dark = (0.28, 0.33, 0.41), (0.06, 0.09, 0.16)
    colours = {"confirmed": (0.08, 0.5, 0.24), "reply": (0.08, 0.5, 0.24), "unclear": (0.7, 0.33, 0.04),
               "missing": (0.73, 0.11, 0.11), "user": (0.11, 0.3, 0.85), "tension": (0.43, 0.16, 0.85)}
    lay = _Layout()
    for kind, d in content:
        if kind == "title":
            lay.para([("B", d)], size=20, after=6)
        elif kind == "note":
            lay.para([("I", d)], size=9.5, color=grey, after=2)
        elif kind == "heading":
            lay.para([("B", d)], size=13, color=(0.12, 0.23, 0.54), before=12, after=4, keep=1)
        elif kind == "para":
            lay.para([("I", d)], color=grey, indent=12)
        elif kind == "entry":
            tag = d["tag"] + (" · %s" % d["importance"] if d["importance"] else "")
            lay.para([("R", "• "), ("B", "[%s] " % tag, colours.get(d["label"], dark)), ("R", d["text"])], indent=4, hang=10,
                     after=1, keep=1 if d["source"] else 0)
            if d["source"]:
                lay.para([("I", d["source"])], size=9, color=grey, indent=18, after=5)
        elif kind == "check":
            lay.para([("B", "[x] " if d["done"] else "[  ] "), ("R", d["name"])], indent=4, hang=18, after=1)
            for extra in (d["source"], d["note"]):
                if extra:
                    lay.para([("I", extra)], size=9, color=grey, indent=22, after=3)
        elif kind == "question":
            lay.para([("R", "%d. " % d["n"]), ("B", "[%s] " % d["priority"]), ("R", d["text"])], indent=4, hang=14, after=2)
    return _assemble(lay.pages)


def _stream(page_lines, page_no, total):
    out = []
    for x, y, size, runs in page_lines:
        out.append(b"BT %.2f %.2f Td" % (x, y))
        for font, text, rgb in runs:
            if text:
                out.append(b"%.2f %.2f %.2f rg /F%s %.1f Tf %s Tj" % (rgb[0], rgb[1], rgb[2], font.encode(), size, _pdf_str(text)))
        out.append(b"ET")
    footer = "BriefReady · Page %d of %d" % (page_no, total)
    out.append(b"BT 0.45 0.5 0.58 rg /FR 8 Tf %.2f 30 Td %s Tj ET" % (PAGE_W - MARGIN - _width(footer, "R", 8), _pdf_str(footer)))
    return b"\n".join(out)


def _assemble(pages):
    objs = []

    def add(data):
        objs.append(data)
        return len(objs)

    catalog = add(None)
    pages_id = add(None)
    fonts = {k: add(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % v.encode()) for k, v in FONTS.items()}
    font_res = b" ".join(b"/F%s %d 0 R" % (k.encode(), i) for k, i in fonts.items())
    kids = []
    for n, lines in enumerate(pages, 1):
        data = zlib.compress(_stream(lines, n, len(pages)), 9)
        content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
        kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /Font << %s >> >> /Contents %d 0 R >>"
                        % (pages_id, PAGE_W, PAGE_H, font_res, content)))
    objs[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id
    objs[pages_id - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
    info = add(b"<< /Title (Project Brief) /Producer (BriefReady) >>")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, catalog, info, xref)
    return bytes(out)
