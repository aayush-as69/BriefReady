# Limitations, browser support and roadmap

BriefReady is built so that what it misses shows up as **Missing** or **Unclear**, and nothing is ever falsely
**Confirmed**. These are the limits you should know about.

## Analysis

- **English, plus early Hinglish, and rule-based.** Unusual phrasing is missed. Detection is measured only on synthetic test cases (74 requests and 8 replies, see [evaluation.md](evaluation.md)). That is **not** a claim of real-world accuracy.
- **Hinglish support is early.** BriefReady reads common romanised Hinglish (Hindi written in English letters, mixed with English) the way it reads English: urgency ("jaldi se", "turant"), style words ("kuch modern sa", "achha sa", "simple sa"), festival deadlines ("Diwali se pehle", "Holi tak"), durations ("2-3 hafte mein"), "lakh" and "hazaar" amounts, "lagbhag" and "tak" on budgets, exclusions ("online payment nahi chahiye", "chatbot ki zarurat nahi"), "chahiye" / "hona chahiye" as a requirement or request, and "koi jaldi nahi" as a negative answer. Devanagari script, full Hindi sentences, other Indian languages, Hinglish weekdays and "kal" (which means both yesterday and tomorrow) are not read. A Hinglish phrase it doesn't know shows up as Missing, never as a false Confirmed. The Hinglish cases are synthetic, written for this release.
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
- **Projects live in one browser.** There are no accounts and no sync: projects, sign-offs and audit logs stay in the browser's local storage, so another computer or browser can't see them. Clearing site data deletes them.
- **Sign-offs are recorded, not verified.** The person using the app records who signed off; BriefReady can't check that person's identity. The audit log's hash chain detects edits made outside the app, but it is not a cryptographic signature.
- **Draft recovery** is not encrypted.
- The **rate limiter** keeps its counts in memory, separately in each server process.
- The **AI modes** are tested with fake transports (schema validation, made-up quotations, masking, refusals, fallback) and a scripted stand-in model. Two live runs have been recorded through OpenAI-compatible APIs, `glm-5.3-flash` ([report](model-evaluation.md)) and `openai/gpt-oss-120b` ([report](model-evaluation-gpt-oss-120b.md)). In both, every Confirmed quote stayed exact and verified. Each model confirmed some values the rules read as ambiguous; a rules veto now keeps those Unclear, and with it both models still score below the rules engine on this synthetic corpus (about 95% against 100%), mostly because they leave out some stated facts. No Anthropic model has been measured yet.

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

- Wider Hinglish coverage (who-provides-what phrasing such as "photos main bhej dunga", weekdays, "kal" with a question) and other languages, starting with real consented messages
- A taxonomy file that users can edit
- Numbered answers in replies ("1. … 2. …")
- Recognising more ways people phrase corrections
- A larger evaluation corpus built from real client messages, collected with consent and anonymised
- Live runs with more models (including Claude) in [model-evaluation.md](model-evaluation.md), and a decision on whether
  live-model extraction should ever be the default
