// Unit tests for the append-only audit log. Run with: node --test tests/js
import test from "node:test";
import assert from "node:assert/strict";
import { appendAudit, auditCsv, fnv1a, verifyAudit, MAX_AUDIT } from "../../public/js/audit.js";

const build = (n) => {
  const log = [];
  for (let i = 0; i < n; i += 1) appendAudit(log, { actor: i % 2 ? "Priya" : "You", action: "edited", target: "Logo " + i, detail: null }, 1000 + i);
  return log;
};

test("entries are numbered and chained", () => {
  const log = build(3);
  assert.deepEqual(log.map((e) => e.seq), [1, 2, 3]);
  assert.equal(log[0].prev, "00000000");
  assert.equal(log[1].prev, log[0].hash);
  assert.deepEqual(verifyAudit(log), { ok: true });
  assert.equal(fnv1a("abc"), fnv1a("abc"));
  assert.notEqual(fnv1a("abc"), fnv1a("abd"));
});

test("an edited, removed or reordered entry breaks the chain", () => {
  let log = build(4);
  log[1].actor = "Someone else";
  assert.equal(verifyAudit(log).ok, false);
  assert.equal(verifyAudit(log).at, 2);
  log = build(4);
  log.splice(1, 1);
  assert.match(verifyAudit(log).reason, /removed or reordered/);
  log = build(4);
  [log[1], log[2]] = [log[2], log[1]];
  assert.equal(verifyAudit(log).ok, false);
  assert.equal(verifyAudit("nope").ok, false);
});

test("fields are clamped and a trimmed log still verifies", () => {
  const log = [];
  appendAudit(log, { action: "x".repeat(100), target: "t".repeat(500) });
  assert.equal(log[0].actor, "You");
  assert.equal(log[0].action.length, 40);
  assert.equal(log[0].target.length, 200);
  const big = build(MAX_AUDIT + 5);
  assert.equal(big.length, MAX_AUDIT);
  assert.equal(big[0].seq, 6);
  assert.deepEqual(verifyAudit(big), { ok: true });
});

test("CSV export quotes cells and defuses spreadsheet formulas", () => {
  const log = [];
  appendAudit(log, { actor: "=HYPERLINK(\"x\")", action: "edited", target: "Logo, icon", detail: "line1\nline2" }, 0);
  const csv = auditCsv(log);
  assert.match(csv, /^#,Time \(UTC\),Who,Action,Requirement,Detail,Hash\r\n/);
  assert.match(csv, /"'=HYPERLINK\(""x""\)"/);
  assert.match(csv, /"Logo, icon"/);
  assert.match(csv, /"line1\nline2"/);
});
