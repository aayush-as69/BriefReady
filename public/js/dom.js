// Small DOM helpers. All dynamic content is inserted as text nodes, never as HTML.
const NS = "http://www.w3.org/2000/svg";
const ICONS = {
  "check-circle": "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM8 12l3 3 5-6",
  help: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01",
  "x-circle": "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM15 9l-6 6M9 9l6 6",
  edit: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z",
  alert: "M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  copy: "M8 8h12v12H8zM4 16V4h12",
  up: "m18 15-6-6-6 6",
  down: "m6 9 6 6 6-6",
  trash: "M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6",
  undo: "M3 7v6h6M3 13a9 9 0 1 0 3-7",
  redo: "M21 7v6h-6M21 13a9 9 0 1 1-3-7",
  plus: "M12 5v14M5 12h14",
  download: "M12 3v12M7 10l5 5 5-5M4 21h16",
  target: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
  shield: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10zM9 12l2 2 4-4",
};

export function icon(name) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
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

const LABELS = { confirmed: "Confirmed", unclear: "Unclear", missing: "Missing", user: "User-added", reply: "Confirmed (from reply)", tension: "Potential tension", retracted: "Retracted", corrected: "Corrected", review: "Needs review" };
const LABEL_ICONS = { confirmed: "check-circle", reply: "check-circle", unclear: "help", missing: "x-circle", user: "edit", tension: "alert", retracted: "x-circle", corrected: "edit", review: "alert" };

export function labelName(label) {
  return LABELS[label] || label;
}

// A badge always carries its meaning in text and an icon, never in colour alone.
export function badge(label, text) {
  return h("span", { class: `badge badge-${label}` }, icon(LABEL_ICONS[label] || "help"), text || labelName(label));
}

export function priorityBadge(priority) {
  return h("span", { class: `badge badge-${priority}`, title: "Priority: " + priority }, priority.charAt(0).toUpperCase() + priority.slice(1));
}

let toastTimer = null;
export function toast(message, kind) {
  const el = $("#toast");
  el.textContent = message;
  el.className = "toast show" + (kind === "error" ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

export async function copyText(text, okMessage) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const ta = h("textarea", { "aria-hidden": "true", style: "position:fixed;left:-9999px;top:0" });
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
  textarea.style.height = Math.max(textarea.scrollHeight, 30) + "px";
}

export function fmt(n) {
  return Number(n).toLocaleString("en-US");
}
