/* Phone Gym tab (#2107): walks the session sections, writes ticks back as done_reps / done_kg / done_at. */
(function (global) {
  "use strict";

  var S = global.MGymSession;
  var ctx = { base: null, session: null, bundle: null, state: null, root: null, engine: null, clock: null };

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
      apply_to_future: false,  /* #2367: a swap is for this session unless the user says otherwise */
      screen: "play",
      timer: null,
      active: true
    };
  }

  function persist() {
    ctx.state.active = true;
    if (ctx.base && /^(tpl|free)-/.test(String(ctx.base.id))) ctx.state.session_def = ctx.base;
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
    if (ctx.clock2) { clearInterval(ctx.clock2); ctx.clock2 = null; }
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

  /* ── helpers (#2367: boards 17f / 17l) ─────────────────────────────────── */
  function gymBundle() { return (ctx.bundle && ctx.bundle.gym) || {}; }
  function stepOf(field) { return Number((gymBundle().steps || {})[field]) || (field === "kg" ? 2.5 : field === "time_s" ? 5 : 1); }
  function lastFor(name) { return ((ctx.bundle && ctx.bundle.last_numbers) || gymBundle().last_numbers || {})[name] || null; }
  function isBarbell(name) { return (gymBundle().barbell || []).indexOf(name) !== -1; }
  function exLabel(it, pos) { return (it.ex.pair_label ? it.ex.pair_label + " " : "") + it.ex.name; }
  function sideOf(plan, ex) { return plan.side === "each" || ex.side === "each"; }

  function currentSectionIndex(sections) {
    var f = ctx.state.focus;
    if (f != null) {
      for (var k = 0; k < sections.length; k++) if (sections[k].id === f && !S.isSectionDone(sections[k], ctx.state.results)) return k;
      ctx.state.focus = null;
    }
    for (var i = 0; i < sections.length; i++) if (!S.isSectionDone(sections[i], ctx.state.results)) return i;
    return sections.length;
  }

  function currentRound(sec) {
    var c = S.cursor(sec, ctx.state.results);
    return c ? c.round : (sec.rounds || 1);
  }

  function elapsedText() {
    return S.clock((Date.now() - (ctx.state.started_at || Date.now()) - (ctx.state.pause_accum || 0)) / 1000);
  }

  function setsOverall(sections) {
    var done = 0, total = 0;
    sections.forEach(function (s) { var p = S.progress(s, ctx.state.results); done += p.done; total += p.total; });
    return { done: done, total: total };
  }

  /** The values the steppers start from: what was changed on this set, else the plan, else the last numbers. */
  function draftFor(key, plan, ex) {
    var d = ctx.state.draft && ctx.state.draft[key];
    if (d) return { reps: d.reps, time_s: d.time_s, kg: d.kg, edited: true };
    var last = lastFor(ex.name) || {};
    var timed = plan.time_s && !plan.reps;
    return { reps: timed ? null : (plan.reps || last.reps || 0), time_s: timed ? plan.time_s : null,
      kg: plan.kg || Number(last.kg) || 0, edited: false };
  }

  /* ── top of every set screen ───────────────────────────────────────────── */
  function topHtml(sections, cur) {
    var segs = sections.map(function (s, i) {
      return '<span class="gs-seg' + (S.isSectionDone(s, ctx.state.results) ? " d" : i === cur ? " c" : "") + '"></span>';
    }).join("");
    var sets = setsOverall(sections);
    return '<div class="gs-top"><button type="button" class="gs-chip gs-early" id="gs-early"' + (sets.done ? "" : " disabled") + '>■ Finish early</button>' +
      '<span class="gs-clock m-mono" id="mg-elapsed" aria-label="Gym · ' + esc(ctx.session.name || "Strength") + ' · elapsed">' + elapsedText() + "</span>" +
      '<button type="button" class="gs-chip" id="gs-outline">☰ Outline</button></div>' +
      '<div class="gs-segs">' + segs + "</div>";
  }

  function titleHtml(lbl, title, line) {
    return '<div class="gs-title"><span class="gs-lbl">' + esc(lbl) + '</span><span class="gs-sm" id="mg-awake-note"' + (ctx.awakeNote ? "" : " hidden") +
      '> · screen stays on</span><h2>' + esc(title) + '</h2><span class="gs-sm">' + esc(line) + "</span></div>";
  }

  /* ── set logging (board 17f): straight sets and supersets ─────────────── */
  function logHtml(sections, cur) {
    var sec = sections[cur];
    var cu = S.cursor(sec, ctx.state.results);
    var it = sec.items[cu.now.pos], ex = it.ex;
    var sets = plannedSets(ex);
    var plan = sets[cu.now.set] || sets[sets.length - 1] || {};
    var key = cu.now.key;
    var d = draftFor(key, plan, ex);
    var timed = d.time_s != null;
    var side = sideOf(plan, ex);
    var superset = sec.kind === "superset";
    var lbl = superset ? sec.title + " · round " + (cu.now.set + 1) + " of " + sec.rounds : sec.title + " · set " + (cu.now.set + 1) + " of " + S.setCount(sec, cu.now.pos);
    var planLine = "plan " + (timed ? plan.time_s + " s" : MFormat.repsKg(plan.reps, plan.kg, side, plan.rpe)) + (plan.hint ? " · " + plan.hint : "");
    var lastTxt = MFormat.lastLine(lastFor(ex.name));
    if (lastTxt) planLine += " · last time " + lastTxt;
    var rows = "";
    for (var i = 0; i < S.setCount(sec, cu.now.pos); i++) {
      var rec = ctx.state.results[S.resultKey(it.index, i)];
      if (!rec) continue;
      rows += '<div class="gs-it"><span class="gs-n m-mono">' + (i + 1) + '</span><div class="gs-nn"><b>' +
        esc(rec.done_time_s != null ? rec.done_time_s + " s" : MFormat.repsKg(rec.done_reps, rec.done_kg, side)) + "</b><span>done " +
        esc(MFormat.timeOfDay(Date.parse(rec.done_at))) + '</span></div><span class="gs-ok">✓</span></div>';
    }
    var plate = "";
    if (isBarbell(ex.name)) {
      var line = (gymBundle().plate_lines || {})[MFormat.kg(d.kg)];
      plate = "Barbell" + (line ? " · " + line : "");
    }
    var nextTxt;
    if (cu.next) {
      var ni = sec.items[cu.next.pos];
      nextTxt = cu.next.pos === cu.now.pos ? "next set " + (cu.next.set + 1) : "next " + exLabel(ni, cu.next.pos);
    } else {
      var later = sections.filter(function (s, i) { return i > cur && !S.isSectionDone(s, ctx.state.results); })[0];
      nextTxt = later ? "next " + later.title : "finish";
    }
    var auto = superset ? " · auto " + sec.items.map(function (x) { return x.ex.pair_label || ""; }).filter(Boolean).join(" → ") + (sec.restS ? " → rest " + sec.restS + " s" : "")
      : sec.restS ? " · rest " + sec.restS + " s" : "";
    function stepper(field, val, wide) {
      var shown = val ? MFormat.kg(val) || String(val) : "—";
      return '<div class="gs-st"><button type="button" class="gs-sb" data-step="' + field + '" data-dir="-1" aria-label="Less ' + field + '">−</button><b class="m-mono">' + esc(shown) +
        '</b><button type="button" class="gs-sb" data-step="' + field + '" data-dir="1" aria-label="More ' + field + '">+</button></div>';
    }
    var steppers = timed && !d.kg ? stepper("time_s", d.time_s) : stepper(timed ? "time_s" : "reps", timed ? d.time_s : d.reps) + stepper("kg", d.kg);
    return topHtml(sections, cur) + titleHtml(lbl, exLabel(it, cu.now.pos), planLine) +
      '<div class="gs-card">' + rows + '<div class="gs-row"><span class="gs-sm">' + esc(plate) + '</span><button type="button" class="gs-chip" id="gs-swap">⇄ Swap</button></div></div>' +
      restHtml() +
      '<div class="gs-bottom"><div class="gs-row gs-sm"><span>SET ' + (cu.now.set + 1) + " · " + (d.edited ? "edited" : "pre-filled") + esc(auto) +
      '</span><button type="button" class="gs-undo" id="gs-undo"' + ((ctx.state.ticks || []).length ? "" : " disabled") + '>↶ Undo</button></div>' +
      '<div class="gs-steps' + (timed && !d.kg ? " one" : "") + '">' + steppers + "</div>" +
      '<button type="button" class="gs-go" id="gs-tick" data-tick="' + it.index + ":" + cu.now.set + '">✓ Set ' + (cu.now.set + 1) + " done · " + esc(nextTxt) + "</button></div>";
  }

  function setVals(st) {
    return st.time_s && !st.reps ? { time_s: st.time_s, kg: st.kg || null } : { reps: st.reps, kg: st.kg || null };
  }

  function labelOf(it, pos) { return it.ex.pair_label || String(pos + 1); }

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

  /* ── paint ──────────────────────────────────────────────────────────────── */
  function paintPlay() {
    stopClocks();
    var sections = sectionsOf(ctx.session);
    var cur = currentSectionIndex(sections);
    if (cur >= sections.length) return renderFinish();
    var sec = sections[cur];
    var html;
    if (sec.kind === "straight" || sec.kind === "superset") html = logHtml(sections, cur);
    else {
      var body = sec.kind === "warmup" || sec.kind === "cooldown" ? checklistHtml(sec)
        : sec.kind === "interval" || sec.kind === "emom" ? clockHtml(sec) : circuitHtml(sec);
      var title = sec.title + (sec.kind === "circuit" ? " · round " + Math.min(currentRound(sec) + 1, sec.rounds) + " of " + sec.rounds : "");
      html = topHtml(sections, cur) + titleHtml(sec.title, title, "") + '<div class="mg-body">' + body + restHtml() + "</div>";
    }
    document.body.classList.add("m-play");
    ctx.root.innerHTML = '<div class="gs">' + html + "</div>";
    bindCommon(sections, cur);
    if (sec.kind === "interval" || sec.kind === "emom") startClock(sec);
    startRestTick();
    ctx.clock2 = setInterval(function () {
      var e2 = document.getElementById("mg-elapsed");
      if (e2) e2.textContent = elapsedText();
    }, 1000);
  }

  function addEdit(edit) {
    ctx.state.edit_log.push(edit);
    rebuild();
    return persist();
  }

  function currentItem() {
    var sections = sectionsOf(ctx.session);
    var cur = currentSectionIndex(sections);
    var sec = sections[cur];
    var cu = sec && S.cursor(sec, ctx.state.results);
    return cu ? { sec: sec, it: sec.items[cu.now.pos], cu: cu } : null;
  }

  function bindCommon(sections, cur) {
    var sec = sections[cur];
    var $ = function (id) { return document.getElementById(id); };
    $("gs-outline").addEventListener("click", function () { openOutline(); });
    $("gs-early").addEventListener("click", function () {
      if (this.disabled) return;
      finishEarly().then(function () { location.href = "/m/today"; });
    });
    var sw = $("gs-swap");
    if (sw) sw.addEventListener("click", function () { var c = currentItem(); if (c) openSwap(c.it); });
    ctx.root.querySelectorAll("[data-step]").forEach(function (b) {
      b.addEventListener("click", function () {
        var c = currentItem();
        if (!c) return;
        var sets = plannedSets(c.it.ex);
        var plan = sets[c.cu.now.set] || sets[sets.length - 1] || {};
        var d = draftFor(c.cu.now.key, plan, c.it.ex);
        var f = b.getAttribute("data-step");
        d[f] = Math.max(0, Number(d[f] || 0) + Number(b.getAttribute("data-dir")) * stepOf(f));
        ctx.state.draft = ctx.state.draft || {};
        ctx.state.draft[c.cu.now.key] = { reps: d.reps, time_s: d.time_s, kg: d.kg };
        persist().then(paintPlay);
      });
    });
    var tick = $("gs-tick");
    if (tick) tick.addEventListener("click", function () {
      var c = currentItem();
      if (!c) return;
      var parts = tick.getAttribute("data-tick").split(":");
      var sets = plannedSets(c.it.ex);
      var plan = sets[c.cu.now.set] || sets[sets.length - 1] || {};
      var d = draftFor(c.cu.now.key, plan, c.it.ex);
      var vals = { kg: d.kg ? String(d.kg) : "" };
      if (d.time_s != null) vals.time_s = d.time_s; else vals.reps = d.reps;
      S.recordSet(ctx.state.results, Number(parts[0]), Number(parts[1]), vals);
      ctx.state.ticks = (ctx.state.ticks || []).concat([c.cu.now.key]);
      if (ctx.state.draft) delete ctx.state.draft[c.cu.now.key];
      startRestAfter(sec, Number(parts[0]), Number(parts[1]));
      persist().then(paintPlay);
    });
    var undo = $("gs-undo");
    if (undo) undo.addEventListener("click", function () {
      var ticks = ctx.state.ticks || [];
      if (!ticks.length) return;
      var k = ticks[ticks.length - 1];
      delete ctx.state.results[k];
      ctx.state.ticks = ticks.slice(0, -1);
      ctx.state.rest_until = null;
      ctx.state.focus = null;
      persist().then(paintPlay);
    });
    ctx.root.querySelectorAll("[data-check]").forEach(function (b) {
      b.addEventListener("click", function () {
        var it = sec.items[Number(b.getAttribute("data-check"))];
        var sets = plannedSets(it.ex);
        var on = b.classList.contains("on");
        sets.forEach(function (st, i) {
          var key = S.resultKey(it.index, i);
          if (on) delete ctx.state.results[key];
          else { S.recordSet(ctx.state.results, it.index, i, setVals(st)); ctx.state.ticks = (ctx.state.ticks || []).concat([key]); }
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

  /* ── outline (board 17l) ───────────────────────────────────────────────── */
  function closeOutline() {
    var h = document.getElementById("gs-outline-sheet");
    if (h) h.remove();
  }

  function openOutline() {
    closeOutline();
    var sections = sectionsOf(ctx.session);
    var cur = currentSectionIndex(sections);
    var sets = setsOverall(sections);
    var rows = sections.map(function (s, i) {
      var done = S.isSectionDone(s, ctx.state.results);
      var here = i === cur;
      var round = s.kind === "superset" || s.kind === "circuit" ? " · round " + Math.min(currentRound(s) + 1, s.rounds) + " of " + s.rounds : "";
      var names = s.items.map(function (x, p) {
        var n = S.setCount(s, p), dn = 0;
        for (var k = 0; k < n; k++) if (ctx.state.results[S.resultKey(x.index, k)]) dn++;
        return s.kind === "superset" ? exLabel(x, p) + " " + dn + " of " + n : x.ex.name;
      }).join(" · ");
      var badge = done ? "✓" : s.kind === "superset" ? String.fromCharCode(65 + sections.slice(0, i + 1).filter(function (q) { return q.kind === "superset"; }).length - 1) : String(i + 1);
      return '<div class="gs-ol ' + (done ? "d" : here ? "c" : "n") + '"><span class="gs-s">' + esc(badge) + '</span><div class="gs-nn"><b>' + esc(s.title + (done ? "" : round)) +
        "</b><span>" + esc(names) + "</span></div>" + (here ? '<span class="gs-chip2">here</span>' : done ? "" :
        '<button type="button" class="gs-chip" data-jump="' + esc(s.id) + '">Jump</button>') + "</div>";
    }).join("");
    var host = document.createElement("div");
    host.id = "gs-outline-sheet";
    host.innerHTML = '<div class="mp-scrim" id="gs-o-scrim"></div><div class="mp-sheet" role="dialog" aria-label="Session outline"><span class="mp-grab"></span>' +
      '<div class="gs-row"><b class="gs-h">' + esc(ctx.session.name || "Strength") + ' · outline</b><span class="gs-sm">' + sets.done + " of " + sets.total + ' sets</span></div>' + rows +
      '<div class="gs-acts"><button type="button" class="mp-btn" id="gs-o-set">+ Set</button><button type="button" class="mp-btn" id="gs-o-ex">+ Exercise</button>' +
      '<button type="button" class="mp-btn" id="gs-o-skip">Skip exercise</button></div></div>';
    document.body.appendChild(host);
    function repaint() { closeOutline(); persist().then(paintPlay); }
    document.getElementById("gs-o-scrim").addEventListener("click", closeOutline);
    host.querySelectorAll("[data-jump]").forEach(function (b) {
      b.addEventListener("click", function () { ctx.state.focus = b.getAttribute("data-jump"); repaint(); });
    });
    var c = currentItem();
    document.getElementById("gs-o-set").disabled = !c;
    document.getElementById("gs-o-skip").disabled = !c;
    document.getElementById("gs-o-set").addEventListener("click", function () {
      if (!c) return;
      addEdit({ type: "add_set", i: c.it.index, exercise: c.it.ex.name, exercise_key: c.it.ex.name.toLowerCase(), n: 1 }).then(function () { closeOutline(); paintPlay(); });
    });
    document.getElementById("gs-o-skip").addEventListener("click", function () {
      if (!c) return;
      addEdit({ type: "skip", i: c.it.index, exercise: c.it.ex.name, exercise_key: c.it.ex.name.toLowerCase() }).then(function () { closeOutline(); paintPlay(); });
    });
    document.getElementById("gs-o-ex").addEventListener("click", function () {
      closeOutline();
      MGymSwap.open({ bundle: ctx.bundle, fromName: null, onDone: function (choice) {
        if (!choice || !choice.to) return;
        var lib = (ctx.bundle.library || []).filter(function (x) { return x.name === choice.to; })[0] || {};
        var def = lib.defaults || {};
        var last = lastFor(choice.to) || {};
        var n = Number(def.sets) || 3;
        var one = { reps: parseInt(def.reps, 10) || last.reps || 8 };
        if (Number(last.kg)) one.kg = Number(last.kg);
        var arr = [];
        for (var k = 0; k < n; k++) arr.push(one);
        addEdit({ type: "add_exercise", name: choice.to, exercise: choice.to, exercise_key: choice.to.toLowerCase(), sets: arr }).then(function () {
          var exs = S.exercisesOf(ctx.session);
          ctx.state.focus = "added";
          return persist().then(paintPlay);
        });
      } });
    });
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
    document.body.classList.remove("m-play");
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
        return "<div>" + (e.type === "swap" ? (esc(e.from) + " → <b>" + esc(e.to) + "</b>") : esc(e.type.replace("_", " ") + " " + (e.exercise || e.name || ""))) + "</div>";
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

  /** The session as played: the planned one with every saved edit replayed on top. */
  function rebuild() {
    ctx.session = S.applyEdits(ctx.base, ctx.state && ctx.state.edit_log);
  }

  function openSwap(it) {
    var ex = it.ex;
    MGymSwap.open({ bundle: ctx.bundle, fromName: ex.name, label: exLabel(it, 0), onDone: function (choice) {
      if (!choice || !choice.to) return;
      var entry = { type: "swap", i: it.index, from: ex.name, to: choice.to, exercise_key: (ex.name || "").toLowerCase(), exercise: ex.name };
      ctx.state.edit_log.push(entry);
      rebuild();
      var jobs = [];
      if (choice.future) {
        ctx.state.apply_to_future = true;
        var key = ctx.session.template_key || ctx.session.pattern_name || ctx.session.name;
        jobs.push(MSync.enqueue(MStore.newOp("gym.swap_recorded", { from: ex.name, to: choice.to, template_key: key }, null)));
      }
      Promise.all(jobs.concat([persist()])).then(function () {
        if (ctx.state.screen === "finish") renderFinish(); else paintPlay();
      });
    } });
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
        ctx.base = savedSession(ctx.bundle, open);
        if (ctx.base) {
          ctx.state = open;
          ctx.state.edit_log = ctx.state.edit_log || [];
          ctx.session = ctx.base;
          rebuild();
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
    document.body.classList.remove("m-play");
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
      MGymSwap.open({ bundle: ctx.bundle, fromName: null, onDone: function (choice) {
        if (!choice || !choice.to) return;
        var set = { reps: 8 };
        startWith({ id: "free-" + Date.now(), name: "Free session", date: todayIso(), session_v2: { sections: [
          { type: "straight", name: "Free session", params: {}, exercises: [{ name: choice.to, sets: [set, set, set] }] }] } });
      } });
    });
    document.getElementById("mp-timer").addEventListener("click", function () {
      startWith({ id: "free-" + Date.now(), name: "40/20 timer", date: todayIso(), session_v2: { sections: [
        { type: "interval", name: "40/20", params: { work_s: 40, rest_s: 20, rounds: 8 }, exercises: [{ name: "Work", sets: [{ time_s: 40 }] }] }] } });
    });
    return Promise.resolve();
  }

  /** The one place a session begins: the first write happens here, on Start. */
  function startWith(sess) {
    ctx.base = sess;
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
