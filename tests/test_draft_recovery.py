"""Local draft recovery: markup defaults plus the browser-module unit suite."""
import os
import re
import shutil
import subprocess

import pytest

import app as flask_app

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")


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

