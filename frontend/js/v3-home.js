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
  function skeleton() {
    ["rv-home-today", "rv-home-week", "rv-home-next-race"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.innerHTML = '<p class="rv-subtitle">Loading…</p>';
    });
  }
  function hideOld() {
    ["rv-home-ladder", "rv-home-recent", "rv-home-status", "rv-home-road"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) { el.hidden = true; el.innerHTML = ""; }
    });
    document.querySelectorAll("[data-perf-radar], .rv-home-radar").forEach(function (el) { el.hidden = true; });
  }
  function boot() {
    hideOld();
    skeleton();
    var greet = document.getElementById("rv-home-greet");
    var dateEl = document.getElementById("rv-home-date");
    Promise.all([
      fetch("/api/home/revamp", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }),
      fetch("/api/season", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }),
      fetch("/api/load-plan", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }),
      fetch("/api/training-load/current", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; }),
      fetch("/api/auth/me", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; }),
      fetch("/api/plan/revamp-week", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })
    ]).then(function (pair) {
      var home = pair[0] || {};
      var season = pair[1] || {};
      var plan = pair[2] || {};
      var load = pair[3] || {};
      var me = pair[4] || {};
      var week = pair[5] || {};
      if (greet) greet.textContent = greetingText(home.user_name || home.name || me.name || me.display_name);
      if (dateEl) {
        var iso = season.today || home.today;
        var p = String(iso || "").slice(0, 10).split("-");
        if (p.length === 3) {
          var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
          var days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
          var wd = days[new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
          dateEl.textContent = wd + " " + parseInt(p[2], 10) + " " + months[+p[1] - 1];
        } else dateEl.textContent = fmtDay(iso);
      }
      renderAlerts(home.alerts);
      renderToday(home, season, plan, week);
      renderForm(load, plan);
      renderWeek(home, plan, week);
      renderRaces(season);
      renderBasics(home);
      renderFocus(home);
    }).catch(function () {
      var today = document.getElementById("rv-home-today");
      if (today) today.innerHTML = '<p class="rv-subtitle">Could not load. <button type="button" class="rv-btn" id="v3-home-retry">Retry</button></p>';
      var b = document.getElementById("v3-home-retry");
      if (b) b.onclick = boot;
    });
    setTimeout(function () {
      var today = document.getElementById("rv-home-today");
      if (today && /Loading/.test(today.textContent || "")) {
        today.innerHTML = '<p class="rv-subtitle">Could not load. <button type="button" class="rv-btn" id="v3-home-retry">Retry</button></p>';
      }
    }, 8000);
  }
  function renderAlerts(alerts) {
    var host = document.getElementById("rv-home-alerts");
    if (!host) return;
    if (!alerts || !alerts.length) { host.hidden = true; host.innerHTML = ""; return; }
    host.hidden = false;
    host.innerHTML = alerts.map(function (a) {
      var title = a.rule_id === "weekly_checkin" ? "Weekly check-in." : (a.rule_id === "sync_stale" ? "Sync needs attention." : "");
      var cta = a.rule_id === "weekly_checkin" ? "Open check-in" : "Open";
      return '<div class="rv-alert-strip"><span>' + (title ? "<b>" + esc(title) + "</b> " : "") + esc(a.message || "") +
        '</span><a href="' + esc(a.href || "/v2/home") + '">' + esc(cta) + "</a></div>";
    }).join("");
  }
  function dayFromBoard(week, iso) {
    var days = ((week && week.board && week.board.days) || []);
    for (var i = 0; i < days.length; i++) {
      if (String(days[i].date || days[i].iso || "") === String(iso)) return days[i];
    }
    return null;
  }
  function firstItem(day) {
    return (day && day.items && day.items[0]) || null;
  }
  function blocksLine(item) {
    var blocks = (item && (item.blocks || item.structure && item.structure.blocks)) || [];
    if (!blocks.length) return "";
    return blocks.map(function (b) {
      var n = b.name || b.title || b.kind || "";
      var reps = b.reps && b.duration ? (b.reps + " × " + b.duration) : "";
      return [n, reps].filter(Boolean).join(" ");
    }).filter(Boolean).slice(0, 3).join(" · ");
  }
  function renderToday(home, season, plan, week) {
    var host = document.getElementById("rv-home-today");
    if (!host) return;
    host.classList.add("v3-today");
    var todayIso = season.today || home.today_date || (home.today && home.today.date);
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    var tomIso = todayIso && add ? add(todayIso, 1) : "";
    var sess = home.today_session || home.today || firstItem(dayFromBoard(week, todayIso)) || {};
    var tomorrow = home.tomorrow_session || home.tomorrow || firstItem(dayFromBoard(week, tomIso)) || {};
    var name = sess.name || (sess.rest ? "Rest day" : "");
    var summary = blocksLine(sess) || sess.summary || "";
    var empty = !name;
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label" style="color:#e4ff52">Today</span>' +
      (sess.done ? '<span class="rv-chip">done</span>' : "") + "</div>" +
      (empty
        ? '<p class="rv-subtitle">Nothing planned yet. <a href="/v2/training/plan">Draft this week</a></p>'
        : "<strong style=\"font-size:22px\">" + esc(name) + "</strong>" +
          (summary ? '<p class="rv-subtitle">' + esc(summary) + "</p>" : "") +
          (sess.done
            ? '<a class="rv-btn" href="/v2/training/log">Review it</a>'
            : '<a class="rv-btn rv-btn--secondary" href="/m/week">Start on phone</a>')) +
      '<p class="rv-subtitle">Tomorrow · ' + esc(tomorrow.name || (empty ? "Rest" : "Rest")) + "</p>";
  }
  function renderForm(load, plan) {
    var host = document.getElementById("rv-home-form") || document.getElementById("rv-home-weight");
    if (!host) return;
    host.hidden = false;
    var ctl = load.ctl != null ? Math.round(load.ctl) : "—";
    var atl = load.atl != null ? Math.round(load.atl) : "—";
    var tsb = load.tsb != null ? Math.round(load.tsb) : "—";
    var tsbN = load.tsb != null ? Math.round(load.tsb) : null;
    var phase = ((plan.weeks || [])[0] || {}).phase_label || "Build";
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Form</span><span class="rv-chip">' + esc(phase) + "</span></div>" +
      '<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">' +
      '<div><span class="rv-subtitle">Fitness</span><div class="rv-mono" style="font-size:26px;font-weight:700;color:#1f3b8a">' + esc(String(ctl)) + "</div></div>" +
      '<div><span class="rv-subtitle">Fatigue</span><div class="rv-mono" style="font-size:26px;font-weight:700">' + esc(String(atl)) + "</div></div>" +
      '<div><span class="rv-subtitle">Freshness</span><div class="rv-mono" style="font-size:26px;font-weight:700' +
      (tsbN != null && tsbN < 0 ? ";color:#b45309" : "") + '">' + esc(String(tsb)) + "</div></div></div>";
  }
  function renderWeek(home, plan, week) {
    var host = document.getElementById("rv-home-week");
    if (!host) return;
    var days = (week && week.board && week.board.days) || (home.week && home.week.days) || home.week_days || [];
    var bar = (home.week && home.week.load_bar) || (week && week.week_load) || {};
    var today = (home.today && home.today.date) || home.today_date;
    var wl = (week && week.week_load) || {};
    (plan.weeks || []).forEach(function (w) {
      if (today && w.week_start && String(today) >= w.week_start && String(today) <= (w.week_end || w.week_start)) wl = w;
    });
    var target = Math.round(bar.target_tss != null ? bar.target_tss : (wl.target_tss || 0));
    var logged = Math.round(bar.logged_tss != null ? bar.logged_tss : (bar.done_tss || 0));
    var cells = "";
    if (days.length) {
      cells = days.map(function (d) {
        var race = (d.items || []).some(function (i) { return String(i.kind || i.session_type || "").toLowerCase().indexOf("race") >= 0; });
        var title = (d.items && d.items[0] && d.items[0].name) || "Rest";
        return '<div class="v3-week-cell' + (race ? " v3-week-cell--race" : "") + '"><b>' +
          esc((d.label || "").slice(0, 3)) + "</b><div>" + esc(title) + "</div></div>";
      }).join("");
    } else {
      cells = '<p class="rv-subtitle">Nothing planned yet. <a href="/v2/training/plan">Draft this week</a></p>';
    }
    host.innerHTML =
      '<div class="rv-row" style="justify-content:space-between"><span class="rv-label">This week</span>' +
      '<a href="/v2/training/plan">Plan next week ›</a></div>' +
      '<p class="rv-subtitle">' + esc(String(logged)) + " of " + esc(String(target)) + "</p>" +
      '<div class="v3-week-cells">' + cells + "</div>";
  }
  function renderRaces(season) {
    var host = document.getElementById("rv-home-next-race");
    if (!host) return;
    var today = season.today;
    var races = [];
    (season.seasons || []).forEach(function (s) { (s.races || []).forEach(function (r) { races.push(r); }); });
    if (season.current && season.current.races) races = races.concat(season.current.races);
    var seen = {};
    races = races.filter(function (r) {
      if (!r.id || seen[r.id]) return false;
      seen[r.id] = true;
      return r.race_date >= today && !r.done;
    });
    races.sort(function (a, b) { return a.race_date < b.race_date ? -1 : 1; });
    var next = races.slice(0, 3);
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Races</span><a href="/v2/performance?tab=season">Season</a></div>' +
      (next.length ? next.map(function (r) {
        var days = Math.round((new Date(r.race_date) - new Date(today)) / 86400000);
        var note = r.priority === "C" ? "train through" : r.priority === "B" ? "tune-up" : "season target";
        var est = r.priority === "C" || r.status_estimate_sec == null ? "" : (" · est " + clock(r.status_estimate_sec));
        return '<button type="button" class="rv-row" data-open-race="' + esc(r.id) + '" style="width:100%;text-align:left;appearance:none;background:transparent;border:0;cursor:pointer;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:12px">' +
          "<span>" + (window.AppCommon && window.AppCommon.racePriorityBadge ? window.AppCommon.racePriorityBadge(r) : r.priority) +
          " " + esc(r.name) + " · " + esc(fmtDay(r.race_date)) + " · " + esc(note) + est + "</span><strong class=\"rv-mono\">" + days + " d</strong></button>";
      }).join("") : '<p class="rv-subtitle">No A race on the calendar yet.</p>');
    host.querySelectorAll("[data-open-race]").forEach(function (btn) {
      btn.onclick = function () {
        location.href = "/v2/performance?tab=season&race=" + encodeURIComponent(btn.getAttribute("data-open-race"));
      };
    });
  }
  function renderBasics(home) {
    var host = document.getElementById("rv-home-basics") || document.getElementById("rv-home-recent");
    if (!host) return;
    host.hidden = false;
    var b = home.daily_basics || {};
    var lunchOn = function (v) { return b.lunch_rule === v ? " is-on" : ""; };
    var feetOn = function (n) { return b.feet === n ? " is-on" : ""; };
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Daily basics</span><span class="rv-subtitle">under 10 s</span></div>' +
      '<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px">' +
      '<label class="rv-subtitle">Morning weight<input class="rv-input rv-daily-input" id="v3-db-weight" type="number" step="0.1" value="' +
      esc(b.weight_kg != null ? b.weight_kg : "") + '"></label>' +
      '<div><span class="rv-subtitle">Lunch rule</span><div class="rv-daily-toggle" data-bl-field="lunch_rule">' +
      '<button type="button" class="' + lunchOn(true) + '" data-val="true">Yes</button>' +
      '<button type="button" class="' + lunchOn(false) + '" data-val="false">No</button></div></div>' +
      '<div><span class="rv-subtitle">Steps</span><span class="rv-mono" style="font-size:18px;font-weight:700">' +
      esc(b.steps != null ? String(b.steps) : "from the watch") + "</span></div>" +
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
    if (!f.axis && !f.label) { host.hidden = true; return; }
    host.hidden = false;
    var label = (f.label || f.axis || "").replace(/_/g, " ");
    label = label ? label.charAt(0).toUpperCase() + label.slice(1) : "";
    host.innerHTML =
      '<span class="rv-label">Focus</span><strong>' + esc(label) + " " +
      esc(String(f.score != null ? Math.round(f.score) : "—")) + " / 100</strong>" +
      '<p class="rv-subtitle">' + esc(f.plan_note || "") + '</p><a href="/v2/performance?tab=status">Status ›</a>';
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
