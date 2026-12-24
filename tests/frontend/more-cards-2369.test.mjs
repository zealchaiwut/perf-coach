import { readFileSync } from "node:fs";
import { createContext, runInContext } from "node:vm";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import assert from "node:assert/strict";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const src = (n) => readFileSync(join(ROOT, "frontend/js/m", n), "utf8");

function load(files, { ua = "", standalone = false, extra = {} } = {}) {
  const listeners = {};
  const sb = {
    navigator: { userAgent: ua, onLine: true }, location: { pathname: "/m/more" }, document: { cookie: "", getElementById: () => null },
    matchMedia: () => ({ matches: standalone }), CustomEvent: class { constructor(t) { this.type = t; } },
    addEventListener: (t, f) => { listeners[t] = f; }, dispatchEvent: () => {},
    AppCommon: { escapeHtml: (s) => String(s).replace(/</g, "&lt;") }, ...extra,
  };
  sb.window = sb;
  const ctx = createContext(sb);
  for (const f of files) runInContext(src(f), ctx);
  ctx.__listeners = listeners;
  return ctx;
}
const FMT = ["format.js"];

// AC: device name "Android · Chrome", not Phone
test("device names", () => {
  const { MDeviceName: D } = load(["device-name.js"]);
  assert.equal(D.deviceName("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36"), "Android · Chrome");
  assert.equal(D.deviceName("Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 Version/17.4 Mobile/15E148 Safari/604.1"), "iPhone · Safari");
  assert.equal(D.deviceName("Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) CriOS/120 Mobile/15E148 Safari/604.1"), "iPhone · Chrome");
  assert.equal(D.deviceName(""), "Phone");
});

// AC: install card hidden when installed or not possible; iPhone guide; Android prompt
test("install: installed hides the card", () => {
  const c = load(["install.js"], { ua: "iPhone Safari/604", standalone: true });
  assert.equal(c.MInstall.kind(), null);
});
test("install: not possible (no prompt, not iPhone) hides the card", () => {
  assert.equal(load(["install.js"], { ua: "Android Chrome/120" }).MInstall.kind(), null);
});
test("install: iPhone gets the 3-step guide; Android shows once the prompt fires", () => {
  assert.equal(load(["install.js"], { ua: "iPhone Safari/604" }).MInstall.kind(), "ios");
  const g = load(["install.js"], { ua: "iPhone Safari/604" }).MInstall.guideHtml();
  assert.match(g, /Share/); assert.match(g, /Add to Home Screen/); assert.match(g, /from the icon/);
  const a = load(["install.js"], { ua: "Android Chrome/120" });
  let prompted = 0;
  a.__listeners.beforeinstallprompt({ preventDefault() {}, prompt() { prompted++; }, userChoice: Promise.resolve({}) });
  assert.equal(a.MInstall.kind(), "android");
  return a.MInstall.prompt().then(() => { assert.equal(prompted, 1); assert.equal(a.MInstall.kind(), null); });
});

function more(extra) {
  return load([...FMT, "install.js", "device-name.js", "more.js"], { extra: { MStore: {}, MSync: {}, MStatus: {}, ...extra } }).MMore;
}
const day = (date, kg, feet) => ({ date, weight_kg: kg, feet });

// AC: a card with no content is never shown
test("check-in history and trend give no card without data", () => {
  const M = more();
  assert.equal(M.historyHtml({}), "");
  assert.equal(M.historyHtml({ checkin: { days: [day("2026-12-24", null, null)] } }), "");
  assert.equal(M.trendHtml({}), "");
  assert.equal(M.trendHtml({ body: { weeks8: [{ date: "2026-12-24", kg: 90 }] } }), "");
});
test("history shows 7 days oldest first with dashes for gaps; trend draws server numbers", () => {
  const M = more();
  const days = ["24", "23", "22", "21", "20", "19", "18"].map((d, i) => day("2026-12-" + d, i === 1 ? null : 89.5 + i / 10, i === 1 ? null : i));
  const h = M.historyHtml({ checkin: { days } });
  assert.ok(h.indexOf("Fri") < h.indexOf("Thu"));            // Fri 18 ... Thu 24
  assert.match(h, /89\.5/); assert.match(h, /feet —/);
  const t = M.trendHtml({ body: { trend_kg: 89.62, weeks8: [{ date: "2026-12-01", kg: 90, trend_kg: 90 }, { date: "2026-12-24", kg: 89.4, trend_kg: 89.62 }] } });
  assert.match(t, /8 weeks/); assert.match(t, /<svg/); assert.match(t, /89\.6 kg/);
});
test("app card: push not set up, installed, not installable all leave only real rows", () => {
  const M = more();
  const none = M.appHtml(false, false);
  assert.match(none, /Gym sounds and flash/);
  assert.doesNotMatch(none, /Install/);
  assert.match(none, /id="m-push-row" hidden/);          // push row stays hidden until the server says it exists
  assert.match(M.appHtml(true, false), /Install on iPhone/);
  assert.match(M.appHtml(false, true), /Install app/);
});
test("sync state: changes waiting, needs attention, all sent", () => {
  const M = more();
  assert.equal(M.syncState([], {}).text, "all sent");
  assert.equal(M.syncState([{}, {}], {}).text, "2 waiting");
  assert.equal(M.syncState([{ conflict: true }], {}).text, "1 needs attention");
  assert.equal(M.syncState([{}], { needsSignIn: true }).text, "sign in to send");
});

// AC: Sync log order and conflict choices
test("sync log: needs attention, then waiting, then sent; no empty section", () => {
  const S = load([...FMT, "sync-log.js"], { extra: { MStatus: { opLabel: (o) => o.op_type }, MStore: {}, MSync: {} } }).MSyncLog;
  const root = {};
  const conflict = { client_mutation_id: "c1", op_type: "session_log", created_at: "2026-12-24T10:58:00Z", conflict: true,
    conflict_info: { message: "Plan moved", choices: [{ id: "unplanned", label: "Save as unplanned" }, { id: "new_date", label: "Count for Tue 22 plan" }] } };
  S.render(root, [conflict, { client_mutation_id: "w1", op_type: "weigh_in", created_at: "2026-12-24T11:00:00Z" }], {}, [{ id: "s1", op_type: "check_in", at: 1 }]);
  const h = root.innerHTML;
  assert.ok(h.indexOf("Needs you") < h.indexOf("WAITING") && h.indexOf("WAITING") < h.indexOf("SENT"));
  assert.match(h, /data-choice="unplanned"/); assert.match(h, /data-choice="new_date"/);
  const empty = {};
  S.render(empty, [], {}, []);
  assert.doesNotMatch(empty.innerHTML, /WAITING|SENT|Needs you/);
  const only = {};
  S.render(only, [], {}, [{ id: "s", op_type: "check_in", at: 1 }]);
  assert.doesNotMatch(only.innerHTML, /WAITING|Needs you/);
});

// AC: a conflict resolved from Sync log with each choice: new mutation up, old one gone, entry ends up sent
test("each choice is applied through the one owner, MStatus.choose", async () => {
  const ops = [{ client_mutation_id: "c1", op_type: "session_log", payload: { a: 1 }, base_version: null, conflict: true, server_version: { version_id: "v9" } }];
  const calls = [];
  const MStore = {
    listOutbox: async () => ops.slice(), putOutbox: async (o) => { calls.push(["put", o.client_mutation_id, o.conflict, o.base_version, o.payload.resolution]); },
    deleteOutbox: async (id) => { calls.push(["del", id]); },
    newOp: (t, p, b) => ({ client_mutation_id: "n1", op_type: t, payload: p, base_version: b }),
  };
  const MSync = { flush: async () => calls.push(["flush"]), resolveConflict: async (mid, cid) => { calls.push(["resolve", mid, cid]); } };
  const { MStatus } = load([...FMT, "status.js"], { extra: { MStore, MSync } });
  await MStatus.choose("c1", "keep_phone");
  assert.deepEqual(calls.splice(0), [["put", "c1", false, "v9", undefined], ["flush"]]);
  await MStatus.choose("c1", "use_server");
  assert.deepEqual(calls.splice(0), [["del", "c1"], ["flush"]]);
  await MStatus.choose("c1", "new_date");
  assert.deepEqual(calls.splice(0), [["resolve", "c1", "new_date"]]);
});
