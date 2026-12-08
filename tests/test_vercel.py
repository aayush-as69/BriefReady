"""Vercel deployment: the Flask app must serve everything, with no database.

Regression tests for two Vercel failures:

1. The build picked up the unused Next.js preview files and failed with "DATABASE_URL is required".
2. The deployed site answered {"error": "Not Found."} at "/", because Vercel's Python builder leaves every
   ``public/`` folder out of the function bundle unless ``includeFiles`` brings it back.

The bundle test copies only the files the builder would keep (its built-in excludes, then our excludeFiles,
then includeFiles) and runs the app from that copy.
"""
import fnmatch
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Built-in excludes of @vercel/python (39.x, packFunctionBundle -> predefinedExcludes).
BUILDER_EXCLUDES = [".git/**", ".gitignore", "**/.vercel/**", ".pnpm-store/**", "**/node_modules/**", "**/.next/**",
                    "**/.nuxt/**", "**/.venv/**", "**/venv/**", "**/__pycache__/**", "**/.mypy_cache/**",
                    "**/.ruff_cache/**", "**/public/**", "**/pnpm-lock.yaml", "**/yarn.lock", "**/package-lock.json"]


def config():
    with open(os.path.join(ROOT, "vercel.json"), encoding="utf-8") as fh:
        return json.load(fh)


def globs(value):
    value = value or ""
    return value[1:-1].split(",") if value.startswith("{") and value.endswith("}") else [value] if value else []


def matches(path, pattern):
    if pattern.startswith("**/"):
        return matches(path, pattern[3:]) or fnmatch.fnmatch(path, pattern)
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-3] + "/")
    return fnmatch.fnmatch(path, pattern)


def bundle_files():
    """Relative paths the Python builder would put in the function, following its order of rules."""
    build = config()["builds"][0]["config"]
    excludes = BUILDER_EXCLUDES + globs(build.get("excludeFiles"))
    includes = globs(build.get("includeFiles"))
    kept = set()
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for name in files:
            rel = os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/")
            if any(matches(rel, p) for p in includes) or not any(matches(rel, p) for p in excludes):
                kept.add(rel)
    return kept


def test_vercel_builds_only_the_flask_app():
    cfg = config()
    assert cfg["builds"] == [dict(cfg["builds"][0], src="app.py", use="@vercel/python")]
    assert cfg["routes"] == [{"src": "/(.*)", "dest": "app.py"}]  # pages too, so "/" is the landing page and headers apply
    assert "framework" not in cfg and "buildCommand" not in cfg


def test_vercel_bundle_keeps_what_the_app_needs():
    kept = bundle_files()
    for needed in ("app.py", "requirements.txt", "briefready/api.py", "public/index.html", "public/landing.html",
                   "public/js/main.js", "public/css/app.css", "public/img/briefready-mark.png", "briefready/assets/mark-rgb.png"):
        assert needed in kept, needed
    assert not any(f.startswith(("src/", "tests/", "docs/")) for f in kept)  # Next.js preview (and its database client) left out


def test_app_runs_from_the_vercel_bundle_without_a_database(tmp_path):
    for rel in bundle_files():
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(os.path.join(ROOT, rel), dest)
    script = (
        "from app import app\n"
        "c = app.test_client()\n"
        "r = c.get('/'); assert r.status_code == 200, r.data[:200]\n"
        "assert r.data == open('public/landing.html', 'rb').read() and 'Content-Security-Policy' in r.headers\n"
        "assert c.get('/app').status_code == 200\n"
        "assert c.get('/js/main.js').status_code == 200\n"
        "r = c.get('/api/health?check=full'); assert r.status_code == 200, r.get_json()\n"
        "print('ok')\n")
    env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "ANTHROPIC_API_KEY")}
    out = subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and out.stdout.strip() == "ok", out.stderr[-2000:]
