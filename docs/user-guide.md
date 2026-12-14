# User guide

This guide follows one request from start to finish. The screenshots use the built-in **E-commerce website (fashion)**
sample, so you can follow along by choosing that sample.

- [The workspace](#the-workspace)
- [1. Start with the request](#1-start-with-the-request)
- [2. Read the analysis](#2-read-the-analysis)
- [3. Talk through conflicts](#3-talk-through-conflicts)
- [4. Shape the brief](#4-shape-the-brief)
- [5. Ask the client](#5-ask-the-client)
- [6. Apply the client's reply](#6-apply-the-clients-reply)
- [7. See how the brief changed](#7-see-how-the-brief-changed)
- [8. Present and export](#8-present-and-export)
- [Keeping your work](#keeping-your-work)
- [Keyboard shortcuts](#keyboard-shortcuts)

## The workspace

When you run BriefReady yourself, `/` is the landing page, with a short tour and a live demo that runs the real
rules-only analysis, and `/app` is the workspace this guide describes (locally, <http://127.0.0.1:5000/app>).

The sidebar has six steps: **Client request**, **Analysis**, **Brief**, **Questions**, **Client replies** and
**History**. The numbers next to them count real items in the current brief. The **Source and evidence** panel on the
right shows the client's original words and explains whatever you select. Below 1280 pixels wide it opens as a drawer
(the **Evidence** button), and on a phone as a sheet from the bottom.

The header shows the project name, whether your work is saved (**Not saved — this tab only** or **Saved locally**),
Undo and Redo, **Present**, and the **Export** menu.

BriefReady works on one brief at a time and has no accounts. The brief lives in the current tab. If you turn on
saving, it is also kept in this browser, and every analysed request becomes a project you can reopen from
**Projects** (see [Keeping your work](#keeping-your-work)).

## 1. Start with the request

Paste the client's message exactly as you received it, whether it came from email, WhatsApp, a DM or a call transcript.
Messages can be in English or in common romanised Hinglish ("website chahiye, Diwali se pehle"); the sample picker has a
Hinglish example. Hinglish support is early: see [limitations](limitations.md).
You can also **upload** or drop a `.txt`, `.md`, `.eml` or `.docx` file of up to 1 MB. The file is read in memory and
never stored. The limit is 20,000 characters, and a counter shows how close you are. **Ctrl+Enter** analyses.

![The request form with a sample selected](screenshots/02-paste.png)

No API key is needed. If the server has one set, an **Analysis mode** choice appears: **Rules only** (the default),
**Rules, plus suggestions from Claude**, or **Live-model extraction**, where Claude reads the whole request and every
quote it gives must still be found word for word. Proposals that fail are listed under the analysis
(see [Privacy and AI](privacy.md)).

## 2. Read the analysis

![The analysis workspace](screenshots/03-analysis.png)

- The **summary** counts what is Confirmed, Unclear and Missing, and how many conflicts are open. Click a count to filter the list. A **next step** line suggests what to do first.
- The **requirement list** groups every item. Filter it by status or search it.
- Select any item and the **evidence inspector** shows the exact quotation, its character positions and line in the original request, whether it passed verification, why it was classified that way, why it matters, the question to ask, related conflicts and the item's history. The quotation is highlighted in the source panel.
- The badge shows which mode produced the result: *Rules-only*, *Hybrid*, *Live-model extraction*, or *Rules-only fallback after an AI failure*. BriefReady never claims an AI analysis that didn't happen. In live-model mode each item says whether Claude found it, or the rules and Claude agree.

Dates, money and counts are read cautiously. Formats like `05/06/2027`, "next Friday", a budget with no currency, or "a
few hundred users" are marked Unclear and come with a question, instead of being guessed.

## 3. Talk through conflicts

![Potential conflicts](screenshots/04-tensions.png)

BriefReady flags two kinds of conflict:

- A **potential tension** is two requirements that often compete, such as a deadline of "tomorrow" and an "advanced" scope.
- A **direct contradiction** is two client statements that disagree, such as "one page" and "6 pages".

Each one shows both quotations, explains why they may conflict, what it could affect, and a question to ask. You can
**Mark resolved**, **Ignore** or **Reopen** it; that is your decision, labelled as yours, and Undo reverses it. "No
conflict detected" does not prove there is none.

## 4. Shape the brief

![The editable project brief](screenshots/05-brief.png)

The brief has 11 sections. Only verified client statements fill the factual sections. Any other field says
*"To be confirmed"*. Every entry shows one of four states, with its own colour and label:

| State | Meaning |
|---|---|
| **Client wording** | The client's own words, quotation verified, unchanged |
| **Edited by you** | Started as client wording, then reworded by you. The source quotation stays visible |
| **Unresolved** | Unclear, missing or in conflict |
| **Awaiting confirmation** | Added by you, or not backed by a verified quotation |

- **Edit**, **add**, **delete** and **reorder** entries (Alt+↑ / Alt+↓). Undo and Redo cover every change.
- Set a **priority** (Must, Should or Could have), or **move** an entry to another section. It keeps its source quotation, and **Restore original wording** brings back the client's words.
- **Filter** by state or **search**. Filters change only what you see; exports always include the whole brief.
- An entry that has changed shows **N changes**; click it to see its history in the inspector.
- The **deliverables checklist** is built only from confirmed deliverables.
- **Sign off** records who agreed to a requirement: their name, their role (Client, Freelancer, Agency or Other) and
  the exact wording at that moment. **Sign off the brief…** at the top signs off every settled requirement in one step.
  Unclear, missing and conflicting entries can't be signed off, because they are still open. If a signed-off
  requirement is reworded later, it shows **Sign-off is for an earlier wording** until someone signs it off again.
  Open a sign-off to withdraw it. You record sign-offs on someone's behalf (after a call or an email, say):
  BriefReady does not check identities, and a sign-off is not a legal signature.

## 5. Ask the client

![Client questions and the clarification email](screenshots/06-questions-email.png)

Open questions are grouped: **Critical decisions**, Scope, Budget, Timeline, Deliverables, Technical requirements,
Content and assets, Acceptance criteria, Responsibilities, and your own questions. Each has a priority you can change.
You can edit any question, reorder it (Alt+↑ / Alt+↓), **Mark answered**, copy one, copy all, copy only the ones you
selected, or download them as a grouped text file. Answered questions stay in a separate list and can be reopened.

**Write email** turns the open questions, or only the ones you selected, into an email with a subject, a short opening,
the questions grouped by topic and a closing. Edit it, then copy it or open it as a draft in your mail app. BriefReady
never sends email. If the questions change later, the panel says the email is out of date.

## 6. Apply the client's reply

![Reviewing a client reply before it is applied](screenshots/07-answer-back.png)

Paste the client's reply and press **Review changes**. Nothing changes until you confirm. Each proposed change shows
the requirement before and after, the client's exact words, how BriefReady read them, and the earlier source it keeps.
Items the reply does not touch are listed as unaffected.

- An answer only updates the decision it matches, and its quotation is verified against the **reply**.
- **Negative answers** ("no budget limit", "there is no deadline") count only when they name the decision.
- A **correction** ("actually, the budget is ₹50,000") replaces a confirmed value; the earlier quotation stays in its history.
- A **retraction** ("ignore the payment gateway") withdraws a statement and keeps it in a *Retracted* list.
- A reply that contradicts a confirmed value without a correction word, or that is ambiguous, changes nothing and is listed under **Needs your review**.
- A new request in the reply that matches no open question is listed separately. After applying, you can **Add to the brief** with its quotation.

Questions the reply answers are marked "Answered in client reply N". One Undo reverses the whole reply.

## 7. See how the brief changed

![Per-requirement history](screenshots/08-history.png)

**History** shows, for each requirement in the current brief, what was extracted, what you edited and what each client
reply changed, oldest first, with who made each change. Your edits are never shown as client approval. Below that is
the change log of client replies, with the value before and after, the quotation and the reason. History stays in the
browser and is never sent anywhere.

Two more tabs in **History** look across the whole brief:

- **Decision timeline** lists every decision in order, grouped by the message it came from, with who made it: the
  person who sent that message, you (for your edits) or whoever signed it off. Filter it to one person.
- **Knowledge risk** shows the brief's *bus factor*: how many people would have to be unavailable before most decisions
  had no source left. It flags decisions that rest on one person, on one message, or on your wording alone; scope,
  money and date decisions with a single source and no sign-off; requirements the client changed more than once; and
  sign-offs given for an earlier wording. Each flag lists its requirements, one click from the brief.

The fourth tab, **Audit log**, lists everything that happened in this project, newest first: the analysis, every
edit, each client reply, sign-offs and withdrawals, exports, and every Undo and Redo, with who did it and when.
Undo never erases a log entry; it adds one. Each entry is chained to the one before it with a hash, so the tab can
say **Chain intact**, or point at the entry that was changed or removed outside BriefReady. **Download CSV** saves the
log for your records.

The timeline, knowledge risk and audit log are more useful when you say who sent each message: the request form and the reply form each have an optional
**Who sent it?** field. Unnamed messages count as one client contact.

## 8. Present and export

![Presentation mode](screenshots/09-present.png)

**Present** opens a full-screen, read-only walkthrough: a cover, a project overview, one slide per agreed section,
what is still to decide, open conflicts, the questions, and next steps. Every slide comes from the brief. Use the
arrow keys, Page Up/Down, Home and End, and Esc to leave. **Show the client's words** reveals the quotations.
Presenting makes no network request.

**Export** the brief as PDF, Word, Markdown or plain text, copy it, or print it. Exports start with a title page or
header: project, date, sources, how many quotations were verified, the analysis mode, the number of open questions,
and a table of entries by state. Before formatting, the server re-checks every quotation against the source texts the
browser sends; an entry whose quotation is not found is exported as **Awaiting confirmation**, never as client-stated.
PDF and Word files carry the logo and page numbers. Each signed-off entry says who signed it off, in what role and
when, and says so if the sign-off was for an earlier wording. The built-in PDF writer covers Western European text only; for
other characters, such as ₹, BriefReady opens a clean print view instead. Word keeps every character.

## Keeping your work

Normally everything stays in the current tab and is lost when you close it. If you turn on **Save my work in this
browser** (on the Client request step, or from **Projects**), the request, brief, edits and replies are saved in this
browser's local storage as you work, and the header says **Saved locally** with the time. After a refresh or an
accidental close, BriefReady offers to **Restore** or **Discard** the draft. It never overwrites a newer draft saved
by another tab.

With saving on, every analysed request is a **project**. **Projects** in the sidebar lists them with the client's name,
the number of entries, replies and sign-offs, and when each was last changed. Open one to carry on where you left off
(the project you leave is saved first), rename the open project, or delete one. **New analysis** keeps the current
project in the list and starts another. The same dialog holds **Your name**, which the audit log, the timeline and
your sign-offs use instead of "You".

Turning saving off asks first, then deletes the draft, every project and your name from this browser. Local storage
is not encrypted, so don't use it for confidential work on a shared computer.

If the server can't be reached, is slow or returns an error, BriefReady says so in plain words, keeps everything you
typed and lets you try again.

## Keyboard shortcuts

Press **?** in the app to see them. Single-key shortcuts work when you are not typing in a field.

| Keys | Action |
|---|---|
| Ctrl+Enter | Analyse the request |
| Ctrl+Z · Ctrl+Shift+Z or Ctrl+Y | Undo · Redo |
| g then i, a, b, q, r or h | Go to Client request, Analysis, Brief, Questions, Client replies or History |
| / | Search the brief (on the Brief step) or the requirement list |
| e | Open or close the evidence drawer on narrower screens |
| p | Present |
| Alt+↑ / Alt+↓ | Move a brief entry or question |
| ← → · Page Up/Down · Home/End · Esc | Presentation |
