import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const S = createRequire(import.meta.url)("../../frontend/js/m/gym-session.js");

const base = { exercises: [
  { name: "Split squat", section_id: 1, section_title: "Superset A", section_format: "superset", section_kind: "superset", pair_label: "A1", section_rounds: 2, sets: [{ reps: 6, kg: 22.5 }, { reps: 6, kg: 22.5 }] },
  { name: "Calf raise", section_id: 1, section_title: "Superset A", section_format: "superset", section_kind: "superset", pair_label: "A2", section_rounds: 2, sets: [{ reps: 12 }, { reps: 12 }] },
] };

test("superset walks A1, A2, A1, A2", () => {
  const sec = S.buildSections(base)[0];
  assert.deepEqual(S.walk(sec).map((w) => w.pos), [0, 1, 0, 1]);
});

test("adding a set to a superset adds a round; the input is not touched", () => {
  const s = S.applyEdits(base, [{ type: "add_set", i: 0 }]);
  assert.equal(S.buildSections(s)[0].rounds, 3);
  assert.equal(base.exercises[0].sets.length, 2);
});

test("skipped exercise leaves the walk and the logged list", () => {
  const s = S.applyEdits(base, [{ type: "skip", i: 1 }]);
  assert.equal(S.buildSections(s)[0].items.length, 1);
  assert.equal(S.loggedExercises(s, {}).length, 1);
});

test("added exercise forms its own section", () => {
  const s = S.applyEdits(base, [{ type: "add_exercise", name: "Step-up", sets: [{ reps: 8 }] }]);
  const secs = S.buildSections(s);
  assert.equal(secs[1].items[0].ex.name, "Step-up");
});
