/* V3-16 PWA Week screen + offline move. */
(function (global) {
  "use strict";
  function esc(s) { return window.AppCommon ? window.AppCommon.escapeHtml(s) : String(s); }
  function mount() {
    var main = document.getElementById("m-main");
    if (!main) return;
    MStore.getBundle().then(function (row) {
      var payload = (row && row.payload) || {};
      var sessions = payload.week_sessions || payload.sessions || [];
      var waiting = 0;
      return MStore.listOutbox().then(function (ops) {
        waiting = (ops || []).length;
        main.innerHTML =
          '<div class="m-offline-chip">' + (waiting ? waiting + " waiting to sync" : "This week") + "</div>" +
          sessions.map(function (s) {
            return '<button type="button" class="m-week-card" data-id="' + esc(s.id) + '" data-date="' + esc(s.planned_date || s.date || "") + '">' +
              "<b>" + esc(s.name || "Session") + "</b><span>" + esc(s.planned_date || "") + "</span></button>";
          }).join("") +
          '<p class="m-muted">Tap a session, then pick a new day. Moves sync once (idempotent mutation id).</p>';
        main.querySelectorAll(".m-week-card").forEach(function (btn) {
          btn.onclick = function () {
            var next = prompt("Move to date YYYY-MM-DD", btn.getAttribute("data-date"));
            if (!next) return;
            var op = MStore.newOp("move_session", {
              session_id: btn.getAttribute("data-id"),
              planned_date: next
            }, payload.data_version);
            MStore.putOutbox(op).then(function () {
              if (global.MSync && MSync.flush) MSync.flush();
            });
          };
        });
      });
    });
  }
  global.MWeek = { mount: mount };
})(typeof window !== "undefined" ? window : this);
