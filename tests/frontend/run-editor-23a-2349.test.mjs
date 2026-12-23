// #2349 run editor: + Section by kind, placement, reorder, names follow kind and zone. Real editor source, stub window.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const src = readFileSync(new URL("../../frontend/js/v2-session-editor.js", import.meta.url), "utf8");
const win = { SessionDrawerView: { sectionCard: (c) => `<b>${c.badge}</b>` }, AppCommon: { escapeHtml: (s) => String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";") } };
vm.runInNewContext(src, { window: win, document: {}, console });
const core = win.V2SessionEditor._core;
const J = (x) => JSON.parse(JSON.stringify(x));
const long = () => ({ schema_version: 2, kind: "run", sections: [
  { type: "run_main", kind: "main", name: "Easy", zone: "easy", params: { minutes: 60 } },
  { type: "cooldown", kind: "cooldown", name: "Cool-down", zone: "easy", params: { minutes: 10 } },
] });

test("run + Section offers Warm-up, Main, Reps, Strides, Cool-down, all lean run sections", () => {
  const r = J(core.runSnippets);
  assert.deepEqual(r.map((x) => x.label), ["Warm-up", "Main", "Reps", "Strides", "Cool-down"]);
  for (const x of r) {
    assert.ok(["warmup", "main", "reps", "cooldown"].includes(x.sec.kind) && x.sec.zone && !x.sec.exercises, x.key);
  }
  const by = Object.fromEntries(r.map((x) => [x.key, x.sec]));
  assert.deepEqual(by["r-warmup"].params, { minutes: 10 });
  assert.deepEqual(by["r-main"].params, { minutes: 20 });
  assert.deepEqual(by["r-reps"].params, { rounds: 6, work_s: 120, rest_s: 120 });
  assert.deepEqual(by["r-strides"].params, { rounds: 6, work_s: 20, rest_s: 60 });
  assert.deepEqual(by["r-cooldown"].params, { minutes: 10 });
});

test("a strength warm-up (arm circles, band pull-apart) is not in the run list", () => {
  assert.ok(!JSON.stringify(core.runSnippets).includes("Arm circles"));
  assert.ok(JSON.stringify(core.snippets).includes("Arm circles"), "strength keeps today's list");
});

test("Warm-up goes first, Cool-down last, the rest after the selected section or before the cool-down", () => {
  const secs = long().sections;
  assert.equal(core.snippetIndex(secs, "r-warmup", 0), 0);
  assert.equal(core.snippetIndex(secs, "r-warmup", 1), 0);
  assert.equal(core.snippetIndex(secs, "r-cooldown", 0), 2);
  assert.equal(core.snippetIndex(secs, "r-reps", 0), 1, "after the selected Main");
  assert.equal(core.snippetIndex(secs, "r-main", 1), 1, "never after the cool-down");
  assert.equal(core.snippetIndex(secs, "r-strides", null), 1, "no selection: before the cool-down");
});

test("a section added after a warm-up never lands before it", () => {
  const withWarm = [{ type: "warmup", kind: "warmup", zone: "easy", params: { minutes: 10 } }, ...long().sections];
  assert.equal(core.snippetIndex(withWarm, "r-reps", -1), 2);
});

test("reorder moves a section and keeps the others in order", () => {
  const o = [1, 2, 3, 4];
  assert.deepEqual(core.moveSection(o.slice(), 0, 2), [2, 3, 1, 4]);
  assert.deepEqual(core.moveSection(o.slice(), 3, 0), [4, 1, 2, 3]);
  assert.deepEqual(core.moveSection(o.slice(), 1, 99), [1, 3, 4, 2]);
});

test("the run name follows kind and zone; a set name is kept and shown", () => {
  assert.equal(core.autoRunName("warmup", "easy"), "Warm-up");
  assert.equal(core.autoRunName("main", "tempo"), "Tempo");
  assert.equal(core.isAutoRunName("Tempo"), true);
  assert.equal(core.isAutoRunName("Hill session"), false);
  const field = (attr, key, value) => ({ getAttribute: (n) => (n === attr ? key : null), value });
  const o = { sections: [{ type: "run_main", kind: "main", name: "Easy", zone: "easy", params: { minutes: 30 } }, { type: "run_main", kind: "main", name: "Hill session", zone: "easy", params: { minutes: 30 } }] };
  core.formEdit(field("data-f-zone", "0", "tempo"))(o);
  core.formEdit(field("data-f-zone", "1", "tempo"))(o);
  assert.equal(o.sections[0].name, "Tempo");
  assert.equal(o.sections[1].name, "Hill session");
  const html = core.formHtml({ lastValid: { schema_version: 2, kind: "run", sections: [o.sections[1]] } });
  assert.ok(html.includes("Hill session") && !html.includes("data-f-name"));
});

test("a run row: handle, Section, Zone, Minutes, Km, remove; reps row shows count, work, recovery, recovery kind", () => {
  const html = core.formHtml({ lastValid: { schema_version: 2, kind: "run", sections: [
    { type: "run_main", kind: "main", zone: "easy", params: { minutes: 30 } },
    { type: "interval", kind: "reps", zone: "hard", recovery_kind: "jog", params: { rounds: 6, work_s: 120, rest_s: 120 } }] } });
  for (const k of ["data-drag", "data-f-kind", "data-f-zone", "minutes", "distance_km", "data-f-rmsec"]) assert.ok(html.includes(k), k);
  for (const k of ["Reps", "Work (s)", "Recovery (s)", "data-f-recovery"]) assert.ok(html.includes(k), k);
  assert.ok(!html.includes("data-f-add"), "no + Exercise on a run");
});

test("strength sections get the handle and remove too, and keep + Exercise", () => {
  const html = core.formHtml({ lastValid: { schema_version: 2, kind: "strength", sections: [{ type: "straight", name: "Main", params: {}, exercises: [{ name: "Squat", sets: [{ reps: 5 }] }] }] } });
  assert.ok(html.includes("data-drag") && html.includes("data-f-rmsec") && html.includes("data-f-add"));
});
