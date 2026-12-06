import "./enhance.js";
// BriefReady front end: boot, paste/analyse flow, tabs, and rendering orchestration.
import { $, h, icon, badge, fmt } from "./dom.js";
import { api } from "./api.js";
import { state, resetSession, counts } from "./state.js";
import { renderSource, renderInspector, markSelected } from "./source.js";
import { renderAnalysis, renderTensions, renderQuestions } from "./views.js";
import { renderBrief, renderChecklist } from "./brief.js";
import { renderReply, renderChangelog } from "./reply.js";

const TABS = [
  { id: "analysis", label: "Analysis", count: () => state.analysis.items.length, render: renderAnalysis },
  { id: "tensions", label: "Tensions", count: () => (state.analysis.tensions || []).length, render: renderTensions },
  { id: "questions", label: "Questions", count: () => state.questions.length, render: renderQuestions },
  { id: "brief", label: "Brief", render: renderBrief },
  { id: "checklist", label: "Checklist", count: () => state.checklist.length, render: renderChecklist },
  { id: "reply", label: "Client reply", render: renderReply },
  { id: "log", label: "Change log", count: () => state.changelog.length, render: renderChangelog },
];

const textarea = $("#request-text");
const counter = $("#char-count");

function updateCounter() {
  const len = textarea.value.length;
  const max = state.config.max_chars;
  counter.textContent = `${fmt(len)} / ${fmt(max)}` + (len >= max ? " — limit reached" : "");
  counter.classList.toggle("warn", len >= max * 0.9);
}

function showError(message) {
  const el = $("#input-error");
  el.textContent = message;
  el.hidden = !message;
}

function showInput() {
  $("#workspace").hidden = true;
  $("#input-view").hidden = false;
  let back = $("#btn-back");
  if (state.analysis && !back) {
    back = h("button", { type: "button", class: "btn btn-secondary", id: "btn-back", onclick: showWorkspace }, "Back to analysis");
    $(".actions", $("#input-form")).append(back);
  } else if (!state.analysis && back) back.remove();
  textarea.focus();
}

function showWorkspace() {
  $("#workspace").hidden = false;
  renderAll();
  $("#workspace").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ------------------------------------------------------------ rendering
function renderStatus() {
  const a = state.analysis;
  const c = counts();
  const mode = $("#mode-badge");
  mode.replaceChildren(icon("shield"), a.mode_label);
  mode.className = "badge badge-mode" + (a.mode === "rules_fallback" ? " fallback" : "");
  const vc = $("#verify-counter");
  vc.className = "verify-counter" + (c.verified === c.quoted ? "" : " bad");
  vc.replaceChildren(icon("check-circle"), `${c.verified}/${c.quoted} quotes verified`);
  $("#count-chips").replaceChildren(badge("confirmed", `${c.confirmed} Confirmed`), badge("unclear", `${c.unclear} Unclear`), badge("missing", `${c.missing} Missing`));
  const go = (f, target) => () => { if (f) { state.filter = f; renderAll(); } $(target).scrollIntoView({ behavior: "smooth", block: "start" }); };
  const stat = (cls, ic, n, label, sub, onclick) => h("button", { type: "button", class: "stat " + cls, "aria-label": `${label}: ${n}. Show details`, onclick }, h("span", { class: "stat-ic" }, icon(ic)), h("div", null, h("span", { class: "stat-label" }, label), h("strong", null, String(n)), h("small", null, sub)));
  $("#stats-strip").replaceChildren(
    stat("s-green", "check-circle", c.confirmed, "Confirmed", "Directly stated", go("confirmed", "#sec-register")),
    stat("s-amber", "alert", c.unclear, "Unclear", "Mentioned, undefined", go("unclear", "#sec-register")),
    stat("s-red", "alert", c.missing, "Missing", "No statement found", go("missing", "#sec-register")),
    stat("s-slate", "alert", (a.tensions || []).length, "Conflicts", "Worth discussing", go(null, "#sec-tensions")));
  let note = a.mode_note;
  if (a.privacy && (a.privacy.emails_detected || a.privacy.phones_detected)) {
    note += ` Contact details detected (${a.privacy.emails_detected} email, ${a.privacy.phones_detected} phone) would be masked before any AI call.`;
  }
  $("#mode-note").textContent = note;
  const warnings = $("#warnings");
  warnings.replaceChildren(...(a.warnings || []).map((w) => h("p", { class: "warning" }, "⚠ " + w)));
}

function renderTabs() {
  const list = $("#tablist");
  list.replaceChildren(
    ...TABS.map((t) => {
      const n = t.count ? t.count() : null;
      return h("button", {
        type: "button", role: "tab", class: "tab", id: "tab-" + t.id, "aria-controls": "panel-" + t.id,
        "aria-selected": String(state.activeTab === t.id), tabindex: state.activeTab === t.id ? "0" : "-1",
        onclick: () => { state.activeTab = t.id; renderAll(); },
        onkeydown: (e) => {
          const i = TABS.findIndex((x) => x.id === state.activeTab);
          const next = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 : null;
          if (next == null) return;
          e.preventDefault();
          state.activeTab = TABS[(next + TABS.length) % TABS.length].id;
          renderAll();
          $("#tab-" + state.activeTab).focus();
        },
      }, t.label, n != null ? h("span", { class: "count" }, String(n)) : null);
    }),
  );
}

function renderSections() {
  const fill = (sel, node) => $(sel).replaceChildren(node);
  const t = (state.analysis.tensions || []).length;
  $("#sec-tensions").hidden = !t;
  fill("#sec-register", renderAnalysis());
  if (t) fill("#tensions-body", renderTensions());
  fill("#brief-body", renderBrief()); fill("#checklist-body", renderChecklist());
  fill("#questions-body", renderQuestions());
  fill("#reply-body", renderReply()); fill("#log-body", renderChangelog());
}

function renderPanel() {
  const tab = TABS.find((t) => t.id === state.activeTab);
  const panel = h("div", { class: "tab-panel", role: "tabpanel", id: "panel-" + tab.id, "aria-labelledby": "tab-" + tab.id, tabindex: "-1" }, tab.render());
  $("#panels").replaceChildren(panel);
}

function renderAll(detail) {
  if (!state.analysis) return;
  const activeId = document.activeElement && document.activeElement.id;
  renderStatus();
  renderSections();
  renderSource();
  renderInspector();
  markSelected();
  $("#toggle-highlights").checked = state.showAll;
  const focusSel = detail && (detail.focusSelector || detail.focusLast);
  const target = focusSel ? document.querySelector(focusSel) : activeId ? document.getElementById(activeId) : null;
  if (target) target.focus();
}

window.addEventListener("br:render", (e) => renderAll(e.detail));

// ------------------------------------------------------- analyse workflow
function startSession(text, result) {
  resetSession();
  state.text = text;
  state.analysis = result;
  state.brief = result.brief;
  state.checklist = result.checklist;
  state.questions = result.questions.map((q) => ({ ...q }));
  state.deferred = result.deferred_questions || [];
  showWorkspace();
  $("#source-title").setAttribute("tabindex", "-1");
  $("#source-title").focus({ preventScroll: true });
}

async function analyse(event) {
  event.preventDefault();
  showError("");
  const text = textarea.value;
  if (!text.trim()) {
    showError("Please paste a client request first — the box is empty.");
    textarea.focus();
    return;
  }
  const button = $("#btn-analyze");
  const label = $(".btn-label", button);
  button.disabled = true;
  $("#input-form").setAttribute("aria-busy", "true");
  label.textContent = "Analysing…";
  button.prepend(h("span", { class: "spinner", "aria-hidden": "true" }));
  try {
    const useAi = Boolean($("#use-ai").checked) && !$("#ai-option").hidden;
    const result = await api("/api/analyze", { text, use_ai: useAi });
    if (state.analysis) {
      const ok = true; // re-analysis replaces the session; the previous brief edits are discarded by design
      if (!ok) return;
    }
    startSession(text, result);
  } catch (err) {
    showError(err.message);
  } finally {
    button.disabled = false;
    $("#input-form").removeAttribute("aria-busy");
    label.textContent = "Analyse request";
    $(".spinner", button)?.remove();
  }
}

function newAnalysis() {
  if (state.analysis && !window.confirm("Start a new analysis? Your current brief, questions and change log will be cleared. (They are not stored anywhere else.)")) return;
  resetSession();
  textarea.value = "";
  updateCounter();
  showError("");
  $("#sample-select").value = "";
  showInput();
}

async function boot() {
  textarea.addEventListener("input", () => { updateCounter(); showError(""); });
  $("#input-form").addEventListener("submit", analyse);
  $("#btn-clear").addEventListener("click", () => { textarea.value = ""; updateCounter(); showError(""); textarea.focus(); });
  $("#new-analysis").addEventListener("click", newAnalysis);
  $("#btn-edit-request").addEventListener("click", showInput);
  $("#toggle-highlights").addEventListener("change", (e) => { state.showAll = e.target.checked; renderSource(); });
  $("#sample-select").addEventListener("change", (e) => {
    const sample = state.samples.find((s) => s.id === e.target.value);
    if (!sample) return;
    textarea.value = sample.text;
    updateCounter();
    showError("");
    if (state.analysis) showInput();
    textarea.focus();
  });
  updateCounter();
  try {
    const [config, samples] = await Promise.all([api("/api/config"), api("/api/samples")]);
    state.config = config;
    state.samples = samples.samples;
    $("#ai-option").hidden = !config.ai_available;
    $("#version").textContent = "v" + config.version;
    $("#sample-select").append(...state.samples.map((s) => h("option", { value: s.id }, s.label)));
    textarea.maxLength = config.max_chars;
    updateCounter();
  } catch (err) {
    showError(err.message);
  }
}

boot();

const NAV = { analysis: "#workspace", brief: "#sec-brief", questions: "#sec-questions", reply: "#sec-reply" };
document.querySelectorAll("[data-nav]").forEach((b) => b.addEventListener("click", () => {
  if ($("#workspace").hidden) { $("#request-text").focus(); return; }
  $(NAV[b.dataset.nav]).scrollIntoView({ behavior: "smooth", block: "start" });
}));
