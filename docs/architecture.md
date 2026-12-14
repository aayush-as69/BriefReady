# Architecture

## Principles

1. **Never present an assumption as a fact.** Only items with an exact, verified quotation can be Confirmed.
2. **The verifier is the authority.** Rules, AI output and client round-trips are all untrusted until `verifier.py` passes them.
3. **Works without anything**: no database, no account, no API key, no network.
4. **Stateless server.** The browser keeps the session; the server receives what it needs on each call and stores nothing.

## Data flow

```
paste ─► api.analyze ─► service.analyze
                          ├─ engine.extract_items(text)           Confirmed + Unclear (exact spans)
                          ├─ engine.detect_missing(items, types)  Missing (taxonomy, applicability)
                          ├─ [optional] ai.propose_items(text)    masked text → candidates (unverified)
                          ├─ verifier.verify_items(text, items)   exact substring, offsets, support
                          ├─ tension.detect_tensions + verify_tensions
                          ├─ questions.build_questions
                          └─ brief.generate_brief / generate_checklist   (verified Confirmed only)
reply ─► api.answer ─► answerback.apply_reply
                          ├─ verifier.verify_items(all docs, client-sent items)   (never trusts the round trip)
                          ├─ engine.extract_items(reply) + verifier against the reply text
                          ├─ extract negative answers / correction cues / retraction instructions
                          ├─ match by taxonomy category; one reply item resolves at most one open decision
                          └─ returns changes (change-log rows), brief operations, new questions/tensions
export ─► api.export ─► sanitise brief, checklist, questions, meta
                          ├─ brief.reverify(brief, checklist, documents)   quotes re-checked against the sent sources
                          └─ brief.render_export (Markdown / text) · pdf_export · docx_export (via document.blocks)
```

## Data model (item)

```
{ id, label: confirmed|unclear|missing, category (taxonomy id), kind, text,
  quote, start, end, doc ("request" | "reply-N"),        # null for Missing
  verified, verification: {status, reason}, source: rules|ai|answer,
  priority, explanation, why_it_matters, question,        # Unclear / Missing
  value (parsed date/number/budget), occurrences, other_spans }
```

`start`/`end` are offsets into the **original, unmodified** document text (`text[start:end] == quote`).

Answer-back distinguishes three extra reply signals, all quote-verified against the reply before use: an explicit **negative
answer** (`kind: negative`, e.g. “no budget limit”), an **explicit correction** (a correction cue in the same sentence permits
replacing a Confirmed item), and a **retraction** (“ignore the payment gateway”, “we no longer need the app”, or an exclusion
that names an earlier item such as “we do not need user registration”).

States after a reply:

| State | Representation |
|---|---|
| Negative answer | Confirmed item with `kind: negative` / `exclusion`; its quote is the negative statement, never a positive requirement |
| Corrected | Confirmed/Unclear item with `status: "corrected"`; `history[]` keeps the replaced evidence (`quote`, `start`, `end`, `doc`) |
| Retracted | Removed from `items` and recorded in `analysis.retracted[]` with the `original` and `retraction` evidence; the decision reopens as Missing only if nothing else answers it |
| Needs review | Not applied. Listed in `unmatched` with `review: true`: a contradiction without a correction cue, a correction or retraction that could mean more than one statement |

`history` and `retracted` round-trip through the browser, so every call re-checks their quotes against the documents
(`verified: false` on history that no longer matches; unverifiable retraction records are dropped). They are display
evidence only and can never make anything Confirmed. Change-log entries carry `previous_quote/start/end/doc` next to the new
quotation, so the original and updated sources stay separate.

## Modules

- **taxonomy.py** – 15 decisions as plain data: priority, `applies_to`, per-type priority and question variants. `validate_taxonomy`
  makes it testable/configurable.
- **lexicon.py** – regex families of vague phrases → category, priority, explanation, why, question.
- **preprocess.py** – whitespace normalisation with an offset map, sentence splitting that preserves original offsets,
  e-mail/phone detection, masking with a reversible offset mapping (`map_masked_range`), clause-end finder.
- **extract.py** – date/duration parsing (ambiguous numeric dates are flagged, never guessed), numbers, quantities, budgets.
- **engine.py** – extraction passes and de-duplication (generic clauses dropped when a specific item exists; overlapping
  same-category spans keep the longer; identical quotes merged with `occurrences`), Missing detection with applicability.
- **verifier.py** – see below.
- **tension.py** – item-based signals (urgent / complex / simple / low-budget) and explicit opposing pairs; evidence is always a
  verified span; two kinds: `potential_tension` and `contradiction`.
- **questions.py** – one question per taxonomy category (highest priority wins, all covered items listed), ranked by priority and
  taxonomy order, capped at 8 with the overflow returned separately.
- **brief.py** – brief sections, checklist, sanitising of client-supplied export payloads, quotation re-check for exports
  (an entry whose quotation is not in the source becomes *Awaiting confirmation*), Markdown/text rendering.
- **document.py** – the brief as plain blocks (title page, metadata and status tables, sections, grouped questions) shared by
  **pdf_export.py** (base-14 fonts, embedded logo, page numbers) and **docx_export.py** (stdlib zip, logo, footer page field).
- **answerback.py** – see below. **ai.py** – optional model proposals. **service.py** – orchestration and mode selection.
- **interpret.py** – what each date, amount and count does and does not say (see [below](#dates-money-and-counts-interpretpy)).
- **email_draft.py** – the clarification email, built deterministically from the open questions (never sent).
- **files.py** – reads uploaded `.txt`, `.md`, `.eml` and `.docx` files in memory, with type and zip-bomb checks.
- **samples.py** – the built-in sample requests and replies served by `/api/samples`.
- **evaluation.py** · **model_eval.py** – the corpus checker behind `scripts/evaluate.py` and the live-model quality report
  behind `scripts/evaluate_model.py`.
- **diagnostics.py** · **doctor.py** – setting checks and self-tests shared by `/api/health?check=full` and
  `python -m briefready.doctor`.
- **bridge.py** – stdin/stdout JSON bridge that lets the Next.js preview host call `api.handle`.
- **api.py** – the only place that validates requests. Flask and the Node bridge both call `api.handle`.

## Verifier rules

For every Confirmed/Unclear item: quote must be an exact substring of its source document; stored offsets must point at it; the
claim text must be supported by the quote (all numbers present, ≥ 60 % of content words present, plus `must_contain`). Outcomes:
verified · Confirmed→Unclear (offsets wrong or claim unsupported; quote itself still exact) · discarded (quote absent or malformed).
Missing items must carry no quote. Nothing is ever promoted. In hybrid mode any failure of an AI item discards **all** AI items
and the rules-only result is shown with a warning.

## Analysis modes

- `rules` (default): the deterministic engine only.
- `hybrid`: the model suggests items the rules missed. One failed suggestion discards every suggestion.
- `model` (live-model extraction): the model extracts the whole request. Its items are checked one by one: an item that
  breaks the schema or whose quote is not in the masked text word for word is dropped and listed in `model_report.rejected`;
  an item whose claim its quote doesn't support is demoted to Unclear by the verifier, as for the rules. Where the model and
  the rules quote overlapping text with the same category and label, the rules item is kept (it carries the parsed date,
  money or count) and marked `source: "rules+model"`. The rules then fill in anything the model said nothing about.
  Missing decisions are worked out from the final list, as in every mode. `briefready/model_eval.py` measures this mode
  against the corpus; see [model-evaluation.md](model-evaluation.md).
- `rules_fallback`: an AI mode was requested but there was no key, the call failed, the model refused or was cut off, or
  (hybrid only) a suggestion failed verification.

The mode and a note are returned with every analysis and displayed in the UI.

## Frontend

Vanilla ES modules in `public/js`, no build step. Flask serves two pages: `public/landing.html` at `/` and the workspace,
`public/index.html`, at `/app`. Styles are `css/tokens.css` (design tokens), `css/components.css`, `css/app.css`
(workspace) and `css/landing.css` (landing page); see [design-system.md](design-system.md).

| Module | Role |
|---|---|
| `dom.js` | Element builder (text nodes only, never HTML), icons, badges, toast, copy and download |
| `ui.js` | Dialogs (`openDialog`, `confirmDialog`), focus trapping, `inert` isolation, menus |
| `state.js` | The in-memory session, undo/redo snapshots, entry status (`entryStatus`), per-entry history (`logEvent`) |
| `api.js` · `resilience.js` · `legacy.js` | API calls with timeouts and plain-language errors; global error notice; old-browser message |
| `source.js` | Source highlighting and the evidence inspector |
| `views.js` | Analysis summary, requirement list, conflicts (resolve / ignore) |
| `brief.js` | Brief editor and checklist |
| `questions.js` | Grouped questions and the clarification email |
| `reply.js` | Answer-back review, apply, change log |
| `history.js` · `timeline.js` | History view: per-requirement history, decision timeline, knowledge risk |
| `decisions.js` | Pure functions for the decision timeline and knowledge risk (sources, senders, bus factor, flags) |
| `present.js` | Presentation mode |
| `export.js` | Export payloads, print fallback |
| `draft.js` · `persist.js` | Opt-in local draft: storage, and the autosave / restore interface |
| `projects.js` · `library.js` | Local project library (one localStorage key per project, plus an index) and the Projects dialog |
| `audit.js` | Append-only, hash-chained audit log: append, verify, CSV |
| `signoff.js` | Named sign-offs on brief entries, one at a time or for the whole brief |
| `main.js` | Boot, view routing, rendering, keyboard shortcuts |
| `landing.js` | The landing page's live demo, which sends the built-in or typed example to `/api/analyze` in rules-only mode |

The workspace has six views (`intake`, `analysis`, `brief`, `questions`, `reply`, `history`). `setView` shows one at a
time. A change dispatches `br:render`, which rebuilds every view from `state`; typing updates `state` without
re-rendering, so focus and the caret are never lost (`br:edited` only repaints the header).

### Entry status and history

`entryStatus(entry)` gives one of four states shown in the brief: `client` (verified client wording), `edited` (client
wording you changed), `unresolved` (unclear, missing or conflict) and `awaiting` (added by you, or not verified). Each
brief entry carries a `history` array of events, `{at, type, by, ...}`, where `by` is `analysis`, `you` or the reply
document id. Events: extracted, added, edited (one per editing session), restored, priority, moved, and from replies
answered, negative, corrected, clarified, retracted, accepted. A user edit is always `by: "you"`; only answer-back adds
client events, and only from a verified quotation. History is kept in the tab (and in the draft, if enabled) and is
limited to the current brief: there is no cross-project audit log.

### Decisions and knowledge risk

`decisions.js` treats a brief entry as a *decision* when it is settled: client wording, an answer, or wording you
wrote (unclear, missing and conflict entries are open questions). A decision's sources are the documents behind it
(its own quotation plus every client event in its history), the people who sent them (`state.requestFrom`, each
reply's `from`; unnamed messages are one "Client"), you if you wrote or rewrote it, and anyone with an active sign-off.
The bus factor is the smallest group of people whose absence leaves more than half the decisions with no source
(checked exactly for groups of up to four). Flags: one person, one message holding at least half the decisions,
deliverables/features/constraints/timeline/budget with one source and no sign-off, your wording only, two or more
corrections or retractions, and sign-offs whose recorded text no longer matches.

`answerback.apply_reply` tags every change-log row with a `change_type` (answered, negative, corrected, retracted,
removed, clarified, still_unclear, added) and every unmatched statement with a `kind` (conflict, ambiguous_correction,
ambiguous_retraction, unmatched, superseded), which the review screen uses to group them. A whole reply is one undo step.

## Local draft recovery

The server remains stateless. `draft.js` stores a versioned snapshot in `localStorage` only after the user records consent
(`briefready.draft.consent.v1`). The snapshot keeps each source document once and drops analysis fields that duplicate the brief.
Writes are debounced, refused without consent, capped in size, and rejected when another tab has saved a newer draft; restore is
always an explicit user action. Corrupt, blocked or quota-exceeded storage returns a status instead of throwing, and disabling
consent deletes the stored draft. Nothing is sent over the network.

### Projects, sign-offs and the audit log

With the same consent, `projects.js` keeps each analysed request as a project under `briefready.project.<id>.v1`, with a
small index (`briefready.projects.v1`) for the switcher. A project is `{version, id, name, createdAtMs, updatedAtMs,
snapshot}`, where `snapshot` is the same object as a draft (so it validates the same way) and now also carries the
project id, name and audit log. It is written on every autosave, and straight away before switching or starting a new
project. Writes are refused without consent, capped at 1.5 MB per project, and report quota errors. Turning consent off
deletes every project and the stored name (`briefready.yourname.v1`).

A sign-off is stored on its brief entry as `acks: [{id, name, role, at, textAtAck, recordedBy, revokedAt}]`. It covers
`textAtAck`; when the entry's text differs, the sign-off is shown, exported and flagged as being for an earlier wording.
Sign-offs are part of the brief, so Undo applies to them.

`state.audit` is an append-only list of `{seq, at, actor, action, target, detail, prev, hash}`. `logEvent` adds an
entry for every requirement event except the original extraction; the analysis, reply application, accepted
statements, sign-offs, withdrawals, renames, exports, opening a project and Undo/Redo add their own. The log is kept
out of the undo snapshots, so Undo records an entry instead of removing one. `hash` is FNV-1a over the entry's fields
including `prev`, the previous entry's hash; `verifyAudit` reports the first entry whose hash or link does not match.
This catches edits made outside the app, not a determined forger with access to the browser: it is not a signature.
The log keeps the newest 2,000 entries.

## Dates, money and counts (`interpret.py`)

`extract.py` finds the spans; `interpret.py` records what each one does and does not say, in the item's `value`:

| Input | Result |
|---|---|
| `2027-01-15`, `15/01/2027` | Confirmed, `date_kind: explicit` |
| `05/06/2027` | **Unclear**, `ambiguous_format`, both readings in the question |
| `10 January` | Confirmed, `explicit_no_year`, `assumed` year and the reason |
| `tomorrow`, `end of month`, `by Thursday` | Confirmed, `relative`, the computed date as a written `assumption` |
| `next Friday` | **Unclear**, `relative`, both common readings |
| `within two weeks` | Confirmed, `relative_duration`; the assumption says the start point is not stated |
| a time without a zone (`at 5pm`) | **Unclear**; with a zone (`5pm EST`) the zone is recorded, never converted |
| `Budget around 50k`, `between 1 and 2 lakhs` | **Unclear** (no currency; never assumed, even for lakh), `budget_type` estimate / range |
| `$5,000`, `₹50,000 fixed`, `max 3000 dollars` | Confirmed with `currency` and `budget_type` stated / fixed / maximum |
| `a few hundred users` | **Unclear**, `count_kind: vague`, `number: null` |
| `10–15 users`, `about 500 users` | Confirmed as `range` / `approximate`; the hedge stays in the quotation |

Early Hinglish follows the same rules: `Diwali se pehle` and `Holi tak` are **Unclear** like `before Diwali`; `2-3 hafte mein`
is a `relative_duration`; `Budget 2-3 lakh hai` and `Budget 50 hazaar` stay **Unclear** (no currency); `lagbhag 5000 rupees`
is a Confirmed `estimate` and `₹15,000 tak` a `maximum`. Hinglish vague words live in `lexicon.py` (`hi_timing`, `hi_style`,
`hi_usability`), negation after the noun ("payment nahi chahiye") and "chahiye" as a request or requirement marker in `engine.py`.

Relative dates are explained against `reference_date`: the user's local date sent by the browser (validated, within two years),
or the server date if none is sent. It is returned with the analysis and reused for replies, and it only ever appears in
explanations; it never makes a date Confirmed that would otherwise be Unclear.

## Preview host (why a Next.js folder exists)

The platform that hosts the live preview only starts a Next.js server. To keep the product in Python as specified, the Next
side is a **thin bridge**: `next.config.ts` serves `public/index.html` at `/` and adds security headers;
`src/app/api/{analyze,answer,export,extract-file,email,config,samples,health}/route.js` (plain JavaScript) pass the HTTP
request to `python3 -m briefready.bridge` (stdin/stdout JSON), which calls the very same `api.handle`. Outside the preview,
deploy `app.py` with Flask/gunicorn and ignore `src/` and `next.config.ts`. The preview host has no database: the
Postgres/Drizzle starter files it was created from have been removed.
The bridge never reads, logs or stores bodies. Its AI rate limit is a small JS counter that counts every AI analysis
(`mode` `hybrid` or `model`, or the older `use_ai`), because each request runs in a new Python process whose own limiter
starts empty. It waits 85 seconds for Python, which is longer than the longest AI timeout (see configuration.md).
