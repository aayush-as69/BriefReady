"""Flask entry point for BriefReady.

Run locally:   python app.py            (or: flask --app app run)
Production:    gunicorn app:app
"""
import os

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from briefready import MAX_BODY_BYTES
from briefready.api import SECURITY_HEADERS, handle

PUBLIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "public")


def load_env_file(path):
    """Minimal KEY=VALUE loader so a local .env works without extra dependencies.

    Variables already present in the real environment always win.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    except OSError:
        pass


load_env_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES
if os.environ.get("TRUST_PROXY") == "1":  # only enable behind a proxy you control
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)


@app.after_request
def security_headers(response):
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": "Request body is too large."}), 413


@app.errorhandler(Exception)
def unexpected(err):
    # Never expose a stack trace or anything from the request.
    if isinstance(err, HTTPException):
        return jsonify({"error": "%s." % err.name}), err.code
    return jsonify({"error": "Unexpected server error. Your text was not stored."}), 500


@app.route("/api/<path:subpath>", methods=["GET", "POST", "OPTIONS"])
def api(subpath):
    query = request.query_string.decode("latin-1")
    status, payload, headers = handle(
        request.method, "/api/" + subpath + ("?" + query if query else ""), dict(request.headers), request.get_data(),
        request.remote_addr or "unknown")
    if status == 204:
        response = Response(status=204)
    else:
        response = jsonify(payload)
        response.status_code = status
    for key, value in headers.items():
        response.headers[key] = value
    return response


@app.route("/")
def landing():
    return send_from_directory(PUBLIC_DIR, "landing.html")


@app.route("/app")
def tool():
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(PUBLIC_DIR, filename)


if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")), debug=False)
