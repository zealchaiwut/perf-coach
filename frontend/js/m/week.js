/* #2065 phone Week: starts at today, state icons, type-coloured cards, Next = next undone session. */
(function (global) {
  "use strict";
  var F = global.MFormat;
  function prettyDay(iso) { return F.prettyDay(iso); }
  var ICON = { today: "●", done: "✓", missed: "!", skipped: "–", upcoming: "○", rest: "·" };
  var LABEL = { today: "Today", done: "Done", missed: "Missed", skipped: "Skipped", upcoming: "Upcoming", rest: "Rest" };
  function esc(s) { return global.AppCommon ? global.AppCommon.escapeHtml(s) : String(s); }
  function today() { return global.AppCommon && global.AppCommon.todayISO ? global.AppCommon.todayISO() : new Date().toISOString().slice(0, 10); }

  /* #2099: the phone Week tab uses the same SessionCard as the Week board. */
  function card(s) {
    var st = s.status === "skipped" ? "skipped" : s.status === "missed" ? "missed" : F.isDone(s) ? "done" : "planned";
    var blocks = (s.structure && s.structure.duration_minutes) || s.duration_min;
    return global.SessionCard.html({
      state: st, kind: F.isStrength(s) ? "strength" : (s.kind || s.session_type), name: s.name || "Session", date: s.planned_date,
      subtype: s.run_subtype, plannedId: s.id, workoutId: s.workout_id, source: s.plan_source || s.source,
      durationMin: blocks, distanceKm: s.distance_km, tss: s.logged_tss != null ? s.logged_tss : s.estimated_tss, approx: st === "planned"
    });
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
          var race = (d.planned || []).some(function (s) {
            var k = String((s && (s.kind || s.session_type || s.type_label)) || "").toLowerCase();
            return k === "race" || s.state === "race";
          });
          var serverTitle = (d.view && d.view.title) || (function () {
            var groups = (((payload.home || {}).your_days || {}).groups) || [];
            for (var i = 0; i < groups.length; i++) {
              if (d.date === t && groups[i].kind === "today" && groups[i].view && groups[i].view.title) return groups[i].view.title;
            }
            return "";
          })();
          var label = race ? "Race" : (!d.planned.length && (d.date === t || st === "rest") ? (serverTitle || "Rest day") : (LABEL[st] || st));
          var empty = (d.date === t || st === "rest") ? (serverTitle || "Rest day") : "Free day";
          return '<div class="m-card"><span class="m-kicker--grey"><span class="m-state" aria-hidden="true">' + (ICON[st] || "○") + "</span> " +
            esc(prettyDay(d.date)) + " · " + esc(label) + "</span>" +
            (d.planned.length ? d.planned.map(card).join("") : global.SessionCard.emptyDayHtml(d.date, empty)) + "</div>";
        }).join("") : '<div class="m-card"><p>No sessions planned from today.</p><a class="m-primary" href="/v2/training/plan">Draft this week</a></div>');
    }).then(function (r) {
      global.SessionCard.bind(main, { open: function (o) {
        if (o.workoutId) { global.location.href = (o.kind === "strength" ? "/m/gym/" : "/v2/training/log#") + encodeURIComponent(o.workoutId); }
        else if (o.plannedId) { global.location.href = (o.kind === "strength" ? "/m/gym/" : "/v2/training/plan#") + encodeURIComponent(o.plannedId); }
      } });
      return r;
    });
  }

  function skeleton(main) {
    main.innerHTML = '<div class="m-skel"></div><div class="m-skel"></div><div class="m-skel"></div>';
  }

  function mount() {
    var main = document.getElementById("m-main");
    if (!main) return;
    skeleton(main);
    global.addEventListener("pc:bundle", function (e) {
      if (e.detail) paint(main, e.detail);
    });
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
