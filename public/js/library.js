// The project switcher: every brief kept in this browser, plus your name and the current project's name.
// Projects live in localStorage only after the user turns on saving; nothing here touches the network.
import { $, h, plural, timeText, toast } from "./dom.js";
import { state, audit } from "./state.js";
import { openDialog, confirmDialog } from "./ui.js";
import { applyDraft } from "./draft.js";
import { readIndex, loadProject, deleteProject, writeYourName } from "./projects.js";
import { draftEnabled, flushProject } from "./persist.js";
import { projectName } from "./export.js";

// `onOpen` re-renders the workspace after a project is loaded; `onNew` starts a new analysis.
export function openProjects({ onOpen, onNew }) {
  flushProject(); // so the project open now is listed with its latest state
  return openDialog({
    label: "Projects", wide: true,
    build: (close, titleId) => {
      const enabled = draftEnabled();
      const list = enabled ? readIndex() : [];
      const nameInput = h("input", { id: "your-name", class: "input", type: "text", maxlength: "80", autocomplete: "name", value: state.yourName });
      nameInput.addEventListener("change", () => {
        const before = state.yourName;
        state.yourName = nameInput.value.trim().slice(0, 80);
        writeYourName(state.yourName);
        if (state.analysis && before !== state.yourName) audit("set your name", { actor: state.yourName || "You", detail: before ? `was “${before}”` : null });
      });
      const rename = state.analysis ? h("input", { id: "project-name", class: "input", type: "text", maxlength: "120", value: projectName() }) : null;
      if (rename) {
        rename.addEventListener("change", () => {
          const next = rename.value.trim().slice(0, 120);
          if (!next || next === projectName()) return;
          audit("renamed project", { detail: `“${projectName()}” to “${next}”` });
          state.projectName = next;
          flushProject();
          window.dispatchEvent(new CustomEvent("br:render"));
        });
      }
      const open = async (p) => {
        const found = loadProject(p.id);
        if (found.status !== "ok") { toast("That project could not be read from this browser's storage.", "error"); return; }
        flushProject();
        if (!applyDraft(state, found.project.snapshot)) { toast("That project could not be read.", "error"); return; }
        state.undo = []; state.redo = [];
        audit("opened project");
        close(true);
        onOpen();
        toast(`Opened “${found.project.name}”`);
      };
      const remove = async (p) => {
        const ok = await confirmDialog({ title: `Delete “${p.name}”?`, body: "The project, its history and its audit log are deleted from this browser. This cannot be undone.", confirm: "Delete project", danger: true });
        if (!ok) return;
        deleteProject(p.id);
        close(false);
        toast(`Deleted “${p.name}”`);
        if (p.id === state.projectId) state.projectId = ""; // keep the open work, but stop saving it under the deleted id
        openProjects({ onOpen, onNew });
      };
      return [
        h("h2", { id: titleId }, "Projects"),
        h("p", { class: "hint" }, "Each analysed request is a project with its own brief, history, sign-offs and audit log. Projects are kept in this browser only, never on a server, and are not encrypted."),
        h("div", { class: "proj-fields" },
          h("div", { class: "field-from" }, h("label", { for: "your-name", class: "field-label" }, "Your name ", h("span", { class: "hint" }, "(shown in the audit log, the timeline and your sign-offs)")), nameInput),
          rename ? h("div", { class: "field-from" }, h("label", { for: "project-name", class: "field-label" }, "This project's name"), rename) : null),
        enabled
          ? (list.length
            ? h("ul", { class: "proj-list", role: "list", "aria-label": "Saved projects" }, list.map((p) => {
              const current = p.id === state.projectId;
              return h("li", { class: "proj-item" + (current ? " is-current" : ""), dataset: { pid: p.id } },
                h("div", { class: "proj-main" },
                  h("p", { class: "proj-name" }, p.name || "Untitled", current ? h("span", { class: "badge badge-edited" }, "Open now") : null),
                  h("p", { class: "meta" }, [p.client ? "From " + p.client : null, plural(p.entries || 0, "brief entry", "brief entries"),
                    p.replies ? plural(p.replies, "reply", "replies") : null, `${p.signedOff || 0} signed off`, "updated " + timeText(p.updatedAtMs, true)].filter(Boolean).join(" · "))),
                h("div", { class: "proj-actions" },
                  current ? null : h("button", { type: "button", class: "btn btn-secondary btn-sm proj-open", onclick: () => open(p) }, "Open"),
                  h("button", { type: "button", class: "btn btn-ghost btn-sm btn-danger-ghost proj-delete", "aria-label": `Delete ${p.name}`, onclick: () => remove(p) }, "Delete")));
            }))
            : h("p", { class: "empty" }, "No saved projects yet. Analyse a request and it is saved here automatically."))
          : h("div", { class: "proj-off" },
            h("p", null, "Saving in this browser is off, so only the brief open in this tab exists. Turn it on to keep several projects and come back to them."),
            h("button", { type: "button", class: "btn btn-secondary btn-sm", id: "proj-enable", onclick: () => { close(false); $("#draft-consent").click(); } }, "Turn on saving in this browser")),
        h("div", { class: "actions" },
          h("button", { type: "button", class: "btn btn-primary", id: "proj-new", onclick: () => { close(false); onNew(); } }, "New project"),
          h("button", { type: "button", class: "btn btn-secondary", onclick: () => close(false) }, "Close")),
      ];
    },
  });
}
