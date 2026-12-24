import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const S = require("../../frontend/js/m/gym-session.js");

const today = { name: "Strength A", session_v2: { schema_version: 2, kind: "strength", sections: [
  { type: "straight", name: "Main", params: { rest_s: 90 }, exercises: [
    { name: "Back squat", sets: [{ reps: 5, kg: 70 }, { reps: 5, kg: 70 }, { reps: 5, kg: 70 }] },
    { name: "Romanian deadlift", sets: [{ reps: 6, kg: 60 }, { reps: 6, kg: 60 }, { reps: 6, kg: 60 }] },
    { name: "Plank", sets: [{ time_s: 40 }, { time_s: 40 }, { time_s: 40 }] } ] } ] } };

function counts(sess) {
  const secs = S.buildSections(sess);
  const sets = secs.reduce((a, s) => a + s.items.reduce((b, it, p) => b + S.setCount(s, p), 0), 0);
  return { secs, n: secs.length, ex: secs.reduce((a, s) => a + s.items.length, 0), sets };
}
const one = (type, params, exercises) => ({ name: "T", session_v2: { sections: [{ type, name: "Sec", params, exercises }] } });

test("today's real shape: 1 section, 3 exercises, 9 sets", () => {
  const c = counts(today);
  assert.deepEqual([c.n, c.ex, c.sets], [1, 3, 9]);
  assert.equal(c.secs[0].kind, "straight");
  assert.equal(c.secs[0].restS, 90);
});

test("set fields survive: reps, kg, time, side, rpe, hint", () => {
  const s = one("straight", {}, [{ name: "Row", sets: [{ reps: 8, rpe: 7, hint: "last 70 kg × 6", side: "each" }] }]);
  const st = S.plannedSets(S.buildSections(s)[0].items[0].ex)[0];
  assert.equal(st.rpe, 7); assert.equal(st.hint, "last 70 kg × 6"); assert.equal(st.side, "each"); assert.equal(st.kg, 0);
});

test("warmup", () => {
  const c = counts(one("warmup", {}, [{ name: "Leg swings", sets: [{ reps: 10 }] }]));
  assert.equal(c.secs[0].kind, "warmup");
});
test("cooldown", () => {
  assert.equal(counts(one("cooldown", {}, [{ name: "Stretch", sets: [{ time_s: 30 }] }])).secs[0].kind, "cooldown");
});
test("superset keeps rounds, rest and pair labels", () => {
  const c = counts(one("superset", { rounds: 3, rest_s: 60 }, [
    { name: "A", sets: [{ reps: 8, kg: 10 }] }, { name: "B", sets: [{ reps: 8, kg: 10 }] }]));
  const s = c.secs[0];
  assert.equal(s.kind, "superset"); assert.equal(s.rounds, 3); assert.equal(s.restS, 60);
  assert.deepEqual(s.items.map((i) => i.ex.pair_label), ["A1", "A2"]);
  assert.equal(c.sets, 6);
});
test("circuit", () => {
  const c = counts(one("circuit", { rounds: 4 }, [{ name: "A", sets: [{ reps: 10 }] }, { name: "B", sets: [{ reps: 10 }] }]));
  assert.equal(c.secs[0].kind, "circuit"); assert.equal(c.secs[0].rounds, 4);
});
test("interval keeps work and rest times", () => {
  const c = counts(one("interval", { rounds: 6, work_s: 30, rest_s: 15 }, [{ name: "Burpee", sets: [{ time_s: 30 }] }]));
  const ex = c.secs[0].items[0].ex;
  assert.equal(c.secs[0].kind, "interval"); assert.equal(c.secs[0].rounds, 6);
  assert.deepEqual(ex.interval, { work_seconds: 30, rest_seconds: 15, intervals: 6 });
});
test("emom", () => {
  const c = counts(one("emom", { minutes: 10 }, [{ name: "KB swing", sets: [{ reps: 12 }] }]));
  assert.equal(c.secs[0].kind, "emom"); assert.equal(c.secs[0].rounds, 10);
});
test("run_main maps to a straight section", () => {
  assert.equal(counts(one("run_main", {}, [{ name: "Strides", sets: [{ reps: 4 }] }])).secs[0].kind, "straight");
});

test("old exercises shape still works", () => {
  const old = { name: "Old", exercises: [{ name: "Squat", section_id: 1, section_title: "Main", section_format: "straight", sets: [{ reps: 5, kg: 60 }, { reps: 5, kg: 60 }] }] };
  const c = counts(old);
  assert.deepEqual([c.n, c.ex, c.sets], [1, 1, 2]);
});

test("logged exercises keep done values, rpe and the v2 section mapping", () => {
  const sess = JSON.parse(JSON.stringify(today));
  const r = {};
  S.recordSet(r, 0, 0, { reps: 5, kg: 72.5 }, 0);
  S.recordSet(r, 2, 1, { time_s: 41 }, 0);
  const ex = S.loggedExercises(sess, r);
  assert.equal(ex.length, 3);
  assert.equal(ex[0].sets[0].done_kg, 72.5);
  assert.equal(ex[2].sets[1].done_time_s, 41);
  assert.equal(ex[2].sets[0].done_at, undefined);
  assert.equal(ex[1].v2_section, 0); assert.equal(ex[1].v2_ex, 1);
});

test("an empty kg is not recorded as 0", () => {
  const r = {};
  const rec = S.recordSet(r, 0, 0, { reps: 8, kg: "" }, 0);
  assert.equal(rec.done_kg, undefined);
});
