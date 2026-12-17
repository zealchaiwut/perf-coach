import { readFileSync } from "node:fs";
import { createContext, runInContext } from "node:vm";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import assert from "node:assert/strict";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");

function loadStore(nav = {}) {
  const sb = { navigator: nav, indexedDB: {}, crypto: {}, Date, Promise };
  sb.window = sb;
  const ctx = createContext(sb);
  runInContext(readFileSync(join(ROOT, "frontend/js/m/store.js"), "utf8"), ctx);
  return ctx.MStore;
}

test("prune keeps 21 days of log and detail, 14 days of plan", () => {
  const S = loadStore();
  const b = {
    log: { weeks: [
      { week_start: "2026-11-16", week_end: "2026-11-22", entries: [{ id: "old", date: "2026-11-20" }] },
      { week_start: "2026-12-14", week_end: "2026-12-20", entries: [{ id: "new", date: "2026-12-16" }, { id: "edge", date: "2026-11-27" }] },
    ] },
    session_detail: { old: {}, new: {}, edge: {} },
    gym: { sessions: [{ id: "a", date: "2026-12-01" }, { id: "b", date: "2026-12-10" }, { id: "c", date: "2026-12-20" }] },
  };
  S.prune(b, "2026-12-17");
  assert.deepEqual(b.log.weeks.map(w => w.week_start), ["2026-12-14"]);
  assert.deepEqual(b.log.weeks[0].entries.map(e => e.id), ["new", "edge"]);
  assert.deepEqual(Object.keys(b.session_detail).sort(), ["edge", "new"]);
  assert.deepEqual(b.gym.sessions.map(s => s.id), ["b", "c"]);
});

test("persistent storage is requested once, usage is reported", async () => {
  let persisted = false, asked = 0;
  const S = loadStore({ storage: {
    persisted: async () => persisted,
    persist: async () => { asked++; persisted = true; return true; },
    estimate: async () => ({ usage: 4404019, quota: 1e9 }),
  } });
  assert.equal(await S.requestPersistence(), true);
  await S.requestPersistence();
  assert.equal(asked, 1);
  assert.equal((await S.storageUsage()).usage, 4404019);
  assert.equal(await loadStore({}).requestPersistence(), false);
});

test("service worker serves every shell page and script offline, ignoring ?v=", async () => {
  const cached = new Map();
  const handlers = {};
  const sb = {
    self: null, URL, Request: class { constructor(u) { this.url = u; } }, Response: class {},
    AbortController, setTimeout, clearTimeout, Promise,
    caches: {
      open: async () => ({ addAll: async (reqs) => reqs.forEach(r => cached.set(r.url, "hit:" + r.url)), match: async () => undefined }),
      keys: async () => [], delete: async () => true,
      match: async (req, opts) => {
        const u = new URL(req.url || req, "http://x");
        return opts && opts.ignoreSearch ? cached.get(u.pathname) : cached.get(u.pathname + u.search);
      },
    },
    fetch: async () => { throw new Error("offline"); },
  };
  sb.self = { addEventListener: (t, f) => { handlers[t] = f; }, clients: { claim() {} }, skipWaiting() {} };
  createContext(sb);
  runInContext(readFileSync(join(ROOT, "frontend/sw.js"), "utf8"), sb);
  let wait; await new Promise(r => { handlers.install({ waitUntil: p => { wait = p; r(); } }); }); await wait;
  const html = readFileSync(join(ROOT, "frontend/pages/m-shell.html"), "utf8");
  const assets = [...html.matchAll(/(?:src|href)="(\/(?:js|css)\/[^"]+)"/g)].map(m => m[1]);
  assert.ok(assets.length > 20);
  for (const a of assets) {
    let out;
    handlers.fetch({ request: { method: "GET", url: "http://x" + a }, respondWith: p => { out = p; } });
    assert.match(String(await out), /^hit:/, a);
  }
  for (const page of ["/m/week", "/m/gym", "/m/log", "/m/body", "/m/gym/abc"]) {
    let out;
    handlers.fetch({ request: { method: "GET", url: "http://x" + page }, respondWith: p => { out = p; } });
    assert.match(String(await out), /^hit:/, page);
  }
});
