# Testing

```bash
pip install -r requirements-dev.txt
python -m pytest                    # everything that can run in this environment
python -m pytest tests/e2e          # Playwright journey (skipped automatically if Chromium cannot launch)
node --test tests/js/*.test.mjs     # browser-module unit tests (also run by pytest when Node is present; any Node 20+)
# draft recovery end-to-end in jsdom (also run by pytest when Node can require jsdom):
cd /tmp && npm i jsdom && cd - && NODE_PATH=/tmp/node_modules python -m pytest tests/test_draft_recovery.py
# accessibility scans use a local copy of axe-core (test-only; never loaded by the app or from the network):
cd /tmp && npm i jsdom axe-core && cd - && NODE_PATH=/tmp/node_modules python -m pytest tests/e2e/test_accessibility.py
```

## Suites

| File | What it covers |
|---|---|
| `tests/test_core.py` | Whitespace/offsets, sentences, contact masking round-trip, **date parsing**, **number parsing**, quantities, **budget extraction**, **vague-term recognition**, **Confirmed / Unclear / Missing classification**, applicability, **duplicate detection**, negation, taxonomy validation |
| `tests/test_workflow_units.py` | **Exact-substring verification**, offsets, paraphrase/fabrication rejection, demotion-never-promotion, **tension detection** (evidence can’t be invented), **question prioritisation**, **brief generation**, **export formatting**, **answer-back updates** (only answered decisions change, forged items re-verified) |
| `tests/test_answerback.py` | **Negative answers** (missing → confirmed, never a false positive), **corrections** (replace a Confirmed value, drop the old “not …” value, require a correction cue), **retractions** (reopen the decision, remove brief/checklist entry, ignore “don’t forget”), exact-quote integrity of every reply signal; the spec examples (₹ budgets, “no existing system”, “no longer need the mobile application”), conflicts flagged for review, vague replies changing nothing, one-item retraction in a multi-item category, retraction records and history surviving later replies and the API round trip, forged history/records not trusted, retracted ids never reused |
| `tests/test_model_mode.py` | Live-model extraction: per-item rejection of invented quotes and invalid items, agreement with the rules, demotion of unsupported claims, safety net, refusal and cut-off fallback, request payload, the API `mode` switch and rate limit, and the quality-report harness (simulated run, record and replay, no guessing, no key) |
| `tests/test_api_ai.py` | API validation, CSRF/Origin/Content-Type, size limits, XSS-as-data, no body logging, rate limiter, CORS, optional AI (no key, hybrid, fabricated quote, unsupported claim, malformed output, transport failure, masking, delimiter injection), static HTML accessibility audit |
| `tests/test_draft_recovery.py` + `tests/js/draft.test.mjs` | Consent off by default, opt-in writes, restore round-trip, discard/clear, corrupt and unavailable storage, quota errors, oversized drafts, stale/cross-tab overwrite protection, duplicate-data avoidance, markup defaults |
| `tests/e2e/jsdom_draft.cjs` (via `tests/test_draft_recovery.py`) | Draft recovery through the real UI and live API: nothing stored without consent, save + refresh + restore of brief edits, discard, clear, corrupt draft, blocked storage, newer draft from another tab (offered, never overwritten), consent withdrawn in another tab, same-origin requests only |
| `tests/test_ambiguity.py` | Explicit vs relative dates, day/month-ambiguous formats, “next Friday”, durations, missing year, time zones, pinned reference date; budgets without currency, lakh ranges, fixed/estimate/maximum/range, shared range units; vague, approximate and en-dash range counts; reference date through the API and replies |
| `tests/test_validation.py` | Uploads (UTF-8/UTF-16 BOM, invalid UTF-8, PDF/PNG/EXE/.doc/RTF, zip renamed to .txt, fake .docx, zip bomb, entity declarations, damaged docx, .eml plain/HTML with addresses dropped, path-like names, size/char/base64 limits, CSRF), malformed/missing JSON fields, invalid UTF-8 bodies, limit boundaries, oversized bodies, no stack traces, static path traversal, JSON 404/405, pathological inputs at the limit, no client content in logs |
| `tests/test_jsdom_journeys.py` | Runs `tests/e2e/jsdom_smoke.cjs` and `jsdom_draft.cjs` against a live server when Node + jsdom are installed |
| `tests/test_email.py` | Clarification email: subject, intro, grouping and numbering, every question’s wording kept, answered/empty/duplicate questions left out, no-questions follow-up, names cannot add lines, determinism, `/api/email` validation and CSRF |
| `tests/test_brief_editing.py` | Priorities exported in Markdown and text, unknown priorities dropped, a moved and edited entry keeps its source quote and offsets, export API accepts priorities |
| `tests/test_export_formats.py` | Title page with metadata and status tables, embedded logo, grouped questions and page numbers in PDF, Word and Markdown/text; **quotations re-checked against the sent source texts** (a forged quotation is exported as Awaiting confirmation, never as client-stated); exports without sources are not described as re-checked; metadata and question groups whitelisted. PDF structure (xref offsets, EOF), every section/quote/TBC/checklist/question present (via `pdftotext` when installed), line wrapping inside the margin, PDF string escaping, refusal of characters the base fonts cannot draw, Word parts are well-formed XML with escaped text and no control characters, Word round trip through BriefReady’s own .docx reader (₹ kept), byte-for-byte determinism, export API base64, section and CSRF checks |
| `tests/test_eval_corpus.py` + `tests/eval_corpus.json` | **Expanded evaluation corpus**: 36 more requests (INR lakhs, EUR “1.500”, GBP, no currency, ambiguous/partial dates, quarters, holidays, hyphenated and vague counts, bullet lists, e-mail signatures, chat-style text, exclusions, existing systems, integrations, contradictions, non-native English, very short and fully vague requests) and 6 client replies, checked by `briefready/evaluation.py`; the golden corpus runs through the same checker; a meta-test proves wrong expectations fail. `python scripts/evaluate.py --write` regenerates `docs/evaluation.md` |
| `tests/test_golden_corpus.py` | **30-request golden corpus** (`tests/golden_corpus.json`) with per-request expectations plus invariants checked on every request |
| `tests/e2e/test_accessibility.py` | **axe-core** scan (WCAG A/AA + best practice) of 12 states: landing, empty app, empty-submit error, draft consent, analysed, email panel, brief search with no results, reply preview, change log, presentation, contradictions, phone width; keyboard-only paste-and-analyse with skip link and focus placed on the results; full Tab walk with no trap, no repeated stop, visible focus on every stop and no positive tabindex; brief editing, Alt+↓ reordering and the email panel by keyboard (focus returns to its button, `aria-expanded` kept in step); presentation keeps focus inside and restores it; no horizontal scrolling at 320 px (workspace and presentation); reduced motion; error and toast announcements |
| `tests/e2e/test_recovery.py` | Server unreachable, 502 error page, 429, unreadable JSON, a request that never answers (Playwright clock: times out after 30 s), going offline and back (banner, editing continues, reply text kept), export and email failures leave the brief untouched, start-up failure with “Try again”, unexpected script errors show a notice and keep the work, `nomodule`/`noscript` fallbacks |
| `tests/e2e/jsdom_compat.cjs` (via `tests/test_jsdom_journeys.py`) | The app in a browser without IntersectionObserver, the async clipboard, AbortController, `inert` and fullscreen: starts, analyses, copies with the fallback, presents with `aria-hidden` instead of `inert`, restores on close, no script errors |
| `tests/test_diagnostics.py` | Liveness stays minimal; full health runs engine/export/file/settings checks and returns 503 naming a failed check; no secret, path or environment value in any output; every invalid setting is named (non-numeric limits, `*` CORS, origins with paths or plain http, odd `TRUST_PROXY`, short key); a bad number no longer stops the server; the doctor passes on this checkout and on a live server, explains a bad setting with a fix, catches a proxy that strips security headers and CSRF protection, and reports an unreachable server; deployment files agree on the health path |
| `tests/e2e/test_workflow.py` | Real-browser journey through the six workspace views: paste → analyse → verify → review → edit brief → questions → export menu → client reply → history and change log; keyboard tab navigation; accessible names; the evidence panel as a phone sheet |
| `tests/e2e/test_projects.py` | Sign-offs: recorded with name and role, shown as stale after a rewording, exported (with “for an earlier wording”), withdrawn, undone; bulk sign-off skips open questions and clears the knowledge-risk flag; the audit log lists every action, stays intact, logs Undo and downloads as CSV; projects: the off state, turning saving on, naming yourself and the project, two projects, switching, surviving a reload, deleting, and turning saving off deleting them all |
| `tests/js/audit.test.mjs` · `tests/js/projects.test.mjs` | Audit chain, tamper detection (edit, removal, reordering), clamping and trimming, CSV quoting and formula defusing; project storage without consent, save/list/load/delete, invalid ids and snapshots, corrupt data, size and quota limits, clearing everything |
| `tests/e2e/test_decisions.py` | Decision timeline names the sender of each message (request and reply), filters by person and moves between tabs with the arrow keys; knowledge risk shows a bus factor of 1 for a single client contact and opens a flagged requirement in the brief |
| `tests/js/decisions.test.mjs` (via `tests/test_js_units.py`) | Senders, sources (messages, your rewrites, active sign-offs), timeline order and who decided, bus factor, every knowledge-risk flag, and stale sign-offs |
| `tests/e2e/test_workspace.py` | The redesigned workspace: view routing from the sidebar and `g`+key shortcuts, the shortcuts dialog and `/` search; the save indicator never claims a save that did not happen; per-requirement history keeps user edits and client changes apart and never labels a user edit as client-approved; one Undo reverts a whole reply and Redo reapplies it; question groups, keyboard reordering, “Mark answered” and “Answered in client reply 1”; conflicts resolved and undone; the evidence inspector explains a selected item |
| `tests/e2e/jsdom_smoke.cjs` | The main journey against the real front-end code in jsdom (no browser needed): validation, over-limit input, double submit, tracing, tensions, brief edit/undo, export, reply, change log, XSS. Shares `jsdom_harness.cjs` with the draft journey |
| `tests/e2e/test_visual_workflow.py` | The redesigned landing page: the annotated example, the live demo calling the real `/api/analyze` (rules only, custom text sent only on request) and the reversible revision illustration; the narrow navigation menu and history at 360, 390 and 768 px with no horizontal scrolling |
| `tests/test_vercel.py` | Vercel deployment: `vercel.json` builds only the Flask app (not the Next.js preview files), the function bundle keeps `public/`, and the app runs from that bundle with no database |
| `tests/js/bridge.test.mjs` (via `tests/test_js_units.py`) | The preview-host bridge counts `hybrid` and `model` analyses as AI calls for its rate limit, and does not count rules mode or malformed bodies |

## Critical acceptance checks

| Requirement | Where verified |
|---|---|
| Zero fabricated facts in Confirmed | `test_invariants` (every Confirmed quote equals `text[start:end]`) on all 30 corpus requests |
| 100 % of Confirmed items carry a verified quotation | same; `verified is True` asserted |
| Failed verification never promotes | `test_wrong_offsets_demote…`, `test_ai_cannot_get_unsupported_claim_confirmed` |
| Unanswered fields remain To be confirmed | `test_reply_updates_only_explicitly_answered_decisions`, `test_brief_only_contains_verified_quotes_and_tbc` |
| Replies update only explicitly answered decisions | `test_one_answer_does_not_resolve_unrelated_decisions`, `test_unrelated_reply_changes_nothing` |
| Tension detection never invents evidence | `test_invariants`, `test_verify_tensions_drops_invented_evidence` |
| Exports preserve classification rules | `test_export_preserves_classification_and_tbc`, `test_export_labels_user_added…` |
| Whole workflow works without an API key | all suites run with no key; `test_works_without_api_key_and_never_claims_ai` |

## Live-model run (14 December 2026)

`python scripts/evaluate_model.py --live --write` against `glm-5.3-flash` through BharatCode's OpenAI-compatible API
(`AI_PROVIDER=openai`), all 66 corpus requests, answers recorded in `evaluation-runs/`. Full results in
[model-evaluation.md](model-evaluation.md):

- Checks passed: rules engine 589/589, live model + rules safety net 543/589 (92.2%), live model alone 529/589 (89.8%).
- Evidence integrity held: 229 of 229 confirmed items have an exact, verified quote, and re-verification found nothing to
  fix in 66 of 66 requests. 16 of 287 proposals (5.6%) were dropped before verification and 33 were demoted to Unclear.
- The model found 89 items the rules did not, but on this synthetic corpus it did not pass any check the rules failed.
  Its main weaknesses: it confirmed some values the corpus expects to stay Unclear (an unlabelled “£300 and £500” range,
  “€1.500”, “2-3 lakhs”, “before Diwali”), and it missed some vague wording and tensions.
- Median latency 3.1 s per request, slowest 9.1 s. 53,831 tokens in and 13,950 out. BharatCode is flat-rate, so no cost per run.
- Rules-only stays the default.

A second run the same day used `openai/gpt-oss-120b` on Groq's free tier
([report](model-evaluation-gpt-oss-120b.md)): model + rules 544/589 (92.4%), model alone 526/589 (89.3%), 229 of 229
confirmed items exact and verified, 3 of 251 proposals dropped and 44 demoted. Its latency figures include waits for the
free tier's rate limit, so they do not measure the model's speed. Two fixes came out of this run: BriefReady now sends its
own User-Agent (Groq's gateway refused Python's default with a 403), and the eval script retries rate-limited calls and
resumes from answers already recorded that day.

### Rules veto (same day, rebuilt from the recorded answers)

Both runs showed the models confirming values the rules engine reads as ambiguous. Live-model mode now has a rules veto:
when the model calls something Confirmed but the rules engine has an Unclear item on the same words, the rules' Unclear
item and its question are kept. Rebuilding both reports from the recorded answers (`--replay`, so the models' answers are
unchanged) gives:

| | glm-5.3-flash | gpt-oss-120b |
|---|---:|---:|
| Model + rules safety net | 543 → 564/589 (95.8%) | 544 → 560/589 (95.1%) |
| Model alone | 529 → 547/589 (92.9%) | 526 → 547/589 (92.9%) |
| Never confirms what it should not | 7/11 → 12/12 | 8/11 → 12/12 |
| Items kept Unclear by the veto | 18 | 25 |

The veto relies on the same rules this corpus was written for, so these gains say most about the corpus, not about real
messages. The rest of the gap to the rules engine is mostly facts the models did not report as Confirmed.

## Results recorded for early Hinglish support (14 December 2026)

- `python -m pytest` with jsdom, axe-core, Playwright 1.63 + Chromium and `pdftotext`: **575 passed, 0 failed**
  (527 before; 48 new in `tests/test_hinglish.py`).
- `python scripts/evaluate.py`: **693 of 693 checks pass** over 74 requests and 8 replies (603 over 66 and 6 before).
  The 8 new requests and 2 new replies are Hinglish (category `hinglish`, 85 checks), written for this release.
- The live-model reports were not re-run: they cover the 589 checks that existed when they were recorded.

## Results recorded for the Round 3 features

- `python -m pytest` with jsdom, axe-core, Playwright 1.63 + Chromium and `pdftotext`: **452 passed, 0 failed**
  (live-model extraction 443, decision timeline and knowledge risk 446, projects, sign-offs and audit log 452).
- `python scripts/evaluate.py`: still **603 of 603 checks pass** (rules mode is unchanged).
- `python scripts/evaluate_model.py --simulated`: every evidence invariant holds (279 of 279 confirmed items exact and
  verified, 66 of 66 requests clean on re-verification), and every invented or reworded quote from the scripted model
  was dropped. No live model was called: there was no API key on the build machine.
- axe-core now also checks the decision timeline, knowledge risk and audit log tabs, the sign-off dialog and the
  Projects dialog: no violations.

## Results recorded for the workspace redesign

- `python -m pytest` with jsdom, axe-core, Playwright 1.63 + Chromium and `pdftotext`: **428 passed, 0 failed**
  (run on 8 December 2026, 60 s).
- axe-core found contrast, heading and ARIA problems in the first run of the new interface (nav numbers, chip counts,
  section numbers, a role-less `aria-label`, an `aside` used as a dialog, no level-one heading in the workspace). All
  were fixed; the scan now covers 18 states, including the brief editor, history, the export menu, the confirmation
  dialog and the phone evidence sheet.
- The new browser tests found two real bugs, both fixed: after typing in the brief, Undo stayed disabled and the change
  count did not appear until something else re-rendered; and the “Edited by you” line appeared only on leaving the
  field, shifting the layout under the next click.
- Screenshots in `docs/screenshots/` were regenerated with `python scripts/screenshots.py`.

## Results recorded when this version was built

- `python -m pytest tests` (excluding browser tests): **165 passed**.
- `tests/e2e/test_workflow.py`: **skipped in the build sandbox** — Chromium’s system libraries are not installed and root access
  was unavailable (exit code 127 on launch). These tests have therefore **not been executed**; run them on a normal machine.
- `tests/e2e/jsdom_smoke.cjs` (same journey, real front-end modules, live Flask API): **all checks passed**
  (`cd /tmp && npm i jsdom`, start `python app.py`, then `NODE_PATH=/tmp/node_modules node tests/e2e/jsdom_smoke.cjs`).
- Next.js host: `next typegen`, `tsc --noEmit` and `next build` pass; the preview health check passes.

## Results recorded for deployment diagnostics (Feature 12)

- `python -m pytest` with jsdom, axe-core, Playwright 1.63 + Chromium and `pdftotext`: **414 passed, 0 failed**.
- `python -m briefready.doctor` on this checkout: 8 passed, 1 warning (port 5000 was already in use in the test machine),
  0 failed. `python -m briefready.doctor --url http://127.0.0.1:5077` against `python app.py`: 11 passed, 0 failed.
- Fixed: a non-numeric `RATE_LIMIT_*` or `AI_TIMEOUT_SECONDS` value crashed the server at import with a bare
  `ValueError`; the page footer said pasted text is “never sent to a BriefReady server”, which was not true (it is sent to
  the server the page came from, analysed in memory and not stored), and now says what actually happens.

## Results recorded for error recovery and browser compatibility (Feature 11)

- `python -m pytest` with jsdom, axe-core, Playwright 1.63 + Chromium and `pdftotext`: **393 passed, 0 failed**.
- Fixed: the section menu crashed the whole UI layer in a browser without IntersectionObserver; requests had no time
  limit, so a hung server left “Analysing…” spinning forever; a failed start-up left the sample list empty with no way to
  retry short of reloading; a non-JSON error page produced a generic message; going offline was never explained;
  unexpected errors were silent; old browsers and disabled JavaScript showed a blank page.

## Results recorded for accessibility and keyboard tests (Feature 10)

- `python -m pytest` with jsdom, axe-core 4.14, Playwright 1.63 + Chromium and `pdftotext`: **383 passed, 0 failed**.
  Without axe-core the scan test is skipped with that reason; the keyboard, reflow and motion tests still run.
- Fixed because the new tests failed first: text in the accent blue was 4.48:1 on its tint (now 4.94:1, AA needs 4.5:1);
  landing-page highlights were 4.45:1; the stat buttons’ accessible names left out their visible text; the brief progress
  bar had no name; the email button pointed `aria-controls` at a panel that did not exist yet; question group headings
  skipped a level and sat in list items with `role="presentation"`; at 320 px wide the stats, brief toolbar, brief grid and
  question rows overflowed sideways, and the sticky header covered about a third of the screen.

## Results recorded for the expanded evaluation corpus (Feature 9)

- `python -m pytest`: **375 passed, 0 failed**. `python scripts/evaluate.py`: **603 of 603 checks pass** over 66 synthetic
  requests and 6 replies (see [evaluation.md](evaluation.md)). The corpus is synthetic, so this is rule behaviour, not real-world accuracy.
- Writing the corpus found real gaps, now fixed, each kept as a corpus expectation so it stays fixed: “5-page” / “10-page”
  counts were not read; “must have an online menu” lost both the list item and the requirement; “our existing inventory
  system” was a feature (now an integration when the text says to connect, otherwise a question); “€1.500” was read as 1.5
  euros (now asked about); “I can pay 800” was not seen as a budget; “Best,” in a sign-off was flagged as vague; “Q3” and
  “before Diwali” were ignored (now asked about); “intranet” and “online order facility” were not recognised; “$25 per
  hour” is now read as a rate; “simple … chatbot, payments, admin dashboard” with “$500” and “next week” now raises the
  scope tensions; “for a logo and business cards” is no longer taken as the client’s context.
- One known gap was recorded rather than hidden: “between £300 and £500” without a budget word was read as two amounts. Fixed on 14 December 2026: a “between … and …” range that names a currency is now one Unclear budget item.

## Results recorded for client presentation mode (Feature 8)

- `python -m pytest` with jsdom, Playwright 1.63 + Chromium and `pdftotext`: **330 passed, 0 failed**.
- `test_client_presentation_is_read_only_keyboard_driven_and_offline` opens the presentation, checks focus moves to the slide
  title and the page behind is inert, walks slides with the keyboard, checks the “You told us” / “Our suggestion” / priority
  labels and the quotations toggle, confirms there are no editable fields and **no network requests** while presenting, then
  closes with Esc and checks focus returns to the button.

## Results recorded for PDF and Word exports (Feature 7)

- `python -m pytest` with jsdom, Playwright 1.63 + Chromium and poppler’s `pdftotext`: **329 passed, 0 failed**.
- `test_pdf_and_word_downloads_and_print_fallback` downloads both files in Chromium, then checks that a brief with ₹ opens
  the clean print view with the rupee sign intact. One existing assertion in `test_api_ai.py` that used `pdf` as an
  example of an unsupported format now uses `html`.
- Checked by eye: the PDF in a viewer and the .docx converted by LibreOffice both show headings, coloured labels, source
  lines and page numbers.

## Results recorded for brief organisation (Feature 6)

- `python -m pytest` with jsdom and Playwright 1.63 + Chromium: **321 passed, 0 failed**.
- `test_brief_entries_can_be_prioritised_moved_searched_and_restored` sets a priority, edits an entry, moves it to another
  section (its source highlight still works), filters and searches (focus stays in the search box), downloads Markdown,
  restores the original wording, undoes the move, and reorders with Alt+↑.
- Fixed with this feature: inline `style` values were refused by the Content Security Policy (about 30 console errors per
  analysis). They are now applied through the CSSOM, and a full analysis logs no console errors.

## Results recorded for the clarification email (Feature 5)

- `python -m pytest` with jsdom and Playwright 1.63 + Chromium: **316 passed, 0 failed**.
- `tests/e2e/test_workflow.py::test_clarification_email_is_editable_and_copied_not_sent` opens the panel in Chromium, edits
  the text, copies it (clipboard checked), marks a question answered (the panel and its edits survive the re-render and a
  notice says the questions changed), then rebuilds the email with one fewer question.

## Results recorded for input validation (Feature 4)

- `python -m pytest` with jsdom and Playwright 1.63 + Chromium available: **306 passed, 0 failed**, in four consecutive runs.
- `python -m pytest --ignore=tests/e2e` without jsdom: **296 passed, 2 skipped** (the jsdom journeys).
- The older browser tests were repaired against the current single-page layout rather than loosened: the source-text check
  strips screen-reader labels, collapsed sections are expanded before clicking, the change-log header is read as text, the
  focus check now uses the keyboard (`:focus-visible`), and the mobile layout test waits for scrolling to settle (0 of 8
  runs failed after the change). One real bug was found this way: section toggles were duplicated on every render.

## Results recorded for draft recovery (Feature 1 follow-up)

- `python -m pytest` with jsdom and Playwright 1.63 + Chromium available: **216 passed, 2 failed** (the two pre-existing failures below).
- `python -m pytest --ignore=tests/e2e` without jsdom: all pass, the jsdom journey skips cleanly.
- `tests/e2e/test_workflow.py` in real Chromium: `test_draft_recovery_survives_reload` and
  `test_answer_back_shows_retractions_corrections_and_review_flags` pass. `test_mobile_layout_stacks_panels` is **flaky on the
  unchanged code too** (3 of 8 runs failed before this change): it measures the stacked panels without waiting for layout to
  settle. Tracked with the other browser-test fixes. Two older tests,
  `test_full_journey` and `test_keyboard_and_basic_accessibility`, **fail on the unchanged code as well** (an
  `innerText` assertion that no longer matches the highlighted source, and one form control without an accessible
  name). They are tracked for the validation and accessibility features rather than weakened here.

## Honest scope notes

- The golden corpus is **synthetic**. It is a repeatable regression benchmark of designed behaviour, not evidence of real-world
  accuracy. Measuring that requires real, consented client messages and human-labelled ground truth.
- The live Anthropic API is not called by the test suite; AI behaviour is tested with fake transports that return valid, fabricated and malformed output. `scripts/evaluate_model.py --live` is the live run, and its report says which kind of run produced it.
- Colour contrast is checked by the axe-core scans in `tests/e2e/test_accessibility.py` (WCAG A/AA rules) for the states listed above; no Lighthouse audit is part of the suite.

## Continuous integration

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs on every push to `main` and on pull requests:

| Job | What it runs |
|---|---|
| Python tests (3.11 and 3.13) | `python -m pytest --ignore=tests/e2e`, `python scripts/evaluate.py`, `python -m briefready.doctor` |
| Next.js preview host | `npm ci`, `npm run typecheck`, `npm run lint`, `npm run build`, `node --test tests/js/*.test.mjs` |
| Browser, accessibility and jsdom tests | `pip install -r requirements-dev.txt`, Playwright Chromium, axe-core and jsdom on `NODE_PATH`, `pdftotext`, then the full `python -m pytest` |

The browser job installs Chromium, axe-core, jsdom and `pdftotext`, so the suites that skip themselves locally run there.
