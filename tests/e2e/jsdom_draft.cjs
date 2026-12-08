// End-to-end check of local draft recovery against the real front-end modules (jsdom) and a running
// BriefReady server. Simulates refreshes by reopening the page with the same localStorage contents.
//   cd /tmp && npm i jsdom && NODE_PATH=/tmp/node_modules BASE_URL=http://127.0.0.1:5000 node tests/e2e/jsdom_draft.cjs
const { openApp, tick, checker } = require("./jsdom_harness.cjs");

const CONSENT_KEY = "briefready.draft.consent.v1";
const DRAFT_KEY = "briefready.draft.v1";
const SAVE_WAIT = 900; // main.js debounces saves by 700 ms
const { check, finish } = checker();

const input = (w, el, value) => { el.value = value; el.dispatchEvent(new w.Event("input", { bubbles: true })); };
const draftKeys = (store) => Object.keys(store).filter((k) => k.startsWith("briefready.draft"));

async function analyseSample(app, id = "website") {
  const { w, $ } = app;
  const sel = $("#sample-select"); sel.value = id; sel.dispatchEvent(new w.Event("change", { bubbles: true }));
  $("#input-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await tick(500);
}

(async () => {
  // 1. Consent disabled: analysing and editing stores nothing.
  let app = await openApp();
  check(app.$("#draft-consent").checked === false, "consent checkbox starts unchecked");
  check(app.$("#draft-recovery").hidden, "no recovery prompt without consent");
  await analyseSample(app);
  check(!app.$("#workspace").hidden, "analysis works with recovery off");
  await tick(SAVE_WAIT);
  check(draftKeys(app.dumpStorage()).length === 0, "nothing written to storage while consent is off");
  const sample = app.$("#request-text").value;
  app.close();

  // 2. Consent enabled: the working draft, including brief edits, is saved locally.
  app = await openApp();
  await analyseSample(app);
  const box = app.$("#draft-consent"); box.checked = true; box.dispatchEvent(new app.w.Event("change", { bubbles: true }));
  await tick(SAVE_WAIT);
  let store = app.dumpStorage();
  check(store[CONSENT_KEY] === "on", "consent is recorded");
  check(Boolean(store[DRAFT_KEY]) && JSON.parse(store[DRAFT_KEY]).text === sample, "draft saved with the request text");
  const edit = app.$("#brief-body .b-item textarea");
  check(Boolean(edit), "brief has an editable entry");
  input(app.w, edit, "Edited before refresh");
  await tick(SAVE_WAIT);
  store = app.dumpStorage();
  check(store[DRAFT_KEY].includes("Edited before refresh"), "brief edit is saved to the draft");
  check(/saved in this browser/i.test(app.$("#draft-status").textContent), "status says the draft is saved in this browser");
  check(app.requests.every((u) => u.startsWith("/api/")), "only same-origin API calls were made: " + app.requests.join(", "));
  app.close();

  // 3. Refresh: the draft is offered and restores the edited work.
  app = await openApp({ storage: store });
  check(app.$("#draft-consent").checked, "consent survives a refresh");
  check(!app.$("#draft-recovery").hidden && !app.$("#btn-draft-restore").hidden, "recovery prompt shown after refresh");
  check(app.$("#workspace").hidden, "nothing is restored without the user asking");
  app.click(app.$("#btn-draft-restore")); await tick(300);
  check(!app.$("#workspace").hidden, "restore reopens the workspace");
  check(app.$("#request-text").value === sample, "restore brings back the request text");
  check(app.$$("#brief-body textarea").some((t) => t.value === "Edited before refresh"), "restore brings back the brief edit");
  check(app.$("#draft-recovery").hidden, "recovery prompt closes after restore");
  check(app.errors.length === 0, "no script errors during restore " + app.errors.join("; "));
  app.close();

  // 4. Discard: the stored draft is removed, consent stays on.
  app = await openApp({ storage: store });
  app.click(app.$("#btn-draft-discard")); await tick(100);
  let after = app.dumpStorage();
  check(!after[DRAFT_KEY] && after[CONSENT_KEY] === "on", "discard removes the draft and keeps consent");
  check(app.$("#draft-recovery").hidden, "prompt hidden after discard");
  app.close();

  // 5. Clear saved draft button.
  app = await openApp({ storage: store });
  app.click(app.$("#btn-draft-clear")); await tick(100);
  check(!app.dumpStorage()[DRAFT_KEY], "clear saved draft removes it");
  app.close();

  // 6. Corrupt storage: an unreadable draft is reported and can be cleared, never restored.
  app = await openApp({ storage: { [CONSENT_KEY]: "on", [DRAFT_KEY]: "{not json" } });
  check(/could not be read/.test(app.$("#draft-recovery-title").textContent), "corrupt draft is reported");
  check(app.$("#btn-draft-restore").hidden, "corrupt draft cannot be restored");
  check(app.errors.length === 0, "corrupt draft does not throw");
  app.click(app.$("#btn-draft-discard")); await tick(100);
  check(!app.dumpStorage()[DRAFT_KEY], "corrupt draft can be cleared");
  app.close();

  // 7. Storage unavailable: the app still works and the control explains why it is off.
  app = await openApp({ blockStorage: true });
  check(app.$("#draft-consent").disabled, "consent control disabled when storage is blocked");
  check(/unavailable/i.test(app.$("#draft-status").textContent), "status explains storage is unavailable");
  await analyseSample(app);
  check(!app.$("#workspace").hidden && app.errors.length === 0, "analysis still works without storage");
  app.close();

  // 8. Stale draft: a newer draft from another tab is never overwritten, and the user can choose.
  app = await openApp({ storage: { [CONSENT_KEY]: "on" } });
  await analyseSample(app);
  await tick(SAVE_WAIT);
  const mine = JSON.parse(app.dumpStorage()[DRAFT_KEY]);
  const theirs = { ...mine, sessionId: "tab-other", savedAtMs: mine.savedAtMs + 60000, savedAt: new Date(mine.savedAtMs + 60000).toISOString(), text: mine.text + " (other tab)" };
  app.w.localStorage.setItem(DRAFT_KEY, JSON.stringify(theirs));
  input(app.w, app.$("#brief-body .b-item textarea"), "Older tab edit");
  await tick(SAVE_WAIT);
  const kept = JSON.parse(app.dumpStorage()[DRAFT_KEY]);
  check(kept.sessionId === "tab-other" && !JSON.stringify(kept).includes("Older tab edit"), "newer draft from another tab is not overwritten");
  check(/another tab/i.test(app.$("#draft-status").textContent), "status explains the conflict");
  check(!app.$("#draft-recovery").hidden && /another tab/i.test(app.$("#draft-recovery-title").textContent), "user is offered the newer draft");
  app.click(app.$("#btn-draft-discard")); await tick(SAVE_WAIT);
  const resumed = JSON.parse(app.dumpStorage()[DRAFT_KEY] || "null");
  check(resumed && resumed.sessionId !== "tab-other" && JSON.stringify(resumed).includes("Older tab edit"), "discarding the other draft lets this tab save again");
  app.close();

  // 9. Turning consent off deletes everything that was stored.
  app = await openApp({ storage: store });
  const off = app.$("#draft-consent"); off.checked = false; off.dispatchEvent(new app.w.Event("change", { bubbles: true }));
  await tick(100);
  check(!!app.$("#dlg-confirm"), "turning recovery off asks before deleting the draft");
  app.$("#dlg-confirm").click();
  await tick(100);
  check(draftKeys(app.dumpStorage()).length === 0, "turning recovery off removes consent and draft");
  check(/off/i.test(app.$("#draft-status").textContent), "status shows recovery is off");
  app.close();

  // 10. Another tab turns recovery off: this tab stops saving immediately.
  app = await openApp({ storage: { [CONSENT_KEY]: "on" } });
  await analyseSample(app);
  app.w.localStorage.removeItem(CONSENT_KEY);
  app.w.localStorage.removeItem(DRAFT_KEY);
  app.w.dispatchEvent(new app.w.StorageEvent("storage", { key: CONSENT_KEY, oldValue: "on", newValue: null }));
  await tick(50);
  check(!app.$("#draft-consent").checked && /another tab/i.test(app.$("#draft-status").textContent), "consent change in another tab is reflected");
  input(app.w, app.$("#brief-body .b-item textarea"), "After consent was withdrawn");
  await tick(SAVE_WAIT);
  check(draftKeys(app.dumpStorage()).length === 0, "no draft written after consent was withdrawn elsewhere");
  app.close();

  finish();
})().catch((e) => { console.error(e); process.exit(2); });
