// Weekly check-in display helpers (#2371). Pure: no maths. Every printed value is built by the backend
// (`display` on each snapshot field); this file only picks it and falls back to a dash.
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.WciFormat = api;
})(typeof window !== "undefined" ? window : this, function () {
  "use strict";
  var DASH = "—";

  function missing(field) {
    return !field || field.status === "not_available" || field.value == null;
  }

  // Ready-to-print text for a snapshot field. Never prints the raw value or its unit.
  function fieldText(field) {
    if (missing(field)) return DASH;
    return field.display != null && field.display !== "" ? String(field.display) : String(field.value);
  }

  // Sessions tile: the backend puts "3 done · 1 planned" on sessions_done.
  function sessionsText(done, planned) {
    if (missing(done) || missing(planned)) return DASH;
    return done.display || DASH;
  }

  // Longest run: "2:20:16" or "2:20:16 / 35 min".
  function longestRunText(actual, target) {
    var a = fieldText(actual);
    if (a === DASH) return DASH;
    return missing(target) ? a : a + " / " + fieldText(target);
  }

  // Current step comes from the backend; fall back to 1 so the page never highlights nothing.
  function currentStep(data) {
    var n = data && parseInt(data.current_step, 10);
    return n >= 1 && n <= 4 ? n : 1;
  }

  return { fieldText: fieldText, sessionsText: sessionsText, longestRunText: longestRunText, currentStep: currentStep, missing: missing };
});
