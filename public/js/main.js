import "./enhance.js";
// BriefReady front end: boot, paste/analyse flow, tabs, and rendering orchestration.
import { $, h, icon, badge, fmt, toast } from "./dom.js";
import { api } from "./api.js";
import { installResilience } from "./resilience.js";
import { state, resetSession, counts } from "./state.js";
import {
  CONSENT_KEY, DRAFT_KEY, applyDraft, browserStorage, buildSnapshot, clearDraft, isStale, newSessionId,
  readConsent, readDraft, savedAtMs, setConsent, writeDraft,
} from "./draft.js";
import { renderSource, renderInspector, markSelected } from "./source.js";
import { renderAnalysis, renderTensions, renderQuestions } from "./views.js";
import { renderBrief, renderChecklist } from "./brief.js";
import { renderReply, renderChangelog } from "./reply.js";

const TABS = [
  { id: "analysis", label: "Analysis", count: () => state.analysis.items.length, render: renderAnalysis },
  { id: "tensions", label: "Tensions", count: () => (state.analysis.tensions || []).length, render: renderTensions },
  { id: "questions", label: "Questions", count: () => state.questions.length, render: renderQuestions },
  { id: "brief", label: "Brief", render: renderBrief },
  { id: "checklist", label: "Checklist", count: () => state.checklist.length, render: renderChecklist },
  { id: "reply", label: "Client reply", render: renderReply },
  { id: "log", label: "Change log", count: () => state.changelog.length, render: renderChangelog },
];

const textarea = $("#request-text");
const counter = $("#char-count");

// ------------------------------------------------------ local draft recovery
const storage = browserStorage();
const DRAFT_SAVE_DELAY = 700;
let draftConsent = false;
let draftAvailable = false;
let lastDraftSavedAt = 0;
let draftSaveTimer = null;
let draftConflict = false;
let draftWarned = false;
let pendingDraft = null;
let workTouchedAt = 0;

state.draftSessionId = newSessionId();

const whenText = (ms) => {
  if (!ms) return "just now";
  try {
    return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(ms));
  } catch {
    return new Date(ms).toLocaleString();
  }
};

function setDraftStatus(message, kind) {
  const el = $("#draft-status");
  if (!el) return;
  el.textContent = message;
  el.className = "hint" + (kind ? " draft-" + kind : "");
}

function syncDraftControls() {
  const box = $("#draft-consent");
  if (!box) return;
  box.checked = draftConsent;
  box.disabled = !draftAvailable;
  $("#btn-draft-clear").disabled = !draftAvailable;
  $("#draft-help").textContent = draftAvailable
    ? "Off by default. When on, the request, brief and answers are saved in this browser’s local storage so you can recover them after a refresh or accidental tab close. They are never sent to a BriefReady server. Local storage is not encrypted."
    : "This browser is blocking local storage, so draft recovery cannot be used. Your work still stays in this tab until you close it.";
  $("#input-hint").textContent = draftConsent
    ? "Your draft is saved in this browser only. It is not sent to a server and is not encrypted — clear it at any time below."
    : "Nothing you paste is stored on the server. Your analysis lives in this browser tab only; draft recovery is off.";
}

function scheduleDraftSave() {
  if (!draftConsent || !draftAvailable || draftConflict) return;
  clearTimeout(draftSaveTimer);
  draftSaveTimer = setTimeout(saveDraftNow, DRAFT_SAVE_DELAY);
}

function warnDraft(message) {
  setDraftStatus(message, "warn");
  if (!draftWarned) {
    draftWarned = true;
    toast(message, "error");
  }
}

function saveDraftNow() {
  clearTimeout(draftSaveTimer);
  if (!draftConsent || !draftAvailable || draftConflict) return;
  if (!state.text.trim() && !state.analysis) return; // nothing worth recovering yet
  const result = writeDraft(buildSnapshot(state), { storage, expectedSavedAtMs: lastDraftSavedAt });
  if (result.ok) {
    lastDraftSavedAt = result.savedAtMs;
    state.draftSavedAtMs = result.savedAtMs;
    draftWarned = false;
    setDraftStatus(`On — saved in this browser at ${whenText(result.savedAtMs)}. Not encrypted; never sent to a server.`);
    return;
  }
  if (result.reason === "conflict") {
    draftConflict = true;
    warnDraft("Another tab saved a newer draft, so this tab stopped saving to avoid overwriting it.");
    showDraftRecovery(); // let the user restore the newer draft, or discard it to keep saving this tab
  } else if (result.reason === "quota" || result.reason === "too_large") {
    warnDraft("Could not save the draft: browser storage is full or the draft is too large. Your work is still in this tab; clear the saved draft or free some storage.");
  } else if (result.reason === "unavailable") {
    draftAvailable = false;
    syncDraftControls();
    warnDraft("Browser storage became unavailable, so nothing is being saved.");
  } else if (result.reason === "no_consent") {
    draftConsent = false;
    syncDraftControls();
    setDraftStatus("Draft recovery was turned off in another tab, so this tab stopped saving.", "warn");
  }
}

function flushDraftSave() {
  if (draftConsent && draftAvailable && !draftConflict) saveDraftNow();
}

function hideDraftRecovery() {
  const panel = $("#draft-recovery");
  if (panel) panel.hidden = true;
  pendingDraft = null;
}

function showDraftRecovery() {
  if (!draftConsent || !draftAvailable) return;
  const found = readDraft(storage);
  if (found.status === "unavailable") {
    draftAvailable = false;
    syncDraftControls();
    return;
  }
  if (found.status === "none") {
    hideDraftRecovery();
    return;
  }
  const panel = $("#draft-recovery");
  const title = $("#draft-recovery-title");
  const meta = $("#draft-recovery-meta");
  const restore = $("#btn-draft-restore");
  const discard = $("#btn-draft-discard");
  panel.hidden = false;
  if (found.status === "corrupt") {
    pendingDraft = null;
    title.textContent = "Saved draft could not be read";
    meta.textContent = "The stored draft is unreadable or from an unsupported version. You can clear it; the work currently open in this tab is not affected.";
    restore.hidden = true;
    discard.textContent = "Clear unreadable draft";
    return;
  }
  pendingDraft = found;
  const older = state.analysis && isStale(found.draft, workTouchedAt, 1000);
  title.textContent = draftConflict ? "A newer draft was saved in another tab" : "Recover your last draft?";
  meta.textContent = `Last saved ${whenText(found.savedAtMs)}. Stored only in this browser, never on a BriefReady server.` +
    (older ? " This draft is older than the work open in this tab." : "") +
    (draftConflict
      ? " Restore it to continue from that version, or discard it to keep saving the work in this tab."
      : " Restoring replaces anything currently open in this tab.");
  restore.hidden = false;
  discard.textContent = "Discard draft";
}

function restoreSavedDraft() {
  if (!pendingDraft) return;
  const draft = pendingDraft.draft;
  const older = state.analysis && isStale(draft, workTouchedAt, 1000);
  const question = older
    ? "This saved draft is older than the work open in this tab. Restore it and replace the current work?"
    : "Restore the saved draft? It replaces anything currently open in this tab.";
  if (state.analysis && !window.confirm(question)) return;
  if (!applyDraft(state, draft)) {
    showDraftRecovery();
    toast("That draft could not be restored because it is unreadable.", "error");
    return;
  }
  lastDraftSavedAt = savedAtMs(draft);
  state.draftSavedAtMs = lastDraftSavedAt;
  draftConflict = false;
  draftWarned = false;
  pendingDraft = null;
  hideDraftRecovery();
  textarea.value = state.text;
  updateCounter();
  showError("");
  if (state.analysis) showWorkspace();
  else showInput();
  setDraftStatus(`On — restored a draft saved ${whenText(lastDraftSavedAt)}. Not encrypted; never sent to a server.`);
  toast("Draft restored from this browser");
}

function discardSavedDraft() {
  const result = clearDraft(storage);
  lastDraftSavedAt = 0;
  state.draftSavedAtMs = 0;
  draftConflict = false;
  draftWarned = false;
  hideDraftRecovery();
  if (result.ok) {
    setDraftStatus("Saved draft discarded from this browser.");
    toast("Saved draft discarded");
    scheduleDraftSave(); // work open in this tab (if any) is saved again
  } else {
    warnDraft("The browser did not allow the saved draft to be cleared.");
  }
}

function clearSavedDraft() {
  const result = clearDraft(storage);
  lastDraftSavedAt = 0;
  state.draftSavedAtMs = 0;
  draftConflict = false;
  draftWarned = false;
  hideDraftRecovery();
  if (result.ok) {
    setDraftStatus("Saved draft cleared from this browser. New edits will be saved again while recovery is on.");
    toast("Saved draft cleared");
  } else {
    warnDraft("The browser did not allow the saved draft to be cleared.");
  }
}

function toggleDraftConsent(event) {
  const enable = event.target.checked;
  if (enable) {
    const result = setConsent(true, storage);
    if (!result.ok) {
      event.target.checked = false;
      draftAvailable = false;
      syncDraftControls();
      warnDraft("Browser storage is unavailable, so draft recovery could not be enabled.");
      return;
    }
    draftConsent = true;
    workTouchedAt = Date.now();
    syncDraftControls();
    setDraftStatus("On — your work is saved in this browser only. Not encrypted; never sent to a server.");
    scheduleDraftSave();
    showDraftRecovery();
    return;
  }
  if (!window.confirm("Turn off draft recovery and delete the saved draft from this browser?")) {
    event.target.checked = true;
    return;
  }
  clearTimeout(draftSaveTimer);
  const result = setConsent(false, storage);
  draftConsent = false;
  lastDraftSavedAt = 0;
  state.draftSavedAtMs = 0;
  draftConflict = false;
  pendingDraft = null;
  hideDraftRecovery();
  syncDraftControls();
  if (result.ok) setDraftStatus("Off — nothing is saved. Your current work remains in this tab until you close it.");
  else warnDraft("Draft recovery is off for this tab, but the browser did not allow the saved draft to be deleted.");
}

// Keep this tab in step when another tab changes consent or clears the draft.
function onStorageChange(event) {
  if (event.storageArea && event.storageArea !== storage) return;
  if (event.key === CONSENT_KEY || event.key === null) {
    const consent = readConsent(storage);
    if (consent.enabled === draftConsent) return;
    draftConsent = consent.enabled;
    clearTimeout(draftSaveTimer);
    if (!draftConsent) {
      lastDraftSavedAt = 0;
      draftConflict = false;
      hideDraftRecovery();
      setDraftStatus("Draft recovery was turned off in another tab, so this tab stopped saving.", "warn");
    } else {
      setDraftStatus("Draft recovery was turned on in another tab. Your work is saved in this browser only.");
      scheduleDraftSave();
    }
    syncDraftControls();
  } else if (event.key === DRAFT_KEY && event.newValue === null && draftConsent) {
    // The draft was cleared elsewhere: respect that and save again only after the next edit here.
    clearTimeout(draftSaveTimer);
    lastDraftSavedAt = 0;
    draftConflict = false;
    hideDraftRecovery();
  }
}

function initDraftRecovery() {
  const consent = readConsent(storage);
  draftAvailable = consent.available;
  draftConsent = consent.enabled;
  if (draftAvailable && draftConsent) {
    const found = readDraft(storage);
    if (found.status === "ok") lastDraftSavedAt = found.savedAtMs;
    else if (found.status === "unavailable") draftAvailable = false;
  }
  syncDraftControls();
  if (!draftAvailable) {
    setDraftStatus("Browser storage is unavailable; draft recovery is off. Your work stays in this tab only.", "warn");
  } else if (draftConsent) {
    setDraftStatus("On — saved in this browser only. Not encrypted; never sent to a server.");
    showDraftRecovery();
  }
}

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

function showInput() {
  $("#workspace").hidden = true;
  $("#input-view").hidden = false;
  let back = $("#btn-back");
  if (state.analysis && !back) {
    back = h("button", { type: "button", class: "btn btn-secondary", id: "btn-back", onclick: showWorkspace }, "Back to analysis");
    $(".actions", $("#input-form")).append(back);
  } else if (!state.analysis && back) back.remove();
  textarea.focus();
}

function showWorkspace() {
  $("#workspace").hidden = false;
  renderAll();
  $("#workspace").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ------------------------------------------------------------ rendering
function renderStatus() {
  const a = state.analysis;
  const c = counts();
  const mode = $("#mode-badge");
  mode.replaceChildren(icon("shield"), a.mode_label);
  mode.className = "badge badge-mode" + (a.mode === "rules_fallback" ? " fallback" : "");
  const vc = $("#verify-counter");
  vc.className = "verify-counter" + (c.verified === c.quoted ? "" : " bad");
  vc.replaceChildren(icon("check-circle"), `${c.verified}/${c.quoted} quotes verified`);
  $("#count-chips").replaceChildren(badge("confirmed", `${c.confirmed} Confirmed`), badge("unclear", `${c.unclear} Unclear`), badge("missing", `${c.missing} Missing`));
  const go = (f, target) => () => { if (f) { state.filter = f; renderAll(); } $(target).scrollIntoView({ behavior: "smooth", block: "start" }); };
  const stat = (cls, ic, n, label, sub, onclick) => h("button", { type: "button", class: "stat " + cls, onclick }, h("span", { class: "stat-ic" }, icon(ic)), h("div", null, h("span", { class: "stat-label" }, label), " ", h("strong", null, String(n)), " ", h("small", null, sub), h("span", { class: "sr-only" }, ". Show details")));
  $("#stats-strip").replaceChildren(
    stat("s-green", "check-circle", c.confirmed, "Confirmed", "Directly stated", go("confirmed", "#sec-register")),
    stat("s-amber", "alert", c.unclear, "Unclear", "Mentioned, undefined", go("unclear", "#sec-register")),
    stat("s-red", "alert", c.missing, "Missing", "No statement found", go("missing", "#sec-register")),
    stat("s-slate", "alert", (a.tensions || []).length, "Conflicts", "Worth discussing", go(null, "#sec-tensions")));
  let note = a.mode_note;
  if (a.privacy && (a.privacy.emails_detected || a.privacy.phones_detected)) {
    note += ` Contact details detected (${a.privacy.emails_detected} email, ${a.privacy.phones_detected} phone) would be masked before any AI call.`;
  }
  $("#mode-note").textContent = note;
  const warnings = $("#warnings");
  warnings.replaceChildren(...(a.warnings || []).map((w) => h("p", { class: "warning" }, "⚠ " + w)));
}

function renderTabs() {
  const list = $("#tablist");
  list.replaceChildren(
    ...TABS.map((t) => {
      const n = t.count ? t.count() : null;
      return h("button", {
        type: "button", role: "tab", class: "tab", id: "tab-" + t.id, "aria-controls": "panel-" + t.id,
        "aria-selected": String(state.activeTab === t.id), tabindex: state.activeTab === t.id ? "0" : "-1",
        onclick: () => { state.activeTab = t.id; renderAll(); },
        onkeydown: (e) => {
          const i = TABS.findIndex((x) => x.id === state.activeTab);
          const next = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 : null;
          if (next == null) return;
          e.preventDefault();
          state.activeTab = TABS[(next + TABS.length) % TABS.length].id;
          renderAll();
          $("#tab-" + state.activeTab).focus();
        },
      }, t.label, n != null ? h("span", { class: "count" }, String(n)) : null);
    }),
  );
}

function renderSections() {
  const fill = (sel, node) => $(sel).replaceChildren(node);
  const t = (state.analysis.tensions || []).length;
  $("#sec-tensions").hidden = !t;
  fill("#sec-register", renderAnalysis());
  if (t) fill("#tensions-body", renderTensions());
  fill("#brief-body", renderBrief()); fill("#checklist-body", renderChecklist());
  fill("#questions-body", renderQuestions());
  fill("#reply-body", renderReply()); fill("#log-body", renderChangelog());
}

function renderPanel() {
  const tab = TABS.find((t) => t.id === state.activeTab);
  const panel = h("div", { class: "tab-panel", role: "tabpanel", id: "panel-" + tab.id, "aria-labelledby": "tab-" + tab.id, tabindex: "-1" }, tab.render());
  $("#panels").replaceChildren(panel);
}

function renderAll(detail) {
  if (!state.analysis) return;
  const activeId = document.activeElement && document.activeElement.id;
  renderStatus();
  renderSections();
  renderSource();
  renderInspector();
  markSelected();
  $("#toggle-highlights").checked = state.showAll;
  const focusSel = detail && (detail.focusSelector || detail.focusLast);
  const target = focusSel ? document.querySelector(focusSel) : activeId ? document.getElementById(activeId) : null;
  if (target) target.focus();
  if (draftConsent) scheduleDraftSave();
}

window.addEventListener("br:render", (e) => renderAll(e.detail));

// ------------------------------------------------------- analyse workflow
function startSession(text, result) {
  resetSession();
  state.text = text;
  state.analysis = result;
  state.brief = result.brief;
  state.checklist = result.checklist;
  state.questions = result.questions.map((q) => ({ ...q }));
  state.deferred = result.deferred_questions || [];
  workTouchedAt = Date.now();
  showWorkspace();
  $("#source-title").setAttribute("tabindex", "-1");
  $("#source-title").focus({ preventScroll: true });
}

async function analyse(event) {
  event.preventDefault();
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
  if (state.analysis && !window.confirm("Analyse again? This replaces the current analysis, brief edits, answers and change log.")) return;
  const label = $(".btn-label", button);
  button.disabled = true;
  $("#input-form").setAttribute("aria-busy", "true");
  label.textContent = "Analysing…";
  button.prepend(h("span", { class: "spinner", "aria-hidden": "true" }));
  try {
    const useAi = Boolean($("#use-ai").checked) && !$("#ai-option").hidden;
    const now = new Date();
    // The user's local date: relative dates ("tomorrow", "next Friday") are explained against it, never guessed.
    const referenceDate = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    const result = await api("/api/analyze", { text, use_ai: useAi, reference_date: referenceDate }, { timeoutMs: useAi ? 90000 : 30000 });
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

function newAnalysis() {
  if (state.analysis && !window.confirm("Start a new analysis? Your current brief, questions and change log will be cleared, and any saved local draft will be removed.")) return;
  if (draftConsent) clearDraft(storage);
  lastDraftSavedAt = 0;
  draftConflict = false;
  draftWarned = false;
  hideDraftRecovery();
  resetSession();
  textarea.value = "";
  updateCounter();
  showError("");
  $("#sample-select").value = "";
  showInput();
  if (draftConsent) setDraftStatus("On — nothing saved yet. Your next draft will be stored in this browser only.");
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

async function boot() {
  installResilience();
  initDraftRecovery();
  $("#draft-consent").addEventListener("change", toggleDraftConsent);
  $("#btn-draft-clear").addEventListener("click", clearSavedDraft);
  $("#btn-draft-restore").addEventListener("click", restoreSavedDraft);
  $("#btn-draft-discard").addEventListener("click", discardSavedDraft);
  window.addEventListener("storage", onStorageChange);
  document.addEventListener("input", () => { workTouchedAt = Date.now(); scheduleDraftSave(); }, true);
  document.addEventListener("change", () => { workTouchedAt = Date.now(); scheduleDraftSave(); }, true);
  window.addEventListener("pagehide", flushDraftSave);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flushDraftSave(); });
  textarea.addEventListener("input", () => { updateCounter(); showError(""); });
  $("#input-form").addEventListener("submit", analyse);
  $("#btn-clear").addEventListener("click", () => { textarea.value = ""; updateCounter(); showError(""); textarea.focus(); });
  $("#new-analysis").addEventListener("click", newAnalysis);
  $("#btn-edit-request").addEventListener("click", showInput);
  $("#toggle-highlights").addEventListener("change", (e) => { state.showAll = e.target.checked; renderSource(); });
  $("#sample-select").addEventListener("change", (e) => {
    const sample = state.samples.find((s) => s.id === e.target.value);
    if (!sample) return;
    textarea.value = sample.text;
    updateCounter();
    showError("");
    if (state.analysis) showInput();
    textarea.focus();
  });
  updateCounter();
  await loadConfig();
}

boot();

const NAV = { analysis: "#workspace", brief: "#sec-brief", questions: "#sec-questions", reply: "#sec-reply" };
document.querySelectorAll("[data-nav]").forEach((b) => b.addEventListener("click", () => {
  if ($("#workspace").hidden) { $("#request-text").focus(); return; }
  $(NAV[b.dataset.nav]).scrollIntoView({ behavior: "smooth", block: "start" });
}));
