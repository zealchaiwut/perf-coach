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

  /* pager: {index, total} for the Log, null for the Week. done: consult + screenshot only work on a done session (#2332). */
  var NOT_DONE = 'Available after the session is done';
  function header(pager, done) {
    var left = '<button type="button" class="rv-btn rv-btn--icon" id="sd-close" aria-label="Close" title="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button>';
    if (pager && pager.total > 1) {
      left += '<button type="button" class="rv-btn rv-btn--icon" id="sd-prev" aria-label="Newer session" title="Newer session"' + (pager.index <= 0 ? ' disabled' : '') + '>‹</button>' +
        '<span class="sd-sp">' + (pager.index + 1) + ' of ' + pager.total + '</span>' +
        '<button type="button" class="rv-btn rv-btn--icon" id="sd-next" aria-label="Older session" title="Older session"' + (pager.index >= pager.total - 1 ? ' disabled' : '') + '>›</button>';
    }
    var off = done === false ? ' disabled aria-disabled="true"' : '';
    return '<div class="sd-top"><span class="sd-row">' + left + '</span><span class="sd-row">' +
      '<button type="button" class="rv-btn rv-btn--icon" id="sd-consult" aria-label="Consult"' + off + ' title="' + (off ? NOT_DONE : 'Consult: ask the coach about this session') + '">' + ICON_CHAT + '</button>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="sd-camera" aria-label="Camera"' + off + ' title="' + (off ? NOT_DONE : 'Camera: add a photo') + '">' + ICON_CAM + '</button></span></div>';
  }

  function tile(label, valueHtml, sub) {
    return '<div class="sd-tile"><i>' + esc(label) + '</i><b>' + valueHtml + '</b>' + (sub ? '<span class="sd-sp" title="' + esc(sub) + '">' + esc(sub) + '</span>' : '') + '</div>';
  }

  function titleBlock(d, variant) {
    var chips = '';
    if (variant === 'planned') {
      chips = chip(d.typeLabel || 'Session', CHIP[d.typeLabel]) + (d.detailLabel && d.detailLabel !== d.typeLabel ? chip(d.detailLabel) : '') + (d.draft && !d.sourceLabel ? '' : chip(d.sourceLabel || 'Planned')) + (d.draft ? chip('Draft', 'background:#fff4d6;color:#7a5200') : '');
    } else {
      /* #2119: runs show only the source chip; Type and RPE pills carry the rest. */
      /* #2387: the source shows once, in the date line ("from Stryd"), not as a chip. */
      chips = d.race ? chip('Race · ' + d.race.priority, CHIP.Race) : ''; /* #2314: strength's one kind pill is the sd-typepill beside RPE */
    }
    var edit = variant !== 'planned' && d.workoutId
      ? '<button type="button" class="rv-btn rv-btn--icon" id="sd-name-edit" aria-label="Edit name" title="Edit name"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/></svg></button>' : '';
    var when = fmtDay(d.date) + (variant === 'planned' ? '' : (d.startTime ? ' · ' + d.startTime : '')) + (variant !== 'planned' && d.source ? ' · from ' + d.source : '');
    return '<div class="sd-title">' + (chips ? '<span class="sd-row sd-wrap">' + chips + '</span>' : '') +
      '<span class="sd-name-row"><span class="sd-name" id="sd-name">' + esc(d.race ? d.race.name : (d.name || 'Session')) + '</span>' + edit + '</span>' +
      '<span class="sd-sub">' + esc(when) + '</span></div>';
  }

  /* #2332 read-only: the day is a plain value; dragging the card moves it, Edit opens the editor. */
  function dayTile(d) { return '<b class="sd-dayval">' + esc(d.dayLabel || fmtDayShort(d.date)) + '</b>'; }

  /* #2332 a section name that only repeats its chip shows the chip alone. */
  function sectionName(name, badge) {
    var n = String(name || '').trim().toLowerCase().replace(/[^a-z0-9]/g, ''), b = String(badge || '').trim().toLowerCase().replace(/[^a-z0-9]/g, '');
    return n && n !== b ? name : '';
  }
  /* The design system alert: tone 'red' (role alert) or 'amber' (role status). html is already escaped. */
  function alertBox(tone, html, attrs) {
    return '<div class="ds-alert ds-alert--' + tone + '" role="' + (tone === 'red' ? 'alert' : 'status') + '"' + (attrs || '') + '>' + html + '</div>';
  }

  function sectionCard(s) {
    var badge = s.badgeStyle || 'background:#e3f6dc;color:#2d5e10';
    var head = '<div class="sd-sech"><span class="sd-sect"><span class="sd-badge" style="' + badge + '">' + esc(s.badge || 'RUN') + '</span>' +
      '<span class="sd-sn">' + esc(sectionName(s.name, s.badge || 'RUN')) + '</span></span>' + (s.sub ? '<span class="sd-sp">' + esc(s.sub) + '</span>' : '') + '</div>';
    var rows = (s.rows || []).map(function (r) {
      return '<div class="sd-ex' + (r.done ? ' sd-ex-done' : '') + (r.hl ? ' is-hl' : '') + '"' + (r.ei != null ? ' data-ei="' + r.ei + '"' : '') + '><span class="sd-lab">' + esc(r.label || '') + '</span><span class="sd-en">' + esc(r.name || '') + (r.last ? '<small class="sd-last">' + esc(r.last) + '</small>' : '') + '</span>' +
        (r.sets ? '<span class="sd-sets">' + r.sets.map(function (x) { return '<span class="sd-set' + (x.cls ? ' ' + x.cls : '') + '">' + esc(x.text) + '</span>'; }).join('') + '</span>' : '<span></span>') +
        '</div>';
    }).join('');
    return '<div class="sd-sec">' + head + rows + '</div>';
  }

  /* #2103 run sections: one card per section, plan target in the header, one Done chip.
     list: [{name, target, kind, done: {elapsed, distance_km, avg_pace, avg_hr, under_plan} | null}] */
  function runSections(list, sum) {
    list = list || [];
    if (!list.length) return '';
    var out = '<span class="sd-lbl">Sections · plan vs done' + (sum ? ' <span class="sd-sum">(' + esc(sum) + ')</span>' : '') + '</span><span class="sd-sub sd-sub-tight">Per-rep detail lives in Laps and Effort below.</span>';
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

  /* #2104 strength breakdown. Board: StrengthSession.dc.html.
     board: {tiles:[{label,value,sub}], sections:[{badge,badgeStyle,name,meta,rows:[{label,name,chips:[{text,status}]}]}], last3:{title,line}|null} */
  /* #2131: "29 min" / "3,410 kg" render as number + small unit on one line; "27 / 28" stays whole. */
  function tileValue(v) {
    var m = /^([\d,.]+)\s+([A-Za-z]+)$/.exec(String(v == null ? '' : v));
    return m ? '<span class="sd-num">' + esc(m[1]) + '</span><span class="sd-unit">' + esc(m[2]) + '</span>' : esc(v);
  }
  function strengthTiles(tiles) {
    return '<div class="sd-tiles sd-tiles5">' + (tiles || []).map(function (t) { return tile(t.label, tileValue(t.value), t.sub); }).join('') + '</div>';
  }
  function strengthSectionList(sections, state) {
    if (state === 'empty' || !sections || !sections.length) {
      return '<div class="sd-card sd-empty"><span class="sd-sub">No sets logged</span> · <a href="#" data-sd-act="log-sets">Log sets</a></div>';
    }
    if (state === 'planned') {
      var pl = '<div class="sd-sechead"><span class="sd-lbl">Not logged yet</span><button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="log-sets">Log sets</button></div>';
      sections.forEach(function (s) {
        pl += sectionCard({
          badge: s.badge, badgeStyle: s.badgeStyle, name: s.name, sub: s.meta,
          rows: (s.rows || []).map(function (r) {
            return { label: r.label, name: r.name, done: false, sets: (r.chips || []).map(function (c) { return { text: c.text, cls: '' }; }) };
          }),
        });
      });
      return pl;
    }
    var legend = '<span class="sd-legend"><span class="sd-set ok">done</span><span class="sd-set low">under plan</span><span class="sd-set">planned</span></span>';
    var out = '<div class="sd-sechead"><span class="sd-lbl">Sections</span>' + legend + '</div>';
    sections.forEach(function (s) {
      out += sectionCard({
        badge: s.badge, badgeStyle: s.badgeStyle, name: s.name, sub: s.meta,
        rows: (s.rows || []).map(function (r) {
          return { label: r.label, name: r.name, done: true, sets: (r.chips || []).map(function (c) { return { text: c.text, cls: c.status === 'planned' ? '' : c.status }; }) };
        }),
      });
    });
    return out;
  }
  function lastThree(l) {
    if (!l) return '';
    return '<div class="sd-card"><span class="sd-lbl">' + esc(l.title) + '</span><span class="sd-mono">' + esc(l.line) + '</span></div>';
  }
  /* Sections, then the fitness signal (HTML from the caller), then the anchor lift history. */
  function strengthBoard(board, signalHtml) {
    board = board || {};
    /* #2387 same closed details as a run: fitness signal and last three sit behind one row. */
    var inner = (signalHtml || '') + lastThree(board.last3);
    return strengthSectionList(board.sections, board.state) + (inner ? moreDetail('Fitness signal · last 3', inner) : '');
  }

  /* #2108 plan vs done actions. Board: WeekScenarios.dc.html (drawers 1-3, cases 4-5).
     a = GET /api/planned-sessions/{id}/drawer payload. */
  /* #2186 race session: Race · name · est vs ran, with the Season link (href from RaceLink, the one URL owner). */
  function racePlanLine(d) {
    var r = d.race, href = global.RaceLink ? global.RaceLink.seasonHref(r.id) : '#';
    return '<div class="sd-plan"><b>Race</b> · ' + esc(r.name) +
      (r.estimateSeconds ? ' · est ' + fmtDur(r.estimateSeconds) : '') + (r.resultSeconds ? ' vs ran ' + fmtDur(r.resultSeconds) : '') +
      ' · <a href="' + esc(href) + '" data-sd-season>Season ›</a></div>';
  }
  function planLine(d, variant) {
    if (d.race) return racePlanLine(d);
    if (variant === 'planned') {
      return d.coachNote ? '<div class="sd-plan"><b>Coach note</b> · ' + esc(d.coachNote) + '</div>' : '';
    }
    if (!d.plannedId) {
      return '<div class="sd-plan">Unplanned · <a href="#" data-sd-act="match">Match another plan…</a></div>';
    }
    var a = d.action || {};
    var s = '<b>Counts for</b> ' + esc(d.planName || a.name || 'plan');
    if (a.moved && a.plan_label) s += ' planned <b>' + esc(fmtDay(a.planned_date)) + '</b>.';
    if (d.plannedBy) s += ' · planned by ' + esc(d.plannedBy);
    if (d.movedFrom && !(a.moved && a.plan_label)) s += ' · moved from ' + esc(d.movedFrom);
    var reason = a.moved && a.match_reason ? '<br><span class="sd-sub">' + esc(a.match_reason) + '</span>' : '';
    var links = ' · <a href="#" data-sd-act="unlink">' + (a.moved ? 'Not this plan · unlink' : 'unlink') + '</a> · <a href="#" data-sd-act="match">Match another plan…</a>';
    return '<div class="sd-plan">' + s + reason + links + '</div>' + partialBlock(a) + insteadBlock(a);
  }

  /* Partial: plan vs done total, optional Why cut short?, three actions. */
  function partialBlock(a) {
    if (a.state !== 'partial' || !a.total) return '';
    var opts = '<option value="">Why cut short? (optional)</option>' + (a.short_reasons || []).map(function (r) {
      return '<option value="' + esc(r) + '"' + (a.short_reason === r ? ' selected' : '') + '>' + esc(r) + '</option>';
    }).join('');
    return '<div class="sd-plan sd-act-block"><span class="sd-between"><span>Total</span><b class="sd-mono">' + esc(a.total.text) + '</b></span>' +
      '<select class="rv-btn rv-btn--secondary rv-btn--sm sd-wide" data-sd-field="short_reason" aria-label="Why it was cut short">' + opts + '</select>' +
      '<span class="sd-row sd-end"><a href="#" class="sd-link" data-sd-act="count-done">Count as done</a>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="unlink">Unlink</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="keep-partial">Keep as partial</button></span></div>';
  }

  /* Instead-of: move the planned session, or say it was a separate one. */
  function insteadBlock(a) {
    if (a.state !== 'instead_of') return '';
    return '<div class="sd-plan sd-act-block"><span class="sd-row sd-wrap">' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="move-plan">Move ' + esc(a.name || 'planned session') + ' to another day…</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="separate">It was a separate session</button></span></div>';
  }

  /* Missed: three choices, each with its week effect before confirming. a.days = [{date,label,tss}]. */
  function missedBlock(a) {
    if (!a || a.state !== 'missed') return '';
    var fx = a.effects || {};
    var days = (a.days || []).map(function (x) {
      return '<option value="' + esc(x.date) + '">' + esc(x.label) + ' · ' + (x.tss > 0 ? int(x.tss) + ' TSS' : 'free') + '</option>';
    }).join('');
    var skip = (a.skip_reasons || []).map(function (r) { return '<option value="' + esc(r) + '">' + esc(String(r).replace('_', ' ')) + '</option>'; }).join('');
    return '<div class="sd-plan sd-rules">' +
      '<div class="sd-rule"><b>Log it</b><span>I did it but it didn\'t sync. Opens the session form prefilled from the plan.<span class="sd-sub sd-fx"> ' + esc(fx.log || '') + '</span></span></div>' +
      '<div class="sd-rule"><b>Move to…</b><span><select class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-field="move_day" aria-label="Move to day">' + days + '</select><span class="sd-sub sd-fx"> ' + esc(fx.move || '') + '</span></span></div>' +
      '<div class="sd-rule"><b>Skip…</b><span><select class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-field="skip_reason" aria-label="Skip reason">' + skip + '</select> Never counted as missed again.<span class="sd-sub sd-fx"> ' + esc(fx.skip || '') + '</span></span></div></div>' +
      '<span class="sd-row sd-end"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="skip-plan">Skip…</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="move-day">Move to…</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="log-it">Log it</button></span>';
  }

  /* #2118 planned strength: section cards, exercise names only. */
  function tplNotice(on) {
    if (!on) return '';
    // #2346: the link shows for every user who can tag their own templates (backend `can_tag_templates`);
    // "Ask your admin" only when the backend says the user cannot. Until we know, the link shows.
    if (window.fetchCurrentUser) window.fetchCurrentUser().then(function (u) {
      var can = !u || u.can_tag_templates !== false;
      Array.prototype.forEach.call(document.querySelectorAll('[data-sd-tpl-notice]'), function (el) {
        el.querySelector('[data-adm]').hidden = !can; el.querySelector('[data-nonadm]').hidden = can;
      });
    }).catch(function () {});
    return alertBox('amber', 'Using the basic template · <span data-adm>' +
      '<a href="/admin/plan-library?tab=templates&tag=untagged">tag your templates in Plan library</a></span>' +
      '<span data-nonadm hidden>Ask your admin to tag templates</span>', ' data-sd-tpl-notice');
  }
  function strengthPlanned(sections, fallback) {
    if (!sections || !sections.length) return '';
    return tplNotice(fallback) + '<span class="sd-lbl">Sections</span>' + sections.map(function (s) {
      return sectionCard({ badge: s.badge, badgeStyle: s.badgeStyle, name: s.name, sub: s.meta,
        rows: (s.rows || []).map(function (r) {
          var sets = [r.rx || r.sets_reps, r.rest].filter(Boolean).map(function (t) { return { text: t }; });
          if (r.hint) sets.push({ text: r.hint, cls: 'sd-hint' });
          return { label: r.label, name: r.name, sets: sets.length ? sets : null };
        }) });
    }).join('');
  }

  /* #2387 one sentence from the backend (run_drawer.verdict): {title, text, tone}. */
  function runVerdict(v) {
    if (!v) return '';
    return '<div class="sd-verdict sd-verdict--' + esc(v.tone || 'neutral') + '" id="sdVerdict"><b>' + esc(v.title) + '</b><span>' + esc(v.text) + '</span></div>';
  }
  /* #2387 closed "More detail" row; inner is already-built HTML. */
  function moreDetail(summary, inner) {
    return '<details class="sd-acc sd-more-detail" id="sdDetails"><summary><span>More detail <span class="sd-sp">' + esc(summary) + '</span></span><span class="sd-sp">▾</span></summary><div class="sd-acc-in">' + inner + '</div></details>';
  }

  /* variant: 'planned' | 'run' | 'strength'. */
  function body(variant, d) {
    d = d || {};
    var h = titleBlock(d, variant);
    var tiles;
    if (variant === 'planned') {
      tiles = tile('Day', dayTile(d)) +
        tile('Duration', d.durationMin != null ? '<span class="sd-num">' + Math.round(d.durationMin) + '</span><span class="sd-unit">min</span>' : '—') +
        tile('TSS', '<span class="sd-tss" id="sd-tss">~' + int(d.tss) + '</span> TSS');
    } else {
      h += '<div class="sd-pills" id="sd-pills"></div>';
      if (variant === 'run') {
        /* #2387 order: name/date/type/RPE/plan, five tiles, TSS note, one sentence. */
        tiles = tile('Distance', '<span class="sd-km">' + (d.distanceKm != null ? String(parseFloat((+d.distanceKm).toFixed(2))) : '—') + '</span>' + (d.distanceKm != null ? ' km' : '')) +
          tile('Time', esc(fmtDur(d.durationSec))) +
          tile('Pace', esc(d.paceSec ? fmtPace(d.paceSec) : '—')) +
          tile('Heart rate', d.avgHr ? esc(String(Math.round(d.avgHr))) + ' bpm' : '—') +
          tile('TSS', d.tss != null ? esc(String(Math.round(d.tss))) : '—');
        h += planLine(d, variant) + '<div class="sd-tiles sd-tiles5" id="sdTiles">' + tiles + '</div>' +
          (d.tssNote ? '<p class="sd-note">' + esc(d.tssNote) + '</p>' : '') + runVerdict(d.verdict) +
          '<div id="sd-run-sections"></div>';
        return h;
      } else {
        tiles = null;
      }
    }
    if (variant === 'planned' && d.changedFrom) h += '<p class="sd-changed" data-sd-changed>Changed from ' + esc(d.changedFrom) + '. ' + esc(d.changedNote || '') + '</p>';
    h += (tiles == null ? strengthTiles(d.tiles) : '<div class="sd-tiles">' + tiles + '</div>') + planLine(d, variant);
    if (variant === 'planned') {
      h += (d.action && d.action.state === 'missed' ? missedBlock(d.action) : '') + runSections(d.sections, d.sectionsSum) + strengthPlanned(d.strengthSections, d.templateFallback);
    } else if (variant === 'strength') {
      h += (d.sectionsHtml || '');
    } else {
      h += runSections(d.sections) + '<div id="sd-run-sections"></div>';
    }
    return h;
  }

  function footer(variant, isDraft) {
    if (variant === 'planned') {
      return '<div class="sd-foot"><button type="button" class="rv-btn rv-btn--sm rv-btn--danger" data-sd-act="' + (isDraft ? 'discard' : 'skip') + '">' + (isDraft ? 'Discard' : 'Skip') + '</button>' +
        '<span class="sd-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="edit">Edit</button>' +
        '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="' + (isDraft ? 'keep' : 'done') + '">' + (isDraft ? 'Keep' : 'Done') + '</button></span></div>';
    }
    return '<div class="sd-foot"><span class="sd-more"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="more" aria-haspopup="menu">⋯ More</button></span>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="edit">Edit</button></div>';
  }

  /* #2168 copy ids for debugging. ids: {session, workout, race, date}; missing ones are left out. */
  function idsText(ids) {
    ids = ids || {};
    return [['session', ids.session], ['workout', ids.workout], ['race', ids.race], ['date', ids.date]]
      .filter(function (p) { return p[1]; }).map(function (p) { return p[0] + '=' + p[1]; }).join(' ');
  }
  function idsFooter(ids) {
    ids = ids || {};
    var primary = ids.session || ids.workout || ids.race;
    if (!primary) return '';
    return '<div class="sd-ids"><span class="sd-ids-id">' + esc(String(primary).slice(0, 8)) + '…</span>' +
      '<button type="button" class="sd-ids-copy" data-sd-act="copy-ids" aria-label="Copy ids" title="Copy ids">copy</button></div>';
  }
  /* Clipboard with a hidden-textarea fallback for non-secure contexts (plain HTTP .local). Returns a promise of success. */
  function copyText(text) {
    var nav = global.navigator, doc = global.document;
    function fallback() {
      try {
        var ta = doc.createElement('textarea');
        ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
        doc.body.appendChild(ta); ta.select();
        var ok = doc.execCommand('copy');
        doc.body.removeChild(ta);
        return ok !== false;
      } catch (e) { return false; }
    }
    if (nav && nav.clipboard && nav.clipboard.writeText) {
      return nav.clipboard.writeText(text).then(function () { return true; }, function () { return fallback(); });
    }
    return Promise.resolve(fallback());
  }
  function copyIds(ids, toast) {
    var t = idsText(ids);
    if (!t) return Promise.resolve(false);
    return copyText(t).then(function (ok) { if (toast) toast(ok ? 'Copied' : 'Could not copy'); return ok; });
  }

  global.SessionDrawerView = {
    idsText: idsText, idsFooter: idsFooter, copyText: copyText, copyIds: copyIds,
    header: header, alertBox: alertBox, sectionName: sectionName, body: body, footer: footer, strengthBoard: strengthBoard, missedBlock: missedBlock, partialBlock: partialBlock, insteadBlock: insteadBlock, lastThree: lastThree, titleBlock: titleBlock, strengthTiles: strengthTiles, runVerdict: runVerdict, moreDetail: moreDetail,
    fmtDay: fmtDay, fmtDayShort: fmtDayShort, fmtDur: fmtDur, fmtPace: fmtPace, sectionCard: sectionCard, runSections: runSections,
  };
})(typeof window !== 'undefined' ? window : this);
