// Local project library. Like draft.js, everything stays in this browser's localStorage, nothing is written
// before the user turns on saving, and the module has no DOM dependency so it can be unit-tested directly.
// Each project is stored under its own key; a small index lists them for the project switcher.
import { browserStorage, isValidDraft, readConsent } from "./draft.js";

export const INDEX_KEY = "briefready.projects.v1";
export const PROJECT_PREFIX = "briefready.project.";
export const NAME_KEY = "briefready.yourname.v1";
export const PROJECT_VERSION = 1;
export const MAX_PROJECT_BYTES = 1_500_000;
const ID_RE = /^p-[a-z0-9-]{4,40}$/;

const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const keyFor = (id) => PROJECT_PREFIX + id + ".v1";

export function newProjectId() {
  return `p-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function canWrite(storage) {
  if (!storage) return { ok: false, reason: "unavailable" };
  const consent = readConsent(storage);
  if (!consent.available) return { ok: false, reason: "unavailable" };
  if (!consent.enabled) return { ok: false, reason: "no_consent" };
  return { ok: true };
}

export function readIndex(storage = browserStorage()) {
  if (!storage) return [];
  try {
    const raw = JSON.parse(storage.getItem(INDEX_KEY) || "[]");
    return Array.isArray(raw) ? raw.filter((p) => isObject(p) && ID_RE.test(String(p.id))) : [];
  } catch {
    return [];
  }
}

function writeIndex(list, storage) {
  storage.setItem(INDEX_KEY, JSON.stringify(list.sort((a, b) => (b.updatedAtMs || 0) - (a.updatedAtMs || 0))));
}

export function isValidProject(p) {
  return isObject(p) && p.version === PROJECT_VERSION && ID_RE.test(String(p.id)) && typeof p.name === "string"
    && isValidDraft(p.snapshot) && Array.isArray(p.snapshot.audit);
}

// `summary` is what the switcher shows without loading the project: counts, client name, sign-offs.
export function saveProject(project, { storage = browserStorage(), summary = {} } = {}) {
  const allowed = canWrite(storage);
  if (!allowed.ok) return allowed;
  if (!isValidProject(project)) return { ok: false, reason: "invalid" };
  let raw;
  try { raw = JSON.stringify(project); } catch { return { ok: false, reason: "invalid" }; }
  if (raw.length > MAX_PROJECT_BYTES) return { ok: false, reason: "too_large" };
  try {
    storage.setItem(keyFor(project.id), raw);
    const list = readIndex(storage).filter((p) => p.id !== project.id);
    list.push({ id: project.id, name: project.name, createdAtMs: project.createdAtMs, updatedAtMs: project.updatedAtMs, ...summary });
    writeIndex(list, storage);
    return { ok: true, bytes: raw.length };
  } catch (error) {
    const quota = error && (error.name === "QuotaExceededError" || error.name === "NS_ERROR_DOM_QUOTA_REACHED");
    return { ok: false, reason: quota ? "quota" : "unavailable" };
  }
}

export function loadProject(id, storage = browserStorage()) {
  if (!storage || !ID_RE.test(String(id))) return { status: "unavailable" };
  try {
    const raw = storage.getItem(keyFor(id));
    if (!raw) return { status: "none" };
    const p = JSON.parse(raw);
    return isValidProject(p) ? { status: "ok", project: p } : { status: "corrupt" };
  } catch {
    return { status: "corrupt" };
  }
}

export function deleteProject(id, storage = browserStorage()) {
  if (!storage || !ID_RE.test(String(id))) return { ok: false, reason: "unavailable" };
  try {
    storage.removeItem(keyFor(id));
    writeIndex(readIndex(storage).filter((p) => p.id !== id), storage);
    return { ok: true };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

// Turning saving off removes every stored project too: nothing client-related stays behind without consent.
export function clearAllProjects(storage = browserStorage()) {
  if (!storage) return;
  try {
    readIndex(storage).forEach((p) => storage.removeItem(keyFor(p.id)));
    storage.removeItem(INDEX_KEY);
    storage.removeItem(NAME_KEY);
  } catch { /* storage blocked: nothing was stored */ }
}

export function readYourName(storage = browserStorage()) {
  try { return (storage && storage.getItem(NAME_KEY)) || ""; } catch { return ""; }
}

export function writeYourName(name, storage = browserStorage()) {
  if (!canWrite(storage).ok) return false;
  try {
    if (name) storage.setItem(NAME_KEY, name.slice(0, 80)); else storage.removeItem(NAME_KEY);
    return true;
  } catch { return false; }
}
