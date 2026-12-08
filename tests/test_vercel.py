"""Vercel deployment: the Flask app must serve everything, with no database.

Regression test for a Vercel build that detected the unused Next.js preview files and failed with
"DATABASE_URL is required". The bundle check copies only the files vercel.json keeps and runs the app from that copy.
"""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def config():
    with open(os.path.join(ROOT, "vercel.json"), encoding="utf-8") as fh:
        return json.load(fh)


def excluded_prefixes(cfg):
    pattern = cfg["builds"][0]["config"]["excludeFiles"]
    assert pattern.startswith("{") and pattern.endswith("}")
    return [p[:-3] for p in pattern[1:-1].split(",") if p.endswith("/**") and not p.startswith("**")]


def test_vercel_builds_only_the_flask_app():
    cfg = config()
    assert cfg["builds"] == [dict(cfg["builds"][0], src="app.py", use="@vercel/python")]
    assert cfg["routes"] == [{"src": "/(.*)", "dest": "app.py"}]  # pages too, so "/" is the landing page and headers apply
    assert "framework" not in cfg and "buildCommand" not in cfg


def test_vercel_bundle_keeps_what_the_app_needs():
    dropped = excluded_prefixes(config())
    for needed in ("app.py", "requirements.txt", "briefready/api.py", "public/index.html", "public/landing.html"):
        assert not any(needed.startswith(d + "/") for d in dropped), needed
    assert "src" in dropped  # the Next.js preview files (and their database client) are left out


def test_app_runs_from_the_vercel_bundle_without_a_database(tmp_path):
    dropped = set(excluded_prefixes(config()))
    for name in os.listdir(ROOT):
        if name in dropped or name.startswith(".") or name == "__pycache__":
            continue
        src = os.path.join(ROOT, name)
        if os.path.isdir(src):
            shutil.copytree(src, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, tmp_path / name)
    script = (
        "from app import app\n"
        "c = app.test_client()\n"
        "assert c.get('/').data == open('public/landing.html', 'rb').read()\n"
        "r = c.get('/'); assert r.status_code == 200 and 'Content-Security-Policy' in r.headers\n"
        "assert c.get('/app').status_code == 200\n"
        "assert c.get('/js/main.js').status_code == 200\n"
        "r = c.get('/api/health?check=full'); assert r.status_code == 200, r.get_json()\n"
        "print('ok')\n")
    env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "ANTHROPIC_API_KEY")}
    out = subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and out.stdout.strip() == "ok", out.stderr[-2000:]
