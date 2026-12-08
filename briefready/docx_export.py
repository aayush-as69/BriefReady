"""Write the brief as a Word document (.docx) with the standard library only.

A .docx file is a zip of XML parts. This writes the minimum Word, LibreOffice and Google Docs
need: content types, package relationships, the document and a small style sheet. All text is
XML-escaped, so client text can never become markup.
"""
import io
import zipfile
from xml.sax.saxutils import escape

from .document import blocks

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_FIXED_TIME = (2024, 1, 1, 0, 0, 0)  # zip entry times are fixed so the same brief gives the same bytes

CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '</Types>')
RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '</Relationships>')
DOC_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    '</Relationships>')
STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:styles %s>'
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/>'
    '<w:sz w:val="21"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="80" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="120"/></w:pPr>'
    '<w:rPr><w:b/><w:sz w:val="40"/><w:color w:val="0F172A"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
    '<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="28"/><w:color w:val="1E3A8A"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Note"><w:name w:val="Note"/><w:basedOn w:val="Normal"/><w:rPr><w:i/><w:color w:val="475569"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Source"><w:name w:val="Source"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="567"/><w:spacing w:after="120"/></w:pPr>'
    '<w:rPr><w:i/><w:sz w:val="19"/><w:color w:val="475569"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Entry"><w:name w:val="Entry"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="283" w:hanging="283"/><w:spacing w:after="20"/></w:pPr></w:style>'
    '</w:styles>' % _W)

_TAG_COLOR = {"confirmed": "15803D", "reply": "15803D", "unclear": "B45309", "missing": "B91C1C", "user": "1D4ED8", "tension": "6D28D9"}


def _run(text, bold=False, italic=False, color=None):
    props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + ('<w:color w:val="%s"/>' % color if color else "")
    return '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % ("<w:rPr>%s</w:rPr>" % props if props else "", escape(_xml_safe(text)))


def _xml_safe(text):
    # XML 1.0 cannot hold most control characters; tabs and new lines stay.
    return "".join(c for c in str(text) if c in "\t\n" or ord(c) >= 32)


def _p(runs, style=None):
    ppr = '<w:pPr><w:pStyle w:val="%s"/></w:pPr>' % style if style else ""
    return "<w:p>%s%s</w:p>" % (ppr, "".join(runs))


def render_docx(brief_sections, checklist=(), questions=(), meta=None):
    body = []
    for kind, d in blocks(brief_sections, checklist, questions, meta):
        if kind == "title":
            body.append(_p([_run(d)], "Title"))
        elif kind == "note":
            body.append(_p([_run(d)], "Note"))
        elif kind == "heading":
            body.append(_p([_run(d)], "Heading2"))
        elif kind == "para":
            body.append(_p([_run(d, italic=True, color="475569")], "Entry"))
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
                'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>') % (_W, "".join(body))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in (("[Content_Types].xml", CONTENT_TYPES), ("_rels/.rels", RELS),
                           ("word/_rels/document.xml.rels", DOC_RELS), ("word/styles.xml", STYLES),
                           ("word/document.xml", document)):
            z.writestr(zipfile.ZipInfo(name, _FIXED_TIME), data.encode("utf-8"), zipfile.ZIP_DEFLATED)
    return buf.getvalue()
