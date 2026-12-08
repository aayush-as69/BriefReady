# Deploying and checking BriefReady

BriefReady is one small Python web app (Flask) with a static front end. It has no database, no accounts and no
background jobs, and it needs no API key. Docker is optional: every route below works with plain Python.

## 1. Run it on your own computer

```bash
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m briefready.doctor                             # checks Python, packages, files, settings and the engine
python app.py                                           # http://127.0.0.1:5000
```

`python app.py` listens on `127.0.0.1` only, so nobody else on your network can reach it. Use `PORT=5050 python app.py`
if port 5000 is taken (on macOS, AirPlay Receiver often uses 5000).

## 2. Run it on a server

Use gunicorn (installed by `requirements.txt`) behind HTTPS. Client text is sent from the browser to this server, so
anything other than your own computer must use HTTPS.

```bash
gunicorn app:app --bind 127.0.0.1:8000 --workers 2
```

Put a reverse proxy (nginx, Caddy, your platform's router) in front of it for HTTPS, and set `TRUST_PROXY=1` so rate
limits see the real client address. The proxy must pass BriefReady's responses through unchanged: the doctor checks
that the Content-Security-Policy, `X-Content-Type-Options`, `Referrer-Policy` and `X-Frame-Options` headers arrive, and
that a POST without the `X-BriefReady` header is refused.

### Render

`render.yaml` is ready: create a Blueprint from the repository. It runs gunicorn, sets `TRUST_PROXY=1` and uses
`/api/health` as the health check. `ANTHROPIC_API_KEY` is optional.

### Vercel

`vercel.json` deploys the Flask app as one Python function and sends every request, pages included, through it. That
way `/` shows the landing page, `/app` shows the tool, and every response carries the same security headers as on other
hosts. No database or `DATABASE_URL` is needed.

1. Import the repository in Vercel. Leave the framework preset alone: the `builds` entry in `vercel.json` takes over,
   so the unused Next.js preview files under `src/` are never built.
2. Under **Settings → Environment Variables**, add `TRUST_PROXY=1`. Add `ANTHROPIC_API_KEY` only if you want the
   optional AI suggestions.
3. Deploy, then run `python -m briefready.doctor --url https://<your-project>.vercel.app`.

Each function instance has its own rate-limit counters, which reset when the instance goes cold.

### Heroku-style platforms

`Procfile` starts gunicorn on `$PORT`. Set `TRUST_PROXY=1`.

### Docker (optional)

```bash
docker build -t briefready .
docker run --rm -p 127.0.0.1:5000:5000 briefready
```

The image runs as a non-root user and has a `HEALTHCHECK` on `/api/health`.

## 3. Settings

All optional; see `.env.example`. A local `.env` file is read by `app.py`; real environment variables win. A value that is
not a number (for example `RATE_LIMIT_API_PER_MINUTE=lots`) no longer stops the server: the default is used and both the
doctor and the full health check name the setting.

## 4. Health checks

| URL | Use it for | What it does |
|---|---|---|
| `GET /api/health` | Load balancers, uptime monitors, container health checks | Answers `{"status": "ok", "version": …}` immediately. |
| `GET /api/health?check=full` | After a deploy, or when something seems wrong | Runs the analysis engine on a fixed request and checks its known results and quotations, renders a PDF and a Word file, checks the front-end files and the settings, and reports whether optional AI is configured. `200` when everything passes, `503` with the failing check names otherwise. Rate-limited like the API. |

Neither reveals a secret, a file path or any client content.

## 5. The doctor

```bash
python -m briefready.doctor                          # this checkout
python -m briefready.doctor --url https://your.host  # a running deployment
python -m briefready.doctor --json                   # for scripts and CI
```

Each line is PASS, WARN or FAIL, and every problem comes with a fix. The exit code is 1 if anything failed. It uses the
standard library only, prints “set” or “not set” for secrets, sends no client text, and only contacts the URL you give.

## 6. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| “Could not reach the BriefReady server” in the page | The server stopped, or a proxy is not forwarding `/api/` | Run the doctor with `--url`; check the server's own log. |
| “The server took too long to answer” | The server is overloaded, or optional AI is slow | Check `/api/health?check=full`; the engine check reports its time. Raise `AI_TIMEOUT_SECONDS` or leave AI off. |
| “Too many requests” | Rate limit reached | Raise `RATE_LIMIT_API_PER_MINUTE`; with `TRUST_PROXY=0` behind a proxy, every user shares one address. |
| A 403 “Missing X-BriefReady header” on every action | A proxy strips custom headers, or the page is served from another origin | Let the header through; to serve the page elsewhere, list that origin in `CORS_ALLOWED_ORIGINS`. |
| Blank page | JavaScript off or a very old browser (a message says so), or the CSP was replaced by a proxy | Run the doctor with `--url`; it checks the headers. |
| `Address already in use` | Another program uses the port | `PORT=5050 python app.py`. |
| Hybrid mode does not appear | `ANTHROPIC_API_KEY` is not set on the server | The doctor reports whether it is set (never its value). Rules-only mode is fully functional. |

## 7. What the server keeps

Nothing. Requests are analysed in memory and discarded; request bodies are never logged (a test checks this). Rate-limit
counters hold client addresses (and request times from the last minute) in memory until the process restarts. Draft recovery, when the user turns it on, lives in the user's own
browser.
