// Shared interaction components: modal dialogs (including confirmation), dropdown menus and focus handling.
// Everything is built from plain elements so it works without a framework and under the strict CSP.
import { h, $$ } from "./dom.js";

const FOCUSABLE = "a[href], button:not([disabled]), input:not([disabled]):not([type='hidden']), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

export function focusables(root) {
  return $$(FOCUSABLE, root).filter((el) => !el.closest("[hidden]") && !el.closest("[inert]"));
}

// Keep Tab inside `root`. Returns true when it handled the key.
export function trapTab(e, root) {
  if (e.key !== "Tab") return false;
  const f = focusables(root);
  if (!f.length) { e.preventDefault(); return true; }
  const first = f[0], last = f[f.length - 1];
  if (e.shiftKey && (document.activeElement === first || !root.contains(document.activeElement))) { e.preventDefault(); last.focus(); return true; }
  if (!e.shiftKey && (document.activeElement === last || !root.contains(document.activeElement))) { e.preventDefault(); first.focus(); return true; }
  return false;
}

// Make everything except `keep` unreachable for keyboard and assistive technology. Returns a restore function.
// Browsers without `inert` hide the rest of the page from assistive technology instead.
export function isolate(keep) {
  const hasInert = "inert" in HTMLElement.prototype;
  const touched = [];
  [...document.body.children].forEach((el) => {
    if (el === keep || el.contains(keep) || el.id === "toast") return;
    touched.push([el, el.inert, el.getAttribute("aria-hidden")]);
    if (hasInert) el.inert = true;
    else el.setAttribute("aria-hidden", "true");
  });
  return () => touched.forEach(([el, inert, hidden]) => {
    if (hasInert) el.inert = inert;
    if (hidden == null) el.removeAttribute("aria-hidden"); else el.setAttribute("aria-hidden", hidden);
  });
}

let openCount = 0;
export const dialogOpen = () => openCount > 0;

// A modal dialog. `build(close)` returns the dialog's content; `close(value)` resolves the promise.
export function openDialog({ label, build, wide = false, initialFocus }) {
  return new Promise((resolve) => {
    const opener = document.activeElement;
    const id = "dlg-" + Math.random().toString(36).slice(2, 8);
    let restore = () => {};
    const close = (value) => {
      document.removeEventListener("keydown", onKey, true);
      backdrop.remove();
      restore();
      openCount = Math.max(0, openCount - 1);
      if (opener && opener.isConnected && typeof opener.focus === "function") opener.focus();
      resolve(value);
    };
    const box = h("div", { class: "dialog" + (wide ? " dialog-wide" : ""), role: "dialog", "aria-modal": "true", "aria-labelledby": id + "-t" });
    const backdrop = h("div", { class: "dialog-backdrop" }, box);
    backdrop.addEventListener("mousedown", (e) => { if (e.target === backdrop) close(false); });
    box.append(...[].concat(build(close, id + "-t")));
    function onKey(e) {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(false); return; }
      trapTab(e, box);
    }
    document.body.append(backdrop);
    restore = isolate(backdrop);
    openCount += 1;
    document.addEventListener("keydown", onKey, true);
    const target = (initialFocus && box.querySelector(initialFocus)) || focusables(box)[0];
    if (target) target.focus();
  });
}

// Accessible replacement for window.confirm. Resolves true only when the user chooses the confirm button.
export function confirmDialog({ title, body, confirm = "Continue", cancel = "Cancel", danger = false }) {
  return openDialog({
    label: title,
    initialFocus: ".dlg-cancel",
    build: (close, titleId) => [
      h("h2", { id: titleId }, title),
      body ? h("p", null, body) : null,
      h("div", { class: "actions" },
        h("button", { type: "button", class: "btn btn-secondary dlg-cancel", onclick: () => close(false) }, cancel),
        h("button", { type: "button", class: "btn dlg-confirm " + (danger ? "btn-danger" : "btn-primary"), id: "dlg-confirm", onclick: () => close(true) }, confirm)),
    ],
  });
}

// Dropdown menu bound to a button. Arrow keys move between items, Escape closes and returns focus.
export function bindMenu(button, menu) {
  const items = () => $$("[role='menuitem']:not([disabled])", menu);
  const open = (focusFirst) => {
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    document.addEventListener("mousedown", outside, true);
    if (focusFirst) items()[0]?.focus();
  };
  const close = (refocus) => {
    if (menu.hidden) return;
    menu.hidden = true;
    button.setAttribute("aria-expanded", "false");
    document.removeEventListener("mousedown", outside, true);
    if (refocus) button.focus();
  };
  const outside = (e) => { if (!menu.contains(e.target) && !button.contains(e.target)) close(false); };
  button.addEventListener("click", () => (menu.hidden ? open(false) : close(false)));
  button.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") { e.preventDefault(); open(true); }
  });
  menu.addEventListener("keydown", (e) => {
    const list = items(), i = list.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); close(true); }
    else if (e.key === "ArrowDown") { e.preventDefault(); list[(i + 1) % list.length]?.focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); list[(i - 1 + list.length) % list.length]?.focus(); }
    else if (e.key === "Home") { e.preventDefault(); list[0]?.focus(); }
    else if (e.key === "End") { e.preventDefault(); list[list.length - 1]?.focus(); }
    else if (e.key === "Tab") close(false);
  });
  menu.addEventListener("click", (e) => { if (e.target.closest("[role='menuitem']")) close(false); });
  return { open, close };
}
