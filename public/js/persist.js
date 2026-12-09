// Opt-in local draft recovery: the consent switch, autosave, the visible save status, recovery after a reload
// and conflicts between tabs. Storage logic lives in draft.js; this module is the interface around it.
// Nothing here is sent over the network, and nothing is written before the user turns recovery on.
import { $, toast, timeText } from "./dom.js";
import { state } from "./state.js";
import { confirmDialog } from "./ui.js";
import {
  CONSENT_KEY, DRAFT_KEY, applyDraft, browserStorage, buildSnapshot, clearDraft, isStale, newSessionId,
  readConsent, readDraft, savedAtMs, setConsent, writeDraft,
} from "./draft.js";
import { PROJECT_VERSION, clearAllProjects, saveProject } from "./projects.js";
import { projectName } from "./export.js";

const storage = browserStorage();
const SAVE_DELAY = 700;    // after the last change
const MAX_WAIT = 5000;     // during continuous typing, save at least this often
let consent = false;
let available = false;
let lastSavedAt = 0;
let savedHere = 0; // last save made by this tab, shown in the header
let timer = null;
let firstPendingAt = 0;
let conflict = false;
let warned = false;
let pendingDraft = null;
let touchedAt = 0;
let onRestored = () => {};

state.draftSessionId = newSessionId();

export const draftEnabled = () => consent && available;

// ------------------------------------------------------------------ visible status
function setStatus(message, kind) {
  const el = $("#draft-status");
  if (el) {
    el.textContent = message;
    el.className = "hint draft-status" + (kind ? " draft-" + kind : "");
  }
}

// The always-visible indicator in the header says whether work is being kept, and where.
function setIndicator(kind, text) {
  const box = $("#save-state");
  if (!box) return;
  box.dataset.state = kind;
  $("#save-state-text").textContent = text;
  box.title = kind === "off" ? "Draft recovery is off: your work lives in this tab only." : "Saved in this browser’s local storage. Not encrypted; never sent to a server.";
}

function paintIndicator() {
  if (!available) return setIndicator("warn", "Storage blocked — this tab only");
  if (!consent) return setIndicator("off", "Not saved — this tab only");
  if (conflict) return setIndicator("warn", "Saving paused — newer draft elsewhere");
  if (savedHere && lastSavedAt) return setIndicator("ok", "Saved locally · " + timeText(savedHere));
  return setIndicator("ok", "Local saving on");
}

function syncControls() {
  const box = $("#draft-consent");
  if (!box) return;
  box.checked = consent;
  box.disabled = !available;
  $("#btn-draft-clear").disabled = !available;
  $("#draft-help").textContent = available
    ? "Off by default. When on, the request, brief and answers are saved in this browser’s local storage so you can recover them after a refresh or accidental tab close. They are never sent to a BriefReady server. Local storage is not encrypted."
    : "This browser is blocking local storage, so draft recovery cannot be used. Your work still stays in this tab until you close it.";
  $("#input-hint").textContent = consent
    ? "Your draft is saved in this browser only. It is not sent to a server and is not encrypted — clear it at any time."
    : "Nothing you paste is stored on the server. Your analysis lives in this browser tab only; draft recovery is off.";
  paintIndicator();
}

function warn(message) {
  setStatus(message, "warn");
  paintIndicator();
  if (!warned) {
    warned = true;
    toast(message, "error");
  }
}

// ------------------------------------------------------------------ saving
export function touch() {
  touchedAt = Date.now();
  scheduleSave();
}

export function scheduleSave() {
  if (!consent || !available || conflict) return;
  const now = Date.now();
  if (!timer) firstPendingAt = now;
  clearTimeout(timer);
  const wait = Math.max(0, Math.min(SAVE_DELAY, MAX_WAIT - (now - firstPendingAt)));
  timer = setTimeout(saveNow, wait);
}

// The current work, as a project in the local library (see projects.js). Only once there is an analysis.
export function saveProjectNow(snapshot = buildSnapshot(state)) {
  if (!consent || !available || !state.projectId || !state.analysis) return { ok: false, reason: "off" };
  const entries = state.brief ? state.brief.sections.flatMap((s) => s.items) : [];
  const now = Date.now();
  const result = saveProject({
    version: PROJECT_VERSION, id: state.projectId, name: projectName(), createdAtMs: state.projectCreatedAtMs || now, updatedAtMs: now, snapshot,
  }, { storage, summary: {
    client: state.requestFrom || "", entries: entries.length, replies: state.replies.length,
    signedOff: entries.filter((b) => (b.acks || []).some((a) => !a.revokedAt && a.textAtAck === b.text)).length,
  } });
  if (!result.ok && (result.reason === "quota" || result.reason === "too_large")) {
    warn("Could not save this project: browser storage is full or the project is too large. Delete old projects to free space.");
  }
  return result;
}

export function saveNow() {
  clearTimeout(timer);
  timer = null;
  if (!consent || !available || conflict) return;
  if (!state.text.trim() && !state.analysis) return; // nothing worth recovering yet
  const snapshot = buildSnapshot(state);
  const result = writeDraft(snapshot, { storage, expectedSavedAtMs: lastSavedAt });
  if (result.ok) saveProjectNow(snapshot);
  if (result.ok) {
    lastSavedAt = savedHere = result.savedAtMs;
    state.draftSavedAtMs = result.savedAtMs;
    warned = false;
    setStatus(`On — saved in this browser at ${timeText(result.savedAtMs, true)}. Not encrypted; never sent to a server.`);
    paintIndicator();
    return;
  }
  if (result.reason === "conflict") {
    conflict = true;
    warn("Another tab saved a newer draft, so this tab stopped saving to avoid overwriting it.");
    showRecovery(); // let the user restore the newer draft, or discard it to keep saving this tab
  } else if (result.reason === "quota" || result.reason === "too_large") {
    warn("Could not save the draft: browser storage is full or the draft is too large. Your work is still in this tab; clear the saved draft or free some storage.");
  } else if (result.reason === "unavailable") {
    available = false;
    syncControls();
    warn("Browser storage became unavailable, so nothing is being saved.");
  } else if (result.reason === "no_consent") {
    consent = false;
    syncControls();
    setStatus("Draft recovery was turned off in another tab, so this tab stopped saving.", "warn");
  }
}

export function flushSave() {
  if (consent && available && !conflict && timer) saveNow();
}

// ------------------------------------------------------------------ recovery banner
export function hideRecovery() {
  const panel = $("#draft-recovery");
  if (panel) panel.hidden = true;
  pendingDraft = null;
}

function showRecovery() {
  if (!consent || !available) return;
  const found = readDraft(storage);
  if (found.status === "unavailable") {
    available = false;
    syncControls();
    return;
  }
  if (found.status === "none") {
    hideRecovery();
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
  const d = found.draft;
  const older = state.analysis && isStale(d, touchedAt, 1000);
  const what = d.analysis
    ? `an analysis with ${d.brief ? d.brief.sections.reduce((n, s) => n + s.items.length, 0) : 0} brief entries${d.replies.length ? ` and ${d.replies.length} client ${d.replies.length === 1 ? "reply" : "replies"}` : ""}`
    : "an unanalysed request";
  title.textContent = conflict ? "A newer draft was saved in another tab" : "Recover your last draft?";
  meta.textContent = `Last saved ${timeText(found.savedAtMs, true)}: ${what}. Stored only in this browser, never on a BriefReady server.` +
    (older ? " This draft is older than the work open in this tab." : "") +
    (conflict
      ? " Restore it to continue from that version, or discard it to keep saving the work in this tab."
      : " Restoring replaces anything currently open in this tab.");
  restore.hidden = false;
  discard.textContent = "Discard draft";
}

async function restoreSaved() {
  if (!pendingDraft) return;
  const draft = pendingDraft.draft;
  const older = state.analysis && isStale(draft, touchedAt, 1000);
  if (state.analysis) {
    const ok = await confirmDialog({
      title: older ? "Restore an older draft?" : "Restore the saved draft?",
      body: older ? "This saved draft is older than the work open in this tab. Restoring replaces the current work." : "Restoring replaces anything currently open in this tab.",
      confirm: "Restore draft", danger: older,
    });
    if (!ok) return;
  }
  if (!applyDraft(state, draft)) {
    showRecovery();
    toast("That draft could not be restored because it is unreadable.", "error");
    return;
  }
  lastSavedAt = savedHere = savedAtMs(draft);
  state.draftSavedAtMs = lastSavedAt;
  conflict = false;
  warned = false;
  pendingDraft = null;
  hideRecovery();
  setStatus(`On — restored a draft saved ${timeText(lastSavedAt, true)}. Not encrypted; never sent to a server.`);
  paintIndicator();
  onRestored();
  toast("Draft restored from this browser");
}

function discardSaved() {
  const result = clearDraft(storage);
  lastSavedAt = 0;
  state.draftSavedAtMs = 0;
  conflict = false;
  warned = false;
  hideRecovery();
  if (result.ok) {
    setStatus("Saved draft discarded from this browser.");
    toast("Saved draft discarded");
    scheduleSave(); // work open in this tab (if any) is saved again
  } else {
    warn("The browser did not allow the saved draft to be cleared.");
  }
  paintIndicator();
}

function clearSaved() {
  const result = clearDraft(storage);
  lastSavedAt = 0;
  state.draftSavedAtMs = 0;
  conflict = false;
  warned = false;
  hideRecovery();
  if (result.ok) {
    setStatus("Saved draft cleared from this browser. New edits will be saved again while recovery is on.");
    toast("Saved draft cleared");
  } else {
    warn("The browser did not allow the saved draft to be cleared.");
  }
  paintIndicator();
}

// Called by "New analysis": the old draft goes with the old work.
export function forgetDraft() {
  if (consent) clearDraft(storage);
  lastSavedAt = 0;
  conflict = false;
  warned = false;
  hideRecovery();
  if (consent) setStatus("On — nothing saved yet. Your next draft will be stored in this browser only.");
  paintIndicator();
}

async function toggleConsent(event) {
  const box = event.target;
  const enable = box.checked;
  if (enable) {
    const result = setConsent(true, storage);
    if (!result.ok) {
      box.checked = false;
      available = false;
      syncControls();
      warn("Browser storage is unavailable, so draft recovery could not be enabled.");
      return;
    }
    consent = true;
    touchedAt = Date.now();
    syncControls();
    setStatus("On — your work is saved in this browser only. Not encrypted; never sent to a server.");
    scheduleSave();
    showRecovery();
    return;
  }
  box.checked = true; // stays on until the user confirms
  const ok = await confirmDialog({
    title: "Turn off saving in this browser?",
    body: "The saved draft and every saved project are deleted from this browser. Your current work stays open in this tab until you close it.",
    confirm: "Turn off and delete", danger: true,
  });
  if (!ok) return;
  box.checked = false;
  clearTimeout(timer);
  timer = null;
  const result = setConsent(false, storage);
  clearAllProjects(storage);
  consent = false;
  lastSavedAt = 0;
  state.draftSavedAtMs = 0;
  conflict = false;
  pendingDraft = null;
  hideRecovery();
  syncControls();
  if (result.ok) setStatus("Off — nothing is saved. Your current work remains in this tab until you close it.");
  else warn("Draft recovery is off for this tab, but the browser did not allow the saved draft to be deleted.");
}

// Keep this tab in step when another tab changes consent or clears the draft.
function onStorageChange(event) {
  if (event.storageArea && event.storageArea !== storage) return;
  if (event.key === CONSENT_KEY || event.key === null) {
    const now = readConsent(storage);
    if (now.enabled === consent) return;
    consent = now.enabled;
    clearTimeout(timer);
    timer = null;
    if (!consent) {
      lastSavedAt = 0;
      conflict = false;
      hideRecovery();
      setStatus("Draft recovery was turned off in another tab, so this tab stopped saving.", "warn");
    } else {
      setStatus("Draft recovery was turned on in another tab. Your work is saved in this browser only.");
      scheduleSave();
    }
    syncControls();
  } else if (event.key === DRAFT_KEY && event.newValue === null && consent) {
    // The draft was cleared elsewhere: respect that and save again only after the next edit here.
    clearTimeout(timer);
    timer = null;
    lastSavedAt = 0;
    conflict = false;
    hideRecovery();
    paintIndicator();
  }
}

export function initDraftRecovery({ onRestore }) {
  onRestored = onRestore || onRestored;
  const c = readConsent(storage);
  available = c.available;
  consent = c.enabled;
  if (available && consent) {
    const found = readDraft(storage);
    if (found.status === "ok") lastSavedAt = found.savedAtMs;
    else if (found.status === "unavailable") available = false;
  }
  syncControls();
  if (!available) {
    setStatus("Browser storage is unavailable; draft recovery is off. Your work stays in this tab only.", "warn");
  } else if (consent) {
    setStatus("On — saved in this browser only. Not encrypted; never sent to a server.");
    showRecovery();
  }
  $("#draft-consent").addEventListener("change", toggleConsent);
  $("#btn-draft-clear").addEventListener("click", clearSaved);
  $("#btn-draft-restore").addEventListener("click", restoreSaved);
  $("#btn-draft-discard").addEventListener("click", discardSaved);
  window.addEventListener("storage", onStorageChange);
  window.addEventListener("pagehide", flushSave);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flushSave(); });
}

// Before switching to another project or starting a new one, store the current one straight away.
export function flushProject() {
  clearTimeout(timer);
  timer = null;
  if (consent && available && !conflict && state.analysis) saveNow();
}
