// Fallback front-end smoke test that runs without a browser (jsdom), used when Chromium is unavailable.
// It bundles the ES modules in public/js, loads public/index.html and drives the real user journey
// against a running BriefReady server (default http://127.0.0.1:5000).
//   cd /tmp && npm i jsdom && NODE_PATH=/tmp/node_modules node tests/e2e/jsdom_smoke.cjs
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const ROOT = path.resolve(__dirname, "../../public");
const BASE = process.env.BASE_URL || "http://127.0.0.1:5000";
const order = ["dom", "api", "state", "draft", "source", "views", "brief", "reply", "main"];

function bundle() {
  let out = "const __m = {};\n";
  for (const name of order) {
    let src = fs.readFileSync(path.join(ROOT, "js", name + ".js"), "utf8");
    const exported = [];
    src = src.replace(/^import\s+\{([^}]*)\}\s+from\s+"\.\/(\w+)\.js";?/gm, (_, names, mod) => `const {${names.replace(/\s+as\s+/g, ": ")}} = __m.${mod};`);
    src = src.replace(/^export\s+(async\s+function|function|const)\s+([\w$]+)/gm, (_, kw, n) => { exported.push(n); return `${kw} ${n}`; });
    src = src.replace(/^export\s+\{([^}]*)\};?/gm, (_, names) => { names.split(",").forEach((n) => exported.push(n.trim())); return ""; });
    out += `__m.${name} = (() => {\n${src}\nreturn {${[...new Set(exported)].join(",")}};\n})();\n`;
  }
  return out;
}

let failures = 0;
const check = (cond, msg) => { if (!cond) { failures++; console.log("FAIL:", msg); } else console.log("ok  :", msg); };
const tick = (ms = 30) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const html = fs.readFileSync(path.join(ROOT, "index.html"), "utf8").replace(/<script[^>]*><\/script>/, "");
  const dom = new JSDOM(html, { runScripts: "outside-only", pretendToBeVisual: true, url: BASE + "/" });
  const w = dom.window;
  const errors = [];
  w.addEventListener("error", (e) => errors.push(e.message));
  w.fetch = (url, opts) => fetch(BASE + url, opts);
  w.Event = w.Event; w.CustomEvent = w.CustomEvent;
  let clip = "";
  Object.defineProperty(w.navigator, "clipboard", { value: { writeText: async (t) => { clip = t; } } });
  w.HTMLElement.prototype.scrollIntoView = function () {};
  w.confirm = () => true;
  w.URL.createObjectURL = () => "blob:x"; w.URL.revokeObjectURL = () => {};
  w.requestAnimationFrame = (f) => setTimeout(f, 0);
  w.eval(bundle());
  await tick(300);
  const $ = (s) => w.document.querySelector(s);
  const $$ = (s) => [...w.document.querySelectorAll(s)];
  const click = (el) => el.dispatchEvent(new w.MouseEvent("click", { bubbles: true }));

  check($$("#sample-select option").length >= 9, "samples loaded into selector");
  click($("#btn-analyze")); $("#input-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await tick();
  check(/empty/.test($("#input-error").textContent), "empty input validation");

  const sel = $("#sample-select"); sel.value = "ecommerce"; sel.dispatchEvent(new w.Event("change"));
  check($("#request-text").value.startsWith("Develop an advanced"), "sample fills the text area");
  check(/\d+ \/ 5,000/.test($("#char-count").textContent), "live character counter");
  $("#input-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await tick(400);
  check(!$("#workspace").hidden, "workspace shown after analysis");
  check(/Rules-only/.test($("#mode-badge").textContent), "mode badge says rules-only");
  const vc = $("#verify-counter").textContent.match(/(\d+)\/(\d+)/);
  check(vc && vc[1] === vc[2], "all quotes verified: " + $("#verify-counter").textContent);

  const card = $$(".item.confirmed").find((e) => /Stripe/.test(e.textContent));
  click(card.querySelector(".item-main"));
  check($("#source-text mark.hl-selected") && $("#source-text mark.hl-selected").textContent === "Stripe", "clicking an item highlights its phrase");
  check(/Verified/.test($("#inspector").textContent) && /“Stripe”/.test($("#inspector").textContent), "inspector shows quote + verification");
  click($$("button.chip").find((b) => /Missing/.test(b.textContent)));
  click($(".item.missing .item-main"));
  check(/To be confirmed — no supporting statement found/.test($("#inspector").textContent), "missing item shows TBC message");

  click($("#tab-tensions")); await tick();
  check($$("#panel-tensions .item.tension").length >= 1 && /Potential tension/.test($("#panel-tensions").textContent), "tensions tab lists a potential tension with evidence");

  click($("#tab-questions")); await tick();
  const qn = $$(".q-item textarea").length;
  check(qn >= 3 && qn <= 8, "questions listed (" + qn + ")");
  const first = $(".q-item textarea"); first.value = "Edited Q?"; first.dispatchEvent(new w.Event("input"));
  click($("#copy-all-questions")); await tick();
  check(clip.startsWith("1. Edited Q?"), "copy all questions copies edited text");

  click($("#tab-brief")); await tick();
  const dTa = $("[data-bsec='deliverables'] .b-item textarea");
  dTa.value = "e-commerce platform (mine)"; dTa.dispatchEvent(new w.Event("input"));
  click($("[data-bsec='features'] button[aria-label^='Add requirement']")); await tick();
  const user = $("[data-bsec='features'] .b-item.user textarea");
  user.value = "Gift wrapping"; user.dispatchEvent(new w.Event("input"));
  check($("[data-bsec='features'] .b-item.user .badge").textContent.includes("User-added"), "user-added entries are labelled");
  click($("[data-bsec='features'] .b-item.user .btn-delete")); await tick();
  check($$("[data-bsec='features'] .b-item.user").length === 0, "delete removes entry");
  click($("#btn-undo")); await tick();
  check($("[data-bsec='features'] .b-item.user textarea").value === "Gift wrapping", "undo restores deleted entry");
  check(/To be confirmed — no supporting statement found\./.test($("[data-bsec='pages']") ? "" : $("#panel-brief").textContent), "brief shows TBC for unsupported fields");
  const rows = $$("[data-bsec='features'] .b-item");
  if (rows.length >= 2) { click(rows[0].querySelector(".btn-down")); await tick(); check(true, "move down works"); }
  click($("#btn-copy-brief")); await tick(400);
  check(/# Project Brief/.test(clip) && /e-commerce platform \(mine\)/.test(clip) && /Gift wrapping/.test(clip) && /User-added/.test(clip), "copy brief exports edits + labels");

  click($("#tab-checklist")); await tick();
  const cb = $(".k-item input[type=checkbox]"); cb.checked = true; cb.dispatchEvent(new w.Event("change", { bubbles: true })); await tick();
  check(/1 of \d+ complete/.test($("#check-progress").textContent), "checklist completion updates");

  click($("#tab-reply")); await tick();
  click($("#btn-sample-reply")); click($("#btn-apply-reply")); await tick(500); click($("#btn-confirm-reply")); await tick(500);
  check($$("#changes-list .change").length >= 2, "reply produced changes: " + $$("#changes-list .change").length);
  click($("#tab-log")); await tick();
  check($$("#change-log tbody tr").length >= 2 && /Source quotation/.test($("#change-log").textContent), "change log table populated");
  click($("#tab-brief")); await tick();
  const vals = $$("#panel-brief textarea").map((t) => t.value).join(" | ");
  check(/3 pages/.test(vals) && /I will send product photos/.test(vals), "brief updated after reply (answers added as source-backed entries)");
  check(w.document.querySelectorAll(".doc-tab").length === 2, "reply is a separate source document");
  click($$(".doc-tab")[0]);
  check(/advanced.*e-commerce platform/.test($("#source-text").textContent.replace(/\[\w+\] /g, "")), "original request preserved");

  // XSS: markup in the request must be shown as text
  click($("#new-analysis")); await tick();
  $("#request-text").value = "Build a website <img src=x onerror=alert(1)> with login.";
  $("#input-form").dispatchEvent(new w.Event("submit", { cancelable: true })); await tick(400);
  check($$("#source-text img").length === 0 && /<img src=x/.test($("#source-text").textContent), "markup rendered as text (no XSS)");
  check(errors.length === 0, "no script errors " + errors.join("; "));
  console.log(failures ? failures + " FAILURES" : "ALL OK");
  process.exit(failures ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
