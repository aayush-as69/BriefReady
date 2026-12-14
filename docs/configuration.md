# Configuration

Every setting is optional, and BriefReady works fully with none of them set. To set them locally, copy
[`.env.example`](../.env.example) to `.env`, which `app.py` reads. On a host, use environment variables, which take
priority over `.env`. Never commit a real API key.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Turns on the two optional AI modes (suggestions and live-model extraction). The key stays on the server and is never sent to the browser. | not set, so rules only |
| `ANTHROPIC_MODEL` | The Claude model used by both AI modes | `claude-opus-5-5` |
| `AI_PROVIDER` | `anthropic`, or `openai` for any OpenAI-compatible Chat Completions API. With `openai`, the next three settings replace the two above | `anthropic` |
| `AI_BASE_URL` | With `AI_PROVIDER=openai`: the API's base URL, `https://` only (requests go to `<base>/chat/completions`) | not set |
| `AI_API_KEY` | With `AI_PROVIDER=openai`: the bearer key. Server-side only | not set |
| `AI_MODEL` | With `AI_PROVIDER=openai`: the model id, as listed at `<base>/models` | not set |
| `AI_EFFORT` | How hard the model thinks: `low`, `medium`, `high`, `xhigh` or `max` (Anthropic only) | `medium` |
| `AI_TIMEOUT_SECONDS` | How long to wait for the AI before falling back to rules only, from 1 to 75 seconds (a larger value is capped at 75) | `45` |
| `RATE_LIMIT_AI_PER_MINUTE` | AI analyses allowed per client per minute | `6` |
| `RATE_LIMIT_API_PER_MINUTE` | API calls allowed per client per minute | `120` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated list of browser origins that may call the API from another site | empty, so same-origin only |
| `TRUST_PROXY` | Set to `1` only behind a reverse proxy you control, such as Render or nginx, so client addresses come from `X-Forwarded-For` | `0` |
| `HOST`, `PORT` | Address and port for `python app.py` | `127.0.0.1`, `5000` |

If a number setting has a value that isn't a number, such as `RATE_LIMIT_API_PER_MINUTE=lots`, BriefReady uses the
default instead of failing to start. `python -m briefready.doctor` and `/api/health?check=full` both name the setting.

## Built-in limits

These are constants in the code, not settings. Each one has a reason.

| Limit | Value | Where |
|---|---|---|
| Length of a request or reply | 20,000 characters | `briefready/__init__.py` (`MAX_CHARS`) |
| API request body | 2 MB | `briefready/__init__.py` (`MAX_BODY_BYTES`) |
| Uploaded file | 1 MB; for `.docx`, 5 MB of uncompressed XML and at most 2,000 zip entries | `briefready/files.py` |
| Questions in one email | 30 in the email (50 accepted per request) | `briefready/email_draft.py`, `api.py` |
| Items accepted from the AI | 60 | `briefready/ai.py` (`MAX_ITEMS`) |
| Browser request timeout | 30 s, or 90 s for an AI analysis | `public/js/api.js`, `public/js/main.js` |
| Preview-host bridge timeout | 85 s | `src/lib/bridge.js` |
| Gunicorn worker timeout | 100 s | `Dockerfile`, `Procfile`, `render.yaml` |

The timeouts form one chain, and each outer layer waits longer than the one inside it: AI call (at most 75 s) <
preview bridge (85 s) < browser (90 s) < gunicorn worker (100 s). A slow AI call therefore ends inside the server,
which answers with the rules-only result, instead of being cut off by a worker restart or a browser abort. If you run
gunicorn with your own command line, keep `--timeout` above `AI_TIMEOUT_SECONDS`.

## Checking a configuration

Run `python -m briefready.doctor`. It reports whether an API key is set, never its value. For checking a running
server, see [deployment.md → The doctor](deployment.md#5-the-doctor).
