/* Pure Season gap-to-goal chart helpers. Loaded before v3-season.js. */
(function (global) {
  "use strict";
  var MINUS = "\u2212";

  function parseIso(iso) {
    return Date.parse(String(iso).slice(0, 10) + "T00:00:00Z");
  }

  function xForDate(iso, startIso, endIso, x0, x1, todayIso, minFuture) {
    var t = parseIso(iso), t0 = parseIso(startIso), t1 = parseIso(endIso);
    if (!t0 || !t1 || t1 === t0) return x0;
    var span = t1 - t0;
    var tn = todayIso ? parseIso(todayIso) : null;
    var floor = Number(minFuture);
    if (tn && tn > t0 && tn < t1 && floor > 0 && floor < 1) {
      var futureShare = (t1 - tn) / span;
      if (futureShare < floor) {
        var pastW = (1 - floor) * (x1 - x0);
        var futW = floor * (x1 - x0);
        if (t <= tn) return x0 + ((t - t0) / (tn - t0)) * pastW;
        return x0 + pastW + ((t - tn) / (t1 - tn)) * futW;
      }
    }
    return x0 + ((t - t0) / span) * (x1 - x0);
  }

  function gapMinutes(estSec, goalSec) {
    if (estSec == null || goalSec == null) return null;
    return (Number(estSec) - Number(goalSec)) / 60;
  }

  function gapTicks(minM, maxM) {
    var lo = Math.min(minM, maxM, 0);
    var hi = Math.max(minM, maxM, 0);
    if (hi - lo < 1) { lo -= 10; hi += 10; }
    var chosen = [];
    var steps = [5, 10, 15, 20, 30, 60];
    for (var s = 0; s < steps.length; s++) {
      var step = steps[s];
      var niceLo = Math.floor(lo / step) * step;
      var niceHi = Math.ceil(hi / step) * step;
      var ticks = [];
      for (var v = niceLo; v <= niceHi; v += step) ticks.push(v);
      if (ticks.length >= 4 && ticks.length <= 6) return ticks;
      if (!chosen.length || Math.abs(ticks.length - 5) < Math.abs(chosen.length - 5)) chosen = ticks;
    }
    return chosen.length ? chosen : [0];
  }

  function formatGapMinutes(minutes) {
    if (minutes == null || !isFinite(minutes)) return "—";
    var sign = minutes < 0 ? MINUS : "+";
    var sec = Math.round(Math.abs(minutes) * 60);
    var m = Math.floor(sec / 60), s = sec % 60;
    if (m >= 60) {
      var h = Math.floor(m / 60);
      m = m % 60;
      return sign + h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
    }
    return sign + m + ":" + String(s).padStart(2, "0");
  }

  function formatGapTick(minutes) {
    if (minutes === 0) return "0";
    return minutes > 0 ? ("+" + minutes) : (MINUS + Math.abs(minutes));
  }

  function placeForecastLabels(ys, minGap, yMin, yMax) {
    minGap = minGap == null ? 6 : minGap;
    var vals = (ys || []).map(Number);
    if (!vals.length) return [];
    var order = vals.map(function (_, i) { return i; }).sort(function (a, b) { return vals[a] - vals[b]; });
    var placed = vals.slice();
    var last = null;
    order.forEach(function (i) {
      var y = placed[i];
      if (last != null && y < last + minGap) y = last + minGap;
      placed[i] = y;
      last = y;
    });
    var lastI = order[order.length - 1];
    if (yMax != null && placed[lastI] > yMax) {
      var shift = placed[lastI] - yMax;
      order.forEach(function (i) { placed[i] -= shift; });
      last = null;
      order.forEach(function (i) {
        var y = placed[i];
        if (yMin != null) y = Math.max(y, yMin);
        if (last != null && y < last + minGap) y = last + minGap;
        placed[i] = y;
        last = y;
      });
    }
    if (yMin != null && placed[order[0]] < yMin) {
      var up = yMin - placed[order[0]];
      order.forEach(function (i) { placed[i] += up; });
    }
    return placed;
  }

  function monthFirsts(startIso, endIso) {
    var t0 = parseIso(startIso), t1 = parseIso(endIso);
    var start = new Date(t0), end = new Date(t1);
    var y = start.getUTCFullYear(), m = start.getUTCMonth();
    var cur = Date.UTC(y, m, 1);
    if (cur < t0) cur = Date.UTC(y, m + 1, 1);
    var out = [];
    while (cur <= t1) {
      var d = new Date(cur);
      out.push(d.toISOString().slice(0, 10));
      cur = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1);
    }
    return out;
  }

  function carryForward(series, fromIso, toIso) {
    var map = {};
    (series || []).forEach(function (p) { if (p && p.date) map[String(p.date).slice(0, 10)] = p.value; });
    var out = [], last = null;
    var t = parseIso(fromIso), end = parseIso(toIso);
    if (!t || !end) return out;
    while (t <= end) {
      var iso = new Date(t).toISOString().slice(0, 10);
      if (map[iso] != null) last = map[iso];
      if (last != null) out.push({ date: iso, value: last });
      t += 86400000;
    }
    return out;
  }

  function stepPoints(pts) {
    var out = [];
    (pts || []).forEach(function (p, i) {
      if (i) out.push({ x: p.x, y: pts[i - 1].y });
      out.push(p);
    });
    return out;
  }

  global.SeasonGapChart = {
    xForDate: xForDate,
    gapMinutes: gapMinutes,
    gapTicks: gapTicks,
    formatGapMinutes: formatGapMinutes,
    formatGapTick: formatGapTick,
    placeForecastLabels: placeForecastLabels,
    monthFirsts: monthFirsts,
    carryForward: carryForward,
    stepPoints: stepPoints,
    MINUS: MINUS
  };
})(typeof window !== "undefined" ? window : globalThis);
