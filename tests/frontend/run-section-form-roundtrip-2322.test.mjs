// #2322 run section Form <-> JSON round trip, run against the real editor source with a stub window.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const src = readFileSync(new URL("../../frontend/js/v2-session-editor.js", import.meta.url), "utf8");
const win = { SessionDrawerView: { sectionCard: (c) => `<b>${c.badge}</b><i>${c.name}</i><u>${c.sub}</u>` }, AppCommon: { escapeHtml: (s) => String(s).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";") } };
vm.runInNewContext(src, { window: win, document: {}, console });
const core = win.V2SessionEditor._core;

const tempo = () => ({ schema_version: 2, kind: "run", sections: [
  { type: "warmup", kind: "warmup", name: "Warm-up", zone: "easy", params: { minutes: 15 } },
  { type: "run_main", kind: "main", name: "Tempo", zone: "tempo", params: { minutes: 20 } },
  { type: "interval", kind: "reps", name: "8 × 2 min", zone: "hard", recovery_kind: "jog", params: { rounds: 8, work_s: 120, rest_s: 60 } },
  { type: "cooldown", kind: "cooldown", name: "Cool-down", zone: "easy", params: { minutes: 10 } },
] });

const J = (x) => JSON.parse(JSON.stringify(x));
const field = (attr, key, value) => ({ getAttribute: (n) => (n === attr ? key : null), value });
const apply = (obj, t) => { const o = JSON.parse(JSON.stringify(obj)); core.formEdit(t)(o); return o; };

test("run section form has run fields and no exercise rows or strength type select", () => {
  const html = core.formHtml({ lastValid: tempo() });
  for (const f of ["data-f-kind", "data-f-zone", "data-f-param"]) assert.ok(html.includes(f), f);
  assert.ok(html.includes("data-f-recovery") && html.includes("Recovery (s)"));
  assert.ok(!html.includes("data-f-name"), "#2349: a run row has no Name field");
  assert.ok(!html.includes("data-f-add") && !html.includes("data-f-type") && !/STRAIGHT SETS/i.test(html));
});

test("each Form field edit lands in the JSON, and nothing else changes", () => {
  const base = tempo();
  const cases = [
    [field("data-f-name", "1", "Tempo 2"), (o) => o.sections[1].name, "Tempo 2"],
    [field("data-f-zone", "1", "threshold"), (o) => o.sections[1].zone, "threshold"],
    [field("data-f-param", "1:minutes", "25"), (o) => o.sections[1].params.minutes, 25],
    [field("data-f-kind", "1", "cooldown"), (o) => o.sections[1].type, "cooldown"],
    [field("data-f-param", "2:rounds", "6"), (o) => o.sections[2].params.rounds, 6],
    [field("data-f-param", "2:work_s", "90"), (o) => o.sections[2].params.work_s, 90],
    [field("data-f-param", "2:rest_s", "45"), (o) => o.sections[2].params.rest_s, 45],
    [field("data-f-recovery", "2", "walk"), (o) => o.sections[2].recovery_kind, "walk"],
  ];
  for (const [t, read, want] of cases) {
    const out = apply(base, t);
    assert.deepEqual(read(out), want);
    // JSON -> Form: the form built from the edited JSON shows the value (round trip, nothing rewritten)
    const again = JSON.parse(core.format(core.ensureBlocks(out)));
    assert.deepEqual(read(again), want);
  }
});

test("JSON -> Form -> JSON never changes a value (no exercises added to run sections)", () => {
  const base = tempo();
  const once = core.ensureBlocks(JSON.parse(JSON.stringify(base)));
  assert.deepEqual(J(once.sections), base.sections);
  assert.ok(core.formHtml({ lastValid: once }).length > 0);
  assert.deepEqual(J(core.ensureBlocks(JSON.parse(core.format(once))).sections), base.sections);
});

test("minutes and km are one owner: setting km removes minutes; work in m removes work in s", () => {
  let o = apply(tempo(), field("data-f-param", "1:distance_km", "4"));
  assert.equal(o.sections[1].params.distance_km, 4);
  assert.ok(!("minutes" in o.sections[1].params));
  o = apply(tempo(), field("data-f-param", "2:work_m", "400"));
  assert.ok(!("work_s" in o.sections[2].params) && o.sections[2].params.work_m === 400);
});

test("section chips come from the derived row; strength keeps its own badge, never STRAIGHT SETS on a run", () => {
  const derived = { sections: [{ chip: "Warm-up" }, { chip: "Main · Tempo", pace_text: "6:00–6:40/km", power_text: "267–297 W" }, { chip: "Reps" }, { chip: "Cool-down" }] };
  const html = core.renderBlocks({ lastValid: tempo(), derived });
  assert.ok(html.includes("MAIN · TEMPO") && html.includes("6:00–6:40/km") && html.includes("267–297 W"));
  assert.ok(html.includes("REPS") && html.includes("COOL-DOWN") && !/STRAIGHT SETS/.test(html));
  const strength = { schema_version: 2, kind: "strength", sections: [{ type: "straight", name: "Squat", params: {}, exercises: [] }] };
  assert.ok(core.renderBlocks({ lastValid: strength }).includes("STRAIGHT SETS"));
});

test("derived pace and power show read-only under the section in the form", () => {
  const derived = { sections: [{}, { chip: "Main · Tempo", pace_text: "6:00–6:40/km", power_text: "267–297 W", km: 3.1 }] };
  const html = core.formHtml({ lastValid: tempo(), derived });
  assert.ok(html.includes("6:00–6:40/km · 267–297 W · 3.1 km"));
  assert.ok(!/<input[^>]*(6:00|267)/.test(html));
});
