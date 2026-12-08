// Live demo on the landing page: calls the real /api/analyze endpoint. DOM text only (no innerHTML).
const $ = (s) => document.querySelector(s);
const el = (t, c, x) => { const n = document.createElement(t); if (c) n.className = c; if (x != null) n.textContent = x; return n; };
const ta = $("#demo-text"), out = $("#demo-out"), err = $("#demo-err"), btn = $("#demo-run");
const samples = document.querySelectorAll("[data-s]");

samples.forEach((b) => b.addEventListener("click", () => {
  samples.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  ta.value = b.dataset.s;
  run();
}));
btn.addEventListener("click", run);
ta.addEventListener("input", () => samples.forEach((x) => x.setAttribute("aria-pressed", "false")));

async function run() {
  err.hidden = true;
  if (!ta.value.trim()) { err.textContent = "Paste a message or pick a sample first."; err.hidden = false; ta.focus(); return; }
  btn.disabled = true; btn.textContent = "Analysing…";
  out.replaceChildren(el("p", "hint", "Reading the message and verifying quotations…"));
  try {
    const res = await fetch("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json", "X-BriefReady": "1" }, body: JSON.stringify({ text: ta.value, use_ai: false }) });
    const r = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(r.error || "The analysis failed. Please try again.");
    show(r);
  } catch (e) {
    out.replaceChildren(el("p", "hint", "No result yet."));
    err.textContent = e.message === "Failed to fetch" ? "Could not reach the server. Check your connection and try again." : e.message;
    err.hidden = false;
  } finally { btn.disabled = false; btn.textContent = "Analyse this message"; }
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
  const more = el("a", "btn btn-primary", "Open the full brief and questions"); more.href = "/app";
  out.replaceChildren(sum, list, more);
}

// Show a real analysis straight away so the panel is never empty.
const first = document.querySelector("[data-s*='logo']");
if (first) first.click();
