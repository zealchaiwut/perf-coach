/* #2364 phone Home (boards 17a, 17b, 17n). Shows the cached bundle only; changes go to the outbox.
   Every number and title is the server's. Dates and lists are formatted with m/format.js. */
(function (global) {
  "use strict";
  var F = global.MFormat;

  function esc(s) { return global.AppCommon ? global.AppCommon.escapeHtml(String(s == null ? "" : s)) : String(s == null ? "" : s); }
  function todayIso() { return global.AppCommon && global.AppCommon.todayISO ? global.AppCommon.todayISO() : new Date().toISOString().slice(0, 10); }
  function hhmm(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    return (d.getHours() < 10 ? "0" : "") + d.getHours() + ":" + (d.getMinutes() < 10 ? "0" : "") + d.getMinutes();
  }

  /* ---- what now (17a) ---- */
  function itemLine(it) {
    if (!it) return "";
    return [it.date ? F.prettyDay(it.date) : "", it.km != null ? Number(it.km).toFixed(1) + " km" : ""].filter(Boolean).join(" · ");
  }
  function actionOf(p) {
    var a = (p && p.action) || "";
    var it = (p && p.item) || {};
    if (a === "race_morning") return { title: "Race morning", sub: (p.race && p.race.name) || "", cta: "Open race card", href: "/m/race" };
    if (a === "start") return { title: it.name || "Gym session", sub: "Gym is free today", cta: "Start session", href: "/m/gym/" + encodeURIComponent(it.id || "") };
    if (a === "review") return { title: it.name || "Review your last session", sub: itemLine(it) + (p.count > 1 ? " · " + p.count + " waiting" : ""), cta: "Review now", href: "/m/log" };
    if (a === "check_in") return { title: "Check in", sub: "", cta: "Check in", href: "/m/more/checkin" };
    if (a === "next_session") return { title: it.name || "Next session", sub: it.date ? F.prettyDay(it.date) : "", cta: "", href: "" };
    return { title: (p && p.message) || "Nothing planned", sub: "", cta: "", href: "" };
  }
  function whatNowHtml(wn) {
    if (!wn || !wn.primary) return "";
    var a = actionOf(wn.primary);
    var then = (wn.then || []).map(function (t) {
      var x = actionOf(t);
      var tag = x.href ? "a" : "div";
      return "<" + tag + ' class="m-next"' + (x.href ? ' href="' + esc(x.href) + '"' : "") + "><span><b>" + esc(x.title) + "</b>" +
        (x.sub ? '<br><span class="m-muted">' + esc(x.sub) + "</span>" : "") + "</span>" + (x.href ? "<span>›</span>" : "") + "</" + tag + ">";
    }).join("");
    return '<div class="m-card m-card--ink" id="m-what-now"><span class="m-kicker">WHAT NOW</span><h2>' + esc(a.title) + "</h2>" +
      (a.sub ? '<p class="m-muted">' + esc(a.sub) + "</p>" : "") +
      (a.href ? '<a class="m-primary" href="' + esc(a.href) + '">' + esc(a.cta) + " ›</a>" : "") + "</div>" +
      (then ? '<div class="m-card" id="m-then"><span class="m-kicker m-kicker--grey">THEN</span>' + then + "</div>" : "");
  }

  /* ---- three tiles ---- */
  function tilesHtml(home, asOf) {
    var k = (home && home.kpis) || {};
    var fit = k.fitness || {}, fr = k.freshness || {}, wk = (k.week || {}).totals || {};
    var as = asOf ? "as of " + asOf : "";
    function t(label, val, sub) {
      return '<div class="m-card"><span class="m-kicker m-kicker--grey">' + label + '</span><b class="m-mono m-lg">' +
        esc(val == null ? "—" : val) + '</b><span class="m-muted">' + esc(sub || "") + "</span></div>";
    }
    return '<div class="m-tiles m-tiles--3" id="m-kpis">' + t("FITNESS", fit.value, as) + t("FRESH", fr.value, asOf ? as : fr.line) +
      t("WEEK", wk.done_tss, wk.target_tss != null ? "of " + wk.target_tss + " TSS" : "") + "</div>";
  }

  /* ---- race row (17a) ---- */
  function raceRowHtml(home) {
    var r = home && home.next_race;
    if (!r || !r.available) return "";
    return '<a class="m-card m-row" id="m-race-row" href="/m/race"><div><span class="m-kicker m-kicker--grey">' + esc(r.name) +
      (r.priority ? " · " + esc(r.priority) : "") + '</span><br><span class="m-muted">' + esc(r.date_long || "") +
      (r.estimate_label ? " · est " + esc(r.estimate_label) : "") + (r.goal_label ? " · goal " + esc(r.goal_label) : "") +
      '</span></div><b class="m-mono m-lg">' + esc(r.days_to_race) + '<span class="m-muted"> d</span></b></a>';
  }

  /* ---- next 7 days ---- */
  function rowSession(s) {
    var kind = String(s.kind || s.session_type || "").toLowerCase();
    var done = s.status === "done" || s.state === "done" || !!s.workout_id;
    var tss = s.logged_tss != null ? s.logged_tss : (s.tss != null ? s.tss : s.estimated_tss);
    var meta = [s.duration_min ? Math.round(s.duration_min) + " min" : "", s.distance_km != null ? Math.round(s.distance_km * 10) / 10 + " km" : "",
      tss != null ? (done ? "" : "~") + Math.round(tss) + " TSS" : ""].filter(Boolean).join(" · ");
    var attrs = ' data-m-row-session="' + esc(s.id || s.planned_id || "") + '" data-kind="' + esc(kind) + '"' +
      (s.workout_id ? ' data-wid="' + esc(s.workout_id) + '"' : "") + (s.planned_id ? ' data-pid="' + esc(s.planned_id) + '"' : "");
    return '<button type="button" class="m-week-card m-type-' + esc(F.typeClass(s)) + '"' + attrs + "><b>" +
      (s.draft ? '<span class="m-chip">Draft</span> ' : "") + (done ? '<span class="m-state" aria-hidden="true">✓</span>' : "") + esc(s.name || "Session") + "</b>" +
      (meta ? "<span>" + esc(meta) + "</span>" : "") + "</button>";
  }
  function weekHtml(payload, today) {
    var rows = F.weekRows(payload, today);
    return '<div class="m-card" id="m-week-rows"><span class="m-kicker m-kicker--grey">NEXT 7 DAYS</span>' + rows.map(function (d) {
      var body = d.sessions.map(rowSession).join("");
      var title = d.sessions.length ? d.tag : d.title;
      return '<div class="m-day" data-date="' + esc(d.date) + '"><span class="m-mono">' + esc(F.prettyDay(d.date)) + "</span><div>" +
        (d.sessions.length && d.tag ? '<span class="m-muted">' + esc(d.tag) + "</span>" : "") + body +
        (!d.sessions.length ? '<span class="m-muted" data-day-title>' + esc(title) + "</span>" : "") + "</div></div>";
    }).join("") + "</div>";
  }

  /* ---- daily check-in tiles (sprint BB): same markup and outbox op as before ---- */
  function checkinHtml(bundle) {
    var cl = bundle.checkin && bundle.checkin.today && bundle.checkin.today.checklist;
    if (!cl || !cl.items || !cl.items.length) return "";
    return '<div class="m-card" id="m-checklist"><span class="m-kicker m-kicker--grey">DAILY CHECKLIST</span><div class="m-tiles">' +
      cl.items.map(function (it) {
        return '<button type="button" class="m-tile' + (it.done ? " is-on" : "") + '" data-m-tile="' + esc(it.key) + '" aria-pressed="' + (it.done ? "true" : "false") + '"' +
          (it.auto ? " disabled" : "") + "><b>" + esc(it.text || it.label) + "</b><em>" + esc(it.note || "") + '</em><span class="m-bars">' +
          (it.week || []).map(function (w) { return "<i" + (w.done ? ' class="on"' : "") + "></i>"; }).join("") + "</span></button>";
      }).join("") + "</div></div>";
  }
  function bindCheckin(root, bundle) {
    var tl = root.querySelector("#m-checklist");
    if (!tl) return;
    tl.addEventListener("click", function (e) {
      var b = e.target.closest("[data-m-tile]");
      if (!b || b.disabled) return;
      var on = b.getAttribute("aria-pressed") !== "true", key = b.getAttribute("data-m-tile");
      b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
      var t = {}; t[key] = on;
      MSync.enqueue(MStore.newOp("check_in", { date: (bundle.today && bundle.today.date) || undefined, ticks: t }));
    });
  }

  /* ---- offline (17b) ---- */
  function waitingHtml(ops) {
    if (!ops || !ops.length) return "";
    return '<div class="m-card" id="m-waiting"><div class="m-row"><span class="m-kicker m-kicker--grey">WAITING TO SEND · ' + ops.length +
      '</span><span class="m-muted">auto-retry</span></div>' + ops.map(function (o) {
        return '<div class="m-next"><span>⟳ ' + esc(global.MStatus ? MStatus.opLabel(o) : o.op_type) + '</span><span class="m-chip">queued</span></div>';
      }).join("") + "</div>";
  }
  function offlineNoteHtml() {
    return '<div class="m-card" id="m-works-offline"><span class="m-kicker m-kicker--grey">WORKS OFFLINE</span><p class="m-muted">' +
      "✓ Gym sessions, templates and the exercise list<br>✓ Review type and RPE, notes, check-in<br>✓ Last 21 days of training and this + next week<br>" +
      "— New Strava/Stryd runs, fitness numbers and race estimates update after sync</p></div>";
  }

  /* ---- a session sheet: done run detail, or a planned run's steps (read only) ---- */
  function openSheet(title, html) {
    var sheet = document.getElementById("m-sheet"), list = document.getElementById("m-sheet-list");
    if (!sheet || !list) return;
    document.getElementById("m-sheet-title").textContent = title;
    list.innerHTML = html + '<button type="button" class="m-keep" id="m-run-close">Close</button>';
    sheet.hidden = false;
    document.getElementById("m-run-close").onclick = function () { sheet.hidden = true; };
  }
  function findSession(payload, id) {
    var wk = (payload.week || {}), hit = null;
    [wk.this_week, wk.next_week].forEach(function (b) {
      if (!b || hit) return;
      (b.days || []).forEach(function (d) { (d.items || []).forEach(function (it) { if (!hit && (it.id === id || it.planned_id === id)) hit = it; }); });
      (b.drafts || []).forEach(function (it) { if (!hit && (it.id === id || it.planned_id === id)) hit = it; });
    });
    return hit;
  }
  function lines(s) {
    return [s.structure_line, s.pace_line, s.power_line, s.rpe_line, s.why].filter(Boolean).map(function (l) { return "<p>" + esc(l) + "</p>"; }).join("");
  }
  function openRow(payload, el) {
    var id = el.getAttribute("data-m-row-session"), kind = el.getAttribute("data-kind") || "";
    var wid = el.getAttribute("data-wid"), pid = el.getAttribute("data-pid");
    var s = findSession(payload, id) || {};
    if (F.isStrength({ kind: kind })) {
      global.location.href = "/m/gym/" + encodeURIComponent(pid || id);
      return;
    }
    if (wid) {
      var d = (payload.session_detail || {})[wid], t = (d && d.tiles) || {};
      var bits = [t.distance_km != null ? Number(t.distance_km).toFixed(1) + " km" : "", t.tss != null ? Math.round(t.tss) + " TSS" : "",
        t.avg_hr ? t.avg_hr + " bpm" : ""].filter(Boolean).join(" · ");
      openSheet(s.name || "Run", (bits ? '<p class="m-mono">' + esc(bits) + "</p>" : "") + lines(s) +
        ((d && d.laps) || []).map(function (l) { return '<div class="m-next"><span class="m-mono">' + esc(l.index) + "</span><span>" +
          esc(Number(l.distance_km).toFixed(2)) + " km</span></div>"; }).join(""));
      return;
    }
    openSheet(s.name || "Planned run", (s.planned_date ? '<p class="m-muted">' + esc(F.prettyDay(s.planned_date)) + "</p>" : "") + (lines(s) || '<p class="m-muted">No steps yet.</p>'));
  }

  /* ---- race card (17n) ---- */
  function raceHtml(bundle, today) {
    var rd = bundle.race_day;
    if (!rd || !rd.race) return '<div class="m-card"><b>No race coming up</b></div>';
    var r = rd.race, plan = rd.plan || {}, pp = rd.pacing_plan || {};
    var days = r.days_to_race;
    var cap = pp.cap_type === "hr" ? pp.cap_value : null;
    var count = days === 0
      ? '<div><span class="m-muted">race day</span></div>'
      : '<div><span class="m-muted">in</span><div class="m-mono m-lg">' + esc(days) + " d</div></div>";
    var splits = (plan.goal_splits || []).map(function (x) {
      return '<div class="m-tile"><span class="m-muted">' + esc(Math.round(x.to_km * 10) / 10) + ' km</span><b class="m-mono">' + esc(x.cumulative_label) + "</b></div>";
    }).join("");
    var list = (rd.checklist || []).map(function (c) { return (c.state === "done" ? "✓ " : "◦ ") + esc(c.text); }).join("<br>");
    return '<div class="m-card m-card--ink" id="m-race-card"><div class="m-row"><span class="m-chip">' + esc(r.priority || "") + '</span><span class="m-muted">' +
      esc(r.distance_label || "") + '</span></div><div class="m-row"><div><h2>' + esc(r.name) + '</h2><span class="m-muted">' + esc(r.date_long || "") +
      (r.start_time ? " · start " + esc(r.start_time) : "") + "</span></div>" + (days === 0 && !r.start_time ? "" : count) + "</div>" +
      '<div class="m-tiles m-tiles--3"><div class="m-tile"><span class="m-muted">Goal</span><b class="m-mono">' + esc(r.goal_label || "—") + "</b></div>" +
      '<div class="m-tile"><span class="m-muted">Pace</span><b class="m-mono">' + esc(plan.goal_pace_label || plan.target_pace_label || "—") + "</b></div>" +
      '<div class="m-tile"><span class="m-muted">HR cap</span><b class="m-mono">' + esc(cap != null ? cap : "—") + "</b></div></div></div>" +
      (rd.pacing_plan_label ? '<div class="m-card" id="m-race-pacing"><span class="m-kicker m-kicker--grey">START PLAN</span><b>' + esc(rd.pacing_plan_label) + "</b></div>" : "") +
      (splits ? '<div class="m-card"><span class="m-kicker m-kicker--grey">SPLITS EVERY 5 KM</span><div class="m-tiles m-tiles--4">' + splits + "</div></div>" : "") +
      (plan.fuel_timing ? '<div class="m-card"><span class="m-kicker m-kicker--grey">FUEL</span><p>' + esc(plan.fuel_timing) + "</p></div>" : "") +
      (list ? '<div class="m-card"><span class="m-kicker m-kicker--grey">CHECKLIST</span><p>' + list + "</p></div>" : "");
  }

  /* ---- render ---- */
  function setHead(bundle, kind) {
    var h = (bundle.home && bundle.home.header) || {};
    var title = document.getElementById("m-title"), sub = document.getElementById("m-sub");
    if (kind === "race") {
      if (title) title.textContent = "Race";
      if (sub) sub.textContent = "";
    } else {
      if (title) title.textContent = h.display_name ? "Hi " + h.display_name : "Home";
      if (sub) sub.textContent = h.line || "";
    }
  }

  function render(root, bundle, ops, kind) {
    if (!root || !bundle) return;
    var today = (bundle.today && bundle.today.date) || todayIso();
    var offline = global.navigator && navigator.onLine === false;
    var asOf = offline && bundle.server_time ? hhmm(bundle.server_time) : "";
    setHead(bundle, kind);
    if (kind === "race") {
      root.innerHTML = raceHtml(bundle, today);
      return;
    }
    root.innerHTML = whatNowHtml(bundle.what_now) + tilesHtml(bundle.home, asOf) + (offline ? waitingHtml(ops) : "") +
      raceRowHtml(bundle.home) + weekHtml(bundle, today) + checkinHtml(bundle) + (offline ? offlineNoteHtml() : "");
    bindCheckin(root, bundle);
    var wk = root.querySelector("#m-week-rows");
    if (wk) wk.addEventListener("click", function (e) {
      var b = e.target.closest("[data-m-row-session]");
      if (b) openRow(bundle, b);
    });
  }

  function mount(kind) {
    var root = document.getElementById("m-main");
    if (!root) return;
    root.innerHTML = '<div class="m-skel"></div><div class="m-skel"></div><div class="m-skel"></div>';
    var last = null;
    function go(bundle) {
      if (bundle) last = bundle;
      if (!last) return;
      MStore.listOutbox().then(function (ops) { render(root, last, ops, kind); });
    }
    MStore.getBundle().then(function (row) { go(row && row.payload); });
    global.addEventListener("pc:bundle", function (e) { go(e.detail); });
    global.addEventListener("pc:sync", function () { go(); });
    global.addEventListener("online", function () { go(); });
    global.addEventListener("offline", function () { go(); });
    var startY = 0;
    document.addEventListener("touchstart", function (e) { startY = e.touches[0].clientY; }, { passive: true });
    document.addEventListener("touchend", function (e) {
      if (global.scrollY === 0 && startY && e.changedTouches[0].clientY - startY > 60) MSync.refreshBundle();
    });
  }

  global.MHome = { mount: function () { mount("home"); }, mountRace: function () { mount("race"); }, render: render, raceHtml: raceHtml };
})(window);
