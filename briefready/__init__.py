"""BriefReady - from vague message to honest brief.

A deterministic, privacy-first analysis engine. The package is pure Python
(standard library only); Flask is only used by ``app.py`` to serve HTTP.
"""

__version__ = "1.0.0"

MAX_CHARS = 5000          # maximum length of a pasted request or client reply
MAX_BODY_BYTES = 400_000  # maximum size of any API request body
