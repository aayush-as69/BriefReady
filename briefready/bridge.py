"""stdin/stdout bridge so a Node host (the preview runtime) can call the Python API.

Reads one JSON object ``{method, path, headers, body, remote_addr}`` from stdin and
writes ``{status, payload, headers}`` to stdout. Nothing is logged or written to disk.
"""
import json
import sys

from .api import handle


def main():
    try:
        req = json.loads(sys.stdin.read())
        status, payload, headers = handle(
            str(req.get("method", "GET")).upper(), str(req.get("path", "/")), req.get("headers") or {},
            (req.get("body") or "").encode("utf-8"), str(req.get("remote_addr") or "unknown"))
    except Exception:
        status, payload, headers = 500, {"error": "Bridge error."}, {}
    sys.stdout.write(json.dumps({"status": status, "payload": payload, "headers": headers}))


if __name__ == "__main__":
    main()
