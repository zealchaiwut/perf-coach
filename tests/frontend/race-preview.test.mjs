// #2370 — run with: node tests/frontend/race-preview.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const win = { AppCommon: { escapeHtml: (s) => String(s) }, addEventListener() {}, location: { href: 'http://x/' } };
const doc = { readyState: 'complete', getElementById: () => null, addEventListener() {} };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/v3-season.js', import.meta.url), 'utf8'),
  { window: win, document: doc, console, Math, Date, URL, setTimeout, clearTimeout });
const { racePreviewRows: rows, racePreviewHtml: html } = win.V3Season._test;

const wk = (s, e, tss, label) => ({ week_start: s, week_end: e, training_tss: tss, phase: label, phase_label: label });
const before = [wk('2026-11-30', '2026-12-06', 300, 'Build'), wk('2026-12-28', '2027-01-03', 310, 'Build'), wk('2027-01-04', '2027-01-10', 320, 'Build')];
const draft = { race_date: '2027-03-01', distance_km: 21.1 };
const bad = (s) => assert.doesNotMatch(s, /NaN|undefined|null/);
const TODAY = '2026-12-24';

// empty form
let h = html({ race_date: '', distance_km: 21.1 }, { weeks: before }, before, TODAY);
assert.match(h, /Add a date to see what changes\./); bad(h);
h = html({ race_date: '2027-03-01', distance_km: '' }, { weeks: before }, before, TODAY);
assert.match(h, /Add a date to see what changes\./);

// same plan
h = html(draft, { weeks: before, race_day_tsb: 5 }, before, TODAY);
assert.match(h, /No change to your plan\./); assert.doesNotMatch(h, /Week of/); bad(h);

// one changed week (and a past week that changed is not listed)
let after = [wk('2026-11-30', '2026-12-06', 100, 'Build'), wk('2026-12-28', '2027-01-03', 350, 'Build'), wk('2027-01-04', '2027-01-10', 320, 'Build')];
h = html(draft, { weeks: after, race_day_tsb: 5 }, before, TODAY);
assert.match(h, /Week of 28 Dec/); assert.match(h, /310 → 350 · Build/);
assert.doesNotMatch(h, /30 Nov/); bad(h);

// phase change only; overview side uses label in phase + phase_key
const ovBefore = [{ week_start: '2027-01-04', week_end: '2027-01-10', training_tss: 320, phase: 'Build', phase_key: 'build' }];
let r = rows(ovBefore, [{ week_start: '2027-01-04', week_end: '2027-01-10', training_tss: 320, phase: 'taper', phase_label: 'Taper' }], TODAY);
assert.equal(r.length, 1); assert.equal(r[0].text, '320 → 320 · Build → Taper');
// raw key on one side vs label on other is NOT a change
r = rows(ovBefore, [{ week_start: '2027-01-04', week_end: '2027-01-10', training_tss: 320, phase: 'build' }], TODAY);
assert.equal(r.length, 0);

// missing field: row left out, no NaN
r = rows(before, [{ week_start: '2027-01-04', week_end: '2027-01-10', phase: 'Build' }, { week_start: '2026-12-28', week_end: '2027-01-03', training_tss: 'x', phase: 'Build' }], TODAY);
assert.equal(r.length, 0);
h = html(draft, { weeks: [{ week_start: '2027-01-04', week_end: '2027-01-10' }] }, before, TODAY); bad(h);
console.log('ok');
