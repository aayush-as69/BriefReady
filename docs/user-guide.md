# User guide

This guide follows one request from start to finish. The screenshots use the built-in **E-commerce website (fashion)**
sample, so you can follow along by choosing that sample.

- [1. Start with the request](#1-start-with-the-request)
- [2. Read the analysis](#2-read-the-analysis)
- [3. Talk through conflicts](#3-talk-through-conflicts)
- [4. Shape the brief](#4-shape-the-brief)
- [5. Ask the client](#5-ask-the-client)
- [6. Apply the client's reply](#6-apply-the-clients-reply)
- [7. Present and export](#7-present-and-export)
- [Keeping your work](#keeping-your-work)
- [Keyboard shortcuts](#keyboard-shortcuts)

## 1. Start with the request

Paste the client's message exactly as you received it, whether it came from email, WhatsApp, a DM or a call transcript.
You can also **upload** a `.txt`, `.md`, `.eml` or `.docx` file of up to 1 MB. The file is read in memory and never
stored. The limit is 20,000 characters, and a counter shows how close you are.

![The request form with a sample selected](screenshots/02-paste.png)

No API key is needed. If the server has one set, an extra **Also ask Claude for suggestions** checkbox appears. It is
off by default (see [Privacy and AI](privacy.md)).

## 2. Read the analysis

![The analysis workspace](screenshots/03-analysis.png)

- The **summary cards** count what is Confirmed, Unclear and Missing, and how many conflicts there are. Click a card to jump to that list.
- The **Original request** panel highlights every phrase that was used as evidence. Click a highlight, or any item, and the **evidence inspector** shows the exact quotation, its character positions, its classification and whether it passed verification.
- The **Decision register** lists every item. Each Unclear item explains why it is unclear and suggests a question to ask. Each Missing item explains why the decision matters.
- The badge in the header shows which mode produced the result: *Rules-only*, *Hybrid*, or *Rules-only fallback after an AI failure*. BriefReady never claims an AI analysis that didn't happen.

Dates, money and counts are read cautiously. Formats like `05/06/2027`, "next Friday", a budget with no currency, or "a
few hundred users" are marked Unclear and come with a question, instead of being guessed.

## 3. Talk through conflicts

![Potential tensions](screenshots/04-tensions.png)

BriefReady flags two kinds of conflict:

- A **potential tension** is two requirements that often compete, such as a deadline of "tomorrow" and an "advanced" scope.
- A **direct contradiction** is two client statements that disagree, such as "one page" and "6 pages", or "no login" and "user accounts".

Each one shows both quotations, explains why they may conflict and suggests a question. Mark it **Resolve** or **Ignore**.
"No tension detected" does not prove there is none.

## 4. Shape the brief

![The editable project brief](screenshots/05-brief.png)

The brief has 11 sections. Only verified client statements fill the factual sections. Any other field says
*"To be confirmed"*.

- **Edit** any entry, **add** your own requirements, **delete** entries, **undo** and **redo**. Your additions are labelled so they never pass as client statements.
- Set a **priority** (Must, Should or Could have), or **move** an entry to another section. A moved or edited entry keeps its source quotation and character positions, and **Restore original wording** brings back the client's words.
- **Filter** by status (Confirmed, Unclear, Missing, Added by you, Edited, Must have) or **search**. Filters change only what you see. Copying and exporting always include the whole brief.
- The **deliverables checklist** is built only from confirmed deliverables, and you can add notes to each one.

## 5. Ask the client

![Client questions and the clarification email](screenshots/06-questions-email.png)

The questions are sorted by how much each one blocks the work (Critical, High, Medium, Low), with duplicates merged.
You can edit any question, add your own, copy one or all of them, or select a few.

**Write clarification email** turns the open questions, or only the ones you selected, into a friendly email. It has a
subject line, a short opening, the questions grouped by topic, and a closing. Add the client's name and yours if you
like, edit the text, then **Copy email** or **Open as draft in my mail app**. BriefReady never sends email. If you later change
the questions, the panel tells you the email is out of date.

## 6. Apply the client's reply

![The change log after a client reply](screenshots/07-answer-back.png)

Paste the client's reply and press **Review changes**. You see every proposed change before anything is applied.

- An answer only updates the decision it matches, and its quotation is verified against the **reply**.
- Replies like **"No budget limit"** or **"there is no deadline"** count as answers only when they name the decision.
- A **correction** ("actually, the deadline is May 20") replaces a confirmed value, and the earlier quotation stays in the item's history.
- A **retraction** ("ignore the deadline I mentioned") withdraws a statement and keeps it in a *Retracted* list.
- A reply that contradicts a confirmed value without a correction word changes nothing, and is listed under **Needs your review**. Unclear wording never resolves a decision automatically.

Every applied change is recorded in the change log, with the classification and value before and after, the quotation
and the reason. **Show quotation in the client reply** jumps to the exact words.

## 7. Present and export

![Presentation mode](screenshots/08-present.png)

**Present to client** opens a full-screen, read-only walkthrough for a call or a screen share. It has a cover slide with
counts, one slide per agreed section ("You told us" and "Our suggestion"), what is still to decide, the open questions,
and next steps. Use the arrow keys, Page Up and Page Down, Home and End to move around, and Esc to leave. **Show the
client's words** reveals the quotations. Presenting makes no network request and creates no sharing link.

**Export** the brief as Markdown, plain text, PDF or Word, or copy the whole brief or any section. PDF and Word files
are built on your own server with no conversion service, and they include every classification, priority, quotation,
checklist item and question. The built-in PDF writer covers Western European text only. If your brief uses other
characters, such as ₹ or another script, BriefReady says so and opens a clean print view, where you can use your
browser's **Save as PDF**. Word export keeps every character.

## Keeping your work

Normally, everything stays in the current tab and is lost when you close it. If you tick **Save my work in this browser**, the
request, the brief, your edits and your reply progress are saved in this browser's local storage. After a refresh or an
accidental close, BriefReady offers to **Restore** or **Discard** the draft. Turning the option off deletes the draft.
It is not encrypted, so don't use it for confidential work on a shared computer.

If the server can't be reached, is slow or returns an error, BriefReady says so in plain words, keeps everything you
typed and lets you try again. Nothing is retried without you.

## Keyboard shortcuts

| Keys | Where | Action |
|---|---|---|
| Tab / Shift+Tab | Everywhere | Move between controls. A skip link jumps to the main content. |
| Alt+↑ / Alt+↓ | Brief entry | Move the entry up or down |
| ← → · Page Up/Down · Home/End | Presentation | Change slide |
| Esc | Presentation | Leave the presentation |
