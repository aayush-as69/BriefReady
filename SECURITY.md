# Security and privacy

Reporting: open a private security advisory on the repository, or contact the maintainers directly. Please do not file public
issues for vulnerabilities.

## What is implemented

| Concern | Implementation |
|---|---|
| No accounts / database | None exist. The server is stateless. |
| No storage / logging of requests | Bodies are parsed in memory and discarded. No code logs them (a test asserts a unique marker never reaches logs/stdout/stderr). Error responses are generic. |
| Contact details | E-mails and phone numbers are masked (`[EMAIL]`, `[PHONE]`) before anything is sent to the optional AI; AI quotes that touch a masked span are rejected. |
| API keys | Read from `ANTHROPIC_API_KEY` on the server only. Never in front-end code; `/api/config` exposes only a boolean. |
| Input limits | 20,000 characters per text field (checked in the browser before sending and again on the server); 2 MB body cap; ≤ 300 items, ≤ 20 documents per call; NUL bytes rejected; all fields type-checked and whitelisted. Pathological inputs at the limit are tested to finish in well under 3 s. |
| File uploads | `/api/extract-file` takes `.txt`, `.md`, `.eml` and `.docx` up to 1 MB as base64 JSON. The type is decided from the bytes (magic numbers, zip structure), the extension must agree, and the browser MIME type is ignored. Text must be UTF-8 (or UTF-8/UTF-16 with a BOM); anything else gets a clear error instead of a guess. DOCX is parsed in memory with zip-bomb limits (entry count, uncompressed size) and DTD/entity declarations refused. E-mail headers (addresses, routing) are dropped; only subject and text body are returned. The file name is reduced to a display-only base name and never touches the filesystem. Nothing is stored or logged; the extracted text is shown for review before analysis. |
| Output escaping / XSS | The front end builds the DOM with `createElement`/text nodes only (no `innerHTML`); user text is rendered as text. Responses are JSON. A strict CSP (`script-src 'self'; style-src 'self'; object-src 'none'; frame-ancestors 'none'`) forbids inline script/style. Exported files are plain text/Markdown downloads. |
| CSRF | State-changing endpoints require `Content-Type: application/json` **and** a custom `X-BriefReady: 1` header (forces a CORS preflight for cross-site pages) and reject a mismatching `Origin`. |
| CORS | Same-origin only by default; `CORS_ALLOWED_ORIGINS` is an explicit allow-list. |
| Rate limiting | Per-client sliding window: AI-enabled analysis (default 6/min) and general API (120/min). In-memory per process. |
| Prompt injection | Client text is data, never instructions: it is wrapped in `<client_request>` tags (a literal closing tag in the text is neutralised), the system prompt marks it untrusted, output must be a single forced tool call matching a strict JSON schema (no extra keys, enumerated labels/categories, string-only, `<` rejected), and every item must still pass the independent verifier. The model cannot mark anything Confirmed on its own authority. |
| Forged round-trips | `/api/answer` receives the analysis from the browser, so items are re-sanitised and **re-verified against the supplied documents** before use. |
| Export payloads | Whitelisted section keys, clamped lengths, labels forced to a known set. |
| Headers | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, CSP, `Cache-Control: no-store` on API responses. |
| Diagnostics | `/api/health` returns only status and version. `/api/health?check=full` (rate-limited) runs self-tests on a fixed built-in request and reports pass/fail per check; it never includes secrets (only whether a key is set), file paths, environment values or client content. `python -m briefready.doctor` follows the same rule and only contacts the URL it is given. |
| Errors | Every error, including Flask's own 404/405/413 and unexpected exceptions, is a short JSON message. No stack traces or request content are returned. Static files are served with `send_from_directory`, which rejects path traversal (tested). |

## Residual risks / non-goals

- Rate limits are per process and keyed by client address (use a shared store behind multiple workers).
- Anyone can call the API (there are no accounts); abuse protection is limited to size and rate limits.
- The browser keeps the session in memory; anyone with access to the open tab sees it. Client content is written to
  localStorage only if the user turns on saving (off by default; not encrypted). With saving on, localStorage holds the
  consent flag, the recovery draft, the project library (one entry per project plus an index, including sign-offs and
  the audit log) and the user's own name; turning saving off deletes all of it. Collapsed brief sections are kept in
  memory only.
- When the optional AI is used, masked request text is processed by Anthropic under its terms.
- Regex-based engines can be slow on pathological inputs; the 20,000-character cap bounds this, and the test suite runs
  adversarial inputs at the limit.
- PDF and legacy .doc files are not read (no dependency was added for them); users are told to paste the text.
