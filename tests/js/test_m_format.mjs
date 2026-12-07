import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const F = createRequire(import.meta.url)("../../frontend/js/m/format.js");

test("dates read like Sun 6 Dec", () => {
  assert.equal(F.prettyDay("2026-12-06"), "Sun 6 Dec");
  assert.equal(F.prettyDay("2026-12-07"), "Mon 7 Dec");
});
const payload = {
  week: { days: [
    { date: "2026-11-30", state: "missed", planned: [{ id: "a", name: "Missed Mon", status: "missed" }], done: [] },
    { date: "2026-12-06", state: "today", planned: [{ id: "b", name: "Easy", status: "planned", session_type: "easy" }], done: [] },
    { date: "2026-12-07", state: "upcoming", planned: [{ id: "c", name: "Lift", status: "planned" }], done: [] },
  ] },
  sessions: [
    { id: "c", date: "2026-12-07", name: "Lift", session_type: "strength", status: "planned", exercises: [] },
    { id: "d", date: "2026-12-09", name: "Lift 2", session_type: "strength", status: "planned" },
    { id: "e", date: "2026-12-10", name: "Long", session_type: "long_run", status: "planned" },
  ],
};
test("week starts at today, drops past days", () => {
  const days = F.weekDays(payload, "2026-12-06");
  assert.equal(days[0].date, "2026-12-06");
  assert.ok(days.every((d) => d.date >= "2026-12-06"));
  assert.deepEqual(days.map((d) => d.date), ["2026-12-06", "2026-12-07", "2026-12-09", "2026-12-10"]);
});
test("next is the next undone session, never the missed Monday", () => {
  const days = F.weekDays(payload, "2026-12-06");
  assert.equal(F.nextSession(days, "2026-12-06").id, "b");
  assert.equal(F.nextSession(days, "2026-12-07").id, "c");
});
test("gym picks the next strength session", () => {
  assert.equal(F.nextStrength(payload, "2026-12-06").id, "c");
  assert.equal(F.nextStrength(payload, "2026-12-08").id, "d");
});
test("set summary", () => {
  assert.equal(F.setSummary({ sets: [{ kg: 60, reps: 8 }, { kg: 60, reps: 8 }, { kg: 60, reps: 8 }] }), "3 × 8 @ 60 kg");
});
