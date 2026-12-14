// Evidence rail: the untouched source documents with highlights, and the evidence inspector for whatever is
// selected (an analysis item, a brief entry, a conflict or a client-reply change).
import { $, h, icon, labelName, badge, priorityBadge, copyText } from "./dom.js";
import { state, itemById, docText, docLabel, briefEntryForItem, briefEntryById } from "./state.js";
import { renderTimeline } from "./timeline.js";

const where = (doc) => (!doc || doc === "request" ? "Original request" : docLabel(doc));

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
    const id = top.id || (cover.find((c) => c.id) || {}).id;
    const mark = h("mark", { class: top.cls, dataset: id ? { id } : {} });
    const kind = top.cls.replace("hl-", "");
    if (kind !== "selected") mark.append(h("span", { class: "sr-only" }, `[${labelName(kind)}] `));
    mark.append(document.createTextNode(chunk));
    if (id) mark.addEventListener("click", () => onPick(id));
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
  $("#doc-tabs").replaceChildren(
    ...(docs.length > 1
      ? docs.map((d) => h("button", {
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
  // Scroll only the source box (never the page) so the selected phrase is visible.
  const active = box.querySelector("mark.hl-selected");
  if (active) {
    const top = active.offsetTop;
    if (top < box.scrollTop || top > box.scrollTop + box.clientHeight - 40) box.scrollTop = Math.max(0, top - 40);
  }
}

export function markSelected() {
  const keys = state.selected ? state.selected.keys : [];
  document.querySelectorAll("[data-key]").forEach((el) => {
    const on = keys.includes(el.dataset.key);
    el.classList.toggle("selected", on);
  });
}

export function select(sel) {
  state.selected = sel;
  if (sel && sel.spans.length) state.activeDoc = sel.spans[0].doc || "request";
  renderSource();
  renderInspector();
  markSelected();
  window.dispatchEvent(new CustomEvent("br:selected"));
}

function verificationText(v, label) {
  if (label === "missing") return "No quotation exists, by design. Missing items never carry invented evidence.";
  if (!v) return "Not verified.";
  if (v.status === "verified") return "Verified — the quotation is an exact substring of the source text at these offsets.";
  if (v.status === "demoted") return "Demoted from Confirmed — " + v.reason;
  return v.status + (v.reason ? " — " + v.reason : "");
}

const BUDGET_TYPES = { fixed: "fixed amount", estimate: "estimate", maximum: "upper limit", minimum: "minimum", range: "range", stated: "amount stated (fixed or estimate not said)" };

// How BriefReady read a date, amount or count, including any assumption it had to make.
export function interpretationText(it) {
  const v = it.value || {};
  const parts = [];
  if (it.kind === "timeline") {
    if (v.date_kind === "explicit") parts.push("Explicit date");
    if (v.date_kind === "month_only") parts.push("Month only, no day given");
    if (v.date_kind === "ambiguous_format") parts.push("Date format is ambiguous");
    if (v.assumption) parts.push(v.assumption);
    if (v.time) parts.push(v.time_zone ? `Time zone: ${v.time_zone}` : "No time zone stated");
  } else if (it.kind === "budget" && v.budget_type) {
    parts.push(`Budget: ${BUDGET_TYPES[v.budget_type] || v.budget_type}`);
    parts.push(v.currency ? `currency ${v.currency}` : "currency not stated");
    if (v.approximate && v.budget_type !== "estimate") parts.push("approximate");
  } else if (it.kind === "quantity" && v.count_kind) {
    if (v.count_kind === "range") parts.push(`Range: ${v.min}–${v.max} ${v.unit}`);
    if (v.count_kind === "approximate") parts.push(`Approximate (“${v.qualifier}”), not an exact requirement`);
  }
  return parts.join(" · ");
}

function classification(it) {
  if (it.label === "missing") return "Nothing in the client’s messages covers this decision, so it stays open. BriefReady never invents a quotation for it.";
  if (it.label === "unclear") return it.explanation || "The client mentioned this, but not specifically enough to act on, so it stays Unclear.";
  const bits = [];
  if (it.kind === "negative" || it.kind === "exclusion") bits.push("The client explicitly ruled this out. A clear “no” is an answer, not missing information.");
  else bits.push("Stated explicitly by the client, so it is Confirmed. The quotation is the only evidence used.");
  if (it.status === "corrected") bits.push("It replaces an earlier statement that the client corrected.");
  if (it.doc && it.doc !== "request") bits.push(`It comes from ${docLabel(it.doc).toLowerCase()}.`);
  if (it.source === "ai") bits.push("It was found by the AI model and kept only because its quotation passed the same exact check.");
  if (it.source === "rules+model") bits.push("The rules engine and the AI model both found this, with the same reading.");
  return bits.join(" ");
}

function lineOf(doc, start) {
  const text = docText(doc || "request");
  if (start == null || !text) return null;
  return text.slice(0, start).split("\n").length;
}

const overlaps = (a, b) => a.doc === b.doc && a.start < b.end && b.start < a.end;

function relatedTensions(spans, itemId) {
  return (state.analysis.tensions || []).filter((t) => t.evidence.some((e) => (itemId && e.item_id === itemId) || spans.some((s) => overlaps(s, e))));
}

export function selectTension(t) {
  select({
    keys: ["tension:" + t.id, "brief:b-" + t.id], label: "tension", title: t.title, tensionId: t.id,
    spans: t.evidence.map((e) => ({ doc: e.doc, start: e.start, end: e.end })),
    evidence: t.evidence, verification: { status: "verified" }, why: t.why, question: t.question,
    note: t.type === "contradiction" ? "The client wrote two statements that cannot both hold." : "These often compete; it is worth a conversation, not proof of a problem.",
  });
}

export function selectAnalysisItem(it, briefItem) {
  if (!it) return;
  const entry = briefItem || briefEntryForItem(it.id);
  const keys = ["item:" + it.id, "brief:b-" + it.id];
  if (entry) keys.push("brief:" + entry.id);
  if (it.label === "missing") {
    return select({
      keys, label: "missing", title: it.category_label, spans: [], tbc: true, why: it.why_it_matters, itemId: it.id, entryId: entry && entry.id,
      priority: it.priority, verification: it.verification, classification: classification(it), question: it.question, category: it.category,
    });
  }
  const spans = [{ doc: it.doc, start: it.start, end: it.end }, ...(it.other_spans || []).map((o) => ({ doc: it.doc, ...o }))];
  select({
    keys, label: it.doc !== "request" && it.label === "confirmed" ? "reply" : it.label, title: it.category_label, quote: it.quote,
    start: it.start, end: it.end, doc: it.doc, spans, verification: it.verification, why: it.why_it_matters,
    note: entry && entry.edited ? "You edited this brief entry. The source quotation above is unchanged." : null,
    occurrences: it.occurrences, itemId: it.id, entryId: entry && entry.id, classification: classification(it),
    interpretation: interpretationText(it), question: it.label === "unclear" ? it.question : null, priority: it.label === "unclear" ? it.priority : null,
    earlier: (it.history || []).filter((e) => e && e.quote), category: it.category, corrected: it.status === "corrected",
  });
}

export function selectBriefItem(b) {
  if (b.source === "user" || b.label === "user") {
    return select({
      keys: ["brief:" + b.id], label: "user", title: "Added by you", spans: [], entryId: b.id,
      note: "This is your own addition, not a client statement, so it has no source quotation. It stays “awaiting confirmation” until the client agrees to it.",
    });
  }
  if (b.evidence) {
    const t = (state.analysis.tensions || []).find((x) => x.id === b.item_id);
    if (t) return selectTension(t);
    return select({
      keys: ["brief:" + b.id, "tension:" + b.item_id], label: "tension", title: b.text, entryId: b.id,
      spans: b.evidence.map((e) => ({ doc: e.doc, start: e.start, end: e.end })), evidence: b.evidence,
      verification: { status: "verified" }, why: "Both quotations are exact substrings of the source text.",
    });
  }
  const it = itemById(b.item_id);
  if (it) return selectAnalysisItem(it, b);
  if (b.quote && b.doc) {
    // A client statement the user added from a reply: its quotation is still shown and checked.
    return select({
      keys: ["brief:" + b.id], label: "reply", title: "Client statement added from a reply", entryId: b.id, quote: b.quote,
      start: b.start, end: b.end, doc: b.doc, spans: [{ doc: b.doc, start: b.start, end: b.end }],
      verification: { status: docText(b.doc).slice(b.start, b.end) === b.quote ? "verified" : "unverified" },
      classification: "The client wrote this in a reply and you chose to add it to the brief. It did not answer an open question.",
    });
  }
  select({ keys: ["brief:" + b.id], label: "unclear", title: b.text, spans: [], entryId: b.id, note: "No matching analysis item." });
}

export function selectPlaceholder(title) {
  select({ keys: [], label: "missing", title, spans: [], tbc: true, classification: "No client statement supports this section yet." });
}

// ------------------------------------------------------------------ inspector
function navButton(label, view, focus) {
  return h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => window.dispatchEvent(new CustomEvent("br:navigate", { detail: { view, focus } })) }, label);
}

function fact(term, ...desc) {
  return h("div", null, h("dt", null, term), h("dd", null, ...desc));
}

export function renderInspector() {
  const box = $("#inspector");
  if (!box) return;
  const sel = state.selected;
  box.className = "inspector" + (sel ? " is-" + (sel.label === "reply" ? "confirmed" : sel.label) : "");
  if (!sel) {
    box.replaceChildren(
      h("p", { class: "insp-kicker" }, "Evidence inspector"),
      h("div", { class: "insp-empty" },
        h("p", null, "Select a requirement, a brief entry or a highlighted phrase to see its exact quotation, where it sits in the message, and why it was classified that way.")));
    return;
  }
  const kids = [h("p", { class: "insp-kicker" }, "Evidence inspector"),
    h("div", { class: "insp-head" }, badge(sel.label), sel.priority ? priorityBadge(sel.priority) : null, sel.corrected ? badge("corrected") : null),
    h("h3", { class: "insp-title" }, sel.title || "")];

  if (sel.quote) {
    const line = lineOf(sel.doc, sel.start);
    kids.push(h("figure", { class: "insp-quote" },
      h("blockquote", null, "“" + sel.quote + "”"),
      sel.start != null ? h("figcaption", null,
        `Characters ${sel.start}–${sel.end} of the ${sel.doc && sel.doc !== "request" ? docLabel(sel.doc).toLowerCase() : "original request"}.`,
        line ? ` Line ${line}.` : "", sel.occurrences > 1 ? ` Appears ${sel.occurrences} times.` : "") : null));
  } else if (sel.evidence) {
    kids.push(h("div", { class: "insp-pair" }, sel.evidence.map((e, i) => h("figure", { class: "insp-quote" },
      h("blockquote", null, "“" + e.quote + "”"),
      h("figcaption", null, `Statement ${i + 1} · ${where(e.doc)}, characters ${e.start}–${e.end}`)))));
  } else if (sel.tbc) {
    kids.push(h("p", { class: "tbc" }, "To be confirmed — no supporting statement found."));
  }

  const facts = h("dl", { class: "insp-facts" });
  if (sel.quote || sel.label === "missing" || sel.evidence) facts.append(fact("Verification", verificationText(sel.verification, sel.label)));
  if (sel.classification) facts.append(fact("Why it is classified this way", sel.classification));
  if (sel.interpretation) facts.append(fact("Read as", sel.interpretation));
  if (sel.why) facts.append(fact(sel.label === "tension" ? "Why they may conflict" : "Why it matters", sel.why));
  if (sel.note) facts.append(fact("Note", sel.note));
  if (facts.children.length) kids.push(facts);

  if (sel.question) {
    kids.push(h("div", { class: "insp-question" },
      h("p", { class: "insp-label" }, "Ask the client"),
      h("p", { class: "insp-q" }, sel.question),
      h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => copyText(sel.question, "Question copied") }, icon("copy"), "Copy question")));
  }

  if (sel.earlier && sel.earlier.length) {
    kids.push(h("div", { class: "insp-block" }, h("p", { class: "insp-label" }, "Earlier evidence, kept for the record"),
      h("ul", { class: "insp-earlier", role: "list" }, sel.earlier.map((e) => h("li", null,
        h("span", { class: "quote-sm" }, "“" + e.quote + "”"), " ",
        h("span", { class: "meta" }, `${where(e.doc)}${e.event ? " · " + e.event : ""}${e.verified === false ? " · could not be verified" : ""}`))))));
  }

  if (state.analysis && (sel.spans.length || sel.itemId) && sel.label !== "tension") {
    const related = relatedTensions(sel.spans, sel.itemId);
    if (related.length) {
      kids.push(h("div", { class: "insp-block" }, h("p", { class: "insp-label" }, "Related conflicts"),
        h("ul", { class: "insp-related", role: "list" }, related.map((t) => h("li", null,
          h("button", { type: "button", class: "link-btn", onclick: () => selectTension(t) }, icon("conflict", "icon-sm"), t.title))))));
    }
  }

  const entry = sel.entryId ? briefEntryById(sel.entryId) : null;
  if (entry && entry.history && entry.history.length) {
    kids.push(h("div", { class: "insp-block" }, h("p", { class: "insp-label" }, "History of this requirement"), renderTimeline(entry.history)));
  }

  const nav = h("div", { class: "insp-actions" });
  if (sel.entryId && state.view !== "brief") nav.append(navButton("Open in the brief", "brief", `[data-bid="${sel.entryId}"] textarea`));
  if (sel.itemId && state.view !== "analysis") nav.append(navButton("Open in the analysis", "analysis", `[data-key="item:${sel.itemId}"] .item-main`));
  if (sel.tensionId && state.view !== "analysis") nav.append(navButton("Open in the analysis", "analysis", `[data-key="tension:${sel.tensionId}"] button`));
  if (nav.children.length) kids.push(nav);
  box.replaceChildren(...kids);
}
