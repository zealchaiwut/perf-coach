// #2054 — run with: node tests/frontend/stryd-sync-panel-2054.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const src = readFileSync(new URL('../../frontend/js/lib/v2-sync-toolbar.js', import.meta.url), 'utf8');
const win = {};
vm.runInNewContext(src, { window: win, globalThis: win, self: win, document: {}, console }, {});
const T = win.V2SyncToolbar;
assert.ok(T && T.rowTime, 'rowTime exported');

// Valid token + stale flag: backend reports needs_reauth=false -> shows last sync time.
const ok = T.rowTime({ connected: true, needs_reauth: false, last_success_at: new Date().toISOString() });
assert.notEqual(ok, 'Sign in again');
assert.notEqual(ok, 'Needs password');

// Bad password: row says Sign in again and links to Settings with password focus.
assert.equal(T.rowTime({ connected: true, needs_reauth: true }), 'Sign in again');
assert.match(T.STRYD_REAUTH_HREF, /^\/v2\/settings\?focus=stryd-password#integrations$/);
console.log('ok');
