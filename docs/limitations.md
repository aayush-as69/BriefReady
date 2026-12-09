# Limitations, browser support and roadmap

BriefReady is built so that what it misses shows up as **Missing** or **Unclear**, and nothing is ever falsely
**Confirmed**. These are the limits you should know about.

## Analysis

- **English only, and rule-based.** Unusual phrasing is missed. Detection is measured only on synthetic test cases (66 requests and 6 replies, see [evaluation.md](evaluation.md)). That is **not** a claim of real-world accuracy, and one known gap is listed there.
- **Dates, money and counts are read cautiously.** Ambiguous day/month formats, "next Friday", times without a time zone, budgets without a currency and vague counts become Unclear with a question. Relative dates are worked out from your browser's local date. Month and weekday names are read in English only. See [architecture.md](architecture.md#dates-money-and-counts-interpretpy).
- **Tensions are heuristics.** "No tension detected" does not prove there is none.

## Answer-back

- Replies are matched to decisions **by topic**, with one reply item per open decision. For example, a colour in a reply can answer an open design question even though it doesn't define a style word. Always review the change log.
- Negative answers ("no budget limit") are applied only when they name the decision. A bare "no preference" is listed as unmatched.
- A correction replaces a Confirmed value only when there is a correction word and the new quotation verifies. A reply that contradicts a Confirmed value without one changes nothing and goes to **Needs your review**.
- If a correction or retraction could refer to more than one earlier statement, nothing changes. A vague instruction like "ignore my last message" is shown as unmatched.

## Product

- **PDF** export covers Western European characters only. For other scripts, use Word export or your browser's Save as PDF.
- **Undo and redo** cover the current tab only.
- **One brief at a time.** There is no project list, account or audit log. Requirement history covers the current brief only, and lives in the tab (and in the draft, if you turn draft recovery on).
- **Draft recovery** is not encrypted.
- The **rate limiter** keeps its counts in memory, separately in each server process.
- The **AI modes** are tested with fake transports (schema validation, made-up quotations, masking, refusals, fallback) and a scripted stand-in model. The quality harness for live-model extraction is ready, but [its report](model-evaluation.md) says plainly whether a live run has been recorded yet.

## Browser support

BriefReady supports current Chrome, Edge, Firefox and Safari 15 or later, on desktop and mobile. It needs JavaScript
modules. A browser without them, or with JavaScript turned off, shows a short message instead of a blank page.

Newer browser features are optional, and the app falls back when they're missing:

| Missing feature | What happens |
|---|---|
| IntersectionObserver | Nothing; the workspace no longer uses it |
| Async clipboard | Copying uses the older method, or asks you to copy by hand |
| `inert` | The presentation hides the page behind it from screen readers with `aria-hidden` |
| Fullscreen API | The Full screen button is hidden |
| Local storage | Draft recovery says it's unavailable, and everything else works |

The browser tests run in **Chromium only** (Playwright). Firefox and Safari behaviour is covered by these fallbacks and
by a jsdom run with the newer features removed, not by running those browsers.

## Roadmap

- Lexicons for other languages
- A taxonomy file that users can edit
- Numbered answers in replies ("1. … 2. …")
- Recognising more ways people phrase corrections
- A larger evaluation corpus built from real client messages, collected with consent and anonymised

These are intentionally **not** planned: live-model extraction with a quality report, a decision timeline or bus-factor
view, and multiple projects, audit logs or named acknowledgements.
