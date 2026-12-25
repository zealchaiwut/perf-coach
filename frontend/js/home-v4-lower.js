/* Home v4 lower cards (#2153): radar, load balance, last 8 weeks, strength anchors, season results.
   Renders payload lower_cards as given. Only turns series into SVG points; no calculation here. */
(function () {
  "use strict";
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); };
  var $ = function (id) { return document.getElementById(id); };
  var CX = 160, CY = 165, R = 108;

  function head(label, href, text) {
    return '<div class="h4-hrow"><span class="h4-lbl">' + label + '</span><a class="h4-open" href="' + href + '">' + text + "</a></div>";
  }
  function at(i, n, r) {
    var a = -Math.PI / 2 + (2 * Math.PI * i) / n;
    return [CX + r * Math.cos(a), CY + r * Math.sin(a)];
  }
  function pt(p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }
  function shape(axes, key, dashed) { // axes with no data stay off the shape
    var pts = axes.map(function (a, i) { return a[key] == null ? null : pt(at(i, axes.length, R * a[key] / 100)); }).filter(Boolean);
    if (pts.length < 2) return "";
    return dashed ? '<polygon points="' + pts.join(" ") + '" fill="none" stroke="#9aa6c2" stroke-width="1.6" stroke-dasharray="4 3"/>' :
      '<polygon class="h4-rfill" points="' + pts.join(" ") + '" fill="rgba(31,59,138,.16)" stroke="#1f3b8a" stroke-width="2.2"/>';
  }
  function radar(s) {
    var axes = s.axes || [], n = axes.length;
    if (!n) return "";
    var g = "", i;
    [0.25, 0.5, 0.75, 1].forEach(function (f) {
      g += '<polygon points="' + axes.map(function (_, k) { return pt(at(k, n, R * f)); }).join(" ") + '" fill="none" stroke="#e6ebf5"/>';
    });
    axes.forEach(function (_, k) { var p = at(k, n, R); g += '<line x1="' + CX + '" y1="' + CY + '" x2="' + p[0].toFixed(1) + '" y2="' + p[1].toFixed(1) + '" stroke="#e6ebf5"/>'; });
    g += shape(axes, "last", true) + shape(axes, "now", false);
    var dots = "", labs = "";
    for (i = 0; i < n; i++) {
      var a = axes[i], col = a.focus ? "#b45309" : (a.moved ? "#2d8a3e" : "#33405e");
      if (a.now != null) {
        var p = at(i, n, R * a.now / 100);
        dots += '<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="' + (a.focus || a.moved ? 5 : 3.5) + '" fill="' + (a.focus ? "#b45309" : a.moved ? "#2d8a3e" : "#1f3b8a") + '" stroke="#fff" stroke-width="1.5"/>';
      }
      var l = at(i, n, R + 30), name = a.label + (a.focus ? " · focus" : a.moved ? " " + a.moved : "");
      labs += '<text x="' + l[0].toFixed(1) + '" y="' + (l[1] - 2).toFixed(1) + '" text-anchor="middle" class="h4-rl" fill="' + col + '">' + esc(name) + "</text>" +
        '<text x="' + l[0].toFixed(1) + '" y="' + (l[1] + 15).toFixed(1) + '" text-anchor="middle" class="h4-rv">' + (a.now == null ? "–" : esc(a.now)) + "</text>";
    }
    return '<svg viewBox="0 0 320 330" width="100%" class="h4-radar" role="img" aria-label="Fitness signal radar">' + g + dots + labs + "</svg>";
  }
  function signal(s) {
    var f = s.focus, mv = (s.moved || []).map(function (m) { return "<b class=\"h4-up\">" + esc(m.label + " " + m.delta) + "</b>"; }).join(", ");
    var empty = !(s.axes || []).some(function (a) { return a.now != null; });
    $("signal").hidden = empty; // #2389: nothing to say yet -> one line high
    if (empty) return;
    $("signal").innerHTML = head("Fitness signal", "/v2/performance", "Status ›") + '<div class="h4-rwrap">' + radar(s) + "</div>" +
      '<div class="h4-hrow h4-leg"><span><i class="h4-sq"></i> now</span><span><i class="h4-ds"></i> last week</span>' +
      (s.no_data && s.no_data.length ? "<span>" + esc(s.no_data.join(", ")) + ": no data yet</span>" : "") + "</div>" +
      (f ? '<div class="h4-adv"><span class="h4-advt">Focus · ' + esc(f.label) + (f.score != null ? ' <span class="h4-mono h4-warn">' + esc(f.score) + "</span>" : "") +
        (mv ? ' <span class="h4-sm">· moved this week: ' + mv + "</span>" : "") + "</span>" + (f.advice ? '<span class="h4-sm h4-advs">' + esc(f.advice) + "</span>" : "") + "</div>" : "");
  }
  function line(vals, color, w, h, pad, still) { // series -> SVG points only
    if (!vals || vals.length < 2) return "";
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), span = hi - lo || 1;
    var p = vals.map(function (v, i) { return [(w * i / (vals.length - 1)).toFixed(1), (pad + (h - 2 * pad) * (1 - (v - lo) / span)).toFixed(1)]; });
    var s = p.map(function (q) { return q.join(","); }).join(" "), last = p[p.length - 1];
    return '<svg width="100%" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" preserveAspectRatio="none" aria-hidden="true" style="overflow:visible"><polygon points="0,' + h + " " + s + " " + w + "," + h +
      '" fill="' + color + '" opacity="0.08"/><polyline class="' + (still ? "" : "h4-draw") + '" points="' + s + '" fill="none" stroke="' + color + '" stroke-width="2.2" vector-effect="non-scaling-stroke"/><line x1="' +
      last[0] + '" x2="' + last[0] + '" y1="' + last[1] + '" y2="' + last[1] + '" stroke="' + color + '" stroke-width="8" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>';
  }
  function load(l) {
    var sg = l.seg, sc = l.scale || [];
    $("load").innerHTML = head("Load balance", "/v2/training/trends", "›") +
      '<div class="h4-val"><span class="h4-bigd">' + (l.ratio_label == null ? "–" : esc(l.ratio_label)) + '</span><span class="h4-sm">fatigue ÷ fitness</span></div>' +
      '<div class="h4-gauge"><i class="h4-g1" style="width:' + (sg ? sg.low : 0) + '%"></i><i class="h4-g2" style="left:' + (sg ? sg.low : 0) + "%;width:" + (sg ? sg.safe_to - sg.low : 0) + '%"></i><i class="h4-g3" style="left:' +
      (sg ? sg.safe_to : 0) + "%;width:" + (sg ? 100 - sg.safe_to : 0) + '%"></i>' + (l.marker_pct != null ? '<b class="h4-mk" style="left:' + l.marker_pct + '%"></b>' : "") + "</div>" +
      '<div class="h4-hrow h4-sm"><span>' + esc(sc[0]) + "</span><span>" + esc(sc[1]) + "</span><span>" + esc(sc[2]) + "</span></div>" +
      (l.ready ? ready(l.ready) :
        '<div class="h4-fill"><span class="h4-sm">last 8 weeks</span>' + line(l.trend, "#1f3b8a", 260, 60, 6, 1) + "</div>" +
        '<div class="h4-foot h4-fcol">' + (l.runs_label ? "<span><b>Runs, last 14 days:</b> " + esc(l.runs_label) + "</span> " : "") +
        (l.advice ? '<span class="h4-sm">' + esc(l.advice) + "</span>" : "") + "</div>");
  }
  // #2359 (board 24b part 3): inside a race's readiness window, the five checks replace the trend line and the 14-day text.
  var MARK = { ready: "✓", watch: "!", not_ready: "✕", neutral: "–" };
  function ready(r) {
    return '<a class="h4-rdy" href="' + esc(r.href) + '" aria-label="Race readiness for ' + esc(r.race_name) + '">' +
      '<span class="h4-rdy-h"><b class="h4-t13">Ready for ' + esc(r.race_name) + '?</b><span class="h4-rdy-v h4-rdy-v--' + esc(r.verdict_key) + '">' + esc(MARK[r.verdict_key] || "") + " " + esc(r.verdict) + "</span></span>" +
      '<ul class="h4-rdy-l">' + (r.checks || []).map(function (c) {
        return '<li class="h4-rdy-c h4-rdy-c--' + esc(c.status) + '"><i aria-hidden="true">' + esc(MARK[c.status] || "") + "</i><span>" + esc(c.label) + "</span></li>";
      }).join("") + "</ul>" +
      (r.next_step ? '<span class="h4-sm h4-rdy-n"><b>Next:</b> ' + esc(r.next_step) + "</span>" : "") + "</a>";
  }
  function bars(rows, rc, pct, lab) { // fixed 8-column grid: same slot width and x in both charts
    return '<div class="h4-bars">' + (pct != null ? '<i class="h4-avg" style="bottom:' + pct + '%">' + esc(lab) + "</i>" : "") + rows.map(function (b, i) {
      return '<div class="' + (b.race && rc ? "h4-rc" : b.cur ? "h4-cur" : b.empty ? "h4-stub" : "") + '" tabindex="0" style="height:' + (b.cur ? Math.max(b.pct, 6) : b.empty ? 4 : b.pct) + "%;animation-delay:" + (0.3 + i * 0.06).toFixed(2) + 's" title="' + esc(b.title) + '"></div>';
    }).join("") + '</div><div class="h4-xl">' + rows.map(function (b) { return "<span>" + esc(b.day) + "</span>"; }).join("") + '</div><div class="h4-xl">' +
      rows.map(function (b) { return "<span>" + (b.month ? esc(b.month) : "&nbsp;") + "</span>"; }).join("") + "</div>";
  }
  function trend(t) {
    $("trend").innerHTML = head("Last 8 weeks", "/v2/training/trends", "Trends ›") + '<div class="h4-two"><div class="h4-col"><div class="h4-hrow"><b class="h4-t13">Weekly TSS</b><span class="h4-mono h4-sm">' +
      esc(t.avg_label || "") + "</span></div>" + bars(t.bars || [], false, t.avg_tss_pct, t.avg_tss != null ? "avg " + t.avg_tss + " TSS" : "") + '</div><div class="h4-col"><div class="h4-hrow"><b class="h4-t13">Long-run ladder</b><span class="h4-sm"><span class="h4-racek">■</span> race</span></div>' +
      bars(t.ladder || [], true, t.avg_ladder_pct, t.avg_ladder_label) + "</div></div>" + (t.foot ? '<span class="h4-sm h4-foot2">' + esc(t.foot) + "</span>" : "");
  }
  function anchors(a) {
    var f = a.first;
    $("anchors").innerHTML = head("Strength anchors", "/v2/performance", "Status ›") + (f ? '<div class="h4-hrow"><span class="h4-col"><b class="h4-t15">' + esc(f.label) + '</b><span class="h4-sm">estimated 1-rep max</span></span><span><b class="h4-bigd h4-b26">' +
      (f.value == null ? "–" : esc(f.value)) + '</b> <span class="h4-sm">kg</span>' + (f.change ? ' <span class="h4-up">' + esc(f.change) + "</span>" : "") + "</span></div>" +
      ((f.trend || []).length >= 2 ? '<div class="h4-fill">' + line(f.trend, "#4b2a9a", 260, 56, 8) + "</div>" : "") + '<div class="h4-lifts">' + (a.others || []).map(function (o) {
        return '<div class="h4-lift"><span>' + esc(o.label) + '</span><b class="h4-mono">' + (o.value == null ? "–" : esc(o.value) + " kg") + "</b></div>";
      }).join("") + "</div>" : '<span class="h4-sm">No anchor lifts yet.</span>');
  }
  function results(r) {
    $("results").innerHTML = head("Season results", "/v2/performance?tab=season", "›") + (r.rows && r.rows.length ? '<div class="h4-lifts">' + r.rows.map(function (x) {
      return '<div class="h4-lift"' + (x.race_id ? ' data-race-result="' + esc(x.race_id) + '"' + (x.workout_id ? ' data-race-wid="' + esc(x.workout_id) + '"' : "") + ' role="button" tabindex="0"' : "") + '><span class="h4-col"><b class="h4-t13">' + esc(x.name) + '</b><span class="h4-sm">' + esc(x.meta) + '</span></span><b class="h4-mono">' + esc(x.time) + "</b></div>";
    }).join("") + "</div>" : '<span class="h4-sm">No finished races yet.</span>') + (r.next ? '<div class="h4-foot"><span class="h4-sm">Next: ' + esc(r.next) + "</span></div>" : "");
  }
  function render(d) {
    if (!d || !d.signal) return;
    signal(d.signal); load(d.load); trend(d.trend); anchors(d.anchors); results(d.results);
  }
  function bindResults() {
    var el = $("results");
    if (!el || el.__raceBound) return;
    el.__raceBound = true;
    function go(e) {
      var row = e.target.closest("[data-race-result]");
      if (!row) return;
      window.RaceLink.open({ raceId: row.getAttribute("data-race-result"), workoutId: row.getAttribute("data-race-wid") || null });
    }
    el.addEventListener("click", go);
    el.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(e); } });
  }
  window.HomeV4Lower = { render: function (d) { render(d); bindResults(); } };
})();
