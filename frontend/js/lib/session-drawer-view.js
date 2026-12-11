/* #2102 Session drawer view: pure HTML builders for the one drawer (planned / done run / done strength).
   Mock: docs/revamp/mocks/v3/SessionDrawer.dc.html. No DOM, no fetches — the controller (v2-session-drawer.js) owns those. */
(function (global) {
  'use strict';
  var esc = global.AppCommon && global.AppCommon.escapeHtml ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function pad(n) { return (n < 10 ? '0' : '') + n; }

  /* "Thu 10 Dec" */
  function fmtDay(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
    if (!m) return '';
    var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    return DOW[d.getUTCDay()] + ' ' + (+m[3]) + ' ' + MON[+m[2] - 1];
  }
  /* "Wed 16" */
  function fmtDayShort(iso) { return fmtDay(iso).replace(/ [A-Z][a-z]{2}$/, ''); }
  /* h:mm:ss, or m:ss under an hour */
  function fmtDur(sec) {
    if (sec == null || !isFinite(sec) || sec <= 0) return '—';
    sec = Math.round(sec);
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h > 0 ? h + ':' + pad(m) + ':' + pad(s) : m + ':' + pad(s);
  }
  /* "7:56 /km" */
  function fmtPace(sec) {
    if (!sec || !isFinite(sec)) return '—';
    var t = Math.round(sec);
    return Math.floor(t / 60) + ':' + pad(t % 60) + ' /km';
  }
  function int(n) { return n == null || !isFinite(n) ? '—' : String(Math.round(n)); }
  function num(n) { return Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ','); }

  var CHIP = {
    Intervals: 'background:#fde4e4;color:#8a1c1c', Tempo: 'background:#fde4e4;color:#8a1c1c',
    Strength: 'background:#f1eaff;color:#5b21b6', Plyo: 'background:#f1eaff;color:#5b21b6', Mobility: 'background:#f1eaff;color:#5b21b6',
    Race: 'background:#f4ffb8;color:#4a5a00',
  };
  function chip(text, style) { return '<span class="sd-chip" style="' + (style || 'background:#eef2fb;color:#33405e') + '">' + esc(text) + '</span>'; }

  var ICON_CHAT = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
  var ICON_CAM = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>';

  /* pager: {index, total} for the Log, null for the Week. */
  function header(pager) {
    var left = '<button type="button" class="sd-ibn" id="sd-close" aria-label="Close" title="Close">✕</button>';
    if (pager && pager.total > 1) {
      left += '<button type="button" class="sd-ibn" id="sd-prev" aria-label="Newer session" title="Newer session"' + (pager.index <= 0 ? ' disabled' : '') + '>‹</button>' +
        '<span class="sd-sp">' + (pager.index + 1) + ' of ' + pager.total + '</span>' +
        '<button type="button" class="sd-ibn" id="sd-next" aria-label="Older session" title="Older session"' + (pager.index >= pager.total - 1 ? ' disabled' : '') + '>›</button>';
    }
    return '<div class="sd-top"><span class="sd-row">' + left + '</span><span class="sd-row">' +
      '<button type="button" class="sd-ibn" id="sd-consult" aria-label="Consult" title="Consult: ask the coach about this session">' + ICON_CHAT + '</button>' +
      '<button type="button" class="sd-ibn" id="sd-camera" aria-label="Camera" title="Camera: add a photo">' + ICON_CAM + '</button></span></div>';
  }

  function tile(label, valueHtml, sub) {
    return '<div class="sd-tile"><i>' + esc(label) + '</i><b>' + valueHtml + '</b>' + (sub ? '<span class="sd-sp">' + esc(sub) + '</span>' : '') + '</div>';
  }

  function titleBlock(d, variant) {
    var chips = '';
    if (variant === 'planned') {
      chips = chip(d.typeLabel || 'Session', CHIP[d.typeLabel]) + chip(d.sourceLabel || 'Planned');
    } else {
      chips = chip(d.typeLabel || 'RUN', CHIP[d.typeLabel] || 'background:#e3f6dc;color:#2d5e10') +
        (d.subLabel ? chip(d.subLabel, 'background:#fde4e4;color:#8a1c1c') : '') + (d.source ? chip(d.source) : '');
    }
    var edit = variant !== 'planned' && d.workoutId
      ? '<button type="button" class="sd-edit-name" id="sd-name-edit" aria-label="Edit name" title="Edit name">✎</button>' : '';
    var when = fmtDay(d.date) + (variant === 'planned' ? (d.hint === false ? '' : ' · drag the card to move it') : (d.startTime ? ' · started ' + d.startTime : ''));
    return '<div class="sd-title"><span class="sd-row sd-wrap">' + chips + '</span>' +
      '<span class="sd-name-row"><span class="sd-name" id="sd-name">' + esc(d.name || 'Session') + '</span>' + edit + '</span>' +
      '<span class="sd-sub">' + esc(when) + '</span></div>';
  }

  function dayTile(d) {
    var opts = (d.dayOptions && d.dayOptions.length ? d.dayOptions : [{ value: d.date, label: d.dayLabel || fmtDayShort(d.date) }]);
    return '<label class="sd-daysel"><b>' + esc(d.dayLabel || fmtDayShort(d.date)) + ' ▾</b>' +
      '<select data-sd-field="day" aria-label="Day">' + opts.map(function (o) {
        return '<option value="' + esc(o.value) + '"' + (o.value === d.date ? ' selected' : '') + '>' + esc(o.label) + '</option>';
      }).join('') + '</select></label>';
  }

  function sectionCard(s) {
    var badge = s.badgeStyle || 'background:#e3f6dc;color:#2d5e10';
    var head = '<div class="sd-sech"><span class="sd-sect"><span class="sd-badge" style="' + badge + '">' + esc(s.badge || 'RUN') + '</span>' +
      '<span class="sd-sn">' + esc(s.name || '') + '</span></span>' + (s.sub ? '<span class="sd-sp">' + esc(s.sub) + '</span>' : '') + '</div>';
    var rows = (s.rows || []).map(function (r) {
      return '<div class="sd-ex' + (r.done ? ' sd-ex-done' : '') + '"><span class="sd-lab">' + esc(r.label || '') + '</span><span class="sd-en">' + esc(r.name || '') +
        (r.sets ? '<span class="sd-sets">' + r.sets.map(function (x) { return '<span class="sd-set' + (x.cls ? ' ' + x.cls : '') + '">' + esc(x.text) + '</span>'; }).join('') + '</span>' : '') +
        '</span><span></span></div>';
    }).join('');
    return '<div class="sd-sec">' + head + rows + '</div>';
  }

  /* #2103 run sections: one card per section, plan target in the header, one Done chip.
     list: [{name, target, kind, done: {elapsed, distance_km, avg_pace, avg_hr, under_plan} | null}] */
  function runSections(list) {
    list = list || [];
    if (!list.length) return '';
    var out = '<span class="sd-lbl">Sections · plan vs done</span><span class="sd-sub sd-sub-tight">Per-rep detail lives in Laps and Effort below.</span>';
    list.forEach(function (s) {
      var reps = s.kind === 'interval';
      var badge = reps ? { b: 'REPS', st: 'background:#fde4e4;color:#8a1c1c' } : { b: 'RUN', st: 'background:#e3f6dc;color:#2d5e10' };
      var rows = [];
      if (s.done) {
        var dn = s.done;
        var txt = [dn.elapsed, dn.distance_km != null ? parseFloat((+dn.distance_km).toFixed(2)) + ' km' : '', dn.avg_pace || '', dn.avg_hr ? dn.avg_hr + ' bpm' : '']
          .filter(Boolean).join(' · ');
        rows.push({ label: '', name: 'Done', sets: [{ text: txt, cls: dn.under_plan ? 'low' : 'ok' }], done: true });
      }
      out += sectionCard({ badge: badge.b, badgeStyle: badge.st, name: s.name, sub: s.target, rows: rows });
    });
    return out;
  }

  /* Strength breakdown from strength_detail.groups: each superset is a card, straight sets share one. */
  function strengthSections(detail) {
    var groups = (detail && detail.groups) || [];
    if (!groups.length) return '';
    var out = '<span class="sd-lbl">Breakdown · plan vs done</span>';
    var n = 0;
    groups.forEach(function (g) {
      var rows = (g.exercises || []).map(function (c, i) {
        n += 1;
        return { label: g.superset ? 'AB'.charAt(i) + (i + 1 > 9 ? '' : '') : String(n), name: c.name, sets: [{ text: c.summary || '—', cls: 'ok' }] };
      });
      out += sectionCard({
        badge: g.superset ? 'SUPERSET' : 'STRAIGHT SETS', badgeStyle: g.superset ? 'background:#f1eaff;color:#5b21b6' : 'background:#e3f6dc;color:#2d5e10',
        name: g.superset ? 'Superset' : 'Exercises', rows: rows,
      });
    });
    return out;
  }

  function accordion(title, innerHtml, open) {
    return '<details class="sd-acc"' + (open ? ' open' : '') + '><summary><span>' + esc(title) + '</span><span class="sd-sp">▾</span></summary><div class="sd-acc-in">' + innerHtml + '</div></details>';
  }
  /* "Volume · 3,410 kg" and "Last 3 times per lift" */
  function strengthDetails(detail) {
    detail = detail || {};
    var vol = detail.volume_kg != null ? num(detail.volume_kg) + ' kg' : '—';
    var hist = (detail.history || []).length
      ? '<ul class="sd-hist">' + detail.history.map(function (x) {
        return '<li><span>' + esc(x.name) + '</span><span class="sd-sp">' + (x.last_loads_kg || []).map(esc).join(' · ') + ' kg</span></li>';
      }).join('') + '</ul>'
      : '<p class="sd-sub">No earlier sessions with these lifts.</p>';
    return accordion('Volume · ' + vol, '<p class="sd-sub">Total load across all sets.</p>') + accordion('Last 3 times per lift', hist);
  }

  function planLine(d, variant) {
    if (variant === 'planned') {
      return d.coachNote ? '<div class="sd-plan"><b>Coach note</b> · ' + esc(d.coachNote) + '</div>' : '';
    }
    if (!d.plannedId) {
      return '<div class="sd-plan">Unplanned · <a href="#" data-sd-act="match">Match another plan…</a></div>';
    }
    var s = '<b>Counts for</b> ' + esc(d.planName || 'plan');
    if (d.plannedBy) s += ' · planned by ' + esc(d.plannedBy);
    if (d.movedFrom) s += ' · moved from ' + esc(d.movedFrom);
    s += ' · <a href="#" data-sd-act="unlink">unlink</a> · <a href="#" data-sd-act="match">Match another plan…</a>';
    return '<div class="sd-plan">' + s + '</div>';
  }

  /* variant: 'planned' | 'run' | 'strength'. */
  function body(variant, d) {
    d = d || {};
    var h = titleBlock(d, variant);
    var tiles;
    if (variant === 'planned') {
      var ed = d.editable !== false;
      tiles = tile('Day', dayTile(d)) +
        tile('Duration', ed ? '<input class="sd-in" type="number" min="0" inputmode="numeric" data-sd-field="duration" aria-label="Duration in minutes" value="' + esc(d.durationMin != null ? Math.round(d.durationMin) : '') + '"> min'
          : (d.durationMin != null ? Math.round(d.durationMin) + ' min' : '—')) +
        tile('TSS', ed ? '~<input class="sd-in" type="number" min="0" inputmode="numeric" data-sd-field="tss" aria-label="TSS" value="' + esc(d.tss != null ? Math.round(d.tss) : '') + '">'
          : '~' + int(d.tss));
    } else {
      h += '<div class="sd-pills" id="sd-pills"></div>';
      if (variant === 'run') {
        tiles = tile('Distance', '<span class="sd-km">' + (d.distanceKm != null ? String(parseFloat((+d.distanceKm).toFixed(2))) : '—') + '</span>' + (d.distanceKm != null ? ' km' : '')) +
          tile('Duration', esc(fmtDur(d.durationSec))) +
          tile('Avg pace', esc(d.paceSec ? fmtPace(d.paceSec) : '—'));
      } else {
        tiles = tile('Time', d.timeMin != null ? Math.round(d.timeMin) + ' min' : '—', d.planMin ? 'plan ' + Math.round(d.planMin) : '') +
          tile('Sets', d.sets != null ? String(d.sets) + (d.setsPlanned ? ' / ' + d.setsPlanned : '') : '—', d.setsShort ? d.setsShort + ' short' : '') +
          tile('TSS', int(d.tss), 'time × RPE');
      }
    }
    h += '<div class="sd-tiles">' + tiles + '</div>' + planLine(d, variant);
    if (variant === 'planned') {
      h += runSections(d.sections);
    } else if (variant === 'strength') {
      h += (d.sectionsHtml || '');
    } else {
      h += runSections(d.sections) + '<div id="sd-run-sections"></div>';
    }
    return h;
  }

  function footer(variant) {
    if (variant === 'planned') {
      return '<div class="sd-foot"><span class="sd-row sd-gap14"><a href="#" class="sd-link" data-sd-act="skip">Skip…</a>' +
        '<a href="#" class="sd-link sd-danger" data-sd-act="delete">Delete</a></span><span class="sd-row">' +
        '<button type="button" class="sd-btn" data-sd-act="edit">Edit</button>' +
        '<button type="button" class="sd-btn sd-btnp" data-sd-act="done">Done</button></span></div>';
    }
    return '<div class="sd-foot"><span class="sd-more"><button type="button" class="sd-btn" data-sd-act="more" aria-haspopup="menu">⋯ More</button></span>' +
      '<button type="button" class="sd-btn" data-sd-act="edit">Edit</button></div>';
  }

  global.SessionDrawerView = {
    header: header, body: body, footer: footer, strengthSections: strengthSections, strengthDetails: strengthDetails,
    fmtDay: fmtDay, fmtDayShort: fmtDayShort, fmtDur: fmtDur, fmtPace: fmtPace, sectionCard: sectionCard, runSections: runSections,
  };
})(typeof window !== 'undefined' ? window : this);
