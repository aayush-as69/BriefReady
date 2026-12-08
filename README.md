# BriefReady

**From vague message to honest brief.**

BriefReady turns a pasted client request (WhatsApp, email, DM) into a structured, editable project brief — and it
never presents an assumption as a fact. Every statement the client actually made is backed by an exact, verified
quotation; everything vague or undecided is labelled as such.

## The problem

Freelancers and small teams get requests like *“Build a modern website quickly”*. The important decisions —
number of pages, features, content owner, budget, deadline, acceptance criteria — are unanswered, and a tidy “AI
summary” would quietly fill the gaps with guesses. BriefReady does the opposite: it separates

| Label | Meaning | Evidence |
|---|---|---|
| **Confirmed** (green) | Explicit, specific, checkable | Exact quotation + character offsets, independently verified |
| **Unclear** (amber) | Mentioned but not defined (“modern”, “ASAP”) | Exact quotation + why it is ambiguous + a question to ask |
| **Missing** (red) | An important decision the request never mentions | None, by design — no invented quotes |

## Features (all implemented and working)

- **Paste or upload → analyse**: upload `.txt`, `.md`, `.eml` or `.docx` (read in memory, never stored), 20,000-character limit, live counter, empty-input validation, Clear, loading state, 8 sample requests
  (website, logo, mobile app, e-commerce, video editing, SEO, content creation, contradictory requirements).
- **Deterministic rules engine** (Python, no API key): deliverables, quantities, dates/deadlines, budget, technologies,
  features, pages, responsibilities, dependencies, objectives, acceptance criteria, definition of done, design details,
  explicit exclusions (“no animations”).
- **Custom vague-term lexicon** with an explanation, “why it matters” and a suggested client question for every entry.
- **Configurable decision taxonomy** (15 decisions) with applicability per project type (a logo is never asked for “number of pages”).
- **Quote-integrity verifier** (independent module): exact-substring check, offset validation, support check, demotion/discard,
  never promotes. If verification fails, a visible warning is shown and the rules-only result is used.
- **Assumption Guard / traceability**: click any item, brief entry or highlighted phrase → the phrase is highlighted in the
  original text; the inspector shows classification, exact quote, offsets and verification status; unsupported fields say
  *“To be confirmed — no supporting statement found.”* A verified-quote counter is always visible.
- **Tension Detector**: potential tensions (short deadline vs. large scope, “simple” vs. “advanced”, low budget vs. enterprise
  scope) and direct contradictions (“one page” vs. “6 pages”, “no login” vs. “user accounts”), each with both verbatim quotes, a
  reason, and a clarification question. Potential tensions are never called impossible.
- **Prioritised client questions** (Critical / High / Medium / Low, ≤ 8 shown, de-duplicated per decision), editable, copy one or all.
- **Editable brief** (11 sections): edit, add your own requirement, delete, reorder (buttons or Alt+↑/↓), undo/redo; user-added
  entries are labelled and clearly distinct from client-stated, unclear and missing entries.
- **Organise the brief**: mark entries Must / Should / Could have, move an entry to another section, filter by status
  (confirmed, unclear, missing, added by you, edited, must have) or search the text, and restore the client’s original
  wording after an edit. A moved or edited entry keeps its source quotation and character offsets. Filters only change what
  is on screen; copy and export always contain the whole brief, with priorities included.
- **Deliverables checklist** built only from verified Confirmed deliverables, with completion checkbox and editable notes.
- **Answer-Back Loop**: paste the client’s reply → answers are extracted, quote-verified against the *reply*, and applied only
  to the matching unresolved decision. Negative answers (“no budget limit”), explicit corrections (“actually, the deadline is
  May 20”) and retractions (“ignore the deadline I mentioned”) are recognised without rewriting unrelated decisions. Unanswered
  decisions stay unresolved, the original is preserved, and a session **change log** records previous/new classification,
  previous/new value, source quotation, and reason.
- **Clarification email**: “Write clarification email” builds a client-friendly email from the open questions (or the ones
  you ticked): a subject line, a short intro, questions grouped by topic (what you need, budget and timing, look and content,
  technical details, how you’ll work together, things to double-check) and a closing. Answered and duplicate questions are
  left out and each question keeps its wording. The subject and text are editable, then copied or opened as a draft in your
  own mail app. Deterministic, no API key, and BriefReady never sends anything.
- **Copy & export**: copy whole brief, copy any section, copy one/all questions, download Markdown, plain text, PDF or Word (.docx) (checklist
  state, “To be confirmed” fields and classification labels preserved).
- **PDF and Word exports** are written on your own server with Python’s standard library: no conversion service, no new
  dependency, nothing stored. Both hold every section, classification, priority, source quotation with offsets, the
  checklist and the questions. The built-in PDF writer uses the standard PDF fonts, which only cover Western European text;
  for a brief with other characters (for example ₹ or another script) it says so and opens your browser’s print dialog on a
  clean document view instead (“Save as PDF”), so no character is ever replaced. Word export keeps every character.
- **Client presentation mode**: “Present to client” opens a full-screen, read-only walk-through for a call or screen share:
  a cover with the counts, one slide per agreed section (“You told us” for client statements, “Our suggestion” for your own
  additions, with priorities), what is still to decide in plain words, the open questions, and next steps. Arrow keys,
  Page Up/Down, Home/End and Esc work; “Show the client’s words” reveals the exact quotations. It uses only what is already
  in the tab: no request is made, nothing is stored, and there is no sharing link or account.
- **Optional local draft recovery**: off by default. When the user explicitly enables it, the request, analysis, brief edits,
  checklist, questions and answer-back progress are saved in the browser’s local storage so a refresh or accidental tab close
  can be recovered. The app shows when a draft exists, lets the user restore, discard or clear it, refuses stale/cross-tab
  overwrites, and handles corrupt, blocked or full storage without losing the in-memory session.
- **Optional hybrid mode** (Claude): see *AI and external-service disclosures*.
- **Accessible by keyboard and screen reader**: skip link, focus moved to results, visible focus everywhere, labelled
  controls, live announcements, a focus-trapped presentation dialog, reduced-motion support and reflow down to 320 px.
  Checked with axe-core in 12 app states and keyboard-only browser tests (see TESTING.md); this is automated checking,
  not a formal accessibility audit.
- **Error recovery**: if the server cannot be reached, is slow (30 s, 90 s with AI), returns an error page or rate-limits
  you, or the browser goes offline, the app says so in plain words, keeps everything you typed and edited, and lets you
  try again; nothing is retried behind your back. An offline banner explains what still works. Unexpected script errors
  show a notice instead of failing silently, and are logged only to your own browser console.
- **Privacy**: no account, no database, no server-side storage, no request-body logging. Local storage is used only after
  explicit consent and is never sent to a server; it is not encrypted.

## Screenshots

Screenshots are generated from the real application by `python scripts/screenshots.py` (needs Chromium). They are **not
committed** because the sandbox used to build this version could not launch a browser — run the script to produce
`docs/screenshots/01-paste.png … 05-answer-back.png`.

## Architecture (short)

```
public/  (HTML + CSS + vanilla JS modules)  ──fetch JSON──►  briefready/api.py  (validation, CSRF, rate limit)
                                                               └─ service.py → engine → verifier → tension → questions → brief
app.py (Flask) serves public/ and /api/*  — or —  src/app/api/* (plain-JS bridge) spawns `python -m briefready.bridge`
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for details.

## Technology stack

- Backend: Python 3.11, Flask (HTTP only). The whole analysis engine is standard-library Python.
- Frontend: HTML5, modern CSS, vanilla JavaScript (ES modules). No frameworks, no build step, no external requests.
- Tests: pytest (unit, both corpora, API/security), Playwright (end-to-end, keyboard and reflow), axe-core accessibility scans (test-only).
- Optional: Anthropic Messages API through the Python backend.
- No TypeScript is used by the product. (The repository also contains the Next.js starter that hosts the live preview; see
  ARCHITECTURE.md → *Preview host*. Its `.ts/.tsx` files are untouched platform scaffolding, and BriefReady adds none.)

## Project structure

```
app.py                     Flask entry point (static files + /api)
briefready/
  taxonomy.py              Decision taxonomy (data) + applicability/priority helpers
  lexicon.py               Vague-term lexicon
  preprocess.py            Whitespace normalisation, sentences, contact masking
  extract.py               Dates, numbers, quantities, budget, negative/retraction/correction signals
  engine.py                Rules engine (Confirmed/Unclear items, Missing detection, de-duplication)
  verifier.py              Independent quote-integrity verifier
  tension.py               Tension / contradiction detector
  questions.py             Prioritised questions
  brief.py                 Brief, checklist, Markdown/text export
  answerback.py            Client-reply loop and change records
  ai.py                    Optional Claude integration (proposal only)
  service.py               Orchestration + analysis modes
  api.py                   Framework-neutral API (validation, CSRF, CORS, rate limits)
  interpret.py             Date, currency and count interpretation (ambiguity is asked about, never guessed)
  files.py                 Upload reading (.txt/.md/.eml/.docx) with content sniffing and limits
  email_draft.py           Clarification e-mail builder
  document.py, pdf_export.py, docx_export.py   PDF and Word export (standard library only)
  evaluation.py            Corpus checker used by tests and scripts/evaluate.py
  diagnostics.py, doctor.py  Health checks and `python -m briefready.doctor`
  bridge.py                stdin/stdout bridge used by the Node preview host
  samples.py               Sample requests and example client replies
public/                    index.html, css/styles.css, js/*.js (draft.js = optional local recovery)
tests/                     pytest suites, golden_corpus.json (30), eval_corpus.json (36 + 6 replies), e2e/ (Playwright + jsdom)
src/app/api, src/lib       Plain-JS bridge routes for the preview host
```

## Installation

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt            # Flask (+ gunicorn for production)
```

## Environment variables

See [.env.example](.env.example). All are optional.

| Variable | Purpose | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Enables optional hybrid mode (server-side only) | unset → rules-only |
| `ANTHROPIC_MODEL` | Claude model id | `claude-sonnet-4-5` |
| `AI_TIMEOUT_SECONDS` | AI request timeout | `25` |
| `RATE_LIMIT_AI_PER_MINUTE` / `RATE_LIMIT_API_PER_MINUTE` | Per-client limits | `6` / `120` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated cross-origin allow-list | empty (same-origin only) |
| `TRUST_PROXY` | `1` when behind your own reverse proxy | `0` |
| `HOST`, `PORT` | Local server bind | `127.0.0.1`, `5000` |

## Local development

```bash
python app.py                  # http://127.0.0.1:5000
flask --app app run --debug    # auto-reload alternative
```

## Testing

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium     # once, for the browser tests
python -m pytest                          # unit + both corpora + API + a11y (+ e2e if Chromium can launch)
python scripts/evaluate.py --write        # evaluation report -> EVALUATION.md
python -m pytest tests/e2e                # end-to-end journey only
```

Details and honest coverage notes: [TESTING.md](TESTING.md).

## Deployment

Any Python host works; nothing else is needed (no database). Full guide, settings and troubleshooting:
**[DEPLOYMENT.md](DEPLOYMENT.md)**.

- **Check before and after deploying**: `python -m briefready.doctor` checks this checkout (Python, packages, files,
  settings, engine and export self-tests); `python -m briefready.doctor --url https://your.host` checks a running server
  (health, security headers, CSRF protection, HTTPS). Every problem comes with a fix; secrets are never printed.
- **Health checks**: `GET /api/health` is a cheap liveness check for load balancers. `GET /api/health?check=full` runs the
  engine and export self-tests and checks files and settings: `200` when all pass, `503` naming the failing check.
- **Render / Railway / Heroku-style**: `Procfile` and `render.yaml` are included (`gunicorn app:app`). Set `TRUST_PROXY=1`.
  Add `ANTHROPIC_API_KEY` only if you want hybrid mode.
- **Docker is optional**: `docker build -t briefready . && docker run -p 127.0.0.1:5000:5000 briefready`.
- Serve over HTTPS: client text travels from the browser to your server. The rate limiter is per process (see limitations).

## Privacy and security approach

No accounts, no database, no server-side storage, no request-body logging, contact details masked before any AI call, API key
only on the server, length limits, strict input validation, text-only rendering (no `innerHTML`), strict CSP, CSRF defence
(custom header + Origin check), CORS allow-list, rate limiting on the AI path, prompt-injection safeguards. Local draft recovery
is opt-in, stays in the browser’s `localStorage`, is never transmitted, and is deleted when consent is turned off. See
[SECURITY.md](SECURITY.md).

## Browser support

Current Chrome, Edge, Firefox and Safari (desktop and mobile; Safari 15 or later). The app needs JavaScript modules; a
browser without them, or with JavaScript turned off, shows a short message instead of a blank page. Features newer
browsers add are optional: without IntersectionObserver the section menu simply does not highlight; without the async
clipboard API copying falls back to the older method or asks you to copy by hand; without `inert` the presentation
hides the page behind it from screen readers with `aria-hidden`; without full-screen support that button is not shown;
without local storage, draft recovery says it is unavailable and everything else works.

## Known limitations

- **English only**, and rule-based: unusual phrasing is missed (it will show up as Missing/not detected, never as a false Confirmed).
  Detection quality is measured only on synthetic corpora (66 requests and 6 replies, see `EVALUATION.md`) — this is
  **not** a claim of real-world accuracy.
- Answer-back matches ordinary replies to decisions **by taxonomy category**, one reply item per open decision. A colour in a reply can,
  for example, resolve an open “design” question even though it does not define a tone word. Always review the change log.
- Dates, money and counts are read conservatively (see ARCHITECTURE.md, `interpret.py`): ambiguous day/month formats, “next
  Friday”, times without a time zone, budgets without a currency and vague counts (“a few hundred users”) become Unclear with a
  question. Relative dates are explained against your browser's local date; month and weekday words are English only.
- Negative answers (“no budget limit”, “no deadline”) are applied only when the phrase names the decision area explicitly.
  Ambiguous forms such as a bare “no preference” are listed as unmatched rather than guessed.
- Corrections (“actually, the deadline is May 20”) replace a statement that was already Confirmed only when a correction cue
  is present and the new quotation verifies; the replaced quotation stays in the item's history. Retractions (“ignore the
  deadline I mentioned”, “we no longer need the mobile app”) withdraw one statement, keep it in a “Retracted” list with both
  quotations, and reopen the decision only if nothing else answers it. A reply that contradicts a Confirmed value without a
  correction cue (“no budget limit” after “₹30,000”) changes nothing and is shown under **Needs your review**. If a correction
  or retraction could refer to more than one earlier statement, nothing is changed.
- Corrections and retractions are matched by category, known value and keywords. An unusually vague instruction such as
  “ignore my last message” is shown as unmatched instead of guessing which statement was meant.
- Tensions are heuristics (see `tension.py`); “no tension detected” does not prove there is none.
- The optional AI path has been tested with a fake transport (schema validation, fabricated quotes, masking, fallback) but **not
  against the live Anthropic API** in the build environment.
- Browser tests run in Chromium only (Playwright). Firefox and Safari behaviour is covered by feature guards and a jsdom run
  without the newer browser features, not by running those browsers.
- Rate limiting is in-memory per process.
- Undo/redo covers brief, checklist and questions edits in the current tab session only. Draft recovery, when explicitly enabled,
  persists the current working state in the browser; it is not encrypted and must not be relied on for confidential material on a
  shared computer.

## Future roadmap

Multi-language lexicons; user-editable taxonomy file; answer-back question numbering (“1. … 2. …”); broader natural-language
correction phrasing; a larger evaluation corpus built from real, consented and anonymised client messages.

## AI and external-service disclosures

- Core analysis is 100 % local, deterministic Python. No external service is contacted in rules-only mode.
- If `ANTHROPIC_API_KEY` is set **and** the user ticks “Also ask Claude for suggestions”, the request text — with e-mail
  addresses and phone numbers replaced by `[EMAIL]` / `[PHONE]` — is sent to Anthropic’s Messages API from the server.
  Nothing is sent otherwise.
- The model only proposes items. They must match the masked text by exact quotation, pass schema validation, and pass the
  independent verifier. If anything fails, the rules-only result is used and labelled *“Rules-only fallback after an AI failure.”*
- The UI always states which mode produced the result; it never claims AI analysis when none occurred.
- No analytics, trackers, fonts or CDNs are loaded by the front end.
