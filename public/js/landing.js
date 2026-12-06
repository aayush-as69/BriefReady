// Live demo on the landing page: calls the real /api/analyze endpoint. DOM text only (no innerHTML).
const $ = (s) => document.querySelector(s);
const el = (t, c, x) => { const n = document.createElement(t); if (c) n.className = c; if (x != null) n.textContent = x; return n; };
const ta = $("#demo-text"), out = $("#demo-out"), err = $("#demo-err"), btn = $("#demo-run");
document.querySelectorAll("[data-s]").forEach((b) => b.addEventListener("click", () => { document.querySelectorAll("[data-s]").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); ta.value = b.dataset.s; run(); }));
btn.addEventListener("click", run);
async function run() {
  err.hidden = true;
  if (!ta.value.trim()) { err.textContent = "Paste a message or pick a sample first."; err.hidden = false; ta.focus(); return; }
  btn.disabled = true; btn.textContent = "Analysing…"; out.replaceChildren(el("p", "empty", "Reading the message and verifying quotations…"));
  try {
    const res = await fetch("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json", "X-BriefReady": "1" }, body: JSON.stringify({ text: ta.value, use_ai: false }) });
    const r = await res.json();
    if (!res.ok) throw new Error(r.error || "The analysis failed. Please try again.");
    show(r);
  } catch (e) { out.replaceChildren(el("p", "empty", "")); err.textContent = e.message; err.hidden = false; }
  finally { btn.disabled = false; btn.textContent = "Analyse this message"; }
}
function row(kind, label, text, note) {
  const r = el("div", "row " + kind); r.append(el("b", null, label), el("span", null, text)); if (note) r.append(el("small", null, note)); return r;
}
function show(r) {
  const c = r.counts, box = el("div", "live-res");
  const sum = el("div", "live-sum");
  [["c", c.confirmed, "Confirmed"], ["u", c.unclear, "Unclear"], ["m", c.missing, "Missing"], ["x", (r.tensions || []).length, "Conflicts"]].forEach(([k, n, t]) => sum.append(el("span", "pill " + k, `${n} ${t}`)));
  box.append(sum);
  (r.tensions || []).slice(0, 2).forEach((t) => box.append(row("x", "Conflict", t.title, t.evidence.map((e) => `“${e.quote}”`).join(" ↔ "))));
  r.items.filter((i) => i.label === "confirmed").slice(0, 4).forEach((i) => box.append(row("c", "Confirmed", `“${i.quote}”`, i.category_label)));
  r.items.filter((i) => i.label === "unclear").slice(0, 3).forEach((i) => box.append(row("u", "Unclear", `“${i.quote}”`, i.question || "needs a definition")));
  r.items.filter((i) => i.label === "missing").slice(0, 3).forEach((i) => box.append(row("m", "Missing", i.category_label, "not mentioned")));
  const more = el("a", "btn btn-primary", "Open the full brief and questions →"); more.href = "/app";
  box.append(more); out.replaceChildren(box);
}

// Show a real analysis immediately so the panel is never empty.
document.querySelector("[data-s*='logo']").click();
