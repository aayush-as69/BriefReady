"""Runs the browser-module unit suites in tests/js (other than the draft suite, which has its own test)."""
import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js is not installed; browser-module tests cannot run")
@pytest.mark.parametrize("suite", ["decisions.test.mjs", "audit.test.mjs", "projects.test.mjs", "bridge.test.mjs"])
def test_browser_module_suite(suite):
    result = subprocess.run([NODE, "--test", os.path.join(ROOT, "tests", "js", suite)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    # The summary prefix changed across Node versions ("# fail 0" up to 22, "ℹ fail 0" from 23); match either.
    passed = re.search(r"^\S* ?pass (\d+)$", result.stdout, re.M)
    failed = re.search(r"^\S* ?fail (\d+)$", result.stdout, re.M)
    assert passed and int(passed.group(1)) > 0 and failed and failed.group(1) == "0", result.stdout
