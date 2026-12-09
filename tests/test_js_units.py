"""Runs the browser-module unit suites in tests/js (other than the draft suite, which has its own test)."""
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed; browser-module tests cannot run")
@pytest.mark.parametrize("suite", ["decisions.test.mjs", "audit.test.mjs", "projects.test.mjs"])
def test_browser_module_suite(suite):
    result = subprocess.run([NODE, "--test", os.path.join(ROOT, "tests", "js", suite)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "# fail 0" in result.stdout
