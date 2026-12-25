(function () {
  'use strict';

  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };
  var todayISO = window.AppCommon ? window.AppCommon.todayISO : function () { return new Date().toISOString().slice(0, 10); };

  /* Mutating calls need the CSRF header. A bare fetch is rejected and the card stays. */
  function csrfFetch(url, opts) {
    var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
      ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return fetchFn(url, opts);
  }

  var state = {
    month: null,
    filter: 'all',
    search: '',
    range: '8w',
    listFrom: null,
    listTo: null,
    openWeeks: {},
    openSkipped: {},
    showSkipped: false,
    runIds: [],
    showAllWeeks: false,
    expandedWeeks: {},
    raceLine: '',
    entriesByPlanId: {},
    rollupsByWeek: {},
    chartWeeks: [],
    weekCache: {},
    weekInflight: {},
    monthSeq: 0,
    miniOpen: false,
    chartSeq: 0,
    listSeq: 0,
    weekRollupSeq: {},
    blockStart: null,
    searchWeeks: [],
    allCursor: null,
    allLoading: false,
    knownRaces: [],
    view: 'list',
    listWeeksShown: 0,
  };
  var VIEW_KEY = 'perf-coach:log-view:';
  var meId = null;
  function savedView() {
    try { return meId ? window.localStorage.getItem(VIEW_KEY + meId) : null; } catch (e) { return null; }
  }
  function rememberView(v) {
    try { if (meId) window.localStorage.setItem(VIEW_KEY + meId, v); } catch (e) { /* private mode */ }
  }
  function applyView() {
    var isMonth = state.view === 'month';
    var m = document.getElementById('v2-month-section');
    var l = document.getElementById('v2-list-section');
    if (m) m.hidden = !isMonth;
    if (l) l.hidden = isMonth;
    document.querySelectorAll('#v2-view-switch [data-view]').forEach(function (b) {
      var on = b.getAttribute('data-view') === state.view;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('is-on', on);
    });
    if (isMonth && !state.monthLoaded) loadMonth();
  }
  function setView(v, remember) {
    state.view = v === 'month' ? 'month' : 'list';
    if (remember) rememberView(state.view);
    applyView();
  }
  var weekObserver = null;
  var monthCtrl = null;
  var chartCtrl = null;
  var searchTimer = null;

  function readQuery() {
    var q = new URLSearchParams(window.location.search);
    state.month = q.get('month') || todayISO().slice(0, 7);
    state.filter = q.get('filter') || 'all';
    state.search = q.get('search') || '';
    state.range = q.get('range') || '8w';
  }

  function writeQuery() {
    var q = new URLSearchParams();
    q.set('month', state.month);
    if (state.filter !== 'all') q.set('filter', state.filter);
    if (state.search) q.set('search', state.search);
    if (state.range !== '8w') q.set('range', state.range);
    var url = window.location.pathname + '?' + q.toString();
    window.history.replaceState({}, '', url);
  }

  function sectionLoading(el, msg) {
    el.innerHTML = '<div class="rv-skeleton-stack" role="status" aria-busy="true"><span class="rv-skeleton rv-skeleton--bar"></span>' +
      '<span class="rv-skeleton rv-skeleton--line"></span><span class="rv-skeleton rv-skeleton--line short"></span>' +
      '<span class="rv-subtitle">' + esc(msg || 'Loading…') + '</span></div>';
  }

  function sectionError(el, msg) {
    el.innerHTML = '<p class="rv-section-state" role="alert">' + esc(msg) + '</p>';
  }

  function monthShift(delta) {
    var parts = state.month.split('-');
    var d = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1 + delta, 1);
    state.month = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0');
    writeQuery();
    loadMonth();
  }

  var SKIP_LABELS = { sick: 'sick', travel: 'travel', coach_changed: 'coach changed', other: 'other' };
  function skipLabelText(item) {
    var r = item.skip_reason;
    if (!r) return 'Skipped';
    return 'Skipped \u00b7 ' + (SKIP_LABELS[r] || String(r).replace(/_/g, ' '));
  }

  /* #2090: every source marker is an icon with a tooltip (no bare letters). */
  var SRC_SVG = {
    coach: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M1 6l7-3.5L15 6l-7 3.5z M4 8v3c0 1 2 2 4 2s4-1 4-2V8" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>',
    mine: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><circle cx="8" cy="5" r="2.6" fill="currentColor"/><path d="M2.5 14c0-3 2.5-5 5.5-5s5.5 2 5.5 5z" fill="currentColor"/></svg>',
    strava: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M6.5 1L2.5 9h2.6l1.4-2.8L7.9 9h2.6z M10.5 9l-1.3 2.6L8 9H6l3.2 6L12.5 9z" fill="#fc4c02"/></svg>',
    stryd: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M9.5 1L3 9h4l-1 6 7-8.5H9z" fill="#2a6df4"/></svg>'
  };

  function listTypeChip(entry) {
    var t = (entry.type || 'run').toLowerCase();
    var sub = (entry.run_subtype || '').toLowerCase();
    if (entry.row_kind === 'missed_plan') return '<span class="rv-chip rv-chip--outline">MISSED</span>';
    if (t.indexOf('strength') >= 0) return '<span class="rv-chip rv-chip--who-support">STRENGTH</span>';
    if (t.indexOf('plyo') >= 0) return '<span class="rv-chip rv-chip--who-support">PLYO</span>';
    if (t.indexOf('mobility') >= 0) return '<span class="rv-chip rv-chip--who-support">MOBILITY</span>';
    if (t.indexOf('race') >= 0 || sub === 'race') return '<span class="rv-chip rv-chip--who-race">RACE</span>';
    if (sub === 'tempo' || sub === 'interval') return '<span class="rv-chip rv-chip--who-quality">QUALITY</span>';
    return '<span class="rv-chip rv-chip--who">RUN</span>';
  }

  /* #2388: a week that is still ahead and holds nothing is drawn thin. */
  function futureEmpty(week) {
    var today = todayISO();
    return (week.days || []).every(function (d) { return d.date > today && !(d.items || []).length; });
  }
  function itemType(kind, label, subtype, state_) {
    var l = String(label || '').toLowerCase();
    if (state_ === 'missed') return 'missed';
    if (kind === 'race' || subtype === 'race' || l === 'race') return 'race';
    if (/strength|plyo|mobility|support|lift/.test(l) || /strength|plyo|mobility/.test(String(kind || ''))) return 'strength';
    if (/interval|tempo|quality|threshold/.test(l) || /interval|tempo|threshold/.test(String(subtype || '')) || kind === 'quality_run') return 'quality';
    return 'easy';
  }
  function monthItemMatches(item) {
    var t = itemType(item.kind, item.kind_label || item.type_label, (item.run_subtype || '').toLowerCase(), item.state || item.status);
    if (!filterAllows(t)) return false;
    if (state.search && String(item.name || '').toLowerCase().indexOf(state.search.toLowerCase()) < 0) return false;
    return true;
  }
  function filterAllows(t) {
    var f = state.filter;
    if (f === 'all') return true;
    if (f === 'runs') return t === 'easy' || t === 'quality' || t === 'race';
    if (f === 'plyo' || f === 'mobility') return t === 'strength';
    return f === t;
  }

  function renderMonth(data) {
    state.monthLoaded = true;
    var body = document.getElementById('v2-month-body');
    var nav = document.getElementById('v2-month-nav');
    if (!body || !nav) return;
    var label = new Date(data.month + '-01').toLocaleString('en', { month: 'long', year: 'numeric' });
    nav.innerHTML =
      '<div class="rv-month-nav-controls">' +
      '<button type="button" class="rv-month-nav-btn" aria-label="Previous month" id="v2-month-prev">‹</button>' +
      '<span class="rv-month-nav-label">' + esc(label) + '</span>' +
      '<button type="button" class="rv-month-nav-btn" aria-label="Next month" id="v2-month-next">›</button>' +
      '<button type="button" class="rv-month-nav-btn rv-month-nav-today" id="v2-month-today">Today</button>' +
      '</div>' +
      '<span class="rv-month-nav-summary">So far: ' +
      Math.round(data.summary.tss_total || 0) + ' TSS · ' + (data.summary.distance_km || 0) + ' km · ' +
      (data.summary.session_count || 0) + ' sessions' +
      (data.summary.plan_kept_label ? ' · plan kept ' + esc(data.summary.plan_kept_label) : '') +
      '</span>';
    document.getElementById('v2-month-prev').onclick = function () { monthShift(-1); };
    document.getElementById('v2-month-next').onclick = function () { monthShift(1); };
    document.getElementById('v2-month-today').onclick = function () {
      state.month = todayISO().slice(0, 7);
      writeQuery();
      loadMonth();
    };

    var html = ['<div class="rv-month-grid" role="group" aria-label="Month calendar">'];
    ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].forEach(function (h) {
      html.push('<div class="rv-month-head">' + h + '</div>');
    });
    html.push('<div class="rv-month-head rv-month-head--week">Week</div>');
    state.knownRaces = [];
    var maxTss = 0, peakKm = 0;
    (data.weeks || []).forEach(function (wk) {
      var rr = wk.rollup || {};
      maxTss = Math.max(maxTss, Number(rr.tss_total) || 0);
      peakKm = Math.max(peakKm, Number(rr.distance_km) || 0);
    });
    (data.weeks || []).forEach(function (week) {
      week.days.forEach(function (day) {
        var cls = 'rv-month-day';
        if (!day.in_month) cls += ' rv-month-day--out rv-month-day--thin';
        else if (futureEmpty(week)) cls += ' rv-month-day--thin';
        if (day.is_today) cls += ' rv-month-day--today';
        html.push('<div class="' + cls + '">');
        html.push(
          '<div class="rv-month-daynum">' +
          esc(String(parseInt(day.date.slice(-2), 10))) +
          (day.is_today ? '<span class="rv-month-today-chip">TODAY</span>' : '') +
          '</div>'
        );
        (day.items || []).forEach(function (item) {
          if (!monthItemMatches(item)) return;
          if (item.kind === 'race') {
            state.knownRaces.push({ name: item.name, race_date: day.date });
          }
          var stt = item.kind === 'race' ? 'race' : (item.draft || item.status === 'draft') ? 'draft' : (item.state || item.status);
          var skipped = stt === 'skipped';
          html.push(window.SessionCard.html({
            state: stt, kind: item.kind, subtype: item.run_subtype, typeLabel: item.type_label, kindLabel: item.kind_label, detailLabel: item.detail_label, name: item.name, subtitle: item.subtitle, resultLabel: item.result_label, date: day.date,
            plannedId: item.planned_id, workoutId: item.workout_id, raceId: item.race_id,
            source: item.kind === 'race' ? 'season' : (item.workout_source || item.source), sources: item.sources,
            durationMin: skipped ? null : item.duration_min,
            distanceKm: skipped || item.distance_km == null ? null : Number(item.distance_km),
            tss: skipped || item.tss == null ? null : Number(item.tss), approx: item.status !== 'done' && item.kind !== 'race',
            percent: item.percent, movedFrom: item.moved_from ? item.moved_from.label : null,
            planName: item.instead_of ? item.instead_of.name : (item.status === 'done' && item.plan_name && item.plan_name !== item.name ? item.plan_name : null),
            skipReason: item.skip_reason, priority: item.priority,
            brief: skipped ? null : (item.distance_km != null ? (Math.round(Number(item.distance_km) * 10) / 10) + ' km' : (item.duration_min ? Math.round(item.duration_min) + ' min' : null))
          }));
        });
        (day.ghosts || []).forEach(function (g) { html.push(window.SessionCard.ghostHtml(g)); });
        html.push('</div>');
      });
      var r = week.rollup || {};
      var tm = week.target_meta || {};
      var cap = '';
      var capTone = '';
      var km = Number(r.distance_km) || 0;
      html.push(
        '<div class="rv-month-week">' +
        '<span class="rv-mono rv-month-week-lines"><span>' + Math.round(r.tss_total || 0) + ' TSS</span><span>' + (Math.round(km * 10) / 10) + ' km</span></span>' +
        '</div>'
      );
    });
    html.push('</div>');
    html.push(miniMonthHtml(data));
    html.push(
      '<div class="rv-month-legend">' +
            '<label class="rv-key rv-key--toggle"><input type="checkbox" data-show-skipped-toggle' + (state.showSkipped ? ' checked' : '') + '> Show skipped</label></div>'
    );
    body.innerHTML = html.join('');
    bindMiniMonth(body);
    var skTog = body.querySelector('[data-show-skipped-toggle]');
    if (skTog) skTog.addEventListener('change', function () { state.showSkipped = skTog.checked; loadMonth(); });
    window.SessionCard.bind(body, {
      runIds: state.runIds,
      onSaved: function () { loadMonth(); },
      act: function (name, el) {
        var pid = el.getAttribute('data-planned-id');
        var post = function (u, m) {
          csrfFetch(u, { method: m, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: m === 'POST' ? '{}' : undefined })
            .then(function (r) { if (!r.ok) throw new Error('save'); loadMonth(); })
            .catch(function () { toast('Could not update session'); });
        };
        if (name === 'keep') post('/api/plan/drafts/' + encodeURIComponent(pid) + '/accept', 'POST');
        else if (name === 'discard') post('/api/planned-sessions/' + encodeURIComponent(pid), 'DELETE');
        else if (name === 'skip') post('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', 'POST');
        else window.SessionCard.open(el, { runIds: state.runIds, onSaved: function () { loadMonth(); } });
      }
    });
  }

  /* #2383 phone month: seven equal columns, day number + up to three dots + race mark. Closed = current week only. */
  var DOT_KIND = { run: 'Run', quality: 'Quality run', support: 'Strength', race: 'Race' };
  function dotKind(item) {
    if (item.kind === 'race') return 'race';
    var lbl = String(item.kind_label || item.type_label || item.kind || '').toLowerCase();
    if (/strength|plyo|mobility|support|lift/.test(lbl)) return 'support';
    if (/interval|tempo|quality|threshold/.test(lbl) || item.kind === 'quality_run') return 'quality';
    return 'run';
  }
  function miniMonthHtml(data) {
    var today = todayISO();
    var thisMon = mondayISO(today);
    var h = ['<div class="rv-mini" id="v2-mini-month" data-open="' + (state.miniOpen ? '1' : '0') + '">'];
    h.push('<div class="rv-mini-grid" role="group" aria-label="Month, tap a day to jump to it in the list">');
    ['M', 'T', 'W', 'T', 'F', 'S', 'S'].forEach(function (d, i) {
      h.push('<span class="rv-mini-head" aria-hidden="true">' + d + '</span>');
    });
    (data.weeks || []).forEach(function (week) {
      var isCur = (week.days || []).some(function (d) { return d.date === today; }) ||
        ((week.days && week.days[0]) ? week.days[0].date === thisMon : false);
      week.days.forEach(function (day) {
        var items = (day.items || []).filter(function (it) { return it.status !== 'skipped' && it.state !== 'skipped'; });
        var kinds = items.map(dotKind);
        var race = kinds.indexOf('race') >= 0;
        var names = items.map(function (it) { return it.kind_label || it.type_label || it.name || 'Session'; });
        var d = new Date(day.date + 'T00:00:00');
        var spoken = d.toLocaleDateString('en', { weekday: 'long', day: 'numeric', month: 'long' }) +
          (day.is_today ? ', today' : '') + ': ' +
          (items.length ? items.length + (items.length === 1 ? ' session, ' : ' sessions, ') + names.join(', ') + (race ? ', race day' : '') : 'no sessions');
        var cls = 'rv-mini-day' + (day.in_month ? '' : ' is-out') + (day.is_today ? ' is-today' : '') + (race ? ' is-race' : '') + (isCur ? ' is-cur' : '');
        var dots = kinds.slice(0, 3).map(function (k) { return '<i class="rv-mini-dot rv-mini-dot--' + k + '" aria-hidden="true"></i>'; }).join('');
        h.push('<button type="button" class="' + cls + '" data-mini-date="' + esc(day.date) + '" aria-label="' + esc(spoken) + '">' +
          '<span class="rv-mini-num" aria-hidden="true">' + esc(String(parseInt(day.date.slice(-2), 10))) + '</span>' +
          '<span class="rv-mini-dots" aria-hidden="true">' + dots + '</span>' +
          (race ? '<span class="rv-mini-race" aria-hidden="true">R</span>' : '') + '</button>');
      });
    });
    h.push('</div><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm rv-mini-toggle" id="v2-mini-toggle" aria-expanded="' + (state.miniOpen ? 'true' : 'false') + '" aria-controls="v2-mini-month">' +
      (state.miniOpen ? 'Show this week only' : 'Show whole month') + '</button></div>');
    return h.join('');
  }
  function bindMiniMonth(body) {
    var mini = body.querySelector('#v2-mini-month');
    if (!mini) return;
    var tg = mini.querySelector('#v2-mini-toggle');
    tg.addEventListener('click', function () {
      state.miniOpen = !state.miniOpen;
      mini.setAttribute('data-open', state.miniOpen ? '1' : '0');
      tg.setAttribute('aria-expanded', state.miniOpen ? 'true' : 'false');
      tg.textContent = state.miniOpen ? 'Show this week only' : 'Show whole month';
    });
    mini.querySelectorAll('[data-mini-date]').forEach(function (b) {
      b.addEventListener('click', function () { jumpToDay(b.getAttribute('data-mini-date')); });
    });
  }
  function jumpToDay(date) {
    var ws = mondayISO(date);
    var go = function () {
      var el = document.querySelector('#v2-list-body [data-day="' + date + '"]') || document.getElementById('week-' + ws);
      if (!el) return;
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      if (el.focus) el.focus({ preventScroll: true });
    };
    if (state.expandedWeeks[ws] && document.getElementById('week-' + ws)) return go();
    state.expandedWeeks[ws] = true;
    var p = fetchWeek(ws);
    (p && p.then ? p : Promise.resolve()).then(function () { setTimeout(go, 0); });
  }

  document.addEventListener('plan:changed', function () { loadMonth(); });
  document.addEventListener('plan:log-it', function (ev) {
    if (ev.detail && ev.detail.plannedId) { ev.preventDefault(); logItLate(ev.detail.plannedId); }
  });
  function loadMonth() {
    var body = document.getElementById('v2-month-body');
    sectionLoading(body, 'Loading month…');
    var seq = ++state.monthSeq;
    if (monthCtrl) monthCtrl.abort();
    monthCtrl = new AbortController();
    fetch('/api/training/month?month=' + encodeURIComponent(state.month) + (state.showSkipped ? '&include_skipped=1' : ''), { signal: monthCtrl.signal })
      .then(function (r) { if (!r.ok) throw new Error('Month failed'); return r.json(); })
      .then(function (data) {
        if (seq !== state.monthSeq) return;
        renderMonth(data);
      })
      .catch(function (e) {
        if (e && e.name === 'AbortError') return;
        if (seq !== state.monthSeq) return;
        sectionError(body, 'Could not load month board.');
      });
  }

  var MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  var WEEKDAYS_SHORT = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];

  function isoParts(iso) {
    var p = String(iso || '').slice(0, 10).split('-');
    return { y: parseInt(p[0], 10), m: parseInt(p[1], 10), d: parseInt(p[2], 10) };
  }

  function fmtDayMonth(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso;
    return p.d + ' ' + MONTHS_SHORT[p.m - 1];
  }

  function weekdayIndex(iso) {
    var p = isoParts(iso);
    var t = Date.UTC(p.y, p.m - 1, p.d);
    return new Date(t).getUTCDay();
  }

  function fmtWeekRange(start, end) {
    var a = isoParts(start);
    var b = isoParts(end || start);
    if (!a.m) return start;
    if (a.m === b.m) return a.d + ' – ' + b.d + ' ' + MONTHS_SHORT[a.m - 1];
    return a.d + ' ' + MONTHS_SHORT[a.m - 1] + ' – ' + b.d + ' ' + MONTHS_SHORT[b.m - 1];
  }

  function topRoundRect(x, y, w, h, r, fill) {
    if (h <= 0) return '';
    if (r > h) r = h;
    if (r > w / 2) r = w / 2;
    return '<path d="M' + x + ',' + (y + h) + ' L' + x + ',' + (y + r) +
      ' Q' + x + ',' + y + ' ' + (x + r) + ',' + y +
      ' L' + (x + w - r) + ',' + y +
      ' Q' + (x + w) + ',' + y + ' ' + (x + w) + ',' + (y + r) +
      ' L' + (x + w) + ',' + (y + h) + ' Z" fill="' + fill + '"/>';
  }

  function isVolumeRaceItem(r) {
    var typ = String((r && r.race_type) || '').toLowerCase();
    var role = String((r && r.role) || '').toLowerCase();
    if (typ === 'checkpoint') return false;
    if (role === 'long_run') return false;
    return true;
  }

  function chartRace(wk) {
    var tss = Number(wk && wk.tss_race) || 0;
    var name = '';
    var we = (wk && wk.week_end) || (wk && wk.week_start) || '';
    (((wk && wk.race_items) || [])).forEach(function (r) {
      if (!isVolumeRaceItem(r)) return;
      var rd = r.race_date || '';
      var inWeek = rd && wk.week_start && rd >= wk.week_start && rd <= we;
      if (!inWeek) return;
      var rt = Number(r.tss);
      if (!isFinite(rt) || rt <= 0) return;
      tss = Math.max(tss, rt);
      if (!name && r.name) name = r.name;
    });
    return { tss: tss, name: name };
  }

  function paintChartLegend(weeks, uniformTarget) {
    var el = document.getElementById('v2-chart-legend');
    if (!el) return;
    var hasLift = weeks.some(function (w) {
      return ((w.tss_strength || 0) + (w.tss_support_other || 0)) > 0;
    });
    var hasRace = weeks.some(function (w) { return chartRace(w).tss > 0; });
    function swatch(color, label) {
      return '<span class="rv-key"><i class="rv-swatch" style="background:' + color + '"></i>' + label + '</span>';
    }
    var keys = [swatch('#1f3b8a', 'Run TSS')];
    if (hasLift) keys.push(swatch('#8b6fe0', 'Lift TSS'));
    if (hasRace) keys.push(swatch('#d4e400', 'Race'));
    var tLabel = uniformTarget != null ? ('Target ' + Math.round(uniformTarget)) : 'Target';
    keys.push('<span class="rv-key"><i class="rv-swatch rv-swatch--target"></i>' + tLabel + '</span>');
    el.innerHTML = keys.join('');
  }

  function drawChart(weeks) {
    var el = document.getElementById('v2-chart-body');
    if (!el) return;
    if (!weeks.length) {
      sectionError(el, 'No weekly data yet.');
      return;
    }
    if (weeks.length > 9) weeks = weeks.slice(-9);
    var LEFT = 60;
    var RIGHT = 1140;
    var BASE = 200;
    var TOP = 24;
    var PLOT = BASE - TOP;
    var BAR_W = 48;
    var n = weeks.length;
    var SLOT = (RIGHT - LEFT) / n;
    var thisMon = mondayISO(todayISO());
    var maxTss = 1;
    var targetVals = [];
    weeks.forEach(function (w) {
      var total = Number(w.tss_total) || 0;
      var planned = Number(w.planned_tss) || 0;
      var target = Number(w.target_tss);
      if (total > maxTss) maxTss = total;
      if (planned > maxTss) maxTss = planned;
      if (w.target_tss != null && isFinite(target) && target > 0) {
        targetVals.push(target);
        if (target > maxTss) maxTss = target;
      }
    });
    maxTss = Math.max(1, maxTss * 1.12);
    var uniform = targetVals.length === n && targetVals.every(function (t) { return t === targetVals[0]; });
    var uniformTarget = uniform ? targetVals[0] : null;
    function yTss(v) { return BASE - (v / maxTss) * PLOT; }
    function cx(i) { return LEFT + SLOT * (i + 0.5); }
    function r1(v) { return Math.round(v * 10) / 10; }

    var currentIdx = -1;
    var overCount = 0;
    var raceWeekIso = '';
    var raceWeekTss = 0;
    weeks.forEach(function (wk, i) {
      if (wk.week_start === thisMon || wk.partial) currentIdx = i;
      var total = Number(wk.tss_total) || 0;
      var tgt = Number(wk.target_tss);
      if (wk.target_tss != null && isFinite(tgt) && total > tgt) overCount += 1;
      var rt = chartRace(wk).tss;
      if (rt > raceWeekTss) {
        raceWeekTss = rt;
        raceWeekIso = wk.week_start;
      }
    });
    if (currentIdx < 0) currentIdx = n - 1;
    paintChartLegend(weeks, uniformTarget);

    var aria = 'Weekly TSS for ' + n + ' weeks';
    if (uniformTarget != null) aria += ', target ' + Math.round(uniformTarget);
    if (overCount) aria += ', ' + overCount + ' week' + (overCount === 1 ? '' : 's') + ' over target';
    if (raceWeekIso) aria += ', race week ' + fmtDayMonth(raceWeekIso);

    var parts = ['<svg viewBox="0 0 1160 240" style="width:100%;height:auto;display:block" role="img" aria-label="' + esc(aria) + '">'];
    if (currentIdx >= 0) {
      var shW = SLOT - 16;
      var shX = cx(currentIdx) - shW / 2;
      parts.push('<rect x="' + r1(shX) + '" y="14" width="' + r1(shW) + '" height="222" rx="10" fill="#f3f6fd"/>');
    }
    parts.push('<line x1="' + LEFT + '" y1="' + BASE + '" x2="' + RIGHT + '" y2="' + BASE + '" stroke="#dfe5f1"/>');
    if (uniformTarget != null) {
      var ty = yTss(uniformTarget);
      parts.push('<line x1="' + LEFT + '" y1="' + r1(ty) + '" x2="' + RIGHT + '" y2="' + r1(ty) + '" stroke="#0b1530" stroke-width="1.4" stroke-dasharray="6 5"/>');
      parts.push('<text x="' + RIGHT + '" y="' + r1(ty - 6) + '" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="12" fill="#0b1530">' + Math.round(uniformTarget) + '</text>');
    }

    weeks.forEach(function (wk, i) {
      var run = Number(wk.tss_run) || 0;
      var lift = (Number(wk.tss_strength) || 0) + (Number(wk.tss_support_other) || 0);
      var total = Number(wk.tss_total);
      if (!isFinite(total)) total = run + lift;
      var planned = Number(wk.planned_tss) || 0;
      var target = Number(wk.target_tss);
      var hasTarget = wk.target_tss != null && isFinite(target) && target > 0;
      var race = chartRace(wk);
      var raceTss = Math.min(race.tss, run);
      var runOnly = Math.max(0, run - raceTss);
      var x = cx(i) - BAR_W / 2;
      var plannedOnly = total <= 0 && planned > 0;
      if (!uniform && hasTarget) {
        var segW = SLOT - 16;
        var segX = cx(i) - segW / 2;
        var sty = yTss(target);
        parts.push('<line x1="' + r1(segX) + '" y1="' + r1(sty) + '" x2="' + r1(segX + segW) + '" y2="' + r1(sty) + '" stroke="#0b1530" stroke-width="1.4" stroke-dasharray="6 5"/>');
      }
      if (plannedOnly) {
        var ph = Math.max(4, (planned / maxTss) * PLOT);
        parts.push('<rect x="' + r1(x) + '" y="' + r1(BASE - ph) + '" width="' + BAR_W + '" height="' + r1(ph) + '" rx="5" fill="#f8faff" stroke="#8ba7e6" stroke-width="2" stroke-dasharray="5 4"/>');
      } else if (total <= 0) {
        parts.push('<rect x="' + r1(x) + '" y="' + (BASE - 4) + '" width="' + BAR_W + '" height="4" rx="2" fill="#eef1f7"/>');
      } else {
        var stack = [];
        if (runOnly > 0) stack.push({ tss: runOnly, fill: '#1f3b8a', race: false });
        if (raceTss > 0) stack.push({ tss: raceTss, fill: '#d4e400', race: true, name: race.name });
        if (lift > 0) stack.push({ tss: lift, fill: '#8b6fe0', race: false });
        if (!stack.length) stack.push({ tss: total, fill: '#1f3b8a', race: false });
        var cursor = BASE;
        stack.forEach(function (seg, si) {
          var h = (seg.tss / maxTss) * PLOT;
          var y = cursor - h;
          var top = si === stack.length - 1;
          if (top) parts.push(topRoundRect(r1(x), r1(y), BAR_W, r1(h), 5, seg.fill));
          else parts.push('<rect x="' + r1(x) + '" y="' + r1(y) + '" width="' + BAR_W + '" height="' + r1(h) + '" fill="' + seg.fill + '"/>');
          if (seg.race && h >= 22) {
            parts.push('<text class="rv-vol-racelabel" x="' + r1(cx(i)) + '" y="' + r1(y + h / 2 + 4) + '" text-anchor="middle" font-size="12" font-weight="800" fill="#4a5200" pointer-events="none">RACE</text>');
          }
          cursor = y;
        });
      }
      var labelVal;
      var labelFill;
      var labelY;
      if (plannedOnly) {
        labelVal = Math.round(planned);
        labelFill = '#1f3b8a';
        labelY = yTss(planned) - 7;
      } else if (total <= 0) {
        labelVal = 0;
        labelFill = '#8792a8';
        labelY = BASE - 7;
      } else {
        labelVal = Math.round(total);
        labelFill = '#0b1530';
        labelY = yTss(total) - 7;
      }
      parts.push('<text class="rv-vol-vallabel" x="' + r1(cx(i)) + '" y="' + r1(labelY) + '" font-family="JetBrains Mono, monospace" font-size="12" font-weight="600" text-anchor="middle" fill="' + labelFill + '">' + labelVal + '</text>');
    });

    weeks.forEach(function (wk, i) {
      var isCur = i === currentIdx;
      parts.push(
        '<text x="' + r1(cx(i)) + '" y="224" font-family="JetBrains Mono, monospace" font-size="12" fill="' +
        (isCur ? '#0b1530' : '#56627f') + '"' + (isCur ? ' font-weight="700"' : '') +
        ' text-anchor="middle">' + esc(fmtDayMonth(wk.week_start)) + '</text>'
      );
      var total = Number(wk.tss_total) || 0;
      var planned = Number(wk.planned_tss) || 0;
      var target = Number(wk.target_tss);
      var hasTarget = wk.target_tss != null && isFinite(target) && target > 0;
      var over = hasTarget && total > target;
      var under = hasTarget && total > 0 && total <= target;
      var race = chartRace(wk);
      var shown = total > 0 ? total : planned;
      var status = over ? ', over target' : (under ? ', under target' : (total <= 0 && planned > 0 ? ', planned' : ''));
      var ariaWeek = 'Week of ' + fmtDayMonth(wk.week_start) + ', ' + Math.round(shown) + ' TSS' + status;
      var title = fmtWeekRange(wk.week_start, wk.week_end);
      title += ', ' + Math.round(total) + ' TSS';
      if (hasTarget) {
        var pct = target > 0 ? Math.round((total / target) * 100) : 0;
        title += ', ' + pct + '% of ' + Math.round(target) + ' target';
      }
      if (race.name) title += ', ' + race.name;
      var hitW = SLOT - 4;
      var hitX = cx(i) - hitW / 2;
      parts.push(
        '<rect tabindex="0" role="button" aria-label="' + esc(ariaWeek) + '" x="' + r1(hitX) +
        '" y="14" width="' + r1(hitW) + '" height="222" fill="transparent" data-week="' + esc(wk.week_start) +
        '"><title>' + esc(title) + '</title></rect>'
      );
    });
    parts.push('</svg>');
    el.innerHTML = parts.join('');
    el.querySelectorAll('[data-week]').forEach(function (node) {
      function jump() {
        var ws = node.getAttribute('data-week');
        expandWeek(ws, true);
      }
      node.addEventListener('click', jump);
      node.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); jump(); } });
    });
  }

  function mondayISO(iso) {
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    var d = new Date(iso + 'T00:00:00Z');
    var wd = d.getUTCDay();
    var back = wd === 0 ? 6 : wd - 1;
    return add ? add(iso, -back) : iso;
  }

  function newestTwoMondays() {
    var thisMon = mondayISO(todayISO());
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    return [thisMon, add ? add(thisMon, -7) : thisMon];
  }

  function loadChart() {
    var el = document.getElementById('v2-chart-body');
    sectionLoading(el, 'Loading chart…');
    var end = todayISO();
    var fromW = window.AppCommon && window.AppCommon.addDaysISO
      ? window.AppCommon.addDaysISO(mondayISO(end), -7 * 8)
      : end;
    var seq = ++state.chartSeq;
    if (chartCtrl) chartCtrl.abort();
    chartCtrl = new AbortController();
    var timer = setTimeout(function () { chartCtrl.abort(); }, 25000);
    fetch('/api/weekly-rollup?from=' + encodeURIComponent(fromW) + '&to=' + encodeURIComponent(end), { signal: chartCtrl.signal })
      .then(function (r) { if (!r.ok) throw new Error('chart'); return r.json(); })
      .then(function (data) {
        clearTimeout(timer);
        if (seq !== state.chartSeq) return;
        var weeks = (data && data.weeks) || [];
        state.chartWeeks = weeks.slice();
        state.rollupsByWeek = {};
        weeks.forEach(function (w) { state.rollupsByWeek[w.week_start] = w; });
        if (data.upcoming_races && data.upcoming_races.length) {
          state.upcomingRaces = data.upcoming_races;
          state.nextRace = data.upcoming_races[0];
          state.raceLine = data.upcoming_races[0].name;
        } else if (data.next_race && data.next_race.name) {
          state.upcomingRaces = [data.next_race];
          state.nextRace = data.next_race;
          state.raceLine = data.next_race.name;
        } else {
          state.upcomingRaces = [];
          state.nextRace = null;
          state.raceLine = '';
        }
        state.blockStart = data.block_start || null;
        if (state.range === 'block' && !state.blockStart) {
          state.range = '8w';
          writeQuery();
        }
        renderFilters();
        paintSubtitle(null);
        drawChart(weeks);
        state.listReady = true;
        paintList();
      })
      .catch(function (e) {
        clearTimeout(timer);
        if (seq !== state.chartSeq) return;
        state.listReady = true;
        sectionError(el, e && e.name === 'AbortError' ? 'Chart timed out — try again.' : 'Could not load weekly volume.');
      });
  }

  function listRange() {
    var mondays = newestTwoMondays();
    var from = mondays[mondays.length - 1];
    var end = todayISO();
    return { from: from, to: end };
  }

  function entryType(entry) {
    var t = (entry.type || '').toLowerCase();
    if (entry.row_kind === 'missed_plan') return 'missed';
    if (t.indexOf('race') >= 0 || (entry.run_subtype || '').toLowerCase() === 'race' || entry.race_id) return 'race';
    if (t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0 || t.indexOf('plyo') >= 0 || t.indexOf('mobility') >= 0) return 'strength';
    var sub = (entry.run_subtype || '').toLowerCase();
    if (sub === 'tempo' || sub === 'interval' || sub === 'threshold') return 'quality';
    return 'easy';
  }

  function typeMatches(entry) {
    return filterAllows(entryType(entry));
  }

  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function fmtHms(sec) {
    if (sec == null || sec === '') return null;
    sec = Math.round(Number(sec));
    if (!isFinite(sec) || sec < 0) return null;
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    return h + ':' + pad2(m) + ':' + pad2(s);
  }

  function fmtMins(sec) {
    if (sec == null || sec === '') return null;
    var n = Math.round(Number(sec) / 60);
    if (!isFinite(n)) return null;
    return window.RvWords ? window.RvWords.duration(n) : n + ' min';
  }

  function fmtPaceSpk(spk) {
    if (!spk) return null;
    var total = Math.round(spk);
    var m = Math.floor(total / 60);
    var s = total % 60;
    return m + ':' + pad2(s) + ' /km';
  }

  function fmtKm(km) {
    if (km == null || km === '') return null;
    var n = Number(km);
    if (!isFinite(n)) return null;
    return n.toFixed(1) + ' km';
  }

  function isLogged(entry) {
    return entry.row_kind !== 'missed_plan' && String(entry.id || '').indexOf('plan:') !== 0;
  }

  function isRunType(entry) {
    return (entry.type || '').toLowerCase().indexOf('run') >= 0;
  }

  function isStrengthType(entry) {
    var t = (entry.type || '').toLowerCase();
    return t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0 || t.indexOf('gym') >= 0;
  }

  function phaseLabel(raw) {
    if (!raw) return '';
    return String(raw).replace(/_/g, '-').replace(/\s+/g, ' ').trim();
  }

  function sourceMark(kind, label) {
    return '<span class="rv-src-mark rv-src-mark--' + kind + '" title="' + esc(label) + '" aria-label="' + esc(label) + '"></span>';
  }

  function knownRaces(roll) {
    var seen = {};
    var out = [];
    function add(r) {
      if (!r) return;
      var name = r.name || '';
      var when = r.race_date || '';
      var key = when + '|' + name;
      if (!name && !when) return;
      if (seen[key]) return;
      seen[key] = 1;
      out.push({ name: name, race_date: when });
    }
    ((roll && roll.race_items) || []).forEach(add);
    Object.keys(state.rollupsByWeek || {}).forEach(function (ws) {
      (((state.rollupsByWeek[ws] || {}).race_items) || []).forEach(add);
    });
    (state.knownRaces || []).forEach(add);
    return out;
  }

  function isRaceLike(entry, roll) {
    var t = (entry.type || '').toLowerCase();
    if (t.indexOf('race') >= 0) return true;
    if ((entry.run_subtype || '').toLowerCase() === 'race') return true;
    var title = (entry.title || '').toLowerCase();
    return knownRaces(roll).some(function (r) {
      var n = String(r.name || '').toLowerCase();
      if (!n) return false;
      return r.race_date === entry.date && title.indexOf(n) >= 0;
    });
  }

  function headerPlannedTss(roll, entries) {
    var we = roll.week_end || '';
    if (we && we < todayISO()) return 0;
    var n = Number(roll.planned_tss_training) || 0;
    ((roll && roll.race_items) || []).forEach(function (r) {
      if (r.tss == null || r.tss_source === 'logged') return;
      var logged = (entries || []).some(function (e) {
        return isLogged(e) && e.date === r.race_date;
      });
      if (!logged) n += Number(r.tss) || 0;
    });
    return n;
  }

  function badgeChips(entry, roll) {
    var chips = [];
    var missed = entry.row_kind === 'missed_plan';
    if (missed) {
      chips.push('<span class="rv-chip rv-chip--missed">PLANNED, NOT DONE</span>');
      return chips.join('');
    }
    if (entry.row_kind === 'skipped_plan') return '';
    if (entry.has_strava) chips.push(sourceMark('strava', 'Strava'));
    if (entry.is_stryd_synced || entry.has_stryd) chips.push(sourceMark('stryd', 'Stryd'));
    if (isStrengthType(entry)) {
      chips.push('<span class="rv-chip rv-chip--who-support">STRENGTH</span>');
    }
    if (isRaceLike(entry, roll)) {
      chips.push('<span class="rv-chip rv-chip--race-flag">RACE</span>');
    } else if (entry.plan_match) {
      // note line is appended by planNoteLine() under the metrics
    } else if (
      isStrengthType(entry) &&
      (entry.source || '') === 'manual' &&
      entry.id &&
      String(entry.id).indexOf('plan:') !== 0
    ) {
      chips.push('<span class="rv-chip rv-chip--warn">UNPLANNED · TYPED AT THE GYM</span>');
    }
    if (entry.speed_signal != null) {
      chips.push('<span class="rv-chip rv-chip--warn">HARD EFFORT · SPEED SIGNAL</span>');
    }
    return chips.join('');
  }

  function planNoteLine(entry) {
    var pm = entry.plan_match;
    if (!pm || entry.row_kind === 'missed_plan' || entry.row_kind === 'skipped_plan') return '';
    var name = pm.planned_name || pm.name || '';
    if (!name) return '';
    var src = String(pm.source || pm.plan_source || 'coach').toLowerCase();
    return '<div class="rv-session-note">counts for ' + esc(name) + (src === 'coach' ? ' (coach)' : '') + '</div>';
  }

  function typeDot(entry) {
    if (entry.row_kind === 'missed_plan') return '<span class="rv-session-dot rv-session-dot--missed" aria-hidden="true"></span>';
    if (isStrengthType(entry) || (entry.type || '').toLowerCase().indexOf('plyo') >= 0 || (entry.type || '').toLowerCase().indexOf('mobility') >= 0) {
      return '<span class="rv-session-dot rv-session-dot--support" aria-hidden="true"></span>';
    }
    return '<span class="rv-session-dot rv-session-dot--run" aria-hidden="true"></span>';
  }

  function sessionMeta(entry) {
    var missed = entry.row_kind === 'missed_plan';
    if (missed) {
      var bits = [];
      if (entry.exercise_count) bits.push(esc(entry.exercise_count + ' exercises'));
      if (entry.tss != null) bits.push(esc(Math.round(entry.tss) + ' TSS planned'));
      return bits.join(' · ');
    }
    var tpe = (entry.type || '').toLowerCase();
    var strength = isStrengthType(entry) || tpe.indexOf('plyo') >= 0 || tpe.indexOf('mobility') >= 0;
    if (strength) {
      var sbits = [];
      var mins = fmtMins(entry.duration_seconds);
      if (mins) sbits.push(esc(mins));
      if (entry.sets_summary) sbits.push(esc(entry.sets_summary));
      else {
        if (entry.exercise_count) sbits.push(esc(entry.exercise_count + ' exercises'));
        if (entry.set_count) sbits.push(esc(entry.set_count + ' sets'));
      }
      return sbits.join(' · ');
    }
    var rbits = [];
    var dur = fmtHms(entry.duration_seconds);
    if (dur) rbits.push('<b>' + esc(dur) + '</b>');
    var km = fmtKm(entry.distance_km);
    if (km) rbits.push('<b>' + esc(km) + '</b>');
    var pace = fmtPaceSpk(entry.average_pace_seconds_per_km);
    if (pace) rbits.push(esc(pace));
    if (entry.avg_power) rbits.push(esc(Math.round(entry.avg_power) + ' W'));
    if (entry.avg_hr) rbits.push(esc('HR ' + Math.round(entry.avg_hr)));
    return rbits.join(' · ');
  }

  function paintSubtitle() { /* #2381: subtitle is the shared page frame (page-frame.js) */ }

  function prefillFromPlanned(entry) {
    var structure = entry.planned_structure || {};
    var exercises = structure.exercises || [];
    return {
      planned_id: (entry.plan_match && entry.plan_match.planned_id) || String(entry.id || '').replace('plan:', ''),
      name: entry.title || (entry.plan_match && entry.plan_match.planned_name) || 'Session',
      workout_type: entry.type || 'run',
      workout_date: entry.date,
      duration_seconds: entry.duration_seconds || null,
      exercises_json: exercises,
    };
  }

  function findEntryByPlanId(pid) {
    return state.entriesByPlanId[pid] || null;
  }

  function matchPlanned(pid, workoutId) {
    return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/match', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ workout_id: workoutId }),
    });
  }

  function logItLate(pid, entry) {
    entry = entry || findEntryByPlanId(pid) || {};
    var pre = prefillFromPlanned(entry);
    pre.planned_id = pid || pre.planned_id;
    var tpe = (pre.workout_type || '').toLowerCase();
    if (window.V2StrengthDrawer && window.V2StrengthDrawer.isStrengthType(tpe)) {
      window.V2StrengthDrawer.openEdit(null, {
        name: pre.name,
        workout_date: pre.workout_date,
        duration_seconds: pre.duration_seconds,
        exercises_json: pre.exercises_json,
        planned_id: pre.planned_id,
        workout_type: tpe.indexOf('plyo') >= 0 ? 'plyo' : 'strength',
      });
      return;
    }
    var body = {
      name: pre.name,
      workout_date: pre.workout_date,
      workout_type: pre.workout_type || 'run',
      duration_seconds: pre.duration_seconds,
    };
    csrfFetch('/api/workouts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify(body),
    })
      .then(function (r) { if (!r.ok) throw new Error('create'); return r.json(); })
      .then(function (w) {
        return matchPlanned(pre.planned_id, w.id).then(function () { return w; });
      })
      .then(function (w) {
        var ws = mondayISO(pre.workout_date || todayISO());
        fetchWeek(ws, { force: true });
        refreshWeekRollup(ws);
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: w.id, kind: w.workout_type || '', runIds: state.runIds.concat([w.id]) });
      })
      .catch(function () { toast('Could not open late log'); });
  }

  function renderSessionRow(entry, highlight, roll) {
    roll = roll || state.rollupsByWeek[mondayISO(entry.date)] || {};
    var missed = entry.row_kind === 'missed_plan';
    var skipped = entry.row_kind === 'skipped_plan';
    var tpe = (entry.type || '').toLowerCase();
    var run = isRunType(entry) && !missed && !skipped;
    var str = !missed && !skipped && window.V2StrengthDrawer && window.V2StrengthDrawer.isStrengthType(tpe);
    var race = isRaceLike(entry, roll);
    var rowCls = 'rv-session-row';
    if (missed) rowCls += ' rv-session-row--missed';
    if (skipped) rowCls += ' rv-session-row--skipped';
    if (highlight) rowCls += ' rv-session-row--today';
    if (race) rowCls += ' rv-session-row--race';
    if (run || str) rowCls += ' rv-session-row--clickable';
    var day = isoParts(entry.date).d;
    var wd = WEEKDAYS_SHORT[weekdayIndex(entry.date)] || '';
    var meta = sessionMeta(entry);
    var attrs = (run || str)
      ? ' data-run-id="' + esc(entry.id) + '" data-workout-type="' + esc(entry.type || '') + '" tabindex="0" role="group" aria-label="' + esc(entry.name || entry.type || 'Session') + ', open details"'
      : '';
    var feel = '';
    if (!missed && !skipped && entry.id && String(entry.id).indexOf('plan:') !== 0) {
      var isRun = isRunType(entry) ? '1' : '0';
      var subtype = entry.run_subtype || inferSubtype(entry);
      var rpe = entry.session_effort != null ? String(entry.session_effort) : '';
      feel = '<span class="rv-list-feel" data-feel-id="' + esc(entry.id) +
        '" data-is-run="' + isRun +
        '" data-run-subtype="' + esc(subtype) +
        '" data-rpe="' + esc(rpe) + '"></span>';
    }
    // #2132: strength rows carry the static strength type pill where run rows have theirs.
    var strPill = (str && feel) ? '<span class="rv-tag-pill rv-tag-pill--type rv-tag-pill--strength" data-strength-type-pill>Strength</span>' : '';
    var tssBlock;
    if (skipped) {
      tssBlock = '<span class="rv-session-tss-block"><span class="rv-skip-label">' + esc(skipLabelText(entry)) + '</span>' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-plan-unskip="' + esc(planIdOf(entry)) + '" data-week="' + esc(mondayISO(entry.date)) + '">Unskip</button></span>';
    } else if (missed) {
      var pid = (entry.plan_match && entry.plan_match.planned_id) || String(entry.id).replace('plan:', '');
      tssBlock =
        '<div class="rv-missed-actions">' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-log-late="' + esc(pid) + '">Log it late</button>' +
        '<select class="rv-skip-reason" data-skip-reason="' + esc(pid) + '" aria-label="Skip reason">' +
        '<option value="">Reason (optional)</option><option value="sick">Sick</option>' +
        '<option value="travel">Travel</option><option value="coach_changed">Coach changed it</option>' +
        '<option value="other">Other</option></select>' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-plan-skip="' + esc(pid) + '">Skip</button>' +
        '</div><span class="rv-session-tss-block" aria-hidden="true"></span>';
    } else {
      tssBlock =
        '<span class="rv-session-tss-block"><span class="rv-session-tss">' +
        (entry.tss != null ? Math.max(0, Math.round(entry.tss)) + ' <span class="rv-session-tss-unit">TSS</span>' : (str ? '<span class="rv-session-tss-unit">needs RPE</span>' : '')) +
        '</span></span>';
    }
    return (
      '<div class="' + rowCls + '"' + attrs + ' data-day="' + esc(entry.date) + '">' +
      '<span class="rv-session-date"><span class="rv-session-day">' + esc(String(day)) + '</span><span class="rv-session-wd">' + esc(wd) + '</span></span>' +
      '<div class="rv-session-main">' +
      '<div class="rv-session-title-row"><strong class="rv-session-title">' + esc(entry.display_name || entry.title || 'Session') + '</strong>' + badgeChips(entry, roll) + '</div>' +
      (entry.display_subtitle ? '<div class="rv-session-note">' + esc(entry.display_subtitle) + '</div>' : '') +
      (meta ? '<div class="rv-session-metrics">' + meta + '</div>' : '') +
      planNoteLine(entry) +
      '</div><div class="rv-session-right">' + strPill + feel + tssBlock + '</div></div>'
    );
  }

  function fmtSignedDelta(n) {
    var v = Math.round(Number(n) || 0);
    if (v > 0) return '+' + v;
    if (v < 0) return '\u2212' + Math.abs(v);
    return '0';
  }

  function weekBarHtml(roll, entries, opts) {
    opts = opts || {};
    var ws = roll.week_start;
    var we = roll.week_end || weekEndISO(ws);
    var today = todayISO();
    var thisMon = mondayISO(today);
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    var lastMon = add ? add(thisMon, -7) : thisMon;
    var isCurrent = ws === thisMon;
    var isLast = ws === lastMon;
    var logged = (entries || []).filter(isLogged);
    var emptyCurrent = isCurrent && !logged.length;
    var tss = Number(roll.tss_total) || 0;
    var tssCls = 'rv-log-wkbar-big';
    if (emptyCurrent) tssCls += ' rv-log-wkbar-big--empty';
    var phase = phaseLabel(roll.phase);
    var races = knownRaces(roll).filter(function (r) {
      return r.race_date && r.race_date >= ws && r.race_date <= we;
    });
    var raceName = races.length ? races[0].name : '';
    var sub = [];
    if (isCurrent) sub.push('This week');
    else if (isLast) sub.push('Last week');
    if (phase) sub.push(esc(phase));
    if (raceName) sub.push(esc(raceName) + ' week');
    var planned = headerPlannedTss(roll, entries);
    var plannedCount = (entries || []).filter(function (e) { return !isLogged(e); }).length;
    if (emptyCurrent) {
      if (plannedCount) sub.push(plannedCount + ' planned, nothing logged yet');
      else sub.push('nothing logged yet');
    } else {
      var sc = roll.session_count != null ? Number(roll.session_count) : logged.length;
      if (sc) sub.push(sc + (sc === 1 ? ' session' : ' sessions'));
    }
    // #2133: done training only; the race is shown separately and only while it is still ahead.
    var trainDone = Math.max(0, (Number(roll.tss_total) || 0) - (Number(roll.tss_race) || 0));
    var raceAhead = 0;
    (roll.race_items || []).forEach(function (r) {
      if (r.tss == null || r.tss_source === 'logged' || !r.race_date || r.race_date < today) return;
      raceAhead += Number(r.tss) || 0;
    });
    if (!(roll.race_items || []).length && we >= today) raceAhead = Math.max(0, Number(roll.race_planned_tss) || 0);
    if (raceAhead > 0) {
      sub.push('done ' + Math.round(trainDone) + ' \u00b7 race ahead ' + Math.round(raceAhead));
    } else if ((isCurrent || ws > thisMon) && planned > 0 && !emptyCurrent) {
      sub.push('planned ' + Math.round(planned));
    }
    var kmHtml = '';
    if (!emptyCurrent && roll.distance_km) {
      kmHtml = '<div class="rv-log-wkbar-stat"><span class="rv-log-wkbar-mid">' +
        esc(Number(roll.distance_km).toFixed(1)) +
        '</span><span class="rv-log-wkbar-unit">km</span></div>';
    }
    var cls = 'rv-log-wkbar' + (emptyCurrent ? ' rv-log-wkbar--empty' : '');
    var title = isCurrent ? 'This week' : (isLast ? 'Last week' : '');
    var km = Number(roll.distance_km) || 0;
    var totals = emptyCurrent
      ? '<span class="rv-log-wkbar-sub">' + (plannedCount ? plannedCount + ' planned, nothing logged yet' : 'nothing logged yet') + '</span>'
      : '<span class="rv-log-wkbar-sub"><b class="rv-log-wkbar-mid">' + Math.round(tss) + '</b> TSS' +
        (km ? ' \u00b7 <b class="rv-log-wkbar-mid">' + esc(km.toFixed(1)) + '</b> km' : '') + '</span>';
    var inner =
      '<span class="rv-log-wkbar-left">' + (title ? '<b class="rv-log-wkbar-title">' + title + '</b>' : '') +
      '<span class="rv-log-wkbar-range">' + esc(fmtWeekRange(ws, we)) + '</span></span>' + totals;
    if (opts.collapsed) {
      return '<button type="button" class="' + cls + ' rv-week-collapsed" aria-expanded="false" data-expand-week="' + esc(ws) + '">' + inner + '</button>';
    }
    return '<div class="' + cls + '">' + inner + '</div>';
  }

  function plannedEmptyCard(entries) {
    var counts = { run: 0, mobility: 0, race: 0, strength: 0, plyo: 0 };
    entries.forEach(function (e) {
      var t = (e.type || '').toLowerCase();
      if (t.indexOf('race') >= 0) counts.race += 1;
      else if (t.indexOf('mobility') >= 0) counts.mobility += 1;
      else if (t.indexOf('plyo') >= 0) counts.plyo += 1;
      else if (t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0) counts.strength += 1;
      else counts.run += 1;
    });
    var chips = [];
    if (counts.run) chips.push('<span class="rv-chip rv-chip--who">' + counts.run + ' RUN</span>');
    if (counts.mobility) chips.push('<span class="rv-chip rv-chip--who-support">' + counts.mobility + ' MOBILITY</span>');
    if (counts.plyo) chips.push('<span class="rv-chip rv-chip--who-support">' + counts.plyo + ' PLYO</span>');
    if (counts.strength) chips.push('<span class="rv-chip rv-chip--who-support">' + counts.strength + ' STRENGTH</span>');
    if (counts.race) chips.push('<span class="rv-chip rv-chip--who-race">RACE</span>');
    return (
      '<div class="rv-planned-empty">' +
      '<span class="rv-chart-sub">' + entries.length + ' planned sessions, nothing logged yet</span>' +
      '<span class="rv-planned-empty-chips">' + chips.join('') + '</span>' +
      '<a class="rv-week-plan-link" href="/v2/training/plan">open in Plan</a></div>'
    );
  }

  function paintList() {
    state.entriesByPlanId = {};
    var el = document.getElementById('v2-list-body');
    if (!el) return;
    var weeks = (state.chartWeeks || []).slice().sort(function (a, b) {
      return (b.week_start || '').localeCompare(a.week_start || '');
    });
    if (!weeks.length) {
      var cachedKeys = Object.keys(state.weekCache);
      weeks = cachedKeys.sort().reverse().map(function (ws) {
        return state.rollupsByWeek[ws] || { week_start: ws, week_end: weekEndISO(ws) };
      });
    }
    var newest = newestTwoMondays();
    var maxTssView = 0;
    weeks.forEach(function (w) { maxTssView = Math.max(maxTssView, Number(w.tss_total) || 0); });
    var searching = !!state.search;
    if (searching) {
      weeks = (state.searchWeeks || []).slice().sort(function (a, b) {
        return (b.week_start || '').localeCompare(a.week_start || '');
      });
    }
    state.runIds = [];
    var loggedCount = 0;
    var today = todayISO();
    var highlightId = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (e.row_kind === 'missed_plan') {
          var pid = (e.plan_match && e.plan_match.planned_id) || String(e.id || '').replace('plan:', '');
          if (pid) state.entriesByPlanId[pid] = e;
        }
        if (isLogged(e)) {
          loggedCount += 1;
          if (e.date === today && highlightId == null) highlightId = e.id;
          if (highlightId == null) highlightId = e.id;
        }
        if (typeMatches(e) && isLogged(e) && isRunType(e)) state.runIds.push(String(e.id));
      });
    });
    paintSubtitle(loggedCount);
    var html = [];
    var shown = 0;
    weeks.forEach(function (roll, idx) {
      var ws = roll.week_start;
      var we = roll.week_end || weekEndISO(ws);
      var cache = state.weekCache[ws] || { loaded: false, entries: [], error: null };
      var entries = (cache.entries || []).filter(function (e) {
        if (!typeMatches(e)) return false;
        if (state.search && (e.title || '').toLowerCase().indexOf(state.search.toLowerCase()) < 0) return false;
        return true;
      });
      var expanded = searching || !!state.expandedWeeks[ws] || newest.indexOf(ws) !== -1;
      html.push('<section class="rv-week-block" id="week-' + esc(ws) + '" tabindex="-1">');
      html.push(weekBarHtml(roll, entries, { collapsed: !expanded, maxTss: maxTssView }));
      if (!expanded) {
        html.push('</section>');
        shown += 1;
        return;
      }
      if (state.weekInflight[ws] && !cache.loaded) {
        html.push('<p class="rv-section-state">Loading week…</p>');
      } else if (cache.error) {
        html.push(
          '<p class="rv-section-state" role="alert">Could not load this week. ' +
          '<button type="button" class="rv-btn rv-btn--secondary" data-retry-week="' + esc(ws) + '">Retry</button></p>'
        );
      } else {
        var logged = entries.filter(isLogged);
        var thisMon = mondayISO(todayISO());
        var emptyCurrent = ws === thisMon && !logged.length;
        if (emptyCurrent) {
          /* grey bar in weekBarHtml replaces the dashed planned-sessions card */
        } else if (logged.length) {
          var openAll = true;
          var visible = openAll ? entries : entries.slice(0, 3);
          html.push('<div class="rv-week-body"><div class="rv-week-sessions">');
          visible.forEach(function (entry) {
            html.push(renderSessionRow(entry, entry.id === highlightId, roll));
          });
          if (!openAll) {
            var rest = entries.slice(3);
            var restTss = 0;
            var restKm = 0;
            rest.forEach(function (e) {
              restTss += Number(e.tss) || 0;
              restKm += Number(e.distance_km) || 0;
            });
            html.push(
              '<button type="button" class="rv-week-more" data-week-more="' + esc(ws) + '">' +
              '<span>' + rest.length + ' more sessions this week</span>' +
              '<span class="rv-week-more-meta">' + Math.round(restTss) + ' TSS' +
              (restKm ? ' · ' + restKm.toFixed(1) + ' km' : '') + ' ›</span></button>'
            );
          }
          html.push('</div></div>');
        }
      }
      var skippedRows = (cache.skipped || []).filter(function (e) { return typeMatches(e); });
      if (!cache.error && skippedRows.length) {
        html.push('<div class="rv-week-skipped"><button type="button" class="rv-week-plan-link" aria-expanded="' + (state.openSkipped[ws] ? 'true' : 'false') +
          '" data-show-skipped="' + esc(ws) + '">' + skippedRows.length + ' skipped \u00b7 ' + (state.openSkipped[ws] ? 'hide' : 'show') + '</button>');
        if (state.openSkipped[ws]) {
          skippedRows.forEach(function (e) { html.push(renderSessionRow(e, false, roll)); });
        }
        html.push('</div>');
      }
      html.push('</section>');
      shown += 1;
      if (state.range === 'all' && !searching && idx === weeks.length - 1) {
        html.push('<div class="rv-older-sentinel" data-load-older-month="1" aria-hidden="true"></div>');
      }
    });
    if (!shown && !state.listReady) {
      sectionLoading(el, 'Loading sessions…');
      return;
    }
    if (!shown) {
      var inUse = filterLabels();
      var empty = inUse.length ? 'No sessions match ' + esc(inUse.join(' · ')) + '.' : 'No sessions match these filters.';
      el.innerHTML = window.RvWords.empty(empty, '<button type="button" class="rv-btn rv-btn--secondary" id="v2-clear-filters">Clear filters</button>');
      var clr = document.getElementById('v2-clear-filters');
      if (clr) clr.onclick = function () {
        state.filter = 'all';
        state.search = '';
        state.searchWeeks = [];
        writeQuery();
        renderFilters();
        paintList();
        if (state.monthLoaded) loadMonth();
      };
      return;
    }
    el.innerHTML = html.join('');
    el.querySelectorAll('[data-feel-id]').forEach(mountFeelHost);
    el.querySelectorAll('[data-plan-skip]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        var pid = btn.getAttribute('data-plan-skip');
        var sel = el.querySelector('[data-skip-reason="' + pid + '"]');
        var reason = sel && sel.value ? sel.value : null;
        csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason: reason }),
        })
          .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
          .then(function () {
            var prior = state.entriesByPlanId[pid];
            var ws = applySkipInPlace(pid);
            if (ws) refreshWeekRollup(ws);
            else paintList();
            toastUndo('Skipped planned session', function () {
              unskipPlanned(pid, ws);
            });
            loadMonth();
          })
          .catch(function () { toast('Could not skip session'); });
      });
    });
    el.querySelectorAll('[data-plan-unskip]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        unskipPlanned(btn.getAttribute('data-plan-unskip'), btn.getAttribute('data-week'));
      });
    });
    el.querySelectorAll('[data-show-skipped]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var k = btn.getAttribute('data-show-skipped');
        state.openSkipped[k] = !state.openSkipped[k];
        paintList();
      });
    });
    el.querySelectorAll('[data-log-late]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        var pid = btn.getAttribute('data-log-late');
        var row = btn.closest('.rv-session-row');
        var entry = findEntryByPlanId(pid);
        logItLate(pid, entry, row);
      });
    });
    el.querySelectorAll('[data-week-more]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.openWeeks[btn.getAttribute('data-week-more')] = true;
        paintList();
      });
    });
    el.querySelectorAll('[data-expand-week]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        expandWeek(btn.getAttribute('data-expand-week'), false);
      });
    });
    el.querySelectorAll('[data-retry-week]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        fetchWeek(btn.getAttribute('data-retry-week'), { force: true });
      });
    });
    bindWeekObserver(el);
    el.querySelectorAll('[data-run-id]').forEach(function (row) {
      function open(e) {
        if (e && e.target && e.target.closest && e.target.closest('.rv-list-feel, .rv-tag-menu')) return;
        var id = row.getAttribute('data-run-id');
        var wt = row.getAttribute('data-workout-type') || '';
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: id, kind: wt, runIds: state.runIds, onSaved: function () { loadList(true); } });
      }
      row.addEventListener('click', open);
      row.addEventListener('keydown', function (ev) {
        if (ev.target && ev.target.closest && ev.target.closest('.rv-list-feel, .rv-tag-menu')) return;
        if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); open(ev); }
      });
    });
  }

  var FILTERS = [
    ['all', 'All', null],
    ['easy', 'Easy, long', 'easy'],
    ['quality', 'Quality', 'quality'],
    ['strength', 'Strength', 'strength'],
    ['race', 'Races', 'race'],
    ['missed', 'Missed', 'missed']
  ];
  function filterLabels() {
    var out = [];
    FILTERS.forEach(function (f) { if (f[0] === state.filter && f[0] !== 'all') out.push(f[1]); });
    if (state.search) out.push('“' + state.search + '”');
    return out;
  }
  function renderFilters() {
    var el = document.getElementById('v2-list-filters');
    if (!el) return;
    el.innerHTML =
      '<div class="rv-chip-row rv-list-filter-chips">' + FILTERS.map(function (f) {
        var on = state.filter === f[0] ? ' is-on' : '';
        var dot = f[2] ? '<i class="rv-type-dot rv-type-dot--' + f[2] + '" aria-hidden="true"></i>' : '';
        return '<button type="button" class="rv-chip' + on + '" data-filter="' + f[0] + '" aria-pressed="' + (on ? 'true' : 'false') + '">' + dot + f[1] + '</button>';
      }).join('') + '</div>' +
      '<button type="button" class="rv-btn rv-btn--icon rv-list-search-btn" id="v2-search-open" aria-label="Search sessions" aria-expanded="' + (state.search ? 'true' : 'false') + '" aria-controls="v2-search"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/></svg></button>' +
      '<div class="rv-list-filter-tools' + (state.search ? ' is-open' : '') + '">' +
      '<label class="sr-only" for="v2-search">Search sessions</label>' +
      '<input type="search" class="rv-input rv-list-search" id="v2-search" placeholder="Search sessions" value="' + esc(state.search) + '"/>' +
      '<label class="sr-only" for="v2-range">Date range</label>' +
      '<select id="v2-range" class="rv-input rv-list-range"><option value="8w">Last 8 weeks</option>' +
      (state.blockStart ? '<option value="block">This block</option>' : '') +
      '<option value="all">All time</option></select></div>';
    var rangeEl = document.getElementById('v2-range');
    if (state.range === 'block' && !state.blockStart) state.range = '8w';
    rangeEl.value = state.range;
    var sOpen = document.getElementById('v2-search-open');
    sOpen.addEventListener('click', function () {
      var tools = el.querySelector('.rv-list-filter-tools');
      var on = tools.classList.toggle('is-open');
      sOpen.setAttribute('aria-expanded', on ? 'true' : 'false');
      if (on) document.getElementById('v2-search').focus();
    });
    el.querySelectorAll('[data-filter]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.filter = btn.getAttribute('data-filter');
        writeQuery();
        renderFilters();
        paintList();
        if (state.monthLoaded) loadMonth();
      });
    });
    document.getElementById('v2-search').addEventListener('input', function (ev) {
      var val = ev.target.value;
      if (searchTimer) clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        state.search = val.trim();
        writeQuery();
        runSearch();
        if (state.monthLoaded) loadMonth();
      }, 300);
    });
    document.getElementById('v2-range').addEventListener('change', function (ev) {
      state.range = ev.target.value;
      writeQuery();
      applyRange();
    });
  }

  function weekEndISO(ws) {
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    return add ? add(ws, 6) : ws;
  }

  function flattenWeekEntries(data) {
    var out = [];
    (data.weeks || []).forEach(function (wk) {
      (wk.entries || []).forEach(function (e) { out.push(e); });
    });
    return out;
  }

  function flattenWeekSkipped(data) {
    var out = [];
    (data.weeks || []).forEach(function (wk) {
      (wk.skipped || []).forEach(function (e) { out.push(e); });
    });
    return out;
  }

  function planIdOf(e) {
    return (e.plan_match && e.plan_match.planned_id) || e.planned_id || String(e.id || '').replace('plan:', '');
  }

  function applyLogPayload(data, expectedMondays) {
    (data.weeks || []).forEach(function (wk) {
      if (!wk.week_start) return;
      state.weekCache[wk.week_start] = { loaded: true, entries: wk.entries || [], skipped: wk.skipped || [], error: null };
    });
    (expectedMondays || []).forEach(function (ws) {
      if (!state.weekCache[ws] || !state.weekCache[ws].loaded) {
        state.weekCache[ws] = { loaded: true, entries: [], error: null };
      }
    });
  }

  function bindWeekObserver(root) {
    if (weekObserver) {
      weekObserver.disconnect();
      weekObserver = null;
    }
    if (!root || typeof IntersectionObserver === 'undefined') return;
    weekObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        if (en.target.getAttribute('data-load-older-month')) {
          loadOlderAllMonth();
          return;
        }
        var ws = en.target.getAttribute('data-expand-week');
        if (ws) expandWeek(ws, false);
      });
    }, { rootMargin: '200px' });
    root.querySelectorAll('[data-expand-week]').forEach(function (btn) {
      weekObserver.observe(btn);
    });
    root.querySelectorAll('[data-load-older-month]').forEach(function (node) {
      weekObserver.observe(node);
    });
  }

  // #2350: one mount for the row's type/RPE tags; a change also tells the review card, Home and Week board.
  function mountFeelHost(host) {
    var tagsApi = window.V2SessionTags || window.V2FeelButtons;
    if (!tagsApi) return;
    tagsApi.mount(host, {
      workoutId: host.getAttribute('data-feel-id'),
      isRun: host.getAttribute('data-is-run') === '1',
      runSubtype: host.getAttribute('data-run-subtype') || null,
      rpe: host.getAttribute('data-rpe'),
      onChange: function (next) {
        var id = host.getAttribute('data-feel-id');
        if (!next) return;
        if (next.field === 'run_subtype') applySubtypeInPlace(id, next.runSubtype);
        if (next.field === 'session_effort') applyRpeInPlace(id, next.rpe, { tss: next.tss });
        try {
          window.dispatchEvent(new CustomEvent('review:changed', { detail: {
            id: id, source: 'row', field: next.field, run_subtype: next.runSubtype, session_effort: next.rpe, tss: next.tss,
          } }));
        } catch (e) { /* ignore */ }
      },
    });
  }

  // #2350: the review card saved a field; update just that row and its week header, no month reload.
  window.addEventListener('review:changed', function (ev) {
    var d = ev && ev.detail;
    if (!d || d.source !== 'card' || !d.id) return;
    var hitWs = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) !== String(d.id)) return;
        hitWs = ws;
        if (d.field === 'run_subtype') e.run_subtype = d.run_subtype;
        if (d.field === 'session_effort') { e.session_effort = d.session_effort; if (d.tss != null) e.tss = d.tss; }
      });
    });
    var row = document.querySelector('.rv-session-row[data-run-id="' + d.id + '"]');
    var host = row && row.querySelector('.rv-list-feel');
    if (host) {
      if (d.field === 'run_subtype') host.setAttribute('data-run-subtype', d.run_subtype || '');
      if (d.field === 'session_effort') host.setAttribute('data-rpe', d.session_effort == null ? '' : String(d.session_effort));
      if (d.field === 'run_subtype' || d.field === 'session_effort') mountFeelHost(host);
    }
    if (d.tss != null) updateRowTssAndShare(d.id, d.tss, hitWs);
    if (row) {
      row.classList.add('rv-session-row--flash');
      setTimeout(function () { row.classList.remove('rv-session-row--flash'); }, 1200);
    }
    if (d.field === 'plan' && hitWs) fetchWeek(hitWs, { force: true }); // one week, not the month; plan label comes from the server
    if (hitWs && d.tss != null) refreshWeekRollup(hitWs);
  });

  function applyFeelInPlace(workoutId, feeling) {
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) === String(workoutId)) e.feeling = feeling;
      });
    });
  }

  function applySubtypeInPlace(workoutId, subtype) {
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) === String(workoutId)) e.run_subtype = subtype;
      });
    });
    var host = document.querySelector('.rv-list-feel[data-feel-id="' + workoutId + '"]');
    if (host) host.setAttribute('data-run-subtype', subtype || '');
  }

  function applyRpeInPlace(workoutId, rpe, extra) {
    extra = extra || {};
    var hitWs = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) !== String(workoutId)) return;
        e.session_effort = rpe;
        if (extra.tss != null) e.tss = extra.tss;
        hitWs = ws;
      });
    });
    var host = document.querySelector('.rv-list-feel[data-feel-id="' + workoutId + '"]');
    if (host) host.setAttribute('data-rpe', rpe == null ? '' : String(rpe));
    if (extra.tss != null) updateRowTssAndShare(workoutId, extra.tss, hitWs);
    if (extra.tss != null && hitWs) refreshWeekRollup(hitWs);
  }

  function updateRowTssAndShare(workoutId, tss, ws) {
    var row = document.querySelector('.rv-session-row[data-run-id="' + workoutId + '"]');
    if (!row) return;
    var tssEl = row.querySelector('.rv-session-tss');
    if (tssEl) tssEl.textContent = String(Math.round(Number(tss)));
    var weekTss = Number((state.rollupsByWeek[ws] || {}).tss_total) || 0;
    if (weekTss <= 0) return;
    var pct = Math.round((Number(tss) / weekTss) * 100);
    var fill = row.querySelector('.rv-session-share-fill');
    var shareEl = row.querySelector('.rv-session-share');
    if (fill) fill.style.width = pct + '%';
    if (shareEl) shareEl.title = pct + '% share of week';
  }

  // #2081: one unskip path for the toast Undo and the inline Unskip button;
  // refetches the week and the calendar so every screen updates without a reload.
  function unskipPlanned(pid, ws) {
    return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/unskip', { method: 'POST', credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(); })
      .then(function () {
        var p = ws ? fetchWeek(ws, { force: true }) : Promise.resolve();
        refreshWeekRollup(ws);
        loadMonth();
        return p;
      })
      .catch(function () { toast('Could not unskip session'); });
  }

  function applySkipInPlace(plannedId) {
    var hit = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      var cache = state.weekCache[ws];
      if (!cache || !cache.entries) return;
      cache.entries = cache.entries.filter(function (e) {
        if (String(planIdOf(e)) === String(plannedId)) {
          hit = ws;
          // #2081: moves to the week's skipped list — never carries a Matched chip.
          cache.skipped = (cache.skipped || []).concat([Object.assign({}, e, { row_kind: 'skipped_plan', plan_match: null, planned_id: String(plannedId) })]);
          return false;
        }
        return true;
      });
    });
    delete state.entriesByPlanId[plannedId];
    paintList();
    return hit;
  }

  function refreshWeekRollup(ws) {
    if (!ws) return;
    var seq = (state.weekRollupSeq[ws] || 0) + 1;
    state.weekRollupSeq[ws] = seq;
    var ctrl = new AbortController();
    fetch('/api/weekly-rollup?week_start=' + encodeURIComponent(ws), { signal: ctrl.signal, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('rollup'); return r.json(); })
      .then(function (row) {
        if (seq !== state.weekRollupSeq[ws]) return;
        var prevDelta = (state.rollupsByWeek[ws] || {}).tss_delta_prev;
        if (row.tss_delta_prev == null && prevDelta != null) row.tss_delta_prev = prevDelta;
        state.rollupsByWeek[ws] = row;
        var found = false;
        state.chartWeeks = (state.chartWeeks || []).map(function (w) {
          if (w.week_start === ws) { found = true; return row; }
          return w;
        });
        if (!found) state.chartWeeks.push(row);
        drawChart(state.chartWeeks.slice());
        paintList();
      })
      .catch(function (err) {
        if (err && err.name === 'AbortError') return;
      });
  }

  function inferSubtype(entry) {
    if (entry.run_subtype) return entry.run_subtype;
    var t = String(entry.type || entry.workout_type || '').toLowerCase();
    var n = String(entry.title || entry.name || '').toLowerCase();
    if (t.indexOf('strength') >= 0) return 'strength';
    if (t.indexOf('plyo') >= 0) return 'plyo';
    if (/long/.test(n) || t.indexOf('long') >= 0) return 'longrun';
    if (/tempo/.test(n)) return 'tempo';
    if (/interval/.test(n)) return 'interval';
    if (/easy/.test(n)) return 'easy';
    if (t.indexOf('race') >= 0) return 'race';
    return '';
  }

  function fetchInitialWeeks(opts) {
    opts = opts || {};
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    var thisMon = mondayISO(todayISO());
    var mondays = newestTwoMondays();
    if (add) {
      mondays = [];
      for (var i = 0; i < 9; i++) mondays.push(add(thisMon, -7 * i));
    }
    newestTwoMondays().forEach(function (ws) { state.expandedWeeks[ws] = true; });
    var from = mondays[mondays.length - 1];
    var to = todayISO();
    var inflightKey = '_initial';
    var seq = ++state.listSeq;
    if (!opts.force && mondays.every(function (ws) {
      return state.weekCache[ws] && state.weekCache[ws].loaded;
    })) {
      paintList();
      return Promise.resolve();
    }
    if (!opts.force && state.weekInflight[inflightKey]) return state.weekInflight[inflightKey];
    if (state.weekInflight[inflightKey] && state.weekInflight[inflightKey].abort) {
      try { state.weekInflight[inflightKey].abort(); } catch (e) { /* ignore */ }
    }
    var ctrl = new AbortController();
    var url = '/api/training-log?from=' + encodeURIComponent(from) + '&to=' + encodeURIComponent(to) + '&include_plan=1';
    var p = fetch(url, { signal: ctrl.signal, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('list'); return r.json(); })
      .then(function (data) {
        if (seq !== state.listSeq) return;
        applyLogPayload(data, mondays);
        delete state.weekInflight[inflightKey];
        paintList();
      })
      .catch(function (err) {
        if (state.weekInflight[inflightKey] === p) delete state.weekInflight[inflightKey];
        if (err && err.name === 'AbortError') return;
        if (seq !== state.listSeq) return;
        mondays.forEach(function (ws) {
          state.weekCache[ws] = { loaded: false, entries: [], error: true };
        });
        paintList();
      });
    p.abort = function () { ctrl.abort(); };
    state.weekInflight[inflightKey] = p;
    paintList();
    return p;
  }

  function fetchWeek(ws, opts) {
    opts = opts || {};
    if (state.weekCache[ws] && state.weekCache[ws].loaded && !opts.force) {
      return Promise.resolve(state.weekCache[ws]);
    }
    if (state.weekInflight[ws] && !opts.force) return state.weekInflight[ws];
    if (state.weekInflight[ws] && state.weekInflight[ws].abort) {
      try { state.weekInflight[ws].abort(); } catch (e) { /* ignore */ }
    }
    var ctrl = new AbortController();
    var we = weekEndISO(ws);
    var url = '/api/training-log?from=' + encodeURIComponent(ws) + '&to=' + encodeURIComponent(we) + '&include_plan=1';
    state.weekCache[ws] = state.weekCache[ws] || { loaded: false, entries: [], error: null };
    state.weekCache[ws].error = null;
    var p = fetch(url, { signal: ctrl.signal, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('list'); return r.json(); })
      .then(function (data) {
        if (state.weekInflight[ws] !== p) return;
        state.weekCache[ws] = { loaded: true, entries: flattenWeekEntries(data), skipped: flattenWeekSkipped(data), error: null };
        delete state.weekInflight[ws];
        paintList();
        return state.weekCache[ws];
      })
      .catch(function (err) {
        if (state.weekInflight[ws] === p) delete state.weekInflight[ws];
        if (err && err.name === 'AbortError') return;
        state.weekCache[ws] = { loaded: false, entries: [], error: true };
        paintList();
      });
    p.abort = function () { ctrl.abort(); };
    state.weekInflight[ws] = p;
    paintList();
    return p;
  }

  function expandWeek(ws, scroll) {
    state.expandedWeeks[ws] = true;
    fetchWeek(ws).then(function () {
      if (!scroll) return;
      var target = document.getElementById('week-' + ws);
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        target.focus();
      }
    });
    paintList();
  }

  function loadList(force) {
    var el = document.getElementById('v2-list-body');
    if (!el) return Promise.resolve();
    return fetchInitialWeeks({ force: !!force });
  }

  function searchBounds() {
    var end = todayISO();
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    if (state.range === 'block' && state.blockStart) return { from: state.blockStart, to: end };
    if (state.range === 'all') return { from: add ? add(end, -365) : end, to: end };
    return { from: add ? add(mondayISO(end), -7 * 8) : end, to: end };
  }

  function runSearch() {
    if (!state.search) {
      state.searchWeeks = [];
      paintList();
      return;
    }
    var b = searchBounds();
    var seq = ++state.listSeq;
    var url = '/api/training-log?from=' + encodeURIComponent(b.from) +
      '&to=' + encodeURIComponent(b.to) +
      '&search=' + encodeURIComponent(state.search) +
      '&include_plan=1';
    fetch(url, { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('search'); return r.json(); })
      .then(function (data) {
        if (seq !== state.listSeq) return;
        state.searchWeeks = data.weeks || [];
        applyLogPayload(data, null);
        (state.searchWeeks || []).forEach(function (wk) {
          if (wk.week_start) state.expandedWeeks[wk.week_start] = true;
        });
        paintList();
      })
      .catch(function () {
        if (seq !== state.listSeq) return;
        state.searchWeeks = [];
        paintList();
      });
  }

  function mergeRollupWeeks(weeks) {
    (weeks || []).forEach(function (w) {
      if (!w || !w.week_start) return;
      state.rollupsByWeek[w.week_start] = w;
      var found = false;
      state.chartWeeks = (state.chartWeeks || []).map(function (cur) {
        if (cur.week_start === w.week_start) { found = true; return w; }
        return cur;
      });
      if (!found) state.chartWeeks.push(w);
    });
  }

  function monthBounds(ym) {
    var start = ym + '-01';
    var parts = ym.split('-');
    var lastDay = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10), 0).getDate();
    var end = ym + '-' + (lastDay < 10 ? '0' : '') + lastDay;
    var today = todayISO();
    if (end > today) end = today;
    return { from: mondayISO(start), to: end };
  }

  function prevMonth(ym) {
    var parts = ym.split('-');
    var d = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 2, 1);
    var m = d.getMonth() + 1;
    return d.getFullYear() + '-' + (m < 10 ? '0' : '') + m;
  }

  function loadOlderAllMonth() {
    if (state.range !== 'all' || state.search || state.allLoading) return;
    var cursor = state.allCursor || todayISO().slice(0, 7);
    var next = prevMonth(cursor);
    state.allLoading = true;
    var b = monthBounds(next);
    fetch('/api/weekly-rollup?from=' + encodeURIComponent(b.from) + '&to=' + encodeURIComponent(b.to), { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('month'); return r.json(); })
      .then(function (data) {
        state.allCursor = next;
        mergeRollupWeeks(data.weeks || []);
        state.allLoading = false;
        paintList();
      })
      .catch(function () { state.allLoading = false; });
  }

  function applyRange() {
    if (state.search) {
      runSearch();
      return;
    }
    if (state.range === 'all') {
      var oldest = (state.chartWeeks || []).reduce(function (acc, w) {
        if (!w.week_start) return acc;
        return !acc || w.week_start < acc ? w.week_start : acc;
      }, null);
      state.allCursor = (oldest || todayISO()).slice(0, 7);
    } else if (state.range === 'block' && state.blockStart) {
      fetch('/api/weekly-rollup?from=' + encodeURIComponent(state.blockStart) + '&to=' + encodeURIComponent(todayISO()), { credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) throw new Error('block'); return r.json(); })
        .then(function (data) {
          mergeRollupWeeks(data.weeks || []);
          paintList();
        })
        .catch(function () { paintList(); });
    }
    loadList();
  }

  function toast(msg) {
    var t = document.getElementById('v2-toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('is-visible');
    setTimeout(function () { t.classList.remove('is-visible'); }, 2800);
  }

  // Toast with an Undo button, visible for 8 s (#2052).
  function toastUndo(msg, onUndo) {
    var t = document.getElementById('v2-toast');
    if (!t) return;
    t.textContent = msg + ' ';
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'rv-btn rv-btn--secondary rv-btn--sm';
    b.textContent = 'Undo';
    b.addEventListener('click', function () { t.classList.remove('is-visible'); onUndo(); });
    t.appendChild(b);
    t.classList.add('is-visible');
    setTimeout(function () { t.classList.remove('is-visible'); }, 8000);
  }

  function markRefreshing(on) {
    ["v2-month-section", "v2-list-section"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      el.classList.toggle("is-refreshing", on);
      if (on) el.setAttribute("aria-busy", "true");
      else el.removeAttribute("aria-busy");
    });
  }
  function refreshAll() {
    if (window.V2SessionDrawer && window.V2SessionDrawer.clearLookups) window.V2SessionDrawer.clearLookups();
    markRefreshing(true);
    if (state.view === 'month') loadMonth();
    loadChart();
    var listed = loadList(true);
    Promise.resolve(listed).then(function () { markRefreshing(false); }, function () { markRefreshing(false); });
  }

  function init() {
    readQuery();
    state.view = 'list';
    applyView();
    if (window.fetchCurrentUser) {
      window.fetchCurrentUser().then(function (u) {
        if (!u || u.id == null) return;
        meId = String(u.id);
        var v = savedView();
        if (v === 'month' || v === 'list') setView(v, false);
      }).catch(function () {});
    }
    document.querySelectorAll('#v2-view-switch [data-view]').forEach(function (b) {
      b.addEventListener('click', function () { setView(b.getAttribute('data-view'), true); });
    });
    var qs = new URLSearchParams(window.location.search);
    var openLog = qs.get('log') === 'strength';
    var openLift = qs.get('lift');
    writeQuery();
    renderFilters();
    paintSubtitle(null);
    if (window.V2SyncToolbar) {
      window.V2SyncToolbar.mount(document.getElementById('v2-sync-toolbar'), { onRefresh: refreshAll });
    }
    refreshAll();
    if (state.search) runSearch();
    window.addEventListener('v2:log-refresh', refreshAll);
    window.V2TrainingLogReload = refreshAll;
    if (openLog && window.V2StrengthDrawer) {
      if (openLift) {
        // #2088: Status "Log a lift" opens the editor with that lift pre-added, dated today.
        window.V2StrengthDrawer.openEdit(null, {
          name: 'Strength session',
          workout_date: window.AppCommon.todayISO(),
          session_effort: 7,
          duration_seconds: 52 * 60,
          exercises_json: [{ name: openLift, sets: [{ reps: '', kg: '', rest: '' }] }],
        });
      } else {
        window.V2StrengthDrawer.openEdit(null);
      }
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();