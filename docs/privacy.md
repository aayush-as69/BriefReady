# Privacy and AI

BriefReady handles other people's messages, so it collects as little as it can and tells you exactly where your text
goes. For the security controls behind this, see [SECURITY.md](../SECURITY.md).

## Where your text goes

| What | Where it goes | Kept? |
|---|---|---|
| A request or reply you paste | Only the BriefReady server the page came from | No. It is analysed in memory and the request body is never logged. |
| A file you upload | The same server | No. It is read in memory and thrown away. |
| Your brief, edits, questions and checklist | This browser tab | Only while the tab is open, unless you turn on draft recovery |
| A draft, if you tick **Save my work in this browser** | This browser's local storage | Until you clear it or turn the option off. It is never sent to a server and **not encrypted**. |
| Your projects (each with its brief, history, sign-offs and audit log), and your name, if saving is on | This browser's local storage | Until you delete the project or turn saving off, which deletes them all. Never sent to a server; **not encrypted**. |
| Rate-limit counters | Server memory | Client addresses and request times from the last minute, until the process restarts |
| Exports, the clarification email, presentations | Built on your server or in your tab | Nothing is kept. Emails are never sent. Presentations make no network request. |

There are no accounts, no database, no analytics, no tracking, no cookies, and no third-party scripts, fonts or
CDNs. The app sends a strict Content Security Policy. Request bodies are never written to server logs.

Serve BriefReady over HTTPS in production, because client text travels from the browser to your server.

## Optional AI mode

AI is **off unless two things are both true**: the server has an AI model configured (`ANTHROPIC_API_KEY`, or an OpenAI-compatible API through `AI_PROVIDER=openai`), and the user picks one of the two
AI modes for that analysis: **Rules, plus suggestions from the AI model** or **Live-model extraction**.

When both are true:

1. Email addresses and phone numbers are replaced with `[EMAIL]` and `[PHONE]`, and the masked text goes from **your server** to Anthropic's Messages API, or to the OpenAI-compatible API you configured. The browser never contacts the provider, and the key never reaches the browser.
2. The model can only **propose** items. Each proposal has to pass schema validation, has to quote the masked text word for word, and has to pass the same independent quote verifier as the rules engine.
3. In suggestion mode, if anything fails, such as a timeout, invalid output or an invented quotation, BriefReady uses the rules-only result and labels it *"Rules-only fallback after an AI failure."*
4. In live-model extraction, each item is checked on its own. Items with an invented or reworded quotation are dropped and listed under the analysis, so you can see what the model got wrong. A timeout, refusal or cut-off answer falls back to rules only, labelled as above.
5. The interface always shows which mode produced the result.

Nothing is sent to any external service in rules-only mode. The analysis is deterministic Python running on your server.

## What BriefReady won't do

- Send email for you. It only drafts the text, and you copy it or open it in your own mail app.
- Retry a failed request in the background.
- Save anything in the browser without your consent.
- Mark a requirement as resolved because of an ambiguous client reply.
- Promise encryption. Local drafts are not encrypted, so don't rely on draft recovery for confidential work on a shared computer.
