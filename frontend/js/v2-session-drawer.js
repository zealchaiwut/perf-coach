/* #2102 One session drawer for Week and Log. Replaces v2-run-drawer.js, the strength view drawer and the Week quick drawer.
   open({workoutId, plannedId, kind, date, runIds, weekStart, onSaved, card}). Markup comes from lib/session-drawer-view.js. */
(function (global) {
  'use strict';
  var V = global.SessionDrawerView;
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var S = { ids: [], index: 0, ctx: {}, variant: null, data: null, lastFocus: null, seq: 0, edits: {}, payload: null, planned: null, cardEl: null };
  var prefsCache = null, shoesCache = null, prefsInflight = null, shoesInflight = null;

  function fetchPrefs() {
    if (prefsCache) return Promise.resolve(prefsCache);
    if (prefsInflight) return prefsInflight;
    prefsInflight = fetch('/api/user-preferences', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : { row: {} }; }).catch(function () { return { row: {} }; })
      .then(function (d) { prefsCache = d; prefsInflight = null; return d; });
    return prefsInflight;
  }
  function fetchShoes() {
    if (shoesCache) return Promise.resolve(shoesCache);
    if (shoesInflight) return shoesInflight;
    shoesInflight = fetch('/api/athlete-shoes', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : { shoes: [], default_shoe_id: null }; }).catch(function () { return { shoes: [], default_shoe_id: null }; })
      .then(function (d) { shoesCache = d; shoesInflight = null; return d; });
    return shoesInflight;
  }
  function clearLookups() { prefsCache = null; shoesCache = null; prefsInflight = null; shoesInflight = null; }

  function els() {
    return { backdrop: document.getElementById('v2-drawer-backdrop'), drawer: document.getElementById('v2-drawer'), body: document.getElementById('v2-drawer-body') };
  }
  function toast(msg) {
    if (global.RevampUI && global.RevampUI.showToast) { global.RevampUI.showToast(msg); return; }
    var el = document.getElementById('v2-toast') || document.getElementById('rv-toast');
    if (!el) return;
    el.textContent = msg; el.classList.add('is-visible');
    setTimeout(function () { el.classList.remove('is-visible'); }, 3200);
  }
  function send(url, opts) {
    opts = Object.assign({ credentials: 'same-origin' }, opts || {});
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    return f(url, opts);
  }
  function json(url, method, body) {
    return send(url, { method: method, headers: { 'Content-Type': 'application/json' }, body: body == null ? undefined : JSON.stringify(body) });
  }

  function isStrength(kind) { return !!(global.V2StrengthDrawer && global.V2StrengthDrawer.isStrengthType(kind)); }

  function show() {
    var e = els();
    if (e.backdrop) { e.backdrop.hidden = false; e.backdrop.classList.add('is-open'); e.backdrop.onclick = close; }
    if (e.drawer) { e.drawer.hidden = false; e.drawer.classList.add('is-open', 'sd-drawer'); }
    document.removeEventListener('keydown', onKey);
    document.addEventListener('keydown', onKey);
    document.removeEventListener('dragstart', close, true);
    document.addEventListener('dragstart', close, true);
  }
  function close() {
    var e = els();
    if (e.drawer) { e.drawer.classList.remove('is-open'); e.drawer.hidden = true; }
    if (e.backdrop) { e.backdrop.classList.remove('is-open', 'sd-pass'); e.backdrop.hidden = true; }
    document.removeEventListener('keydown', onKey);
    document.removeEventListener('dragstart', close, true);
    if (S.cardEl) { S.cardEl.classList.remove('sc--open'); S.cardEl = null; }
    if (S.lastFocus && S.lastFocus.focus) S.lastFocus.focus();
    S.seq += 1;
  }
  function onKey(ev) { if (ev.key === 'Escape') close(); }

  function open(opts) {
    opts = opts || {};
    S.ctx = opts;
    S.ids = opts.runIds || [];
    S.index = opts.workoutId ? S.ids.indexOf(opts.workoutId) : -1;
    S.lastFocus = document.activeElement;
    if (S.cardEl) S.cardEl.classList.remove('sc--open');
    S.cardEl = opts.card || null;
    if (S.cardEl) S.cardEl.classList.add('sc--open');
    S.edits = {};
    show();
    if (els().backdrop) els().backdrop.classList.remove('sd-pass');
    load(opts);
  }

  function pager() { return S.index >= 0 && S.ids.length > 1 ? { index: S.index, total: S.ids.length } : null; }
  /* #2167: other items of the same day, each a link (race -> season tab, session -> this drawer). */
  function sameDay() {
    var l = (S.ctx && S.ctx.sameDay) || [];
    if (!l.length) return '';
    return '<p class="sd-sub sd-sameday">Same day: ' + l.map(function (o, i) {
      return '<a href="#" data-sd-same="' + i + '">' + esc(o.label || 'Session') + '</a>';
    }).join(' · ') + '</p>';
  }
  function bindSameDay() {
    els().body.querySelectorAll('[data-sd-same]').forEach(function (a) {
      a.onclick = function (ev) {
        ev.preventDefault();
        var o = S.ctx.sameDay[+a.getAttribute('data-sd-same')];
        if (o.raceId && global.RaceLink) global.RaceLink.open({ raceId: o.raceId, workoutId: o.workoutId, date: o.date });
        else open({ workoutId: o.workoutId, plannedId: o.plannedId, date: o.date, kind: o.kind, sameDay: o.sameDay });
      };
    });
  }
  /* #2168 ids for the debug line; only ones that exist. */
  function currentIds() {
    var c = S.ctx || {}, d = S.data || {};
    return { session: d.plannedId || (S.planned && S.planned.id) || c.plannedId, workout: d.workoutId || c.workoutId, race: c.raceId, date: d.date || c.date };
  }
  function toastCopied(m) { if (global.V2Toast) global.V2Toast.show(m, { ms: 2000 }); else toast(m); }
  function frame(variant, bodyHtml) {
    var e = els();
    e.body.innerHTML = '<div class="sd" data-sd-variant="' + variant + '">' + V.header(variant === 'planned' ? null : pager()) + sameDay() +
      '<div class="sd-body" id="sd-body">' + bodyHtml + '</div>' + (variant === 'loading' ? '' : V.footer(variant, variant === 'planned' && !!(S.planned && S.planned.plan_source === 'draft'))) + '</div>';
    bindChrome();
    bindSameDay();
  }
  function loading() {
    var row = '<div class="sd-sk-row"></div>';
    frame('loading', '<div class="sd-sk" aria-busy="true" aria-label="Loading session"><div class="sd-sk-head"></div><div class="sd-sk-tiles"><i></i><i></i><i></i><i></i></div>' + row + row + row + '</div>');
  }
  /* #2214 never a bare failure: show the reason, a Retry button, and log the response with the session id. */
  function failed(msg, err) {
    var c = S.ctx || {};
    try { console.error('[session-drawer] load failed', { session: c.plannedId || c.workoutId, date: c.date, reason: msg, error: err && (err.response || err.message || String(err)) }); } catch (e) { /* ignore */ }
    frame('loading', '<p class="sd-sub" role="alert">Could not load session: ' + esc(msg) + '</p>' +
      '<p><button type="button" class="sd-btn sd-btnp" data-sd-act="retry">Retry</button></p>');
  }
  function reason(e) {
    var m = (e && e.message) || '';
    if (m === 'missing') return 'this session is no longer in the plan.';
    if (m === 'planned') return 'the plan could not be read' + (e.status ? ' (HTTP ' + e.status + ')' : '') + '.';
    return m || 'unexpected response.';
  }

  function load(opts) {
    var seq = ++S.seq;
    loading();
    var p;
    if (opts.workoutId) {
      if (isStrength(opts.kind)) p = loadStrength(opts.workoutId);
      else p = loadRun(opts.workoutId);
    } else if (opts.plannedId) p = loadPlanned(opts);
    else p = Promise.reject(new Error('nothing to open'));
    p.then(function (fn) { if (seq === S.seq) fn(); })
      .catch(function (e) { if (seq === S.seq) failed(reason(e), e); });
  }

  // ── planned ────────────────────────────────────────────────────────────────
  function weekOptions(date, weekStart) {
    var base = weekStart || date; if (!base) return [];
    var d0 = new Date(base + 'T12:00:00'); var back = (d0.getDay() + 6) % 7; d0.setDate(d0.getDate() - back);
    var out = [];
    for (var i = 0; i < 7; i++) {
      var d = new Date(d0.getTime()); d.setDate(d.getDate() + i);
      var iso = d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
      out.push({ value: iso, label: V.fmtDay(iso) });
    }
    return out;
  }
  /* #2108: moved / partial / missed / instead-of payload for a plan; never blocks the drawer. */
  function fetchAction(pid) {
    if (!pid) return Promise.resolve(null);
    return fetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/drawer', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  function loadPlanned(opts) {
    var date = opts.date || '';
    return fetch('/api/planned-sessions?from=' + encodeURIComponent(date) + '&to=' + encodeURIComponent(date) + '&include_drafts=true', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) { var er = new Error('planned'); er.status = r.status; throw er; } return r.json(); })
      .then(function (data) { return fetchAction(opts.plannedId).then(function (a) { return [data, a]; }); })
      .then(function (pair) {
        var data = pair[0], action = pair[1];
        var row = null;
        (data.days || []).forEach(function (d) { (d.planned || []).forEach(function (s) { if (String(s.id) === String(opts.plannedId)) row = s; }); });
        if (!row) throw new Error('missing');
        return function () { paintPlanned(row, opts, action); };
      });
  }
  function paintPlanned(row, opts, action) {
    var st = row.structure || {};
    var coach = (row.plan_source || '').toLowerCase() === 'coach';
    var SC = global.SessionCard;
    var label = SC && SC.typeLabel ? SC.typeLabel(row.session_type, st.run_subtype, row.name) : 'Session';
    var dur = st.duration_minutes || st.duration_min || row.estimated_duration_min || null;
    var tss = st.target_tss != null ? st.target_tss : (row.estimated_tss != null ? row.estimated_tss : row.planned_tss);
    var d = {
      typeLabel: row.kind_label || label, detailLabel: row.detail_label || '', draft: row.plan_source === 'draft', sourceLabel: 'Planned · ' + (coach ? 'Coach' : 'Mine'), name: row.name || 'Session', date: row.planned_date,
      dayLabel: V.fmtDayShort(row.planned_date), dayOptions: weekOptions(row.planned_date, opts.weekStart),
      durationMin: dur, tss: tss, coachNote: coach ? (row.notes || '') : (row.notes || ''), sections: row.run_sections || [], strengthSections: row.strength_sections || [], templateFallback: !!row.template_fallback, editable: !coach, action: action,
    };
    S.variant = 'planned'; S.planned = row; S.data = d;
    var bd = els().backdrop; if (bd) bd.classList.add('sd-pass');
    frame('planned', V.body('planned', d));
    bindActionFields();
    var b = document.getElementById('sd-body');
    if (global.SessionRefine && b) { var rh = document.createElement('div'); rh.className = 'sr-host'; rh.setAttribute('data-sr-host', ''); b.appendChild(rh); global.SessionRefine.mount(rh, row, function () { if (opts.onSaved) opts.onSaved(); }); }
    b.querySelectorAll('[data-sd-field]').forEach(function (el) {
      el.addEventListener('change', function () { S.edits[el.getAttribute('data-sd-field')] = el.value; });
    });
    /* #2118 TSS is derived: it follows the duration, never typed. */
    var dur = b.querySelector('[data-sd-field="duration"]'), tssEl = document.getElementById('sd-tss');
    if (dur && tssEl) dur.addEventListener('input', function () {
      var t0 = parseFloat(tssEl.getAttribute('data-sd-tss-base')), d0 = parseFloat(tssEl.getAttribute('data-sd-dur-base')), d1 = parseFloat(dur.value);
      if (isFinite(t0) && isFinite(d0) && d0 > 0 && isFinite(d1) && d1 >= 0) tssEl.textContent = '~' + Math.round(t0 * d1 / d0);
    });
  }
  function bindActionFields() {
    var b = document.getElementById('sd-body'); if (!b) return;
    b.querySelectorAll('[data-sd-field="short_reason"],[data-sd-field="move_day"],[data-sd-field="skip_reason"]').forEach(function (el) {
      el.addEventListener('change', function () { S.edits[el.getAttribute('data-sd-field')] = el.value; });
    });
  }
  function fieldVal(name) { var el = document.querySelector('#sd-body [data-sd-field="' + name + '"]'); return el ? el.value : (S.edits[name] || ''); }
  /* After any plan action the Week and Log refresh without a reload. */
  function changed() {
    saved();
    try { document.dispatchEvent(new CustomEvent('plan:changed')); } catch (e) { /* ignore */ }
  }
  function planAction(url, body, okMsg, failMsg, keepOpen) {
    return json(url, 'POST', body || {}).then(function (r) {
      if (!r.ok) throw new Error();
      toast(okMsg); changed();
      if (keepOpen) load(S.ctx); else close();
    }).catch(function () { toast(failMsg); });
  }
  function saveEdits() {
    var row = S.planned; var ed = S.edits;
    if (!row || !Object.keys(ed).length) return Promise.resolve(true);
    var body = {};
    if (ed.day && ed.day !== row.planned_date) body.planned_date = ed.day;
    if (ed.duration != null) {
      var st = Object.assign({}, row.structure || {});
      if (ed.duration != null && ed.duration !== '') st.duration_minutes = Number(ed.duration);
      body.structure = st;
    }
    if (!Object.keys(body).length) return Promise.resolve(true);
    return json('/api/planned-sessions/' + encodeURIComponent(row.id), 'PATCH', body).then(function (r) {
      if (r.status === 409) {
        return r.json().then(function (j) {
          var det = j && j.detail;
          if (det && det.needs_confirm) {
            var why = det.message || (det.plan_rules && det.plan_rules[0] && det.plan_rules[0].message) || '';
            if (why) toast(why);
            body.confirm_warnings = true;
            return json('/api/planned-sessions/' + encodeURIComponent(row.id), 'PATCH', body).then(function (r2) { return r2.ok; });
          }
          toast((det && (det.message || det)) || 'Could not save'); return false;
        }).catch(function () { return false; });
      }
      if (!r.ok) { toast('Could not save changes'); return false; }
      return true;
    });
  }

  // ── done run ───────────────────────────────────────────────────────────────
  function normalizeRun(full) {
    full = full || {};
    var w = Object.assign({}, full.workout || {});
    var splits = Array.isArray(full.splits) ? full.splits : [];
    var sources = full.sources || {};
    var src = (w.source || '').toLowerCase();
    var hasStrava = !!sources.strava || src.indexOf('strava') >= 0 || !!w.strava_activity_pk || !!w.strava_activity_url;
    var hasStryd = !!sources.stryd || src.indexOf('stryd') >= 0 || !!w.stryd_activity_pk;
    if (hasStrava && !sources.strava) sources.strava = {};
    return {
      workout: w, splits: splits, sources: { strava: sources.strava || null, stryd: sources.stryd || null },
      unified: full.unified || {}, run_sections: full.run_sections || [], computed: full.computed || {},
      field_coverage: full.field_coverage || { strava: hasStrava, stryd: hasStryd, has_splits: splits.length > 0 },
      detected_profile: full.detected_profile || {}, computed_tss: full.computed_tss != null ? full.computed_tss : null,
      tss_method: full.tss_method || w.tss_method || 'none', tss: full.tss != null ? full.tss : w.tss, tss_partial: !!full.tss_partial,
      race: full.race || null, tss_block: full.tss_block, plan_match: full.plan_match, plan_vs_actual: full.plan_vs_actual, session_signal: full.session_signal,
      aerobic_decoupling: full.aerobic_decoupling, intensity_zones: full.intensity_zones, form: full.form,
    };
  }
  function clock(iso) {
    if (!iso) return '';
    var d = new Date(iso); if (isNaN(d.getTime())) return '';
    return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  }
  function loadRun(id) {
    return Promise.all([
      fetch('/api/workouts/' + encodeURIComponent(id) + '/full?streams=none', { credentials: 'same-origin' }).then(function (r) { if (!r.ok) throw new Error('full'); return r.json(); }),
      fetchPrefs(), fetchShoes(),
    ]).then(function (res) {
      var pm = (res[0].plan_match || {}).planned_id;
      return fetchAction(pm).then(function (a) { return function () { paintRun(normalizeRun(res[0]), res[1], a); }; });
    });
  }
  function paintRun(payload, prefs, action) {
    var w = payload.workout || {};
    var pm = payload.plan_match || {};
    var sub = (w.run_subtype || '').toLowerCase();
    var d = {
      workoutId: w.id, typeLabel: sub === 'race' ? 'RACE' : 'RUN', subLabel: sub && sub !== 'race' ? sub.replace('longrun', 'long run').toUpperCase() : '',
      source: payload.sources.strava ? 'Strava' : payload.sources.stryd ? 'Stryd' : (w.source || ''),
      name: w.name || 'Run', date: w.workout_date, startTime: clock(w.start_time), distanceKm: w.distance_km, durationSec: w.duration_seconds,
      paceSec: w.duration_seconds && w.distance_km ? w.duration_seconds / w.distance_km : null,
      sections: payload.run_sections || [],
      race: payload.race ? { id: payload.race.id, name: payload.race.name, priority: payload.race.priority, estimateSeconds: payload.race.estimate_seconds, resultSeconds: payload.race.result_seconds } : null,
      plannedId: pm.planned_id || null, action: action, planName: pm.planned_name || '', movedFrom: pm.moved_from ? V.fmtDay(pm.moved_from) : '',
    };
    S.variant = 'run'; S.data = d; S.payload = payload;
    frame('run', V.body('run', d));
    bindActionFields();
    mountTags(w, true);
    var host = document.getElementById('sd-run-sections');
    var detailHost = document.createElement('div');
    detailHost.id = 'v2-rd4-host'; detailHost.className = 'rd4-drawer-host';
    host.appendChild(detailHost);
    var syncMeta = { skipHeader: true };
    if (global.V2SyncStatus && typeof global.V2SyncStatus.lastDetail === 'function') {
      var det = global.V2SyncStatus.lastDetail(); var prov = (det && det.providers) || {};
      if (prov.strava) syncMeta.stravaLatest = { synced_at: prov.strava.last_success_at };
      if (prov.stryd) { syncMeta.strydLatest = { synced_at: prov.stryd.last_success_at }; syncMeta.strydConnected = prov.stryd.connected !== false; syncMeta.strydSyncState = prov.stryd.sync_state || ''; syncMeta.strydStatusReason = prov.stryd.status_reason || ''; }
    }
    if (!global.RunDetailView || !global.RunDetailView.render) { detailHost.innerHTML = '<p class="sd-sub">Run detail module failed to load. Refresh the page.</p>'; return; }
    if (!global.RunDetailView.render(detailHost, payload, prefs, syncMeta)) {
      detailHost.innerHTML = '<p class="sd-sub">Could not render run detail.</p>'; return;
    }
    appendRunExtras(detailHost, payload, w);
  }
  function appendRunExtras(host, payload, w) {
    var extra = document.createElement('div');
    extra.className = 'sd-extra';
    var against = payload.plan_vs_actual || payload.plan_match || {};
    extra.innerHTML =
      '<section class="rd4-card"><label class="sd-lbl" for="sd-run-notes">Notes</label><textarea class="sd-ta" id="sd-run-notes" rows="2">' + esc(w.remarks || w.notes || '') + '</textarea>' +
      '<div class="sd-kv"><span>TSS</span><b>' + esc(payload.tss != null ? Math.round(payload.tss) + ' TSS' : '—') + '</b></div></section>' +
      '<section class="rd4-card"><span class="sd-lbl">Planned vs Done</span><p>' +
      esc(against.planned_name || against.planned_description || (against.planned_id ? 'Matched session' : 'Unplanned')) + '</p>' +
      '</p></section>' +
      (w.id ? '<section class="rd4-card" hidden data-pacing-url="/api/workouts/' + encodeURIComponent(w.id) + '/pacing-check"></section>' : '');
    host.appendChild(extra);
    var notes = document.getElementById('sd-run-notes');
    if (notes && w.id) notes.addEventListener('change', function () { json('/api/workouts/' + encodeURIComponent(w.id), 'PATCH', { remarks: notes.value }); });
  }
  function mountTags(w, isRun) {
    var host = document.getElementById('sd-pills');
    var api = global.V2SessionTags || global.V2FeelButtons;
    if (host && api && w.id) api.mount(host, {
      workoutId: w.id, isRun: !!isRun, runSubtype: w.run_subtype, suggestedSubtype: w.inferred_run_subtype, rpe: w.session_effort,
      onChange: function () { surfacesChanged(); }
    });
    /* #2131: strength gets a Strength / Plyo / Mobility type pill beside RPE, no empty slot. */
    if (host && !isRun && w.id && !host.querySelector('.sd-typepill')) {
      var t = /^plyo/i.test(w.workout_type || '') ? 'Plyo' : /^mobility/i.test(w.workout_type || '') ? 'Mobility' : 'Strength';
      var pill = document.createElement('span');
      pill.className = 'sd-typepill';
      pill.textContent = t;
      host.insertBefore(pill, host.firstChild);
    }
  }

  // ── done strength ──────────────────────────────────────────────────────────
  function loadStrength(id) {
    return fetch('/api/workouts/' + encodeURIComponent(id), { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('w'); return r.json(); })
      .then(function (w) { return function () { paintStrength(w); }; });
  }
  function paintStrength(w) {
    var board = w.strength_board || { tiles: [], sections: [] };
    var pm = w.plan_match || {};
    var d = {
      workoutId: w.id, typeLabel: /^plyo/i.test(w.workout_type || '') ? 'Plyo' : /^mobility/i.test(w.workout_type || '') ? 'Mobility' : 'Strength',
      source: w.source ? (/strava|stryd/i.test(w.source) ? w.source.charAt(0).toUpperCase() + w.source.slice(1).toLowerCase() : 'Logged on phone') : 'Logged',
      name: w.name || 'Strength', date: w.workout_date, startTime: clock(w.start_time),
      tiles: board.tiles || [],
      plannedId: pm.planned_id || null, planName: pm.planned_name || '', plannedBy: pm.source === 'coach' || pm.source === 'support' ? 'Coach' : '',
      sectionsHtml: V.strengthBoard(board, signalHtml(w)),
    };
    S.variant = 'strength'; S.data = d; S.payload = { workout: w };
    frame('strength', V.body('strength', d));
    mountTags(w, false);
    if (global.FitnessSignalTable) global.FitnessSignalTable.wire(document.getElementById('sd-body'));
    var seq = S.seq;
    fetch('/api/workouts/' + encodeURIComponent(w.id) + '/session-versions', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : { versions: [] }; })
      .then(function (p) {
        var vs = p.versions || [];
        var b = document.getElementById('sd-body');
        if (seq !== S.seq || !vs.length || !b) return;
        var li = vs.map(function (v) {
          return '<li>' + esc(V.fmtDay(String(v.saved_at || '').slice(0, 10))) + ' — ' + esc(v.summary_line || '') + ' (TSS ' + esc(String(Math.round(v.tss || 0))) + ')</li>';
        }).join('');
        b.insertAdjacentHTML('beforeend', '<details class="sd-acc"><summary><span>Edits to this session</span><span class="sd-sp">▾</span></summary><div class="sd-acc-in"><ul class="sd-hist">' + li + '</ul></div></details>');
      }).catch(function () {});
  }
  function signalHtml(w) {
    return global.FitnessSignalTable ? global.FitnessSignalTable.render(w, { kind: 'strength' }) : '';
  }

  // ── chrome + actions ───────────────────────────────────────────────────────
  function bindChrome() {
    var q = function (id) { return document.getElementById(id); };
    if (q('sd-close')) q('sd-close').onclick = close;
    if (q('sd-prev')) q('sd-prev').onclick = function () { step(-1); };
    if (q('sd-next')) q('sd-next').onclick = function () { step(1); };
    if (q('sd-consult')) q('sd-consult').onclick = consult;
    if (q('sd-camera')) q('sd-camera').onclick = camera;
    if (q('sd-name-edit')) q('sd-name-edit').onclick = editName;
    var root = els().body;
    root.querySelectorAll('[data-sd-act]').forEach(function (a) {
      a.onclick = function (ev) { ev.preventDefault(); act(a.getAttribute('data-sd-act'), a); };
    });
  }
  function step(dir) {
    var i = S.index + dir;
    if (i < 0 || i >= S.ids.length) return;
    S.index = i;
    var o = Object.assign({}, S.ctx, { workoutId: S.ids[i], kind: '' });
    S.ctx = o; S.edits = {};
    load(o);
  }
  function consult() {
    var id = (S.data && S.data.workoutId) || (S.planned && S.planned.id);
    if (!id) return;
    fetch('/api/sessions/' + encodeURIComponent(id) + '/consult-prompt', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (data) {
        var label = data.kind === 'race' ? 'race debrief' : 'session review';
        var msg = 'Copied · ' + label + ' · ' + (data.chars || 0).toLocaleString() + ' chars' + (data.missing && data.missing.length ? ' · Not available: ' + data.missing.join(', ') : '');
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(data.prompt || '').then(function () { toast(msg); }).catch(function () { toast('Could not copy'); });
        else toast('Copy unavailable');
      }).catch(function () { toast('Could not build consult prompt'); });
  }
  function camera() {
    var host = document.getElementById('v2-rd4-host') || document.getElementById('sd-body');
    if (!host || !global.RunScreenshot || !global.RunScreenshot.capture) { toast('Screenshot picker failed to load. Refresh the page.'); return; }
    global.RunScreenshot.capture(host, { workout: (S.payload && S.payload.workout) || {}, full: S.payload, toast: toast });
  }
  function editName() {
    var el = document.getElementById('sd-name'); var w = S.data;
    if (!el || !w || !w.workoutId) return;
    var inp = document.createElement('input');
    inp.type = 'text'; inp.className = 'sd-in sd-name-in'; inp.value = el.textContent; inp.maxLength = 200;
    el.style.display = 'none'; el.parentNode.insertBefore(inp, el.nextSibling); inp.focus(); inp.select();
    var done = false;
    function restore(v) { if (inp.parentNode) inp.parentNode.removeChild(inp); el.textContent = v; el.style.display = ''; }
    function commit() {
      if (done) return; done = true;
      var v = inp.value.trim();
      if (!v || v === el.textContent) { restore(el.textContent); return; }
      json('/api/workouts/' + encodeURIComponent(w.workoutId), 'PATCH', { name: v }).then(function (r) {
        if (!r.ok) throw new Error(); return r.json();
      }).then(function (u) {
        restore((u && u.name) || v);
        if (w) w.name = (u && u.name) || v;
        if (global.TrainingLog && global.TrainingLog.patchWorkoutFromDetail) global.TrainingLog.patchWorkoutFromDetail(u || { id: w.workoutId, name: v });
        surfacesChanged();
      }).catch(function () { restore(el.textContent); toast('Could not rename'); });
    }
    inp.addEventListener('blur', commit);
    inp.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); commit(); }
      if (ev.key === 'Escape') { ev.stopPropagation(); done = true; restore(el.textContent); }
    });
  }
  function surfacesChanged() {
    try { window.dispatchEvent(new CustomEvent("v2:log-refresh")); } catch (e) {}
    if (S.ctx && S.ctx.onSaved) S.ctx.onSaved();
  }
  function saved() { surfacesChanged(); }
  function act(name, el) {
    if (name === 'retry') { load(S.ctx); return; }
    if (name === 'copy-ids') { V.copyIds(currentIds(), toastCopied); return; }
    var pid = S.planned ? S.planned.id : (S.data && S.data.plannedId);
    if (pid && S.data && S.data.action) {
      var A = S.data.action;
      if (name === 'keep-partial') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/partial', { action: 'keep', short_reason: fieldVal('short_reason') || null }, 'Kept as partial', 'Could not save', true); return; }
      if (name === 'count-done') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/partial', { action: 'count_as_done', short_reason: fieldVal('short_reason') || null }, 'Counted as done', 'Could not save', true); return; }
      if (name === 'separate') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/separate', {}, 'Marked as a separate session', 'Could not save', false); return; }
      if (name === 'skip-plan') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', { reason: fieldVal('skip_reason') || 'other' }, 'Skipped', 'Could not skip session', false); return; }
      if (name === 'move-day' || name === 'move-plan') {
        var day = name === 'move-day' ? fieldVal('move_day') : '';
        if (!day) { var o2 = S.ctx; close(); if (global.V2SessionEditor && global.V2SessionEditor.openPlanned) global.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: A.planned_date, weekStart: o2.weekStart, onSaved: changed }); return; }
        json('/api/planned-sessions/' + encodeURIComponent(pid), 'PATCH', { planned_date: day, confirm_warnings: true }).then(function (r) {
          if (!r.ok) throw new Error(); toast('Moved to ' + V.fmtDay(day)); changed(); close();
        }).catch(function () { toast('Could not move session'); });
        return;
      }
      if (name === 'log-it') {
        var o = S.ctx; close();
        if (global.V2SessionEditor && global.V2SessionEditor.openLogged && A.workout_id) { global.V2SessionEditor.openLogged({ workoutId: A.workout_id, onSaved: changed }); return; }
        // The Log page owns "Log it late" (prefill + match on save); elsewhere open the plan in the editor.
        var ev = new CustomEvent('plan:log-it', { cancelable: true, detail: { plannedId: pid, date: A.planned_date } });
        if (document.dispatchEvent(ev) && global.V2SessionEditor && global.V2SessionEditor.openPlanned) {
          global.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: A.planned_date, weekStart: o.weekStart, onSaved: changed });
        }
        return;
      }
    }
    if (S.variant === 'planned') {
      if (name === 'keep' && S.planned && S.planned.plan_source === 'draft') {
        saveEdits().then(function () { return json('/api/plan/drafts/' + encodeURIComponent(pid) + '/accept', 'POST', {}); })
          .then(function (r) { if (!r.ok) throw new Error(); toast('Kept'); changed(); close(); }).catch(function () { toast('Could not keep session'); });
        return;
      }
      if (name === 'discard' && S.planned && S.planned.plan_source === 'draft') {
        if (!global.V2InlineConfirm) return;
        global.V2InlineConfirm.ask(document.querySelector('.sd-foot'), { message: 'Discard this draft?', yes: 'Discard', no: 'Keep' }, function () {
          send('/api/planned-sessions/' + encodeURIComponent(pid), { method: 'DELETE' }).then(function (r) { if (!r.ok) throw new Error(); changed(); close(); }).catch(function () { toast('Could not discard draft'); });
        });
        return;
      }
      if (name === 'done') { saveEdits().then(function (ok) { if (ok) { close(); saved(); } }); return; }
      if (name === 'skip') {
        json('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', 'POST', {}).then(function (r) { if (!r.ok) throw new Error(); toast('Skipped'); close(); saved(); }).catch(function () { toast('Could not skip session'); });
        return;
      }
      if (name === 'delete') {
        if (!global.V2InlineConfirm) return;
        global.V2InlineConfirm.ask(document.querySelector('.sd-foot'), { message: 'Delete this session?', yes: 'Delete', no: 'Keep' }, function () {
          send('/api/planned-sessions/' + encodeURIComponent(pid), { method: 'DELETE' }).then(function (r) { if (!r.ok) throw new Error(); close(); saved(); }).catch(function () { toast('Could not delete session'); });
        });
        return;
      }
      if (name === 'edit') {
        var o = S.ctx; close();
        if (global.V2SessionEditor && global.V2SessionEditor.openPlanned) global.V2SessionEditor.openPlanned({ row: S.planned, sessionId: pid, plannedDate: S.planned.planned_date, weekStart: o.weekStart, onSaved: o.onSaved });
        return;
      }
      return;
    }
    if (name === 'edit') {
      if (S.variant === 'strength' && global.V2SessionEditor && global.V2SessionEditor.openLogged) { var oe = S.ctx || {}; close(); global.V2SessionEditor.openLogged({ workoutId: S.data.workoutId, onSaved: oe.onSaved }); return; }
      if (S.variant === 'strength' && global.V2StrengthDrawer) { global.V2StrengthDrawer.openEdit(S.data.workoutId); return; }
      editName(); return;
    }
    if (name === 'log-sets' && S.variant === 'strength' && global.V2SessionEditor && global.V2SessionEditor.openLogged) { var ol = S.ctx || {}; close(); global.V2SessionEditor.openLogged({ workoutId: S.data.workoutId, onSaved: ol.onSaved, focusSection: 0 }); return; }
    if (name === 'unlink' && pid) {
      send('/api/planned-sessions/' + encodeURIComponent(pid) + '/unmatch', { method: 'POST' }).then(function (r) { if (!r.ok) throw new Error(); toast('Unlinked'); changed(); load(S.ctx); }).catch(function () { toast('Could not unlink session'); });
      return;
    }
    if (name === 'match') { toast('Pick the plan from the Week board, then use Log it.'); return; }
    if (name === 'more') {
      var wid = S.data && S.data.workoutId; if (!wid) return;
      if (S.data.race) { raceMenu(wid); return; }
      moreMenu(wid); return;
      send('/api/workouts/' + encodeURIComponent(wid) + '/duplicate', { method: 'POST' }).then(function (r) { if (!r.ok) throw new Error(); toast('Duplicated'); saved(); }).catch(function () { toast('Could not duplicate'); });
    }
  }

  /* #2222 ⋯ More: Duplicate / Copy session id (the id footer moved here). */
  function moreMenu(wid) {
    var foot = document.querySelector('.sd-more');
    if (!foot) return;
    var old = foot.querySelector('.sd-race-menu'); if (old) { old.remove(); return; }
    var m = document.createElement('div'); m.className = 'sd-race-menu'; m.setAttribute('role', 'menu');
    m.innerHTML = '<button type="button" class="sd-btn" role="menuitem" data-more-act="dup">Duplicate</button>' +
      '<button type="button" class="sd-btn" role="menuitem" data-more-act="copy">Copy session id</button>';
    foot.appendChild(m);
    m.onclick = function (ev) {
      var a = ev.target.getAttribute('data-more-act'); if (!a) return;
      m.remove();
      if (a === 'copy') { V.copyIds(currentIds(), toastCopied); return; }
      send('/api/workouts/' + encodeURIComponent(wid) + '/duplicate', { method: 'POST' }).then(function (r) { if (!r.ok) throw new Error(); toast('Duplicated'); saved(); }).catch(function () { toast('Could not duplicate'); });
    };
  }

  /* #2186 race session ⋯ More: Unlink from race / Link another run (POST /api/races/{id}/workout, the owner). */
  function raceMenu(wid) {
    var r = S.data.race, foot = document.querySelector('.sd-more');
    if (!foot || foot.querySelector('.sd-race-menu')) return;
    var m = document.createElement('div'); m.className = 'sd-race-menu'; m.setAttribute('role', 'menu');
    m.innerHTML = '<button type="button" class="sd-btn" role="menuitem" data-race-act="unlink">Unlink from race</button>' +
      '<button type="button" class="sd-btn" role="menuitem" data-race-act="relink">Link another run</button>' +
      '<button type="button" class="sd-btn" role="menuitem" data-race-act="dup">Duplicate</button>' +
      '<button type="button" class="sd-btn" role="menuitem" data-race-act="copy">Copy session id</button>';
    foot.appendChild(m);
    m.onclick = function (ev) {
      var a = ev.target.getAttribute('data-race-act'); if (!a) return;
      if (a === 'copy') { m.remove(); V.copyIds(currentIds(), toastCopied); return; }
      if (a === 'dup') { m.remove(); send('/api/workouts/' + encodeURIComponent(wid) + '/duplicate', { method: 'POST' }).then(function (x) { if (!x.ok) throw new Error(); toast('Duplicated'); saved(); }).catch(function () { toast('Could not duplicate'); }); return; }
      if (a === 'unlink') {
        json('/api/races/' + encodeURIComponent(r.id) + '/workout', 'POST', { workout_id: null })
          .then(function (x) { if (!x.ok) throw new Error(); toast('Unlinked from race'); changed(); close(); }).catch(function () { toast('Could not unlink'); });
        return;
      }
      m.innerHTML = '<span class="sd-sub">Pick the run in Season, then use Link run.</span><a class="sd-link" href="' + (global.RaceLink ? global.RaceLink.seasonHref(r.id) : '#') + '">Open Season ›</a>';
    };
  }

  global.V2SessionDrawer = { currentIds: currentIds, open: open, close: close, clearLookups: clearLookups, _state: S };
})(window);
