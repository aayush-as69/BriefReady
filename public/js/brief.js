// Editable brief, deliverables checklist, and copy/export actions.
import { h, icon, badge, copyText, download, toast, autosize } from "./dom.js";
import { state, pushUndo, undo, redo, uid, counts } from "./state.js";
import { selectBriefItem, selectPlaceholder, select, selectAnalysisItem } from "./source.js";
import { api } from "./api.js";
import { itemById } from "./state.js";
import { questionsText } from "./views.js";

const rerender = (focus) => window.dispatchEvent(new CustomEvent("br:render", { detail: { focusLast: focus } }));

// ------------------------------------------------------------------ export
function exportPayload(format, section) {
  const c = counts();
  const brief = {
    sections: state.brief.sections.map((s) => ({
      key: s.key,
      items: s.items.filter((i) => i.text.trim()).map((i) => ({
        text: i.text, label: i.label, quote: i.quote, start: i.start, end: i.end, doc: i.doc, edited: i.edited,
        importance: i.importance || undefined,
      })),
    })),
  };
  return {
    format, section: section || undefined, brief,
    checklist: state.checklist.filter((k) => k.name.trim()).map((k) => ({
      name: k.name, description: k.description, quote: k.quote, start: k.start, end: k.end, done: k.done, source: k.source,
    })),
    questions: state.questions.filter((q) => q.text.trim()).map((q) => ({ text: q.text, priority: q.priority })),
    meta: { mode_label: state.analysis.mode_label, verified_quotes: `${c.verified}/${c.quoted}` },
  };
}

const fromBase64 = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));

async function runExport(format, section, action) {
  try {
    const res = await api("/api/export", exportPayload(format, section));
    if (action === "copy") await copyText(res.content, section ? "Section copied" : "Brief copied to clipboard");
    else {
      download(res.filename, res.content_base64 ? fromBase64(res.content_base64) : res.content, res.mime);
      toast("Downloaded " + res.filename);
    }
  } catch (err) {
    if (err.code === "pdf_unsupported_text") return printBrief(err.message);
    toast(err.message, "error");
  }
}

// The browser's own "Save as PDF", given a clean, document-only page: the plain-text export, so every
// character of the client's wording survives. Nothing leaves the browser except the export call itself.
export async function printBrief(reason) {
  try {
    const res = await api("/api/export", exportPayload("txt"));
    document.getElementById("print-doc")?.remove();
    document.body.append(h("div", { id: "print-doc", class: "print-doc" }, res.content));
    document.body.classList.add("printing-doc");
    const done = () => { document.body.classList.remove("printing-doc"); document.getElementById("print-doc")?.remove(); };
    window.addEventListener("afterprint", done, { once: true });
    if (reason) toast(reason + " Opening your browser's print dialog: choose “Save as PDF”.");
    window.print();
  } catch (err) {
    toast(err.message, "error");
  }
}

// ------------------------------------------------------------------- brief
export const IMPORTANCE = [["", "No priority set"], ["must", "Must have"], ["should", "Should have"], ["could", "Could have"]];

// Moving keeps the entry object itself, so its label, source quotation, offsets and edit history travel with it.
function moveToSection(sec, index, key) {
  const target = state.brief.sections.find((s) => s.key === key);
  if (!target || target === sec) return;
  pushUndo();
  const [item] = sec.items.splice(index, 1);
  target.items.push(item);
  toast(`Moved to “${target.title}”. Use Undo to move it back.`);
  window.dispatchEvent(new CustomEvent("br:render", { detail: { focusSelector: `[data-bid="${item.id}"] textarea` } }));
}

function briefRow(sec, item, index) {
  const ta = h("textarea", { rows: "1", "aria-label": `${sec.title}: entry ${index + 1}` });
  ta.value = item.text;
  ta.addEventListener("focus", () => {
    ta._undone = false;
    selectBriefItem(item);
  });
  ta.addEventListener("input", () => {
    if (!ta._undone) { pushUndo(); ta._undone = true; }
    if (item.source !== "user" && item.original == null) item.original = item.text; // the wording before the first edit
    item.text = ta.value;
    if (item.source !== "user") item.edited = true;
    autosize(ta);
  });
  ta.addEventListener("keydown", (e) => {
    if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) {
      e.preventDefault();
      moveKeyboard(e.key === "ArrowUp" ? -1 : 1);
    }
  });
  requestAnimationFrame(() => autosize(ta));
  const move = (dir) => {
    const j = index + dir;
    if (j < 0 || j >= sec.items.length) return;
    pushUndo();
    [sec.items[index], sec.items[j]] = [sec.items[j], sec.items[index]];
    window.dispatchEvent(new CustomEvent("br:render", { detail: { focusSelector: `[data-bid="${item.id}"] .${dir < 0 ? "btn-up" : "btn-down"}` } }));
  };
  function moveKeyboard(dir) {
    const j = index + dir;
    if (j < 0 || j >= sec.items.length) return;
    pushUndo();
    [sec.items[index], sec.items[j]] = [sec.items[j], sec.items[index]];
    toast(dir < 0 ? "Moved up" : "Moved down");
    window.dispatchEvent(new CustomEvent("br:render", { detail: { focusSelector: `[data-bid="${item.id}"] textarea` } }));
  }
  const sectionSelect = h("select", { class: "select-sm b-move", "aria-label": `Move “${item.text.slice(0, 40) || "entry"}” to another section` },
    state.brief.sections.map((s) => h("option", { value: s.key, selected: s.key === sec.key }, s.key === sec.key ? `In: ${s.title}` : `Move to: ${s.title}`)));
  sectionSelect.addEventListener("change", () => moveToSection(sec, index, sectionSelect.value));
  const importance = h("select", { class: "select-sm b-importance", "aria-label": "Priority of this entry" },
    IMPORTANCE.map(([v, t]) => h("option", { value: v, selected: (item.importance || "") === v }, t)));
  importance.addEventListener("change", () => { pushUndo(); item.importance = importance.value || undefined; rerender(); });
  const restore = item.edited && item.original != null && item.original !== item.text
    ? h("button", { type: "button", class: "btn btn-ghost btn-sm b-restore", onclick: () => {
      pushUndo(); item.text = item.original; item.edited = false; delete item.original;
      toast("Original wording restored"); rerender(`[data-bid="${item.id}"] textarea`);
    } }, "Restore original wording")
    : null;
  const btn = (cls, ic, label, fn, disabled) =>
    h("button", { type: "button", class: `btn btn-ghost btn-icon ${cls}`, "aria-label": label, title: label, disabled: disabled || false, onclick: fn }, icon(ic));
  const label = item.label;
  const cls = `b-item ${label}${item.edited ? " edited" : ""}${item.importance ? " imp-" + item.importance : ""}`;
  return h("div", { class: cls, dataset: { bid: item.id, key: "brief:" + item.id } },
    h("div", null, badge(label), item.importance ? h("span", { class: "imp-tag" }, IMPORTANCE.find(([v]) => v === item.importance)[1]) : null),
    h("div", null, ta,
      item.edited && item.quote ? h("span", { class: "edited-tag" }, "Edited by you · source quote: “" + item.quote + "”") : item.edited ? h("span", { class: "edited-tag" }, "Edited by you") : null,
      h("div", { class: "b-meta" }, importance, sectionSelect, restore)),
    h("div", { class: "b-controls" },
      btn("btn-locate", "target", "Show source evidence for this entry", () => selectBriefItem(item)),
      btn("btn-up", "up", "Move up", () => move(-1), index === 0),
      btn("btn-down", "down", "Move down", () => move(1), index === sec.items.length - 1),
      btn("btn-delete", "trash", "Delete this entry", () => {
        pushUndo();
        sec.items.splice(index, 1);
        toast("Entry deleted. Use Undo to restore it.");
        rerender();
      })));
}

function briefSection(sec) {
  const body = h("div", { class: "b-body" });
  if (!sec.items.length) {
    body.append(h("button", { type: "button", class: "b-tbc", onclick: () => selectPlaceholder(sec.title) }, "To be confirmed — no supporting statement found."));
  }
  sec.items.forEach((item, i) => body.append(briefRow(sec, item, i)));
  return h("section", { class: "b-section", "aria-labelledby": "bh-" + sec.key },
    h("div", { class: "b-head" },
      h("h3", { id: "bh-" + sec.key }, sec.title),
      h("span", { class: "toolbar", style: "margin:0" },
        h("button", { type: "button", class: "btn btn-ghost btn-sm", "aria-label": `Copy section: ${sec.title}`, onclick: () => runExport("txt", sec.key, "copy") }, icon("copy"), "Copy section"),
        h("button", { type: "button", class: "btn btn-secondary btn-sm", "aria-label": `Add requirement to ${sec.title}`, onclick: () => {
          pushUndo();
          sec.items.push({ id: uid("u"), item_id: null, text: "", label: "user", source: "user", quote: null, start: null, end: null, doc: null, edited: false });
          rerender(`[data-bsec="${sec.key}"] .b-item:last-child textarea`);
        } }, icon("plus"), "Add requirement"))),
    body);
}

export function renderBrief() {
  const root = h("div", { "data-bsec-root": "1" });
  root.append(h("div", { class: "toolbar" },
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-undo", disabled: !state.undo.length, onclick: () => { if (undo()) { toast("Last change undone"); rerender(); } } }, icon("undo"), "Undo"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-redo", disabled: !state.redo.length, onclick: () => { if (redo()) { toast("Change restored"); rerender(); } } }, icon("redo"), "Redo"),
    h("span", { class: "spacer" }),
    h("button", { type: "button", class: "btn btn-primary btn-sm", id: "btn-copy-brief", onclick: () => runExport("md", null, "copy") }, icon("copy"), "Copy brief"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-download-md", onclick: () => runExport("md", null, "download") }, icon("download"), "Markdown (.md)"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-download-txt", onclick: () => runExport("txt", null, "download") }, icon("download"), "Plain text (.txt)"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-download-pdf", onclick: () => runExport("pdf", null, "download") }, icon("download"), "PDF (.pdf)"),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-download-docx", onclick: () => runExport("docx", null, "download") }, icon("download"), "Word (.docx)")));
  root.append(h("div", { class: "brief-legend" },
    badge("confirmed", "Client-stated"), badge("unclear"), badge("missing"), badge("user"), badge("tension"),
    h("span", { class: "hint" }, "Only verified client statements fill factual fields. Everything else says “To be confirmed”.")));
  state.brief.sections.forEach((sec) => {
    const el = briefSection(sec);
    el.dataset.bsec = sec.key;
    root.append(el);
  });
  return root;
}

// --------------------------------------------------------------- checklist
function checkRow(k, index) {
  const cb = h("input", { type: "checkbox", id: "chk-" + k.id, "aria-label": `Mark “${k.name || "item"}” complete` });
  cb.checked = k.done;
  cb.addEventListener("change", () => { pushUndo(); k.done = cb.checked; rerender(); });
  const desc = h("input", { type: "text", class: "input", placeholder: "Add a note or description (editable)", "aria-label": `Description for ${k.name || "item"}` });
  desc.value = k.description;
  desc.addEventListener("focus", () => { desc._undone = false; });
  desc.addEventListener("input", () => { if (!desc._undone) { pushUndo(); desc._undone = true; } k.description = desc.value; });
  let nameEl;
  if (k.source === "user") {
    nameEl = h("input", { type: "text", class: "input", "aria-label": "Deliverable name", placeholder: "Deliverable name" });
    nameEl.value = k.name;
    nameEl.addEventListener("input", () => { k.name = nameEl.value; });
  } else {
    nameEl = h("span", { class: "k-name" }, k.name);
  }
  const src = k.source === "user"
    ? h("span", { class: "meta" }, badge("user"), " Added by you — not a client statement")
    : h("span", { class: "meta" }, badge("confirmed", "Client-stated"), " Source: “" + k.quote + "”");
  return h("li", { class: "k-item" + (k.done ? " done" : ""), dataset: { key: "check:" + k.id } },
    cb,
    h("div", null, nameEl, h("div", null, src), desc),
    h("div", { class: "b-controls" },
      k.source !== "user" ? h("button", { type: "button", class: "btn btn-ghost btn-icon", "aria-label": "Show source evidence", title: "Show source evidence", onclick: () => selectAnalysisItem(itemById(k.item_id)) }, icon("target")) : null,
      h("button", { type: "button", class: "btn btn-ghost btn-icon", "aria-label": "Delete checklist item", title: "Delete", onclick: () => { pushUndo(); state.checklist.splice(index, 1); rerender(); } }, icon("trash"))));
}

export function renderChecklist() {
  const root = h("div");
  const done = state.checklist.filter((k) => k.done).length;
  const total = state.checklist.length;
  root.append(h("p", { class: "hint" }, "Built only from verified, client-stated deliverables. Missing or unclear items never appear here."));
  root.append(h("div", { class: "toolbar", style: "margin-top:10px" },
    h("strong", { id: "check-progress" }, `${done} of ${total} complete`),
    h("span", { class: "spacer" }),
    h("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: () => {
      pushUndo();
      state.checklist.push({ id: uid("k"), item_id: null, name: "", description: "", quote: null, done: false, source: "user" });
      rerender(".k-item:last-child input[type=text]");
    } }, icon("plus"), "Add deliverable")));
  root.append(h("div", { class: "progress", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": String(total), "aria-valuenow": String(done), "aria-label": "Checklist progress" },
    h("span", { style: `width:${total ? Math.round((done / total) * 100) : 0}%` })));
  if (!total) root.append(h("p", { class: "empty" }, "No confirmed deliverables were found, so there is nothing to track yet. To be confirmed."));
  else root.append(h("ul", { class: "items" }, state.checklist.map(checkRow)));
  return root;
}

export { questionsText, select };
