// #2198 — run with: node tests/frontend/home-v4-days-checkin-jump.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const host = { innerHTML: '', querySelectorAll: () => [], addEventListener() {} };
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const win = { AppCommon: { escapeHtml: esc } };
vm.runInNewContext(readFileSync(new URL('../../frontend/js/home-v4-days.js', import.meta.url), 'utf8'), { window: win, console, CustomEvent: function () {} });
win.HomeV4Days.init(host, () => {});
const g = (sum) => ({ groups: [{ kind: 'today', label: 'Tue 15 Dec', state: 'rest', items: [], view: { title: 'Rest day' }, freshness: 'Fresh', checkin_summary: sum }] });

win.HomeV4Days.render(g({ logged: false, weight_kg: null, feet: null }));
assert.match(host.innerHTML, /Rest day/);
assert.match(host.innerHTML, /data-ck-log>Log check-in/);
assert.match(host.innerHTML, /data-ck-done hidden/);
assert.doesNotMatch(host.innerHTML, /data-ck-weight|data-feet|h4-d-lunch/);

win.HomeV4Days.render(g({ logged: true, weight_kg: 89.5, feet: 0 }));
assert.match(host.innerHTML, /data-ck-log hidden/);
assert.match(host.innerHTML, /Check-in done <span data-ck-sum>89\.5 kg, feet 0/);
console.log('ok');
