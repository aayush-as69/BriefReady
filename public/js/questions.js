// Questions view: open decisions grouped by what they unblock, editable, reorderable and resolvable, plus the
// clarification email. Nothing here generates answers: questions are only ever asked, never answered for the client.
import { $, h, icon, badge, copyText, toast, autosize, download, plural, emptyState, rerender } from "./dom.js";
import { state, pushUndo, uid } from "./state.js";
import { api } from "./api.js";
import { confirmDialog } from "./ui.js";

const PRIORITIES = [["critical", "Critical"], ["high", "High"], ["medium", "Medium"], ["low", "Low"]];
const GROUPS = [
  ["critical", "Critical decisions", "Work cannot be scoped properly until these are answered."],
  ["scope", "Scope", "What is in and out of the project."],
  ["budget", "Budget", "Money, payment and limits."],
  ["timeline", "Timeline", "Dates, milestones and deadlines."],
  ["deliverables", "Deliverables", "What is handed over, and when it counts as done."],
  ["technical", "Technical requirements", "Platforms, integrations and constraints."],
  ["content", "Content and assets", "Copy, images, branding and who provides them."],
  ["acceptance", "Acceptance criteria", "How the client will judge the work."],
  ["responsibilities", "Responsibilities and dependencies", "Who does what, and what the work waits on."],
  ["yours", "Added by you", "Your own questions."],
];
const CATEGORY_GROUP = {
  project_objective: "scope", context: "scope", features: "scope", pages_screens: "scope",
  budget: "budget", deadline_milestones: "timeline", deliverables: "deliverables", definition_of_done: "deliverables",
  technical_requirements: "technical", platform_deployment: "technical", integrations: "technical",
  content_ownership: "content", design_branding: "content", acceptance_criteria: "acceptance",
  responsibilities: "responsibilities", dependencies: "responsibilities",
};
const GROUP_RANK = Object.fromEntries(GROUPS.map(([k], i) => [k, i]));
const GROUP_TITLE = Object.fromEntries(GROUPS.map(([k, t]) => [k, t]));

export function groupOf(q) {
  if (!q.category || String(q.key || "").startsWith("user")) return "yours";
  if (q.priority === "critical" || q.category === "tension") return "critical";
  return CATEGORY_GROUP[q.category] || "scope";
}

// Display order: by group, then the order the user arranged them in.
export function orderedQuestions(list = state.questions) {
  return list.map((q, i) => [q, i]).sort((a, b) => GROUP_RANK[groupOf(a[0])] - GROUP_RANK[groupOf(b[0])] || a[1] - b[1]).map(([q]) => q);
}

const openQuestions = () => orderedQuestions().filter((q) => q.text.trim() && !q.answered);
const picked = new Set();
let pickedFor = null;

function chosen() {
  const open = openQuestions(), sel = open.filter((q) => picked.has(q.id));
  return sel.length ? sel : open;
}

export function questionsText(list = openQuestions()) {
  return list.map((q, i) => `${i + 1}. ${q.text.trim()}`).join("\n");
}

function groupedText(list) {
  const groups = new Map();
  list.forEach((q) => { const g = GROUP_TITLE[groupOf(q)]; groups.set(g, [...(groups.get(g) || []), q]); });
  let n = 0;
  return [...groups].map(([title, qs]) => `${title}\n${qs.map((q) => `${++n}. ${q.text.trim()}`).join("\n")}`).join("\n\n");
}

// ------------------------------------------------------------------ one question
function move(q, dir) {
  const ordered = orderedQuestions();
  const group = groupOf(q);
  const peers = ordered.filter((x) => groupOf(x) === group && !x.answered);
  const i = peers.indexOf(q), j = i + dir;
  if (i < 0 || j < 0 || j >= peers.length) return;
  pushUndo();
  const a = state.questions.indexOf(q), b = state.questions.indexOf(peers[j]);
  [state.questions[a], state.questions[b]] = [state.questions[b], state.questions[a]];
  rerender({ focusSelector: `[data-qid="${q.id}"] .q-${dir < 0 ? "up" : "down"}:not(:disabled), [data-qid="${q.id}"] textarea` });
}

function questionRow(q, index, peers) {
  const n = index + 1;
  const ta = h("textarea", { class: "q-text", "aria-label": `Question ${n}, editable`, rows: "1" });
  ta.value = q.text;
  ta.addEventListener("focus", () => { ta._undone = false; });
  ta.addEventListener("input", () => {
    if (!ta._undone) { pushUndo(); ta._undone = true; }
    q.text = ta.value;
    q.edited = true;
    autosize(ta);
  });
  ta.addEventListener("keydown", (e) => {
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) { e.preventDefault(); move(q, e.key === "ArrowUp" ? -1 : 1); }
  });
  requestAnimationFrame(() => autosize(ta));
  const prio = h("select", { class: "select-sm prio-select prio-" + q.priority, "aria-label": `Priority of question ${n}` },
    PRIORITIES.map(([v, t]) => h("option", { value: v, selected: v === q.priority }, t)));
  prio.addEventListener("change", () => { pushUndo(); q.priority = prio.value; rerender({ focusSelector: `[data-qid="${q.id}"] .prio-select` }); });
  const cb = h("input", { type: "checkbox", class: "q-pick", "aria-label": `Select question ${n}` });
  cb.checked = picked.has(q.id);
  cb.addEventListener("change", () => { if (cb.checked) picked.add(q.id); else picked.delete(q.id); paintSelection(); });
  const pos = peers.indexOf(q);
  const iconBtn = (cls, ic, label, fn, disabled) => h("button", { type: "button", class: "btn btn-ghost btn-icon " + cls, "aria-label": label, "data-tip": label, disabled: disabled || false, onclick: fn }, icon(ic));
  return h("li", { class: "q-item", dataset: { qid: q.id, prio: q.priority } },
    h("div", { class: "q-lead" }, cb, h("span", { class: "q-n", "aria-hidden": "true" }, String(n))),
    h("div", { class: "q-main" },
      ta,
      h("div", { class: "q-meta" }, prio,
        q.edited ? h("span", { class: "meta" }, "Edited by you") : null,
        q.covers && q.covers.length > 1 ? h("span", { class: "meta" }, `Covers ${q.covers.length} open items`) : null)),
    h("div", { class: "q-actions" },
      h("button", { type: "button", class: "btn btn-ghost btn-sm q-answer", "aria-pressed": "false", onclick: () => { pushUndo(); q.answered = true; q.answeredBy = "you"; picked.delete(q.id); toast("Marked answered. Use Undo to reopen it."); rerender(); } }, icon("check"), "Mark answered"),
      iconBtn("q-up", "up", `Move question ${n} up`, () => move(q, -1), pos <= 0),
      iconBtn("q-down", "down", `Move question ${n} down`, () => move(q, 1), pos === peers.length - 1),
      iconBtn("q-copy", "copy", `Copy question ${n}`, () => copyText(q.text, "Question copied")),
      iconBtn("q-delete btn-danger-ghost", "trash", `Delete question ${n}`, () => {
        pushUndo();
        state.questions.splice(state.questions.indexOf(q), 1);
        picked.delete(q.id);
        toast("Question removed. Use Undo to restore it.");
        rerender();
      })));
}

function answeredRow(q) {
  const by = q.answeredBy && q.answeredBy !== "you" ? `Answered in ${String(q.answeredBy).replace("reply-", "client reply ")}` : "Marked answered by you";
  return h("li", { class: "q-item answered", dataset: { qid: q.id } },
    h("div", { class: "q-lead" }, icon("check-circle")),
    h("div", { class: "q-main" }, h("p", { class: "q-done-text" }, q.text), h("p", { class: "meta" }, by)),
    h("div", { class: "q-actions" },
      h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-pressed": "true", onclick: () => { pushUndo(); q.answered = false; delete q.answeredBy; rerender(); } }, "Reopen")));
}

function paintSelection() {
  const n = openQuestions().filter((q) => picked.has(q.id)).length;
  const el = $("#q-selection");
  if (el) el.textContent = n ? `${n} selected` : "None selected: actions use all open questions";
  const all = $("#btn-q-select-all");
  if (all) all.textContent = n && n === openQuestions().length ? "Clear selection" : "Select all";
}

// ------------------------------------------------------------------ view
export function renderQuestions() {
  if (pickedFor !== state.analysis) { picked.clear(); pickedFor = state.analysis; }
  const root = h("div", { class: "questions" });
  const open = openQuestions();
  const answered = orderedQuestions().filter((q) => q.answered);

  root.append(h("div", { class: "toolbar q-toolbar" },
    h("button", { type: "button", class: "btn btn-primary btn-sm", id: "btn-email", "aria-expanded": String(email.open), "aria-controls": "email-panel", onclick: () => (email.open ? closeEmail() : openEmail()) }, icon("mail"), "Write clarification email"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "copy-all-questions", onclick: () => (open.length ? copyText(questionsText(open), "All open questions copied") : toast("No open questions to copy", "error")) }, icon("copy"), "Copy all"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-copy-selected", onclick: () => { const qs = chosen(); if (qs.length) copyText(questionsText(qs), `${plural(qs.length, "question")} copied`); else toast("No open questions to copy", "error"); } }, "Copy selected"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-download-q", onclick: () => {
      const qs = chosen();
      if (!qs.length) return toast("No open questions to download", "error");
      download("client-questions.txt", `Questions about your project\n\n${groupedText(qs)}\n`, "text/plain");
      toast("Questions downloaded");
    } }, icon("download"), "Download .txt"),
    h("span", { class: "spacer" }),
    h("button", { type: "button", class: "btn btn-ghost btn-sm", id: "btn-q-select-all", onclick: () => {
      const every = open.length && open.every((q) => picked.has(q.id));
      open.forEach((q) => (every ? picked.delete(q.id) : picked.add(q.id)));
      document.querySelectorAll("#questions-body .q-pick").forEach((cb) => { cb.checked = picked.has(cb.closest(".q-item").dataset.qid); });
      paintSelection();
    } }, "Select all"),
    h("span", { class: "meta", id: "q-selection", role: "status" })));

  root.append(emailSlot);
  if (email.open) paintEmailHint();

  const summary = h("p", { class: "q-summary" }, `${plural(open.length, "open question")} · ${answered.length} answered`,
    state.questions.some((q) => q.priority === "critical" && !q.answered) ? " · critical decisions first" : "");
  root.append(summary);

  if (!state.questions.length) {
    root.append(emptyState("No questions yet", "Everything BriefReady checks for is covered by the client’s messages. You can still add your own."));
  }
  let n = 0;
  for (const [key, title, desc] of GROUPS) {
    const list = orderedQuestions().filter((q) => groupOf(q) === key && !q.answered);
    if (!list.length) continue;
    root.append(h("section", { class: "q-group group-q-" + key, "aria-labelledby": "qg-" + key },
      h("h3", { class: "group-title", id: "qg-" + key }, h("span", { class: "group-name" }, title), h("span", { class: "group-count" }, String(list.length)), h("span", { class: "group-desc" }, desc)),
      h("ol", { class: "q-list", role: "list" }, list.map((q) => questionRow(q, n++, list)))));
  }
  root.append(h("button", { type: "button", class: "btn btn-ghost btn-sm q-add", onclick: () => {
    pushUndo();
    const q = { id: uid("q"), key: uid("user"), text: "", priority: "medium", meaning: "", category: "" };
    state.questions.push(q);
    rerender({ focusSelector: `[data-qid="${q.id}"] textarea` });
  } }, icon("plus"), "Add your own question"));

  if (answered.length) {
    root.append(h("details", { class: "q-answered" },
      h("summary", null, `${plural(answered.length, "answered question")}`),
      h("ol", { class: "q-list", role: "list" }, answered.map(answeredRow))));
  }
  if (state.deferred.length) {
    root.append(h("details", { class: "more" },
      h("summary", null, `${plural(state.deferred.length, "lower-priority question")} not in the list`),
      h("ul", { class: "q-list", role: "list" }, state.deferred.map((q, i) =>
        h("li", { class: "q-item deferred" },
          h("div", { class: "q-lead" }, badge("missing", q.priority.charAt(0).toUpperCase() + q.priority.slice(1))),
          h("div", { class: "q-main" }, h("p", null, q.text)),
          h("div", { class: "q-actions" },
            h("button", { type: "button", class: "btn btn-secondary btn-sm", "aria-label": `Add to the question list: ${q.text.slice(0, 80)}`, onclick: () => {
              pushUndo();
              state.questions.push({ ...q });
              state.deferred.splice(i, 1);
              rerender();
            } }, icon("plus"), "Add to list")))))));
  }
  requestAnimationFrame(paintSelection);
  return root;
}

// ------------------------------------------------------------------ clarification email
// Built by the server's deterministic generator from the open (unanswered) questions. Nothing is sent: the
// user edits the text here and copies it, or opens it as a draft in their own mail app.
const email = { client: "", sender: "", subject: "", body: "", count: 0, open: false, stale: false, edited: false, sig: "" };
const emailSig = () => JSON.stringify(chosen().map((q) => [q.text, !!q.answered]));
// The panel element is kept across renders, so typing, the cursor position and edits survive.
const emailSlot = h("div", { class: "email-slot" });

async function generateEmail() {
  const qs = chosen();
  const deliverable = (state.analysis.items.find((i) => i.category === "deliverables" && i.label === "confirmed") || {}).quote || "";
  const res = await api("/api/email", {
    questions: qs.map((q) => ({ text: q.text, category: q.category || "", priority: q.priority, answered: !!q.answered })),
    deliverable, client_name: email.client, sender_name: email.sender,
  });
  Object.assign(email, { subject: res.subject, body: res.body, count: res.count, stale: false, sig: emailSig() });
}

async function openEmail() {
  if (!chosen().length) return toast("There are no open questions to ask. Everything is answered.", "error");
  const btn = $("#btn-email");
  if (btn) btn.disabled = true;
  try {
    await generateEmail();
    email.open = true;
    renderEmail(true);
  } catch (e) {
    toast(e.message, "error");
  } finally {
    if (btn) btn.disabled = false;
  }
}

function closeEmail() {
  email.open = false;
  renderEmail();
  $("#btn-email")?.focus();
}

function paintEmailHint() {
  const why = email.sig !== emailSig() ? "The questions changed since this email was built" : email.stale ? "Names changed" : "";
  const hint = $("#email-hint", emailSlot);
  if (hint) { hint.hidden = !why; hint.textContent = why ? `${why}: choose “Rebuild from questions” to update it.` : ""; }
}

function renderEmail(focus) {
  $("#btn-email")?.setAttribute("aria-expanded", String(email.open));
  if (!email.open) { emailSlot.replaceChildren(); return; }
  const mailto = () => "mailto:?subject=" + encodeURIComponent(email.subject) + "&body=" + encodeURIComponent(email.body);
  const field = (id, label, value, onInput, multiline) => h("div", { class: "email-field" + (multiline ? " email-field-body" : "") },
    h("label", { for: id, class: "field-label" }, label),
    Object.assign(h(multiline ? "textarea" : "input", { id, class: multiline ? "textarea email-body" : "input", rows: multiline ? "14" : null, autocomplete: "off", spellcheck: multiline ? "true" : "false" }),
      { value, oninput: (e) => { onInput(e.target.value); const a = $("#btn-email-mailto", emailSlot); if (a) a.href = mailto(); } }));
  const regenerate = async () => {
    if (email.edited && !(await confirmDialog({ title: "Rebuild the email?", body: "The text is rebuilt from the current open questions. Your edits to the email text will be replaced.", confirm: "Rebuild email" }))) return;
    try { await generateEmail(); email.edited = false; renderEmail(); toast("Email rebuilt from the open questions"); } catch (e) { toast(e.message, "error"); }
  };
  emailSlot.replaceChildren(h("section", { id: "email-panel", class: "email-panel", "aria-labelledby": "email-title" },
    h("div", { class: "email-head" }, h("h3", { id: "email-title" }, "Clarification email"),
      h("span", { class: "meta" }, `${plural(email.count, "open question")} · nothing is sent from BriefReady`)),
    h("div", { class: "email-names" },
      field("email-client", "Client’s name (optional)", email.client, (v) => { email.client = v; email.stale = true; paintEmailHint(); }),
      field("email-sender", "Your name (optional)", email.sender, (v) => { email.sender = v; email.stale = true; paintEmailHint(); })),
    field("email-subject", "Subject", email.subject, (v) => { email.subject = v; email.edited = true; }),
    field("email-text", "Email text (edit freely before copying)", email.body, (v) => { email.body = v; email.edited = true; }, true),
    h("p", { class: "hint", id: "email-hint", role: "status", hidden: true }),
    h("div", { class: "actions email-actions" },
      h("button", { type: "button", class: "btn btn-primary btn-sm", id: "btn-email-copy", onclick: () => copyText(`Subject: ${email.subject}\n\n${email.body}`, "Email copied with subject") }, icon("copy"), "Copy email"),
      h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-email-copy-body", onclick: () => copyText(email.body, "Email text copied") }, "Copy text only"),
      h("a", { class: "btn btn-secondary btn-sm", id: "btn-email-mailto", href: mailto() }, icon("mail"), "Open in my mail app"),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", id: "btn-email-regenerate", onclick: regenerate }, icon("restore"), "Rebuild from questions"),
      h("span", { class: "spacer" }),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: closeEmail }, "Close"))));
  paintEmailHint();
  if (focus) $("#email-subject", emailSlot).focus();
}

export function resetQuestionsUi() {
  picked.clear();
  Object.assign(email, { client: "", sender: "", subject: "", body: "", count: 0, open: false, stale: false, edited: false, sig: "" });
  emailSlot.replaceChildren();
}
