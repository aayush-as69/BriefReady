// Copy, download and print the brief. The server formats every export from the brief as it is on screen; it
// re-checks each client quotation against the source documents, so an entry can only be exported as
// client-stated when its quotation is really in the client's words.
import { h, copyText, download, toast } from "./dom.js";
import { state, counts, audit } from "./state.js";
import { api } from "./api.js";
import { orderedQuestions, groupOf } from "./questions.js";

export function projectName() {
  if (state.projectName) return state.projectName;
  const d = state.analysis && state.analysis.items.find((i) => i.label === "confirmed" && i.category === "deliverables");
  return d ? d.quote.replace(/^./, (c) => c.toUpperCase()) : "Project brief";
}

function documents() {
  const docs = { request: state.text };
  state.replies.forEach((r) => { docs[r.id] = r.text; });
  return docs;
}

export function exportPayload(format, section) {
  const c = counts();
  const brief = {
    sections: state.brief.sections.map((s) => ({
      key: s.key,
      items: s.items.filter((i) => i.text.trim()).map((i) => ({
        text: i.text, label: i.label, quote: i.quote, start: i.start, end: i.end, doc: i.doc, edited: i.edited,
        importance: i.importance || undefined,
        signoffs: (i.acks || []).filter((a) => !a.revokedAt).map((a) => ({ name: a.name, role: a.role, date: longDate(a.at), current: a.textAtAck === i.text })),
      })),
    })),
  };
  let date = "";
  try { date = new Intl.DateTimeFormat("en-GB", { dateStyle: "long" }).format(new Date()); } catch { date = new Date().toDateString(); }
  return {
    format, section: section || undefined, brief, documents: documents(),
    checklist: state.checklist.filter((k) => k.name.trim()).map((k) => ({
      name: k.name, description: k.description, quote: k.quote, start: k.start, end: k.end, doc: k.doc, done: k.done, source: k.source,
    })),
    questions: orderedQuestions().filter((q) => q.text.trim() && !q.answered).map((q) => ({ text: q.text, priority: q.priority, group: groupOf(q) })),
    meta: {
      mode_label: state.analysis.mode_label, verified_quotes: `${c.verified}/${c.quoted}`, title: projectName(), date,
      replies: state.replies.length, open_questions: state.questions.filter((q) => q.text.trim() && !q.answered).length,
    },
  };
}

function longDate(ms) {
  try { return new Intl.DateTimeFormat("en-GB", { dateStyle: "long" }).format(new Date(ms)); } catch { return new Date(ms).toDateString(); }
}

const fromBase64 = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));

export async function runExport(format, section, action) {
  try {
    const res = await api("/api/export", exportPayload(format, section));
    audit(action === "copy" ? "copied brief" : "exported brief", { detail: format.toUpperCase() + (section ? ", one section" : "") });
    if (action === "copy") await copyText(res.content, section ? "Section copied" : "Brief copied to clipboard");
    else {
      download(res.filename, res.content_base64 ? fromBase64(res.content_base64) : res.content, res.mime);
      toast("Downloaded " + res.filename);
    }
  } catch (err) {
    if (err.code === "pdf_unsupported_text") return printBrief(err.message);
    toast(err.message, "error");
  }
}

// The browser's own "Save as PDF", given a clean, document-only page: the plain-text export, so every
// character of the client's wording survives. Nothing leaves the browser except the export call itself.
export async function printBrief(reason) {
  try {
    const res = await api("/api/export", exportPayload("txt"));
    document.getElementById("print-doc")?.remove();
    document.body.append(h("div", { id: "print-doc", class: "print-doc" }, res.content));
    document.body.classList.add("printing-doc");
    const done = () => { document.body.classList.remove("printing-doc"); document.getElementById("print-doc")?.remove(); };
    window.addEventListener("afterprint", done, { once: true });
    if (reason) toast(reason + " Opening your browser's print dialog: choose “Save as PDF”.");
    window.print();
  } catch (err) {
    toast(err.message, "error");
  }
}
