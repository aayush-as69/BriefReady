// Analysis view: summary, next step, the requirement register (Confirmed / Unclear / Missing / Retracted),
// conflicts and the top clarification questions.
import { $, h, icon, badge, priorityBadge, copyText, fmt, plural, emptyState, rerender } from "./dom.js";
import { state, counts, pushUndo } from "./state.js";
import { select, selectAnalysisItem, selectTension, interpretationText, markSelected } from "./source.js";

const PRIORITY_ORDER = { critical: 0, high: 1, medium: 2, low: 3 };
const byPosition = (a, b) => (a.doc || "").localeCompare(b.doc || "") || a.start - b.start;
const docName = (doc) => (doc === "request" ? "original request" : String(doc || "").replace("reply-", "client reply "));
const reveal = () => window.dispatchEvent(new CustomEvent("br:evidence", { detail: { open: true } }));
const navigate = (view, focus) => window.dispatchEvent(new CustomEvent("br:navigate", { detail: { view, focus } }));

export const openTensions = () => (state.analysis.tensions || []).filter((t) => !(state.tensionStatus || {})[t.id]);

function copyButton(text, label, okMessage) {
  return h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-label": label, onclick: () => copyText(text, okMessage) }, icon("copy"), "Copy");
}

// ------------------------------------------------------------------ header + summary
export function renderStatus() {
  const a = state.analysis;
  const c = counts();
  const mode = $("#mode-badge");
  mode.replaceChildren(icon("shield"), a.mode_label);
  mode.className = "pill pill-mode" + (a.mode === "rules_fallback" ? " fallback" : "");
  const vc = $("#verify-counter");
  vc.className = "pill pill-verify" + (c.verified === c.quoted ? "" : " bad");
  vc.replaceChildren(icon("check-circle"), `${c.verified}/${c.quoted} quotes verified`);

  const total = c.confirmed + c.unclear + c.missing;
  const conflicts = (a.tensions || []).length, open = openTensions().length;
  const stat = (key, n, label, sub, onclick) => h("button", { type: "button", class: "stat stat-" + key, onclick, "aria-pressed": String(state.filter === key) },
    h("span", { class: "stat-n" }, fmt(n)), h("span", { class: "stat-label" }, label), h("span", { class: "stat-sub" }, sub), h("span", { class: "sr-only" }, ". Show these"));
  const filterTo = (f) => () => { state.filter = state.filter === f ? "all" : f; rerender(); };
  const bar = h("div", { class: "composition", role: "img", "aria-label": `${c.confirmed} confirmed, ${c.unclear} unclear, ${c.missing} missing out of ${total} decisions and statements` },
    ...[["confirmed", c.confirmed], ["unclear", c.unclear], ["missing", c.missing]].map(([k, n]) => {
      const seg = h("span", { class: "comp-" + k });
      seg.style.flexGrow = String(n);
      return seg;
    }));
  $("#stats-strip").replaceChildren(
    h("div", { class: "stats" },
      stat("confirmed", c.confirmed, "Confirmed", "Directly stated", filterTo("confirmed")),
      stat("unclear", c.unclear, "Unclear", "Mentioned, undefined", filterTo("unclear")),
      stat("missing", c.missing, "Missing", "Never mentioned", filterTo("missing")),
      stat("conflict", open, "Conflicts", conflicts && open !== conflicts ? `${conflicts - open} handled` : "Worth discussing",
        () => document.getElementById("sec-tensions")?.scrollIntoView({ block: "start" }))),
    ...(total ? [bar] : []));

  let note = a.mode_note;
  if (a.privacy && (a.privacy.emails_detected || a.privacy.phones_detected)) {
    note += ` Contact details detected (${a.privacy.emails_detected} email, ${a.privacy.phones_detected} phone) would be masked before any AI call.`;
  }
  $("#mode-note").textContent = note;
  const dropped = (a.model_report && a.model_report.rejected) || [];
  $("#warnings").replaceChildren(...(a.warnings || []).map((w) => h("p", { class: "warning" }, icon("alert"), w)),
    ...(dropped.length ? [h("details", { class: "model-dropped" }, h("summary", null, `Show the ${plural(dropped.length, "dropped proposal")}`),
      h("ul", null, ...dropped.map((d) => h("li", null, h("q", null, d.quote || "(no quote)"), " ", h("span", { class: "hint" }, d.reason)))))] : []));
  renderNextAction();
}

function renderNextAction() {
  const box = $("#next-action");
  const open = openTensions().length;
  const qs = state.questions.filter((q) => q.text.trim() && !q.answered);
  const hi = qs.filter((q) => q.priority === "critical" || q.priority === "high").length;
  const [msg, view, cta] = open
    ? [`Resolve ${plural(open, "conflict")} first: the client’s own words disagree.`, "analysis-conflicts", "Review conflicts"]
    : qs.length
      ? [`Send ${plural(qs.length, "open question")} to the client${hi ? `, ${hi} of them high priority` : ""}.`, "questions", "Open questions"]
      : ["Nothing left to ask. Review the brief and export it.", "brief", "Open the brief"];
  box.hidden = false;
  box.replaceChildren(h("span", { class: "na-label" }, "Next step"), h("span", { class: "na-msg" }, msg),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => {
      if (view === "analysis-conflicts") document.getElementById("sec-tensions")?.scrollIntoView({ block: "start" });
      else navigate(view);
    } }, cta, icon("arrow", "icon-sm")));
}

// ------------------------------------------------------------------ register
// Kept across renders so typing in it never loses focus.
const registerSearch = h("input", { type: "search", id: "register-search", class: "input input-search", placeholder: "Search requirements…", "aria-label": "Search requirements", autocomplete: "off" });
let registerQuery = "";
registerSearch.addEventListener("input", () => { registerQuery = registerSearch.value.trim().toLowerCase(); rerender({ focusSelector: "#register-search" }); });

function matchesQuery(it) {
  if (!registerQuery) return true;
  return [it.quote, it.text, it.category_label, it.question].some((x) => x && x.toLowerCase().includes(registerQuery));
}

function itemRow(it) {
  const meta = [it.category_label];
  if (it.label !== "missing") {
    meta.push(`chars ${it.start}–${it.end}`);
    if (it.occurrences > 1) meta.push(`appears ${it.occurrences}×`);
    if (it.doc && it.doc !== "request") meta.push("from " + docName(it.doc));
    if (it.verified === true) meta.push("quote verified");
    if (it.source === "ai") meta.push("found by the AI model, verified");
    if (it.source === "rules+model") meta.push("rules and the AI model agree");
  } else meta.push("not mentioned");
  const flags = [];
  if (it.status === "corrected") flags.push(badge("corrected"));
  if (it.label === "missing") flags.push(priorityBadge(it.priority || "medium"));
  if (it.label === "confirmed" && (it.kind === "negative" || it.kind === "exclusion")) flags.push(h("span", { class: "flag" }, "explicit “no”"));
  const interp = it.label !== "missing" ? interpretationText(it) : "";
  const main = h("button", { type: "button", class: "item-main", "aria-describedby": null, onclick: () => { selectAnalysisItem(it); reveal(); } },
    h("span", { class: "item-status" }, badge(it.label)),
    h("span", { class: "item-text" },
      it.label === "missing"
        ? h("span", { class: "item-quote item-missing" }, it.text)
        : h("span", { class: "item-quote quote" }, "“" + it.quote + "”"),
      h("span", { class: "item-meta" }, meta.join(" · ")),
      interp ? h("span", { class: "item-interp" }, "Read as: " + interp) : null),
    flags.length ? h("span", { class: "item-flags" }, flags) : null);
  const li = h("li", { class: `item ${it.label}`, dataset: { key: "item:" + it.id } }, main);
  const earlier = (it.history || []).filter((e) => e && e.quote);
  if (earlier.length) {
    li.append(h("p", { class: "item-history" }, icon("history", "icon-sm"), "Earlier: " + earlier.map((e) =>
      `“${e.quote}” (${docName(e.doc)}${e.verified === false ? ", could not be verified" : ""})`).join(" → ")));
  }
  if (it.label !== "confirmed" && it.question) {
    li.append(h("div", { class: "item-ask" },
      h("span", { class: "item-ask-label" }, "Ask"), h("span", { class: "item-ask-q" }, it.question),
      copyButton(it.question, "Copy suggested question", "Question copied")));
  }
  return li;
}

const GROUPS = [
  ["confirmed", "Confirmed", "Stated explicitly, each with a verified quotation.", byPosition],
  ["unclear", "Unclear", "Mentioned but not defined. These stay unclear until the client says more.", byPosition],
  ["missing", "Missing", "Decisions the messages never mention. No quotation is invented for them.", (a, b) => PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority]],
];

export function renderAnalysis() {
  const items = state.analysis.items;
  const c = counts();
  const root = h("div", { class: "register-inner" });
  const filters = h("div", { class: "segmented", role: "group", "aria-label": "Filter requirements by classification" });
  [["all", "All", items.length], ["confirmed", "Confirmed", c.confirmed], ["unclear", "Unclear", c.unclear], ["missing", "Missing", c.missing]].forEach(([key, text, n]) => {
    filters.append(h("button", { type: "button", class: "chip chip-" + key, "aria-pressed": String(state.filter === key), onclick: () => { state.filter = key; rerender(); } },
      key !== "all" ? h("span", { class: "chip-dot", "aria-hidden": "true" }) : null, text, h("span", { class: "chip-n" }, String(n))));
  });
  root.append(h("div", { class: "register-toolbar" }, filters, registerSearch));

  let shown = 0;
  for (const [label, title, desc, sorter] of GROUPS) {
    if (state.filter !== "all" && state.filter !== label) continue;
    const list = items.filter((i) => i.label === label && matchesQuery(i)).sort(sorter);
    if (!list.length) continue;
    shown += list.length;
    root.append(h("section", { class: "register-group group-" + label, "aria-label": title },
      h("h3", { class: "group-title section-title" }, h("span", { class: "group-name" }, title), h("span", { class: "group-count" }, String(list.length)), h("span", { class: "group-desc" }, desc)),
      h("ul", { class: "items", role: "list" }, list.map(itemRow))));
  }
  const retracted = state.analysis.retracted || [];
  if (state.filter === "all" && retracted.length && !registerQuery) {
    shown += retracted.length;
    root.append(h("section", { class: "register-group group-retracted", "aria-label": "Retracted" },
      h("h3", { class: "group-title section-title" }, h("span", { class: "group-name" }, "Retracted — withdrawn by the client; kept for the record"), h("span", { class: "group-count" }, String(retracted.length))),
      h("ul", { class: "items", role: "list" }, retracted.map((r) => h("li", { class: "item retracted" },
        h("div", { class: "item-main item-static" },
          h("span", { class: "item-status" }, badge("retracted")),
          h("span", { class: "item-text" },
            h("span", { class: "item-quote quote retracted-quote" }, "“" + r.original.quote + "”"),
            h("span", { class: "item-meta" }, `${r.category_label} · originally in the ${docName(r.original.doc)}. Withdrawn in ${docName(r.retraction.doc)}: “${r.retraction.quote}”`))))))));
  }
  if (!shown) {
    root.append(registerQuery
      ? emptyState("No matching requirements", `Nothing in the analysis matches “${registerSearch.value.trim()}”.`)
      : emptyState("Nothing in this category", "Choose another filter to see the rest of the analysis."));
  }
  return root;
}

// ------------------------------------------------------------------ conflicts
const IMPACT = {
  contradiction: "Both statements cannot be delivered together. Left unresolved, expect rework, scope disputes or a failed acceptance check.",
  potential: "Could cause a missed deadline or a budget overrun if scope, time and cost are not aligned early.",
};

export function renderTensions() {
  const list = state.analysis.tensions || [];
  const root = h("div");
  if (!list.length) return root;
  state.tensionStatus = state.tensionStatus || {};
  root.append(h("ul", { class: "items conflicts", role: "list" }, list.map((t) => {
    const status = state.tensionStatus[t.id];
    const high = t.type === "contradiction";
    const set = (s) => () => { pushUndo(); if (s) state.tensionStatus[t.id] = s; else delete state.tensionStatus[t.id]; rerender({ focusSelector: `[data-key="tension:${t.id}"] .conflict-actions button` }); };
    return h("li", { class: "item tension" + (status ? " is-handled" : ""), dataset: { key: "tension:" + t.id } },
      h("div", { class: "conflict-head" },
        badge("tension", high ? "Direct contradiction" : "Potential tension"),
        h("strong", { class: "conflict-title" }, t.title),
        h("span", { class: "sev sev-" + (high ? "high" : "med") }, `Severity: ${high ? "High" : "Medium"}`)),
      h("div", { class: "ev-pair" }, t.evidence.map((e, i) => h("button", { type: "button", class: "ev-btn", onclick: () => { selectTension(t); reveal(); } },
        h("span", { class: "ev-meta" }, `Statement ${i + 1} · chars ${e.start}–${e.end} · `, h("span", { class: "nowrap" }, "quote verified")), h("span", { class: "quote" }, "“" + e.quote + "”")))),
      h("dl", { class: "conflict-facts" },
        h("div", null, h("dt", null, "Why they may conflict"), h("dd", null, t.why)),
        h("div", null, h("dt", null, "Potential impact"), h("dd", null, IMPACT[high ? "contradiction" : "potential"])),
        h("div", null, h("dt", null, "Clarification question"), h("dd", { class: "suggest" }, h("span", null, t.question), copyButton(t.question, "Copy clarification question", "Question copied")))),
      h("div", { class: "conflict-actions" }, status
        ? [h("span", { class: "meta" }, status === "resolved" ? "Marked resolved by you" : "Ignored by you"), h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: set(null) }, "Reopen")]
        : [h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: set("resolved") }, icon("check"), "Mark resolved"),
          h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: set("ignored") }, "Ignore")]));
  })));
  root.append(h("p", { class: "hint conflict-note" }, "Marking a conflict resolved only records your decision in this tab. It does not change the client’s statements; ask the client and apply their reply to update the brief."));
  return root;
}

// ------------------------------------------------------------------ top questions
export function renderTopQuestions() {
  const open = state.questions.filter((q) => q.text.trim() && !q.answered);
  const root = h("div", { class: "top-questions" });
  root.append(h("div", { class: "group-title section-title" },
    h("span", { class: "group-name", id: "top-q-title" }, "Ask the client first"), h("span", { class: "group-count" }, String(open.length)),
    h("span", { class: "group-desc" }, "The open decisions that block scoping, in priority order.")));
  if (!open.length) {
    root.append(emptyState("No open questions", "Everything BriefReady checks for is answered or covered."));
    return root;
  }
  root.append(h("ol", { class: "top-q-list" }, open.slice(0, 3).map((q) => h("li", null, priorityBadge(q.priority), h("span", null, q.text)))));
  root.append(h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => navigate("questions") },
    open.length > 3 ? `See all ${open.length} questions` : "Edit and send questions", icon("arrow", "icon-sm")));
  return root;
}

export { markSelected, select };
