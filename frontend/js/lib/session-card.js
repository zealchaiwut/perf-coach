/* #2099 one session card for Training > Week, the Log calendar and the phone Week tab.
   Mock: docs/revamp/mocks/v3/TrainingWeekStates.dc.html (section 1).
   States: done | partial | planned | draft | race | missed | skipped | unplanned | instead_of. */
(function (global) {
  'use strict';
  function esc(s) { return global.AppCommon.escapeHtml(s == null ? '' : s); }
  var SRC = {
    coach: ['Coach', 'Coach plan'], mine: ['Mine', 'My plan'], user: ['Mine', 'My plan'],
    strava: ['Strava', 'Synced from Strava'], stryd: ['Stryd', 'Synced from Stryd'],
    season: ['from Season', 'Race from Season']
  };
  var DONE = { done: 1, done_auto: 1, done_manual: 1, partial: 1, unplanned: 1, instead_of: 1 };

  function typeLabel(kind, subtype, name) {
    kind = String(kind || '').toLowerCase();
    if (kind === 'race') return 'Race';
    if (kind === 'strength' || kind === 'support') return 'Strength';
    if (kind === 'plyo') return 'Plyo';
    if (kind === 'mobility') return 'Mobility';
    var hay = (String(subtype || '') + ' ' + String(name || '')).toLowerCase();
    if (/interval|repeat|vo2|fartlek/.test(hay)) return 'Intervals';
    if (/tempo|threshold/.test(hay)) return 'Tempo';
    if (/long/.test(hay)) return 'Long';
    return kind === 'quality_run' ? 'Tempo' : 'Easy';
  }
  function typeClass(label) {
    return { Easy: 't-easy', Long: 't-easy', Intervals: 't-q', Tempo: 't-q', Strength: 't-str', Run: 't-easy', Rest: 't-easy',
      Plyo: 't-str', Mobility: 't-str', Race: 't-race' }[label] || 't-easy';
  }
  function shortDate(iso) {
    if (!iso) return '';
    var d = new Date(iso + 'T12:00:00');
    return d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }).replace(',', '');
  }
  function weekday(iso) {
    return iso ? new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'short' }) : '';
  }
  /* "40 min · 4.6 km · 36 TSS" — one mono line; TSS integer. */
  function metaLine(c) {
    var p = [];
    if (c.resultLabel) p.push(c.resultLabel);
    /* #2388: a race with a result shows its time once; the minutes would repeat it. */
    if (c.durationMin && !c.resultLabel) p.push(Math.round(c.durationMin) + ' min');
    if (c.distanceKm != null) p.push((Math.round(c.distanceKm * 10) / 10) + ' km');
    if (c.rpe != null) p.push('RPE ' + c.rpe);
    if (c.tss != null) p.push((c.approx ? '~' : '') + Math.round(c.tss) + ' TSS');
    return p.join(' · ');
  }
  /* #2134: icons only (names in the tooltip); the group never wraps or clips at the card edge. */
  /* #2222: the legend's icons (inline SVG, 12px) instead of the letters C/M/S/D/R. */
  var _SV = '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" focusable="false" fill="currentColor">';
  var ICON = {
    Coach: _SV + '<path d="M8 1l1.8 4.2L14 6l-3 3 .8 4.5L8 11.4 4.2 13.5 5 9 2 6l4.2-.8z"/></svg>',
    Mine: _SV + '<circle cx="8" cy="5" r="3"/><path d="M2.5 14c0-3 2.5-5 5.5-5s5.5 2 5.5 5z"/></svg>',
    Strava: _SV + '<path d="M8 1.5L12.5 10H9.8L8 6.5 6.2 10H3.5zM11 10.5l1.4 2.7 1.4-2.7z"/></svg>',
    Stryd: _SV + '<path d="M9.5 1L3 9h4l-1 6 7-8.5H9z"/></svg>',
    'from Season': _SV + '<path d="M3 1.5h1.5V15H3zM5 2.5h8l-2 3 2 3H5z"/></svg>'
  };
  function sourceHtml(c) {
    /* #2112: done cards show the activity's own source(s); a plan source only appears in the note line. */
    var keys = (c.sources && c.sources.length) ? c.sources : [c.source];
    var seen = {};
    var out = keys.map(function (k) {
      var key = String(k || '').toLowerCase();
      var s = SRC[key];
      if (!s || seen[s[0]]) return '';
      seen[s[0]] = 1;
      var tip = s[1];
      return '<span class="sc-src-i sc-src-i--' + esc(key === 'user' ? 'mine' : key) + '" role="img" title="' + esc(tip) +
        '" aria-label="' + esc(tip) + '">' + (ICON[s[0]] || esc(s[0].charAt(0))) + '</span>';
    }).join('');
    return out ? '<span class="sc-src">' + out + '</span>' : '';
  }
  function noteHtml(c) {
    var parts = [];
    if (c.planName && c.state !== 'instead_of') {
      parts.push('counts for ' + c.planName + (c.planSource === 'coach' ? ' (coach)' : '') + (c.movedFrom ? ' · moved from ' + c.movedFrom : ''));
    } else if (c.planName && c.state === 'instead_of') {
      parts.push('instead of ' + c.planName);
    } else if (c.movedFrom) {
      parts.push('moved from ' + c.movedFrom);
    }
    if (c.plannedNote) parts.push('planned: ' + c.plannedNote);
    return parts.length ? '<span class="sc-note">' + esc(parts.join(' · ')) + '</span>' : '';
  }
  /* #2279 slot pill + ladder step chip, then pace / power lines, structure line and strength rows (all text from the payload). */
  /* #2314: the detail pill (slot/variant + ladder step); never repeats the kind word. */
  function detailHtml(c, kindLabel) {
    var d = c.detailLabel;
    if (!d || String(d).toLowerCase() === String(kindLabel || '').toLowerCase()) return '';
    return '<span class="sc-detail" data-sc-detail>' + esc(d) + '</span>';
  }
  function linesHtml(c) {
    var out = '';
    if (c.paceLine) out += '<span class="sc-line sc-line--pace">' + esc(c.paceLine) + '</span>';
    if (c.powerLine) out += '<span class="sc-line sc-line--power">' + esc(c.powerLine) + '</span>';
    if (c.rpeLine) out += '<span class="sc-line sc-line--rpe">' + esc(c.rpeLine) + '</span>';
    if (c.structureLine) out += '<span class="sc-line sc-line--struct">' + esc(c.structureLine) + '</span>';
    if (c.strengthRows && c.strengthRows.length) {
      out += '<span class="sc-ex">' + c.strengthRows.map(function (r) {
        return '<span class="sc-ex-row"><span>' + esc(r.name) + '</span><b>' + esc(r.text) + '</b>' +
          (r.last ? '<i class="sc-ex-last">' + esc(r.last) + '</i>' : '') + '</span>';
      }).join('') + '</span>';
    }
    return out;
  }
  function whyHtml(c) {
    return c.why ? '<span class="sc-why" title="Why this session">' + esc(c.why) + '</span>' : '';
  }
  function dataAttrs(c) {
    return ' data-sc-state="' + esc(c.state) + '"' +
      (c.plannedId ? ' data-id="' + esc(c.plannedId) + '" data-planned-id="' + esc(c.plannedId) + '"' : '') +
      (c.workoutId ? ' data-workout-id="' + esc(c.workoutId) + '"' : '') +
      ' data-date="' + esc(c.date || '') + '" data-session-kind="' + esc(c.kind || '') + '"' +
      (c.raceId ? ' data-race-id="' + esc(c.raceId) + '"' : '');
  }

  /* c: {state, kind, name, date, plannedId, workoutId, raceId, subtype, source, durationMin, distanceKm,
         tss, approx, rpe, percent, planName, movedFrom, plannedNote, skipReason, priority, draggable} */
  function html(c) {
    /* #2314: one kind pill + one detail pill from the payload (kind_label / detail_label); the old type word is only the fallback. */
    var label = c.kindLabel || c.typeLabel || typeLabel(c.kind, c.subtype, c.name);
    var st = c.state || 'planned';
    var cls = 'sc sc--' + st.replace('_', '-');
    var ty = '<span class="sc-pills"><span class="sc-ty ' + typeClass(label) + '">' + esc(label + (st === 'race' && c.priority ? ' · ' + c.priority : '')) + '</span>' + detailHtml(c, label) + '</span>';
    var top, tail = '';
    if (st === 'draft') {
      top = ty + '<span class="sc-chip sc-chip--draft">Draft</span>';
      tail = '<span class="sc-actions">' +
        '<button type="button" class="sc-mini sc-mini--keep" data-sc-act="keep">Keep</button>' +
        '<button type="button" class="sc-mini" data-sc-act="edit">Edit</button>' +
        '<button type="button" class="rv-btn rv-btn--icon sc-mini" data-sc-act="discard" aria-label="Discard draft"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span>';
    } else if (st === 'missed') {
      top = ty + '<span class="sc-chip sc-chip--missed">Missed</span>';
      tail = '<span class="sc-actions">' +
        '<button type="button" class="sc-mini" data-sc-act="log">Log it</button>' +
        '<button type="button" class="sc-mini" data-sc-act="move">Move</button>' +
        '<button type="button" class="sc-mini" data-sc-act="skip">Skip</button></span>';
    } else if (st === 'skipped') {
      top = ty + '<span class="sc-chip sc-chip--skipped">' + esc('Skipped' + (c.skipReason ? ' · ' + String(c.skipReason).replace(/_/g, ' ') : '')) + '</span>';
    } else if (st === 'partial') {
      top = ty + '<span class="sc-chip sc-chip--partial">' + esc(c.percent) + '%</span>';
      tail = '<span class="sc-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + esc(c.percent) + '"><i style="width:' + Math.max(0, Math.min(100, c.percent || 0)) + '%"></i></span>';
    } else {
      top = ty + sourceHtml(c);
    }
    var inner = '<span class="sc-top">' + top + '</span>' +
      '<span class="sc-name">' + esc(c.name) + '</span>' +
      (c.subtitle ? '<span class="sc-sub">' + esc(c.subtitle) + '</span>' : '') +
      linesHtml(c) +
      (metaLine(c) ? '<span class="sc-meta">' + esc(metaLine(c)) + '</span>' : '') +
      noteHtml(c) + tail;
    /* #2383: tablet month cell shows only type + minutes or km (CSS hides the rest). */
    var brief = c.brief ? '<span class="sc-brief">' + esc(c.brief) + '</span>' : '';
    inner += brief;
    var drag = c.draggable ? ' draggable="true"' : '';
    // Draft/missed carry nested buttons, so the card is a div[role=button]; the rest are real buttons.
    var card;
    if (st === 'draft' || st === 'missed') {
      card = '<div class="' + cls + '" role="button" tabindex="0"' + drag + dataAttrs(c) + '>' + inner + '</div>';
    } else {
      card = '<button type="button" class="' + cls + '"' + drag + dataAttrs(c) + '>' + inner + '</button>';
    }
    return c.why ? card + whyHtml(c) : card;
  }
  function ghostHtml(g) {
    return '<div class="sc sc--ghost" aria-hidden="true" data-planned-id="' + esc(g.planned_id || '') + '">' + esc(g.label || '') + '</div>';
  }
  function emptyDayHtml(date, restLabel) {
    return '<button type="button" class="sc-empty" data-add-date="' + esc(date) + '">' + esc(restLabel || 'Free day') + ' · +</button>';
  }

  /* Every card opens the one session drawer (V2SessionDrawer). Done -> run/strength; planned/draft -> planned;
     race -> race page in Season. */
  function open(el, ctx) {
    ctx = ctx || {};
    var wid = el.getAttribute('data-workout-id');
    var pid = el.getAttribute('data-planned-id');
    var kind = el.getAttribute('data-session-kind') || '';
    var race = el.getAttribute('data-race-id');
    if (ctx.open) { ctx.open({ workoutId: wid, plannedId: pid, kind: kind, raceId: race, date: el.getAttribute('data-date') }); return; }
    if (race && global.RaceLink) { global.RaceLink.open({ raceId: race, workoutId: wid, date: el.getAttribute('data-date'), runIds: ctx.runIds, weekStart: ctx.weekStart, onSaved: ctx.onSaved, card: el }); return; }
    if ((wid || pid) && global.V2SessionDrawer) {
      global.V2SessionDrawer.open({ workoutId: wid, plannedId: pid, kind: kind, date: el.getAttribute('data-date'), runIds: ctx.runIds || [],
        weekStart: ctx.weekStart, onSaved: ctx.onSaved, card: el });
      return;
    }
    if (pid && global.V2SessionEditor && global.V2SessionEditor.openPlanned) {
      global.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: el.getAttribute('data-date'), weekStart: ctx.weekStart, onSaved: ctx.onSaved });
    }
  }
  /* ctx.act(name, el) handles Keep/Edit/Discard/Log it/Move/Skip. */
  function bind(root, ctx) {
    ctx = ctx || {};
    root.querySelectorAll('.sc[data-sc-state]').forEach(function (el) {
      el.addEventListener('click', function (ev) {
        var b = ev.target.closest('[data-sc-act]');
        if (b && el.contains(b)) { ev.stopPropagation(); if (ctx.act) ctx.act(b.getAttribute('data-sc-act'), el); return; }
        open(el, ctx);
      });
      el.addEventListener('keydown', function (ev) {
        if (ev.target === el && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); open(el, ctx); }
      });
    });
  }
  global.SessionCard = { html: html, ghostHtml: ghostHtml, emptyDayHtml: emptyDayHtml, bind: bind, open: open,
    typeLabel: typeLabel, shortDate: shortDate, weekday: weekday, metaLine: metaLine };
})(typeof window !== 'undefined' ? window : this);
