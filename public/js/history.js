// History view, in three tabs: the history of each requirement, the decision timeline (every decision in order,
// with who made it and where) and knowledge risk (decisions that depend on one person or one message).
// Who made each change is always stated, and user edits are never shown as client-approved.
import { h, icon, badge, plural, emptyState, rerender, timeText, download } from "./dom.js";
import { state, entryStatus, STATUS_TEXT, briefEntryById } from "./state.js";
import { selectBriefItem } from "./source.js";
import { renderTimeline, describe } from "./timeline.js";
import { timelineEvents, knowledgeRisk, docName } from "./decisions.js";
import { verifyAudit, auditCsv } from "./audit.js";
import { projectName } from "./export.js";

let showAll = false;
let tab = "requirements";
let personFilter = "";
const STATUS_BADGE = { client: "confirmed", edited: "edited", awaiting: "user" };
const TABS = [["requirements", "By requirement"], ["timeline", "Decision timeline"], ["risk", "Knowledge risk"], ["audit", "Audit log"]];

export const historyTab = () => tab;

export const decisionContext = () => ({
  brief: state.brief, replies: state.replies, requestFrom: state.requestFrom, you: state.yourName,
});

function openEntry(id) {
  const b = briefEntryById(id);
  if (!b) return;
  selectBriefItem(b);
  window.dispatchEvent(new CustomEvent("br:navigate", { detail: { view: "brief", focus: `[data-bid="${id}"] textarea` } }));
}

function tabBar() {
  const select = (key) => { tab = key; rerender({ focusSelector: `#htab-${key}` }); };
  return h("div", { class: "segmented history-tabs", role: "tablist", "aria-label": "History views" }, TABS.map(([key, label], i) =>
    h("button", { type: "button", role: "tab", id: "htab-" + key, class: "chip", "aria-selected": String(tab === key), "aria-controls": "history-panel",
      tabindex: tab === key ? "0" : "-1", onclick: () => select(key),
      onkeydown: (e) => {
        const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (step) { e.preventDefault(); select(TABS[(i + step + TABS.length) % TABS.length][0]); }
      } }, label)));
}

export function renderHistory() {
  const panel = tab === "timeline" ? renderDecisionTimeline() : tab === "risk" ? renderKnowledgeRisk() : tab === "audit" ? renderAuditLog() : renderRequirementHistory();
  return h("div", null, tabBar(), h("div", { id: "history-panel", role: "tabpanel", "aria-labelledby": "htab-" + tab }, panel));
}

// ------------------------------------------------------------------ decision timeline
function renderDecisionTimeline() {
  const ctx = decisionContext();
  const events = timelineEvents(ctx);
  if (!events.length) return emptyState("No decisions yet", "Decisions appear here once the request is analysed.");
  const people = [...new Set(events.map((e) => e.person).filter(Boolean))];
  if (personFilter && !people.includes(personFilter)) personFilter = "";
  const filter = h("select", { id: "timeline-person", class: "select select-sm" },
    h("option", { value: "" }, "Everyone"), ...people.map((p) => h("option", { value: p }, p)));
  filter.value = personFilter;
  filter.addEventListener("change", () => { personFilter = filter.value; rerender({ focusSelector: "#timeline-person" }); });
  const shown = events.filter((e) => !personFilter || e.person === personFilter);
  // Group consecutive events that came from the same message (or the same working session) under one heading.
  const groups = [];
  shown.forEach((e) => {
    const key = e.doc && (e.type === "extracted" || e.by === "client") ? "doc:" + e.doc : "you:" + new Date(e.at).toDateString();
    const last = groups[groups.length - 1];
    if (last && last.key === key) last.events.push(e);
    else groups.push({ key, events: [e] });
  });
  return h("div", { class: "decision-timeline" },
    h("div", { class: "history-summary" },
      h("p", null, h("strong", { class: "tnum" }, String(events.filter((e) => e.decision && e.type === "extracted").length)), " decisions taken from messages"),
      h("p", null, h("strong", { class: "tnum" }, String(people.length)), " ", people.length === 1 ? "person involved" : "people involved"),
      h("label", { class: "field-inline", for: "timeline-person" }, h("span", null, "Show decisions by"), filter)),
    h("ol", { class: "dt-groups", role: "list" }, groups.map((g) => {
      const first = g.events[0];
      const head = g.key.startsWith("doc:")
        ? `${docName(first.doc)} · from ${first.person}`
        : `Changes by ${first.person}`;
      return h("li", { class: "dt-group" },
        h("h3", { class: "dt-head" }, h("span", null, head), first.at ? h("time", { class: "meta", datetime: new Date(first.at).toISOString() }, timeText(first.at)) : null),
        h("ol", { class: "timeline", role: "list" }, g.events.map((e) => h("li", { class: "tl-item tl-" + (e.by === "named" ? "client" : e.by) },
          h("span", { class: "tl-dot", "aria-hidden": "true" }),
          h("div", { class: "tl-body" },
            h("p", { class: "tl-head" }, h("span", { class: "tl-by" }, e.person || "Analysis"), h("span", { class: "tl-what" }, describe(e)),
              e.stale ? h("span", { class: "badge badge-unclear" }, "earlier wording") : null),
            h("p", { class: "dt-entry" }, h("button", { type: "button", class: "link-btn", onclick: () => openEntry(e.entryId) }, e.text || "(empty)"),
              h("span", { class: "meta" }, " · " + e.section)),
            e.quote && e.type !== "extracted" ? h("p", { class: "tl-quote" }, "“" + e.quote + "”") : null)))));
    })));
}

// ------------------------------------------------------------------ knowledge risk
function renderKnowledgeRisk() {
  const risk = knowledgeRisk(decisionContext());
  if (!risk.total) return emptyState("No decisions yet", "Once the brief has settled decisions, this shows which ones depend on a single person or message.");
  const bus = risk.busFactor;
  const verdict = bus === 1 ? "Losing one person would leave most decisions without a source." : `It takes ${bus} people to lose most of the decisions.`;
  return h("div", { class: "risk" },
    h("div", { class: "risk-head" },
      h("p", { class: "risk-bus" + (bus === 1 ? " risk-bad" : "") }, h("span", { class: "risk-n tnum" }, String(bus)), h("span", { class: "risk-label" }, "Bus factor")),
      h("p", { class: "risk-verdict" }, verdict, " ", h("span", { class: "hint" }, `Based on ${plural(risk.total, "settled decision")}. A decision's sources are the people who sent the messages behind it, whoever rewrote it, and whoever signed it off.`))),
    risk.flags.length
      ? h("ul", { class: "risk-flags", role: "list" }, risk.flags.map((f) => h("li", { class: "risk-flag risk-" + f.level },
          h("p", { class: "risk-flag-title" }, h("span", { class: "badge badge-" + f.level }, f.level === "high" ? "High" : f.level === "medium" ? "Medium" : "Low"), " ", f.title),
          h("p", { class: "hint" }, f.detail),
          h("details", null, h("summary", null, `Show ${plural(f.ids.length, "requirement")}`),
            h("ul", { class: "risk-items" }, f.ids.map((id) => {
              const b = briefEntryById(id);
              return h("li", null, h("button", { type: "button", class: "link-btn", onclick: () => openEntry(id) }, b ? b.text || "(empty)" : id));
            }))))))
      : h("p", { class: "empty" }, "No knowledge risks found: every key decision has more than one source or a sign-off."),
    h("div", { class: "risk-tables" },
      h("table", { class: "risk-table" }, h("caption", null, "Decisions by person"),
        h("thead", null, h("tr", null, h("th", { scope: "col" }, "Person"), h("th", { scope: "col", class: "num" }, "Decisions"), h("th", { scope: "col", class: "num" }, "Only source"))),
        h("tbody", null, risk.people.map((p) => h("tr", null, h("th", { scope: "row" }, p.name), h("td", { class: "num tnum" }, String(p.decisions)), h("td", { class: "num tnum" }, String(p.sole)))))),
      h("table", { class: "risk-table" }, h("caption", null, "Decisions by message"),
        h("thead", null, h("tr", null, h("th", { scope: "col" }, "Message"), h("th", { scope: "col" }, "From"), h("th", { scope: "col", class: "num" }, "Decisions"), h("th", { scope: "col", class: "num" }, "Only here"))),
        h("tbody", null, risk.messages.map((m) => h("tr", null, h("th", { scope: "row" }, m.name), h("td", null, m.sender), h("td", { class: "num tnum" }, String(m.decisions)), h("td", { class: "num tnum" }, String(m.only))))))),
    h("p", { class: "meta history-note" }, "Name who sent each message (on the request form and with each reply) to make this more accurate. Unnamed messages count as one client contact."));
}

// ------------------------------------------------------------------ audit log
function renderAuditLog() {
  const log = state.audit || [];
  const check = verifyAudit(log);
  const slug = projectName().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "project";
  return h("div", { class: "audit" },
    h("div", { class: "history-summary" },
      h("p", null, h("strong", { class: "tnum" }, String(log.length)), log.length === 1 ? " entry" : " entries"),
      h("p", { class: "audit-check " + (check.ok ? "is-ok" : "is-bad"), role: "status" }, icon(check.ok ? "check-circle" : "alert"),
        check.ok ? " Chain intact: no entry has been changed or removed." : " " + check.reason),
      h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "btn-audit-csv", disabled: !log.length,
        onclick: () => download(`${slug}-audit-log.csv`, auditCsv(log), "text/csv") }, icon("download"), "Download CSV")),
    log.length
      ? h("div", { class: "table-wrap", role: "region", "aria-label": "Audit entries", tabindex: "0" },
        h("table", { class: "risk-table audit-table" },
          h("caption", { class: "sr-only" }, "Audit log, newest first"),
          h("thead", null, h("tr", null, ["#", "When", "Who", "Action", "Requirement", "Detail"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", null, [...log].reverse().map((e) => h("tr", null,
            h("td", { class: "tnum" }, String(e.seq)), h("td", null, h("time", { datetime: new Date(e.at).toISOString() }, timeText(e.at, true))),
            h("th", { scope: "row" }, e.actor), h("td", null, e.action), h("td", { class: "audit-target" }, e.target || "—"), h("td", { class: "audit-detail" }, e.detail || ""))))))
      : emptyState("Nothing logged yet", "Analyses, edits, replies, sign-offs, exports and undo are recorded here as they happen."),
    h("p", { class: "meta history-note" }, "The audit log is append-only: Undo is recorded, never erased. Each entry carries a hash of the one before it, so a change made outside BriefReady shows up as a broken chain. It is kept with the project in this browser and is not a legal signature."));
}

// ------------------------------------------------------------------ per-requirement history
function renderRequirementHistory() {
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
      renderTimeline([...(b.history || []), ...(b.acks || []).flatMap((a) => [
        { at: a.at, type: "signed-off", by: "named", name: a.name, role: a.role, note: a.textAtAck !== b.text ? "For an earlier wording: “" + a.textAtAck + "”" : null },
        a.revokedAt ? { at: a.revokedAt, type: "ack-revoked", by: "you", note: a.name } : null])].filter(Boolean).sort((x, y) => (x.at || 0) - (y.at || 0))));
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
