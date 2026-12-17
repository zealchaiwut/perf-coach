// #2166 — run with: node tests/frontend/home-race-card-2166.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const RID = 'f3a1c2d4-0000-4000-8000-000000000001';
// Race plan button (Your days)
const handlers = {};
const btn = { getAttribute: () => RID, addEventListener: (e, f) => { handlers[e] = f; } };
const host = { innerHTML: '', querySelectorAll: (s) => (s === '[data-raceplan]' ? [btn] : []), addEventListener() {}, querySelector: () => null };
const win = { AppCommon: { escapeHtml: (s) => String(s) }, location: { href: '' } };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/lib/race-link.js', import.meta.url), 'utf8'), { window: win }); // #2186 the one helper
vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4-days.js', import.meta.url), 'utf8'),
  { window: win, document: { getElementById: () => host }, console, Math, Date, Intl });
win.HomeV4Days.init(host, () => {});
win.HomeV4Days.render({ groups: [] });
handlers.click();
assert.equal(win.location.href, '/v2/performance?tab=season&race=' + RID);

// Next goal card link
const src = readFileSync(new URL('../../frontend/js/home-v4.js', import.meta.url), 'utf8');
assert.ok(!src.includes('"/v2/season"'), 'no stale /v2/season link');
assert.match(src, /RaceLink\.seasonHref\(race\.id\)/); // #2186: URL built by the one helper
console.log('ok');
