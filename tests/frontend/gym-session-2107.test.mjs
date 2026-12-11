import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const G = createRequire(import.meta.url)("../../frontend/js/m/gym-session.js");

const session = { exercises: [
  { name: "Arm circles", section_id: 1, section_title: "Warm-up", section_format: "straight", sets: [{ reps: 15 }, { reps: 15 }] },
  { name: "Back squat", section_id: 2, section_title: "Heavy", section_format: "straight", sets: [{ reps: 5, kg: 70 }, { reps: 5, kg: 70 }] },
  { name: "Split squat", section_id: 3, section_title: "Superset A", section_format: "superset", pair_label: "A1", section_rounds: 3, sets: [{ reps: 8, kg: 16 }] },
  { name: "Calf raise", section_id: 3, section_title: "Superset A", section_format: "superset", pair_label: "A2", section_rounds: 3, sets: [{ reps: 12, kg: 40 }] },
  { name: "Pogo", section_id: 4, section_title: "40/20", section_format: "interval", interval: { work_seconds: 40, rest_seconds: 20, intervals: 6 }, sets: [{ time_s: 40 }] },
  { name: "Bounds", section_id: 4, section_title: "40/20", section_format: "interval", interval: { work_seconds: 40, rest_seconds: 20, intervals: 6 }, sets: [{ time_s: 40 }] },
  { name: "Calf stretch", section_id: 5, section_title: "Cool-down", section_format: "straight", sets: [{ time_s: 30 }] },
] };

test("sections keep order and get runner kinds", () => {
  const s = G.buildSections(session);
  assert.deepEqual(s.map((x) => x.kind), ["warmup", "straight", "superset", "interval", "cooldown"]);
  assert.equal(s[2].rounds, 3);
  assert.equal(s[3].rounds, 6);
});

test("state line marks done / now / todo", () => {
  const s = G.buildSections(session);
  assert.deepEqual(G.stateLine(s, 2).map((x) => x.state), ["done", "done", "now", "todo", "todo"]);
});

test("tick writes done_reps, done_kg and done_at", () => {
  const r = {};
  G.recordSet(r, 1, 0, { reps: 4, kg: 70 }, Date.UTC(2026, 11, 14, 11, 0, 0));
  const out = G.loggedExercises(session, r);
  assert.equal(out[1].sets[0].done_reps, 4);
  assert.equal(out[1].sets[0].done_kg, 70);
  assert.equal(out[1].sets[0].done_at, "2026-12-14T11:00:00.000Z");
  assert.equal(out[1].sets[1].done_at, undefined);
  assert.equal(session.exercises[1].sets[0].done_reps, undefined, "input not mutated");
});

test("superset logs one set per round per exercise; interval shares rounds", () => {
  const s = G.buildSections(session);
  assert.equal(G.setCount(s[2], 0), 3);
  assert.equal(G.setCount(s[3], 0) + G.setCount(s[3], 1), 6);
  const out = G.loggedExercises(session, {});
  assert.equal(out[2].sets.length, 3);
});

test("section done only when every set is ticked", () => {
  const s = G.buildSections(session);
  const r = {};
  assert.equal(G.isSectionDone(s[1], r), false);
  G.recordSet(r, 1, 0, { reps: 5, kg: 70 });
  G.recordSet(r, 1, 1, { reps: 5, kg: 70 });
  assert.equal(G.isSectionDone(s[1], r), true);
});

test("clock formats m:ss and h:mm:ss", () => {
  assert.equal(G.clock(90), "1:30");
  assert.equal(G.clock(3725), "1:02:05");
});
