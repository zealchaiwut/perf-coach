import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const S = require("../../frontend/js/m/gym-session.js");
const R = require("../../frontend/js/m/gym-resume.js");

const session = { id: "s1", name: "Light strength", exercises: [
  { name: "Arm circles", section_id: 1, section_title: "Warm-up", section_format: "straight", sets: [{ reps: 15 }] },
  { name: "Split squat", section_id: 2, section_title: "Superset A", section_format: "superset", pair_label: "A1", section_rounds: 3, sets: [{ reps: 8, kg: 16 }] },
  { name: "Calf raise", section_id: 2, section_title: "Superset A", section_format: "superset", pair_label: "A2", section_rounds: 3, sets: [{ reps: 12, kg: 40 }] },
] };
const T0 = Date.UTC(2026, 11, 16, 10, 0, 0);

test("position starts at the first untouched set and advances with ticks", () => {
  const r = {};
  assert.deepEqual(R.positionOf(session, r), { section: 0, round: 0, exercise: 0, set: 0 });
  S.recordSet(r, 0, 0, { reps: 15 }, T0);
  S.recordSet(r, 1, 0, { reps: 8, kg: 16 }, T0);
  assert.deepEqual(R.positionOf(session, r), { section: 1, round: 0, exercise: 1, set: 0 });
  S.recordSet(r, 2, 0, { reps: 12, kg: 40 }, T0);
  assert.deepEqual(R.positionOf(session, r), { section: 1, round: 1, exercise: 0, set: 1 });
});

test("snapshot stores id, source, sections, position and started_at", () => {
  const st = { started_at: T0, results: {}, paused_at: null };
  R.snapshot(st, { ...session, template_id: 7 }, T0 + 1000);
  assert.equal(st.session_id, "s1");
  assert.deepEqual(st.source, { kind: "template", id: 7 });
  assert.equal(st.sections.length, 2);
  assert.equal(st.position.section, 0);
  assert.equal(st.started_at, T0);
});

test("resume summary: elapsed, paused time, sets saved, where it continues", () => {
  const st = { started_at: T0, results: {}, paused_at: T0 + 10 * 60000, saved_at: T0 + 10 * 60000 };
  S.recordSet(st.results, 0, 0, { reps: 15 }, T0);
  const sum = R.summary(st, session, T0 + 25 * 60000);
  assert.equal(sum.elapsed_s, 600);
  assert.equal(sum.paused_for_s, 900);
  assert.equal(sum.sets_saved, 1);
  assert.match(sum.continue_at, /Superset A/);
});

test("timers are recomputed from the clock after 5 minutes in the background", () => {
  const steps = [{ seconds: 60 }, { seconds: 60 }, { seconds: 60 }];
  const saved = { i: 0, startedAt: T0, pausedAt: null, pauseAccum: 0 };
  const a = R.timerRemaining(saved, steps, T0 + 30000);
  assert.equal(a.remaining_ms, 30000);
  const b = R.timerRemaining(saved, steps, T0 + 30000 + 5 * 60000);
  assert.equal(b.remaining_ms, 0);
  assert.equal(R.restRemainingMs({ rest_until: T0 + 90000 }, T0 + 60000), 30000);
  assert.equal(R.restRemainingMs({ rest_until: T0 + 90000 }, T0 + 120000), 0);
});

test("finish early equals the normal finish output for the sets done", () => {
  const st = { started_at: T0, results: {}, session_rpe: 7, notes: "", apply_to_future: true, edit_log: [] };
  S.recordSet(st.results, 0, 0, { reps: 15 }, T0);
  const p = R.finishEarlyPayload(st, session, T0 + 600000, 12);
  assert.deepEqual(p.exercises, S.loggedExercises(session, st.results));
  assert.equal(p.exercises[0].sets[0].done_reps, 15);
  assert.equal(p.exercises[1].sets[0].done_at, undefined);
  assert.equal(p.duration_seconds, 600);
});

test("wake lock is re-acquired on visibilitychange; unsupported shows the note", async () => {
  let reqs = 0, handlers = [], note = null;
  const doc = { visibilityState: "visible", addEventListener: (e, f) => handlers.push(f), removeEventListener() {} };
  const nav = { wakeLock: { request: () => { reqs++; return Promise.resolve({ release: () => Promise.resolve() }); } } };
  R.keepAwake(doc, nav, (n) => (note = n));
  await Promise.resolve();
  handlers[0]();
  assert.equal(reqs, 2);
  assert.equal(note, null);
  R.keepAwake({ addEventListener() {}, removeEventListener() {} }, {}, (n) => (note = n));
  assert.equal(note, true);
});
