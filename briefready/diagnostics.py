"""Deployment diagnostics: configuration checks and a self-test of the analysis engine.

Used by ``/api/health?check=full`` and by ``python -m briefready.doctor``. Nothing here reveals a secret,
a file path or client content: values of secrets are reported only as "set" or "not set".
"""
import os
import platform
import re
import time

from . import MAX_BODY_BYTES, MAX_CHARS, __version__

PUBLIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public")
REQUIRED_FILES = ("index.html", "landing.html", "js/main.js", "js/api.js", "css/tokens.css", "css/components.css", "css/app.css",
                  "img/briefready-mark.png")

# A fixed request with known answers: if these are not found, the engine is not working as shipped.
SELF_TEST_TEXT = "I need a 5-page website for my bakery by 10 March 2027. Budget is $2,000. Something modern."
SELF_TEST_EXPECT = {"confirmed": ["website", "5-page", "10 March 2027", "$2,000"], "unclear": ["modern"]}

_INT_VARS = {"RATE_LIMIT_AI_PER_MINUTE": (6, 1, 10000), "RATE_LIMIT_API_PER_MINUTE": (120, 1, 100000), "PORT": (5000, 1, 65535)}
# The AI timeout is one link in a chain; each outer layer must wait longer than the one inside it, or a slow AI
# call is killed before BriefReady can fall back to rules only:
#   AI call (AI_TIMEOUT_SECONDS, at most AI_TIMEOUT_MAX) < Next preview bridge (85 s, src/lib/bridge.js)
#   < browser (90 s, public/js/main.js) < gunicorn worker (--timeout 100: Dockerfile, Procfile, render.yaml).
# tests/test_diagnostics.py checks the order.
AI_TIMEOUT_DEFAULT = 45.0
AI_TIMEOUT_MAX = 75.0
_FLOAT_VARS = {"AI_TIMEOUT_SECONDS": (AI_TIMEOUT_DEFAULT, 1.0, AI_TIMEOUT_MAX)}
# Models this release was built and checked against. Another model may work but is reported by the doctor.
KNOWN_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-opus-5", "claude-sonnet-5", "claude-haiku-5-5")


def env_int(name, default):
    """Read an integer setting; a missing or invalid value falls back to the default (reported by ``config_problems``)."""
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def env_float(name, default):
    try:
        return float(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def ai_timeout():
    """Seconds to wait for the AI, kept inside the timeout chain above whatever the setting says."""
    return min(max(env_float("AI_TIMEOUT_SECONDS", AI_TIMEOUT_DEFAULT), 1.0), AI_TIMEOUT_MAX)


def config_problems(environ=None):
    """Return ``[(level, setting, message)]`` for the environment; level is "fail" or "warn"."""
    env = os.environ if environ is None else environ
    out = []
    for name, (default, low, high) in list(_INT_VARS.items()) + list(_FLOAT_VARS.items()):
        raw = (env.get(name) or "").strip()
        if not raw:
            continue
        try:
            value = float(raw) if name in _FLOAT_VARS else int(raw)
        except ValueError:
            out.append(("fail", name, "is “%s”, which is not a number; the default %s is used instead." % (raw[:20], default)))
            continue
        if not low <= value <= high:
            out.append(("warn", name, "is %s; expected between %s and %s." % (raw, low, high)))
    for origin in [o.strip() for o in (env.get("CORS_ALLOWED_ORIGINS") or "").split(",") if o.strip()]:
        if origin == "*":
            out.append(("fail", "CORS_ALLOWED_ORIGINS", "must list exact origins; “*” would let any website call the API."))
        elif not re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::\d{1,5})?/?", origin):
            out.append(("warn", "CORS_ALLOWED_ORIGINS", "“%s” is not an origin like https://example.com (no path)." % origin[:60]))
        elif origin.startswith("http://") and not re.match(r"http://(localhost|127\.0\.0\.1)", origin):
            out.append(("warn", "CORS_ALLOWED_ORIGINS", "“%s” uses plain http." % origin[:60]))
    if (env.get("TRUST_PROXY") or "0").strip() not in ("0", "1"):
        out.append(("warn", "TRUST_PROXY", "should be 0 or 1."))
    key = (env.get("ANTHROPIC_API_KEY") or "").strip()
    if key and len(key) < 20:
        out.append(("warn", "ANTHROPIC_API_KEY", "is set but looks too short to be a real key."))
    model = (env.get("ANTHROPIC_MODEL") or "").strip()
    if model and model not in KNOWN_MODELS:
        out.append(("warn", "ANTHROPIC_MODEL", "is “%s”, which this release was not tested with; if the API rejects it, "
                    "every AI analysis falls back to rules only. Tested: %s." % (model[:40], ", ".join(KNOWN_MODELS))))
    prov = (env.get("AI_PROVIDER") or "").strip().lower()
    if prov and prov not in ("anthropic", "openai", "openai-compatible"):
        out.append(("warn", "AI_PROVIDER", "is “%s”; expected anthropic or openai. anthropic is used instead." % prov[:20]))
    if prov in ("openai", "openai-compatible"):
        if not (env.get("AI_BASE_URL") or "").strip().startswith("https://"):
            out.append(("fail", "AI_BASE_URL", "must be an https:// URL when AI_PROVIDER is openai; the AI modes stay off until it is."))
        if not (env.get("AI_API_KEY") or "").strip():
            out.append(("warn", "AI_API_KEY", "is not set, so the AI modes stay off."))
        if not (env.get("AI_MODEL") or "").strip():
            out.append(("warn", "AI_MODEL", "is not set, so the AI modes stay off. List the provider's models at AI_BASE_URL/models."))
    effort = (env.get("AI_EFFORT") or "").strip()
    if effort and effort not in ("low", "medium", "high", "xhigh", "max"):
        out.append(("warn", "AI_EFFORT", "is “%s”; expected low, medium, high, xhigh or max. medium is used instead." % effort[:20]))
    return out


def engine_self_test():
    """Run the deterministic engine on a fixed request. Returns ``(ok, message, milliseconds)``."""
    from . import service, verifier

    started = time.perf_counter()
    try:
        r = service.analyze(SELF_TEST_TEXT, use_ai=False)
    except Exception as exc:  # report, never raise: this backs a health check
        return False, "analysis raised %s" % type(exc).__name__, 0
    ms = round((time.perf_counter() - started) * 1000)
    items = r["items"]
    conf = [i["quote"] for i in items if i["label"] == "confirmed"]
    uncl = [i["quote"] for i in items if i["label"] == "unclear"]
    lost = [e for e in SELF_TEST_EXPECT["confirmed"] if not any(e in q for q in conf)]
    lost += [e for e in SELF_TEST_EXPECT["unclear"] if not any(e in q for q in uncl)]
    if lost:
        return False, "expected results not found: %s" % ", ".join(lost), ms
    if any(SELF_TEST_TEXT[i["start"]:i["end"]] != i["quote"] for i in items if i["label"] != "missing"):
        return False, "a quotation does not match the text", ms
    if not verifier.verify_items(SELF_TEST_TEXT, items)[1]["ok"]:
        return False, "quote verification failed", ms
    return True, "%d items, all quotations verified" % len(items), ms


def export_self_test():
    from . import brief, docx_export, pdf_export, service

    try:
        a = service.analyze(SELF_TEST_TEXT)
        secs = brief.sanitize_brief(a["brief"])
        pdf = pdf_export.render_pdf(secs)
        docx = docx_export.render_docx(secs)
    except Exception as exc:
        return False, "export raised %s" % type(exc).__name__
    if not pdf.startswith(b"%PDF") or docx[:2] != b"PK":
        return False, "export produced an unexpected file"
    return True, "PDF and Word export work"


def static_files_check():
    missing = [f for f in REQUIRED_FILES if not os.path.isfile(os.path.join(PUBLIC_DIR, f))]
    return (not missing), ("all front-end files present" if not missing else "missing: %s" % ", ".join(missing))


def full_health():
    """The body of ``/api/health?check=full``: overall status plus one entry per check."""
    from . import ai

    checks = {}
    ok, msg, ms = engine_self_test()
    checks["engine"] = {"ok": ok, "detail": msg, "ms": ms}
    ok, msg = export_self_test()
    checks["exports"] = {"ok": ok, "detail": msg}
    ok, msg = static_files_check()
    checks["static_files"] = {"ok": ok, "detail": msg}
    problems = config_problems()
    checks["configuration"] = {"ok": not any(level == "fail" for level, _, _ in problems),
                               "detail": "; ".join("%s %s" % (name, msg) for _, name, msg in problems) or "no problems found"}
    checks["ai"] = {"ok": True, "detail": "configured (optional hybrid mode available)" if ai.is_available()
                    else "not configured (rules-only mode, which is fully functional)"}
    failed = [k for k, v in checks.items() if not v["ok"]]
    return {
        "status": "ok" if not failed else "fail",
        "version": __version__,
        "python": platform.python_version(),
        "limits": {"max_chars": MAX_CHARS, "max_body_bytes": MAX_BODY_BYTES},
        "checks": checks,
        "failed": failed,
    }
