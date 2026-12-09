// Local draft recovery. Everything here is browser-local: values are written to
// localStorage only after the user explicitly opts in, and nothing is sent to a
// server. The module has no DOM dependency so it can be unit-tested directly.

export const CONSENT_KEY = "briefready.draft.consent.v1";
export const DRAFT_KEY = "briefready.draft.v1";
export const DRAFT_VERSION = 1;
// Keep well below the usual 5 MB localStorage budget. A draft stores each
// source document once; analysis copy that duplicates the brief is dropped.
export const MAX_SNAPSHOT_BYTES = 1_500_000;

export function browserStorage() {
  try {
    return globalThis.localStorage || null;
  } catch {
    return null; // storage can be blocked (private mode, policy, sandbox)
  }
}

function isObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

export function newSessionId() {
  return `tab-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export function savedAtMs(draft) {
  if (!isObject(draft)) return 0;
  const direct = Number(draft.savedAtMs);
  if (Number.isFinite(direct) && direct > 0) return direct;
  const parsed = Date.parse(draft.savedAt);
  return Number.isFinite(parsed) ? parsed : 0;
}

// The analysis object returned by /api/analyze also contains the brief,
// checklist and questions. Those are stored as their own editable fields, so
// strip the duplicates before persisting.
function compactAnalysis(analysis) {
  if (!isObject(analysis)) return null;
  const { brief, checklist, questions, deferred_questions, ...rest } = analysis;
  return rest;
}

export function buildSnapshot(state, now = Date.now()) {
  return {
    version: DRAFT_VERSION,
    savedAt: new Date(now).toISOString(),
    savedAtMs: now,
    sessionId: String(state.draftSessionId || ""),
    text: String(state.text || ""),
    requestFrom: String(state.requestFrom || ""),
    analysis: compactAnalysis(state.analysis),
    brief: state.brief || null,
    checklist: state.checklist || [],
    questions: state.questions || [],
    deferred: state.deferred || [],
    replies: state.replies || [],
    nextReply: Number(state.nextReply) || 1,
    changelog: state.changelog || [],
    lastResult: compactResult(state.lastResult),
    tensionStatus: isObject(state.tensionStatus) ? state.tensionStatus : {},
    activeDoc: state.activeDoc || "request",
    view: state.view || state.activeTab || "analysis",
    projectId: String(state.projectId || ""),
    projectName: String(state.projectName || ""),
    projectCreatedAtMs: Number(state.projectCreatedAtMs) || 0,
    audit: Array.isArray(state.audit) ? state.audit : [],
  };
}

// The last reply result is only needed to show "what changed"; its copy of the whole analysis duplicates
// `analysis` above, so it is not stored.
function compactResult(result) {
  if (!isObject(result)) return null;
  const { analysis, reply_verification, signal_verification, brief_ops, ...rest } = result;
  return rest;
}

export function isValidDraft(draft) {
  if (!isObject(draft) || draft.version !== DRAFT_VERSION) return false;
  if (typeof draft.text !== "string") return false;
  if (draft.analysis !== null && (!isObject(draft.analysis) || !Array.isArray(draft.analysis.items))) return false;
  if (draft.brief !== null && (!isObject(draft.brief) || !Array.isArray(draft.brief.sections))) return false;
  if (draft.analysis !== null && draft.brief === null) return false;
  return (
    Array.isArray(draft.checklist) &&
    Array.isArray(draft.questions) &&
    Array.isArray(draft.deferred) &&
    Array.isArray(draft.replies) &&
    Array.isArray(draft.changelog)
  );
}

export function readConsent(storage = browserStorage()) {
  if (!storage) return { available: false, enabled: false };
  try {
    return { available: true, enabled: storage.getItem(CONSENT_KEY) === "on" };
  } catch {
    return { available: false, enabled: false };
  }
}

export function setConsent(enabled, storage = browserStorage()) {
  if (!storage) return { ok: false, reason: "unavailable" };
  try {
    if (enabled) {
      storage.setItem(CONSENT_KEY, "on");
    } else {
      // Turning recovery off removes the stored draft rather than leaving
      // client content behind without consent.
      storage.removeItem(CONSENT_KEY);
      storage.removeItem(DRAFT_KEY);
    }
    return { ok: true };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export function readDraft(storage = browserStorage()) {
  if (!storage) return { status: "unavailable" };
  let raw;
  try {
    raw = storage.getItem(DRAFT_KEY);
  } catch {
    return { status: "unavailable" };
  }
  if (!raw) return { status: "none" };
  if (raw.length > MAX_SNAPSHOT_BYTES) return { status: "corrupt" };
  let draft;
  try {
    draft = JSON.parse(raw);
  } catch {
    return { status: "corrupt" };
  }
  if (!isValidDraft(draft)) return { status: "corrupt" };
  return { status: "ok", draft, savedAtMs: savedAtMs(draft) };
}

export function writeDraft(snapshot, { storage = browserStorage(), expectedSavedAtMs = 0 } = {}) {
  if (!storage) return { ok: false, reason: "unavailable" };
  // Defence in depth: the UI checks consent too, but storage must never hold a
  // draft unless explicit consent is recorded.
  const consent = readConsent(storage);
  if (!consent.available) return { ok: false, reason: "unavailable" };
  if (!consent.enabled) return { ok: false, reason: "no_consent" };
  if (!isValidDraft(snapshot)) return { ok: false, reason: "invalid" };
  let raw;
  try {
    raw = JSON.stringify(snapshot);
  } catch {
    return { ok: false, reason: "invalid" };
  }
  if (raw.length > MAX_SNAPSHOT_BYTES) return { ok: false, reason: "too_large" };
  try {
    const existingRaw = storage.getItem(DRAFT_KEY);
    if (existingRaw) {
      let existing = null;
      try {
        existing = JSON.parse(existingRaw);
      } catch {
        existing = null; // corrupt data may be replaced
      }
      const existingAt = savedAtMs(existing);
      // Another tab wrote after our last successful save: never clobber it.
      if (existingAt > expectedSavedAtMs && existing.sessionId !== snapshot.sessionId) {
        return { ok: false, reason: "conflict", existingSavedAtMs: existingAt };
      }
    }
    storage.setItem(DRAFT_KEY, raw);
    return { ok: true, savedAtMs: snapshot.savedAtMs, bytes: raw.length };
  } catch (error) {
    const name = error && error.name;
    const quota = name === "QuotaExceededError" || name === "NS_ERROR_DOM_QUOTA_REACHED";
    return { ok: false, reason: quota ? "quota" : "unavailable" };
  }
}

export function clearDraft(storage = browserStorage()) {
  if (!storage) return { ok: false, reason: "unavailable" };
  try {
    storage.removeItem(DRAFT_KEY);
    return { ok: true };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export function applyDraft(state, draft) {
  if (!isValidDraft(draft)) return false;
  state.text = draft.text;
  state.requestFrom = typeof draft.requestFrom === "string" ? draft.requestFrom : "";
  state.analysis = draft.analysis;
  state.brief = draft.brief;
  state.checklist = draft.checklist;
  state.questions = draft.questions;
  state.deferred = draft.deferred;
  state.replies = draft.replies;
  state.nextReply = Number(draft.nextReply) || 1;
  state.changelog = draft.changelog;
  state.lastResult = draft.lastResult || null;
  state.tensionStatus = isObject(draft.tensionStatus) ? draft.tensionStatus : {};
  state.activeDoc = typeof draft.activeDoc === "string" ? draft.activeDoc : "request";
  const view = typeof draft.view === "string" ? draft.view : typeof draft.activeTab === "string" ? draft.activeTab : "analysis";
  state.view = view;
  state.activeTab = view; // drafts saved before views existed used this name
  state.draftSavedAtMs = savedAtMs(draft);
  state.projectId = typeof draft.projectId === "string" ? draft.projectId : "";
  state.projectName = typeof draft.projectName === "string" ? draft.projectName : "";
  state.projectCreatedAtMs = Number(draft.projectCreatedAtMs) || 0;
  state.audit = Array.isArray(draft.audit) ? draft.audit : [];
  return true;
}

// A stored draft is stale when it predates work that is already open in this tab.
export function isStale(draft, referenceMs, toleranceMs = 0) {
  const at = savedAtMs(draft);
  return at > 0 && at + toleranceMs < Number(referenceMs || 0);
}
