(function () {
  'use strict';

  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };

  var MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

  function isoParts(iso) {
    var p = String(iso || '').slice(0, 10).split('-');
    return { y: parseInt(p[0], 10), m: parseInt(p[1], 10), d: parseInt(p[2], 10) };
  }

  function fmtDayMon(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso || '';
    return p.d + ' ' + MONTHS_SHORT[p.m - 1];
  }

  function fmtNextUpDate(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso || '';
    var t = Date.UTC(p.y, p.m - 1, p.d);
    var wd = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][new Date(t).getUTCDay()];
    return wd + ' ' + p.d + ' ' + MONTHS_SHORT[p.m - 1];
  }

  function fmtHeaderDate(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso || '';
    var t = Date.UTC(p.y, p.m - 1, p.d);
    var wd = WEEKDAYS[new Date(t).getUTCDay()];
    return wd + ', ' + p.d + ' ' + MONTHS_LONG[p.m - 1];
  }

  function daysBetween(a, b) {
    var pa = isoParts(a);
    var pb = isoParts(b);
    return Math.round((Date.UTC(pb.y, pb.m - 1, pb.d) - Date.UTC(pa.y, pa.m - 1, pa.d)) / 86400000);
  }

  function fmtWeekOf(start, end) {
    var a = isoParts(start);
    var b = isoParts(end || start);
    if (!a.m) return start;
    if (a.m === b.m) return a.d + ' – ' + b.d + ' ' + MONTHS_SHORT[a.m - 1];
    return a.d + ' ' + MONTHS_SHORT[a.m - 1] + ' – ' + b.d + ' ' + MONTHS_SHORT[b.m - 1];
  }

  function phaseName(phase) {
    return String(phase || '').replace(/_/g, ' ').replace(/\b\w/g, function (c) { return c.toUpperCase(); });
  }

  function phasePillStyle(phase) {
    var p = String(phase || '').toLowerCase();
    if (p === 'peak_hold' || p === 'peak') return 'background:#e3eaf8;color:#1f3b8a';
    if (p === 'taper' || p === 'mini-taper' || p === 'mini_taper') return 'background:#fff4d8;color:#6b4408';
    if (p === 'race_week' || p.indexOf('race') >= 0) return 'background:#fde8e8;color:#7a1a1a';
    if (p === 'recover') return 'background:#e6f6ec;color:#2d5e10';
    if (p === 'rebuild') return 'background:#eef2fb;color:#33405e';
    return 'background:#eef2fb;color:#33405e';
  }

  // v3: Baseline × Factor formula (rv-plan-formula-grid) lives on Season, not Week.
  // Legacy bookmark href="/v2/settings/plan" (plan settings drawer is on Season).

  function emptyPlanCard(host, label, message) {
    host.innerHTML =
      '<div class="rv-plan-road-head"><div><h2 class="rv-label">' + esc(label) + '</h2>' +
      '<p class="rv-chart-sub">' + esc(message) + '</p></div>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-plan-setup>Add an A race</button></div>';
  }

  function renderCompactNoRace(host, wl) {
    var logged = Math.round((wl && wl.logged_tss) || 0);
    var planned = Math.round((wl && wl.planned_tss) || 0);
    var target = Math.round((wl && wl.target_tss) || 0);
    var total = logged + planned;
    host.innerHTML =
      '<div class="rv-plan-road-head rv-plan-compact-load"><div><h2 class="rv-label">This week</h2>' +
      '<p class="rv-chart-sub">' + esc(String(total)) + ' / ' + esc(String(target)) +
      ' TSS · vs your 28-day average</p></div>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-plan-setup>Add an A race</button></div>';
  }

  function friendlySectionError(r) {
    if (!r) return 'Could not load this section. Check your connection.';
    if (r.status === 401 || r.status === 403) return 'Session expired — refresh and try again.';
    return 'Could not load this section. Try again.';
  }

  function sectionError(host, title, message, onRetry) {
    if (!host) return;
    // Real error goes to the console; users only ever see a plain message.
    if (message && typeof console !== 'undefined') console.error('[training-plan] ' + title + ':', message);
    message = 'This section could not load';
    host.innerHTML =
      '<div class="rv-card rv-plan-section-error" role="alert">' +
      '<p class="rv-subtitle"><strong>' + esc(title) + '</strong> — ' + esc(message) + '</p>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-section-retry>Retry</button></div>';
    var btn = host.querySelector('[data-section-retry]');
    if (btn && onRetry) btn.onclick = onRetry;
  }

  function readOkJson(r) {
    if (r.status === 204) return null;
    if (!r.ok) throw new Error(friendlySectionError(r));
    return r.json();
  }

  function patchRoadColumn(col) {
    var host = document.getElementById('v2-plan-road');
    if (!host || !col || !host._roadData || !host._roadData.columns) return;
    host._roadData.columns = host._roadData.columns.map(function (c) {
      return c.week_start === col.week_start ? col : c;
    });
    renderRoadChart(host._roadData, host, host._weekLoad);
  }

  // T-5: "Built from your check-in: …" / "Check-in not done · draft used defaults" (text built in Python).
  function renderCheckinLine(data) {
    var host = document.getElementById('v3-checkin-line');
    if (!host || !data || data.checkin_line === undefined) return;
    var l = data.checkin_line;
    host.hidden = !l;
    host.textContent = l ? l.text : '';
    host.setAttribute('data-kind', l ? l.kind : '');
  }

  // V-3: weekly targets card in base weeks (payload built in Python; null outside base weeks).
  function renderWeeklyTargets(data) {
    if (!data || data.weekly_targets === undefined || !window.WeeklyTargetsCard) return;
    window.WeeklyTargetsCard.render(document.getElementById('v3-weekly-targets'), data.weekly_targets);
  }

  // V-4: "Maintenance week" on peak / taper / race weeks when the weight guard is on (flag built in Python).
  function renderMaintenance(data) {
    var host = document.getElementById('v3-maintenance-week');
    if (!host || !data || data.maintenance_week === undefined) return;
    host.hidden = !data.maintenance_week;
    host.textContent = data.maintenance_week ? 'Maintenance week · no deficit' : '';
  }

  function applyMutation(payload) {
    if (!payload) return;
    var road = document.getElementById('v2-plan-road');
    var warnHost = document.getElementById('v2-plan-warnings');
    var board = document.getElementById('v2-plan-week-board');
    if (payload.road_column) patchRoadColumn(payload.road_column);
    if (payload.week_load !== undefined && road) road._weekLoad = payload.week_load;
    if (payload.warnings !== undefined) renderWarnings(warnHost, payload.warnings);
    if (board && board._applyWeek) board._applyWeek(payload);
    var ws = (payload.board && payload.board.week_start)
      || (payload.week_load && payload.week_load.week_start);
    if (window.V2TrainingPlan.weekCacheInvalidate) {
      window.V2TrainingPlan.weekCacheInvalidate(ws);
    }
    if (window.V2TrainingPlan.weekCachePut && (payload.board || payload.week_load)) {
      window.V2TrainingPlan.weekCachePut(ws, payload);
    }
  }

  function renderRoadChart(data, host, wl) {
    if (!host) return;
    host._roadData = data;
    if (wl) host._weekLoad = wl;
    if (data && data.mode === 'generic' && !(data.columns && data.columns.length)) {
      renderCompactNoRace(host, wl || host._weekLoad);
      return;
    }
    if (!data || !data.columns || !data.columns.length) {
      emptyPlanCard(host, 'Road to race', 'Add a planned A race to see the load plan.');
      return;
    }
    var cols = data.columns;
    var generic = data.mode === 'generic';
    var settings = Object.assign({}, data.defaults || {}, data.settings || {});
    var maxT = 1;
    cols.forEach(function (c) {
      maxT = Math.max(
        maxT,
        c.target_tss || 0,
        c.actual_tss || 0,
        (c.planned_tss || 0) + (c.actual_tss || 0) + (c.race_tss || 0)
      );
    });
    var BOX = 230;
    var PLOT = BOX * 0.88;
    var label = generic ? 'Road to race' : ('Road to ' + (data.race_name || 'race'));
    var chronic = data.chronic_baseline != null ? Math.round(data.chronic_baseline) : null;
    var title;
    var subLine = '';
    if (generic) {
      title = chronic != null
        ? ('Recent load · ' + chronic + ' TSS/wk reference')
        : 'Recent load';
      subLine = '<p class="rv-subtitle">28-day chronic</p>';
    } else {
      title = 'Load plan · ' + fmtDayMon(data.block_start) + ' → ' + fmtDayMon(data.race_date);
    }
    var peakTss = 0;
    var holdWeeks = 0;
    cols.forEach(function (c) {
      if (String(c.phase || '') === 'peak_hold') {
        holdWeeks += 1;
        if ((c.target_tss || 0) > peakTss) peakTss = c.target_tss;
      }
    });
    var tiles = [];
    if (!generic && data.race_name) {
      var weeksOut = Math.max(0, Math.round(daysBetween(
        (window.AppCommon && window.AppCommon.todayISO ? window.AppCommon.todayISO() : cols[0].week_start),
        data.race_date
      ) / 7));
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">A race</span><strong>' + esc(data.race_name) + ' · ' + esc(fmtDayMon(data.race_date)) + '</strong></div>');
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">To A race</span><strong>' + weeksOut + ' weeks</strong></div>');
      var bRace = data.b_race_name || (settings.b_race && settings.b_race.name) || '';
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">B race in block</span><strong>' +
        (bRace ? esc(bRace) : 'None') + '</strong></div>');
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">Ramp</span><strong>' +
        (settings.ramp_pct != null ? ('+' + Math.round(Number(settings.ramp_pct) * 100) + '% a week') : '—') +
        '</strong></div>');
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">Peak</span><strong>' +
        (holdWeeks
          ? (holdWeeks + ' week' + (holdWeeks === 1 ? '' : 's') + (peakTss ? ' · ' + Math.round(peakTss) + ' TSS' : ''))
          : '—') +
        '</strong></div>');
      var taper = settings.taper_factors || [];
      var taperLabel = '—';
      if (taper.length) {
        var t0 = Math.round(Number(taper[0]) * 100);
        var t1 = Math.round(Number(taper[taper.length - 1]) * 100);
        taperLabel = taper.length + ' week' + (taper.length === 1 ? '' : 's') + ' · ' + t0 + '% → ' + t1 + '%';
      }
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">Taper</span><strong>' + taperLabel + '</strong></div>');
    }

    function valBottom(h) {
      return Math.min(h + 4, BOX - 16);
    }

    var bars = cols.map(function (c) {
      var tgt = c.target_tss || 0;
      var act = c.actual_tss || 0;
      var planned = c.planned_tss || 0;
      var race = c.race_tss || 0;
      var tgtH = tgt ? Math.max(8, (tgt / maxT) * PLOT) : 0;
      var actH = act ? Math.max(4, (act / maxT) * PLOT) : 0;
      var plH = planned ? Math.max(4, (planned / maxT) * PLOT) : 0;
      var raceH = race ? Math.max(4, (race / maxT) * PLOT) : 0;
      var isCur = c.state === 'current';
      var isRace = (c.race_items && c.race_items.length) || race;
      var tgtCls = 'rv-road-tgt';
      if (isRace) tgtCls += ' rv-road-tgt--race';
      else if (!generic && String(c.phase || '').indexOf('race') >= 0) tgtCls += ' rv-road-tgt--a-race';
      else if (c.state === 'future') tgtCls += ' rv-road-tgt--future';
      var inner = tgtH ? '<div class="' + tgtCls + '" style="height:' + tgtH + 'px"></div>' : '';
      if (c.state === 'done' && actH) {
        inner += '<div class="rv-road-act' + (c.over_target ? ' rv-road-act--over' : '') + '" style="height:' + actH + 'px"></div>';
      } else if (c.state !== 'done') {
        if (plH) inner += '<div class="rv-road-act rv-road-act--planned" style="height:' + plH + 'px"></div>';
        if (raceH) inner += '<div class="rv-road-act rv-road-act--race" style="height:' + raceH + 'px;bottom:' + plH + 'px"></div>';
      }
      var val = '';
      if (c.state === 'done' && act) {
        var delta = tgt ? Math.round(act - tgt) : 0;
        val = c.over_target && delta
          ? '<span class="rv-road-val rv-road-val--over" style="bottom:' + valBottom(actH) + 'px">' + Math.round(act) + ' · +' + delta + '</span>'
          : '<span class="rv-road-val" style="bottom:' + valBottom(actH) + 'px">' + Math.round(act) + '</span>';
      } else if (tgt) {
        var extra = race ? ' + race' : '';
        val = '<span class="rv-road-val" style="bottom:' + valBottom(Math.max(tgtH, plH + raceH)) + 'px">' + Math.round(planned || tgt) + extra + '</span>';
      }
      var call = '';
      if (c.race_items && c.race_items[0] && c.race_items[0].label) {
        call = '<span class="rv-road-call">' + esc(c.race_items[0].label) + '</span>';
      }
      return (
        '<div class="rv-road-col">' +
        '<div class="rv-road-box">' + inner + val + call + '</div>' +
        '<span class="rv-road-x' + (isCur ? ' is-current' : '') + '">' + esc(fmtDayMon(c.week_start)) + '</span></div>'
      );
    }).join('');

    var phaseHtml = '';
    if (!generic) {
      var phaseSpans = [];
      var i = 0;
      while (i < cols.length) {
        var ph = cols[i].phase || '';
        var j = i + 1;
        while (j < cols.length && (cols[j].phase || '') === ph) j += 1;
        if (ph) {
          phaseSpans.push(
            '<div class="rv-road-phase" style="grid-column: span ' + (j - i) + ';' + phasePillStyle(ph) + '">' +
            esc(phaseName(ph).toUpperCase()) + '</div>'
          );
        } else {
          phaseSpans.push('<div style="grid-column: span ' + (j - i) + '"></div>');
        }
        i = j;
      }
      if (phaseSpans.length) {
        phaseHtml = '<div class="rv-road-phases" style="grid-template-columns:repeat(' + cols.length + ',minmax(0,1fr))">' + phaseSpans.join('') + '</div>';
      }
    }

    var insight = '';
    (data.phase_overruns || []).forEach(function (ov) {
      insight += phaseName(ov.phase) + ' ran about ' + Math.round(ov.mean_over_pct) + '% over. ';
    });

    var hint = data.plan_hint
      ? '<p class="rv-plan-hint">' + esc(data.plan_hint) + ' <a href="/v2/performance?tab=season">Add an A race</a></p>'
      : '';
    var chip = data.changed_chip
      ? '<span class="rv-chip rv-chip--warn">' + esc(data.changed_chip) + '</span>'
      : '';

    host.innerHTML =
      '<div class="rv-plan-road-head">' +
      '<div class="rv-plan-head-copy"><h2 class="rv-label">' + esc(label) + '</h2>' +
      '<p class="rv-plan-road-title">' + esc(title) + '</p>' + subLine + '</div>' +
      '<div class="rv-plan-head-actions">' + chip +
      '<a href="/v2/performance?tab=season&settings=1" class="rv-plan-settings-link">Season settings</a></div></div>' +
      hint +
      (tiles.length ? '<div class="rv-plan-tiles">' + tiles.join('') + '</div>' : '') +
      '<div class="rv-road-grid" style="grid-template-columns:repeat(' + cols.length + ',minmax(0,1fr))">' + bars + '</div>' +
      phaseHtml +
      '<div class="rv-road-legend">' +
      '<span><i class="rv-road-swatch rv-road-swatch--done"></i>Done, on target</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--over"></i>Done, over target</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--planned"></i>Planned</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--race"></i>Race · estimated TSS</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--target"></i>Target</span>' +
      (insight ? '<span class="rv-road-insight">' + esc(insight.trim()) + '</span>' : '') +
      '</div>';
  }

  function mountWeekBoard(board, ws, state, fetchWeek) {
    if (!board || !window.V2PlanWeekBoard) return;
    window.V2PlanWeekBoard.mount(board, {
      weekStart: ws,
      onWeekChanged: function (w) { state.ws = w; },
      fetchWeek: fetchWeek,
      skipInitialFetch: true,
    });
  }

  function renderWarnings(host, w) {
    if (!host) return;
    if (!w) {
      host.innerHTML = '';
      host.hidden = true;
      return;
    }
    var parts = [];
    if (w.layout_error) {
      parts.push(
        '<p class="rv-hint--amber" role="alert"><strong>Plan layout</strong> — ' +
        esc(w.layout_error.message) + ' ' + esc(w.layout_error.hint_setting || '') + '</p>'
      );
    }
    (w.clashes || []).forEach(function (c) {
      var moveLabel = c.suggested_date ? 'Move to ' + fmtDayMon(c.suggested_date) : 'Move +1 week';
      parts.push(
        '<div class="rv-plan-callout rv-plan-callout--amber">' +
        '<span><b>' + esc(c.message) + '</b></span>' +
        ' <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-apply-warning="' + esc(c.id) + '">' + esc(moveLabel) + '</button></div>'
      );
    });
    host.innerHTML = parts.length ? parts.join('') : '';
    host.hidden = !parts.length;
    host.querySelectorAll('[data-apply-warning]').forEach(function (btn) {
      btn.onclick = function () {
        fetch('/api/plan/revamp-warnings/apply?return=sections', {
          method: 'POST',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ warning_id: btn.getAttribute('data-apply-warning') }),
        }).then(function (r) {
          if (!r.ok) throw new Error('Could not reschedule. Try again.');
          return r.json();
        }).then(function (json) {
          if (json.board || json.week_load || json.road_column) {
            applyMutation(json);
          } else {
            renderWarnings(host, json);
          }
          if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast('Rescheduled');
        }).catch(function (e) {
          if (window.RevampUI && window.RevampUI.showToast) {
            window.RevampUI.showToast(e.message || 'Could not reschedule.');
          }
        });
      };
    });
  }

  function renderRail(rail, data, warnings, wl) {
    if (!rail) return;
    var railData = data || {};
    var next = railData.next_up || [];
    var nextHtml = '<p class="rv-subtitle">No upcoming session in the next few days.</p>';
    function kindBar(it) {
      var kind = String((it && (it.kind || it.session_type)) || '').toLowerCase();
      if (kind.indexOf('race') >= 0) return '#c9d400';
      if (kind.indexOf('quality') >= 0) return '#fca5a5';
      if (kind === 'run') return '#86efac';
      return '#c4b5fd';
    }
    if (next.length) {
      var it = next[0];
      nextHtml =
        '<span class="rv-plan-next-bar" style="background:' + kindBar(it) + '"></span>' +
        '<div><p class="rv-plan-next-title">' + esc(it.name || it.title || 'Session') + '</p>' +
        '<p class="rv-subtitle">' + esc(fmtNextUpDate(it.date || it.planned_date || '')) + '</p></div>';
    }
    var ruleRows = [];
    if (wl && wl.mode === 'generic') {
      ruleRows.push('<p class="rv-subtitle">No A race on <a href="/v2/performance?tab=season">Season</a> yet — weekly targets come from there.</p>');
    } else {
      ruleRows.push(
        '<div class="rv-rule-row"><span class="rv-rule-state rv-rule-state--ok">OK</span>' +
        '<span>Weekly training target excludes race-day load when a race is on the plan.</span></div>'
      );
      ((warnings && warnings.clashes) || []).forEach(function (c) {
        ruleRows.push(
          '<div class="rv-rule-row"><span class="rv-rule-state rv-rule-state--warn">WARN</span>' +
          '<span>' + esc(c.message) + '</span></div>'
        );
      });
      if (warnings && warnings.layout_error) {
        ruleRows.push(
          '<div class="rv-rule-row"><span class="rv-rule-state rv-rule-state--block">BLOCK</span>' +
          '<span>' + esc(warnings.layout_error.message || 'Plan layout blocked') + '</span></div>'
        );
      }
    }
    var axis = railData.focus_label;
    var perf = axis
      ? ('<section class="rv-card rv-stack rv-plan-rail-card"><div class="rv-row"><span class="rv-label">From Performance</span>' +
        '<a href="/v2/performance" class="rv-plan-settings-link">Why</a></div>' +
        '<p class="rv-subtitle">Most room to grow: <strong>' + esc(axis) + '</strong>.</p></section>')
      : '';
    rail.innerHTML = perf;
    rail.hidden = !perf;
    var re = document.getElementById('v2-rail-reimport');
    if (re) {
      re.onclick = function (ev) {
        ev.preventDefault();
        var open = document.getElementById('v2-coach-import-open');
        if (open) open.click();
      };
    }
  }

  function renderUpcomingSubtitle(races) {
    var sub = document.getElementById('rv-training-subtitle');
    if (!sub) return;
    var ac = window.AppCommon || {};
    var today = ac.todayISO ? ac.todayISO() : new Date().toISOString().slice(0, 10);
    sub.textContent = fmtHeaderDate(today);
    races = races || [];
    if (!races.length) return;
    sub.textContent = fmtHeaderDate(today) + ' · ' + (races[0].name || 'Race');
  }

  function init() {
    var road = document.getElementById('v2-plan-road');
    var board = document.getElementById('v2-plan-week-board');
    var shell = document.getElementById('v2-plan-shell');
    var ac = window.AppCommon || {};
    var anchor = ac.nowBangkok ? ac.nowBangkok() : new Date();
    var dow = anchor.getDay();
    var monOffset = dow === 0 ? -6 : 1 - dow;
    var qWeek = new URLSearchParams(location.search).get('week');
    var startIso = ac.todayISO ? ac.todayISO() : new Date().toISOString().slice(0, 10);
    if (qWeek && /^\d{4}-\d{2}-\d{2}$/.test(qWeek)) startIso = qWeek;
    var qDate = startIso.split('-');
    var qDow = qDate.length === 3 ? new Date(Date.UTC(+qDate[0], +qDate[1] - 1, +qDate[2])).getUTCDay() : dow;
    var qOff = qDow === 0 ? -6 : 1 - qDow;
    var state = { ws: ac.addDaysISO ? ac.addDaysISO(startIso, qWeek ? qOff : monOffset) : startIso };

    renderUpcomingSubtitle([]);

    if (window.V2SyncToolbar) {
      window.V2SyncToolbar.mount(document.getElementById('v2-sync-toolbar'), {});
    }

    var warnHost = document.getElementById('v2-plan-warnings');
    var rail = document.getElementById('v2-plan-rail');

    var weekCache = {};
    var prefetchOnce = false;

    function cachePut(ws, data) {
      if (!ws || !data) return;
      weekCache[ws] = { board: data.board, week_load: data.week_load, checkin_line: data.checkin_line, weekly_targets: data.weekly_targets, maintenance_week: data.maintenance_week };
    }
    function cacheGet(ws) {
      return weekCache[ws] || null;
    }
    function cacheInvalidate(ws) {
      if (ws) delete weekCache[ws];
      else weekCache = {};
    }
    window.V2TrainingPlan.weekCachePut = cachePut;
    window.V2TrainingPlan.weekCacheInvalidate = cacheInvalidate;

    var etags = {};
    var bodies = {};
    function fetchWeek(ws, sections) {
      var q = '/api/plan/revamp-week?week_start=' + encodeURIComponent(ws);
      if (sections) q += '&sections=' + encodeURIComponent(sections);
      if (window.V2TrainingPlan && window.V2TrainingPlan.showSkipped) q += '&include_skipped=1';
      var headers = {};
      if (etags[q]) headers['If-None-Match'] = etags[q];
      return fetch(q, { credentials: 'include', headers: headers }).then(function (r) {
        var tag = r.headers.get('ETag');
        if (tag) etags[q] = tag;
        if (r.status === 304) return bodies[q] || { _notModified: true };  // #2331: the last body for this URL, never a bare marker
        return readOkJson(r).then(function (b) { bodies[q] = b; return b; });
      });
    }

    function applyPage(data) {
      if (!data) return;
      if (data.week_load !== undefined && road) road._weekLoad = data.week_load;
      if (data.road !== undefined) renderRoadChart(data.road, road, data.week_load);
      if (data.warnings !== undefined) renderWarnings(warnHost, data.warnings);
      if (data.rail !== undefined) renderRail(rail, data.rail, data.warnings, data.week_load);
      if (data.upcoming_races !== undefined) renderUpcomingSubtitle(data.upcoming_races);
      if (board && board._applyWeek) board._applyWeek(data);
      renderCheckinLine(data);
      renderWeeklyTargets(data); renderMaintenance(data);
    }

    function navFetch(ws, sections) {
      var cached = cacheGet(ws);
      var req = fetchWeek(ws, sections || 'board,week_load').then(function (data) {
        if (data && data._notModified) return cached || data;
        cachePut(ws, data);
        if (cached && board && board._applyWeek && state.ws === ws) board._applyWeek(data);
        if (state.ws === ws) { renderCheckinLine(data); renderWeeklyTargets(data); renderMaintenance(data); }
        return data;
      });
      if (cached) {
        return Promise.resolve(cached);
      }
      return req;
    }

    function prefetchAdj(ws) {
      if (prefetchOnce) return;
      prefetchOnce = true;
      var idle = window.requestIdleCallback || function (cb) { setTimeout(cb, 1); };
      idle(function () {
        var prev = ac.addDaysISO ? ac.addDaysISO(ws, -7) : ws;
        var next = ac.addDaysISO ? ac.addDaysISO(ws, 7) : ws;
        [prev, next].forEach(function (w) {
          if (w && !cacheGet(w)) {
            fetchWeek(w, 'board,week_load').then(function (d) { cachePut(w, d); });
          }
        });
      });
    }

    function loadAll() {
      return fetchWeek(state.ws).then(function (data) {
        if (data && data._notModified) return;
        cachePut(state.ws, data);
        applyPage(data);
        prefetchAdj(state.ws);
      }).catch(function (e) {
        var msg = e.message || friendlySectionError();
        sectionError(road, 'Road to race', msg, loadAll);
        if (warnHost) {
          warnHost.hidden = false;
          sectionError(warnHost, 'Warnings', msg, loadAll);
        }
        sectionError(rail, 'Sidebar', msg, loadAll);
      });
    }

    mountWeekBoard(board, state.ws, state, navFetch);
    window.V2TrainingPlan.reload = loadAll;
    // #2081: Show skipped toggle (off by default) — drop cached weeks and refetch.
    window.V2TrainingPlan.setShowSkipped = function (on) {
      window.V2TrainingPlan.showSkipped = !!on;
      weekCache = {};
      etags = {};
      return loadAll();
    };
    loadAll();
  }

  window.V2TrainingPlan = {
    renderRoadChart: renderRoadChart,
    renderWarnings: renderWarnings,
    renderRail: renderRail,
    sectionError: sectionError,
    applyMutation: applyMutation,
    patchRoadColumn: patchRoadColumn,
  };

  document.addEventListener('DOMContentLoaded', init);
})();