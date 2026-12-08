"""Browser-free front-end journeys: the real modules in jsdom against a live Flask server.

Skipped (with a reason) when Node.js or jsdom is not installed: ``cd /tmp && npm i jsdom`` then set
``NODE_PATH=/tmp/node_modules``.
"""
import os
import shutil
import subprocess
import threading

import pytest

import app as flask_app

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")


def _jsdom_available():
    if NODE is None:
        return False
    probe = subprocess.run([NODE, "-e", "require.resolve('jsdom')"], capture_output=True, timeout=30)
    return probe.returncode == 0


@pytest.fixture(scope="module")
def base_url():
    from werkzeug.serving import make_server

    os.environ.pop("ANTHROPIC_API_KEY", None)
    server = make_server("127.0.0.1", 0, flask_app.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d" % server.server_port
    server.shutdown()


@pytest.mark.skipif(not _jsdom_available(), reason="jsdom is not installed (npm i jsdom, then set NODE_PATH)")
@pytest.mark.parametrize("script", ["jsdom_smoke.cjs", "jsdom_draft.cjs", "jsdom_compat.cjs"])
def test_jsdom_journey(script, base_url):
    env = dict(os.environ, BASE_URL=base_url)
    result = subprocess.run([NODE, os.path.join(ROOT, "tests", "e2e", script)],
                            cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "ALL OK" in result.stdout
