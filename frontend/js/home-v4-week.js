/* Home v4 This week strip (#2151): renders payload week_strip as given. No calculation here. */
(function () {
  "use strict";
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); };
  var DOT = { easy: "#2d8a3e", quality: "#dc2626", strength: "#7c3aed", race: "#0b1530" };
  var host = null;

  function weekHref(date) { return "/v2/training/plan?week=" + encodeURIComponent(date); }
  function session(s) {
    var race = s.color === "race", st = s.state;
    return '<button type="button" class="h4-wi' + (race ? " h4-wi--race" : "") + (s.draft || st === "draft" ? " h4-wi--draft" : st === "done" ? " h4-wi--done" : race ? "" : " h4-wi--planned") + '"' + (s.draft || st === "draft" ? ' style="border-style:dashed;background:none"' : st === "done" ? "" : race ? "" : ' style="border-color:#0F4C81"') + ' data-wk-session="' + esc(s.id) + '"' +
      (s.workout_id ? ' data-wid="' + esc(s.workout_id) + '"' : "") + (s.planned_id ? ' data-pid="' + esc(s.planned_id) + '"' : "") +
      (s.race_id ? ' data-race="' + esc(s.race_id) + '"' : "") + ' data-date="' + esc(s.date) + '"><i style="background:' + (DOT[s.color] || DOT.easy) + '"></i><span class="h4-win">' + (s.is_night ? "Night · " : "") + esc(s.label) +
      '</span><b class="h4-mono">' + (s.tss == null ? "–" : esc(s.tss)) + "</b></button>";
  }
  function recTag(r) {
    if (!r) return "";
    var t = r.blocked ? "Blocked" : "Recovery" + (r.day && r.of ? " " + r.day + "/" + r.of : "");
    return '<span class="h4-sm">' + esc(t) + "</span>";
  }
  function day(d) {
    var body = d.sessions.length ? d.sessions.map(session).join("") :
      '<span class="h4-dash">' + (d.today ? "today" : "—") + "</span>";
    return '<div class="h4-wd' + (d.today ? " h4-wd--today" : "") + '"><button type="button" class="h4-wdh" data-wk-day="' + esc(d.date) +
      '" aria-label="Open week board on ' + esc(d.dow + " " + d.day) + '">' + esc(d.dow) + " <b>" + esc(d.day) + "</b></button>" + recTag(d.recovery) + body + "</div>";
  }
  function render(w) {
    if (!host) return;
    if (!w || !w.days || !w.days.length) return;
    host.__days = w.days;
    var meta = '<b class="h4-mono">' + esc(w.done_tss == null ? "–" : w.done_tss) + '</b> <span class="h4-sm">/ ' + esc(w.target_tss == null ? "–" : w.target_tss) +
      " TSS</span>" + (w.km != null ? ' · <b class="h4-mono">' + esc(w.km.toFixed(1)) + '</b> <span class="h4-sm">km</span>' : "") +
      (w.race_apart ? ' · <span class="h4-sm">race ' + esc(w.race_apart) + " apart</span>" : "");
    host.innerHTML = '<div class="h4-hrow h4-wkh"><span class="h4-wkt"><span class="h4-lbl">This week · ' + esc(w.range_label) + '</span><span class="h4-wkm">' + meta +
      '</span></span><a class="h4-open" href="' + weekHref(w.week_start) + '">Open week ›</a></div>' +
      '<div class="h4-pbar h4-wkbar h4-bar"><i style="--w:' + esc(w.pct || 0) + '%"></i></div>' +
      '<div class="h4-wk">' + w.days.map(day).join("") + "</div>" +
      '<div class="h4-sm h4-wkkey">' + (w.key || []).map(function (k) { return '<span><i class="h4-lg" style="background:' + (DOT[k.id] || DOT.easy) + '"></i>' + esc(k.label) + "</span>"; }).join("") + "</div>";
    if (window.WeeklyTargetsCard && w.weekly_targets) {
      var wt = window.WeeklyTargetsCard.html(w.weekly_targets);
      var row = host.querySelector(".h4-hrow");
      if (wt && row) row.insertAdjacentHTML("afterend", wt);
    }
    var at = w.aerobic_tile;
    if (at) {
      var row2 = host.querySelector(".h4-hrow");
      var arrow = at.weeks > 1 ? esc(at.first_bpm) + " → " + esc(at.last_bpm) + " bpm over " + esc(at.weeks) + " weeks" : esc(at.last_bpm) + " bpm";
      var tile = '<div class="h4-sm" data-aerobic-tile>Easy HR' + (at.reference ? " at " + esc(at.reference) : "") + ": <b class=\"h4-mono\">" + arrow + "</b></div>";
      if (row2) row2.insertAdjacentHTML("afterend", tile);
    }
    var wg = w.weight_guard;
    if (wg) {
      var wrow = host.querySelector(".h4-hrow");
      var chg = wg.change_kg == null ? "" : " · " + (wg.change_kg > 0 ? "+" : "") + esc(wg.change_kg) + " kg (" + (wg.change_pct > 0 ? "+" : "") + esc(wg.change_pct) + "%) this week";
      var band = wg.status ? ' · <b data-wg-status="' + esc(wg.status) + '">' + esc(wg.status.charAt(0).toUpperCase() + wg.status.slice(1)) + "</b>" : "";
      var warn = wg.warning ? '<div class="h4-sm" data-wg-warning="' + esc(wg.warning.key) + '"><b>' + esc(wg.warning.reason) + ".</b> " + esc(wg.warning.suggest) + "</div>" : "";
      var eff = wg.race_effect ? '<div class="h4-sm" data-wg-race>−1 kg ≈ ' + esc(wg.race_effect.seconds_saved) + " s on " + esc(wg.race_effect.race_name || "your next A race") + " (rough estimate: 1% body weight ≈ 1% time)</div>" : "";
      var card = '<div class="h4-sm" data-weight-guard>Weight 7-day avg: <b class="h4-mono">' + esc(wg.avg_7d_kg) + " kg</b>" + chg + band + "</div>" + warn + eff;
      if (wrow) wrow.insertAdjacentHTML("afterend", card);
    }
    host.classList.remove("h4-slot");
    notice(w.week_start);
  }
  /* #2287: the AI refinement notice (same states as the Week board); fetched, not computed. */
  function notice(ws) {
    if (!window.RefineAI || !ws) return;
    window.RefineAI.fetchState(ws).then(function (s) {
      if (!s) return;
      var old = host.querySelector(".rf-notice"); if (old) old.remove();
      var h = window.RefineAI.noticeHtml(s);
      if (!h) return;
      var row = host.querySelector(".h4-hrow");
      if (row) row.insertAdjacentHTML("afterend", h);
      var n = host.querySelector(".rf-notice");
      if (n && !n.__bound) { n.__bound = true; window.RefineAI.bindNotice(n, s, ws, function () { notice(ws); }); }
    });
  }
  function init(el) {
    host = el;
    el.addEventListener("click", function (e) {
      var s = e.target.closest("[data-wk-session]"), d = e.target.closest("[data-wk-day]");
      if (s) {
        var wid = s.getAttribute("data-wid"), pid = s.getAttribute("data-pid"), rid = s.getAttribute("data-race");
        if (rid && !wid) { window.RaceLink.open({ raceId: rid }); }
        else if ((wid || pid) && window.V2SessionDrawer) {
          var date = s.getAttribute("data-date"), same = [];
          (host.__days || []).forEach(function (d) { if (d.date === date && d.sessions.length > 1) d.sessions.forEach(function (o) {
            if (o.id !== s.getAttribute("data-wk-session")) same.push({ label: o.label, workoutId: o.workout_id, plannedId: o.planned_id, raceId: o.race_id, date: o.date, kind: o.kind });
          }); });
          window.V2SessionDrawer.open(wid ? { workoutId: wid, raceId: rid || null, kind: rid ? "race" : undefined, sameDay: same } : { plannedId: pid, date: date, sameDay: same });
        } else { location.href = weekHref(s.getAttribute("data-date")); }
      } else if (d) { location.href = weekHref(d.getAttribute("data-wk-day")); }
    });
  }
  window.HomeV4Week = { init: init, render: render };
})();
