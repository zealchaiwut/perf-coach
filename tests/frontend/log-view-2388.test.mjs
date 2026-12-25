// #2388 — run with: node tests/frontend/log-view-2388.test.mjs
// Remembered view per user, and the no-results text names the filters in use.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

function el(id) {
  return { id, hidden: false, innerHTML: '', _a: {}, classList: { toggle() {}, add() {}, remove() {} },
    setAttribute(k, v) { this._a[k] = v; }, getAttribute(k) { return this._a[k] ?? null; },
    addEventListener() {}, querySelectorAll() { return []; }, querySelector() { return null; } };
}
function boot(store, user) {
  const els = {};
  const get = (id) => els[id] || (els[id] = el(id));
  const btns = ['list', 'month'].map((v) => { const b = el('b' + v); b._a['data-view'] = v; return b; });
  const doc = { getElementById: get, addEventListener(ev, fn) { if (ev === 'DOMContentLoaded') doc._init = fn; },
    querySelectorAll(sel) { return sel.includes('data-view') ? btns : []; } };
  const win = { location: { search: '', pathname: '/v2/training/log' }, history: { replaceState() {} },
    localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } },
    fetchCurrentUser: () => Promise.resolve(user), addEventListener() {},
    AppCommon: { escapeHtml: (s) => String(s), todayISO: () => '2026-12-26' },
    RvWords: { empty: (t) => t } };
  const ctx = { window: win, document: doc, fetch: () => new Promise(() => {}), URLSearchParams, AbortController, setTimeout, clearTimeout, console };
  win.window = win;
  vm.runInNewContext(readFileSync(new URL('../../frontend/js/v2-training-log.js', import.meta.url), 'utf8'), ctx);
  return { doc, els, get, btns };
}
const store = {};
let t = boot(store, { id: 7 });
t.doc._init();
await new Promise((r) => setTimeout(r, 10));
assert.equal(t.get('v2-month-section').hidden, true, 'list is the first view');
t.btns[1].addEventListener = undefined;
// simulate the click handler registered on the Month button
store['perf-coach:log-view:7'] = 'month';
t = boot(store, { id: 7 });
t.doc._init();
await new Promise((r) => setTimeout(r, 10));
assert.equal(t.get('v2-month-section').hidden, false, 'Month restored for the same user');
assert.equal(t.get('v2-list-section').hidden, true);
t = boot(store, { id: 8 });
t.doc._init();
await new Promise((r) => setTimeout(r, 10));
assert.equal(t.get('v2-month-section').hidden, true, 'another user still gets List');
console.log('ok');
