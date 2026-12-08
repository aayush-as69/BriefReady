// Client presentation mode: a full-screen, read-only walk-through of the brief for a call or a screen share.
// It reads only what is already in this tab (no network request, nothing stored, nothing shared), shows only
// information that exists in the brief, and uses client-friendly wording: what the client told us, what we
// suggest, and what is still to decide.
import { h, toast } from "./dom.js";
import { state, itemById, entryStatus } from "./state.js";
import { isolate, trapTab } from "./ui.js";
import { projectName } from "./export.js";
import { orderedQuestions } from "./questions.js";

const AGREED = new Set(["confirmed", "reply", "user"]);
const PER_SLIDE = 6;
const IMPORTANCE = { must: "Must have", should: "Should have", could: "Could have" };
// Section → slide title and the part of the story it belongs to.
const SLIDES = [
  ["overview", "Project overview", "Overview"], ["objective", "Project overview", "Overview"],
  ["deliverables", "Deliverables", "Agreed scope"], ["features", "Features", "Agreed scope"], ["constraints", "Constraints", "Agreed scope"],
  ["timeline", "Timeline", "Agreed scope"], ["budget", "Budget", "Agreed scope"], ["responsibilities", "Responsibilities", "Agreed scope"],
  ["acceptance", "Acceptance criteria", "Agreed scope"], ["notes", "Additional notes", "Agreed scope"],
];
let deck = null; // { slides, index, sources, opener, overlay, restore }

function chunk(list, n) {
  const out = [];
  for (let i = 0; i < list.length; i += n) out.push(list.slice(i, i + n));
  return out;
}

// What each open decision means to the client, in plain words. The quote is the client's own.
function openPoint(b) {
  const it = itemById(b.item_id);
  const topic = it ? it.category_label || "" : "";
  const name = topic || b.text.split(/[:—]/)[0].trim();
  if (b.label === "unclear") return { title: name, detail: it ? `You said “${it.quote}”. We’d like to agree exactly what that means.` : b.text };
  return { title: name, detail: "Not discussed yet." };
}

function buildSlides() {
  const slides = [];
  const secs = state.brief ? state.brief.sections : [];
  const agreedBy = new Map();
  secs.forEach((s) => {
    const items = s.items.filter((i) => AGREED.has(i.label) && i.text.trim());
    const slide = SLIDES.find(([k]) => k === s.key);
    if (!items.length || !slide) return;
    const key = slide[1];
    agreedBy.set(key, { title: slide[1], kicker: slide[2], items: [...((agreedBy.get(key) || {}).items || []), ...items] });
  });
  const open = secs.flatMap((s) => s.items.filter((i) => i.label === "unclear" || i.label === "missing"));
  const tensions = state.analysis ? (state.analysis.tensions || []).filter((t) => !(state.tensionStatus || {})[t.id]) : [];
  const questions = orderedQuestions().filter((q) => q.text.trim() && !q.answered);
  const agreedCount = [...agreedBy.values()].reduce((n, s) => n + s.items.length, 0);
  let date = "";
  try { date = new Intl.DateTimeFormat(undefined, { dateStyle: "long" }).format(new Date()); } catch { date = ""; }

  slides.push({ kind: "cover", title: projectName(), lead: "Project brief for review", date,
    facts: [[agreedCount, "points agreed"], [open.length, "still to decide"], [questions.length, "questions for you"]] });
  agreedBy.forEach((s) => chunk(s.items, PER_SLIDE).forEach((part, i, all) =>
    slides.push({ kind: "agreed", kicker: s.kicker, title: s.title + (all.length > 1 ? ` (${i + 1} of ${all.length})` : ""), items: part })));
  chunk(open, PER_SLIDE).forEach((part, i, all) => slides.push({ kind: "open", kicker: "Open decisions", title: "Still to decide" + (all.length > 1 ? ` (${i + 1} of ${all.length})` : ""), points: part.map(openPoint) }));
  if (tensions.length) {
    chunk(tensions, 3).forEach((part, i, all) => slides.push({ kind: "risks", kicker: "Risks and dependencies", title: "Things that may pull in different directions" + (all.length > 1 ? ` (${i + 1} of ${all.length})` : ""), tensions: part }));
  }
  chunk(questions, PER_SLIDE).forEach((part, i, all) => slides.push({ kind: "questions", kicker: "Open decisions", title: "Questions for you" + (all.length > 1 ? ` (${i + 1} of ${all.length})` : ""), start: i * PER_SLIDE, questions: part }));
  slides.push({ kind: "end", kicker: "Next steps", title: "Next steps", steps: [
    questions.length ? "You answer the open questions, in a reply or right here on the call." : "Everything we need has been answered.",
    "We update the brief with your answers, keeping your own words as the source.",
    "We confirm the timeline and the quote against the agreed brief."] });
  return slides;
}

function itemView(item) {
  const ours = item.label === "user";
  const edited = !ours && entryStatus(item) === "edited";
  return h("li", { class: "p-item" + (ours ? " ours" : "") },
    h("div", { class: "p-item-top" },
      h("span", { class: "p-tag " + (ours ? "ours" : "said") }, ours ? "Our suggestion" : edited ? "You told us · our wording" : "You told us"),
      item.importance ? h("span", { class: "p-tag imp" }, IMPORTANCE[item.importance]) : null),
    h("p", { class: "p-text" }, item.text),
    !ours && item.quote ? h("p", { class: "p-source p-own" }, `In your words: “${item.quote}”`) : null);
}

function slideView(s, n, total) {
  const body = [];
  if (s.kind === "cover") {
    body.push(h("p", { class: "p-kicker" }, s.lead),
      s.date ? h("p", { class: "p-date" }, s.date) : null,
      h("ul", { class: "p-facts" }, s.facts.map(([v, t]) => h("li", null, h("strong", null, String(v)), h("span", null, t)))),
      h("p", { class: "p-hint" }, "Use → and ← to move between slides. Press Esc to leave."));
  } else if (s.kind === "agreed") {
    body.push(h("ul", { class: "p-list" }, s.items.map(itemView)));
  } else if (s.kind === "open") {
    body.push(h("ul", { class: "p-list" }, s.points.map((p) => h("li", { class: "p-item open" },
      h("p", { class: "p-text" }, h("strong", null, p.title)), h("p", { class: "p-detail" }, p.detail)))));
  } else if (s.kind === "risks") {
    body.push(h("ul", { class: "p-list p-risks" }, s.tensions.map((t) => h("li", { class: "p-item risk" },
      h("p", { class: "p-text" }, h("strong", null, t.title)),
      h("div", { class: "p-pair" }, t.evidence.map((e) => h("p", { class: "p-quote" }, "“" + e.quote + "”"))),
      h("p", { class: "p-detail" }, t.question)))));
  } else if (s.kind === "questions") {
    body.push(h("ol", { class: "p-questions", start: String(s.start + 1) }, s.questions.map((q) => h("li", null, q.text))));
  } else {
    body.push(h("ol", { class: "p-steps" }, s.steps.map((t) => h("li", null, t))));
  }
  return h("section", { class: `p-slide p-${s.kind}`, "aria-roledescription": "slide", "aria-label": `${n} of ${total}: ${s.title}` },
    s.kind === "cover" ? h("img", { class: "p-logo", src: "/img/briefready-mark.png", alt: "", width: "56", height: "58" }) : null,
    s.kicker ? h("p", { class: "p-section" }, s.kicker) : null,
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
  if (k === "Tab") return trapTab(e, deck.overlay);
  if (e.target.closest && e.target.closest("button") && (k === " " || k === "Enter")) return; // let buttons work
  if (["ArrowRight", "PageDown", " "].includes(k)) { e.preventDefault(); go(deck.index + 1); }
  else if (["ArrowLeft", "PageUp"].includes(k)) { e.preventDefault(); go(deck.index - 1); }
  else if (k === "Home") { e.preventDefault(); go(0); }
  else if (k === "End") { e.preventDefault(); go(deck.slides.length - 1); }
}

export function openPresentation() {
  if (!state.analysis || !state.brief) return toast("Analyse a request first, then present the brief.", "error");
  if (deck) return;
  const btn = (cls, label, fn, attrs = {}) => h("button", Object.assign({ type: "button", class: "btn " + cls, onclick: fn }, attrs), label);
  const overlay = h("div", { id: "presentation", class: "presentation", role: "dialog", "aria-modal": "true", "aria-label": "Client presentation" },
    h("div", { class: "p-top" },
      h("span", { class: "p-brand" }, h("img", { src: "/img/briefready-mark.png", alt: "", width: "22", height: "23" }), "BriefReady"),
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
  document.body.append(overlay);
  deck.restore = isolate(overlay);
  document.body.classList.add("presenting");
  document.addEventListener("keydown", onKey);
  paint();
}

export function closePresentation() {
  if (!deck) return;
  const { overlay, opener, restore } = deck;
  deck = null;
  document.removeEventListener("keydown", onKey);
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  overlay.remove();
  restore();
  document.body.classList.remove("presenting");
  if (opener && opener.isConnected) opener.focus();
}

export const isPresenting = () => Boolean(deck);
export const _slidesForTest = buildSlides;
