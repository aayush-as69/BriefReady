"""PDF and Word exports: written locally with the standard library, complete, escaped and deterministic."""
import base64
import io
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

import pytest

import app as flask_app
from briefready import brief as brief_mod, docx_export, files, pdf_export, service

REQUEST = ("Hi! I need a modern website for my bakery. Something simple but nice, ASAP if possible. "
           "It should have a contact form and an online menu. Budget is $2,000. Thanks, Sara")
H = {"Content-Type": "application/json", "X-BriefReady": "1"}


def _parts(text=REQUEST):
    a = service.analyze(text)
    return (brief_mod.sanitize_brief(a["brief"]), brief_mod.sanitize_checklist(a["checklist"]),
            brief_mod.sanitize_questions(a["questions"]), {"mode_label": "Rules-only mode", "verified_quotes": "9/9"})


def _pdf_text(raw, tmp_path):
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext is not installed")
    p = tmp_path / "b.pdf"
    p.write_bytes(raw)
    return subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True, check=True).stdout


def test_pdf_is_well_formed():
    raw = pdf_export.render_pdf(*_parts())
    assert raw.startswith(b"%PDF-1.4") and raw.rstrip().endswith(b"%%EOF")
    xref = int(re.search(rb"startxref\n(\d+)", raw).group(1))
    assert raw[xref:xref + 4] == b"xref"
    for n, off in enumerate(re.findall(rb"(\d{10}) 00000 n", raw), 1):
        assert raw[int(off):].startswith(b"%d 0 obj" % n)


def test_pdf_holds_every_section_quote_and_tbc(tmp_path):
    secs, checklist, questions, meta = _parts()
    text = re.sub(r"\s+", " ", _pdf_text(pdf_export.render_pdf(secs, checklist, questions, meta), tmp_path))
    for n, (_, title) in enumerate(brief_mod.SECTIONS, 1):
        assert "%d. %s" % (n, title) in text
    for sec in secs:
        for it in sec["items"]:
            if it["quote"]:
                assert "Source: “%s”" % it["quote"] in text
    assert "To be confirmed — no supporting statement found." in text
    assert "Deliverables checklist" in text and "Questions for the client" in text
    assert questions[0]["text"][:40] in text and "Page 1 of" in text


def test_pdf_wraps_long_text_and_escapes_pdf_syntax(tmp_path):
    secs, *_ = _parts()
    secs[0]["items"].append({"text": "Use (brackets) and back\\slashes " + "word " * 300 + "x" * 200, "label": "user",
                             "quote": None, "start": None, "end": None, "doc": None, "edited": False, "importance": "must"})
    raw = pdf_export.render_pdf(secs)
    lay = pdf_export._Layout()
    lay.para([("R", "x" * 400)])
    assert all(x + pdf_export._width("".join(r[1] for r in runs), "R", size) <= pdf_export.PAGE_W - pdf_export.MARGIN + 0.5
               for x, _, size, runs in lay.pages[0])
    text = _pdf_text(raw, tmp_path)
    assert "Use (brackets) and back\\slashes" in text and "User-added · Must have" in text
    assert raw.count(b"/Type /Page ") >= 2  # long content flows onto further pages


def test_pdf_refuses_characters_it_cannot_draw_instead_of_substituting():
    secs, *_ = _parts("I need a logo. Budget is ₹50,000.")
    with pytest.raises(pdf_export.UnsupportedText) as exc:
        pdf_export.render_pdf(secs)
    assert "₹" in exc.value.chars


def test_docx_is_valid_word_xml_with_escaped_text_and_full_unicode():
    secs, checklist, questions, meta = _parts("I need a logo. Budget is ₹50,000.")
    secs[0]["items"].append({"text": "<script>alert(1)</script> & \x07bell", "label": "user", "quote": None, "start": None,
                             "end": None, "doc": None, "edited": False, "importance": None})
    raw = docx_export.render_docx(secs, checklist, questions, meta)
    z = zipfile.ZipFile(io.BytesIO(raw))
    assert {"[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml"} <= set(z.namelist())
    for name in z.namelist():
        if name.endswith((".xml", ".rels")):
            ET.fromstring(z.read(name))  # every XML part is well-formed
    assert "word/media/logo.png" in z.namelist() and z.read("word/media/logo.png")[:4] == b"\x89PNG"
    assert "PAGE" in z.read("word/footer1.xml").decode()  # page numbers in the footer
    doc = z.read("word/document.xml").decode()
    assert "&lt;script&gt;" in doc and "<script>" not in doc and "\x07" not in doc
    # BriefReady's own upload reader opens it: the round trip keeps the rupee sign and every quote
    text = files.extract_text("brief.docx", raw, 20000)["text"]
    assert "₹50,000" in text and "To be confirmed" in text and "Questions for the client" in text


def test_exports_are_deterministic():
    p = _parts()
    assert pdf_export.render_pdf(*p) == pdf_export.render_pdf(*p)
    assert docx_export.render_docx(*p) == docx_export.render_docx(*p)


def test_export_api_returns_binary_as_base64_and_explains_pdf_limits():
    c = flask_app.app.test_client()
    a = service.analyze(REQUEST)
    body = {"brief": a["brief"], "checklist": a["checklist"], "questions": a["questions"]}
    r = c.post("/api/export", headers=H, json=dict(body, format="pdf")).get_json()
    assert r["mime"] == "application/pdf" and base64.b64decode(r["content_base64"]).startswith(b"%PDF")
    r = c.post("/api/export", headers=H, json=dict(body, format="docx")).get_json()
    assert r["filename"] == "briefready-brief.docx" and base64.b64decode(r["content_base64"])[:2] == b"PK"
    assert c.post("/api/export", headers=H, json=dict(body, format="pdf", section="budget")).status_code == 400
    assert c.post("/api/export", headers=H, json=dict(body, format="rtf")).status_code == 400
    rupee = service.analyze("I need a logo. Budget is ₹50,000.")
    r = c.post("/api/export", headers=H, json={"format": "pdf", "brief": rupee["brief"]})
    assert r.status_code == 422 and r.get_json()["code"] == "pdf_unsupported_text" and "₹" in r.get_json()["characters"]
    assert c.post("/api/export", json=dict(body, format="pdf")).status_code == 403


def _payload(text=REQUEST):
    a = service.analyze(text)
    return {"brief": a["brief"], "checklist": a["checklist"], "questions": a["questions"], "documents": {"request": text},
            "meta": {"title": "Bakery website", "date": "8 December 2026", "replies": 0, "open_questions": 4,
                     "mode_label": "Rules-only mode", "verified_quotes": "9/9"}}


def test_export_rechecks_quotes_against_the_source_and_never_passes_a_forged_quote_as_client_stated():
    c = flask_app.app.test_client()
    body = _payload()
    first = next(it for sec in body["brief"]["sections"] for it in sec["items"] if it["label"] == "confirmed")
    first["quote"] = "a forged promise"  # the browser could send anything
    md = c.post("/api/export", headers=H, json=dict(body, format="md")).get_json()["content"]
    assert "Awaiting confirmation" in md and "a forged promise" in md and UNVERIFIED in md
    assert "Quotes re-checked for this export | %d of %d found" % (_quoted(body) - 1, _quoted(body)) in md
    txt = c.post("/api/export", headers=H, json=dict(body, format="txt")).get_json()["content"]
    assert "[AWAITING CONFIRMATION]" in txt


def _quoted(body):
    rows = [it for sec in body["brief"]["sections"] for it in sec["items"] if it.get("quote") and it["label"] != "user"]
    return len(rows) + len([k for k in body["checklist"] if k.get("quote")])


UNVERIFIED = brief_mod.UNVERIFIED_NOTE


def test_export_without_documents_is_not_described_as_rechecked():
    secs, checklist, questions, meta = _parts()
    _, md = brief_mod.render_export(secs, checklist, questions, brief_mod.sanitize_meta(meta), "md")
    assert "re-checked" not in md and "\u2753 Awaiting confirmation" not in md and "Awaiting confirmation: 0" in md


def test_exports_carry_a_metadata_block_status_summary_and_grouped_questions(tmp_path):
    c = flask_app.app.test_client()
    body = _payload()
    body["questions"] = [dict(q, group="budget" if i == 0 else "scope") for i, q in enumerate(body["questions"])]
    md = c.post("/api/export", headers=H, json=dict(body, format="md")).get_json()["content"]
    assert md.startswith("# Project Brief") and "| Project | Bakery website |" in md and "| Prepared | 8 December 2026 |" in md
    assert "**Status.** Client wording:" in md and "### Budget" in md and "### Scope" in md
    assert md.index("### Budget") < md.index("### Scope")
    txt = c.post("/api/export", headers=H, json=dict(body, format="txt")).get_json()["content"]
    assert "Project:" in txt and "Bakery website" in txt and "  BUDGET" in txt
    raw = base64.b64decode(c.post("/api/export", headers=H, json=dict(body, format="pdf")).get_json()["content_base64"])
    assert b"/Subtype /Image" in raw  # the logo is embedded
    text = re.sub(r"\s+", " ", _pdf_text(raw, tmp_path))
    assert "Status of the brief" in text and "Bakery website" in text and "Quotes re-checked for this export" in text
    assert "Budget" in text and "Page 1 of" in text


def test_meta_and_question_groups_are_whitelisted():
    meta = brief_mod.sanitize_meta({"title": "x" * 500, "replies": "9", "open_questions": -1, "evil": "<b>"})
    assert len(meta["title"]) == 120 and meta["replies"] is None and meta["open_questions"] is None and "evil" not in meta
    qs = brief_mod.sanitize_questions([{"text": "a", "group": "../etc"}, {"text": "b", "group": "timeline"}])
    assert [q["group"] for q in qs] == [None, "timeline"]


def test_sign_offs_appear_in_every_format_and_stale_ones_say_so(tmp_path):
    a = service.analyze(REQUEST)
    raw = a["brief"]
    entry = next(i for s in raw["sections"] for i in s["items"] if i["label"] == "confirmed")
    entry["signoffs"] = [{"name": "Sara", "role": "Client", "date": "9 December 2026", "current": True},
                         {"name": "Tom", "role": "Client", "date": "1 December 2026", "current": False},
                         {"name": "", "role": "x"}, "junk"]
    secs = brief_mod.sanitize_brief(raw)
    line = "Signed off by Sara (Client) on 9 December 2026; Tom (Client) on 1 December 2026, for an earlier wording."
    assert line in brief_mod.render_export(secs, fmt="md")[1]
    assert line in brief_mod.render_export(secs, fmt="txt")[1]
    docx = docx_export.render_docx(secs, [], [], {})
    assert "Signed off by Sara (Client)" in files.extract_text("b.docx", docx, 20000)["text"]
    text = _pdf_text(pdf_export.render_pdf(secs, [], [], {}), tmp_path)
    assert "Signed off by Sara" in re.sub(r"\s+", " ", text)
