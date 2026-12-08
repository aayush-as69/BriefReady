// Answer-back loop (client reply) and the session change log.
import { h, icon, badge, copyText, toast, fmt, $ } from "./dom.js";
import { state, pushUndo, counts } from "./state.js";
import { api } from "./api.js";
import { select } from "./source.js";

const rerender = () => window.dispatchEvent(new Event("br:render"));
const NAMES = { confirmed: "Confirmed", unclear: "Unclear", missing: "Missing", retracted: "Retracted" };
const docName = (doc) => (doc === "request" ? "original request" : String(doc || "").replace("reply-", "client reply "));

function valueText(label, value) {
  return value ? `“${value}”` : label === "missing" ? "(not mentioned)" : label === "retracted" ? "(withdrawn by the client)" : "—";
}

// Where the earlier statement came from: it is kept, not overwritten, when a reply corrects or retracts it.
function previousSource(ch) {
  if (!ch.previous_quote || !ch.previous_doc) return null;
  return h("span", { class: "meta" }, `Earlier source kept: ${docName(ch.previous_doc)}, chars ${ch.previous_start}–${ch.previous_end}`);
}

function reviewList(list) {
  return h("ul", { class: "items", style: "margin-top:8px" }, list.map((u) => h("li", { class: "item review" },
    h("div", { class: "item-body", style: "padding-top:8px" },
      h("span", { class: "item-head" }, u.review ? badge("review") : null, h("span", { class: "badge badge-cat" }, u.category_label)),
      h("span", { class: "quote" }, "“" + u.quote + "”"), u.reason ? h("p", { class: "meta" }, u.reason) : null))));
}

function unmatchedSections(res) {
  const flagged = res.unmatched.filter((u) => u.review);
  const other = res.unmatched.filter((u) => !u.review);
  const out = [];
  if (flagged.length) {
    out.push(h("h3", { class: "section-title" }, badge("review"), "Needs your review"));
    out.push(h("p", { class: "hint" }, "These look like conflicts, unclear corrections or unclear retractions. Nothing was changed; check with the client."));
    out.push(reviewList(flagged));
  }
  if (other.length) {
    out.push(h("h3", { class: "section-title" }, "Information not matched to an open question"));
    out.push(h("p", { class: "hint" }, "These statements were verified but did not answer any open decision, so they were not applied."));
    out.push(reviewList(other));
  }
  return out;
}

function changeCard(ch) {
  return h("li", { class: "change" },
    h("div", { class: "item-head" }, h("span", { class: "badge badge-cat" }, ch.category_label)),
    h("div", { class: "arrow-row" },
      ch.previous_label ? badge(ch.previous_label) : h("span", { class: "meta" }, "New"),
      h("span", null, valueText(ch.previous_label, ch.previous_value)),
      h("span", { "aria-label": "changed to" }, "→"),
      badge(ch.new_label === "confirmed" && ch.doc !== "request" ? "reply" : ch.new_label, NAMES[ch.new_label]),
      h("strong", null, valueText(ch.new_label, ch.new_value))),
    previousSource(ch),
    h("button", { type: "button", class: "btn btn-ghost btn-sm", style: "justify-self:start", onclick: () => select({
      keys: [], label: ch.new_label === "confirmed" ? "reply" : ch.new_label === "retracted" ? "missing" : ch.new_label, title: ch.category_label, quote: ch.quote,
      start: ch.start, end: ch.end, doc: ch.doc, spans: [{ doc: ch.doc, start: ch.start, end: ch.end }],
      verification: { status: "verified" }, why: ch.reason,
    }) }, icon("target"), "Show quotation in the client reply"),
    h("p", { class: "meta" }, ch.reason));
}

export function renderReply() {
  const root = h("div");
  const unresolved = state.analysis.items.filter((i) => i.label === "missing" || i.label === "unclear").length;
  root.append(h("p", null, "Paste the client’s answer to your questions. BriefReady only updates decisions the client explicitly answered, corrected, retracted or ruled out with a negative answer, verifies every quotation against the reply, and leaves everything else exactly as it was."));
  root.append(h("p", { class: "hint", style: "margin-top:6px" }, `${unresolved} decision${unresolved === 1 ? " is" : "s are"} still unresolved. The original request is never changed.`));
  const ta = h("textarea", { id: "reply-text", class: "textarea", rows: "6", placeholder: "Paste the client’s reply here…", "aria-describedby": "reply-error" });
  const preview = h("div", { id: "reply-preview", class: "reply-preview", hidden: true });
  const err = h("p", { id: "reply-error", class: "error", role: "alert", hidden: true });
  const sampleReply = (state.samples.find((s) => s.text === state.text) || {}).reply;
  const btn = h("button", { type: "button", class: "btn btn-primary btn-lg", id: "btn-apply-reply" }, "Review changes");
  btn.addEventListener("click", async () => {
    err.hidden = true;
    if (!ta.value.trim()) {
      err.textContent = "Please paste the client’s reply first.";
      err.hidden = false;
      ta.focus();
      return;
    }
    const max = state.config.max_chars;
    if (ta.value.length > max) {
      err.textContent = `The reply is ${fmt(ta.value.length)} characters; the limit is ${fmt(max)}. Remove ${fmt(ta.value.length - max)} characters and try again.`;
      err.hidden = false;
      ta.focus();
      return;
    }
    btn.disabled = true;
    btn.textContent = "Checking reply…";
    preview.hidden = true;
    try {
      const pending = await fetchAnswer(ta.value), n = pending.res.changes.length;
      const confirm = h("button", { type: "button", class: "btn btn-primary btn-lg", id: "btn-confirm-reply" }, n ? `Confirm and apply ${n} update${n > 1 ? "s" : ""}` : "Save reply anyway");
      confirm.addEventListener("click", async () => {
        confirm.disabled = true;
        try { await applyReply(ta.value, pending); } catch (e) { err.textContent = e.message; err.hidden = false; confirm.disabled = false; }
      });
      preview.replaceChildren(
        h("h3", { class: "section-title" }, n ? `Preview: ${n} decision${n > 1 ? "s" : ""} will change` : "Preview: nothing will change"),
        n ? h("ul", { class: "items", id: "preview-list" }, pending.res.changes.map(changeCard))
          : h("p", { class: "empty" }, "This reply does not answer any open decision. You can still save it, but no decision will change."),
        ...unmatchedSections(pending.res),
        h("div", { class: "actions" }, confirm, h("button", { type: "button", class: "btn btn-ghost", onclick: () => { preview.hidden = true; ta.focus(); } }, "Edit reply")));
      preview.hidden = false;
      preview.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (e) {
      err.textContent = e.message;
      err.hidden = false;
    } finally {
      btn.disabled = false;
      btn.textContent = "Review changes";
    }
  });
  root.append(h("div", { class: "reply-box", style: "margin-top:12px" },
    h("label", { for: "reply-text", class: "field-label" }, "Client reply"), ta, err,
    h("div", { class: "actions", style: "margin-top:4px" }, btn,
      sampleReply ? h("button", { type: "button", class: "btn btn-ghost", id: "btn-sample-reply", onclick: () => { ta.value = sampleReply; ta.focus(); } }, "Insert example reply") : null)));

  root.append(preview);
  const res = state.lastResult;
  if (res) {
    root.append(h("h3", { class: "section-title", style: "margin-top:22px" }, "What changed"));
    if (!res.changes.length) {
      root.append(h("p", { class: "empty", id: "no-changes" }, "No open decision was explicitly answered, so nothing was changed. Every unanswered decision stays unresolved."));
    } else {
      root.append(h("ul", { class: "items", id: "changes-list" }, res.changes.map(changeCard)));
    }
    root.append(...unmatchedSections(res));
    root.append(h("p", { class: "meta", style: "margin-top:12px" }, `${res.unresolved_remaining} decision${res.unresolved_remaining === 1 ? "" : "s"} remain unresolved.`));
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

async function applyReply(replyText, pending) {
  const { res, docId } = pending || await fetchAnswer(replyText);
  state.nextReply += 1;
  state.replies.push({ id: docId, text: replyText });
  state.analysis = { ...state.analysis, ...res.analysis };

  pushUndo();
  const ops = res.brief_ops;
  const remove = new Set(ops.remove_item_ids);
  state.brief.sections.forEach((s) => {
    s.items = s.items.filter((b) => b.source === "user" || !remove.has(b.item_id));
  });
  ops.add.forEach((op) => {
    const sec = state.brief.sections.find((s) => s.key === op.section);
    if (sec) sec.items.push(op.item);
  });
  state.brief.sections.forEach((s) => {
    const notes = s.key === "notes";
    if (notes) {
      s.items = s.items.filter((b) => b.label !== "tension" || b.source === "user");
      (res.analysis.tensions || []).forEach((t) => {
        const [a, b2] = t.evidence;
        s.items.push({ id: "b-" + t.id, item_id: t.id, source: "extracted", label: "tension", edited: false, evidence: t.evidence,
          text: `${t.title}: “${a.quote}” vs. “${b2.quote}”`, quote: a.quote, start: a.start, end: a.end, doc: a.doc, verified: true });
      });
    }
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
        // Keep the user's tick/notes, but use the corrected wording and source.
        Object.assign(state.checklist[idx], { name: item.quote, quote: item.quote, start: item.start, end: item.end, doc: item.doc });
      }
    }
  });

  // Keep the user's edited wording for questions that are still open; drop resolved ones.
  const fresh = res.analysis.questions;
  const freshKeys = new Set(fresh.map((q) => q.key));
  const kept = state.questions.filter((q) => String(q.key).startsWith("user") || freshKeys.has(q.key));
  const keptKeys = new Set(kept.map((q) => q.key));
  state.questions = [...kept, ...fresh.filter((q) => !keptKeys.has(q.key))];
  state.deferred = res.analysis.deferred_questions || [];

  const stamp = state.changelog.length;
  res.changes.forEach((ch, i) => state.changelog.push({ n: stamp + i + 1, replyId: docId, ...ch }));
  state.lastResult = res;
  state.activeDoc = docId;
  toast(res.changes.length ? `${res.changes.length} update${res.changes.length > 1 ? "s" : ""} applied — see the change log` : "No open decision was answered");
  rerender();
}

export function renderChangelog() {
  const root = h("div");
  root.append(h("p", { class: "hint" }, "Every change made by a client reply in this session. The log lives in this tab only — it is not stored anywhere."));
  if (!state.changelog.length) {
    root.append(h("p", { class: "empty", style: "margin-top:12px" }, "No changes yet. Paste a client reply in the reply box above to update the analysis."));
    return root;
  }
  const rows = state.changelog.map((c) =>
    h("tr", null,
      h("td", null, String(c.n)),
      h("td", null, new Date(c.at).toLocaleTimeString()),
      h("td", null, c.category_label),
      h("td", null, c.previous_label ? NAMES[c.previous_label] : "New", h("br"), valueText(c.previous_label, c.previous_value),
        c.previous_doc ? h("span", { class: "meta", style: "display:block" }, `${docName(c.previous_doc)}, chars ${c.previous_start}–${c.previous_end}`) : null),
      h("td", null, NAMES[c.new_label], h("br"), valueText(c.new_label, c.new_value)),
      h("td", null, c.quote ? `“${c.quote}”` : "—", h("br"), h("span", { class: "meta" }, `${c.doc.replace("reply-", "client reply ")}, chars ${c.start}–${c.end}`)),
      h("td", null, c.reason)));
  root.append(h("div", { class: "table-wrap", style: "margin-top:12px" },
    h("table", { class: "log", id: "change-log" },
      h("caption", { class: "sr-only" }, "Session change log"),
      h("thead", null, h("tr", null, ["#", "Time", "Decision", "Previous", "New", "Source quotation", "Reason"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", null, rows))));
  root.append(h("div", { class: "toolbar", style: "margin-top:12px" },
    h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => copyText(state.changelog.map((c) =>
      `#${c.n} ${c.category_label}: ${c.previous_label || "new"} ${valueText(c.previous_label, c.previous_value)} -> ${c.new_label} ${valueText(c.new_label, c.new_value)} | source ${valueText("", c.quote)} (${c.doc}, chars ${c.start}-${c.end}) | ${c.reason}`).join("\n"), "Change log copied") }, icon("copy"), "Copy change log"),
    h("span", { class: "meta" }, `${fmt(state.changelog.length)} change${state.changelog.length === 1 ? "" : "s"} recorded`)));
  return root;
}

export { counts, $ };
