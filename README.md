<div align="center">

# BriefReady

**Turn a vague client message into a brief you can stand behind.**

Every fact is tied to the client's own words. Anything vague or undecided stays open, and comes with a question to ask.

[![CI](https://github.com/aayush-as69/BriefReady/actions/workflows/ci.yml/badge.svg)](https://github.com/aayush-as69/BriefReady/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-17606f)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-17606f)
![Flask 3](https://img.shields.io/badge/backend-Flask%203-17606f)
![Vanilla JS](https://img.shields.io/badge/frontend-vanilla%20JS%2C%20no%20build-17606f)
![No API key needed](https://img.shields.io/badge/API%20key-not%20required-16a34a)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Features](#features) · [Documentation](docs/README.md) · [Deploy](docs/deployment.md)

<img src="docs/screenshots/03-analysis.png" alt="BriefReady analysing an e-commerce request, with the evidence inspector explaining an unclear term and the client's words highlighted" width="900">

</div>

## Contents

- [Why](#why)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Features](#features)
- [Tech stack](#tech-stack)
- [Configuration](#configuration)
- [HTTP API](#http-api)
- [Testing and CI](#testing-and-ci)
- [Deployment](#deployment)
- [Project structure](#project-structure)
- [Privacy by design](#privacy-by-design)
- [Documentation](#documentation)
- [Honest limits](#honest-limits)
- [Contributing](#contributing)
- [License](#license)

## Why

A client writes *"Build a modern e-commerce site quickly, budget is flexible."* The decisions that matter, like page
count, features, content, budget, deadline and what "done" means, are still unanswered. An AI summary would fill those
gaps with plausible guesses. BriefReady does the opposite and sorts everything into three groups:

| | Meaning | Evidence |
|---|---|---|
| 🟢 **Confirmed** | Stated explicitly and checkable | An exact quotation with its character position, checked independently |
| 🟠 **Unclear** | Mentioned but not defined, like "modern" or "ASAP" | The quotation, why it is unclear, and a question to ask |
| 🔴 **Missing** | An important decision the message never mentions | None. BriefReady never makes up a quotation. |

## Quick start

**Prerequisites:** Python 3.11 or later. Nothing else is required.

```bash
git clone https://github.com/aayush-as69/BriefReady.git && cd BriefReady
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000> for the landing page (with a live demo of the analysis), or go straight to the workspace
at <http://127.0.0.1:5000/app>. Choose a sample request, or paste your own, and press **Analyse request**.

You don't need an API key, a database or Docker. To check your setup, run `python -m briefready.doctor`: it reports
anything that's wrong and how to fix it. Optional settings go in a `.env` file (copy [`.env.example`](.env.example));
see [Configuration](#configuration).

## How it works

```mermaid
flowchart LR
    A[Client message<br/>pasted or uploaded] --> B[Rules engine<br/>deterministic Python]
    B --> C{Quote verifier}
    AI[Optional: AI model<br/>suggestions or<br/>live-model extraction] -. proposals only .-> C
    C -->|verified| D[Confirmed / Unclear / Missing]
    D --> E[Tensions and<br/>prioritised questions]
    E --> F[Editable brief]
    F --> G[Export, email,<br/>present]
    R[Client reply] --> H[Answer-back]
    H --> C
```

1. **Extract.** A rules engine reads deliverables, numbers, dates, budgets, features, technologies and exclusions. The same input always produces the same result.
2. **Verify.** A separate verifier checks that every quotation appears in the text at its stated position. Items that fail are downgraded or dropped, and an item is never upgraded.
3. **Ask.** Missing and unclear decisions become prioritised client questions. Requirements that conflict are shown next to each other.
4. **Close the loop.** Paste the client's reply. Answers are verified against the reply and update only the decisions they answer. Every change is logged.

The server is stateless: the browser holds the session and sends what each call needs. For modules, the data model and
the verifier rules, see [docs/architecture.md](docs/architecture.md).

## Features

<table>
<tr><td width="50%" valign="top">

**Analysis**
- Paste text, or upload a `.txt`, `.md`, `.eml` or `.docx` file, which is read in memory and never stored.
- Click any item to highlight the exact phrase it came from. An evidence inspector shows its position, verification, why it was classified that way and related conflicts.
- Spots conflicts, such as "one page" vs "6 pages", or "tomorrow" vs "advanced".
- Treats ambiguous dates, currencies and counts as Unclear and asks about them rather than guessing.

**Brief**
- Brief in 11 sections, with editing, undo and redo, Must / Should / Could priorities, moving entries between sections, filters and search.
- Four visible entry states: client wording, edited by you, unresolved and awaiting confirmation. Edits keep the original quotation, and "Restore original wording" brings the client's wording back.
- Each requirement keeps its own history of what was extracted, what you changed and what each client reply changed. Your edits are never labelled as client-approved.
- Deliverables checklist built only from confirmed deliverables.
- Named sign-offs: record who agreed to each requirement, in what role and on which wording. A sign-off on wording that later changed is flagged.

**Decisions and accountability**
- A decision timeline of every decision in order, with who made it and which message it came from.
- A knowledge-risk view with the brief's bus factor, flagging decisions that rest on one person, one message or your wording alone.
- An append-only, hash-chained audit log of every action, including Undo, downloadable as CSV.

</td><td width="50%" valign="top">

**Client work**
- Client questions grouped by topic (critical, scope, budget, timeline and more), which you can edit, reorder, mark answered, copy and select.
- A clarification email drafted in your own words. BriefReady never sends it.
- Answer-back reads replies such as "no budget limit", "actually, the deadline is May 20" and "ignore the deadline I mentioned", and shows every proposed change for review before it is applied. One Undo reverses a whole reply.
- A presentation mode for client calls, with a cover slide, each agreed section, open decisions and next steps.

**Output and reliability**
- Export to Markdown, plain text, PDF or Word, generated on your own server, with a title page, metadata and page numbers. Quotations are re-checked against the source before export.
- Optional saving in your browser, off by default: draft recovery and a list of projects you can switch between.
- Optional live-model extraction with Claude or any OpenAI-compatible model, held to the same quote verification and a rules veto on ambiguous values, with [quality reports](docs/model-evaluation.md) from two live models against the evaluation corpus.
- Clear messages when you're offline, the server is slow or a request times out. Your work is kept.
- Keyboard and screen-reader support, checked with axe-core.

</td></tr>
</table>

See the **[user guide](docs/user-guide.md)** for a walkthrough with screenshots.

| Brief | Client reply | Presentation |
|---|---|---|
| <img src="docs/screenshots/05-brief.png" alt="Editable project brief"> | <img src="docs/screenshots/07-answer-back.png" alt="Reviewing a client reply before it is applied"> | <img src="docs/screenshots/09-present.png" alt="Client presentation cover slide"> |

## Tech stack

| Layer | Technology |
|---|---|
| Analysis engine | Python 3.11+, standard library only (`briefready/`) |
| Web server | Flask 3 (`app.py`), gunicorn in production |
| Front end | HTML, CSS and plain JavaScript ES modules in `public/`, no framework and no build step |
| Exports | PDF and Word files written by BriefReady's own code (`pdf_export.py`, `docx_export.py`), no extra dependencies |
| Optional AI | Anthropic Messages API (default model `claude-opus-5-5`) or any OpenAI-compatible Chat Completions API, called from the server only (`briefready/ai.py`) |
| Tests | pytest 8, Playwright (Chromium), Node's built-in test runner, jsdom and axe-core for the optional suites |
| Preview host (optional) | Next.js 16.4 / React 19.2 bridge in `src/`, used only by the hosted preview; see [architecture](docs/architecture.md#preview-host-why-a-nextjs-folder-exists) |

## Configuration

Every setting is optional, and BriefReady works fully with none of them set. Copy `.env.example` to `.env` (which
`app.py` reads) or set real environment variables, which take priority. Never commit a real API key.

| Variable | Purpose | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Turns on the two optional AI modes. Stays on the server. | not set (rules only) |
| `ANTHROPIC_MODEL` | Claude model used by both AI modes | `claude-opus-5-5` |
| `AI_PROVIDER` | `openai` to use an OpenAI-compatible API instead, with `AI_BASE_URL` (https), `AI_API_KEY` and `AI_MODEL` | `anthropic` |
| `AI_EFFORT` | `low`, `medium`, `high`, `xhigh` or `max` | `medium` |
| `AI_TIMEOUT_SECONDS` | Seconds before a slow AI call falls back to rules only (1 to 75) | `45` |
| `RATE_LIMIT_AI_PER_MINUTE` | AI analyses per client per minute | `6` |
| `RATE_LIMIT_API_PER_MINUTE` | API calls per client per minute | `120` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated origins allowed to call the API cross-origin | empty (same-origin only) |
| `TRUST_PROXY` | `1` only behind a reverse proxy you control | `0` |
| `HOST`, `PORT` | Address and port for `python app.py` | `127.0.0.1`, `5000` |

Built-in limits (20,000 characters per text, 2 MB request body, 1 MB uploads) and the timeout chain are explained in
[docs/configuration.md](docs/configuration.md).

## HTTP API

The browser app talks to a small JSON API, which you can also call yourself. Every POST needs the header
`X-BriefReady: 1` and a JSON body.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Liveness check; add `?check=full` for engine, export and settings self-tests |
| `GET` | `/api/config` | Whether AI is available, the character limit and the version |
| `GET` | `/api/samples` | Built-in sample requests and replies |
| `POST` | `/api/analyze` | Analyse a request (`mode`: `rules`, `hybrid` or `model`) |
| `POST` | `/api/answer` | Apply a client reply to an earlier analysis |
| `POST` | `/api/email` | Draft the clarification email |
| `POST` | `/api/export` | Export the brief as `md`, `txt`, `pdf` or `docx` |
| `POST` | `/api/extract-file` | Read text from an uploaded `.txt`, `.md`, `.eml` or `.docx` file |

```bash
curl -s http://127.0.0.1:5000/api/analyze \
  -H 'Content-Type: application/json' -H 'X-BriefReady: 1' \
  -d '{"text":"Need a logo for my coffee shop by next Friday, budget around 50k."}' | python -m json.tool
```

Request and response fields and error codes are in [docs/api.md](docs/api.md).

## Testing and CI

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium   # once, for the browser tests
python -m pytest                        # unit, corpus, API, end-to-end and accessibility tests
python -m pytest --ignore=tests/e2e     # quick run without a browser
node --test tests/js/*.test.mjs         # browser-module unit tests (Node 20+)
python scripts/evaluate.py              # evaluation corpus; add --write to regenerate docs/evaluation.md
python scripts/screenshots.py           # regenerates docs/screenshots/
```

Browser suites skip themselves when Chromium can't start, and the jsdom and axe-core suites run only when those
packages are on `NODE_PATH`. [docs/testing.md](docs/testing.md) lists every suite and the results recorded for each
feature.

[GitHub Actions](.github/workflows/ci.yml) runs on every push to `main` and on pull requests, in three jobs:

- **Python tests** on Python 3.11 and 3.13: `pytest --ignore=tests/e2e`, the evaluation corpus and the doctor.
- **Next.js preview host**: `npm ci`, typecheck, lint, build and the Node unit tests.
- **Browser, accessibility and jsdom tests**: the full `pytest` run with Playwright Chromium, axe-core, jsdom and `pdftotext`.

## Deployment

BriefReady is one Flask app with no database and no background jobs. The repository ships ready-made configs:

| Target | File | Notes |
|---|---|---|
| Render | [`render.yaml`](render.yaml) | Blueprint for a free Python web service: gunicorn, `TRUST_PROXY=1`, health check on `/api/health`, optional `ANTHROPIC_API_KEY` |
| Vercel | [`vercel.json`](vercel.json) | Builds `app.py` as one Python function and routes every request through it, so `/` is the landing page and `/app` the workspace |
| Heroku-style hosts | [`Procfile`](Procfile) | `gunicorn app:app` on `$PORT` |
| Docker | [`Dockerfile`](Dockerfile) | Python 3.11 slim image, non-root user, `HEALTHCHECK` on `/api/health` |

```bash
# Any server, behind HTTPS
gunicorn app:app --bind 127.0.0.1:8000 --workers 2 --timeout 100

# Docker
docker build -t briefready .
docker run --rm -p 127.0.0.1:5000:5000 briefready

# Check a running deployment
python -m briefready.doctor --url https://your.host
```

Keep gunicorn's `--timeout` above `AI_TIMEOUT_SECONDS`. Step-by-step instructions, health checks and troubleshooting
are in [docs/deployment.md](docs/deployment.md).

## Project structure

```text
BriefReady/
├── app.py                  # Flask entry point: / (landing), /app (workspace), /api/*, static files
├── briefready/             # The product: analysis engine, verifier, API handler, exports (stdlib only)
│   ├── api.py              # Request validation and routing for every /api/* call
│   ├── service.py          # Orchestrates rules, optional AI, verification, questions and brief
│   ├── engine.py · extract.py · interpret.py · lexicon.py · taxonomy.py
│   ├── verifier.py · tension.py · questions.py · brief.py · answerback.py
│   ├── document.py · pdf_export.py · docx_export.py · email_draft.py · files.py
│   ├── ai.py · model_eval.py · evaluation.py · samples.py
│   ├── diagnostics.py · doctor.py   # /api/health?check=full and python -m briefready.doctor
│   └── bridge.py           # stdin/stdout bridge used by the Next.js preview host
├── public/                 # Static front end: landing.html, index.html, css/, js/, fonts/, img/
├── scripts/                # evaluate.py, evaluate_model.py, screenshots.py
├── tests/                  # pytest suites, corpora, tests/js (Node), tests/e2e (Playwright and jsdom)
├── docs/                   # User and developer documentation, screenshots
├── src/ · next.config.ts   # Optional Next.js preview host (not part of the product)
├── render.yaml · vercel.json · Procfile · Dockerfile
└── requirements.txt · requirements-dev.txt · .env.example
```

## Privacy by design

- There are no accounts, no database, no analytics and no third-party scripts, fonts or CDNs.
- Text you paste goes only to the BriefReady server the page came from. It is analysed in memory and is not stored or logged.
- Saving is opt-in. Drafts and projects stay in your browser's local storage and are not encrypted.
- AI is optional. If you turn it on, email addresses and phone numbers are masked before the text is sent. Every AI suggestion still has to pass the quote verifier.

For details, see [docs/privacy.md](docs/privacy.md) and [SECURITY.md](SECURITY.md).

## Documentation

| | |
|---|---|
| [User guide](docs/user-guide.md) | The full workflow, from pasting a request to presenting the brief |
| [Configuration](docs/configuration.md) | Environment variables and limits |
| [HTTP API](docs/api.md) | Endpoints, request formats and error codes |
| [Privacy and AI](docs/privacy.md) | What is sent where, and what is never stored |
| [Limitations](docs/limitations.md) | Known limits, browser support and roadmap |
| [Architecture](docs/architecture.md) | Modules, data model and verifier rules |
| [Design system](docs/design-system.md) and [visual review](docs/visual-overhaul.md) | Colour, type, components, breakpoints and the redesigned screens |
| [Deployment](docs/deployment.md) | Running locally, Render, Vercel, Heroku-style hosts, Docker, health checks and troubleshooting |
| [Testing](docs/testing.md), [Evaluation](docs/evaluation.md) and [Live-model evaluation](docs/model-evaluation.md) | Test suites, recorded results and evaluation scores |
| [Contributing](CONTRIBUTING.md) and [Security](SECURITY.md) | Ground rules and the security model |

## Honest limits

BriefReady reads English, plus early support for common romanised Hinglish ("Diwali se pehle chahiye", "kuch modern sa"),
and uses rules. If it misses a phrasing, the item shows up as Missing; it is never
falsely marked Confirmed. Accuracy is measured on synthetic test cases only, which says nothing about real-world
accuracy. Browser tests run in Chromium. For the full list and the roadmap, see [docs/limitations.md](docs/limitations.md).

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) first: Confirmed items need an exact quotation, the verifier decides, and the
product stays Python plus vanilla JavaScript. Run `python -m pytest` before opening a pull request, and update the
matching page in `docs/` when behaviour changes. Report security issues privately as described in
[SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
