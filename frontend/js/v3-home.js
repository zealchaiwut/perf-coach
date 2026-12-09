/* V3 Home: one renderer matching Home.dc.html. */
(function () {
  "use strict";
  function esc(s) {
    return window.AppCommon ? window.AppCommon.escapeHtml(s) : String(s);
  }
  function clock(sec) {
    if (window.V3Season && window.V3Season.clock) return window.V3Season.clock(sec);
    if (sec == null) return "";
    sec = Math.round(Number(sec));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    if (h) return h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
    return m + ":" + String(s).padStart(2, "0");
  }
  function fmtDay(iso) {
    if (window.V3Season && window.V3Season.fmtDay) return window.V3Season.fmtDay(iso);
    if (!iso) return "";
    var p = String(iso).slice(0, 10).split("-");
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return parseInt(p[2], 10) + " " + months[parseInt(p[1], 10) - 1];
  }
  function greetingText(name) {
    var tz = (window.AppCommon && window.AppCommon.TIMEZONE) || "Asia/Bangkok";
    var hour = 9;
    try {
      hour = parseInt(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hour12: false, timeZone: tz }).format(new Date()), 10);
    } catch (e) {}
    var hello = hour < 12 ? "Good morning" : (hour < 18 ? "Good afternoon" : "Good evening");
    return name ? hello + ", " + name : hello;
  }
  var SKELETON = '<div class="v3-skel" aria-hidden="true"><i></i><i></i><i></i></div>';
  function skeleton() {
    ["rv-home-today", "rv-home-form", "rv-home-week", "rv-home-next-race", "rv-home-basics", "rv-home-focus"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) { el.hidden = false; el.innerHTML = SKELETON; }
    });
  }
  function hideOld() {
    ["rv-home-ladder", "rv-home-recent", "rv-home-status", "rv-home-road", "rv-home-weight"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) { el.hidden = true; el.innerHTML = ""; }
    });
    document.querySelectorAll("[data-perf-radar], .rv-home-radar").forEach(function (el) { el.hidden = true; });
  }
  function failed() {
    var today = document.getElementById("rv-home-today");
    if (today) today.innerHTML = '<p class="rv-subtitle">Could not load Home. <button type="button" class="rv-btn" id="v3-home-retry">Retry</button></p>';
    ["rv-home-form", "rv-home-week", "rv-home-next-race", "rv-home-basics", "rv-home-focus"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.innerHTML = "";
    });
    var b = document.getElementById("v3-home-retry");
    if (b) b.onclick = boot;
  }
  function boot() {
    hideOld();
    skeleton();
    var greet = document.getElementById("rv-home-greet");
    var dateEl = document.getElementById("rv-home-date");
    fetch("/api/home/revamp", { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("home"); return r.json(); })
      .then(function (home) {
        if (greet) greet.textContent = greetingText(home.display_name || home.greeting_name);
        if (dateEl) dateEl.textContent = home.date_label || fmtDay(home.as_of);
        renderChips(home.chips);
        renderToday(home);
        renderForm(home.form || {});
        renderWeek(home);
        renderRaces(home.races || []);
        renderBasics(home);
        renderFocus(home);
      }).catch(failed);
  }
  function renderChips(chips) {
    var host = document.getElementById("rv-home-alerts");
    if (!host) return;
    if (!chips || !chips.length) { host.hidden = true; host.innerHTML = ""; return; }
    host.hidden = false;
    host.innerHTML = '<div class="v3-chips">' + chips.map(function (c) {
      return '<span class="v3-chip"><span>' + esc(c.label) + ' · </span><a href="' + esc(c.href || "/v2/home") + '">' + esc(c.action || "Open") + "</a></span>";
    }).join("") + "</div>";
  }
  var ICON = { done: "✓", missed: "✕", skipped: "–", planned: "○", rest: "" };
  function renderToday(home) {
    var host = document.getElementById("rv-home-today");
    if (!host) return;
    host.classList.add("v3-today");
    var t = home.today_view || {};
    var empty = !t.title;
    var blocks = (t.blocks || []).map(function (b) { return esc(b.name) + (b.done ? " ✓" : ""); }).join(" · ");
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label" style="color:#e4ff52">Today</span>' +
      (t.done ? '<span class="rv-chip">done</span>' : "") + "</div>" +
      (empty
        ? '<p class="rv-subtitle">Nothing planned yet · <a href="/v2/training/plan#v2-plan-week-board" style="color:#e4ff52">Open the week</a></p>'
        : '<strong class="v3-today-title">' + esc(t.title) + "</strong>" +
          (t.summary ? '<p class="rv-subtitle">' + esc(t.summary) + "</p>" : "") +
          (blocks ? '<p class="rv-subtitle">' + blocks + "</p>" : "") +
          (t.done
            ? '<a class="rv-btn" href="/v2/training/log">Review it</a>'
            : '<a class="v3-start-link" href="/m/week">Start on phone</a>')) +
      '<p class="rv-subtitle v3-tomorrow"><b>Tomorrow</b> · ' + esc(t.tomorrow || "–") + "</p>";
  }
  function renderForm(f) {
    var host = document.getElementById("rv-home-form");
    if (!host) return;
    var n = function (v) { return v == null ? "—" : String(v < 0 ? "−" + Math.abs(v) : v); };
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Form</span>' + (f.phase ? '<span class="rv-chip">' + esc(f.phase) + "</span>" : "") + "</div>" +
      '<div class="v3-form-nums">' +
      '<div><span class="rv-subtitle">Fitness</span><div class="rv-mono v3-num" style="color:#1f3b8a">' + esc(n(f.ctl)) + "</div></div>" +
      '<div><span class="rv-subtitle">Fatigue</span><div class="rv-mono v3-num">' + esc(n(f.atl)) + "</div></div>" +
      '<div><span class="rv-subtitle">Freshness</span><div class="rv-mono v3-num"' + (f.tsb != null && f.tsb < 0 ? ' style="color:#b45309"' : "") + ">" + esc(n(f.tsb)) + "</div></div></div>" +
      (f.line ? '<p class="rv-subtitle">' + esc(f.line) + "</p>" : "");
  }
  function renderWeek(home) {
    var host = document.getElementById("rv-home-week");
    if (!host) return;
    var w = home.this_week || {};
    var days = w.days || [];
    var bar = w.load_bar || {};
    var states = w.day_states || {};
    var target = Math.round(bar.target_tss || 0);
    var done = Math.round(bar.logged_tss || 0);
    var pct = target > 0 ? Math.min(100, Math.round(100 * done / target)) : 0;
    var cells = days.length ? days.map(function (d) {
      var it = (d.items || [])[0] || {};
      var st = states[d.date] || it.status || "planned";
      var rest = it.kind === "rest";
      var icon = rest ? "" : (ICON[st] != null ? ICON[st] : "○");
      var tss = it.estimated_tss != null && !rest ? Math.round(it.estimated_tss) + " TSS" : "";
      return '<div class="v3-week-cell' + (it.kind === "race" ? " v3-week-cell--race" : "") + (st === "done" ? " is-done" : "") + (d.is_today ? " is-today" : "") + '">' +
        "<b>" + esc(d.weekday) + " " + esc(String(d.day_of_month)) + "</b><div>" + esc(it.name || "–") + "</div>" +
        '<span class="rv-subtitle">' + esc(tss) + (icon ? ' <span class="v3-state">' + icon + "</span>" : "") + "</span></div>";
    }).join("") : '<p class="rv-subtitle">Nothing planned yet. <a href="/v2/training/plan" style="color:#e4ff52">Draft this week</a></p>';
    host.innerHTML =
      '<div class="rv-row" style="justify-content:space-between"><span class="rv-label">This week · ' + esc(home.week_label || "") + "</span>" +
      '<a href="/v2/training/plan">Plan next week ›</a></div>' +
      '<div class="v3-bar-wrap"><div class="v3-stack-bar"><i style="width:' + pct + '%;background:#1f3b8a"></i></div>' +
      '<span class="rv-mono v3-bar-label">' + done + " of " + target + " TSS done</span></div>" +
      '<div class="v3-week-cells">' + cells + "</div>";
  }
  function renderRaces(races) {
    var host = document.getElementById("rv-home-next-race");
    if (!host) return;
    var colors = { A: "#0b1530", B: "#b45309", C: "#0f766e" };
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Races</span><a href="/v2/performance?tab=season">Season ›</a></div>' +
      (races.length ? races.map(function (r) {
        return '<a class="v3-race" href="/v2/performance?tab=season&race=' + encodeURIComponent(r.id) + '">' +
          '<span class="v3-pr" style="background:' + (colors[r.priority] || "#0b1530") + '">' + esc(r.priority) + "</span>" +
          "<span><b>" + esc(r.name) + "</b> · " + esc(r.date_label) + "</span>" +
          '<strong class="rv-mono">' + esc(String(r.days_to_race)) + " d</strong></a>";
      }).join("") : '<p class="rv-subtitle">No A race on the calendar yet.</p>');
  }
  function renderBasics(home) {
    var host = document.getElementById("rv-home-basics") || document.getElementById("rv-home-recent");
    if (!host) return;
    host.hidden = false;
    var b = home.daily_basics || {};
    var lunchOn = function (v) { return b.lunch_rule === v ? " is-on" : ""; };
    var feetOn = function (n) { return b.feet === n ? " is-on" : ""; };
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Daily basics</span><span class="rv-subtitle" title="Four quick inputs; they save as you tap">Takes seconds</span></div>' +
      '<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px">' +
      '<label class="rv-subtitle">Morning weight (kg)<input class="rv-input rv-daily-input" id="v3-db-weight" type="number" step="0.1" placeholder="' +
      esc(b.weight_kg != null ? b.weight_kg + " kg" : "kg") + '"></label>' +
      '<div><span class="rv-subtitle">Lunch rule</span><div class="rv-daily-toggle" data-bl-field="lunch_rule">' +
      '<button type="button" class="' + lunchOn(true) + '" data-val="true">Yes</button>' +
      '<button type="button" class="' + lunchOn(false) + '" data-val="false">No</button></div></div>' +
      '<div><span class="rv-subtitle">Steps</span><span class="v3-steps">' +
      esc(b.steps != null ? Number(b.steps).toLocaleString("en-GB") : "from the watch") + "</span></div>" +
      '<div><span class="rv-subtitle">Feet numbness</span><div class="rv-daily-toggle" data-bl-field="feet">' +
      [0, 1, 2, 3].map(function (n) {
        return '<button type="button" class="' + feetOn(n) + '" data-val="' + n + '">' + n + "</button>";
      }).join("") + "</div></div></div>";
    function patch(payload) {
      var send = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
      send("/api/body-log", {
        method: "PATCH",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }).then(boot);
    }
    var wt = document.getElementById("v3-db-weight");
    if (wt) wt.onchange = function () {
      var v = parseFloat(wt.value, 10);
      if (!v) return;
      patch({ weight_kg: v });
    };
    host.querySelectorAll(".rv-daily-toggle").forEach(function (g) {
      var field = g.getAttribute("data-bl-field");
      g.querySelectorAll("button").forEach(function (btn) {
        btn.onclick = function () {
          var raw = btn.getAttribute("data-val");
          var payload = {};
          if (field === "lunch_rule") payload.lunch_rule = raw === "true";
          else payload.feet = parseInt(raw, 10);
          patch(payload);
        };
      });
    });
  }
  function renderFocus(home) {
    var host = document.getElementById("rv-home-focus");
    if (!host) return;
    var f = home.focus || {};
    if (!f.axis) { host.hidden = true; return; }
    host.hidden = false;
    var label = String(f.axis).replace(/_/g, " ");
    label = label.charAt(0).toUpperCase() + label.slice(1);
    host.innerHTML =
      '<span class="rv-label">Focus</span><strong class="v3-focus-h">' + esc(label) + ' <span class="rv-mono" style="color:#b45309">' +
      esc(f.score != null ? String(Math.round(f.score)) : "—") + "</span></strong>" +
      (f.advice ? '<p class="rv-subtitle">' + esc(f.advice) + "</p>" : "") +
      '<a href="/v2/performance?tab=status">Queue ›</a>';
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
