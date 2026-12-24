import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const F = createRequire(import.meta.url)("../../frontend/js/m/format.js");

const day = (date, extra = {}) => ({ date, items: [], ghosts: [], title: "", ...extra });
const payload = {
  week: {
    this_week: {
      days: [
        day("2026-12-16", { items: [{ id: "r1", name: "Intervals", kind: "run", status: "done", workout_id: "w1" }] }),
        day("2026-12-17", { title: "Free day" }),
        day("2026-12-18", { title: "Rest day" }),
        day("2026-12-19", { blocked: { text: "Travel · no training" }, title: "Travel · no training" }),
        day("2026-12-20", { items: [{ id: "x", name: "Bangsaen21", kind: "race", status: "planned" }], title: "Bangsaen21" }),
      ],
      drafts: [{ id: "d1", planned_date: "2026-12-17", name: "Long run", kind: "run", status: "draft" }],
    },
    next_week: { days: [day("2026-12-21"), day("2026-12-22")], drafts: [] },
  },
};

// AC: seven rows from today, drafts shown with a draft flag, done sessions kept
test("seven rows include a draft, a travel day and a done run", () => {
  const rows = F.weekRows(payload, "2026-12-16");
  assert.equal(rows.length, 7);
  assert.deepEqual(rows.map((r) => r.date), ["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22"]);
  assert.equal(rows[0].sessions[0].workout_id, "w1");
  assert.equal(rows[1].sessions.length, 1);
  assert.equal(rows[1].sessions[0].draft, true);
  assert.equal(rows[3].tag, "Travel · no training");
  assert.equal(rows[2].title, "Rest day");
  assert.equal(rows[4].sessions[0].kind, "race");
});

// AC: weekDays no longer drops drafts
test("weekDays keeps drafts", () => {
  const days = F.weekDays(payload, "2026-12-16");
  const d = days.find((x) => x.date === "2026-12-17");
  assert.ok(d.planned.some((p) => p.id === "d1"));
});

test("a date missing from the bundle still gets a row", () => {
  const rows = F.weekRows({ week: {} }, "2026-12-16");
  assert.equal(rows.length, 7);
});
