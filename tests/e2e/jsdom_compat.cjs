// Compatibility: the app must work in a browser without IntersectionObserver, the async clipboard API,
// AbortController, `inert` or fullscreen (older Safari/Firefox, locked-down or embedded browsers).
//   cd /tmp && npm i jsdom && NODE_PATH=/tmp/node_modules BASE_URL=http://127.0.0.1:5000 node tests/e2e/jsdom_compat.cjs
const { openApp, tick, checker } = require("./jsdom_harness.cjs");

const { check, finish } = checker();

(async () => {
  const app = await openApp({ legacy: true });
  const { w, $, $$, click } = app;
  check(typeof w.IntersectionObserver === "undefined" && !w.navigator.clipboard && typeof w.AbortController !== "function",
    "legacy browser features are really absent");
  check(!("inert" in w.HTMLElement.prototype), "no inert support");
  check(app.errors.length === 0, "the app starts without errors: " + app.errors.join("; "));
  check($$("#sample-select option").length >= 9, "samples load without AbortController");

  const sel = $("#sample-select"); sel.value = "website"; sel.dispatchEvent(new w.Event("change"));
  $("#input-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await tick(600);
  check(!$("#workspace").hidden, "analysis works");
  check($$(".nav-link[data-view-link]").length === 6, "view navigation works without IntersectionObserver");
  $("[data-view-link='brief']").click(); await tick(100);
  check(!$("#view-brief").hidden && $("#view-analysis").hidden, "switching views works on an older browser");

  click($("#btn-copy-brief")); await tick(300);
  check(/Copied|blocked/i.test($("#toast").textContent), "copy falls back without the async clipboard: " + $("#toast").textContent);

  click($("#btn-present")); await tick(50);
  check(!!$("#presentation"), "presentation opens without inert or fullscreen");
  check(!$(".p-full"), "no full-screen button where full screen is unavailable");
  const main = $("main");
  check(main.getAttribute("aria-hidden") === "true", "the page behind is hidden from assistive technology instead of inert");
  w.document.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  await tick(20);
  check(!$("#presentation") && !main.hasAttribute("aria-hidden"), "closing restores the page");

  check(app.errors.length === 0, "no script errors: " + app.errors.join("; "));
  app.close();
  finish();
})().catch((e) => { console.error(e); process.exit(1); });
