// #2390: every action under "Needs a measurement" opens a place that exists.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = readFileSync(new URL('../../frontend/js/v2-performance.js', import.meta.url), 'utf8');
const block = src.slice(src.indexOf('var NEED_ACTIONS'), src.indexOf('function renderStateCards'));
const NEED = new Function(block.replace(/function workOnAction[\s\S]*$/, '') + '; return NEED_ACTIONS;')();
const ROUTES = new Set(['/v2/settings', '/v2/training/plan', '/v2/training/log']);

test('each axis action is a link to a real page or the mobility form', () => {
  for (const axis of ['power_to_weight', 'strength', 'mobility', 'durability']) {
    const a = NEED[axis];
    assert.ok(a && a.label, axis + ' has one action');
    if (a.drawer) { assert.equal(axis, 'mobility'); continue; }
    assert.ok(ROUTES.has(a.href.split('?')[0].split('#')[0]), axis + ' -> ' + a.href);
  }
});

test('mobility drawer form posts the test the API accepts', () => {
  assert.match(src, /function openMobilityDrawer/);
  assert.match(src, /\/api\/performance\/mobility-tests/);
  assert.match(src, /data-need-drawer/);
});

test('the strength action lands on the lift editor the Log page opens', () => {
  const log = readFileSync(new URL('../../frontend/js/v2-training-log.js', import.meta.url), 'utf8');
  assert.match(log, /=== 'strength'/);
  assert.match(NEED.strength.href, /log=strength/);
});
