// Readable history of one requirement. Each event says who changed it: the client (a verified quotation in a
// reply), you (an edit in this tab) or the analysis (what was extracted). User edits are never shown as
// client-approved.
import { h, icon, timeText } from "./dom.js";

const BY = { client: "Client", you: "You", analysis: "Analysis" };
const who = (ev) => (ev.by === "named" ? ev.name || "Signed off" : BY[ev.by] || "You");
const IMPORTANCE = { must: "Must have", should: "Should have", could: "Could have" };
const where = (doc) => (!doc || doc === "request" ? "the original request" : "client reply " + String(doc).replace("reply-", ""));

export function describe(ev) {
  switch (ev.type) {
    case "extracted": return ev.quote ? `Extracted from ${where(ev.doc)}` : "Created by the analysis";
    case "added": return "Added by you — not a client statement";
    case "edited": return "Wording edited by you";
    case "restored": return "Client’s original wording restored";
    case "priority": return ev.to ? `Priority set to ${IMPORTANCE[ev.to] || ev.to}` : "Priority cleared";
    case "moved": return `Moved from “${ev.from}” to “${ev.to}”`;
    case "answered": return `Client answered this in ${where(ev.doc)}`;
    case "negative": return `Client gave an explicit “no” in ${where(ev.doc)}`;
    case "corrected": return `Client corrected this in ${where(ev.doc)}`;
    case "clarified": return `Client replied in ${where(ev.doc)}, but it is still unclear`;
    case "retracted": return `Client withdrew this in ${where(ev.doc)}`;
    case "accepted": return `Added to the brief by you from ${where(ev.doc)}`;
    case "signed-off": return `Signed off${ev.role ? " as " + ev.role : ""}`;
    case "ack-revoked": return "Sign-off withdrawn";
    default: return ev.type;
  }
}

function eventView(ev) {
  const showChange = (ev.type === "edited" || ev.type === "restored") && ev.from != null;
  return h("li", { class: "tl-item tl-" + (ev.by || "you") },
    h("span", { class: "tl-dot", "aria-hidden": "true" }),
    h("div", { class: "tl-body" },
      h("p", { class: "tl-head" }, h("span", { class: "tl-by" }, who(ev)), h("span", { class: "tl-what" }, describe(ev)),
        ev.at ? h("time", { class: "tl-time", datetime: new Date(ev.at).toISOString() }, timeText(ev.at)) : null),
      showChange ? h("p", { class: "tl-change" }, h("del", null, ev.from || "(empty)"), h("span", { class: "sr-only" }, " changed to "), icon("arrow", "icon-sm"), h("ins", null, ev.to || "(empty)")) : null,
      ev.quote ? h("p", { class: "tl-quote" }, "“" + ev.quote + "”") : null,
      ev.previous ? h("p", { class: "tl-note" }, "Before: “" + ev.previous + "”") : null,
      ev.note ? h("p", { class: "tl-note" }, ev.note) : null));
}

export function renderTimeline(events, { newestFirst = false } = {}) {
  const list = (events || []).filter(Boolean);
  if (!list.length) return h("p", { class: "hint" }, "No history recorded for this requirement yet.");
  const ordered = newestFirst ? [...list].reverse() : list;
  return h("ol", { class: "timeline", role: "list" }, ordered.map(eventView));
}
