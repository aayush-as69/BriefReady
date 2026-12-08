// Browser-free smoke test of the main journey (jsdom + the real front-end modules + a running server).
// Used when Chromium is unavailable; tests/test_draft_recovery.py runs it through pytest when jsdom is installed.
//   cd /tmp && npm i jsdom && NODE_PATH=/tmp/node_modules BASE_URL=http://127.0.0.1:5000 node tests/e2e/jsdom_smoke.cjs
const { openApp, tick, checker } = require("./jsdom_harness.cjs");

const { check, finish } = checker();

(async () => {
  const app = await openApp();
  const { w, $, $$, click } = app;
  const submit = () => $("#input-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  const input = (el, value) => { el.value = value; el.dispatchEvent(new w.Event("input", { bubbles: true })); };

  check($$("#sample-select option").length >= 9, "samples loaded into selector");
  submit(); await tick();
  check(/empty/.test($("#input-error").textContent), "empty input validation");

  input($("#request-text"), "x".repeat(20001));
  submit(); await tick();
  check(/limit is 20,000/.test($("#input-error").textContent) && app.requests.filter((u) => u === "/api/analyze").length === 0,
    "over-long input is rejected in the browser before any request");

  const sel = $("#sample-select"); sel.value = "ecommerce"; sel.dispatchEvent(new w.Event("change"));
  check($("#request-text").value.startsWith("Develop an advanced"), "sample fills the text area");
  check(/\d+ \/ 20,000/.test($("#char-count").textContent), "live character counter");
  submit(); submit(); // a double submit sends one request
  await tick(500);
  check(app.requests.filter((u) => u === "/api/analyze").length === 1, "double submit sends one analysis request");
  check(!$("#workspace").hidden, "workspace shown after analysis");
  check(/Rules-only/.test($("#mode-badge").textContent), "mode badge says rules-only");
  const vc = $("#verify-counter").textContent.match(/(\d+)\/(\d+)/);
  check(vc && vc[1] === vc[2], "all quotes verified: " + $("#verify-counter").textContent);

  const card = $$(".item.confirmed").find((e) => /Stripe/.test(e.textContent));
  click(card.querySelector(".item-main"));
  check($("#source-text mark.hl-selected") && $("#source-text mark.hl-selected").textContent === "Stripe", "clicking an item highlights its phrase");
  check(/Verified/.test($("#inspector").textContent), "inspector shows verification");
  const missingChip = $$("#sec-register button.chip").find((b) => /Missing/.test(b.textContent));
  click(missingChip); await tick();
  click($(".item.missing .item-main"));
  check(/To be confirmed — no supporting statement found/.test($("#inspector").textContent), "missing item shows TBC message");
  click($$("#sec-register button.chip").find((b) => /All/.test(b.textContent))); await tick();

  check(!$("#sec-tensions").hidden && $$("#tensions-body .item.tension").length >= 1, "tensions section lists a potential tension");

  const qn = $$("#questions-body .q-item textarea").length;
  check(qn >= 3 && qn <= 8, "questions listed (" + qn + ")");

  const dTa = $("[data-bsec='deliverables'] .b-item textarea");
  input(dTa, "e-commerce platform (mine)");
  click($("[data-bsec='features'] button[aria-label^='Add requirement']")); await tick();
  const user = $("[data-bsec='features'] .b-item.user textarea");
  input(user, "Gift wrapping");
  check($("[data-bsec='features'] .b-item.user .badge").textContent.includes("Added by you"), "user-added entries are labelled");
  click($("[data-bsec='features'] .b-item.user .btn-delete")); await tick();
  check($$("[data-bsec='features'] .b-item.user").length === 0, "delete removes entry");
  click($("#btn-undo")); await tick();
  check($("[data-bsec='features'] .b-item.user textarea").value === "Gift wrapping", "undo restores deleted entry");
  check($$("[data-bsec='features'] .b-toggle").length === 1, "re-rendering never duplicates section controls");
  click($("#btn-copy-brief")); await tick(400);
  const clip = app.clip();
  check(/# Project Brief/.test(clip) && /e-commerce platform \(mine\)/.test(clip) && /Gift wrapping/.test(clip), "copy brief exports edits");

  click($("#btn-sample-reply")); click($("#btn-apply-reply")); await tick(500); click($("#btn-confirm-reply")); await tick(500);
  check($$("#changes-list .change").length >= 2, "reply produced changes: " + $$("#changes-list .change").length);
  check($$("#change-log tbody tr").length >= 2 && /Source quotation/.test($("#change-log").textContent), "change log table populated");
  check(w.document.querySelectorAll(".doc-tab").length === 2, "reply is a separate source document");

  // XSS: markup in the request must be shown as text
  click($("#new-analysis")); await tick();
  if ($("#dlg-confirm")) { click($("#dlg-confirm")); await tick(); }
  input($("#request-text"), "Build a website <img src=x onerror=alert(1)> with login.");
  submit(); await tick(500);
  check($$("#source-text img").length === 0 && /<img src=x/.test($("#source-text").textContent), "markup rendered as text (no XSS)");
  check(app.errors.length === 0, "no script errors " + app.errors.join("; "));
  check(app.requests.every((u) => u.startsWith("/api/")), "only same-origin API calls");
  finish();
})().catch((e) => { console.error(e); process.exit(2); });
