/* V3-16 / R2-15 PWA Week screen. */
(function (global) {
  "use strict";
  function esc(s) { return window.AppCommon ? window.AppCommon.escapeHtml(s) : String(s); }
  function prettyDay(iso) {
    var p = String(iso || "").slice(0, 10).split("-");
    if (p.length !== 3) return iso || "";
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var daysN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var wd = daysN[new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
    return wd + " " + parseInt(p[2], 10) + " " + months[+p[1] - 1];
  }
  function sessionsFrom(payload) {
    if (!payload) return [];
    if (payload.week_sessions) return payload.week_sessions;
    if (payload.sessions) return payload.sessions;
    var days = (payload.board && payload.board.days) || [];
    var acc = [];
    days.forEach(function (d) {
      (d.items || []).forEach(function (it) {
        acc.push(Object.assign({ planned_date: d.date || d.iso }, it));
      });
    });
    return acc;
  }
  function paint(main, payload) {
    payload = payload || {};
    var sessions = sessionsFrom(payload);
    return MStore.listOutbox().then(function (ops) {
      var waiting = (ops || []).length;
      var days = {};
      sessions.forEach(function (s) {
        var d = s.planned_date || s.date || "";
        (days[d] = days[d] || []).push(s);
      });
      var dayKeys = Object.keys(days).sort();
      var next = sessions.filter(function (s) { return !s.done; })[0];
      main.innerHTML =
        '<div class="m-offline-chip">' + (waiting ? waiting + " waiting to sync" : "This week") + "</div>" +
        (next ? '<div class="m-card m-card--ink"><span class="m-kicker">Next</span><b>' + esc(next.name || "Session") + "</b></div>" : "") +
        (dayKeys.length ? dayKeys.map(function (d) {
          return '<div class="m-card"><span class="m-kicker--grey">' + esc(prettyDay(d)) + "</span>" +
            days[d].map(function (s) {
              var strength = String(s.kind || s.session_type || "").toLowerCase().indexOf("strength") >= 0;
              var blocks = (s.blocks || []).map(function (b) { return b.name || b.title; }).filter(Boolean).join(" · ");
              var inner = "<b>" + esc(s.name || "Session") + "</b><span>" +
                esc(blocks || String(s.estimated_tss != null ? s.estimated_tss + " TSS" : "")) + "</span>";
              return strength
                ? '<a class="m-week-card" href="/m/gym/' + esc(s.id) + '">' + inner + "</a>"
                : '<div class="m-week-card">' + inner + "</div>";
            }).join("") + "</div>";
        }).join("") : '<div class="m-card"><p>No sessions drafted for this week yet.</p><a class="m-primary" href="/v2/training/plan">Draft this week</a></div>');
    });
  }
  function mount() {
    var main = document.getElementById("m-main");
    if (!main) return;
    MStore.getBundle().then(function (row) {
      var payload = (row && row.payload) || {};
      var sessions = sessionsFrom(payload);
      if (sessions.length) return paint(main, payload);
      return fetch("/api/plan/revamp-week", { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : {}; })
        .then(function (live) { return paint(main, live); })
        .catch(function () { return paint(main, payload); });
    });
  }
  global.MWeek = { mount: mount };
})(typeof window !== "undefined" ? window : this);
