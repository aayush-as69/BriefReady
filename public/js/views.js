// Right panel: analysis, tensions, and client questions.
import { h, icon, badge, priorityBadge, copyText, toast, autosize } from "./dom.js";
import { state, pushUndo, uid, counts } from "./state.js";
import { select, selectAnalysisItem, markSelected } from "./source.js";

const PRIORITY_ORDER = { critical: 0, high: 1, medium: 2, low: 3 };

function copyButton(text, label, okMessage) {
  return h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-label": label, onclick: () => copyText(text, okMessage) }, icon("copy"), "Copy");
}

function quoteLine(it) {
  return h("span", { class: "quote" }, "“" + it.quote + "”");
}

const BUDGET_TYPES = { fixed: "fixed amount", estimate: "estimate", maximum: "upper limit", minimum: "minimum", range: "range", stated: "amount stated (fixed or estimate not said)" };

// How BriefReady read a date, amount or count, including any assumption it had to make.
export function interpretationNote(it) {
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
  return parts.length ? h("span", { class: "meta interp", style: "display:block" }, "Read as: " + parts.join(" · ")) : null;
}

function itemCard(it) {
  const head = h("span", { class: "item-head" }, badge(it.label), h("span", { class: "badge badge-cat" }, it.category_label));
  if (it.label === "missing") head.append(priorityBadge(it.priority || "medium"));
  if (it.verified === true && it.label !== "missing") head.append(h("span", { class: "meta" }, "✔ quote verified"));
  if (it.doc && it.doc !== "request") head.append(h("span", { class: "meta" }, "from " + it.doc.replace("reply-", "client reply ")));
  if (it.status === "corrected") head.append(badge("corrected"));
  if (it.label === "confirmed" && (it.kind === "negative" || it.kind === "exclusion")) head.append(h("span", { class: "meta" }, "explicit “no” answer"));
  const main = h("button", { type: "button", class: "item-main", onclick: () => selectAnalysisItem(it) },
    head,
    it.label === "missing" ? h("span", { class: "quote" }, it.text + " — not mentioned in the request") : quoteLine(it),
    it.label !== "missing"
      ? h("span", { class: "meta", style: "display:block" }, `chars ${it.start}–${it.end}` + (it.occurrences > 1 ? ` · appears ${it.occurrences}×` : "") + (it.source === "ai" ? " · suggested by AI, verified" : ""))
      : null,
    it.label !== "missing" ? interpretationNote(it) : null);
  const li = h("li", { class: `item ${it.label}`, dataset: { key: "item:" + it.id } }, main);
  const earlier = (it.history || []).filter((e) => e && e.quote);
  if (earlier.length) {
    li.append(h("p", { class: "meta history" }, "Earlier: " + earlier.map((e) =>
      `“${e.quote}” (${e.doc === "request" ? "original request" : String(e.doc).replace("reply-", "client reply ")}${e.verified === false ? ", could not be verified" : ""})`).join(" → ")));
  }
  if (it.label !== "confirmed") {
    const body = h("dl", { class: "item-body" });
    if (it.explanation) body.append(h("div", null, h("dt", null, "Why this is unclear"), h("dd", null, it.explanation)));
    if (it.why_it_matters) body.append(h("div", null, h("dt", null, "Why it matters"), h("dd", null, it.why_it_matters)));
    if (it.question) {
      body.append(h("div", null, h("dt", null, "Suggested question for the client"),
        h("dd", { class: "suggest" }, h("span", null, it.question), copyButton(it.question, "Copy suggested question", "Question copied"))));
    }
    li.append(body);
  }
  return li;
}

export function renderAnalysis() {
  const items = state.analysis.items;
  const c = counts();
  const root = h("div");
  const filters = h("div", { class: "filters", role: "group", "aria-label": "Filter items by classification" });
  [["all", `All (${items.length})`], ["confirmed", `Confirmed (${c.confirmed})`], ["unclear", `Unclear (${c.unclear})`], ["missing", `Missing (${c.missing})`]].forEach(([key, text]) => {
    filters.append(h("button", { type: "button", class: "chip", "aria-pressed": String(state.filter === key), onclick: () => { state.filter = key; window.dispatchEvent(new Event("br:render")); } }, text));
  });
  root.append(filters);

  const groups = [
    ["confirmed", "Confirmed — stated explicitly, with a verified quotation", (a, b) => (a.doc || "").localeCompare(b.doc || "") || a.start - b.start],
    ["unclear", "Unclear — mentioned but not defined", (a, b) => (a.doc || "").localeCompare(b.doc || "") || a.start - b.start],
    ["missing", "Missing — decisions the request never mentions", (a, b) => PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]],
  ];
  let shown = 0;
  for (const [label, title, sorter] of groups) {
    if (state.filter !== "all" && state.filter !== label) continue;
    const list = items.filter((i) => i.label === label).sort(sorter);
    if (!list.length) continue;
    shown += list.length;
    root.append(h("h3", { class: "section-title" }, badge(label), title));
    root.append(h("ul", { class: "items" }, list.map(itemCard)));
  }
  const retracted = state.analysis.retracted || [];
  if (state.filter === "all" && retracted.length) {
    shown += retracted.length;
    root.append(h("h3", { class: "section-title" }, badge("retracted"), "Retracted — withdrawn by the client; kept for the record"));
    root.append(h("ul", { class: "items" }, retracted.map((r) => h("li", { class: "item retracted" },
      h("div", { class: "item-body", style: "padding-top:8px" },
        h("span", { class: "item-head" }, badge("retracted"), h("span", { class: "badge badge-cat" }, r.category_label)),
        h("span", { class: "quote retracted-quote" }, "“" + r.original.quote + "”"),
        h("p", { class: "meta" }, `Originally in the ${r.original.doc === "request" ? "original request" : r.original.doc.replace("reply-", "client reply ")}. Withdrawn in ${r.retraction.doc.replace("reply-", "client reply ")}: “${r.retraction.quote}”`))))));
  }
  if (!shown) root.append(h("p", { class: "empty" }, "Nothing in this category."));
  return root;
}

export function renderTensions() {
  const list = state.analysis.tensions || [];
  const root = h("div");
  root.append(h("p", { class: "hint" }, "Potential tensions are requirements that often compete (for example a very short deadline and a large scope). A direct contradiction means the client wrote two statements that oppose each other. Neither means the project is impossible."));
  if (!list.length) {
    root.append(h("p", { class: "empty", style: "margin-top:12px" }, "No tensions were detected. This does not prove that none exist — it only means none matched BriefReady’s rules."));
    return root;
  }
  const ul = h("ul", { class: "items", style: "margin-top:12px" });
  list.forEach((t) => {
    const pick = () => select({
      keys: ["tension:" + t.id], label: "tension", title: t.title, spans: t.evidence.map((e) => ({ doc: e.doc, start: e.start, end: e.end })),
      quote: t.evidence.map((e) => e.quote).join("  ↔  "), verification: { status: "verified" }, why: t.why,
    });
    ul.append(h("li", { class: "item tension", dataset: { key: "tension:" + t.id } },
      h("div", { class: "item-body", style: "padding-top:10px" },
        h("div", { class: "item-head" }, badge("tension", t.type === "contradiction" ? "Direct contradiction" : "Potential tension"), h("strong", null, t.title)),
        h("div", { class: "ev-pair" }, t.evidence.map((e, i) => h("button", { type: "button", class: "ev-btn", onclick: pick }, h("span", { class: "meta", style: "display:block" }, `Statement ${i + 1} · chars ${e.start}–${e.end} · quote verified`), "“" + e.quote + "”"))),
        h("dl", { class: "item-body", style: "padding:0" },
          h("div", null, h("dt", null, "Why they may conflict"), h("dd", null, t.why)),
          h("div", null, h("dt", null, "Clarification question"), h("dd", { class: "suggest" }, h("span", null, t.question), copyButton(t.question, "Copy clarification question", "Question copied")))))));
  });
  root.append(ul);
  return root;
}

// -------------------------------------------------------------- questions
function questionItem(q, index) {
  const ta = h("textarea", { "aria-label": `Question ${index + 1}, editable`, rows: "2" });
  ta.value = q.text;
  ta.addEventListener("focus", () => { ta._undone = false; });
  ta.addEventListener("input", () => {
    if (!ta._undone) { pushUndo(); ta._undone = true; }
    q.text = ta.value;
    autosize(ta);
  });
  requestAnimationFrame(() => autosize(ta));
  return h("li", { class: "q-item" },
    h("div", { class: "q-top" },
      h("span", { class: "item-head" }, priorityBadge(q.priority), h("span", { class: "meta" }, q.meaning || "Added by you")),
      h("span", { class: "q-actions" },
        copyButton(q.text, `Copy question ${index + 1}`, "Question copied"),
        h("button", { type: "button", class: "btn btn-danger-ghost btn-sm", "aria-label": `Delete question ${index + 1}`, onclick: () => { pushUndo(); state.questions.splice(index, 1); toast("Question removed. Use Undo in the Brief tab to restore."); window.dispatchEvent(new Event("br:render")); } }, icon("trash")))),
    ta);
}

export function questionsText() {
  return state.questions.filter((q) => q.text.trim()).map((q, i) => `${i + 1}. ${q.text.trim()}`).join("\n");
}

export function renderQuestions() {
  const root = h("div");
  root.append(h("div", { class: "toolbar" },
    h("button", { type: "button", class: "btn btn-primary btn-sm", id: "copy-all-questions", onclick: () => copyText(questionsText(), "All questions copied") }, icon("copy"), "Copy all questions"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => {
      pushUndo();
      state.questions.push({ id: uid("q"), key: uid("user"), text: "", priority: "medium", meaning: "" });
      window.dispatchEvent(new CustomEvent("br:render", { detail: { focusLast: ".q-item:last-child textarea" } }));
    } }, icon("plus"), "Add your own question"),
    h("span", { class: "hint" }, "Ordered by blocking impact. Edit any question before you send it.")));
  if (!state.questions.length) {
    root.append(h("p", { class: "empty" }, "No open questions. Everything BriefReady checks for is covered by the request."));
  } else {
    root.append(h("ol", { class: "items", style: "list-style:none;padding:0" }, state.questions.map(questionItem)));
  }
  if (state.deferred.length) {
    root.append(h("details", { class: "more" },
      h("summary", null, `${state.deferred.length} lower-priority question${state.deferred.length > 1 ? "s" : ""} not shown`),
      h("ul", { class: "items", style: "margin-top:8px" }, state.deferred.map((q, i) =>
        h("li", { class: "q-item" },
          h("div", { class: "q-top" }, priorityBadge(q.priority),
            h("button", { type: "button", class: "btn btn-secondary btn-sm", "aria-label": `Add to the question list: ${q.text.slice(0, 80)}`, onclick: () => {
              pushUndo();
              state.questions.push({ ...q, text: q.text });
              state.deferred.splice(i, 1);
              window.dispatchEvent(new Event("br:render"));
            } }, icon("plus"), "Add to list")),
          h("p", null, q.text))))));
  }
  return root;
}

export { markSelected };
