/* #2107 phone Gym: pure section logic (no DOM). Shared by gym.js and the node tests. */
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MGymSession = api;
})(typeof window !== "undefined" ? window : this, function () {
  "use strict";

  var BADGES = {
    warmup: { text: "WARM-UP", bg: "#e3f6dc", fg: "#2d5e10" },
    straight: { text: "STRAIGHT SETS", bg: "#0b1530", fg: "#e4ff52" },
    superset: { text: "SUPERSET", bg: "#ece8fb", fg: "#4b2a9a" },
    interval: { text: "INTERVAL", bg: "#fde4e4", fg: "#8a1c1c" },
    emom: { text: "EMOM", bg: "#fff1d6", fg: "#7a4a00" },
    circuit: { text: "CIRCUIT", bg: "#fff1d6", fg: "#7a4a00" },
    cooldown: { text: "COOL-DOWN", bg: "#dff0ff", fg: "#0f4c81" }
  };

  /** Runner kind for one section: warmup/cooldown are checklists, the rest follow section_format. */
  function kindOf(title, format) {
    var t = String(title || "").toLowerCase();
    var f = String(format || "straight").toLowerCase();
    if (f === "straight" || f === "hold") {
      if (/warm/.test(t)) return "warmup";
      if (/cool/.test(t)) return "cooldown";
    }
    return f === "hold" ? "straight" : f;
  }

  function plannedSets(ex) {
    if (Array.isArray(ex.sets) && ex.sets.length) {
      return ex.sets.map(function (s) {
        return { kg: s.kg || 0, reps: s.reps || 0, time_s: s.time_s, side: s.side };
      });
    }
    var n = Number(ex.sets) || 3;
    var out = [];
    for (var i = 0; i < n; i++) out.push({ kg: ex.load || ex.kg || 0, reps: ex.reps || 8 });
    return out;
  }

  /** Group the flat exercise list into sections (order kept) with a runner kind each. */
  function buildSections(session) {
    var exercises = (session && session.exercises) || [];
    var sections = [];
    var map = {};
    exercises.forEach(function (ex, idx) {
      var sid = ex.section_id != null ? String(ex.section_id) : (ex.section_title ? String(ex.section_title) : "1");
      var cur = map[sid];
      if (!cur) {
        var title = ex.section_title || ex.block || ("Section " + (sections.length + 1));
        var fmt = ex.section_format || "straight";
        cur = { id: sid, title: title, format: fmt, kind: kindOf(title, fmt), items: [], rounds: null, restS: null };
        map[sid] = cur;
        sections.push(cur);
      }
      cur.items.push({ ex: ex, index: idx });
    });
    sections.forEach(function (sec) {
      var first = sec.items[0].ex;
      if (sec.kind === "superset") sec.rounds = Number(first.section_rounds) || 3;
      else if (sec.kind === "interval") sec.rounds = (first.interval && first.interval.intervals) || Number(first.section_rounds) || 6;
      else if (sec.kind === "emom") sec.rounds = (first.emom && first.emom.minutes) || Number(first.section_rounds) || 8;
      else if (sec.kind === "circuit") sec.rounds = Number(first.section_rounds) || 3;
      sec.restS = first.rest_after_seconds != null ? Number(first.rest_after_seconds) : (sec.kind === "straight" || sec.kind === "superset" ? 90 : 0);
    });
    return sections;
  }

  /** Which item (position in sec.items) owns round r of a timed section. */
  function ownerOf(sec, r) {
    var n = sec.items.length;
    if (sec.kind === "emom") {
      var rule = (sec.items[0].ex.emom && sec.items[0].ex.emom.minute_rule) || "every";
      if (n > 1 && rule !== "every") return (r % 2) % n;
    }
    return r % n;
  }

  /** Sets logged for item `pos`: interval/emom share the rounds out, superset/circuit do every round. */
  function setCount(sec, pos) {
    if (sec.kind === "superset" || sec.kind === "circuit") return sec.rounds || 1;
    if (sec.kind === "interval" || sec.kind === "emom") {
      var c = 0;
      for (var r = 0; r < sec.rounds; r++) if (ownerOf(sec, r) === pos) c++;
      return c;
    }
    return plannedSets(sec.items[pos].ex).length;
  }

  function resultKey(exIndex, setIdx) { return "e" + exIndex + ":" + setIdx; }

  /** m:ss, or h:mm:ss from an hour. */
  function clock(totalSeconds) {
    var s = Math.max(0, Math.round(totalSeconds || 0));
    var h = Math.floor(s / 3600);
    var m = Math.floor((s % 3600) / 60);
    var r = s % 60;
    var rr = (r < 10 ? "0" : "") + r;
    return h ? h + ":" + (m < 10 ? "0" : "") + m + ":" + rr : m + ":" + rr;
  }

  /** Section state line: [{name, state: done|now|todo}] */
  function stateLine(sections, current) {
    return sections.map(function (s, i) {
      return { name: s.title, state: i < current ? "done" : i === current ? "now" : "todo" };
    });
  }

  function isSectionDone(sec, results) {
    return sec.items.every(function (it, pos) {
      var n = setCount(sec, pos);
      for (var i = 0; i < n; i++) if (!results[resultKey(it.index, i)]) return false;
      return true;
    });
  }

  /** A tick: store what was done, with a timestamp. */
  function recordSet(results, exIndex, setIdx, vals, now) {
    var rec = { done_at: new Date(now == null ? Date.now() : now).toISOString() };
    if (vals.reps != null) { rec.done_reps = Number(vals.reps) || 0; rec.reps = rec.done_reps; }
    if (vals.kg != null) { rec.done_kg = Number(vals.kg) || 0; rec.kg = rec.done_kg; }
    if (vals.time_s != null) { rec.done_time_s = Number(vals.time_s) || 0; }
    results[resultKey(exIndex, setIdx)] = rec;
    return rec;
  }

  /** The session JSON as logged: every ticked set carries done_reps / done_kg / done_at. */
  function loggedExercises(session, results) {
    var exercises = JSON.parse(JSON.stringify((session && session.exercises) || []));
    var secs = buildSections({ exercises: exercises });
    var counts = {};
    secs.forEach(function (sec) {
      sec.items.forEach(function (it, pos) { counts[it.index] = setCount(sec, pos); });
    });
    exercises.forEach(function (ex, idx) {
      var base = plannedSets(ex);
      var n = counts[idx] != null ? counts[idx] : base.length;
      var out = [];
      for (var i = 0; i < n; i++) {
        var plan = base[i] || base[base.length - 1] || { kg: 0, reps: 0 };
        var r = results[resultKey(idx, i)];
        var set = {};
        ["kg", "reps", "time_s", "side"].forEach(function (k) { if (plan[k] != null && plan[k] !== 0) set[k] = plan[k]; });
        if (r) {
          if (r.done_reps != null) { set.done_reps = r.done_reps; set.reps = r.done_reps; }
          if (r.done_kg != null) { set.done_kg = r.done_kg; set.kg = r.done_kg; }
          if (r.done_time_s != null) set.done_time_s = r.done_time_s;
          set.done_at = r.done_at;
        }
        if (set.reps == null && set.time_s == null) set.reps = plan.reps || 0;
        out.push(set);
      }
      ex.sets = out;
    });
    return exercises;
  }

  return {
    BADGES: BADGES,
    kindOf: kindOf,
    plannedSets: plannedSets,
    buildSections: buildSections,
    ownerOf: ownerOf,
    setCount: setCount,
    resultKey: resultKey,
    clock: clock,
    stateLine: stateLine,
    isSectionDone: isSectionDone,
    recordSet: recordSet,
    loggedExercises: loggedExercises
  };
});
