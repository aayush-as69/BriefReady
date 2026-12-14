// Live demo on the landing page: calls the real /api/analyze endpoint. DOM text only (no innerHTML).
const $ = (s) => document.querySelector(s);
const el = (t, c, x) => { const n = document.createElement(t); if (c) n.className = c; if (x != null) n.textContent = x; return n; };
const ta = $("#demo-text"), out = $("#demo-out"), err = $("#demo-err"), btn = $("#demo-run");
const samples = document.querySelectorAll("[data-s]");

let pending;

samples.forEach((b) => b.addEventListener("click", () => {
  samples.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  ta.value = b.dataset.s;
  run();
}));
btn.addEventListener("click", run);
ta.addEventListener("input", () => {
  samples.forEach((x) => x.setAttribute("aria-pressed", "false"));
  cancelAnalysis();
  err.hidden = true;
  out.replaceChildren(el("p", "hint", "Analyse the edited message to see updated findings."));
});

function cancelAnalysis() {
  pending?.controller?.abort();
  pending = null;
  btn.disabled = false;
  btn.textContent = "Analyse this message";
}

async function run() {
  err.hidden = true;
  if (!ta.value.trim()) { err.textContent = "Paste a message or pick a sample first."; err.hidden = false; ta.focus(); return; }
  cancelAnalysis();
  const request = { controller: typeof AbortController === "function" ? new AbortController() : null };
  pending = request;
  btn.disabled = true; btn.textContent = "Analysing…";
  out.replaceChildren(el("p", "hint", "Reading the message and verifying quotations…"));
  try {
    const res = await fetch("/api/analyze", { signal: request.controller?.signal, method: "POST", headers: { "Content-Type": "application/json", "X-BriefReady": "1" }, body: JSON.stringify({ text: ta.value, use_ai: false }) });
    const r = await res.json().catch(() => ({}));
    if (!res.ok || !Array.isArray(r.items)) throw new Error(r.error || "The analysis failed. Please try again.");
    if (pending === request) show(r);
  } catch (e) {
    if (pending !== request) return;
    out.replaceChildren(el("p", "hint", "No result yet."));
    err.textContent = e.message === "Failed to fetch" ? "Could not reach the server. Check your connection and try again." : e.message;
    err.hidden = false;
  } finally {
    if (pending === request) cancelAnalysis();
  }
}

function row(kind, label, text, note) {
  const li = el("li");
  li.append(el("span", "badge badge-" + kind, label), el("span", "l-q" + (kind === "missing" ? " l-noquote" : ""), text));
  if (note) li.append(el("span", "meta", note));
  return li;
}

function show(r) {
  const c = r.counts || {}, tensions = r.tensions || [], items = r.items || [];
  const sum = el("div", "l-sum");
  [[c.confirmed, "confirmed"], [c.unclear, "unclear"], [c.missing, "missing"], [tensions.length, tensions.length === 1 ? "conflict" : "conflicts"]]
    .forEach(([n, t]) => { const d = el("div"); d.append(el("b", null, String(n || 0)), el("span", null, t)); sum.append(d); });
  const list = el("ul", "l-res");
  tensions.slice(0, 2).forEach((t) => list.append(row("tension", "Conflict", t.title, (t.evidence || []).map((e) => `“${e.quote}”`).join(" and "))));
  items.filter((i) => i.label === "confirmed").slice(0, 4).forEach((i) => list.append(row("confirmed", "Confirmed", `“${i.quote}”`, `${i.category_label} · quote verified`)));
  items.filter((i) => i.label === "unclear").slice(0, 3).forEach((i) => list.append(row("unclear", "Unclear", `“${i.quote}”`, i.question || "Needs a definition")));
  items.filter((i) => i.label === "missing").slice(0, 3).forEach((i) => list.append(row("missing", "Missing", i.category_label, "Not mentioned")));
  list.tabIndex = 0;
  list.setAttribute("aria-label", "Selected findings from the analysis");
  out.replaceChildren(sum, list);
}

// Only run the initial, public sample if the visitor reaches the demo. Never auto-submit typed text.
const first = document.querySelector("[data-s*='logo']");
if (first && !ta.value) {
  samples.forEach((sample) => sample.setAttribute("aria-pressed", String(sample === first)));
  ta.value = first.dataset.s;
  const observer = "IntersectionObserver" in window && new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    observer.disconnect();
    if (first.getAttribute("aria-pressed") === "true" && ta.value === first.dataset.s && !pending) run();
  });
  if (observer) observer.observe(ta);
  else run();
}
// The static, annotated example is separate from visitor input and the live analysis.
const proof = $(".proof");
const note = $("#proof-note");
const instruction = note.textContent;
const findings = proof.querySelectorAll("[data-finding]");
let pinned = "";
function trace(key) {
  proof.classList.toggle("tracing", Boolean(key));
  proof.querySelectorAll("[data-wire], [data-quote]").forEach((node) => {
    node.classList.toggle("selected", (node.dataset.wire || node.dataset.quote) === key);
  });
}
findings.forEach((button) => {
  const key = button.dataset.finding;
  button.addEventListener("pointerenter", (event) => {
    if (event.pointerType === "mouse") trace(key);
  });
  button.addEventListener("pointerleave", () => trace(pinned));
  button.addEventListener("focus", () => trace(key));
  button.addEventListener("blur", () => trace(pinned));
  button.addEventListener("click", () => {
    pinned = pinned === key ? "" : key;
    findings.forEach((item) => item.setAttribute("aria-pressed", String(item.dataset.finding === pinned)));
    trace(pinned);
    const quote = proof.querySelector("mark.selected");
    note.textContent = !pinned ? instruction : quote ? "Client wording · “" + quote.textContent + "”" :
      "The message gives no acceptance criteria. Ask how the client will approve the work.";
  });
});

// A reversible illustration of the May 10 correction, using the answer-back regression example.
const applyExample = $("#apply-example");
let applied = false;
applyExample.addEventListener("click", () => {
  applied = !applied;
  $("#decision-state").replaceChildren(applied ? "Updated deadline " : "Current deadline ", el("strong", "", applied ? "May 20" : "May 10"));
  applyExample.textContent = applied ? "Undo example" : "Apply example";
});

// Keep one matching screenshot visible even in browsers without exclusive details groups.
const steps = document.querySelectorAll(".steps details");
steps.forEach((step) => {
  step.querySelector("summary").addEventListener("click", (event) => {
    if (step.open) event.preventDefault();
    else steps.forEach((other) => { other.open = false; });
  });
});

const menu = $("#nav-toggle");
const closeNav = () => menu.setAttribute("aria-expanded", "false");
menu.addEventListener("click", () => menu.setAttribute("aria-expanded", String(menu.getAttribute("aria-expanded") !== "true")));
document.addEventListener("click", (event) => {
  if (!menu.contains(event.target)) closeNav();
});
document.addEventListener("focusin", (event) => {
  if (!event.target.closest("#nav-links, #nav-toggle")) closeNav();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    closeNav();
    menu.focus();
  }
});

// A plain MP4 link still works without JavaScript or native dialog support.
const tour = $("#product-tour");
const watch = $("#watch-tour");
if (typeof tour?.showModal === "function") {
  const video = tour.querySelector("video");
  const captions = video.querySelector("track");
  const error = tour.querySelector(".tour-error");

  watch.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    error.hidden = true;
    tour.showModal();
    // Attach both sources on demand, keeping media off the initial request path.
    if (!video.hasAttribute("src") || video.error) {
      captions.src = captions.dataset.src;
      video.src = watch.href;
    }
    video.play().catch(() => {
      // Keep the native play button available if the browser requires a second tap.
      if (video.error) error.hidden = false;
    });
  });

  video.addEventListener("error", () => { error.hidden = false; });
  tour.addEventListener("close", () => video.pause());
  tour.addEventListener("click", (event) => {
    if (event.target === tour || event.target.closest('a[href="#demo"]')) tour.close();
  });
}
