// History view: the history of each requirement in the current brief (not a list of projects or an audit
// log). Who made each change is always stated, and user edits are never shown as client-approved.
import { h, icon, badge, plural, emptyState, rerender } from "./dom.js";
import { state, entryStatus, STATUS_TEXT } from "./state.js";
import { selectBriefItem } from "./source.js";
import { renderTimeline } from "./timeline.js";

let showAll = false;
const STATUS_BADGE = { client: "confirmed", edited: "edited", awaiting: "user" };

export function renderHistory() {
  const root = h("div", { class: "history" });
  const entries = state.brief.sections.flatMap((s) => s.items.map((b) => ({ b, section: s })));
  const changed = entries.filter(({ b }) => (b.history || []).some((e) => e.type !== "extracted" && e.type !== "added") || b.source === "user");
  const events = entries.flatMap(({ b }) => b.history || []);
  const byYou = events.filter((e) => e.by === "you" && e.type !== "added").length + entries.filter(({ b }) => b.source === "user").length;
  const byClient = events.filter((e) => e.by === "client").length;
  const retracted = state.analysis.retracted || [];

  root.append(h("div", { class: "history-summary" },
    h("p", null, h("strong", { class: "tnum" }, String(byClient)), " ", byClient === 1 ? "change" : "changes", " from client replies"),
    h("p", null, h("strong", { class: "tnum" }, String(byYou)), " ", byYou === 1 ? "change" : "changes", " made by you"),
    h("p", null, h("strong", { class: "tnum" }, String(retracted.length)), " withdrawn by the client"),
    h("label", { class: "switch switch-sm history-toggle", for: "history-all" },
      (() => { const cb = h("input", { type: "checkbox", id: "history-all", role: "switch" }); cb.checked = showAll; cb.addEventListener("change", () => { showAll = cb.checked; rerender({ focusSelector: "#history-all" }); }); return cb; })(),
      h("span", { class: "switch-track", "aria-hidden": "true" }), h("span", null, "Show unchanged requirements"))));

  const list = showAll ? entries : changed;
  if (!list.length && !retracted.length) {
    root.append(emptyState("No changes yet", "Edits you make in the brief and changes from client replies appear here, per requirement."));
    return root;
  }
  root.append(h("ol", { class: "history-list", role: "list" }, list.map(({ b, section }) => {
    const status = entryStatus(b);
    return h("li", { class: "history-item", dataset: { key: "brief:" + b.id } },
      h("div", { class: "history-head" },
        status === "unresolved" ? badge(b.label) : badge(STATUS_BADGE[status], b.label === "user" ? "Added by you" : STATUS_TEXT[status]),
        h("span", { class: "meta" }, section.title),
        h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { selectBriefItem(b); window.dispatchEvent(new CustomEvent("br:navigate", { detail: { view: "brief", focus: `[data-bid="${b.id}"] textarea` } })); } }, "Open in the brief", icon("arrow", "icon-sm"))),
      h("p", { class: "history-text" }, b.text || "(empty)"),
      renderTimeline(b.history));
  })));
  if (retracted.length) {
    root.append(h("h3", { class: "group-title section-title" }, h("span", { class: "group-name" }, "Withdrawn by the client"), h("span", { class: "group-count" }, String(retracted.length))));
    root.append(h("ol", { class: "history-list", role: "list" }, retracted.map((r) => h("li", { class: "history-item" },
      h("div", { class: "history-head" }, badge("retracted"), h("span", { class: "meta" }, r.category_label)),
      h("p", { class: "history-text retracted-quote" }, "“" + r.original.quote + "”"),
      renderTimeline([
        { type: "extracted", by: "analysis", quote: r.original.quote, doc: r.original.doc },
        { type: "retracted", by: "client", quote: r.retraction.quote, doc: r.retraction.doc, at: r.at ? Date.parse(r.at) : null },
      ])))));
  }
  root.append(h("p", { class: "meta history-note" }, `${plural(list.length, "requirement")} shown. History is kept in this tab (and in your saved draft, if draft recovery is on); it is not sent anywhere.`));
  return root;
}
