"""Deployment diagnostics: health checks, configuration checks and the doctor command."""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from werkzeug.serving import make_server

import app as flask_app
from briefready import __version__, diagnostics, doctor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRET = "sk-ant-api03-this-is-not-a-real-key-0123456789"


@pytest.fixture()
def client():
    return flask_app.app.test_client()


@pytest.fixture(scope="module")
def live_url():
    server = make_server("127.0.0.1", 0, flask_app.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % server.server_port
    server.shutdown()


def test_liveness_stays_tiny_and_fast(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.get_json() == {"status": "ok", "version": __version__}
    assert "Content-Security-Policy" in r.headers and r.headers["Cache-Control"] == "no-store"


def test_full_health_runs_the_engine_and_exports(client):
    r = client.get("/api/health?check=full")
    body = r.get_json()
    assert r.status_code == 200 and body["status"] == "ok" and body["failed"] == []
    assert set(body["checks"]) == {"engine", "exports", "static_files", "configuration", "ai"}
    assert all(c["ok"] for c in body["checks"].values())
    assert body["limits"]["max_chars"] == 20000


def test_full_health_reports_failure_with_503(client, monkeypatch):
    monkeypatch.setitem(diagnostics.SELF_TEST_EXPECT, "confirmed", ["something the engine never finds"])
    r = client.get("/api/health?check=full")
    assert r.status_code == 503 and r.get_json()["failed"] == ["engine"]
    assert "never finds" in r.get_json()["checks"]["engine"]["detail"]


def test_health_never_reveals_secrets_paths_or_environment(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    text = client.get("/api/health?check=full").get_data(as_text=True)
    assert SECRET not in text and SECRET[:12] not in text
    assert ROOT not in text and "/home" not in text and "configured (optional hybrid mode available)" in text


@pytest.mark.parametrize("env, level, name", [
    ({"PORT": "abc"}, "fail", "PORT"),
    ({"RATE_LIMIT_API_PER_MINUTE": "lots"}, "fail", "RATE_LIMIT_API_PER_MINUTE"),
    ({"RATE_LIMIT_AI_PER_MINUTE": "0"}, "warn", "RATE_LIMIT_AI_PER_MINUTE"),
    ({"AI_TIMEOUT_SECONDS": "ten"}, "fail", "AI_TIMEOUT_SECONDS"),
    ({"CORS_ALLOWED_ORIGINS": "*"}, "fail", "CORS_ALLOWED_ORIGINS"),
    ({"CORS_ALLOWED_ORIGINS": "https://example.com/app"}, "warn", "CORS_ALLOWED_ORIGINS"),
    ({"CORS_ALLOWED_ORIGINS": "http://example.com"}, "warn", "CORS_ALLOWED_ORIGINS"),
    ({"TRUST_PROXY": "yes"}, "warn", "TRUST_PROXY"),
    ({"ANTHROPIC_API_KEY": "abc"}, "warn", "ANTHROPIC_API_KEY"),
    ({"AI_TIMEOUT_SECONDS": "300"}, "warn", "AI_TIMEOUT_SECONDS"),
    ({"ANTHROPIC_MODEL": "claude-sonnet-4-5"}, "warn", "ANTHROPIC_MODEL"),
    ({"AI_EFFORT": "extreme"}, "warn", "AI_EFFORT"),
])
def test_configuration_problems_are_named(env, level, name):
    problems = diagnostics.config_problems(env)
    assert (level, name) in [(p[0], p[1]) for p in problems], problems


def test_valid_configuration_has_no_problems():
    env = {"PORT": "8080", "CORS_ALLOWED_ORIGINS": "https://a.example, http://localhost:3000", "TRUST_PROXY": "1",
           "RATE_LIMIT_API_PER_MINUTE": "60", "AI_TIMEOUT_SECONDS": "20", "ANTHROPIC_API_KEY": SECRET,
           "ANTHROPIC_MODEL": "claude-opus-5-5", "AI_EFFORT": "high"}
    assert diagnostics.config_problems(env) == []
    assert all(SECRET not in m for _, _, m in diagnostics.config_problems(dict(env, ANTHROPIC_API_KEY="x")))


def test_a_bad_number_in_the_environment_no_longer_stops_the_server():
    env = dict(os.environ, RATE_LIMIT_API_PER_MINUTE="lots", RATE_LIMIT_AI_PER_MINUTE="", AI_TIMEOUT_SECONDS="ten")
    code = "import app; c = app.app.test_client(); print(c.get('/api/health').status_code)"
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == "200", r.stderr[-500:]


def test_doctor_checks_this_installation(capsys):
    assert doctor.main([]) == 0
    out = capsys.readouterr().out
    for line in ("PASS  python", "PASS  flask", "PASS  front-end files", "PASS  analysis engine", "PASS  exports"):
        assert line in out
    assert "0 failed" in out


def test_doctor_explains_how_to_fix_a_bad_setting(capsys, monkeypatch):
    monkeypatch.setenv("PORT", "not-a-port")
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    assert doctor.main(["--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    bad = [r for r in data["checks"] if r["status"] == "FAIL"]
    assert bad and bad[0]["check"] == "setting PORT" and ".env.example" in bad[0]["fix"]
    assert SECRET not in json.dumps(data)


def test_doctor_checks_a_running_server(live_url, capsys):
    assert doctor.main(["--url", live_url]) == 0
    out = capsys.readouterr().out
    for line in ("PASS  health", "PASS  server engine", "PASS  header content-security-policy", "PASS  CSRF protection"):
        assert line in out


class _Stripped(BaseHTTPRequestHandler):
    """A proxy that answers health but drops BriefReady's security headers and lets un-headered POSTs through."""

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):  # noqa: N802
        self._send(200, {"status": "ok", "version": "1.0.0"} if self.path.startswith("/api/health") else {})

    def do_POST(self):  # noqa: N802
        self._send(200, {})

    def log_message(self, *args):
        pass


def test_doctor_catches_a_proxy_that_strips_protection(capsys):
    server = HTTPServer(("127.0.0.1", 0), _Stripped)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert doctor.main(["--url", "http://127.0.0.1:%d" % server.server_port]) == 1
    finally:
        server.shutdown()
    out = capsys.readouterr().out
    assert "FAIL  header content-security-policy" in out and "FAIL  CSRF protection" in out and "fix:" in out


def test_doctor_reports_an_unreachable_server(capsys):
    with __import__("socket").socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    assert doctor.main(["--url", "http://127.0.0.1:%d" % port]) == 1
    assert "FAIL  reachable" in capsys.readouterr().out


def test_deployment_files_agree_on_the_health_check():
    read = lambda name: open(os.path.join(ROOT, name), encoding="utf-8").read()  # noqa: E731
    assert "healthCheckPath: /api/health" in read("render.yaml")
    assert "/api/health" in read("Dockerfile")
    assert "gunicorn app:app" in read("Procfile")
    deploy = read("docs/deployment.md")
    assert "python app.py" in deploy and "Docker is optional" in deploy and "python -m briefready.doctor" in deploy


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_timeouts_form_one_chain_so_a_slow_ai_call_falls_back_instead_of_being_killed(monkeypatch):
    import re
    bridge = int(re.search(r"CHILD_TIMEOUT_MS = (\d+)", _read("src", "lib", "bridge.js")).group(1)) / 1000
    browser = int(re.search(r'mode === "rules" \? \d+ : (\d+)', _read("public", "js", "main.js")).group(1)) / 1000
    workers = [int(re.search(r"--timeout (\d+)", _read(f)).group(1)) for f in ("Dockerfile", "Procfile", "render.yaml")]
    assert diagnostics.AI_TIMEOUT_DEFAULT <= diagnostics.AI_TIMEOUT_MAX < bridge < browser < min(workers)
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "600")
    assert diagnostics.ai_timeout() == diagnostics.AI_TIMEOUT_MAX
    monkeypatch.setenv("AI_TIMEOUT_SECONDS", "nonsense")
    assert diagnostics.ai_timeout() == diagnostics.AI_TIMEOUT_DEFAULT


def test_default_model_is_documented_the_same_everywhere():
    from briefready import ai
    assert ai.DEFAULT_MODEL in diagnostics.KNOWN_MODELS
    assert "ANTHROPIC_MODEL=%s" % ai.DEFAULT_MODEL in _read(".env.example")
    assert "| `%s` |" % ai.DEFAULT_MODEL in _read("docs", "configuration.md")
    assert "| `%d` |" % diagnostics.AI_TIMEOUT_DEFAULT in _read("docs", "configuration.md")
    assert "AI_TIMEOUT_SECONDS=%d" % diagnostics.AI_TIMEOUT_DEFAULT in _read(".env.example")
    assert "| Items accepted from the AI | %d |" % ai.MAX_ITEMS in _read("docs", "configuration.md")
