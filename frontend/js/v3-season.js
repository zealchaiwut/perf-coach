/* V3 Season tab, race modal, plan-settings drawer. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var badge = global.AppCommon && global.AppCommon.racePriorityBadge
    ? global.AppCommon.racePriorityBadge
    : function (r) { return esc((r && r.priority) || "?"); };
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
  var state = { season: null, plan: null, settings: null, previewTimer: 0 };

  function tab() {
    var q = new URLSearchParams(location.search);
    return q.get("tab") === "status" ? "status" : "season";
  }

  function fmtDay(iso) {
    if (!iso) return "";
    var d = new Date(iso + "T00:00:00");
    return d.getDate() + " " + d.toLocaleString("en", { month: "short" });
  }
  function clock(sec) {
    if (sec == null) return "—";
    sec = Math.max(0, parseInt(sec, 10));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    if (h) return h + ":" + String(m).padStart(2, "0") + (s ? ":" + String(s).padStart(2, "0") : "");
    return m + ":" + String(s).padStart(2, "0");
  }

  function raceCard(r) {
    var done = r.done || r.status === "done";
    var pri = r.priority || "A";
    var rpe = done ? "done" : ("RPE " + (r.planned_rpe || ""));
    var est = pri === "C" ? "" : (r.status_estimate_sec ? clock(r.status_estimate_sec) : "");
    var tss = r.race_tss_estimate != null ? r.race_tss_estimate : "";
    var right = done
      ? "<i>Result</i><b>" + clock(r.result_sec || r.chip_time_sec) + "</b>"
      : (pri === "C"
        ? "<i>TSS</i><b>" + esc(String(tss)) + "</b>"
        : "<i>Est · TSS</i><b>" + esc(est) + " " + esc(String(tss)) + "</b>");
    return (
      '<button type="button" class="v3-rc" data-race-id="' + esc(r.id) + '">' +
      '<span class="v3-rt">' + badge(r) + '<span class="v3-rn">' + esc(r.name) + "</span>" +
      '<span class="v3-rpe">' + esc(rpe) + "</span></span>" +
      '<span class="v3-rm">' + esc(fmtDay(r.race_date)) + (r.distance_label ? " · " + esc(r.distance_label) + " km" : "") +
      (r.role_label ? " · " + esc(r.role_label) : "") + "</span>" +
      '<span class="v3-tg"><span><i>Target</i><b>' + clock(r.target_sec || r.goal_sec) + "</b></span><span>" + right + "</span></span></button>"
    );
  }

  function renderSeason() {
    var root = document.getElementById("v3-season-root");
    if (!root) return;
    var current = (state.season && state.season.current) || {};
    var races = current.races || [];
    var weeks = (state.plan && state.plan.weeks) || [];
    var fourHalves = races.filter(function (r) { return (r.distance_km || 0) >= 20 && (r.distance_km || 0) < 30; }).length >= 3;
    root.innerHTML =
      '<div class="v3-season">' +
      '<div class="v3-races"><section class="rv-card rv-stack"><div class="rv-row" style="justify-content:space-between"><span class="rv-label">1 · Races</span>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v3-add-race">+ Add</button></div>' +
      races.map(raceCard).join("") +
      (fourHalves ? '<p class="rv-subtitle">Four halves in seven weeks. Keep C races at RPE 5–7 so they stay long runs.</p>' : "") +
      '</section><section class="rv-card rv-stack"><span class="rv-label">Race TSS</span>' +
      '<p class="rv-subtitle">Time × intensity² × 100. Intensity comes from the RPE you plan.</p></section></div>' +
      '<div class="v3-plan"><section class="rv-card rv-stack"><span class="rv-label">2 · How the season is cut</span>' +
      '<p class="rv-subtitle">' + esc(current.name || "") + (current.start ? " · " + fmtDay(current.start) : "") +
      (current.end ? " → " + fmtDay(current.end) : "") + "</p>" +
      renderTimeline() +
      '</section><section class="rv-card rv-stack"><div class="rv-row" style="justify-content:space-between;flex-wrap:wrap">' +
      '<span class="rv-label">3 · Load plan</span>' +
      '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" id="v3-open-settings">Calibrate</button>' +
      '<button type="button" class="rv-btn" id="v3-apply-plan">Apply to Training</button></div></div>' +
      renderPlanChart(weeks) + renderWeeksTable(weeks) + "</section></div></div>";
    root.querySelectorAll("[data-race-id]").forEach(function (btn) {
      btn.addEventListener("click", function () { openRaceModal(btn.getAttribute("data-race-id")); });
    });
    var add = document.getElementById("v3-add-race");
    if (add) add.onclick = function () { openRaceModal(null); };
    var set = document.getElementById("v3-open-settings");
    if (set) set.onclick = openSettings;
    var apply = document.getElementById("v3-apply-plan");
    if (apply) apply.onclick = function () {
      csrfFetch(LOAD_PLAN_APPLY, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
        .then(function (r) { return r.json(); })
        .then(function (p) { state.plan = p; renderSeason(); });
    };
  }

  function renderTimeline() {
    var seasons = (state.season && state.season.seasons) || [];
    if (!seasons.length) return "<p class=\"rv-subtitle\">No A race yet.</p>";
    return '<div class="rv-row" style="flex-wrap:wrap;gap:8px">' + seasons.map(function (s) {
      var on = s.is_current ? " background:#0b1530;color:#e4ff52" : " background:#dfe5f1";
      return '<span class="v3-rpe" style="' + on + '">' + esc(s.name) + "</span>";
    }).join("") + "</div>";
  }

  function renderPlanChart(weeks) {
    if (!weeks.length) return "<p class=\"rv-subtitle\">Apply a plan to see weekly targets.</p>";
    var max = 1;
    weeks.forEach(function (w) { if (w.target_tss > max) max = w.target_tss; });
    return '<div class="rv-row" style="align-items:flex-end;gap:4px;min-height:120px">' + weeks.map(function (w) {
      var h = Math.max(8, Math.round(100 * (w.target_tss || 0) / max));
      var col = w.phase === "peak" ? "#0b1530" : w.phase === "taper" || w.phase === "race_week" ? "#f2c99a" : w.phase === "mini_taper" ? "#8ba7e6" : w.phase === "recovery" || w.phase === "blocked" ? "#c3cbdb" : "#1f3b8a";
      return '<div title="' + esc(w.phase) + " " + esc(String(w.target_tss)) + '" style="flex:1;height:' + h + 'px;background:' + col + ';border-radius:4px 4px 0 0"></div>';
    }).join("") + "</div>";
  }

  function renderWeeksTable(weeks) {
    if (!weeks.length) return "";
    return '<table class="v3-week-tbl"><thead><tr><th>Week</th><th>Phase</th><th>Train</th><th>Race</th><th>Target</th><th>CTL</th></tr></thead><tbody>' +
      weeks.map(function (w) {
        return "<tr><td>" + esc(fmtDay(w.week_start)) + "</td><td>" + esc(w.phase) + "</td><td>" +
          esc(String(w.training_tss)) + "</td><td>" + esc(String(w.race_tss)) + "</td><td>" +
          esc(String(w.target_tss)) + "</td><td>" + esc(String(w.ctl_end)) + "</td></tr>";
      }).join("") + "</tbody></table>";
  }

  function openSettings() {
    csrfFetch(PLAN_SETTINGS_API).then(function (r) { return r.json(); }).then(function (data) {
      state.settings = (data && data.settings) || {};
      var host = document.getElementById("v3-drawer-host");
      if (!host) return;
      host.hidden = false;
      var s = state.settings;
      host.innerHTML =
        '<div class="v3-drawer-bg" data-close></div><div class="v3-drawer" role="dialog" aria-label="Plan settings">' +
        '<div class="rv-row" style="padding:16px 20px;justify-content:space-between"><strong>Plan settings</strong>' +
        '<button type="button" class="rv-btn rv-btn--secondary" data-close>✕</button></div>' +
        '<div style="padding:0 20px 20px;overflow:auto">' +
        '<p class="rv-label">Load</p>' +
        '<label class="rv-label">Peak CTL<input class="rv-input" id="v3-peak-ctl" type="number" value="' + esc(String(s.peak_ctl || 58)) + '"></label>' +
        '<label class="rv-label">Max ramp<input class="rv-input" id="v3-max-ramp" type="number" value="' + esc(String(s.max_ramp_ctl || 4)) + '"></label>' +
        '<p class="rv-label">Around races</p>' +
        '<label class="rv-label">A recovery days<input class="rv-input" id="v3-rec-a" type="number" value="' + esc(String(s.recovery_after_a_days || 14)) + '"></label>' +
        '<label class="rv-label">B recovery days<input class="rv-input" id="v3-rec-b" type="number" value="' + esc(String(s.recovery_after_b_days || 4)) + '"></label>' +
        '<p class="rv-subtitle" id="v3-settings-preview">Changing peak CTL or taper updates the preview without saving.</p>' +
        '<p class="rv-subtitle"><a href="/v2/settings/plan">Classic plan settings</a></p>' +
        '<button type="button" class="rv-btn" id="v3-settings-apply">Apply to Training</button></div></div>';
      host.querySelectorAll("[data-close]").forEach(function (el) { el.onclick = function () { host.hidden = true; host.innerHTML = ""; }; });
      ["v3-peak-ctl", "v3-max-ramp"].forEach(function (id) {
        var el = document.getElementById(id);
        if (el) el.addEventListener("input", debouncePreview);
      });
      document.getElementById("v3-settings-apply").onclick = saveSettings;
    });
  }

  function draftFromForm() {
    return {
      peak_ctl: parseFloat(document.getElementById("v3-peak-ctl").value),
      max_ramp_ctl: parseFloat(document.getElementById("v3-max-ramp").value),
      recovery_after_a_days: parseInt(document.getElementById("v3-rec-a").value, 10),
      recovery_after_b_days: parseInt(document.getElementById("v3-rec-b").value, 10)
    };
  }

  function debouncePreview() {
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(function () {
      csrfFetch(LOAD_PLAN_PREVIEW, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(draftFromForm()) })
        .then(function (r) { return r.json(); })
        .then(function (p) {
          var el = document.getElementById("v3-settings-preview");
          if (el) el.textContent = "Peak week " + (p.peak_week_tss || "—") + " · race-day TSB " + (p.race_day_tsb || "—") + " · " + ((p.weeks || []).length) + " weeks";
        });
    }, 280);
  }

  function saveSettings() {
    csrfFetch(PLAN_SETTINGS_API, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(draftFromForm()) })
      .then(function (r) { return r.json(); })
      .then(function () { location.reload(); });
  }

  function openRaceModal(id) {
    var host = document.getElementById("v3-drawer-host");
    if (!host) return;
    var existing = null;
    var races = ((state.season && state.season.current) || {}).races || [];
    races.forEach(function (r) { if (r.id === id) existing = r; });
    host.hidden = false;
    var r = existing || { name: "", race_date: "", distance_km: 21.1, priority: "C", planned_rpe: 6, goal_sec: "", notes: "" };
    host.innerHTML =
      '<div class="v3-drawer-bg" data-close></div><div class="v3-modal" role="dialog" aria-label="Edit race">' +
      '<div style="padding:20px" class="rv-stack">' +
      "<strong>" + (id ? "Edit race" : "Add race") + "</strong>" +
      '<label class="rv-label">Name<input class="rv-input" id="v3-r-name" value="' + esc(r.name || "") + '"></label>' +
      '<label class="rv-label">Date<input class="rv-input" id="v3-r-date" type="date" value="' + esc((r.race_date || "").slice(0, 10)) + '"></label>' +
      '<label class="rv-label">Distance km<input class="rv-input" id="v3-r-km" type="number" step="0.1" value="' + esc(String(r.distance_km || 21.1)) + '"></label>' +
      '<label class="rv-label">Priority<select class="rv-input" id="v3-r-pri"><option>A</option><option>B</option><option>C</option></select></label>' +
      '<label class="rv-label">Target seconds<input class="rv-input" id="v3-r-goal" type="number" value="' + esc(String(r.target_sec || r.goal_sec || "")) + '"></label>' +
      '<label class="rv-label">Planned RPE<input class="rv-input" id="v3-r-rpe" type="number" min="1" max="10" value="' + esc(String(r.planned_rpe || 6)) + '"></label>' +
      '<p class="rv-subtitle" id="v3-r-preview">Changing priority or RPE updates the preview within 300 ms without saving.</p>' +
      (id ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-r-del">Delete</button>' : "") +
      '<div class="rv-row"><button type="button" class="rv-btn rv-btn--secondary" data-close>Cancel</button>' +
      '<button type="button" class="rv-btn" id="v3-r-save">Save and update plan</button></div></div></div>';
    document.getElementById("v3-r-pri").value = r.priority || "C";
    host.querySelectorAll("[data-close]").forEach(function (el) { el.onclick = function () { host.hidden = true; host.innerHTML = ""; }; });
    ["v3-r-rpe", "v3-r-pri"].forEach(function (i) {
      var el = document.getElementById(i);
      if (el) el.addEventListener("input", function () {
        clearTimeout(state.previewTimer);
        state.previewTimer = setTimeout(function () {
          var box = document.getElementById("v3-r-preview");
          if (box) box.textContent = "Previewing plan change…";
          csrfFetch(LOAD_PLAN_PREVIEW, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        }, 300);
      });
    });
    document.getElementById("v3-r-save").onclick = function () { saveRace(id); };
    var del = document.getElementById("v3-r-del");
    if (del) del.onclick = function () {
      if (!confirm("Delete this race? A calibrating A race will recalibrate the projection.")) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(id), { method: "DELETE" }).then(function () { location.reload(); });
    };
  }

  function saveRace(id) {
    var body = {
      name: document.getElementById("v3-r-name").value,
      date: document.getElementById("v3-r-date").value,
      distance_km: parseFloat(document.getElementById("v3-r-km").value),
      priority: document.getElementById("v3-r-pri").value,
      goal_time_seconds: parseInt(document.getElementById("v3-r-goal").value, 10) || null,
      planned_rpe: parseInt(document.getElementById("v3-r-rpe").value, 10)
    };
    var url = id ? (RACES_API + "/" + encodeURIComponent(id)) : RACES_API;
    var method = id ? "PATCH" : "POST";
    csrfFetch(url, { method: method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { if (!r.ok) throw new Error("save failed"); return csrfFetch(LOAD_PLAN_APPLY, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); })
      .then(function () { location.reload(); });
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
    if (racesRow) racesRow.hidden = t === "status";
    if (t === "season") load();
  }

  function load() {
    Promise.all([
      csrfFetch(SEASON_API).then(function (r) { return r.json(); }),
      csrfFetch(LOAD_PLAN_API).then(function (r) { return r.json(); })
    ]).then(function (pair) {
      state.season = pair[0];
      state.plan = pair[1];
      renderSeason();
      if (new URLSearchParams(location.search).get("settings") === "1") openSettings();
    }).catch(function () {
      var root = document.getElementById("v3-season-root");
      if (root) root.innerHTML = '<p class="rv-subtitle">Could not load season.</p>';
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootTabs);
  else bootTabs();
  global.V3Season = { load: load, openRaceModal: openRaceModal, openSettings: openSettings };
})(typeof window !== "undefined" ? window : this);
