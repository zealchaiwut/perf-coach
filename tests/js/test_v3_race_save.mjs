// #2233: Season race drawer — single-flight save, immediate close, failure reopen, row click edit.
import { readFileSync } from "node:fs";
import { createContext, runInContext } from "node:vm";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import assert from "node:assert/strict";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const SRC = readFileSync(join(ROOT, "frontend/js/v3-season.js"), "utf8");

function setup(responder) {
  const els = {};
  const mk = (id) => (els[id] ||= {
    id, hidden: true, innerHTML: "", disabled: false, style: {}, value: "",
    classList: { toggle() {}, add() {}, remove() {} },
    querySelectorAll: () => [], appendChild() {}, setAttribute() {}, getAttribute: () => null,
  });
  const calls = [];
  const document = {
    readyState: "complete",
    getElementById: (id) => (["v3-drawer-host", "v3-season-root"].includes(id) || els[id] ? mk(id) : (els[id] || (id.startsWith("v3-r-") ? mk(id) : null))),
    querySelectorAll: () => [],
    querySelector: () => null, addEventListener() {},
    createElement: () => mk("tmp" + Math.random()),
    body: mk("body"),
  };
  const win = {
    document,
    location: { search: "?tab=season", href: "http://x/performance?tab=season" },
    history: { replaceState() {} },
    AppCommon: {
      escapeHtml: (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;"),
      fetchWithCsrf: (url, opts = {}) => {
        const call = { url, method: opts.method || "GET", body: opts.body };
        calls.push(call);
        return responder(call);
      },
    },
  };
  win.window = win;
  const ctx = createContext({ ...win, URL, URLSearchParams, setTimeout, clearTimeout, console, Promise, JSON, Math, Date });
  ctx.window = ctx;
  runInContext(SRC, ctx);
  return { ctx, els, calls, V3: ctx.V3Season };
}

const ok = (json) => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(json) });
const OV = { current: { races: [{ id: "r1", name: "Old", date: "2027-01-10", priority: "A", distance_km: 21.1 }] }, weeks: [], races: [] };

test("double save sends one POST and drawer is closed before the request resolves", async () => {
  let release;
  const gate = new Promise((r) => (release = r));
  const { els, calls, V3 } = setup((c) => (c.method === "POST" ? gate.then(() => ok({})) : ok(OV)));
  V3.openRaceModal(null);
  const t = V3._test;
  t.state.raceDraft.name = "New"; t.state.raceDraft.race_date = "2027-02-01";
  t.saveRace(null);
  t.saveRace(null);
  t.saveRace(null);
  assert.equal(els["v3-drawer-host"].hidden, true, "drawer closes immediately");
  assert.equal(t.state.saving, true);
  assert.equal(calls.filter((c) => c.method === "POST").length, 1);
  release();
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(t.state.saving, false);
  assert.equal(calls.filter((c) => c.method === "POST").length, 1);
});

test("409 failure reopens the drawer with values and the server message", async () => {
  const { els, V3 } = setup((c) => c.method === "POST"
    ? Promise.resolve({ ok: false, status: 409, json: () => Promise.resolve({ detail: "A race was just added. Wait a few seconds." }) })
    : ok(OV));
  V3.openRaceModal(null);
  const t = V3._test;
  t.state.raceDraft.name = "Keep me"; t.state.raceDraft.race_date = "2027-02-01";
  t.saveRace(null);
  await new Promise((r) => setTimeout(r, 10));
  const host = els["v3-drawer-host"];
  assert.equal(host.hidden, false);
  assert.match(host.innerHTML, /Keep me/);
  assert.match(host.innerHTML, /A race was just added/);
  assert.equal(t.state.saving, false);
});

test("edit mode save sends a PATCH to the race", async () => {
  const { calls, V3 } = setup(() => ok(OV));
  await new Promise((r) => setTimeout(r, 10));
  V3.openRaceModal("r1");
  const t = V3._test;
  assert.equal(t.state.raceDraft.id, "r1");
  t.saveRace("r1");
  const patch = calls.find((c) => c.method === "PATCH");
  assert.ok(patch);
  assert.equal(patch.url, "/api/races/r1");
});

test("clicking a race row opens the drawer in edit mode and Save sends a PATCH", async () => {
  const { ctx, els, calls, V3 } = setup(() => ok(OV));
  const btn = { onclick: null, classList: { toggle() {} }, getAttribute: (k) => ({ "data-select-race": "r1", "data-edit-race": "1" })[k] || null };
  ctx.document.querySelectorAll = (sel) => (sel === "[data-select-race]" ? [btn] : []);
  V3.load();
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(typeof btn.onclick, "function");
  btn.onclick();
  const t = V3._test;
  assert.equal(els["v3-drawer-host"].hidden, false);
  assert.equal(t.state.raceDraft.id, "r1");
  assert.match(els["v3-drawer-host"].innerHTML, /Edit race/);
  t.saveRace("r1");
  assert.ok(calls.find((c) => c.method === "PATCH" && c.url === "/api/races/r1"));
});
