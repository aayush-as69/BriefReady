// Unit tests for the browser-local draft module. Run with: node --test tests/js
import test from "node:test";
import assert from "node:assert/strict";
import {
  CONSENT_KEY, DRAFT_KEY, MAX_SNAPSHOT_BYTES,
  applyDraft, buildSnapshot, clearDraft, isStale, isValidDraft, readConsent, readDraft, setConsent, writeDraft,
} from "../../public/js/draft.js";

class MemoryStorage {
  constructor() { this.map = new Map(); }
  getItem(key) { return this.map.has(key) ? this.map.get(key) : null; }
  setItem(key, value) { this.map.set(key, String(value)); }
  removeItem(key) { this.map.delete(key); }
}

function throwingStorage(error = new Error("blocked")) {
  const boom = () => { throw error; };
  return { getItem: boom, setItem: boom, removeItem: boom };
}

function fixture(overrides = {}) {
  return {
    draftSessionId: "tab-a",
    text: "I need a website. Budget $500.",
    analysis: {
      mode: "rules",
      mode_label: "Rules-only mode",
      mode_note: "No AI used.",
      items: [{ id: "c1", label: "confirmed", quote: "website", start: 9, end: 16 }],
      tensions: [],
      counts: { confirmed: 1, unclear: 0, missing: 2 },
      project_types: ["website"],
      brief: { sections: [{ key: "deliverables", items: [{ text: "website" }] }] },
      checklist: [{ name: "website" }],
      questions: [{ id: "q1", text: "What is the deadline?" }],
      deferred_questions: [{ id: "q2", text: "Any brand colours?" }],
    },
    brief: { sections: [{ key: "deliverables", items: [{ text: "website", label: "confirmed" }] }] },
    checklist: [{ id: "k1", name: "website", done: true }],
    questions: [{ id: "q1", text: "What is the deadline?", priority: "high" }],
    deferred: [{ id: "q2", text: "Any brand colours?", priority: "low" }],
    replies: [{ id: "reply-1", text: "The deadline is 15 January." }],
    nextReply: 2,
    changelog: [{ n: 1, category_label: "Deadline", new_label: "confirmed" }],
    lastResult: { changes: [{ item_id: "c1" }] },
    activeDoc: "reply-1",
    activeTab: "brief",
    ...overrides,
  };
}

function enabledStorage() {
  const storage = new MemoryStorage();
  assert.equal(setConsent(true, storage).ok, true);
  return storage;
}

test("consent is off by default and stores no draft", () => {
  const storage = new MemoryStorage();
  assert.deepEqual(readConsent(storage), { available: true, enabled: false });
  assert.equal(readDraft(storage).status, "none");

  const refused = writeDraft(buildSnapshot(fixture()), { storage });
  assert.equal(refused.ok, false);
  assert.equal(refused.reason, "no_consent");
  assert.equal(storage.getItem(DRAFT_KEY), null);
});

test("enabling consent records the choice without creating a draft", () => {
  const storage = new MemoryStorage();
  assert.equal(setConsent(true, storage).ok, true);
  assert.equal(storage.getItem(CONSENT_KEY), "on");
  assert.deepEqual(readConsent(storage), { available: true, enabled: true });
  assert.equal(readDraft(storage).status, "none");
});

test("a saved draft round-trips through recovery", () => {
  const storage = enabledStorage();
  const snapshot = buildSnapshot(fixture(), 1_700_000_000_000);
  assert.equal(writeDraft(snapshot, { storage }).ok, true);

  const found = readDraft(storage);
  assert.equal(found.status, "ok");
  assert.equal(found.savedAtMs, 1_700_000_000_000);

  const state = {};
  assert.equal(applyDraft(state, found.draft), true);
  assert.equal(state.text, fixture().text);
  assert.equal(state.analysis.items[0].id, "c1");
  assert.equal(state.brief.sections[0].key, "deliverables");
  assert.equal(state.checklist[0].done, true);
  assert.equal(state.questions[0].priority, "high");
  assert.equal(state.deferred[0].priority, "low");
  assert.equal(state.replies[0].id, "reply-1");
  assert.equal(state.nextReply, 2);
  assert.equal(state.changelog.length, 1);
  assert.equal(state.activeDoc, "reply-1");
  assert.equal(state.activeTab, "brief");
  assert.equal(state.draftSavedAtMs, 1_700_000_000_000);
});

test("discarding and clearing remove the stored draft", () => {
  const storage = enabledStorage();
  writeDraft(buildSnapshot(fixture()), { storage });
  assert.equal(readDraft(storage).status, "ok");

  assert.equal(clearDraft(storage).ok, true);
  assert.equal(readDraft(storage).status, "none");
  assert.equal(storage.getItem(DRAFT_KEY), null);

  writeDraft(buildSnapshot(fixture()), { storage });
  assert.equal(setConsent(false, storage).ok, true);
  assert.equal(readConsent(storage).enabled, false);
  assert.equal(readDraft(storage).status, "none", "disabling consent deletes the draft");
});

test("corrupt or unsupported stored data is rejected, not thrown", () => {
  const storage = enabledStorage();
  storage.setItem(DRAFT_KEY, "{not json");
  assert.equal(readDraft(storage).status, "corrupt");

  storage.setItem(DRAFT_KEY, JSON.stringify({ version: 99, text: "x" }));
  assert.equal(readDraft(storage).status, "corrupt");

  storage.setItem(DRAFT_KEY, JSON.stringify({ ...buildSnapshot(fixture()), analysis: { mode: "rules" } }));
  assert.equal(readDraft(storage).status, "corrupt");

  assert.equal(applyDraft({}, { version: 99, text: "x" }), false);
});

test("storage failures are reported as unavailable", () => {
  const storage = throwingStorage();
  assert.deepEqual(readConsent(storage), { available: false, enabled: false });
  assert.equal(readDraft(storage).status, "unavailable");
  assert.equal(writeDraft(buildSnapshot(fixture()), { storage }).reason, "unavailable");
  assert.equal(clearDraft(storage).reason, "unavailable");
  assert.equal(setConsent(true, storage).reason, "unavailable");
});

test("quota errors are reported without losing the user's work", () => {
  const storage = enabledStorage();
  const error = new Error("full");
  error.name = "QuotaExceededError";
  const original = storage.setItem.bind(storage);
  let fail = true;
  storage.setItem = (key, value) => { if (fail && key === DRAFT_KEY) throw error; return original(key, value); };
  const result = writeDraft(buildSnapshot(fixture()), { storage });
  assert.equal(result.ok, false);
  assert.equal(result.reason, "quota");
  fail = false;
  assert.equal(writeDraft(buildSnapshot(fixture()), { storage }).ok, true);
});

test("oversized drafts are refused before writing", () => {
  const storage = enabledStorage();
  const huge = buildSnapshot(fixture({ text: "x".repeat(MAX_SNAPSHOT_BYTES + 10) }));
  const result = writeDraft(huge, { storage });
  assert.equal(result.ok, false);
  assert.equal(result.reason, "too_large");
  assert.equal(storage.getItem(DRAFT_KEY), null);
});

test("a newer draft written by another tab is not overwritten", () => {
  const storage = enabledStorage();
  const older = buildSnapshot(fixture(), 1_000);
  assert.equal(writeDraft(older, { storage }).ok, true);

  const newer = buildSnapshot(fixture({ draftSessionId: "tab-b", text: "newer" }), 2_000);
  const conflict = writeDraft(newer, { storage, expectedSavedAtMs: 500 });
  assert.equal(conflict.ok, false);
  assert.equal(conflict.reason, "conflict");
  assert.equal(JSON.parse(storage.getItem(DRAFT_KEY)).text, fixture().text, "stored draft is unchanged");

  const accepted = writeDraft(newer, { storage, expectedSavedAtMs: 1_000 });
  assert.equal(accepted.ok, true);
  assert.equal(readDraft(storage).draft.text, "newer");
});

test("staleness is measured against the work already open", () => {
  const draft = { savedAtMs: 1_000 };
  assert.equal(isStale(draft, 2_000), true);
  assert.equal(isStale(draft, 1_500), true);
  assert.equal(isStale(draft, 1_000), false);
  assert.equal(isStale(draft, 500), false);
  assert.equal(isStale({}, 10_000), false);
});

test("snapshots store each large section once", () => {
  const snapshot = buildSnapshot(fixture());
  assert.equal("brief" in snapshot.analysis, false);
  assert.equal("checklist" in snapshot.analysis, false);
  assert.equal("questions" in snapshot.analysis, false);
  assert.equal("deferred_questions" in snapshot.analysis, false);
  assert.equal(snapshot.brief.sections.length, 1);
  assert.equal(snapshot.analysis.items.length, 1);
  assert.equal(isValidDraft(snapshot), true);
});
