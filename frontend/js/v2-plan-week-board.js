(function () {
  'use strict';

  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };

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

  function cardClass(item) {
    var kind = (item.kind || item.session_type || '').toLowerCase();
    var sub = String(item.run_subtype || '').toLowerCase();
    if (item.kind === 'rest') return 'rv-sess--rest';
    if (kind.indexOf('race') >= 0 || sub === 'race') return 'rv-sess--race';
    if (kind === 'quality_run' || sub === 'interval' || sub === 'tempo' || sub === 'hills') return 'rv-sess--quality';
    if (sub === 'longrun' || sub === 'long') return 'rv-sess--long';
    if (sub === 'easy') return 'rv-sess--easy';
    if (kind === 'plyo' || item.session_type === 'plyo') return 'rv-sess--plyo';
    if (kind === 'run') return 'rv-sess--run';
    return 'rv-sess--support';
  }

  function draftCard(it) {
    var meta = it.estimated_tss != null ? Math.max(0, Math.round(it.estimated_tss)) + ' TSS' : '';
    return '<article class="rv-sess v3-draft-card" draggable="true" data-draft-id="' + esc(it.id) + '" data-date="' + esc(it.planned_date) + '" tabindex="0">' +
      '<span class="rv-chip v3-draft-tag">Draft</span>' +
      '<span class="rv-sess-title">' + esc(it.name) + '</span>' +
      (meta ? '<span class="rv-sess-meta">' + esc(meta) + '</span>' : '') +
      '<span class="v3-draft-actions">' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-draft-accept="' + esc(it.id) + '" aria-label="Keep draft" title="Keep">✓</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-draft-discard-one="' + esc(it.id) + '" aria-label="Discard draft" title="Discard">✕</button>' +
      '</span></article>';
  }

  function sessionCard(item) {
    var locked = item.plan_source === 'coach';
    var kind = (item.kind || item.session_type || '').toLowerCase();
    var sub = String(item.run_subtype || '').toLowerCase();
    var isRace = kind.indexOf('race') >= 0 || sub === 'race';
    var done = item.status === 'done' || item.status === 'done_auto' || item.status === 'done_manual';
    var skipped = item.status === 'skipped';
    var missed = item.status === 'missed' || item.status === 'missed_auto' || item.status === 'missed_manual';
    var who = done ? '✓' : (missed ? 'MISSED' : (isRace ? 'RACE' : ''));
    var whoCls = done ? 'rv-sess-who--done' : (missed ? 'rv-sess-who--missed' : (isRace ? 'rv-sess-who--race' : 'rv-sess-who--support'));
    var cls = 'rv-sess rv-session ' + cardClass(item) + (locked ? ' rv-session--coach' : '') + (done ? ' rv-sess--done' : '') + (skipped ? ' rv-sess--skipped' : '') + (missed ? ' rv-sess--missed' : '') + (isRace ? ' rv-sess--race-dash' : '');
    var drag = locked || done || skipped ? '' : ' draggable="true"';
    var meta = [];
    if (skipped) { /* #2081: greyed card shows no load figures */ }
    else if (item.distance_km != null) meta.push((Math.round(item.distance_km * 10) / 10) + ' km');
    else if (item.duration_min != null) meta.push(Math.round(item.duration_min) + ' min');
    if (done && item.logged_tss != null) meta.push(Math.round(item.logged_tss) + ' TSS');
    else if (!done && !skipped && item.estimated_tss != null) meta.push(Math.round(item.estimated_tss) + ' TSS');
    if (item.note) meta.push(item.note);
    var sub = '';
    if (done && item.replaced && item.plan_name) sub = 'replaced ' + item.plan_name;
    else if (done && item.plan_name && item.plan_name !== item.name) sub = 'planned: ' + item.plan_name;
    else if (skipped) sub = 'Skipped' + (item.skip_reason ? ' · ' + String(item.skip_reason).replace(/_/g, ' ') : '');
    var coachTag = locked ? '<span class="rv-chip v3-coach-tag">Coach</span>' : '';
    return (
      '<article class="' + cls + '"' + drag +
      ' data-id="' + esc(item.id) + '" data-date="' + esc(item.planned_date) + '"' +
      ' data-readonly="' + (locked ? '1' : '0') + '" tabindex="0">' +
      (who ? '<span class="rv-sess-who ' + whoCls + '">' + esc(who) + '</span>' : '') +
      '<span class="rv-sess-title">' + esc(item.name) + '</span>' +
      coachTag +
      (meta.length ? '<span class="rv-sess-meta">' + esc(meta.join(' · ')) + '</span>' : '') +
      (sub ? '<span class="rv-sess-plan v3-plan-sub">' + esc(sub) + '</span>' : '') +
      (!locked && !done ? (
        '<div class="rv-week-card-actions">' +
        '<button type="button" class="rv-sess-edit" data-edit-id="' + esc(item.id) + '">Edit</button>' +
        '<label class="sr-only">Move <select class="rv-move-select" data-move-id="' + esc(item.id) + '" aria-label="Move to day">' +
        '</select></label>' +
        '</div>'
      ) : '') +
      '</article>'
    );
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

    function tssNavLine(wl) {
      if (!wl) return '';
      var phase = String(wl.phase || '').replace(/_/g, ' ');
      return phase ? phase : '';
    }

    function applyWeekLoad(wl) {
      state.lastWl = wl;
      if (wl && options.weekLoadEl && options.renderWeekLoad) {
        options.renderWeekLoad(options.weekLoadEl, wl);
      }
      var tssEl = document.getElementById('v2-week-nav-tss');
      if (tssEl) tssEl.textContent = tssNavLine(wl);
      return wl;
    }

    function paintNextWeek(data) {
      var host = document.getElementById('v3-week-bottom');
      if (!host || !data || !data.week_start) return;
      var ac = window.AppCommon || {};
      var nextStart = ac.addDaysISO ? ac.addDaysISO(data.week_start, 7) : data.week_start;
      var nextEnd = ac.addDaysISO ? ac.addDaysISO(data.week_start, 13) : data.week_end;
      function cellsFromBoard(board, wl) {
        var days = (board && board.days) || [];
        var anyDraft = false;
        var mini = days.map(function (day) {
          var race = (day.items || []).some(function (it) {
            return String(it.kind || it.session_type || '').toLowerCase().indexOf('race') >= 0;
          });
          var dayDrafts = (board.drafts || []).filter(function (it) { return it.planned_date === day.date; });
          var all = (day.items || []).concat(dayDrafts);
          var names = all.map(function (it) { return it.name; }).filter(Boolean);
          var dayTss = all.reduce(function (a, it) { return a + (it.estimated_tss || 0); }, 0);
          if (dayDrafts.length) anyDraft = true;
          var label = (day.label || '').slice(0, 3);
          if (race) {
            var pri = ((day.items || []).find(function (it) { return it.priority; }) || {}).priority || 'C';
            label = label + ' · ' + pri;
          }
          return '<div class="v3-mc' + (race ? ' v3-mc--race' : '') + '"><b>' + esc(label) +
            '</b><span>' + esc(names.join(' · ') || 'Rest') + '</span>' +
            (dayTss ? '<span class="rv-mono">' + Math.round(dayTss) + ' TSS</span>' : '') + '</div>';
        }).join('');
        var tgt = wl && wl.target_tss != null ? Math.round(wl.target_tss) : '—';
        host.innerHTML =
          '<div class="rv-card v3-next-week"><div class="rv-row" style="justify-content:space-between">' +
          '<span class="rv-label">Next week · ' + esc(fmtWeekOf(nextStart, nextEnd)) + '</span>' +
          '<span class="rv-mono rv-subtitle">target ' + esc(String(tgt)) + '</span></div>' +
          '<div class="v3-mini">' + mini + '</div>' +
          '<p class="rv-subtitle">' + (anyDraft ? '<span class="rv-chip">Drafted</span> ' : '') + 'Drafted from the phase. Nothing is fixed until you open that week.</p></div>';
      }
      if (!options.fetchWeek) {
        cellsFromBoard({ days: [] }, null);
        return;
      }
      options.fetchWeek(nextStart, 'board,week_load').then(function (payload) {
        cellsFromBoard((payload && payload.board) || { days: [] }, payload && payload.week_load);
      }).catch(function () {
        cellsFromBoard({ days: [] }, null);
      });
    }

    function applyPayload(payload) {
      if (!payload) return;
      if (payload.board && payload.week_load) payload.week_load.rules = payload.board.rules;
      if (payload.board && payload.rail) payload.board.coach_imported = !!payload.rail.coach_imported;
      if (payload.board) render(payload.board);
      if (payload.week_load !== undefined) applyWeekLoad(payload.week_load);
    }

    function shortDate(iso) {
      var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      var p = String(iso || '').split('-');
      return p.length === 3 ? parseInt(p[2], 10) + ' ' + months[parseInt(p[1], 10) - 1] : String(iso || '');
    }

    function dayNum(iso) {
      var p = String(iso || '').split('-');
      return p.length === 3 ? String(parseInt(p[2], 10)) : iso;
    }

    function fmtWeekOf(start, end) {
      var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      var a = String(start || '').split('-');
      var b = String(end || start || '').split('-');
      var ad = parseInt(a[2], 10);
      var bd = parseInt(b[2], 10);
      var am = parseInt(a[1], 10);
      var bm = parseInt(b[1], 10);
      if (!am) return start;
      if (am === bm) return ad + ' – ' + bd + ' ' + months[am - 1];
      return ad + ' ' + months[am - 1] + ' – ' + bd + ' ' + months[bm - 1];
    }

    function render(data) {
      var headHost = document.getElementById('v2-plan-week-head') || host;
      var boardHost = document.getElementById('v2-plan-week-board') || host;
      var head =
        '<div class="rv-card rv-week-nav">' +
        '<div class="rv-week-nav-left">' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-week-prev" aria-label="Previous week">‹</button>' +
        '<span class="rv-week-nav-title">Week of ' + esc(fmtWeekOf(data.week_start, data.week_end)) + '</span>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-week-next" aria-label="Next week">›</button>' +
        '<span class="rv-week-nav-tss" id="v2-week-nav-tss">' + esc(tssNavLine(state.lastWl)) + '</span>' +
        '</div>' +
        '<div class="rv-week-nav-actions">' +
        '<label class="rv-key rv-key--toggle"><input type="checkbox" id="v2-show-skipped"' +
        (window.V2TrainingPlan && window.V2TrainingPlan.showSkipped ? ' checked' : '') + '> Show skipped' +
        (data.skipped_count ? ' (' + data.skipped_count + ')' : '') + '</label>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-coach-import-open">' + (data.coach_imported ? 'Re-import coach week' : 'Import coach week') + '</button>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-week-new">+ New session</button>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v3-redraft">Redraft</button>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-suggest-open">Suggest sessions</button>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-week-export">Export</button>' +
        '</div></div>';
      var cols = data.days.map(function (day) {
        var colCls = 'rv-week-col' + (day.rest_placeholder ? ' rv-week-col--rest' : '');
        var body = day.items.map(sessionCard).join('') +
          (data.drafts || []).filter(function (it) { return it.planned_date === day.date; }).map(draftCard).join('');
        return (
          '<div class="' + colCls + '" data-date="' + esc(day.date) + '" data-weekday="' + day.weekday + '">' +
          '<div class="rv-week-col-head"><span class="rv-week-dh">' + esc((day.label || '').toUpperCase()) +
          ' <span class="rv-week-dn">' + esc(dayNum(day.date)) + '</span></span>' +
          '<button type="button" class="rv-btn rv-btn--ghost-plus" data-add-date="' + esc(day.date) + '" title="Add session">+</button></div>' +
          '<div class="rv-week-col-body">' + body + '</div></div>'
        );
      }).join('');
      var drafts = data.drafts || [];
      var draftTss = Math.max(0, drafts.reduce(function (a, it) { return a + (it.estimated_tss || 0); }, 0));
      var draftBar = drafts.length
        ? '<div class="rv-card rv-row v3-draft-bar" id="v3-draft-bar" style="justify-content:space-between;align-items:center">' +
          '<span class="rv-subtitle">' + drafts.length + ' draft' + (drafts.length === 1 ? '' : 's') + ' · ' + Math.round(draftTss) + ' TSS</span>' +
          '<span><button type="button" class="rv-btn" id="v3-draft-accept-all">Keep all drafts</button> ' +
          '<button type="button" class="rv-btn rv-btn--secondary" id="v3-draft-discard">Discard drafts</button></span></div>'
        : '';
      var suggestBar = draftBar + '<div id="v2-suggest-panel" class="rv-card rv-stack rv-suggest-banner" hidden></div>';
      var empty = !(data.days || []).some(function (d) {
        return (d.items || []).some(function (it) { return it.kind !== 'rest'; });
      });
      var draftFail = empty
        ? '<p class="rv-subtitle" id="v3-draft-empty">Nothing planned yet. <button type="button" class="rv-btn" id="v3-draft-week">Draft this week</button></p>'
        : '';
      var boardCard =
        '<div class="rv-card rv-week-board-card">' +
        '<div class="rv-week-board">' + cols + '</div>' +
        draftFail +
        '<p class="rv-week-board-note">Drag to move. Done sessions take the place of their plan on the same card (green tick, real TSS); unplanned ones are added to the day.</p>' +
        '</div>';
      if (headHost !== boardHost) {
        headHost.innerHTML = head + suggestBar;
        boardHost.innerHTML = boardCard;
      } else {
        boardHost.innerHTML = head + suggestBar + boardCard;
      }
      paintNextWeek(data);
      if (state.lastWl && options.weekLoadEl && options.renderWeekLoad) {
        state.lastWl.draft_tss = data.draft_tss || 0;
        options.renderWeekLoad(options.weekLoadEl, state.lastWl);
      }
      // #2080: show the drop note ("One easy run dropped to fit the target") on the target card.
      if (state.lastWl) state.lastWl.draft_notes = [];
      if (drafts.length && options.weekLoadEl && options.renderWeekLoad) {
        var noteFetch = window.AppCommon && window.AppCommon.fetchWithCsrf
          ? window.AppCommon.fetchWithCsrf
          : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
        noteFetch('/api/week-draft/preview', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ week: data.week_start, keep_user: true })
        }).then(function (r) { return r.ok ? r.json() : null; }).then(function (prev) {
          if (!prev || !prev.draft_notes || !prev.draft_notes.length || !state.lastWl) return;
          if (state.weekStart && state.weekStart !== data.week_start) return;
          state.lastWl.draft_notes = prev.draft_notes;
          options.renderWeekLoad(options.weekLoadEl, state.lastWl);
        }).catch(function () {});
      }

      function q(sel) {
        return headHost.querySelector(sel) || boardHost.querySelector(sel);
      }

      boardHost.querySelectorAll('.rv-move-select').forEach(function (sel) {
        data.days.forEach(function (d) {
          var opt = document.createElement('option');
          opt.value = d.date;
          opt.textContent = d.label;
          sel.appendChild(opt);
        });
      });

      var prev = q('#v2-week-prev');
      var next = q('#v2-week-next');
      if (prev) prev.onclick = function () { shiftWeek(-7); };
      if (next) next.onclick = function () { shiftWeek(7); };
      function afterSave() {
        if (window.V2TrainingPlan && window.V2TrainingPlan.weekCacheInvalidate) {
          window.V2TrainingPlan.weekCacheInvalidate(state.weekStart);
        }
        refresh();
      }
      function openNew(d) {
        if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
          window.V2SessionEditor.openPlanned({
            plannedDate: d || '',
            weekStart: data.week_start,
            onSaved: afterSave,
          });
        } else {
          toast('Session editor did not load. Refresh and try again.');
        }
      }
      boardHost.querySelectorAll('[data-add-date]').forEach(function (btn) {
        btn.onclick = function () { openNew(btn.getAttribute('data-add-date')); };
      });
      var newBtn = q('#v2-week-new');
      if (newBtn) {
        newBtn.onclick = function () { openNew(''); };
      }
      function draftCall(url, method, body) {
        var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
          ? window.AppCommon.fetchWithCsrf
          : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
        return fetchFn(url, {
          method: method,
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: body ? JSON.stringify(body) : undefined
        }).then(function (r) {
          if (!r.ok) throw new Error('Draft action failed (' + r.status + ')');
          afterSave();
        }).catch(function () { toast('Draft action failed. Try again.'); });
      }
      var acceptBtns = Array.prototype.slice.call(headHost.querySelectorAll('[data-draft-accept]'));
      if (boardHost !== headHost) acceptBtns = acceptBtns.concat(Array.prototype.slice.call(boardHost.querySelectorAll('[data-draft-accept]')));
      acceptBtns.forEach(function (b) {
        b.onclick = function () {
          draftCall('/api/plan/drafts/' + encodeURIComponent(b.getAttribute('data-draft-accept')) + '/accept', 'POST', {});
        };
      });
      boardHost.querySelectorAll('[data-draft-discard-one]').forEach(function (b) {
        b.onclick = function (ev) {
          ev.stopPropagation();
          draftCall('/api/planned-sessions/' + encodeURIComponent(b.getAttribute('data-draft-discard-one')), 'DELETE');
        };
      });
      boardHost.querySelectorAll('.v3-draft-card').forEach(function (card) {
        card.addEventListener('click', function (ev) {
          if (ev.target.closest('button')) return;
          openDraft(card.getAttribute('data-draft-id'), card.getAttribute('data-date'));
        });
      });
      function openDraft(id, d) {
        if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
          window.V2SessionEditor.openPlanned({ sessionId: id, plannedDate: d, weekStart: data.week_start, onSaved: afterSave });
        } else {
          toast('Session editor did not load. Refresh and try again.');
        }
      }
      var accAll = q('#v3-draft-accept-all');
      if (accAll) accAll.onclick = function () { draftCall('/api/plan/weeks/' + data.week_start + '/accept-drafts', 'POST'); };
      var disc = q('#v3-draft-discard');
      if (disc) disc.onclick = function () { draftCall('/api/plan/weeks/' + data.week_start + '/drafts', 'DELETE'); };
      var draftBtn = q('#v3-draft-week');
      if (draftBtn) {
        draftBtn.onclick = function () {
          var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
            ? window.AppCommon.fetchWithCsrf
            : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
          draftBtn.disabled = true;
          fetchFn('/api/week-draft', {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ week: data.week_start, keep_user: true })
          }).then(function (r) {
            if (!r.ok) throw new Error('Draft failed (' + r.status + ')');
            return r.json();
          }).then(function () { afterSave(); }).catch(function (err) {
            draftBtn.disabled = false;
            var hostEl = q('#v3-draft-empty');
            if (hostEl) hostEl.textContent = (err && err.message) || 'Draft this week failed.';
          });
        };
      }
      var redraft = q('#v3-redraft');
      if (redraft) {
        redraft.onclick = function () {
          var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
            ? window.AppCommon.fetchWithCsrf
            : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
          fetchFn('/api/week-draft/preview', {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ week: data.week_start, keep_user: true })
          }).then(function (r) { return r.json(); }).then(function (prev) {
            var n = (prev && prev.sessions) ? prev.sessions.length : 0;
            if (!confirm('Redraft this week? ' + n + ' coach sessions will be replaced. Your edits stay.')) return;
            return fetchFn('/api/week-draft', {
              method: 'POST',
              credentials: 'same-origin',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ week: data.week_start, keep_user: true })
            }).then(function () { afterSave(); });
          });
        };
      }
      var skTog = q('#v2-show-skipped');
      if (skTog) skTog.addEventListener('change', function () {
        if (window.V2TrainingPlan && window.V2TrainingPlan.setShowSkipped) window.V2TrainingPlan.setShowSkipped(skTog.checked);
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
      boardHost.querySelectorAll('[data-edit-id]').forEach(function (btn) {
        btn.onclick = function (ev) {
          ev.stopPropagation();
          var id = btn.getAttribute('data-edit-id');
          var card = boardHost.querySelector('[data-id="' + id + '"]');
          var d = card ? card.getAttribute('data-date') : data.week_start;
          if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
            window.V2SessionEditor.openPlanned({
              sessionId: id,
              plannedDate: d,
              weekStart: data.week_start,
              onSaved: afterSave,
            });
          }
        };
      });
      bindDnD(boardHost, data);
      bindCoachPopover(boardHost, data);
      bindKeyboardMove(boardHost);
      bindCoachImport(headHost, data);
      bindSuggestFill(headHost, data);
    }

    function bindSuggestFill(host, data) {
      var open = (host && host.querySelector('#v2-suggest-open')) || document.getElementById('v2-suggest-open');
      var panel = (host && host.querySelector('#v2-suggest-panel')) || document.getElementById('v2-suggest-panel');
      if (!open || !panel) return;
      open.onclick = function () {
        var post = window.AppCommon && window.AppCommon.fetchWithCsrf
          ? window.AppCommon.fetchWithCsrf
          : function (u, o) { return fetch(u, o); };
        post('/api/plan/revamp-suggest/preview' + weekQuery(), {
          method: 'POST',
          credentials: 'include',
        }).then(function (r) {
          if (!r.ok) throw new Error(r.status === 403 ? 'Session expired — refresh and try again' : 'Suggest failed (' + r.status + ')');
          return r.json();
        }).then(function (payload) {
          panel.hidden = false;
          if (!payload.proposed || !payload.proposed.length) {
            panel.innerHTML = '<p class="rv-subtitle">' + esc(payload.message || 'Nothing to suggest.') + '</p>';
            return;
          }
          var rows = payload.proposed.map(function (p) {
            return '<li>' + esc(p.planned_date) + ' · ' + esc(p.name) + ' · ' + esc(String(p.estimated_tss)) + ' TSS</li>';
          }).join('');
          panel.innerHTML =
            '<p class="rv-subtitle">Gap ' + esc(String(payload.gap_tss)) + ' TSS → target ' + esc(String(payload.target_tss)) + '</p>' +
            '<ul class="rv-subtitle">' + rows + '</ul>' +
            '<button type="button" class="rv-btn" id="v2-suggest-apply">Apply suggestions</button>';
          panel.querySelector('#v2-suggest-apply').onclick = function () {
            post('/api/plan/revamp-suggest/apply?return=sections', {
              method: 'POST',
              credentials: 'include',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ proposed: payload.proposed }),
            }).then(function (r) {
              if (!r.ok) throw new Error('Could not apply suggestions. Try again.');
              return r.json();
            }).then(function (json) {
              panel.hidden = true;
              applyReturned(json);
            }).catch(function (e) {
              panel.hidden = false;
              panel.innerHTML = '<p class="rv-subtitle" role="alert">' + esc(e.message || 'Could not apply suggestions.') + '</p>';
              toast(e.message || 'Could not apply suggestions');
            });
          };
        }).catch(function (e) {
          panel.hidden = false;
          panel.innerHTML = '<p class="rv-subtitle" role="alert">' + esc(e.message || 'Could not suggest sessions.') + '</p>';
          toast(e.message || 'Could not suggest sessions');
        });
      };
    }

    function bindCoachImport(host, data) {
      var openBtn = host.querySelector('#v2-coach-import-open');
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
      if (openBtn) openBtn.onclick = show;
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

    function refresh() {
      load().then(function (data) {
        if (!data) return;
        if (data.board) {
          applyPayload(data);
        } else {
          render(data);
        }
      }).catch(function (e) {
        showBoardError(e.message || friendlyBoardError());
      });
    }

    host._applyWeek = applyPayload;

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

    function ruleEvaluate(id, targetDate, cb) {
      // PATCH already evaluates; skip this call if the client will treat 422/409
      // from PATCH as the source of truth. Kept so a blocked drop does not write.
      fetch('/api/plan/rule-evaluate', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'move', session_id: id, planned_date: targetDate }),
      }).then(function (r) { return r.json().then(function (b) { return { status: r.status, body: b }; }); })
        .then(cb);
    }

    function patchMove(id, targetDate, confirmWarnings, cb) {
      fetch('/api/planned-sessions/' + id + '?return=sections', {
        method: 'PATCH',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ planned_date: targetDate, confirm_warnings: !!confirmWarnings }),
      }).then(function (r) { return r.json().then(function (b) { return { status: r.status, body: b }; }); })
        .then(cb);
    }

    function applyMove(id, targetDate) {
      ruleEvaluate(id, targetDate, function (ev) {
        if (ev.body.level === 'block') {
          var msg = (ev.body.results && ev.body.results[0] && ev.body.results[0].message) || 'Move blocked';
          toast(msg);
          refresh();
          return;
        }
        function doPatch(confirm) {
          patchMove(id, targetDate, confirm, function (res) {
            if (res.status === 409 && res.body.needs_confirm) {
              var warn = (res.body.plan_rules && res.body.plan_rules[0] && res.body.plan_rules[0].message) || 'Confirm move?';
              if (window.confirm(warn)) doPatch(true);
              else refresh();
              return;
            }
            if (res.status >= 400) {
              toast('Could not move session');
              refresh();
              return;
            }
            applyReturned(res.body);
          });
        }
        doPatch(ev.body.level !== 'warn');
      });
    }

    function moveDraftToDay(draftId, date) {
      var post = window.AppCommon && window.AppCommon.fetchWithCsrf
        ? window.AppCommon.fetchWithCsrf
        : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
      post('/api/planned-sessions/' + encodeURIComponent(draftId), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ planned_date: date, confirm_warnings: true }),
      }).then(function (r) {
        if (!r.ok) throw new Error('move failed');
        if (window.V2TrainingPlan && window.V2TrainingPlan.weekCacheInvalidate) window.V2TrainingPlan.weekCacheInvalidate(state.weekStart);
        refresh();
      }).catch(function () { toast('Draft action failed. Try again.'); });
    }

    function bindDnD(host, data) {
      host.querySelectorAll('.rv-session[draggable="true"]').forEach(function (card) {
        card.addEventListener('dragstart', function (ev) {
          state.dragId = card.getAttribute('data-id');
          ev.dataTransfer.setData('text/plain', state.dragId);
        });
      });
      var root = document;
      root.querySelectorAll('.v3-draft-card').forEach(function (card) {
        card.addEventListener('dragstart', function (ev) {
          ev.dataTransfer.setData('text/plain', 'draft:' + card.getAttribute('data-draft-id'));
        });
      });
      host.querySelectorAll('.rv-week-col').forEach(function (col) {
        col.addEventListener('dragover', function (ev) { ev.preventDefault(); });
        col.addEventListener('drop', function (ev) {
          ev.preventDefault();
          var id = ev.dataTransfer.getData('text/plain') || state.dragId;
          var target = col.getAttribute('data-date');
          if (id && id.indexOf('draft:') === 0 && target) { moveDraftToDay(id.slice(6), target); return; }
          if (id && target) applyMove(id, target);
        });
      });
    }

    function bindCoachPopover(host, data) {
      var backdrop = document.getElementById('v2-coach-popover-backdrop');
      var pop = document.getElementById('v2-coach-popover');
      var body = document.getElementById('v2-coach-popover-body');
      var closeBtn = document.getElementById('v2-coach-popover-close');
      function close() {
        if (backdrop) backdrop.hidden = true;
        if (pop) pop.hidden = true;
      }
      if (closeBtn) closeBtn.onclick = close;
      if (backdrop) backdrop.onclick = close;
      host.querySelectorAll('.rv-session').forEach(function (card) {
        card.addEventListener('click', function (ev) {
          if (ev.target.closest('button, select, a, label')) return;
          var id = card.getAttribute('data-id');
          var d = card.getAttribute('data-date');
          if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
            window.V2SessionEditor.openPlanned({
              sessionId: id,
              plannedDate: d,
              weekStart: data.week_start,
              onSaved: function () {
                if (window.V2TrainingPlan && window.V2TrainingPlan.weekCacheInvalidate) {
                  window.V2TrainingPlan.weekCacheInvalidate(state.weekStart);
                }
                refresh();
              },
            });
            return;
          }
          var item = null;
          data.days.forEach(function (day) {
            day.items.forEach(function (it) { if (it.id === id) item = it; });
          });
          if (!item) return;
          if (body) body.textContent = item.notes || 'No notes for this coach session.';
          if (backdrop) backdrop.hidden = false;
          if (pop) pop.hidden = false;
        });
      });
    }

    function bindKeyboardMove(host) {
      host.querySelectorAll('.rv-move-select').forEach(function (sel) {
        sel.addEventListener('change', function () {
          var id = sel.getAttribute('data-move-id');
          var target = sel.value;
          var card = host.querySelector('[data-id="' + id + '"]');
          var origin = card ? card.getAttribute('data-date') : null;
          if (target && id && target !== origin) {
            applyMove(id, target);
          }
          sel.selectedIndex = 0;
        });
      });
    }

    if (options.initial && options.initial.board) {
      applyPayload(options.initial);
    } else if (!options.skipInitialFetch) {
      refresh();
    }
  }

  window.V2PlanWeekBoard = { mount: mount };
})();