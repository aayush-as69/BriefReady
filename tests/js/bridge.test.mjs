// The preview host's AI rate limit must count every AI analysis, however the browser asks for it.
import { test } from "node:test";
import assert from "node:assert/strict";
import { usesAI } from "../../src/lib/bridge.js";

test("hybrid and model modes count as AI calls", () => {
  assert.equal(usesAI({ mode: "hybrid" }), true);
  assert.equal(usesAI({ mode: "model" }), true);
  assert.equal(usesAI({ use_ai: true }), true);
});

test("rules mode and malformed bodies do not", () => {
  assert.equal(usesAI({ mode: "rules" }), false);
  assert.equal(usesAI({ mode: "rules", use_ai: true }), false);
  assert.equal(usesAI({}), false);
  assert.equal(usesAI(null), false);
  assert.equal(usesAI("hybrid"), false);
});
