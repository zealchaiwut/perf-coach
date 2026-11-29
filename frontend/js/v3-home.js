/* V3-15 Home: next races ordered by date across priorities. */
(function () {
  "use strict";
  function esc(s) {
    return window.AppCommon ? window.AppCommon.escapeHtml(s) : String(s);
  }
  function boot() {
    var host = document.getElementById("rv-home-next-race");
    if (!host) return;
    var recent = document.getElementById("rv-home-recent");
    if (recent) recent.hidden = true;
    var ladder = document.getElementById("rv-home-ladder");
    if (ladder) ladder.hidden = true;
    var road = document.getElementById("rv-home-road");
    if (road) road.hidden = true;
    function hideRadar() {
      document.querySelectorAll("[data-perf-radar], .rv-home-radar").forEach(function (el) {
        el.hidden = true;
      });
    }
    hideRadar();
    var status = document.getElementById("rv-home-status");
    if (status && window.MutationObserver) {
      new MutationObserver(hideRadar).observe(status, { childList: true, subtree: true });
    }
    fetch("/api/season", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        var today = data.today;
        var races = [];
        (data.seasons || []).forEach(function (s) {
          (s.races || []).forEach(function (r) { races.push(r); });
        });
        races = races.filter(function (r) { return r.race_date >= today && !r.done; });
        races.sort(function (a, b) { return a.race_date < b.race_date ? -1 : 1; });
        var next = races.slice(0, 3);
        if (!next.length) return;
        host.innerHTML =
          '<div class="rv-row"><span class="rv-label">Races</span><a href="/v2/performance?tab=season">Season</a></div>' +
          next.map(function (r) {
            var days = Math.round((new Date(r.race_date) - new Date(today)) / 86400000);
            var note = r.priority === "C" ? "train through" : r.priority === "B" ? "tune-up" : "season target";
            var est = r.priority === "C" || r.status_estimate_sec == null ? "" :
              (' · est ' + r.status_estimate_sec);
            return '<div class="rv-row"><span>' + (window.AppCommon ? window.AppCommon.racePriorityBadge(r) : r.priority) +
              " " + esc(r.name) + " · " + esc(note) + est + "</span><strong>" + days + " d</strong></div>";
          }).join("");
      })
      .catch(function () {});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
