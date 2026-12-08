// Small DOM helpers. All dynamic content is inserted as text nodes, never as HTML.
const NS = "http://www.w3.org/2000/svg";
// One stroke icon set (24px grid, 1.75 stroke), drawn here so no icon font or external file is needed.
const ICONS = {
  "check-circle": "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM8 12l3 3 5-6",
  check: "M5 12.5l4.5 4.5L19 7.5",
  help: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01",
  "x-circle": "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM15 9l-6 6M9 9l6 6",
  "dashed-circle": "M10.1 2.2a10 10 0 0 1 3.8 0M17.6 3.8a10 10 0 0 1 2.6 2.6M21.8 10.1a10 10 0 0 1 0 3.8M20.2 17.6a10 10 0 0 1-2.6 2.6M13.9 21.8a10 10 0 0 1-3.8 0M6.4 20.2a10 10 0 0 1-2.6-2.6M2.2 13.9a10 10 0 0 1 0-3.8M3.8 6.4a10 10 0 0 1 2.6-2.6",
  edit: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z",
  alert: "M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  conflict: "M7 4v16M17 4v16M3 8l4-4 4 4M13 16l4 4 4-4",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  up: "m18 15-6-6-6 6",
  down: "m6 9 6 6 6-6",
  right: "m9 6 6 6-6 6",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6",
  undo: "M9 14 4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11",
  redo: "m15 14 5-5-5-5M20 9H9.5a5.5 5.5 0 0 0 0 11H13",
  plus: "M12 5v14M5 12h14",
  download: "M12 3v12M7 10l5 5 5-5M4 21h16",
  target: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 12h.01",
  shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10zM9 12l2 2 4-4",
  user: "M20 21a8 8 0 0 0-16 0M12 13a5 5 0 1 0 0-10 5 5 0 0 0 0 10z",
  clock: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 6v6l4 2",
  quote: "M7 7h4v4c0 3-2 5-4 6M15 7h4v4c0 3-2 5-4 6",
  restore: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5",
  mail: "M3 5h18v14H3zM3 6l9 7 9-7",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3",
  minus: "M5 12h14",
  reply: "M9 17 4 12l5-5M4 12h11a5 5 0 0 1 5 5v2",
  arrow: "M5 12h14M13 6l6 6-6 6",
  doc: "M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8zM14 3v5h5M9 13h6M9 17h6",
  grip: "M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01",
  history: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2",
};

export function icon(name, cls) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon" + (cls ? " " + cls : ""));
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(NS, "path");
  path.setAttribute("d", ICONS[name] || "");
  svg.appendChild(path);
  return svg;
}

export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === false || value == null) continue;
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key === "dataset") Object.assign(el.dataset, value);
    else if (key === "style") el.style.cssText = String(value); // CSSOM, allowed by the CSP; a style attribute is not
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2).toLowerCase(), value);
    else if (value === true) el.setAttribute(key, "");
    else el.setAttribute(key, String(value));
  }
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false) continue;
    el.append(typeof child === "object" && child.nodeType ? child : document.createTextNode(String(child)));
  }
  return el;
}

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const LABELS = {
  confirmed: "Confirmed", unclear: "Unclear", missing: "Missing", user: "Added by you", reply: "Confirmed (from reply)",
  tension: "Conflict", retracted: "Retracted", corrected: "Corrected", review: "Needs review", edited: "Edited by you",
};
const LABEL_ICONS = {
  confirmed: "check", reply: "check", unclear: "help", missing: "dashed-circle", user: "user", tension: "conflict",
  retracted: "x-circle", corrected: "edit", review: "alert", edited: "edit",
};

export function labelName(label) {
  return LABELS[label] || label;
}

// A badge always carries its meaning in text and an icon, never in colour alone.
export function badge(label, text) {
  return h("span", { class: `badge badge-${label}` }, icon(LABEL_ICONS[label] || "help"), text || labelName(label));
}

const PRIORITY_NAMES = { critical: "Critical", high: "High", medium: "Medium", low: "Low" };
export function priorityBadge(priority) {
  const p = PRIORITY_NAMES[priority] ? priority : "medium";
  return h("span", { class: `badge badge-${p}`, title: "Priority: " + PRIORITY_NAMES[p] }, PRIORITY_NAMES[p]);
}

// An icon-only button: the label is its accessible name and its tooltip.
export function iconButton(name, label, onclick, attrs = {}) {
  const { class: cls, ...rest } = attrs;
  return h("button", { type: "button", class: "btn btn-ghost btn-icon" + (cls ? " " + cls : ""), "aria-label": label, "data-tip": label, onclick, ...rest }, icon(name));
}

export function emptyState(title, text, ...extra) {
  return h("div", { class: "empty" }, title ? h("strong", null, title) : null, text, ...extra);
}

let toastTimer = null;
export function toast(message, kind) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = message;
  el.className = "toast show" + (kind === "error" ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), kind === "error" ? 5200 : 2800);
}

export async function copyText(text, okMessage) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const ta = h("textarea", { "aria-hidden": "true", class: "offscreen" });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
    if (!ok) {
      toast("Copy is blocked by the browser. Select the text and copy it manually.", "error");
      return false;
    }
  }
  toast(okMessage || "Copied to clipboard");
  return true;
}

export function download(filename, content, mime) {
  const blob = content instanceof Uint8Array ? new Blob([content], { type: mime }) : new Blob([content], { type: (mime || "text/plain") + ";charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = h("a", { href: url, download: filename });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function autosize(textarea) {
  textarea.style.height = "auto";
  textarea.style.height = Math.max(textarea.scrollHeight, 24) + "px";
}

export function fmt(n) {
  return Number(n).toLocaleString("en-US");
}

export function plural(n, one, many) {
  return `${fmt(n)} ${n === 1 ? one : many || one + "s"}`;
}

export function timeText(ms, withDate) {
  if (!ms) return "";
  try {
    return new Intl.DateTimeFormat(undefined, withDate ? { dateStyle: "medium", timeStyle: "short" } : { timeStyle: "short" }).format(new Date(ms));
  } catch {
    return new Date(ms).toLocaleString();
  }
}

export const reducedMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
export const scrollBehavior = () => (reducedMotion() ? "auto" : "smooth");

export function rerender(detail) {
  window.dispatchEvent(new CustomEvent("br:render", { detail: detail || {} }));
}
