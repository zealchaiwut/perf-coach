// #2175 — run with: node tests/frontend/home-v4-parallel-2175.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

function run({ fast, slow }) {
  const els = {}, calls = [], log = [];
  const el = (id) => (els[id] ||= { id, innerHTML: '', textContent: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, addEventListener() {}, querySelector() { return this.innerHTML.includes("h4-err") ? { addEventListener() {} } : null; } });
  const res = (body) => ({ ok: true, status: 200, headers: { get: () => '"e"' }, json: () => Promise.resolve(body) });
  const fastBody = { header: { display_name: 'A', line: 'x' }, chips: {}, kpis: {}, checkin: {}, your_days: {}, next_race: {}, week_strip: {}, errors: [] };
  const fetchStub = (url) => {
    log.push(url);
    const g = url.includes('part=fast') ? fast : slow;
    return g.then(() => { if (g.fail) throw new Error('x'); return res(url.includes('part=fast') ? fastBody : { lower_cards: {}, errors: [] }); });
  };
  const rec = (n) => ({ render: () => calls.push(n), init() {}, tickerFallback() {}, spotlight() {} });
  const win = { AppCommon: { escapeHtml: (s) => s, TIMEZONE: 'Asia/Bangkok' }, addEventListener() {}, HomeV4Checkin: rec('checkin'), HomeV4Days: rec('days'), HomeV4Race: rec('race'), HomeV4Week: rec('week'), HomeV4Lower: rec('lower'), HomeV4Motion: rec('motion') };
  const doc = { getElementById: el, addEventListener: (e, f) => { if (e === 'DOMContentLoaded') doc._ready = f; } };
  vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4.js', import.meta.url), 'utf8'),
    { window: win, document: doc, fetch: fetchStub, Intl, Date, parseInt, console, Promise, Math, setTimeout });
  doc._ready();
  return { els, calls, log, el };
}
const gate = () => { let r; const p = new Promise((x) => { r = x; }); p.release = r; return p; };
const tick = () => new Promise((r) => setTimeout(r, 10));

// both requests issued in the same tick (synchronously on start)
let f = gate(), s = gate(), t = run({ fast: f, slow: s });
assert.equal(t.log.length, 2); assert.ok(t.log.some((u) => u.includes('part=fast')) && t.log.some((u) => u.includes('part=slow')));
// fast renders alone
f.release(); await tick();
assert.deepEqual(t.calls, ['checkin', 'days', 'race', 'week']);
// slow renders alone afterwards
s.release(); await tick();
assert.equal(t.calls.at(-1), 'lower');
// slow before fast: held, then painted after the shell
f = gate(); s = gate(); t = run({ fast: f, slow: s });
s.release(); await tick();
assert.deepEqual(t.calls, [], 'slow data waits for the shell');
f.release(); await tick();
assert.deepEqual(t.calls, ['checkin', 'days', 'race', 'week', 'lower']);
// slow failure leaves the fast part intact; retry once then Could not load for slow cards only
f = gate(); s = gate(); s.fail = true; t = run({ fast: f, slow: s });
f.release(); s.release(); await new Promise((r) => setTimeout(r, 2200));
assert.equal(t.log.filter((u) => u.includes('part=slow')).length, 2, 'one retry');
assert.match(t.els['trend'].innerHTML, /Could not load state/);
assert.equal(t.els['h4-kpis'].innerHTML.includes('Could not load'), false, 'fast part intact');
assert.deepEqual(t.calls.slice(0, 4), ['checkin', 'days', 'race', 'week']);
console.log('ok');
