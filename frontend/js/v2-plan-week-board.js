(function () {
  'use strict';

  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };

  var rfState = null; /* #2287 proposal state for the viewed week */

  function csrfFetch(url, opts) {
    var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
      ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return fetchFn(url, opts);
  }

  function toast(msg) {
    if (window.RevampUI && window.RevampUI.showToast) {
      window.RevampUI.showToast(msg);
    }
  }

  var COACH_WEEK_EXAMPLE = [
    "Mon rest",
    "Tue easy 60min",
    "Wed interval 40min",
    "Thu tempo 50min",
    "Fri easy 45min",
    "Sat long 130min",
    "Sun rest",
  ].join("\n");

  var COACH_WEEK_PROMPT = [
    "# Coach week import — prompt + template",
    "",
    "Paste this into Claude (or any assistant) with your coach's week",
    "(notes, screenshot description, or a photo). Ask it to return only",
    "the import lines — nothing else. Then paste those lines into",
    "perf-coach → Training → Import coach week → Preview.",
    "",
    "---",
    "",
    "Convert the following training week into perf-coach import lines.",
    "",
    "Rules:",
    "- One session per line. No headings, bullets, markdown, or commentary.",
    "- Format: {Day} {type} {load}",
    "- Day: Mon Tue Wed Thu Fri Sat Sun (full names are also fine).",
    "- Type must be exactly one of: easy, long, tempo, interval, hills, race, rest.",
    "- Load is duration (60min or 1.5h), distance (18km), or repeats (2km x 7).",
    "- Prefer minutes when you know them. Distance-only lines work if a recent easy pace is on file.",
    "- Rest days are just: Sun rest",
    "- Two sessions on the same day → two lines with the same day.",
    "- Skip strength, gym, mobility, and notes that are not a run.",
    "- Do not invent sessions. If a day is blank, omit it or use rest.",
    "- If the coach wrote paces or watts, drop them — this format has no pace field.",
    "",
    "Example (this is a valid week):",
    "",
    COACH_WEEK_EXAMPLE,
    "",
    "Coach notes / photo transcription:",
    "",
    "[paste the week here]",
    "",
  ].join("\n");

  function downloadText(name, content, mime) {
    var blob = new Blob([content], { type: mime || "text/plain;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, 100);
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    var ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) { /* ignore */ }
    document.body.removeChild(ta);
    return Promise.resolve();
  }

  /* #2099: board items -> the shared SessionCard model (frontend/js/lib/session-card.js). */
  /* #2112: the payload card (backend week_view) maps 1:1 onto SessionCard; nothing is re-derived here. */
  function cardModel(item, isDraft) {
    var kind = (item.kind || '').toLowerCase();
    var st = item.status || 'planned';
    var state = isDraft ? 'draft' : (kind === 'race' ? 'race' : (item.state || st));
    var done = st === 'done';
    var moved = item.moved_from ? item.moved_from.label : null;
    var planName = item.instead_of ? item.instead_of.name : (done && item.plan_name && item.plan_name !== item.name ? item.plan_name : null);
    return {
      state: state, kind: kind, subtype: item.run_subtype, typeLabel: item.type_label, kindLabel: item.kind_label, detailLabel: item.detail_label, name: item.name, subtitle: item.subtitle, resultLabel: item.result_label, date: item.planned_date,
      plannedId: item.planned_id, workoutId: item.workout_id, raceId: item.race_id,
      source: item.source, sources: item.sources, planSource: done ? item.plan_source : null,
      durationMin: state === 'skipped' ? null : item.duration_min,
      distanceKm: state === 'skipped' ? null : item.distance_km,
      tss: state === 'skipped' ? null : item.tss, approx: isDraft || (!done && state !== 'race'),
      percent: item.percent, planName: planName, movedFrom: moved,
      skipReason: item.skip_reason, priority: item.priority,
      draggable: state === 'planned' || state === 'draft' || state === 'missed',
      slot: item.slot, ladderStep: item.ladder_step, why: item.why, paceLine: item.pace_line, powerLine: item.power_line,
      rpeLine: item.rpe_line, structureLine: item.structure_line, strengthRows: item.strength_rows,
    };
  }

    /* #2100 Training > Week v2. Mock: docs/revamp/mocks/v3/TrainingWeekV2.dc.html.
       Header card (nav, toolbar, four numbers, bar, rules) + board + next week. */
    var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var WD3 = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

    function todayIso() {
      var ac = window.AppCommon || {};
      return ac.todayISO ? ac.todayISO() : new Date().toISOString().slice(0, 10);
    }

    function dayNum(iso) {
      var p = String(iso || '').split('-');
      return p.length === 3 ? String(parseInt(p[2], 10)) : iso;
    }

    /* "Mon 14" */
    function wkDay(iso) {
      var p = String(iso || '').split('-');
      if (p.length !== 3) return String(iso || '');
      return WD3[new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()] + ' ' + parseInt(p[2], 10);
    }

    function fmtWeekOf(start, end) {
      var a = String(start || '').split('-');
      var b = String(end || start || '').split('-');
      var ad = parseInt(a[2], 10);
      var bd = parseInt(b[2], 10);
      var am = parseInt(a[1], 10);
      var bm = parseInt(b[1], 10);
      if (!am) return start;
      if (am === bm) return ad + ' – ' + bd + ' ' + MONTHS[am - 1];
      return ad + ' ' + MONTHS[am - 1] + ' – ' + bd + ' ' + MONTHS[bm - 1];
    }

    function phaseLabel(phase) {
      var p = String(phase || '').replace(/_/g, ' ').trim();
      if (!p || p === 'general') return '';
      return p.replace(/\b\w/g, function (c) { return c.toUpperCase(); });
    }

    function weekRel(ws, today) {
      var ac = window.AppCommon || {};
      if (!ac.addDaysISO) return '';
      if (today >= ws && today <= ac.addDaysISO(ws, 6)) return 'this week';
      if (ws === ac.addDaysISO(today, 7 - ((new Date(today + 'T12:00:00Z').getUTCDay() + 6) % 7))) return 'next week';
      return '';
    }

    function farOut(ws, today) {
      var ac = window.AppCommon || {};
      if (!ac.addDaysISO || !ws || !today) return false;
      var dow = (new Date(today + 'T12:00:00Z').getUTCDay() + 6) % 7;
      return ws > ac.addDaysISO(today, -dow); /* any week after the current one */
    }

    function raceOfWeek(data) {
      var found = null;
      (data.days || []).forEach(function (d) {
        (d.items || []).forEach(function (it) {
          if (!found && String(it.kind || it.session_type || '').toLowerCase().indexOf('race') >= 0) found = { day: d, item: it };
        });
      });
      return found;
    }

    /* #2324: notes come from the payload; JS only lays them out (first 2, Show all for the rest). */
    function notesHtml(notes) {
      if (!notes.length) return '';
      var more = notes.length > 2;
      return '<blockquote class="wk-why" id="v3-draft-notes"><div class="wk-why-t">Why this draft</div><ul>' +
        notes.map(function (n, i) { return '<li' + (more && i >= 2 ? ' hidden data-why-extra=""' : '') + '>' + esc(n) + '</li>'; }).join('') + '</ul>' +
        (more ? '<button type="button" class="wk-link wk-link--btn" id="v3-why-toggle" aria-expanded="false">Show all (' + notes.length + ')</button>' : '') +
        '</blockquote>';
    }

    function headerHtml(data, wl, today) {
      wl = wl || {};
      var done = Math.round(wl.logged_tss || 0);
      var drafts = Math.round(data.draft_tss != null ? data.draft_tss : (data.drafts || []).reduce(function (a, it) { return a + (it.estimated_tss || 0); }, 0));
      var planned = Math.round(wl.planned_tss || 0);
      var ahead = planned + drafts;
      var aheadUnit = drafts && planned ? 'planned + draft' : (drafts ? 'draft' : 'planned');
      var target = Math.round(wl.target_tss || 0);
      var raceTss = Math.round(wl.race_tss || 0);
      var plan = target; /* #2252: one field — applied LoadPlanWeek.target_tss; race is its own segment */
      var race = raceOfWeek(data);
      var raceSub = race ? (String(race.day.label || '').slice(0, 3) + ' · ' + String(race.item.name || '').split(' ')[0]) : 'none this week';
      var phase = wl.phase_label || phaseLabel(wl.phase);
      var rel = weekRel(data.week_start, today);
      var raceBit = race ? (race.item.name || 'Race').replace(/\s+(half\s+)?marathon$/i, function (m, h) { return h ? ' Half' : ''; }) +
        ' (' + esc(String(race.item.priority || 'C')) + ') ' + String(race.day.label || '').slice(0, 3) : '';
      var sub = [phase, rel, raceBit].filter(Boolean).join(' · ');
      var nothing = !done && !planned && !drafts;
      var rules = nothing
        ? '<li class="wk-rule wk-rule--idle">Rules not checked yet</li>'
        : (data.checks || []).map(function (c) {
            var add = c.key === 'strength' && !c.ok
              ? ' · <button type="button" class="wk-link wk-link--btn" id="v2-rule-add-strength">+ Add strength</button>' : '';
            return '<li class="wk-rule" data-check="' + esc(c.key) + '"><b class="' + (c.ok ? 'wk-ok">✓' : 'wk-warn">!') + '</b><span>' + esc(c.text) + add + '</span></li>';
          }).join('');
      var showSk = window.V2TrainingPlan && window.V2TrainingPlan.showSkipped;
      var rfs = rfState;
      var menu =
        '<div class="wk-menu" id="v2-week-menu" hidden role="menu">' +
        (drafts ? '<button type="button" class="wk-menu-i" role="menuitem" id="v3-draft-accept-all">Keep all drafts</button>' +
          '<button type="button" class="wk-menu-i" role="menuitem" id="v3-draft-discard">Discard drafts</button>' : '') +
        (rfs && rfs.enabled ? '<button type="button" class="wk-menu-i" role="menuitem" id="v3-refine-now"' + (rfs.left <= 0 ? ' disabled' : '') + '>Refine with AI now <span class="rf-sub">' + rfs.left + ' of ' + rfs.max + ' left</span></button>' : '') +
        '<button type="button" class="wk-menu-i" role="menuitem" id="v2-coach-import-open">' + (data.coach_imported ? 'Re-import coach week' : 'Import coach week') + '</button>' +
        '<button type="button" class="wk-menu-i" role="menuitem" id="v2-week-export">Export</button>' +
        '<button type="button" class="wk-menu-i" role="menuitem" id="v2-plan-settings-menu">Plan settings</button>' +
        '</div>';
      function num(label, big, unit) {
        var nv = Number(big);
        var cnt = isFinite(nv) && String(big) !== '' ? ' data-count="' + esc(label) + '" data-val="' + nv + '"' : '';
        return '<div class="wk-num"><span class="wk-lbl">' + label + '</span><div class="wk-big"><span' + cnt + '>' + big + '</span> ' + unit + '</div></div>';
      }
      function oneDp(n) {
        var x = Math.round(Number(n) * 10) / 10;
        if (!isFinite(x)) x = 0;
        return Math.abs(x - Math.round(x)) < 0.05 ? String(Math.round(x)) : x.toFixed(1);
      }
      /* X-5: every width, number and the line text come from data.bars (backend owner); JS only paints. */
      function barHtml(b, key, code) {
        if (!b) return '';
        function seg(cls, k, w) { return w ? '<span class="' + cls + '" data-bar="' + code + k + '" style="width:' + w + '%"></span>' : ''; }
        var wrap = '<div class="wk-barwrap" title="' + esc(b.tooltip || b.line) + '"><div class="wk-bar wk-bar--' + key + (b.over ? ' wk-bar--over' : '') + '" role="img" aria-label="' + esc(b.unit + ': ' + b.line) + '">' +
          seg('wk-seg wk-seg--done', 'd', b.done_pct) + seg('wk-seg wk-seg--plan', 'p', b.planned_pct) +
          seg('wk-seg wk-seg--draft', 'f', b.draft_pct) + '</div>' +
          (b.target_pct != null ? '<span class="wk-tick" style="left:' + b.target_pct + '%"></span>' : '') + '</div>';
        return '<div class="wk-brow"><span class="wk-bl">' + esc(b.unit) + '</span>' + wrap +
          '<span class="wk-bn" title="' + esc(b.tooltip || b.line) + '">' + esc(b.text || b.line) + '</span></div>';
      }
      return '<div class="rv-card wk-head">' +
        '<div class="wk-head-top">' +
        '<div class="wk-nav">' +
        '<button type="button" class="wk-ib" id="v2-week-prev" aria-label="Previous week">‹</button>' +
        '<button type="button" class="wk-ib" id="v2-week-next" aria-label="Next week">›</button>' +
        '<div class="wk-nav-t"><span class="wk-range">' + esc(fmtWeekOf(data.week_start, data.week_end)) + '</span>' +
        '<span class="wk-sub" id="v2-week-sub">' + esc(sub) + ((data.days || []).some(function (d) { return d.recovery; }) ? ' \u00b7 <button type="button" class="wk-link wk-link--btn" data-rec-open="">Change recovery</button>' : '') + (nothing ? (sub ? ' · ' : '') + (farOut(data.week_start, today) ? 'Sessions are drafted week by week. Press Draft the week to plan this one now.' : 'Nothing planned yet') : '') + '</span></div>' +
        '</div>' +
        '<div class="wk-tools">' +
        '<span class="wk-more gd-wrap"><button type="button" class="rv-btn rv-btn--primary" id="v3-draft-week" aria-haspopup="menu" aria-expanded="false">Draft the week ▾</button>' +
        (window.V3GuidedDraft ? window.V3GuidedDraft.menuHtml(rfs) : '') + '</span>' +
        '<span class="wk-more"><button type="button" class="rv-btn rv-btn--secondary" id="v2-week-more" aria-haspopup="menu" aria-expanded="false" aria-label="More week actions">More ▾</button>' + menu + '</span>' +
        '</div></div>' +
        '<div id="rf-notice-host">' + (window.RefineAI ? window.RefineAI.noticeHtml(rfs) : '') + '</div>' +
        '<div class="wk-nums">' +
        num('Done', done, '<span class="wk-unit">TSS</span>') +
        num('Still ahead', ahead, '<span class="wk-unit">' + aheadUnit + '</span>') +
        num('Race', raceTss || '—', '<span class="wk-unit">' + esc(raceSub) + '</span>') +
        '<div class="wk-num"><span class="wk-lbl">Week target</span><div class="wk-big"><span' + (plan ? ' data-count="Week target" data-val="' + plan + '"' : '') + '>' + (plan || '—') + '</span>' +
        ' <a class="wk-link" href="/v2/performance?tab=season">from Season ›</a>' +
        ' <button type="button" class="rv-btn rv-btn--icon" id="v2-plan-settings-gear" aria-label="Plan settings" title="Plan settings"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h0a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h0a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v0a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg></button>' +
        (raceTss ? '<div class="wk-sub">+ race ' + raceTss + '</div>' : '') + '</div></div></div>' +
        '<div class="wk-prog">' + barHtml((data.bars || {}).km, 'km', 'k') + barHtml((data.bars || {}).tss, 'tss', 't') +
        ((data.bars || {}).strength_line ? '<div class="wk-sub" id="wk-strength-line">' + esc(data.bars.strength_line) + '</div>' : '') +
        '<div class="wk-legrow">' +
        '<ul class="wk-rules">' + rules + '</ul>' +
        (data.skipped_count ? '<button type="button" class="wk-chip-btn" id="v2-show-skipped" aria-pressed="' + (showSk ? 'true' : 'false') + '">' + (showSk ? 'Hide skipped' : 'Show skipped') + ' (' + data.skipped_count + ')</button>' : '') +
        '</div>' +
        notesHtml(wl.draft_notes || []) +
        '</div></div>';
    }

    /* #2325: every blocked tag is a button that opens the blocked-dates popover for its range. */
    function blockedTagHtml(day) {
      return '<button type="button" class="wk-rec-tag wk-rec-tag--btn" data-blocked-tag data-bd-open="' + esc(day.date) +
        '" data-bd-start="' + esc(day.blocked.start || day.date) + '" data-bd-end="' + esc(day.blocked.end || day.date) + '">' +
        esc(day.blocked.text || day.blocked.label) + '</button>';
    }

    function dayColHtml(day, data, today) {
      var past = day.date < today;
      var isToday = day.date === today;
      var hasRace = (day.items || []).some(function (it) { return String(it.kind || '').toLowerCase() === 'race'; });
      var body = (day.items || []).map(function (it) { return window.SessionCard.html(cardModel(it, false)); }).join('') +
        (data.drafts || []).filter(function (it) { return it.planned_date === day.date; }).map(function (it) {
          return window.SessionCard.html(cardModel(it, true));
        }).join('') +
        (day.ghosts || []).map(window.SessionCard.ghostHtml).join('');
      /* #2120: past -> Nothing done; today -> empty; future -> Free day (faint). No "Rest day" text. */
      var isEmpty = !body;  /* #2385: a day with no card is one thin line at every width below desktop */
      if (!body) body = '<div class="wk-empty' + (!past && !isToday ? ' wk-empty--faint' : '') + '">' + (past ? 'Nothing done' : (isToday ? '' : 'Free day')) + '</div>';
      if (day.recovery) {
        body = '<button type="button" class="wk-rec-tag wk-rec-tag--btn" data-recovery-tag data-rec-open="' + esc(day.date) + '">' +
          (day.recovery.race_name ? 'Recovery after ' + esc(day.recovery.race_name) + ' \u00b7 day ' : 'Recovery \u00b7 day ') +
          day.recovery.day + ' of ' + day.recovery.of + '</button>' + body;
      }
      if (day.blocked) {
        body = blockedTagHtml(day) + body;
      }
      var add = (!past && !isToday && !hasRace)
        ? '<button type="button" class="wk-add" data-add-date="' + esc(day.date) + '" aria-label="Add a session on ' + esc(wkDay(day.date) + ' ' + MONTHS[parseInt(day.date.split('-')[1], 10) - 1]) + '">+</button>'
        : '';
      return '<div class="wk-day' + (isToday ? ' wk-day--today' : '') + (past ? ' wk-day--past' : '') + (isEmpty ? ' wk-day--empty' : '') + '" data-date="' + esc(day.date) + '" data-weekday="' + day.weekday + '">' +
        '<div class="wk-dh"><span><span class="wk-dn">' + esc((day.label || '').toUpperCase()) + '</span> <span class="wk-dd">' + esc(dayNum(day.date)) + '</span></span>' +
        (isToday ? '<span class="wk-chip-today">TODAY</span>' : add) + '</div>' + body + '</div>';
    }

    /* T-6: pain notes show a notice here only (no automatic change this week); Clear dismisses it. */
    function painNoticeHtml(data) {
      var n = data && data.pain_notice;
      if (!n || !n.active) return '';
      return '<div class="wk-pain-notice" role="status" data-pain-notice>' +
        '<span class="wk-pain-text">' + esc(n.text || 'Check this: pain note') + '</span>' +
        '<button type="button" class="rv-btn rv-btn--text" data-pain-clear>Clear</button></div>';
    }

    function bindPainNotice(rootEl, data) {
      var b = rootEl.querySelector('[data-pain-clear]');
      if (!b) return;
      b.onclick = function () {
        b.disabled = true;
        csrfFetch('/api/plan/pain-notice/clear', { method: 'POST', credentials: 'same-origin' }).then(function (r) {
          if (!r.ok) throw new Error('clear failed');
          data.pain_notice = { active: false, flags: [], text: null };
          var el = rootEl.querySelector('[data-pain-notice]');
          if (el) el.remove();
          toast('Notice cleared');
        }).catch(function () { b.disabled = false; toast('Could not clear the notice'); });
      };
    }

    function boardHtml(data, today) {
      return painNoticeHtml(data) + '<div class="rv-card wk-board-card"><div class="wk-board">' +
        data.days.map(function (d) { return dayColHtml(d, data, today); }).join('') + '</div>' +
        '<div class="wk-legend"><div class="wk-leg">' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-done"></span>Done (placed on the day you did it)</span>' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-plan"></span>Planned</span>' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-draft"></span>Draft · not counted until kept</span>' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-race"></span>Race (fixed, from Season)</span></div>' +
        '<span class="wk-sub">Click any card to open it. Drag a planned or draft card to another day.</span></div></div>';
    }

    function nextWeekHtml(nextStart, nextEnd, board, wl) {
      var days = (board && board.days) || [];
      var drafts = (board && board.drafts) || [];
      var phase = phaseLabel(wl && wl.phase);
      var target = wl && wl.target_tss != null ? Math.round(wl.target_tss) : null;
      var raceTss = wl && wl.race_tss ? Math.round(wl.race_tss) : 0;
      var cells = days.map(function (day) {
        var items = day.items || [];
        var dayDrafts = drafts.filter(function (it) { return it.planned_date === day.date; });
        var raceIt = items.filter(function (it) { return String(it.kind || '').toLowerCase() === 'race'; })[0];
        var head = wkDay(day.date);
        var tags = (day.recovery ? '<span class="wk-rec-tag" data-recovery-tag-preview>' + esc(day.recovery.race_name ? 'Recovery after ' + day.recovery.race_name : 'Recovery') + ' \u00b7 day ' + day.recovery.day + ' of ' + day.recovery.of + '</span>' : '') +
          (day.blocked ? blockedTagHtml(day) : '');
        if (raceIt) {
          var tss = raceIt.estimated_tss ? Math.round(raceIt.estimated_tss) + ' TSS' : '';
          return '<div class="wk-mc wk-mc--race"><b>' + esc(head + ' · ') + '<span class="wk-pri">' + esc(raceIt.priority || 'C') + '</span></b>' +
            esc(raceIt.name || 'Race') + (tss ? '<span class="wk-mm">' + tss + '</span>' : '') + tags + '</div>';
        }
        var all = items.concat(dayDrafts);
        if (!all.length) return '<div class="wk-mc"><b>' + esc(head) + '</b>' + tags + '</div>';
        var names = all.map(function (it) { return it.name; }).filter(Boolean).join(' · ');
        var sum = all.reduce(function (a, it) { return a + (it.estimated_tss || 0); }, 0);
        var approx = dayDrafts.length && !items.length;
        return '<div class="wk-mc' + (dayDrafts.length ? ' wk-mc--dr' : '') + '"><b>' + esc(head) + '</b>' + esc(names) +
          (sum ? '<span class="wk-mm">' + (approx ? '~' : '') + Math.round(sum) + ' TSS</span>' : '') + tags + '</div>';
      }).join('');
      return '<div class="rv-card wk-next"><div class="wk-next-h">' +
        '<div class="wk-next-t"><span class="wk-lbl">Next week · ' + esc(fmtWeekOf(nextStart, nextEnd)) + (phase ? ' · ' + esc(phase) : '') + '</span>' +
        '<span class="wk-sub">Drafted from the phase. Nothing counts until you open the week and keep it.</span></div>' +
        '<div class="wk-next-r"><span class="wk-mm">' + (target != null ? 'target ' + target : '') + (raceTss ? ' · race ' + raceTss : '') + '</span>' +
        '<button type="button" class="wk-link wk-link--btn" id="v2-open-next-week">Open week ›</button></div></div>' +
        '<div class="wk-next-grid">' + cells + '</div></div>';
    }

  function mount(host, options) {
    var state = { weekStart: options.weekStart, dragId: null, onWeekChanged: options.onWeekChanged };
    var loadGen = 0;

    function weekQuery() {
      return '?week_start=' + encodeURIComponent(state.weekStart);
    }

    function friendlyBoardError(r) {
      if (!r) return 'Could not load this week. Check your connection.';
      if (r.status === 401 || r.status === 403) return 'Session expired — refresh and try again.';
      return 'Could not load this week. Try again.';
    }

    function load() {
      var gen = ++loadGen;
      if (!options.fetchWeek) {
        return Promise.reject(new Error(friendlyBoardError()));
      }
      return options.fetchWeek(state.weekStart, 'board,week_load').then(function (data) {
        if (gen !== loadGen) return null;
        return data;
      });
    }

    /* #2279 Season load strip: the Season chart renderer, 2 weeks back / viewed week / 4 ahead. */
    function paintStrip(data) {
      var host = document.getElementById('v3-week-strip');
      if (!host || !window.V3SeasonStrip || !data || !data.week_start) return;
      var ws = data.week_start;
      /* #2380 The strip loads on its own: the board is already painted. The host keeps its height
         (v3.css) and shows a plain placeholder, or a short message with Try again if the call fails. */
      function note(msg, retry) {
        host.innerHTML = '<div class="rv-card wk-strip-card wk-strip-card--note"><div class="wk-strip-head"><span class="wk-lbl">Season load</span></div>' +
          '<p class="wk-strip-msg">' + esc(msg) + '</p>' + (retry ? '<button type="button" class="rv-btn" id="v3-strip-retry">Try again</button>' : '') + '</div>';
        var rb = host.querySelector('#v3-strip-retry');
        if (rb) rb.onclick = function () { paintStrip(data); };
      }
      if (!host.querySelector('svg')) note('Loading season load…', false);
      var req = csrfFetch('/api/v2/season/strip?week=' + encodeURIComponent(ws), { credentials: 'same-origin' });
      req.then(function (r) { return r.ok ? r.json() : null; }).then(function (b) {
        if (state.weekStart !== ws) return;
        if (!b) { note('Season load could not be loaded.', true); return; }
        host.innerHTML = '<div class="rv-card wk-strip-card"><div class="wk-strip-head"><span class="wk-lbl">Season load</span>' +
          '<a class="wk-link" id="v3-strip-open-season" href="' + esc(b.season_url) + '">Open Season ›</a></div>' +
          '<div class="wk-strip-scroll">' + window.V3SeasonStrip.render(b.weeks || [], { today: b.today, current_week: b.current_week, openWeek: b.viewed_week, fit: true }) + '</div></div>';
        host.querySelectorAll('svg [data-week]').forEach(function (g) {
          g.style.cursor = 'pointer';
          g.addEventListener('click', function () { gotoWeek(g.getAttribute('data-week')); });
          g.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); gotoWeek(g.getAttribute('data-week')); } });
        });
      }).catch(function () { if (state.weekStart === ws) note('Season load could not be loaded.', true); });
    }

    function gotoWeek(iso) {
      if (!iso || iso === state.weekStart) return;
      state.weekStart = iso;
      if (state.onWeekChanged) state.onWeekChanged(iso);
      refresh();
    }

    function paintNextWeek(data) {
      var nextHost = document.getElementById('v3-week-bottom');
      if (!nextHost || !data || !data.week_start) return;
      var ac = window.AppCommon || {};
      var nextStart = ac.addDaysISO ? ac.addDaysISO(data.week_start, 7) : data.week_start;
      var nextEnd = ac.addDaysISO ? ac.addDaysISO(data.week_start, 13) : data.week_end;
      function paint(board, wl) {
        if (state.weekStart !== data.week_start) return;
        /* #2120: viewing next week -> show the week after only when it has sessions. */
        var viewingNext = weekRel(data.week_start, todayIso()) === 'next week';
        var has = ((board && board.days) || []).some(function (d) { return (d.items || []).length; }) || ((board && board.drafts) || []).length;
        if (viewingNext && !has) { nextHost.innerHTML = ''; return; }
        nextHost.innerHTML = nextWeekHtml(nextStart, nextEnd, board, wl);
        bindBlocked(nextHost, nextStart);
        var open = nextHost.querySelector('#v2-open-next-week');
        if (open) open.onclick = function () { shiftWeek(7); };
      }
      if (!options.fetchWeek) { paint({ days: [] }, null); return; }
      options.fetchWeek(nextStart, 'board,week_load').then(function (payload) {
        paint((payload && payload.board) || { days: [] }, payload && payload.week_load);
      }).catch(function () { paint({ days: [] }, null); });
    }

    function applyWeekLoad(wl) {
      state.lastWl = wl;
      if (state.data) paintHeader();
      return wl;
    }

    function applyPayload(payload) {
      if (!payload) return;
      if (payload.board && payload.week_load) payload.week_load.rules = payload.board.rules;
      if (payload.board && payload.rail) payload.board.coach_imported = !!payload.rail.coach_imported;
      if (payload.week_load !== undefined) state.lastWl = payload.week_load;
      if (payload.board) render(payload.board);
      else if (payload.week_load !== undefined) applyWeekLoad(payload.week_load);
    }

    function afterSave(info) {
      if (info && info.id) state.pulseId = info.id;
      if (window.V2TrainingPlan && window.V2TrainingPlan.weekCacheInvalidate) {
        window.V2TrainingPlan.weekCacheInvalidate(state.weekStart);
      }
      refresh();
    }

    function openNew(d, onlyType) {
      if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
        window.V2SessionEditor.openPlanned({
          plannedDate: d || '',
          onlyType: onlyType || null,
          weekStart: state.data ? state.data.week_start : state.weekStart,
          onSaved: function () { state.dropDate = d || ''; afterSave(); },
        });
      } else {
        toast('Session editor did not load. Refresh and try again.');
      }
    }

    /* #2134: toast with an Undo button (no browser dialogs). */
    function undoToast(msg, onUndo) {
      var old = document.getElementById('rv-undo-toast');
      if (old) old.remove();
      var el = document.createElement('div');
      el.id = 'rv-undo-toast';
      el.className = 'rv-undo-toast';
      el.setAttribute('role', 'status');
      el.innerHTML = '<span>' + esc(msg) + '</span><button type="button" class="rv-btn rv-btn--text rv-btn--sm" id="rv-undo-btn">Undo</button>';
      document.body.appendChild(el);
      var t = window.setTimeout(function () { el.remove(); }, 8000);
      el.querySelector('#rv-undo-btn').onclick = function () { window.clearTimeout(t); el.remove(); onUndo(); };
    }

    /* One optimistic request: caller animates first; on failure revert() runs, the card shakes, toast offers Retry. */
    function draftCall(url, method, body, el, revert, cls) {
      return window.OptimisticUI.act(el, {
        cls: cls,
        failMsg: 'Draft action failed. Try again.',
        request: function () {
          return csrfFetch(url, {
            method: method,
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: body ? JSON.stringify(body) : undefined
          }).then(function (r) {
            if (!r.ok) throw new Error('Draft action failed (' + r.status + ')');
            return r;
          });
        },
        onRevert: revert,
        onSuccess: function () { afterSave(); }
      });
    }

    /* Card-level request wrapper for skip / duplicate / unmatch etc. */
    function cardCall(el, cls, request, onDone, failMsg, revert) {
      return window.OptimisticUI.act(el, { cls: cls, request: request, failMsg: failMsg, onRevert: revert, onSuccess: onDone });
    }

    function loadProposal(ws) {
      if (!window.RefineAI) return;
      window.RefineAI.fetchState(ws).then(function (st) {
        if (!st || state.weekStart !== ws) return;
        rfState = st;
        paintHeader();
        if (st.state === 'refining') setTimeout(function () { if (state.weekStart === ws) loadProposal(ws); }, 4000);
      });
    }

    function paintHeader() {
      var headHost = document.getElementById('v2-plan-week-head') || host;
      var data = state.data;
      var snap = window.OptimisticUI ? window.OptimisticUI.snapshot(headHost) : null;
      headHost.innerHTML = headerHtml(data, state.lastWl, todayIso());
      bindHeader(headHost, data);
      if (snap) window.OptimisticUI.play(headHost, snap);
    }

    /* #2325: a blocked tag opens the shared blocked-dates popover on its range; saving persists the settings,
       then re-drafts the open days of that week with the optimistic animation. The server owns the rules. */
    function bindBlocked(rootEl, weekStart) {
      rootEl.querySelectorAll('[data-bd-open]').forEach(function (b) {
        b.onclick = function () {
          if (!window.BlockedDates) return;
          var start = b.getAttribute('data-bd-start'), end = b.getAttribute('data-bd-end');
          csrfFetch('/api/plan-settings', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (res) {
            var settings = (res && res.settings) || {};
            var ranges = (settings.blocked_ranges || []).map(function (x) {
              return { start: String(x.start || x.from).slice(0, 10), end: String(x.end || x.to).slice(0, 10), label: x.label, mode: x.mode };
            });
            var idx = -1;
            ranges.forEach(function (x, i) { if (idx < 0 && x.start <= start && x.end >= end) idx = i; });
            if (idx < 0) return;
            function put(list) {
              return csrfFetch('/api/plan-settings', {
                method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ blocked_ranges: list })
              });
            }
            window.BlockedDates.openFor(b, {
              get: function () { return ranges; },
              races: function () { return []; },
              today: function () { return todayIso(); },
              validate: function (list) {
                return csrfFetch('/api/load-plan/preview', {
                  method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ blocked_ranges: list })
                }).then(function (r) {
                  if (r.ok) return { ok: true };
                  return r.json().then(function (j) { var d = (j && j.detail) || {}; return { ok: false, error: (typeof d === 'string' ? d : d.error) || 'Those dates are not valid' }; }, function () { return { ok: false, error: 'Those dates are not valid' }; });
                }, function () { return { ok: false, error: 'Could not check those dates' }; });
              },
              commit: function (list) {
                window.OptimisticUI.act(b, {
                  failMsg: 'Could not save the blocked dates.',
                  request: function () {
                    return put(list).then(function (r) {
                      if (!r.ok) throw new Error('Save failed (' + r.status + ')');
                      return csrfFetch('/api/week-draft', {
                        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ week: state.weekStart, keep_user: true })
                      });
                    }).then(function (r) {
                      if (!r.ok) throw new Error('Draft failed (' + r.status + ')');
                      return r.json();
                    });
                  },
                  onSuccess: function () { state.reveal = 'ltr'; afterSave(); }
                });
              }
            }, idx);
          }).catch(function () { toast('Could not open the blocked dates.'); });
        };
      });
    }

    function bindRecovery(rootEl, data) {
      rootEl.querySelectorAll('[data-rec-open]').forEach(function (b) {
        b.onclick = function () {
          var day = (data.days || []).filter(function (d) { return d.recovery && (!b.getAttribute('data-rec-open') || d.date === b.getAttribute('data-rec-open')); })[0];
          if (!day || !window.RecoveryPopover) return;
          var rc = day.recovery;
          window.RecoveryPopover.open(b, {
            race: { id: rc.race_id, name: rc.race_name, race_date: rc.race_date, priority: rc.priority },
            effective: rc.of, 'default': rc.default, firstDay: rc.day === 1,
            onSaved: function () {
              var board = document.querySelector('.wk-board');
              if (board && !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)) board.classList.add('wk-board--swap');
              afterSave();
              try { window.dispatchEvent(new CustomEvent('perf:plan-changed')); } catch (e) { /* older browsers */ }
            }
          });
        };
      });
    }

    function bindHeader(headHost, data) {
      function q(sel) { return headHost.querySelector(sel); }
      var prev = q('#v2-week-prev');
      var next = q('#v2-week-next');
      if (prev) prev.onclick = function () { shiftWeek(-7); };
      if (next) next.onclick = function () { shiftWeek(7); };
      var addStr = q('#v2-rule-add-strength');
      if (addStr) addStr.onclick = function () { openNew('', 'strength'); };
      var more = q('#v2-week-more');
      var menu = q('#v2-week-menu');
      function closeMenu() {
        if (!menu) return;
        menu.hidden = true;
        if (more) more.setAttribute('aria-expanded', 'false');
        document.removeEventListener('click', onDoc, true);
      }
      function onDoc(ev) { if (menu && !menu.contains(ev.target) && ev.target !== more) closeMenu(); }
      if (more && menu) {
        more.onclick = function () {
          var open = menu.hidden;
          menu.hidden = !open;
          more.setAttribute('aria-expanded', open ? 'true' : 'false');
          if (open) document.addEventListener('click', onDoc, true);
          else closeMenu();
        };
        menu.addEventListener('click', closeMenu);
      }
      bindRecovery(headHost, data);
      var rfHost = q('#rf-notice-host');
      if (rfHost && window.RefineAI) window.RefineAI.bindNotice(rfHost, rfState, data.week_start, function () { afterSave(); loadProposal(data.week_start); });
      var rfBox = q('#v3-refine-check');
      if (rfBox) rfBox.onchange = function () { window.RefineAI.setChecked(rfBox.checked); if (rfState) rfState.checked = rfBox.checked; };
      var rfNow = q('#v3-refine-now');
      if (rfNow) rfNow.onclick = function () {
        window.RefineAI.startRefine(data.week_start).then(function (r) {
          if (r.status === 429) toast('No AI refinements left this week.');
          loadProposal(data.week_start);
        });
      };
      var whyBtn = q('#v3-why-toggle');
      if (whyBtn) whyBtn.onclick = function () {
        var open = whyBtn.getAttribute('aria-expanded') !== 'true';
        document.querySelectorAll('#v3-draft-notes [data-why-extra]').forEach(function (li) { li.hidden = !open; });
        whyBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
        whyBtn.textContent = open ? 'Show fewer' : 'Show all';
      };
      var accAll = q('#v3-draft-accept-all');
      if (accAll) accAll.onclick = keepAll;
      function keepAll() {
        var cards = Array.prototype.slice.call(document.querySelectorAll('.wk-board .sc[data-sc-state="draft"]'));
        var O = window.OptimisticUI;
        O.stagger(cards, 'opt-keep', 60);
        O.act(accAll, {
          failMsg: 'Could not keep drafts. Reverted.',
          request: function () {
            return csrfFetch('/api/plan/weeks/' + data.week_start + '/accept-drafts', { method: 'POST', credentials: 'same-origin' })
              .then(function (r) { if (!r.ok) throw new Error('keep ' + r.status); return r.json(); });
          },
          onRevert: function () { cards.forEach(function (c) { c.classList.remove('opt-keep'); }); },
          onSuccess: function (res) {
            afterSave();
            undoToast('Kept ' + res.accepted + ' draft' + (res.accepted === 1 ? '' : 's') + '.', function () {
              draftCall('/api/plan/weeks/' + data.week_start + '/revert-drafts', 'POST', { ids: res.ids || [] });
            });
          }
        });
      }
      var disc = q('#v3-draft-discard');
      if (disc) disc.onclick = function () {
        var cards = Array.prototype.slice.call(document.querySelectorAll('.wk-board .sc[data-sc-state="draft"]'));
        cards.forEach(function (c) { c.classList.add('opt-fadeout'); });
        var ws = data.week_start;
        window.OptimisticUI.act(disc, {
          failMsg: 'Draft action failed. Try again.',
          request: function () {
            return csrfFetch('/api/plan/weeks/' + ws + '/drafts', { method: 'DELETE', credentials: 'same-origin' })
              .then(function (r) { if (!r.ok) throw new Error('Draft action failed (' + r.status + ')'); return r.json(); });
          },
          onRevert: function () { cards.forEach(function (c) { c.classList.remove('opt-fadeout'); }); },
          onSuccess: function (res) {
            afterSave();
            var n = (res && res.discarded) || 0;
            undoToast(n + ' draft' + (n === 1 ? '' : 's') + ' discarded.', function () {
              csrfFetch('/api/plan/weeks/' + ws + '/restore-drafts', {
                method: 'POST', credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ drafts: (res && res.drafts) || [] })
              }).then(function (r) { if (!r.ok) throw new Error('restore ' + r.status); afterSave(); })
                .catch(function () { toast('Could not restore the drafts.'); });
            });
          }
        });
      };
      var draftBtn = q('#v3-draft-week');
      function quickDraft() {
        {
          window.OptimisticUI.act(draftBtn, {
            failMsg: 'Could not draft the week.',
            request: function () {
              return csrfFetch('/api/week-draft', {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ week: data.week_start, keep_user: true })
              }).then(function (r) {
                if (!r.ok) throw new Error('Draft failed (' + r.status + ')');
                return r.json();
              });
            },
            onSuccess: function () {
              state.reveal = 'ltr';
              if (rfState && rfState.enabled && rfState.checked && window.RefineAI) window.RefineAI.startRefine(data.week_start).then(function () { loadProposal(data.week_start); });
              afterSave();
            }
          });
        }
      }
      if (draftBtn && window.V3GuidedDraft) {
        window.V3GuidedDraft.bindMenu(headHost, {
          quick: quickDraft,
          guided: function () {
            window.V3GuidedDraft.open({
              week: data.week_start, weekLabel: fmtWeekOf(data.week_start, data.week_end),
              refineEnabled: !!(rfState && rfState.enabled), refineChecked: !!(rfState && rfState.enabled && rfState.checked),
              onCreated: function (res) {
                state.reveal = 'ltr';
                if (res.refine && window.RefineAI) window.RefineAI.startRefine(data.week_start).then(function () { loadProposal(data.week_start); });
                afterSave();
              }
            });
          }
        });
      } else if (draftBtn) {
        if (!window.V3GuidedDraft && window.console) console.error('v3-guided-draft.js is not loaded: Draft the week falls back to quick draft (#2344)');
        draftBtn.onclick = quickDraft;
      }
      var skTog = q('#v2-show-skipped');
      if (skTog) skTog.addEventListener('click', function () {
        if (window.V2TrainingPlan && window.V2TrainingPlan.setShowSkipped) window.V2TrainingPlan.setShowSkipped(skTog.getAttribute('aria-pressed') !== 'true');
      });
      ['#v2-plan-settings-menu', '#v2-plan-settings-gear'].forEach(function (sel) {
        var b = q(sel);
        if (b) b.addEventListener('click', function () {
          var m = q('#v2-week-menu'); if (m) m.hidden = true;
          if (window.V3Season && window.V3Season.openSettings) window.V3Season.openSettings();
        });
      });
      var expBtn = q('#v2-week-export');
      if (expBtn) {
        expBtn.onclick = function () {
          var lines = ['Week of ' + fmtWeekOf(data.week_start, data.week_end)];
          (data.days || []).forEach(function (d) {
            var names = (d.items || []).map(function (it) { return it.name; }).join(', ');
            lines.push((d.label || d.date) + ': ' + (names || 'rest'));
          });
          var text = lines.join('\n');
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(function () { toast('Week copied'); });
          }
        };
      }
      var openImport = q('#v2-coach-import-open');
      if (openImport) openImport.onclick = function () { if (state.openCoachImport) state.openCoachImport(); };
    }

    function render(data) {
      var boardHost = document.getElementById('v2-plan-week-board') || host;
      state.data = data;
      var today = todayIso();
      if (state.lastWl) state.lastWl.draft_notes = [];
      paintHeader();
      loadProposal(data.week_start);
      boardHost.innerHTML = boardHtml(data, today);
      /* #2385: on a phone the days are a list that opens at today (first paint only; never after a move or refresh). */
      if (!state.scrolledToday && !new URLSearchParams(location.search).get('highlight') &&
          window.matchMedia && window.matchMedia('(max-width: 640px)').matches) {
        var todayEl = boardHost.querySelector('.wk-day--today');
        if (todayEl) { state.scrolledToday = true; todayEl.scrollIntoView({ block: 'start' }); }
      }
      // #2336: arriving from Season "Add to plan · This week" highlights the day that received the draft.
      var hlDay = new URLSearchParams(location.search).get('highlight');
      if (hlDay) {
        var hlEl = boardHost.querySelector('.wk-day[data-date="' + hlDay.replace(/[^0-9-]/g, '') + '"]');
        if (hlEl) { hlEl.classList.add('wk-day--hl'); hlEl.setAttribute('data-highlight', '1'); }
      }
      bindPainNotice(boardHost, data);
      paintNextWeek(data);
      paintStrip(data);
      var drafts = data.drafts || [];
      // #2080: show the drop note ("One easy run dropped to fit the target") under the bar.
      if (drafts.length && state.lastWl) {
        csrfFetch('/api/week-draft/preview', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ week: data.week_start, keep_user: true })
        }).then(function (r) { return r.ok ? r.json() : null; }).then(function (prev) {
          if (!prev || !prev.draft_notes || !prev.draft_notes.length || !state.lastWl) return;
          if (state.weekStart && state.weekStart !== data.week_start) return;
          state.lastWl.draft_notes = prev.draft_notes;
          paintHeader();
        }).catch(function () {});
      }

      boardHost.querySelectorAll('[data-add-date]').forEach(function (btn) {
        btn.onclick = function () { openNew(btn.getAttribute('data-add-date')); };
      });
      window.SessionCard.bind(boardHost, {
        weekStart: data.week_start,
        onSaved: afterSave,
        act: function (name, el) {
          if (name === 'move' || name === 'log') { window.SessionCard.open(el, { weekStart: data.week_start, onSaved: afterSave }); return; }
          cardAct(name, el);
        },
      });
      bindDnD(boardHost, data);
      bindRecovery(boardHost, data);
      bindBlocked(boardHost, state.weekStart);
      if (state.reveal) {
        var mode = state.reveal; state.reveal = null;
        var fresh = boardHost.querySelectorAll(mode === 'ltr' ? '.sc[data-sc-state="draft"]' : '.sc');
        Array.prototype.forEach.call(fresh, function (c) { c.style.animationDelay = ''; });
        if (!window.OptimisticUI.reduced()) {
          /* day by day, left to right */
          boardHost.querySelectorAll('.wk-day').forEach(function (col, i) {
            col.querySelectorAll('.sc[data-sc-state="draft"]').forEach(function (c) { c.classList.add('opt-fadein'); c.style.animationDelay = (i * 60) + 'ms'; });
          });
        }
      }
      if (state.dropDate != null) {
        var dd = state.dropDate; state.dropDate = null;
        var col = dd ? boardHost.querySelector('.wk-day[data-date="' + dd + '"]') : null;
        var cs = col ? col.querySelectorAll('.sc') : [];
        if (cs.length && !window.OptimisticUI.reduced()) cs[cs.length - 1].classList.add('opt-dropin');
      }
      if (state.settleId) {
        var sc = boardHost.querySelector('.sc[data-planned-id="' + state.settleId + '"]');
        state.settleId = null;
        if (sc && !window.OptimisticUI.reduced()) sc.classList.add('opt-settle');
      }
      if (state.pulseId) {
        var pc = boardHost.querySelector('.sc[data-planned-id="' + state.pulseId + '"]');
        state.pulseId = null;
        if (pc && !window.OptimisticUI.reduced()) pc.classList.add('opt-pulse');
      }
      bindCoachImport(document.getElementById('v2-plan-week-head') || host, data);
    }

    function bindCoachImport(host, data) {
      var panel = document.getElementById('v2-coach-import');
      var backdrop = document.getElementById('v2-coach-import-backdrop');
      var text = document.getElementById('v2-coach-import-text');
      var preview = document.getElementById('v2-coach-import-preview');
      var parseBtn = document.getElementById('v2-coach-import-parse');
      var commitBtn = document.getElementById('v2-coach-import-commit');
      var cancelBtn = document.getElementById('v2-coach-import-cancel');
      var photoInput = document.getElementById('v2-coach-import-photo');
      var photoHint = document.getElementById('v2-coach-import-photo-hint');
      var photoWrap = document.getElementById('v2-coach-import-photo-wrap');
      var examplePre = document.getElementById('v2-coach-import-example-pre');
      var useExampleBtn = document.getElementById('v2-coach-import-use-example');
      var downloadBtn = document.getElementById('v2-coach-import-download');
      var copyPromptBtn = document.getElementById('v2-coach-import-copy-prompt');
      var photoCaps = null;
      var parsedRows = [];
      if (examplePre) examplePre.textContent = COACH_WEEK_EXAMPLE;

      function close() {
        if (panel) panel.hidden = true;
        if (backdrop) backdrop.hidden = true;
      }
      function show() {
        if (panel) panel.hidden = false;
        if (backdrop) backdrop.hidden = false;
        parsedRows = [];
        if (commitBtn) commitBtn.disabled = true;
        if (preview) preview.innerHTML = '';
        fetch('/api/plan/coach-week-import/photo-capabilities', { credentials: 'include' })
          .then(function (r) { return r.json(); })
          .then(function (caps) {
            photoCaps = caps;
            if (photoHint) photoHint.textContent = caps.message || '';
            if (photoWrap) photoWrap.hidden = false;
            if (photoInput) {
              photoInput.disabled = !caps.vision_enabled;
            }
          })
          .catch(function () {
            if (photoHint) photoHint.textContent = '';
          });
      }
      state.openCoachImport = show;
      if (cancelBtn) cancelBtn.onclick = close;
      if (backdrop) backdrop.onclick = close;
      if (useExampleBtn) {
        useExampleBtn.onclick = function () {
          if (text) text.value = COACH_WEEK_EXAMPLE;
          if (text && text.focus) text.focus();
        };
      }
      if (downloadBtn) {
        downloadBtn.onclick = function () {
          downloadText("coach-week-import-prompt.md", COACH_WEEK_PROMPT, "text/markdown;charset=utf-8");
          toast("Downloaded template + prompt");
        };
      }
      if (copyPromptBtn) {
        copyPromptBtn.onclick = function () {
          copyText(COACH_WEEK_PROMPT).then(function () {
            toast("Prompt copied — paste it into Claude with your coach week");
          }).catch(function () {
            toast("Could not copy prompt");
          });
        };
      }

      function renderPreview(payload) {
        parsedRows = payload.rows || [];
        if (!preview) return;
        if (!payload.commit_allowed) {
          preview.innerHTML = '<p class="rv-subtitle" style="color:#b91c1c">Fix unparsed lines before import.</p>';
          if (commitBtn) commitBtn.disabled = true;
        } else if (commitBtn) {
          commitBtn.disabled = false;
        }
        var html = ['<table class="rv-subtitle" style="width:100%"><thead><tr><th>Day</th><th>Name</th><th>TSS</th><th></th></tr></thead><tbody>'];
        parsedRows.forEach(function (row, idx) {
          if (row.parse_status !== 'ok') {
            html.push('<tr><td colspan="4" style="color:#b91c1c">Unparsed: ' + esc(row.raw) + '</td></tr>');
            return;
          }
          var flag = row.inferred ? ' <span style="color:#b45309">inferred</span>' : '';
          html.push(
            '<tr data-idx="' + idx + '"><td>' + esc(row.planned_date) + '</td>' +
            '<td><input class="rv-input" data-field="name" value="' + esc(row.name) + '"></td>' +
            '<td><input class="rv-input" data-field="target_tss" style="width:72px" value="' + esc(String(row.target_tss)) + '"></td>' +
            '<td>' + flag + '</td></tr>'
          );
        });
        html.push('</tbody></table>');
        preview.innerHTML = html.join('');
        preview.querySelectorAll('tr[data-idx]').forEach(function (tr) {
          var i = parseInt(tr.getAttribute('data-idx'), 10);
          tr.querySelectorAll('input').forEach(function (inp) {
            inp.addEventListener('change', function () {
              var field = inp.getAttribute('data-field');
              if (field === 'target_tss') parsedRows[i].target_tss = parseFloat(inp.value, 10);
              else parsedRows[i][field] = inp.value;
            });
          });
        });
      }

      if (photoInput) {
        photoInput.onchange = function () {
          var file = photoInput.files && photoInput.files[0];
          if (!file || !photoCaps || !photoCaps.vision_enabled) return;
          var fd = new FormData();
          fd.append('file', file);
          fetch('/api/plan/coach-week-import/parse-photo?week_start=' + encodeURIComponent(data.week_start), {
            method: 'POST',
            credentials: 'include',
            body: fd,
          })
            .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
            .then(function (res) {
              if (!res.ok && !res.body.rows) {
                if (photoHint) photoHint.textContent = res.body.message || 'Photo import unavailable.';
                return;
              }
              renderPreview(res.body);
            });
        };
      }
      if (parseBtn) {
        parseBtn.onclick = function () {
          fetch('/api/plan/coach-week-import/parse', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ week_start: data.week_start, text: text ? text.value : '' }),
          }).then(function (r) {
            if (!r.ok) throw new Error('Could not parse coach week. Try again.');
            return r.json();
          }).then(renderPreview).catch(function (e) {
            if (preview) preview.innerHTML = '<p class="rv-subtitle" role="alert">' + esc(e.message || 'Could not parse coach week.') + '</p>';
            toast(e.message || 'Could not parse coach week');
          });
        };
      }
      if (commitBtn) {
        commitBtn.onclick = function () {
          fetch('/api/plan/coach-week-import/commit?return=sections', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ week_start: data.week_start, rows: parsedRows }),
          }).then(function (r) {
            if (!r.ok) return r.json().then(function (d) { throw d; });
            return r.json();
          }).then(function (json) {
            close();
            applyReturned(json);
          }).catch(function () { toast('Import blocked — fix unparsed rows.'); });
        };
      }
    }

    function shiftWeek(days) {
      var ac = window.AppCommon || {};
      state.weekStart = ac.addDaysISO ? ac.addDaysISO(state.weekStart, days) : state.weekStart;
      if (state.onWeekChanged) state.onWeekChanged(state.weekStart);
      refresh();
    }

    function showBoardError(msg) {
      var boardHost = document.getElementById('v2-plan-week-board') || host;
      boardHost.innerHTML =
        '<div class="rv-card rv-plan-section-error" role="alert">' +
        '<p class="rv-subtitle">' + esc(msg) + '</p>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-board-retry">Retry</button></div>';
      var btn = boardHost.querySelector('#v2-board-retry');
      if (btn) btn.onclick = refresh;
    }

    function clearRefreshing() {
      host.classList.remove("is-refreshing");
      host.removeAttribute("aria-busy");
    }
    function refresh() {
      return load().then(function (data) {
        clearRefreshing();
        if (!data) return;
        /* #2331: a 304 ({_notModified}) or any payload without a board must never reach render() (no days).
           Fall back to the last painted board, else force a fresh fetch once. */
        if (data.board && data.board.days) {
          applyPayload(data);
        } else if (data.days) {
          render(data);
        } else if (data._notModified && state.data && state.data.days && state.data.week_start === state.weekStart) {
          render(state.data);
        } else {
          showBoardError(friendlyBoardError());
        }
      }).catch(function (e) {
        clearRefreshing();
        showBoardError(e.message || friendlyBoardError());
      });
    }

    host._applyWeek = applyPayload;
    host._applyWeekLoad = applyWeekLoad;

    function applyReturned(payload) {
      if (payload && (payload.board || payload.week_load || payload.road_column || payload.warnings)) {
        if (window.V2TrainingPlan && window.V2TrainingPlan.applyMutation) {
          window.V2TrainingPlan.applyMutation(payload);
          return;
        }
        applyPayload(payload);
        return;
      }
      refresh();
    }

    function patchMove(id, targetDate, confirmWarnings, cb) {
      csrfFetch('/api/planned-sessions/' + encodeURIComponent(id) + '?return=sections', {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ planned_date: targetDate, confirm_warnings: !!confirmWarnings }),
      }).then(function (r) { return r.json().then(function (b) { return { status: r.status, body: b }; }, function () { return { status: r.status, body: {} }; }); })
        .then(cb).catch(function () { cb({ status: 0, body: {} }); });
    }

    function errMsg(body, fallback) {
      var d = body && body.detail;
      if (typeof d === 'string') return d;
      if (d && d.plan_rules && d.plan_rules[0] && d.plan_rules[0].message) return d.plan_rules[0].message;
      return fallback;
    }

    function refreshAfterMove(payload) {
      if (window.V2TrainingPlan && window.V2TrainingPlan.weekCacheInvalidate) window.V2TrainingPlan.weekCacheInvalidate(state.weekStart);
      applyReturned(payload);
      // The Log calendar listens for this and reloads its month without a page reload.
      document.dispatchEvent(new CustomEvent('plan:changed', { detail: { weekStart: state.weekStart } }));
    }

    /* One PATCH moves a planned or draft card; a draft stays a draft. Undo patches it back. */
    function applyMove(id, targetDate, fromDate, quiet) {
      var D = window.V2PlanWeekDrag;
      var sess = D.findSession ? D.findSession(state.data || {}, id) : null;
      var cardEl = document.querySelector('.wk-board .sc[data-planned-id="' + id + '"]');
      var O = window.OptimisticUI;
      var failBody = null;
      if (cardEl) { cardEl.classList.add('opt-ghost', 'opt-inflight'); }
      function cleanup(failed) {
        if (!cardEl) { if (failed) revertMove(); return; }
        cardEl.classList.remove('opt-inflight');
        if (failed) { cardEl.classList.remove('opt-ghost'); revertMove(); }
      }
      function revertMove() {
        if (cardEl && !O.reduced()) { cardEl.classList.add('opt-shake'); window.setTimeout(function () { cardEl.classList.remove('opt-shake'); }, 400); }
        toast(errMsg(failBody, 'Could not move session'));
        if (window.V2Toast) window.V2Toast.show(errMsg(failBody, 'Could not move session'), { actionLabel: 'Retry', ms: 8000, onAction: function () { applyMove(id, targetDate, fromDate, quiet); } });
        refresh();
      }
      function doPatch(confirm, reason) {
        patchMove(id, targetDate, confirm, function (res) {
          if (res.status === 409 && res.body && res.body.detail && res.body.detail.needs_confirm && !confirm) {
            // The drop preview already showed the warning; move now and put the reason in the toast.
            doPatch(true, errMsg(res.body, ''));
            return;
          }
          if (res.status >= 400 || !res.status) {
            failBody = res.body;
            cleanup(true);
            return;
          }
          cleanup(false);
          state.settleId = id;
          refreshAfterMove(res.body);
          if (quiet) return;
          var name = (sess && sess.name) || 'session';
          var msg = 'Moved ' + name + ' to ' + D.fmtDay(targetDate) + (reason ? ' — ' + reason : '');
          if (window.V2Toast && fromDate) {
            window.V2Toast.show(msg, { actionLabel: 'Undo', ms: 8000, onAction: function () { applyMove(id, fromDate, targetDate, true); } });
          } else toast(msg);
        });
      }
      doPatch(false, '');
    }

    function refuseDrop() { toast("Race days can't take another session."); }

    function cardAct(name, el, extra) {
      var pid = el.getAttribute('data-planned-id');
      var wid = el.getAttribute('data-workout-id');
      var date = el.getAttribute('data-date');
      var ctx = { weekStart: state.data ? state.data.week_start : state.weekStart, onSaved: afterSave };
      if (name === 'open') window.SessionCard.open(el, ctx);
      else if (name === 'edit') {
        if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
          window.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: date, weekStart: ctx.weekStart, onSaved: function () { state.pulseId = pid; afterSave(); } });
        } else toast('Session editor did not load. Refresh and try again.');
      } else if (name === 'move-to') applyMove(pid, extra.date, date);
      else if (name === 'duplicate') {
        cardCall(el, 'opt-pulse', function () {
          return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/duplicate', {
            method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: '{}',
          }).then(function (r) { if (!r.ok) throw new Error('dup'); return r; });
        }, function () { toast('Duplicated'); afterSave(); }, 'Could not duplicate session');
      } else if (name === 'skip') {
        cardCall(el, 'opt-skip', function () {
          return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', {
            method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: '{}',
          }).then(function (r) { if (!r.ok) throw new Error('skip'); return r; });
        }, function () {
          afterSave();
          if (window.V2Toast) window.V2Toast.show('Skipped ' + (el.querySelector('.sc-name') ? el.querySelector('.sc-name').textContent : 'session'), {
            actionLabel: 'Undo', ms: 8000,
            onAction: function () { csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/unskip', { method: 'POST', credentials: 'same-origin' }).then(afterSave); },
          });
        }, 'Could not skip session');
      } else if (name === 'delete' || name === 'discard') {
        draftCall('/api/planned-sessions/' + encodeURIComponent(pid), 'DELETE', null, el, null, 'opt-fadeout');
      } else if (name === 'keep') draftCall('/api/plan/drafts/' + encodeURIComponent(pid) + '/accept', 'POST', {}, el, null, 'opt-keep');
      else if ((name === 'retype' || name === 'unlink') && wid) {
        if (name === 'unlink' && pid) {
          cardCall(el, null, function () {
            return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/unmatch', { method: 'POST', credentials: 'same-origin' })
              .then(function (r) { if (!r.ok) throw new Error('unlink'); return r; });
          }, function () { afterSave(); }, 'Could not unlink session');
        } else window.SessionCard.open(el, ctx);
      }
    }

    function bindDnD(host, data) {
      window.V2PlanWeekDrag.bind(host, {
        data: function () { return state.data || data; },
        weekLoad: function () { return state.lastWl; },
        move: function (id, date, isDraft, from) { applyMove(id, date, from); },
        refuse: refuseDrop,
      });
      window.V2PlanWeekCardMenu.bind(host, { data: function () { return state.data || data; }, act: cardAct });
    }

    if (options.initial && options.initial.board) {
      applyPayload(options.initial);
    } else if (!options.skipInitialFetch) {
      refresh();
    }
    if (!host._onLogRefresh) {
      var logTimer = 0;
      host._onLogRefresh = function () {
        clearTimeout(logTimer);
        logTimer = setTimeout(function () {
          host.classList.add("is-refreshing");
          host.setAttribute("aria-busy", "true");
          afterSave();
        }, 80);
      };
      window.addEventListener("v2:log-refresh", host._onLogRefresh);
      window.addEventListener("review:changed", host._onLogRefresh); // #2350
    }
  }

  window.V2PlanWeekBoard = { mount: mount, _test: { headerHtml: headerHtml, boardHtml: boardHtml, bindPainNotice: bindPainNotice, nextWeekHtml: nextWeekHtml } };
})();