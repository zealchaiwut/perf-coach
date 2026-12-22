/* Race morning (board 17n). Reads race_day from the cached bundle, so it works offline.
   The start cap line is built by the server (pacing_plan.label); nothing is computed here. */
(function (global) {
  "use strict";
  function esc(s) { return window.AppCommon ? window.AppCommon.escapeHtml(String(s == null ? "" : s)) : String(s == null ? "" : s); }

  function paint(root, payload) {
    var rd = payload && payload.race_day;
    if (!rd || !rd.race) {
      root.innerHTML = '<div class="m-card"><b>No race coming up</b></div>';
      return;
    }
    var r = rd.race;
    var html = '<div class="m-card"><b>' + esc(r.name) + '</b><div class="m-muted">' + esc(r.date_long || r.race_date || "") +
      (r.goal_label ? " · goal " + esc(r.goal_label) : "") + "</div></div>";
    if (rd.pacing_plan_label) {
      html += '<div class="m-card" id="m-race-pacing"><span class="m-muted">Start plan</span><b>' + esc(rd.pacing_plan_label) + "</b>" +
        (rd.pacing_plan && rd.pacing_plan.notes ? '<div class="m-muted">' + esc(rd.pacing_plan.notes) + "</div>" : "") + "</div>";
    }
    root.innerHTML = html;
  }

  function mount() {
    var main = document.getElementById("m-main");
    if (!main) return;
    global.addEventListener("pc:bundle", function (e) { if (e.detail) paint(main, e.detail); });
    MStore.getBundle().then(function (row) { paint(main, (row && row.payload) || {}); });
  }

  global.MRace = { mount: mount, paint: paint };
})(window);
