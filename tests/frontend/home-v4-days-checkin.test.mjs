// #2174 — run with: node tests/frontend/home-v4-days-checkin.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const host = { innerHTML: '', querySelectorAll: () => [], addEventListener() {} };
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const win = { AppCommon: { escapeHtml: esc } };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4-days.js', import.meta.url), 'utf8'),
  { window: win, console, CustomEvent: function () {} });
win.HomeV4Days.init(host, () => {});

const done = { workout_id: 'w1', id: 'w1', name: 'Easy run', kind: 'run', metrics_line: '8 km', tss_label: '40 TSS', date: '2026-12-13' };
const race = { kind: 'race', race_id: 'r1', name: 'Race', date: '2026-12-14', tss_label: '90 TSS', metrics_line: '10K' };
const fresh = { value: 4, line: 'Fresh +4', trend: [1, 2] };
const base = (g) => ({ groups: g });
const cases = {
  'rest day, object freshness': [{ kind: 'today', label: 'Today', state: 'rest', items: [], view: { title: 'Rest day' }, freshness: fresh, checkin: {} }],
  'rest day, string freshness': [{ kind: 'today', label: 'Today', state: 'rest', items: [], view: {}, freshness: 'Fresh', checkin: {} }],
  'rest day, object w/o line': [{ kind: 'today', label: 'Today', state: 'rest', items: [], view: {}, freshness: { value: 3 }, checkin: {} }],
  'rest day, nested object': [{ kind: 'today', label: 'Today', state: 'rest', items: [], view: {}, freshness: { line: { a: 1 } }, checkin: {} }],
  'session day': [{ kind: 'today', label: 'Today', state: 'planned', items: [done], view: {}, freshness: fresh, checkin: {} }],
  'race day': [{ kind: 'today', label: 'Today', state: 'race', items: [race], view: {}, freshness: fresh, checkin: {} }],
  'last done': [{ kind: 'last_done', label: 'Yest', items: [done] }],
  'to review': [{ kind: 'to_review', days: [{ label: 'Sat', items: [done] }] }],
  'tomorrow race': [{ kind: 'tomorrow', label: 'Tom', race: { line: 'x', est_label: 'y', panel: { race_name: 'R', race_id: 'r1' } }, items: [race] }],
  'next week': [{ kind: 'next_week', items: [{ id: 'p1', date: '2026-12-15', name: 'Run', tss_label: '30 TSS', state: 'draft' }] }],
};
for (const [name, g] of Object.entries(cases)) {
  win.HomeV4Days.render(base(g));
  assert.doesNotMatch(host.innerHTML, /\[object Object\]/, name);
}
win.HomeV4Days.render(base(cases['rest day, object freshness']));
assert.match(host.innerHTML, /check-in · Fresh \+4/);
win.HomeV4Days.render(base(cases['rest day, object w/o line']));
assert.match(host.innerHTML, /check-in · 3</);
console.log('ok');
