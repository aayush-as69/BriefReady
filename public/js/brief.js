// Brief editor: a document with an outline, search and filters, priorities, moving between sections,
// per-requirement history and original-wording restoration, plus the deliverables checklist.
import { $, $$, h, icon, badge, toast, autosize, emptyState, plural, rerender, scrollBehavior, timeText } from "./dom.js";
import { state, pushUndo, uid, counts, itemById, entryStatus, STATUS_TEXT, logEvent, originEvent } from "./state.js";
import { selectBriefItem, selectPlaceholder, selectAnalysisItem } from "./source.js";
import { runExport, projectName } from "./export.js";
import { openSignOff, openBulkSignOff, activeAcks, currentAcks } from "./signoff.js";
import { isDecision } from "./decisions.js";

export const IMPORTANCE = [["", "No priority"], ["must", "Must have"], ["should", "Should have"], ["could", "Could have"]];
const IMPORTANCE_NAME = Object.fromEntries(IMPORTANCE);
const STATUS_TAG = { client: "confirmed", edited: "edited", unresolved: null, awaiting: "user" };
const FILTERS = [["all", "All"], ["client", "Client wording"], ["edited", "Edited"], ["unresolved", "Unresolved"], ["awaiting", "Awaiting confirmation"], ["must", "Must have"]];

let bFilter = "all", bQuery = "";
const collapsed = new Set(); // section keys the user collapsed; in memory only
const expanded = new Set(); // empty sections the user opened
// Kept across renders so typing in it never loses focus.
const briefSearch = h("input", { type: "search", id: "brief-search", class: "input input-search", placeholder: "Search the brief…", "aria-label": "Search brief entries", autocomplete: "off" });
briefSearch.addEventListener("input", () => { bQuery = briefSearch.value.trim().toLowerCase(); applyBriefFilter(); });

export function focusBriefSearch() {
  briefSearch.focus();
  briefSearch.select();
}

function isOpen(sec) {
  if (collapsed.has(sec.key)) return false;
  return sec.items.length > 0 || expanded.has(sec.key);
}

function statusBadge(b) {
  const status = entryStatus(b);
  if (status === "unresolved") return badge(b.label);
  if (b.label === "reply" && status === "client") return badge("reply", "Client wording · reply");
  return badge(STATUS_TAG[status], status === "awaiting" && b.label === "user" ? "Added by you" : STATUS_TEXT[status]);
}

// ------------------------------------------------------------------ moving and reordering
function moveToSection(sec, index, key) {
  const target = state.brief.sections.find((s) => s.key === key);
  if (!target || target === sec) return;
  pushUndo();
  const [item] = sec.items.splice(index, 1);
  target.items.push(item);
  logEvent(item, { type: "moved", by: "you", from: sec.title, to: target.title });
  collapsed.delete(target.key);
  toast(`Moved to “${target.title}”. Use Undo to move it back.`);
  rerender({ focusSelector: `[data-bid="${item.id}"] textarea` });
}

function reorder(sec, index, dir, focusCls) {
  const j = index + dir;
  if (j < 0 || j >= sec.items.length) return;
  pushUndo();
  const item = sec.items[index];
  [sec.items[index], sec.items[j]] = [sec.items[j], sec.items[index]];
  if (!focusCls) toast(dir < 0 ? "Moved up" : "Moved down");
  rerender({ focusSelector: `[data-bid="${item.id}"] ${focusCls ? "." + focusCls : "textarea"}` });
}

// After an editing session the row's status, edit marker and change count are redrawn in place. A full
// re-render would move focus away from wherever the user just tabbed or clicked to.
// The textarea itself is never replaced, so typing, the caret and focus are not disturbed.
function refreshRow(row, sec, item, index) {
  if (!row || !row.isConnected) return;
  const fresh = briefRow(sec, item, index);
  row.className = fresh.className;
  for (const part of [".b-line", ".b-meta"]) {
    const old = row.querySelector(part), next = fresh.querySelector(part);
    if (!old || !next) continue;
    const active = document.activeElement;
    const cls = active && old.contains(active) && [...active.classList].find((c) => /^b-/.test(c));
    old.replaceWith(next);
    if (cls) { const again = next.querySelector("." + cls); if (again) again.focus({ preventScroll: true }); }
  }
  window.dispatchEvent(new CustomEvent("br:edited"));
}

// ------------------------------------------------------------------ one entry
function briefRow(sec, item, index) {
  const ta = h("textarea", { rows: "1", class: "b-text", "aria-label": `${sec.title}: entry ${index + 1}` });
  ta.value = item.text;
  ta.addEventListener("focus", () => {
    ta._undone = false;
    ta._before = item.text;
    selectBriefItem(item);
  });
  ta.addEventListener("input", () => {
    if (!ta._undone) { pushUndo(); ta._undone = true; }
    if (item.source !== "user" && item.original == null) item.original = item.text; // the wording before the first edit
    item.text = ta.value;
    const becameEdited = item.source !== "user" && !item.edited;
    if (item.source !== "user") item.edited = true;
    autosize(ta);
    // Show "Edited by you" at once, not on leaving the field, so the layout does not shift under the next click.
    if (becameEdited) refreshRow(ta.closest(".b-item"), sec, item, index);
    else window.dispatchEvent(new CustomEvent("br:edited"));
  });
  // One history event per editing session (on leaving the field), not per keystroke.
  ta.addEventListener("change", () => {
    if (ta._before != null && ta._before !== item.text) {
      if (item.source === "user" && !ta._before) {
        const origin = (item.history || []).find((e) => e.type === "added");
        if (origin) origin.to = item.text;
      } else logEvent(item, { type: "edited", by: "you", from: ta._before, to: item.text });
      refreshRow(ta.closest(".b-item"), sec, item, index);
    }
    ta._before = item.text;
  });
  ta.addEventListener("keydown", (e) => {
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
      e.preventDefault();
      reorder(sec, index, e.key === "ArrowUp" ? -1 : 1);
    }
  });
  requestAnimationFrame(() => autosize(ta));

  const sectionSelect = h("select", { class: "select-sm b-move", "aria-label": `Move “${item.text.slice(0, 40) || "entry"}” to another section` },
    state.brief.sections.map((s) => h("option", { value: s.key, selected: s.key === sec.key }, s.key === sec.key ? `In: ${s.title}` : `Move to: ${s.title}`)));
  sectionSelect.addEventListener("change", () => moveToSection(sec, index, sectionSelect.value));
  const importance = h("select", { class: "select-sm b-importance", "aria-label": "Priority of this entry" },
    IMPORTANCE.map(([v, t]) => h("option", { value: v, selected: (item.importance || "") === v }, t)));
  importance.addEventListener("change", () => {
    pushUndo();
    item.importance = importance.value || undefined;
    logEvent(item, { type: "priority", by: "you", to: item.importance || "" });
    rerender({ focusSelector: `[data-bid="${item.id}"] .b-importance` });
  });
  const restore = item.edited && item.original != null && item.original !== item.text
    ? h("button", { type: "button", class: "btn btn-ghost btn-sm b-restore", onclick: () => {
      pushUndo();
      logEvent(item, { type: "restored", by: "you", from: item.text, to: item.original });
      item.text = item.original; item.edited = false; delete item.original;
      toast("Original wording restored");
      rerender({ focusSelector: `[data-bid="${item.id}"] textarea` });
    } }, icon("restore"), "Restore original wording")
    : null;
  const btn = (cls, ic, label, fn, disabled) =>
    h("button", { type: "button", class: `btn btn-ghost btn-icon ${cls}`, "aria-label": label, "data-tip": label, disabled: disabled || false, onclick: fn }, icon(ic));
  const status = entryStatus(item);
  const changes = (item.history || []).filter((e) => e.type !== "extracted" && e.type !== "added").length;
  const cls = `b-item ${item.label} st-${status}${item.edited ? " edited" : ""}${item.importance ? " imp-" + item.importance : ""}`;
  const source = item.quote && item.label !== "user" && item.label !== "missing"
    ? (item.edited
      ? h("span", { class: "edited-tag" }, "Edited by you · source quote: “" + item.quote + "”")
      : item.label === "unclear" || item.label === "tension" ? null : h("span", { class: "b-source" }, "Source: “" + item.quote + "”"))
    : item.edited ? h("span", { class: "edited-tag" }, "Edited by you") : null;
  return h("div", { class: cls, dataset: { bid: item.id, key: "brief:" + item.id } },
    h("div", { class: "b-main" }, ta,
      h("div", { class: "b-line" }, statusBadge(item), item.importance ? h("span", { class: "imp-tag imp-tag-" + item.importance }, IMPORTANCE_NAME[item.importance]) : null, source, signOffButton(item)),
      h("div", { class: "b-meta" }, importance, sectionSelect, restore,
        changes ? h("button", { type: "button", class: "btn btn-ghost btn-sm b-history", onclick: () => { selectBriefItem(item); window.dispatchEvent(new CustomEvent("br:evidence", { detail: { open: true } })); } },
          icon("history"), plural(changes, "change")) : null)),
    h("div", { class: "b-controls" },
      btn("btn-locate", "target", "Show source evidence for this entry", () => { selectBriefItem(item); window.dispatchEvent(new CustomEvent("br:evidence", { detail: { open: true } })); }),
      btn("btn-up", "up", "Move up", () => reorder(sec, index, -1, "btn-up"), index === 0),
      btn("btn-down", "down", "Move down", () => reorder(sec, index, 1, "btn-down"), index === sec.items.length - 1),
      btn("btn-delete btn-danger-ghost", "trash", "Delete this entry", () => {
        pushUndo();
        sec.items.splice(index, 1);
        toast("Entry deleted. Use Undo to restore it.");
        rerender();
      })));
}

// Sign-off state of one entry, and the way to record or withdraw one. Open questions cannot be signed off.
function signOffButton(item) {
  if (!isDecision(item)) return null;
  const active = activeAcks(item), current = currentAcks(item);
  const label = current.length ? "Signed off by " + current.map((a) => a.name).join(", ")
    : active.length ? "Sign-off is for an earlier wording" : "Sign off";
  return h("button", { type: "button", class: "btn btn-ghost btn-sm b-ack" + (current.length ? " is-signed" : active.length ? " is-stale" : ""),
    onclick: () => openSignOff(item) }, icon(current.length ? "check-circle" : "check"), label);
}

function briefSection(sec, n) {
  const open = isOpen(sec);
  const body = h("div", { class: "b-body", id: "bb-" + sec.key, hidden: !open });
  if (!sec.items.length) {
    body.append(h("button", { type: "button", class: "b-tbc", onclick: () => selectPlaceholder(sec.title) }, "To be confirmed — no supporting statement found."));
  }
  sec.items.forEach((item, i) => body.append(briefRow(sec, item, i)));
  const toggle = h("button", { type: "button", class: "b-toggle", "aria-expanded": String(open), "aria-controls": "bb-" + sec.key, "aria-label": `${open ? "Collapse" : "Expand"} ${sec.title}`,
    onclick: () => {
      if (open) { collapsed.add(sec.key); expanded.delete(sec.key); } else { collapsed.delete(sec.key); expanded.add(sec.key); }
      rerender({ focusSelector: `[data-bsec="${sec.key}"] .b-toggle` });
    } }, icon(open ? "down" : "right"));
  return h("section", { class: "b-section" + (open ? "" : " collapsed") + (sec.items.length ? "" : " is-empty"), id: "bs-" + sec.key, "aria-labelledby": "bh-" + sec.key, dataset: { bsec: sec.key } },
    h("div", { class: "b-head" },
      toggle,
      h("h3", { id: "bh-" + sec.key }, h("span", { class: "b-num", "aria-hidden": "true" }, String(n).padStart(2, "0")), sec.title,
        h("span", { class: "b-count" }, sec.items.length ? String(sec.items.length) : "to confirm")),
      h("span", { class: "b-head-actions" },
        h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-label": `Copy section: ${sec.title}`, onclick: () => runExport("txt", sec.key, "copy") }, icon("copy"), h("span", { class: "btn-text" }, "Copy")),
        h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-label": `Add requirement to ${sec.title}`, onclick: () => {
          pushUndo();
          const entry = { id: uid("u"), item_id: null, text: "", label: "user", source: "user", quote: null, start: null, end: null, doc: null, edited: false };
          entry.history = [{ at: Date.now(), ...originEvent(entry) }];
          sec.items.push(entry);
          collapsed.delete(sec.key);
          rerender({ focusSelector: `[data-bid="${entry.id}"] textarea` });
        } }, icon("plus"), h("span", { class: "btn-text" }, "Add requirement")))),
    body);
}

// ------------------------------------------------------------------ outline + document
function outline() {
  const secs = state.brief.sections;
  const done = secs.filter((s) => s.items.some((b) => entryStatus(b) === "client" || entryStatus(b) === "edited")).length;
  return h("nav", { class: "brief-outline", "aria-label": "Brief sections" },
    h("p", { class: "outline-title" }, "Sections"),
    h("ol", { class: "outline-list", role: "list" }, secs.map((s, i) => {
      const unresolved = s.items.filter((b) => entryStatus(b) === "unresolved").length;
      const backed = s.items.some((b) => entryStatus(b) === "client" || entryStatus(b) === "edited");
      return h("li", null, h("a", { href: "#bs-" + s.key, class: "outline-link" + (backed ? " is-backed" : s.items.length ? "" : " is-empty"), onclick: (e) => {
        e.preventDefault();
        collapsed.delete(s.key);
        if (!s.items.length) expanded.add(s.key);
        rerender();
        document.getElementById("bs-" + s.key)?.scrollIntoView({ behavior: scrollBehavior(), block: "start" });
        document.querySelector(`[data-bsec="${s.key}"] .b-toggle`)?.focus({ preventScroll: true });
      } },
      h("span", { class: "outline-n", "aria-hidden": "true" }, String(i + 1).padStart(2, "0")), h("span", { class: "outline-name" }, s.title),
      h("span", { class: "outline-count" }, s.items.length ? String(s.items.length) : "–"),
      unresolved ? h("span", { class: "sr-only" }, `, ${unresolved} unresolved`) : null));
    })),
    h("div", { class: "outline-progress" },
      h("p", { class: "meta" }, `${done} of ${secs.length} sections have client-backed content`),
      h("div", { class: "progress", role: "progressbar", "aria-label": "Sections with client-backed content", "aria-valuenow": String(done), "aria-valuemin": "0", "aria-valuemax": String(secs.length) },
        (() => { const bar = h("span"); bar.style.width = (secs.length ? Math.round((done / secs.length) * 100) : 0) + "%"; return bar; })())));
}

function docHeader() {
  const c = counts();
  const entries = state.brief.sections.flatMap((s) => s.items);
  const tally = { client: 0, edited: 0, unresolved: 0, awaiting: 0 };
  entries.forEach((b) => { tally[entryStatus(b)] += 1; });
  return h("header", { class: "doc-head" },
    h("p", { class: "doc-kicker" }, "Project brief"),
    h("p", { class: "doc-title" }, projectName()),
    (() => {
      const settled = entries.filter((b) => isDecision(b) && b.text.trim());
      const signed = settled.filter((b) => currentAcks(b).length).length;
      return h("p", { class: "doc-signoff" }, h("span", { class: "meta tnum" }, `${signed} of ${plural(settled.length, "settled requirement")} signed off`),
        h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-bulk-signoff", onclick: () => openBulkSignOff() }, icon("check"), "Sign off the brief…"));
    })(),
    h("dl", { class: "doc-meta" },
      h("div", null, h("dt", null, "Prepared"), h("dd", null, timeText(Date.now(), true).split(",")[0] || "Today")),
      h("div", null, h("dt", null, "Source"), h("dd", null, state.replies.length ? `Original request + ${plural(state.replies.length, "client reply", "client replies")}` : "Original request")),
      h("div", null, h("dt", null, "Quotes verified"), h("dd", { class: "tnum" }, `${c.verified} / ${c.quoted}`)),
      h("div", null, h("dt", null, "Analysis"), h("dd", null, state.analysis.mode_label))),
    h("ul", { class: "doc-legend", role: "list", "aria-label": "Entry status" },
      [["client", "confirmed", "Client wording"], ["edited", "edited", "Edited by you"], ["unresolved", "unclear", "Unresolved"], ["awaiting", "user", "Awaiting confirmation"]].map(([k, cls, label]) =>
        h("li", null, h("span", { class: "legend-swatch sw-" + cls, "aria-hidden": "true" }), label, h("span", { class: "legend-n" }, String(tally[k]))))));
}

export function renderBrief() {
  const root = h("div", { class: "brief-layout", "data-bsec-root": "1" });
  const searching = document.activeElement === briefSearch, caret = briefSearch.selectionStart ?? briefSearch.value.length;
  const allCollapsed = state.brief.sections.every((s) => !isOpen(s));
  const tools = h("div", { class: "brief-progress brief-toolbar" },
    h("div", { class: "segmented", role: "group", "aria-label": "Filter brief by status" },
      FILTERS.map(([k, t]) => h("button", { type: "button", class: "chip", "aria-pressed": String(bFilter === k), onclick: () => { bFilter = k; rerender(); } }, t))),
    briefSearch,
    h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => {
      state.brief.sections.forEach((s) => { if (allCollapsed) { collapsed.delete(s.key); expanded.add(s.key); } else { collapsed.add(s.key); expanded.delete(s.key); } });
      rerender();
    } }, allCollapsed ? "Expand all" : "Collapse all"),
    h("p", { class: "empty", id: "brief-filter-empty", role: "status", hidden: true }));
  const doc = h("article", { class: "doc-page", "aria-label": "Brief document" }, docHeader());
  state.brief.sections.forEach((sec, i) => doc.append(briefSection(sec, i + 1)));
  root.append(outline(), h("div", { class: "brief-main" }, tools, doc));
  if (searching) requestAnimationFrame(() => { briefSearch.focus(); briefSearch.setSelectionRange(caret, caret); });
  applyBriefFilterIn(root);
  return root;
}

// Filtering only hides rows on screen. Copy and export always include the whole brief.
function applyBriefFilterIn(root) {
  const secs = $$(".b-section", root);
  const match = (r) => {
    const st = bFilter === "all" || (bFilter === "must" ? r.classList.contains("imp-must") : r.classList.contains("st-" + bFilter));
    return st && (!bQuery || ($("textarea", r)?.value || "").toLowerCase().includes(bQuery));
  };
  const filtering = bFilter !== "all" || !!bQuery;
  $$(".b-item", root).forEach((r) => { r.hidden = !match(r); });
  secs.forEach((sec) => {
    const tbc = $(".b-tbc", sec), tbcShown = (bFilter === "all" || bFilter === "unresolved") && !bQuery;
    if (tbc) tbc.hidden = !tbcShown;
    const vis = $$(".b-item", sec).some((r) => !r.hidden) || (tbc && tbcShown);
    sec.classList.toggle("f-empty", filtering && !vis);
    if (filtering && vis) { const body = $(".b-body", sec); if (body) body.hidden = false; }
  });
  const empty = $("#brief-filter-empty", root);
  if (empty) {
    const none = secs.length && filtering && secs.every((s) => s.classList.contains("f-empty"));
    empty.hidden = !none;
    empty.textContent = none ? (bQuery ? `No brief entries match “${briefSearch.value.trim()}”.` : "No requirements have this status yet.") : "";
  }
}

function applyBriefFilter() {
  const root = $("#brief-body .brief-layout");
  if (root) applyBriefFilterIn(root);
}

// ------------------------------------------------------------------ checklist
function checkRow(k, index) {
  const cb = h("input", { type: "checkbox", id: "chk-" + k.id, "aria-label": `Mark “${k.name || "item"}” complete` });
  cb.checked = k.done;
  cb.addEventListener("change", () => { pushUndo(); k.done = cb.checked; rerender({ focusSelector: "#chk-" + k.id }); });
  const desc = h("input", { type: "text", class: "input input-quiet", placeholder: "Add a note (optional)", "aria-label": `Note for ${k.name || "item"}` });
  desc.value = k.description;
  desc.addEventListener("focus", () => { desc._undone = false; });
  desc.addEventListener("input", () => { if (!desc._undone) { pushUndo(); desc._undone = true; } k.description = desc.value; });
  let nameEl;
  if (k.source === "user") {
    nameEl = h("input", { type: "text", class: "input input-quiet k-name-input", "aria-label": "Deliverable name", placeholder: "Deliverable name" });
    nameEl.value = k.name;
    nameEl.addEventListener("input", () => { k.name = nameEl.value; });
  } else {
    nameEl = h("span", { class: "k-name" }, k.name);
  }
  const src = k.source === "user"
    ? h("span", { class: "meta" }, badge("user"), " not a client statement")
    : h("span", { class: "meta" }, badge("confirmed", "Client wording"), " Source: “" + k.quote + "”");
  return h("li", { class: "k-item" + (k.done ? " done" : ""), dataset: { key: "check:" + k.id } },
    cb,
    h("div", { class: "k-main" }, nameEl, src, desc),
    h("div", { class: "b-controls" },
      k.source !== "user" ? h("button", { type: "button", class: "btn btn-ghost btn-icon", "aria-label": "Show source evidence", "data-tip": "Show source evidence", onclick: () => selectAnalysisItem(itemById(k.item_id)) }, icon("target")) : null,
      h("button", { type: "button", class: "btn btn-ghost btn-icon btn-danger-ghost", "aria-label": "Delete checklist item", "data-tip": "Delete", onclick: () => { pushUndo(); state.checklist.splice(index, 1); rerender(); } }, icon("trash"))));
}

export function renderChecklist() {
  const root = h("section", { class: "checklist-inner", "aria-labelledby": "checklist-title" });
  const done = state.checklist.filter((k) => k.done).length;
  const total = state.checklist.length;
  const bar = h("span");
  bar.style.width = `${total ? Math.round((done / total) * 100) : 0}%`;
  root.append(h("div", { class: "checklist-head" },
    h("div", null, h("h3", { id: "checklist-title" }, "Deliverables checklist"),
      h("p", { class: "hint" }, "Built only from verified, client-stated deliverables. Unclear or missing items never appear here.")),
    h("strong", { id: "check-progress", class: "tnum" }, `${done} of ${total} complete`)),
  h("div", { class: "progress", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": String(total), "aria-valuenow": String(done), "aria-label": "Checklist progress" }, bar));
  if (!total) root.append(emptyState("Nothing to track yet", "No confirmed deliverables were found. Add your own, or apply the client’s reply."));
  else root.append(h("ul", { class: "k-list", role: "list" }, state.checklist.map(checkRow)));
  root.append(h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => {
    pushUndo();
    state.checklist.push({ id: uid("k"), item_id: null, name: "", description: "", quote: null, done: false, source: "user" });
    rerender({ focusSelector: ".k-item:last-child input[type=text]" });
  } }, icon("plus"), "Add deliverable"));
  return root;
}

export function resetBriefUi() {
  bFilter = "all"; bQuery = ""; briefSearch.value = "";
  collapsed.clear(); expanded.clear();
}
