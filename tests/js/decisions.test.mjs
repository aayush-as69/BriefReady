// Unit tests for the decision timeline and knowledge risk. Run with: node --test tests/js
import test from "node:test";
import assert from "node:assert/strict";
import { busFactor, knowledgeRisk, senderOf, sourcesOf, timelineEvents } from "../../public/js/decisions.js";

const ext = (id, doc, at = 1, extra = {}) => ({ id, label: "confirmed", source: "extracted", text: id, doc, verified: true,
  history: [{ at, type: "extracted", by: "analysis", doc, quote: id }], ...extra });
const brief = (sections) => ({ sections: Object.entries(sections).map(([key, items]) => ({ key, title: key, items })) });

test("unnamed messages all come from one client contact; named replies are their sender", () => {
  const ctx = { replies: [{ id: "reply-1", from: "Tom" }, { id: "reply-2" }], requestFrom: "" };
  assert.equal(senderOf("request", ctx), "Client");
  assert.equal(senderOf("reply-1", ctx), "Tom");
  assert.equal(senderOf("reply-2", { ...ctx, requestFrom: "Priya" }), "Priya");
});

test("sources include every message behind a requirement, your rewrites and active sign-offs", () => {
  const b = ext("Logo", "request", 1, { acks: [{ name: "Sam", at: 5 }, { name: "Old", at: 4, revokedAt: 6 }] });
  b.history.push({ at: 2, type: "corrected", by: "client", doc: "reply-1", quote: "x" }, { at: 3, type: "edited", by: "you", from: "a", to: "b" });
  const s = sourcesOf(b, { requestFrom: "Priya", replies: [{ id: "reply-1", from: "Tom" }], you: "Aayush" });
  assert.deepEqual(s.docs.sort(), ["reply-1", "request"]);
  assert.deepEqual(s.people.sort(), ["Aayush", "Priya", "Sam", "Tom"]);
  assert.equal(s.byYou, true);
});

test("timeline is in order and names who decided, not who typed", () => {
  const b1 = ext("Budget $500", "request", 10);
  const b2 = ext("Deadline May 20", "reply-1", 20);
  b1.history.push({ at: 30, type: "edited", by: "you", from: "Budget $500", to: "Budget $600" });
  const ctx = { brief: brief({ budget: [b1], timeline: [b2] }), requestFrom: "Priya", replies: [{ id: "reply-1", from: "Tom" }], you: "Aayush" };
  const ev = timelineEvents(ctx);
  assert.deepEqual(ev.map((e) => [e.type, e.person]), [["extracted", "Priya"], ["extracted", "Tom"], ["edited", "Aayush"]]);
});

test("bus factor is 1 when one person is the only source of most decisions", () => {
  assert.equal(busFactor([{ people: ["A"] }, { people: ["A"] }, { people: ["A", "B"] }]).value, 1);
  assert.equal(busFactor([{ people: ["A", "B"] }, { people: ["A", "B"] }]).value, 2);
  assert.equal(busFactor([]).value, null);
});

test("knowledge risk flags one person, one message, critical single sources and your-only wording", () => {
  const items = [ext("Logo", "request"), ext("Website", "request"), ext("Shop", "request")];
  const mine = { id: "u1", label: "user", source: "user", text: "Hosting by me", history: [{ at: 2, type: "added", by: "you" }] };
  const ctx = { brief: brief({ deliverables: items, notes: [mine], unresolved: [{ id: "q", label: "unclear", text: "?" }] }), replies: [], you: "" };
  const r = knowledgeRisk(ctx);
  assert.equal(r.total, 4); // the unclear item is not a decision
  assert.equal(r.busFactor, 1);
  const ids = r.flags.map((f) => f.id);
  assert.ok(ids.includes("one-person") && ids.includes("one-message:request") && ids.includes("critical-single-source") && ids.includes("only-you"));
  assert.match(r.flags.find((f) => f.id === "one-person").title, /one client contact/);
});

test("a second confirmation and a sign-off remove the risks; a changed text makes a sign-off stale", () => {
  const a = ext("Logo", "request", 1, { acks: [{ name: "Tom", role: "Client", at: 3, textAtAck: "Logo" }] });
  a.history.push({ at: 2, type: "answered", by: "client", doc: "reply-1", quote: "yes" });
  const ctx = { brief: brief({ deliverables: [a] }), requestFrom: "Priya", replies: [{ id: "reply-1", from: "Tom" }] };
  let r = knowledgeRisk(ctx);
  assert.equal(r.busFactor, 2); // Priya and Tom (who replied and signed off)
  assert.deepEqual(r.flags, []);
  a.text = "Logo and icon";
  r = knowledgeRisk(ctx);
  assert.deepEqual(r.flags.map((f) => f.id), ["stale-sign-off"]);
});

test("bus factor stays fast with many distinct names", () => {
  const decisions = Array.from({ length: 300 }, (_, i) => ({ people: ["P" + i, "P" + ((i + 1) % 300), "Lead"] }));
  const started = Date.now();
  const r = busFactor(decisions);
  assert.ok(Date.now() - started < 1000, "took " + (Date.now() - started) + " ms");
  assert.ok(r.value >= 1 && r.value <= 5);
});
