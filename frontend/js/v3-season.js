/* V3 Season tab, plan-settings drawer, race modal. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var csrfFetch = function (url, opts) {
    if (global.AppCommon && global.AppCommon.fetchWithCsrf) return global.AppCommon.fetchWithCsrf(url, opts);
    return fetch(url, Object.assign({ credentials: "same-origin" }, opts || {}));
  };
  var SEASON_API = "/api/season";
  var OVERVIEW_API = "/api/v2/season/overview";
  var SEASON_UI_API = "/api/v2/season/ui";
  var LOAD_PLAN_API = "/api/load-plan";
  var LOAD_PLAN_PREVIEW = "/api/load-plan/preview";
  var LOAD_PLAN_APPLY = "/api/load-plan/apply";
  var PLAN_SETTINGS_API = "/api/plan-settings";
  var RACES_API = "/api/races";
  var WEEK_DRAFT_API = "/api/week-draft";
  var WEEK_DRAFT_PREVIEW = "/api/week-draft/preview";
  var PHASE = {
    build: "Build", easier: "Deload", mini_taper: "Mini-taper", recovery: "Recovery",
    blocked: "Blocked", peak: "Peak", taper: "Taper", race_week: "Race week"
  };
  var ROLE_CYCLE = ["run", "quality", "long", "strength", "rest"];
  var DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  var DIST_CHIPS = [
    { km: 5, label: "5K" }, { km: 10, label: "10K" },
    { km: 21.1, label: "21.1 km" }, { km: 42.2, label: "42.2 km" }
  ];
  var RPE_IF = [
    { rpe: 5, label: "easy long", if: "0.72" },
    { rpe: 6, label: "steady", if: "0.76" },
    { rpe: 7, label: "MP work", if: "0.80" },
    { rpe: 8, label: "marathon race", if: "0.80" },
    { rpe: 9, label: "half race", if: "0.90" }
  ];
  var PHASE_COLOR = {
    build: "#1f3b8a", easier: "#1f3b8a", peak: "#0b1530", mini_taper: "#8ba7e6",
    recovery: "#c3cbdb", blocked: "#c3cbdb", taper: "#f2c99a", race_week: "#f2c99a",
    Build: "#1f3b8a", Easier: "#1f3b8a", Deload: "#1f3b8a", Peak: "#0b1530", "Mini-taper": "#8ba7e6",
    Recovery: "#c3cbdb", Blocked: "#c3cbdb", Taper: "#f2c99a", "Race week": "#f2c99a"
  };
  var state = {
    season: null, plan: null, settings: null, startingCtl: 41, previewTimer: 0, raceDraft: null,
    overview: null, selectedRaceId: null, hoverWeek: null, gearOpen: false, dirty: false,
    savedSettings: null, weeksTable: false, hoverTimer: 0, histAll: false, addFor: null
  };

  function tab() {
    var q = new URLSearchParams(location.search);
    return q.get("tab") === "status" ? "status" : "season";
  }

  function parseClock(s) {
    var raw = String(s == null ? "" : s).trim();
    if (!raw) return null;
    var p = raw.split(":");
    if (p.length === 3) {
      return (parseInt(p[0], 10) || 0) * 3600 + (parseInt(p[1], 10) || 0) * 60 + (parseInt(p[2], 10) || 0);
    }
    if (p.length === 2) return (parseInt(p[0], 10) || 0) * 60 + (parseInt(p[1], 10) || 0);
    var n = parseInt(raw, 10);
    return isNaN(n) ? null : n;
  }

  function clock(sec) {
    if (sec == null || sec === "" || isNaN(sec)) return "—";
    sec = Math.max(0, Math.round(Number(sec)));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    if (h) return h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
    return m + ":" + String(s).padStart(2, "0");
  }

  function fmtDay(iso) {
    if (!iso) return "";
    var p = String(iso).slice(0, 10).split("-");
    if (p.length < 3) return String(iso);
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return parseInt(p[2], 10) + " " + months[parseInt(p[1], 10) - 1];
  }

  function distKm(km) {
    if (km == null || km === "") return "";
    var n = Number(km);
    if (!isFinite(n)) return "";
    return (Math.round(n * 10) / 10).toFixed(n % 1 ? 1 : (n === Math.round(n) ? 0 : 1)).replace(/\.0$/, "") + (n === Math.round(n) && n !== 5 && n !== 10 ? (n % 1 ? "" : "") : "");
  }

  function kmLabel(km) {
    if (km == null) return "";
    var n = Number(km);
    if (!isFinite(n)) return "";
    if (n >= 20.5 && n <= 21.6) return "21.1 km";
    if (n >= 41.5 && n <= 42.6) return "42.2 km";
    var one = Math.round(n * 10) / 10;
    return (one % 1 === 0 ? String(Math.round(one)) : one.toFixed(1)) + " km";
  }

  function phaseWords(w) {
    if (!w) return "";
    if (w.phase_label) return w.phase_label;
    return PHASE[w.phase] || String(w.phase || "").replace(/_/g, " ");
  }

  function priColor(p) {
    if (p === "A") return "#0b1530";
    if (p === "B") return "#b45309";
    return "#0f766e";
  }

  function rpeChipClass(n) {
    n = parseInt(n, 10) || 0;
    if (n <= 3) return "v3-rpe v3-rpe--easy";
    if (n <= 6) return "v3-rpe v3-rpe--mod";
    return "v3-rpe v3-rpe--hard";
  }

  function badgeHtml(pri, done) {
    var bg = done && pri === "A" ? "#8792a8" : priColor(pri);
    var fg = pri === "A" && !done ? "#e4ff52" : "#fff";
    return '<span class="v3-pr" style="background:' + bg + ";color:" + fg + '">' + esc(pri || "?") + "</span>";
  }

  function skeleton() {
    var root = document.getElementById("v3-season-root");
    if (!root) return;
    root.innerHTML = '<div class="v3-v4 v3-skel" aria-busy="true"><div class="v3-v4-split"><section class="rv-card" style="min-height:280px"></section><section class="rv-card" style="min-height:280px"></section></div><section class="rv-card" style="min-height:320px"></section></div>';
  }

  function raceCard(r) {
    var done = !!(r.done || r.status === "done" || r.result_sec || r.chip_time_sec || r.actual_time_seconds);
    var pri = r.priority || "A";
    var rpeN = r.planned_rpe;
    var rpe = done ? "done" : ("RPE " + (rpeN != null ? rpeN : ""));
    var target = clock(r.target_sec || r.goal_sec || r.goal_time_seconds);
    var tss = r.race_tss_estimate != null ? Math.round(r.race_tss_estimate) : (r.race_tss != null ? Math.round(r.race_tss) : "—");
    var estSec = r.status_estimate_sec;
    var est = pri === "C" ? "" : clock(estSec);
    var gap = (estSec != null && (r.target_sec || r.goal_sec || r.goal_time_seconds))
      ? Number(estSec) - Number(r.target_sec || r.goal_sec || r.goal_time_seconds)
      : null;
    var estColor = gap == null ? "" : (gap <= 0 ? "#15803d" : "#b91c1c");
    var note = r.plan_note || "";
    if (!note && pri === "A" && !done) note = "Peak + 3-week taper";
    if (!note && pri === "B" && !done) note = "5-day mini-taper · recalibrates";
    var meta = [fmtDay(r.race_date)];
    if (r.distance_km != null) meta.push(kmLabel(r.distance_km));
    var cardCls = "v3-rc";
    if (pri === "B" && !done) cardCls += " v3-rc--b";
    if (pri === "A" && !done) cardCls += " v3-rc--a";
    if (done) cardCls += " v3-rc--done";
    var rightLabel = done ? "Result" : (pri === "C" ? "TSS" : "Est · TSS");
    var rightVal = done
      ? '<b class="v3-big" style="color:#b91c1c">' + clock(r.result_sec || r.chip_time_sec || r.actual_time_seconds) + "</b>"
      : (pri === "C"
        ? '<b><span class="v3-ts">' + esc(String(tss)) + "</span></b>"
        : '<b><span style="color:' + estColor + '">' + esc(est) + '</span> <span class="v3-ts">' + esc(String(tss)) + "</span></b>");
    var g = r.estimate_guard || (r.estimate && r.estimate.guard) || null;
    var guardHtml = "";
    if (g && g.applied && !done && pri !== "C") {
      var hms = function (x) { return clock(x); };
      var tip = "Uncapped " + hms(g.uncapped_sec) + " · best recent marathon-equivalent " + hms(g.best_equiv_sec) +
        " · floor " + hms(g.floor_sec) + ". Lifts after a " + g.long_run_km + " km run is logged.";
      guardHtml = '<span class="v3-rp" data-estimate-guard title="' + esc(tip) + '">' + esc(g.note || "Capped by recent results") + "</span>";
    }
    return (
      '<button type="button" class="' + cardCls + '" data-race-id="' + esc(r.id) + '">' +
      '<span class="v3-rt">' + badgeHtml(pri, done) + '<span class="v3-rn">' + esc(r.name) + "</span>" +
      '<span class="' + (done ? "v3-rpe" : rpeChipClass(rpeN)) + '">' + esc(rpe) + "</span></span>" +
      '<span class="v3-rm">' + esc(meta.join(" · ")) + "</span>" +
      '<span class="v3-tg3"><span class="v3-tv"><i>Target</i><b class="v3-big">' + esc(target) + "</b></span>" +
      '<span class="v3-tv v3-tr"><i title="Time × intensity² × 100. RPE 5 = 0.72, 6 = 0.76, 7–8 = 0.80, 9 = 0.90.">' +
      rightLabel + "</i>" + rightVal + "</span></span>" +
      (note && !done ? '<span class="v3-rp">' + esc(note) + "</span>" : "") +
      guardHtml +
      "</button>"
    );
  }

  // BB-4: warnings come from the backend (race_warnings owner); this only draws them.
  function raceWarningsHtml() {
    var by = ov().race_warnings || {};
    var items = [];
    Object.keys(by).forEach(function (id) {
      (by[id].warnings || []).forEach(function (w) { items.push(w); });
    });
    if (!items.length) return "";
    var seen = {};
    return items.filter(function (w) { var k = w.rule + "|" + (w.earlier_id || "") + "|" + (w.later_id || ""); if (seen[k]) return false; seen[k] = 1; return true; })
      .sort(function (x, y) { return (x.level === "red" ? 0 : 1) - (y.level === "red" ? 0 : 1); })
      .map(function (w) {
        return '<div class="v3-warn v3-warn--' + esc(w.level) + '" data-race-warning="' + esc(w.rule) + '"><span class="v3-chip-check">' +
          (w.level === "red" ? "check" : "watch") + "</span><span>" + esc(w.text) + "</span></div>";
      }).join("");
  }

  // V-3: habit targets of a base week, as given by the overview (owner: base_targets).
  function baseTipHtml(w) {
    var t = w && w.base_targets;
    if (!t) return "";
    var bits = [t.run_count + " runs", t.z2_minutes + " Z2 min", t.strides_sessions + " strides", t.strength_sessions + " strength"];
    if (t.km) bits.push(t.km + " km");
    return '<div class="v3-mono" data-base-tip style="color:#e4ff52">Base targets · ' + esc(bits.join(" · ")) + "</div>";
  }

  function ov() { return state.overview || {}; }
  (function () { try { var q = new URLSearchParams(location.search).get("race"); if (q) state.selectedRaceId = q; } catch (e) { /* no URL params */ } })();
  // BB-6: the backend's warning level for a race (race_warnings owner), drawn as a mark with an icon and a word.
  /* #2384 phones and tablets (1024 px and narrower): charts are drawn for the real width, not scaled down. */
  function isNarrow() { return window.innerWidth <= 1024; }
  function chartPx() {
    var root = document.getElementById("v3-season-root");
    var w = root && root.clientWidth ? root.clientWidth : window.innerWidth;
    return Math.max(280, Math.min(w, window.innerWidth) - 36);
  }

  function warnMark(id) {
    var w = (ov().race_warnings || {})[id];
    return w && w.level && global.SeasonReadiness ? global.SeasonReadiness.levelMark(w.level) : "";
  }

  function listedRaces() {
    return (ov().races || collectSeasonRaces());
  }

  function selectedRace() {
    var races = listedRaces();
    var id = state.selectedRaceId;
    var found = races.filter(function (r) { return r.id === id; })[0];
    if (found && (showCompleted() || !found.done)) return found;
    var nextA = races.filter(function (r) { return r.priority === "A" && !r.done; })[0];
    var upcoming = races.filter(function (r) { return !r.done; });
    return nextA || upcoming[0] || races[races.length - 1] || null;
  }

  /* #2384 phones: the load chart opens with this week in view. */
  function scrollChartToNow() {
    if (!isNarrow()) return;
    var tl = document.querySelector(".v3-tl-scroll"), td = tl && tl.querySelector('line[stroke-dasharray="3 3"]');
    if (td) tl.scrollLeft = Math.max(0, td.x1.baseVal.value - 120);
    var sc = document.querySelector(".v3-plan-card .v3-chart-scroll");
    var band = sc && sc.querySelector("[data-this-week]");
    if (!band) return;
    var svg = sc.querySelector("svg"), vb = svg.viewBox.baseVal;
    var k = svg.getBoundingClientRect().width / vb.width;
    sc.scrollLeft = Math.max(0, band.x.baseVal.value * k - 36);
  }
  var narrowWas = null, narrowTimer = null;
  window.addEventListener("resize", function () {
    clearTimeout(narrowTimer);
    narrowTimer = setTimeout(function () {
      var n = isNarrow(), w = window.innerWidth;
      if (narrowWas === null) { narrowWas = n; state._lastW = w; return; }
      if ((n !== narrowWas || (n && Math.abs(w - (state._lastW || w)) > 40)) && ov().weeks) { narrowWas = n; state._lastW = w; renderSeason(); }
    }, 200);
  });

  function renderSeason() {
    var root = document.getElementById("v3-season-root");
    if (!root) return;
    var current = ov().current || {};
    var weeks = ov().weeks || (state.plan && state.plan.weeks) || [];
    var applied = (ov().summary && ov().summary.applied_to_training_at) || (state.plan && state.plan.applied_on);
    var range = (current.start || (state.plan && state.plan.season_start))
      ? (fmtDay(current.start || state.plan.season_start) + " → " + fmtDay(current.end || state.plan.season_end))
      : "";
    var sel = selectedRace();
    if (sel) state.selectedRaceId = sel.id;
    root.innerHTML =
      '<div class="v3-v4">' +
      renderPlanCard(weeks, range, applied) +
      '<div class="v3-v4-cols" id="v3-v4-cols">' +
      '<div class="v3-v4-col v3-v4-col--l">' + renderRaceList() + renderQualityLadders() + "</div>" +
      '<div class="v3-v4-col v3-v4-col--r">' + renderRaceDetail(sel) +
      '<section class="rv-card v3-card v3-gl" id="v3-goal-ladder"><span class="rv-label">Goal ladder</span><p class="v3-sm">Loading\u2026</p></section></div>' +
      "</div></div>";
    narrowWas = isNarrow(); state._lastW = window.innerWidth;
    bindV4();
    scrollChartToNow();
    if (global.SeasonReadiness && sel) global.SeasonReadiness.mount(sel, { reload: function () { return load(); } });
    loadGoalLadder();
    wireQualityLadders();
    syncRaceCardHeight();
    fitColumns();
  }

  // X-8: one collapsed chip ("⚠ 2 checks ›") instead of a banner per week. Text comes from the backend.
  function renderPlanWarnings() {
    var plan = state.plan || {};
    var items = plan.checks || (plan.warnings || []).map(function (m) { return { text: m }; });
    if (!items.length) return "";
    var n = items.length;
    var open = !!state.checksOpen;
    return '<div class="v3-checks" data-plan-checks>' +
      '<button type="button" class="v3-checks-chip" data-checks-toggle aria-expanded="' + (open ? "true" : "false") + '">' +
      "\u26A0 " + n + (n === 1 ? " check" : " checks") + " \u203A</button>" +
      '<ul class="v3-checks-list"' + (open ? "" : " hidden") + ">" +
      items.map(function (c) {
        return '<li title="' + esc(c.detail || "") + '">' + esc(c.text) + "</li>";
      }).join("") + "</ul></div>";
  }

  function legendHidden() { return isNarrow() && !state.legendOpen; }
  function legendToggle() {
    if (!isNarrow()) return "";
    return '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm v3-legend-btn" data-legend-toggle aria-expanded="' +
      (state.legendOpen ? "true" : "false") + '">Legend</button>';
  }

  function renderPlanCard(weeks, range, applied) {
    return '<section class="rv-card v3-card v3-plan-card" style="position:relative">' +
      '<div class="v3-card-h"><div class="v3-card-h-col"><span class="rv-label">Season &amp; load plan' +
      (range ? ' <span class="v3-range">· ' + esc(range) + "</span>" : "") + "</span>" +
      '<span class="rv-subtitle">Each season ends on its A race. Hover a week to see its sessions. Click to open it in Training.</span></div>' +
      '<div class="v3-card-h-actions">' +
      (applied ? '<span class="v3-applied">Applied to Training · ' + esc(fmtDay(applied)) + "</span>" : "") +
      '<button type="button" class="v3-gear' + (state.gearOpen ? " is-open" : "") + (state.dirty ? " is-dirty" : "") +
      '" id="v3-gear" aria-label="Load plan settings" aria-expanded="' + (state.gearOpen ? "true" : "false") +
      '"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0 1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l-.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06.06a2 2 0 1 1 2.83 2.83l.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg></button></div></div>' +
      renderPlanWarnings() +
      renderTimeline() +
      '<div class="v3-chart-block"><div class="v3-chart-scroll">' + renderPlanChart(weeks) + '</div>' +
      legendToggle() +
      '<div class="v3-legend"' + (legendHidden() ? " hidden" : "") + ">" +
      '<span class="v3-k"><i class="v3-sw" style="background:#6b7280"></i>done (past)</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--dash"></i>planned (past)</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#374151"></i>race done</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#FF6F3C"></i>done this week</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--stripe"></i>still planned</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--race"></i>race ahead</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#0F4C81"></i>planned training</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#7aa6d6"></i>planned race</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#e3f6dc"></i>+50 / <i class="v3-sw" style="background:#fde4e4"></i>\u221218 done vs plan</span></div></div>' +
      renderOutcome(weeks) +
      (state.weeksTable ? renderWeeksTable(weeks) : "") +
      (state.gearOpen ? renderCalibratePopover() : "") +
      "</section>";
  }

  function collectSeasonRaces() {
    var seasons = (state.season && state.season.seasons) || [];
    var idx = 0;
    seasons.forEach(function (s, i) { if (s.is_current) idx = i; });
    var out = [];
    var seen = {};
    seasons.forEach(function (s, i) {
      if (i !== idx && i !== idx - 1) return;
      (s.races || []).forEach(function (r) {
        if (r.id && seen[r.id]) return;
        if (r.id) seen[r.id] = true;
        out.push(r);
      });
    });
    out.sort(function (a, b) {
      var ad = a.done || a.status === "done" ? 0 : 1;
      var bd = b.done || b.status === "done" ? 0 : 1;
      if (ad !== bd) return ad - bd;
      return String(a.race_date) < String(b.race_date) ? -1 : 1;
    });
    return out;
  }

  function parkProjection() {
    var wrap = document.getElementById("v2-perf-projection-wrap");
    if (wrap) wrap.hidden = true;
  }

  function showCTargets() {
    return !!(ov().ui && ov().ui.show_c_race_targets);
  }

  function showCompleted() {
    return true; // toggle removed (#2069); the History tab lists them.
  }

  function visibleRaces() {
    var races = listedRaces();
    if (showCompleted()) return races;
    return races.filter(function (r) { return !r.done; });
  }

  function tssChip(r) {
    var n = r.tss != null ? Math.round(r.tss) : (r.race_tss_estimate != null ? Math.round(r.race_tss_estimate) : "");
    if (n === "") return "";
    var real = r.tss_source === "real" || r.done;
    return '<span class="v3-ts' + (real ? " v3-ts--real" : "") + '">' + esc(String(n)) + "</span>";
  }

  function errPct(v) {
    if (v == null) return "";
    return (v > 0 ? "+" : (v < 0 ? "\u2212" : "")) + Math.abs(v).toFixed(1) + "%";
  }

  function histRowHtml(r, sel) {
    var ran = r.chip_time_seconds != null || r.result_sec != null;
    var cls = "v3-rl-row v3-hist-row" + (sel && sel.id === r.id ? " is-on" : "") + (ran ? "" : " is-dns");
    var chip = ran ? esc(r.chip_time || r.result_time || clock(r.result_sec)) : "DNS";
    var bc = r.estimate_source === "backcast"
      ? '<span class="v3-bc" tabindex="0" role="img" aria-label="Backcast estimate" title="Backcast: the estimate was not stored before the race">b</span>' : "";
    var est = r.estimate ? esc(r.estimate) + bc : "\u2014";
    var use = r.has_calibration
      ? '<button type="button" class="v3-tgl v3-use' + (r.calibration_excluded ? "" : " on") + '" role="switch" aria-checked="' + (r.calibration_excluded ? "false" : "true") +
        '" title="' + (r.calibration_used ? "Used for estimate \u00b7 " + Number(r.calibration_weight).toFixed(1) : (r.calibration_excluded ? "Not used for the estimate" : "Counts towards your race estimate")) +
        '" aria-label="Use ' + esc(r.name) + ' in your race estimate" data-use-race="' + esc(r.id) + '" data-excluded="' + (r.calibration_excluded ? "1" : "0") + '"></button>'
      : '<span class="v3-use-none" title="No calibration for this race">\u2014</span>';
    var err = r.estimate_error_pct != null ? esc(errPct(r.estimate_error_pct)) : "\u2014";
    return '<div class="' + cls + '" data-select-race="' + esc(r.id) + '" role="button" tabindex="0">' +
      '<span class="v3-hs-date v3-mono">' + esc(r.date_label || fmtDay(r.date || r.race_date)) + "</span>" +
      '<span class="v3-rl-name"><b title="' + esc(r.name) + '">' + esc(r.name) + '</b><span class="v3-rm v3-rl-meta">' + esc(kmLabel(r.distance_km)) + ' · <button type="button" class="v3-link v3-hist-cmp" data-compare-race="' + esc(r.id) + '" aria-label="Compare ' + esc(r.name) + ' with another race">Compare</button></span></span>' +
      '<span class="v3-mono v3-rl-result">' + chip + "</span>" +
      '<span class="v3-mono v3-hs-est">' + est + "</span>" +
      '<b class="v3-hist-err v3-mono">' + err + "</b>" +
      '<span class="v3-hs-use">' + use + "</span></div>";
  }

  function raceRowHtml(r, sel, hoverId, gc) {
    var done = !!r.done;
    var pri = r.priority || "A";
    var on = sel && sel.id === r.id;
    var hl = hoverId && hoverId === r.id;
    var cls = "v3-rl-row";
    if (on) cls += " is-on";
    else if (pri === "B" && !done) cls += " is-b";
    else if (pri === "A" && !done) cls += " is-a";
    if (done) cls += " is-done";
    if (hl) cls += " is-hover";
    var time = done
      ? '<span class="v3-mono v3-rl-result">' + esc(r.result_time || clock(r.result_sec)) + "</span>"
      : (pri === "C" && !showCTargets()
        ? '<span class="muted" style="font-size:12px">' + esc(r.run_as || r.role || "long run") + "</span>"
        : '<span class="v3-mono" style="font-weight:700">' + esc(r.goal_time || clock(r.goal_sec)) + "</span>");
    var estInner = "";
    if (!done && pri !== "C") {
      estInner = '<span class="v3-mono" style="font-weight:700;color:' +
        ((r.estimate_sec != null && r.goal_sec != null && r.estimate_sec > r.goal_sec) ? "#b91c1c" : (on ? "#e4ff52" : "#0b1530")) +
        '">' + esc(r.estimate || clock(r.estimate_sec)) + "</span>";
    }
    var rpe = done
      ? '<span class="v3-rpe">done</span>'
      : '<span class="' + rpeChipClass(r.planned_rpe) + '">RPE ' + esc(String(r.planned_rpe)) + "</span>";
    var extra = "";
    if (gc && gc.race_id === r.id) {
      extra = '<div class="v3-gc-inline">Est ' + esc(clock(gc.gap_sec)) + ' slower than goal · <a href="#v3-goal-check" class="v3-lk" data-scroll-goal>Review goal ›</a></div>';
    }
    var meta = (r.date_label || fmtDay(r.date || r.race_date)) + " · " + kmLabel(r.distance_km);
    /* #2384 phones and tablets: line 2 = date, distance, goal or estimate, warning mark. */
    var goalEst = done ? "" : (pri === "C" ? "" : (r.estimate || r.estimate_sec != null ? "Est " + esc(r.estimate || clock(r.estimate_sec)) : (r.goal_time || r.goal_sec ? "Goal " + esc(r.goal_time || clock(r.goal_sec)) : "")));
    var m2 = '<span class="v3-rm v3-rl-m2">' + esc(meta) + (goalEst ? " · " + goalEst : "") + warnMark(r.id) + "</span>";
    return '<div class="' + cls + '" data-select-race="' + esc(r.id) + '" data-edit-race="1" role="button" tabindex="0" title="' + esc(r.name) + '">' +
      '<span class="v3-rl-name"><span class="v3-rl-name-line">' + badgeHtml(pri, done) +
      "<b title=\"" + esc(r.name) + "\">" + esc(r.name) + "</b>" + warnMark(r.id) + "</span>" +
      '<span class="v3-rm v3-rl-meta">' + esc(meta) + " · " + rpe + "</span>" + m2 + "</span>" +
      '<span class="v3-rl-time">' + time + "</span>" +
      '<span class="v3-rl-est">' + estInner + "</span>" +
      '<span class="v3-rl-tss">' + tssChip(r) + "</span>" +
      '<button type="button" class="v3-rl-consult" data-race-consult="' + esc(r.id) + '" aria-label="Consult" title="Copy 3 months, including race and PB points, for Claude"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg></button></div>' + extra;
  }

  function lastLine(l) {
    if (!l) return "No scored session yet";
    var ex = l.reps_total ? l.reps_on_target + "/" + l.reps_total + " reps on target" : (l.execution_pct != null ? l.execution_pct + "% executed" : "scored");
    var rpe = l.rpe != null ? " · RPE " + l.rpe + " vs plan " + l.planned_rpe : "";
    return l.step + " · " + l.date_label + " · " + ex + rpe;
  }

  function nextLine(l) {
    var n = l.next_planned;
    if (n) return "Next planned " + n.date_label + " · " + n.state;
    return l.not_planned_reason || "Not planned yet";
  }

  // One ladder component, shared by Performance › Season and Plan settings › Advanced (board 21a).
  // Every figure and every decision comes from the API; nothing is computed here.
  function ladderBannerHtml(b) {
    var rows = Object.keys(b.sessions || {}).map(function (k) {
      return (b.sessions[k] || []).slice(0, 1).map(function (x) {
        return '<li><b>' + esc(b.steps[k]) + "</b> from " + esc(x.name) + " · " + esc(x.date) + " · " + esc(x.reps) + "</li>";
      }).join("");
    }).join("");
    return '<div class="v3-ql-banner" role="status"><div class="v3-ql-bt"><b>' + esc(b.text) + "</b>" +
      (rows ? '<ul class="v3-ql-based">' + rows + "</ul>" : '<span class="v3-ql-src">' + esc((b.sources || []).join(" · ")) + "</span>") + "</div>" +
      '<span class="v3-ql-acts"><button type="button" class="rv-btn rv-btn--text" data-lq-change>Adjust</button>' +
      '<button type="button" class="rv-btn rv-btn--primary rv-btn--sm" data-lq-confirm>Confirm all</button></span></div>';
  }

  function ladderLastText(l) {
    if (l.last) return "Last: " + l.last.date_label + (l.last.name ? " \u00b7 " + l.last.name : "");
    var sf = l.plan && l.plan.suggested_from;
    return sf ? "Suggested from " + fmtDay(sf) : "No session yet";
  }

  function ladderStatusHtml(l) {
    var p = l.plan || {};
    var cur = (l.steps.filter(function (x) { return x.id === l.current; })[0] || {}).id || l.current;
    if (p.status === "in_plan") {
      return '<a class="v3-ql-status is-in" href="/training-log?tab=plan&week=' + esc(p.week_start || "") + '&highlight=' + esc(p.date || "") + '">\u2713 In plan \u00b7 ' + esc(p.date_label) + "</a>";
    }
    if (p.status === "priority") {
      return '<span class="v3-ql-status is-prio">\u2713 First in next draft</span><button type="button" class="v3-lk" data-lq-undo>Undo</button>';
    }
    return '<button type="button" class="rv-btn rv-btn--primary rv-btn--sm v3-ql-add" data-lq-add="' + esc(l.slot) + '" data-step="' + esc(cur) + '" aria-haspopup="dialog">+ Add to plan</button>';
  }

  function ladderRowHtml(l) {
    var nodes = l.steps.map(function (s) {
      return '<button type="button" class="v3-ql-step ' + esc(s.status) + '" data-lq-step="' + esc(s.id) + '" data-slot="' + esc(l.slot) +
        '" aria-expanded="false" title="' + esc(s.label || "") + '"><i>' + esc(s.id) + "</i></button>";
    }).join("");
    var curStep = l.steps.filter(function (x) { return x.id === l.current; })[0] || {};
    var d = curStep.detail || {};
    return '<div class="v3-ql-row" data-slot="' + esc(l.slot) + '">' +
      '<div class="v3-ql-name"><b>' + esc(l.title || l.slot) + "</b><span>" + esc(ladderLastText(l)) + "</span></div>" +
      '<div class="v3-ql-track">' + nodes + "</div>" +
      '<div class="v3-ql-foot"><div class="v3-ql-cur-line"><b>' + esc(d.title || l.now_text) + "</b>" + (d.at ? '<span class="v3-mono">' + esc(d.at) + "</span>" : "") + "</div>" +
      '<div class="v3-ql-stat">' + ladderStatusHtml(l) + "</div></div>" +
      '<div class="v3-ql-detail" role="dialog" hidden></div></div>';
  }

  function ladderSummaryHtml(q) {
    if (!q || !(q.ladders || []).length) return "";
    return (q.banner ? ladderBannerHtml(q.banner) : "") + q.ladders.map(ladderRowHtml).join("") +
      '<p class="v3-ql-rules" id="v3-ql-rules" hidden>' + esc(q.rules || "") + "</p>";
  }

  // Add to plan (#2336): Next draft (default) or This week. What This week replaces and why it is off come from the API.
  function addToPlanPopover(root, btn, reload, fail) {
    var slot = btn.getAttribute("data-lq-add"), step = btn.getAttribute("data-step");
    var row = btn.closest(".v3-ql-row"), box = row.querySelector(".v3-ql-detail");
    if (!box.hidden && box.getAttribute("data-add") === slot) { box.hidden = true; return; }
    box.setAttribute("data-add", slot); box.removeAttribute("data-step");
    box.classList.add("v3-ql-add-pop");
    box.innerHTML = '<p class="v3-sm">Loading\u2026</p>'; box.hidden = false;
    csrfFetch("/api/plan/session-priority/options?slot=" + encodeURIComponent(slot) + "&step=" + encodeURIComponent(step))
      .then(function (r) { if (!r.ok) throw new Error("opts"); return r.json(); })
      .then(function (o) {
        var tw = o.this_week || {};
        var twSub = tw.available
          ? (tw.replaces ? "Replaces " + esc(tw.replaces.title) + " on " + esc(tw.replaces.label) + ". You see it as a draft first." : "Goes in a free quality place. You see it as a draft first.")
          : esc(tw.reason || "Not possible this week.");
        box.innerHTML = '<div class="v3-ql-pophead"><b>Add ' + esc(step) + " " + esc(row.querySelector(".v3-ql-name b").textContent) + '</b></div>' +
          '<label class="v3-ql-opt"><input type="radio" name="ap-' + esc(slot) + '" value="next" checked><span><b>Next draft, first priority</b><small>The next draft places ' + esc(step) + ' first, then fills the rest.</small></span></label>' +
          '<label class="v3-ql-opt' + (tw.available ? "" : " is-off") + '"><input type="radio" name="ap-' + esc(slot) + '" value="week"' + (tw.available ? "" : " disabled") + '><span><b>This week</b><small>' + twSub + "</small></span></label>" +
          '<div class="v3-ql-popact"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-ap-cancel>Cancel</button><button type="button" class="rv-btn rv-btn--lime" data-ap-go>Add</button></div>';
        box.querySelector("[data-ap-cancel]").onclick = function () { box.hidden = true; btn.focus(); };
        box.querySelector("[data-ap-go]").onclick = function () {
          var which = box.querySelector("input:checked").value;
          var body = { slot: slot, step: step };
          if (which === "week" && tw.week_start) body.week = tw.week_start;
          csrfFetch("/api/plan/session-priority", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
            .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
            .then(function (x) {
              if (!x.ok) { box.querySelector(".v3-ql-popact").insertAdjacentHTML("beforebegin", '<p class="v3-ql-err" role="alert">' + esc((x.j && (x.j.reason || (typeof x.j.detail === "string" && x.j.detail))) || "Could not add it.") + "</p>"); return; }
              if (which === "week" && x.j.proposed) {
                location.href = "/training-log?tab=plan&week=" + encodeURIComponent(x.j.week_start) + "&highlight=" + encodeURIComponent(x.j.date);
              } else reload();
            }).catch(fail);
        };
        var first = box.querySelector("input:checked"); if (first) first.focus();
      }).catch(function () { box.innerHTML = '<p class="v3-ql-err" role="alert">Could not load the options. Nothing was changed.</p>'; });
  }

  function ladderWire(root, q, reload) {
    function post(slot, step) {
      return csrfFetch("/api/plan/ladder-state", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(step ? { slot: slot, step: step } : { slot: slot }) }).then(function (r) { if (!r.ok) throw new Error("ladder"); });
    }
    function fail() { var m = root.querySelector(".v3-ql-msg"); if (m) m.textContent = "Could not save. Nothing was changed."; }
    var c = root.querySelector("[data-lq-confirm]");
    if (c) c.onclick = function () {
      Promise.all(Object.keys(q.banner.steps).map(function (k) { return post(k, q.banner.steps[k]); })).then(reload).catch(fail);
    };
    root.querySelectorAll("[data-lq-undo]").forEach(function (u) {
      u.onclick = function () {
        csrfFetch("/api/plan/session-priority", { method: "DELETE" }).then(function (r) { if (!r.ok) throw new Error("undo"); }).then(reload).catch(fail);
      };
    });
    root.querySelectorAll("[data-lq-add]").forEach(function (b) {
      b.onclick = function () { addToPlanPopover(root, b, reload, fail); };
    });
    var ch = root.querySelector("[data-lq-change]");
    if (ch) ch.onclick = function () { var f = root.querySelector("[data-lq-step]"); if (f) f.focus(); };
    root.querySelectorAll("[data-lq-step]").forEach(function (b) {
      b.onclick = function () {
        var slot = b.getAttribute("data-slot"), id = b.getAttribute("data-lq-step");
        var l = q.ladders.filter(function (x) { return x.slot === slot; })[0];
        var st = l.steps.filter(function (x) { return x.id === id; })[0];
        var box = b.closest(".v3-ql-row").querySelector(".v3-ql-detail");
        if (!box.hidden && box.getAttribute("data-step") === id && !box.getAttribute("data-add")) { box.hidden = true; b.setAttribute("aria-expanded", "false"); return; }
        box.setAttribute("data-step", id); box.removeAttribute("data-add"); box.classList.remove("v3-ql-add-pop");
        box.innerHTML = '<div class="v3-ql-pophead"><b>' + esc(id) + " · " + esc(st.detail.title) + '</b><span class="v3-ql-popmeta">' +
          esc(st.detail.minutes) + " min · " + esc(st.detail.km) + ' km</span></div><ul>' +
          st.detail.lines.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" +
          (st.status === "current" && !l.unconfirmed ? '<span class="v3-ql-cur">Current step</span>' : '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-lq-set>Set as current step</button>');
        box.hidden = false;
        b.setAttribute("aria-expanded", "true");
        var set = box.querySelector("[data-lq-set]");
        if (set) set.onclick = function () { post(slot, id).then(reload).catch(fail); };
      };
    });
  }

  function renderQualityLadders() {
    var q = ov().quality_ladders || {};
    if (!(q.ladders || []).length) return "";
    return '<section class="rv-card v3-card v3-ql" id="v3-quality-ladders"><div class="v3-ql-hd"><h2 class="rv-label v3-ql-title">Quality ladders</h2>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-ql-how" aria-expanded="false" aria-controls="v3-ql-rules">How steps move</button></div>' + ladderSummaryHtml(q) +
      '<span class="v3-xs v3-ql-msg" role="status"></span></section>';
  }

  function wireQualityLadders() {
    var root = document.getElementById("v3-quality-ladders");
    if (!root) return;
    ladderWire(root, ov().quality_ladders, function () { return load(); });
    var how = root.querySelector("#v3-ql-how"), rules = root.querySelector("#v3-ql-rules");
    if (how && rules) how.onclick = function () {
      rules.hidden = !rules.hidden; how.setAttribute("aria-expanded", rules.hidden ? "false" : "true"); fitColumns();
    };
  }

  function renderRaceList() {
    var savingHtml = state.saving ? '<p class="rv-subtitle" id="v3-saving" role="status">Saving…</p>' : "";
    return savingHtml + renderRaceListInner();
  }

  var HIST_LIMIT = 4;

  function raceTab(upcomingN) {
    var t = null;
    try { t = sessionStorage.getItem("v3-race-tab"); } catch (e) { /* private mode */ }
    if (t !== "upcoming" && t !== "history") t = null;
    if (!upcomingN) return "history";
    return t || "upcoming";
  }

  function setRaceTab(t) {
    try { sessionStorage.setItem("v3-race-tab", t); } catch (e) { /* private mode */ }
    state.histAll = false;
  }

  function renderRaceListInner() {
    var all = listedRaces();
    var upcoming = all.filter(function (r) { return !r.done; });
    var past = all.filter(function (r) { return r.done; }).sort(function (a, b) {
      return String(b.date || b.race_date) < String(a.date || a.race_date) ? -1 : 1;
    });
    var sel = selectedRace();
    var hoverId = state.hoverWeek && state.hoverWeek.race_id;
    var gc = (ov().goal_checks || [])[0];
    var onC = showCTargets();
    var tab = raceTab(upcoming.length);
    var tabs = '<div class="v3-rl-tabs" role="tablist" aria-label="Races">' + [["upcoming", "Upcoming", upcoming.length], ["history", "History", past.length]].map(function (t) {
      return '<button type="button" class="v3-rl-tab' + (tab === t[0] ? " is-on" : "") + '" role="tab" aria-selected="' + (tab === t[0]) + '" data-race-tab="' + t[0] + '">' +
        t[1] + " \u00b7 " + t[2] + "</button>";
    }).join("") + "</div>";
    var head, body, foot = "";
    if (tab === "history") {
      var shown = state.histAll ? past : past.slice(0, HIST_LIMIT);
      head = '<div class="v3-rl-head v3-hist-head"><span class="v3-hd">Date</span><span class="v3-hd">Race</span><span class="v3-hd">Chip</span><span class="v3-hd">Estimate</span><span class="v3-hd">Error</span><span class="v3-hd">Use</span></div>';
      body = shown.length ? shown.map(function (r) { return histRowHtml(r, sel); }).join("") : '<p class="rv-subtitle">No finished races yet.</p>';
      if (past.length > HIST_LIMIT) {
        foot = '<button type="button" class="v3-lk v3-show-all" id="v3-hist-all">' + (state.histAll ? "Show fewer" : "Show all " + past.length) + "</button>";
      }
      foot += '<p class="v3-xs v3-use-note">Use = counts towards your race estimate</p>';
    } else {
      head = '<div class="v3-rl-head"><span class="v3-hd">Race</span><span class="v3-hd">Time</span><span class="v3-hd">Est</span><span class="v3-hd v3-rl-tss">TSS</span><span class="v3-hd" aria-hidden="true"></span></div>';
      body = upcoming.length ? upcoming.map(function (r) { return raceRowHtml(r, sel, hoverId, gc); }).join("") : '<p class="rv-subtitle">No upcoming races. Add one.</p>';
    }
    return '<section class="rv-card v3-card v3-v4-races" id="v3-races"><div class="v3-card-h"><div class="v3-card-h-col"><span class="rv-label">Races</span>' +
      '<span class="rv-subtitle">Pick a race to see its plan and estimate.</span></div>' +
      '<div class="v3-card-h-actions"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-add-race">+ Add race</button></div></div>' +
      tabs +
      (tab === "upcoming" ? '<div class="v3-rl-toggles"><button type="button" class="v3-tgl v3-tgl-labeled' + (onC ? " on" : "") +
        '" role="switch" aria-checked="' + (onC ? "true" : "false") + '" id="v3-c-targets"><span class="v3-tk"></span><span class="v3-tgl-t">C-race targets</span></button></div>' : "") +
      head + '<div class="v3-rl-scroll">' + body + "</div>" + foot +
      '<div class="v3-rl-bottom">' +
      (tab === "upcoming" ? raceWarningsHtml() : "") +
      raceTssKey() +
      '<button type="button" class="v3-k-tip v3-tss-tip" tabindex="0" aria-label="How race time and TSS are counted" data-tip="Time is the finish for a completed race, or the goal for one still ahead. Race TSS = hours \u00d7 IF\u00b2 \u00d7 100. IF from planned RPE: 5 \u00b7 0.72 \u00b7 6 \u00b7 0.76 \u00b7 7 \u00b7 0.80 \u00b7 8 \u00b7 0.80 \u00b7 9 \u00b7 0.90. Real TSS replaces the estimate after the race.">?</button></div></div></section>';
  }

  function raceTssKey() {
    var t = ov().race_tss_totals || {};
    return '<div class="v3-tss-key"><span>Season race TSS \u00b7 ' + esc(String(t.done != null ? t.done : 0)) + " done \u00b7 " +
      esc(String(t.estimated != null ? t.estimated : 0)) + " still estimated</span>";
  }

  function basedOnLine(r) {
    var b = r.based_on;
    if (!b || !b.races || !b.races.length) return "";
    var parts = b.races.map(function (x) {
      return esc(x.name) + " " + esc(fmtDay(x.race_date)) + " (" + Number(x.share).toFixed(1) + ")";
    });
    return '<p class="rv-subtitle v3-based-on" id="v3-based-on">Based on: ' + parts.join(" \u00b7 ") + " \u2192 " + esc(errPct(b.correction_pct)) + "</p>";
  }

  function renderPastDetail(r) {
    var splitsNote = (r.goal_sec != null && r.result_sec != null)
      ? (r.result_sec <= r.goal_sec ? "Beat goal by " : "Missed goal by ") + clock(Math.abs(r.result_sec - r.goal_sec)) +
        " \u00b7 goal pace " + pacePerKm(r.goal_sec, r.distance_km) + " vs actual " + pacePerKm(r.result_sec, r.distance_km)
      : "";
    var excl = r.has_calibration
      ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-cal-exclude" data-excluded="' + (r.calibration_excluded ? "1" : "0") +
        '">' + (r.calibration_excluded ? "Include again" : "Exclude from calibration") + "</button>"
      : "";
    var run = r.workout_id
      ? '<p class="rv-subtitle">Matched run \u00b7 <a href="#" class="v3-lk" data-open-run="' + esc(r.workout_id) + '">Open session \u203a</a></p>'
      : '<p class="rv-subtitle">No matched run.</p>';
    return '<div class="v3-past-view" id="v3-past-view"><div class="v3-kpis">' +
      '<div class="v3-kpi"><i>Result</i><b>' + esc(r.chip_time || r.result_time || clock(r.result_sec)) + "</b></div>" +
      '<div class="v3-kpi"><i>Race-eve estimate</i><b>' + esc(r.estimate || "\u2014") + "</b><span>" +
      (r.estimate_source === "backcast" ? "backcast" : "") + "</span></div>" +
      '<div class="v3-kpi"><i>Error</i><b>' + esc(errPct(r.estimate_error_pct) || "\u2014") + "</b></div>" +
      '<div class="v3-kpi"><i>Calibration weight</i><b>' + (r.calibration_used ? Number(r.calibration_weight).toFixed(2) : "\u2014") +
      "</b><span>" + (r.calibration_excluded ? "excluded" : (r.calibration_used ? "used" : "left out")) + "</span></div></div>" +
      (splitsNote ? '<p class="rv-subtitle">Splits vs goal: ' + esc(splitsNote) + "</p>" : "") + run +
      '<div class="v3-past-actions"><button type="button" class="rv-btn rv-btn--secondary" id="v3-recalibrate-past">Recalibrate</button>' + excl +
      '<span id="v3-past-slot"></span></div></div>';
  }

  // #2358: both columns end on one line. The gap-to-goal chart takes the spare height (220-420 px); layout only, no domain maths.
  var GAP_MIN = 220, GAP_MAX = 420, fitBusy = false;
  function fitColumns(pass) {
    var cols = document.getElementById("v3-v4-cols");
    var body = cols && cols.querySelector(".v3-gap-body");
    var svg = body && body.querySelector("svg.v3-gap-svg");
    var sel = selectedRace();
    if (!cols || !svg || !sel || fitBusy || window.innerWidth <= 1000) return;
    var l = cols.querySelector(".v3-v4-col--l"), r = cols.querySelector(".v3-v4-col--r");
    cols.classList.add("is-measuring");
    var diff = l.offsetHeight - r.offsetHeight, h0 = svg.getBoundingClientRect().height;
    cols.classList.remove("is-measuring");
    var w = svg.getBoundingClientRect().width, vb = svg.viewBox.baseVal;
    if (!h0 || !w || !vb || !vb.width) return;
    var scale = w / vb.width, target = Math.max(GAP_MIN, Math.min(GAP_MAX, h0 + diff));
    if (Math.abs(target - h0) < 3) return;
    var cur = state.gapPlotH || GAP_PLOT_H;
    state.gapPlotH = Math.max(80, cur + (target - h0) / scale);
    fitBusy = true;
    body.innerHTML = renderEstimateChart(sel, true);
    fitBusy = false;
    if (!pass) fitColumns(1);
  }
  document.addEventListener("v3:relayout", function () { state.gapPlotH = null; fitColumns(); });
  var fitTimer = null;
  window.addEventListener("resize", function () {
    clearTimeout(fitTimer);
    fitTimer = setTimeout(function () { state.gapPlotH = null; var b = document.querySelector("#v3-v4-cols .v3-gap-body"); var sel = selectedRace(); if (b && sel) { b.innerHTML = renderEstimateChart(sel, true); fitColumns(); } }, 150);
  });

  function syncRaceCardHeight() {
    var card = document.querySelector(".v3-v4-races");
    if (!card) return;
    card.style.maxHeight = "";
    card.style.height = "";
  }

  function pacePerKm(sec, km) {
    if (!sec || !km) return "";
    var p = Math.round(sec / km);
    var m = Math.floor(p / 60), s = p % 60;
    return m + ":" + String(s).padStart(2, "0") + " /km";
  }

  function renderRaceDetail(r) {
    if (!r) return '<section class="rv-card v3-card"><p class="rv-subtitle">Pick a race.</p></section>';
    var pri = r.priority || "A";
    var done = !!r.done;
    var days = r.days != null ? r.days : "";
    var meta = [r.date_label || fmtDay(r.date || r.race_date), kmLabel(r.distance_km), r.role || "", r.notes || "", days !== "" ? ("in " + days + " days") : ""].filter(Boolean).join(" · ");
    var gapSec = (r.estimate_sec != null && r.goal_sec != null) ? r.estimate_sec - r.goal_sec : null;
    var gapGood = gapSec != null && gapSec <= 0;
    var tiles = "";
    if (pri === "C" && !done) {
      tiles = '<div class="v3-kpis v3-kpis-c"><div class="v3-kpi"><i>Planned effort</i><b>RPE ' + esc(String(r.planned_rpe)) + "</b><span>IF " + (r.if != null ? Number(r.if).toFixed(2) : "") + "</span></div>" +
        '<div class="v3-kpi"><i>Run as</i><b>' + esc(r.run_as || r.role || "long run") + "</b><span>replaces the long run</span></div>" +
        '<div class="v3-kpi"><i>Race TSS</i><b>' + esc(String(r.tss != null ? r.tss : "—")) + "</b><span>estimated</span></div></div>" +
        '<p class="rv-subtitle">This week in Training · <a class="v3-lk" href="/v2/training/plan?week=' + esc(String(r.date || r.race_date || "").slice(0, 10)) + '">Open week</a></p>';
    } else if (done) {
      tiles = '<div class="v3-kpis"><div class="v3-kpi"><i>Result</i><b style="color:#b91c1c">' + esc(r.result_time || clock(r.result_sec)) + "</b></div>" +
        '<div class="v3-kpi"><i>Race TSS</i><b>' + esc(String(r.tss != null ? r.tss : "—")) + "</b><span>real</span></div>" +
        '<div class="v3-kpi"><i>Estimate on the day</i><b>' + esc(r.estimate || "—") + "</b></div></div>";
    } else {
      tiles = '<div class="v3-kpis">' +
        '<div class="v3-kpi"><i>Goal</i><b>' + esc(r.goal_time || clock(r.goal_sec)) + "</b><span>" + esc(pacePerKm(r.goal_sec, r.distance_km)) + "</span></div>" +
        '<div class="v3-kpi"><i>Estimate</i><b style="color:' + (gapGood ? "#15803d" : "#b91c1c") + '">' + esc(r.estimate || clock(r.estimate_sec)) + "</b><span>" +
        (r.estimate_range_sec ? ("±" + clock(r.estimate_range_sec)) : "") + "</span></div>" +
        '<div class="v3-kpi"><i>Gap</i><b style="color:' + (gapGood ? "#15803d" : "#b91c1c") + '">' +
        (gapSec == null ? "—" : ((gapGood ? "−" : "+") + clock(Math.abs(gapSec)))) + "</b><span>" + (gapGood ? "on track" : "behind") + "</span></div>" +
        '<div class="v3-kpi"><i>Planned effort</i><b>RPE ' + esc(String(r.planned_rpe)) + "</b><span>IF " + (r.if != null ? Number(r.if).toFixed(2) : "") + "</span></div>" +
        '<div class="v3-kpi"><i>Race TSS</i><b>' + esc(String(r.tss != null ? r.tss : "—")) + "</b><span>est. from " + esc(r.estimate || clock(r.estimate_sec)) + "</span></div></div>";
      var mv = r.estimate_move;
      if (mv && mv.delta_sec) {
        var G = global.SeasonGapChart || {};
        var signed = G.formatGapMinutes ? G.formatGapMinutes(mv.delta_sec / 60) : clock(Math.abs(mv.delta_sec));
        tiles += '<span class="rv-subtitle">Moved ' + signed + " since " + esc(fmtDay(mv.since)) + ": " +
          esc(mv.reason || "fitness inputs changed") + "</span>";
      }
    }
    if (!done && r.pacing_plan_label) tiles += '<p class="rv-subtitle" id="v3-race-pacing"><b>' + esc(r.pacing_plan_label) + "</b></p>";
    var chart = (pri === "A" || pri === "B") && !done ? renderEstimateChart(r) : "";
    var basedOn = !done ? basedOnLine(r) : "";
    var pastView = done ? renderPastDetail(r) : "";
    var goalCheck = (pri === "A" || pri === "B") && !done ? renderGoalCheck(r) : "";
    return '<section class="rv-card v3-card v3-v4-race-panel"><div class="v3-card-h v3-race-head"><div class="v3-race-id">' +
      badgeHtml(pri, done).replace("v3-pr", "v3-pr v3-pr-lg") +
      '<div class="v3-race-name"><span class="v3-race-title">' + esc(r.name) + '</span><span class="v3-rm v3-race-meta">' + esc(meta) + "</span></div></div>" +
      '<span class="v3-race-actions"><button type="button" class="rv-btn rv-btn--secondary" id="v3-edit-race">Edit race</button>' +
      ((pri === "A" || pri === "B") && !done ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-recalibrate">Recalibrate</button>' : "") +
      "</span></div>" + tiles + '<div class="v3-readiness-slot" data-readiness-slot></div>' + chart + goalCheck +
      (done && r.id ? '<section class="v3-pacing-check" hidden data-pacing-url="/api/races/' + encodeURIComponent(r.id) + '/pacing-check"></section>' : "") + "</section>";
  }

  function pillName(name) {
    var s = String(name || "");
    if (/osaka/i.test(s)) return "Osaka";
    if (/bangsaen\s*21/i.test(s) || /bangsaen21/i.test(s)) return "Bangsaen21";
    return s.replace(/\s+Marathon$/i, "").replace(/\s+Half.*$/i, "") || s;
  }

  function renderGapPills(r) {
    var abs = listedRaces().filter(function (x) {
      return !x.done && (x.priority === "A" || x.priority === "B");
    });
    if (abs.length < 2) return "";
    return '<span class="v3-gap-pills">' + abs.map(function (x) {
      return '<button type="button" class="v3-gap-pill' + (x.id === r.id ? " is-on" : "") +
        '" data-select-race="' + esc(x.id) + '">' + esc(pillName(x.name)) + "</button>";
    }).join("") + "</span>";
  }

  var GAP_PLOT_H = 280;
  function renderEstimateChart(r, onlySvg) {
    var G = global.SeasonGapChart || {};
    var proj = ((ov().projections || []).filter(function (p) { return p.race_id === r.id; })[0]) || {};
    var series = proj.series || [];
    var goal = proj.goal_sec || r.goal_sec;
    var now = r.estimate_sec || proj.forecast_sec;
    var lo = proj.range_low_sec;
    var hi = proj.range_high_sec;
    var results = proj.results || [];
    var todayIso = (ov().today || "").slice(0, 10);
    var start = proj.x_start || todayIso;
    var end = proj.x_end || String(r.date || r.race_date || "").slice(0, 10);
    var title = '<div class="v3-gap-h"><span class="rv-label">Gap to goal · ' + esc(r.name) +
      "</span>" + renderGapPills(r) +
      '<div class="v3-legend"><span class="v3-k"><i class="v3-sw v3-sw--est"></i>Estimate</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#dbe6fb"></i>Forecast range</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--goal"></i>Goal</span></div></div>';
    if (!goal) {
      return title + '<div class="v3-gap-empty"><p class="rv-subtitle">Set a goal to see the gap</p>' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-set-goal-chart">Set a goal</button></div>';
    }
    var gapNow = G.gapMinutes(now, goal);
    var gapLo = G.gapMinutes(lo, goal);
    var gapHi = G.gapMinutes(hi, goal);
    var histStart = series[0] && series[0].date;
    var carried = (G.carryForward && series.length)
      ? G.carryForward(series, histStart || start, todayIso || end)
      : series.slice();
    var gaps = [];
    carried.forEach(function (p) {
      var g = G.gapMinutes(p.value, goal);
      if (g != null) gaps.push(g);
    });
    [gapNow, gapLo, gapHi, 0].forEach(function (g) { if (g != null) gaps.push(g); });
    var gmin = Math.min.apply(null, gaps);
    var gmax = Math.max.apply(null, gaps);
    var ticks = G.gapTicks(gmin, gmax);
    gmin = ticks[0];
    gmax = ticks[ticks.length - 1];
    var narrowG = isNarrow();
    var plotTop = 48, plotH = state.gapPlotH || GAP_PLOT_H, plotBot = plotTop + plotH, x0 = 88, x1 = 1148, svgW = 1400, plotW = x1 - x0;
    if (narrowG) { plotH = 220; plotBot = plotTop + plotH; svgW = Math.max(chartPx(), 640); x0 = 52; x1 = svgW - 150; plotW = x1 - x0; }
    function x(iso) { return G.xForDate(iso, start, end, x0, x1, todayIso, 0.1); }
    function y(gap) {
      return plotTop + ((gmax - gap) / Math.max(1e-6, gmax - gmin)) * plotH;
    }
    var y0 = y(0);
    var nx = todayIso ? x(todayIso) : x0;
    var pastW = Math.max(0, Math.min(plotW, nx - x0));
    var futW = Math.max(0, x1 - nx);
    var svg = '<div class="v3-chart-scroll v3-gap-scroll"><svg class="v3-svg v3-gap-svg' + (narrowG ? ' v3-gap-svg--px' : '') + '" viewBox="0 0 ' + svgW + ' @@H@@" role="img" aria-label="Gap to goal"' + (narrowG ? ' style="width:' + svgW + 'px;min-width:' + svgW + 'px"' : "") + '>';
    svg += '<defs><clipPath id="v3-gap-plot"><rect x="' + x0 + '" y="' + plotTop + '" width="' + plotW + '" height="' + plotH + '"></rect></clipPath></defs>';
    svg += '<rect x="' + x0 + '" y="' + plotTop + '" width="' + pastW + '" height="' + Math.max(0, y0 - plotTop) +
      '" fill="#ececec"></rect>';
    svg += '<rect x="' + x0 + '" y="' + y0 + '" width="' + pastW + '" height="' + Math.max(0, plotBot - y0) +
      '" fill="#e8ebe8"></rect>';
    if (futW > 0) {
      svg += '<rect x="' + nx + '" y="' + plotTop + '" width="' + futW + '" height="' + Math.max(0, y0 - plotTop) +
        '" fill="#fde8e8" fill-opacity="0.4"></rect>';
      svg += '<rect x="' + nx + '" y="' + y0 + '" width="' + futW + '" height="' + Math.max(0, plotBot - y0) +
        '" fill="#dff5d6" fill-opacity="0.4"></rect>';
    }
    ticks.forEach(function (tk) {
      var yy = y(tk);
      svg += '<line x1="' + x0 + '" y1="' + yy + '" x2="' + x1 + '" y2="' + yy + '" stroke="#eef1f7"></line>';
      svg += '<text x="' + (x0 - 12) + '" y="' + (yy + 5) + '" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="16" fill="#56627f">' +
        G.formatGapTick(tk) + "</text>";
    });
    svg += '<line x1="' + x0 + '" y1="' + plotBot + '" x2="' + x1 + '" y2="' + plotBot + '" stroke="#dfe5f1"></line>';
    svg += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#15803d" stroke-width="1.5" stroke-dasharray="5 4"></line>';
    svg += '<text x="' + (x0 + 8) + '" y="' + (y0 - 8) + '" font-size="16" font-weight="700" fill="#15803d">Goal ' +
      esc(clock(goal)) + "</text>";
    if (now && lo != null && hi != null && todayIso && futW >= 40) {
      svg += '<polygon points="' + nx + "," + y(gapNow) + " " + x1 + "," + y(gapHi) + " " + x1 + "," + y(gapLo) +
        '" fill="#dbe6fb"></polygon>';
    }
    if (carried.length >= 2) {
      var xy = carried.map(function (p) { return { x: x(p.date), y: y(G.gapMinutes(p.value, goal)) }; });
      var pastXy = [];
      var futXy = [];
      xy.forEach(function (p, i) {
        if (p.x <= nx) pastXy.push(p);
        if (p.x >= nx) futXy.push(p);
        if (i && xy[i - 1].x < nx && p.x > nx) {
          var mid = { x: nx, y: xy[i - 1].y };
          pastXy.push(mid);
          futXy.unshift(mid);
        }
      });
      if (pastXy.length && pastXy[pastXy.length - 1].x < nx) {
        pastXy.push({ x: nx, y: pastXy[pastXy.length - 1].y });
      }
      function gapPoly(pts, color) {
        if (pts.length < 2) return "";
        var stepped = G.stepPoints(pts);
        return '<polyline points="' + stepped.map(function (pt) { return pt.x + "," + pt.y; }).join(" ") +
          '" fill="none" stroke="' + color + '" stroke-width="2.5" stroke-linejoin="round" clip-path="url(#v3-gap-plot)"></polyline>';
      }
      svg += gapPoly(pastXy, "#8b93a7");
      svg += gapPoly(futXy, "#1f3b8a");
    }
    var resultXs = results.map(function (res) { return x(res.date); });
    (G.monthFirsts ? G.monthFirsts(start, end) : []).forEach(function (iso) {
      var mx = x(iso);
      if (resultXs.some(function (rx) { return Math.abs(rx - mx) < 56; })) return;
      svg += '<text x="' + mx + '" y="' + (plotBot + 18) + '" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="16" fill="#56627f">' +
        esc(fmtDay(iso).replace(/^\d+\s/, "1 ")) + "</text>";
    });
    svg += '<text x="' + x1 + '" y="' + (plotBot + 18) + '" text-anchor="end" font-size="16" font-weight="700" fill="#7a3a10">Race day</text>';
    svg += '<line x1="' + x1 + '" y1="' + (plotTop - 8) + '" x2="' + x1 + '" y2="' + plotBot + '" stroke="#b45309" stroke-width="1.5" stroke-dasharray="4 4"></line>';
    if (now && todayIso) {
      if (futW >= 24) {
        svg += '<line x1="' + nx + '" y1="' + y(gapNow) + '" x2="' + x1 + '" y2="' + y(gapNow) +
          '" stroke="#1f3b8a" stroke-width="2" stroke-dasharray="5 5"></line>';
      }
      svg += '<line x1="' + nx + '" y1="' + (plotTop - 8) + '" x2="' + nx + '" y2="' + plotBot + '" stroke="#0b1530" stroke-width="1"></line>';
      svg += '<circle cx="' + nx + '" cy="' + y(gapNow) + '" r="5.5" fill="#1f3b8a" stroke="#fff" stroke-width="2"></circle>';
      var flip = nx > x1 - 200;
      var nowX = flip ? nx - 10 : nx + 10;
      var nowAnchor = flip ? "end" : "start";
      svg += '<text x="' + nowX + '" y="' + (plotTop - 14) + '" text-anchor="' + nowAnchor +
        '" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="#0b1530">Now ' +
        G.formatGapMinutes(gapNow) + "</text>";
      svg += '<text x="' + nowX + '" y="' + (plotTop + 6) + '" text-anchor="' + nowAnchor +
        '" font-family="JetBrains Mono, monospace" font-size="16" fill="#8792a8">' + esc(clock(now)) + "</text>";
      if (lo != null && hi != null && gapLo != null && gapHi != null) {
        var rawYs = [y(gapHi), y(gapNow), y(gapLo)];
        var placedYs = G.placeForecastLabels(rawYs, 20, plotTop + 14, plotBot - 8);
        var labs = [
          { y: placedYs[0], fill: "#56627f", t: G.formatGapMinutes(gapHi) + " (" + clock(hi) + ")" },
          { y: placedYs[1], fill: "#0b1530", t: G.formatGapMinutes(gapNow) + " (" + clock(now) + ")" },
          { y: placedYs[2], fill: "#56627f", t: G.formatGapMinutes(gapLo) + " (" + clock(lo) + ")" }
        ];
        svg += '<g font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" text-anchor="start">';
        labs.forEach(function (lb) {
          svg += '<text x="' + (x1 + 14) + '" y="' + (lb.y + 5) + '" fill="' + lb.fill + '">' + esc(lb.t) + "</text>";
        });
        svg += "</g>";
      }
    }
    var placedLabs = results.map(function (res) {
      return { x: x(res.date), res: res };
    }).sort(function (a, b) { return a.x - b.x; });
    var rowGap = 58, labelBase = plotBot + 26, maxRow = 0;
    var rowEnd = [-1e9, -1e9];
    placedLabs.forEach(function (p) {
      var res = p.res;
      p.line1 = fmtDay(res.date) + " · " + kmLabel(res.distance_km);
      p.line2 = res.real_time || clock(res.actual_sec);
      p.w = Math.max(p.line1.length, p.line2.length) * (narrowG ? 7.5 : 9.6) + 22;
      p.row = rowEnd[0] <= p.x - p.w / 2 ? 0 : (rowEnd[1] <= p.x - p.w / 2 ? 1 : (rowEnd[0] <= rowEnd[1] ? 0 : 1));
      rowEnd[p.row] = p.x + p.w / 2;
      if (p.row > maxRow) maxRow = p.row;
    });
    placedLabs.forEach(function (p) {
      var res = p.res;
      var rx = p.x;
      var dayEst = null;
      carried.forEach(function (pt) { if (pt.date <= res.date) dayEst = pt.value; });
      var eq = res.equivalent_sec;
      var deltaMin = (dayEst != null && eq != null) ? Math.round((eq - dayEst) / 60) : null;
      var asMarathon = Number(r.distance_km) >= 40;
      var vs = deltaMin == null ? "" : ((deltaMin >= 0 ? "+" : "−") + Math.abs(deltaMin) + " min vs estimate");
      var tip = (asMarathon ? ("as marathon " + clock(res.marathon_sec || eq)) : ("as " + kmLabel(r.distance_km) + " " + clock(eq))) +
        (vs ? " · " + vs : "");
      var base = labelBase + p.row * rowGap;
      svg += '<g text-anchor="middle"><title>' + esc(tip) + "</title>";
      svg += '<line x1="' + rx + '" y1="' + (plotTop - 8) + '" x2="' + rx + '" y2="' + plotBot +
        '" stroke="#8792a8" stroke-width="1" stroke-dasharray="3 4"></line>';
      svg += '<line x1="' + rx + '" y1="' + plotBot + '" x2="' + rx + '" y2="' + base + '" stroke="#0b1530" stroke-width="1.5"></line>';
      svg += '<circle cx="' + rx + '" cy="' + base + '" r="5" fill="#0b1530"></circle>';
      svg += '<text x="' + rx + '" y="' + (base + 20) + '" font-size="15" font-weight="700" fill="#33405e">' +
        esc(p.line1) + "</text>";
      svg += '<text x="' + rx + '" y="' + (base + 38) + '" font-size="15" font-weight="700" fill="#33405e">' +
        esc(p.line2) + "</text></g>";
    });
    var svgH = labelBase + (placedLabs.length ? maxRow * rowGap + 48 : 8) + 8;
    svg = svg.replace("@@H@@", String(svgH));
    svg += "</svg></div>";
    if (series.length < 2 || (proj.history_start && proj.history_start > start)) {
      svg += '<span class="rv-subtitle">Estimate history starts ' + esc(fmtDay(proj.history_start || (series[0] && series[0].date) || todayIso)) + "</span>";
    }
    return onlySvg ? svg : title + '<div class="v3-gap-body">' + svg + "</div>";
  }

  function goalCheckFor(r) {
    if (!r) return null;
    var checks = ov().goal_checks || [];
    for (var i = 0; i < checks.length; i++) {
      if (String(checks[i].race_id) === String(r.id)) return checks[i];
    }
    return null;
  }

  function renderGoalCheck(r) {
    var gc = goalCheckFor(r);
    if (!gc) return "";
    var keep = clock(gc.goal_sec).replace(/:00$/, "").replace(/^(\d+:\d+):\d+$/, "$1");
    return '<div class="v3-gc" id="v3-goal-check" title="' + esc(gc.name) + " \u00b7 goal check \u00b7 " + esc(clock(gc.goal_sec)) + " goal, " + esc(clock(gc.estimate_sec)) + ' estimate">' +
      '<span class="v3-gc-text">' + esc(gc.reason) + "</span>" +
      '<span class="v3-gc-btns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-keep-goal">Keep ' + esc(keep) + "</button>" +
      '<button type="button" class="rv-btn rv-btn--primary rv-btn--sm" id="v3-set-goal">Set ' + esc(clock(gc.suggested_sec)) + "</button></span></div>";
  }

  function renderCalibratePopover() {
    var s = settingsOf();
    var peak = s.peak_ctl || 58;
    var ramp = s.max_ramp_ctl || 4;
    var every = s.easier_every || 3;
    var factors = s.a_taper_factors || [0.77, 0.61, 0.39];
    var days = s.b_mini_taper_days || 5;
    var pct = Math.round((s.b_mini_taper_pct || 0.3) * 100);
    var taperLabel = factors.length + " wk · " + factors.map(function (f) { return Math.round(f * 100); }).join("/") + "%";
    return '<div class="v3-cal-pop" id="v3-cal-pop" role="dialog" aria-label="Calibrate the load plan">' +
      '<div class="v3-card-h"><span class="rv-label">Calibrate the load plan</span>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="v3-cal-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<span class="rv-subtitle" style="font-size:12px">The chart redraws as you change these. Nothing reaches Training until you apply.</span>' +
      '<div class="v3-cal-grid v3-cal-grid-2">' +
      calRow("Peak fitness (CTL)", "v3-peak-ctl", String(Math.round(peak))) +
      calRow("Max ramp / week", "v3-max-ramp", "+" + ramp + " CTL") +
      calRow("Deload every", "v3-easier", every + "rd week") +
      calRow("A-race taper", "v3-taper", taperLabel) +
      calRow("B-race mini-taper", "v3-mini", days + " days · −" + pct + "%") +
      blockedDatesBlock(s) + "</div>" +
      '<div class="v3-cal-foot"><a href="#" class="v3-lk" id="v3-all-settings">All plan settings ›</a>' +
      '<span style="display:flex;gap:8px"><button type="button" class="rv-btn rv-btn--secondary" id="v3-cal-reset">Reset</button>' +
      '<button type="button" class="rv-btn rv-btn--lime" id="v3-apply-plan-pop">Apply to Training</button></span></div></div>';
  }

  function seasonToast(msg) {
    if (global.RevampUI && global.RevampUI.showToast) global.RevampUI.showToast(msg);
    else if (global.V2Toast && global.V2Toast.show) global.V2Toast.show(msg);
  }

  function copyRaceConsult(btn) {
    var id = btn.getAttribute("data-race-consult");
    if (!id || btn.disabled) return;
    var label = btn.textContent;
    btn.disabled = true;
    btn.textContent = "…";
    csrfFetch("/api/races/" + encodeURIComponent(id) + "/consult")
      .then(function (r) {
        if (!r.ok) throw new Error("export failed");
        return r.text();
      })
      .then(function (text) {
        if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error("clipboard");
        return navigator.clipboard.writeText(text);
      })
      .then(function () { seasonToast("Copied — paste it into Claude"); })
      .catch(function () { seasonToast("Could not copy the consult export"); })
      .then(function () {
        btn.disabled = false;
        btn.textContent = label;
      });
  }

  function bindV4() {
    parkProjection();
    var gear = document.getElementById("v3-gear");
    if (gear) gear.onclick = function (e) { e.stopPropagation(); state.gearOpen = !state.gearOpen; renderSeason(); };
    var close = document.getElementById("v3-cal-close");
    if (close) close.onclick = function () { state.gearOpen = false; renderSeason(); };
    var reset = document.getElementById("v3-cal-reset");
    if (reset) reset.onclick = function () {
      if (state.savedSettings) state.settings = { settings: JSON.parse(JSON.stringify(state.savedSettings)) };
      state.dirty = false;
      csrfFetch(OVERVIEW_API).then(function (r) { return r.json(); }).then(function (body) {
        applyOverview(body); renderSeason();
      });
    };
    var all = document.getElementById("v3-all-settings");
    if (all) all.onclick = function (e) { e.preventDefault(); openSettings(); };
    bindCalibrate();
    var apply = document.getElementById("v3-apply-plan");
    if (apply) apply.onclick = applyPlan;
    var applyPop = document.getElementById("v3-apply-plan-pop");
    if (applyPop) applyPop.onclick = applyPlan;
    var add = document.getElementById("v3-add-race");
    if (add) add.onclick = function () { openRaceModal(null); };
    document.querySelectorAll("[data-select-race]").forEach(function (btn) {
      btn.onclick = function (e) {
        if (e.target.closest && e.target.closest("[data-race-consult]")) return;
        var rid = btn.getAttribute("data-select-race");
        selectRace(rid);
        // #2233: a race-list row also opens the edit drawer; the detail panel follows the selection.
        if (btn.getAttribute("data-edit-race")) openRaceModal(rid);
      };
      btn.onkeydown = function (e) {
        if (e.target !== btn) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          var rid = btn.getAttribute("data-select-race");
          selectRace(rid);
          if (btn.getAttribute("data-edit-race")) openRaceModal(rid);
        }
      };
    });
    document.querySelectorAll("[data-race-consult]").forEach(function (btn) {
      btn.onclick = function (e) {
        e.preventDefault();
        e.stopPropagation();
        copyRaceConsult(btn);
      };
    });
    var cTgl = document.getElementById("v3-c-targets");
    if (cTgl) cTgl.onclick = function () {
      var next = !showCTargets();
      csrfFetch(SEASON_UI_API, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ show_c_race_targets: next })
      }).then(function () {
        if (!state.overview.ui) state.overview.ui = {};
        state.overview.ui.show_c_race_targets = next;
        renderSeason();
      });
    };
    document.querySelectorAll("[data-compare-race]").forEach(function (b) {
      b.onclick = function (e) {
        e.stopPropagation();
        var rid = b.getAttribute("data-compare-race"), r = listedRaces().filter(function (x) { return String(x.id) === rid; })[0];
        if (r && global.SeasonReadiness) global.SeasonReadiness.compare(r);
      };
      b.onkeydown = function (e) { e.stopPropagation(); };
    });
    document.querySelectorAll("[data-race-tab]").forEach(function (b) {
      b.onclick = function () { setRaceTab(b.getAttribute("data-race-tab")); renderSeason(); };
    });
    var histAll = document.getElementById("v3-hist-all");
    if (histAll) histAll.onclick = function () { state.histAll = !state.histAll; renderSeason(); };
    document.querySelectorAll("[data-use-race]").forEach(function (b) {
      b.onclick = function (e) {
        e.stopPropagation();
        var rid = b.getAttribute("data-use-race"), excl = b.getAttribute("data-excluded") !== "1";
        b.disabled = true;
        csrfFetch("/api/races/" + encodeURIComponent(rid) + "/calibration/exclude", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ excluded: excl })
        }).then(function (r) { if (!r.ok) throw new Error("exclude"); return load(); })
          .catch(function () { b.disabled = false; seasonToast("Could not change that race. Nothing was changed."); });
      };
      b.onkeydown = function (e) { e.stopPropagation(); };
    });
    var recPast = document.getElementById("v3-recalibrate-past");
    if (recPast) recPast.onclick = function () {
      var r = selectedRace();
      if (!r) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(r.id) + "/calibrate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actual_time_seconds: r.result_sec != null ? r.result_sec : r.chip_time_seconds })
      }).then(function () { load(); });
    };
    var exc = document.getElementById("v3-cal-exclude");
    if (exc) exc.onclick = function () {
      var r = selectedRace();
      if (!r) return;
      csrfFetch("/api/races/" + encodeURIComponent(r.id) + "/calibration/exclude", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ excluded: exc.getAttribute("data-excluded") !== "1" })
      }).then(function () { load(); });
    };
    document.querySelectorAll("[data-open-run]").forEach(function (a) {
      a.onclick = function (e) {
        e.preventDefault();
        if (global.V2SessionDrawer) global.V2SessionDrawer.open({ workoutId: a.getAttribute("data-open-run") });
      };
    });
    var edit = document.getElementById("v3-edit-race");
    if (edit) edit.onclick = function () { var r = selectedRace(); if (r) openRaceModal(r.id); };
    var setGoalChart = document.getElementById("v3-set-goal-chart");
    if (setGoalChart) setGoalChart.onclick = function () { var r = selectedRace(); if (r) openRaceModal(r.id); };
    var rec = document.getElementById("v3-recalibrate");
    if (rec) rec.onclick = function () {
      var r = selectedRace();
      if (!r) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(r.id) + "/calibrate", { method: "POST" })
        .then(function () { load(); });
    };
    var keep = document.getElementById("v3-keep-goal");
    if (keep) keep.onclick = function () {
      var gc = goalCheckFor(selectedRace());
      if (!gc) return;
      var body = { goal_check_keep: {} };
      body.goal_check_keep[gc.race_id] = gc.estimate_sec;
      csrfFetch(SEASON_UI_API, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
        .then(function () { load(); });
    };
    var setg = document.getElementById("v3-set-goal");
    if (setg) setg.onclick = function () {
      var gc = goalCheckFor(selectedRace());
      if (!gc) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(gc.race_id), {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ goal_time_seconds: gc.suggested_sec })
      }).then(function () { load(); });
    };
    var tbl = document.getElementById("v3-weeks-table");
    if (tbl) tbl.onclick = function (e) { e.preventDefault(); state.weeksTable = !state.weeksTable; renderSeason(); };
    document.querySelectorAll("[data-scroll-goal]").forEach(function (a) {
      a.onclick = function (e) {
        e.preventDefault();
        var el = document.getElementById("v3-goal-check");
        if (el) el.scrollIntoView({ behavior: "smooth" });
      };
    });
    document.querySelectorAll("[data-week]").forEach(function (g) {
      g.addEventListener("mouseenter", function () { hoverWeek(g.getAttribute("data-week")); });
      g.addEventListener("mouseleave", function () { hoverWeek(null); });
      g.addEventListener("focus", function () { hoverWeek(g.getAttribute("data-week")); });
      g.addEventListener("click", function () {
        var ws = g.getAttribute("data-week");
        if (state.hoverWeek && state.hoverWeek.week_start === ws) {
          location.href = "/v2/training/plan?week=" + encodeURIComponent(ws);
        } else {
          hoverWeek(ws);
        }
      });
    });
    document.querySelectorAll("[data-legend-toggle]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.legendOpen = !state.legendOpen;
        b.setAttribute("aria-expanded", state.legendOpen ? "true" : "false");
        var l = b.parentNode.querySelector(".v3-legend");
        if (l) l.hidden = !state.legendOpen;
      });
    });
    document.querySelectorAll("[data-checks-toggle]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.checksOpen = !state.checksOpen;
        b.setAttribute("aria-expanded", state.checksOpen ? "true" : "false");
        var l = b.parentNode.querySelector(".v3-checks-list");
        if (l) l.hidden = !state.checksOpen;
      });
    });
    if (!state._v4Bound) {
      state._v4Bound = true;
      document.addEventListener("keydown", onV4Key);
      document.addEventListener("mousedown", onV4Outside);
    }
  }

  function onV4Key(e) {
    if (e.key === "Escape" && state.gearOpen) {
      state.gearOpen = false;
      renderSeason();
    }
  }
  function onV4Outside(e) {
    if (!state.gearOpen) return;
    var pop = document.getElementById("v3-cal-pop");
    var gear = document.getElementById("v3-gear");
    if (pop && !pop.contains(e.target) && gear && !gear.contains(e.target)) {
      state.gearOpen = false;
      renderSeason();
    }
  }

  function hoverWeek(ws) {
    if (!ws) { state.hoverWeek = null; paintHover(); return; }
    var weeks = ov().weeks || [];
    var w = weeks.filter(function (x) { return x.week_start === ws; })[0];
    state.hoverWeek = w || { week_start: ws };
    paintHover();
  }

  function paintHover() {
    document.querySelectorAll("[data-week]").forEach(function (g) {
      var on = state.hoverWeek && g.getAttribute("data-week") === state.hoverWeek.week_start;
      g.setAttribute("opacity", on || !state.hoverWeek ? "1" : "0.4");
    });
    document.querySelectorAll("[data-select-race]").forEach(function (row) {
      row.classList.toggle("is-hover", !!(state.hoverWeek && state.hoverWeek.race_id === row.getAttribute("data-select-race")));
    });
    var tip = document.getElementById("v3-week-tip");
    if (tip) tip.remove();
    if (!state.hoverWeek) return;
    var host = document.querySelector(".v3-plan-card .v3-chart-scroll");
    if (!host) return;
    var w = state.hoverWeek;
    var tot = (w.training_tss || 0) + (w.race_tss || 0);
    var raceNames = (w.races || []).map(function (rr) { return String(rr.name || "").trim(); }).filter(Boolean);
    var sess = (w.key_sessions || "").split(" · ").filter(Boolean).filter(function (s) {
      return raceNames.indexOf(String(s).trim()) < 0;
    });
    var raceLine = (w.races || []).map(function (rr) { return (rr.name || "") + " · " + (rr.priority || ""); }).join(" · ");
    var div = document.createElement("div");
    div.id = "v3-week-tip";
    div.className = "v3-week-tip";
    div.innerHTML = "<b>Week of " + esc(fmtDay(w.week_start)) + " · " + esc(w.phase || "") + "</b>" +
      '<div class="v3-mono" style="color:#e4ff52">' + Math.round(w.training_tss || 0) + " training + " +
      Math.round(w.race_tss || 0) + " race = " + Math.round(tot) + " TSS</div>" +
      sess.map(function (s) { return "<div>" + esc(s) + "</div>"; }).join("") +
      (raceLine ? '<div style="color:#e4ff52;font-weight:700">' + esc(raceLine) + "</div>" : "") + baseTipHtml(w);
    var tipW = 260;
    var ws = String(w.week_start || "").slice(0, 10);
    var g = host.querySelector('[data-week="' + ws + '"]');
    var band = host.querySelector("[data-this-week]");
    var hostBox = host.getBoundingClientRect();
    function toHost(x) { return x - hostBox.left + host.scrollLeft; }
    var left = 12;
    if (g && band) {
      var gb = g.getBoundingClientRect();
      var bb = band.getBoundingClientRect();
      var barMid = gb.left + gb.width / 2;
      var thisL = toHost(bb.left);
      var thisR = toHost(bb.right);
      if (barMid >= bb.right - 1) left = Math.max(toHost(gb.left), thisR + 10);
      else if (barMid <= bb.left + 1) left = Math.min(toHost(gb.left), thisL - tipW - 10);
      else left = thisR + 10;
      var overlaps = left < thisR && (left + tipW) > thisL;
      if (overlaps) {
        if (host.scrollWidth - thisR >= tipW + 16) left = thisR + 10;
        else left = Math.max(8, thisL - tipW - 10);
      }
    }
    var maxL = Math.max(8, host.scrollWidth - tipW - 8);
    if (left < 8) left = 8;
    if (left > maxL) left = maxL;
    div.style.left = left + "px";
    div.style.top = "48px";
    div.style.width = tipW + "px";
    host.appendChild(div);
  }

  function selectRace(id) {
    state.selectedRaceId = id;
    var u = new URL(location.href);
    u.searchParams.set("tab", "season");
    u.searchParams.set("race", id);
    history.replaceState({}, "", u.toString());
    renderSeason();
  }

  function applyOverview(body) {
    state.overview = body;
    state.season = { current: body.current, seasons: body.seasons, today: body.today };
    state.plan = Object.assign({}, body.plan || {}, { weeks: body.weeks || [] });
    state.settings = { settings: body.settings, starting_ctl: body.summary && body.summary.starting_ctl };
    if (!state.savedSettings) state.savedSettings = JSON.parse(JSON.stringify(settingsOf()));
    if (body.summary && body.summary.starting_ctl != null) state.startingCtl = body.summary.starting_ctl;
  }

  function fitSeasonName(name, maxPx) {
    var s = String(name || "Season");
    var maxChars = Math.floor(Math.max(0, maxPx) / 8.4);
    if (s.length <= maxChars) return s;
    if (maxChars <= 1) return "…";
    return s.slice(0, Math.max(1, maxChars - 1)) + "…";
  }

  function renderTimeline() {
    var seasons = (ov().seasons || (state.season && state.season.seasons) || []);
    var races = listedRaces();
    if (!seasons.length && !races.length) return '<p class="rv-subtitle">No A race yet.</p>';
    function utcMs(iso) {
      var t = Date.parse(String(iso || "").slice(0, 10) + "T00:00:00Z");
      return isNaN(t) ? null : t;
    }
    var stamps = [];
    seasons.forEach(function (s) {
      [s.start, s.end].forEach(function (iso) {
        var t = utcMs(iso);
        if (t != null) stamps.push(t);
      });
    });
    races.forEach(function (r) {
      var t = utcMs(r.date || r.race_date);
      if (t != null) stamps.push(t);
    });
    var todayIso = ov().today || (state.season && state.season.today);
    var todayMs = utcMs(todayIso);
    if (todayMs != null) stamps.push(todayMs);
    if (!stamps.length) stamps.push(Date.UTC(2026, 7, 1), Date.UTC(2027, 1, 28));
    var minT = Math.min.apply(null, stamps);
    var maxT = Math.max.apply(null, stamps);
    var minD = new Date(minT);
    var t0 = Date.UTC(minD.getUTCFullYear(), minD.getUTCMonth(), 1);
    var t1 = maxT;
    if (t1 <= t0) t1 = t0 + 86400000 * 28;
    var narrowTl = isNarrow(), tlW = narrowTl ? Math.max(chartPx(), 720) : 1240;
    var plotL = 60, plotR = tlW - 50, span = plotR - plotL;
    function tx(iso) {
      var t = utcMs(iso);
      if (t == null) return plotL;
      return plotL + ((t - t0) / (t1 - t0)) * span;
    }
    var monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var months = [];
    var cursor = t0;
    while (cursor <= t1) {
      var md = new Date(cursor);
      months.push({ label: monthNames[md.getUTCMonth()], x: plotL + ((cursor - t0) / (t1 - t0)) * span });
      cursor = Date.UTC(md.getUTCFullYear(), md.getUTCMonth() + 1, 1);
    }
    var svg = '<svg class="v3-svg' + (narrowTl ? ' v3-tl-svg--px' : '') + '" viewBox="0 0 ' + tlW + ' 150" role="img" aria-label="Season timeline"' + (narrowTl ? ' style="width:' + tlW + 'px;min-width:' + tlW + 'px"' : "") + '>';
    svg += '<g font-family="JetBrains Mono, monospace" font-size="12" fill="#56627f">';
    months.forEach(function (m) { svg += '<text x="' + m.x.toFixed(1) + '" y="140">' + m.label + "</text>"; });
    svg += "</g>";
    months.forEach(function (m, i) {
      if (!i || m.x >= plotR - 1) return;
      svg += '<line x1="' + m.x.toFixed(1) + '" y1="20" x2="' + m.x.toFixed(1) + '" y2="122" stroke="#eef1f7"></line>';
    });
    seasons.forEach(function (s, i) {
      if (!s.start || !s.end) return;
      var x = Math.max(plotL, tx(s.start)), x2 = Math.min(plotR, tx(s.end));
      var barW = Math.max(20, x2 - x);
      var fill = s.is_current ? "#0b1530" : "#dfe5f1";
      var ink = s.is_current ? "#e4ff52" : "#33405e";
      var name = s.name || (s.a_race_name ? s.a_race_name + " season" : "Season");
      var padR = (s.is_current && s.days_to_a != null) ? 72 : 16;
      var clipId = "v3-sz-" + i;
      svg += '<clipPath id="' + clipId + '"><rect x="' + x + '" y="56" width="' + barW + '" height="36" rx="8"></rect></clipPath>';
      svg += '<rect x="' + x + '" y="56" width="' + barW + '" height="36" rx="8" fill="' + fill + '"><title>' +
        esc(name) + "</title></rect>";
      svg += '<text clip-path="url(#' + clipId + ')" x="' + (x + 16) + '" y="79" font-size="15" font-weight="700" fill="' + ink + '"><title>' +
        esc(name) + "</title>" + esc(fitSeasonName(name, barW - 16 - padR)) + "</text>";
      if (s.is_current && s.days_to_a != null) {
        svg += '<text x="' + (x2 - 8) + '" y="79" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="12" font-weight="700" fill="#e3ecff">' +
          esc(String(s.days_to_a)) + " days</text>";
      }
      svg += '<line x1="' + x2 + '" y1="46" x2="' + x2 + '" y2="92" stroke="' + (s.is_current ? "#0b1530" : "#8792a8") +
        '" stroke-width="1.5" stroke-dasharray="2 3"></line>';
      svg += '<text x="' + x2 + '" y="110" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="12" font-weight="700" fill="' +
        (s.is_current ? "#0b1530" : "#56627f") + '">' + esc(fmtDay(s.end)) + "</text>";
    });
    seasons.forEach(function (s, i) {
      var rec = s.recovery;
      var next = seasons[i + 1];
      if (!rec || !next || !next.start) return;
      var rx = Math.max(tx(rec.start), tx(s.end || rec.start));
      var rEnd = Math.min(tx(rec.end || next.start), tx(next.start) - 4);
      var rw = rEnd - rx;
      if (rw < 10) return;
      var recClip = "v3-rec-" + i;
      svg += '<clipPath id="' + recClip + '"><rect x="' + rx + '" y="56" width="' + rw + '" height="36"></rect></clipPath>';
      svg += '<rect x="' + rx + '" y="56" width="' + rw + '" height="36" fill="#eef1f7"></rect>';
      if (rw >= 58) {
        svg += '<text clip-path="url(#' + recClip + ')" x="' + (rx + rw / 2) + '" y="78" text-anchor="middle" font-size="12" font-weight="700" fill="#56627f">deload</text>';
      }
    });
    var placed = [];
    races.forEach(function (r) {
      var iso = r.date || r.race_date;
      var x = Math.max(plotL + 10, Math.min(plotR, tx(iso)));
      var last = placed[placed.length - 1];
      if (last && Math.abs(x - last.x) < 12) {
        last.n += 1;
        last.pri = r.priority === "A" || last.pri === "A" ? "A" : r.priority;
        last.races.push(r);
        return;
      }
      placed.push({ x: x, pri: r.priority || "C", n: 1, past: !!r.done, races: [r] });
    });
    placed.forEach(function (d) {
      var tip = d.n > 1
        ? (d.n + " races: " + d.races.map(function (r) {
          return (r.name || "Race") + " " + fmtDay(r.date || r.race_date);
        }).join("\n"))
        : ((d.races[0] && d.races[0].name) || d.pri);
      svg += '<g><title>' + esc(tip) + "</title>";
      svg += '<circle cx="' + d.x + '" cy="34" r="' + (d.pri === "A" ? 12 : 10) + '" fill="' + priColor(d.pri) +
        '"' + (d.past ? ' opacity="0.55"' : "") + "></circle>";
      svg += '<text x="' + d.x + '" y="38" text-anchor="middle" font-size="12" font-weight="800" fill="' +
        (d.pri === "A" && !d.past ? "#e4ff52" : "#fff") + '">' + esc(d.n > 1 ? String(d.n) : (d.pri || "?")) + "</text></g>";
    });
    var todayIso = ov().today || (state.season && state.season.today);
    if (todayIso) {
      var txToday = tx(todayIso);
      svg += '<line x1="' + txToday + '" y1="16" x2="' + txToday + '" y2="122" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="3 3"></line>';
      svg += '<text x="' + (txToday + 6) + '" y="122" font-size="12" font-weight="700" fill="#b91c1c">Today</text>';
    }
    svg += "</svg>";
    if (!narrowTl) return svg;
    /* #2384 phones: labels that do not fit in the bars are listed here in full. */
    var list = seasons.map(function (s) {
      var nm = s.name || (s.a_race_name ? s.a_race_name + " season" : "Season");
      return "<li><b>" + esc(nm) + "</b> " + esc(fmtDay(s.start)) + " \u2192 " + esc(fmtDay(s.end)) + "</li>";
    }).concat(races.map(function (r) {
      return "<li><b>" + esc(r.priority || "") + "</b> " + esc(r.name) + " " + esc(fmtDay(r.date || r.race_date)) + "</li>";
    })).join("");
    return '<div class="v3-tl-scroll">' + svg + "</div>" + (list ? '<ul class="v3-tl-list">' + list + "</ul>" : "");
  }

  function renderPlanChart(weeks) {
    return global.V3SeasonStrip.render(weeks, { today: ov().today, current_week: ov().current_week, narrow: isNarrow(), px: chartPx() });
  }

  function settingsOf() {
    return (state.settings && (state.settings.settings || state.settings)) || (state.plan && state.plan.settings) || {};
  }

  function renderCalibrate() {
    var s = settingsOf();
    var peak = s.peak_ctl || 58;
    var ramp = s.max_ramp_ctl || 4;
    var every = s.easier_every || 3;
    var factors = s.a_taper_factors || [0.77, 0.61, 0.39];
    var days = s.b_mini_taper_days || 5;
    var pct = Math.round((s.b_mini_taper_pct || 0.3) * 100);
    var taperLabel = factors.length + " wk · " + factors.map(function (f) { return Math.round(f * 100); }).join("/") + "%";
    return '<div class="v3-cal-grid">' +
      calRow("Peak fitness (CTL)", "v3-peak-ctl", "CTL " + Math.round(peak)) +
      calRow("Max ramp / week", "v3-max-ramp", "+" + ramp + " CTL") +
      calRow("Deload every", "v3-easier", every + "rd week") +
      calRow("A-race taper", "v3-taper", taperLabel) +
      calRow("B-race mini-taper", "v3-mini", days + " days · −" + pct + "%") +
      blockedDatesBlock(s) + "</div>";
  }

  function blockedDatesBlock(s) {
    return '<div class="v3-ctl" style="grid-column:1/-1"><span class="v3-l">Blocked dates</span>' +
      global.BlockedDates.html(s.blocked_ranges || [], null) + "</div>";
  }

  // #2261: one Blocked dates component, shared by Calibrate and Plan settings. The server owns the rules.
  function bindBlockedDates(root, afterCommit) {
    if (!global.BlockedDates) return;
    global.BlockedDates.bind(root, {
      get: function () { return curSettings().blocked_ranges || []; },
      races: function () { return listedRaces(); },
      validate: function (list) {
        var s = Object.assign({}, curSettings(), { blocked_ranges: list });
        return csrfFetch(LOAD_PLAN_PREVIEW, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
        }).then(function (r) {
          if (r.ok) return { ok: true };
          return r.json().then(function (b) {
            var d = (b && b.detail) || {};
            return { ok: false, error: (typeof d === "string" ? d : d.error) || "Those dates are not valid" };
          }, function () { return { ok: false, error: "Those dates are not valid" }; });
        }, function () { return { ok: false, error: "Could not check those dates" }; });
      },
      commit: function (list) {
        var s = Object.assign({}, curSettings(), { blocked_ranges: list });
        if (state.draft) { afterCommit(s); return; }
        state.dirty = true;
        state.settings = { settings: s };
        afterCommit(s);
      }
    });
  }

  function calRow(label, id, value) {
    return '<div class="v3-ctl"><span class="v3-l">' + esc(label) + '</span><div class="v3-stp"><b id="' + id + '-lab">' +
      esc(value) + '</b><span class="v3-stp-btns"><button type="button" class="rv-btn rv-btn--icon" data-cal="' + id + '" data-dir="-1" aria-label="Lower">−</button>' +
      '<button type="button" class="rv-btn rv-btn--icon" data-cal="' + id + '" data-dir="1" aria-label="Raise">+</button></span></div></div>';
  }

  function renderOutcome(weeks) {
    var sum = ov().summary || {};
    var tsb = sum.race_day_tsb != null ? sum.race_day_tsb : (state.plan && state.plan.race_day_tsb);
    var peak = sum.biggest_week != null ? sum.biggest_week : (state.plan && state.plan.peak_week_tss);
    var longRun = "";
    var soFar = "";
    var kmTxt = function (k) { return String(Math.round(Number(k) * 10) / 10); };
    if (sum.planned_longest_km) {
      longRun = kmTxt(sum.planned_longest_km) + " km" + (sum.planned_longest_date ? " · " + fmtDay(sum.planned_longest_date) : "");
      if (sum.longest_run_km && Number(sum.longest_run_km) !== Number(sum.planned_longest_km)) {
        soFar = kmTxt(sum.longest_run_km) + " km" + (sum.longest_run_date ? " · " + fmtDay(sum.longest_run_date) : "");
      }
    } else if (sum.longest_run_km) {
      longRun = sum.longest_run_km + " km" + (sum.longest_run_date ? " · " + fmtDay(sum.longest_run_date) : "");
    } else {
      weeks.forEach(function (w) {
        if ((w.planned_km || 0) > 30) longRun = Math.round(w.planned_km) + " km · " + fmtDay(w.week_start);
      });
    }
    var tsbN = tsb == null ? "—" : ((Number(tsb) >= 0 ? "+" : "") + Math.round(Number(tsb)));
    var parts = [
      "Race-day TSB <b class=\"v3-mono\" style=\"color:#15803d\">" + esc(String(tsbN)) + "</b>",
      "Biggest week <b class=\"v3-mono\">" + esc(String(peak != null ? Math.round(peak) : "—")) + "</b>"
    ];
    if (longRun) parts.push("Longest run <b class=\"v3-mono\">" + esc(longRun) + "</b>" + (sum.planned_longest_km ? " (planned)" : ""));
    if (soFar) parts.push("Longest so far <b class=\"v3-mono\">" + esc(soFar) + "</b>");
    return '<div class="v3-outcome"><p class="v3-outcome-stats">' + parts.join(" · ") + "</p>" +
      '<span style="display:flex;gap:8px;align-items:center"><a href="#" class="v3-lk" id="v3-weeks-table">Weeks as a table</a>' +
      (state.gearOpen ? "" : '<button type="button" class="rv-btn rv-btn--lime" id="v3-apply-plan">Apply to Training</button>') + "</span></div>";
  }

  function bindCalibrate() {
    var set = document.getElementById("v3-open-settings");
    if (set) set.onclick = openSettings;
    bindBlockedDates(document, function () { bumpSetting("", 0); });
    document.querySelectorAll("[data-cal]").forEach(function (btn) {
      btn.onclick = function () {
        bumpSetting(btn.getAttribute("data-cal"), parseInt(btn.getAttribute("data-dir"), 10));
      };
    });
  }

  function bumpSetting(id, dir) {
    state.dirty = true;
    var s = Object.assign({}, settingsOf());
    if (id === "v3-peak-ctl") s.peak_ctl = Math.max(30, (s.peak_ctl || 58) + dir);
    if (id === "v3-max-ramp") s.max_ramp_ctl = Math.max(1, (s.max_ramp_ctl || 4) + dir);
    if (id === "v3-easier") s.easier_every = Math.max(2, (s.easier_every || 3) + dir);
    if (id === "v3-taper") {
      var n = (s.a_taper_factors || [0.77, 0.61, 0.39]).length + dir;
      n = Math.max(2, Math.min(4, n));
      var all = [0.85, 0.77, 0.61, 0.39];
      s.a_taper_factors = all.slice(all.length - n);
    }
    if (id === "v3-mini") s.b_mini_taper_days = Math.max(2, Math.min(7, (s.b_mini_taper_days || 5) + dir));
    state.settings = { settings: s };
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(function () {
      csrfFetch(LOAD_PLAN_PREVIEW, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      }).then(function (r) { return r.json(); }).then(function (p) {
        state.plan = p;
        if (state.overview && p.weeks) {
          state.overview.weeks = p.weeks.map(function (w) {
            var ws = w.week_start;
            if (ws && ws.isoformat) ws = ws;
            return {
              week_start: typeof ws === "string" ? ws.slice(0, 10) : ws,
              week_end: w.week_end,
              phase: w.phase_label || PHASE[w.phase] || w.phase,
              phase_key: w.phase,
              training_tss: w.training_tss,
              race_tss: w.race_tss,
              ctl_projected: w.ctl_end,
              ctl_end: w.ctl_end,
              tsb_end: w.tsb_end,
              races: w.races || [],
              key_sessions: w.key_sessions,
              blocked_reason: w.phase === "blocked" ? "travel" : null
            };
          });
          if (state.overview.summary) {
            if (p.race_day_tsb != null) state.overview.summary.race_day_tsb = Math.round(p.race_day_tsb);
            if (p.peak_week_tss != null) state.overview.summary.biggest_week = Math.round(p.peak_week_tss);
          }
        }
        renderSeason();
      });
    }, 300);
  }

  function renderWeeksTable(weeks) {
    if (!weeks.length) return "";
    return '<section class="rv-card v3-card"><span class="rv-label">Weeks</span>' +
      '<div class="v3-wk v3-wk-h"><span>Week</span><span>Phase</span><span>Target</span><span>Key sessions</span><span>Race</span></div>' +
      weeks.map(function (w, i) {
        var tgt = Math.round(Number(w.training_tss != null ? w.training_tss : w.target_tss) || 0);
        var raceBit = (w.race_tss ? ' <span class="rv-subtitle">+ race ' + Math.round(w.race_tss) + "</span>" : "");
        var chips = (w.races || []).map(function (rr) {
          return '<span class="v3-chip-pri" style="background:' + (rr.priority === "A" ? "#0b1530" : (rr.priority === "B" ? "#fff1dc" : "#e6f4f1")) +
            ";color:" + (rr.priority === "A" ? "#e4ff52" : (rr.priority === "B" ? "#7a3a10" : "#0f766e")) + '">' +
            esc(rr.priority) + "</span> " + esc(rr.name);
        }).join(" · ") || '<span class="rv-subtitle">—</span>';
        var keys = w.key_sessions
          || ((w.races || []).length ? (w.races || []).map(function (rr) { return rr.name; }).join(" · ")
            : (w.phase === "mini_taper" ? "Sharpener · light strength"
              : (w.phase === "recovery" || w.phase === "blocked" ? "Easy runs"
                : (w.phase === "race_week" ? "Shakeouts + race" : "Quality · long · 2 strength"))));
        return '<div class="v3-wk' + (i === 0 ? " v3-wk--on" : "") + '"><span class="v3-mono">' + esc(fmtDay(w.week_start)) +
          "</span><span>" + esc(phaseWords(w)) + '</span><span class="v3-mono"><b>' + tgt + "</b>" + raceBit +
          "</span><span>" + esc(keys) + "</span><span>" + chips + "</span></div>";
      }).join("") + "</section>";
  }

  function applyPlan() {
    var s = settingsOf();
    csrfFetch(LOAD_PLAN_APPLY, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
    }).then(function (r) { return r.json(); }).then(function () {
      state.dirty = false;
      state.gearOpen = false;
      load();
    });
  }

  function roleClass(role) {
    if (role === "quality") return "v3-dy v3-dy-q";
    if (role === "long") return "v3-dy v3-dy-l";
    if (role === "strength") return "v3-dy v3-dy-s";
    if (role === "rest") return "v3-dy v3-dy-r";
    return "v3-dy v3-dy-on";
  }

  var ROLE_SHORT = { run: "Easy", quality: "Qual", long: "Long", strength: "Str", rest: "Rest" };
  var ROLE_FULL = { run: "Easy run", quality: "Quality session", long: "Long run", strength: "Strength", rest: "Rest day" };
  var DAY_FULL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

  function curSettings() { return state.draft || settingsOf(); }

  function isDraftDirty() {
    return !!state.draft && JSON.stringify(state.draft) !== state.draftBase;
  }

  function watchDrawerHost() {
    if (global.A11y) global.A11y.watch(document.getElementById("v3-drawer-host"), { onClose: function () {
      if (document.getElementById("v3-r-save")) { var h = document.getElementById("v3-drawer-host"); h.hidden = true; h.innerHTML = ""; } else requestClose();
    }, canClose: function () { return !document.querySelector(".v2-inline-confirm"); } });
  }

  function closeDrawer() {
    var host = document.getElementById("v3-drawer-host");
    state.draft = null;
    state.draftBase = null;
    if (host) { host.hidden = true; host.innerHTML = ""; }
  }

  function requestClose() {
    var host = document.getElementById("v3-drawer-host");
    if (!isDraftDirty() || !host || !global.V2InlineConfirm) { closeDrawer(); return; }
    var slot = host.querySelector(".v3-drawer-confirm");
    global.V2InlineConfirm.ask(slot || host, {
      message: "Discard unsaved changes?", yes: "Discard", no: "Keep editing"
    }, function () { closeDrawer(); });
  }

  function hasGym(s, i) { return (s.gym_after_run_days || []).indexOf(i) >= 0; }

  function dayChip(role, i, s) {
    s = s && s.day_roles ? s : state.draft || {};
    var gym = role !== "rest" && role !== "strength" && hasGym(s, i);
    var label = (ROLE_FULL[role] || role) + (gym ? " + gym session after the run" : "");
    return '<span class="v3-dycol"><button type="button" class="' + roleClass(role) + '" data-day="' + i + '" title="' + esc(DAY_FULL[i] + ": " + label) +
      '" aria-label="' + esc(DAY_FULL[i] + ": " + label) + '">' + DAY_NAMES[i] +
      '<small>' + esc((ROLE_SHORT[role] || label) + (gym ? " + Str B" : "")) + "</small></button>" +
      (role === "rest" || role === "strength" ? "" :
        '<button type="button" class="v3-gym' + (gym ? " on" : "") + '" data-gym="' + i + '" aria-pressed="' + gym +
        '" aria-label="' + esc(DAY_FULL[i] + ": " + (gym ? "remove" : "add") + " gym session after the run") + '">' + (gym ? "−" : "＋") + "</button>") +
      "</span>";
  }

  var QUALITY_CHOICES = [["threshold", "Threshold"], ["intervals", "Intervals"], ["race_pace", "Race pace"]];

  function advancedHtml(s) {
    var chosen = s.quality_types && s.quality_types.length;
    return '<div class="v3-sec" id="v3-advanced"><span class="rv-label">Advanced</span>' +
      '<div class="v3-rw v3-rw--days"><div class="v3-rl"><b>Quality types</b><span>Which quality sessions the plan may use</span></div>' +
      '<label class="v3-rad"><input type="radio" name="v3-qt" value="phase"' + (chosen ? "" : " checked") + '> Let the phase decide <span class="v3-xs">(default)</span></label>' +
      '<label class="v3-rad"><input type="radio" name="v3-qt" value="choose"' + (chosen ? " checked" : "") + '> Choose</label>' +
      '<div class="v3-qchips" id="v3-qchips">' + QUALITY_CHOICES.map(function (c) {
        var on = chosen && s.quality_types.indexOf(c[0]) >= 0;
        return '<button type="button" class="v3-qchip' + (on ? " on" : "") + '" data-qt="' + c[0] + '" aria-pressed="' + !!on + '"' +
          (chosen ? "" : " disabled") + ">" + c[1] + "</button>";
      }).join("") + "</div></div>" +
      '<div class="v3-rw v3-rw--days"><div class="v3-rl"><b>Ladder starting steps</b><span>Suggested from your last 8 weeks · change if wrong</span></div>' +
      '<div id="v3-ladders"><span class="rv-subtitle">Checking your recent sessions</span></div></div>' +
      warnStepperRows(s) +
      switchRow("Refine drafts with AI", "Web only · max 4 a week · Python draft stays until you accept", "ai_refine_enabled", s.ai_refine_enabled) +
      switchRow("Let AI read my notes", "Review and check-in notes are sent to the configured model", "ai_read_notes", s.ai_read_notes) + "</div>";
  }

  var WARN_STEPS = [
    ["v3-warn-marathon", "warn_marathon_weeks", 8, 1, 26, "Marathon before an A race", "Weeks before an A race when a marathon, or a race over 4 hours, shows red"],
    ["v3-warn-a", "warn_a_weeks", 4, 1, 26, "A race before an A race", "Weeks before an A race when another A race shows red"],
    ["v3-warn-half", "warn_half_weeks", 3, 1, 26, "Hard half marathon", "Weeks after a half marathon raced hard (A, B or RPE 7+) that show amber"],
    ["v3-warn-many", "warn_many_weeks", 8, 1, 26, "Many races window", "Weeks counted for the many-races warning"],
    ["v3-warn-count", "warn_many_count", 3, 2, 20, "Many races count", "Races inside that window that show amber"]
  ];
  function warnStepperRows(s) {
    return WARN_STEPS.map(function (w) {
      var v = s[w[1]] == null ? w[2] : s[w[1]];
      return stepperRow(w[5], w[6], w[0], v + (w[1] === "warn_many_count" ? " races" : " wk"));
    }).join("");
  }

  function switchRow(title, sub, key, on) {
    return '<div class="v3-rw"><div class="v3-rl"><b>' + esc(title) + "</b><span>" + esc(sub) + "</span></div>" +
      '<button type="button" role="switch" class="v3-tgl' + (on ? " on" : "") + '" data-switch="' + key + '" aria-checked="' + !!on +
      '" aria-label="' + esc(title) + '"></button></div>';
  }

  function paintLadders() {
    var box = document.getElementById("v3-ladders");
    if (!box) return;
    var q = state.ladderPanel;
    box.innerHTML = ladderSummaryHtml(q) + '<span class="v3-xs v3-ql-msg" role="status"></span>';
    var ru = box.querySelector("#v3-ql-rules"); if (ru) ru.hidden = false;
    ladderWire(box, q, loadLadders);
  }

  // Goal ladder v2 (board 21b). Every figure and label arrives from /api/goal-ladder (goal_ladder.py); this only paints.
  var gl = { tile: "bq", setup: null, bq: null, time: null, year: null, race: "", margin: null, km: "", editing: false, msg: "" };

  function glTiles() {
    return [["marathon", "Marathon time", "for example sub-4 or 3:30"],
      ["bq", "Boston qualifier", "your standard by age and category, minus the cutoff margin"],
      ["custom", "Custom", "any distance and time, for example a half in 1:45"]].map(function (t) {
      return '<button type="button" class="v3-gl-tile' + (gl.tile === t[0] ? " on" : "") + '" data-tile="' + t[0] + '" aria-pressed="' + (gl.tile === t[0]) + '"><b>' +
        t[1] + '</b><span>' + t[2] + "</span></button>";
    }).join("");
  }
  function glStepper(id, text) {
    return '<div class="v3-gl-stp"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-stp="' + id + '-" aria-label="Decrease">−</button><b class="v3-mono" id="v3-gl-' + id + '">' +
      esc(text) + '</b><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-stp="' + id + '+" aria-label="Increase">+</button></div>';
  }
  function glFields() {
    var st = gl.setup, bq = gl.bq, f = function (l, inner) { return '<div class="v3-gl-fld"><label>' + l + "</label>" + inner + "</div>"; };
    var yearOpts = st.years.map(function (y) { return '<option value="y' + y + '"' + (gl.race === "" && gl.year === y ? " selected" : "") + ">" + (gl.tile === "bq" ? "Boston " : "") + y + "</option>"; }).join("");
    var raceOpts = gl.tile === "bq" ? "" : st.races.map(function (r) { return '<option value="r' + esc(r.id) + '"' + (gl.race === r.id ? " selected" : "") + ">" + esc(r.name) + " · " + esc(r.date) + "</option>"; }).join("");
    var target = f(gl.tile === "bq" ? "Target year" : "Target year or race", '<select class="v3-gl-inp" id="v3-gl-target" aria-label="Target year or race">' + yearOpts + raceOpts + "</select>");
    if (gl.tile === "bq") {
      var who = bq && bq.available
        ? esc(bq.category) + " · " + esc(bq.age) + ' <span class="v3-xs">from your profile</span>'
        : '<span class="v3-xs">' + esc(bq ? bq.error : "") + '</span> <a href="' + esc(st.profile_link) + '">Set it in Settings</a>';
      return target + f("Category · age on race day", '<div class="v3-gl-inp v3-gl-ro">' + who + "</div>") +
        f("Cutoff margin", glStepper("margin", bq && bq.available ? bq.margin : "–")) +
        '<div class="v3-gl-calc" id="v3-gl-calc">' + (bq && bq.available
          ? "Standard " + esc(bq.age_group) + " <b>" + esc(bq.standard) + "</b> − margin " + esc(bq.margin) + "<br>→ aim for <b>" + esc(bq.aim) + "</b> · about <b>" + esc(bq.pace) + "</b>"
          : "Add your birth date and category to see your aim.") + "</div>";
    }
    var tm = gl.time || {};
    return target + (gl.tile === "custom" ? f("Distance (km)", '<input class="v3-gl-inp" id="v3-gl-km" type="number" step="0.1" min="0.4" value="' + esc(gl.km) + '">') : "") +
      f("Goal time", glStepper("time", tm.valid ? tm.text : "–")) +
      '<div class="v3-gl-calc" id="v3-gl-calc">' + (tm.valid ? "Aim for <b>" + esc(tm.text) + "</b> · about <b>" + esc(tm.pace) + "</b>" : "Enter a time.") + "</div>";
  }
  function glSetup(host) {
    host.innerHTML = '<div class="v3-gl-top"><div><span class="rv-label">Goal ladder · set a goal</span><div class="v3-sm">Pick a long goal. The app builds the steps between your current estimate and it.</div></div></div>' +
      '<div class="v3-gl-tiles">' + glTiles() + '</div><div class="v3-gl-fields">' + glFields() + "</div>" +
      '<div class="v3-gl-foot"><span class="v3-sm" id="v3-gl-msg" role="status">' + esc(gl.msg || "Steps are suggested every ~15 min from your estimate. You can edit them after saving.") + "</span>" +
      '<span class="v3-gl-btns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-cancel">Cancel</button><button type="button" class="rv-btn rv-btn--primary v3-gl-go" id="v3-gl-create">Create ladder</button></span></div>';
    host.querySelectorAll("[data-tile]").forEach(function (b) { b.onclick = function () { gl.tile = b.getAttribute("data-tile"); gl.msg = ""; glSetup(host); glRefresh(host); }; });
    var tg = host.querySelector("#v3-gl-target");
    if (tg) tg.onchange = function () {
      var v = tg.value;
      if (v.charAt(0) === "r") gl.race = v.slice(1); else { gl.race = ""; gl.year = parseInt(v.slice(1), 10); }
      glRefresh(host);
    };
    var km = host.querySelector("#v3-gl-km");
    if (km) km.onchange = function () { gl.km = km.value; glRefresh(host); };
    host.querySelectorAll("[data-stp]").forEach(function (b) {
      b.onclick = function () {
        var k = b.getAttribute("data-stp");
        if (k.indexOf("margin") === 0 && gl.bq) gl.margin = k.slice(-1) === "+" ? gl.bq.margin_next : gl.bq.margin_prev;
        if (k.indexOf("time") === 0 && gl.time && gl.time.valid) gl.time = { text: k.slice(-1) === "+" ? gl.time.next : gl.time.prev };
        glRefresh(host);
      };
    });
    host.querySelector("#v3-gl-cancel").onclick = function () { gl.editing = false; loadGoalLadder(); };
    host.querySelector("#v3-gl-create").onclick = function () { glCreate(host); };
  }
  function glRefresh(host) {
    var q = [];
    if (gl.tile === "bq") q.push("year=" + gl.year + (gl.margin != null ? "&margin=" + gl.margin : ""));
    else { q.push("time=" + encodeURIComponent((gl.time && gl.time.text) || "3:59:00")); if (gl.tile === "custom" && gl.km) q.push("km=" + encodeURIComponent(gl.km)); }
    csrfFetch("/api/goal-ladder/preview?" + q.join("&")).then(function (r) { return r.json(); }).then(function (d) {
      if (d.bq) { gl.bq = d.bq; if (gl.margin == null && d.bq.available) gl.margin = d.bq.margin_sec; }
      if (d.time) gl.time = d.time;
      glSetup(host);
    }).catch(function () {});
  }
  function glCreate(host) {
    var body = { type: gl.tile }, msg = host.querySelector("#v3-gl-msg");
    if (gl.tile === "bq") { body.target_year = gl.year; if (gl.margin != null) body.cutoff_margin_sec = gl.margin; }
    else {
      if (!gl.time || !gl.time.valid) { msg.textContent = "Enter a goal time."; return; }
      body.target_seconds = gl.time.sec;
      if (gl.tile === "custom") body.distance_km = parseFloat(gl.km);
      if (gl.race) {
        var r = gl.setup.races.filter(function (x) { return x.id === gl.race; })[0];
        if (r) body.steps = [{ target_sec: gl.time.sec, date: r.date, race_id: r.id }];
      } else body.target_year = gl.year;
    }
    csrfFetch("/api/goal-ladder", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) {
        if (x.ok) { gl.editing = false; loadGoalLadder(); }
        else msg.textContent = typeof x.j.detail === "string" ? x.j.detail : "Check the goal fields.";
      });
  }
  function glNode(n, i) {
    var st = n.kind === "now" ? "now" : (n.met || n.kind === "done" ? "met" : n.kind);
    var mark = n.kind === "now" ? "\u2713" : (st === "met" ? "\u2713" : String(n.step + 1));
    var pick = n.kind !== "now" && n.needs_race ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm v3-gl-pick" data-gl-pick="' + esc(String(n.step)) + '">Pick a race</button>' : "";
    return '<li class="v3-gl-node ' + esc(st) + '"' + (n.kind === "current" ? ' aria-current="step"' : "") + '><i class="v3-mono">' + esc(mark) + '</i>' +
      '<span class="v3-gl-nt"><b class="v3-mono">' + esc(n.pill) + "</b><span>" + esc(n.kind === "now" ? "estimate today" : n.sub) + "</span></span>" +
      (n.kind === "now" ? '<em class="v3-gl-tag">Now</em>' : (n.met ? '<em class="v3-gl-tag">Met</em>' : "")) + pick + "</li>";
  }
  function glCheck(c) {
    return '<div class="v3-gl-ck"><b>' + esc(c.label) + '</b><div class="v3-gl-bar"><i style="width:' + esc(c.pct) + '%"></i></div>' +
      '<span class="v3-mono v3-xs">' + esc(c.now) + " → <b>" + esc(c.need) + '</b></span><span class="v3-gl-st ' + esc(c.status.kind) + '">' + esc(c.status.text) + "</span></div>";
  }
  function glActive(host, d) {
    var b = d.board, cur = b.current;
    host.innerHTML = '<div class="v3-gl-top"><div><span class="rv-label">Goal ladder · ' + esc(b.goal_title) + '</span><div class="v3-sm">' + esc(b.sub) + "</div></div>" +
      '<span class="v3-gl-btns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-edit">Edit steps</button><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-change">Change goal</button></span></div>' +
      '<div class="v3-gl-body"><ol class="v3-gl-nodes">' + b.nodes.map(glNode).join("") + "</ol>" +
      (cur ? '<div class="v3-gl-cur"><div class="v3-gl-curh"><div><span class="rv-label">To reach</span> <b>' + esc(cur.title) + '</b></div><span class="v3-mono">' + esc(cur.met_text) + "</span></div>" +
        '<div class="v3-gl-cks">' + cur.checkpoints.map(glCheck).join("") + "</div></div>" : '<p class="v3-sm">Every step is met.</p>') + "</div>";
    host.querySelectorAll("[data-gl-pick]").forEach(function (pb) { pb.onclick = function () { gl.editing = true; glStart(host); }; });
    host.querySelector("#v3-gl-change").onclick = function () { gl.editing = true; glStart(host); };
    host.querySelector("#v3-gl-edit").onclick = function () { gl.editing = true; glStart(host); };
  }
  function glStart(host) {
    var d = gl.payload, st = d.setup || gl.setup;
    if (!st) return;
    gl.setup = st; gl.year = gl.year || st.default_year; gl.bq = st.bq; gl.time = st.time; gl.margin = st.bq && st.bq.available ? st.bq.margin_sec : null; gl.race = "";
    glSetup(host);
  }
  function loadGoalLadder() {
    csrfFetch("/api/goal-ladder").then(function (r) { return r.json(); }).then(function (d) {
      var root = document.querySelector("#v3-season-root .v3-v4"), host = document.getElementById("v3-goal-ladder");
      if (d.bq_available === undefined) return;  // not a goal-ladder payload
      if (!host) {
        if (!root) return;
        host = document.createElement("section");
        host.className = "rv-card v3-card v3-gl";
        host.id = "v3-goal-ladder";
        root.appendChild(host);
      }
      gl.payload = d;
      if (d.setup) gl.setup = d.setup;
      if (d.board && !gl.editing) glActive(host, d);
      else if (d.goal && !d.board) host.innerHTML = '<span class="rv-label">Goal ladder</span><p class="v3-sm">' + esc(d.error || "No steps yet.") + '</p><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-change">Change goal</button>';
      else if (d.setup || gl.setup) { if (!d.setup) d.setup = gl.setup; glStart(host); }
      var ch = host.querySelector("#v3-gl-change"); if (ch && !d.board) ch.onclick = function () { gl.editing = true; loadGoalLadder(); };
      fitColumns();
    }).catch(function () {});
  }

  function loadLadders() {
    csrfFetch("/api/plan/ladder-state").then(function (r) { return r.json(); }).then(function (d) {
      state.ladderPanel = d.panel || {};
      paintLadders();
    }).catch(function () { var b = document.getElementById("v3-ladders"); if (b) b.textContent = "Ladders unavailable."; });
  }

  function bindAdvanced(host, s) {
    host.querySelectorAll('input[name="v3-qt"]').forEach(function (r) {
      r.onchange = function () {
        s.quality_types = r.value === "phase" ? [] : (s.quality_types && s.quality_types.length ? s.quality_types : ["threshold", "intervals"]);
        host.querySelector("#v3-advanced").outerHTML = advancedHtml(s);
        bindAdvanced(host, s);
        debouncePreview();
      };
    });
    host.querySelectorAll("[data-qt]").forEach(function (b) {
      b.onclick = function () {
        var t = b.getAttribute("data-qt"), cur = (s.quality_types || []).slice(), i = cur.indexOf(t);
        if (i >= 0) { if (cur.length > 1) cur.splice(i, 1); } else cur.push(t);
        s.quality_types = cur;
        b.classList.toggle("on", cur.indexOf(t) >= 0);
        b.setAttribute("aria-pressed", cur.indexOf(t) >= 0);
        host.querySelectorAll("[data-qt]").forEach(function (x) {
          var on = cur.indexOf(x.getAttribute("data-qt")) >= 0; x.classList.toggle("on", on); x.setAttribute("aria-pressed", on);
        });
        debouncePreview();
      };
    });
    host.querySelectorAll("[data-switch]").forEach(function (b) {
      b.onclick = function () {
        var k = b.getAttribute("data-switch"); s[k] = !s[k];
        b.classList.toggle("on", !!s[k]); b.setAttribute("aria-checked", !!s[k]);
      };
    });
    loadLadders();
  }

  function taperChips(s) {
    return (s.a_taper_factors || []).map(function (f, i) {
      return '<label class="v3-tchip"><input type="number" min="10" max="100" step="1" inputmode="numeric" data-taper-week="' + i +
        '" value="' + Math.round(f * 100) + '" aria-label="Taper week ' + (i + 1) + ' percent of normal load"><span>%</span></label>';
    }).join("");
  }

  function openSettings() {
    csrfFetch(PLAN_SETTINGS_API).then(function (r) { return r.json(); }).then(function (data) {
      state.settings = data;
      state.startingCtl = data.starting_ctl != null ? data.starting_ctl : 41;
      state.draft = JSON.parse(JSON.stringify(settingsOf()));
      state.draftBase = JSON.stringify(state.draft);
      renderDrawer();
    });
  }

  function renderDrawer() {
    var host = document.getElementById("v3-drawer-host");
    if (!host) return;
    watchDrawerHost();
    host.hidden = false;
    var s = state.draft;
    var peakCtl = s.peak_ctl || 58;
    host.innerHTML =
      '<div class="v3-drawer-bg" data-close></div>' +
      '<div class="v3-drawer" role="dialog" aria-label="Plan settings">' +
      '<div class="v3-drawer-head"><div><span class="v3-drawer-title">Plan settings</span>' +
      '<span class="rv-subtitle">' + esc((state.plan && state.plan.season_name) || "Season") +
      " · used to build every week's target and draft</span></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<div class="v3-drawer-body">' +
      '<div class="v3-sec"><span class="rv-label">Your week</span>' +
      '<div class="v3-rw v3-rw--days"><div class="v3-rl"><b>Days by role</b><span>Tap a day to change · ＋ adds a gym session after a run · up to 2 quality days</span></div>' +
      '<div class="v3-days" id="v3-days">' +
      (s.day_roles || ROLE_CYCLE).map(function (r, i) { return dayChip(r, i, s); }).join("") + "</div></div>" +
      stepperRow("Time available", "Hours a week the plan can use at its biggest", "v3-hours", window.RvWords.duration((s.hours_available || 8) * 60)) +
      stepperRow("Minimum run days", "Gym moves onto a quality day before a run is dropped", "v3-minrun", (s.min_run_days == null ? 4 : s.min_run_days) + " days") +
      stepperRow("Strength sessions", "Lower A, upper/core B", "v3-str", (s.strength_count == null ? 2 : s.strength_count) + " a week") +
      stepperRow("Plyo sessions", "Plyometrics for Economy", "v3-plyo", (s.plyo_count == null ? 1 : s.plyo_count) + " a week") +
      "</div>" +
      '<div class="v3-sec"><span class="rv-label">Load</span>' +
      '<div class="v3-rw"><div class="v3-rl"><b>Starting fitness</b><span>From your data today</span></div>' +
      '<span class="v3-mono" style="font-size:16px;font-weight:700">CTL ' + Math.round(state.startingCtl) + "</span></div>" +
      stepperRow("Peak fitness to reach", "Suggested 56–60 for 4:30 from your history", "v3-peak", "CTL " + Math.round(peakCtl)) +
      stepperRow("Max ramp", "Above +5 a week raises injury risk", "v3-ramp", "+" + (s.max_ramp_ctl || 4) + " / wk") +
      stepperRow("Deload every", "An easier week every N weeks", "v3-ez-every", "every " + (s.easier_every || 3) + " wk") +
      stepperRow("Deload lighter by", "How much lighter the easier week is", "v3-ez-pct", "−" + Math.round((s.easier_pct || 0.25) * 100) + "%") +
      "</div>" +
      '<div class="v3-sec"><span class="rv-label">Around races</span>' +
      stepperRow("A-race taper length", "Marathon default 3 weeks", "v3-ataper-weeks", (s.a_taper_factors || []).length + " weeks") +
      '<div class="v3-rw"><div class="v3-rl"><b>A-race taper load per week</b><span>% of normal load, first week to race week</span></div>' +
      '<div class="v3-tchips" id="v3-tchips">' + taperChips(s) + "</div></div>" +
      stepperRow("B-race mini-taper days", "Days before a B race", "v3-btaper-days", (s.b_mini_taper_days || 5) + " days") +
      stepperRow("B-race mini-taper lighter by", "How much lighter those days are", "v3-btaper-pct", "−" + Math.round((s.b_mini_taper_pct || 0.3) * 100) + "%") +
      stepperRow("Recovery after A", "Easy days after an A race", "v3-rec-a",
        (s.recovery_after_a_days == null ? 14 : s.recovery_after_a_days) + " days") +
      stepperRow("Recovery after B", "Easy days after a B race", "v3-rec-b",
        (s.recovery_after_b_days == null ? 4 : s.recovery_after_b_days) + " days") +
      '<div class="v3-rw"><div class="v3-rl"><b>C races</b><span>Replace the week\'s long run or quality session</span></div>' +
      '<span class="v3-chip-c">train through</span></div></div>' +
      '<div class="v3-sec"><span class="rv-label">Blocked dates</span>' +
      global.BlockedDates.html(s.blocked_ranges || [], null) + "</div>" +
      '<div class="v3-sec"><span class="rv-label">Guardrails</span>' +
      '<div class="v3-rw"><div class="v3-rl"><b>Hard days apart</b></div><span class="v3-mono" style="font-weight:700">' +
      (s.hard_days_apart_hours || 48) + " h</span></div>" +
      '<div class="v3-rw"><div class="v3-rl"><b>Long run share</b><span>Of the week\'s TSS</span></div><span class="v3-mono" style="font-weight:700">≤ 30%</span></div>' +
      '<div class="v3-rw"><div class="v3-rl"><b>Weekly ceiling</b><span>Never plan above, from your 4-week load</span></div>' +
      '<span class="v3-mono" style="font-weight:700">' + (s.guardrail_mult || 1.3) + " × avg</span></div></div>" +
      '<div class="v3-sec" id="v3-base-blocks"></div>' +
      '<div class="v3-sec" id="v3-weight-guard"></div>' +
      advancedHtml(s) + "</div>" +
      '<div class="v3-drawer-foot"><div class="v3-drawer-confirm"></div>' +
      '<span class="rv-subtitle" id="v3-settings-preview">Changes stay a draft until you save.</span>' +
      '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" id="v3-settings-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--primary" id="v3-settings-apply">Save and update plan</button></div></div></div>';
    host.querySelectorAll("[data-close]").forEach(function (el) { el.onclick = requestClose; });
    document.getElementById("v3-settings-cancel").onclick = closeDrawer;
    function paintDays() {
      document.getElementById("v3-days").innerHTML = (s.day_roles || ROLE_CYCLE).map(function (r, i) { return dayChip(r, i, s); }).join("");
      bindDays();
    }
    function bindDays() {
      host.querySelectorAll("[data-day]").forEach(function (btn) {
        btn.onclick = function () {
          var roles = (s.day_roles || ROLE_CYCLE).slice();
          var i = parseInt(btn.getAttribute("data-day"), 10), n = ROLE_CYCLE.indexOf(roles[i]);
          do {
            n = (n + 1) % ROLE_CYCLE.length;
            roles[i] = ROLE_CYCLE[n];
          } while (roles[i] === "quality" && roles.filter(function (r) { return r === "quality"; }).length > 2);
          s.day_roles = roles;
          if (roles[i] === "rest" || roles[i] === "strength") s.gym_after_run_days = (s.gym_after_run_days || []).filter(function (d) { return d !== i; });
          paintDays();
          debouncePreview();
        };
      });
      host.querySelectorAll("[data-gym]").forEach(function (btn) {
        btn.onclick = function () {
          var i = parseInt(btn.getAttribute("data-gym"), 10), g = (s.gym_after_run_days || []).slice(), at = g.indexOf(i);
          if (at >= 0) g.splice(at, 1); else g.push(i);
          s.gym_after_run_days = g.sort();
          paintDays();
          debouncePreview();
        };
      });
    }
    bindDays();
    host.querySelectorAll("[data-step]").forEach(function (btn) {
      btn.onclick = function () {
        stepSetting(s, btn.getAttribute("data-step"), parseInt(btn.getAttribute("data-dir"), 10));
        paintSettingsLabels(s);
        debouncePreview();
      };
    });
    bindTaperChips(host, s);
    bindAdvanced(host, s);
    bindBlockedDates(host, function (ns) { s.blocked_ranges = ns.blocked_ranges; renderDrawer(); });
    if (global.PlanSettingsBaseBlocks) global.PlanSettingsBaseBlocks.mount(document.getElementById("v3-base-blocks"));
    if (global.PlanSettingsWeight) global.PlanSettingsWeight.mount(document.getElementById("v3-weight-guard"));
    document.getElementById("v3-settings-apply").onclick = function () { saveSettings(s); };
    debouncePreview();
  }

  function bindTaperChips(host, s) {
    host.querySelectorAll("[data-taper-week]").forEach(function (inp) {
      inp.onchange = function () {
        var i = parseInt(inp.getAttribute("data-taper-week"), 10);
        var v = Math.max(10, Math.min(100, Math.round(Number(inp.value) || 0)));
        var f = (s.a_taper_factors || []).slice();
        f[i] = v / 100;
        s.a_taper_factors = f;
        inp.value = v;
        debouncePreview();
      };
    });
  }

  function stepperRow(title, sub, id, value) {
    return '<div class="v3-rw"><div class="v3-rl"><b>' + esc(title) + "</b><span>" + esc(sub) + "</span></div>" +
      '<div class="v3-stp"><button type="button" class="rv-btn rv-btn--icon" data-step="' + id + '" data-dir="-1" aria-label="Less ' + esc(title) + '">−</button>' +
      "<b id=\"" + id + "-lab\">" + esc(value) + "</b>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-step="' + id + '" data-dir="1" aria-label="More ' + esc(title) + '">+</button></div></div>';
  }

  function pctStep(cur, dflt, dir, lo, hi) {
    var v = Math.round((cur == null ? dflt : cur) * 100) + dir * 5;
    return Math.max(lo, Math.min(hi, v)) / 100;
  }

  function stepSetting(s, id, dir) {
    WARN_STEPS.forEach(function (w) {
      if (id === w[0]) s[w[1]] = Math.max(w[3], Math.min(w[4], (s[w[1]] == null ? w[2] : s[w[1]]) + dir));
    });
    if (id === "v3-hours") s.hours_available = Math.max(4, (s.hours_available || 8) + dir);
    if (id === "v3-minrun") s.min_run_days = Math.max(1, Math.min(7, (s.min_run_days == null ? 4 : s.min_run_days) + dir));
    if (id === "v3-str") s.strength_count = Math.max(0, Math.min(5, (s.strength_count == null ? 2 : s.strength_count) + dir));
    if (id === "v3-plyo") s.plyo_count = Math.max(0, Math.min(3, (s.plyo_count == null ? 1 : s.plyo_count) + dir));
    if (id === "v3-peak") s.peak_ctl = Math.max(30, (s.peak_ctl || 58) + dir);
    if (id === "v3-ramp") s.max_ramp_ctl = Math.max(1, (s.max_ramp_ctl || 4) + dir);
    if (id === "v3-ez-every") s.easier_every = Math.max(2, Math.min(8, (s.easier_every || 3) + dir));
    if (id === "v3-ez-pct") s.easier_pct = pctStep(s.easier_pct, 0.25, dir, 5, 50);
    if (id === "v3-ataper-weeks") {
      var f = (s.a_taper_factors || [0.77, 0.61, 0.39]).slice();
      var n = Math.max(2, Math.min(4, f.length + dir));
      var all = [0.85, 0.77, 0.61, 0.39];
      while (f.length > n) f.shift();
      while (f.length < n) f.unshift(all[Math.max(0, all.length - f.length - 1)]);
      s.a_taper_factors = f;
      var box = document.getElementById("v3-tchips");
      if (box) { box.innerHTML = taperChips(s); bindTaperChips(document, s); }
    }
    if (id === "v3-btaper-days") s.b_mini_taper_days = Math.max(2, Math.min(7, (s.b_mini_taper_days || 5) + dir));
    if (id === "v3-btaper-pct") s.b_mini_taper_pct = pctStep(s.b_mini_taper_pct, 0.3, dir, 5, 60);
    if (id === "v3-rec-a") s.recovery_after_a_days = Math.max(7, Math.min(28, (s.recovery_after_a_days == null ? 14 : s.recovery_after_a_days) + dir));
    if (id === "v3-rec-b") s.recovery_after_b_days = Math.max(0, Math.min(7, (s.recovery_after_b_days == null ? 4 : s.recovery_after_b_days) + dir));
  }

  function paintSettingsLabels(s) {
    WARN_STEPS.forEach(function (w) {
      setLab(w[0] + "-lab", (s[w[1]] == null ? w[2] : s[w[1]]) + (w[1] === "warn_many_count" ? " races" : " wk"));
    });
    setLab("v3-hours-lab", window.RvWords.duration((s.hours_available || 8) * 60));
    setLab("v3-minrun-lab", (s.min_run_days == null ? 4 : s.min_run_days) + " days");
    setLab("v3-str-lab", (s.strength_count == null ? 2 : s.strength_count) + " a week");
    setLab("v3-plyo-lab", (s.plyo_count == null ? 1 : s.plyo_count) + " a week");
    setLab("v3-peak-lab", "CTL " + Math.round(s.peak_ctl || 58));
    setLab("v3-ramp-lab", "+" + (s.max_ramp_ctl || 4) + " / wk");
    setLab("v3-ez-every-lab", "every " + (s.easier_every || 3) + " wk");
    setLab("v3-ez-pct-lab", "−" + Math.round((s.easier_pct || 0.25) * 100) + "%");
    setLab("v3-ataper-weeks-lab", (s.a_taper_factors || []).length + " weeks");
    setLab("v3-btaper-days-lab", (s.b_mini_taper_days || 5) + " days");
    setLab("v3-btaper-pct-lab", "−" + Math.round((s.b_mini_taper_pct || 0.3) * 100) + "%");
    setLab("v3-rec-a-lab", (s.recovery_after_a_days == null ? 14 : s.recovery_after_a_days) + " days");
    setLab("v3-rec-b-lab", (s.recovery_after_b_days == null ? 4 : s.recovery_after_b_days) + " days");
  }

  function setLab(id, t) {
    var el = document.getElementById(id);
    if (el) el.textContent = t;
  }

  function debouncePreview() {
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(function () {
      var s = Object.assign({}, curSettings());
      var rd = state.raceDraft;
      if (rd && rd.id && rd.recovery_days_default != null) {
        s.race_id = rd.id;
        s.race_recovery_days = effectiveRecovery(rd);
      }
      csrfFetch(LOAD_PLAN_PREVIEW, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      }).then(function (r) { return r.json(); }).then(function (p) {
        var el = document.getElementById("v3-settings-preview");
        var tsb = p.race_day_tsb;
        if (el) el.innerHTML = "Preview: peak week <b class=\"v3-mono\">" + Math.round(p.peak_week_tss || 0) +
          "</b> · race-day TSB <b class=\"v3-mono\" style=\"color:#15803d\">" +
          ((tsb >= 0 ? "+" : "") + Math.round(tsb || 0)) + "</b> · " + ((p.weeks || []).length) + " weeks";
        var rbox = document.getElementById("v3-r-preview-body");
        if (rbox && state.raceDraft) fillRacePreview(rbox, p);
      });
    }, 300);
  }

  function saveSettings(s) {
    if (state.saving) return;
    state.saving = true;
    var btn = document.getElementById("v3-settings-apply");
    if (btn) btn.disabled = true;
    csrfFetch(PLAN_SETTINGS_API, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
    }).then(function (r) {
      if (!r.ok) throw new Error("Could not save settings");
      return csrfFetch(LOAD_PLAN_APPLY, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      });
    }).then(function () { state.draftBase = JSON.stringify(s); location.reload(); }, function () {
      state.saving = false;
      if (btn) btn.disabled = false;
      var el = document.getElementById("v3-settings-preview");
      if (el) el.textContent = "Could not save settings. Nothing was changed.";
    });
  }

  function findRaceForModal(id) {
    if (id == null || id === "") return null;
    var sid = String(id);
    var found = listedRaces().filter(function (r) { return String(r.id) === sid; })[0] || null;
    if (found) return found;
    ((state.season && state.season.seasons) || []).forEach(function (s) {
      (s.races || []).forEach(function (r) { if (String(r.id) === sid) found = r; });
    });
    (((state.season && state.season.current) || {}).races || []).forEach(function (r) {
      if (String(r.id) === sid) found = r;
    });
    return found;
  }

  function addDaysISO(iso, n) {
    var p = String(iso || "").slice(0, 10).split("-");
    if (p.length < 3) return "";
    var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
    if (isNaN(d.getTime())) return "";
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }

  function monthsBeforeISO(iso, months) {
    var p = String(iso || "").slice(0, 10).split("-");
    if (p.length < 3) return "";
    var y = +p[0];
    var m = +p[1] - 1 - months;
    var day = +p[2];
    var first = new Date(Date.UTC(y, m, 1));
    var last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate();
    first.setUTCDate(Math.min(day, last));
    return first.toISOString().slice(0, 10);
  }

  function suggestSeasonStart(raceDate, raceId) {
    var seasons = (ov().seasons) || [];
    var prev = null;
    seasons.forEach(function (s) {
      if (!s || !s.end) return;
      if (raceId && String(s.a_race_id) === String(raceId)) return;
      if (raceDate && String(s.end).slice(0, 10) >= String(raceDate).slice(0, 10)) return;
      if (!prev || String(s.end) > String(prev.end)) prev = s;
    });
    if (prev) {
      var after = prev.recovery && prev.recovery.end
        ? addDaysISO(prev.recovery.end, 1)
        : addDaysISO(prev.end, 1);
      if (after && (!raceDate || after < raceDate)) return after;
    }
    return monthsBeforeISO(raceDate, 6);
  }

  // BB-6: the add/edit warning. Shown when date, distance or priority changed (always for a new race).
  function warnCheck(host, d) {
    if (!global.SeasonReadiness) return;
    var o = d.orig;
    var changed = !o || o.race_date !== d.race_date || Number(o.distance_km) !== Number(d.distance_km) || o.priority !== d.priority;
    var box = host.querySelector("#v3-r-warn");
    if (!box) return;
    if (d.repaintKeepWarn && d.warnRes) { // a choice was just made: keep the warning and the choice on screen
      d.repaintKeepWarn = false;
      box.innerHTML = global.SeasonReadiness.warnHtml(d.warnRes, d);
      global.SeasonReadiness.wireChoices(host, d, clock);
      return;
    }
    if (!changed) { box.innerHTML = ""; return; }
    global.SeasonReadiness.checkForm(host, d, clock);
  }

  function openRaceModal(id) {
    var host = document.getElementById("v3-drawer-host");
    if (!host) return;
    watchDrawerHost();
    var existing = findRaceForModal(id);
    host.hidden = false;
    var r = existing || { name: "", race_date: "", distance_km: 21.1, priority: "C", planned_rpe: 6, goal_time_seconds: "", notes: "" };
    // Overview rows use `date` (not race_date) and `notes` is the plan line — skip that.
    state.raceDraft = {
      id: id,
      name: r.name || "",
      race_date: String(r.race_date || r.date || "").slice(0, 10),
      distance_km: r.distance_km || 21.1,
      priority: r.priority || "C",
      planned_rpe: r.planned_rpe || 6,
      goal_time_seconds: r.goal_time_seconds || r.target_sec || r.goal_sec || null,
      notes: r.run_as != null ? "" : (r.notes || ""),
      status_estimate_sec: r.status_estimate_sec || r.estimate_sec,
      season_start: r.season_start || "",
      season_start_custom: !!r.season_start,
      recovery_days: r.recovery_days != null ? r.recovery_days : null,
      recovery_days_default: r.recovery_days_default != null ? r.recovery_days_default : null,
      recovery_days_effective: r.recovery_days_effective != null ? r.recovery_days_effective : null,
      recovery_orig: r.recovery_days_effective != null ? r.recovery_days_effective : null,
      orig: existing ? { race_date: String(r.race_date || r.date || "").slice(0, 10), distance_km: r.distance_km, priority: r.priority } : null
    };
    paintRaceModal(host, existing);
  }

  // W-1: Pacing section. The backend owns suggestions (pacing_plan.suggest); JS only formats.
  function pacingHtml(d) {
    var pl = d.pacing || {};
    var sug = d.pacing_suggestion;
    var opts = sug && sug.options ? Object.keys(sug.options) : [];
    var type = pl.cap_type || "hr";
    var isPow = type === "power";
    var capVal = pl.cap_value != null ? (type === "pace" ? clock(pl.cap_value).replace(/^0:/, "") : pl.cap_value) : "";
    var thenVal = pl.then_target != null ? (isPow ? pl.then_target : clock(pl.then_target).replace(/^0:/, "")) : "";
    var rule = sug && sug.options && sug.options[type] ? sug.options[type].rule : "";
    return '<div class="v3-f" id="v3-r-pacing"><span>Pacing · start cap</span>' +
      '<div class="v3-grid-2b">' +
      '<label class="v3-f">First km<input class="v3-in v3-mono" id="v3-p-km" inputmode="decimal" value="' + esc(String(pl.cap_km != null ? pl.cap_km : (sug && sug.cap_km) || 5)) + '"></label>' +
      '<label class="v3-f">Cap by<select class="v3-in" id="v3-p-type">' +
      [["hr", "Heart rate"], ["power", "Power"], ["pace", "Pace"]].map(function (o) {
        return '<option value="' + o[0] + '"' + (o[0] === type ? " selected" : "") + ">" + o[1] + "</option>";
      }).join("") + "</select></label></div>" +
      '<div class="v3-grid-2b">' +
      '<label class="v3-f">Cap ' + (type === "hr" ? "(bpm, at most)" : type === "power" ? "(W, at most)" : "(m:ss/km, no faster)") +
      '<input class="v3-in v3-mono" id="v3-p-cap" value="' + esc(String(capVal)) + '"></label>' +
      '<label class="v3-f">Then ' + (isPow ? "(W)" : "(m:ss/km)") + '<input class="v3-in v3-mono" id="v3-p-then" value="' + esc(String(thenVal)) + '"></label></div>' +
      '<label class="v3-f">Pacing notes<input class="v3-in" id="v3-p-notes" value="' + esc(pl.notes || "") + '"></label>' +
      '<span class="rv-subtitle" id="v3-p-rule">' + (rule ? "Suggested: " + esc(rule) : (d.id ? (opts.length ? "" : "Set a goal time and thresholds in Settings for a suggestion.") : "Save the race to get a suggestion.")) + "</span>" +
      (rule ? '<button type="button" class="v3-link" id="v3-p-use">Use suggestion</button>' : "") +
      (d.pacing ? '<button type="button" class="v3-link" id="v3-p-clear">Clear pacing plan</button>' : "") +
      "</div>";
  }

  function loadPacing(d, host, existing) {
    if (!d.id || d.pacingLoaded) return;
    d.pacingLoaded = true;
    Promise.all([
      fetch(RACES_API + "/" + encodeURIComponent(d.id), { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }),
      fetch("/api/races/" + encodeURIComponent(d.id) + "/pacing-suggestion", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; })
    ]).then(function (res) {
      if (state.raceDraft !== d) return;
      d.pacing = res[0].pacing_plan || null;
      d.pacing_suggestion = res[1];
      paintRaceModal(host, existing);
    }).catch(function () {});
  }

  function pacingPayload(d) {
    if (!d.pacing) return null;
    var p = d.pacing;
    return { cap_km: p.cap_km, cap_type: p.cap_type, cap_value: p.cap_value, then_target: p.then_target || null, notes: p.notes || null };
  }

  function effectiveRecovery(d) {
    if (d.recovery_days != null) return d.recovery_days;
    return d.recovery_days_default != null ? d.recovery_days_default : 0;
  }

  function recoveryRowHtml(d) {
    var n = effectiveRecovery(d);
    var def = d.recovery_days_default;
    var hint = def != null ? "default " + d.priority + " · " + def + " day" + (def === 1 ? "" : "s") : "";
    return '<div class="v3-f"><span>Recovery after this race</span><div class="v3-rec-row">' +
      '<div class="v3-stp"><button type="button" class="rv-btn rv-btn--icon" data-rec-step="-1" aria-label="Less">−</button>' +
      '<b id="v3-r-rec-lab">' + n + " day" + (n === 1 ? "" : "s") + "</b>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-rec-step="1" aria-label="More">+</button></div>' +
      '<span class="rv-subtitle" id="v3-r-rec-hint">' + esc(hint) + "</span>" +
      (d.recovery_days != null && d.recovery_days !== def
        ? '<button type="button" class="v3-link" id="v3-r-rec-reset">Reset to default</button>' : "") +
      (d.id && window.RecoveryPopover
        ? '<button type="button" class="v3-link" id="v3-r-rec-pop">Save and re-draft the week…</button>' : "") +
      "</div></div>";
  }

  function recoveryChipsHtml(d) {
    var def = d.recovery_days_default;
    var cur = d.recovery_days;
    function chip(label, val, on) {
      return '<button type="button" class="v3-rec-chip' + (on ? " on" : "") + '" data-rec-chip="' + val + '">' + esc(label) + "</button>";
    }
    return chip("Fresh · 1 day", "1", cur === 1) + chip("OK · 2 days", "2", cur === 2) +
      chip("Tired · " + (def != null ? def + (def === 1 ? " day" : " days") : "default"), "default", cur == null);
  }

  function paintRaceModal(host, existing) {
    var d = state.raceDraft;
    var today = (state.season && state.season.today) || "";
    var raceDay = d.race_date && today && d.race_date <= today;
    var rpeHint = d.planned_rpe >= 8 ? (d.planned_rpe + " = race effort.") : "5–6 = run it as a long run.";
    host.innerHTML =
      '<div class="v3-drawer-bg" data-close></div>' +
      '<div class="v3-modal" role="dialog" aria-label="Edit race">' +
      '<div class="v3-modal-head"><div class="v3-modal-head-l">' + badgeHtml(d.priority, false) +
      "<div><span class=\"v3-drawer-title\">" + (d.id ? "Edit race" : "Add race") + "</span>" +
      '<span class="rv-subtitle">' + esc((state.plan && state.plan.season_name) || "") + "</span></div></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<div class="v3-modal-cols">' +
      '<div class="v3-modal-left">' +
      '<div class="v3-grid-2"><label class="v3-f">Race name<input class="v3-in" id="v3-r-name" value="' + esc(d.name) + '"></label>' +
      '<label class="v3-f">Date<input class="v3-in v3-mono" id="v3-r-date" type="date" value="' + esc(d.race_date) + '"></label></div>' +
      '<div class="v3-f"><span>Distance</span><div class="v3-seg" id="v3-r-dist">' +
      DIST_CHIPS.map(function (c) {
        var on = Math.abs((d.distance_km || 0) - c.km) < 0.2;
        return '<button type="button" class="v3-sg' + (on ? " on" : "") + '" data-km="' + c.km + '">' + c.label + "</button>";
      }).join("") +
      '<button type="button" class="v3-sg' + (d.distance_other ? " on" : "") + '" data-km="other">Other…</button></div>' +
      (d.distance_other ? '<input class="v3-in v3-mono" id="v3-r-km" type="number" min="0.1" step="0.1" aria-label="Distance km" placeholder="Distance km" value="' + esc(d.distance_km || "") + '" style="max-width:140px">' : "") + '</div>' +
      '<div class="v3-f"><span>Priority · what the plan does around it</span><div class="v3-seg" id="v3-r-pri">' +
      priCard("A", "Season target", "Peak + full taper. Ends the season.", d.priority) +
      priCard("B", "Tune-up", "3–5 day mini-taper. Recalibrates.", d.priority) +
      priCard("C", "Train through", "No taper. Replaces a key session.", d.priority) +
      "</div></div>" +
      (d.priority === "A"
        ? '<label class="v3-f">Season starts<input class="v3-in v3-mono" id="v3-r-season-start" type="date" value="' +
          esc(d.season_start_custom ? (d.season_start || "") : suggestSeasonStart(d.race_date, d.id)) + '">' +
          '<span class="rv-subtitle">6 months before this race, or the day after the previous A race. Change the date to set it yourself.</span></label>'
        : "") +
      '<div id="v3-r-warn" class="v3-wl-slot" aria-live="polite"></div>' +
      '<div class="v3-grid-2b"><label class="v3-f">Target time<input class="v3-in v3-mono" id="v3-r-goal" value="' +
      esc(d.goal_time_seconds ? clock(d.goal_time_seconds) : "") + '" placeholder="h:mm:ss" style="font-size:18px;font-weight:700">' +
      '<span class="rv-subtitle" id="v3-r-pace"></span></label>' +
      '<div class="v3-f"><span>Planned effort · RPE</span><div class="v3-rpg" id="v3-r-rpe">' +
      [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (n) {
        return '<button type="button" class="rv-pick v3-rp' + (n === d.planned_rpe ? " on" : "") + '" data-rpe="' + n + '">' + n + "</button>";
      }).join("") + "</div><span class=\"rv-subtitle\" title=\"Est. TSS = time × intensity² × 100\">" + esc(rpeHint) + "</span></div></div>" +
      recoveryRowHtml(d) +
      statusEstBox(d) +
      pacingHtml(d) +
      '<label class="v3-f">Notes<input class="v3-in" id="v3-r-notes" placeholder="Course, start time, travel, shoes…" value="' + esc(d.notes || "") + '"></label>' +
      (raceDay
        ? '<div class="v3-after"><span class="rv-label">After the race</span><div class="v3-grid-2">' +
          '<label class="v3-f">Chip time<input class="v3-in v3-mono" id="v3-r-chip" placeholder="h:mm:ss"></label>' +
          '<span class="rv-subtitle">A synced run on that date is matched automatically.</span></div>' +
          '<div class="v3-f"><span>Recovery</span><div class="v3-rec-chips" id="v3-r-rec-chips">' + recoveryChipsHtml(d) + "</div></div></div>"
        : '<p class="rv-subtitle">Opens on race day</p>') +
      "</div>" +
      '<div class="v3-modal-right"><span class="rv-label">What this changes</span>' +
      '<div class="v3-pv" id="v3-r-preview-body"><p class="rv-subtitle">' + PV_EMPTY + '</p></div>' +
      '<p class="rv-subtitle" style="font-size:12px">Changes show on the Season chart as you edit and apply when you save.</p></div></div>' +
      (d.error ? '<p class="v3-r-error" id="v3-r-error" role="alert" style="color:#b91c1c;margin:8px 20px">' + esc(d.error) + "</p>" : "") +
      '<div class="v3-modal-foot">' +
      (d.id ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-r-del">Delete race</button>' : "<span></span>") +
      '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" data-close>Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--primary" id="v3-r-save">Save and update plan</button></div></div></div>';
    host.querySelectorAll("[data-close]").forEach(function (el) {
      el.onclick = function () { host.hidden = true; host.innerHTML = ""; };
    });
    document.getElementById("v3-r-name").oninput = function (e) { d.name = e.target.value; };
    document.getElementById("v3-r-date").oninput = function (e) {
      d.race_date = e.target.value;
      if (d.priority === "A" && !d.season_start_custom) {
        var startEl = document.getElementById("v3-r-season-start");
        if (startEl) startEl.value = suggestSeasonStart(d.race_date, d.id);
      }
      debouncePreview();
      d.warnChoice = ""; warnCheck(host, d);
    };
    var seasonStartEl = document.getElementById("v3-r-season-start");
    if (seasonStartEl) seasonStartEl.oninput = function (e) {
      d.season_start = e.target.value;
      d.season_start_custom = true;
    };
    document.getElementById("v3-r-goal").oninput = function (e) {
      d.goal_time_seconds = parseClock(e.target.value);
      paintPace();
      debouncePreview();
    };
    document.getElementById("v3-r-notes").oninput = function (e) { d.notes = e.target.value; };
    loadPacing(d, host, existing);
    d.repaint = function () { paintRaceModal(host, existing); };
    warnCheck(host, d);
    function pacingRead() {
      var type = document.getElementById("v3-p-type").value;
      var cap = document.getElementById("v3-p-cap").value, then = document.getElementById("v3-p-then").value;
      var num = function (v, isTime) { return isTime ? parseClock(v) : (parseFloat(v) || null); };
      d.pacing = {
        cap_km: parseFloat(document.getElementById("v3-p-km").value) || 5,
        cap_type: type,
        cap_value: num(cap, type === "pace"),
        then_target: num(then, type !== "power"),
        notes: document.getElementById("v3-p-notes").value
      };
      if (!d.pacing.cap_value) d.pacing = null;
    }
    ["v3-p-km", "v3-p-cap", "v3-p-then", "v3-p-notes"].forEach(function (i) { document.getElementById(i).oninput = pacingRead; });
    document.getElementById("v3-p-type").onchange = function () {
      var t = this.value, o = d.pacing_suggestion && d.pacing_suggestion.options && d.pacing_suggestion.options[t];
      d.pacing = o ? { cap_km: d.pacing_suggestion.cap_km, cap_type: t, cap_value: o.cap_value, then_target: o.then_target, notes: (d.pacing && d.pacing.notes) || "" }
                   : Object.assign({}, d.pacing || { cap_km: 5 }, { cap_type: t, cap_value: null });
      paintRaceModal(host, existing);
    };
    var useBtn = document.getElementById("v3-p-use");
    if (useBtn) useBtn.onclick = function () {
      var t = document.getElementById("v3-p-type").value, o = d.pacing_suggestion.options[t];
      d.pacing = { cap_km: d.pacing_suggestion.cap_km, cap_type: t, cap_value: o.cap_value, then_target: o.then_target, notes: (d.pacing && d.pacing.notes) || "" };
      paintRaceModal(host, existing);
    };
    var clrBtn = document.getElementById("v3-p-clear");
    if (clrBtn) clrBtn.onclick = function () { d.pacing = null; d.pacingCleared = true; paintRaceModal(host, existing); };
    host.querySelectorAll("[data-km]").forEach(function (btn) {
      btn.onclick = function () {
        var km = btn.getAttribute("data-km");
        if (km === "other") { d.distance_other = true; paintRaceModal(host, existing); return; }
        d.distance_other = false;
        d.distance_km = parseFloat(km);
        paintRaceModal(host, existing);
        debouncePreview();
      };
    });
    var kmIn = document.getElementById("v3-r-km");
    if (kmIn) kmIn.oninput = function () {
      var v = parseFloat(kmIn.value);
      if (v > 0) { d.distance_km = v; debouncePreview(); }
    };
    host.querySelectorAll("[data-pri]").forEach(function (btn) {
      btn.onclick = function () { d.priority = btn.getAttribute("data-pri"); d.warnChoice = ""; paintRaceModal(host, existing); debouncePreview(); };
    });
    host.querySelectorAll("[data-rpe]").forEach(function (btn) {
      btn.onclick = function () { d.planned_rpe = parseInt(btn.getAttribute("data-rpe"), 10); paintRaceModal(host, existing); debouncePreview(); };
    });
    host.querySelectorAll("[data-rec-step]").forEach(function (btn) {
      btn.onclick = function () {
        var cur = effectiveRecovery(d);
        d.recovery_days = Math.max(0, Math.min(28, cur + parseInt(btn.getAttribute("data-rec-step"), 10)));
        paintRaceModal(host, existing);
      };
    });
    var recPop = document.getElementById("v3-r-rec-pop");
    if (recPop) recPop.onclick = function () {
      window.RecoveryPopover.open(recPop, {
        race: { id: d.id, name: d.name, race_date: d.race_date, priority: d.priority },
        effective: effectiveRecovery(d), "default": d.recovery_days_default,
        firstDay: false,
        onSaved: function () { host.hidden = true; host.innerHTML = ""; if (typeof load === "function") load(); }
      });
    };
    var recReset = document.getElementById("v3-r-rec-reset");
    if (recReset) recReset.onclick = function () { d.recovery_days = null; paintRaceModal(host, existing); };
    host.querySelectorAll("[data-rec-chip]").forEach(function (btn) {
      btn.onclick = function () {
        var v = btn.getAttribute("data-rec-chip");
        d.recovery_days = v === "default" ? null : parseInt(v, 10);
        paintRaceModal(host, existing);
      };
    });
    document.getElementById("v3-r-save").onclick = function () { saveRace(d.id); };
    var del = document.getElementById("v3-r-del");
    if (del) del.onclick = function () {
      window.V2InlineConfirm.ask(del.parentNode, {
        message: "Delete this race? A calibrating A race will recalibrate the projection.", yes: "Delete", no: "Keep"
      }, function () {
        csrfFetch(RACES_API + "/" + encodeURIComponent(d.id), { method: "DELETE" })
          .then(function () { location.reload(); });
      });
    };
    paintPace();
    debouncePreview();
  }

  function priCard(pri, title, sub, on) {
    return '<button type="button" class="v3-pri' + (on === pri ? " on" : "") + '" data-pri="' + pri + '">' +
      '<span class="v3-pri-h">' + badgeHtml(pri, false) + "<b>" + esc(title) + "</b></span>" +
      '<span class="rv-subtitle" style="font-size:12px">' + esc(sub) + "</span></button>";
  }

  function statusEstBox(d) {
    if (d.priority === "C") {
      return '<div class="v3-est"><span class="rv-label">From Status</span><span>Train through. No taper on the estimate.</span></div>';
    }
    var est = clock(d.status_estimate_sec);
    var gap = d.status_estimate_sec != null && d.goal_time_seconds
      ? d.status_estimate_sec - d.goal_time_seconds : null;
    var gapTxt = gap == null ? "" : ((gap >= 0 ? "+" : "") + clock(Math.abs(gap)) + " vs target");
    return '<div class="v3-est"><span class="rv-label">From Status</span>' +
      "<span>All-out estimate <b class=\"v3-mono\" style=\"color:" + (gap != null && gap > 0 ? "#b91c1c" : "#15803d") + '">' +
      esc(est) + "</b></span>" +
      (gapTxt ? '<span class="v3-gap">' + esc(gapTxt) + "</span>" : "") + "</div>";
  }

  function paintPace() {
    var el = document.getElementById("v3-r-pace");
    var d = state.raceDraft;
    if (!el || !d || !d.goal_time_seconds || !d.distance_km) return;
    var spk = d.goal_time_seconds / d.distance_km;
    el.textContent = clock(spk).replace(/^0:/, "") + " /km";
  }

  var PV_EMPTY = "Add a date to see what changes.";

  function finiteNum(v) {
    if (v == null || v === "") return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }

  // One label for a week from either list: the preview has phase (key) + phase_label,
  // the overview has phase (label) + phase_key.
  function weekPhaseLabel(w) {
    if (!w) return "";
    var l = w.phase_label || PHASE[w.phase_key] || PHASE[w.phase] || w.phase || "";
    return String(l).replace(/_/g, " ");
  }

  // Pure: rows for the weeks that change. Same fields both sides (training_tss, phase label);
  // a week with a value missing on either side, or already over, is left out.
  function racePreviewRows(before, after, todayIso) {
    var byStart = {};
    (before || []).forEach(function (w) { if (w && w.week_start) byStart[String(w.week_start).slice(0, 10)] = w; });
    var rows = [];
    (after || []).forEach(function (w) {
      if (!w || !w.week_start) return;
      var ws = String(w.week_start).slice(0, 10);
      var we = String(w.week_end || w.week_start).slice(0, 10);
      if (todayIso && we < todayIso) return;
      var prev = byStart[ws];
      if (!prev) return;
      var t0 = finiteNum(prev.training_tss), t1 = finiteNum(w.training_tss);
      var p0 = weekPhaseLabel(prev), p1 = weekPhaseLabel(w);
      if (t0 == null || t1 == null || !p0 || !p1) return;
      t0 = Math.round(t0); t1 = Math.round(t1);
      if (t0 === t1 && p0 === p1) return;
      rows.push({ week_start: ws, text: t0 + " → " + t1 + (p0 === p1 ? " · " + p1 : " · " + p0 + " → " + p1) });
    });
    return rows;
  }

  function racePreviewHtml(d, p, before, todayIso) {
    if (!d || !d.race_date || !(Number(d.distance_km) > 0)) return '<p class="rv-subtitle">' + PV_EMPTY + "</p>";
    var after = (p && p.weeks) || [];
    var rows = racePreviewRows(before, after, todayIso).map(function (r) {
      return pv("Week of " + fmtDay(r.week_start), r.text);
    });
    var week = null;
    after.forEach(function (w) {
      if (d.race_date >= w.week_start && d.race_date <= w.week_end) week = w;
    });
    var tss = week ? (week.races || []).map(function (x) { return finiteNum(x.tss) || 0; }).reduce(function (a, b) { return a + b; }, 0) : null;
    var tsb = finiteNum(p && p.race_day_tsb);
    return (tss != null ? pv("Est. TSS", Math.round(tss)) : "") +
      (rows.length ? rows.join("") : '<p class="rv-subtitle">No change to your plan.</p>') +
      (tsb != null ? pv("Race-day TSB", (tsb >= 0 ? "+" : "") + Math.round(tsb)) : "");
  }

  function fillRacePreview(box, p) {
    var today = ((state.overview && state.overview.today) || "").slice(0, 10);
    box.innerHTML = racePreviewHtml(state.raceDraft, p, (state.plan && state.plan.weeks) || [], today);
  }

  function pv(k, v) {
    return '<div class="v3-pv-row"><span>' + esc(k) + '</span><b class="v3-mono">' + esc(String(v)) + "</b></div>";
  }

  function recoveryToast(saved) {
    var rr = saved && saved.recovery_redraft;
    if (!rr) return;
    var days = rr.redrafted_days || [];
    var names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    function wd(iso) { return names[new Date(iso + "T00:00:00").getDay()]; }
    var span = days.length ? " · " + (days.length === 1 ? wd(days[0]) : wd(days[0]) + "–" + wd(days[days.length - 1])) + " re-drafted" : "";
    var el = document.createElement("div");
    el.className = "v3-toast";
    el.setAttribute("role", "status");
    el.textContent = "Recovery " + rr.old + " → " + rr.new + (rr.new === 1 ? " day" : " days") + span;
    el.style.cssText = "position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:#0b1530;color:#fff;padding:10px 16px;border-radius:10px;font-size:13px;font-weight:600;z-index:1000";
    document.body.appendChild(el);
    setTimeout(function () { el.remove(); }, 5000);
  }

  function saveRace(id) {
    // #2233: single-flight. A second click/tap/Enter while a save is in flight is a no-op.
    if (state.saving) return;
    var d = state.raceDraft;
    d.error = "";
    var body = {
      name: d.name,
      date: d.race_date,
      race_date: d.race_date,
      distance_km: d.distance_km,
      priority: d.priority,
      goal_time_seconds: d.goal_time_seconds,
      planned_rpe: d.planned_rpe,
      notes: d.notes,
      season_start: d.priority === "A" && d.season_start_custom ? (d.season_start || null) : null,
      recovery_days: d.recovery_days
    };
    if (id && d.pacingLoaded) body.pacing_plan = pacingPayload(d);
    var url = id ? (RACES_API + "/" + encodeURIComponent(id)) : RACES_API;
    state.saving = true;
    var saveBtn = document.getElementById("v3-r-save");
    if (saveBtn) saveBtn.disabled = true;
    var host = document.getElementById("v3-drawer-host");
    if (host) { host.hidden = true; host.innerHTML = ""; }
    renderSeason();
    csrfFetch(url, { method: id ? "PATCH" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) {
        if (r.ok) return r.json().catch(function () { return {}; });
        return r.json().catch(function () { return {}; }).then(function (j) {
          var det = j && j.detail;
          var msg = typeof det === "string" ? det : (det && (det.message || det.error)) || "Could not save the race.";
          throw new Error(msg);
        });
      })
      .then(function (saved) {
        return (global.SeasonReadiness ? global.SeasonReadiness.afterSave(d) : Promise.resolve()).then(function () { return saved; });
      })
      .then(function (saved) {
        return csrfFetch(OVERVIEW_API).then(function (r) { return r.json(); }).then(function (ov) { return { ov: ov, saved: saved }; });
      })
      .then(function (res) {
        state.saving = false;
        applyOverview(res.ov);
        renderSeason();
        recoveryToast(res.saved);
      })
      .catch(function (err) {
        state.saving = false;
        d.error = (err && err.message) || "Could not save the race.";
        var h = document.getElementById("v3-drawer-host");
        if (h) { h.hidden = false; paintRaceModal(h, null); }
        renderSeason();
      });
  }

  function bootTabs() {
    var seasonShell = document.getElementById("v3-season-root");
    var statusShell = document.getElementById("v2-perf-shell");
    if (!seasonShell) return; // #2318: loaded on the Week board only for the Plan settings drawer
    var t = tab();
    document.querySelectorAll("[data-v3-tab]").forEach(function (a) {
      a.classList.toggle("on", a.getAttribute("data-v3-tab") === t);
    });
    if (seasonShell) seasonShell.hidden = t !== "season";
    if (statusShell) statusShell.hidden = t === "season";
    var racesRow = document.getElementById("v2-perf-races-row");
    if (racesRow) racesRow.hidden = true;
    var coach = document.getElementById("v2-perf-coach");
    if (coach) coach.hidden = t === "status";
    if (t === "season") {
      skeleton();
      load();
    }
  }

  function load() {
    var failTimer = setTimeout(function () {
      var root = document.getElementById("v3-season-root");
      if (root && root.querySelector(".v3-skel")) {
        root.innerHTML = '<p class="rv-subtitle">Could not load season. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-retry">Retry</button></p>';
        var b = document.getElementById("v3-retry");
        if (b) b.onclick = load;
      }
    }, 8000);
    csrfFetch(OVERVIEW_API).then(function (r) {
      if (!r.ok) throw new Error("overview");
      return r.json();
    }).then(function (body) {
      clearTimeout(failTimer);
      applyOverview(body);
      var rid = new URLSearchParams(location.search).get("race");
      if (rid) state.selectedRaceId = rid;
      renderSeason();
      if (new URLSearchParams(location.search).get("settings") === "1") openSettings();
    }).catch(function () {
      var root = document.getElementById("v3-season-root");
      if (root) root.innerHTML = '<p class="rv-subtitle">Could not load season. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-retry">Retry</button></p>';
      var b = document.getElementById("v3-retry");
      if (b) b.onclick = load;
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootTabs);
  else bootTabs();
  global.V3Season = {
    load: load, openRaceModal: openRaceModal, openSettings: openSettings,
    parseClock: parseClock, clock: clock, fmtDay: fmtDay,
    _test: { state: state, saveRace: saveRace, openRaceModal: openRaceModal, racePreviewRows: racePreviewRows, racePreviewHtml: racePreviewHtml }
  };
})(typeof window !== "undefined" ? window : this);
