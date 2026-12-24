/* Phone Gym tab (#2107): walks the session sections, writes ticks back as done_reps / done_kg / done_at. */
(function (global) {
  "use strict";

  var S = global.MGymSession;
  var ctx = { session: null, bundle: null, state: null, root: null, engine: null, clock: null };

  function sessionIdFromPath() {
    var m = location.pathname.match(/\/m\/gym\/([^/]+)/);
    /* /m/gym/start is the Android shortcut: no id, so the resume / next-session path runs. */
    return m && m[1] !== "start" ? decodeURIComponent(m[1]) : null;
  }

  function findSession(bundle, id) {
    var list = (bundle && bundle.sessions) || [];
    for (var i = 0; i < list.length; i++) if (String(list[i].id) === String(id)) return list[i];
    return null;
  }

  function sectionsOf(session) { return S.buildSections(session); }
  function plannedSets(ex) { return S.plannedSets(ex); }

  function emptyState(session) {
    return {
      session_id: session && session.id,
      started_at: Date.now(),
      position: { section: 0 },
      results: {},
      rpe: {},
      notes: "",
      session_rpe: null,
      edit_log: [],
      rest_until: null,
      rest_label: "",
      apply_to_future: true,
      screen: "play",
      timer: null,
      active: true
    };
  }

  function persist() {
    ctx.state.active = true;
    if (ctx.session && /^(tpl|free)-/.test(String(ctx.session.id))) ctx.state.session_def = ctx.session;
    if (global.MGymResume && ctx.session) MGymResume.snapshot(ctx.state, ctx.session, Date.now());
    return Promise.all([
      MStore.setSession(ctx.state),
      MStore.setMeta("session-active", true)
    ]);
  }

  function esc(v) {
    return global.AppCommon.escapeHtml(v == null ? "" : String(v));
  }

  function stopClocks() {
    if (ctx.clock) { clearInterval(ctx.clock); ctx.clock = null; }
    if (ctx.engine) { ctx.engine.pause(); ctx.engine.onTick = null; ctx.engine.onStep = null; ctx.engine = null; }
  }

  function currentSectionIndex(sections) {
    for (var i = 0; i < sections.length; i++) if (!S.isSectionDone(sections[i], ctx.state.results)) return i;
    return sections.length;
  }

  function currentRound(sec) {
    for (var r = 0; r < (sec.rounds || 1); r++) {
      for (var p = 0; p < sec.items.length; p++) {
        if (!ctx.state.results[S.resultKey(sec.items[p].index, r)]) return r;
      }
    }
    return sec.rounds || 1;
  }

  function elapsedText() {
    return S.clock((Date.now() - (ctx.state.started_at || Date.now()) - (ctx.state.pause_accum || 0)) / 1000);
  }

  /* ── header ─────────────────────────────────────────────────────────────── */
  function headHtml(sections, cur) {
    var sec = sections[cur];
    var title = sec ? sec.title : "Session done";
    if (sec && (sec.kind === "superset" || sec.kind === "circuit")) {
      title += " · round " + Math.min(currentRound(sec) + 1, sec.rounds) + " of " + sec.rounds;
    }
    var segs = sections.map(function (s, i) {
      return '<span class="mg-seg' + (i < cur ? " done" : i === cur ? " now" : "") + '"></span>';
    }).join("");
    var line = S.stateLine(sections, cur).map(function (x) {
      var label = esc(x.name) + (x.state === "done" ? " ✓" : "");
      return x.state === "now" ? "<b>" + label + "</b>" : label;
    }).join(" · ");
    return '<div class="mg-head"><div class="mg-kick"><a href="/m/week" class="mg-back" aria-label="Back">‹</a>' +
      '<span>Gym · ' + esc(ctx.session.name || "Strength") + ' · <span id="mg-elapsed">' + elapsedText() + '</span> elapsed</span>' +
      '<button type="button" id="mg-edit" class="mg-link">Edit</button></div>' +
      '<div class="mg-sp" id="mg-awake-note"' + (ctx.awakeNote ? "" : " hidden") + '>Keep the screen on during the session.</div>' +
      '<div class="mg-title">' + esc(title) + '</div><div class="mg-segs">' + segs + '</div>' +
      '<div class="mg-line">' + line + "</div></div>";
  }

  /* ── section runners ────────────────────────────────────────────────────── */
  function setVals(st) {
    return st.time_s && !st.reps ? { time_s: st.time_s, kg: st.kg || null } : { reps: st.reps, kg: st.kg || null };
  }

  function labelOf(it, pos) { return it.ex.pair_label || String(pos + 1); }

  function setRow(it, label, setIdx, plan, opts) {
    var key = S.resultKey(it.index, setIdx);
    var rec = ctx.state.results[key];
    var timed = plan.time_s && !plan.reps;
    var reps = rec && rec.done_reps != null ? rec.done_reps : plan.reps;
    var kg = rec && rec.done_kg != null ? rec.done_kg : plan.kg;
    if (!kg) kg = "";  /* never show 0 kg: an RPE-only set has a target, not a load */
    var target = !plan.kg && (plan.rpe != null || plan.hint) ?
      '<div class="mg-sp mg-target">' + (plan.rpe != null ? "RPE " + esc(plan.rpe) : "") + (plan.rpe != null && plan.hint ? " · " : "") + esc(plan.hint || "") + "</div>" : "";
    var repsField = timed ?
      '<input class="mg-in mg-mono" inputmode="numeric" data-f="time_s" value="' + esc(rec && rec.done_time_s != null ? rec.done_time_s : plan.time_s) + '"><span class="mg-sp">s' + side + "</span>" :
      '<input class="mg-in mg-mono" inputmode="numeric" data-f="reps" value="' + esc(reps) + '"><span class="mg-sp">reps' + side + "</span>";
    var side = plan.side === "each" || it.ex.side === "each" ? " /side" : "";
    var tick = '<button type="button" class="mg-tick' + (rec ? " on" : "") + '" data-tick="' + it.index + ":" + setIdx +
      '" aria-label="Tick set">✓</button>';
    return '<div class="mg-ex' + (opts && opts.now ? " now" : "") + '" data-key="' + key + '"><span class="mg-lab">' + esc(label) + "</span><div>" +
      '<div class="mg-en">' + esc(it.ex.name) + (opts && opts.setLabel ? ' <span class="mg-sp">' + opts.setLabel + "</span>" : "") + "</div>" +
      target + '<div class="mg-fields">' + repsField +
      '<input class="mg-in mg-mono" inputmode="decimal" data-f="kg" value="' + esc(kg) + '"' + (kg === "" && plan.hint ? ' placeholder="kg"' : "") + '><span class="mg-sp">kg</span>' + tick + "</div></div></div>";
  }

  function straightHtml(sec) {
    var html = "";
    sec.items.forEach(function (it, pos) {
      var sets = plannedSets(it.ex);
      var next = -1;
      sets.forEach(function (_, i) { if (next < 0 && !ctx.state.results[S.resultKey(it.index, i)]) next = i; });
      sets.forEach(function (st, i) {
        html += '<div class="mg-card' + (i === next ? " now" : "") + '">' +
          setRow(it, labelOf(it, pos), i, st, { setLabel: "set " + (i + 1) + " of " + sets.length, now: i === next }) + "</div>";
      });
    });
    return html;
  }

  function supersetHtml(sec) {
    var r = Math.min(currentRound(sec), sec.rounds - 1);
    var firstOpen = -1;
    sec.items.forEach(function (it, pos) {
      if (firstOpen < 0 && !ctx.state.results[S.resultKey(it.index, r)]) firstOpen = pos;
    });
    return sec.items.map(function (it, pos) {
      var sets = plannedSets(it.ex);
      var plan = sets[r] || sets[sets.length - 1] || { kg: 0, reps: 0 };
      return '<div class="mg-card' + (pos === firstOpen ? " now" : "") + '">' + setRow(it, labelOf(it, pos), r, plan, { now: pos === firstOpen }) + "</div>";
    }).join("");
  }

  function checklistHtml(sec) {
    return '<div class="mg-card">' + sec.items.map(function (it, pos) {
      var sets = plannedSets(it.ex);
      var done = sets.every(function (_, i) { return ctx.state.results[S.resultKey(it.index, i)]; });
      var first = sets[0] || {};
      var chip = sets.length + " × " + (first.reps || (first.time_s ? first.time_s + " s" : 0)) + (first.side === "each" ? " /side" : "");
      return '<div class="mg-check"><span class="mg-lab">' + (pos + 1) + '</span><span class="mg-en">' + esc(it.ex.name) +
        '</span><span class="mg-chip">' + chip + '</span><button type="button" class="mg-tick' + (done ? " on" : "") +
        '" data-check="' + pos + '" aria-label="Tick exercise">✓</button></div>';
    }).join("") + "</div>";
  }

  function clockHtml(sec) {
    var items = sec.items.map(function (it, pos) {
      return '<div class="mg-check"><span class="mg-lab">' + esc(it.ex.pair_label || pos + 1) + '</span><span class="mg-en">' +
        esc(it.ex.name) + "</span></div>";
    }).join("");
    return '<div class="mg-clock" id="mg-clock"><span class="mg-rlbl" id="mg-clock-lbl"></span><span class="mg-big mg-mono" id="mg-clock-t">0:00</span>' +
      '<span class="mg-clock-btns"><button type="button" class="mg-btn" id="mg-clock-pause">Pause</button></span></div>' +
      '<div class="mg-card">' + items + "</div>";
  }

  function circuitHtml(sec) {
    var r = Math.min(currentRound(sec), sec.rounds - 1);
    var rows = sec.items.map(function (it, pos) {
      return '<div class="mg-check"><span class="mg-lab">' + (pos + 1) + '</span><span class="mg-en">' + esc(it.ex.name) + "</span></div>";
    }).join("");
    return '<div class="mg-card"><div class="mg-sp">Round ' + (r + 1) + " of " + sec.rounds + "</div>" + rows +
      '<button type="button" class="mg-btn mg-btnp" id="mg-round-done">Round done</button></div>';
  }

  function restHtml() {
    if (!ctx.state.rest_until || Date.now() >= ctx.state.rest_until) return "";
    var left = Math.ceil((ctx.state.rest_until - Date.now()) / 1000);
    return '<div class="mg-rest"><span class="mg-rcol"><span class="mg-rlbl">' + esc(ctx.state.rest_label || "REST") +
      '</span><span class="mg-big mg-mono" id="mg-rest-t">' + S.clock(left) + '</span></span>' +
      '<span class="mg-rbtns"><button type="button" class="mg-btn mg-btng" id="mg-rest-plus">+15 s</button>' +
      '<button type="button" class="mg-btn mg-btng" id="mg-rest-skip">Skip</button></span></div>';
  }

  function nextHtml(sections, cur) {
    var sec = sections[cur + 1];
    if (!sec) return "";
    var b = S.BADGES[sec.kind] || S.BADGES.straight;
    var rows = sec.items.map(function (it, pos) {
      var sets = plannedSets(it.ex);
      var f = sets[0] || {};
      var tot = sec.kind === "interval" ? ((it.ex.interval && it.ex.interval.work_seconds) || 40) + " s" :
        sets.length + " × " + (f.reps || (f.time_s ? f.time_s + " s" : "")) + (f.kg ? " @ " + f.kg + " kg" : "");
      return '<div class="mg-ex mg-ex--next"><span class="mg-lab">' + esc(it.ex.pair_label || pos + 1) + '</span><div class="mg-en">' +
        esc(it.ex.name) + '</div><span class="mg-tot">' + tot + "</span></div>";
    }).join("");
    var meta = sec.rounds && sec.kind !== "emom" ? sec.rounds + " rounds" : sec.kind === "emom" ? sec.rounds + " min" : "";
    return '<span class="mg-lbl">Next</span><div class="mg-sec"><div class="mg-sech"><span class="mg-sect"><span class="mg-badge" style="background:' +
      b.bg + ";color:" + b.fg + '">' + b.text + '</span><span class="mg-sn">' + esc(sec.title) + '</span></span><span class="mg-sp">' +
      meta + "</span></div>" + rows + "</div>";
  }

  /* ── paint ──────────────────────────────────────────────────────────────── */
  function paintPlay() {
    stopClocks();
    var sections = sectionsOf(ctx.session);
    var cur = currentSectionIndex(sections);
    if (cur >= sections.length) return renderFinish();
    var sec = sections[cur];
    var body;
    if (sec.kind === "superset") body = supersetHtml(sec);
    else if (sec.kind === "warmup" || sec.kind === "cooldown") body = checklistHtml(sec);
    else if (sec.kind === "interval" || sec.kind === "emom") body = clockHtml(sec);
    else if (sec.kind === "circuit") body = circuitHtml(sec);
    else body = straightHtml(sec);
    ctx.root.innerHTML = '<div class="mg">' + headHtml(sections, cur) + '<div class="mg-body">' + body + restHtml() + nextHtml(sections, cur) + "</div></div>";
    bindCommon(sections, cur);
    if (sec.kind === "interval" || sec.kind === "emom") startClock(sec);
    startRestTick();
  }

  function bindCommon(sections, cur) {
    var sec = sections[cur];
    document.getElementById("mg-edit").addEventListener("click", function () { openSwap(null); });
    ctx.root.querySelectorAll("[data-tick]").forEach(function (b) {
      b.addEventListener("click", function () {
        var parts = b.getAttribute("data-tick").split(":");
        var exIndex = Number(parts[0]);
        var setIdx = Number(parts[1]);
        var key = S.resultKey(exIndex, setIdx);
        if (ctx.state.results[key]) {
          delete ctx.state.results[key];
          return persist().then(paintPlay);
        }
        var row = b.closest(".mg-ex");
        var vals = { kg: row.querySelector('[data-f="kg"]').value };
        var repsEl = row.querySelector('[data-f="reps"]');
        var timeEl = row.querySelector('[data-f="time_s"]');
        if (repsEl) vals.reps = repsEl.value;
        if (timeEl) vals.time_s = timeEl.value;
        S.recordSet(ctx.state.results, exIndex, setIdx, vals);
        startRestAfter(sec, exIndex, setIdx);
        persist().then(paintPlay);
      });
    });
    ctx.root.querySelectorAll("[data-check]").forEach(function (b) {
      b.addEventListener("click", function () {
        var it = sec.items[Number(b.getAttribute("data-check"))];
        var sets = plannedSets(it.ex);
        var on = b.classList.contains("on");
        sets.forEach(function (st, i) {
          var key = S.resultKey(it.index, i);
          if (on) delete ctx.state.results[key];
          else S.recordSet(ctx.state.results, it.index, i, setVals(st));
        });
        persist().then(paintPlay);
      });
    });
    var rd = document.getElementById("mg-round-done");
    if (rd) rd.addEventListener("click", function () {
      var r = Math.min(currentRound(sec), sec.rounds - 1);
      sec.items.forEach(function (it) {
        var st = plannedSets(it.ex)[r] || plannedSets(it.ex)[0] || {};
        S.recordSet(ctx.state.results, it.index, r, setVals(st));
      });
      ctx.state.rest_until = Date.now() + (sec.restS || 60) * 1000;
      ctx.state.rest_label = "REST AFTER ROUND";
      persist().then(paintPlay);
    });
    var plus = document.getElementById("mg-rest-plus");
    if (plus) plus.addEventListener("click", function () { ctx.state.rest_until += 15000; persist().then(paintPlay); });
    var skip = document.getElementById("mg-rest-skip");
    if (skip) skip.addEventListener("click", function () { ctx.state.rest_until = null; persist().then(paintPlay); });
  }

  /** Rest timer starts on tick: after each straight set, after the last tick of a superset round. */
  function startRestAfter(sec, exIndex, setIdx) {
    var secs = Number(sec.restS) || 0;
    if (!secs) return;
    if (sec.kind === "superset") {
      var done = sec.items.every(function (it) { return ctx.state.results[S.resultKey(it.index, setIdx)]; });
      if (!done) return;
      if (setIdx >= sec.rounds - 1) return;
      ctx.state.rest_label = "REST AFTER ROUND";
    } else if (sec.kind === "straight") {
      var it = sec.items.filter(function (x) { return x.index === exIndex; })[0];
      if (it && setIdx >= plannedSets(it.ex).length - 1 && S.isSectionDone(sec, ctx.state.results)) return;
      ctx.state.rest_label = "REST";
    } else return;
    ctx.state.rest_until = Date.now() + secs * 1000;
  }

  function startRestTick() {
    if (!ctx.state.rest_until || Date.now() >= ctx.state.rest_until) { ctx.state.rest_until = null; return; }
    ctx.clock = setInterval(function () {
      var el = document.getElementById("mg-rest-t");
      var left = Math.ceil((ctx.state.rest_until - Date.now()) / 1000);
      if (left <= 0) {
        ctx.state.rest_until = null;
        if (global.navigator && navigator.vibrate) navigator.vibrate(60);
        persist().then(paintPlay);
        return;
      }
      if (el) el.textContent = S.clock(left);
      var e2 = document.getElementById("mg-elapsed");
      if (e2) e2.textContent = elapsedText();
    }, 250);
  }

  /** Interval (work / rest) and EMOM clocks: sound or vibration at each switch, work steps write done_* when they end. */
  function startClock(sec) {
    var first = sec.items[0].ex;
    var work = (first.interval && first.interval.work_seconds) || 40;
    var rest = (first.interval && first.interval.rest_seconds) || 20;
    var steps;
    if (sec.kind === "interval") {
      var exs = sec.items.map(function (it) { return it.ex; });
      steps = MTimer.intervalSteps(exs, sec.rounds, work, rest);
      steps.forEach(function (st, i) { st.round = Math.floor(i / 2); });
    } else {
      steps = MTimer.emomSteps(sec.items.map(function (it) { return it.ex; }), sec.rounds);
      steps.forEach(function (st, i) { st.round = i; });
    }
    var eng = new MTimer.Engine(steps, ctx.state.timer && ctx.state.timer.section === sec.id ? ctx.state.timer : null);
    ctx.engine = eng;
    var logged = {};
    function logRound(r) {
      if (logged[r]) return;
      logged[r] = true;
      var pos = S.ownerOf(sec, r);
      var it = sec.items[pos];
      var k = 0;
      for (var q = 0; q < r; q++) if (S.ownerOf(sec, q) === pos) k++;
      var key = S.resultKey(it.index, k);
      if (ctx.state.results[key]) return;
      S.recordSet(ctx.state.results, it.index, k, { time_s: sec.kind === "interval" ? work : 60 });
    }
    function save() { ctx.state.timer = Object.assign({ section: sec.id }, eng.toJSON()); return persist(); }
    function paint() {
      var step = steps[eng.i] || steps[steps.length - 1];
      var t = document.getElementById("mg-clock-t");
      var lbl = document.getElementById("mg-clock-lbl");
      if (!t) return;
      t.textContent = S.clock(Math.ceil(eng.stepRemaining() / 1000));
      var n = sec.kind === "interval" ? "round " + (step.round + 1) + " of " + sec.rounds : "minute " + (step.round + 1) + " of " + sec.rounds;
      lbl.textContent = (sec.kind === "interval" ? (step.kind === "work" ? "WORK" : "REST") + " · " : "EMOM · ") + n;
      document.getElementById("mg-clock").className = "mg-clock mg-clock--" + step.kind;
      var e2 = document.getElementById("mg-elapsed");
      if (e2) e2.textContent = elapsedText();
    }
    eng.onTick = function (rem, step, i) {
      paint();
      if (i === steps.length - 1 && rem <= 0 && !logged.finished) {
        logged.finished = true;
        logRound(step.round);
        eng.pause();
        ctx.state.timer = null;
        persist().then(paintPlay);
      }
    };
    eng.onStep = function (step, i) {
      var prev = steps[i - 1];
      if (prev && (sec.kind === "emom" || prev.kind === "work")) logRound(prev.round);
      if (sec.kind === "interval" && step.kind === "work" || sec.kind === "emom") {
        if (global.navigator && navigator.vibrate) navigator.vibrate(120);
      }
      save();
    };
    document.getElementById("mg-clock-pause").addEventListener("click", function () {
      if (eng.pausedAt) { eng.resume(); this.textContent = "Pause"; } else { eng.pause(); this.textContent = "Resume"; }
      save();
    });
    eng.start();
    paint();
  }

  function renderFinish() {
    ctx.state.screen = "finish";
    var exercises = S.loggedExercises(ctx.session, ctx.state.results);
    var est = { tss: ctx.session.estimated_tss };  // server planned estimate; the server computes the logged TSS on sync
    var doneSets = Object.keys(ctx.state.results).filter(function (k) { return /^e\d+:\d+$/.test(k); }).length;
    var planned = exercises.reduce(function (a, e) { return a + e.sets.length; }, 0);
    var mins = Math.round((Date.now() - ctx.state.started_at) / 60000);
    var html = '<div class="m-kicker">SESSION DONE</div><h1>' + (ctx.session.name || "Strength") + "</h1>" +
      '<div class="m-finish-tiles"><div><span>Time</span><b class="m-mono">' + mins +
      ' min</b></div><div><span>Sets</span><b class="m-mono">' + doneSets + "/" + planned +
      '</b></div><div><span>TSS est.</span><b class="m-mono">' + (est.tss != null ? est.tss : "—") + "</b></div></div>" +
      '<span class="m-kicker m-kicker--grey">HOW HARD WAS IT? (RPE 1–10)</span><div class="m-rpe">' + [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (n) {
        return '<button type="button" data-srpe="' + n + '"' + (ctx.state.session_rpe === n ? ' class="on"' : "") + ">" + n + "</button>";
      }).join("") + "</div>" +
      '<div class="m-card"><span class="m-kicker m-kicker--grey">CHANGED FROM THE PLAN</span>' +
      (ctx.state.edit_log.length ? ctx.state.edit_log.map(function (e) {
        return "<div>" + (e.type === "swap" ? (e.from + " → <b>" + e.to + "</b>") : e.type + " " + (e.exercise || "")) + "</div>";
      }).join("") : "<div class=\"m-muted\">No changes.</div>") +
      '<label class="m-check"><input type="checkbox" id="m-future" ' + (ctx.state.apply_to_future ? "checked" : "") +
      "> Use these in future sessions</label></div>" +
      '<div class="m-sync-bar" id="m-sync-line" hidden>Waiting to sync · <button type="button" id="m-sync-now">Sync now</button></div>' +
      (doneSets ? "" : '<div class="m-muted" id="m-empty-why">Tick at least one set to save this session.</div>') +
      '<button type="button" class="m-primary" id="m-done"' + (doneSets ? "" : " disabled") + ">Done</button>" +
      '<button type="button" class="mg-btn" id="m-discard">Discard</button>';
    ctx.root.innerHTML = html;
    ctx.root.querySelectorAll("[data-srpe]").forEach(function (b) {
      b.addEventListener("click", function () {
        ctx.state.session_rpe = Number(b.getAttribute("data-srpe"));
        persist().then(renderFinish);
      });
    });
    MStore.listOutbox().then(function (ops) {
      var line = document.getElementById("m-sync-line");
      if (line && ops && ops.length) line.hidden = false;
    }, function () {});
    document.getElementById("m-discard").addEventListener("click", function () {
      Promise.all([MStore.clearSession(), MStore.setMeta("session-active", false)]).then(function () { location.href = "/m/today"; });
    });
    document.getElementById("m-future").addEventListener("change", function (e) {
      ctx.state.apply_to_future = e.target.checked;
      persist();
    });
    function queue() {
      var op = MStore.newOp("session_log", {
        session_id: ctx.session.id,
        name: ctx.session.name,
        date: ctx.session.date,
        planned_date: ctx.session.date,
        template_key: ctx.session.template_key || ctx.session.pattern_name || ctx.session.name,
        exercises: exercises,
        session_rpe: ctx.state.session_rpe,
        notes: ctx.state.notes,
        duration_seconds: Math.round((Date.now() - ctx.state.started_at) / 1000),
        apply_to_future: ctx.state.apply_to_future,
        edit_log: ctx.state.edit_log,
        tss_est: est.tss
      }, ctx.session.version_id);
      ctx.state.active = false;
      return Promise.all([
        MSync.enqueue(op),
        MStore.setSession(ctx.state),
        MStore.setMeta("session-active", false)
      ]);
    }
    document.getElementById("m-sync-now").addEventListener("click", function () {
      MSync.flush();
    });
    document.getElementById("m-done").addEventListener("click", function () {
      if (!doneSets) return;
      queue().then(function () { location.href = "/m/today"; });
    });
  }

  function openSwap(ex) {
    if (!global.MGymSwap) return;
    MGymSwap.open(ctx.session, ctx.state, ctx.bundle, ex && ex.name, function (choice) {
      if (!choice || !choice.to) return;
      if (ex) {
        ctx.state.edit_log.push({
          type: "swap",
          from: ex.name,
          to: choice.to,
          exercise_key: (ex.name || "").toLowerCase(),
          exercise: ex.name
        });
        if (!choice.keep && choice.last_numbers) {
          ex.sets = plannedSets(ex).map(function (st) {
            return { kg: choice.last_numbers.kg != null ? choice.last_numbers.kg : st.kg, reps: choice.last_numbers.reps || st.reps };
          });
        }
        ex.name = choice.to;
      }
      persist().then(function () {
        if (ctx.state.screen === "finish") renderFinish();
        else paintPlay();
      });
    });
  }

  function savedSession(bundle, saved) {
    return findSession(bundle, saved.session_id) || saved.session_def || null;
  }

  function todayIso() {
    return (window.AppCommon && window.AppCommon.todayISO) ? window.AppCommon.todayISO() : new Date().toISOString().slice(0, 10);
  }

  function mount() {
    ctx.root = document.getElementById("m-main");
    var id = sessionIdFromPath();
    /* Reading only: opening and leaving Gym writes nothing. */
    Promise.all([MStore.getSession(), MStore.getBundle()]).then(function (r) {
      var saved = r[0], row = r[1];
      ctx.bundle = (row && row.payload) || { sessions: [] };
      var open = saved && saved.active !== false && saved.screen !== "finish_saved" ? saved : null;
      if (open) {
        ctx.session = savedSession(ctx.bundle, open);
        if (ctx.session) {
          ctx.state = open;
          ctx.state.results = ctx.state.results || {};
          showPick(null);
          return showResume(true);
        }
      }
      return showPick(id);
    });
  }

  /* ── pick (board 17e): nothing is written to the phone until a Start ───── */
  function sessionLine(sess) {
    var secs = sectionsOf(sess);
    var parts = secs.map(function (sec) { return sec.title + ((sec.kind === "superset" || sec.kind === "circuit") && sec.rounds ? " × " + sec.rounds : ""); });
    return parts.join(" · ") + (parts.length ? " · " : "") + "~" + S.estimateMinutes(sess) + " min";
  }

  function showPick(id) {
    var b = ctx.bundle || {};
    var today = todayIso();
    var planned = (id && findSession(b, id)) || MFormat.nextStrength(b, today);
    var tpls = ((b.gym && b.gym.templates) || b.templates || []).filter(function (t) { return sectionsOf(t).length; });
    var last = MFormat.lastStrength(b, 3);
    var html = '<div class="m-row"><span class="m-sub">works offline · keeps the screen on</span><span class="mp-ready">Offline ready ✓</span></div>';
    if (planned && sectionsOf(planned).length) {
      html += '<div class="m-card mp-card mp-planned"><div class="m-row"><span class="m-kicker">PLANNED</span><span class="m-muted">' +
        esc(MFormat.prettyDay(planned.date || planned.planned_date)) + (planned.status === "draft" ? " · draft" : "") + '</span></div>' +
        "<b class=\"mp-name\">" + esc(planned.name || "Strength") + '</b><span class="m-muted">' + esc(sessionLine(planned)) + "</span>" +
        '<button type="button" class="m-primary" id="mp-start-planned">▶ Start</button></div>';
    } else if (planned) {
      html += '<div class="m-card mp-card"><b class="mp-name">' + esc(planned.name || "Strength") + '</b><span class="m-muted">This session has no exercises yet. <a href="/v2/training/plan">Add them in the web editor</a>.</span></div>';
    }
    if (tpls.length) {
      html += '<div class="m-card mp-card"><span class="m-kicker m-kicker--on-ink">TEMPLATES</span>' + tpls.map(function (t, i) {
        var n = sectionsOf(t).length;
        return '<button type="button" class="mp-it" data-tpl="' + i + '"><span class="mp-n"><b>' + esc(t.name) + "</b><span>" + n + (n === 1 ? " section" : " sections") +
          " · ~" + S.estimateMinutes(t) + " min" + (t.last_used_at ? " · last " + esc(MFormat.shortDay(t.last_used_at)) : "") + '</span></span><span class="mp-go">▶</span></button>';
      }).join("") + "</div>";
    }
    html += '<div class="m-card mp-card"><span class="m-kicker m-kicker--on-ink">OR</span><div class="m-row"><button type="button" class="mp-btn" id="mp-free">+ Free session</button>' +
      '<button type="button" class="mp-btn" id="mp-timer">40/20 timer</button></div></div>';
    if (last.length) {
      html += '<div class="m-card mp-card"><span class="m-kicker m-kicker--on-ink">LAST SESSIONS</span>' + last.map(function (e) {
        var meta = [MFormat.shortDay(e.date), e.duration_seconds ? MFormat.minutes(e.duration_seconds) : "", e.tss != null ? Math.round(e.tss) + " TSS" : ""].filter(Boolean).join(" · ");
        return '<div class="mp-it"><span class="mp-n"><b>' + esc(e.display_name || e.title || "Session") + "</b><span>" + esc(meta) + "</span></span></div>";
      }).join("") + "</div>";
    }
    ctx.root.innerHTML = '<div class="mp" id="mp-pick">' + html + "</div>";
    var sp = document.getElementById("mp-start-planned");
    if (sp) sp.addEventListener("click", function () { startWith(planned); });
    ctx.root.querySelectorAll("[data-tpl]").forEach(function (el) {
      el.addEventListener("click", function () {
        var t = tpls[+el.getAttribute("data-tpl")];
        startWith({ id: "tpl-" + t.id, template_id: t.id, name: t.name, session_type: t.session_type, session_v2: t.session_v2,
          estimated_tss: t.tss_estimate, date: todayIso() });
      });
    });
    document.getElementById("mp-free").addEventListener("click", function () {
      if (!global.MGymSwap) return;
      MGymSwap.open(null, null, ctx.bundle, null, function (choice) {
        if (!choice || !choice.to) return;
        var set = { reps: 8 };
        startWith({ id: "free-" + Date.now(), name: "Free session", date: todayIso(), session_v2: { sections: [
          { type: "straight", name: "Free session", params: {}, exercises: [{ name: choice.to, sets: [set, set, set] }] }] } });
      });
    });
    document.getElementById("mp-timer").addEventListener("click", function () {
      startWith({ id: "free-" + Date.now(), name: "40/20 timer", date: todayIso(), session_v2: { sections: [
        { type: "interval", name: "40/20", params: { work_s: 40, rest_s: 20, rounds: 8 }, exercises: [{ name: "Work", sets: [{ time_s: 40 }] }] }] } });
    });
    return Promise.resolve();
  }

  /** The one place a session begins: the first write happens here, on Start. */
  function startWith(sess) {
    ctx.session = sess;
    ctx.state = emptyState(sess);
    if (!findSession(ctx.bundle, sess.id)) ctx.state.session_def = sess;
    begin();
  }

  function begin() {
    ctx.state.active = true;
    ctx.state.results = ctx.state.results || {};
    startAwake();
    return persist().then(function () {
      if (ctx.state.screen === "finish") renderFinish();
      else paintPlay();
    });
  }

  /* ── keep awake (#2237) ─────────────────────────────────────────────────── */
  function startAwake() {
    if (ctx.awake || !global.MGymResume) return;
    ctx.awake = MGymResume.keepAwake(document, global.navigator, function (noteOn) {
      var el = document.getElementById("mg-awake-note");
      if (el) el.hidden = !noteOn;
      ctx.awakeNote = !!noteOn;
    });
    document.addEventListener("visibilitychange", onVisibility);
    global.addEventListener("pagehide", markAway);
  }

  function markAway() {
    if (!ctx.state || ctx.state.active === false || ctx.state.paused_at) return;
    ctx.state.paused_at = Date.now();
    persist();
  }

  /** Back in the foreground: timers recompute from the clock; paused time leaves the elapsed count. */
  function onVisibility() {
    if (!ctx.state || ctx.state.active === false) return;
    if (document.visibilityState === "hidden") return markAway();
    if (ctx.state.paused_at) {
      ctx.state.pause_accum = (ctx.state.pause_accum || 0) + (Date.now() - ctx.state.paused_at);
      ctx.state.paused_at = null;
    }
    if (ctx.state.screen === "finish") return;
    persist().then(paintPlay);
  }

  /* ── resume sheet (board 17k): Gym only, over the pick screen ─────────── */
  function showResume(ownRoot) {
    var info = MGymResume.summary(ctx.state, ctx.session, Date.now());
    var old = document.getElementById("mp-resume");
    if (old) old.remove();
    var host = document.createElement("div");
    host.id = "mp-resume";
    host.innerHTML = '<div class="mp-scrim"></div><div class="mp-sheet" role="dialog" aria-label="Resume session"><span class="mp-grab"></span>' +
      '<span class="m-kicker">UNFINISHED SESSION</span><b class="mp-q">Resume ' + esc(info.name) + "?</b>" +
      '<span class="m-muted">Paused ' + esc(info.paused_clock) + " when the app closed · " + S.clock(info.elapsed_s) + " done · " + info.sets_saved +
      " of " + info.total_sets + " sets saved on this phone</span>" +
      '<div class="mp-where"><span class="mp-badge">' + esc(info.badge) + '</span><span class="mp-n"><b id="mg-r-where">' + esc(info.where_title) + "</b><span>" + esc(info.next_line) + "</span></span></div>" +
      '<button type="button" class="m-primary" id="mg-r-resume">▶ Resume</button>' +
      '<button type="button" class="mp-btn" id="mg-r-finish"' + (info.sets_saved ? "" : " disabled") + ">■ Finish early · save " + info.sets_saved + (info.sets_saved === 1 ? " set" : " sets") + "</button>" +
      (info.sets_saved ? "" : '<span class="m-muted" id="mg-r-why">Nothing is ticked yet, so there is nothing to save.</span>') +
      '<div id="mg-r-discard-box"><button type="button" class="mp-link" id="mg-r-discard">Discard session… <span>(asks again)</span></button></div></div>';
    document.body.appendChild(host);
    document.getElementById("mg-r-resume").addEventListener("click", function () {
      host.remove();
      if (ctx.state.paused_at) {
        ctx.state.pause_accum = (ctx.state.pause_accum || 0) + (Date.now() - ctx.state.paused_at);
        ctx.state.paused_at = null;
      }
      begin();
    });
    document.getElementById("mg-r-finish").addEventListener("click", function () {
      if (!info.sets_saved) return;
      finishEarly().then(function () { location.href = "/m/today"; });
    });
    document.getElementById("mg-r-discard").addEventListener("click", function () {
      document.getElementById("mg-r-discard-box").innerHTML = '<span class="m-muted">Discard this session? Sets saved so far are lost.</span>' +
        '<div class="m-row"><button type="button" class="mp-btn" id="mg-r-discard-no">Keep</button>' +
        '<button type="button" class="mp-btn mp-danger" id="mg-r-discard-yes">Yes, discard</button></div>';
      document.getElementById("mg-r-discard-no").addEventListener("click", function () { showResume(ownRoot); });
      document.getElementById("mg-r-discard-yes").addEventListener("click", function () {
        Promise.all([MStore.clearSession(), MStore.setMeta("session-active", false)]).then(function () { location.href = "/m/gym"; });
      });
    });
    return Promise.resolve();
  }

  /** Finish early: same session_log op a normal finish queues, for the sets done. */
  function finishEarly() {
    var exercises = S.loggedExercises(ctx.session, ctx.state.results);
    var est = { tss: ctx.session.estimated_tss };  // server planned estimate; the server computes the logged TSS on sync
    var payload = MGymResume.finishEarlyPayload(ctx.state, ctx.session, Date.now(), est.tss);
    var op = MStore.newOp("session_log", payload, ctx.session.version_id);
    ctx.state.active = false;
    ctx.state.screen = "finish_saved";
    return Promise.all([MSync.enqueue(op), MStore.setSession(ctx.state), MStore.setMeta("session-active", false)]);
  }

  /** Any other tab with an unfinished session: a one-line bar above the tab; the full resume screen is Gym-only. */
  function offerResume() {
    return MStore.getSession().then(function (saved) {
      if (!saved || saved.active === false || saved.screen === "finish_saved") return false;
      return MStore.getBundle().then(function (row) {
        var session = savedSession(row && row.payload, saved);
        if (!session) return false;
        var old = document.getElementById("m-resume-bar");
        if (old) old.remove();
        var bar = document.createElement("div");
        bar.id = "m-resume-bar";
        bar.className = "m-sync-bar";
        bar.innerHTML = esc(session.name || "Strength") + " · in progress · " +
          '<a href="/m/gym/' + encodeURIComponent(session.id) + '">Resume</a>';
        var main = document.getElementById("m-main");
        main.parentNode.insertBefore(bar, main);
        return true;
      });
    });
  }

  global.MGym = {
    mount: mount,
    offerResume: offerResume,
    persist: persist,
    emptyState: emptyState,
    findSession: findSession,
    sectionsOf: sectionsOf,
    plannedSets: plannedSets,
    sessionIdFromPath: sessionIdFromPath
  };
})(window);
