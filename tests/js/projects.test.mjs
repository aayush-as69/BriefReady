// Unit tests for the local project library. Run with: node --test tests/js
import test from "node:test";
import assert from "node:assert/strict";
import { CONSENT_KEY, buildSnapshot } from "../../public/js/draft.js";
import {
  INDEX_KEY, NAME_KEY, PROJECT_VERSION, clearAllProjects, deleteProject, loadProject, newProjectId, readIndex, readYourName,
  saveProject, writeYourName,
} from "../../public/js/projects.js";

class MemoryStorage {
  constructor() { this.map = new Map(); }
  getItem(k) { return this.map.has(k) ? this.map.get(k) : null; }
  setItem(k, v) { this.map.set(k, String(v)); }
  removeItem(k) { this.map.delete(k); }
}
const consented = () => { const s = new MemoryStorage(); s.setItem(CONSENT_KEY, "on"); return s; };
const project = (name, at = 1) => {
  const state = { text: "req", analysis: { items: [] }, brief: { sections: [] }, checklist: [], questions: [], deferred: [], replies: [], changelog: [], audit: [{ seq: 1 }] };
  return { version: PROJECT_VERSION, id: newProjectId(), name, createdAtMs: at, updatedAtMs: at, snapshot: buildSnapshot(state, at) };
};

test("nothing is written without consent", () => {
  const s = new MemoryStorage();
  assert.deepEqual(saveProject(project("A"), { storage: s }), { ok: false, reason: "no_consent" });
  assert.equal(s.map.size, 0);
  assert.equal(writeYourName("Aayush", s), false);
  assert.deepEqual(saveProject(project("A"), { storage: null }), { ok: false, reason: "unavailable" });
});

test("projects are saved, listed newest first, loaded and deleted", () => {
  const s = consented();
  const a = project("Bakery site", 1), b = project("Logo", 2);
  assert.equal(saveProject(a, { storage: s, summary: { client: "Priya", signedOff: 2 } }).ok, true);
  assert.equal(saveProject(b, { storage: s }).ok, true);
  assert.deepEqual(readIndex(s).map((p) => p.name), ["Logo", "Bakery site"]);
  assert.equal(readIndex(s)[1].client, "Priya");
  const loaded = loadProject(a.id, s);
  assert.equal(loaded.status, "ok");
  assert.equal(loaded.project.snapshot.text, "req");
  a.name = "Bakery website"; a.updatedAtMs = 3;
  saveProject(a, { storage: s });
  assert.deepEqual(readIndex(s).map((p) => p.name), ["Bakery website", "Logo"]); // updated, not duplicated
  assert.equal(deleteProject(b.id, s).ok, true);
  assert.equal(loadProject(b.id, s).status, "none");
  assert.deepEqual(readIndex(s).map((p) => p.name), ["Bakery website"]);
});

test("invalid, corrupt and oversized projects are refused", () => {
  const s = consented();
  assert.equal(saveProject({ ...project("x"), id: "../evil" }, { storage: s }).reason, "invalid");
  const bad = project("x");
  bad.snapshot = { nope: true };
  assert.equal(saveProject(bad, { storage: s }).reason, "invalid");
  const p = project("ok");
  saveProject(p, { storage: s });
  s.setItem("briefready.project." + p.id + ".v1", "{not json");
  assert.equal(loadProject(p.id, s).status, "corrupt");
  const huge = project("big");
  huge.snapshot.text = "x".repeat(1_600_000);
  assert.equal(saveProject(huge, { storage: s }).reason, "too_large");
  s.setItem(INDEX_KEY, "garbage");
  assert.deepEqual(readIndex(s), []);
});

test("quota errors are reported, and clearing removes every project and your name", () => {
  const s = consented();
  const p = project("A");
  saveProject(p, { storage: s });
  writeYourName("Aayush", s);
  assert.equal(readYourName(s), "Aayush");
  clearAllProjects(s);
  assert.equal(loadProject(p.id, s).status, "none");
  assert.equal(s.getItem(INDEX_KEY), null);
  assert.equal(s.getItem(NAME_KEY), null);
  const full = consented();
  full.setItem = (k) => { if (k !== CONSENT_KEY) { const e = new Error("full"); e.name = "QuotaExceededError"; throw e; } };
  assert.equal(saveProject(project("B"), { storage: full }).reason, "quota");
});
