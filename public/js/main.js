// BriefReady front end: boot, the workspace shell (views, navigation, header actions, evidence rail), the intake
// flow and keyboard shortcuts. Each view renders itself from `state`; a change dispatches "br:render".
import { $, $$, h, toast, fmt, plural, scrollBehavior } from "./dom.js";
import { api } from "./api.js";
import { installResilience } from "./resilience.js";
import { state, resetSession, undo, redo, seedHistory, viewIsAvailable, audit } from "./state.js";
import { confirmDialog, openDialog, bindMenu, isolate, trapTab, dialogOpen } from "./ui.js";
import { renderSource, renderInspector, markSelected } from "./source.js";
import { renderStatus, renderAnalysis, renderTensions, renderTopQuestions, openTensions } from "./views.js";
import { renderQuestions, resetQuestionsUi } from "./questions.js";
import { runExport, printBrief, projectName } from "./export.js";
import { renderBrief, renderChecklist, resetBriefUi, focusBriefSearch } from "./brief.js";
import { renderReply, renderChangelog, resetReplyUi } from "./reply.js";
import { renderHistory, historyTab } from "./history.js";
import { openPresentation, isPresenting } from "./present.js";
import { initDraftRecovery, touch, scheduleSave, forgetDraft, draftEnabled, flushProject } from "./persist.js";
import { newProjectId, readYourName } from "./projects.js";
import { openProjects } from "./library.js";

const VIEWS = ["intake", "analysis", "brief", "questions", "reply", "history"];
const textarea = $("#request-text");
const counter = $("#char-count");
const narrow = typeof matchMedia === "function" ? matchMedia("(max-width: 1279px)") : { matches: false, addEventListener() {} };

// ------------------------------------------------------------------ intake
function updateCounter() {
  const len = textarea.value.length;
  const max = state.config.max_chars;
  counter.textContent = `${fmt(len)} / ${fmt(max)}` + (len > max ? ` — ${fmt(len - max)} over the limit` : len === max ? " — limit reached" : "");
  counter.classList.toggle("warn", len >= max * 0.9);
  counter.classList.toggle("over", len > max);
}

function showError(message) {
  const el = $("#input-error");
  el.textContent = message;
  el.hidden = !message;
}

const MAX_UPLOAD = 1_000_000;
function toBase64(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

// The server checks the real file type, size and encoding (the browser's MIME type is not trusted), extracts the
// text in memory and stores nothing. The text is shown for review before any analysis.
async function loadFile(file) {
  if (!file) return;
  const up = $("#btn-upload");
  const fail = (message) => { showError(message); toast(message, "error"); };
  showError("");
  if (file.size > MAX_UPLOAD) return fail(`“${file.name}” is larger than ${MAX_UPLOAD / 1000} KB. Paste the relevant part of the text instead.`);
  if (!file.size) return fail(`“${file.name}” is empty.`);
  up.disabled = true;
  up.textContent = "Reading file…";
  try {
    const res = await api("/api/extract-file", { filename: file.name, data: toBase64(new Uint8Array(await file.arrayBuffer())) });
    textarea.value = res.text;
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
    textarea.focus();
    toast(`Loaded ${res.filename} (${res.chars.toLocaleString()} characters). Review the text, then analyse.`);
  } catch (e) {
    fail(e.message);
  } finally {
    up.disabled = false;
    up.textContent = "Upload file";
    $("#file-input").value = "";
  }
}

// ------------------------------------------------------------------ views and navigation
function setView(view, { focus, focusHeading = false } = {}) {
  if (!VIEWS.includes(view) || !viewIsAvailable(view)) view = "intake";
  state.view = view;
  const intake = view === "intake";
  $("#input-view").hidden = !intake;
  $("#workspace").hidden = intake || !state.analysis;
  VIEWS.slice(1).forEach((v) => { $("#view-" + v).hidden = v !== view; });
  document.body.dataset.view = view;
  $$("[data-view-link]").forEach((b) => {
    if (b.dataset.viewLink === view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  if (!intake) renderAll();
  else paintIntake();
  if (focus) {
    const target = document.querySelector(focus);
    if (target) { target.focus({ preventScroll: true }); target.scrollIntoView({ block: "center", behavior: scrollBehavior() }); }
  } else if (focusHeading) {
    const heading = intake ? $("#input-title") : $(`#view-${view} .view-title`);
    if (heading) { heading.setAttribute("tabindex", "-1"); heading.focus({ preventScroll: true }); }
    window.scrollTo({ top: 0, behavior: "auto" });
  }
}

function paintIntake() {
  const block = $("#continue-block");
  block.hidden = !state.analysis;
  if (state.analysis) {
    const entries = state.brief ? state.brief.sections.reduce((n, s) => n + s.items.length, 0) : 0;
    $("#continue-meta").textContent = `${projectName()} · ${plural(entries, "brief entry", "brief entries")}${state.replies.length ? ` · ${plural(state.replies.length, "client reply", "client replies")} applied` : ""}. Analysing new text replaces it.`;
  }
  paintChrome();
}

function paintNav() {
  const live = Boolean(state.analysis);
  const c = (sel, text) => { const el = $(`[data-count="${sel}"]`); if (el) el.textContent = text; };
  $$("[data-view-link]").forEach((b) => { b.disabled = b.dataset.viewLink !== "intake" && !live; });
  if (!live) { ["analysis", "brief", "questions", "reply", "history"].forEach((k) => c(k, "")); return; }
  const open = openTensions().length;
  const unresolved = state.analysis.items.filter((i) => i.label !== "confirmed").length;
  c("analysis", String(unresolved + open));
  c("brief", String(state.brief.sections.reduce((n, s) => n + s.items.length, 0)));
  c("questions", String(state.questions.filter((q) => q.text.trim() && !q.answered).length));
  c("reply", state.replies.length ? String(state.replies.length) : "");
  const changed = state.brief.sections.flatMap((s) => s.items).filter((b) => (b.history || []).some((e) => e.type !== "extracted" && e.type !== "added")).length;
  c("history", changed ? String(changed) : "");
  $$("[data-view-link] .nav-count").forEach((el) => { el.setAttribute("aria-label", el.textContent ? `(${el.textContent})` : ""); });
}

function paintChrome() {
  const live = Boolean(state.analysis);
  $("#project-title").textContent = live ? projectName() : "New brief";
  $("#btn-present").hidden = !live;
  $("#export-menu-wrap").hidden = !live;
  $("#btn-evidence").hidden = !live || state.view === "intake";
  $("#btn-undo").disabled = !live || !state.undo.length;
  $("#btn-redo").disabled = !live || !state.redo.length;
  document.body.classList.toggle("has-analysis", live);
  paintNav();
}

// ------------------------------------------------------------------ rendering
function renderAll(detail) {
  if (!state.analysis) { paintChrome(); return; }
  const activeId = document.activeElement && document.activeElement.id;
  renderStatus();
  const t = (state.analysis.tensions || []).length;
  $("#sec-tensions").hidden = !t;
  $("#sec-register").replaceChildren(renderAnalysis());
  $("#tensions-body").replaceChildren(t ? renderTensions() : "");
  $("#sec-top-questions").replaceChildren(renderTopQuestions());
  $("#brief-body").replaceChildren(renderBrief());
  $("#checklist-body").replaceChildren(renderChecklist());
  $("#questions-body").replaceChildren(renderQuestions());
  $("#reply-body").replaceChildren(renderReply());
  $("#history-body").replaceChildren(renderHistory());
  $("#log-body").replaceChildren(renderChangelog());
  $("#log-body").hidden = historyTab() !== "requirements"; // the reply change log belongs to the per-requirement tab
  renderSource();
  renderInspector();
  markSelected();
  $("#toggle-highlights").checked = state.showAll;
  paintChrome();
  const focusSel = detail && (detail.focusSelector || detail.focusLast);
  const target = focusSel ? document.querySelector(focusSel) : activeId ? document.getElementById(activeId) : null;
  if (target && !target.closest("[hidden]")) target.focus({ preventScroll: !focusSel });
  if (draftEnabled()) scheduleSave();
}

window.addEventListener("br:render", (e) => renderAll(e.detail));
// Typing does not re-render (focus and the caret stay put), but the header must still show that Undo is available.
window.addEventListener("br:edited", () => { paintChrome(); if (draftEnabled()) scheduleSave(); });
window.addEventListener("br:navigate", (e) => setView(e.detail.view, { focus: e.detail.focus, focusHeading: !e.detail.focus }));

// ------------------------------------------------------------------ evidence rail (drawer below 1280px)
let railRestore = null, railOpener = null;
function openRail() {
  if (!narrow.matches || railRestore || state.view === "intake") return;
  railOpener = document.activeElement;
  const rail = $("#evidence-rail");
  document.body.classList.add("rail-open");
  rail.setAttribute("role", "dialog");
  rail.setAttribute("aria-modal", "true");
  $("#btn-evidence").setAttribute("aria-expanded", "true");
  railRestore = isolate(rail);
  const title = $("#rail-title");
  title.setAttribute("tabindex", "-1");
  title.focus();
}
function closeRail(refocus = true) {
  if (!railRestore) return;
  const rail = $("#evidence-rail");
  railRestore();
  railRestore = null;
  document.body.classList.remove("rail-open");
  rail.removeAttribute("role");
  rail.removeAttribute("aria-modal");
  $("#btn-evidence").setAttribute("aria-expanded", "false");
  if (refocus && railOpener && railOpener.isConnected && !railOpener.closest("[hidden]")) railOpener.focus();
}
window.addEventListener("br:evidence", (e) => { if (e.detail && e.detail.open) openRail(); });
narrow.addEventListener("change", () => { if (!narrow.matches) closeRail(false); });

// ------------------------------------------------------------------ analyse workflow
function startSession(text, result) {
  resetSession();
  resetBriefUi(); resetQuestionsUi(); resetReplyUi();
  state.text = text;
  state.requestFrom = $("#request-from").value.trim().slice(0, 80);
  state.analysis = result;
  state.brief = result.brief;
  seedHistory(state.brief);
  state.checklist = result.checklist;
  state.questions = result.questions.map((q) => ({ ...q }));
  state.deferred = result.deferred_questions || [];
  state.projectId = newProjectId();
  state.projectCreatedAtMs = Date.now();
  const c = result.counts || {};
  audit("created project", { detail: state.requestFrom ? "request from " + state.requestFrom : null });
  audit("analysed request", { detail: `${result.mode_label}: ${c.confirmed || 0} confirmed, ${c.unclear || 0} unclear, ${c.missing || 0} missing; ${c.quotes_verified || 0}/${c.quotes_total || 0} quotes verified` });
  touch();
  setView("analysis", { focusHeading: true });
}

async function analyse(event) {
  if (event) event.preventDefault();
  showError("");
  const text = textarea.value;
  if (!text.trim()) {
    showError("Please paste a client request first — the box is empty.");
    textarea.focus();
    return;
  }
  if (text.length > state.config.max_chars) {
    showError(`The request is ${fmt(text.length)} characters; the limit is ${fmt(state.config.max_chars)}. Remove ${fmt(text.length - state.config.max_chars)} characters (for example signatures or quoted older messages) and try again.`);
    textarea.focus();
    return;
  }
  const button = $("#btn-analyze");
  if (button.disabled) return; // a second click while analysing is ignored
  button.disabled = true;
  if (state.analysis && !(await confirmDialog({ title: "Analyse again?", body: "This replaces the current analysis, brief edits, answers and history.", confirm: "Replace and analyse", danger: true }))) {
    button.disabled = false;
    return;
  }
  const label = $(".btn-label", button);
  $("#input-form").setAttribute("aria-busy", "true");
  label.textContent = "Analysing…";
  button.prepend(h("span", { class: "spinner", "aria-hidden": "true" }));
  try {
    const picked = document.querySelector('input[name="analysis-mode"]:checked');
    const mode = !$("#ai-option").hidden && picked ? picked.value : "rules";
    const now = new Date();
    // The user's local date: relative dates ("tomorrow", "next Friday") are explained against it, never guessed.
    const referenceDate = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    const result = await api("/api/analyze", { text, mode, reference_date: referenceDate }, { timeoutMs: mode === "rules" ? 30000 : 90000 });
    startSession(text, result);
  } catch (err) {
    showError(err.message);
  } finally {
    button.disabled = false;
    $("#input-form").removeAttribute("aria-busy");
    label.textContent = "Analyse request";
    $(".spinner", button)?.remove();
  }
}

async function newAnalysis() {
  if (state.analysis && !(await confirmDialog({
    title: "Start a new analysis?",
    body: draftEnabled() ? "The current project stays in your projects list in this browser, and you start a new one." : "Your current brief, questions and history will be cleared, because saving in this browser is off. Export anything you need first.",
    confirm: "Clear and start over", danger: true,
  }))) return;
  closeRail(false);
  flushProject();
  forgetDraft();
  resetSession();
  resetBriefUi(); resetQuestionsUi(); resetReplyUi();
  textarea.value = "";
  $("#request-from").value = "";
  updateCounter();
  showError("");
  $("#sample-select").value = "";
  setView("intake");
  textarea.focus();
}

async function loadConfig() {
  $("#boot-retry")?.remove();
  try {
    const [config, samples] = await Promise.all([api("/api/config"), api("/api/samples")]);
    state.config = config;
    state.samples = samples.samples;
    $("#ai-option").hidden = !config.ai_available;
    $("#version").textContent = "v" + config.version;
    $("#sample-select").replaceChildren($("#sample-select option") || "", ...state.samples.map((s) => h("option", { value: s.id }, s.label)));
    textarea.maxLength = config.max_chars;
    updateCounter();
    showError("");
  } catch (err) {
    // Pasting still works; the examples and limits arrive once the server answers.
    showError(err.message);
    $("#input-error").after(h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "boot-retry", onclick: loadConfig }, "Try again"));
  }
}

// ------------------------------------------------------------------ undo / redo
function doUndo() {
  if (!state.analysis || !undo()) return;
  audit("undo");
  toast("Last change undone");
  renderAll();
}
function doRedo() {
  if (!state.analysis || !redo()) return;
  audit("redo");
  toast("Change restored");
  renderAll();
}

// ------------------------------------------------------------------ keyboard shortcuts
const SHORTCUTS = [
  [["Ctrl", "Z"], "Undo the last change to the brief, questions or replies"],
  [["Ctrl", "Shift", "Z"], "Redo"],
  [["Ctrl", "Enter"], "Analyse the request (in the message box)"],
  [["/"], "Search the current view"],
  [["G", "then A, B, Q, R, H or I"], "Go to Analysis, Brief, Questions, Replies, History or the request"],
  [["E"], "Show or hide the evidence panel (narrow screens)"],
  [["P"], "Present the brief to the client"],
  [["Alt", "↑ / ↓"], "Move the focused brief entry or question"],
  [["?"], "Show these shortcuts"],
];
function showShortcuts() {
  openDialog({
    wide: true,
    build: (close, titleId) => [
      h("h2", { id: titleId }, "Keyboard shortcuts"),
      h("p", { class: "hint" }, "Single-key shortcuts work when you are not typing in a field."),
      h("dl", { class: "shortcut-list" }, SHORTCUTS.map(([keys, text]) => [h("dt", null, keys.map((k) => (k.length > 6 ? h("span", { class: "meta" }, k) : h("kbd", null, k)))), h("dd", null, text)])),
      h("div", { class: "actions" }, h("button", { type: "button", class: "btn btn-primary", onclick: () => close(true) }, "Done")),
    ],
  });
}

let gPending = 0;
function onKeydown(e) {
  if (dialogOpen() || isPresenting()) return;
  const t = e.target;
  const typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
  const mod = e.ctrlKey || e.metaKey;
  if (mod && e.key === "Enter" && t === textarea) { e.preventDefault(); analyse(); return; }
  if (mod && !typing && (e.key === "z" || e.key === "Z")) { e.preventDefault(); if (e.shiftKey) doRedo(); else doUndo(); return; }
  if (mod && !typing && e.key === "y") { e.preventDefault(); doRedo(); return; }
  if (e.key === "Escape" && railRestore) { e.preventDefault(); closeRail(); return; }
  if (railRestore && e.key === "Tab") { trapTab(e, $("#evidence-rail")); return; }
  if (typing || mod || e.altKey) return;
  if (gPending && Date.now() - gPending < 1200) {
    const map = { a: "analysis", b: "brief", q: "questions", r: "reply", h: "history", i: "intake" };
    gPending = 0;
    if (map[e.key]) { e.preventDefault(); setView(map[e.key], { focusHeading: true }); }
    return;
  }
  if (e.key === "g") { gPending = Date.now(); return; }
  if (e.key === "?") { e.preventDefault(); showShortcuts(); }
  else if (e.key === "/" && state.analysis) {
    e.preventDefault();
    if (state.view === "brief") focusBriefSearch();
    else { setView("analysis"); $("#register-search")?.focus(); }
  } else if (e.key === "p" && state.analysis) { e.preventDefault(); openPresentation(); }
  else if (e.key === "e" && state.analysis && narrow.matches) { e.preventDefault(); if (railRestore) closeRail(); else openRail(); }
}

// ------------------------------------------------------------------ boot
async function boot() {
  installResilience();
  state.yourName = readYourName();
  const afterLoad = () => {
    textarea.value = state.text;
    $("#request-from").value = state.requestFrom || "";
    updateCounter();
    showError("");
    closeRail(false);
    resetBriefUi(); resetQuestionsUi(); resetReplyUi();
    if (state.analysis) seedHistory(state.brief);
    setView(state.analysis ? (VIEWS.includes(state.view) && state.view !== "intake" ? state.view : "analysis") : "intake", { focusHeading: true });
  };
  initDraftRecovery({ onRestore: afterLoad });
  $("#btn-projects").addEventListener("click", () => openProjects({ onOpen: afterLoad, onNew: newAnalysis }));
  document.addEventListener("input", touch, true);
  document.addEventListener("change", touch, true);
  document.addEventListener("keydown", onKeydown);
  textarea.addEventListener("input", () => { updateCounter(); showError(""); });
  $("#input-form").addEventListener("submit", analyse);
  $("#btn-clear").addEventListener("click", () => { textarea.value = ""; updateCounter(); showError(""); textarea.focus(); });
  $("#new-analysis").addEventListener("click", newAnalysis);
  $("#btn-back").addEventListener("click", () => setView("analysis", { focusHeading: true }));
  $("#toggle-highlights").addEventListener("change", (e) => { state.showAll = e.target.checked; renderSource(); });
  $("#sample-select").addEventListener("change", (e) => {
    const sample = state.samples.find((s) => s.id === e.target.value);
    if (!sample) return;
    textarea.value = sample.text;
    updateCounter();
    showError("");
    if (state.view !== "intake") setView("intake");
    textarea.focus();
  });
  const fileInput = $("#file-input");
  $("#btn-upload").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => loadFile(fileInput.files[0]));
  const zone = $("#dropzone");
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("dragging"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("dragging"));
  zone.addEventListener("drop", (e) => { e.preventDefault(); zone.classList.remove("dragging"); loadFile(e.dataTransfer.files[0]); });

  $$("[data-view-link]").forEach((b) => b.addEventListener("click", () => { closeRail(false); setView(b.dataset.viewLink, { focusHeading: true }); }));
  $("#btn-undo").addEventListener("click", doUndo);
  $("#btn-redo").addEventListener("click", doRedo);
  $("#btn-present").addEventListener("click", () => openPresentation());
  $("#btn-shortcuts").addEventListener("click", showShortcuts);
  $("#btn-evidence").addEventListener("click", () => (railRestore ? closeRail() : openRail()));
  $("#btn-rail-close").addEventListener("click", () => closeRail());
  bindMenu($("#btn-export"), $("#export-menu"));
  $("#btn-copy-brief").addEventListener("click", () => runExport("md", null, "copy"));
  $("#btn-download-md").addEventListener("click", () => runExport("md", null, "download"));
  $("#btn-download-txt").addEventListener("click", () => runExport("txt", null, "download"));
  $("#btn-download-pdf").addEventListener("click", () => runExport("pdf", null, "download"));
  $("#btn-download-docx").addEventListener("click", () => runExport("docx", null, "download"));
  $("#btn-print").addEventListener("click", () => printBrief());

  updateCounter();
  paintChrome();
  await loadConfig();
}

boot();

