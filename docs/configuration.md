# Configuration

Every setting is optional, and BriefReady works fully with none of them set. To set them locally, copy
[`.env.example`](../.env.example) to `.env`, which `app.py` reads. On a host, use environment variables, which take
priority over `.env`. Never commit a real API key.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Turns on the optional AI suggestions. The key stays on the server and is never sent to the browser. | not set, so rules only |
| `ANTHROPIC_MODEL` | The Claude model used for suggestions | `claude-sonnet-4-5` |
| `AI_TIMEOUT_SECONDS` | How long to wait for the AI before falling back to rules only | `25` |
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
| Items accepted from the AI | 40 | `briefready/ai.py` |
| Browser request timeout | 30 s, or 90 s for an AI analysis | `public/js/api.js`, `public/js/main.js` |

## Checking a configuration

```bash
python -m briefready.doctor                         # this checkout and its settings
python -m briefready.doctor --url https://your.host # a running server
python -m briefready.doctor --json                  # machine-readable output
```

The doctor never prints a secret. It reports only whether an API key is set or not.
