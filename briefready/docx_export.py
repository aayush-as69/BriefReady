"""Write the brief as a Word document (.docx) with the standard library only.

A .docx file is a zip of XML parts. This writes the minimum Word, LibreOffice and Google Docs
need: content types, package relationships, the document and a small style sheet. All text is
XML-escaped, so client text can never become markup.
"""
import io
import zipfile
from xml.sax.saxutils import escape

from .document import blocks
from .pdf_export import LOGO_PATH

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_WP = 'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"'
_A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
_PIC = 'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"'
_FIXED_TIME = (2024, 1, 1, 0, 0, 0)  # zip entry times are fixed so the same brief gives the same bytes

CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Default Extension="png" ContentType="image/png"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    '</Types>')
RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    '</Relationships>')
DOC_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
    '%s'
    '</Relationships>')
LOGO_REL = '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/logo.png"/>'
STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:styles %s>'
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/>'
    '<w:sz w:val="21"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="80" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="120"/></w:pPr>'
    '<w:rPr><w:b/><w:sz w:val="40"/><w:color w:val="1C1D1C"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
    '<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="28"/><w:color w:val="17606F"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Note"><w:name w:val="Note"/><w:basedOn w:val="Normal"/><w:rPr><w:i/><w:color w:val="5B6266"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Source"><w:name w:val="Source"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="567"/><w:spacing w:after="120"/></w:pPr>'
    '<w:rPr><w:i/><w:sz w:val="19"/><w:color w:val="5B6266"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="200"/></w:pPr>'
    '<w:rPr><w:sz w:val="30"/><w:color w:val="17606F"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
    '<w:pPr><w:keepNext/><w:spacing w:before="160" w:after="60"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:sz w:val="22"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Footer"><w:name w:val="footer"/><w:basedOn w:val="Normal"/><w:rPr><w:sz w:val="16"/><w:color w:val="5B6266"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Entry"><w:name w:val="Entry"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="283" w:hanging="283"/><w:spacing w:after="20"/></w:pPr></w:style>'
    '</w:styles>' % _W)

_TAG_COLOR = {"confirmed": "2E6B40", "reply": "2E6B40", "unclear": "9E610D", "missing": "A83329", "user": "335499", "tension": "734080"}


def _run(text, bold=False, italic=False, color=None):
    props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + ('<w:color w:val="%s"/>' % color if color else "")
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % ("<w:rPr>%s</w:rPr>" % props if props else "", escape(_xml_safe(text)))


def _xml_safe(text):
    # XML 1.0 cannot hold most control characters, lone surrogates or U+FFFE/U+FFFF; tabs and new lines stay.
    return "".join(c for c in str(text) if c in "\t\n" or (ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF and c not in "\ufffe\uffff"))


def _p(runs, style=None):
    ppr = '<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else ""
    return "<w:p>%s%s</w:p>" % (ppr, "".join(runs))


def _logo():
    try:
        with open(LOGO_PATH, "rb") as fh:
            return fh.read()
    except OSError:
        return None


def _drawing(cx_emu, cy_emu):
    return ('<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0" %s><wp:extent cx="%d" cy="%d"/>'
            '<wp:docPr id="1" name="BriefReady logo" descr="BriefReady logo"/>'
            '<a:graphic %s><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic %s><pic:nvPicPr><pic:cNvPr id="1" name="logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            '<pic:blipFill><a:blip r:embed="rId3"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>') % (
        _WP, cx_emu, cy_emu, _A, _PIC, cx_emu, cy_emu)


def _table(rows, head):
    widths = [2600, 900, 6138] if len(rows[0]) == 3 else [3000, 6638]
    border = '<w:%s w:val="single" w:sz="4" w:space="0" w:color="D9D4CA"/>'
    grid = "".join('<w:gridCol w:w="%d"/>' % w for w in widths)
    out = ['<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:tblBorders>%s</w:tblBorders>'
           '<w:tblCellMar><w:top w:w="60" w:type="dxa"/><w:bottom w:w="60" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>%s</w:tblGrid>'
           % (sum(widths), border % "top" + border % "bottom" + border % "insideH", grid)]
    for r, cells in enumerate(rows):
        is_head = head and r == 0
        out.append("<w:tr>%s" % ("<w:trPr><w:tblHeader/></w:trPr>" if is_head else ""))
        for c, cell in enumerate(cells):
            strong = is_head or (c == 0 and not head)
            out.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/></w:tcPr>%s</w:tc>'
                       % (widths[c], _p([_run(cell, bold=strong, color="5B6266" if strong else None)])))
        out.append("</w:tr>")
    out.append("</w:tbl>")
    return "".join(out) + _p([])


FOOTER = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr %s><w:p><w:pPr><w:pStyle w:val="Footer"/>'
          '<w:tabs><w:tab w:val="right" w:pos="9638"/></w:tabs></w:pPr>%s<w:r><w:tab/></w:r>%s'
          '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
          '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
          '%s<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> NUMPAGES </w:instrText></w:r>'
          '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
          '</w:p></w:ftr>')


def render_docx(brief_sections, checklist=(), questions=(), meta=None):
    meta = meta or {}
    logo = _logo()
    body = []
    if logo:
        body.append("<w:p>%s</w:p>" % _drawing(432000, int(432000 * 103 / 99)))
    body.append(_p([_run("BRIEFREADY", bold=True, color="17606F")]))
    for kind, d in blocks(brief_sections, checklist, questions, meta):
        if kind == "title":
            body.append(_p([_run(d)], "Title"))
        elif kind == "subtitle":
            body.append(_p([_run(d)], "Subtitle"))
        elif kind == "table":
            body.append(_table(d["rows"], d["head"]))
        elif kind == "pagebreak":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        elif kind == "subheading":
            body.append(_p([_run(d)], "Heading3"))
        elif kind == "note":
            body.append(_p([_run(d)], "Note"))
        elif kind == "heading":
            body.append(_p([_run(d)], "Heading2"))
        elif kind == "para":
            body.append(_p([_run(d, italic=True, color="5B6266")], "Entry"))
        elif kind == "entry":
            tag = d["tag"] + (" · %s" % d["importance"] if d["importance"] else "")
            body.append(_p([_run("• "), _run("[%s] " % tag, bold=True, color=_TAG_COLOR.get(d["label"])), _run(d["text"])], "Entry"))
            if d["source"]:
                body.append(_p([_run(d["source"])], "Source"))
        elif kind == "check":
            body.append(_p([_run("☑ " if d["done"] else "☐ ", bold=True), _run(d["name"])], "Entry"))
            for extra in (d["source"], d["note"]):
                if extra:
                    body.append(_p([_run(extra)], "Source"))
        elif kind == "question":
            body.append(_p([_run("%d. " % d["n"]), _run("[%s] " % d["priority"], bold=True), _run(d["text"])], "Entry"))
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document %s><w:body>%s'
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
                'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>') % (_W + " " + _R, "".join(body))
    document = document.replace("<w:sectPr>", '<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>', 1)
    title = meta.get("title") or "Project Brief"
    footer = FOOTER % (_W + " " + _R, _run(title), _run("BriefReady · Page "), _run(" of "))
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties '
            'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:title>%s</dc:title><dc:creator>BriefReady</dc:creator></cp:coreProperties>') % escape(_xml_safe("Project Brief — " + title))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        parts = [("[Content_Types].xml", CONTENT_TYPES), ("_rels/.rels", RELS), ("docProps/core.xml", core),
                 ("word/_rels/document.xml.rels", DOC_RELS % (LOGO_REL if logo else "")), ("word/styles.xml", STYLES),
                 ("word/footer1.xml", footer), ("word/document.xml", document)]
        for name, data in parts:
            z.writestr(zipfile.ZipInfo(name, _FIXED_TIME), data.encode("utf-8"), zipfile.ZIP_DEFLATED)
        if logo:
            z.writestr(zipfile.ZipInfo("word/media/logo.png", _FIXED_TIME), logo, zipfile.ZIP_STORED)
    return buf.getvalue()
