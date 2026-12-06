// Left panel: the untouched original text with evidence highlights, plus the evidence inspector.
import { $, h, labelName, badge } from "./dom.js";
import { state, itemById, docText, docLabel } from "./state.js";

function segments(text, spans, onPick) {
  const frag = document.createDocumentFragment();
  const cuts = new Set([0, text.length]);
  spans.forEach((s) => {
    cuts.add(Math.max(0, s.start));
    cuts.add(Math.min(text.length, s.end));
  });
  const pts = [...cuts].sort((a, b) => a - b);
  const rank = { "hl-selected": 0, "hl-confirmed": 1, "hl-unclear": 2, "hl-tension": 3 };
  for (let i = 0; i < pts.length - 1; i++) {
    const [a, b] = [pts[i], pts[i + 1]];
    if (a === b) continue;
    const chunk = text.slice(a, b);
    const cover = spans.filter((s) => s.start <= a && s.end >= b);
    if (!cover.length) {
      frag.append(document.createTextNode(chunk));
      continue;
    }
    cover.sort((x, y) => rank[x.cls] - rank[y.cls]);
    const top = cover[0];
    const mark = h("mark", { class: top.cls, dataset: top.id ? { id: top.id } : {} });
    const kind = top.cls.replace("hl-", "");
    if (kind !== "selected") mark.append(h("span", { class: "sr-only" }, `[${labelName(kind)}] `));
    mark.append(document.createTextNode(chunk));
    if (top.id) mark.addEventListener("click", () => onPick(top.id));
    frag.append(mark);
  }
  return frag;
}

export function renderSource() {
  if (!state.analysis) return;
  const doc = state.activeDoc;
  const text = docText(doc);
  $("#source-title").textContent = docLabel(doc);

  const docs = ["request", ...state.replies.map((r) => r.id)];
  const tabs = $("#doc-tabs");
  tabs.replaceChildren(
    ...(docs.length > 1
      ? docs.map((d) =>
          h("button", {
            type: "button", class: "doc-tab", "aria-pressed": String(d === doc),
            onclick: () => { state.activeDoc = d; renderSource(); },
          }, docLabel(d)))
      : []),
  );

  const spans = [];
  if (state.showAll) {
    for (const it of state.analysis.items) {
      if (it.label === "missing" || it.doc !== doc || it.start == null) continue;
      spans.push({ start: it.start, end: it.end, cls: "hl-" + it.label, id: it.id });
      (it.other_spans || []).forEach((o) => spans.push({ start: o.start, end: o.end, cls: "hl-" + it.label, id: it.id }));
    }
  }
  const sel = state.selected;
  if (sel) sel.spans.filter((s) => s.doc === doc).forEach((s) => spans.push({ start: s.start, end: s.end, cls: "hl-selected" }));
  const box = $("#source-text");
  box.replaceChildren(segments(text, spans, (id) => selectAnalysisItem(itemById(id))));
  const active = box.querySelector("mark.hl-selected");
  if (active) active.scrollIntoView({ block: "nearest" });
}

export function markSelected() {
  const keys = state.selected ? state.selected.keys : [];
  document.querySelectorAll("[data-key]").forEach((el) => el.classList.toggle("selected", keys.includes(el.dataset.key)));
}

export function select(sel) {
  state.selected = sel;
  if (sel && sel.spans.length) state.activeDoc = sel.spans[0].doc || "request";
  renderSource();
  renderInspector();
  markSelected();
}

function verificationText(v, label) {
  if (label === "missing") return "No quotation exists, by design. Missing items never carry invented evidence.";
  if (!v) return "Not verified.";
  if (v.status === "verified") return "Verified — the quotation is an exact substring of the source text at these offsets.";
  if (v.status === "demoted") return "Demoted from Confirmed — " + v.reason;
  return v.status + (v.reason ? " — " + v.reason : "");
}

export function selectAnalysisItem(it, briefItem) {
  if (!it) return;
  const keys = ["item:" + it.id, "brief:b-" + it.id];
  if (it.label === "missing") {
    return select({
      keys, label: "missing", title: it.category_label, spans: [], tbc: true, why: it.why_it_matters,
      priority: it.priority, verification: it.verification,
    });
  }
  const spans = [{ doc: it.doc, start: it.start, end: it.end }, ...(it.other_spans || []).map((o) => ({ doc: it.doc, ...o }))];
  select({
    keys, label: it.doc !== "request" && it.label === "confirmed" ? "reply" : it.label, title: it.category_label, quote: it.quote,
    start: it.start, end: it.end, doc: it.doc, spans, verification: it.verification, why: it.why_it_matters,
    note: briefItem && briefItem.edited ? "You edited this brief entry. The source quotation above is unchanged." : null,
    occurrences: it.occurrences,
  });
}

export function selectBriefItem(b) {
  if (b.source === "user" || b.label === "user") {
    return select({
      keys: ["brief:" + b.id], label: "user", title: "User-added information", spans: [],
      note: "Added by you. This is not a client statement and has no source quotation.",
    });
  }
  if (b.evidence) {
    return select({
      keys: ["brief:" + b.id, "tension:" + b.item_id], label: "tension", title: b.text,
      spans: b.evidence.map((e) => ({ doc: e.doc, start: e.start, end: e.end })), quote: b.evidence.map((e) => e.quote).join("  ↔  "),
      verification: { status: "verified" }, why: "Both quotations are exact substrings of the source text.",
    });
  }
  const it = itemById(b.item_id);
  if (it) return selectAnalysisItem(it, b);
  select({ keys: ["brief:" + b.id], label: "unclear", title: b.text, spans: [], note: "No matching analysis item." });
}

export function selectPlaceholder(title) {
  select({ keys: [], label: "missing", title, spans: [], tbc: true });
}

export function renderInspector() {
  const box = $("#inspector");
  const sel = state.selected;
  box.className = "inspector" + (sel ? " " + (sel.label === "reply" ? "confirmed" : sel.label) : "");
  if (!sel) {
    box.replaceChildren(h("h3", { class: "inspector-title" }, "Evidence inspector"),
      h("p", { class: "hint" }, "Select any item, brief entry or highlighted phrase to see its exact quotation, classification and verification status."));
    return;
  }
  const kids = [h("h3", { class: "inspector-title" }, "Evidence inspector"), h("div", { class: "item-head" }, badge(sel.label), h("strong", null, sel.title || ""))];
  if (sel.quote) {
    kids.push(h("blockquote", null, "“" + sel.quote + "”"));
    if (sel.start != null) kids.push(h("p", { class: "kv" }, `Characters ${sel.start}–${sel.end} of the ${sel.doc && sel.doc !== "request" ? docLabel(sel.doc).toLowerCase() : "original request"}.` + (sel.occurrences > 1 ? ` Appears ${sel.occurrences} times.` : "")));
    kids.push(h("p", { class: "kv" }, "Verification: " + verificationText(sel.verification, sel.label)));
  } else if (sel.tbc) {
    kids.push(h("p", { class: "tbc" }, "To be confirmed — no supporting statement found."));
    if (sel.why) kids.push(h("p", { class: "kv" }, "Why it matters: " + sel.why));
  }
  if (sel.note) kids.push(h("p", { class: "kv" }, sel.note));
  box.replaceChildren(...kids);
}
