// #2205 — run with: node tests/frontend/visibility-poller.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const src = readFileSync(new URL('../../frontend/js/lib/visibility-poller.js', import.meta.url), 'utf8');
const flush = () => new Promise((r) => setImmediate(r));

// Minimal fake clock (timers) so the test needs no real waiting.
function makeEnv(hidden = false) {
  let now = 0, seq = 0; const timers = new Map(); const listeners = [];
  const doc = { hidden, addEventListener: (_, cb) => listeners.push(cb) };
  const env = {
    window: {}, document: doc, Promise,
    setTimeout: (fn, ms) => { const id = ++seq; timers.set(id, { fn, at: now + ms }); return id; },
    clearTimeout: (id) => timers.delete(id),
  };
  vm.runInNewContext(src, env);
  async function advance(ms) {
    const end = now + ms;
    for (;;) {
      const due = [...timers.entries()].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
      if (!due) break;
      now = due[1].at; timers.delete(due[0]); due[1].fn(); await flush();
    }
    now = end;
  }
  const setHidden = (h) => { doc.hidden = h; listeners.forEach((cb) => cb()); };
  return { VP: env.window.VisibilityPoller, advance, setHidden, pending: () => timers.size };
}

// 1. hidden tab -> 0 requests
{
  const e = makeEnv(true); let n = 0;
  const p = e.VP.create({ poll: async () => { n++; return { active: true, sig: 'a' }; }, doc: undefined });
  p.start(); await e.advance(120000);
  assert.equal(n, 0, 'hidden tab makes 0 requests');
}
// 2. backoff 3,5,10,30,30 ; 3. reset on change ; 4. stop when idle ; resume on visible
{
  const e = makeEnv(false); const times = []; let sig = 'a', active = true, t = 0;
  const p = e.VP.create({ poll: async () => { times.push(t); return { active, sig }; } });
  p.start();
  const step = async (ms) => { t += ms; await e.advance(ms); };
  await step(3000); assert.equal(times.length, 1);                 // first poll at 3s
  await step(2999); assert.equal(times.length, 1); await step(1); assert.equal(times.length, 2); // 2nd: 3s after 1st (sig new->0 idx)
  await step(4999); assert.equal(times.length, 2); await step(1); assert.equal(times.length, 3);  // unchanged -> 5s
  await step(9999); assert.equal(times.length, 3); await step(1); assert.equal(times.length, 4);  // 10s
  await step(29999); assert.equal(times.length, 4); await step(1); assert.equal(times.length, 5); // 30s
  await step(30000); assert.equal(times.length, 6);                // capped at 30s
  sig = 'b'; await step(30000); assert.equal(times.length, 7);     // change observed -> reset
  await step(3000); assert.equal(times.length, 8, 'reset to 3s after change');
  // hidden pauses; visible does one immediate poll
  e.setHidden(true); const before = times.length; await step(120000); assert.equal(times.length, before);
  e.setHidden(false); await flush(); assert.equal(times.length, before + 1, 'one immediate poll on visible');
  // idle stops
  active = false; await step(60000); const afterIdle = times.length; await step(300000);
  assert.equal(times.length, afterIdle, 'no polling once idle'); assert.equal(e.pending(), 0);
}
console.log('ok');
