// Session state. Nothing here is persisted: it lives in memory for this tab only (draft.js and projects.js save
// a copy only after the user opts in).
import { appendAudit } from "./audit.js";
import { senderOf } from "./decisions.js";

export const state = {
  config: { ai_available: false, max_chars: 20000 },
  samples: [],
  text: "",
  requestFrom: "", // who sent the request (optional, typed by the user)
  analysis: null,
  brief: null,
  checklist: [],
  questions: [],
  deferred: [],
  replies: [], // {id, text, at}
  nextReply: 1,
  changelog: [],
  lastResult: null,
  selected: null,
  activeDoc: "request",
  tensionStatus: {},
  view: "intake",
  filter: "all",
  showAll: true,
  undo: [],
  redo: [],
  // Local draft metadata. sessionId survives "New analysis"; savedAt is reset.
  draftSessionId: "",
  draftSavedAtMs: 0,
  // The project this work belongs to, its append-only audit log, and the user's own name (for sign-offs).
  projectId: "",
  projectName: "",
  projectCreatedAtMs: 0,
  audit: [],
  yourName: "",
};

export function resetSession() {
  Object.assign(state, {
    text: "", requestFrom: "", analysis: null, brief: null, checklist: [], questions: [], deferred: [], replies: [], nextReply: 1,
    changelog: [], lastResult: null, selected: null, activeDoc: "request", tensionStatus: {}, view: "intake", filter: "all",
    undo: [], redo: [], draftSavedAtMs: 0, projectId: "", projectName: "", projectCreatedAtMs: 0, audit: [],
  });
}

// ------------------------------------------------------------------ undo / redo
// A snapshot holds everything the user can edit. The analysis itself only changes through a client reply,
// which is applied as one undoable step (the reply text and the analysis are restored together).
const UNDOABLE = ["brief", "checklist", "questions", "deferred", "analysis", "replies", "nextReply", "changelog", "lastResult", "tensionStatus"];
const snapshot = () => JSON.stringify(Object.fromEntries(UNDOABLE.map((k) => [k, state[k]])));

function restore(json) {
  const s = JSON.parse(json);
  UNDOABLE.forEach((k) => { if (k in s) state[k] = s[k]; });
  state.deferred = state.deferred || [];
  if (state.activeDoc !== "request" && !state.replies.some((r) => r.id === state.activeDoc)) state.activeDoc = "request";
}

export function pushUndo() {
  state.undo.push(snapshot());
  if (state.undo.length > 80) state.undo.shift();
  state.redo = [];
  // Typing pushes an undo step without re-rendering; this lets the header enable Undo straight away.
  if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent("br:edited"));
}

export function undo() {
  if (!state.undo.length) return false;
  state.redo.push(snapshot());
  restore(state.undo.pop());
  return true;
}

export function redo() {
  if (!state.redo.length) return false;
  state.undo.push(snapshot());
  restore(state.redo.pop());
  return true;
}

// ------------------------------------------------------------------ lookups
export function itemById(id) {
  return state.analysis ? state.analysis.items.find((i) => i.id === id) : undefined;
}

export function briefEntryById(id) {
  if (!state.brief) return undefined;
  for (const s of state.brief.sections) {
    const found = s.items.find((b) => b.id === id);
    if (found) return found;
  }
  return undefined;
}

export function briefEntryForItem(itemId) {
  if (!state.brief || !itemId) return undefined;
  for (const s of state.brief.sections) {
    const found = s.items.find((b) => b.item_id === itemId);
    if (found) return found;
  }
  return undefined;
}

export function sectionOf(entry) {
  return state.brief ? state.brief.sections.find((s) => s.items.includes(entry)) : undefined;
}

export function docText(docId) {
  if (docId === "request") return state.text;
  const r = state.replies.find((x) => x.id === docId);
  return r ? r.text : "";
}

export function docLabel(docId) {
  return docId === "request" ? "Original request" : "Client reply " + String(docId || "").replace("reply-", "");
}

export function counts() {
  const items = state.analysis ? state.analysis.items : [];
  const quoted = items.filter((i) => i.label !== "missing");
  return {
    confirmed: items.filter((i) => i.label === "confirmed").length,
    unclear: items.filter((i) => i.label === "unclear").length,
    missing: items.filter((i) => i.label === "missing").length,
    verified: quoted.filter((i) => i.verified === true).length,
    quoted: quoted.length,
  };
}

let seq = 0;
export function uid(prefix) {
  seq += 1;
  return `${prefix}-${Date.now().toString(36)}${seq}`;
}

// ------------------------------------------------------------------ requirement status
// The four states the editor keeps visually distinct. Only an unedited, verified client quotation is
// "client wording"; anything the user changed or added is labelled as theirs, never as client-approved.
export function entryStatus(b) {
  if (b.label === "user" || b.source === "user") return "awaiting";
  if (b.label === "unclear" || b.label === "missing" || b.label === "tension") return "unresolved";
  if (b.verified === false) return "awaiting";
  return b.edited ? "edited" : "client";
}

export const STATUS_TEXT = {
  client: "Client wording",
  edited: "Edited by you",
  unresolved: "Unresolved",
  awaiting: "Awaiting confirmation",
};

// ------------------------------------------------------------------ per-requirement history
// Events are kept on the brief entry itself, so they travel with it when it is moved, survive undo/redo
// and are saved with an opted-in draft. `by` is who made the change: "client" (a verified quotation in a
// reply), "you" (an edit in this tab) or "analysis" (what was extracted from the original request).
export function logEvent(entry, event) {
  if (!entry) return;
  if (!Array.isArray(entry.history)) entry.history = [];
  entry.history.push({ at: Date.now(), ...event });
  if (entry.history.length > 60) entry.history.splice(1, entry.history.length - 60); // keep the first (origin) event
  if (event.type !== "extracted") {
    const actor = event.by === "client" ? senderOf(event.doc, state) : yourLabel();
    audit(event.type, { actor, target: entry.text, detail: event.quote ? "“" + event.quote + "”" : event.to != null && event.type !== "edited" ? String(event.to) : null });
  }
}

export const yourLabel = () => state.yourName || "You";

// Append to the project's audit log. Undo never removes entries: the log is outside the undo snapshots.
export function audit(action, { actor, target = null, detail = null } = {}) {
  if (!Array.isArray(state.audit)) state.audit = [];
  return appendAudit(state.audit, { actor: actor || yourLabel(), action, target, detail });
}

export function originEvent(entry) {
  if (entry.source === "user" || entry.label === "user") return { type: "added", by: "you", to: entry.text };
  return {
    type: "extracted", by: "analysis", to: entry.text, quote: entry.quote || null, doc: entry.doc || null,
    start: entry.start ?? null, end: entry.end ?? null,
  };
}

// Gives every entry of a freshly generated brief its first history event, once.
export function seedHistory(brief, at = Date.now()) {
  if (!brief) return;
  brief.sections.forEach((s) => s.items.forEach((b) => {
    if (!Array.isArray(b.history) || !b.history.length) b.history = [{ at, ...originEvent(b) }];
  }));
}

export function viewIsAvailable(view) {
  return view === "intake" || Boolean(state.analysis);
}
