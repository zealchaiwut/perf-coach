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
        return { kg: s.kg || 0, reps: s.reps || 0, time_s: s.time_s, side: s.side, rpe: s.rpe, hint: s.hint };
      });
    }
    var n = Number(ex.sets) || 3;
    var out = [];
    for (var i = 0; i < n; i++) out.push({ kg: ex.load || ex.kg || 0, reps: ex.reps || 8 });
    return out;
  }

  var V2_FORMAT = { warmup: "straight", cooldown: "straight", run_main: "straight", straight: "straight",
    superset: "superset", circuit: "circuit", interval: "interval", emom: "emom" };
  var V2_TITLE = { warmup: "Warm-up", cooldown: "Cool-down", run_main: "Main", straight: "Straight sets",
    superset: "Superset", circuit: "Circuit", interval: "Interval", emom: "EMOM" };

  /** #2363: session_v2.sections[].exercises[] -> the flat exercise list the player runs (and mobile_sync accepts). */
  function fromSessionV2(v2) {
    var out = [];
    var supersets = 0;
    ((v2 && v2.sections) || []).forEach(function (sec, si) {
      if (!sec) return;
      var type = V2_FORMAT[sec.type] ? sec.type : "straight";
      var fmt = V2_FORMAT[type];
      var p = sec.params || {};
      var exs = (sec.exercises || []).filter(function (e) { return e && e.name; });
      var title = sec.name || V2_TITLE[type];
      var maxSets = exs.reduce(function (a, e) { return Math.max(a, (e.sets || []).length); }, 0);
      var letter = type === "superset" ? String.fromCharCode(65 + supersets++) : "";
      exs.forEach(function (e, ei) {
        var ex = {
          name: e.name, section_id: si + 1, section_title: title, section_format: fmt, section_kind: type,
          v2_section: si, v2_ex: ei,
          sets: (e.sets || []).map(function (s) {
            var o = {};
            ["reps", "kg", "time_s", "side", "rpe", "hint"].forEach(function (k) { if (s[k] != null) o[k] = s[k]; });
            return o;
          })
        };
        if (e.notes) ex.notes = e.notes;
        if (p.rest_s != null) ex.rest_after_seconds = Number(p.rest_s);
        if (type === "superset" || type === "circuit") ex.section_rounds = Number(p.rounds) || maxSets || 3;
        if (type === "superset") ex.pair_label = letter + (ei + 1);
        if (type === "interval") {
          ex.interval = { work_seconds: Number(p.work_s) || 40, rest_seconds: p.rest_s != null ? Number(p.rest_s) : 20,
            intervals: Number(p.rounds) || 6 };
          delete ex.rest_after_seconds;
        }
        if (type === "emom") {
          ex.emom = { minutes: Number(p.minutes) || Number(p.rounds) || 8,
            minute_rule: exs.length === 2 ? (ei === 0 ? "odd" : "even") : "every" };
          delete ex.rest_after_seconds;
        }
        out.push(ex);
      });
    });
    return out;
  }

  /** The exercise list for a session: the old `exercises` shape wins when present, else session_v2 (cached on the session). */
  function exercisesOf(session) {
    if (!session) return [];
    if (Array.isArray(session.exercises) && session.exercises.length) return session.exercises;
    var v2 = session.session_v2;
    if (v2 && Array.isArray(v2.sections)) { session.exercises = fromSessionV2(v2); return session.exercises; }
    return session.exercises || [];
  }

  /** Rough minutes for the Start step: server value when sent, else set work + rest. */
  function estimateMinutes(session) {
    var v2 = session && session.session_v2;
    var given = (session && session.duration_minutes) || (v2 && v2.duration_minutes);
    if (given) return Math.round(given);
    var secs = 0;
    buildSections(session).forEach(function (sec) {
      sec.items.forEach(function (it, pos) {
        plannedSets(it.ex).slice(0, setCount(sec, pos)).forEach(function (st) {
          secs += (st.time_s || (st.reps || 8) * 3) + (sec.kind === "warmup" || sec.kind === "cooldown" ? 15 : (sec.restS || 60));
        });
      });
    });
    return Math.max(1, Math.round(secs / 60));
  }

  /** Group the flat exercise list into sections (order kept) with a runner kind each. */
  function buildSections(session) {
    var exercises = exercisesOf(session);
    var sections = [];
    var map = {};
    exercises.forEach(function (ex, idx) {
      if (ex.skipped) return;  /* #2367: a skipped exercise leaves the walk; its index stays so results keep their keys */
      var sid = ex.section_id != null ? String(ex.section_id) : (ex.section_title ? String(ex.section_title) : "1");
      var cur = map[sid];
      if (!cur) {
        var title = ex.section_title || ex.block || ("Section " + (sections.length + 1));
        var fmt = ex.section_format || "straight";
        cur = { id: sid, title: title, format: fmt, kind: ex.section_kind && BADGES[ex.section_kind] ? ex.section_kind : kindOf(title, fmt), items: [], rounds: null, restS: null };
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

  /** #2367: the sets of a section in play order. Straight sets go exercise by exercise; a superset or circuit goes
   *  round by round, so A1 leads to A2 and only then the rest. */
  function walk(sec) {
    var out = [];
    var by = sec.kind === "superset" || sec.kind === "circuit";
    if (by) {
      for (var r = 0; r < (sec.rounds || 1); r++) {
        for (var p = 0; p < sec.items.length; p++) out.push({ pos: p, set: r, key: resultKey(sec.items[p].index, r) });
      }
    } else {
      sec.items.forEach(function (it, pos) {
        for (var i = 0; i < setCount(sec, pos); i++) out.push({ pos: pos, set: i, key: resultKey(it.index, i) });
      });
    }
    return out;
  }

  /** The set to log next, and the one after it (null when the section ends). */
  function cursor(sec, results) {
    var w = walk(sec);
    for (var i = 0; i < w.length; i++) {
      if (!results[w[i].key]) return { now: w[i], next: w[i + 1] || null, round: w[i].set, number: i + 1, total: w.length };
    }
    return null;
  }

  /** {done, total} sets of a section. */
  function progress(sec, results) {
    var w = walk(sec);
    return { done: w.filter(function (x) { return results[x.key]; }).length, total: w.length };
  }

  /** #2367: every change the user makes in a session is one entry in `edits`. The session is rebuilt from the
   *  planned one plus these entries, so a swap, an added set or a skip survives closing the app. */
  function applyEdits(base, edits) {
    var s = JSON.parse(JSON.stringify(base || {}));
    s.exercises = JSON.parse(JSON.stringify(exercisesOf(base)));
    (edits || []).forEach(function (e) {
      var ex = s.exercises[e.i];
      if (e.type === "swap" && ex) ex.name = e.to;
      else if (e.type === "skip" && ex) ex.skipped = true;
      else if (e.type === "add_set" && ex) {
        var sets = plannedSets(ex);
        ex.sets = sets.concat([JSON.parse(JSON.stringify(sets[sets.length - 1] || { reps: 8 }))]);
        if (ex.section_kind === "superset" || ex.section_kind === "circuit" || ex.section_format === "superset") {
          s.exercises.forEach(function (o) {
            if (o.section_id === ex.section_id) o.section_rounds = (Number(o.section_rounds) || 3) + 1;
          });
        }
      } else if (e.type === "add_exercise") {
        s.exercises.push({ name: e.name, section_id: "added", section_title: "Added", section_format: "straight", section_kind: "straight",
          sets: JSON.parse(JSON.stringify(e.sets || [{ reps: 8 }])) });
      }
    });
    return s;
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
    if (vals.kg != null && vals.kg !== "") { rec.done_kg = Number(vals.kg) || 0; rec.kg = rec.done_kg; }
    if (vals.time_s != null) { rec.done_time_s = Number(vals.time_s) || 0; }
    results[resultKey(exIndex, setIdx)] = rec;
    return rec;
  }

  /** The session JSON as logged: every ticked set carries done_reps / done_kg / done_at. */
  function loggedExercises(session, results) {
    var exercises = JSON.parse(JSON.stringify(exercisesOf(session)));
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
        ["kg", "reps", "time_s", "side", "rpe"].forEach(function (k) { if (plan[k] != null && plan[k] !== 0) set[k] = plan[k]; });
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
    return exercises.filter(function (ex) { return !ex.skipped; });
  }

  /** Display tally of kg x reps over the sets that were done (the server owns the stored volume; same rule as strength_detail.set_volume). */
  function volumeKg(exercises) {
    var t = 0;
    (exercises || []).forEach(function (ex) {
      (ex.sets || []).forEach(function (st) {
        if (st.done_at && st.type !== "warmup") t += (Number(st.done_kg != null ? st.done_kg : st.kg) || 0) * (Number(st.done_reps != null ? st.done_reps : st.reps) || 0);
      });
    });
    return Math.round(t);
  }

  /** Planned seconds of a checklist section (warm-up, cool-down). */
  function secondsOf(sec) {
    return sec.items.reduce(function (a, it) {
      return a + plannedSets(it.ex).reduce(function (b, st) { return b + (Number(st.time_s) || 0); }, 0);
    }, 0);
  }

  /** One result line per section for the finish screen. */
  function sectionResults(sections, results) {
    return sections.map(function (sec) {
      var p = progress(sec, results);
      var line = sec.kind === "warmup" || sec.kind === "cooldown" ? (p.done === p.total ? "done ✓" : p.done + " of " + p.total + " done")
        : sec.kind === "interval" || sec.kind === "emom" ? sec.rounds + (sec.kind === "emom" ? " min" : " rounds") + (p.done === p.total ? " ✓" : " · " + p.done + " of " + p.total)
        : sec.kind === "superset" || sec.kind === "circuit" ? sec.rounds + " rounds · " + p.done + " of " + p.total + " sets"
        : p.done + " of " + p.total + " sets";
      var plain = sec.kind === "warmup" || sec.kind === "cooldown";
      return { kind: sec.kind, title: plain ? sec.title : sec.items.map(function (x) { return x.ex.name; }).slice(0, 2).join(" · ") || sec.title, line: line,
        secs: plain ? secondsOf(sec) : 0, complete: p.done === p.total };
    });
  }

  return {
    volumeKg: volumeKg,
    secondsOf: secondsOf,
    sectionResults: sectionResults,
    walk: walk,
    cursor: cursor,
    progress: progress,
    applyEdits: applyEdits,
    BADGES: BADGES,
    kindOf: kindOf,
    plannedSets: plannedSets,
    buildSections: buildSections,
    fromSessionV2: fromSessionV2,
    exercisesOf: exercisesOf,
    estimateMinutes: estimateMinutes,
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
