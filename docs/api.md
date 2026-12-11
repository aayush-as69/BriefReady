# HTTP API

The browser app uses this JSON API, and you can call it from your own tools as well. It keeps no state: send
everything a call needs with each request. Nothing you send is stored or logged.

The handler lives in `briefready/api.py` (`handle(method, path, headers, body, remote_addr)`) and is independent of the
web framework. Flask (`app.py`) and the plain-JS preview bridge (`src/app/api/*`) both call it.

## Rules for every POST

| Requirement | Otherwise |
|---|---|
| Header `X-BriefReady: 1` (protects against cross-site requests) | `403` |
| `Content-Type: application/json` and a JSON object body | `415` / `400` |
| Same-origin, or the origin listed in `CORS_ALLOWED_ORIGINS` | `403` |
| Body of 2 MB or less | `413` |
| Valid Unicode text (no unpaired UTF-16 surrogates such as `\ud800`) | `400` |
| Within the per-client rate limit (`RATE_LIMIT_API_PER_MINUTE`) | `429` |

Errors always look like `{"error": "A sentence you can show a person."}`, sometimes with extra fields such as `code`.
Every response sends `Cache-Control: no-store`. An unexpected failure returns `500` with a fixed message. It never
includes a stack trace or your text.

## GET endpoints

| Path | Returns |
|---|---|
| `/api/health` | `{"status": "ok", "version": "1.0.0"}`: a cheap liveness check |
| `/api/health?check=full` | Engine and export self-tests, plus file and settings checks. `200` if all pass, `503` naming what failed. Rate-limited. See [deployment.md](deployment.md#4-health-checks). |
| `/api/config` | `{"ai_available": false, "ai_model": null, "max_chars": 20000, "version": "1.0.0"}`. `ai_model` names the model only when a key is set. |
| `/api/samples` | `{"samples": [{"id", "label", "text", "reply"}, …]}`: the built-in example requests and replies |

## POST `/api/analyze`

```json
{ "text": "Develop an advanced e-commerce platform…", "mode": "rules", "reference_date": "2026-12-08" }
```

`text` is required and must be 20,000 characters or fewer. `mode` is `rules` (the default), `hybrid` (rules plus
suggestions from Claude) or `model` (live-model extraction). The older `"use_ai": true` still means `hybrid`. The two
AI modes take effect only when the server has an API key, and they have their own, lower rate limit
(`RATE_LIMIT_AI_PER_MINUTE`). `reference_date` is the user's local date, used only
to explain relative dates such as "tomorrow".

The response has these fields:

- `mode`, `mode_label`, `mode_note`
- `items`: each item has `label` (`confirmed`, `unclear` or `missing`), `category`, `text`, `quote`, `start`, `end`, `verified` and `verification`
- `counts`, `tensions`, `questions`, `deferred_questions`
- `verification`: checked, verified, demoted and discarded counts
- `warnings`, `project_types`
- `brief`, `checklist`
- `reference_date`, `privacy`
- `model_report`: `null` unless live-model extraction ran. Then it holds `model`, `latency_ms`, `input_tokens`,
  `output_tokens`, `proposed`, `kept`, `agreed_with_rules`, `model_only`, `rules_safety_net`, `demoted` and `rejected`
  (each dropped proposal with its quote and the reason)

For the full item fields, see [architecture.md → Data model](architecture.md#data-model-item).

## POST `/api/answer`

This applies a client reply to an earlier analysis.

```json
{
  "reply": "Actually, the deadline is May 20. I will send product photos and descriptions.",
  "doc_id": "reply-1",
  "documents": { "request": "<original request text>" },
  "analysis": { "items": [ … ], "project_types": [ … ], "retracted": [ … ], "reference_date": "2026-12-08" }
}
```

`doc_id` must look like `reply-N` and must not already be in `documents`. Send each earlier reply under its own id.

The response contains:

- `analysis`: the updated items
- `changes`: what changed, with the classification and value before and after, the quotation and the reason
- `unmatched`: reply sentences that weren't applied
- `brief_ops`, `unresolved_remaining`
- `reply_verification` and `signal_verification`

## POST `/api/email`

```json
{ "questions": [{ "text": "…", "category": "budget", "priority": "high", "answered": false }],
  "client_name": "Sara", "sender_name": "Aayush", "deliverable": "e-commerce platform" }
```

The request can hold up to 50 questions. Questions marked answered, and duplicates, are left out. The response is
`{"subject", "body", "groups", "count"}`. The email is only drafted, never sent.

## POST `/api/export`

```json
{ "format": "md", "brief": { … }, "checklist": [ … ], "questions": [ … ], "meta": { "mode_label": "Rules-only" }, "section": null,
  "documents": { "request": "<original request text>", "reply-1": "<first reply>" } }
```

`format` is `md`, `txt`, `pdf` or `docx`. `section` (Markdown and plain text only) exports a single section. A brief
entry may carry `signoffs`: up to 10 of `{"name", "role", "date", "current"}`, where `current` is `false` when the
sign-off was given for an earlier wording. Each is printed under the entry. Each
format returns:

- **Markdown and plain text:** `{"filename", "content", "mime"}`.
- **PDF and Word:** `{"filename", "content_base64", "mime"}`.
- **Malformed shapes:** `brief.sections`, each section's `items`, `checklist` and `questions` must be lists of objects,
  or the answer is `400`.
- **Without `documents`:** nothing can be re-checked, so every quoted entry is exported as *Awaiting confirmation*,
  never as client-stated, and the metadata block says the source text was not sent. The app always sends them.
- **PDF containing characters outside Western European text:** `422` with `"code": "pdf_unsupported_text"` and a list of the `characters`. Use Word export, or the browser's print view, instead.

## POST `/api/extract-file`

```json
{ "filename": "brief.docx", "data": "<base64 file content>" }
```

This accepts `.txt`, `.md`, `.eml` and `.docx` files of up to 1 MB. The type is checked from the file's content, not
just its name. The response is `{"text", "filename", "kind", "chars"}`. The file is read in memory and thrown away.

## Example

```bash
curl -s http://127.0.0.1:5000/api/analyze \
  -H 'Content-Type: application/json' -H 'X-BriefReady: 1' \
  -d '{"text":"Need a logo for my coffee shop by next Friday, budget around 50k."}' | python -m json.tool
```
