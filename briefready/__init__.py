"""BriefReady - from vague message to honest brief.

A deterministic, privacy-first analysis engine. The package is pure Python
(standard library only); Flask is only used by ``app.py`` to serve HTTP.
"""

__version__ = "1.0.0"

MAX_CHARS = 20_000          # maximum length of a pasted or uploaded request, or a client reply
MAX_BODY_BYTES = 2_000_000  # maximum size of any API request body (a 1 MB upload is ~1.4 MB as base64)
