// #2170 — run with: node tests/frontend/home-v4-progressive-paint.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const els = {};
const el = (id) => (els[id] ||= { id, innerHTML: '', textContent: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, addEventListener() {}, querySelector() { return { addEventListener() {} }; } });
const log = [];
let releaseSlow;
const slowGate = new Promise((r) => { releaseSlow = r; });
const res = (body) => ({ ok: true, status: 200, headers: { get: () => '"e"' }, json: () => Promise.resolve(body) });
const fetchStub = (url) => {
  log.push(url);
  if (url.includes('part=fast')) return Promise.resolve(res({ header: { display_name: 'A', line: 'Sun 13 Dec' }, chips: {}, kpis: {}, checkin: {}, your_days: {}, next_race: {}, week_strip: {}, errors: [] }));
  return slowGate.then(() => res({ lower_cards: { signal: 1 }, errors: ['trends'] }));
};
const calls = [];
const rec = (n) => ({ render: (d) => calls.push(n), init() {}, tickerFallback() {}, spotlight() {} });
const win = { AppCommon: { escapeHtml: (s) => s, TIMEZONE: 'Asia/Bangkok' }, addEventListener() {}, HomeV4Checkin: rec('checkin'), HomeV4Days: rec('days'), HomeV4Race: rec('race'), HomeV4Week: rec('week'), HomeV4Lower: rec('lower'), HomeV4Motion: rec('motion') };
const doc = { getElementById: el, addEventListener: (e, f) => { if (e === 'DOMContentLoaded') doc._ready = f; } };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4.js', import.meta.url), 'utf8'),
  { window: win, document: doc, fetch: fetchStub, Intl, Date, parseInt, console, Promise, Math });
doc._ready();
await new Promise((r) => setTimeout(r, 10));
// First paint: fast part rendered while the slow part is still pending; lower cards untouched.
assert.deepEqual(calls, ['checkin', 'days', 'race', 'week']);
assert.equal(els['h4-greet'].textContent.includes('A'), true);
assert.equal(el('h4-root').attrs['aria-busy'], undefined, 'still busy until the slow part lands');
assert.equal(log.length, 2, 'slow part is requested right after the fast part');
releaseSlow();
await new Promise((r) => setTimeout(r, 10));
assert.equal(calls[calls.length - 1], 'lower');
assert.equal(el('h4-root').attrs['aria-busy'], 'false');
assert.match(els['trend'].innerHTML, /Could not load state/, 'slow errors list is honoured');
// No layout shift: skeleton slots keep their min-height until the card replaces them in place.
const lower = readFileSync(new URL('../../frontend/js/home-v4-lower.js', import.meta.url), 'utf8');
assert.doesNotMatch(lower, /classList\.remove\("h4-slot"\)/, 'cards must not drop the reserved min-height');
console.log('ok');
