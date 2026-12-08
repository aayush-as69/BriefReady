// Session state. Nothing here is persisted: it lives in memory for this tab only.
export const state = {
  config: { ai_available: false, max_chars: 20000 },
  samples: [],
  text: "",
  analysis: null,
  brief: null,
  checklist: [],
  questions: [],
  deferred: [],
  replies: [], // {id, text}
  nextReply: 1,
  changelog: [],
  lastResult: null,
  selected: null,
  activeDoc: "request",
  activeTab: "analysis",
  filter: "all",
  showAll: true,
  undo: [],
  redo: [],
  // Local draft metadata. sessionId survives "New analysis"; savedAt is reset.
  draftSessionId: "",
  draftSavedAtMs: 0,
};

export function resetSession() {
  Object.assign(state, {
    text: "", analysis: null, brief: null, checklist: [], questions: [], deferred: [], replies: [], nextReply: 1,
    changelog: [], lastResult: null, selected: null, activeDoc: "request", activeTab: "analysis", filter: "all",
    undo: [], redo: [], draftSavedAtMs: 0,
  });
}

const snapshot = () => JSON.stringify({ brief: state.brief, checklist: state.checklist, questions: state.questions, deferred: state.deferred });

function restore(json) {
  const s = JSON.parse(json);
  state.brief = s.brief;
  state.checklist = s.checklist;
  state.questions = s.questions;
  state.deferred = s.deferred || [];
}

export function pushUndo() {
  state.undo.push(snapshot());
  if (state.undo.length > 60) state.undo.shift();
  state.redo = [];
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

export function itemById(id) {
  return state.analysis ? state.analysis.items.find((i) => i.id === id) : undefined;
}

export function docText(docId) {
  if (docId === "request") return state.text;
  const r = state.replies.find((x) => x.id === docId);
  return r ? r.text : "";
}

export function docLabel(docId) {
  return docId === "request" ? "Original request" : "Client reply " + docId.replace("reply-", "");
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
