<div align="center">

# BriefReady

**Turn a vague client message into a brief you can stand behind.**

Every fact is tied to the client's own words. Anything vague or undecided stays open, and comes with a question to ask.

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-17606f)
![Flask](https://img.shields.io/badge/backend-Flask-17606f)
![Vanilla JS](https://img.shields.io/badge/frontend-vanilla%20JS%2C%20no%20build-17606f)
![No API key needed](https://img.shields.io/badge/API%20key-not%20required-16a34a)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Features](#features) · [Documentation](docs/README.md) · [Deploy](docs/deployment.md)

<img src="docs/screenshots/03-analysis.png" alt="BriefReady analysing an e-commerce request, with the evidence inspector explaining an unclear term and the client's words highlighted" width="900">

</div>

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

```bash
git clone https://github.com/aayush-as69/BriefReady.git && cd BriefReady
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py                      # open http://127.0.0.1:5000
```

You don't need an API key, a database or Docker. Choose a sample request, or paste your own, and press **Analyse request**.

To check your setup, run `python -m briefready.doctor`. It reports anything that's wrong and how to fix it.

## How it works

```mermaid
flowchart LR
    A[Client message<br/>pasted or uploaded] --> B[Rules engine<br/>deterministic Python]
    B --> C{Quote verifier}
    AI[Optional: Claude<br/>suggestions or<br/>live-model extraction] -. proposals only .-> C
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
- Optional live-model extraction with Claude, held to the same quote verification, with a [quality report](docs/model-evaluation.md) against the evaluation corpus.
- Clear messages when you're offline, the server is slow or a request times out. Your work is kept.
- Keyboard and screen-reader support, checked with axe-core.

</td></tr>
</table>

See the **[user guide](docs/user-guide.md)** for a walkthrough with screenshots.

| Brief | Client reply | Presentation |
|---|---|---|
| <img src="docs/screenshots/05-brief.png" alt="Editable project brief"> | <img src="docs/screenshots/07-answer-back.png" alt="Reviewing a client reply before it is applied"> | <img src="docs/screenshots/09-present.png" alt="Client presentation cover slide"> |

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
| [Deployment](docs/deployment.md) | Running locally, Render, Vercel, Heroku-style hosts, Docker, health checks and troubleshooting |
| [Testing](docs/testing.md) and [Evaluation](docs/evaluation.md) | Test suites, recorded results and evaluation scores |
| [Contributing](CONTRIBUTING.md) and [Security](SECURITY.md) | Ground rules and the security model |

## Development

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium   # once, for the browser tests
python -m pytest                        # unit, corpus, API, end-to-end and accessibility tests
python scripts/evaluate.py --write      # regenerates docs/evaluation.md
python scripts/screenshots.py           # regenerates docs/screenshots/
```

The stack is Python 3.11 with Flask, and the analysis engine uses only the Python standard library. The frontend is
HTML, CSS and plain JavaScript modules, with no framework and no build step. The repository also includes a Next.js
starter that hosts the live preview. BriefReady doesn't depend on it; see
[docs/architecture.md](docs/architecture.md#preview-host-why-a-nextjs-folder-exists).

## Honest limits

BriefReady reads English only and uses rules. If it misses a phrasing, the item shows up as Missing; it is never
falsely marked Confirmed. Accuracy is measured on synthetic test cases only, which says nothing about real-world
accuracy. Browser tests run in Chromium. For the full list, see [docs/limitations.md](docs/limitations.md).

## License

MIT. See [LICENSE](LICENSE).
