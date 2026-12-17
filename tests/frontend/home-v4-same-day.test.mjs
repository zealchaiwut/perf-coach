// #2167 — run with: node tests/frontend/home-v4-same-day.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const RID = 'f3a1c2d4-0000-4000-8000-000000000001';
const opened = [];
const win = { AppCommon: { escapeHtml: (s) => String(s) }, location: { href: '' }, V2SessionDrawer: { open: (o) => opened.push(o) } };
const mkEl = (attrs) => ({ getAttribute: (k) => attrs[k], addEventListener: (e, f) => { mkEl.h.push([attrs, e, f]); }, closest: () => null });
mkEl.h = [];
const host = { innerHTML: '', addEventListener() {}, querySelector: () => null,
  querySelectorAll(sel) {
    const m = /\[([a-z-]+)\]/.exec(sel); if (!m) return [];
    const re = new RegExp(m[1] + '="([^"]*)"', 'g'); const out = []; let x;
    while ((x = re.exec(host.innerHTML))) out.push(mkEl({ [m[1]]: x[1] }));
    return out;
  } };
const ctx = { window: win, document: { getElementById: () => host }, console, Math, Date, Intl, location: win.location };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/lib/race-link.js', import.meta.url), 'utf8'), ctx); // #2186
vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4-days.js', import.meta.url), 'utf8'), ctx);
win.HomeV4Days.init(host, () => {});
win.HomeV4Days.render({ groups: [{ kind: 'today', label: 'Sun 13 Dec', state: 'race', checkin: {}, items: [
  { id: 'race-' + RID, kind: 'race', name: 'Adda', race_id: RID, workout_id: null, tss_label: '60 TSS' },
  { id: 'w1', kind: 'run', name: 'Night loop', workout_id: 'w1', start_label: '20:30', is_night: true, tss_label: '40 TSS' }] }] });
const html = host.innerHTML;
assert.ok(html.indexOf('Adda') < html.indexOf('Night loop'), 'time order kept');
assert.match(html, /h4-q--dark/); assert.match(html, /Race plan/);
assert.match(html, /Night run · 20:30/); assert.match(html, /40/); assert.match(html, /TSS/);
// both clickable
const race = mkEl.h.find(([a, e]) => a['data-race-item'] === RID && e === 'click');
assert.ok(race, 'race card clickable'); race[2]({ target: { closest: () => null } });
assert.equal(win.location.href, '/v2/performance?tab=season&race=' + RID);
const ses = mkEl.h.find(([a, e]) => a['data-open-wid'] === 'w1' && e === 'click');
assert.ok(ses, 'session clickable'); ses[2]({ target: { closest: () => null } });
assert.equal(opened[0].workoutId, 'w1');
assert.equal(opened[0].sameDay[0].raceId, RID, 'drawer gets Same day link to the race');

// week strip: two chips, race styled
const wh = { innerHTML: '', classList: { remove() {} }, addEventListener(e, f) { wh.click = f; } };
const wwin = { AppCommon: win.AppCommon, V2SessionDrawer: win.V2SessionDrawer };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4-week.js', import.meta.url), 'utf8'), { window: wwin, location: { href: '' }, console });
wwin.HomeV4Week.init(wh);
wwin.HomeV4Week.render({ week_start: '2026-12-07', range_label: '7 – 13 Dec', days: [{ date: '2026-12-13', dow: 'Sun', day: 13, today: true, sessions: [
  { id: 'race-' + RID, date: '2026-12-13', color: 'race', label: 'Adda', race_id: RID, tss: 60 },
  { id: 'w1', date: '2026-12-13', color: 'easy', label: 'Night loop', workout_id: 'w1', is_night: true, tss: 40 }] }] });
assert.equal((wh.innerHTML.match(/data-wk-session=/g) || []).length, 2);
assert.match(wh.innerHTML, /h4-wi--race/);
const chip = (attrs) => ({ closest: (q) => (q === '[data-wk-session]' ? { getAttribute: (k) => attrs[k] } : null) });
opened.length = 0;
wh.click({ target: chip({ 'data-wk-session': 'w1', 'data-wid': 'w1', 'data-date': '2026-12-13' }) });
assert.equal(opened[0].workoutId, 'w1'); assert.equal(opened[0].sameDay[0].raceId, RID);
console.log('ok');
