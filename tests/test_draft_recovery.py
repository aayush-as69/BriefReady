"""Local draft recovery: markup defaults plus the browser-module unit suite."""
import os
import re
import shutil
import subprocess
import threading

import pytest

import app as flask_app

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")


def _jsdom_env():
    """Return an environment in which Node can require jsdom, or None if it cannot."""
    if NODE is None:
        return None
    env = dict(os.environ)
    probe = subprocess.run([NODE, "-e", "require.resolve('jsdom')"], env=env, capture_output=True, timeout=30)
    return env if probe.returncode == 0 else None


def test_draft_recovery_is_off_by_default_in_markup():
    with open(os.path.join(flask_app.PUBLIC_DIR, "index.html"), encoding="utf-8") as fh:
        html = fh.read()
    checkbox = re.search(r'<input[^>]*id="draft-consent"[^>]*>', html)
    assert checkbox, "consent checkbox is present"
    assert "checked" not in checkbox.group(0), "consent must not be pre-checked"
    recovery = re.search(r'<section[^>]*id="draft-recovery"[^>]*>', html)
    assert recovery and "hidden" in recovery.group(0), "recovery panel starts hidden"
    assert "Clear saved draft" in html
    assert "never sent to a BriefReady server" in html
    assert "not encrypted" in html


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed; browser-module tests cannot run")
def test_draft_module_unit_suite():
    test_file = os.path.join(ROOT, "tests", "js", "draft.test.mjs")
    result = subprocess.run(
        [NODE, "--test", test_file],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "fail 0" in result.stdout.lower() or "pass" in result.stdout.lower()


@pytest.mark.skipif(_jsdom_env() is None, reason="jsdom is not installed (npm i jsdom, then set NODE_PATH)")
def test_draft_recovery_end_to_end_in_jsdom():
    """Real front-end modules + live Flask API: consent, save, refresh/restore, discard, corrupt, blocked, stale."""
    from werkzeug.serving import make_server

    os.environ.pop("ANTHROPIC_API_KEY", None)
    server = make_server("127.0.0.1", 0, flask_app.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        env = _jsdom_env()
        env["BASE_URL"] = "http://127.0.0.1:%d" % server.server_port
        result = subprocess.run(
            [NODE, os.path.join(ROOT, "tests", "e2e", "jsdom_draft.cjs")],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=180,
        )
    finally:
        server.shutdown()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "ALL OK" in result.stdout
