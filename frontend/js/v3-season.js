/* V3 Season tab, plan-settings drawer, race modal. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var csrfFetch = function (url, opts) {
    if (global.AppCommon && global.AppCommon.fetchWithCsrf) return global.AppCommon.fetchWithCsrf(url, opts);
    return fetch(url, Object.assign({ credentials: "same-origin" }, opts || {}));
  };
  var SEASON_API = "/api/season";
  var LOAD_PLAN_API = "/api/load-plan";
  var LOAD_PLAN_PREVIEW = "/api/load-plan/preview";
  var LOAD_PLAN_APPLY = "/api/load-plan/apply";
  var PLAN_SETTINGS_API = "/api/plan-settings";
  var RACES_API = "/api/races";
  var WEEK_DRAFT_API = "/api/week-draft";
  var WEEK_DRAFT_PREVIEW = "/api/week-draft/preview";
  var PHASE = {
    build: "Build", easier: "Easier", mini_taper: "Mini-taper", recovery: "Recovery",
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
    recovery: "#c3cbdb", blocked: "#c3cbdb", taper: "#f2c99a", race_week: "#f2c99a"
  };
  var state = { season: null, plan: null, settings: null, startingCtl: 41, previewTimer: 0, raceDraft: null };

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
    root.innerHTML = '<div class="v3-season v3-skel" aria-busy="true"><div class="v3-races"><section class="rv-card" style="min-height:280px"></section></div><div class="v3-plan"><section class="rv-card" style="min-height:180px"></section><section class="rv-card" style="min-height:320px"></section></div></div>';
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
    return (
      '<button type="button" class="' + cardCls + '" data-race-id="' + esc(r.id) + '">' +
      '<span class="v3-rt">' + badgeHtml(pri, done) + '<span class="v3-rn">' + esc(r.name) + "</span>" +
      '<span class="' + (done ? "v3-rpe" : rpeChipClass(rpeN)) + '">' + esc(rpe) + "</span></span>" +
      '<span class="v3-rm">' + esc(meta.join(" · ")) + "</span>" +
      '<span class="v3-tg3"><span class="v3-tv"><i>Target</i><b class="v3-big">' + esc(target) + "</b></span>" +
      '<span class="v3-tv v3-tr"><i title="Time × intensity² × 100. RPE 5 = 0.72, 6 = 0.76, 7–8 = 0.80, 9 = 0.90.">' +
      rightLabel + "</i>" + rightVal + "</span></span>" +
      (note && !done ? '<span class="v3-rp">' + esc(note) + "</span>" : "") +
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

  function renderSeason() {
    var root = document.getElementById("v3-season-root");
    if (!root) return;
    var current = (state.season && (state.season.current || state.season.seasons && state.season.seasons.filter(function (s) { return s.is_current; })[0])) || {};
    var races = current.races || [];
    if (!races.length && state.season && state.season.seasons) {
      (state.season.seasons || []).forEach(function (s) {
        if (s.is_current) { current = s; races = s.races || []; }
      });
    }
    var weeks = (state.plan && state.plan.weeks) || [];
    var applied = state.plan && (state.plan.applied_on || state.plan.today);
    var range = (current.start || state.plan && state.plan.season_start)
      ? (fmtDay(current.start || state.plan.season_start) + " → " + fmtDay(current.end || state.plan.season_end))
      : "";
    var listed = collectSeasonRaces();
    root.innerHTML =
      '<div class="v3-season">' +
      '<div class="v3-races">' +
      '<section class="rv-card v3-card"><div class="v3-card-h"><span class="rv-label">1 · Races</span>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v3-add-race">+ Add a race</button></div>' +
      '<p class="rv-subtitle">Start here. Target + RPE is how you plan to run it. A and B races also show Est, your all-out time from Status.</p>' +
      '<div class="v3-race-list">' + listed.map(raceCard).join("") + "</div>" +
      "</section></div>" +
      '<div class="v3-plan">' +
      '<section class="rv-card v3-card"><div class="v3-card-h-col"><span class="rv-label">2 · How the season is cut</span>' +
      '<p class="rv-subtitle">A season runs from the end of one A race\'s recovery to the next A race. B and C races sit inside it.</p></div>' +
      renderTimeline() +
      "</section>" +
      '<section class="rv-card v3-card"><div class="v3-card-h"><div class="v3-card-h-col">' +
      '<span class="rv-label">3 · Load plan' + (range ? " · " + esc(range) : "") + "</span>" +
      '<p class="rv-subtitle">Weekly TSS targets, race TSS included. Training › Week reads these.</p></div>' +
      (applied ? '<span class="v3-applied">Applied to Training · ' + esc(fmtDay(applied)) + "</span>" : "") +
      "</div>" +
      '<div class="v3-legend">' +
      '<span class="v3-k"><i class="v3-sw" style="background:#1f3b8a"></i>Build</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#0b1530"></i>Peak</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#8ba7e6"></i>Mini-taper</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#c3cbdb"></i>Recovery</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#f2c99a"></i>Taper</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#d4e600"></i>Race (estimated TSS)</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--line"></i>Fitness (CTL)</span></div>' +
      renderPlanChart(weeks) +
      renderCalibrate() +
      renderOutcome(weeks) +
      "</section>" +
      renderWeeksTable(weeks) +
      '<section class="rv-card v3-card v3-proj-head"><div class="v3-card-h-col"><span class="rv-label">4 · Projections</span>' +
      '<p class="rv-subtitle" id="v3-proj-line">The estimate chart and chain stay as designed, below this.</p></div></section>' +
      '<div id="v3-proj-slot"></div>' +
      "</div></div>";
    root.querySelectorAll("[data-race-id]").forEach(function (btn) {
      btn.addEventListener("click", function () { openRaceModal(btn.getAttribute("data-race-id")); });
    });
    var add = document.getElementById("v3-add-race");
    if (add) add.onclick = function () { openRaceModal(null); };
    bindCalibrate();
    var apply = document.getElementById("v3-apply-plan");
    if (apply) apply.onclick = applyPlan;
    parkProjection();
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
    var slot = document.getElementById("v3-proj-slot");
    if (wrap && slot) {
      wrap.hidden = false;
      slot.appendChild(wrap);
    }
    var line = document.getElementById("v3-proj-line");
    var races = (((state.season && state.season.current) || {}).races) || [];
    var bits = [];
    races.forEach(function (r) {
      if (r.priority === "C" || r.done) return;
      var est = clock(r.status_estimate_sec);
      if (est !== "—") bits.push(esc(r.name) + " est <b class=\"v3-mono\">" + est + "</b>");
    });
    if (line && bits.length) line.innerHTML = bits.join(" · ");
    if (wrap) {
      var extraAdd = wrap.querySelector("#v2-race-add");
      var extraRec = wrap.querySelector("#v2-proj-recalibrate");
      if (extraAdd) extraAdd.hidden = true;
      if (extraRec) extraRec.hidden = true;
      wrap.querySelectorAll("[data-raw-key], .c_race").forEach(function (el) { el.hidden = true; });
    }
  }

  function renderTimeline() {
    var seasons = (state.season && state.season.seasons) || [];
    var races = [];
    seasons.forEach(function (s) { (s.races || []).forEach(function (r) { races.push(r); }); });
    if (!seasons.length && !races.length) return '<p class="rv-subtitle">No A race yet.</p>';
    var months = ["Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"];
    var monthX = [60, 230, 394, 563, 727, 897, 1066, 1196];
    var svg = '<svg class="v3-svg" viewBox="0 0 1240 150" role="img" aria-label="Season timeline">';
    svg += '<g font-family="JetBrains Mono, monospace" font-size="12" fill="#56627f">';
    months.forEach(function (m, i) { svg += '<text x="' + monthX[i] + '" y="140">' + m + "</text>"; });
    svg += "</g>";
    [230, 394, 563, 727, 897, 1066].forEach(function (x) {
      svg += '<line x1="' + x + '" y1="20" x2="' + x + '" y2="122" stroke="#eef1f7"></line>';
    });
    seasons.forEach(function (s, i) {
      var fill = s.is_current ? "#0b1530" : "#dfe5f1";
      var ink = s.is_current ? "#e4ff52" : "#33405e";
      var x = 60 + i * 328;
      var w = i === seasons.length - 1 ? 498 : 280;
      svg += '<rect x="' + x + '" y="56" width="' + w + '" height="36" rx="8" fill="' + fill + '"></rect>';
      svg += '<text x="' + (x + 16) + '" y="79" font-size="15" font-weight="700" fill="' + ink + '">' +
        esc(s.name || "Season") + "</text>";
    });
    var placed = [];
    races.forEach(function (r) {
      var t = new Date(String(r.race_date).slice(0, 10) + "T00:00:00Z").getTime();
      var x = 80 + ((t - Date.UTC(2026, 7, 1)) / (Date.UTC(2027, 2, 15) - Date.UTC(2026, 7, 1))) * 1100;
      x = Math.max(70, Math.min(1180, x));
      var last = placed[placed.length - 1];
      if (last && Math.abs(x - last.x) < 12) {
        last.n += 1;
        last.pri = r.priority === "A" || last.pri === "A" ? "A" : r.priority;
        return;
      }
      placed.push({ x: x, pri: r.priority || "C", n: 1 });
    });
    placed.forEach(function (d) {
      svg += '<circle cx="' + d.x + '" cy="34" r="' + (d.pri === "A" ? 12 : 10) + '" fill="' + priColor(d.pri) + '"></circle>';
      svg += '<text x="' + d.x + '" y="38" text-anchor="middle" font-size="11" font-weight="800" fill="' +
        (d.pri === "A" ? "#e4ff52" : "#fff") + '">' + esc(d.n > 1 ? String(d.n) : (d.pri || "?")) + "</text>";
    });
    svg += '<line x1="716" y1="16" x2="716" y2="122" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="3 3"></line>';
    svg += '<text x="722" y="116" font-size="12" font-weight="700" fill="#b91c1c">Today</text></svg>';
    return svg;
  }

  function renderPlanChart(weeks) {
    if (!weeks.length) return '<p class="rv-subtitle">Apply a plan to see weekly targets.</p>';
    var n = weeks.length;
    var left = 60, right = 1220, base = 250, topTss = 400;
    var plot = right - left;
    var yTss = function (v) { return base - (Number(v) || 0) / topTss * 176; };
    var yCtl = function (v) { return base - (Number(v) || 0) / 80 * 176; };
    var barW = Math.min(56, plot / n * 0.62);
    var svg = '<svg class="v3-svg" viewBox="0 0 1240 300" role="img" aria-label="Weekly load plan">';
    svg += '<g font-family="JetBrains Mono, monospace" font-size="11" fill="#8792a8" text-anchor="end">';
    svg += '<text x="50" y="254">0</text><text x="50" y="166">200</text><text x="50" y="78">400</text></g>';
    svg += '<line x1="60" y1="162" x2="1220" y2="162" stroke="#eef1f7"></line>';
    svg += '<line x1="60" y1="74" x2="1220" y2="74" stroke="#eef1f7"></line>';
    svg += '<line x1="60" y1="250" x2="1220" y2="250" stroke="#dfe5f1"></line>';
    var ctlPts = [];
    weeks.forEach(function (w, i) {
      var cx = left + (i + 0.5) * (plot / n);
      var x = cx - barW / 2;
      var train = Number(w.training_tss) || 0;
      var race = Number(w.race_tss) || 0;
      var tot = train + race;
      var yTrain = yTss(train);
      var col = PHASE_COLOR[w.phase] || "#1f3b8a";
      svg += '<rect x="' + x + '" y="' + yTrain + '" width="' + barW + '" height="' + Math.max(2, base - yTrain) + '" fill="' + col + '"></rect>';
      if (race > 0) {
        var yRace = yTss(tot);
        svg += '<rect x="' + x + '" y="' + yRace + '" width="' + barW + '" height="' + Math.max(2, yTrain - yRace) + '" fill="#d4e600"></rect>';
        svg += '<text x="' + cx + '" y="' + (yTrain - 6) + '" text-anchor="middle" font-size="10" font-weight="700" fill="#4d5600">' +
          Math.round(race) + "</text>";
      }
      svg += '<text x="' + cx + '" y="' + (yTss(tot) - 8) + '" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0b1530">' +
        Math.round(tot) + "</text>";
      (w.races || []).forEach(function (rr) {
        svg += '<circle cx="' + cx + '" cy="18" r="' + (rr.priority === "A" ? 10 : 9) + '" fill="' + priColor(rr.priority) + '"></circle>';
        svg += '<text x="' + cx + '" y="22" text-anchor="middle" font-size="10" font-weight="800" fill="' +
          (rr.priority === "A" ? "#e4ff52" : "#fff") + '">' + esc(rr.priority) + "</text>";
      });
      if (w.phase === "blocked") {
        svg += '<text x="' + cx + '" y="232" text-anchor="middle" font-size="10.5" font-weight="700" fill="#33405e">travel</text>';
      }
      ctlPts.push(cx + "," + yCtl(w.ctl_end));
      if (i % 2 === 0) {
        svg += '<text x="' + cx + '" y="268" text-anchor="middle" font-size="11" fill="#56627f" font-family="JetBrains Mono, monospace">' +
          esc(fmtDay(w.week_start)) + "</text>";
      }
    });
    if (ctlPts.length) {
      var startCtl = (state.plan && state.plan.starting_ctl) || state.startingCtl || 41;
      svg += '<polyline points="' + left + "," + yCtl(startCtl) + " " + ctlPts.join(" ") +
        '" fill="none" stroke="#b45309" stroke-width="2.5" stroke-linejoin="round"></polyline>';
      svg += '<circle cx="' + left + '" cy="' + yCtl(startCtl) + '" r="4.5" fill="#b45309"></circle>';
      var lastCtl = weeks[weeks.length - 1] && weeks[weeks.length - 1].ctl_end;
      var lxCtl = left + (weeks.length - 0.5) * (plot / n);
      svg += '<text x="' + Math.min(1230, lxCtl + 10) + '" y="' + yCtl(lastCtl != null ? lastCtl : startCtl) +
        '" font-size="11" font-weight="700" fill="#7a3a10">CTL ' + Math.round(lastCtl != null ? lastCtl : startCtl) + "</text>";
      var peakIdx = 0, peakCtl = 0;
      weeks.forEach(function (w, i) { if ((w.ctl_end || 0) >= peakCtl) { peakCtl = w.ctl_end; peakIdx = i; } });
      var pcx = left + (peakIdx + 0.5) * (plot / n);
      svg += '<circle cx="' + pcx + '" cy="' + yCtl(peakCtl) + '" r="4.5" fill="#b45309"></circle>';
      svg += '<text x="' + Math.min(1220, pcx + 48) + '" y="' + (yCtl(peakCtl) - 8) +
        '" font-size="11" font-weight="700" fill="#7a3a10">CTL ' + Math.round(peakCtl) + "</text>";
      var last = weeks[weeks.length - 1];
      var lx = left + (weeks.length - 0.5) * (plot / n);
      if (last && last.tsb_end != null) {
        var tsb = Number(last.tsb_end);
        svg += '<text x="' + lx + '" y="200" text-anchor="middle" font-size="11" font-weight="700" fill="#7a3a10">TSB ' +
          (tsb >= 0 ? "+" : "") + Math.round(tsb) + "</text>";
      }
    }
    svg += renderPhaseBands(weeks, left, plot, n);
    svg += "</svg>";
    return svg;
  }

  function renderPhaseBands(weeks, left, plot, n) {
    var html = '<g font-size="10.5" font-weight="700" text-anchor="middle">';
    var i = 0;
    while (i < weeks.length) {
      var key = weeks[i].phase;
      var j = i + 1;
      while (j < weeks.length && weeks[j].phase === key) j += 1;
      var x1 = left + i * (plot / n);
      var w = (j - i) * (plot / n) - 4;
      var label = phaseWords(weeks[i]).toUpperCase();
      var fill = key === "peak" || key === "race_week" ? "#0b1530" : (key === "taper" ? "#fff1dc" : "#e3eaf8");
      var ink = key === "peak" || key === "race_week" ? "#e4ff52" : (key === "taper" ? "#7a3a10" : "#1f3b8a");
      html += '<rect x="' + (x1 + 2) + '" y="278" width="' + Math.max(20, w) + '" height="18" rx="5" fill="' + fill + '"></rect>';
      if (w >= 72) {
        html += '<text x="' + (x1 + 2 + w / 2) + '" y="291" fill="' + ink + '">' + esc(label) + "</text>";
      }
      i = j;
    }
    return html + "</g>";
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
      calRow("Easier week every", "v3-easier", every + "rd week") +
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
    var tsb = state.plan && state.plan.race_day_tsb;
    var peak = state.plan && state.plan.peak_week_tss;
    var longRun = "";
    weeks.forEach(function (w) {
      if ((w.planned_km || 0) > 30) longRun = Math.round(w.planned_km) + " km · " + fmtDay(w.week_start);
    });
    var tsbN = tsb == null ? "—" : ((Number(tsb) >= 0 ? "+" : "") + Math.round(Number(tsb)));
    return '<div class="v3-outcome"><div class="v3-outcome-stats">' +
      "<span>Race-day freshness <b class=\"v3-mono\" style=\"color:#15803d\">TSB " + esc(String(tsbN)) + "</b></span>" +
      "<span>Biggest week <b class=\"v3-mono\">" + esc(String(peak != null ? Math.round(peak) : "—")) + "</b></span>" +
      (longRun ? "<span>Longest run <b class=\"v3-mono\">" + esc(longRun) + "</b></span>" : "") +
      "</div>" +
      '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" id="v3-open-settings">Plan settings</button>' +
      '<button type="button" class="rv-btn" id="v3-apply-plan">Apply to Training</button></div></div>';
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
    csrfFetch(LOAD_PLAN_PREVIEW, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
    }).then(function (r) { return r.json(); }).then(function (p) {
      state.plan = p;
      renderSeason();
    });
  }

  function renderWeeksTable(weeks) {
    if (!weeks.length) return "";
    return '<section class="rv-card v3-card"><span class="rv-label">Weeks</span>' +
      '<div class="v3-wk v3-wk-h"><span>Week</span><span>Phase</span><span>Target</span><span>Key sessions</span><span>Race</span></div>' +
      weeks.map(function (w, i) {
        var tgt = Math.round(Number(w.target_tss) || 0);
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
    }).then(function (r) { return r.json(); }).then(function (p) {
      state.plan = p;
      renderSeason();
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
            DAY_NAMES[i] + '<small style="display:block;font-size:10px;font-weight:600">' + esc(word) + "</small></button>";
        }).join("") + "</div></div>" +
        stepperRow("Time available", "Hours a week the plan can use at its biggest", "v3-hours", (s.hours_available || 8) + " h") +
        stepperRow("Strength sessions", "Lower A, upper/core B, plyo for Economy", "v3-str", (s.strength_count || 2) + " + " + (s.plyo_count || 1) + " plyo") +
        "</div>" +
        '<div class="v3-sec"><span class="rv-label">Load</span>' +
        '<div class="v3-rw"><div class="v3-rl"><b>Starting fitness</b><span>From your data today</span></div>' +
        '<span class="v3-mono" style="font-size:16px;font-weight:700">CTL ' + Math.round(state.startingCtl) + "</span></div>" +
        stepperRow("Peak fitness to reach", "Suggested 56–60 for 4:30 from your history", "v3-peak", "CTL " + Math.round(s.peak_ctl || 58)) +
        stepperRow("Max ramp", "Above +5 a week raises injury risk", "v3-ramp", "+" + (s.max_ramp_ctl || 4) + " / wk") +
        stepperRow("Easier week", "How often, and how much lighter", "v3-ez",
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
          btn.innerHTML = DAY_NAMES[i] + '<small style="display:block;font-size:10px;font-weight:600">' + esc(word) + "</small>";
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

  function openRaceModal(id) {
    var host = document.getElementById("v3-drawer-host");
    if (!host) return;
    var existing = null;
    var races = [];
    ((state.season && state.season.seasons) || []).forEach(function (s) {
      (s.races || []).forEach(function (r) { races.push(r); if (String(r.id) === String(id)) existing = r; });
    });
    (((state.season && state.season.current) || {}).races || []).forEach(function (r) {
      if (String(r.id) === String(id)) existing = r;
    });
    host.hidden = false;
    var r = existing || { name: "", race_date: "", distance_km: 21.1, priority: "C", planned_rpe: 6, goal_time_seconds: "", notes: "" };
    state.raceDraft = {
      id: id,
      name: r.name || "",
      race_date: (r.race_date || "").slice(0, 10),
      distance_km: r.distance_km || 21.1,
      priority: r.priority || "C",
      planned_rpe: r.planned_rpe || 6,
      goal_time_seconds: r.goal_time_seconds || r.target_sec || r.goal_sec || null,
      notes: r.notes || "",
      status_estimate_sec: r.status_estimate_sec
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
        .then(function () { return csrfFetch(LOAD_PLAN_APPLY, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); })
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
    var d = state.raceDraft;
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
    csrfFetch(url, { method: id ? "PATCH" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) {
        if (!r.ok) throw new Error("save failed");
        return csrfFetch(LOAD_PLAN_APPLY, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
      })
      .then(function () {
        return Promise.all([csrfFetch(SEASON_API), csrfFetch(LOAD_PLAN_API)]).then(function (rs) {
          return Promise.all(rs.map(function (r) { return r.json(); }));
        });
      })
      .then(function (pair) {
        state.season = pair[0];
        state.plan = pair[1];
        var host = document.getElementById("v3-drawer-host");
        if (host) { host.hidden = true; host.innerHTML = ""; }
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
    Promise.all([
      csrfFetch(SEASON_API).then(function (r) { return r.json(); }),
      csrfFetch(LOAD_PLAN_API).then(function (r) { return r.json(); }),
      csrfFetch(PLAN_SETTINGS_API).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })
    ]).then(function (pair) {
      clearTimeout(failTimer);
      state.season = pair[0];
      state.plan = pair[1];
      state.settings = pair[2];
      if (pair[2] && pair[2].starting_ctl != null) state.startingCtl = pair[2].starting_ctl;
      renderSeason();
      if (new URLSearchParams(location.search).get("settings") === "1") openSettings();
      var rid = new URLSearchParams(location.search).get("race");
      if (rid) openRaceModal(rid);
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
    parseClock: parseClock, clock: clock, fmtDay: fmtDay
  };
})(typeof window !== "undefined" ? window : this);
