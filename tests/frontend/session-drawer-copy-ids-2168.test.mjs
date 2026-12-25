// #2168 — run with: node tests/frontend/session-drawer-copy-ids-2168.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

function load(ctx) {
  vm.runInNewContext(readFileSync(new URL('../../frontend/js/lib/session-drawer-view.js', import.meta.url), 'utf8'), ctx);
  return ctx.window.SessionDrawerView;
}
function mkDoc(log) {
  const ta = { style: {}, setAttribute() {}, select() { log.push('select'); } };
  return { createElement: () => ta, body: { appendChild() { log.push('append'); }, removeChild() { log.push('remove'); } },
    execCommand: (c) => { log.push(c); return true; }, _ta: ta };
}

// 1. line omits missing ids; race card copies race id
const V0 = load({ window: {}, console });
assert.equal(V0.idsText({ session: 'p1', workout: 'w1', date: '2026-12-13' }), 'session=p1 workout=w1 date=2026-12-13');
assert.equal(V0.idsText({ race: 'r1', date: '2026-12-13' }), 'race=r1 date=2026-12-13');
assert.match(V0.idsFooter({ workout: 'abcdef1234567' }), /abcdef12….*<button type="button"[^>]*aria-label="Copy ids"/);
assert.equal(V0.idsFooter({}), '');

// 2. clipboard path writes the line and toasts Copied
let written = null, toasts = [];
const w1 = { navigator: { clipboard: { writeText: (t) => { written = t; return Promise.resolve(); } } }, document: mkDoc([]) };
const V1 = load({ window: w1, navigator: w1.navigator, document: w1.document, console });
assert.equal(await V1.copyIds({ session: 'p1', date: '2026-12-13' }, (m) => toasts.push(m)), true);
assert.equal(written, 'session=p1 date=2026-12-13');
assert.deepEqual(toasts, ['Copied']);

// 3. fallback when clipboard is undefined
const log = [], doc = mkDoc(log), t2 = [];
const w2 = { navigator: {}, document: doc };
const V2 = load({ window: w2, navigator: w2.navigator, document: doc, console });
assert.equal(await V2.copyIds({ workout: 'w9', date: '2026-12-13' }, (m) => t2.push(m)), true);
assert.equal(doc._ta.value, 'workout=w9 date=2026-12-13');
assert.ok(log.includes('copy'));
assert.deepEqual(t2, ['Copied']);

// 4. Your days button stops propagation (no card navigation) and is a real button
const days = readFileSync(new URL('../../frontend/js/home-v4-days.js', import.meta.url), 'utf8');
assert.match(days, /<button type="button" class="rv-btn rv-btn--icon" data-copy-ids/);
assert.match(days, /\[data-copy-ids\]"\)\.forEach[\s\S]{0,200}e\.stopPropagation\(\)/);
const handlers = {}, loc = { href: '' };
const btn = { getAttribute: () => '{"race":"r1","date":"2026-12-13"}', addEventListener: (e, f) => { if (!handlers[e]) handlers[e] = f; } };
const host = { innerHTML: '', querySelectorAll: (s) => (s === '[data-copy-ids]' ? [btn] : []), addEventListener() {}, querySelector: () => null };
const win = { AppCommon: { escapeHtml: String }, location: loc, V2Toast: { show: (m) => toasts.push(m) }, SessionDrawerView: V1 };
vm.runInNewContext(days, { window: win, document: { getElementById: () => host }, console, Math, Date, Intl });
win.HomeV4Days.init(host, () => {}); win.HomeV4Days.render({ groups: [] });
let stopped = false;
handlers.click({ stopPropagation() { stopped = true; } });
await new Promise((r) => setTimeout(r, 0));
assert.ok(stopped); assert.equal(loc.href, ''); assert.equal(written, 'race=r1 date=2026-12-13');
console.log('ok');
