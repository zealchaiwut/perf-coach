/* #2237 phone Gym: live session record, resume summary, clock-based timer recompute, wake lock. No DOM except in show(). */
(function (root, factory) {
  var api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MGymResume = api;
})(typeof window !== "undefined" ? window : this, function (root) {
  "use strict";

  var S = (typeof module === "object" && module.exports) ? require("./gym-session.js") : root.MGymSession;

  /** Where the session is: first section with an untouched set, plus round / exercise / set. */
  function positionOf(session, results) {
    var sections = S.buildSections(session);
    for (var si = 0; si < sections.length; si++) {
      var sec = sections[si];
      for (var r = 0; r < Math.max(sec.rounds || 1, 1); r++) {
        for (var p = 0; p < sec.items.length; p++) {
          var n = S.setCount(sec, p);
          var iterate = (sec.kind === "superset" || sec.kind === "circuit" || sec.kind === "interval" || sec.kind === "emom");
          if (iterate) {
            if (r >= n) continue;
            if (!results[S.resultKey(sec.items[p].index, r)]) return { section: si, round: r, exercise: p, set: r };
          } else if (r === 0) {
            for (var s = 0; s < n; s++) {
              if (!results[S.resultKey(sec.items[p].index, s)]) return { section: si, round: 0, exercise: p, set: s };
            }
          }
        }
      }
    }
    return { section: sections.length, round: 0, exercise: 0, set: 0, finished: true };
  }

  function sessionSource(session) {
    if (session && session.planned_id != null) return { kind: "planned", id: session.planned_id };
    if (session && session.template_id != null) return { kind: "template", id: session.template_id };
    if (session && session.id != null && !/^free/.test(String(session.id))) return { kind: "planned", id: session.id };
    return { kind: "free", id: null };
  }

  /** Fields written to the session_state record after every action. Anchors are timestamps, never countdowns. */
  function snapshot(state, session, now) {
    state.session_id = state.session_id != null ? state.session_id : session && session.id;
    state.source = sessionSource(session);
    state.sections = S.buildSections(session).map(function (s) {
      return { id: s.id, title: s.title, kind: s.kind, items: s.items.map(function (it) {
        return { index: it.index, name: it.ex.name, sets: S.setCount(s, s.items.indexOf(it)) };
      }) };
    });
    state.position = positionOf(session, state.results || {});
    state.saved_at = now;
    return state;
  }

  function setsDone(results) {
    return Object.keys(results || {}).filter(function (k) { return /^e\d+:\d+$/.test(k); }).length;
  }

  function totalSets(session) {
    return S.buildSections(session).reduce(function (a, sec) {
      return a + sec.items.reduce(function (b, it, pos) { return b + S.setCount(sec, pos); }, 0);
    }, 0);
  }

  /** Content of the resume sheet (board 17k). */
  function summary(state, session, now) {
    var pos = state.position || positionOf(session, state.results || {});
    var sections = S.buildSections(session);
    var sec = sections[pos.section];
    var where = sec ? sec.title : "Finish";
    if (sec && sec.items[pos.exercise]) {
      where += " · " + sec.items[pos.exercise].ex.name;
      if (sec.kind === "superset" || sec.kind === "circuit") where += " · round " + (pos.round + 1) + " of " + sec.rounds;
      else if (!/interval|emom/.test(sec.kind)) where += " · set " + (pos.set + 1);
    }
    var pausedAt = state.paused_at || state.saved_at || now;
    var end = state.paused_at || now;
    var F = (typeof module === "object" && module.exports) ? require("./format.js") : root.MFormat;
    var ex = sec && sec.items[pos.exercise];
    var head = sec ? sec.title : "Finish";
    if (sec && (sec.kind === "superset" || sec.kind === "circuit")) head += " · round " + (pos.round + 1) + " of " + sec.rounds;
    var m = sec && sec.title.match(/\b([A-Z])$/);
    return {
      total_sets: totalSets(session),
      paused_clock: F.timeOfDay(pausedAt),
      badge: sec ? (m ? m[1] : sec.title.charAt(0).toUpperCase()) : "✓",
      where_title: head,
      next_line: ex ? "next: " + (ex.ex.pair_label ? ex.ex.pair_label + " " : "") + ex.ex.name + (/interval|emom/.test(sec.kind) ? "" : " · set " + (pos.set + 1)) : "",
      name: session.name || "Strength",
      paused_for_s: Math.max(0, Math.round((now - pausedAt) / 1000)),
      elapsed_s: Math.max(0, Math.round((end - state.started_at - (state.pause_accum || 0)) / 1000)),
      sets_saved: setsDone(state.results),
      continue_at: where
    };
  }

  function TimerLib() {
    if (root.MTimer) return root.MTimer;
    var g = {};
    require("./timer.js");
    return globalThis.MTimer || g;
  }

  /** Timer after the app was away: remaining time is computed from the stored anchors and the clock. */
  function timerRemaining(timerState, steps, now) {
    var eng = new (TimerLib().Engine)(steps, timerState, function () { return now; });
    return { step: eng.i, remaining_ms: eng.stepRemaining(), elapsed_ms: eng.elapsed() };
  }

  function restRemainingMs(state, now) {
    return state.rest_until ? Math.max(0, state.rest_until - now) : 0;
  }

  /** Finish early = the normal finish output, for the sets that were done. */
  function finishEarlyPayload(state, session, now, tssEst) {
    var exercises = S.loggedExercises(session, state.results || {});
    return {
      session_id: session.id,
      name: session.name,
      date: session.date,
      template_key: session.template_key || session.pattern_name || session.name,
      exercises: exercises,
      session_rpe: state.session_rpe,
      notes: state.notes,
      duration_seconds: Math.round((now - state.started_at) / 1000),
      apply_to_future: state.apply_to_future,
      edit_log: state.edit_log,
      tss_est: tssEst
    };
  }

  /** Screen Wake Lock; falls back to a note. Re-acquired on visibilitychange. */
  function keepAwake(doc, nav, onNote) {
    var lock = null;
    var supported = !!(nav && nav.wakeLock && nav.wakeLock.request);
    function acquire() {
      if (!supported) return Promise.resolve(false);
      return nav.wakeLock.request("screen").then(function (l) { lock = l; return true; }, function () { onNote && onNote(true); return false; });
    }
    function onVis() { if (doc.visibilityState === "visible") acquire(); }
    if (!supported) onNote && onNote(true);
    else acquire();
    doc.addEventListener("visibilitychange", onVis);
    return { release: function () { doc.removeEventListener("visibilitychange", onVis); if (lock && lock.release) lock.release().catch(function () {}); lock = null; }, supported: supported };
  }

  return {
    positionOf: positionOf,
    sessionSource: sessionSource,
    snapshot: snapshot,
    summary: summary,
    timerRemaining: timerRemaining,
    restRemainingMs: restRemainingMs,
    finishEarlyPayload: finishEarlyPayload,
    keepAwake: keepAwake,
    setsDone: setsDone
  };
});
