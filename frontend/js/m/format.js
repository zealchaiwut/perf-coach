/* #2065 phone app: shared pure helpers (dates, week days, next session, set summary). */
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MFormat = api;
})(typeof window !== "undefined" ? window : this, function () {
  "use strict";
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

  /** "2026-12-07" -> "Mon 7 Dec" (never ISO or US order). */
  function prettyDay(iso) {
    var p = String(iso || "").slice(0, 10).split("-");
    if (p.length !== 3 || !+p[0]) return "";
    var wd = DAYS[new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
    return wd + " " + parseInt(p[2], 10) + " " + MONTHS[+p[1] - 1];
  }

  function isStrength(s) {
    var k = String((s && (s.kind || s.session_type || s.type)) || "").toLowerCase();
    return k.indexOf("strength") >= 0 || k.indexOf("gym") >= 0 || k.indexOf("support") >= 0;
  }

  function typeClass(s) {
    var k = String((s && (s.session_type || s.kind || s.type || s.workout_type)) || "").toLowerCase();
    if (isStrength(s)) return "strength";
    if (k.indexOf("long") >= 0) return "long";
    if (k.indexOf("tempo") >= 0 || k.indexOf("interval") >= 0 || k.indexOf("threshold") >= 0) return "quality";
    if (k.indexOf("race") >= 0) return "race";
    return "easy";
  }

  function isDone(s) {
    return !!(s && (s.done || s.status === "done" || s.status === "completed" || s.status === "skipped" || s.status === "missed"));
  }

  /** Days from `today` on: week-view days (state + planned/done) merged with bundle sessions. */
  function weekDays(payload, today) {
    payload = payload || {};
    var byDate = {};
    var week = payload.week || {};
    var wk = (week.this_week && week.this_week.days)
      ? week.this_week.days.concat((week.next_week && week.next_week.days) || [])
      : (week.days || (payload.board && payload.board.days) || []);
    wk.forEach(function (d) {
      var date = d.date || d.iso;
      if (!date || date < today) return;
      byDate[date] = {
        date: date,
        state: d.state || null,
        planned: (d.planned || d.items || []).map(function (p) { return Object.assign({ planned_date: date }, p); }),
        done: d.done || []
      };
    });
    var sess = payload.week_sessions || payload.sessions || [];
    sess.forEach(function (s) {
      var date = s.date || s.planned_date;
      if (!date || date < today) return;
      var day = byDate[date] || (byDate[date] = { date: date, state: date === today ? "today" : "upcoming", planned: [], done: [] });
      var dup = day.planned.some(function (p) { return String(p.id) === String(s.id); });
      if (!dup) day.planned.push(Object.assign({ planned_date: date }, s));
      else day.planned = day.planned.map(function (p) { return String(p.id) === String(s.id) ? Object.assign({}, p, s) : p; });
    });
    return Object.keys(byDate).sort().map(function (k) { return byDate[k]; });
  }

  /** Next = the next undone session on or after today (sprint A rule); past days never count. */
  function nextSession(days, today) {
    for (var i = 0; i < days.length; i++) {
      if (days[i].date < today) continue;
      var p = days[i].planned.filter(function (s) { return !isDone(s) && s.status !== "draft"; })[0];
      if (p) return Object.assign({ planned_date: days[i].date }, p);
    }
    return null;
  }

  /** Today's or the next strength session, today first. */
  function nextStrength(payload, today) {
    var list = ((payload && (payload.sessions || payload.week_sessions)) || []).filter(function (s) {
      return isStrength(s) && !isDone(s) && (s.date || s.planned_date || "") >= today;
    });
    list.sort(function (a, b) { return String(a.date || a.planned_date).localeCompare(String(b.date || b.planned_date)); });
    return list[0] || null;
  }

  /** "3 × 8 @ 60 kg" */
  function setSummary(ex) {
    var sets = Array.isArray(ex.sets) && ex.sets.length ? ex.sets : null;
    var n = sets ? sets.length : Number(ex.sets) || 3;
    var first = sets ? sets[0] : ex;
    var reps = first.reps || ex.reps || 8;
    var kg = first.kg != null ? first.kg : (ex.load != null ? ex.load : ex.kg);
    return n + " × " + reps + (kg ? " @ " + kg + " kg" : "");
  }

  return { prettyDay: prettyDay, isStrength: isStrength, typeClass: typeClass, isDone: isDone,
           weekDays: weekDays, nextSession: nextSession, nextStrength: nextStrength, setSummary: setSummary };
});
