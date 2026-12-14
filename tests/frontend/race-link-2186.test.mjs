// #2186 — run with: node tests/frontend/race-link-2186.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

function load(win) {
  vm.runInNewContext(readFileSync(new URL('../../frontend/js/lib/race-link.js', import.meta.url), 'utf8'), { window: win });
  return win.RaceLink;
}
// linked race -> drawer
let opened = null;
let win = { location: { href: '' }, V2SessionDrawer: { open: (o) => { opened = o; } } };
let RL = load(win);
assert.equal(RL.open({ raceId: 'r1', workoutId: 'w1', date: '2026-12-13' }), 'drawer');
assert.equal(opened.workoutId, 'w1'); assert.equal(opened.raceId, 'r1'); assert.equal(win.location.href, '');
// future race (Bangsaen21) -> Season
opened = null; win = { location: { href: '' }, V2SessionDrawer: { open: (o) => { opened = o; } } };
RL = load(win);
assert.equal(RL.open({ raceId: 'r2' }), 'season');
assert.equal(win.location.href, '/v2/performance?tab=season&race=r2'); assert.equal(opened, null);
assert.equal(RL.seasonHref(null), '/v2/performance?tab=season');
console.log('ok');
