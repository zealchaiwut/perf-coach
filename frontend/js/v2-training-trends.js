(function () {
  "use strict";

  var RANGES = [
    { key: "8w", label: "8 wk" },
    { key: "16w", label: "16 wk" },
    { key: "season", label: "this season" },
    { key: "1yr", label: "1 yr" },
  ];

  var esc = window.AppCommon && window.AppCommon.escapeHtml
    ? window.AppCommon.escapeHtml
    : function (s) { return String(s == null ? "" : s); };

  var state = { range: "8w" };

  function readQuery() {
    var q = new URLSearchParams(window.location.search);
    var r = (q.get("range") || "8w").toLowerCase();
    if (RANGES.some(function (x) { return x.key === r; })) state.range = r;
  }

  function writeQuery() {
    var q = new URLSearchParams();
    if (state.range !== "8w") q.set("range", state.range);
    var url = window.location.pathname + (q.toString() ? "?" + q.toString() : "");
    window.history.replaceState({}, "", url);
  }

  function fetchJSON(url) {
    return fetch(url, { credentials: "same-origin" }).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    });
  }

  function fmtShortDate(iso) {
    try {
      var d = new Date(iso + "T12:00:00");
      return d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
    } catch (e) {
      return iso;
    }
  }

  function fmtMetric(v, unit) {
    if (v == null || v === "") return "—";
    var n = Number(v);
    if (isNaN(n)) return String(v);
    var shown = unit === "spm" || unit === "ms" ? Math.round(n) : (Math.round(n * 10) / 10);
    return shown + (unit ? " " + unit : "");
  }

  function xIndex(dates, target) {
    if (!dates.length) return 0;
    if (target <= dates[0]) return 0;
    if (target >= dates[dates.length - 1]) return dates.length - 1;
    for (var i = 0; i < dates.length - 1; i++) {
      if (target >= dates[i] && target <= dates[i + 1]) {
        var span = dates[i + 1] - dates[i] || 1;
        return i + (target - dates[i]) / span;
      }
    }
    return dates.length - 1;
  }

  function niceTicks(hi) {
    var steps = [5, 10, 20, 25, 50, 100];
    var step = steps[steps.length - 1];
    for (var i = 0; i < steps.length; i++) {
      if (hi / steps[i] <= 5) { step = steps[i]; break; }
    }
    var out = [];
    for (var v = 0; v <= hi + 1e-9; v += step) out.push(v);
    if (out.length < 4 && step > 5) { /* keep as is: round values only */ }
    return { ticks: out, top: Math.ceil(hi / step) * step };
  }

  /* Charts are drawn with viewBox width == rendered width, so 1 unit = 1 screen px and 12 is 12 px at any width. */
  function fontPx() { return 12; }

  /* 3-5 round axis values spanning lo..hi. Layout only. */
  function axisTicks(lo, hi) {
    var span = hi - lo || 1;
    var mags = [1, 2, 2.5, 5, 10];
    var base = Math.pow(10, Math.floor(Math.log(span / 4) / Math.LN10));
    var step = span;
    for (var i = 0; i < mags.length * 3; i++) {
      var cand = mags[i % 5] * base * (i >= 5 ? Math.pow(10, Math.floor(i / 5)) : 1);
      if (span / cand <= 4) { step = cand; break; }
    }
    var first = Math.ceil(lo / step - 1e-9) * step, out = [];
    for (var v = first; v <= hi + 1e-9; v += step) out.push(Math.round(v * 1000) / 1000);
    return out;
  }

  /* Inner width of a chart card, measured from a real card so 1 viewBox unit = 1 screen px. */
  var innerW = 0;
  function measureInner() {
    var c = document.querySelector("#v2-trends-host .rv-card");
    if (!c) return 0;
    var cs = getComputedStyle(c);
    return Math.round(c.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight));
  }
  function cardWidth(half) {
    var w = innerW || 0;
    if (!w) { var host = document.getElementById("v2-trends-host"); w = (host ? host.clientWidth : 0) - 40 || 960; }
    if (half) {
      var mid = document.querySelector("#v2-trends-host .rv-trends-mid");
      var cols = mid ? getComputedStyle(mid).gridTemplateColumns.split(" ").length : 1;
      if (cols > 1 && !mid.classList.contains("rv-trends-mid--single")) w = Math.round((w + 40 - 16 * (cols - 1)) / cols - 40);
    }
    return Math.max(200, w);
  }

  function renderFitnessCard(fit) {
    var curves = fit.curves || [];
    var cur = fit.current || {};
    var W = cardWidth(false), top = 18, bottom = 200, left = 38;
    var plotW = W - left;
    var tsbColor = (cur.tsb != null && cur.tsb >= 0) ? "#15803d" : "#0b1530";
    var tiles =
      '<div class="rv-trends-kpis">' +
      '<div><span class="rv-subtitle" style="font-size:12px">' + esc(RvWords.term("Fitness", "CTL")) + '</span>' +
      '<span class="rv-mono rv-trends-kpi-val">' + (cur.ctl != null ? esc(cur.ctl) : RvWords.dash("No fitness value yet. It needs a few weeks of training.")) + '</span></div>' +
      '<div><span class="rv-subtitle" style="font-size:12px">' + esc(RvWords.term("Fatigue", "ATL")) + '</span>' +
      '<span class="rv-mono rv-trends-kpi-val">' + (cur.atl != null ? esc(cur.atl) : RvWords.dash("No fatigue value yet. It needs recent training.")) + "</span></div>" +
      '<div><span class="rv-subtitle" style="font-size:12px">' + esc(RvWords.term("Freshness", "TSB")) + '</span>' +
      '<span class="rv-mono rv-trends-kpi-val" style="color:' + tsbColor + '">' +
      (cur.tsb != null ? (cur.tsb > 0 ? "+" : "") + cur.tsb : RvWords.dash("No freshness value yet.")) + "</span></div></div>";

    if (!curves.length) {
      return '<section class="rv-card rv-stack" data-trends-fitness>' +
        '<div class="rv-row" style="align-items:flex-start;flex-wrap:wrap"><div>' +
        '<span class="rv-label">Fitness and freshness</span>' +
        '<p class="rv-subtitle">' + esc(fit.subtitle || "") + "</p></div>" + tiles + "</div>" +
        '<p class="rv-subtitle">No load data in this range yet.</p></section>';
    }

    var vals = curves.map(function (c) { return Math.max(c.ctl || 0, c.atl || 0); });
    var lo = 0;
    var hi = Math.max.apply(null, vals.concat([10]));
    (fit.planned_ctl || []).forEach(function (p) { hi = Math.max(hi, p.ctl_end || 0); });
    var nt = niceTicks(hi * 1.05);
    hi = nt.top;
    var Y = function (v) { return Math.round((top + (hi - v) / (hi - lo) * (bottom - top)) * 10) / 10; };
    var n = curves.length;
    var X = function (i) { return Math.round(left + (i / Math.max(n - 1, 1)) * plotW * 10) / 10; };
    var dates = curves.map(function (c) { return new Date(c.date + "T12:00:00").getTime(); });
    var parts = [];
    parts.push('<line x1="' + left + '" y1="' + bottom + '" x2="' + W + '" y2="' + bottom + '" stroke="#e3e9f5"/>');
    nt.ticks.forEach(function (t) {
      if (t === 0) return;
      parts.push('<line x1="' + left + '" y1="' + Y(t) + '" x2="' + W + '" y2="' + Y(t) + '" stroke="#eef1f7" stroke-dasharray="4 5"/>');
      parts.push('<text x="2" y="' + (Y(t) + 4) + '" font-size="12" fill="#56627f" font-family="JetBrains Mono, monospace">' + esc(t) + "</text>");
    });
    var hasTaper = false;

    (fit.phase_spans || []).forEach(function (sp) {
      var i0 = xIndex(dates, new Date(sp.start + "T12:00:00").getTime());
      var i1 = xIndex(dates, new Date(sp.end + "T12:00:00").getTime());
      var x0 = X(i0);
      var x1 = X(i1);
      if (sp.phase === "taper") hasTaper = true;
      var fill = sp.phase === "race_week" ? "#fff1f2" : "#fbffe0";
      var labelColor = sp.phase === "race_week" ? "#9f1239" : "#6b4408";
      parts.push('<rect data-phase="' + esc(sp.phase) + '" x="' + x0 + '" y="' + top + '" width="' + Math.max(x1 - x0, 2) + '" height="' + (bottom - top) + '" fill="' + fill + '"/>');
      parts.push('<text x="' + (x0 + 6) + '" y="' + (top + 14) + '" font-size="12" fill="' + labelColor + '" font-weight="700">' + esc(sp.label) + "</text>");
    });

    var atlPts = curves.map(function (c, i) { return X(i) + "," + Y(c.atl || 0); }).join(" ");
    var ctlPts = curves.map(function (c, i) { return X(i) + "," + Y(c.ctl || 0); }).join(" ");
    parts.push('<polyline points="' + atlPts + '" fill="none" stroke="#b45309" stroke-width="2.5" stroke-linejoin="round" stroke-dasharray="6 4" data-series="atl"/>');
    parts.push('<polyline points="' + ctlPts + '" fill="none" stroke="#1f3b8a" stroke-width="3.5" stroke-linejoin="round" data-series="ctl"/>');
    var planned = fit.planned_ctl || [];
    if (planned.length) {
      var pPts = planned.map(function (p) {
        var i = xIndex(dates, new Date(p.week_start + "T12:00:00").getTime());
        return X(i) + "," + Y(p.ctl_end || 0);
      }).join(" ");
      parts.push('<polyline points="' + pPts + '" fill="none" stroke="#8792a8" stroke-width="2" stroke-dasharray="4 5" data-series="planned-ctl"/>');
    }
    var last = curves[curves.length - 1];
    parts.push('<circle cx="' + X(n - 1) + '" cy="' + Y(last.ctl || 0) + '" r="5" fill="#1f3b8a"/>');
    var lastLabelX = -1e9;
    (fit.races || []).forEach(function (r) {
      var t = new Date(r.date + "T12:00:00").getTime();
      if (t < dates[0] || t > dates[n - 1]) return;
      var rx = X(xIndex(dates, t));
      parts.push('<line data-race-marker x1="' + rx + '" y1="' + top + '" x2="' + rx + '" y2="' + bottom + '" stroke="#9f1239" stroke-width="1.5" stroke-dasharray="2 3"/>');
      var anchor = rx > W - 90 ? "end" : "start";
      var tx = anchor === "end" ? rx - 4 : rx + 4;
      if (Math.abs(rx - lastLabelX) > 110) {
        parts.push('<text x="' + tx + '" y="' + (bottom - 6) + '" font-size="12" fill="#9f1239" font-weight="700" text-anchor="' + anchor + '">' + esc(r.name) + "</text>");
        lastLabelX = rx;
      }
    });
    parts.push('<text x="' + left + '" y="216" font-size="12" fill="#56627f">' + esc(fmtShortDate(curves[0].date)) + "</text>");
    parts.push('<text x="' + (left + plotW / 2) + '" y="216" font-size="12" fill="#56627f" text-anchor="middle">' +
      esc(fmtShortDate(curves[Math.floor(n / 2)].date)) + "</text>");
    parts.push('<text x="' + W + '" y="216" font-size="12" fill="#56627f" text-anchor="end">' + esc(fmtShortDate(curves[n - 1].date)) + "</text>");

    var aria = "CTL and ATL from " + curves[0].date + " to " + curves[n - 1].date + ". CTL " + curves[0].ctl + " to " + last.ctl + ", ATL " + curves[0].atl + " to " + last.atl + ".";
    var svg = '<svg viewBox="0 0 ' + W + ' 220" class="rv-trends-svg" role="img" aria-label="' + esc(aria) + '" data-fitness-chart>' + parts.join("") + "</svg>";
    var keys =
      '<div class="rv-trends-keys">' +
      '<span class="rv-trends-key"><span class="rv-trends-swatch rv-trends-swatch--ctl"></span>Fitness</span>' +
      (planned.length ? '<span class="rv-trends-key"><span class="rv-trends-swatch rv-trends-swatch--planned"></span>Planned fitness</span>' : "") +
      '<span class="rv-trends-key"><span class="rv-trends-swatch rv-trends-swatch--atl"></span>Fatigue</span>' +
      (hasTaper ? '<span class="rv-trends-key"><span class="rv-trends-swatch rv-trends-swatch--taper"></span>Taper window</span>' : "") +
      ((fit.races || []).length ? '<span class="rv-trends-key"><span class="rv-trends-swatch rv-trends-swatch--race"></span>Race</span>' : "") +
      "</div>";

    return '<section class="rv-card rv-stack" data-trends-fitness>' +
      '<div class="rv-row" style="align-items:flex-start;flex-wrap:wrap;gap:16px">' +
      '<div style="flex:1;min-width:200px"><span class="rv-label">Fitness and freshness</span>' +
      '<p class="rv-subtitle">' + esc(fit.subtitle || "") + "</p></div>" + tiles + "</div>" +
      svg + keys + "</section>";
  }

  function renderWeeklyLoad(wl, dc) {
    var weeks = wl.weeks || [];
    var avg = wl.block_average || {};
    if (!weeks.length) {
      return '<section class="rv-card rv-stack" data-trends-load><span class="rv-label">Weekly load</span>' +
        '<p class="rv-subtitle">No weeks in range.</p></section>';
    }
    var W = cardWidth(!(dc && !((dc.points || []).length)) ), bottom = 140, top = 16;
    var maxT = Math.max.apply(null, weeks.map(function (w) {
      return Math.max(w.tss_total || 0, w.outline_tss || 0, w.target_tss || 0, 1);
    }));
    maxT *= 1.12;
    var barW = Math.min(72, Math.floor((W - 20) / Math.max(weeks.length, 1)) - 4);
    var gap = (W - 20 - barW * weeks.length) / Math.max(weeks.length - 1, 1);
    var parts = [];
    parts.push('<line x1="0" y1="' + bottom + '" x2="' + W + '" y2="' + bottom + '" stroke="#e3e9f5"/>');
    var x = 10;
    weeks.forEach(function (w) {
      var h = (w.tss_total || 0) / maxT * (bottom - top);
      var y = bottom - h;
      var fill = w.planned_down_week ? "#9cb7ea" : "#1f3b8a";
      var hasKm = w.distance_km != null;
      if (w.is_current_week) {
        parts.push('<rect x="' + x + '" y="' + y + '" width="' + barW + '" height="' + Math.max(h, 2) + '" rx="4" fill="' + fill + '"/>');
        var oh = (w.outline_tss || w.target_tss || w.tss_total) / maxT * (bottom - top);
        var oy = bottom - oh;
        parts.push('<rect x="' + x + '" y="' + oy + '" width="' + barW + '" height="' + Math.max(oh, 4) + '" rx="4" fill="#ffffff" stroke="#1f3b8a" stroke-width="2" stroke-dasharray="5 4" data-current-week/>');
      } else {
        parts.push('<rect x="' + x + '" y="' + y + '" width="' + barW + '" height="' + Math.max(h, 2) + '" rx="4" fill="' + fill + '"' +
          (w.planned_down_week ? ' data-down-week="1"' : "") + "/>");
      }
      parts.push('<text x="' + (x + barW / 2) + '" y="' + (y - 4) + '" font-size="12" fill="#0b1530" text-anchor="middle" font-family="JetBrains Mono, monospace">' +
        esc(Math.round(w.tss_total || 0)) + "</text>");
      if (hasKm) {
        parts.push('<text x="' + (x + barW / 2) + '" y="' + (bottom + 16) + '" font-size="12" fill="#56627f" text-anchor="middle">' +
          esc(Math.round(w.distance_km) + " km") + "</text>");
      }
      if (w.target_tss) {
        var ty = bottom - (w.target_tss / maxT * (bottom - top));
        parts.push('<line x1="' + x + '" y1="' + ty + '" x2="' + (x + barW) + '" y2="' + ty + '" stroke="#0b1530" stroke-width="1.4"/>');
      }
      x += barW + gap;
    });
    var labelEvery = Math.max(1, Math.ceil(70 / (barW + gap)));
    weeks.forEach(function (w, i) {
      if (i % labelEvery !== 0) return;
      var lx = 10 + i * (barW + gap);
      parts.push('<text x="' + lx + '" y="' + (bottom + 32) + '" font-size="12" fill="#56627f">' + esc(fmtShortDate(w.week_start)) + "</text>");
    });
    var svg = '<svg viewBox="0 0 ' + W + ' 180" class="rv-trends-svg" role="img" aria-label="' + esc("Weekly TSS, " + weeks.length + " weeks, from " + Math.round(weeks[0].tss_total || 0) + " to " + Math.round(weeks[weeks.length - 1].tss_total || 0) + ".") + '" data-weekly-load-chart>' + parts.join("") + "</svg>";
    var foot =
      '<div class="rv-row rv-trends-load-foot"><span class="rv-subtitle">Average across the block</span>' +
      '<span class="rv-mono" style="font-size:15px;font-weight:600">' + esc(Math.round(avg.tss_total || 0)) + " TSS · " +
      esc(avg.distance_km != null ? avg.distance_km : 0) + " km · " + esc(RvWords.duration((avg.hours != null ? Number(avg.hours) : 0) * 60)) + "</span></div>";
    return '<section class="rv-card rv-stack" data-trends-load><div><span class="rv-label">Weekly load</span>' +
      '<p class="rv-subtitle">TSS per week · tick marks the plan target' +
      (weeks.some(function (w) { return w.planned_down_week; }) ? " · lighter bars are planned down weeks" : "") + '</p></div>' +
      svg + foot + (dc && !((dc.points || []).length)
        ? '<p class="rv-subtitle" data-trends-decoupling-note style="margin:0">Decoupling: no long runs of 15 km or 90 min with a value in this range.</p>' : "") + "</section>";
  }

  /* Fills its card at any width; non-scaling-stroke keeps the line thickness even. */
  function miniSparkline(vals, stroke, fmt) {
    if (!vals || vals.length < 2) return "";
    var W = 100, H = 40;
    var min = Math.min.apply(null, vals);
    var max = Math.max.apply(null, vals);
    var span = max - min || 1;
    var pts = vals.map(function (v, i) {
      var x = Math.round(i / (vals.length - 1) * W * 10) / 10;
      var y = Math.round(((H - 6) - (v - min) / span * (H - 12)) * 10) / 10;
      return x + "," + y;
    }).join(" ");
    var f = fmt || String;
    var first = f(vals[0]), last = f(vals[vals.length - 1]);
    return '<svg viewBox="0 0 ' + W + " " + H + '" class="rv-trends-spark-mini" preserveAspectRatio="none" role="img" aria-label="' +
      esc("Trend from " + first + " to " + last) + '">' +
      '<polyline points="' + pts + '" fill="none" stroke="' + stroke + '" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>' +
      '<div class="rv-row rv-subtitle"><span data-spark-first>' + esc(first) + '</span><span data-spark-last>' + esc(last) + "</span></div>";
  }

  function deltaChip(d, tone) {
    if (!d) return "";
    var cls = (tone === "good") ? "rv-chip rv-chip--done" : (tone === "worse" ? "rv-chip rv-chip--race" : "rv-chip");
    return '<span class="' + cls + '">' + esc(d) + "</span>";
  }

  function renderDecoupling(dc) {
    var pts = (dc && dc.points) || [];
    var W = cardWidth(true), bottom = 150, top = 10;
    if (!pts.length) {
      return '<section class="rv-card rv-stack" data-trends-decoupling><span class="rv-label">Decoupling per long run</span>' +
        '<p class="rv-subtitle">No long runs of 15 km or 90 min with a decoupling value in this range.</p></section>';
    }
    var maxP = Math.max.apply(null, pts.map(function (p) { return p.decoupling_percent; }).concat([12]));
    maxP *= 1.1;
    var X = function (i) { return Math.round(20 + (i / Math.max(pts.length - 1, 1)) * (W - 40) * 10) / 10; };
    var Y = function (p) { return Math.round(top + (maxP - p) / maxP * (bottom - top) * 10) / 10; };
    var parts = ['<line x1="0" y1="' + bottom + '" x2="' + W + '" y2="' + bottom + '" stroke="#e3e9f5"/>'];
    if (dc.reference_pct != null) {
      var ry = Y(dc.reference_pct);
      parts.push('<line x1="0" y1="' + ry + '" x2="' + W + '" y2="' + ry + '" stroke="#15803d" stroke-width="1.5" stroke-dasharray="5 5"/>');
      parts.push('<text x="' + (W - 4) + '" y="' + (ry - 4) + '" font-size="12" fill="#15803d" text-anchor="end" font-weight="700">' +
        esc(dc.reference_pct) + '% · well-fuelled, well-paced</text>');
    }
    if (dc.median_last_4_pct != null) {
      var my = Y(dc.median_last_4_pct);
      parts.push('<line x1="' + (W * 0.65) + '" y1="' + my + '" x2="' + W + '" y2="' + my + '" stroke="#0b1530" stroke-width="2"/>');
      parts.push('<text x="' + (W - 4) + '" y="' + (my - 4) + '" font-size="12" fill="#0b1530" text-anchor="end" font-weight="700">median of last 4 · ' +
        esc(dc.median_last_4_pct) + '%</text>');
    }
    pts.forEach(function (p, i) {
      var hot = dc.median_last_4_pct != null && p.decoupling_percent >= 2 * dc.median_last_4_pct;
      parts.push('<circle cx="' + X(i) + '" cy="' + Y(p.decoupling_percent) + '" r="7" fill="' + (hot ? "#b45309" : "#1f3b8a") + '"/>');
    });
    var svg = '<svg viewBox="0 0 ' + W + ' 170" class="rv-trends-svg" role="img" aria-label="' + esc("Decoupling per long run: " + pts.length + " runs, from " + pts[0].decoupling_percent + "% to " + pts[pts.length - 1].decoupling_percent + "%.") + '" data-decoupling-chart>' + parts.join("") + "</svg>";
    var note = dc.note ? '<p class="rv-subtitle" style="margin:0;line-height:1.5">' + esc(dc.note) + "</p>" : "";
    return '<section class="rv-card rv-stack" data-trends-decoupling><div><span class="rv-label">Decoupling per long run</span>' +
      '<p class="rv-subtitle">Lower is better · this is what the durability score reads</p></div>' + svg + note + "</section>";
  }

  /* SVG line chart: series = [{name,color,pts:[{x:iso,y:number,outlier?,note?}]}]. Layout only; values and
     outlier flags come from the API. Outliers are left out of the line and the scale and drawn hollow on the plot edge. */
  function aeChart(series, attr, aria, fmtY) {
    var W = cardWidth(false), H = 160, padL = 44, padR = 10, padT = 12, padB = 26;
    var all = [];
    series.forEach(function (s) { s.pts.forEach(function (p) { if (!p.outlier) all.push(p); }); });
    if (!all.length) return "";
    var xs = all.map(function (p) { return new Date(p.x).getTime(); });
    var ys = all.map(function (p) { return p.y; });
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs);
    var y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    if (y1 === y0) { y0 -= 1; y1 += 1; }
    var ticks = axisTicks(y0, y1);
    if (ticks.length) { y0 = Math.min(y0, ticks[0]); y1 = Math.max(y1, ticks[ticks.length - 1]); }
    function X(t) { return padL + (x1 === x0 ? (W - padL - padR) / 2 : (t - x0) / (x1 - x0) * (W - padL - padR)); }
    function Y(v) { return padT + (y1 - v) / (y1 - y0) * (H - padT - padB); }
    var parts = [];
    ticks.forEach(function (t) {
      parts.push('<line x1="' + padL + '" y1="' + Y(t).toFixed(1) + '" x2="' + (W - padR) + '" y2="' + Y(t).toFixed(1) + '" stroke="#eef1f7"/>');
      parts.push('<text x="' + (padL - 6) + '" y="' + (Y(t) + 4).toFixed(1) + '" font-size="12" text-anchor="end" fill="#5b6785">' + esc(Math.round(t * 100) / 100) + "</text>");
    });
    parts.push('<text x="' + padL + '" y="' + (H - 6) + '" font-size="12" fill="#5b6785">' + esc(fmtShortDate(new Date(x0).toISOString().slice(0, 10))) + "</text>");
    parts.push('<text x="' + (W - padR) + '" y="' + (H - 6) + '" font-size="12" text-anchor="end" fill="#5b6785">' + esc(fmtShortDate(new Date(x1).toISOString().slice(0, 10))) + "</text>");
    series.forEach(function (s) {
      var good = s.pts.filter(function (p) { return !p.outlier; });
      if (good.length) {
        var pts = good.map(function (p) { return X(new Date(p.x).getTime()).toFixed(1) + "," + Y(p.y).toFixed(1); });
        parts.push('<polyline data-ae-line="' + esc(s.name) + '" points="' + pts.join(" ") + '" fill="none" stroke="' + s.color + '" stroke-width="2.5" stroke-linejoin="round"/>');
      }
      s.pts.forEach(function (p) {
        var t = new Date(p.x).getTime();
        var cx = Math.min(Math.max(X(t), padL), W - padR).toFixed(1);
        if (p.outlier) {
          var cy = (p.y > y1 ? padT : H - padB).toFixed(1);
          parts.push('<circle data-ae-outlier cx="' + cx + '" cy="' + cy + '" r="4" fill="#fff" stroke="' + s.color + '" stroke-width="2"><title>' +
            esc(s.name + " · " + fmtShortDate(p.x) + " · " + fmtY(p.y) + " · " + (p.note || "outside the usual range")) + "</title></circle>");
          return;
        }
        parts.push('<circle cx="' + cx + '" cy="' + Y(p.y).toFixed(1) + '" r="3" fill="' + s.color + '"><title>' +
          esc(s.name + " · " + fmtShortDate(p.x) + " · " + fmtY(p.y)) + "</title></circle>");
      });
    });
    var yr = fmtY(Math.min.apply(null, ys)) + " to " + fmtY(Math.max.apply(null, ys));
    var label = aria + ": " + all.length + " weekly points from " + fmtShortDate(new Date(x0).toISOString().slice(0, 10)) +
      " to " + fmtShortDate(new Date(x1).toISOString().slice(0, 10)) + ", " + yr + ".";
    return '<svg viewBox="0 0 ' + W + " " + H + '" class="rv-trends-svg" role="img" aria-label="' + esc(label) + '" ' + attr + ">" + parts.join("") + "</svg>";
  }

  function aeOutlierNotes(series) {
    var notes = [];
    series.forEach(function (s) { s.pts.forEach(function (p) { if (p.outlier && p.note) notes.push(fmtShortDate(p.x) + " (" + s.name + "): " + p.note); }); });
    return notes.length ? '<p class="rv-subtitle" data-ae-outlier-note>Hollow point: ' + esc(notes.join(" · ")) + "</p>" : "";
  }

  function aeKeys(series) {
    return '<div class="rv-subtitle" style="display:flex;gap:14px">' + series.filter(function (s) { return s.pts.length; }).map(function (s) {
      return '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:' + s.color + ';margin-right:4px"></i>' + esc(s.name) + "</span>";
    }).join("") + "</div>";
  }

  function renderAerobicEfficiency(ae) {
    ae = ae || {};
    var env = [["treadmill", "#0b1530"], ["outdoor", "#0F4C81"]];
    var any = env.some(function (s) { return (ae[s[0]] || []).length; });
    if (!any) return "";
    var ref = ae.reference || {};
    var refTxt = ref.power_w ? Math.round(ref.power_w) + " W" : (ref.pace_s_per_km ? Math.floor(ref.pace_s_per_km / 60) + ":" + ("0" + Math.round(ref.pace_s_per_km % 60)).slice(-2) + "/km" : "");
    function mk(field) {
      return env.map(function (s) {
        return { name: s[0], color: s[1], pts: (ae[s[0]] || []).filter(function (p) { return p[field] != null; }).map(function (p) { return { x: p.week_start, y: p[field], outlier: field === "efficiency_factor" && !!p.ef_outlier, note: p.ef_note }; }) };
      });
    }
    var hr = mk("hr_at_reference"), ef = mk("efficiency_factor");
    var drift = (ae.long_run_drift || []).map(function (p) { return { x: p.date, y: p.decoupling_percent }; });
    var driftSeries = [{ name: "long runs", color: "#0F4C81", pts: drift }];
    var hrChart = aeChart(hr, "data-ae-hr-chart", "Heart rate at reference by week", function (v) { return Math.round(v) + " bpm"; });
    var efChart = aeChart(ef, "data-ae-ef-chart", "Efficiency factor by week", function (v) { return (Math.round(v * 100) / 100) + ""; });
    var driftChart = aeChart(driftSeries, "data-ae-drift-chart", "Long-run drift", function (v) { return (Math.round(v * 10) / 10) + "%"; });
    return '<section class="rv-card rv-stack" data-trends-aerobic-efficiency><div><span class="rv-label">Aerobic efficiency</span>' +
      '<p class="rv-subtitle">HR at ' + esc(refTxt || "your easy reference") + ' and efficiency factor, weekly median · lower HR is better</p></div>' +
      (hrChart ? '<span class="rv-label">HR at reference</span>' + hrChart : "") +
      (efChart ? '<span class="rv-label">Efficiency factor</span>' + efChart + aeOutlierNotes(ef) : "") +
      aeKeys(hr) +
      (driftChart ? '<span class="rv-label">Long-run drift</span>' + driftChart + '<p class="rv-subtitle">Second half vs first half · lower is better</p>' : "") +
      "</section>";
  }

  function renderFormTiles(ft) {
    var tiles = (ft && ft.tiles) || [];
    if (!tiles.length) {
      return '<section class="rv-card rv-stack"><span class="rv-label">Stryd form metrics</span><p class="rv-subtitle">No easy runs with form data.</p></section>';
    }
    var cells = tiles.map(function (t) {
      var stroke = t.economy_focus ? "#b45309" : "#1f3b8a";
      var vals = (t.sparkline || []).map(function (p) { return p.value; });
      var suffix = (t.value_suffix || "").replace(/^\s*/, "");
      var val = t.value != null ? fmtMetric(t.value, suffix) : "—";
      var why = t.economy_focus ? '<span class="rv-subtitle">worse than 28 days ago</span>' : "";
      return '<div class="rv-trends-form-tile' + (t.economy_focus ? " rv-trends-form-tile--economy" : "") + '">' +
        '<div class="rv-row"><span style="font-size:14px;font-weight:600">' + esc(t.label) + "</span>" + deltaChip(t.delta_28d, t.delta_tone) + "</div>" +
        '<span class="rv-mono" style="font-size:22px;font-weight:600">' + esc(val) + "</span>" + why +
        '<div style="width:100%">' + miniSparkline(vals, stroke, function (v) { return fmtMetric(v, suffix); }) + "</div></div>";
    }).join("");
    return '<section class="rv-card rv-stack" data-trends-form><div class="rv-row" style="align-items:flex-start">' +
      '<div><span class="rv-label">Stryd form metrics</span><p class="rv-subtitle">Easy runs only · 28-day change</p></div></div>' +
      '<div class="rv-trends-form-grid">' + cells + "</div></section>";
  }

  function renderZoneMix(zm) {
    var months = (zm && zm.months) || [];
    if (!months.length) {
      return '<section class="rv-card rv-stack" data-trends-zones><span class="rv-label">Time in zone by month</span>' +
        '<p class="rv-subtitle">Connect Stryd for power-zone minutes.</p></section>';
    }
    var colors = ["#dbeafe", "#6d93e8", "#1f3b8a", "#b45309", "#7a1a1a"];
    var barPx = Math.max(200, cardWidth(false) - 240);
    var rows = months.map(function (m) {
      var segs = (m.zone_pct || []).map(function (pct, i) {
        return '<span style="width:' + esc(pct) + '%;background:' + colors[i] + ';color:' + (i >= 2 ? '#fff' : '#0b1530') + '" title="Z' + (i + 1) + ' ' + Math.round(Number(pct) || 0) + '%">' +
          (Number(pct) / 100 * barPx >= 30 ? Math.round(Number(pct)) + "%" : "") + "</span>";
      }).join("");
      var total = (m.partial ? esc(RvWords.duration(Number(m.total_hours) * 60) || m.total_hours) + " so far" : esc(RvWords.duration(Number(m.total_hours) * 60) || m.total_hours) + " total");
      return '<div class="rv-trends-zone-row"><span style="font-size:14px;font-weight:600">' + esc(m.label) + '</span>' +
        '<div class="rv-trends-zone-bar">' + segs + "</div>" +
        '<span class="rv-mono rv-subtitle" style="text-align:right">' + total + "</span></div>";
    }).join("");
    var keys = colors.map(function (c, i) {
      return '<span class="rv-trends-key"><span style="width:11px;height:11px;border-radius:3px;background:' + c + '"></span>Z' + (i + 1) + "</span>";
    }).join("");
    return '<section class="rv-card rv-stack" data-trends-zones><div class="rv-row"><span class="rv-label">Time in zone by month</span>' +
      '<div class="rv-trends-keys">' + keys + '</div></div><div class="rv-stack" style="gap:12px">' + rows + '</div></section>';
  }

  function renderRangeButtons() {
    var host = document.getElementById("v2-trends-range-btns");
    if (!host) return;
    host.innerHTML = RANGES.map(function (r) {
      var on = r.key === state.range ? " is-active" : "";
      return '<button type="button" class="rv-segmented__item' + on + '" data-range="' + esc(r.key) + '">' + esc(r.label) + "</button>";
    }).join("");
    host.querySelectorAll("[data-range]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.range = btn.getAttribute("data-range");
        writeQuery();
        renderRangeButtons();
        load();
      });
    });
  }

  function render(host, data) {
    if (!innerW) { host.innerHTML = '<section class="rv-card"></section>'; innerW = measureInner(); }
    host.innerHTML =
      renderFitnessCard(data.fitness || {}) +
      '<div class="rv-trends-mid' + (((data.decoupling || {}).points || []).length ? '' : ' rv-trends-mid--single') + '">' + renderWeeklyLoad(data.weekly_load || {}, data.decoupling || {}) +
        (((data.decoupling || {}).points || []).length ? renderDecoupling(data.decoupling || {}) : "") + "</div>" +
      renderAerobicEfficiency(data.aerobic_efficiency) +
      renderFormTiles(data.form_tiles || {}) +
      renderZoneMix(data.zone_mix || {});
  }

  var lastData = null;
  function load() {
    var host = document.getElementById("v2-trends-host");
    if (!host) return;
    host.innerHTML =
      '<section class="rv-card rv-stack"><span class="rv-label">Fitness and freshness</span><p class="rv-subtitle rv-skel"> </p><div style="height:160px;background:#eef2fb;border-radius:10px"></div></section>' +
      '<div class="rv-trends-mid"><section class="rv-card rv-stack"><span class="rv-label">Weekly load</span><div style="height:120px;background:#eef2fb;border-radius:10px"></div></section>' +
      '<section class="rv-card rv-stack"><span class="rv-label">Decoupling</span><div style="height:120px;background:#eef2fb;border-radius:10px"></div></section></div>';
    var fail = setTimeout(function () {
      if (/Loading/.test(host.textContent || "")) {
        host.innerHTML = '<p class="rv-section-state" role="alert">Could not load trends. <button type="button" class="rv-btn" id="v3-trends-retry">Retry</button></p>';
        var b = document.getElementById("v3-trends-retry");
        if (b) b.onclick = load;
      }
    }, 8000);
    fetchJSON("/api/trends?range=" + encodeURIComponent(state.range))
      .then(function (data) { clearTimeout(fail); lastData = data; lastW = host.clientWidth; render(host, data); })
      .catch(function () {
        clearTimeout(fail);
        host.innerHTML = '<p class="rv-section-state" role="alert">Could not load trends. <button type="button" class="rv-btn" id="v3-trends-retry">Retry</button></p>';
        var b = document.getElementById("v3-trends-retry");
        if (b) b.onclick = load;
      });
  }

  readQuery();
  renderRangeButtons();
  load();
  var lastW = 0, rt = null;
  window.addEventListener("resize", function () {
    clearTimeout(rt);
    rt = setTimeout(function () {
      var h = document.getElementById("v2-trends-host");
      var w = h ? h.clientWidth : 0;
      if (w && w !== lastW && lastData) { lastW = w; innerW = 0; render(h, lastData); }
    }, 150);
  });
})();