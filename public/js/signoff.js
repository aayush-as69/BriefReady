// Named acknowledgements: who signed off a requirement, in what role, and on which wording. A sign-off keeps the
// exact text it covered, so if the requirement changes later it shows as a sign-off for an earlier wording
// instead of silently covering the new text. Sign-offs are recorded by the user of this tab on someone's behalf
// (for example after a call); BriefReady does not verify identities, and says so.
import { h, plural, timeText, toast, rerender } from "./dom.js";
import { state, pushUndo, uid, audit, yourLabel } from "./state.js";
import { openDialog } from "./ui.js";
import { isDecision } from "./decisions.js";

export const ROLES = ["Client", "Freelancer", "Agency", "Other"];
let lastName = "";
let lastRole = "Client";

export const activeAcks = (b) => (b.acks || []).filter((a) => !a.revokedAt);
export const currentAcks = (b) => activeAcks(b).filter((a) => a.textAtAck === b.text);
export const isStaleAck = (a, b) => a.textAtAck !== b.text;

function record(entries, name, role) {
  pushUndo();
  const at = Date.now();
  entries.forEach((b) => {
    if (!Array.isArray(b.acks)) b.acks = [];
    b.acks.push({ id: uid("ack"), name, role, at, textAtAck: b.text, recordedBy: yourLabel() });
    audit("signed off", { actor: name, target: b.text, detail: `as ${role}; recorded by ${yourLabel()}` });
  });
}

function revoke(b, ack) {
  pushUndo();
  ack.revokedAt = Date.now();
  audit("withdrew sign-off", { actor: yourLabel(), target: b.text, detail: `${ack.name} (${ack.role}) from ${timeText(ack.at, true)}` });
}

function form(close, entries, titleId, heading) {
  const name = h("input", { id: "ack-name", class: "input", type: "text", maxlength: "80", autocomplete: "off", value: lastName || state.requestFrom || "" });
  const role = h("select", { id: "ack-role", class: "select" }, ROLES.map((r) => h("option", { value: r, selected: r === lastRole }, r)));
  const err = h("p", { class: "error", role: "alert", hidden: true });
  const submit = () => {
    const who = name.value.trim().slice(0, 80);
    if (!who) { err.textContent = "Enter the name of the person signing off."; err.hidden = false; name.focus(); return; }
    lastName = who; lastRole = role.value;
    record(entries, who, role.value);
    close(true);
    toast(`${plural(entries.length, "requirement")} signed off by ${who}`);
    rerender();
  };
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } });
  return [
    h("h2", { id: titleId }, heading),
    h("div", { class: "proj-fields" },
      h("div", { class: "field-from" }, h("label", { for: "ack-name", class: "field-label" }, "Who is signing off?"), name),
      h("div", { class: "field-from" }, h("label", { for: "ack-role", class: "field-label" }, "Role"), role)),
    err,
    h("p", { class: "hint" }, "A sign-off records that this person agreed to the exact wording shown now. If the wording changes later, the sign-off is marked as covering an earlier wording. You are recording it on their behalf; BriefReady does not check identities."),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "btn btn-secondary", onclick: () => close(false) }, "Cancel"),
      h("button", { type: "button", class: "btn btn-primary", id: "ack-save", onclick: submit }, "Record sign-off")),
  ];
}

// One requirement: its sign-offs (with Withdraw) and a form to add one.
export function openSignOff(b) {
  return openDialog({
    label: "Sign-offs", initialFocus: "#ack-name",
    build: (close, titleId) => {
      const acks = b.acks || [];
      const [heading, ...rest] = form(close, [b], titleId, "Sign off this requirement");
      return [heading,
        h("p", { class: "ack-text" }, "“" + (b.text || "(empty)") + "”"),
        acks.length ? h("ul", { class: "ack-list", role: "list", "aria-label": "Sign-offs so far" }, acks.map((a) => h("li", { class: "ack-row" + (a.revokedAt ? " is-revoked" : "") },
          h("span", null, h("strong", null, a.name), ` · ${a.role} · ${timeText(a.at, true)}`),
          a.revokedAt ? h("span", { class: "meta" }, "withdrawn " + timeText(a.revokedAt, true))
            : isStaleAck(a, b) ? h("span", { class: "badge badge-unclear" }, "earlier wording") : h("span", { class: "badge badge-confirmed" }, "current wording"),
          a.revokedAt ? null : h("button", { type: "button", class: "btn btn-ghost btn-sm ack-withdraw", onclick: () => { revoke(b, a); close(false); toast("Sign-off withdrawn"); rerender(); } }, "Withdraw")))) : null,
        ...rest];
    },
  });
}

// Every settled requirement that has no sign-off for its current wording, signed off in one step.
export function openBulkSignOff() {
  const entries = state.brief.sections.flatMap((s) => s.items).filter((b) => isDecision(b) && b.text.trim() && !currentAcks(b).length);
  if (!entries.length) { toast("Every settled requirement already has a sign-off for its current wording."); return Promise.resolve(false); }
  return openDialog({
    label: "Sign off the brief", initialFocus: "#ack-name",
    build: (close, titleId) => {
      const [heading, ...rest] = form(close, entries, titleId, `Sign off ${plural(entries.length, "requirement")}`);
      return [heading, h("p", { class: "hint" }, "Covers every settled requirement that has no sign-off for its current wording. Unclear, missing and conflicting items are not included: they are still open."), ...rest];
    },
  });
}
