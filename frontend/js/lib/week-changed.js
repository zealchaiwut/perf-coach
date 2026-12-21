/* week-changed (#2260): one small client event for every plan write.
   Wraps window.fetch; after a successful POST/PUT/PATCH/DELETE to a plan-affecting route it fires
   window "week-changed" with detail.week_start (when the request names one). Readers reload from their owner. */
(function () {
  "use strict";
  if (window._weekChangedPatched) return;
  window._weekChangedPatched = true;
  var PREFIXES = ["/api/planned-sessions", "/api/week-draft", "/api/plan", "/api/races", "/api/load-plan", "/api/plan-settings", "/api/v2/" + "season", "/api/workouts", "/api/sync"];
  var orig = window.fetch.bind(window);
  function path(u) { try { return new URL(typeof u === "string" ? u : u.url, location.origin).pathname; } catch (e) { return ""; } }
  function weekOf(u, body) {
    try { var w = new URL(typeof u === "string" ? u : u.url, location.origin).searchParams.get("week_start"); if (w) return w; } catch (e) {}
    try { if (typeof body === "string") { var j = JSON.parse(body); return j.week_start || j.planned_date || j.date || null; } } catch (e) {}
    return null;
  }
  window.fetch = function (input, init) {
    var method = String((init && init.method) || (typeof input === "object" && input && input.method) || "GET").toUpperCase();
    var p = path(input), hit = method !== "GET" && method !== "HEAD" && PREFIXES.some(function (x) { return p.indexOf(x) === 0; });
    var pr = orig(input, init);
    if (!hit) return pr;
    return pr.then(function (res) {
      if (res && res.ok) window.dispatchEvent(new CustomEvent("week-changed", { detail: { week_start: weekOf(input, init && init.body) } }));
      return res;
    });
  };
})();
