// Answer-back workspace: paste a client reply, review every proposed change against the current brief, then
// apply it as one undoable step. Also renders the session change log (shown in the History view).
import { $, h, icon, badge, copyText, toast, fmt, plural, emptyState, rerender, scrollBehavior, timeText } from "./dom.js";
import { state, pushUndo, briefEntryForItem, sectionOf, logEvent, originEvent, uid, audit } from "./state.js";
import { senderOf } from "./decisions.js";
import { api } from "./api.js";
import { select } from "./source.js";

const NAMES = { confirmed: "Confirmed", unclear: "Unclear", missing: "Missing", retracted: "Retracted" };
const docName = (doc) => (doc === "request" ? "original request" : String(doc || "").replace("reply-", "client reply "));

// What the reply did, in plain words. The server decides; this only names it.
const TYPES = {
  answered: ["Answered", "The client answered an open decision."],
  negative: ["Explicit “no”", "The client ruled this out. A clear “no” is an answer, not missing information."],
  corrected: ["Correction", "The client corrected an earlier statement. The earlier source is kept."],
  retracted: ["Retraction", "The client withdrew an earlier statement."],
  removed: ["Scope removed", "The client said this is not needed."],
  clarified: ["Clarified", "A vague statement was replaced by a specific one."],
  still_unclear: ["Still unclear", "The client replied, but the answer is still vague."],
  added: ["Additional detail", "A further explicit statement about a decision the client was asked about."],
};
const FIELD = { deadline_milestones: "Deadline change", budget: "Budget change" };
const REVIEW_KINDS = {
  conflict: "Conflicts with an earlier statement",
  ambiguous_correction: "Correction could mean more than one thing",
  ambiguous_retraction: "Unclear what is being withdrawn",
};

function valueText(label, value) {
  return value ? `“${value}”` : label === "missing" ? "(not mentioned)" : label === "retracted" ? "(withdrawn by the client)" : "—";
}

// Where the earlier statement came from: it is kept, not overwritten, when a reply corrects or retracts it.
function previousSource(ch) {
  if (!ch.previous_quote || !ch.previous_doc) return null;
  return h("span", { class: "meta" }, `Earlier source kept: ${docName(ch.previous_doc)}, chars ${ch.previous_start}–${ch.previous_end}`);
}

function showQuote(ch) {
  select({
    keys: [], label: ch.new_label === "confirmed" ? "reply" : ch.new_label === "retracted" ? "missing" : ch.new_label, title: ch.category_label, quote: ch.quote,
    start: ch.start, end: ch.end, doc: ch.doc, spans: [{ doc: ch.doc, start: ch.start, end: ch.end }],
    verification: { status: "verified" }, why: ch.reason, classification: (TYPES[ch.change_type] || [])[1],
  });
  window.dispatchEvent(new CustomEvent("br:evidence", { detail: { open: true } }));
}

function changeCard(ch) {
  const [typeName] = TYPES[ch.change_type] || ["Update"];
  const field = FIELD[ch.category] && ["corrected", "answered", "clarified", "retracted", "negative"].includes(ch.change_type) ? FIELD[ch.category] : null;
  return h("li", { class: "change change-" + (ch.change_type || "update") },
    h("div", { class: "change-head" },
      h("span", { class: "change-type" }, typeName), field ? h("span", { class: "change-field" }, field) : null,
      h("strong", { class: "change-cat" }, ch.category_label)),
    h("div", { class: "change-grid" },
      h("div", { class: "change-col" },
        h("p", { class: "change-label" }, "Before"),
        h("div", { class: "arrow-row" }, ch.previous_label ? badge(ch.previous_label) : h("span", { class: "meta" }, "New"),
          h("span", { class: "change-value" }, valueText(ch.previous_label, ch.previous_value))),
        previousSource(ch)),
      h("span", { class: "change-arrow", role: "img", "aria-label": "changed to" }, icon("arrow")),
      h("div", { class: "change-col" },
        h("p", { class: "change-label" }, "After"),
        h("div", { class: "arrow-row" }, badge(ch.new_label === "confirmed" && ch.doc !== "request" ? "reply" : ch.new_label, NAMES[ch.new_label]),
          h("strong", { class: "change-value" }, valueText(ch.new_label, ch.new_value))))),
    h("div", { class: "change-evidence" },
      h("p", { class: "change-label" }, "Client’s words"),
      h("p", { class: "quote change-quote" }, ch.quote ? "“" + ch.quote + "”" : "—"),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => showQuote(ch) }, icon("target"), "Show quotation in the client reply")),
    h("p", { class: "change-reason" }, h("span", { class: "change-label" }, "Interpretation "), ch.reason));
}

function reviewList(list, accept) {
  return h("ul", { class: "items review-list", role: "list" }, list.map((u) => h("li", { class: "item review" + (u.review ? " needs-review" : "") },
    h("div", { class: "review-row" },
      h("span", { class: "item-head" }, u.review ? badge("review") : null, h("span", { class: "badge badge-cat" }, u.review && REVIEW_KINDS[u.kind] ? REVIEW_KINDS[u.kind] : u.category_label)),
      h("span", { class: "quote" }, "“" + u.quote + "”"), u.reason ? h("p", { class: "meta" }, u.reason) : null,
      accept && !u.review && u.kind === "unmatched" && u.label === "confirmed" && u.section ? accept(u) : null))));
}

function unmatchedSections(res, accept) {
  const flagged = res.unmatched.filter((u) => u.review);
  const other = res.unmatched.filter((u) => !u.review);
  const out = [];
  if (flagged.length) {
    out.push(h("h3", { class: "group-title section-title" }, badge("review"), h("span", { class: "group-name" }, "Needs your review"), h("span", { class: "group-count" }, String(flagged.length))));
    out.push(h("p", { class: "hint" }, "These look like conflicts, unclear corrections or unclear retractions. Nothing was changed; check with the client."));
    out.push(reviewList(flagged));
  }
  if (other.length) {
    out.push(h("h3", { class: "group-title section-title" }, h("span", { class: "group-name" }, "Information not matched to an open question"), h("span", { class: "group-count" }, String(other.length))));
    out.push(h("p", { class: "hint" }, "These statements were verified but did not answer any open decision, so they were not applied." + (accept ? " If one adds to the scope, you can add it to the brief yourself." : "")));
    out.push(reviewList(other, accept));
  }
  return out;
}

function unaffected(res) {
  const changed = new Set(res.changes.map((c) => c.item_id));
  const list = state.analysis.items.filter((i) => !changed.has(i.id));
  if (!list.length) return null;
  return h("details", { class: "unaffected" },
    h("summary", null, `${plural(list.length, "requirement")} stay exactly as they were`),
    h("ul", { class: "unaffected-list", role: "list" }, list.map((i) => h("li", null, badge(i.label), h("span", { class: "meta" }, i.category_label),
      h("span", null, i.label === "missing" ? "still open" : "“" + i.quote + "”")))));
}

// ------------------------------------------------------------------ the view
let pending = null; // { res, docId, text } while a reply is being reviewed
let replyFrom = ""; // "Who sent it?" for the reply being written

export function renderReply() {
  const root = h("div", { class: "reply" });
  const unresolved = state.analysis.items.filter((i) => i.label === "missing" || i.label === "unclear").length;
  const sampleReply = (state.samples.find((s) => s.text === state.text) || {}).reply;

  if (state.replies.length) {
    root.append(h("ol", { class: "reply-docs", role: "list", "aria-label": "Replies applied so far" }, state.replies.map((r) => {
      const n = state.changelog.filter((c) => c.replyId === r.id).length;
      return h("li", null, icon("reply"), h("span", { class: "reply-doc-name" }, "Client reply " + r.id.replace("reply-", "") + (r.from ? " · " + r.from : "")),
        h("span", { class: "meta" }, `${r.at ? "applied " + timeText(r.at) + " · " : ""}${plural(n, "change")}`),
        h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { state.activeDoc = r.id; select(null); window.dispatchEvent(new CustomEvent("br:evidence", { detail: { open: true } })); } }, "Read"));
    })));
  }

  const ta = h("textarea", { id: "reply-text", class: "textarea textarea-doc", rows: "7", placeholder: "Paste the client’s reply here…", "aria-describedby": "reply-error reply-hint" });
  if (pending) ta.value = pending.text;
  const err = h("p", { id: "reply-error", class: "error", role: "alert", hidden: true });
  const fail = (m) => { err.textContent = m; err.hidden = false; ta.focus(); };
  const btn = h("button", { type: "button", class: "btn btn-primary", id: "btn-apply-reply" }, "Review changes");
  btn.addEventListener("click", async () => {
    err.hidden = true;
    if (!ta.value.trim()) return fail("Please paste the client’s reply first.");
    const max = state.config.max_chars;
    if (ta.value.length > max) return fail(`The reply is ${fmt(ta.value.length)} characters; the limit is ${fmt(max)}. Remove ${fmt(ta.value.length - max)} characters and try again.`);
    btn.disabled = true;
    btn.replaceChildren(h("span", { class: "spinner", "aria-hidden": "true" }), "Checking reply…");
    try {
      const res = await fetchAnswer(ta.value);
      pending = { ...res, text: ta.value };
      rerender({ focusSelector: "#reply-preview-title" });
    } catch (e) {
      fail(e.message);
    } finally {
      btn.disabled = false;
      btn.replaceChildren("Review changes");
    }
  });
  ta.addEventListener("input", () => { if (pending && ta.value !== pending.text) { pending = null; $("#reply-preview")?.setAttribute("hidden", ""); } });

  const from = h("input", { id: "reply-from", class: "input", type: "text", maxlength: "80", autocomplete: "off", placeholder: state.requestFrom || "" });
  from.value = replyFrom;
  from.addEventListener("input", () => { replyFrom = from.value; });
  root.append(h("div", { class: "reply-box" },
    h("label", { for: "reply-text", class: "field-label" }, state.replies.length ? `Client reply ${state.nextReply}` : "Client reply"),
    ta, err,
    h("div", { class: "field-from" }, h("label", { for: "reply-from", class: "field-label" }, "Who sent it? ", h("span", { class: "hint" }, "(optional; leave empty if it is the same person)")), from),
    h("p", { class: "hint", id: "reply-hint" }, `${unresolved} decision${unresolved === 1 ? " is" : "s are"} still unresolved. Only decisions the client explicitly answers, corrects, retracts or rules out can change; the original request is never changed.`),
    h("div", { class: "actions" }, btn,
      sampleReply ? h("button", { type: "button", class: "btn btn-ghost", id: "btn-sample-reply", onclick: () => { ta.value = sampleReply; pending = null; ta.focus(); } }, "Insert example reply") : null)));

  const preview = h("section", { id: "reply-preview", class: "reply-preview", "aria-labelledby": "reply-preview-title", hidden: !pending });
  if (pending) {
    const n = pending.res.changes.length;
    const confirm = h("button", { type: "button", class: "btn btn-primary", id: "btn-confirm-reply" }, n ? `Confirm and apply ${plural(n, "update")}` : "Save reply anyway");
    confirm.addEventListener("click", async () => {
      confirm.disabled = true;
      try { applyReply(pending); } catch (e) { err.textContent = e.message; err.hidden = false; confirm.disabled = false; }
    });
    const tally = {};
    pending.res.changes.forEach((c) => { const t = (TYPES[c.change_type] || ["Update"])[0]; tally[t] = (tally[t] || 0) + 1; });
    preview.append(
      h("div", { class: "preview-head" },
        h("h3", { id: "reply-preview-title", tabindex: "-1" }, n ? `Preview: ${plural(n, "decision")} will change` : "Preview: nothing will change"),
        h("p", { class: "hint" }, n ? Object.entries(tally).map(([k, v]) => `${v} ${k.toLowerCase()}`).join(" · ") + ". Nothing is applied until you confirm." : "This reply does not answer any open decision. You can still save it, but no decision will change.")),
      n ? h("ul", { class: "changes", id: "preview-list", role: "list" }, pending.res.changes.map(changeCard)) : null,
      ...unmatchedSections(pending.res),
      unaffected(pending.res),
      h("div", { class: "actions preview-actions" }, confirm,
        h("button", { type: "button", class: "btn btn-ghost", onclick: () => { pending = null; rerender({ focusSelector: "#reply-text" }); } }, "Discard and edit reply")));
  }
  root.append(preview);

  const res = state.lastResult;
  if (res && !pending) {
    const accept = (u) => {
      const exists = state.brief.sections.some((s) => s.items.some((b) => b.quote === u.quote && b.doc === u.doc));
      return exists ? h("span", { class: "meta" }, "Added to the brief")
        : h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => acceptStatement(u) }, icon("plus"), "Add to the brief");
    };
    root.append(h("section", { class: "reply-result", "aria-labelledby": "what-changed" },
      h("h3", { class: "group-title section-title", id: "what-changed" }, h("span", { class: "group-name" }, `What changed in ${docName(res.doc_id || "")}`.trim()), h("span", { class: "group-count" }, String(res.changes.length))),
      res.changes.length
        ? h("ul", { class: "changes", id: "changes-list", role: "list" }, res.changes.map(changeCard))
        : h("p", { class: "empty", id: "no-changes" }, "No open decision was explicitly answered, so nothing was changed. Every unanswered decision stays unresolved."),
      ...unmatchedSections(res, accept),
      h("p", { class: "meta remaining" }, `${plural(res.unresolved_remaining, "decision")} remain${res.unresolved_remaining === 1 ? "s" : ""} unresolved.`)));
  }
  return root;
}

async function fetchAnswer(replyText) {
  const documents = { request: state.text };
  state.replies.forEach((x) => { documents[x.id] = x.text; });
  const docId = "reply-" + state.nextReply;
  const res = await api("/api/answer", {
    documents, doc_id: docId, reply: replyText,
    analysis: { items: state.analysis.items, project_types: state.analysis.project_types, retracted: state.analysis.retracted || [], reference_date: state.analysis.reference_date },
  });
  return { res, docId };
}

const EVENT_FOR = { answered: "answered", negative: "negative", corrected: "corrected", clarified: "answered", still_unclear: "clarified", added: "answered", retracted: "retracted", removed: "retracted" };

// A client statement the user chooses to add (for example a scope addition that answered no open question).
// It keeps the client's exact wording and its verified position in the reply.
function acceptStatement(u) {
  const sec = state.brief.sections.find((s) => s.key === u.section) || state.brief.sections.find((s) => s.key === "notes");
  pushUndo();
  const entry = { id: uid("r"), item_id: null, source: "extracted", label: "reply", text: u.quote, quote: u.quote, start: u.start, end: u.end, doc: u.doc, verified: true, edited: false };
  entry.history = [{ at: Date.now(), type: "accepted", by: "you", quote: u.quote, doc: u.doc }];
  audit("accepted", { target: u.quote, detail: "added from client reply " + String(u.doc).replace("reply-", "") });
  sec.items.push(entry);
  toast(`Added to “${sec.title}” with the client’s wording`);
  rerender();
}

function applyReply({ res, docId, text }) {
  pushUndo(); // one undo step reverts the whole reply
  state.nextReply += 1;
  state.replies.push({ id: docId, text, at: Date.now(), from: replyFrom.trim().slice(0, 80) });
  replyFrom = "";
  audit("applied client reply", { actor: senderOf(docId, state), detail: `client reply ${docId.replace("reply-", "")}: ${res.changes.length} change(s) reviewed and confirmed by you` });
  state.analysis = { ...state.analysis, ...res.analysis };

  // Carry each requirement's history, priority and position across the update, then add the client's event.
  const ops = res.brief_ops;
  const previous = new Map();
  res.changes.forEach((ch) => {
    const old = briefEntryForItem(ch.item_id);
    if (old && !previous.has(ch.item_id)) {
      const sec = sectionOf(old);
      previous.set(ch.item_id, { entry: old, section: sec, index: sec ? sec.items.indexOf(old) : -1 });
    }
  });
  const remove = new Set(ops.remove_item_ids);
  state.brief.sections.forEach((s) => { s.items = s.items.filter((b) => b.source === "user" || !remove.has(b.item_id)); });
  ops.add.forEach((op) => {
    const sec = state.brief.sections.find((s) => s.key === op.section);
    if (!sec) return;
    const entry = op.item;
    const before = previous.get(entry.item_id);
    const ch = res.changes.find((c) => c.item_id === entry.item_id);
    entry.history = before && before.entry.history ? [...before.entry.history] : [{ at: Date.now(), ...(before ? originEvent(before.entry) : { type: "extracted", by: "analysis" }) }];
    if (ch) {
      logEvent(entry, {
        type: EVENT_FOR[ch.change_type] || "answered", by: "client", quote: ch.quote, doc: ch.doc, start: ch.start, end: ch.end,
        previous: ch.previous_value || null,
        note: before && before.entry.edited ? `Your edited wording “${before.entry.text}” was replaced by the client’s new wording.` : null,
      });
    }
    if (before && before.entry.importance) entry.importance = before.entry.importance;
    if (before && before.section === sec && before.index >= 0) sec.items.splice(Math.min(before.index, sec.items.length), 0, entry);
    else sec.items.push(entry);
  });
  state.brief.sections.forEach((s) => {
    if (s.key !== "notes") return;
    s.items = s.items.filter((b) => b.label !== "tension" || b.source === "user");
    (res.analysis.tensions || []).forEach((t) => {
      const [a, b2] = t.evidence;
      const entry = { id: "b-" + t.id, item_id: t.id, source: "extracted", label: "tension", edited: false, evidence: t.evidence,
        text: `${t.title}: “${a.quote}” vs. “${b2.quote}”`, quote: a.quote, start: a.start, end: a.end, doc: a.doc, verified: true };
      entry.history = [{ at: Date.now(), ...originEvent(entry) }];
      s.items.push(entry);
    });
  });
  res.changes.forEach((ch) => {
    const item = state.analysis.items.find((i) => i.id === ch.item_id);
    const idx = state.checklist.findIndex((k) => k.item_id === ch.item_id);
    if (!item || item.label === "missing") {
      // A retracted deliverable must not stay on the checklist.
      if (idx >= 0 && state.checklist[idx].source !== "user") state.checklist.splice(idx, 1);
      return;
    }
    if (item.label === "confirmed" && item.category === "deliverables") {
      if (idx < 0) {
        state.checklist.push({ id: "k-" + item.id, item_id: item.id, name: item.quote, quote: item.quote, start: item.start, end: item.end, doc: item.doc, description: "", done: false, source: "extracted" });
      } else if (state.checklist[idx].source !== "user") {
        // Keep the user's tick and notes, but use the corrected wording and source.
        Object.assign(state.checklist[idx], { name: item.quote, quote: item.quote, start: item.start, end: item.end, doc: item.doc });
      }
    }
  });

  // Questions the reply resolved stay visible as answered (with the reply that answered them); the user's
  // own wording is kept for questions that are still open.
  const fresh = res.analysis.questions;
  const freshKeys = new Set(fresh.map((q) => q.key));
  state.questions.forEach((q) => {
    if (!String(q.key).startsWith("user") && !freshKeys.has(q.key) && !q.answered) { q.answered = true; q.answeredBy = docId; }
  });
  const keptKeys = new Set(state.questions.map((q) => q.key));
  state.questions = [...state.questions, ...fresh.filter((q) => !keptKeys.has(q.key))];
  state.deferred = res.analysis.deferred_questions || [];

  const stamp = state.changelog.length;
  res.changes.forEach((ch, i) => state.changelog.push({ n: stamp + i + 1, replyId: docId, ...ch }));
  state.lastResult = res;
  state.activeDoc = docId;
  pending = null;
  toast(res.changes.length ? `${plural(res.changes.length, "update")} applied. Undo reverts the whole reply.` : "Reply saved. No open decision was answered.");
  rerender({ focusSelector: "#what-changed" });
  requestAnimationFrame(() => document.getElementById("what-changed")?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }));
}

export function resetReplyUi() { pending = null; replyFrom = ""; }

// ------------------------------------------------------------------ change log (History view)
export function changelogText() {
  return state.changelog.map((c) =>
    `#${c.n} ${c.category_label}: ${c.previous_label || "new"} ${valueText(c.previous_label, c.previous_value)} -> ${c.new_label} ${valueText(c.new_label, c.new_value)} | source ${valueText("", c.quote)} (${c.doc}, chars ${c.start}-${c.end}) | ${c.reason}`).join("\n");
}

export function renderChangelog() {
  const root = h("section", { class: "changelog", "aria-labelledby": "changelog-title" });
  root.append(h("div", { class: "group-title section-title" }, h("h3", { class: "group-name", id: "changelog-title" }, "Changes made by client replies"), h("span", { class: "group-count" }, String(state.changelog.length))));
  if (!state.changelog.length) {
    root.append(emptyState("No client changes yet", "When you apply a client reply, every decision it changes is recorded here with its quotation."));
    return root;
  }
  const rows = state.changelog.map((c) =>
    h("tr", null,
      h("td", { class: "num" }, String(c.n)),
      h("td", { class: "tnum" }, new Date(c.at).toLocaleTimeString()),
      h("td", null, c.category_label),
      h("td", null, c.previous_label ? NAMES[c.previous_label] : "New", h("br"), valueText(c.previous_label, c.previous_value),
        c.previous_doc ? h("span", { class: "meta cell-meta" }, `${docName(c.previous_doc)}, chars ${c.previous_start}–${c.previous_end}`) : null),
      h("td", null, NAMES[c.new_label], h("br"), valueText(c.new_label, c.new_value)),
      h("td", null, c.quote ? `“${c.quote}”` : "—", h("br"), h("span", { class: "meta" }, `${docName(c.doc)}, chars ${c.start}–${c.end}`)),
      h("td", null, c.reason)));
  root.append(h("div", { class: "table-wrap" },
    h("table", { class: "log", id: "change-log" },
      h("caption", { class: "sr-only" }, "Session change log"),
      h("thead", null, h("tr", null, ["#", "Time", "Decision", "Previous", "New", "Source quotation", "Reason"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", null, rows))));
  root.append(h("div", { class: "toolbar" },
    h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => copyText(changelogText(), "Change log copied") }, icon("copy"), "Copy change log"),
    h("span", { class: "meta" }, plural(state.changelog.length, "change") + " recorded")));
  return root;
}
