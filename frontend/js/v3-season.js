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
    savedSettings: null, weeksTable: false, howOpen: false, hoverTimer: 0, pastOpen: false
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

  function crowdingWarning(races) {
    var upcoming = (races || []).filter(function (r) { return !r.done; });
    upcoming.sort(function (a, b) { return String(a.race_date) < String(b.race_date) ? -1 : 1; });
    var hit = false;
    for (var i = 0; i < upcoming.length; i++) {
      var t0 = new Date(upcoming[i].race_date + "T00:00:00").getTime();
      var n = 1;
      for (var j = i + 1; j < upcoming.length; j++) {
        var t1 = new Date(upcoming[j].race_date + "T00:00:00").getTime();
        if ((t1 - t0) / 86400000 <= 49) n += 1;
      }
      if (n >= 3) { hit = true; break; }
    }
    if (!hit) return "";
    return '<div class="v3-warn"><span class="v3-chip-check">check</span>' +
      "<span>Four halves in seven weeks. Keep C races at RPE 5–7 so they stay long runs.</span></div>";
  }

  function ov() { return state.overview || {}; }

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

  function renderSeason() {
    var root = document.getElementById("v3-season-root");
    if (!root) return;
    var sub = document.getElementById("v2-perf-subtitle");
    if (sub) sub.textContent = ov().subtitle || "";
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
      '<div class="v3-v4-split">' +
      renderRaceList() +
      '<div class="v3-v4-right">' + renderRaceDetail(sel) + renderGoalCheck() + "</div>" +
      "</div></div>";
    bindV4();
    syncRaceCardHeight();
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
      renderTimeline() +
      '<div class="v3-chart-block"><div class="v3-legend">' +
      '<span class="v3-k"><i class="v3-sw" style="background:#1f3b8a"></i>Build</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#0b1530"></i>Peak</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#8ba7e6"></i>Mini-taper</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#c3cbdb"></i>Recovery</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#f2c99a"></i>Taper</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#d4e600"></i>Race TSS</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--line"></i>Fitness (CTL)</span></div>' +
      '<div class="v3-chart-scroll">' + renderPlanChart(weeks) + "</div></div>" +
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
    return true; // toggle removed (#2069); the Earlier fold lists them.
  }

  function visibleRaces() {
    var races = listedRaces();
    if (showCompleted()) return races;
    return races.filter(function (r) { return !r.done; });
  }

  function weekCtl(w) {
    if (!w) return null;
    var v = w.ctl_end != null ? w.ctl_end : w.ctl_projected;
    v = Number(v);
    return isFinite(v) ? v : null;
  }

  function tssChip(r) {
    var n = r.tss != null ? Math.round(r.tss) : (r.race_tss_estimate != null ? Math.round(r.race_tss_estimate) : "");
    if (n === "") return "";
    var real = r.tss_source === "real" || r.done;
    return '<span class="v3-ts' + (real ? " v3-ts--real" : "") + '">' + esc(String(n)) + "</span>";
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
    return '<button type="button" class="' + cls + '" data-select-race="' + esc(r.id) + '" data-edit-race="1" tabindex="0" title="' + esc(r.name) + '">' +
      '<span class="v3-rl-name"><span class="v3-rl-name-line">' + badgeHtml(pri, done) +
      "<b title=\"" + esc(r.name) + "\">" + esc(r.name) + "</b></span>" +
      '<span class="v3-rm v3-rl-meta">' + esc(meta) + " · " + rpe + "</span></span>" +
      '<span class="v3-rl-time">' + time + "</span>" +
      '<span class="v3-rl-est">' + estInner + "</span>" +
      '<span class="v3-rl-tss">' + tssChip(r) + "</span></button>" + extra;
  }

  function renderRaceList() {
    var savingHtml = state.saving ? '<p class="rv-subtitle" id="v3-saving" role="status">Saving…</p>' : "";
    return savingHtml + renderRaceListInner();
  }

  function renderRaceListInner() {
    var all = listedRaces();
    var upcoming = all.filter(function (r) { return !r.done; });
    var past = all.filter(function (r) { return r.done; });
    var sel = selectedRace();
    var hoverId = state.hoverWeek && state.hoverWeek.race_id;
    var gc = (ov().goal_checks || [])[0];
    var pastN = past.length;
    var onC = showCTargets();
    var earlier = "";
    if (pastN) {
      earlier = '<button type="button" class="v3-rl-earlier' + (state.pastOpen ? " is-open" : "") +
        '" id="v3-earlier" aria-expanded="' + (state.pastOpen ? "true" : "false") + '">Earlier · ' +
        pastN + " race" + (pastN === 1 ? "" : "s") + " ›</button>";
      if (state.pastOpen) {
        earlier += past.map(function (r) { return raceRowHtml(r, sel, hoverId, gc); }).join("");
      }
    }
    var rows = upcoming.map(function (r) { return raceRowHtml(r, sel, hoverId, gc); }).join("");
    return '<section class="rv-card v3-card v3-v4-races"><div class="v3-card-h"><div class="v3-card-h-col"><span class="rv-label">Races</span>' +
      '<span class="rv-subtitle">Pick a race to see its plan and estimate.</span></div>' +
      '<div class="v3-card-h-actions"><button type="button" class="rv-btn" id="v3-add-race" style="min-height:36px;padding:7px 11px">+ Add</button></div></div>' +
      '<div class="v3-rl-toggles">'+
      '<button type="button" class="v3-tgl' + (onC ? " on" : "") +
      '" role="switch" aria-checked="' + (onC ? "true" : "false") + '" id="v3-c-targets"><span class="v3-tk"></span>C-race targets</button></div>' +
      '<div class="v3-rl-head"><span class="v3-hd">Race</span><span class="v3-hd">Time</span><span class="v3-hd">Est</span><span class="v3-hd v3-rl-tss">TSS</span></div>' +
      '<div class="v3-rl-scroll">' + earlier + rows + "</div>" +
      '<div class="v3-rl-bottom">' +
      crowdingWarning(all) +
      '<div class="v3-tss-key"><span>TSS</span><span class="v3-k">' + tssChip({ tss: 296, tss_source: "real", done: true }) + " real</span>" +
      '<span class="v3-k">' + tssChip({ tss: 121, tss_source: "estimated" }) + " estimated</span>" +
      '<button type="button" class="v3-k-tip v3-tss-tip" tabindex="0" aria-label="How race time and TSS are counted" data-tip="Time is the finish for a completed race, or the goal for one still ahead. Race TSS = hours × IF² × 100. IF from planned RPE: 5 · 0.72 · 6 · 0.76 · 7 · 0.80 · 8 · 0.80 · 9 · 0.90. Real TSS replaces the estimate after the race.">?</button></div></div></section>';
  }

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
    var chart = (pri === "A" || pri === "B") && !done ? renderEstimateChart(r) : "";
    return '<section class="rv-card v3-card v3-v4-race-panel"><div class="v3-card-h"><div style="display:flex;gap:12px;align-items:center">' +
      badgeHtml(pri, done).replace("v3-pr", "v3-pr v3-pr-lg") +
      '<div><span style="font-size:22px;font-weight:700">' + esc(r.name) + '</span><span class="v3-rm" style="display:block;font-size:12.5px">' + esc(meta) + "</span></div></div>" +
      '<span style="display:flex;gap:8px"><button type="button" class="rv-btn rv-btn--secondary" id="v3-edit-race" style="min-height:36px">Edit race</button>' +
      ((pri === "A" || pri === "B") && !done ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-recalibrate" style="min-height:36px">Recalibrate</button>' : "") +
      "</span></div>" + tiles + chart + "</section>";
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

  function renderEstimateChart(r) {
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
        '<button type="button" class="rv-btn" id="v3-set-goal-chart">Set a goal</button></div>';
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
    var plotTop = 48, plotH = 280, plotBot = plotTop + plotH, x0 = 88, x1 = 1148, svgW = 1400, plotW = x1 - x0;
    function x(iso) { return G.xForDate(iso, start, end, x0, x1); }
    function y(gap) {
      return plotTop + ((gmax - gap) / Math.max(1e-6, gmax - gmin)) * plotH;
    }
    var y0 = y(0);
    var nx = todayIso ? x(todayIso) : x0;
    var pastW = Math.max(0, Math.min(plotW, nx - x0));
    var futW = Math.max(0, x1 - nx);
    var svg = title + '<div class="v3-chart-scroll"><svg class="v3-svg v3-gap-svg" viewBox="0 0 ' + svgW + ' @@H@@" role="img" aria-label="Gap to goal">';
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
        var placedYs = G.placeForecastLabels(rawYs, 10, plotTop + 10, plotBot - 6);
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
    var rowGap = 34, labelBase = plotBot + 26, maxRow = 0;
    var rowEnd = [-1e9, -1e9];
    placedLabs.forEach(function (p) {
      var res = p.res;
      p.text = fmtDay(res.date) + " · " + kmLabel(res.distance_km) + " · " + (res.real_time || clock(res.actual_sec));
      p.w = p.text.length * 9.6 + 22;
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
      var arrow = deltaMin == null ? "" : (deltaMin > 0 ? "↑" : (deltaMin < 0 ? "↓" : ""));
      var arrowFill = deltaMin == null ? "#33405e" : (deltaMin > 0 ? "#b91c1c" : "#15803d");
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
      svg += '<text x="' + rx + '" y="' + (base + 22) + '" font-size="15" font-weight="700" fill="#33405e">' +
        esc(p.text) + (arrow ? ' <tspan fill="' + arrowFill + '">' + arrow + "</tspan>" : "") + "</text></g>";
    });
    var svgH = labelBase + (placedLabs.length ? maxRow * rowGap + 34 : 8) + 8;
    svg = svg.replace("@@H@@", String(svgH));
    svg += "</svg></div>";
    if (series.length < 2 || (proj.history_start && proj.history_start > start)) {
      svg += '<span class="rv-subtitle">Estimate history starts ' + esc(fmtDay(proj.history_start || (series[0] && series[0].date) || todayIso)) + "</span>";
    }
    var how = proj.how || {};
    var howLine = "Endurance " + Math.round(how.endurance || 0) + " + Speed " + Math.round(how.speed || 0) +
      " · race-day fitness ×" + (how.race_day_fitness != null ? Number(how.race_day_fitness).toFixed(2) : "—") +
      " · correction ×" + (how.model_correction != null ? Number(how.model_correction).toFixed(2) : "—");
    return svg +
      '<div class="v3-how"><span>How it\'s built · <span class="v3-mono" style="color:#56627f">' + esc(howLine) +
      '</span></span><button type="button" class="v3-lk" id="v3-how-toggle">' + (state.howOpen ? "Hide details" : "Show details ›") + "</button></div>" +
      (state.howOpen ? '<div class="rv-subtitle">Base paces, blend, race-day fitness and model correction come from Status. Recalibration uses A and B results.</div>' : "");
  }

  function renderGoalCheck() {
    var gc = (ov().goal_checks || [])[0];
    if (!gc) return "";
    return '<section class="rv-card v3-card" id="v3-goal-check"><div class="v3-card-h"><span class="rv-label">' +
      esc(gc.name) + " · goal check</span>" +
      '<span class="v3-chip-bad">+' + esc(clock(gc.gap_sec)) + "</span></div>" +
      '<span class="v3-rm">Goal ' + esc(clock(gc.goal_sec)) + " · Estimate <b style=\"color:#b91c1c\">" + esc(clock(gc.estimate_sec)) +
      "</b> · RPE " + esc(String(gc.rpe)) + " · TSS " + esc(String(gc.tss || "—")) + " · " + esc(gc.taper_note || "") + "</span>" +
      '<div class="v3-gc-body"><span style="font-size:13px;line-height:1.5">' + esc(gc.reason) + "</span>" +
      '<span style="display:flex;gap:8px"><button type="button" class="rv-btn rv-btn--secondary" id="v3-keep-goal">Keep ' +
      esc(clock(gc.goal_sec).replace(/:00$/, "").replace(/^(\d+:\d+):\d+$/, "$1")) + "</button>" +
      '<button type="button" class="rv-btn" id="v3-set-goal">Set goal ' + esc(clock(gc.suggested_sec)) + "</button></span></div></section>";
  }

  function renderCalibratePopover() {
    var s = settingsOf();
    var peak = s.peak_ctl || 58;
    var ramp = s.max_ramp_ctl || 4;
    var every = s.easier_every || 3;
    var factors = s.a_taper_factors || [0.77, 0.61, 0.39];
    var days = s.b_mini_taper_days || 5;
    var pct = Math.round((s.b_mini_taper_pct || 0.3) * 100);
    var blocked = (s.blocked_ranges || [])[0];
    var taperLabel = factors.length + " wk · " + factors.map(function (f) { return Math.round(f * 100); }).join("/") + "%";
    var blockLabel = blocked
      ? ((blocked.label || "Travel") + " " + fmtDay(blocked.start) + " – " + fmtDay(blocked.end) + " · easy")
      : "None";
    return '<div class="v3-cal-pop" id="v3-cal-pop" role="dialog" aria-label="Calibrate the load plan">' +
      '<div class="v3-card-h"><span class="rv-label">Calibrate the load plan</span>' +
      '<button type="button" class="v3-sb" id="v3-cal-close" aria-label="Close">×</button></div>' +
      '<span class="rv-subtitle" style="font-size:12.5px">The chart redraws as you change these. Nothing reaches Training until you apply.</span>' +
      '<div class="v3-cal-grid v3-cal-grid-2">' +
      calRow("Peak fitness (CTL)", "v3-peak-ctl", String(Math.round(peak))) +
      calRow("Max ramp / week", "v3-max-ramp", "+" + ramp + " CTL") +
      calRow("Deload every", "v3-easier", every + "rd week") +
      calRow("A-race taper", "v3-taper", taperLabel) +
      calRow("B-race mini-taper", "v3-mini", days + " days · −" + pct + "%") +
      '<div class="v3-ctl"><span class="v3-l">Blocked weeks</span><div class="v3-stp" style="padding:8px 12px"><span style="font-size:13px;font-weight:600">' +
      esc(blockLabel) + "</span></div></div></div>" +
      '<div class="v3-cal-foot"><a href="#" class="v3-lk" id="v3-all-settings">All plan settings ›</a>' +
      '<span style="display:flex;gap:8px"><button type="button" class="rv-btn rv-btn--secondary" id="v3-cal-reset" style="min-height:36px">Reset</button>' +
      '<button type="button" class="rv-btn v3-btn-lime" id="v3-apply-plan-pop" style="min-height:36px">Apply to Training</button></span></div></div>';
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
      btn.onclick = function () {
        var rid = btn.getAttribute("data-select-race");
        selectRace(rid);
        // #2233: a race-list row also opens the edit drawer; the detail panel follows the selection.
        if (btn.getAttribute("data-edit-race")) openRaceModal(rid);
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
    var earlier = document.getElementById("v3-earlier");
    if (earlier) earlier.onclick = function () { state.pastOpen = !state.pastOpen; renderSeason(); };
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
    var how = document.getElementById("v3-how-toggle");
    if (how) how.onclick = function () { state.howOpen = !state.howOpen; renderSeason(); };
    var keep = document.getElementById("v3-keep-goal");
    if (keep) keep.onclick = function () {
      var gc = (ov().goal_checks || [])[0];
      if (!gc) return;
      var body = { goal_check_keep: {} };
      body.goal_check_keep[gc.race_id] = gc.estimate_sec;
      csrfFetch(SEASON_UI_API, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
        .then(function () { load(); });
    };
    var setg = document.getElementById("v3-set-goal");
    if (setg) setg.onclick = function () {
      var gc = (ov().goal_checks || [])[0];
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
    var host = document.querySelector(".v3-chart-scroll");
    if (!host) return;
    var w = state.hoverWeek;
    var tot = (w.training_tss || 0) + (w.race_tss || 0);
    var sess = (w.key_sessions || "").split(" · ").filter(Boolean);
    var raceLine = (w.races || []).map(function (rr) { return (rr.name || "") + " · " + (rr.priority || ""); }).join(" · ");
    var div = document.createElement("div");
    div.id = "v3-week-tip";
    div.className = "v3-week-tip";
    div.innerHTML = "<b>Week of " + esc(fmtDay(w.week_start)) + " · " + esc(w.phase || "") + "</b>" +
      '<div class="v3-mono" style="color:#e4ff52">' + Math.round(w.training_tss || 0) + " training + " +
      Math.round(w.race_tss || 0) + " race = " + Math.round(tot) + " TSS</div>" +
      sess.map(function (s) { return "<div>" + esc(s) + "</div>"; }).join("") +
      (raceLine ? '<div style="color:#e4ff52;font-weight:700">' + esc(raceLine) + "</div>" : "");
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
    var t0 = Date.UTC(2026, 7, 1), t1 = Date.UTC(2027, 2, 15);
    function tx(iso) {
      var t = Date.parse(String(iso).slice(0, 10) + "T00:00:00Z");
      return 60 + ((t - t0) / (t1 - t0)) * 1130;
    }
    var months = ["Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"];
    var monthX = [60, 226, 387, 553, 714, 880, 1046, 1180];
    var svg = '<svg class="v3-svg" viewBox="0 0 1240 150" role="img" aria-label="Season timeline">';
    svg += '<g font-family="JetBrains Mono, monospace" font-size="12" fill="#56627f">';
    months.forEach(function (m, i) { svg += '<text x="' + monthX[i] + '" y="140">' + m + "</text>"; });
    svg += "</g>";
    [226, 387, 553, 714, 880, 1046].forEach(function (x) {
      svg += '<line x1="' + x + '" y1="20" x2="' + x + '" y2="122" stroke="#eef1f7"></line>';
    });
    seasons.forEach(function (s, i) {
      if (!s.start || !s.end) return;
      var x = Math.max(60, tx(s.start)), x2 = Math.min(1190, tx(s.end));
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
      svg += '<text x="' + x2 + '" y="110" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11" font-weight="700" fill="' +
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
      var x = Math.max(70, Math.min(1190, tx(iso)));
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
      svg += '<text x="' + d.x + '" y="38" text-anchor="middle" font-size="11" font-weight="800" fill="' +
        (d.pri === "A" && !d.past ? "#e4ff52" : "#fff") + '">' + esc(d.n > 1 ? String(d.n) : (d.pri || "?")) + "</text></g>";
    });
    var todayIso = ov().today || (state.season && state.season.today);
    if (todayIso) {
      var txToday = tx(todayIso);
      svg += '<line x1="' + txToday + '" y1="16" x2="' + txToday + '" y2="122" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="3 3"></line>';
      svg += '<text x="' + (txToday + 6) + '" y="122" font-size="12" font-weight="700" fill="#b91c1c">Today</text>';
    }
    svg += "</svg>";
    return svg;
  }

  function renderPlanChart(weeks) {
    if (!weeks.length) return '<p class="rv-subtitle">Apply a plan to see weekly targets.</p>';
    var n = weeks.length;
    var left = 60, right = 1220, base = 480, topTss = 500, plotH = 418;
    var plot = right - left;
    var yTss = function (v) { return base - (Number(v) || 0) / topTss * plotH; };
    var yCtl = function (v) { return base - (Number(v) || 0) / 80 * plotH; };
    var barW = Math.min(56, plot / n * 0.62);
    var svg = '<svg class="v3-svg v3-plan-svg" viewBox="0 0 1240 520" role="img" aria-label="Weekly load plan">';
    svg += '<g font-family="JetBrains Mono, monospace" font-size="11" fill="#8792a8" text-anchor="end">';
    svg += '<text x="50" y="' + (base + 4) + '">0</text>';
    svg += '<text x="50" y="' + (yTss(200) + 4) + '">200</text>';
    svg += '<text x="50" y="' + (yTss(400) + 4) + '">400</text></g>';
    svg += '<line x1="60" y1="' + yTss(200) + '" x2="1220" y2="' + yTss(200) + '" stroke="#eef1f7"></line>';
    svg += '<line x1="60" y1="' + yTss(400) + '" x2="1220" y2="' + yTss(400) + '" stroke="#eef1f7"></line>';
    svg += '<line x1="60" y1="' + base + '" x2="1220" y2="' + base + '" stroke="#dfe5f1"></line>';
    var ctlPts = [];
    weeks.forEach(function (w, i) {
      var cx = left + (i + 0.5) * (plot / n);
      var x = cx - barW / 2;
      var train = Number(w.training_tss) || 0;
      var race = Number(w.race_tss) || 0;
      var tot = train + race;
      var yTrain = yTss(train);
      var col = PHASE_COLOR[w.phase] || PHASE_COLOR[w.phase_key] || "#1f3b8a";
      var ws = w.week_start;
      if (typeof ws !== "string") ws = String(ws);
      svg += '<g data-week="' + esc(ws.slice(0, 10)) + '" tabindex="0" role="img" aria-label="Week of ' + esc(fmtDay(ws)) + '">';
      svg += '<rect x="' + x + '" y="' + yTrain + '" width="' + barW + '" height="' + Math.max(2, base - yTrain) + '" fill="' + col + '"></rect>';
      var totY = yTss(tot) - 8;
      var hasDone = w.done_tss != null && Number(w.done_tss) > 0;
      if ((w.races || []).length && totY < (hasDone ? 54 : 36)) totY = hasDone ? 54 : 36;
      var totLabel = String(Math.round(tot));
      if (race > 0) {
        var yRace = yTss(tot);
        var raceH = Math.max(2, yTrain - yRace);
        svg += '<rect x="' + x + '" y="' + yRace + '" width="' + barW + '" height="' + raceH + '" fill="#d4e600"></rect>';
        var insideY = yRace + raceH / 2 + 4;
        if (raceH >= 18) {
          svg += '<text x="' + cx + '" y="' + insideY + '" text-anchor="middle" font-size="11" font-weight="700" fill="#0b1530">' +
            Math.round(race) + "</text>";
        } else {
          totLabel = Math.round(train) + " +" + Math.round(race);
        }
      }
      svg += '<text x="' + cx + '" y="' + totY + '" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0b1530">' +
        totLabel + "</text>";
      (w.races || []).forEach(function (rr) {
        svg += '<circle cx="' + cx + '" cy="18" r="' + (rr.priority === "A" ? 10 : 9) + '" fill="' + priColor(rr.priority) + '"></circle>';
        svg += '<text x="' + cx + '" y="22" text-anchor="middle" font-size="11" font-weight="800" fill="' +
          (rr.priority === "A" ? "#e4ff52" : "#fff") + '">' + esc(rr.priority) + "</text>";
      });
      if (w.done_tss != null && Number(w.done_tss) > 0) {
        var yDone = yTss(w.done_tss);
        svg += '<line class="v3-done-mark" x1="' + (x - 3) + '" y1="' + yDone + '" x2="' + (x + barW + 3) + '" y2="' + yDone +
          '" stroke="#0b1530" stroke-width="1.5"><title>' + Math.round(w.done_tss) + " TSS done of " + Math.round(tot) + " planned</title></line>";
        svg += '<text class="v3-done-lab" x="' + cx + '" y="' + (Math.min(totY, yDone - 8) - 15) + '" text-anchor="middle" font-size="11" font-weight="700" fill="#0b1530">' +
          Math.round(w.done_tss) + " done</text>";
      }
      if (w.phase === "blocked") {
        svg += '<text x="' + cx + '" y="' + (base - 18) + '" text-anchor="middle" font-size="11" font-weight="700" fill="#33405e">travel</text>';
      }
      var c = weekCtl(w);
      if (c != null) ctlPts.push(cx + "," + yCtl(c));
      svg += '<text x="' + cx + '" y="' + (base + 20) + '" text-anchor="middle" font-size="11" fill="#56627f" font-family="JetBrains Mono, monospace">' +
        esc(fmtDay(w.week_start)) + "</text>";
      if (state.hoverWeek && state.hoverWeek.week_start === ws.slice(0, 10)) {
        svg += '<rect x="' + (x - 4) + '" y="' + (yTss(tot) - 4) + '" width="' + (barW + 8) + '" height="' +
          Math.max(8, base - yTss(tot) + 8) + '" rx="6" fill="none" stroke="#0b1530" stroke-width="2"></rect>';
      }
      svg += "</g>";
    });
    if (ctlPts.length) {
      var startCtl = (state.plan && state.plan.starting_ctl) || state.startingCtl || 41;
      svg += '<polyline points="' + left + "," + yCtl(startCtl) + " " + ctlPts.join(" ") +
        '" fill="none" stroke="#b45309" stroke-width="2.5" stroke-linejoin="round"></polyline>';
      svg += '<circle cx="' + left + '" cy="' + yCtl(startCtl) + '" r="4.5" fill="#b45309"></circle>';
      var peakIdx = 0, peakCtl = null;
      weeks.forEach(function (w, i) {
        var wc = weekCtl(w);
        if (wc == null) return;
        if (peakCtl == null || wc >= peakCtl) { peakCtl = wc; peakIdx = i; }
      });
      if (peakCtl != null) {
        var pcx = left + (peakIdx + 0.5) * (plot / n);
        var pw = weeks[peakIdx];
        var pTot = (Number(pw.training_tss) || 0) + (Number(pw.race_tss) || 0);
        var barTop = yTss(pTot);
        var ctlY = yCtl(peakCtl);
        var totLabY = barTop - 8;
        var labY = ctlY - 14;
        var labX = pcx;
        var labAnchor = "middle";
        if (Math.abs(labY - totLabY) < 16 || labY < 28) {
          labX = pcx + barW / 2 + 8;
          labY = ctlY + 4;
          labAnchor = "start";
        }
        svg += '<circle cx="' + pcx + '" cy="' + ctlY + '" r="4.5" fill="#b45309"></circle>';
        svg += '<text x="' + labX + '" y="' + labY + '" text-anchor="' + labAnchor + '" font-size="11" font-weight="700" fill="#7a3a10">CTL ' +
          Math.round(peakCtl) + "</text>";
      }
    }
    svg += "</svg>";
    return svg;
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
    var blocked = (s.blocked_ranges || [])[0];
    var taperLabel = factors.length + " wk · " + factors.map(function (f) { return Math.round(f * 100); }).join("/") + "%";
    var blockLabel = blocked
      ? ((blocked.label || "Blocked") + " " + fmtDay(blocked.start) + " – " + fmtDay(blocked.end) + " · easy")
      : "None";
    return '<div class="v3-cal-grid">' +
      calRow("Peak fitness (CTL)", "v3-peak-ctl", "CTL " + Math.round(peak)) +
      calRow("Max ramp / week", "v3-max-ramp", "+" + ramp + " CTL") +
      calRow("Deload every", "v3-easier", every + "rd week") +
      calRow("A-race taper", "v3-taper", taperLabel) +
      calRow("B-race mini-taper", "v3-mini", days + " days · −" + pct + "%") +
      '<div class="v3-ctl"><span class="v3-l">Blocked weeks</span><div class="v3-stp" style="padding:8px 12px"><span style="font-size:13px;font-weight:600">' +
      esc(blockLabel) + "</span></div></div></div>";
  }

  function calRow(label, id, value) {
    return '<div class="v3-ctl"><span class="v3-l">' + esc(label) + '</span><div class="v3-stp"><b id="' + id + '-lab">' +
      esc(value) + '</b><span class="v3-stp-btns"><button type="button" class="v3-sb" data-cal="' + id + '" data-dir="-1" aria-label="Lower">−</button>' +
      '<button type="button" class="v3-sb" data-cal="' + id + '" data-dir="1" aria-label="Raise">+</button></span></div></div>';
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
      '<button type="button" class="rv-btn v3-btn-lime" id="v3-apply-plan">Apply to Training</button></span></div>';
  }

  function bindCalibrate() {
    var set = document.getElementById("v3-open-settings");
    if (set) set.onclick = openSettings;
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
              phase: PHASE[w.phase] || w.phase_label || w.phase,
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

  function openSettings() {
    csrfFetch(PLAN_SETTINGS_API).then(function (r) { return r.json(); }).then(function (data) {
      state.settings = data;
      state.startingCtl = data.starting_ctl != null ? data.starting_ctl : 41;
      var host = document.getElementById("v3-drawer-host");
      if (!host) return;
      host.hidden = false;
      var s = Object.assign({}, settingsOf());
      host.innerHTML =
        '<div class="v3-drawer-bg" data-close></div>' +
        '<div class="v3-drawer" role="dialog" aria-label="Plan settings">' +
        '<div class="v3-drawer-head"><div><span class="v3-drawer-title">Plan settings</span>' +
        '<span class="rv-subtitle">' + esc((state.plan && state.plan.season_name) || "Season") +
        " · used to build every week's target and draft</span></div>" +
        '<button type="button" class="rv-btn rv-btn--secondary" data-close aria-label="Close" style="width:42px;padding:0">✕</button></div>' +
        '<div class="v3-drawer-body">' +
        '<div class="v3-sec"><span class="rv-label">Your week</span>' +
        '<div class="v3-rw"><div class="v3-rl"><b>Days by role</b><span>Tap a day to cycle: run · quality · long · strength · rest</span></div>' +
        '<div class="v3-days" id="v3-days" style="display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px">' +
        (s.day_roles || ROLE_CYCLE).map(function (role, i) {
          var word = role === "run" ? "Easy" : (role.charAt(0).toUpperCase() + role.slice(1));
          return '<button type="button" class="' + roleClass(role) + '" data-day="' + i + '">' +
            DAY_NAMES[i] + '<small style="display:block;font-size:11px;font-weight:600">' + esc(word) + "</small></button>";
        }).join("") + "</div></div>" +
        stepperRow("Time available", "Hours a week the plan can use at its biggest", "v3-hours", (s.hours_available || 8) + " h") +
        stepperRow("Strength sessions", "Lower A, upper/core B, plyo for Economy", "v3-str", (s.strength_count || 2) + " + " + (s.plyo_count || 1) + " plyo") +
        "</div>" +
        '<div class="v3-sec"><span class="rv-label">Load</span>' +
        '<div class="v3-rw"><div class="v3-rl"><b>Starting fitness</b><span>From your data today</span></div>' +
        '<span class="v3-mono" style="font-size:16px;font-weight:700">CTL ' + Math.round(state.startingCtl) + "</span></div>" +
        stepperRow("Peak fitness to reach", "Suggested 56–60 for 4:30 from your history", "v3-peak", "CTL " + Math.round(s.peak_ctl || 58)) +
        stepperRow("Max ramp", "Above +5 a week raises injury risk", "v3-ramp", "+" + (s.max_ramp_ctl || 4) + " / wk") +
        stepperRow("Deload week", "How often, and how much lighter", "v3-ez",
          (s.easier_every || 3) + "rd · −" + Math.round((s.easier_pct || 0.25) * 100) + "%") +
        "</div>" +
        '<div class="v3-sec"><span class="rv-label">Around races</span>' +
        stepperRow("A-race taper", "Marathon default 3 weeks", "v3-ataper",
          (s.a_taper_factors || []).length + " weeks · " + (s.a_taper_factors || []).map(function (f) { return Math.round(f * 100); }).join(" / ") + "%") +
        stepperRow("B-race mini-taper", "Days before, and how much lighter", "v3-btaper",
          (s.b_mini_taper_days || 5) + " d · −" + Math.round((s.b_mini_taper_pct || 0.3) * 100) + "%") +
        stepperRow("Recovery after", "Easy days after an A or B race", "v3-rec",
          "A " + (s.recovery_after_a_days || 14) + " · B " + (s.recovery_after_b_days || 4)) +
        '<div class="v3-rw"><div class="v3-rl"><b>C races</b><span>Replace the week\'s long run or quality session</span></div>' +
        '<span class="v3-chip-c">train through</span></div></div>' +
        '<div class="v3-sec"><span class="rv-label">Blocked dates</span>' +
        ((s.blocked_ranges || []).map(function (b, i) {
          return '<div class="v3-block-row"><span><b>' + esc(b.label || "Blocked") + "</b>" +
            '<span class="rv-subtitle">' + esc(fmtDay(b.start) + " – " + fmtDay(b.end)) + " · easy runs only, no strength</span></span>" +
            '<button type="button" class="rv-btn rv-btn--secondary" data-del-block="' + i + '">Remove</button></div>';
        }).join("") || "") +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v3-add-block" style="align-self:flex-start">+ Block dates</button></div>' +
        '<div class="v3-sec"><span class="rv-label">Guardrails</span>' +
        '<div class="v3-rw"><div class="v3-rl"><b>Hard days apart</b></div><span class="v3-mono" style="font-weight:700">' +
        (s.hard_days_apart_hours || 48) + " h</span></div>" +
        '<div class="v3-rw"><div class="v3-rl"><b>Long run share</b><span>Of the week\'s TSS</span></div><span class="v3-mono" style="font-weight:700">≤ 30%</span></div>' +
        '<div class="v3-rw"><div class="v3-rl"><b>Weekly ceiling</b><span>Never plan above, from your 4-week load</span></div>' +
        '<span class="v3-mono" style="font-weight:700">' + (s.guardrail_mult || 1.3) + " × avg</span></div></div>" +
        "</div>" +
        '<div class="v3-drawer-foot"><span class="rv-subtitle" id="v3-settings-preview">Changing peak CTL or taper updates the preview without saving.</span>' +
        '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" data-close>Cancel</button>' +
        '<button type="button" class="rv-btn" id="v3-settings-apply">Save</button></div></div></div>';
      host.querySelectorAll("[data-close]").forEach(function (el) {
        el.onclick = function () { host.hidden = true; host.innerHTML = ""; };
      });
      host.querySelectorAll("[data-day]").forEach(function (btn) {
        btn.onclick = function () {
          var roles = (s.day_roles || ROLE_CYCLE).slice();
          var i = parseInt(btn.getAttribute("data-day"), 10);
          var cur = ROLE_CYCLE.indexOf(roles[i]);
          roles[i] = ROLE_CYCLE[(cur + 1) % ROLE_CYCLE.length];
          s.day_roles = roles;
          state.settings.settings = s;
          btn.className = roleClass(roles[i]);
          var word = roles[i] === "run" ? "Easy" : (roles[i].charAt(0).toUpperCase() + roles[i].slice(1));
          btn.innerHTML = DAY_NAMES[i] + '<small style="display:block;font-size:11px;font-weight:600">' + esc(word) + "</small>";
          debouncePreview();
        };
      });
      host.querySelectorAll("[data-step]").forEach(function (btn) {
        btn.onclick = function () { stepSetting(s, btn.getAttribute("data-step"), parseInt(btn.getAttribute("data-dir"), 10)); paintSettingsLabels(s); debouncePreview(); };
      });
      var addB = document.getElementById("v3-add-block");
      if (addB) addB.onclick = function () {
        var label = prompt("Label", "Travel");
        if (!label) return;
        var start = prompt("Start YYYY-MM-DD", "2026-12-27");
        var end = prompt("End YYYY-MM-DD", "2027-01-01");
        if (!start || !end) return;
        s.blocked_ranges = (s.blocked_ranges || []).concat([{ start: start, end: end, label: label }]);
        state.settings.settings = s;
        openSettings();
      };
      host.querySelectorAll("[data-del-block]").forEach(function (btn) {
        btn.onclick = function () {
          var i = parseInt(btn.getAttribute("data-del-block"), 10);
          s.blocked_ranges = (s.blocked_ranges || []).filter(function (_, j) { return j !== i; });
          state.settings.settings = s;
          openSettings();
        };
      });
      document.getElementById("v3-settings-apply").onclick = function () { saveSettings(s); };
      debouncePreview();
    });
  }

  function stepperRow(title, sub, id, value) {
    return '<div class="v3-rw"><div class="v3-rl"><b>' + esc(title) + "</b><span>" + esc(sub) + "</span></div>" +
      '<div class="v3-stp"><button type="button" class="v3-sb" data-step="' + id + '" data-dir="-1" aria-label="Less">−</button>' +
      "<b id=\"" + id + "-lab\">" + esc(value) + "</b>" +
      '<button type="button" class="v3-sb" data-step="' + id + '" data-dir="1" aria-label="More">+</button></div></div>';
  }

  function stepSetting(s, id, dir) {
    if (id === "v3-hours") s.hours_available = Math.max(4, (s.hours_available || 8) + dir);
    if (id === "v3-str") s.strength_count = Math.max(0, (s.strength_count || 2) + dir);
    if (id === "v3-peak") s.peak_ctl = Math.max(30, (s.peak_ctl || 58) + dir);
    if (id === "v3-ramp") s.max_ramp_ctl = Math.max(1, (s.max_ramp_ctl || 4) + dir);
    if (id === "v3-ez") s.easier_every = Math.max(2, (s.easier_every || 3) + dir);
    if (id === "v3-ataper") {
      var n = (s.a_taper_factors || [0.77, 0.61, 0.39]).length + dir;
      n = Math.max(2, Math.min(4, n));
      var all = [0.85, 0.77, 0.61, 0.39];
      s.a_taper_factors = all.slice(all.length - n);
    }
    if (id === "v3-btaper") s.b_mini_taper_days = Math.max(2, Math.min(7, (s.b_mini_taper_days || 5) + dir));
    if (id === "v3-rec") s.recovery_after_a_days = Math.max(7, (s.recovery_after_a_days || 14) + dir * 7);
    state.settings.settings = s;
  }

  function paintSettingsLabels(s) {
    setLab("v3-hours-lab", (s.hours_available || 8) + " h");
    setLab("v3-str-lab", (s.strength_count || 2) + " + " + (s.plyo_count || 1) + " plyo");
    setLab("v3-peak-lab", "CTL " + Math.round(s.peak_ctl || 58));
    setLab("v3-ramp-lab", "+" + (s.max_ramp_ctl || 4) + " / wk");
    setLab("v3-ez-lab", (s.easier_every || 3) + "rd · −" + Math.round((s.easier_pct || 0.25) * 100) + "%");
    setLab("v3-ataper-lab", (s.a_taper_factors || []).length + " weeks · " +
      (s.a_taper_factors || []).map(function (f) { return Math.round(f * 100); }).join(" / ") + "%");
    setLab("v3-btaper-lab", (s.b_mini_taper_days || 5) + " d · −" + Math.round((s.b_mini_taper_pct || 0.3) * 100) + "%");
    setLab("v3-rec-lab", "A " + (s.recovery_after_a_days || 14) + " · B " + (s.recovery_after_b_days || 4));
  }

  function setLab(id, t) {
    var el = document.getElementById(id);
    if (el) el.textContent = t;
  }

  function debouncePreview() {
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(function () {
      var s = settingsOf();
      csrfFetch(LOAD_PLAN_PREVIEW, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      }).then(function (r) { return r.json(); }).then(function (p) {
        var el = document.getElementById("v3-settings-preview");
        if (!el) return;
        var tsb = p.race_day_tsb;
        el.innerHTML = "Preview: peak week <b class=\"v3-mono\">" + Math.round(p.peak_week_tss || 0) +
          "</b> · race-day TSB <b class=\"v3-mono\" style=\"color:#15803d\">" +
          ((tsb >= 0 ? "+" : "") + Math.round(tsb || 0)) + "</b> · " + ((p.weeks || []).length) + " weeks";
        var rbox = document.getElementById("v3-r-preview-body");
        if (rbox && state.raceDraft) fillRacePreview(rbox, p);
      });
    }, 300);
  }

  function saveSettings(s) {
    csrfFetch(PLAN_SETTINGS_API, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
    }).then(function (r) {
      if (!r.ok) throw new Error("Could not save settings");
      return csrfFetch(LOAD_PLAN_APPLY, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      });
    }).then(function () { location.reload(); });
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

  function openRaceModal(id) {
    var host = document.getElementById("v3-drawer-host");
    if (!host) return;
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
      status_estimate_sec: r.status_estimate_sec || r.estimate_sec
    };
    paintRaceModal(host, existing);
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
      '<button type="button" class="rv-btn rv-btn--secondary" data-close aria-label="Close" style="width:42px;padding:0">✕</button></div>' +
      '<div class="v3-modal-cols">' +
      '<div class="v3-modal-left">' +
      '<div class="v3-grid-2"><label class="v3-f">Race name<input class="v3-in" id="v3-r-name" value="' + esc(d.name) + '"></label>' +
      '<label class="v3-f">Date<input class="v3-in v3-mono" id="v3-r-date" type="date" value="' + esc(d.race_date) + '"></label></div>' +
      '<div class="v3-f"><span>Distance</span><div class="v3-seg" id="v3-r-dist">' +
      DIST_CHIPS.map(function (c) {
        var on = Math.abs((d.distance_km || 0) - c.km) < 0.2;
        return '<button type="button" class="v3-sg' + (on ? " on" : "") + '" data-km="' + c.km + '">' + c.label + "</button>";
      }).join("") +
      '<button type="button" class="v3-sg" data-km="other">Other…</button></div></div>' +
      '<div class="v3-f"><span>Priority · what the plan does around it</span><div class="v3-seg" id="v3-r-pri">' +
      priCard("A", "Season target", "Peak + full taper. Ends the season.", d.priority) +
      priCard("B", "Tune-up", "3–5 day mini-taper. Recalibrates.", d.priority) +
      priCard("C", "Train through", "No taper. Replaces a key session.", d.priority) +
      "</div></div>" +
      '<div class="v3-grid-2b"><label class="v3-f">Target time<input class="v3-in v3-mono" id="v3-r-goal" value="' +
      esc(d.goal_time_seconds ? clock(d.goal_time_seconds) : "") + '" placeholder="h:mm:ss" style="font-size:18px;font-weight:700">' +
      '<span class="rv-subtitle" id="v3-r-pace"></span></label>' +
      '<div class="v3-f"><span>Planned effort · RPE <span class="rv-subtitle" title="Time × intensity² × 100">Est. TSS</span></span><div class="v3-rpg" id="v3-r-rpe">' +
      [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (n) {
        return '<button type="button" class="v3-rp' + (n === d.planned_rpe ? " on" : "") + '" data-rpe="' + n + '">' + n + "</button>";
      }).join("") + "</div><span class=\"rv-subtitle\">" + esc(rpeHint) + "</span></div></div>" +
      (d.priority !== "C" ? statusEstBox(d) : "") +
      '<label class="v3-f">Notes<input class="v3-in" id="v3-r-notes" placeholder="Course, start time, travel, shoes…" value="' + esc(d.notes || "") + '"></label>' +
      (raceDay
        ? '<div class="v3-after"><span class="rv-label">After the race</span><div class="v3-grid-2">' +
          '<label class="v3-f">Chip time<input class="v3-in v3-mono" id="v3-r-chip" placeholder="h:mm:ss"></label>' +
          '<span class="rv-subtitle">A synced run on that date is matched automatically.</span></div></div>'
        : '<p class="rv-subtitle">Opens on race day</p>') +
      "</div>" +
      '<div class="v3-modal-right"><span class="rv-label">What this changes</span>' +
      '<div class="v3-pv" id="v3-r-preview-body"><p class="rv-subtitle">Changing priority or RPE updates the preview within 300 ms without saving.</p></div>' +
      '<p class="rv-subtitle" style="font-size:12px">Changes show on the Season chart as you edit and apply when you save.</p></div></div>' +
      (d.error ? '<p class="v3-r-error" id="v3-r-error" role="alert" style="color:#b91c1c;margin:8px 20px">' + esc(d.error) + "</p>" : "") +
      '<div class="v3-modal-foot">' +
      (d.id ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-r-del">Delete race</button>' : "<span></span>") +
      '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" data-close>Cancel</button>' +
      '<button type="button" class="rv-btn" id="v3-r-save">Save and update plan</button></div></div></div>';
    host.querySelectorAll("[data-close]").forEach(function (el) {
      el.onclick = function () { host.hidden = true; host.innerHTML = ""; };
    });
    document.getElementById("v3-r-name").oninput = function (e) { d.name = e.target.value; };
    document.getElementById("v3-r-date").oninput = function (e) { d.race_date = e.target.value; debouncePreview(); };
    document.getElementById("v3-r-goal").oninput = function (e) {
      d.goal_time_seconds = parseClock(e.target.value);
      paintPace();
      debouncePreview();
    };
    document.getElementById("v3-r-notes").oninput = function (e) { d.notes = e.target.value; };
    host.querySelectorAll("[data-km]").forEach(function (btn) {
      btn.onclick = function () {
        var km = btn.getAttribute("data-km");
        if (km === "other") {
          var v = prompt("Distance km", String(d.distance_km || ""));
          if (v) d.distance_km = parseFloat(v);
        } else d.distance_km = parseFloat(km);
        paintRaceModal(host, existing);
        debouncePreview();
      };
    });
    host.querySelectorAll("[data-pri]").forEach(function (btn) {
      btn.onclick = function () { d.priority = btn.getAttribute("data-pri"); paintRaceModal(host, existing); debouncePreview(); };
    });
    host.querySelectorAll("[data-rpe]").forEach(function (btn) {
      btn.onclick = function () { d.planned_rpe = parseInt(btn.getAttribute("data-rpe"), 10); paintRaceModal(host, existing); debouncePreview(); };
    });
    document.getElementById("v3-r-save").onclick = function () { saveRace(d.id); };
    var del = document.getElementById("v3-r-del");
    if (del) del.onclick = function () {
      if (!confirm("Delete this race? A calibrating A race will recalibrate the projection.")) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(d.id), { method: "DELETE" })
        .then(function () { location.reload(); });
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

  function fillRacePreview(box, p) {
    var d = state.raceDraft;
    var before = (state.plan && state.plan.weeks) || [];
    var after = p.weeks || [];
    var byStart = {};
    before.forEach(function (w) { byStart[w.week_start] = w; });
    var rows = [];
    after.forEach(function (w) {
      var prev = byStart[w.week_start];
      if (!prev) {
        rows.push(pv("Week of " + fmtDay(w.week_start), "new · " + Math.round(w.target_tss) + " · " + phaseWords(w)));
        return;
      }
      if (Math.round(prev.target_tss) !== Math.round(w.target_tss) || prev.phase !== w.phase) {
        rows.push(pv("Week of " + fmtDay(w.week_start),
          Math.round(prev.target_tss) + " → " + Math.round(w.target_tss) + " · " + phaseWords(prev) + " → " + phaseWords(w)));
      }
    });
    var week = null;
    after.forEach(function (w) {
      if (d.race_date >= w.week_start && d.race_date <= w.week_end) week = w;
    });
    var tss = week && (week.races || []).map(function (x) { return x.tss; }).reduce(function (a, b) { return a + b; }, 0);
    box.innerHTML =
      pv("Est. TSS", tss != null ? String(Math.round(tss)) : "—") +
      (rows.length ? rows.join("") : pv("Weeks", "no change yet")) +
      pv("Race-day TSB", (p.race_day_tsb >= 0 ? "+" : "") + Math.round(p.race_day_tsb || 0));
  }

  function pv(k, v) {
    return '<div class="v3-pv-row"><span>' + esc(k) + '</span><b class="v3-mono">' + esc(String(v)) + "</b></div>";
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
      notes: d.notes
    };
    var url = id ? (RACES_API + "/" + encodeURIComponent(id)) : RACES_API;
    state.saving = true;
    var saveBtn = document.getElementById("v3-r-save");
    if (saveBtn) saveBtn.disabled = true;
    var host = document.getElementById("v3-drawer-host");
    if (host) { host.hidden = true; host.innerHTML = ""; }
    renderSeason();
    csrfFetch(url, { method: id ? "PATCH" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) {
        if (r.ok) return null;
        return r.json().catch(function () { return {}; }).then(function (j) {
          var det = j && j.detail;
          var msg = typeof det === "string" ? det : (det && (det.message || det.error)) || "Could not save the race.";
          throw new Error(msg);
        });
      })
      .then(function () { return csrfFetch(OVERVIEW_API).then(function (r) { return r.json(); }); })
      .then(function (ov) {
        state.saving = false;
        applyOverview(ov);
        renderSeason();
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
        root.innerHTML = '<p class="rv-subtitle">Could not load season. <button type="button" class="rv-btn" id="v3-retry">Retry</button></p>';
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
      if (root) root.innerHTML = '<p class="rv-subtitle">Could not load season. <button type="button" class="rv-btn" id="v3-retry">Retry</button></p>';
      var b = document.getElementById("v3-retry");
      if (b) b.onclick = load;
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootTabs);
  else bootTabs();
  global.V3Season = {
    load: load, openRaceModal: openRaceModal, openSettings: openSettings,
    parseClock: parseClock, clock: clock, fmtDay: fmtDay,
    _test: { state: state, saveRace: saveRace, openRaceModal: openRaceModal }
  };
})(typeof window !== "undefined" ? window : this);
