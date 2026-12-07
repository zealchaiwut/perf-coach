/* #2065 phone Week: starts at today, state icons, type-coloured cards, Next = next undone session. */
(function (global) {
  "use strict";
  var F = global.MFormat;
  function prettyDay(iso) { return F.prettyDay(iso); }
  var ICON = { today: "●", done: "✓", missed: "!", skipped: "–", upcoming: "○", rest: "·" };
  var LABEL = { today: "Today", done: "Done", missed: "Missed", skipped: "Skipped", upcoming: "Upcoming", rest: "Rest" };
  function esc(s) { return global.AppCommon ? global.AppCommon.escapeHtml(s) : String(s); }
  function today() { return global.AppCommon && global.AppCommon.todayISO ? global.AppCommon.todayISO() : new Date().toISOString().slice(0, 10); }

  function card(s) {
    var blocks = (s.blocks || []).map(function (b) { return b.name || b.title; }).filter(Boolean).join(" · ");
    var tss = s.estimated_tss != null ? Math.round(s.estimated_tss) + " TSS" : "";
    var inner = "<b>" + esc(s.name || "Session") + "</b><span>" + esc(blocks || tss) + "</span>";
    var cls = "m-week-card m-type-" + F.typeClass(s);
    return s.id
      ? '<a class="' + cls + '" href="' + (F.isStrength(s) ? "/m/gym/" : "/v2/training/plan#") + encodeURIComponent(s.id) + '">' + inner + "</a>"
      : '<div class="' + cls + '">' + inner + "</div>";
  }

  function paint(main, payload) {
    var t = today();
    return MStore.listOutbox().then(function (ops) {
      var waiting = (ops || []).length;
      var days = F.weekDays(payload, t);
      var next = F.nextSession(days, t);
      main.innerHTML =
        '<div class="m-offline-chip">' + (waiting ? waiting + " waiting to sync" : "From " + esc(prettyDay(t))) + "</div>" +
        (next ? '<div class="m-card m-card--ink"><span class="m-kicker">Next · ' + esc(prettyDay(next.planned_date)) + "</span><b>" +
          esc(next.name || "Session") + "</b></div>" : "") +
        (days.length ? days.map(function (d) {
          var st = d.state || "upcoming";
          return '<div class="m-card"><span class="m-kicker--grey"><span class="m-state" aria-hidden="true">' + (ICON[st] || "○") + "</span> " +
            esc(prettyDay(d.date)) + " · " + esc(LABEL[st] || st) + "</span>" +
            (d.planned.length ? d.planned.map(card).join("") : "") + "</div>";
        }).join("") : '<div class="m-card"><p>No sessions planned from today.</p><a class="m-primary" href="/v2/training/plan">Draft this week</a></div>');
    });
  }

  function skeleton(main) {
    main.innerHTML = '<div class="m-skel"></div><div class="m-skel"></div><div class="m-skel"></div>';
  }

  function mount() {
    var main = document.getElementById("m-main");
    if (!main) return;
    skeleton(main);
    MStore.getBundle().then(function (row) {
      var payload = (row && row.payload) || {};
      if (F.weekDays(payload, today()).length) return paint(main, payload);
      return fetch("/api/plan/revamp-week", { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : {}; })
        .then(function (live) { return paint(main, live); })
        .catch(function () { return paint(main, payload); });
    });
  }
  global.MWeek = { mount: mount };
})(typeof window !== "undefined" ? window : this);
