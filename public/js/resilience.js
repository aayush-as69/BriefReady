// Error recovery that keeps the user's work on screen. Nothing here sends anything anywhere: errors are shown to
// the user and logged to this browser's console only (there is no telemetry).
import { h } from "./dom.js";

let lastShown = 0;

function banner() {
  let el = document.getElementById("app-status");
  if (!el) {
    el = h("div", { id: "app-status", class: "app-status", role: "status", "aria-live": "polite", hidden: true });
    document.body.prepend(el);
  }
  return el;
}

// Show a message that stays until dismissed (or until `autoHideMs`), unlike the short toast.
export function showStatus(message, kind = "info", autoHideMs = 0) {
  const el = banner();
  el.className = "app-status " + kind;
  el.replaceChildren(h("span", null, message),
    h("button", { type: "button", class: "btn btn-ghost btn-sm", onclick: () => { el.hidden = true; } }, "Dismiss"));
  el.hidden = false;
  if (autoHideMs) setTimeout(() => { if (el.firstChild && el.firstChild.textContent === message) el.hidden = true; }, autoHideMs);
}

function onUnexpected(detail) {
  console.error("BriefReady:", detail); // local console only
  const now = Date.now();
  if (now - lastShown < 5000) return; // one message for a burst of errors
  lastShown = now;
  showStatus("Something went wrong on this page. Your work has not been lost. If a button stops responding, copy or "
    + "export what you need (or turn on “Save my work in this browser”) and reload the page.", "error");
}

export function installResilience() {
  window.addEventListener("error", (e) => onUnexpected(e.error || e.message));
  window.addEventListener("unhandledrejection", (e) => onUnexpected(e.reason));
  window.addEventListener("offline", () => showStatus("You are offline. You can keep reading and editing; analysing, "
    + "applying replies and exporting need the BriefReady server and will work again once you are back online.", "warn"));
  window.addEventListener("online", () => showStatus("Back online.", "ok", 4000));
  if (navigator.onLine === false) window.dispatchEvent(new Event("offline"));
}
