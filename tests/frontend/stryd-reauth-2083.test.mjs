// #2083 — run with: node tests/frontend/stryd-reauth-2083.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const load = (p, extra = {}) => { const win = {}; vm.runInNewContext(readFileSync(new URL(p, import.meta.url), 'utf8'), { window: win, globalThis: win, self: win, document: {}, console, ...extra }, {}); return win; };
const S = load('../../frontend/js/lib/stryd-state.js').StrydState;
assert.equal(S.isReauth({ connected: true, needs_reauth: false, status: 'ok' }), false);
assert.equal(S.isReauth({ connected: true, needs_reauth: true }), true);
assert.equal(S.isReauth({ connected: true, status: 'reauth_required' }), true);
assert.equal(S.isReauth({ connected: false, needs_reauth: true }), false);
assert.equal(S.isReauth(null), false);
console.log('ok');
