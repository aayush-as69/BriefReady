"""Framework-neutral JSON API.

``handle`` takes plain values and returns ``(status, payload, headers)``. Flask
(``app.py``) and the Node bridge used by the preview host (``bridge.py``) both
call it, so validation, CSRF checks and rate limiting live in exactly one place.

Request bodies are never logged or stored.
"""
import base64
import binascii
import json
import os
import re
import threading
import time
from urllib.parse import urlparse

from . import MAX_BODY_BYTES, MAX_CHARS, __version__
from . import ai as ai_mod
from . import answerback, brief as brief_mod, diagnostics, docx_export, email_draft, files, pdf_export, service, taxonomy
from .samples import SAMPLES

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
                               "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # Browsers ignore HSTS on plain-http responses, so local http://127.0.0.1 development is unaffected.
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}
API_PATHS = ("/api/analyze", "/api/answer", "/api/export", "/api/extract-file", "/api/email", "/api/config", "/api/samples", "/api/health")
CSRF_HEADER = "x-briefready"


class RateLimiter:
    """Small in-memory sliding-window limiter (per client address).

    Addresses that have been quiet for a whole window are dropped once per window, and the table never holds more
    than ``max_keys`` addresses, so many distinct clients cannot grow memory without bound.
    """

    def __init__(self, limit, window=60.0, max_keys=10000):
        self.limit, self.window, self.hits, self.lock = limit, window, {}, threading.Lock()
        self.max_keys, self.last_sweep = max_keys, None

    def _sweep(self, now):
        self.hits = {k: v for k, v in self.hits.items() if v and now - v[-1] < self.window}
        if len(self.hits) >= self.max_keys:  # still full of active clients: forget the least recently seen
            keep = sorted(self.hits, key=lambda k: self.hits[k][-1], reverse=True)[: self.max_keys // 2]
            self.hits = {k: self.hits[k] for k in keep}
        self.last_sweep = now

    def allow(self, key, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            if self.last_sweep is None:
                self.last_sweep = now
            if now - self.last_sweep >= self.window or (key not in self.hits and len(self.hits) >= self.max_keys):
                self._sweep(now)
            recent = [t for t in self.hits.get(key, []) if now - t < self.window]
            if len(recent) >= self.limit:
                self.hits[key] = recent
                return False
            recent.append(now)
            self.hits[key] = recent
            return True


# An invalid value falls back to the default instead of stopping the server; the doctor and the full health check report it.
AI_LIMITER = RateLimiter(diagnostics.env_int("RATE_LIMIT_AI_PER_MINUTE", 6))
API_LIMITER = RateLimiter(diagnostics.env_int("RATE_LIMIT_API_PER_MINUTE", 120))


class ApiError(Exception):
    def __init__(self, status, message, **extra):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


def allowed_origins():
    return [o.strip().rstrip("/") for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]


def cors_headers(headers):
    origin = (headers.get("origin") or "").rstrip("/")
    return {"Access-Control-Allow-Origin": origin, "Vary": "Origin", "Access-Control-Allow-Headers": "content-type, x-briefready",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Max-Age": "600"} if origin and origin in allowed_origins() else {}


def _check_origin(headers):
    """Reject cross-site browser requests (CSRF). Same-origin and non-browser clients pass."""
    origin = headers.get("origin")
    if not origin:
        return
    host = (headers.get("host") or "").lower()
    try:
        netloc = urlparse(origin).netloc.lower()
    except ValueError:
        raise ApiError(403, "Invalid Origin header.")
    if netloc != host and origin.rstrip("/") not in allowed_origins():
        raise ApiError(403, "Cross-origin requests are not allowed.")


def _text(data, key, required=True):
    value = data.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise ApiError(400, "'%s' must be a string." % key)
    if "\x00" in value:
        raise ApiError(400, "'%s' contains invalid characters." % key)
    if required and not value.strip():
        raise ApiError(400, "Please paste some text first. The request is empty.")
    if len(value) > MAX_CHARS:
        raise ApiError(413, "'%s' is too long (%d characters; the limit is %d)." % (key, len(value), MAX_CHARS))
    return value


_ITEM_KEYS = {"id", "label", "category", "kind", "text", "quote", "start", "end", "doc", "source", "verified", "priority",
              "explanation", "why_it_matters", "question", "value", "project_type", "vague_id", "history", "occurrences",
              "must_contain", "decision_id", "verification", "category_label", "other_spans", "status"}
_ID_RE = re.compile(r"^[cum]\d{1,4}$")
_DOC_RE = re.compile(r"^(?:request|reply-\d{1,3})$")


def _sanitize_evidence(ev, extra=()):
    """One piece of round-tripped evidence: typed fields only. Quotes are re-verified by answerback."""
    if not isinstance(ev, dict):
        return None
    out = {}
    for k in ("quote",) + tuple(extra):
        v = ev.get(k)
        out[k] = v[:700] if isinstance(v, str) else None
    for k in ("start", "end"):
        v = ev.get(k)
        out[k] = v if isinstance(v, int) and not isinstance(v, bool) else None
    doc = ev.get("doc")
    out["doc"] = doc if isinstance(doc, str) and _DOC_RE.match(doc) else None
    return out


def _sanitize_evidence_list(raw, limit, extra=()):
    if not isinstance(raw, list):
        return []
    return [e for e in (_sanitize_evidence(x, extra) for x in raw[:limit]) if e is not None]


def _sanitize_retracted(raw):
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 300:
        raise ApiError(400, "'analysis.retracted' must be a list of at most 300 records.")
    cats = set(taxonomy.DECISION_BY_ID) | {"context"}
    out = []
    for rec in raw:
        if not isinstance(rec, dict) or rec.get("category") not in cats:
            continue
        rid = rec.get("id")
        out.append({
            "id": rid if isinstance(rid, str) and _ID_RE.match(rid) else None,
            "category": rec["category"], "category_label": taxonomy.label_for(rec["category"]),
            "at": rec.get("at")[:40] if isinstance(rec.get("at"), str) else None,
            "original": _sanitize_evidence(rec.get("original"), ("label", "kind")),
            "retraction": _sanitize_evidence(rec.get("retraction")),
        })
    return out


def _sanitize_items(raw):
    if not isinstance(raw, list) or len(raw) > 300:
        raise ApiError(400, "'analysis.items' must be a list of at most 300 items.")
    cats = set(taxonomy.DECISION_BY_ID) | {"context"}
    out = []
    for it in raw:
        if not isinstance(it, dict):
            raise ApiError(400, "Invalid analysis item.")
        clean = {k: v for k, v in it.items() if k in _ITEM_KEYS}
        if not isinstance(clean.get("id"), str) or not _ID_RE.match(clean["id"]) or clean.get("category") not in cats:
            raise ApiError(400, "Invalid analysis item id or category.")
        for k in ("text", "quote", "explanation", "why_it_matters", "question"):
            if clean.get(k) is not None and not isinstance(clean[k], str):
                raise ApiError(400, "Invalid analysis item field '%s'." % k)
            if isinstance(clean.get(k), str):
                clean[k] = clean[k][:700]
        if clean.get("doc") is not None and not (isinstance(clean["doc"], str) and _DOC_RE.match(clean["doc"])):
            raise ApiError(400, "Invalid document id.")
        if not isinstance(clean.get("kind"), str):
            clean["kind"] = "unknown"
        clean["kind"] = clean["kind"][:20]
        clean["value"] = clean["value"] if isinstance(clean.get("value"), dict) else None
        clean["must_contain"] = [s for s in clean.get("must_contain", []) if isinstance(s, str)][:5] if isinstance(clean.get("must_contain"), list) else []
        clean["history"] = _sanitize_evidence_list(clean.get("history"), 20, ("label", "kind", "event"))
        if clean.get("status") not in ("corrected",):
            clean.pop("status", None)
        clean.setdefault("occurrences", 1)
        out.append(clean)
    return out


def _json_body(body):
    if len(body) > MAX_BODY_BYTES:
        raise ApiError(413, "Request body is too large.")
    try:
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, "Request body must be valid JSON.")
    if not isinstance(data, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    try:
        # JSON may escape a lone UTF-16 surrogate (\ud800), which no UTF-8 output (DOCX, PDF, JSON) can hold.
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise ApiError(400, "Request contains invalid Unicode (an unpaired surrogate).")
    return data


def _reference_date(data):
    """The user's local date (ISO) for explaining relative dates; anything else falls back to today."""
    value = data.get("reference_date")
    return value if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None


def _email(data):
    raw = data.get("questions")
    if not isinstance(raw, list) or len(raw) > 50:
        raise ApiError(400, "'questions' must be a list of at most 50 questions.")
    questions = []
    for q in raw:
        if not isinstance(q, dict) or not isinstance(q.get("text"), str):
            raise ApiError(400, "Each question needs a 'text' string.")
        questions.append({
            "text": q["text"][:700],
            "category": q.get("category") if isinstance(q.get("category"), str) else "",
            "priority": q.get("priority") if q.get("priority") in ("critical", "high", "medium", "low") else "medium",
            "answered": q.get("answered") is True,
        })
    opt = {k: (data.get(k)[:120] if isinstance(data.get(k), str) else None) for k in ("deliverable", "client_name", "sender_name")}
    return email_draft.build_email(questions, **opt)


def _extract_file(data):
    name = data.get("filename")
    payload = data.get("data")
    if not isinstance(name, str) or len(name) > 255:
        raise ApiError(400, "'filename' must be a string of at most 255 characters.")
    if not isinstance(payload, str):
        raise ApiError(400, "'data' must be the file content encoded as base64.")
    if len(payload) > (files.MAX_FILE_BYTES * 4) // 3 + 8:
        raise ApiError(413, "The file is larger than %d KB. Paste the relevant part of the text instead." % (files.MAX_FILE_BYTES // 1000))
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise ApiError(400, "The upload was damaged in transit (invalid base64). Please try again.")
    try:
        return files.extract_text(name, raw, MAX_CHARS)
    except files.FileError as err:
        raise ApiError(err.status, err.message)


def _analyze(data, client):
    text = _text(data, "text")
    mode = data.get("mode")
    if mode is not None and mode not in service.MODES:
        raise ApiError(400, "'mode' must be 'rules', 'hybrid' or 'model'.")
    mode = mode or ("hybrid" if data.get("use_ai") else "rules")
    if mode != "rules" and not AI_LIMITER.allow(client):
        raise ApiError(429, "Too many AI requests. Please wait a minute and try again, or use rules-only mode.")
    return service.analyze(text, mode=mode, reference_date=_reference_date(data))


def _answer(data):
    reply = _text(data, "reply")
    doc_id = data.get("doc_id")
    if not isinstance(doc_id, str) or not re.match(r"^reply-\d{1,3}$", doc_id):
        raise ApiError(400, "'doc_id' must look like 'reply-1'.")
    docs_in = data.get("documents")
    if not isinstance(docs_in, dict) or "request" not in docs_in or len(docs_in) > 20:
        raise ApiError(400, "'documents' must include the original request.")
    docs = {}
    for k, v in docs_in.items():
        if not _DOC_RE.match(str(k)) or not isinstance(v, str) or len(v) > MAX_CHARS:
            raise ApiError(400, "Invalid document '%s'." % str(k)[:20])
        docs[k] = v
    if doc_id in docs:
        raise ApiError(400, "That reply was already applied.")
    analysis = data.get("analysis")
    if not isinstance(analysis, dict):
        raise ApiError(400, "'analysis' is required.")
    types = [t for t in analysis.get("project_types", []) if isinstance(t, str)][:10] if isinstance(analysis.get("project_types"), list) else []
    clean = {"items": _sanitize_items(analysis.get("items")), "project_types": types,
             "retracted": _sanitize_retracted(analysis.get("retracted")),
             "reference_date": _reference_date(analysis)}
    return answerback.apply_reply(docs, clean, doc_id, reply)


def _export_documents(raw):
    """The source texts sent with an export, used only to re-check quotations. Invalid entries are ignored."""
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in list(raw.items())[:60] if isinstance(k, str) and _DOC_RE.match(k) and isinstance(v, str) and len(v) <= MAX_CHARS}


def _export(data):
    fmt = data.get("format")
    if fmt not in ("md", "txt", "pdf", "docx"):
        raise ApiError(400, "'format' must be 'md', 'txt', 'pdf' or 'docx'.")
    section = data.get("section")
    if section is not None and section not in brief_mod.SECTION_TITLES:
        raise ApiError(400, "Unknown section.")
    try:
        sections = brief_mod.sanitize_brief(data.get("brief"))
        checklist = brief_mod.sanitize_checklist(data.get("checklist"))
        questions = brief_mod.sanitize_questions(data.get("questions"))
    except brief_mod.ExportShapeError as err:
        raise ApiError(400, str(err))
    meta = brief_mod.sanitize_meta(data.get("meta"))
    documents = _export_documents(data.get("documents"))
    checked, failed = brief_mod.reverify(sections, checklist, documents)
    if checked is not None:
        meta["rechecked"] = (checked, failed)
        meta["no_source"] = not documents
    if fmt in ("pdf", "docx"):
        if section is not None:
            raise ApiError(400, "PDF and Word exports always contain the whole brief.")
        args = (sections, checklist, questions, meta)
        if fmt == "docx":
            raw, mime = docx_export.render_docx(*args), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        else:
            try:
                raw, mime = pdf_export.render_pdf(*args), "application/pdf"
            except pdf_export.UnsupportedText as exc:
                raise ApiError(422, "The built-in PDF writer can only draw Western European characters, and this brief "
                                    "contains %s. Use Word (.docx), or your browser's Save as PDF, which keeps every character."
                               % " ".join(exc.chars), code="pdf_unsupported_text", characters=exc.chars)
        return {"filename": "briefready-brief.%s" % fmt, "content_base64": base64.b64encode(raw).decode("ascii"), "mime": mime}
    filename, content = brief_mod.render_export(sections, checklist, questions, meta, fmt, section)
    return {"filename": filename, "content": content, "mime": "text/markdown" if fmt == "md" else "text/plain"}


def handle(method, path, headers=None, body=b"", remote_addr="unknown"):
    """Dispatch an API call. Returns ``(status, payload, extra_headers)``."""
    headers = {k.lower(): v for k, v in (headers or {}).items()}
    extra = cors_headers(headers)
    extra["Cache-Control"] = "no-store"
    path, _, query = path.partition("?")
    path = path.rstrip("/") or "/"
    try:
        if method == "OPTIONS":
            if path not in API_PATHS:
                raise ApiError(404, "Not found.")
            return 204, {}, extra
        if method == "GET":
            if path == "/api/health":
                if "check=full" not in query.split("&"):
                    return 200, {"status": "ok", "version": __version__}, extra  # liveness: cheap, for load balancers
                if not API_LIMITER.allow(remote_addr):
                    raise ApiError(429, "Too many requests. Please wait a minute and try again.")
                report = diagnostics.full_health()  # readiness: runs the engine and export self-tests
                return (200 if report["status"] == "ok" else 503), report, extra
            if path == "/api/config":
                return 200, {"ai_available": ai_mod.is_available(), "ai_model": ai_mod.model_name() if ai_mod.is_available() else None, "max_chars": MAX_CHARS, "version": __version__}, extra
            if path == "/api/samples":
                return 200, {"samples": SAMPLES}, extra
            raise ApiError(404, "Not found.")
        if method == "POST":
            if path not in ("/api/analyze", "/api/answer", "/api/export", "/api/extract-file", "/api/email"):
                raise ApiError(404, "Not found.")
            _check_origin(headers)
            if headers.get(CSRF_HEADER) != "1":
                raise ApiError(403, "Missing X-BriefReady header.")
            if "application/json" not in (headers.get("content-type") or "").lower():
                raise ApiError(415, "Content-Type must be application/json.")
            if not API_LIMITER.allow(remote_addr):
                raise ApiError(429, "Too many requests. Please slow down.")
            data = _json_body(body)
            if path == "/api/analyze":
                return 200, _analyze(data, remote_addr), extra
            if path == "/api/answer":
                return 200, _answer(data), extra
            if path == "/api/extract-file":
                return 200, _extract_file(data), extra
            if path == "/api/email":
                return 200, _email(data), extra
            return 200, _export(data), extra
        raise ApiError(405, "Method not allowed.")
    except ApiError as err:
        return err.status, dict(err.extra, error=err.message), extra
    except Exception:  # never leak internals or request content
        return 500, {"error": "Unexpected server error. Your text was not stored."}, extra
