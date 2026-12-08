// Client presentation mode: a full-screen, read-only walk-through of the brief for a call or a screen share.
// It reads only what is already in this tab (no network request, nothing stored, nothing shared) and uses
// client-friendly wording: what the client told us, what we suggest, and what is still to decide.
import { h, toast } from "./dom.js";
import { state, itemById } from "./state.js";

const AGREED = new Set(["confirmed", "reply", "user"]);
const PER_SLIDE = 7;
const IMPORTANCE = { must: "Must have", should: "Should have", could: "Could have" };
let deck = null; // { slides, index, sources, opener, overlay }

const friendlyTitle = (t) => t.replace(/^Confirmed\s+/i, "").replace(/^./, (c) => c.toUpperCase());

function projectName() {
  const d = state.analysis && state.analysis.items.find((i) => i.label === "confirmed" && i.category === "deliverables");
  return d ? d.quote.replace(/^./, (c) => c.toUpperCase()) : "Your project";
}

function chunk(list, n) {
  const out = [];
  for (let i = 0; i < list.length; i += n) out.push(list.slice(i, i + n));
  return out;
}

// What each open decision means to the client, in plain words. The quote is the client's own.
function openPoint(b) {
  const it = itemById(b.item_id);
  if (b.label === "tension") {
    return { title: "Two things that may pull in different directions", detail: b.text, quotes: (b.evidence || []).map((e) => e.quote) };
  }
  const topic = it ? it.category_label || "" : "";
  const name = topic || b.text.split(/[:—]/)[0].trim();
  if (b.label === "unclear") return { title: name, detail: it ? `You said “${it.quote}”. We’d like to agree exactly what that means.` : b.text, quotes: it ? [it.quote] : [] };
  return { title: name, detail: "Not discussed yet.", quotes: [] };
}

function buildSlides() {
  const slides = [];
  const secs = state.brief ? state.brief.sections : [];
  const agreed = secs.map((s) => ({ title: friendlyTitle(s.title), items: s.items.filter((i) => AGREED.has(i.label) && i.text.trim()) })).filter((s) => s.items.length);
  const open = secs.flatMap((s) => s.items.filter((i) => !AGREED.has(i.label)));
  const questions = state.questions.filter((q) => q.text.trim() && !q.answered);
  slides.push({ kind: "cover", title: projectName(), lead: "Project brief for review",
    facts: [[agreed.reduce((n, s) => n + s.items.length, 0), "points agreed"], [open.length, "still to decide"], [questions.length, "questions for you"]] });
  agreed.forEach((s) => chunk(s.items, PER_SLIDE).forEach((part, i, all) => slides.push({ kind: "agreed", title: s.title + (all.length > 1 ? ` (${i + 1} of ${all.length})` : ""), items: part })));
  chunk(open, PER_SLIDE).forEach((part, i, all) => slides.push({ kind: "open", title: "Still to decide" + (all.length > 1 ? ` (${i + 1} of ${all.length})` : ""), points: part.map(openPoint) }));
  chunk(questions, PER_SLIDE).forEach((part, i, all) => slides.push({ kind: "questions", title: "Questions for you" + (all.length > 1 ? ` (${i + 1} of ${all.length})` : ""), start: i * PER_SLIDE, questions: part }));
  slides.push({ kind: "end", title: "Next steps", steps: [
    questions.length ? "You answer the open questions, in a reply or right here on the call." : "Everything we need has been answered.",
    "We update the brief with your answers, keeping your own words as the source.",
    "We send the timeline and quote based on the agreed brief."] });
  return slides;
}

function itemView(item) {
  const ours = item.label === "user";
  return h("li", { class: "p-item" + (ours ? " ours" : "") },
    h("div", { class: "p-item-top" },
      h("span", { class: "p-tag " + (ours ? "ours" : "said") }, ours ? "Our suggestion" : "You told us"),
      item.importance ? h("span", { class: "p-tag imp" }, IMPORTANCE[item.importance]) : null),
    h("p", { class: "p-text" }, item.text),
    !ours && item.quote ? h("p", { class: "p-source p-own" }, `In your words: “${item.quote}”`) : null);
}

function slideView(s, n, total) {
  const body = [];
  if (s.kind === "cover") {
    body.push(h("p", { class: "p-kicker" }, s.lead),
      h("ul", { class: "p-facts" }, s.facts.map(([v, t]) => h("li", null, h("strong", null, String(v)), h("span", null, t)))),
      h("p", { class: "p-hint" }, "Use → and ← to move between slides. Press Esc to leave."));
  } else if (s.kind === "agreed") {
    body.push(h("ul", { class: "p-list" }, s.items.map(itemView)));
  } else if (s.kind === "open") {
    body.push(h("ul", { class: "p-list" }, s.points.map((p) => h("li", { class: "p-item open" },
      h("p", { class: "p-text" }, h("strong", null, p.title)), h("p", { class: "p-detail" }, p.detail),
      p.quotes.length > 1 ? h("p", { class: "p-source" }, p.quotes.map((q) => `“${q}”`).join("  ·  ")) : null))));
  } else if (s.kind === "questions") {
    body.push(h("ol", { class: "p-questions", start: String(s.start + 1) }, s.questions.map((q) => h("li", null, q.text))));
  } else {
    body.push(h("ol", { class: "p-steps" }, s.steps.map((t) => h("li", null, t))));
  }
  return h("section", { class: `p-slide p-${s.kind}`, "aria-roledescription": "slide", "aria-label": `${n} of ${total}: ${s.title}` },
    h("h2", { class: "p-title", tabindex: "-1" }, s.title), ...body);
}

function paint(focus = true) {
  const { slides, index, overlay } = deck;
  const stage = overlay.querySelector(".p-stage");
  stage.replaceChildren(slideView(slides[index], index + 1, slides.length));
  overlay.querySelector(".p-count").textContent = `Slide ${index + 1} of ${slides.length}`;
  overlay.querySelector(".p-prev").disabled = index === 0;
  overlay.querySelector(".p-next").disabled = index === slides.length - 1;
  overlay.querySelector(".p-bar span").style.width = `${((index + 1) / slides.length) * 100}%`;
  overlay.classList.toggle("show-sources", deck.sources);
  if (focus) stage.querySelector(".p-title").focus();
}

function go(to) {
  const next = Math.max(0, Math.min(deck.slides.length - 1, to));
  if (next === deck.index) return;
  deck.index = next;
  paint();
}

function onKey(e) {
  if (!deck) return;
  const k = e.key;
  if (k === "Escape") { e.preventDefault(); return closePresentation(); }
  if (k === "Tab") return trapTab(e);
  if (e.target.closest && e.target.closest("button") && (k === " " || k === "Enter")) return; // let buttons work
  if (["ArrowRight", "PageDown", " "].includes(k)) { e.preventDefault(); go(deck.index + 1); }
  else if (["ArrowLeft", "PageUp"].includes(k)) { e.preventDefault(); go(deck.index - 1); }
  else if (k === "Home") { e.preventDefault(); go(0); }
  else if (k === "End") { e.preventDefault(); go(deck.slides.length - 1); }
}

function trapTab(e) {
  const f = [...deck.overlay.querySelectorAll("button:not([disabled]), [tabindex='-1'].p-title")];
  const first = f[0], last = f[f.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}

export function openPresentation() {
  if (!state.analysis || !state.brief) return toast("Analyse a request first, then present the brief.", "error");
  if (deck) return;
  const btn = (cls, label, fn, attrs = {}) => h("button", Object.assign({ type: "button", class: "btn " + cls, onclick: fn }, attrs), label);
  const overlay = h("div", { id: "presentation", class: "presentation", role: "dialog", "aria-modal": "true", "aria-label": "Client presentation" },
    h("div", { class: "p-top" },
      h("span", { class: "p-brand" }, "BriefReady"),
      h("span", { class: "p-count", role: "status" }),
      h("span", { class: "p-spacer" }),
      btn("btn-ghost p-sources", "Show the client’s words", () => {
        deck.sources = !deck.sources;
        overlay.querySelector(".p-sources").setAttribute("aria-pressed", String(deck.sources));
        paint(false);
      }, { "aria-pressed": "false" }),
      document.fullscreenEnabled ? btn("btn-ghost p-full", "Full screen", () => {
        if (document.fullscreenElement) document.exitFullscreen();
        else overlay.requestFullscreen().catch(() => toast("Full screen is not available in this browser.", "error"));
      }) : null,
      btn("btn-secondary p-exit", "Exit (Esc)", () => closePresentation())),
    h("div", { class: "p-stage" }),
    h("div", { class: "p-bottom" },
      btn("btn-secondary p-prev", "← Previous", () => go(deck.index - 1)),
      h("div", { class: "p-bar", "aria-hidden": "true" }, h("span")),
      btn("btn-primary p-next", "Next →", () => go(deck.index + 1))));
  deck = { slides: buildSlides(), index: 0, sources: false, opener: document.activeElement, overlay };
  const hasInert = "inert" in HTMLElement.prototype; // older browsers: hide the page from assistive technology instead
  [...document.body.children].forEach((el) => {
    if (el === overlay) return;
    el.dataset.pInert = (el.inert ? "1" : "") + "|" + (el.getAttribute("aria-hidden") || "");
    if (hasInert) el.inert = true;
    else el.setAttribute("aria-hidden", "true");
  });
  document.body.append(overlay);
  document.body.classList.add("presenting");
  document.addEventListener("keydown", onKey);
  paint();
}

export function closePresentation() {
  if (!deck) return;
  const { overlay, opener } = deck;
  deck = null;
  document.removeEventListener("keydown", onKey);
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  overlay.remove();
  [...document.body.children].forEach((el) => {
    if (!("pInert" in el.dataset)) return;
    const [inert, hidden] = el.dataset.pInert.split("|");
    if ("inert" in HTMLElement.prototype) el.inert = inert === "1";
    if (hidden) el.setAttribute("aria-hidden", hidden); else el.removeAttribute("aria-hidden");
    delete el.dataset.pInert;
  });
  document.body.classList.remove("presenting");
  if (opener && opener.isConnected) opener.focus();
}

export const _slidesForTest = buildSlides;
