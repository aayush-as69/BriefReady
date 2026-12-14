"""Check a BriefReady installation or a running deployment, and say how to fix what is wrong.

    python -m briefready.doctor                       # this checkout: Python, packages, files, settings, engine
    python -m briefready.doctor --url https://host    # a running server: health, security headers, CSRF, HTTPS
    python -m briefready.doctor --json                # machine-readable output

Standard library only. It reads settings from the environment (and a local .env, as app.py does), never
prints the value of a secret, sends no client text anywhere, and only contacts the URL you give it.
Exit code 1 when any check fails.
"""
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


class Report:
    def __init__(self):
        self.rows = []

    def add(self, status, name, detail, fix=""):
        self.rows.append({"status": status, "check": name, "detail": detail, "fix": fix})

    @property
    def failed(self):
        return any(r["status"] == FAIL for r in self.rows)

    def text(self):
        out = []
        for r in self.rows:
            out.append("%-4s  %s: %s" % (r["status"], r["check"], r["detail"]))
            if r["fix"] and r["status"] != PASS:
                out.append("      fix: %s" % r["fix"])
        n = {s: sum(1 for r in self.rows if r["status"] == s) for s in (PASS, WARN, FAIL)}
        out.append("")
        out.append("%d passed, %d warnings, %d failed" % (n[PASS], n[WARN], n[FAIL]))
        return "\n".join(out)


def _load_env():
    sys.path.insert(0, ROOT)
    try:
        from app import load_env_file  # same rules as the server: real environment variables win
    except Exception:  # Flask missing: reported separately
        return
    load_env_file(os.path.join(ROOT, ".env"))


def check_local(report):
    v = sys.version_info
    if v < (3, 10):
        report.add(FAIL, "python", "%d.%d.%d is too old" % v[:3], "Install Python 3.10 or newer (3.11 is what the Dockerfile and render.yaml use).")
    else:
        report.add(PASS, "python", "%d.%d.%d" % v[:3])
    try:
        import flask  # noqa: F401
        from importlib.metadata import version
        report.add(PASS, "flask", "installed (%s)" % version("flask"))
    except ImportError:
        report.add(FAIL, "flask", "not installed", "pip install -r requirements.txt")
    try:
        import gunicorn  # noqa: F401
        report.add(PASS, "gunicorn", "installed (for production)")
    except ImportError:
        report.add(WARN, "gunicorn", "not installed", "Only needed in production: pip install gunicorn. `python app.py` works without it.")
    _load_env()
    from . import diagnostics

    ok, msg = diagnostics.static_files_check()
    report.add(PASS if ok else FAIL, "front-end files", msg, "Restore the public/ folder from the repository.")
    problems = diagnostics.config_problems()
    for level, name, msg in problems:
        report.add(FAIL if level == "fail" else WARN, "setting " + name, msg, "Fix it in your environment or .env (see .env.example).")
    if not problems:
        report.add(PASS, "settings", "all optional settings are valid")
    from . import ai
    report.add(PASS, "AI", ("%s model %s is configured: optional AI modes available" % (ai.provider(), ai.model_name())) if ai.is_available()
               else "no AI model is configured: rules-only mode (fully functional)")
    ok, msg, ms = diagnostics.engine_self_test()
    report.add(PASS if ok else FAIL, "analysis engine", "%s in %d ms" % (msg, ms) if ok else msg,
               "Reinstall from a clean checkout; the rules engine is not producing its known results.")
    ok, msg = diagnostics.export_self_test()
    report.add(PASS if ok else FAIL, "exports", msg, "Reinstall from a clean checkout.")
    host = os.environ.get("HOST", "127.0.0.1")
    port = diagnostics.env_int("PORT", 5000)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        in_use = s.connect_ex((host if host not in ("0.0.0.0", "") else "127.0.0.1", port)) == 0
    report.add(WARN if in_use else PASS, "port %d" % port, "something is already listening" if in_use else "free",
               "Stop the other program, or start BriefReady on another port: PORT=5050 python app.py.")
    if host == "0.0.0.0" and os.environ.get("TRUST_PROXY") != "1":
        report.add(WARN, "HOST", "0.0.0.0 makes the server reachable from your network",
                   "Use 127.0.0.1 for local use; for a public server, put it behind HTTPS (see docs/deployment.md).")


def _get(url, method="GET", headers=None, body=None, timeout=10):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()


def check_remote(report, base):
    base = base.rstrip("/")
    if base.startswith("http://") and not any(h in base for h in ("://localhost", "://127.0.0.1", "://[::1]")):
        report.add(WARN, "https", "the URL uses plain http", "Serve BriefReady over HTTPS: pasted client text travels to the server.")
    elif base.startswith("https://"):
        report.add(PASS, "https", "served over HTTPS")
    try:
        started = time.perf_counter()
        status, _, body = _get(base + "/api/health")
        ms = round((time.perf_counter() - started) * 1000)
    except (urllib.error.URLError, OSError) as exc:
        report.add(FAIL, "reachable", "cannot connect (%s)" % getattr(exc, "reason", exc),
                   "Check the URL, that the server is running, and any firewall or proxy in between.")
        return
    try:
        data = json.loads(body)
    except ValueError:
        data = {}
    if status == 200 and data.get("status") == "ok":
        report.add(PASS, "health", "/api/health answered in %d ms (version %s)" % (ms, data.get("version", "?")))
    else:
        report.add(FAIL, "health", "/api/health returned %s" % status, "Something in front of the app (proxy, platform) may be answering instead of BriefReady.")
        return
    status, _, body = _get(base + "/api/health?check=full", timeout=30)
    try:
        full = json.loads(body)
    except ValueError:
        full = {}
    for name, c in (full.get("checks") or {}).items():
        report.add(PASS if c.get("ok") else FAIL, "server " + name, c.get("detail", ""), "Run `python -m briefready.doctor` on the server itself for details.")
    status, headers, _ = _get(base + "/app")
    lower = {k.lower(): v for k, v in headers.items()}
    if status != 200:
        report.add(FAIL, "app page", "/app returned %s" % status, "Check that the public/ folder was deployed.")
    for header, must in (("content-security-policy", "default-src 'self'"), ("x-content-type-options", "nosniff"),
                         ("referrer-policy", "no-referrer"), ("x-frame-options", "DENY")):
        value = lower.get(header, "")
        if must.lower() in value.lower():
            report.add(PASS, "header " + header, "present")
        else:
            report.add(FAIL, "header " + header, "missing or changed (%s)" % (value[:60] or "absent"),
                       "Something in front of the app is replacing BriefReady's security headers; let them through unchanged.")
    status, _, _ = _get(base + "/api/analyze", "POST", {"Content-Type": "application/json"}, b'{"text": "doctor check"}')
    if status == 403:
        report.add(PASS, "CSRF protection", "a POST without the X-BriefReady header is refused")
    else:
        report.add(FAIL, "CSRF protection", "a POST without the X-BriefReady header returned %s" % status,
                   "Make sure requests reach BriefReady unmodified (proxies must not add the X-BriefReady header).")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    report = Report()
    if "--url" in argv:
        i = argv.index("--url")
        if i + 1 >= len(argv):
            print("--url needs a value, for example --url http://127.0.0.1:5000", file=sys.stderr)
            return 2
        check_remote(report, argv[i + 1])
    else:
        check_local(report)
    print(json.dumps({"ok": not report.failed, "checks": report.rows}, indent=2) if "--json" in argv else report.text())
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
