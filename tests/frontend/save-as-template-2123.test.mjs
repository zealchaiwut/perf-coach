import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const ed = readFileSync(new URL("../../frontend/js/v2-session-editor.js", import.meta.url), "utf8");
const dr = readFileSync(new URL("../../frontend/js/v2-strength-drawer.js", import.meta.url), "utf8");

test("no window.prompt in either file", () => {
  assert.ok(!/window\.prompt|[^.\w]prompt\(/.test(ed));
  assert.ok(!/window\.prompt|[^.\w]prompt\(/.test(dr));
});
test("both asks for the name inline and use fetchWithCsrf", () => {
  assert.match(ed, /dialog\(\{ title: 'Save as template'[^\n]*input: nm0/); // #2349: asked in the one centred dialog
  assert.match(dr, /Template name/);
  assert.match(dr, /fetchWithCsrf/);
  assert.match(ed, /fetchJson\('\/api\/workout-templates'/);
});
test("save as template is disabled with no exercises", () => {
  assert.match(ed, /data-more="template"'[^;]*disabled/);
  assert.match(dr, /id="v2-str-template"' \+ \(state\.exercises\.length \? '' : ' disabled'\)/);
});
