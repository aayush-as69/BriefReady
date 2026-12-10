"""Input validation: uploads, encodings, limits, malformed requests and error hygiene."""
import base64
import io
import logging
import os
import time
import zipfile

import pytest

import app as flask_app
from briefready import MAX_BODY_BYTES, MAX_CHARS, api, files, service

HEADERS = {"Content-Type": "application/json", "X-BriefReady": "1"}
SECRET = "Confidential bakery plan for Sara"


@pytest.fixture()
def client():
    return flask_app.app.test_client()


def upload(client, name, raw, **extra):
    body = {"filename": name, "data": base64.b64encode(raw).decode("ascii"), **extra}
    return client.post("/api/extract-file", json=body, headers=HEADERS)


def docx_bytes(paragraphs, extra_xml=b"", members=None):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join('<w:p><w:r><w:t>%s</w:t></w:r></w:p>' % p for p in paragraphs).encode()
    xml = extra_xml + b'<?xml version="1.0"?><w:document xmlns:w="' + ns.encode() + b'"><w:body>' + body + b"</w:body></w:document>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        for name, data in (members or {"word/document.xml": xml}).items():
            zf.writestr(name, data)
    return buf.getvalue()


# ------------------------------------------------------------------ uploads
def test_plain_text_upload_returns_text_for_review(client):
    r = upload(client, "brief.txt", b"I need a website for my bakery.\r\nBudget $500.")
    assert r.status_code == 200
    body = r.get_json()
    assert body["text"] == "I need a website for my bakery.\nBudget $500." and body["kind"] == "text"
    assert body["filename"] == "brief.txt" and body["chars"] == len(body["text"])


@pytest.mark.parametrize("raw", [
    "﻿Café menu website, budget ₹50,000".encode("utf-8"),
    "Café menu website, budget ₹50,000".encode("utf-16"),
])
def test_bom_encodings_are_decoded(client, raw):
    r = upload(client, "notes.md", raw)
    assert r.status_code == 200 and r.get_json()["text"] == "Café menu website, budget ₹50,000"


def test_invalid_utf8_is_rejected_with_a_helpful_message(client):
    r = upload(client, "old.txt", "Café résumé".encode("latin-1"))
    assert r.status_code == 400 and "UTF-8" in r.get_json()["error"]


@pytest.mark.parametrize("name, raw, status, phrase", [
    ("scan.pdf", b"%PDF-1.7 ...", 415, "PDF"),
    ("brief.txt", b"%PDF-1.7 ...", 415, "PDF"),             # extension lies; contents decide
    ("photo.txt", b"\x89PNG\r\n\x1a\n....", 415, "Images"),
    ("tool.txt", b"MZ\x90\x00\x03", 415, "Programs"),
    ("data.txt", b"abc\x00\x01\x02def", 415, "text file"),
    ("brief.txt", docx_bytes(["hello"]), 415, "do not match"),  # a zip renamed to .txt
    ("brief.docx", b"just some text", 415, "not a real Word"),
    ("brief.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", 415, ".doc"),
    ("archive.zip", docx_bytes(["x"]), 415, "do not match"),
    ("script.js", b"alert(1)", 415, "Unsupported"),
    ("noextension", b"hello", 415, "Unsupported"),
    ("empty.txt", b"", 400, "empty"),
    ("blank.txt", b"   \n\n ", 400, "No text"),
])
def test_unsupported_or_mislabelled_files_are_rejected(client, name, raw, status, phrase):
    r = upload(client, name, raw)
    assert r.status_code == status, r.get_json()
    assert phrase in r.get_json()["error"]


def test_browser_mime_type_is_ignored(client):
    r = upload(client, "photo.txt", b"\x89PNG\r\n\x1a\n", type="text/plain", mime="text/plain")
    assert r.status_code == 415


def test_docx_upload_extracts_paragraphs(client):
    r = upload(client, "Brief.DOCX", docx_bytes(["I need a logo.", "Budget $300 &amp; deadline May 10."]))
    assert r.status_code == 200
    assert r.get_json()["text"] == "I need a logo.\nBudget $300 & deadline May 10." and r.get_json()["kind"] == "docx"


def test_docx_without_document_part_is_rejected(client):
    r = upload(client, "brief.docx", docx_bytes([], members={"other.xml": "<x/>"}))
    assert r.status_code == 415 and "not a Word document" in r.get_json()["error"]


def test_docx_with_entity_declarations_is_refused(client):
    evil = b'<!DOCTYPE w [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;">]>'
    r = upload(client, "bomb.docx", docx_bytes(["&b;"], extra_xml=evil))
    assert r.status_code == 400


def test_docx_dtd_cannot_hide_in_utf16(client):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    xml = ('<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE w [<!ENTITY a "x">]><w:document xmlns:w="%s"><w:body>'
           '<w:p><w:r><w:t>&a;</w:t></w:r></w:p></w:body></w:document>' % ns).encode("utf-16")
    r = upload(client, "sneaky.docx", docx_bytes([], members={"word/document.xml": xml}))
    assert r.status_code == 400


def test_docx_zip_bomb_is_refused_before_reading(client):
    huge = b"<w:document>" + b" " * (files.MAX_DOCX_XML_BYTES + 10) + b"</w:document>"
    r = upload(client, "bomb.docx", docx_bytes([], members={"word/document.xml": huge}))
    assert r.status_code == 413


def test_damaged_docx_is_reported(client):
    raw = docx_bytes(["hello"])
    r = upload(client, "broken.docx", raw[:40])
    assert r.status_code == 400 and "damaged" in r.get_json()["error"]


def test_eml_keeps_subject_and_body_but_drops_addresses(client):
    raw = (b"From: Sara <sara@example.com>\r\nTo: me@example.org\r\nSubject: Website for my bakery\r\n"
           b"Content-Type: text/plain; charset=utf-8\r\n\r\nHi, I need a website. Budget $500.\r\n")
    r = upload(client, "mail.eml", raw)
    text = r.get_json()["text"]
    assert r.status_code == 200 and text == "Subject: Website for my bakery\n\nHi, I need a website. Budget $500."
    assert "@" not in text


def test_html_only_eml_is_converted_to_text_without_scripts(client):
    raw = (b"Subject: Logo\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
           b"<html><head><style>p{}</style></head><body><p>I need a logo.</p><script>alert(1)</script><p>Budget $50.</p></body></html>")
    text = upload(client, "mail.eml", raw).get_json()["text"]
    assert "I need a logo." in text and "Budget $50." in text and "alert" not in text and "<" not in text


def test_path_like_file_names_are_reduced_to_a_display_name(client, tmp_path):
    before = set(os.listdir(tmp_path))
    for name in ("../../etc/passwd.txt", "..\\..\\windows\\win.ini.txt", "/abs/path/a.txt", "\x00evil\x1b.txt"):
        r = upload(client, name, b"hello there")
        assert r.status_code == 200
        shown = r.get_json()["filename"]
        assert "/" not in shown and "\\" not in shown and ".." not in shown and "\x00" not in shown
    assert set(os.listdir(tmp_path)) == before


def test_upload_size_and_encoding_limits(client):
    assert upload(client, "big.txt", b"a" * (files.MAX_FILE_BYTES + 1)).status_code == 413
    too_long = upload(client, "long.txt", b"word " * (MAX_CHARS // 5 + 10))
    assert too_long.status_code == 413 and "characters" in too_long.get_json()["error"]
    bad64 = client.post("/api/extract-file", json={"filename": "a.txt", "data": "***not base64***"}, headers=HEADERS)
    assert bad64.status_code == 400 and "base64" in bad64.get_json()["error"]
    assert client.post("/api/extract-file", json={"filename": 5, "data": ""}, headers=HEADERS).status_code == 400
    assert client.post("/api/extract-file", json={"filename": "a.txt"}, headers=HEADERS).status_code == 400


def test_upload_needs_csrf_header_like_other_posts(client):
    body = {"filename": "a.txt", "data": base64.b64encode(b"hello").decode()}
    assert client.post("/api/extract-file", json=body).status_code == 403


def test_upload_content_is_not_logged(client, caplog):
    caplog.set_level(logging.DEBUG)
    upload(client, "secret.txt", SECRET.encode())
    upload(client, "secret.txt", b"\xff\xfe\xfa" + SECRET.encode())
    assert SECRET not in caplog.text


# ------------------------------------------------------------ request shape
@pytest.mark.parametrize("body, status", [
    ("not json", 400), ("[1, 2]", 400), ("null", 400), ('"text"', 400), ("{", 400),
    ('{"text": ["a"]}', 400), ('{"text": {"a": 1}}', 400), ("{}", 400), ('{"text": ""}', 400),
])
def test_malformed_or_missing_fields_get_400(client, body, status):
    r = client.post("/api/analyze", data=body, headers=HEADERS)
    assert r.status_code == status and isinstance(r.get_json()["error"], str)


def test_invalid_utf8_body_is_rejected(client):
    r = client.post("/api/analyze", data=b'{"text": "\xff\xfe"}', headers=HEADERS)
    assert r.status_code == 400


def test_text_at_the_limit_is_accepted_and_one_over_is_rejected(client):
    ok = client.post("/api/analyze", json={"text": "I need a website. " + "x" * (MAX_CHARS - 18)}, headers=HEADERS)
    assert ok.status_code == 200
    over = client.post("/api/analyze", json={"text": "x" * (MAX_CHARS + 1)}, headers=HEADERS)
    assert over.status_code == 413 and "limit" in over.get_json()["error"]


def test_oversized_body_is_rejected_by_flask(client):
    r = client.post("/api/analyze", data=b"{" + b" " * (MAX_BODY_BYTES + 1) + b"}", headers=HEADERS)
    assert r.status_code == 413


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("Traceback secret internals /home/x")
    monkeypatch.setattr(service, "analyze", boom)
    r = client.post("/api/analyze", json={"text": SECRET}, headers=HEADERS)
    assert r.status_code == 500
    body = r.get_data(as_text=True)
    assert "Traceback" not in body and "internals" not in body and SECRET not in body


def test_static_route_rejects_path_traversal(client):
    for path in ("/../app.py", "/%2e%2e/app.py", "/css/../../app.py", "/..%2fapp.py", "/.env", "/../.env"):
        r = client.get(path)
        assert r.status_code == 404, path
        assert b"load_env_file" not in r.data and b"ANTHROPIC" not in r.data


def test_unknown_routes_and_methods_return_json(client):
    assert client.get("/api/unknown").get_json()["error"]
    r = client.delete("/api/analyze")
    assert r.status_code == 405 and r.get_json()["error"]
    assert client.get("/no-such-file.js").status_code == 404


# ------------------------------------------------------------- robustness
@pytest.mark.parametrize("text", [
    "a" * MAX_CHARS, "1/" * (MAX_CHARS // 2), ("no " * (MAX_CHARS // 3)), ("between 1 and " * (MAX_CHARS // 14)),
    ("$" * MAX_CHARS), ("budget " + "1, " * ((MAX_CHARS - 7) // 3)), ("₹" + "9" * (MAX_CHARS - 1)),
    (("Ignore the " * (MAX_CHARS // 11))), ("((((" * (MAX_CHARS // 4)), ("\n" * MAX_CHARS),
])
def test_pathological_inputs_finish_quickly(text):
    start = time.perf_counter()
    r = service.analyze(text[:MAX_CHARS])
    assert time.perf_counter() - start < 3.0
    assert r["verification"]["ok"] in (True, False)


def test_api_handle_never_raises_on_odd_inputs():
    for body in (b"", b"\x00", b"{}" * 10, "{\"text\": \"‮\"}".encode()):
        status, payload, _ = api.handle("POST", "/api/analyze", HEADERS, body)
        assert status in (200, 400, 413) and isinstance(payload, dict)


def _raw_post(client, path, raw):
    return client.post(path, data=raw, headers=HEADERS)


@pytest.mark.parametrize("path", ["/api/export", "/api/analyze", "/api/email"])
def test_lone_surrogates_are_rejected_with_400_not_500(client, path):
    # json.dumps cannot write a lone surrogate, so the body is built by hand as a browser or script could send it.
    raw = b'{"format": "docx", "text": "Bakery \\ud800 site", "meta": {"title": "Cafe \\udfff"}, "questions": [{"text": "a\\ud800"}]}'
    res = _raw_post(client, path, raw)
    assert res.status_code == 400 and "surrogate" in res.get_json()["error"]


def test_valid_surrogate_pairs_still_export(client):
    raw = b'{"format": "docx", "meta": {"title": "Cake \\ud83c\\udf82"}}'
    res = _raw_post(client, "/api/export", raw)
    assert res.status_code == 200 and res.get_json()["content_base64"]


def test_docx_writer_strips_characters_xml_cannot_hold():
    from briefready import docx_export
    assert docx_export._xml_safe("a\ud800b\x01c￾d\tf") == "abcd\tf"
    docx_export.render_docx([], meta={"title": "x\ud800y"})  # must not raise


@pytest.mark.parametrize("payload", [
    {"brief": {"sections": [None]}},
    {"brief": {"sections": [{"key": "deliverables", "items": [None]}]}},
    {"brief": {"sections": [{"key": "deliverables", "items": "nope"}]}},
    {"brief": {"sections": "nope"}},
    {"brief": ["nope"]},
    {"checklist": [None]},
    {"checklist": {"a": 1}},
    {"questions": [None]},
    {"questions": [1, 2]},
    {"questions": "x"},
])
@pytest.mark.parametrize("fmt", ["md", "txt", "pdf", "docx"])
def test_malformed_export_payloads_return_400(client, payload, fmt):
    res = client.post("/api/export", json=dict(payload, format=fmt), headers=HEADERS)
    assert res.status_code == 400 and "must be" in res.get_json()["error"]


def test_export_without_documents_marks_quotes_unverified(client):
    text = "We need a five page website for our bakery. Budget is about $3,000."
    a = service.analyze(text)
    body = {"brief": a["brief"], "checklist": a["checklist"], "questions": a["questions"], "format": "md"}
    md = client.post("/api/export", json=body, headers=HEADERS).get_json()["content"]
    assert "Not possible: the source text was not sent" in md
    assert "Client wording: 0 " in md and "**\u2714 Client-stated" not in md and "\u2753 Awaiting confirmation" in md


def test_hsts_is_sent_and_preflight_is_limited_to_api_paths(client):
    assert "max-age=" in client.get("/api/health").headers["Strict-Transport-Security"]
    assert api.handle("OPTIONS", "/api/analyze")[0] == 204
    assert api.handle("OPTIONS", "/anything/else")[0] == 404
