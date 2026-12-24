import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const S = require("../../frontend/js/m/gym-session.js");
const F = require("../../frontend/js/m/format.js");

const sess = { exercises: [
  { name: "Easy walk", section_id: 1, section_title: "Warm-up", section_format: "straight", section_kind: "warmup", sets: [{ time_s: 60 }] },
  { name: "Split squat", section_id: 2, section_title: "Superset A", section_format: "superset", section_kind: "superset", pair_label: "A1", section_rounds: 2, sets: [{ reps: 6, kg: 20 }, { reps: 6, kg: 20 }] },
  { name: "Calf raise", section_id: 2, section_title: "Superset A", section_format: "superset", section_kind: "superset", pair_label: "A2", section_rounds: 2, sets: [{ reps: 12 }, { reps: 12 }] },
] };

test("volume is kg x reps over done sets only, formatted by format.js", () => {
  const r = {};
  S.recordSet(r, 1, 0, { reps: 6, kg: 20 });
  S.recordSet(r, 2, 0, { reps: 12 });
  const ex = S.loggedExercises(sess, r);
  assert.equal(S.volumeKg(ex), 120);
  assert.deepEqual(F.volume(1900), { value: "1.9k", unit: "kg" });
  assert.deepEqual(F.volume(120), { value: "120", unit: "kg" });
});

test("section results: one line per section", () => {
  const secs = S.buildSections(sess);
  const r = {};
  S.recordSet(r, 0, 0, { time_s: 60 });
  const rows = S.sectionResults(secs, r);
  assert.equal(rows.length, 2);
  assert.equal(rows[0].line, "done ✓");
  assert.equal(rows[1].line, "2 rounds · 0 of 4 sets");
});
