// Append-only audit log for a project. Pure functions, no DOM: unit-tested in tests/js.
//
// Every entry records who did what, to which requirement, and when. Entries are chained: each one stores a
// hash of the previous entry and of its own fields, so an entry that is edited, removed or reordered later
// (by hand in storage, or by a bug) breaks the chain and `verifyAudit` reports where. The chain detects
// accidental or casual tampering; it is not a signature, since everything lives in this browser.
// Undo does not remove entries: undoing is itself logged.

export const MAX_AUDIT = 2000;

// FNV-1a, 32-bit, as 8 hex digits. Small, synchronous and identical in every browser and in Node.
export function fnv1a(text) {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i += 1) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, "0");
}

const FIELDS = ["seq", "at", "actor", "action", "target", "detail", "prev"];
const digest = (e) => fnv1a(JSON.stringify(FIELDS.map((k) => (e[k] === undefined ? null : e[k]))));
const short = (s, n) => (s == null ? null : String(s).slice(0, n));

export function appendAudit(log, { actor, action, target = null, detail = null }, at = Date.now()) {
  const list = Array.isArray(log) ? log : [];
  const last = list[list.length - 1];
  const entry = {
    seq: last ? last.seq + 1 : 1, at, actor: short(actor || "You", 80), action: short(action, 40),
    target: short(target, 200), detail: short(detail, 400), prev: last ? last.hash : "00000000",
  };
  entry.hash = digest(entry);
  list.push(entry);
  if (list.length > MAX_AUDIT) list.splice(0, list.length - MAX_AUDIT); // the oldest entries go first; the chain still checks from there
  return entry;
}

// Returns { ok: true } or { ok: false, at: seq, reason }. A log trimmed at MAX_AUDIT starts mid-chain, which is fine.
export function verifyAudit(log) {
  if (!Array.isArray(log)) return { ok: false, at: 0, reason: "The audit log is missing." };
  for (let i = 0; i < log.length; i += 1) {
    const e = log[i];
    if (!e || typeof e !== "object") return { ok: false, at: i + 1, reason: "An entry is damaged." };
    if (digest(e) !== e.hash) return { ok: false, at: e.seq, reason: `Entry ${e.seq} was changed after it was written.` };
    if (i > 0 && (e.prev !== log[i - 1].hash || e.seq !== log[i - 1].seq + 1)) {
      return { ok: false, at: e.seq, reason: `An entry before ${e.seq} was removed or reordered.` };
    }
  }
  return { ok: true };
}

export function auditCsv(log) {
  const cell = (v) => {
    const s = v == null ? "" : String(v);
    // A leading =, +, - or @ would run as a formula in a spreadsheet.
    const safe = /^[=+\-@\t\r]/.test(s) ? "'" + s : s;
    return /[",\n\r]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
  };
  const rows = [["#", "Time (UTC)", "Who", "Action", "Requirement", "Detail", "Hash"]];
  (log || []).forEach((e) => rows.push([e.seq, new Date(e.at).toISOString(), e.actor, e.action, e.target, e.detail, e.hash]));
  return rows.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";
}
