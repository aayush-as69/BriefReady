// Shared jsdom harness: bundles the real ES modules in public/js and loads them into public/index.html,
// talking to a running BriefReady server. Used by the browser-free front-end tests in this folder.
//   cd /tmp && npm i jsdom && NODE_PATH=/tmp/node_modules node tests/e2e/<test>.cjs
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const ROOT = path.resolve(__dirname, "../../public");
const BASE = process.env.BASE_URL || "http://127.0.0.1:5000";
const ORDER = ["dom", "api", "audit", "decisions", "state", "draft", "projects", "ui", "timeline", "source", "views", "questions", "export", "signoff", "brief", "reply", "history", "present", "resilience", "persist", "library", "main"];

function bundle() {
  let out = "const __m = {};\n";
  for (const name of ORDER) {
    let src = fs.readFileSync(path.join(ROOT, "js", name + ".js"), "utf8");
    const exported = [];
    src = src.replace(/^import\s+"\.\/\w+\.js";?/gm, ""); // side-effect imports are bundled through ORDER
    src = src.replace(/^import\s+\{([^}]*)\}\s+from\s+"\.\/(\w+)\.js";?/gm, (_, names, mod) => `const {${names.replace(/\s+as\s+/g, ": ")}} = __m.${mod};`);
    src = src.replace(/^export\s+(async\s+function|function|const)\s+([\w$]+)/gm, (_, kw, n) => { exported.push(n); return `${kw} ${n}`; });
    src = src.replace(/^export\s+\{([^}]*)\};?/gm, (_, names) => { names.split(",").forEach((n) => exported.push(n.trim())); return ""; });
    out += `__m.${name} = (() => {\n${src}\nreturn {${[...new Set(exported)].join(",")}};\n})();\n`;
  }
  return out;
}

const tick = (ms = 30) => new Promise((r) => setTimeout(r, ms));

// Loads the app in a fresh window. `storage` seeds localStorage (simulating a reload in the same
// browser); `blockStorage` makes localStorage throw, as in a locked-down or sandboxed browser.
// `legacy` drops browser features the app must not depend on: IntersectionObserver, the async clipboard,
// AbortController, `inert` and fullscreen, as in older or locked-down browsers.
async function openApp({ storage = {}, blockStorage = false, confirm = () => true, legacy = false } = {}) {
  const html = fs.readFileSync(path.join(ROOT, "index.html"), "utf8").replace(/<script[^>]*><\/script>/, "");
  const dom = new JSDOM(html, { runScripts: "outside-only", pretendToBeVisual: true, url: BASE + "/" });
  const w = dom.window;
  const errors = [];
  const requests = [];
  w.addEventListener("error", (e) => errors.push(e.message));
  // jsdom's AbortSignal is not Node's, so the timeout signal is dropped here (the server always answers in tests).
  w.fetch = (url, opts) => { requests.push(String(url)); return fetch(new URL(url, BASE + "/").href, opts && { ...opts, signal: undefined }); };
  let clip = "";
  if (!legacy) Object.defineProperty(w.navigator, "clipboard", { value: { writeText: async (t) => { clip = t; } } });
  w.HTMLElement.prototype.scrollIntoView = function () {};
  w.confirm = confirm;
  w.URL.createObjectURL = () => "blob:x"; w.URL.revokeObjectURL = () => {};
  w.requestAnimationFrame = (f) => setTimeout(f, 0);
  if (legacy) {
    w.AbortController = undefined;
    Reflect.deleteProperty(w.HTMLElement.prototype, "inert");
    Object.defineProperty(w.document, "fullscreenEnabled", { value: false });
  } else {
    w.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
  }
  if (blockStorage) {
    Object.defineProperty(w, "localStorage", { configurable: true, get() { throw new w.DOMException("blocked", "SecurityError"); } });
  } else {
    for (const [k, v] of Object.entries(storage)) w.localStorage.setItem(k, v);
  }
  w.eval(bundle());
  await tick(300);
  const $ = (s) => w.document.querySelector(s);
  const $$ = (s) => [...w.document.querySelectorAll(s)];
  const click = (el) => el.dispatchEvent(new w.MouseEvent("click", { bubbles: true }));
  const dumpStorage = () => {
    const out = {};
    for (let i = 0; i < w.localStorage.length; i++) { const k = w.localStorage.key(i); out[k] = w.localStorage.getItem(k); }
    return out;
  };
  return { dom, w, $, $$, click, errors, requests, dumpStorage, clip: () => clip, close: () => w.close() };
}

function checker() {
  let failures = 0;
  const check = (cond, msg) => { if (!cond) { failures++; console.log("FAIL:", msg); } else console.log("ok  :", msg); };
  const finish = () => { console.log(failures ? failures + " FAILURES" : "ALL OK"); process.exit(failures ? 1 : 0); };
  return { check, finish };
}

module.exports = { BASE, ROOT, bundle, openApp, tick, checker };
