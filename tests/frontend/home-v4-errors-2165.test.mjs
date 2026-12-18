// #2165 — run with: node tests/frontend/home-v4-errors-2165.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const els = {};
const el = (id) => (els[id] ||= { id, innerHTML: '', textContent: '', _l: {}, setAttribute() {}, addEventListener() {},
  querySelector(sel) { return this.innerHTML.includes('data-h4-section-retry') ? { addEventListener: (e, f) => { this._l[e] = f; } } : null; } });
const payload = { header: {}, chips: {}, kpis: {}, checkin: {}, your_days: { groups: [] }, next_race: {}, week_strip: {}, lower_cards: {}, errors: ['checkin', 'your_days'] };
let fetches = 0;
const noop = { render() {}, init() {}, tickerFallback() {}, spotlight() {} };
const win = { AppCommon: { escapeHtml: (s) => s, TIMEZONE: 'Asia/Bangkok' }, addEventListener() {}, HomeV4Checkin: noop, HomeV4Days: noop, HomeV4Race: noop, HomeV4Week: noop, HomeV4Lower: noop, HomeV4Motion: noop };
const doc = { getElementById: el, addEventListener: (e, f) => { if (e === 'DOMContentLoaded') doc._ready = f; } };
const fetchStub = () => { fetches++; return Promise.resolve({ ok: true, status: 200, headers: { get: () => null }, json: () => Promise.resolve(payload) }); };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4.js', import.meta.url), 'utf8'),
  { window: win, document: doc, fetch: fetchStub, Intl, Date, parseInt, console, Promise, Math });
doc._ready();
await new Promise((r) => setTimeout(r, 10));
assert.match(els['checkin'].innerHTML, /Could not load state/);
assert.match(els['your-days'].innerHTML, /Retry/);
assert.doesNotMatch(els['signal']?.innerHTML || '', /Could not load/);  // sections not named stay untouched
els['checkin']._l.click();
await new Promise((r) => setTimeout(r, 10));
assert.equal(fetches, 4, 'Retry reloads Home: fast + slow part, twice (#2170)');
console.log('ok');
