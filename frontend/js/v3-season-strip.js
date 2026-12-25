/* #2279 The Season load chart as a shared component: Performance > Season and the Week board strip both call
   V3SeasonStrip.render(weeks, {today, current_week, openWeek}). Layout only; every number comes from the payload. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  function fmtDay(iso) {
    if (!iso) return "";
    var p = String(iso).slice(0, 10).split("-");
    if (p.length < 3) return String(iso);
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return parseInt(p[2], 10) + " " + months[parseInt(p[1], 10) - 1];
  }
  function renderPlanChart(weeks, o) {
    o = o || {};
    if (!weeks.length) return '<p class="rv-subtitle">Apply a plan to see weekly targets.</p>';
    var today = String((o.today || "")).slice(0, 10);
    var cw = o.current_week || null;
    var openWeek = o.openWeek ? String(o.openWeek).slice(0, 10) : "";
    var past = [], future = [], current = null;
    weeks.forEach(function (w) {
      var ws = String(w.week_start || "").slice(0, 10);
      var we = String(w.week_end || "").slice(0, 10);
      if (openWeek) {
        if (ws < openWeek) past.push(w);
        else if (ws > openWeek) future.push(w);
        else current = w;
      } else if (today && we && we < today) past.push(w);
      else if (today && ws && ws > today) future.push(w);
      else current = w;
    });
    var zoneGap = 6, thisMul = current ? (o.narrow ? 6 : 3.2) : 0;
    var narrow = !!o.narrow;
    var plotL = 56, plotR = 1410, base = 570, axisTop = 70;
    var slotPx = 0;
    if (narrow) {
      /* #2384 phones: draw for the real width, 1 unit = 1 screen px, about 6 weeks in view, the rest scrolls. */
      var vw = Math.max(280, o.px || 340);
      slotPx = Math.max(44, Math.floor((vw - plotL - 8) / 8.5));
      plotR = plotL + slotPx * (past.length + thisMul + future.length) + zoneGap * 2;
    }
    var slots = past.length + thisMul + future.length;
    if (slots < 1) slots = 1;
    var zones = (past.length ? 1 : 0) + (current ? 1 : 0) + (future.length ? 1 : 0);
    var gaps = Math.max(0, zones - 1) * zoneGap;
    var slotW = (plotR - plotL - gaps) / slots;
    var cursor = plotL;
    var pastX = 0, pastW = 0, thisX = 0, thisW = 0, futX = 0, futW = 0;
    if (past.length) {
      pastX = cursor;
      pastW = past.length * slotW;
      cursor += pastW + ((current || future.length) ? zoneGap : 0);
    }
    if (current) {
      thisX = cursor;
      thisW = thisMul * slotW;
      cursor += thisW + (future.length ? zoneGap : 0);
    }
    if (future.length) {
      futX = cursor;
      futW = future.length * slotW;
    }
    var visible = 2 + 3.2 + 4;
    var chartW = o.fit ? 100 : (slots > visible ? (slots / visible * 100) : 100);
    var vbW = narrow ? Math.round(plotR + 16) : 1440;
    var vbH = 660;

    function n(v) { var x = Number(v); return isFinite(x) ? x : 0; }
    function yTss(v) {
      var c = Math.max(0, Math.min(500, n(v)));
      return base - (c / 500) * (base - axisTop);
    }
    function hTss(v) { return Math.max(0, base - yTss(v)); }
    function barGeom(i, origin) {
      var bw = Math.max(16, slotW * 0.58);
      var inner = Math.max(12, bw - 8);
      var sx = origin + i * slotW;
      var bx = sx + (slotW - bw) / 2;
      return { bw: bw, inner: inner, bx: bx, ix: bx + (bw - inner) / 2, cx: sx + slotW / 2 };
    }
    function weekTitle(w) {
      var planned = Math.round(n(w.training_tss) + n(w.race_tss));
      var done = w.done_tss == null ? 0 : Math.round(n(w.done_tss));
      var bits = done + " TSS done of " + planned + " planned";
      if (w.phase) bits += " · " + w.phase;
      var bt = w.base_targets;
      if (bt) bits += " · Base targets: " + bt.run_count + " runs, " + bt.z2_minutes + " Z2 min, " + bt.strides_sessions + " strides, " + bt.strength_sessions + " strength" + (bt.km ? ", " + bt.km + " km" : "");
      if (n(w.done_race_tss) > 0) bits += " · race done " + Math.round(n(w.done_race_tss));
      return bits;
    }
    function phaseHead(p) {
      var raw = String(p || "").trim();
      if (!raw) return "";
      var key = raw.toLowerCase().replace(/-/g, " ").replace(/_/g, " ");
      var map = {
        "mini taper": "MINI-TAPER", "race week": "RACE WEEK", build: "BUILD", peak: "PEAK",
        taper: "TAPER", recovery: "RECOVERY", deload: "DELOAD", blocked: "BLOCKED"
      };
      return map[key] || raw.toUpperCase();
    }
    function rangeLabel(ws, we) {
      var months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
      var a = String(ws || "").split("-");
      var b = String(we || "").split("-");
      if (a.length < 3 || b.length < 3) return fmtDay(ws);
      if (a[1] === b[1]) return parseInt(a[2], 10) + " \u2013 " + parseInt(b[2], 10) + " " + months[parseInt(b[1], 10) - 1];
      return parseInt(a[2], 10) + " " + months[parseInt(a[1], 10) - 1] + " \u2013 " + parseInt(b[2], 10) + " " + months[parseInt(b[1], 10) - 1];
    }
    function addDays(iso, k) {
      var p = String(iso).split("-");
      var dt = new Date(Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]) + k));
      return dt.toISOString().slice(0, 10);
    }

    var svg = '<svg class="v3-svg v3-plan-svg' + (narrow ? ' v3-plan-svg--px' : '') + '" viewBox="0 0 ' + vbW + ' ' + vbH + '" role="group" aria-label="Weekly load plan" style="' + (narrow ? 'width:' + vbW + 'px;min-width:' + vbW + 'px' : '--v3-chart-w:' + chartW.toFixed(2) + '%') + '">';
    svg += '<defs><pattern id="v3st" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">';
    svg += '<rect width="7" height="7" fill="#ffd2bf"></rect><rect width="3" height="7" fill="#FF6F3C" opacity="0.45"></rect></pattern></defs>';
    if (past.length) {
      svg += '<rect x="' + pastX.toFixed(1) + '" y="40" width="' + pastW.toFixed(1) + '" height="550" rx="10" fill="#f4f5f7"></rect>';
      svg += '<text x="' + (pastX + 10).toFixed(1) + '" y="58" font-size="12" font-weight="800" fill="#7a8499" letter-spacing="1.2">PAST</text>';
    }
    if (current) {
      svg += '<rect data-this-week="1" x="' + thisX.toFixed(1) + '" y="30" width="' + thisW.toFixed(1) + '" height="564" rx="14" fill="#fff4ee" stroke="#FF6F3C" stroke-width="1.5"></rect>';
    }
    if (future.length) {
      svg += '<rect x="' + futX.toFixed(1) + '" y="40" width="' + futW.toFixed(1) + '" height="550" rx="10" fill="#f3f7fc"></rect>';
      svg += '<text x="' + (futX + 10).toFixed(1) + '" y="58" font-size="12" font-weight="800" fill="#7a8499" letter-spacing="1.2">PLAN AHEAD</text>';
    }
    var grid;
    for (grid = 0; grid <= 500; grid += 100) {
      var gy = yTss(grid);
      svg += '<line x1="' + plotL + '" y1="' + gy.toFixed(1) + '" x2="' + plotR + '" y2="' + gy.toFixed(1) + '" stroke="#eef2fb" stroke-width="1"></line>';
      svg += '<text x="48" y="' + (gy + 4).toFixed(1) + '" font-size="12" fill="#9aa6c2" text-anchor="end">' + grid + "</text>";
    }

    past.forEach(function (w, i) {
      var planned = n(w.training_tss) + n(w.race_tss);
      var done = n(w.done_tss);
      var raceDone = Math.min(done, n(w.done_race_tss));
      var g = barGeom(i, pastX);
      var top = Math.min(yTss(planned), yTss(done));
      var delta = Math.round(done - planned);
      var chip = delta >= 0 ? ("+" + delta) : ("\u2212" + Math.abs(delta));
      var chipFill = delta >= 0 ? "#e3f6dc" : "#fde4e4";
      var chipInk = delta >= 0 ? "#2d8a3e" : "#b91c1c";
      var chipW = Math.max(44, 10 + String(chip).length * 8);
      svg += '<g data-week="' + esc(String(w.week_start).slice(0, 10)) + '" tabindex="0" role="img">';
      svg += "<title>" + esc(weekTitle(w)) + "</title>";
      if (planned > 0) {
        svg += '<rect x="' + g.bx.toFixed(1) + '" y="' + yTss(planned).toFixed(1) + '" width="' + g.bw.toFixed(1) + '" height="' + hTss(planned).toFixed(1) + '" fill="none" stroke="#6b7280" stroke-width="1.5" stroke-dasharray="4 3" rx="3"></rect>';
      }
      if (done > 0) {
        svg += '<rect x="' + g.ix.toFixed(1) + '" y="' + yTss(done).toFixed(1) + '" width="' + g.inner.toFixed(1) + '" height="' + hTss(done).toFixed(1) + '" fill="#6b7280" rx="3"></rect>';
      }
      if (raceDone > 0) {
        svg += '<rect x="' + g.ix.toFixed(1) + '" y="' + yTss(done).toFixed(1) + '" width="' + g.inner.toFixed(1) + '" height="' + hTss(raceDone).toFixed(1) + '" fill="#374151" rx="3"></rect>';
      }
      svg += '<text x="' + g.cx.toFixed(1) + '" y="' + (top - 10).toFixed(1) + '" text-anchor="middle" font-size="13" font-weight="700" fill="#0b1530" font-family="JetBrains Mono, ui-monospace, monospace">' + Math.round(done) + "</text>";
      svg += '<text x="' + g.cx.toFixed(1) + '" y="588" text-anchor="middle" font-size="12" font-weight="600" fill="#7a8499">' + esc(fmtDay(w.week_start)) + "</text>";
      svg += '<rect x="' + (g.cx - chipW / 2).toFixed(1) + '" y="598" width="' + chipW + '" height="20" rx="10" fill="' + chipFill + '"></rect>';
      svg += '<text x="' + g.cx.toFixed(1) + '" y="612" text-anchor="middle" font-size="12" font-weight="800" fill="' + chipInk + '" font-family="JetBrains Mono, ui-monospace, monospace">' + chip + "</text>";
      svg += "</g>";
    });

    future.forEach(function (w, i) {
      var train = n(w.training_tss);
      var race = n(w.race_tss);
      var total = train + race;
      var g = barGeom(i, futX);
      var stackTop = yTss(total);
      svg += '<g data-week="' + esc(String(w.week_start).slice(0, 10)) + '" tabindex="0" role="img">';
      svg += "<title>" + esc(weekTitle(w)) + "</title>";
      if (train > 0) {
        var trainY = base - hTss(train);
        svg += '<rect x="' + g.bx.toFixed(1) + '" y="' + trainY.toFixed(1) + '" width="' + g.bw.toFixed(1) + '" height="' + hTss(train).toFixed(1) + '" fill="#0F4C81" rx="3"></rect>';
      }
      if (race > 0) {
        var raceY = base - hTss(train) - hTss(race);
        svg += '<rect x="' + g.bx.toFixed(1) + '" y="' + raceY.toFixed(1) + '" width="' + g.bw.toFixed(1) + '" height="' + hTss(race).toFixed(1) + '" fill="#7aa6d6" rx="3"></rect>';
        if (hTss(race) >= 28) {
          svg += '<text x="' + g.cx.toFixed(1) + '" y="' + (raceY + Math.min(hTss(race) / 2, 22) + 4).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#ffffff">\uD83C\uDFC1 ' + Math.round(race) + "</text>";
        }
      }
      if (total > 0) {
        svg += '<text x="' + g.cx.toFixed(1) + '" y="' + (stackTop - 10).toFixed(1) + '" text-anchor="middle" font-size="12.5" font-weight="700" fill="#0F4C81" font-family="JetBrains Mono, ui-monospace, monospace">' + Math.round(total) + "</text>";
      }
      svg += '<text x="' + g.cx.toFixed(1) + '" y="588" text-anchor="middle" font-size="12" font-weight="600" fill="#7a8499">' + esc(fmtDay(w.week_start)) + "</text>";
      svg += "</g>";
    });

    if (current) {
      var info = cw || {};
      var ws = String(info.week_start || current.week_start || "").slice(0, 10);
      var we = String(info.week_end || current.week_end || "").slice(0, 10);
      var phase = phaseHead(info.phase || current.phase);
      var head = "THIS WEEK \u00b7 " + (info.span || rangeLabel(ws, we)) + (phase ? " \u00b7 " + phase : "");
      var doneN = Math.round(n(info.done_tss != null ? info.done_tss : current.done_tss));
      var targetN = info.target_tss == null ? null : Math.round(n(info.target_tss));
      var plannedN = Math.round(n(info.planned_remaining_tss));
      var missedN = Math.round(n(info.missed_tss));
      var raceN = Math.round(n(info.race_tss != null ? info.race_tss : current.race_tss));
      var planN = (targetN == null ? 0 : targetN) + raceN;
      var pct = planN ? Math.round(100 * doneN / planN) : (info.pace_pct != null ? info.pace_pct : null);
      var pace = info.pace || "on pace";
      var missedInk = missedN > 0 ? "#b91c1c" : "#2d8a3e";
      svg += '<g data-week="' + esc(ws) + '" tabindex="0" role="img">';
      svg += "<title>" + esc(weekTitle(current)) + "</title>";
      svg += '<text x="' + (thisX + 14).toFixed(1) + '" y="52" font-size="12" font-weight="800" fill="#FF6F3C">' + esc(head) + "</text>";
      svg += '<text x="' + (thisX + 14).toFixed(1) + '" y="84" font-size="26" font-weight="700" fill="#0b1530" font-family="JetBrains Mono, ui-monospace, monospace">' + doneN;
      svg += '<tspan font-size="14" font-weight="600" fill="#7a8499"> / ' + (planN ? planN : "\u2014") + " TSS</tspan></text>";
      if (pct != null) {
        svg += '<text x="' + (thisX + thisW - 14).toFixed(1) + '" y="72" text-anchor="end" font-size="12" font-weight="800" fill="#FF6F3C">' + pct + "% \u00b7 " + esc(pace) + "</text>";
      }
      var trackX = thisX + 14, trackW = Math.max(40, thisW - 28), trackY = 96;
      var doneW = 0, planW = 0;
      if (planN) {
        doneW = Math.max(0, Math.min(trackW, trackW * doneN / planN));
        planW = Math.max(0, Math.min(trackW - doneW, trackW * plannedN / planN));
      }
      svg += '<rect x="' + trackX.toFixed(1) + '" y="' + trackY + '" width="' + trackW.toFixed(1) + '" height="10" rx="5" fill="#ffe4d6"></rect>';
      if (doneW > 0) svg += '<rect x="' + trackX.toFixed(1) + '" y="' + trackY + '" width="' + doneW.toFixed(1) + '" height="10" rx="5" fill="#FF6F3C"></rect>';
      if (planW > 0) svg += '<rect x="' + (trackX + doneW).toFixed(1) + '" y="' + trackY + '" width="' + planW.toFixed(1) + '" height="10" rx="5" fill="url(#v3st)"></rect>';
      svg += '<text x="' + (thisX + 14).toFixed(1) + '" y="122" font-size="12" font-weight="600" fill="#7a8499">';
      svg += 'done <tspan fill="#FF6F3C" font-weight="700">' + doneN + "</tspan>";
      svg += ' \u00b7 planned <tspan fill="#0b1530" font-weight="700">' + plannedN + "</tspan>";
      if (!narrow) svg += ' \u00b7 missed <tspan fill="' + missedInk + '" font-weight="700">' + missedN + "</tspan>";
      if (narrow) {
        svg += '</text><text x="' + (thisX + 14).toFixed(1) + '" y="140" font-size="12" font-weight="600" fill="#56627f">missed <tspan fill="' + missedInk + '" font-weight="700">' + missedN + "</tspan>";
      }
      svg += ' \u00b7 race <tspan fill="#0b1530" font-weight="700">' + raceN + "</tspan></text>";

      var days = (info.days || []).slice();
      if (days.length < 7 && ws) {
        var letters = "MTWTFSS";
        days = [];
        for (var di = 0; di < 7; di++) {
          days.push({ date: addDays(ws, di), letter: letters[di], state: "empty", done_tss: 0, planned_tss: 0, race_tss: 0 });
        }
      }
      var pad = 14, daySlot = (thisW - pad * 2) / 7, dayW = Math.max(10, daySlot * 0.62);
      var maxDay = 1;
      days.forEach(function (d) { maxDay = Math.max(maxDay, n(d.done_tss), n(d.planned_tss), n(d.race_tss), n(d.draft_tss)); });
      var dayScale = Math.min(2, (base - 168) / maxDay);
      var todayIdx = info.today_index;
      days.forEach(function (d, i) {
        var cx = thisX + pad + i * daySlot + daySlot / 2;
        var bx = cx - dayW / 2;
        var state = d.state || "empty";
        var val = state === "done" ? n(d.done_tss) : (state === "race" ? n(d.race_tss) : (state === "draft" ? n(d.draft_tss) : n(d.planned_tss)));
        var h = state === "empty" ? 3 : Math.max(8, val * dayScale);
        var y = base - h;
        if (state === "empty") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + (base - 3) + '" width="' + dayW.toFixed(1) + '" height="3" rx="1" fill="#f5c2ad"></rect>';
        } else if (state === "done") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="#FF6F3C"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#0b1530">' + Math.round(val) + "</text>";
        } else if (state === "planned") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="url(#v3st)"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#FF6F3C">~' + Math.round(val) + "</text>";
        } else if (state === "draft") {
          svg += '<rect data-day-state="draft" x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="#fff4ee" stroke="#FF6F3C" stroke-width="1.5" stroke-dasharray="4 3"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#FF6F3C">~' + Math.round(val) + "</text>";
        } else if (state === "missed") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="none" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="4 3"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 16).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#b91c1c">' + Math.round(val) + "</text>";
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 4).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#b91c1c">missed</text>';
        } else if (state === "race") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="#ffffff" stroke="#FF6F3C" stroke-width="2"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y + h / 2).toFixed(1) + '" text-anchor="middle" font-size="12" fill="#FF6F3C">\uD83C\uDFC1</text>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#FF6F3C">' + Math.round(val) + "</text>";
        }
        var onToday = todayIdx === i;
        svg += '<text x="' + cx.toFixed(1) + '" y="588" text-anchor="middle" font-size="12" font-weight="' + (onToday ? "800" : "600") + '" fill="' + (onToday ? "#FF6F3C" : "#7a8499") + '">' + esc(d.letter || "") + "</text>";
        if (onToday) {
          var pillW = 52, pillX = Math.max(thisX + 6, Math.min(cx - pillW / 2, thisX + thisW - pillW - 6));
          var lineTop = Math.min(y, 150) - 22;
          if (lineTop < 132) lineTop = 132;
          svg += '<line x1="' + cx.toFixed(1) + '" y1="' + (lineTop + 20) + '" x2="' + cx.toFixed(1) + '" y2="' + (base + 4) + '" stroke="#FF6F3C" stroke-width="2" stroke-dasharray="2 3"></line>';
          svg += '<rect x="' + pillX.toFixed(1) + '" y="' + lineTop + '" width="' + pillW + '" height="20" rx="10" fill="#FF6F3C"></rect>';
          svg += '<text x="' + (pillX + pillW / 2).toFixed(1) + '" y="' + (lineTop + 14) + '" text-anchor="middle" font-size="12" font-weight="800" fill="#ffffff">TODAY</text>';
        }
      });
      svg += '<text x="' + (thisX + thisW / 2).toFixed(1) + '" y="636" text-anchor="middle" font-size="12" font-weight="800" fill="#FF6F3C">\u25cf ' + esc(fmtDay(ws)) + " \u00b7 bars here are per day</text>";
      svg += "</g>";
    }
    svg += "</svg>";
    return svg;
  }
  global.V3SeasonStrip = { render: renderPlanChart };
})(typeof window !== "undefined" ? window : this);
