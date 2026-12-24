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

  /** "2026-12-16" -> "Wed 16" */
  function shortDay(iso) {
    var p = prettyDay(iso);
    return p ? p.split(" ").slice(0, 2).join(" ") : "";
  }

  /** ("2026-12-14", "2026-12-20") -> "14–20 Dec"; across months "28 Dec–3 Jan". */
  function weekRange(a, b) {
    var x = String(a || "").slice(0, 10).split("-"), y = String(b || "").slice(0, 10).split("-");
    if (x.length !== 3 || y.length !== 3) return "";
    var dx = parseInt(x[2], 10), dy = parseInt(y[2], 10);
    return x[1] === y[1] ? dx + "–" + dy + " " + MONTHS[+y[1] - 1] : dx + " " + MONTHS[+x[1] - 1] + "–" + dy + " " + MONTHS[+y[1] - 1];
  }

  /** seconds per km -> "7:41" */
  function pace(sec) {
    if (!sec || sec <= 0) return "";
    var s = Math.round(sec);
    return Math.floor(s / 60) + ":" + (s % 60 < 10 ? "0" : "") + (s % 60);
  }

  /** seconds -> "1:05:43" (over an hour) or "29:05" */
  function clock(sec) {
    if (sec == null || sec < 0) return "";
    var s = Math.round(sec), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
    var two = function (n) { return (n < 10 ? "0" : "") + n; };
    return h ? h + ":" + two(m) + ":" + two(r) : m + ":" + two(r);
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
    [week.this_week, week.next_week].forEach(function (b) {
      ((b && b.drafts) || []).forEach(function (x) {
        var date = x.planned_date;
        if (!date || date < today || !byDate[date]) return;
        if (!byDate[date].planned.some(function (p) { return String(p.id) === String(x.id); })) byDate[date].planned.push(Object.assign({}, x));
      });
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

  function addIso(iso, n) {
    var p = iso.split("-");
    return new Date(Date.UTC(+p[0], +p[1] - 1, +p[2] + n)).toISOString().slice(0, 10);
  }

  /** #2364: seven rows from today, the same sessions the web Week board shows for each day:
   *  the day's items, then the week's drafts for that date, then ghosts. The title is the server's
   *  (`day.title`); nothing is worked out here. */
  function weekRows(payload, today) {
    var week = (payload && payload.week) || {};
    var blocks = [week.this_week, week.next_week].filter(Boolean);
    var byDate = {};
    blocks.forEach(function (b) {
      var drafts = b.drafts || [];
      (b.days || []).forEach(function (d) {
        var date = d.date;
        if (!date) return;
        var live = (d.items || []).map(function (it) { return Object.assign({ planned_date: date }, it); });
        var dr = drafts.filter(function (x) { return x.planned_date === date; })
          .map(function (x) { return Object.assign({}, x, { draft: true }); });
        byDate[date] = { date: date, title: d.title || "", tag: (d.blocked && (d.blocked.text || d.blocked.label)) || "",
          sessions: live.concat(dr), ghosts: d.ghosts || [] };
      });
    });
    var out = [];
    for (var i = 0; i < 7; i++) {
      var iso = addIso(today, i);
      out.push(byDate[iso] || { date: iso, title: "", tag: "", sessions: [], ghosts: [] });
    }
    return out;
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

  /** ms epoch -> "17:46" (local time of day). */
  function timeOfDay(ms) {
    var d = new Date(ms), two = function (n) { return (n < 10 ? "0" : "") + n; };
    return two(d.getHours()) + ":" + two(d.getMinutes());
  }

  /** seconds -> "29 min" */
  function minutes(sec) { return sec == null ? "" : Math.round(sec / 60) + " min"; }

  /** Newest logged strength sessions from the cached Log (the bundle owns the rows). */
  function lastStrength(payload, n) {
    var out = [];
    ((payload && payload.log && payload.log.weeks) || []).forEach(function (w) {
      (w.entries || []).forEach(function (e) { if (!e.row_kind && isStrength(e)) out.push(e); });
    });
    out.sort(function (a, b) { return String(b.date).localeCompare(String(a.date)); });
    return out.slice(0, n || 3);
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

  /** 22.5 -> "22.5", 20 -> "20", 0 / null -> "" (never "0 kg"). */
  function kg(n) { return n == null || n === "" || Number(n) === 0 || isNaN(Number(n)) ? "" : String(Math.round(Number(n) * 100) / 100); }

  /** "6 /side · 22.5 kg"; an RPE-only set reads "8 · RPE 7". */
  function repsKg(reps, load, side, rpe) {
    var a = (reps != null && reps !== "" ? reps : "") + (side ? " /side" : "");
    var k = kg(load);
    return k ? a + " · " + k + " kg" : a + (rpe != null ? " · RPE " + rpe : "");
  }

  /** last_numbers row -> "6 @ 20 kg" */
  function lastLine(row) {
    if (!row || (!row.reps && !row.kg)) return "";
    return (row.reps || "") + (kg(row.kg) ? " @ " + kg(row.kg) + " kg" : "");
  }

  /** kg lifted -> {value:"1.9k", unit:"kg"}; under a tonne the plain number. */
  function volume(kgTotal) {
    var n = Number(kgTotal) || 0;
    return n >= 1000 ? { value: (Math.round(n / 100) / 10).toString() + "k", unit: "kg" } : { value: String(Math.round(n)), unit: "kg" };
  }

  /** "2026-12-18" -> "Fri" */
  function weekday(iso) { var p = prettyDay(iso); return p ? p.split(" ")[0] : ""; }

  /** kg with one decimal: 89.9; null -> "—" */
  function weight(n) { return n == null || n === "" || isNaN(Number(n)) ? "\u2014" : Number(n).toFixed(1); }

  /** bytes -> "4.2 MB" */
  function megabytes(bytes) { return (Math.round((Number(bytes) || 0) / 104857.6) / 10).toFixed(1) + " MB"; }

  return { weekday: weekday, weight: weight, megabytes: megabytes, volume: volume, kg: kg, repsKg: repsKg, lastLine: lastLine, prettyDay: prettyDay, shortDay: shortDay, weekRange: weekRange, pace: pace, clock: clock, isStrength: isStrength, typeClass: typeClass, isDone: isDone,
           weekDays: weekDays, weekRows: weekRows, nextSession: nextSession, nextStrength: nextStrength, timeOfDay: timeOfDay, minutes: minutes, lastStrength: lastStrength, setSummary: setSummary };
});
