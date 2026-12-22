/* V-4 Plan settings > Weight (file name avoids the weight-page JS guard): on / off, goal weight, bands (% of body weight per week). Numbers and validation
   live in backend/services/weight_guard.py (API /api/weight-guard/settings); this file only lays out and sends edits. */
(function (global) {
  "use strict";
  var esc = function (s) { return global.AppCommon.escapeHtml(s == null ? "" : String(s)); };
  var API = "/api/weight-guard/settings";
  function send(method, body) {
    var opts = { method: method, credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined };
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf(API, opts) : fetch(API, opts);
    return f.then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); });
  }
  function band(label, key, v) {
    return '<div class="v3-rw"><div class="v3-rl"><b>' + esc(label) + '</b><span>% of body weight lost per week</span></div>' +
      '<span><input type="number" step="0.05" min="0" max="3" aria-label="' + esc(label) + ' low" data-wg-lo="' + key + '" value="' + esc(v[0]) + '" style="width:4.5em"> – ' +
      '<input type="number" step="0.05" min="0" max="3" aria-label="' + esc(label) + ' high" data-wg-hi="' + key + '" value="' + esc(v[1]) + '" style="width:4.5em"> %</span></div>';
  }
  function mount(host) {
    if (!host) return;
    function paint(st) {
      host.innerHTML = '<span class="rv-label">Weight</span>' +
        '<div class="v3-rw"><div class="v3-rl"><b>Weight guard</b><span>Trend and deficit warnings from your training signals. No food logging.</span></div>' +
        '<label><input type="checkbox" data-wg-enabled' + (st.enabled ? " checked" : "") + '> On</label></div>' +
        (st.enabled ? '<div class="v3-rw"><div class="v3-rl"><b>Goal weight</b><span>Optional</span></div><span><input type="number" step="0.1" data-wg-goal aria-label="Goal weight kg" value="' +
          esc(st.goal_weight_kg == null ? "" : st.goal_weight_kg) + '" style="width:5.5em"> kg</span></div>' +
          band("Base / off-season", "base", st.bands.base) + band("Build", "build", st.bands.build) +
          '<div class="v3-rw"><div class="v3-rl"><b>Peak, taper, race week</b><span>Maintenance, no deficit</span></div><span class="v3-mono">0 %</span></div>' +
          '<div class="v3-rw"><div class="v3-rl"><b>Use check-in sleep answer</b><span>Poor sleep raises the first warning</span></div><label><input type="checkbox" data-wg-sleep' + (st.sleep ? " checked" : "") + '> On</label></div>' +
          '<div class="v3-rw"><span class="rv-subtitle" data-wg-err hidden></span><button type="button" class="rv-btn rv-btn--secondary" data-wg-save>Save weight settings</button></div>' : "");
      var en = host.querySelector("[data-wg-enabled]");
      en.onchange = function () { send("PUT", { enabled: en.checked }).then(function (r) { if (r.ok) paint(r.body); }); };
      var save = host.querySelector("[data-wg-save]");
      if (save) save.onclick = function () {
        var bands = {};
        ["base", "build"].forEach(function (k) { bands[k] = [parseFloat(host.querySelector('[data-wg-lo="' + k + '"]').value), parseFloat(host.querySelector('[data-wg-hi="' + k + '"]').value)]; });
        var g = host.querySelector("[data-wg-goal]").value;
        var body = { bands: bands, sleep: host.querySelector("[data-wg-sleep]").checked };
        if (g === "") body.clear_goal = true; else body.goal_weight_kg = parseFloat(g);
        send("PUT", body).then(function (r) {
          if (r.ok) return paint(r.body);
          var e = host.querySelector("[data-wg-err]"), d = r.body && r.body.detail;
          e.textContent = (d && d.error) || "Could not save"; e.hidden = false;
        });
      };
    }
    fetch(API, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(paint, function () { host.innerHTML = '<p class="rv-subtitle">Could not load weight settings.</p>'; });
  }
  global.PlanSettingsWeight = { mount: mount };
})(window);
