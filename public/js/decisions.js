// Decision timeline and knowledge risk ("bus factor"). Pure functions over the brief, the replies and the
// people who sent them: no DOM and no network, so they can be unit-tested directly (tests/js).
//
// A decision is a brief entry that is settled: stated by the client, answered in a reply, or written by you.
// Its sources are the messages that support it and the people who sent them (and, once signed off, the people
// who acknowledged it). Knowledge risk asks what happens if one of those people or messages is lost.

const CLIENT_EVENTS = new Set(["extracted", "answered", "negative", "corrected", "clarified", "retracted", "accepted"]);
const YOUR_EVENTS = new Set(["added", "edited", "restored", "priority", "moved"]);
export const CRITICAL_SECTIONS = new Set(["deliverables", "timeline", "budget", "features", "constraints"]);
const UNSETTLED = new Set(["unclear", "missing", "tension"]);

const clean = (s) => String(s || "").trim();

export function docName(doc) {
  return !doc || doc === "request" ? "Original request" : "Client reply " + String(doc).replace("reply-", "");
}

// Who sent a document. Unnamed messages all come from "the client": one person until the user says otherwise.
export function senderOf(doc, ctx) {
  if (!doc || doc === "request") return clean(ctx.requestFrom) || "Client";
  const r = (ctx.replies || []).find((x) => x.id === doc);
  return clean(r && r.from) || clean(ctx.requestFrom) || "Client";
}

export function yourName(ctx) {
  return clean(ctx.you) || "You";
}

function entries(ctx) {
  return ((ctx.brief && ctx.brief.sections) || []).flatMap((s) => s.items.map((b) => ({ b, section: s })));
}

// A settled entry: the client stated or answered it, or you wrote it. Open questions and conflicts are not decisions.
export function isDecision(b) {
  if (b.label === "user" || b.source === "user") return true;
  return !UNSETTLED.has(b.label);
}

// Every source of one entry: the documents behind it, the people who sent them, your edits and sign-offs.
export function sourcesOf(b, ctx) {
  const docs = new Set();
  const people = new Set();
  const history = b.history || [];
  if (b.doc && b.source !== "user") docs.add(b.doc);
  history.forEach((e) => { if (CLIENT_EVENTS.has(e.type) && e.doc) docs.add(e.doc); });
  docs.forEach((d) => people.add(senderOf(d, ctx)));
  const byYou = b.source === "user" || b.label === "user" || history.some((e) => e.by === "you" && (e.type === "edited" || e.type === "added"));
  if (byYou) people.add(yourName(ctx));
  const acks = (b.acks || []).filter((a) => !a.revokedAt);
  acks.forEach((a) => people.add(clean(a.name)));
  return { docs: [...docs], people: [...people], byYou, clientBacked: docs.size > 0 && !(b.source === "user" || b.label === "user"), acks };
}

// One readable event per change, oldest first. `person` is who made the decision, not who typed it in:
// an extracted requirement was decided by whoever sent that message.
export function timelineEvents(ctx) {
  const out = [];
  entries(ctx).forEach(({ b, section }) => {
    (b.history || []).forEach((e, i) => {
      let person;
      if (e.by === "client" || e.by === "analysis") person = e.doc ? senderOf(e.doc, ctx) : (e.by === "client" ? senderOf(null, ctx) : null);
      else person = yourName(ctx);
      out.push({
        at: e.at || 0, order: i, entryId: b.id, text: b.text, section: section.title, sectionKey: section.key, type: e.type,
        by: e.by || "you", person, doc: e.doc || null, quote: e.quote || null, from: e.from, to: e.to, note: e.note,
        decision: isDecision(b),
      });
    });
    (b.acks || []).forEach((a) => {
      out.push({ at: a.at || 0, order: 1000, entryId: b.id, text: b.text, section: section.title, sectionKey: section.key,
        type: a.revokedAt ? "ack-revoked" : "signed-off", by: "named", person: clean(a.name), role: a.role || "", doc: null,
        quote: null, decision: isDecision(b), stale: a.textAtAck != null && a.textAtAck !== b.text });
    });
  });
  // Ties (everything extracted at once) keep the order of the message: by document, then position.
  return out.sort((x, y) => (x.at - y.at) || docRank(x.doc) - docRank(y.doc) || x.order - y.order);
}

function docRank(doc) {
  if (!doc) return 1e6;
  return doc === "request" ? 0 : Number(String(doc).replace("reply-", "")) || 0;
}

// Smallest number of people whose absence would leave more than half the decisions with no source at all.
// The search tries groups of up to 4 people drawn from the BUS_FACTOR_CANDIDATES people who source the most
// decisions, so it stays fast (at most a few thousand groups) however many names a project collects.
export const BUS_FACTOR_CANDIDATES = 12;
export function busFactor(decisions) {
  const total = decisions.length;
  if (!total) return { value: null, people: [] };
  const counts = new Map();
  decisions.forEach((d) => new Set(d.people).forEach((p) => counts.set(p, (counts.get(p) || 0) + 1)));
  const names = [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a)).slice(0, BUS_FACTOR_CANDIDATES);
  const orphanedBy = (gone) => decisions.filter((d) => d.people.every((p) => gone.has(p))).length;
  const subsets = (k, start = 0, acc = []) => {
    if (acc.length === k) return [acc];
    const res = [];
    for (let i = start; i < names.length; i += 1) res.push(...subsets(k, i + 1, [...acc, names[i]]));
    return res;
  };
  for (let k = 1; k <= Math.min(names.length, 4); k += 1) {
    for (const group of subsets(k)) {
      if (orphanedBy(new Set(group)) * 2 > total) return { value: k, people: group };
    }
  }
  return { value: Math.min(names.length, 4) + 1, people: [] };
}

export function knowledgeRisk(ctx) {
  const all = entries(ctx);
  const decisions = all.filter(({ b }) => isDecision(b)).map(({ b, section }) => ({ id: b.id, text: b.text, section: section.title, sectionKey: section.key, ...sourcesOf(b, ctx) }));
  const total = decisions.length;
  const byPerson = new Map();
  const byDoc = new Map();
  decisions.forEach((d) => {
    d.people.forEach((p) => {
      const rec = byPerson.get(p) || { name: p, decisions: 0, sole: 0 };
      rec.decisions += 1;
      if (d.people.length === 1) rec.sole += 1;
      byPerson.set(p, rec);
    });
    d.docs.forEach((doc) => {
      const rec = byDoc.get(doc) || { doc, name: docName(doc), sender: senderOf(doc, ctx), decisions: 0, only: 0 };
      rec.decisions += 1;
      if (d.docs.length === 1) rec.only += 1;
      byDoc.set(doc, rec);
    });
  });
  const people = [...byPerson.values()].sort((a, b) => b.decisions - a.decisions);
  const messages = [...byDoc.values()].sort((a, b) => b.only - a.only);
  const bus = busFactor(decisions);
  const flags = [];
  const pct = (n) => Math.round((100 * n) / total);

  if (total && bus.value === 1) {
    const who = bus.people[0] === "Client" ? "one client contact" : bus.people[0];
    const sole = decisions.filter((d) => d.people.length === 1 && d.people[0] === bus.people[0]);
    flags.push({ id: "one-person", level: "high", title: `Most decisions depend on ${who} alone`,
      detail: `${sole.length} of ${total} decisions (${pct(sole.length)}%) have no other source. If ${bus.people[0] === "Client" ? "that person" : who} is unavailable or changes their mind, nobody else has confirmed them. Ask a second person on the client's side to confirm the key points, or get them signed off.`,
      ids: sole.map((d) => d.id) });
  }
  messages.filter((m) => m.only >= 3 && m.only * 2 >= total).forEach((m) => {
    flags.push({ id: "one-message:" + m.doc, level: "medium", title: `${m.only} decisions exist only in the ${m.name.toLowerCase()}`,
      detail: `${pct(m.only)}% of the decisions come from this one message from ${m.sender} and were never repeated or confirmed elsewhere. Keep that message, and confirm the important points in writing.`,
      ids: decisions.filter((d) => d.docs.length === 1 && d.docs[0] === m.doc).map((d) => d.id) });
  });
  const critical = decisions.filter((d) => CRITICAL_SECTIONS.has(d.sectionKey) && d.docs.length <= 1 && !d.acks.length);
  if (critical.length) {
    flags.push({ id: "critical-single-source", level: "high", title: `${critical.length} scope, money or date ${critical.length === 1 ? "decision rests" : "decisions rest"} on one message and no sign-off`,
      detail: "Deliverables, features, constraints, dates and budget are what disputes are about. Each of these has a single source and nobody has signed it off.",
      ids: critical.map((d) => d.id) });
  }
  const yours = decisions.filter((d) => d.byYou && !d.acks.some((a) => clean(a.name) !== yourName(ctx)));
  if (yours.length) {
    flags.push({ id: "only-you", level: "medium", title: `${yours.length} ${yours.length === 1 ? "decision is" : "decisions are"} in your words only`,
      detail: `You wrote or changed these, and nobody else has acknowledged the wording. The knowledge lives with ${yourName(ctx) === "You" ? "you" : yourName(ctx)}. Send them to the client to confirm.`,
      ids: yours.map((d) => d.id) });
  }
  const unstable = all.filter(({ b }) => (b.history || []).filter((e) => e.type === "corrected" || e.type === "retracted").length >= 2);
  if (unstable.length) {
    flags.push({ id: "unstable", level: "low", title: `${unstable.length} ${unstable.length === 1 ? "requirement has" : "requirements have"} changed more than once`,
      detail: "The client corrected or withdrew these more than once. Confirm the final version before you build it.",
      ids: unstable.map(({ b }) => b.id) });
  }
  const stale = all.filter(({ b }) => (b.acks || []).some((a) => !a.revokedAt && a.textAtAck != null && a.textAtAck !== b.text));
  if (stale.length) {
    flags.push({ id: "stale-sign-off", level: "medium", title: `${stale.length} sign-off${stale.length === 1 ? " is" : "s are"} for an earlier wording`,
      detail: "The requirement changed after it was signed off, so the sign-off no longer covers the current text. Ask for it again.",
      ids: stale.map(({ b }) => b.id) });
  }
  const order = { high: 0, medium: 1, low: 2 };
  flags.sort((a, b) => order[a.level] - order[b.level]);
  return { total, busFactor: bus.value, busPeople: bus.people, people, messages, flags, decisions };
}
