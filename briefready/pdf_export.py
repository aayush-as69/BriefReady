"""Write the brief as a PDF with the standard library only.

Uses the PDF base fonts (Helvetica family), which every PDF reader has, so nothing is embedded
and no external tool is called. Those fonts only cover Western European text (Windows-1252). A
brief with any other character (for example ₹ or text in another script) is refused with
``UnsupportedText`` rather than drawn with substitutes: the browser then offers its own
"Save as PDF", which keeps every character of the client's wording.
"""
import os
import struct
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
LOGO_PATH = os.path.join(os.path.dirname(__file__), "assets", "mark-rgb.png")

INK, MUTED, ACCENT, RULE = (0.11, 0.114, 0.11), (0.36, 0.38, 0.4), (0.09, 0.376, 0.435), (0.85, 0.83, 0.79)
COLOURS = {"confirmed": (0.18, 0.42, 0.25), "reply": (0.18, 0.42, 0.25), "unclear": (0.62, 0.38, 0.05),
           "missing": (0.66, 0.2, 0.16), "user": (0.2, 0.33, 0.6), "tension": (0.45, 0.25, 0.5)}


def load_png(path=LOGO_PATH):
    """Read an 8-bit RGB, non-interlaced PNG for embedding: ``(width, height, zlib data)``, or ``None``.

    PDF readers decode PNG-predicted Flate data directly, so the compressed image data is copied as it is.
    """
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return None
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos, idat, head = 8, b"", None
    while pos + 8 <= len(raw):
        length, kind = struct.unpack(">I4s", raw[pos:pos + 8])
        data = raw[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", data)
        elif kind == b"IDAT":
            idat += data
        pos += 12 + length
    if not head or head[2:5] != (8, 2, 0) or head[6] != 0 or not idat:
        return None
    return head[0], head[1], idat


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

    def page_break(self):
        if self.pages[-1]:
            self.pages.append([])
        self.y = PAGE_H - MARGIN

    def rule(self, x1=MARGIN, x2=PAGE_W - MARGIN, rgb=RULE, width=0.6, gap=6):
        self.y -= gap
        self.pages[-1].append({"rule": (x1, self.y, x2, rgb, width)})
        self.y -= gap

    def image(self, w, h, after=10):
        self._need(h)
        self.y -= h
        self.pages[-1].append({"image": (MARGIN, self.y, w, h)})
        self.y -= after

    def table(self, rows, widths, size=9.5, head=False):
        """Rows of cells laid out in columns; each cell wraps inside its own width."""
        lead = size * 1.4
        for r, cells in enumerate(rows):
            is_head = head and r == 0
            wrapped = [_wrap([("B" if is_head or (c == 0 and not head) else "R", str(cell),
                               MUTED if is_head or (c == 0 and not head) else INK)], size, widths[c] - 8, 0)
                       for c, cell in enumerate(cells)]
            height = max(len(w) for w in wrapped) * lead + 6
            self._need(height)
            top = self.y - 3
            x = MARGIN
            for c, lines in enumerate(wrapped):
                for n, line in enumerate(lines):
                    self.pages[-1].append((x, top - lead * (n + 1) + 2, size, line))
                x += widths[c]
            self.y -= height
            self.pages[-1].append({"rule": (MARGIN, self.y, MARGIN + sum(widths), INK if is_head else RULE, 0.8 if is_head else 0.4)})
        self.y -= 8

    def para(self, runs, size=10.5, indent=0, hang=0, color=INK, before=0, after=4, keep=0):
        """Lay out ``runs`` ([(font, text)] or [(font, text, rgb)]) with word wrap. ``keep`` reserves room for following lines."""
        lead = size * 1.35
        self.y -= before
        self._need(lead * (1 + keep))
        runs = [(r[0], r[1], r[2] if len(r) > 2 else color) for r in runs]
        for n, line in enumerate(_wrap(runs, size, WIDTH - indent, hang)):
            self._need(lead)
            self.y -= lead
            x = MARGIN + indent + (hang if n else 0)
            self.pages[-1].append((x, self.y, size, line))
        self.y -= after


def _wrap(runs, size, avail, hang):
    """Split ``runs`` ([(font, text, rgb)]) into lines no wider than ``avail`` (later lines lose ``hang`` more)."""
    first_avail = avail
    words = []
    for run in runs:
        font, text, rgb = run
        for i, part in enumerate(text.replace("\t", " ").replace("\n", " ").split(" ")):
            words.append((font, ("" if i == 0 else " ") + part, rgb))
    lines, cur, cur_w = [], [], 0
    avail = first_avail
    for font, word, rgb in words:
        w = _width(word, font, size)
        if cur and cur_w + w > avail:
            lines.append(cur)
            cur, cur_w = [], 0
            word = word.lstrip(" ")
            w = _width(word, font, size)
            avail = first_avail - hang
        while w > avail and len(word) > 1:  # a single word longer than the line is split
            cut = len(word)
            while cut > 1 and _width(word[:cut], font, size) > avail:
                cut -= 1
            lines.append(cur + [(font, word[:cut], rgb)])
            cur, cur_w, word = [], 0, word[cut:]
            w = _width(word, font, size)
            avail = first_avail - hang
        cur.append((font, word, rgb))
        cur_w += w
    if cur:
        lines.append(cur)
    return lines


def render_pdf(brief_sections, checklist=(), questions=(), meta=None):
    meta = meta or {}
    content = blocks(brief_sections, checklist, questions, meta)
    _check("".join(str(v) for _, d in content for v in _texts(d)))
    logo = load_png()
    lay = _Layout()
    if logo:
        lay.image(34, 34 * logo[1] / logo[0], after=6)
    lay.para([("B", "BRIEFREADY", ACCENT)], size=8, after=26)
    for kind, d in content:
        if kind == "title":
            lay.para([("B", d)], size=26, after=4)
        elif kind == "subtitle":
            lay.para([("R", d, ACCENT)], size=16, after=10)
        elif kind == "note":
            lay.para([("I", d)], size=9, color=MUTED, before=4, after=6)
        elif kind == "table":
            if d["head"]:
                lay.table(d["rows"], [150, 60, WIDTH - 210], head=True)
            else:
                lay.rule(gap=4)
                lay.table(d["rows"], [170, WIDTH - 170])
        elif kind == "pagebreak":
            lay.page_break()
        elif kind == "heading":
            lay.para([("B", d, ACCENT)], size=13, before=14, after=2, keep=2)
            lay.rule(gap=3)
        elif kind == "subheading":
            lay.para([("B", d)], size=10.5, before=8, after=3, keep=1)
        elif kind == "para":
            lay.para([("I", d)], color=MUTED, indent=12)
        elif kind == "entry":
            tag = d["tag"] + (" · %s" % d["importance"] if d["importance"] else "")
            lay.para([("R", "• "), ("B", "[%s] " % tag, COLOURS.get(d["label"], INK)), ("R", d["text"])], indent=4, hang=10,
                     after=1, keep=1 if d["source"] else 0)
            if d["source"]:
                lay.para([("I", d["source"])], size=9, color=MUTED, indent=18, after=5)
        elif kind == "check":
            lay.para([("B", "[x] " if d["done"] else "[  ] "), ("R", d["name"])], indent=4, hang=18, after=1)
            for extra in (d["source"], d["note"]):
                if extra:
                    lay.para([("I", extra)], size=9, color=MUTED, indent=22, after=3)
        elif kind == "question":
            lay.para([("R", "%d. " % d["n"]), ("B", "[%s] " % d["priority"]), ("R", d["text"])], indent=4, hang=14, after=2)
    return _assemble(lay.pages, logo, meta.get("title") or "Project Brief")


def _texts(d):
    if d is None:
        return []
    if isinstance(d, dict):
        if "rows" in d:
            return [c for row in d["rows"] for c in row]
        return [v for v in d.values() if v is not None]
    return [d]


def _stream(page_lines, page_no, total, title):
    out = []
    for entry in page_lines:
        if isinstance(entry, dict) and "image" in entry:
            x, y, w, h = entry["image"]
            out.append(b"q %.2f 0 0 %.2f %.2f %.2f cm /Im1 Do Q" % (w, h, x, y))
            continue
        if isinstance(entry, dict):
            x1, y, x2, rgb, width = entry["rule"]
            out.append(b"%.2f %.2f %.2f RG %.2f w %.2f %.2f m %.2f %.2f l S" % (rgb[0], rgb[1], rgb[2], width, x1, y, x2, y))
            continue
        x, y, size, runs = entry
        out.append(b"BT %.2f %.2f Td" % (x, y))
        for font, text, rgb in runs:
            if text:
                out.append(b"%.2f %.2f %.2f rg /F%s %.1f Tf %s Tj" % (rgb[0], rgb[1], rgb[2], font.encode(), size, _pdf_str(text)))
        out.append(b"ET")
    footer = "BriefReady · Page %d of %d" % (page_no, total)
    out.append(b"%.2f %.2f %.2f RG 0.4 w %.2f 44 m %.2f 44 l S" % (RULE + (MARGIN, PAGE_W - MARGIN)))
    out.append(b"BT %.2f %.2f %.2f rg /FR 8 Tf %.2f 30 Td %s Tj ET" % (MUTED + (PAGE_W - MARGIN - _width(footer, "R", 8), _pdf_str(footer))))
    label = title if _width(title, "R", 8) < WIDTH / 2 else title[:40] + "…"
    out.append(b"BT %.2f %.2f %.2f rg /FR 8 Tf %.2f 30 Td %s Tj ET" % (MUTED + (MARGIN, _pdf_str(label))))
    return b"\n".join(out)


def _assemble(pages, logo=None, title="Project Brief"):
    objs = []

    def add(data):
        objs.append(data)
        return len(objs)

    catalog = add(None)
    pages_id = add(None)
    fonts = {k: add(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % v.encode()) for k, v in FONTS.items()}
    font_res = b" ".join(b"/F%s %d 0 R" % (k.encode(), i) for k, i in fonts.items())
    xobj = b""
    if logo:
        w, h, data = logo
        img = add(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB /BitsPerComponent 8 "
                  b"/Filter /FlateDecode /DecodeParms << /Predictor 15 /Colors 3 /BitsPerComponent 8 /Columns %d >> /Length %d >>\nstream\n"
                  % (w, h, w, len(data)) + data + b"\nendstream")
        xobj = b" /XObject << /Im1 %d 0 R >>" % img
    kids = []
    for n, lines in enumerate(pages, 1):
        data = zlib.compress(_stream(lines, n, len(pages), title), 9)
        content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
        kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /Font << %s >>%s >> /Contents %d 0 R >>"
                        % (pages_id, PAGE_W, PAGE_H, font_res, xobj, content)))
    objs[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id
    objs[pages_id - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
    info = add(b"<< /Title %s /Producer (BriefReady) >>" % _pdf_str("Project Brief" + (" — " + title if title != "Project Brief" else "")))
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
