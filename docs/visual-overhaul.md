# BriefReady visual review

This branch updates the Flask product based on `ae86f5a`. Run it locally to explore both the landing page and the workspace. The [design system](design-system.md) explains the shared controls, typography, colours and responsive behaviour.

## Local preview

Use a separate checkout so any work in an existing clone stays intact. In Windows PowerShell with Python 3.11 or newer, run

```powershell
git clone --single-branch --branch design/briefready-visual-overhaul https://gitlab.com/aayush669.as/BriefReady.git BriefReady-design
Set-Location BriefReady-design
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On macOS or Linux, use the same clone command and run

```sh
cd BriefReady-design
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open [the landing page](http://127.0.0.1:5000/) or [the workspace](http://127.0.0.1:5000/app). No API key is required. The Next.js preview host has its own root rewrite to `/index.html`. Flask serves `public/landing.html` at `/` and `public/index.html` at `/app`.

For a short review, choose the fashion e-commerce sample, analyse it and select **advanced** in the evidence panel. Edit a brief entry, undo it and try the **Edited** filter. Open the questions and generate a clarification email. In Client replies, insert the example reply, review the deadline change and confirm. Inspect the timeline, export a document and press **Present**.

## Screens and preserved features

| Screen | Visual changes | Existing functionality checked |
|---|---|---|
| [Landing](screenshots/01-landing.png) | A marked-up letter links to five findings. Six real workspace excerpts illustrate the flow. | Sample selection, typing, errors, real rules-only analysis and workspace navigation. The May 10 to May 20 example is a separate reversible illustration. |
| [Client request](screenshots/02-paste.png) | Manuscript-style editor with a quieter guidance column and clearer upload and draft controls. | Paste, sample requests, file reading and errors, sender attribution, rules and optional AI settings, local recovery. |
| [Analysis](screenshots/03-analysis.png) | Labelled counts, row selection and coordinated highlighting across the source and inspector. | Confirmed, unclear and missing filters, search, quotation verification, offsets and source switching. |
| [Conflicts](screenshots/04-tensions.png) | Each comparison pairs the two source statements and puts the question alongside the explanation. | Evidence, impact, clarification, copy, resolve, ignore and reopen. |
| [Brief](screenshots/05-brief.png) | Document heading, section rules, status markers, priorities, search and filters. | Edit, move, add, remove, undo, redo, restore wording, checklist and named sign-offs. User wording remains separately attributed. |
| [Questions](screenshots/06-questions-email.png) | A stronger priority hierarchy, clearer selection controls and a readable email draft. | Prioritise, edit, select, reorder, mark answered, copy and download. Email is drafted for review. |
| [Answer-Back](screenshots/07-answer-back.png) | Side-by-side comparison on wide screens and stacked differences on phones. Proposals and applied edits have distinct treatments. | Verified reply evidence, negative answers, corrections, retractions, cancellation, application and undo. |
| [History](screenshots/08-history.png) | Grouped entries, clearer authorship, time labels and references to the original requirement. | Per-requirement history, navigation, decision timeline, actor filter and named sign-off record. |
| Knowledge risk and audit | Dependency warnings, readable tables and a focusable area for wide audit records. | Single-person, single-message and edited-wording risks, hash verification and CSV export. |
| Projects and dialogs | Shared controls, focus treatment, form labels, empty states and confirmation surfaces. | Project switching, opt-in recovery, named users, keyboard shortcuts and focus return. |
| Export | Clearer format labels, menu boundaries and mobile alignment. | Copy Markdown, download PDF, Word, Markdown or text, and use the browser print preview. Export contents and graphics are unchanged. |
| [Presentation](screenshots/09-present.png) | Dark cover, larger document headings, numbered facts and clearer open decisions. | Original slide sequence, evidence toggle, keyboard controls, full-screen controls and exit focus. |

### Layout checklist

- [x] Preserve both Flask entry points and all six workspace destinations in their existing order.
- [x] Keep the header, navigation, main document, evidence rail, source tabs, brief outline and intake guidance in their original positions.
- [x] Keep the existing drawer, phone sheet, horizontal navigation and one-column intake breakpoints.
- [x] Preserve editor sections, field identifiers, reply review order, question groups and all four History tabs.
- [x] Preserve menu actions, dialog behaviour, keyboard controls, draft consent and export formats.
- [x] Leave Python, API routes, authentication, data models, analysis, verification, audit calculations, dependencies and the Next.js host untouched.

The landing page is the only new composition. Within the app, the audit table acquired a labelled, keyboard-focusable scroll wrapper so its six columns fit on phones. Narrow headers reuse the icon-only controls and accessible save status. Undo and redo have explicit accessible names. The upload and presentation icons are decorative. Empty warning and chart slots omit absent DOM nodes to prevent a literal “null” from appearing. The screenshot script scrolls to the reply review before capturing it.

## Validation

| Check | Result |
|---|---|
| Baseline `python -m pytest` | 507 passed |
| Final `python -m pytest` | 511 passed, no skips or failures. Four new cases cover the landing page and 360, 390 and 768 px workflows. |
| `python -m briefready.doctor` | 9 passed, no warnings |
| `node --test tests/js/*.test.mjs` | 28 passed, also exercised through pytest |
| `python scripts/evaluate.py` | 603 of 603 checks before and after. The same 66 synthetic requests and 6 replies were used. |
| `python scripts/evaluate_model.py --simulated` | All 66 requests completed using the scripted model. No live provider call. |
| `python scripts/screenshots.py` | Nine regenerated desktop PNGs, including the proposed changes in Answer-Back. |
| Accessibility | Eight repository accessibility tests passed. axe-core reported no violations in 21 tested states or in the separately scanned live demo at 360 and 1440 px. Keyboard, focus return, status announcements and reduced motion were exercised. |
| Responsive review | 144 browser observations at 360, 390, 768, 1024, 1280, 1440 and 1920 px. No page overflow, measured clipped controls or uncaught page errors in the final sample. |
| Additional checks | The six walkthrough steps and all 13 slides in the initial fashion-store sample were checked at the seven widths plus 320 px. |

The baseline export menu extended 133 px beyond both phone viewports. At 360 px the audit table extended 17 px beyond the viewport. The current menu stays aligned with its trigger and the table scrolls inside its labelled region. The separate tablet regression checks that the save indicator and Undo do not intersect.

The widths were simulated with Chromium. Automated testing cannot establish full WCAG 2.2 AA conformance. Physical devices, other browser engines, live Claude credentials and a human screen-reader review remain untested. The simulated evaluation deliberately includes faulty proposals. See [evaluation](evaluation.md) for limits of the synthetic data, including the existing ambiguity in a bare GBP range.

## Local performance

Seven fresh browser contexts per route and version, medians at 1440 × 900, reduced motion, loopback Flask server, no network throttling. Bytes are the navigation and resource encoded body sizes through initial network idle. Timings are milliseconds. Analysis time runs from clicking Analyse to the first animation frame with the workspace visible for the e-commerce sample.

| Metric | Landing before | Landing after | Workspace before | Workspace after |
|---|---:|---:|---:|---:|
| Initial requests | 13 | 14 | 34 | 34 |
| Initial bytes | 274,519 | 313,158 | 481,801 | 481,281 |
| Load event | 53.0 | 61.4 | 77.4 | 81.7 |
| First contentful paint | 64 | 72 | 68 | 72 |
| Analysis to visible frame | — | — | 43.9 | 48.3 |

The landing page adds 38,639 bytes and one initial request. The six lazy WebP excerpts total 126,620 bytes if all are viewed. The live demo waits until the built-in example is in view. Custom text is submitted only on request. The workspace transfers 520 fewer bytes. Small timing differences on loopback can vary between runs.

## Changed files

The complete list follows. All front-end code is served directly. There are no new build dependencies.

```text
docs/README.md
docs/design-system.md
docs/screenshots/01-landing.png
docs/screenshots/02-paste.png
docs/screenshots/03-analysis.png
docs/screenshots/04-tensions.png
docs/screenshots/05-brief.png
docs/screenshots/06-questions-email.png
docs/screenshots/07-answer-back.png
docs/screenshots/08-history.png
docs/screenshots/09-present.png
docs/visual-overhaul.md
public/css/app.css
public/css/components.css
public/css/landing.css
public/css/tokens.css
public/img/folio.svg
public/img/workflow/01.webp
public/img/workflow/02.webp
public/img/workflow/03.webp
public/img/workflow/04.webp
public/img/workflow/05.webp
public/img/workflow/06.webp
public/index.html
public/js/history.js
public/js/landing.js
public/js/present.js
public/js/views.js
public/landing.html
scripts/screenshots.py
tests/e2e/test_visual_workflow.py
```
