/* Home v4 Next goal race (#2150): renders payload next_race as given. No calculation here. */
(function () {
  "use strict";
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); };
  var COL = { A: "#0b1530", B: "#b45309", C: "#0f766e" };
  var host = null;

  function head() {
    return '<div class="h4-hrow"><span class="h4-lbl">Next goal race</span><button type="button" class="h4-link" data-race-open>Season ›</button></div>';
  }
  function ring(r) {
    var off = 327 * (1 - (r.ring_pct || 0) / 100);
    return '<div class="h4-cd"><svg viewBox="0 0 120 120" width="96" height="96" aria-hidden="true"><circle cx="60" cy="60" r="52" fill="none" stroke="#fde7d3" stroke-width="10"/>' +
      '<circle class="h4-ring" cx="60" cy="60" r="52" fill="none" stroke="#b45309" stroke-width="10" style="--off:' + off.toFixed(1) + '"/></svg>' +
      '<span class="h4-cdn"><span class="h4-big h4-tick" style="--h4n:' + esc(r.days_to_race || 0) + ';font-size:30px;color:#b45309"></span><span class="h4-sm">days</span></span></div>';
  }
  function title(r) {
    var meta = [r.date_long, r.start_time, r.distance_label ? r.distance_label + " km" : null].filter(Boolean).join(" · ");
    return '<div class="h4-rt"><span class="h4-badge" style="background:' + (COL[r.priority] || COL.A) + '">' + esc(r.priority) +
      (r.role_label ? " · " + esc(r.role_label) : "") + "</span>" + (r.note ? '<span class="h4-sm">' + esc(r.note) + "</span>" : "") +
      '<span class="h4-rn">' + esc(r.name) + '</span><span class="h4-sm">' + esc(meta) + "</span></div>";
  }
  function gap(r) {
    var b = r.gap_bar;
    if (!b || !r.goal_label) return "";
    return '<div class="h4-col"><div class="h4-hrow"><span class="h4-sm">Goal gap</span><span class="h4-mono h4-warn">' + esc(r.goal_gap_label || "") + "</span></div>" +
      '<div class="h4-gap"><div class="h4-gap-fill h4-bar" style="left:' + b.from_pct + "%;width:" + (b.to_pct - b.from_pct) + '%"></div>' +
      '<span class="h4-gp" style="left:' + b.goal_pct + '%"><b class="h4-mono">' + esc(r.goal_label) + "</b><span>goal · " + esc(r.goal_pace_label || "") + "</span></span>" +
      (r.estimate_label ? '<span class="h4-gp h4-gp2" style="left:' + b.est_pct + '%"><b class="h4-mono">' + esc(r.estimate_label) + "</b><span>est · " + esc(r.estimate_pace_label || "") + "</span></span>" : "") + "</div></div>";
  }
  function splits(r) {
    var s = r.goal_splits || [];
    if (!s.length) return "";
    var n = r.splits_note, full = n ? s.slice(0, -1) : s;
    return '<div class="h4-col"><div class="h4-hrow"><span class="h4-sm">Goal splits · every 5 km</span>' +
      (n ? '<span class="h4-sm">last ' + esc(n.km.toFixed(1)) + " km " + esc(n.label) + "</span>" : "") + '</div><div class="h4-splits">' +
      full.map(function (x) { return "<span>" + esc(x.label) + "</span>"; }).join("") + "</div></div>";
  }
  function trend(r) {
    var t = r.same_distance_trend || {}, l = t.last_race;
    if (!l || !r.estimate_label) return "";
    return '<div class="h4-hrow h4-trend"><span class="h4-sm">' + esc(r.distance_name) + ' trend</span><span><b class="h4-mono">' + esc(l.actual_label) +
      '</b> <span class="h4-sm">' + esc(l.name) + " · " + esc(l.date_label) + '</span> → <b class="h4-mono h4-warn">' + esc(r.estimate_label) + '</b> <span class="h4-sm">now</span></span></div>';
  }
  function checklist(r) {
    var c = r.checklist || [];
    if (!c.length) return "";
    return '<div class="h4-ck">' + c.map(function (x) { return "<span>" + (x.state === "done" ? "✓" : "◦") + " " + esc(x.text) + "</span>"; }).join("") + "</div>";
  }
  function season(r) {
    var stops = '<div class="h4-st"><span class="h4-sb" style="background:#1f3b8a">•</span><span class="h4-stt"><b>Today</b><br>' + esc(r.season_today) + "</span></div>" +
      (r.season_line || []).map(function (x) {
        return '<div class="h4-st"><span class="h4-sb" style="background:' + (COL[x.priority] || COL.A) + '">' + esc(x.priority) + '</span><span class="h4-stt"><b>' +
          esc(x.short_name || x.name) + "</b><br>" + esc(x.date_label) + " · " + esc(x.days_to_race) + " d</span></div>";
      }).join("");
    return '<div class="h4-season"><span class="h4-sm">Season</span><div class="h4-stops" style="--n:' + ((r.season_line || []).length + 1) + '">' + stops + "</div></div>";
  }
  function render(r) {
    if (!host) return;
    if (!r || !r.available) {
      host.innerHTML = head() + '<span class="h4-sm">No A or B race set. Add one in Season.</span>';
      return;
    }
    host.dataset.raceId = r.id;
    host.dataset.raceWid = r.workout_id || "";
    host.dataset.raceDate = r.race_date || "";
    host.innerHTML = head() + '<div class="h4-rtop">' + ring(r) + title(r) + "</div>" + gap(r) + splits(r) + trend(r) + checklist(r) + season(r);
    host.classList.remove("h4-slot");
    var t = window.HomeV4Motion;
    if (t) t.tickerFallback(host);
    goalLine();
  }
  function goalLine() {
    var h = host;
    fetch("/api/goal-ladder", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      var l = d && d.home_line;
      if (!l || !h || h.querySelector(".h4-goalline")) return;
      var hh = Math.floor(l.target_sec / 3600), mm = Math.floor((l.target_sec % 3600) / 60);
      var el = document.createElement("div");
      el.className = "h4-sm h4-goalline";
      el.textContent = "Next step: sub-" + hh + ":" + (mm < 10 ? "0" : "") + mm + (l.race_name ? " at " + l.race_name : "") + " · " + l.met + " of " + l.of + " checkpoints";
      h.appendChild(el);
    }).catch(function () {});
  }
  window.HomeV4Race = {
    init: function (el) {
      host = el;
      el.addEventListener("click", function (e) {
        if (e.target.closest("a, input")) return;
        window.RaceLink.open({ raceId: el.dataset.raceId, workoutId: el.dataset.raceWid || null, date: el.dataset.raceDate || null });
      });
    },
    render: render
  };
})();
