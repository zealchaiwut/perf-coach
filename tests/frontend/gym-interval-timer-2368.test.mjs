import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const T = createRequire(import.meta.url)("../../frontend/js/m/timer.js");

const exs = [{ name: "Pogo hops" }, { name: "Lateral bounds" }];

test("6-round 40/20, screen locked 2 minutes: the step and time stay within 1 s", () => {
  let now = 1_000_000;
  const steps = T.intervalSteps(exs, 6, 40, 20);
  const eng = new T.Engine(steps, null, () => now);
  eng.start();
  now += 10_000;
  eng.tick();
  now += 120_000;  // locked: no frames
  eng.tick();
  // 130 s in = 2 full rounds (120 s) + 10 s into round 3 work
  assert.equal(eng.i, 4);
  assert.ok(Math.abs(eng.stepRemaining() - 30_000) <= 1000);
});

test("a long lock walks every step that ended, in order", () => {
  let now = 0;
  const seen = [];
  const eng = new T.Engine(T.intervalSteps(exs, 6, 40, 20), null, () => now);
  eng.onStep = (st, i) => seen.push(i);
  eng.start();
  now += 200_000;
  eng.tick();
  assert.deepEqual(seen, [1, 2, 3, 4, 5, 6]);  // 200 s = 3 rounds (6 steps) + 20 s into work
  assert.equal(eng.i, 6);
});

test("seek moves a whole round and keeps the clock derived from timestamps", () => {
  let now = 0;
  const steps = T.intervalSteps(exs, 6, 40, 20);
  const eng = new T.Engine(steps, null, () => now);
  eng.start();
  now += 5_000;
  eng.seek(2);  // +1 round
  assert.equal(eng.i, 2);
  assert.equal(Math.round(eng.stepRemaining() / 1000), 40);
  now += 15_000;
  assert.equal(Math.round(eng.stepRemaining() / 1000), 25);
  eng.seek(0);  // -1 round
  assert.equal(Math.round(eng.stepRemaining() / 1000), 40);
});

test("pause survives a seek", () => {
  let now = 0;
  const eng = new T.Engine(T.intervalSteps(exs, 6, 40, 20), null, () => now);
  eng.start();
  now += 10_000;
  eng.pause();
  eng.seek(2);
  now += 60_000;
  assert.equal(Math.round(eng.stepRemaining() / 1000), 40);
});

test("EMOM uses the same engine: a minute per step", () => {
  let now = 0;
  const eng = new T.Engine(T.emomSteps(exs, 8), null, () => now);
  eng.start();
  now += 130_000;
  eng.tick();
  assert.equal(eng.i, 2);
});

test("muted engine still vibrates but makes no sound", () => {
  const calls = [];
  Object.defineProperty(globalThis, "navigator", { value: { vibrate: (n) => calls.push(["v", n]) }, configurable: true });
  globalThis.AudioContext = class { constructor() { calls.push(["audio"]); } };
  T.cue(true, 880, 120);
  assert.deepEqual(calls, [["v", 120]]);
  T.cue(false, 880, 120);
  assert.ok(calls.some((c) => c[0] === "audio"));
  delete globalThis.navigator; delete globalThis.AudioContext;
});
