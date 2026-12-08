// UX layer on top of the existing renderers. Idempotent: re-applied after every render.
import { state, undo, redo } from "./state.js";
import { h, copyText, toast } from "./dom.js";
import { api } from "./api.js";
import { printBrief } from "./brief.js";
import { openPresentation } from "./present.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const KEY = "briefready-ui-collapsed";
let prefs = {}; try { prefs = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { prefs = {}; }
const savePrefs = () => { try { localStorage.setItem(KEY, JSON.stringify(prefs)); } catch { /* UI preference only */ } };
const isOpen = (sec) => { const id = $("h3", sec).id; return id in prefs ? !prefs[id] : !($(".b-tbc", sec) || $$(".b-item", sec).length > 6); };
const picked_ = 0, picked = new Set(), handled = new Map();
let busy = false, lastAnalysis = null;
const rerender = () => window.dispatchEvent(new Event("br:render"));

const NAV = [["input-view", "Original request"], ["workspace", "Analysis"], ["sec-brief", "Project brief"], ["sec-questions", "Client questions"], ["sec-reply", "Client reply"]];
let current = "input-view", bFilter = "all", bQuery = "";
// Kept across renders so typing in it never loses focus.
const briefSearch = h("input", { type: "search", id: "brief-search", class: "input brief-search", placeholder: "Search the brief…", "aria-label": "Search brief entries", autocomplete: "off" });
briefSearch.addEventListener("input", () => { bQuery = briefSearch.value.trim().toLowerCase(); applyBriefFilter(); });
const RANK = { critical: 0, high: 0, medium: 1, low: 2 }, PRIO = { critical: "high", high: "high", medium: "medium", low: "low" };
const nice = (k) => { const x = (k || "").replace(/_/g, " "); return x.charAt(0).toUpperCase() + x.slice(1); };
const topicOf = (q) => { if (!q.category) return "Added by you"; const it = state.analysis.items.find((i) => i.category === q.category); return it ? it.category_label : nice(q.category); };
const go = (id) => { const t = document.getElementById(id); if (t && !t.hidden) { t.scrollIntoView({ behavior: "smooth", block: "start" }); document.body.classList.remove("menu-open"); } };
const IMPACT = {
  contradiction: "Both statements cannot be delivered together. Unresolved, expect rework, scope disputes or a failed acceptance check.",
  potential: "Could cause a missed deadline or budget overrun if scope, time and cost are not aligned early.",
};

// ---------------------------------------------------------------- input
const MAX_UPLOAD = 1_000_000;

function toBase64(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

function setupInput() {
  const ta = $("#request-text"), card = $("#input-form");
  const err = $("#input-error");
  const fail = (message) => { err.textContent = message; err.hidden = false; toast(message, "error"); };
  // The server checks the real file type, size and encoding (the browser's MIME type is not trusted),
  // extracts the text in memory and stores nothing. The text is shown for review before any analysis.
  const load = async (file) => {
    if (!file) return;
    err.hidden = true;
    if (file.size > MAX_UPLOAD) return fail(`“${file.name}” is larger than ${MAX_UPLOAD / 1000} KB. Paste the relevant part of the text instead.`);
    if (!file.size) return fail(`“${file.name}” is empty.`);
    up.disabled = true;
    up.textContent = "Reading file…";
    try {
      const res = await api("/api/extract-file", { filename: file.name, data: toBase64(new Uint8Array(await file.arrayBuffer())) });
      ta.value = res.text;
      ta.dispatchEvent(new Event("input", { bubbles: true }));
      ta.focus();
      toast(`Loaded ${res.filename} (${res.chars.toLocaleString()} characters). Review the text, then analyse.`);
    } catch (e) {
      fail(e.message);
    } finally {
      up.disabled = false;
      up.textContent = "Upload file";
      file.value = "";
    }
  };
  const file = h("input", { type: "file", id: "file-input", accept: ".txt,.md,.eml,.docx", hidden: true });
  const up = h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-upload", "aria-describedby": "upload-hint", onclick: () => file.click() }, "Upload file");
  const hint = h("span", { id: "upload-hint", class: "hint" }, ".txt, .md, .eml or .docx · read in memory, never stored");
  file.addEventListener("change", () => load(file.files[0]));
  $(".sample-row").append(up, hint, file);
  card.addEventListener("dragover", (e) => { e.preventDefault(); card.classList.add("dragging"); });
  card.addEventListener("dragleave", () => card.classList.remove("dragging"));
  card.addEventListener("drop", (e) => { e.preventDefault(); card.classList.remove("dragging"); load(e.dataTransfer.files[0]); });
  const sel = $("#sample-select"), chips = h("div", { class: "example-chips", "aria-label": "Example prompts" });
  const build = () => {
    chips.replaceChildren(...$$("option", sel).filter((o) => o.value).slice(0, 5).map((o) =>
      h("button", { type: "button", class: "chip", onclick: () => { sel.value = o.value; sel.dispatchEvent(new Event("change")); } }, o.textContent)));
  };
  new MutationObserver(build).observe(sel, { childList: true });
  $(".sample-row").after(chips);
}

// ---------------------------------------------------------------- nav + header
function setupNav() {
  const nav = h("nav", { class: "side-nav", "aria-label": "Page sections" },
    h("p", { class: "side-title" }, "Project"),
    ...NAV.map(([id, label]) => h("button", { type: "button", dataset: { target: id }, onclick: () => go(id) }, label, h("span", { class: "side-count" }))));
  document.body.append(nav);
  document.body.classList.add("has-side");
  if (typeof IntersectionObserver === "function") { // only highlights the current section; navigation works without it
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) mark(e.target.id); }), { rootMargin: "-25% 0px -65% 0px" });
    NAV.forEach(([id]) => io.observe(document.getElementById(id)));
  }
  $(".topbar").prepend(h("button", { type: "button", class: "btn btn-secondary btn-menu", id: "btn-menu", "aria-label": "Toggle section menu", "aria-expanded": "false", onclick: (e) => { const o = document.body.classList.toggle("menu-open"); e.currentTarget.setAttribute("aria-expanded", String(o)); } }, "☰ Menu"));
  $(".topbar").after(h("nav", { class: "stepper", id: "stepper", "aria-label": "Workflow progress" }));
  const actions = $(".topbar-actions");
  actions.prepend(h("span", { class: "project-chip", id: "project-chip", hidden: true }),
    h("button", { type: "button", class: "btn btn-secondary", id: "btn-present", hidden: true, title: "Walk the client through the brief, full screen", onclick: () => openPresentation() }, "Present to client"),
    h("button", { type: "button", class: "btn btn-secondary", id: "btn-print", hidden: true, title: "Print the brief, or save it as a PDF, using your browser", onclick: () => printBrief() }, "Print / Save as PDF"));
}
function mark(id) { current = id; paintStepper(); $$(".side-nav button").forEach((b) => b.setAttribute("aria-current", String(b.dataset.target === id))); }

// ---------------------------------------------------------------- sync (runs after each render)
function sync() {
  const live = !$("#workspace").hidden;
  document.body.classList.toggle("has-analysis", live);
  $$(".side-nav button").forEach((b) => { const t = document.getElementById(b.dataset.target); b.disabled = !t || t.hidden || (live === false && b.dataset.target !== "input-view"); });
  paintStepper();
  const chip = $("#project-chip"), print = $("#btn-print"), present = $("#btn-present");
  chip.hidden = print.hidden = present.hidden = !live;
  if (!live) return;
  if (state.analysis !== lastAnalysis) { lastAnalysis = state.analysis; handled.clear(); picked.clear(); }
  const a = state.analysis, dl = a.items.find((i) => i.label === "confirmed" && i.category === "deliverables");
  chip.textContent = `${dl ? dl.quote : "Untitled project"} · Analysis ready`;
  $$("button[aria-label]").forEach((b) => { if (!b.title) b.title = b.getAttribute("aria-label"); });
  syncTensions(); syncBrief(); syncQuestions(); syncNext(); paintStepper();
}

function syncTensions() {
  const list = state.analysis.tensions || [];
  $$(".item.tension").forEach((li) => {
    const t = list.find((x) => "tension:" + x.id === li.dataset.key);
    if (!t) return;
    const status = handled.get(t.id), high = t.type === "contradiction";
    li.classList.toggle("is-handled", !!status);
    const act = (label, cls, fn) => h("button", { type: "button", class: "btn btn-sm " + cls, onclick: fn }, label);
    const set = (s) => () => { s ? handled.set(t.id, s) : handled.delete(t.id); rerender(); };
    li.querySelector(".item-body").append(h("div", { class: "tension-meta" },
      h("span", { class: "sev " + (high ? "high" : "med") }, `Severity: ${high ? "High" : "Medium"}`),
      h("p", null, h("strong", null, "Potential impact: "), IMPACT[high ? "contradiction" : "potential"]),
      h("div", { class: "tension-actions" }, status
        ? [h("span", { class: "meta" }, status === "resolved" ? "✔ Marked resolved" : "Ignored"), act("Reopen", "btn-ghost", set(null))]
        : [act("Resolve", "btn-primary", set("resolved")), act("Ignore", "btn-ghost", set("ignored"))])));
  });
  const open = list.filter((t) => !handled.has(t.id)).length;
  const strong = $$("#stats-strip .stat")[3]; if (strong) { strong.querySelector("strong").textContent = String(open); strong.querySelector("small").textContent = open === list.length ? "Worth discussing" : `${list.length - open} handled`; }
  $$(".side-nav button[data-target='workspace'] .side-count").forEach((s) => (s.textContent = list.length ? String(open) : ""));
}

function syncBrief() {
  const secs = $$("#brief-body .b-section");
  secs.forEach((sec) => {
    const id = $("h3", sec).id, open = isOpen(sec), n = $$(".b-item", sec).length;
    $$(".b-count, .b-toggle", sec).forEach((el) => el.remove()); // idempotent: this runs after every render
    const title = $("h3", sec).textContent.trim();
    $("h3", sec).append(h("span", { class: "b-count" }, n ? String(n) : "to confirm"));
    sec.classList.toggle("collapsed", !open);
    const btn = h("button", { type: "button", class: "b-toggle", "aria-expanded": String(open), "aria-label": `${open ? "Collapse" : "Expand"} ${title}`,
      onclick: () => { prefs[id] = open; savePrefs(); rerender(); } }, open ? "▾" : "▸");
    $(".b-head", sec).prepend(btn);
  });
  $$("#brief-body .b-item").forEach((r) => r.classList.toggle("from-reply", r.classList.contains("reply")));
  const done = secs.filter((s) => !$(".b-tbc", s)).length, pct = secs.length ? Math.round((done / secs.length) * 100) : 0;
  let card = $("#brief-progress");
  if (!card) { card = h("div", { id: "brief-progress", class: "brief-progress" }); $("#brief-body").before(card); }
  const all = secs.length && secs.every((s) => s.classList.contains("collapsed"));
  const searching = document.activeElement === briefSearch, caret = briefSearch.selectionStart ?? briefSearch.value.length;
  card.replaceChildren(
    h("div", { class: "bp-top" }, h("strong", null, `${pct}% complete`), h("span", { class: "meta" }, `${done} of ${secs.length} sections have client-backed content · ${secs.length - done} still to be confirmed`),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { secs.forEach((s) => { prefs[$("h3", s).id] = !all; }); savePrefs(); rerender(); } }, all ? "Expand all" : "Collapse all")),
    h("div", { class: "brief-find" },
      h("div", { class: "chips filters", role: "group", "aria-label": "Filter brief by status" }, [["all", "All"], ["confirmed", "Confirmed"], ["unclear", "Unclear"], ["missing", "Missing"], ["user", "Added by you"], ["edited", "Edited"], ["must", "Must have"]].map(([k, t]) => h("button", { type: "button", class: "chip", "aria-pressed": String(bFilter === k), onclick: () => { bFilter = k; rerender(); } }, t))),
      briefSearch),
    h("div", { class: "bp-bar", role: "progressbar", "aria-label": "Sections with client-backed content", "aria-valuenow": String(pct), "aria-valuemin": "0", "aria-valuemax": "100" }, h("span")),
    h("p", { class: "empty", id: "brief-filter-empty", role: "status", hidden: true }));
  $("span", $(".bp-bar", card)).style.width = pct + "%";
  if (searching) { briefSearch.focus(); briefSearch.setSelectionRange(caret, caret); }
  applyBriefFilter();
}

// Filtering only hides rows on screen. Copy and export always include the whole brief.
function applyBriefFilter() {
  const secs = $$("#brief-body .b-section");
  const match = (r) => {
    const st = bFilter === "all" || (bFilter === "must" ? r.classList.contains("imp-must") : r.classList.contains(bFilter) || (bFilter === "confirmed" && r.classList.contains("reply")));
    return st && (!bQuery || ($("textarea", r)?.value || "").toLowerCase().includes(bQuery));
  };
  const filtering = bFilter !== "all" || !!bQuery;
  $$("#brief-body .b-item").forEach((r) => { r.hidden = !match(r); });
  secs.forEach((sec) => {
    const tbc = $(".b-tbc", sec), tbcShown = (bFilter === "all" || bFilter === "missing") && !bQuery;
    if (tbc) tbc.hidden = !tbcShown;
    const vis = $$(".b-item", sec).some((r) => !r.hidden) || (tbc && tbcShown);
    sec.classList.toggle("f-empty", filtering && !vis);
  });
  const empty = $("#brief-filter-empty");
  if (empty) {
    const none = secs.length && filtering && secs.every((s) => s.classList.contains("f-empty"));
    empty.hidden = !none;
    empty.textContent = none ? (bQuery ? `No brief entries match “${briefSearch.value.trim()}”.` : "No requirements have this status yet.") : "";
  }
}

const qText = (qs) => { const g = new Map(); qs.forEach((q) => { const t = topicOf(q); g.set(t, [...(g.get(t) || []), q]); }); let n = 0; return [...g].map(([t, l]) => `${t}\n${l.map((q) => `${++n}. ${q.text.trim()}`).join("\n")}`).join("\n\n"); };
function chosen() {
  const open = state.questions.filter((q) => q.text.trim() && !q.answered), sel = open.filter((q) => picked.has(q.id));
  return sel.length ? sel : open;
}
function syncQuestions() {
  const items = $$("#questions-body .q-item");
  items.forEach((li, i) => {
    const q = state.questions[i]; if (!q) return;
    li.dataset.qid = q.id; li.dataset.prio = PRIO[q.priority] || "medium";
    const pv = PRIO[q.priority] || "medium", sel = h("select", { class: "prio-select prio-" + pv, "aria-label": `Priority of question ${i + 1}`, onchange: () => { q.priority = sel.value; rerender(); } },
      ["high", "medium", "low"].map((v) => h("option", { value: v, selected: v === pv }, nice(v))));
    $(".q-top .item-head", li).prepend(sel);
    li.classList.toggle("answered", !!q.answered);
    const cb = h("input", { type: "checkbox", class: "q-pick", "aria-label": `Select question ${i + 1}` });
    cb.checked = picked.has(q.id);
    cb.addEventListener("change", () => { cb.checked ? picked.add(q.id) : picked.delete(q.id); });
    const ans = h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-pressed": String(!!q.answered),
      onclick: () => { q.answered = !q.answered; picked.delete(q.id); rerender(); } }, q.answered ? "Answered ✔ (undo)" : "Mark answered");
    $(".q-top", li).prepend(cb); $(".q-actions", li).prepend(ans);
  });
  if (items.length && !$(".prio-legend")) $("#questions-body ol.items").before(h("p", { class: "prio-legend" }, h("span", null, h("i", { style: "background:#e26a6a" }), "High — blocks scoping"), h("span", null, h("i", { style: "background:#f0b84b" }), "Medium — affects estimate"), h("span", null, h("i", { style: "background:#94a3b8" }), "Low — nice to know")));
  const bar = $("#questions-body .toolbar");
  if (bar && !$(".q-tools", bar)) {
    const tools = h("span", { class: "q-tools" },
      h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => { const all = state.questions.filter((q) => !q.answered); const every = all.every((q) => picked.has(q.id)); all.forEach((q) => (every ? picked.delete(q.id) : picked.add(q.id))); syncQuestionChecks(); } }, "Select all"),
      h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => { const qs = chosen(); qs.length ? copyText(qs.map((q, i) => `${i + 1}. ${q.text.trim()}`).join("\n"), `${qs.length} question${qs.length > 1 ? "s" : ""} copied`) : toast("No open questions to copy", "error"); } }, "Copy selected"),
      h("button", { type: "button", class: "btn btn-primary btn-sm", id: "btn-email", "aria-expanded": String(email.open), onclick: () => openEmail() }, "Write clarification email"));
    tools.append(h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-download-q", onclick: () => {
      const qs = chosen(); if (!qs.length) return toast("No open questions to download", "error");
      const a = h("a", { href: URL.createObjectURL(new Blob([`Questions about your project\n\n${qText(qs)}\n`], { type: "text/plain" })), download: "client-questions.txt" }); document.body.append(a); a.click(); a.remove(); toast("Questions downloaded");
    } }, "Download .txt"));
    bar.append(tools);
  }
  groupQuestions();
  attachEmail();
}
function _g() { groupQuestions(); }

// ---------------------------------------------------------------- clarification email
// Built by the server's deterministic generator from the open (unanswered) questions. Nothing is sent:
// the user edits the text here and copies it, or opens it as a draft in their own mail app.
const email = { client: "", sender: "", subject: "", body: "", count: 0, open: false, stale: false, sig: "" };
const emailSig = () => JSON.stringify(chosen().map((q) => [q.text, !!q.answered]));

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
  try {
    await generateEmail();
    email.open = true;
    renderEmail(true);
  } catch (e) {
    toast(e.message, "error");
  }
}

// The questions list is rebuilt on every render; move the existing panel back in place without rebuilding it,
// so typing, the cursor position and edits survive.
// The panel element is kept here because a re-render can drop it from the document.
let emailPanel = null;
function attachEmail() {
  const panel = emailPanel, anchor = $("#questions-body .toolbar");
  if (panel && email.open && anchor && panel.previousElementSibling !== anchor) anchor.after(panel);
  if (panel && email.open) paintEmailHint(panel);
}
function paintEmailHint(panel) {
  const why = email.sig !== emailSig() ? "The questions changed since this email was built" : email.stale ? "Names changed" : "";
  const hint = $("#email-hint", panel);
  if (hint) { hint.hidden = !why; hint.textContent = why ? `${why}: choose “Rebuild from questions” to update it.` : ""; }
}

function renderEmail(focus) {
  $("#btn-email")?.setAttribute("aria-expanded", String(email.open));
  let panel = emailPanel;
  if (!email.open) { if (panel) panel.hidden = true; return; }
  const anchor = $("#questions-body .toolbar");
  if (!anchor) return;
  if (!panel) { panel = emailPanel = h("section", { id: "email-panel", class: "email-panel card", "aria-labelledby": "email-title" }); }
  if (panel.previousElementSibling !== anchor) anchor.after(panel);
  panel.hidden = false;
  const field = (id, label, value, onInput, attrs = {}) => h("div", { class: "email-field" },
    h("label", { for: id, class: "field-label" }, label),
    Object.assign(h(attrs.multiline ? "textarea" : "input", { id, class: attrs.multiline ? "textarea email-body" : "input", rows: attrs.multiline ? "14" : null, autocomplete: "off", spellcheck: attrs.multiline ? "true" : "false" }), { value, oninput: (e) => onInput(e.target.value) }));
  const regenerate = async () => {
    if (email.edited && !window.confirm("Rebuild the email from the current questions? Your edits to the text will be replaced.")) return;
    try { await generateEmail(); email.edited = false; renderEmail(); toast("Email rebuilt from the open questions"); } catch (e) { toast(e.message, "error"); }
  };
  panel.replaceChildren(
    h("div", { class: "email-head" }, h("h3", { id: "email-title" }, "Clarification email"),
      h("span", { class: "meta" }, `${email.count} open question${email.count === 1 ? "" : "s"} · nothing is sent from BriefReady`)),
    h("div", { class: "email-names" },
      field("email-client", "Client’s name (optional)", email.client, (v) => { email.client = v; email.stale = true; paintEmailHint(panel); }),
      field("email-sender", "Your name (optional)", email.sender, (v) => { email.sender = v; email.stale = true; paintEmailHint(panel); })),
    field("email-subject", "Subject", email.subject, (v) => { email.subject = v; email.edited = true; }),
    field("email-text", "Email text (edit freely before copying)", email.body, (v) => { email.body = v; email.edited = true; }, { multiline: true }),
    h("div", { class: "actions email-actions" },
      h("button", { type: "button", class: "btn btn-primary btn-sm", id: "btn-email-copy", onclick: () => copyText(`Subject: ${email.subject}\n\n${email.body}`, "Email copied with subject") }, "Copy email"),
      h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-email-copy-body", onclick: () => copyText(email.body, "Email text copied") }, "Copy text only"),
      h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-email-regenerate", onclick: regenerate }, "Rebuild from questions"),
      h("a", { class: "btn btn-ghost btn-sm", id: "btn-email-mailto", href: "mailto:?subject=" + encodeURIComponent(email.subject) + "&body=" + encodeURIComponent(email.body) }, "Open as draft in my mail app"),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { email.open = false; renderEmail(); $("#btn-email")?.focus(); } }, "Close")),
    h("p", { class: "hint", id: "email-hint", role: "status", hidden: true }));
  paintEmailHint(panel);
  $("#email-text", panel).addEventListener("input", () => { $("#btn-email-mailto", panel).href = "mailto:?subject=" + encodeURIComponent(email.subject) + "&body=" + encodeURIComponent(email.body); });
  if (focus) $("#email-subject", panel).focus();
}
function syncQuestionChecks() { $$("#questions-body .q-item").forEach((li) => { const cb = $(".q-pick", li); if (cb) cb.checked = picked.has(li.dataset.qid); }); }
function groupQuestions() {
  const ol = $("#questions-body ol.items"); if (!ol) return;
  const lis = $$(".q-item", ol), groups = new Map();
  lis.forEach((li) => { const q = state.questions.find((x) => x.id === li.dataset.qid), t = topicOf(q); groups.set(t, [...(groups.get(t) || []), [li, q]]); });
  const rank = (l) => Math.min(...l.map(([, q]) => RANK[q.priority] ?? 1));
  [...groups].sort((a, b) => (a[0] === "Added by you") - (b[0] === "Added by you") || rank(a[1]) - rank(b[1])).forEach(([t, l]) => {
    ol.append(h("li", { class: "q-group" }, h("h3", null, t), h("span", { class: "meta" }, `${l.length} question${l.length > 1 ? "s" : ""}`)));
    l.sort((a, b) => (RANK[a[1].priority] ?? 1) - (RANK[b[1].priority] ?? 1)).forEach(([li]) => ol.append(li));
  });
}
function syncNext() {
  let box = $("#next-action"); if (!box) { box = h("div", { id: "next-action", class: "next-action" }); $("#stats-strip").after(box); }
  const list = state.analysis.tensions || [], open = list.filter((t) => !handled.has(t.id)).length;
  const qs = state.questions.filter((q) => q.text.trim() && !q.answered), hi = qs.filter((q) => (PRIO[q.priority] || "medium") === "high").length;
  const [msg, id, cta] = open ? [`Resolve ${open} conflict${open > 1 ? "s" : ""} first — the client’s own words disagree.`, "sec-tensions", "Review conflicts"]
    : qs.length ? [`Send ${qs.length} open question${qs.length > 1 ? "s" : ""} to the client${hi ? ` — ${hi} High priority` : ""}.`, "sec-questions", "Open questions"]
    : ["Nothing left to ask. Review the brief and export it.", "sec-brief", "Open brief"];
  box.replaceChildren(h("span", { class: "na-label" }, "Next step"), h("span", { class: "na-msg" }, msg), h("button", { type: "button", class: "btn btn-primary btn-sm", onclick: () => go(id) }, cta));
}
function paintStepper() {
  const st = $("#stepper"); if (!st) return; const a = state.analysis, live = !!a && !$("#workspace").hidden;
  const open = live ? state.questions.filter((q) => q.text.trim() && !q.answered).length : 0, pct = $("#brief-progress strong");
  const stages = [[live, "Pasted"], [live, live ? `${a.counts.missing + a.counts.unclear} to resolve` : "Waiting"], [live && pct && pct.textContent.startsWith("100"), pct ? pct.textContent : "Waiting"],
    [live && !open, live ? `${open} open` : "Waiting"], [live && state.replies.length > 0, live ? `${state.replies.length} applied` : "Waiting"]];
  const done = stages.filter((x) => x[0]).length;
  st.replaceChildren(h("ol", null, ...NAV.map(([id, label], i) => h("li", null, h("button", { type: "button", class: "step" + (stages[i][0] ? " done" : "") + (id === current ? " current" : ""), "aria-current": id === current ? "step" : "false", disabled: id !== "input-view" && !live, onclick: () => go(id) },
    h("span", { class: "step-n" }, stages[i][0] ? "✓" : String(i + 1)), h("span", { class: "step-t" }, label, h("small", null, stages[i][1])))))),
    h("div", { class: "step-tools" }, h("span", { class: "meta" }, `${done}/5 stages`),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", disabled: !live || !state.undo.length, onclick: () => { undo(); rerender(); } }, "↶ Undo"),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", disabled: !live || !state.redo.length, onclick: () => { redo(); rerender(); } }, "↷ Redo")));
}

// ---------------------------------------------------------------- wiring
let raf = 0;
const obs = new MutationObserver(() => { if (busy) return; cancelAnimationFrame(raf); raf = requestAnimationFrame(run); });
const watch = () => obs.observe($("#workspace"), { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"] });
function run() {
  if (busy || !state.analysis && !$("#workspace").hidden) return;
  busy = true; obs.disconnect();
  try { sync(); } finally { watch(); busy = false; }
}
setupInput(); setupNav(); watch(); run();
