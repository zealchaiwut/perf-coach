/* #2106 Strength editor: JSON first, section cards beside it, live sync.
   Board: docs/revamp/mocks/v3/StrengthEditor.dc.html. One JSON (schema_version 2) is the
   source of truth; the cards, estimate and Form tab are all views of it.
   Used for planned sessions (Week drawer Edit) and logged sessions (Log drawer Edit). */
(function (global) {
  'use strict';

  /** @type {'planned'|'logged'} */
  var SESSION_EDITOR_MODE_PLANNED = 'planned';
  var SESSION_EDITOR_MODE_LOGGED = 'logged';
  var LOGGED_DELEGATE_MARKER = 'v2-strength-editor-mode';

  var esc = global.AppCommon.escapeHtml.bind(global.AppCommon);
  var S = null; // live editor state, one per open drawer
  var prevFocus = null;

  // ── section vocabulary (matches backend/services/strength_sections.py) ──────
  var BADGE = {
    warmup: ['WARM-UP', 'background:#e3f6dc;color:#2d5e10'],
    straight: ['STRAIGHT SETS', 'background:#0b1530;color:#e4ff52'],
    superset: ['SUPERSET', 'background:#ece8fb;color:#4b2a9a'],
    circuit: ['CIRCUIT', 'background:#ece8fb;color:#4b2a9a'],
    interval: ['INTERVAL', 'background:#fde4e4;color:#8a1c1c'],
    emom: ['INTERVAL', 'background:#fde4e4;color:#8a1c1c'],
    cooldown: ['COOL-DOWN', 'background:#dff0ff;color:#0f4c81'],
  };
  var LETTERED = { superset: 1, circuit: 1, interval: 1, emom: 1 };
  var TYPES = ['warmup', 'straight', 'superset', 'interval', 'emom', 'circuit', 'cooldown'];
  var LEGACY_TYPE = { hold: 'straight' };

  // ── run sections (#2322): lean stored shape, chips and numbers come from the backend ──
  var RUN_KIND_TYPE = { warmup: 'warmup', main: 'run_main', cooldown: 'cooldown', reps: 'interval' };
  var RUN_KIND_LABEL = { warmup: 'Warm-up', main: 'Main', reps: 'Reps', cooldown: 'Cool-down' };
  var RUN_ZONES = [['easy', 'Easy'], ['steady', 'Steady'], ['tempo', 'Tempo'], ['threshold', 'Threshold'], ['race_pace', 'Race pace'], ['hard', 'Hard']];
  var RECOVERY_KINDS = [['jog', 'Jog'], ['walk', 'Walk'], ['stand', 'Stand']];
  var RUN_BADGE = {
    warmup: 'background:#e3f6dc;color:#2d5e10', main: 'background:#0b1530;color:#e4ff52',
    reps: 'background:#fde4e4;color:#8a1c1c', cooldown: 'background:#dff0ff;color:#0f4c81',
  };
  function isRun(sec) { return !!sec && (sec.type === 'run_main' || (sec.kind && RUN_KIND_TYPE[sec.kind])); }
  function runKind(sec) {
    if (sec.kind && RUN_KIND_TYPE[sec.kind]) return sec.kind;
    return { warmup: 'warmup', cooldown: 'cooldown', interval: 'reps' }[sec.type] || 'main';
  }
  /** The derived row of section si (chip, pace, power, km) from the last validate / drawer payload. */
  function derivedRow(st, si) {
    var d = (st.derived && st.derived.sections) || (st.ctx && st.ctx.derived && st.ctx.derived.sections) || [];
    return d[si] || null;
  }
  function runChip(st, sec, si) {
    var row = derivedRow(st, si);
    return (row && row.chip) || RUN_KIND_LABEL[runKind(sec)];
  }

  var SNIPPETS = [
    { key: 'warmup', label: 'Warm-up', sec: { type: 'warmup', name: 'Warm-up', params: { minutes: 6 }, exercises: [{ name: 'Arm circles + band pull-apart', sets: [{ reps: 15 }, { reps: 15 }] }] } },
    { key: 'straight', label: 'Straight sets', sec: { type: 'straight', name: 'Straight sets', params: { rest_s: 120 }, exercises: [{ name: 'Back squat', sets: [{ reps: 5, kg: 60 }, { reps: 5, kg: 60 }, { reps: 5, kg: 60 }] }] } },
    { key: 'superset', label: 'Superset', sec: { type: 'superset', name: 'Superset', params: { rounds: 3, rest_s: 90 }, exercises: [{ name: 'Exercise A', sets: [{ reps: 8 }] }, { name: 'Exercise B', sets: [{ reps: 8 }] }] } },
    { key: 'interval', label: 'Interval (40/20)', sec: { type: 'interval', name: '40/20', params: { rounds: 6, work_s: 40, rest_s: 20 }, exercises: [{ name: 'Exercise A' }, { name: 'Exercise B' }] } },
    { key: 'emom', label: 'EMOM', sec: { type: 'emom', name: 'EMOM', params: { rounds: 10, work_s: 40, rest_s: 20 }, exercises: [{ name: 'Exercise A' }, { name: 'Exercise B' }] } },
    { key: 'circuit', label: 'Circuit', sec: { type: 'circuit', name: 'Circuit', params: { rounds: 3, rest_s: 60 }, exercises: [{ name: 'Exercise A', sets: [{ reps: 10 }] }, { name: 'Exercise B', sets: [{ reps: 10 }] }, { name: 'Exercise C', sets: [{ reps: 10 }] }] } },
    { key: 'cooldown', label: 'Cool-down', sec: { type: 'cooldown', name: 'Cool-down', params: { minutes: 5 }, exercises: [{ name: 'Calf stretch', sets: [{ time_s: 30, side: 'each' }] }] } },
  ];

  // + Section on a run (#2349): lean run sections only. Warm-up goes first, Cool-down last, the rest after the selected one.
  var RUN_SNIPPETS = [
    { key: 'r-warmup', label: 'Warm-up', hint: '10 min easy, goes first', sec: { type: 'warmup', kind: 'warmup', zone: 'easy', params: { minutes: 10 } } },
    { key: 'r-main', label: 'Main', hint: '20 min easy', sec: { type: 'run_main', kind: 'main', zone: 'easy', params: { minutes: 20 } } },
    { key: 'r-reps', label: 'Reps', hint: '6 × 2 min hard, 2 min jog', sec: { type: 'interval', kind: 'reps', zone: 'hard', recovery_kind: 'jog', params: { rounds: 6, work_s: 120, rest_s: 120 } } },
    { key: 'r-strides', label: 'Strides', hint: '6 × 20 s, 60 s easy', sec: { type: 'interval', kind: 'reps', name: 'Strides', zone: 'steady', recovery_kind: 'jog', params: { rounds: 6, work_s: 20, rest_s: 60 } } },
    { key: 'r-cooldown', label: 'Cool-down', hint: '10 min easy, goes last', sec: { type: 'cooldown', kind: 'cooldown', zone: 'easy', params: { minutes: 10 } } },
  ];
  /** Where a new section goes: Warm-up first, Cool-down last, the others after the selected section or before the cool-down. */
  function snippetIndex(sections, key, selected) {
    var n = sections.length;
    if (key === 'r-warmup') return 0;
    if (key === 'r-cooldown') return n;
    var at = selected == null || selected < 0 ? n : Math.min(selected + 1, n);
    var last = sections[n - 1];
    if (last && isRun(last) && runKind(last) === 'cooldown' && at > n - 1) at = n - 1;
    if (sections[0] && isRun(sections[0]) && runKind(sections[0]) === 'warmup' && at < 1) at = 1;
    return Math.max(at, 0);
  }
  function snippetsFor(st) {
    return st && st.lastValid && st.lastValid.kind === 'run' ? RUN_SNIPPETS : SNIPPETS;
  }
  function isRunSession(st) { return !!(st && st.lastValid && st.lastValid.kind === 'run'); }
  /** The name a run section gets from its kind and zone (an earlier or JSON-set name is kept). */
  var ZONE_LABEL = { easy: 'Easy', steady: 'Steady', tempo: 'Tempo', threshold: 'Threshold', race_pace: 'Race pace', hard: 'Hard' };
  function autoRunName(kind, zone) { return kind === 'main' ? (ZONE_LABEL[zone] || 'Main') : RUN_KIND_LABEL[kind]; }
  function isAutoRunName(name) {
    if (!name) return true;
    return Object.keys(RUN_KIND_LABEL).some(function (k) { return RUN_KIND_LABEL[k] === name; }) ||
      Object.keys(ZONE_LABEL).some(function (z) { return ZONE_LABEL[z] === name; });
  }
  /** Move section ``from`` so it ends at index ``to`` (pure; tests drive it). */
  function moveSection(sections, from, to) {
    if (from < 0 || from >= sections.length) return sections;
    to = Math.max(0, Math.min(sections.length - 1, to));
    var it = sections.splice(from, 1)[0];
    sections.splice(to, 0, it);
    return sections;
  }

  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function fmt(obj) { return JSON.stringify(obj, null, 2); }

  // ── pure model helpers (also exposed for tests) ─────────────────────────────
  function ensureBlocks(structure) {
    var out = Object.assign({}, structure || {});
    if (!Array.isArray(out.sections) || !out.sections.length) {
      out.sections = [{ type: 'straight', params: {}, exercises: out.exercises || [] }];
      delete out.exercises;
    }
    out.sections = out.sections.map(function (s) {
      var t = LEGACY_TYPE[s.type] || s.type || 'straight';
      if (isRun(s)) return Object.assign({}, s, { type: t, params: s.params || {} }); // #2322 run sections have no exercises
      return Object.assign({}, s, { type: t, params: s.params || {}, exercises: s.exercises || [] });
    });
    if (!out.schema_version) out.schema_version = 2;
    if (!out.kind) out.kind = 'strength';
    return out;
  }

  /** Start/end line (1-based) of every object in the top-level "sections" array. Tolerates broken JSON. */
  function sectionLines(text) {
    var out = [], stack = [], line = 1, i = 0, n = text.length;
    while (i < n) {
      var c = text[i];
      if (c === '\n') { line++; i++; continue; }
      if (c === '"') {
        var j = i + 1, s = '';
        while (j < n && text[j] !== '"') {
          if (text[j] === '\\') { s += text[j + 1] || ''; j += 2; continue; }
          if (text[j] === '\n') break;
          s += text[j++];
        }
        var k = j + 1;
        while (k < n && /\s/.test(text[k]) && text[k] !== '\n') k++;
        if (stack.length && text[k] === ':') stack[stack.length - 1].key = s;
        i = j + 1;
        continue;
      }
      if (c === '{' || c === '[') {
        var top = stack[stack.length - 1];
        var frame = { ch: c, parentKey: top ? top.key : null, sec: false };
        if (c === '{' && top && top.ch === '[' && top.parentKey === 'sections' && stack.length === 2) {
          frame.sec = true;
          out.push({ start: line, end: null });
        }
        stack.push(frame);
      } else if (c === '}' || c === ']') {
        var f = stack.pop();
        if (f && f.sec) out[out.length - 1].end = line;
      }
      i++;
    }
    var last = line;
    out.forEach(function (r) { if (r.end == null) r.end = last; });
    return out;
  }

  function parseErrorLine(err, text) {
    var m = /line (\d+)/.exec(err.message || '');
    if (m) return parseInt(m[1], 10);
    m = /position (\d+)/.exec(err.message || '');
    if (m) return text.slice(0, parseInt(m[1], 10)).split('\n').length;
    return 1;
  }

  function sectionAtLine(ranges, line) {
    var idx = -1;
    ranges.forEach(function (r, i) { if (r.start <= line) idx = i; });
    return idx;
  }

  /** Apply the current text to the state: parse, remember the last valid object. */
  function applyText(st, text) {
    st.text = text;
    st.syntax = null;
    try {
      var obj = JSON.parse(text);
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw new SyntaxError('session must be an object');
      st.lastValid = obj;
    } catch (err) {
      st.syntax = { line: parseErrorLine(err, text), message: String(err.message || 'invalid JSON').replace(/ in JSON.*$/, '') };
    }
    return st;
  }

  /** Errors from POST /api/sessions/validate: [{path, line, message}] */
  function setSchemaErrors(st, errors) {
    st.schema = errors && errors.length ? errors : null;
  }

  function errorFor(st, si) {
    if (st.syntax) {
      var ranges = sectionLines(st.text);
      var at = sectionAtLine(ranges, st.syntax.line);
      if (at < 0 && st.lastValid && st.lastValid.sections && st.lastValid.sections.length) at = 0;
      if (at === si) return { line: st.syntax.line, message: st.syntax.message };
      return null;
    }
    if (st.schema) {
      for (var i = 0; i < st.schema.length; i++) {
        var m = /^sections\[(\d+)\]/.exec(st.schema[i].path || '');
        if (m && parseInt(m[1], 10) === si) {
          var ranges2 = sectionLines(st.text);
          var pretty = st.text === fmt(st.lastValid);
          var line = pretty && st.schema[i].line ? st.schema[i].line : (ranges2[si] ? ranges2[si].start : 1);
          return { line: line, message: st.schema[i].message };
        }
      }
    }
    return null;
  }

  function canSave(st) {
    return !!(st && !st.picking && st.lastValid && !st.syntax && !st.schema && Array.isArray(st.lastValid.sections));
  }

  function metaText(sec) {
    var p = sec.params || {};
    var t = sec.type;
    if ((t === 'warmup' || t === 'cooldown') && p.minutes) return p.minutes + ' min';
    if (LETTERED[t] && p.rounds) return p.rounds + (p.rounds === 1 ? ' round' : ' rounds');
    if (t === 'straight' && p.rest_s) return 'rest ' + Math.floor(p.rest_s / 60) + ':' + ('0' + (p.rest_s % 60)).slice(-2);
    if (p.minutes) return p.minutes + ' min';
    return '';
  }

  function runSub(st, sec, si) {
    var row = derivedRow(st, si) || {}, p = sec.params || {}, out = [];
    if (p.rounds) out.push(p.rounds + ' ×');
    if (row.pace_text) out.push(row.pace_text);
    if (row.power_text) out.push(row.power_text);
    if (!out.length && p.minutes) out.push(p.minutes + ' min');
    return out.join(' · ');
  }

  function doneChip(set) {
    var reps = set.done_reps, kg = set.done_kg, t = set.done_time_s;
    if (reps == null && kg == null && t == null) return null;
    var parts = [];
    if (reps != null) parts.push(String(reps));
    if (kg != null) parts.push((parts.length ? '× ' : '') + kg + ' kg');
    if (t != null) parts.push(t + ' s');
    return parts.join(' ');
  }

  /** Rows of one section. ``pv`` is the backend preview of that section (#2333): the sets × reps @ RPE text and
   *  the last-time hint come from session_cards.strength_rows, never computed here. Done sets keep their style. */
  function cardRows(sec, letter, pv, si, hlRow) {
    var prows = (pv && pv.rows) || [];
    return (sec.exercises || []).map(function (ex, ei) {
      var done = (ex.sets || []).map(doneChip).filter(Boolean);
      var pr = prows.filter(function (r) { return r.name === ex.name; })[0] || prows[ei] || null;
      var sets = done.length ? [{ text: done.join(' · '), cls: 'ok' }] : (pr && pr.text ? [{ text: pr.text, cls: '' }] : null);
      return {
        label: (letter || '') + (ei + 1),
        name: ex.name || '',
        last: pr && pr.last ? pr.last : '',
        done: done.length > 0,
        hl: !!(hlRow && hlRow.si === si && hlRow.ei === ei),
        ei: ei,
        sets: sets,
      };
    });
  }

  function previewSections(st) {
    var pv = st.preview && st.preview.sections;
    return Array.isArray(pv) ? pv : [];
  }
  function totalHtml(st) {
    var t = st.preview && st.preview.total;
    var m = st.est && st.est.method ? st.est.method : 'Time × RPE factor, plus per-exercise weight where set in admin.';
    return t ? '<div class="se-total" title="' + esc(m) + '"><b>Total</b><span>' + esc(t) + '</span></div>' : '';
  }

  /** Right column: one card per section, exercise names only. The last valid cards stay while the text is broken. */
  function renderBlocks(st) {
    var obj = st.lastValid ? ensureBlocks(st.lastValid) : null;
    if (!obj) return '';
    var V = global.SessionDrawerView;
    var letter = 0;
    return obj.sections.map(function (sec, si) {
      var b = isRun(sec) ? [runChip(st, sec, si).toUpperCase(), RUN_BADGE[runKind(sec)]] : (BADGE[sec.type] || BADGE.straight);
      var ch = LETTERED[sec.type] ? String.fromCharCode(65 + (letter++ % 26)) : '';
      var pv = previewSections(st)[si] || null;
      var run = isRun(sec);
      // run sections: chip, minutes, pace and power from the backend, no repeated name (#2333)
      var sub = run ? (pv ? [pv.minutes, pv.pace, pv.power].filter(Boolean).join(' · ') || runSub(st, sec, si) : runSub(st, sec, si)) : (metaText(sec) || (pv && pv.minutes) || '');
      var card = {
        badge: b[0], badgeStyle: b[1], name: run ? '' : (sec.name || b[0].charAt(0) + b[0].slice(1).toLowerCase()),
        sub: sub, rows: cardRows(sec, ch, pv, si, st.hlRow),
      };
      var inner = V && V.sectionCard ? V.sectionCard(card) : '<div class="sd-sec"><b>' + esc(card.name) + '</b></div>';
      var err = errorFor(st, si);
      var cls = 'se-card' + (err ? ' is-err' : '') + (st.hlIdx === si ? ' is-hl' : '');
      return '<div class="' + cls + '" data-si="' + si + '" role="button" tabindex="0" aria-label="Jump to ' + esc(card.name) + ' in the JSON">' +
        inner + (err ? '<div class="se-err">Line ' + err.line + ' · ' + esc(err.message) + '</div>' : '') + '</div>';
    }).join('') + totalHtml(st);
  }

  // ── DOM plumbing ────────────────────────────────────────────────────────────
  function els() {
    return {
      backdrop: document.getElementById('v2-session-editor-backdrop'),
      drawer: document.getElementById('v2-session-editor'),
      body: document.getElementById('v2-session-editor-body'),
      closeBtn: document.getElementById('v2-session-editor-close'),
    };
  }
  function $(sel) { var e = els(); return e.body ? e.body.querySelector(sel) : null; }

  function showDrawer() {
    var e = els();
    if (e.backdrop) { e.backdrop.hidden = false; e.backdrop.classList.add('is-open'); }
    if (e.drawer) {
      e.drawer.hidden = false;
      e.drawer.classList.add('is-open');
      e.drawer.classList.add('se-drawer');
      // z-index comes from the shared scale (--z-sheet); geometry lives in session-editor.css
    }
    if (e.closeBtn) e.closeBtn.style.display = 'none'; // the header carries its own ✕
    if (e.backdrop) e.backdrop.onclick = requestClose;
    if (global.A11y && e.drawer) global.A11y.open(e.drawer, { trigger: prevFocus, onClose: requestClose, canClose: canEsc });
  }

  /** #2135 / #2349: unsaved edits => one centred dialog above the sheet; no edits => close at once. */
  function isDirty() {
    return !!(S && S.orig && (S.text !== S.orig.text || (S.name || '') !== S.orig.name || (S.day || '') !== S.orig.day));
  }
  var DLG = null; // { el, prev, done }
  /** Centred dialog over a dimmed scrim. The sheet behind is inert (no clicks, focus or scroll). Escape = the safe choice. */
  function dialog(opts, onYes) {
    if (DLG) return;
    var e = els(), host = document.body;
    var el = document.createElement('div');
    el.className = 'se-dlg-scrim';
    el.innerHTML = '<div class="se-dlg" role="alertdialog" aria-modal="true" aria-labelledby="se-dlg-t" aria-describedby="se-dlg-d">' +
      '<h3 id="se-dlg-t">' + esc(opts.title) + '</h3><p id="se-dlg-d">' + esc(opts.body || '') + '</p>' +
      (opts.input != null ? '<input class="se-in se-dlg-in" id="se-dlg-in" aria-label="' + esc(opts.title) + '" value="' + esc(opts.input) + '">' : '') +
      '<div class="se-dlg-act"><button type="button" class="rv-btn ' + (opts.danger === false ? 'rv-btn--secondary' : 'rv-btn--danger') + ' rv-btn--sm" data-dlg="yes">' + esc(opts.yes) + '</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-dlg="no">' + esc(opts.no) + '</button></div></div>';
    DLG = { el: el, prev: document.activeElement };
    host.appendChild(el);
    document.body.classList.add('se-dlg-open');
    if (e.drawer) { e.drawer.setAttribute('inert', ''); e.drawer.classList.add('se-dim'); }
    var yes = el.querySelector('[data-dlg="yes"]'), no = el.querySelector('[data-dlg="no"]'), inp = el.querySelector('#se-dlg-in');
    function shut(ok) {
      var d = DLG; if (!d) return;
      var val = inp ? inp.value.trim() : null;
      DLG = null;
      if (global.A11y) global.A11y.close(el);
      el.remove();
      document.body.classList.remove('se-dlg-open');
      if (e.drawer) { e.drawer.removeAttribute('inert'); e.drawer.classList.remove('se-dim'); }
      if (ok) { if (onYes) onYes(val); }
      else if (d.prev && d.prev.focus && document.contains(d.prev)) { try { d.prev.focus(); } catch (err) { /* ignore */ } }
    }
    yes.onclick = function () { shut(true); };
    no.onclick = function () { shut(false); };
    el.onclick = function (ev) { if (ev.target === el) shut(false); };
    el.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter' && inp && document.activeElement === inp) { ev.preventDefault(); shut(true); }
    });
    if (global.A11y) global.A11y.open(el, { trigger: DLG.prev, onClose: function () { shut(false); }, initialFocus: inp || no });
    else (inp || no).focus();
  }
  function requestClose() {
    if (DLG) return;
    if (!isDirty()) { close(); return; }
    var nm = (S && (S.name || (S.ctx && S.ctx.name))) || 'this session';
    dialog({ title: 'Discard your changes?', body: 'Your edits to ' + nm + ' are not saved yet.', yes: 'Discard', no: 'Keep editing' }, function () { close(); });
  }

  function close() {
    var e = els();
    if (e.drawer) { e.drawer.classList.remove('is-open'); e.drawer.hidden = true; }
    if (e.backdrop) { e.backdrop.classList.remove('is-open'); e.backdrop.hidden = true; }
    if (DLG) { if (global.A11y) global.A11y.close(DLG.el); DLG.el.remove(); DLG = null; }
    if (global.A11y && e.drawer) global.A11y.close(e.drawer);
    document.body.classList.remove('se-dlg-open');
    if (e.drawer) { e.drawer.removeAttribute('inert'); e.drawer.classList.remove('se-dim'); }
    var prev = prevFocus;
    S = null;
    prevFocus = null;
    if (prev && prev.focus) { try { prev.focus(); } catch (err) { /* ignore */ } }
  }

  /* The dialog owns the keyboard while it is open; an open menu closes first. */
  function canEsc() {
    var m = $('.se-menu');
    if (m && !m.hidden) { m.hidden = true; return false; }
    return !DLG;
  }

  function toast(msg) {
    if (global.RevampUI && global.RevampUI.showToast) global.RevampUI.showToast(msg);
  }

  function fetchJson(url, opts) {
    var o = Object.assign({ credentials: 'include' }, opts || {});
    if (o.body && typeof o.body !== 'string') {
      o.body = JSON.stringify(o.body);
      o.headers = Object.assign({ 'Content-Type': 'application/json' }, o.headers || {});
    }
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    return f(url, o);
  }

  // ── date / chips ───────────────────────────────────────────────────────────
  function fmtDay(iso) {
    var p = String(iso || '').split('-');
    if (p.length !== 3) return iso || '';
    var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var wd = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
    return wd + ' ' + parseInt(p[2], 10) + ' ' + months[+p[1] - 1];
  }
  function weekDays(weekStart) {
    var out = [], p = String(weekStart || '').split('-');
    if (p.length !== 3) return out;
    var t = Date.UTC(+p[0], +p[1] - 1, +p[2]);
    for (var i = 0; i < 7; i++) {
      var iso = new Date(t + i * 86400000).toISOString().slice(0, 10);
      out.push({ iso: iso, label: fmtDay(iso) });
    }
    return out;
  }

  function estimateText(st) {
    if (!st.est) return '~— min · ~— TSS';
    return '~' + Math.round(st.est.minutes || 0) + ' min · ~' + Math.round(st.est.tss || 0) + ' TSS';
  }

  function fmtRange(ws) {
    var p = String(ws || '').split('-');
    if (p.length !== 3) return '';
    var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var a = Date.UTC(+p[0], +p[1] - 1, +p[2]), b = new Date(a + 6 * 86400000);
    var m = months[b.getUTCMonth()], ma = months[+p[1] - 1];
    return parseInt(p[2], 10) + (ma !== m ? ' ' + ma : '') + '-' + b.getUTCDate() + ' ' + m;
  }

  /** Estimate block: one row per section, total, method, week effect. Greyed when the JSON is invalid. */
  function estimateBlockHtml(st) {
    var est = st.est;
    if (!est || !est.sections) return '';
    var stale = !!(st.syntax || st.schema);
    var week = '';
    var t = st.ctx && st.ctx.tiles;
    if (t && t.week_planned != null) {
      var before = Math.round(t.week_planned);
      var base = t.week_planned - (st.ctx.session_id && t.session_tss != null ? t.session_tss : 0);
      var after = Math.round(base + (est.tss || 0));
      var lo = Math.min(before, after), hi = Math.max(before, after);
      var tgt = t.week_target != null ? Math.round(t.week_target) : null;
      var over = tgt != null && hi > tgt;
      week = '<div class="se-estweek' + (over ? ' is-over' : '') + '">Week ' + esc(fmtRange(st.ctx.week_start)) + ' · ' +
        (lo === hi ? lo : lo + ' to ' + hi) + ' TSS' + (tgt != null ? ' of ' + tgt + ' target' : '') + '</div>';
    }
    return week; // the total is shown once, in the preview; its method text is that line's tooltip (#2349)
  }

  function warnings(st) {
    var rules = (st.ctx && st.ctx.rules && st.ctx.rules.results) || [];
    return rules.filter(function (r) { return r.level === 'block' || r.level === 'warn'; });
  }

  // ── render ─────────────────────────────────────────────────────────────────
  function gutterHtml(text) {
    var n = text.split('\n').length, out = [];
    for (var i = 1; i <= n; i++) out.push(i);
    return out.join('\n');
  }

  function statusHtml(st) {
    if (st.syntax) return '<span class="se-bad">✕ Line ' + st.syntax.line + ' · ' + esc(st.syntax.message) + ' · Save is off until this is fixed</span>';
    if (st.schema) {
      var e0 = st.schema[0];
      return '<span class="se-bad">✕ Line ' + (e0.line || 1) + ' · ' + esc(e0.message) + ' · Save is off until this is fixed</span>';
    }
    return ''; // a valid session shows nothing (#2349)
  }

  /** #2343 a failed save stays until the next edit or save (refresh() no longer wipes it). */
  function saveErrorHtml(st) {
    return st.saveError ? '<div class="ds-alert ds-alert--red se-save-err" role="alert">' + esc(st.saveError) + '</div>' : '';
  }

  function daySelect(st) {
    var days = weekDays(st.ctx.week_start || st.ctx.planned_date);
    var cur = st.day;
    if (cur && !days.some(function (d) { return d.iso === cur; })) days.unshift({ iso: cur, label: fmtDay(cur) });
    var opts = '<option value="">Pick a day</option>' + days.map(function (d) {
      return '<option value="' + esc(d.iso) + '"' + (d.iso === cur ? ' selected' : '') + '>' + esc(d.label) + '</option>';
    }).join('');
    var w = warnings(st);
    var dot = w.length ? '<span class="se-dot" title="' + esc(w.map(function (r) { return r.message || r.rule_id; }).join(' · ')) + '"></span>' : '';
    return '<span class="se-chipsel">' + dot + '<span class="se-chiplbl" id="se-day-lbl">' + esc(cur ? fmtDay(cur) : 'Pick a day') + ' ▾</span>' +
      '<select id="v2-se-day" aria-label="Day">' + opts + '</select></span>';
  }

  function rpeSelect(st) {
    var cur = st.lastValid && st.lastValid.target_rpe != null ? st.lastValid.target_rpe : '';
    var opts = '<option value="">RPE</option>';
    for (var r = 1; r <= 10; r++) opts += '<option value="' + r + '"' + (Number(cur) === r ? ' selected' : '') + '>RPE ' + r + '</option>';
    return '<span class="se-chipsel"><span class="se-chiplbl" id="se-rpe-lbl">' + (cur !== '' ? 'RPE ' + esc(cur) : 'RPE') + ' ▾</span>' +
      '<select id="v2-se-rpe" aria-label="RPE">' + opts + '</select></span>';
  }

  /** #2333 The type pill: same size as day / RPE / estimate. The list comes from the backend owner. */
  function typeKeyOf(st) { return (st.preview && st.preview.type_key) || st.typeKey || ''; }
  function typeSelect(st) {
    var groups = st.types || [], cur = typeKeyOf(st);
    var lbl = (st.preview && st.preview.label) || '';
    groups.forEach(function (g) { g.types.forEach(function (t) { if (t.key === cur) lbl = t.label; }); });
    var opts = (cur ? '' : '<option value="" selected>Type</option>') + groups.map(function (g) {
      return '<optgroup label="' + esc(g.group) + '">' + g.types.map(function (t) {
        return '<option value="' + esc(t.key) + '"' + (t.key === cur ? ' selected' : '') + '>' + esc(g.group + ' · ' + t.label) + '</option>';
      }).join('') + '</optgroup>';
    }).join('');
    return '<span class="se-chipsel se-typepill"><span class="se-chiplbl" id="se-type-lbl">' + esc(lbl || 'Type') + ' ▾</span>' +
      '<select id="v2-se-type" aria-label="Session type">' + opts + '</select></span>';
  }
  function noticeHtml(st) {
    if (!st.notice) return '';
    return '<div class="se-notice" role="status"><span>' + esc(st.notice) + '</span>' +
      (st.undo ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-undo-type">Undo</button>' : '') + '</div>';
  }

  function runSelect(attr, si, opts, cur) {
    return '<select class="se-in" ' + attr + '="' + si + '">' + opts.map(function (o) {
      return '<option value="' + o[0] + '"' + (o[0] === cur ? ' selected' : '') + '>' + o[1] + '</option>';
    }).join('') + '</select>';
  }

  /** Run section form (#2322): only what the athlete decides; pace / power / km show read-only below. */
  function runFormHtml(st, sec, si) {
    var p = sec.params || {}, kind = runKind(sec), reps = kind === 'reps';
    var row = derivedRow(st, si) || {};
    // One chosen value is stored; the other is worked out by the backend and shown as AUTO (#2348).
    var PAIR = { minutes: 'distance_km', distance_km: 'minutes', work_s: 'work_m', work_m: 'work_s' };
    var AUTO_KEY = { minutes: 'minutes', distance_km: 'km', work_s: 'work_s', work_m: 'work_m' };
    function num(key, label) {
      var typed = p[key] != null && p[key] !== '', other = PAIR[key];
      if (!other) {
        return '<label class="se-f">' + label + '<input class="se-in" type="number" min="0" step="any" data-f-param="' + si + ':' + key + '" value="' + (typed ? esc(p[key]) : '') + '"></label>';
      }
      var auto = !typed && row[AUTO_KEY[key]] != null;
      var val = typed ? p[key] : (auto ? row[AUTO_KEY[key]] : '');
      var otherAuto = row[AUTO_KEY[other]];
      return '<label class="se-f' + (auto ? ' se-auto' : '') + '">' + label + (auto ? ' <span class="se-autotag">AUTO</span>' : '') +
        '<input class="se-in' + (auto ? ' se-in-auto' : '') + '" type="number" min="0" step="any" data-f-param="' + si + ':' + key + '"' +
        (typed && otherAuto != null ? ' data-handover="' + esc(otherAuto) + '"' : '') + ' value="' + esc(val) + '"></label>';
    }
    var kindSel = runSelect('data-f-kind', si, Object.keys(RUN_KIND_LABEL).map(function (k) { return [k, RUN_KIND_LABEL[k]]; }), kind);
    var facts = [row.pace_text, row.power_text, row.km != null ? row.km + ' km' : null].filter(Boolean);
    // no Name field: the name follows kind and zone; a name set earlier or in JSON is kept and shown
    var kept = sec.name && !isAutoRunName(sec.name) ? '<span class="se-nm" data-kept-name="' + si + '">' + esc(sec.name) + '</span>' : '';
    var fields = '<label class="se-f">Section' + kindSel + '</label>' +
      '<label class="se-f">Zone' + runSelect('data-f-zone', si, RUN_ZONES, sec.zone || 'easy') + '</label>' +
      (reps
        ? num('rounds', 'Reps') + num('work_s', 'Work (s)') + num('work_m', 'Work (m)') + num('rest_s', 'Recovery (s)') +
          '<label class="se-f">Recovery kind' + runSelect('data-f-recovery', si, RECOVERY_KINDS, sec.recovery_kind || 'jog') + '</label>'
        : num('minutes', 'Minutes') + num('distance_km', 'Km'));
    return '<div class="se-formsec se-runsec" data-fsi="' + si + '">' +
      '<div class="se-rowline">' + handleHtml(si, RUN_KIND_LABEL[kind]) + '<div class="se-formhead">' + fields + '</div>' + removeHtml(si, RUN_KIND_LABEL[kind]) + '</div>' +
      '<div class="se-derived" data-derived="' + si + '"><span class="se-chip">' + esc(runChip(st, sec, si)) + '</span>' + kept +
      (facts.length ? esc(facts.join(' · ')) : '<span class="se-note">Pace and power show once your thresholds are set.</span>') +
      (row.pace_note ? '<span class="se-note se-pacenote" data-pace-note="' + si + '">' + esc(row.pace_note) + '</span>' : '') + '</div></div>';
  }

  function handleHtml(si, label) {
    return '<button type="button" class="se-grip" data-drag="' + si + '" aria-label="Move ' + esc(label || 'section') + '. Press up or down arrow to reorder." title="Drag to reorder">⠿</button>';
  }
  function removeHtml(si, label) {
    return '<button type="button" class="rv-btn rv-btn--icon" data-f-rmsec="' + si + '" aria-label="Remove ' + esc(label || 'section') + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button>';
  }

  function formHtml(st) {
    var obj = st.lastValid ? ensureBlocks(st.lastValid) : null;
    if (!obj) return '<p class="se-note">Fix the JSON to use the form.</p>';
    return obj.sections.map(function (sec, si) {
      if (isRun(sec)) return runFormHtml(st, sec, si);
      var p = sec.params || {};
      function num(key, label, attr) {
        return '<label class="se-f">' + label + '<input class="se-in" type="number" min="0" ' + (attr || '') + ' data-f-param="' + si + ':' + key + '" value="' + (p[key] != null ? esc(p[key]) : '') + '"></label>';
      }
      var typeSel = '<select class="se-in" data-f-type="' + si + '">' + TYPES.map(function (t) { return '<option value="' + t + '"' + (t === sec.type ? ' selected' : '') + '>' + (BADGE[t][0]) + '</option>'; }).join('') + '</select>';
      var exs = (sec.exercises || []).map(function (x, xi) {
        var s0 = (x.sets || [])[0] || {};
        return '<div class="se-exrow"><input class="se-in" data-f-ex="' + si + ':' + xi + '" value="' + esc(x.name || '') + '" aria-label="Exercise name">' +
          '<label class="se-f se-f-n">Sets<input class="se-in" type="number" min="1" data-f-sets="' + si + ':' + xi + '" value="' + (x.sets || []).length + '"></label>' +
          (s0.time_s != null ? '' : '<label class="se-f se-f-n">Reps<input class="se-in" type="number" min="0" data-f-reps="' + si + ':' + xi + '" value="' + (s0.reps != null ? esc(s0.reps) : '') + '"></label>') +
          '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-f-rm="' + si + ':' + xi + '">Remove</button></div>';
      }).join('');
      var lbl = sec.name || (BADGE[sec.type] || BADGE.straight)[0];
      return '<div class="se-formsec" data-fsi="' + si + '"><div class="se-rowline">' + handleHtml(si, lbl) + '<div class="se-formhead">' +
        '<label class="se-f">Name<input class="se-in" data-f-name="' + si + '" value="' + esc(sec.name || '') + '"></label>' +
        '<label class="se-f">Type' + typeSel + '</label>' +
        num('rounds', 'Rounds', 'data-int-reps="' + si + '"') + num('minutes', 'Minutes') + num('work_s', 'Work s') + num('rest_s', 'Rest s') + '</div>' + removeHtml(si, lbl) + '</div>' +
        exs + (isRunSession(st) ? '' : '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-f-add="' + si + '">+ Exercise</button>') + '</div>';
    }).join('');
  }

  function moreMenu(st) {
    var phone = st.sessionId && st.mode === SESSION_EDITOR_MODE_PLANNED;
    return '<div class="se-menu" id="se-more-menu" role="menu" hidden>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="duplicate">Duplicate</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="template"' + (flatExercises().length ? '' : ' disabled aria-disabled="true"') + '>Save as template</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="phone"' + (phone ? '' : ' disabled aria-disabled="true" title="Save the session first"') + '>Preview as the phone runs it</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="schema">JSON schema</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="format">Format</button>' +
      '<button type="button" class="rv-btn rv-btn--danger rv-btn--sm is-danger" role="menuitem" data-more="delete">Delete</button></div>';
  }

  function sectionMenuHtml(st) {
    var run = isRunSession(st);
    return snippetsFor(st).map(function (x) {
      return '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-snip="' + x.key + '">' + esc(x.label) + (run ? '<small>' + esc(x.hint) + '</small>' : '') + '</button>';
    }).join('');
  }

  function render() {
    var e = els();
    if (!e.body || !S) return;
    var st = S;
    if (st.picking) { renderPicking(st, e); return; }
    e.body.innerHTML =
      '<div class="se" data-mode="' + st.mode + '">' +
      '<header class="se-head"><input class="se-name" id="v2-se-name" aria-label="Session name" value="' + esc(st.name || '') + '" placeholder="Name this session">' +
      '<span class="se-head-r"><span class="se-pop"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-more" aria-haspopup="menu" aria-expanded="false">⋯ More</button>' + moreMenu(st) + '</span>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="v2-se-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span></header>' +
      '<div class="se-cols">' +
      '<span class="se-chips">' + daySelect(st) + typeSelect(st) + rpeSelect(st) + '<span class="se-est" id="se-est">' + esc(estimateText(st)) + '</span></span>' +
      '<div class="se-left"><div class="se-bar"><span class="se-seg" role="tablist">' +
      '<button type="button" role="tab" data-tab="json" class="' + (st.tab === 'json' ? 'on' : '') + '" aria-selected="' + (st.tab === 'json') + '">JSON</button>' +
      '<button type="button" role="tab" data-tab="form" class="' + (st.tab === 'form' ? 'on' : '') + '" aria-selected="' + (st.tab === 'form') + '">Form</button></span>' +
      '<span class="se-bar-r"><span class="se-pop"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-add-sec" aria-haspopup="menu">+ Section ▾</button>' +
      '<div class="se-menu" id="se-sec-menu" role="menu" hidden>' + sectionMenuHtml(st) + '</div></span>' +
      '<span class="se-pop"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-add-ex"' + (isRunSession(st) ? ' hidden' : '') + '>+ Exercise</button>' +
      '</span></span></div>' +
      '<div class="se-menu se-lib se-picker" id="se-picker" role="dialog" aria-label="Exercise picker" hidden><input class="se-in" id="se-pk-q" placeholder="Search exercises" aria-label="Search exercises" role="combobox" aria-expanded="true" aria-controls="se-pk-list" autocomplete="off"><div id="se-pk-list" role="listbox"></div></div>' +
      '<div class="se-json" id="se-json-wrap"' + (st.tab === 'json' ? '' : ' hidden') + '><div class="se-hl" id="se-hl" hidden></div><pre class="se-gutter" id="se-gutter" aria-hidden="true">' + gutterHtml(st.text) + '</pre>' +
      '<textarea id="v2-se-json" class="se-ta" spellcheck="false" aria-label="Session JSON">' + esc(st.text) + '</textarea></div>' +
      '<div class="se-form" id="se-form"' + (st.tab === 'form' ? '' : ' hidden') + '>' + (st.tab === 'form' ? formHtml(st) : '') + '</div>' +
      '<div class="se-live" id="se-live" role="status" aria-live="polite"></div></div>' +
      '<div class="se-right"><div id="se-notice">' + noticeHtml(st) + '</div><span class="sd-lbl">Preview · tap a row to edit it</span><div id="se-cards" class="se-cards">' + renderBlocks(st) + '</div>' +
      '<div class="se-estblock' + ((st.syntax || st.schema) ? ' is-stale' : '') + '" id="se-estblock">' + estimateBlockHtml(st) + '</div>' +
      '<div class="se-status" id="se-status" role="status">' + statusHtml(st) + saveErrorHtml(st) + '</div>' +
      '</div></div>' +
      '<footer class="se-foot"><span class="se-foot-r"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v2-se-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" id="v2-se-save"' + (canSave(st) ? '' : ' disabled') + '>Save</button></span></footer></div>';
    wire();
  }

  /** #2413 A new session has no kind: one question and the types in their groups. Save is off until one is picked. */
  function renderPicking(st, e) {
    var groups = st.types || [];
    var body = groups.length ? groups.map(function (g) {
      return '<div class="se-pick-grp"><span class="sd-lbl">' + esc(g.group) + '</span><span class="se-pick-row">' + g.types.map(function (t) {
        return '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-pick="' + esc(t.key) + '">' + esc(t.label) + '</button>';
      }).join('') + '</span></div>';
    }).join('') : '<p class="se-loading" role="status">Loading types</p>';
    e.body.innerHTML = '<div class="se" data-mode="' + st.mode + '" data-picking="1">' +
      '<header class="se-head"><h2 class="se-pick-q" id="se-pick-q">What do you want to plan?</h2><span class="se-head-r">' +
      '<span class="se-chips">' + daySelect(st) + typeSelect(st) + '</span>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="v2-se-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span></header>' +
      '<div class="se-pick" id="se-pick">' + body + '</div>' +
      '<footer class="se-foot"><span class="se-pick-hint" id="se-pick-hint">Pick a type first</span><span class="se-foot-r"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v2-se-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" id="v2-se-save" disabled>Save</button></span></footer></div>';
    $('#v2-se-close').onclick = requestClose;
    $('#v2-se-cancel').onclick = requestClose;
    var day = $('#v2-se-day');
    if (day) day.onchange = function () { st.day = day.value; var l = $('#se-day-lbl'); if (l) l.textContent = (day.value ? fmtDay(day.value) : 'Pick a day') + ' ▾'; };
    var tsel = $('#v2-se-type');
    if (tsel) tsel.onchange = function () { if (tsel.value) pickType(tsel.value); };
    var btns = e.body.querySelectorAll('[data-pick]');
    for (var i = 0; i < btns.length; i++) btns[i].onclick = function () { pickType(this.getAttribute('data-pick')); };
    if (btns.length) btns[0].focus();
  }
  function pickType(key) {
    var st = S;
    if (!st || !st.picking) return;
    fetchJson('/api/sessions/change-type', { method: 'POST', body: { session: { kind: null, sections: [] }, new_type: key, name: null } })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
      .then(function (res) {
        if (S !== st || !st.picking) return;
        if (!res.ok) { toast('Could not start that session. Try again.'); return; }
        var b = res.body, obj = ensureBlocks(clone(b.session_v2)), text = fmt(obj);
        st.picking = false; st.name = b.name || ''; st.typeKey = b.type_key; st.chosenType = key;
        st.text = text; st.lastValid = obj; st.syntax = null; st.schema = null;
        st.est = null; st.derived = null;
        st.orig = { text: '', name: '', day: st.day || '' }; // picking a type is already a change to keep or discard
        render();
        scheduleValidate(true);
        if (st.onlyType) { // the limit was for the first pick only: any type can follow
          st.onlyType = null;
          fetchJson('/api/sessions/types').then(function (r) { return r.ok ? r.json() : null; }).then(function (t) {
            if (!t || S !== st || st.picking) return;
            st.types = t.groups; var sel = $('#v2-se-type'); if (sel) { sel.parentNode.outerHTML = typeSelect(st); wireType(); }
          }).catch(function () { /* the pill keeps the short list */ });
        }
        if (b.focus_exercise) { var ax = $('#se-add-ex'); if (ax && !ax.hidden) ax.focus(); }
      }).catch(function () { toast('Could not start that session. Try again.'); });
  }

  /** Selector that finds the same Form control again after the form is redrawn. */
  function formKey(el) {
    for (var i = 0; i < el.attributes.length; i++) {
      var a = el.attributes[i];
      if (/^data-(f-|drag)/.test(a.name)) return '[' + a.name + '="' + a.value + '"]';
    }
    return null;
  }

  /** Redraw only what depends on the JSON (keeps the cursor in the textarea). */
  function refresh() {
    var st = S;
    if (!st) return;
    var cards = $('#se-cards'); if (cards) cards.innerHTML = renderBlocks(st);
    var nt = $('#se-notice'); if (nt) { nt.innerHTML = noticeHtml(st); var ub = $('#se-undo-type'); if (ub) ub.onclick = undoType; }
    var tl = $('#se-type-lbl');
    if (tl && st.types) {
      var tk = typeKeyOf(st), tsel = $('#v2-se-type');
      st.types.forEach(function (g) { g.types.forEach(function (t) { if (t.key === tk) { tl.textContent = t.label + ' ▾'; if (tsel) tsel.value = tk; } }); });
    }
    var stat = $('#se-status'); if (stat) stat.innerHTML = statusHtml(st) + saveErrorHtml(st);
    var save = $('#v2-se-save'); if (save) save.disabled = !!st.saving || !canSave(st);
    var sm = $('#se-sec-menu'); if (sm) { var key = isRunSession(st) ? 'run' : 'strength'; if (sm.getAttribute('data-for') !== key) { sm.innerHTML = sectionMenuHtml(st); sm.setAttribute('data-for', key); } }
    var ax = $('#se-add-ex'); if (ax) ax.hidden = isRunSession(st);
    var est = $('#se-est'); if (est) est.textContent = estimateText(st);
    var eb = $('#se-estblock');
    if (eb) { eb.innerHTML = estimateBlockHtml(st); eb.classList.toggle('is-stale', !!(st.syntax || st.schema)); }
    var g = $('#se-gutter'); if (g) g.textContent = gutterHtml(st.text);
    var rpe = $('#v2-se-rpe');
    if (rpe && st.lastValid) {
      rpe.value = st.lastValid.target_rpe != null ? String(st.lastValid.target_rpe) : '';
      var l = $('#se-rpe-lbl'); if (l) l.textContent = (rpe.value ? 'RPE ' + rpe.value : 'RPE') + ' ▾';
    }
    if (st.tab === 'form') {
      var f = $('#se-form');
      // never rebuild the form under a text field being typed in; the preview beside it already updated
      var ae = document.activeElement, typing = f && ae && f.contains(ae) && ae !== f && ae.tagName === 'INPUT';
      if (f && (st.rebuild || !typing)) {
        var keep = f.contains(ae) && ae.attributes ? formKey(ae) : null;
        f.innerHTML = formHtml(st);
        st.rebuild = false;
        if (keep) { var again = f.querySelector(keep); if (again) again.focus(); }
      }
    }
  }

  // ── validation (server is the source of truth for the schema) ───────────────
  var vTimer = null, vSeq = 0;
  function scheduleValidate(immediate) {
    clearTimeout(vTimer);
    var st = S;
    if (!st || st.syntax) return;
    var run = function () {
      var seq = ++vSeq, text = st.text;
      fetchJson('/api/sessions/validate', { method: 'POST', body: { text: text } })
        .then(function (r) { return r.json(); })
        .then(function (res) {
          if (!S || seq !== vSeq || S.text !== text) return;
          setSchemaErrors(S, res.ok ? null : res.errors);
          if (res.ok) { S.derived = res.derived || null; S.preview = res.preview || null; }
          S.est = res.ok ? { minutes: res.duration_minutes, tss: res.tss, sections: res.sections || [], method: res.method } : S.est;
          refresh();
          if (res.ok && !S.addedOnly) scheduleRules(S);
          S.addedOnly = false;
        })
        .catch(function () { /* offline: keep the last verdict; save re-validates server side */ });
    };
    if (immediate) run(); else vTimer = setTimeout(run, 250);
  }

  // ── rule evaluation: once on open (background), then 400 ms after valid changes ──
  var rTimer = null, rSeq = 0;
  function rulePayload(st, exercises) {
    var c = st.ctx || {};
    if (!c.planned_date) return null;
    var structure = { exercises: exercises };
    if (st.est && st.est.tss != null) structure.target_tss = st.est.tss;
    return { action: c.session_id ? 'edit' : 'create', session_id: c.session_id || null, planned_date: c.planned_date,
      session_type: c.session_type || 'strength', structure: structure, source: c.plan_source || 'support',
      estimated_tss: st.est && st.est.tss != null ? st.est.tss : null };
  }
  function runRules(st, exercises, added) {
    var body = rulePayload(st, exercises);
    if (!body) return;
    var seq = ++rSeq;
    fetchJson('/api/plan/rule-evaluate', { method: 'POST', body: body })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (res) {
        if (!res || S !== st || seq !== rSeq) return;
        var keep = added ? (((st.ctx.rules && st.ctx.rules.results) || [])) : [];
        st.ctx.rules = { level: res.level, results: added ? keep.concat(res.results || []) : (res.results || []) };
      }).catch(function () { /* hints are optional */ });
  }
  function scheduleRules(st) {
    clearTimeout(rTimer);
    if (!st || st.syntax || st.schema) return;
    rTimer = setTimeout(function () {
      if (S !== st || st.syntax || st.schema) return;
      runRules(st, flatExercises(), false);
    }, 400);
  }

  function setText(text, opts) {
    var st = S;
    if (!opts || !opts.keepError) st.saveError = null; // the next edit clears a failed save's message
    applyText(st, text);
    if (!st.syntax) st.schema = null; // a stale verdict must not block a text that parses; re-checked below
    st.hlIdx = null;
    refresh();
    if (!st.syntax) scheduleValidate(opts && opts.immediate);
  }

  function mutate(fn, opts) {
    var st = S;
    if (st && opts && opts.rebuild) st.rebuild = true;
    if (!st || st.syntax || !st.lastValid) { toast('Fix the JSON first'); return false; }
    var obj = ensureBlocks(clone(st.lastValid));
    var secsBefore = JSON.stringify(obj.sections);
    st.chosenType = null;
    fn(obj);
    // #2343 a stored target_tss wins over the sections; once they change the backend estimates from them
    if (obj.kind === 'run' && JSON.stringify(obj.sections) !== secsBefore) delete obj.target_tss;
    var ta = $('#v2-se-json');
    var text = fmt(obj);
    if (ta) ta.value = text;
    setText(text, { immediate: true });
    return true;
  }

  // ── cursor helpers ──────────────────────────────────────────────────────────
  function cursorLine() {
    var ta = $('#v2-se-json');
    if (!ta || S.tab !== 'json') return null;
    return ta.value.slice(0, ta.selectionStart || 0).split('\n').length;
  }
  function sectionAtCursor() {
    var line = cursorLine();
    var ranges = sectionLines(S.text);
    if (line == null) return S.tab === 'form' && S.selSi != null && S.selSi < ranges.length ? S.selSi : ranges.length - 1;
    var i = ranges.findIndex(function (r) { return line >= r.start && line <= r.end; });
    return i >= 0 ? i : sectionAtLine(ranges, line);
  }

  function jumpTo(si) {
    var st = S, ta = $('#v2-se-json');
    var ranges = sectionLines(st.text);
    var r = ranges[si];
    if (!r || !ta) return;
    st.selSi = si;
    if (st.tab === 'form') { // #2349 never changes the tab: scroll to the section in the Form and focus its first field
      var fs = $('#se-form [data-fsi="' + si + '"]');
      if (fs) {
        if (fs.scrollIntoView) fs.scrollIntoView({ block: 'nearest' });
        var f1 = fs.querySelector('select, input'); if (f1) f1.focus();
      }
      st.hlIdx = si;
      var cs = $('#se-cards'); if (cs) cs.innerHTML = renderBlocks(st);
      return;
    }
    var lines = ta.value.split('\n'), off = 0;
    for (var i = 0; i < r.start - 1; i++) off += lines[i].length + 1;
    var lh = parseFloat(global.getComputedStyle(ta).lineHeight) || 20;
    ta.scrollTop = Math.max(0, (r.start - 2) * lh);
    ta.focus();
    ta.setSelectionRange(off, off);
    var hl = $('#se-hl');
    if (hl) {
      hl.style.top = ((r.start - 1) * lh + 12 - ta.scrollTop) + 'px';
      hl.style.height = ((r.end - r.start + 1) * lh) + 'px';
      hl.hidden = false;
    }
    st.hlIdx = si;
    var cards = $('#se-cards'); if (cards) cards.innerHTML = renderBlocks(st);
  }

  var TAB_KEY = 'perf-coach:editor-tab:';
  var meId = null;
  function savedTab() {
    try { return meId ? global.localStorage.getItem(TAB_KEY + meId) : null; } catch (err) { return null; }
  }
  function rememberTab(tab) {
    try { if (meId) global.localStorage.setItem(TAB_KEY + meId, tab); } catch (err) { /* private mode */ }
  }
  function switchTab(tab, remember) {
    S.tab = tab;
    if (remember) S.tabTouched = true;
    if (remember) rememberTab(tab);
    var json = $('#se-json-wrap'), form = $('#se-form');
    if (json) json.hidden = tab !== 'json';
    if (form) { form.hidden = tab !== 'form'; if (tab === 'form') form.innerHTML = formHtml(S); }
    var tabs = els().body.querySelectorAll('[data-tab]');
    Array.prototype.forEach.call(tabs, function (b) {
      var on = b.getAttribute('data-tab') === tab;
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', String(on));
    });
  }

  // ── actions ─────────────────────────────────────────────────────────────────
  function flatExercises() {
    var out = [];
    ((S.lastValid && S.lastValid.sections) || []).forEach(function (sec) {
      (sec.exercises || []).forEach(function (ex) {
        var sets = ex.sets || [], s0 = sets[0] || {};
        out.push({ name: ex.name, sets: sets.length || 1, reps: s0.reps != null ? String(s0.reps) : null, weight_kg: s0.kg != null ? s0.kg : null });
      });
    });
    return out;
  }

  // ── exercise picker (shared by JSON tab, Form tab and name autocomplete) ─────
  var SUGGEST_GROUPS = {
    warmup: ['warmup'],
    straight: ['heavy_compound', 'standalone', 'accessories'],
    superset: ['superset', 'accessories'],
    interval: ['plyo', 'emom', 'bodyweight', 'isometric'],
    emom: ['plyo', 'emom', 'bodyweight', 'isometric'],
    circuit: ['plyo', 'emom', 'bodyweight', 'isometric'],
    cooldown: ['cooldown', 'stretch'],
  };
  var P = null; // { si, q, items, idx, auto, input }

  function sessionFocus() {
    var c = (S && S.ctx) || {};
    var re = /\b(lower|upper|full|core)\b/, m = null;
    [c.focus, c.pattern_focus, S && S.name, c.name].some(function (v) { m = String(v || '').toLowerCase().match(re); return !!m; });
    return m ? m[1] : '';
  }

  function sectionOf(si) {
    var secs = (S && S.lastValid && S.lastValid.sections) || [];
    return secs[si] || null;
  }

  function defaultsText(x) {
    var sets = x.default_sets || 3, reps = x.default_reps != null ? String(x.default_reps) : '8';
    var load = x.default_load ? String(x.default_load) : '';
    var tm = reps.match(/^(\d+)\s*s(ec)?$/i);
    var t = tm ? sets + ' × ' + tm[1] + ' s' : sets + ' × ' + reps;
    if (load && /\d/.test(load)) t += ' @ ' + load.replace(/\s*kg$/i, '') + ' kg';
    return t;
  }

  function pickerItems(si, q) {
    q = (q || '').trim().toLowerCase();
    var lib = (S && S.ctx && S.ctx.library) || [];
    var sec = sectionOf(si), type = sec ? sec.type : 'straight';
    var want = SUGGEST_GROUPS[type] || [];
    var have = {};
    ((sec && sec.exercises) || []).forEach(function (e) { have[String(e.name || '').toLowerCase()] = 1; });
    var focus = sessionFocus();
    var match = function (x) { return !q || String(x.name || '').toLowerCase().indexOf(q) >= 0; };
    var sugg = lib.filter(function (x) {
      return match(x) && !have[String(x.name || '').toLowerCase()] && (x.groups || []).some(function (g) { return want.indexOf(g) >= 0; });
    });
    var fr = function (x) { return focus && (x.focus_tags || []).indexOf(focus) >= 0 ? 0 : 1; };
    sugg.sort(function (a, b) { return fr(a) - fr(b) || String(a.name).localeCompare(String(b.name)); });
    var inS = {}; sugg.forEach(function (x) { inS[x.name] = 1; });
    var rest = lib.filter(function (x) { return match(x) && !inS[x.name]; });
    return { sugg: sugg, rest: rest, type: type, name: sec ? (sec.name || '') : '' };
  }

  function pickerItemHtml(x, i, raceWeek) {
    var note = raceWeek && x.race_week_safe === false ? '<span class="se-pk-note">race week</span>' : '';
    return '<button type="button" role="option" class="se-pk-item" id="se-pk-' + i + '" data-pk="' + i + '" aria-selected="false">' +
      '<span class="se-pk-n">' + esc(x.name) + note + '</span><span class="se-pk-d">' + esc(defaultsText(x)) + '</span></button>';
  }

  function pickerRender() {
    var list = $('#se-pk-list'); if (!list || !P) return;
    var g = pickerItems(P.si, P.q), rw = !!(S.ctx && S.ctx.race_week);
    var html = '', items = [];
    var add = function (arr, title) {
      if (!arr.length) return;
      html += '<div class="se-pk-h" role="presentation">' + esc(title) + '</div>';
      arr.forEach(function (x) { html += pickerItemHtml(x, items.length, rw); items.push(x); });
    };
    add(g.sugg, 'Suggested for ' + (g.name || BADGE[g.type] && BADGE[g.type][0].toLowerCase() || 'this section'));
    add(g.rest, 'All exercises');
    var q = (P.q || '').trim();
    if (q && !items.concat([]).some(function (x) { return String(x.name).toLowerCase() === q.toLowerCase(); })) {
      html += '<button type="button" role="option" class="se-pk-item se-pk-add" id="se-pk-' + items.length + '" data-pk="' + items.length + '" aria-selected="false"><span class="se-pk-n">Add “' + esc(q) + '”</span></button>';
      items.push({ name: q, custom: true });
    }
    P.items = items;
    if (P.idx >= items.length) P.idx = items.length - 1;
    if (P.idx < 0) P.idx = 0;
    list.innerHTML = html || '<p class="se-note">Type an exercise name.</p>';
    pickerMark();
  }

  function pickerMark() {
    var list = $('#se-pk-list'); if (!list) return;
    Array.prototype.forEach.call(list.querySelectorAll('[data-pk]'), function (b) {
      var on = +b.getAttribute('data-pk') === P.idx;
      b.classList.toggle('is-on', on); b.setAttribute('aria-selected', String(on));
      if (on && b.scrollIntoView) b.scrollIntoView({ block: 'nearest' });
    });
    var q = $('#se-pk-q'); if (q && P.items && P.items.length) q.setAttribute('aria-activedescendant', 'se-pk-' + P.idx);
  }

  function pickerClose() {
    var pk = $('#se-picker'); if (pk) pk.hidden = true;
    P = null;
  }

  function pickerOpen(si, anchor, opts) {
    var pk = $('#se-picker'); if (!pk) return;
    opts = opts || {};
    closeMenus(pk);
    P = { si: si, q: opts.q || '', items: [], idx: 0, auto: !!opts.auto, input: opts.input || null };
    var qi = $('#se-pk-q');
    qi.hidden = P.auto; qi.value = P.q;
    var host = pk.offsetParent && pk.offsetParent.getBoundingClientRect ? pk.offsetParent : els().body;
    var hr = host.getBoundingClientRect(), ar = anchor.getBoundingClientRect();
    pk.style.left = Math.max(8, Math.min(ar.left - hr.left, hr.width - 308)) + 'px';
    pk.style.top = (ar.bottom - hr.top + 4) + 'px';
    pk.hidden = false;
    pickerRender();
    if (!P.auto) qi.focus();
  }

  function pickerChoose(i) {
    if (!P || !P.items[i]) return;
    var x = P.items[i], si = P.si, input = P.input, auto = P.auto;
    pickerClose();
    if (auto && input) {
      var p = (input.getAttribute('data-f-ex') || '').split(':');
      mutate(function (o) { o.sections[+p[0]].exercises[+p[1]].name = x.name; });
      return;
    }
    insertExercise(x, si);
  }

  function pickerKey(ev) {
    if (!P) return;
    var n = (P.items || []).length;
    if (ev.key === 'ArrowDown') { ev.preventDefault(); if (n) { P.idx = (P.idx + 1) % n; pickerMark(); } }
    else if (ev.key === 'ArrowUp') { ev.preventDefault(); if (n) { P.idx = (P.idx - 1 + n) % n; pickerMark(); } }
    else if (ev.key === 'Enter') { if (n) { ev.preventDefault(); pickerChoose(P.idx); } }
    else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); var a = P.input; pickerClose(); if (a) a.focus(); }
  }

  /** Pool defaults → set objects (reps / time_s / kg). */
  function setsFromDefaults(x) {
    var n = Math.max(1, parseInt(x.default_sets, 10) || 3);
    var reps = x.default_reps != null ? String(x.default_reps) : '8';
    var set = {}, tm = reps.match(/^(\d+)\s*s(ec)?$/i);
    if (tm) set.time_s = +tm[1]; else set.reps = parseInt(reps, 10) || 8;
    var lm = String(x.default_load || '').match(/(\d+(?:\.\d+)?)\s*kg/i);
    if (lm) set.kg = +lm[1];
    var out = [];
    for (var i = 0; i < n; i++) out.push(clone(set));
    return out;
  }

  function insertExercise(x, si) {
    if (typeof x === 'string') x = { name: x, custom: true };
    if (si == null) si = sectionAtCursor();
    var ex = { name: x.name, sets: x.custom ? [{ reps: 8 }, { reps: 8 }, { reps: 8 }] : setsFromDefaults(x) };
    // only the picked exercise is evaluated (no full re-run of the session)
    if (S && S.ctx) { S.addedOnly = true; clearTimeout(rTimer); runRules(S, [{ name: x.name, sets: ex.sets.length, reps: String(ex.sets[0].reps || ex.sets[0].time_s || 8) }], true); }
    mutate(function (obj) {
      if (si < 0 || si >= obj.sections.length) si = obj.sections.length - 1;
      obj.sections[si].exercises.push(ex);
    }, { rebuild: true });
  }

  function insertSnippet(key) {
    var snip = snippetsFor(S).filter(function (x) { return x.key === key; })[0];
    if (!snip) return;
    var at = sectionAtCursor();
    var newIdx = -1;
    var ok = mutate(function (obj) {
      var sec = clone(snip.sec);
      if (isRunSession(S)) {
        if (!sec.name) sec.name = autoRunName(sec.kind, sec.zone);
        newIdx = snippetIndex(obj.sections, key, at);
      } else {
        newIdx = at < 0 ? obj.sections.length : at + 1;
      }
      obj.sections.splice(newIdx, 0, sec);
    }, { rebuild: true });
    if (ok && newIdx >= 0) { announce('Added ' + snip.label + ', section ' + (newIdx + 1)); jumpTo(newIdx); } // the tab stays as it is (#2349)
  }

  function announce(msg) { var l = $('#se-live'); if (l) l.textContent = msg; }

  /** Move section ``from`` to ``to``; the JSON, preview and Form follow. */
  function moveTo(from, to, focusHandle) {
    var n = ((S.lastValid && S.lastValid.sections) || []).length;
    if (to < 0 || to >= n || from === to) return;
    var label = '';
    if (!mutate(function (o) { label = sectionLabel(o.sections[from]); moveSection(o.sections, from, to); }, { rebuild: true })) return;
    S.selSi = to;
    announce(label + ' moved to position ' + (to + 1) + ' of ' + n);
    if (focusHandle) { var h = $('#se-form [data-drag="' + to + '"]'); if (h) h.focus(); }
  }
  function sectionLabel(sec) {
    if (!sec) return 'Section';
    if (isRun(sec)) return RUN_KIND_LABEL[runKind(sec)];
    return sec.name || (BADGE[sec.type] || BADGE.straight)[0];
  }

  /** Remove acts at once; Undo in the notice brings it back. */
  function removeSection(si) {
    var st = S, before = { text: st.text, name: st.name || '' }, label = '';
    if (!mutate(function (o) { label = sectionLabel(o.sections[si]); o.sections.splice(si, 1); }, { rebuild: true })) return;
    st.undo = before; st.notice = 'Removed ' + label + '.';
    var nt = $('#se-notice'); if (nt) { nt.innerHTML = noticeHtml(st); var ub = $('#se-undo-type'); if (ub) ub.onclick = undoType; }
    announce(st.notice);
  }

  // pointer drag (mouse, pen and touch) on the grip with a drop line
  function startDrag(ev, grip) {
    var form = $('#se-form'), from = +grip.getAttribute('data-drag');
    var secs = [].slice.call(form.querySelectorAll('.se-formsec'));
    var line = document.createElement('div'); line.className = 'se-dropline'; line.hidden = true;
    form.appendChild(line);
    var to = from, fr = form.getBoundingClientRect();
    // final index of the dragged section = how many of the others have their middle above the pointer
    function target(y) {
      var n = 0;
      for (var i = 0; i < secs.length; i++) {
        if (i === from) continue;
        var r = secs[i].getBoundingClientRect();
        if (r.top + r.height / 2 < y) n++;
      }
      return n;
    }
    function place(t) {
      // the line sits at the edge the section will land against
      var others = secs.filter(function (x, i) { return i !== from; });
      var r = t >= others.length ? others[others.length - 1].getBoundingClientRect() : others[t].getBoundingClientRect();
      var y = (t >= others.length ? r.bottom : r.top) - fr.top + form.scrollTop - 3;
      line.style.top = y + 'px'; line.hidden = false;
    }
    secs[from].classList.add('is-drag');
    try { grip.setPointerCapture(ev.pointerId); } catch (err) { /* not capturable */ }
    function move(e) { to = target(e.clientY); place(to); }
    function end() {
      grip.removeEventListener('pointermove', move); grip.removeEventListener('pointerup', end); grip.removeEventListener('pointercancel', cancel);
      line.remove(); secs[from].classList.remove('is-drag');
      if (to !== from) moveTo(from, to, false);
    }
    function cancel() { to = from; end(); }
    grip.addEventListener('pointermove', move); grip.addEventListener('pointerup', end); grip.addEventListener('pointercancel', cancel);
    place(from);
  }

  function doFormat() {
    if (S.syntax || !S.lastValid) { toast('Fix the JSON first'); return; }
    var text = fmt(S.lastValid);
    var ta = $('#v2-se-json'); if (ta) ta.value = text;
    setText(text, { immediate: true });
  }

  function schemaPanel() {
    var panel = document.createElement('div');
    panel.className = 'se-schema';
    panel.innerHTML = '<div class="se-schema-card" role="dialog" aria-label="JSON schema"><div class="se-schema-h"><b>JSON schema</b><button type="button" class="rv-btn rv-btn--icon" data-x><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><pre>' + esc(
      '{\n  "sections": [\n    {\n      "type": "warmup | straight | superset | interval | emom | circuit | cooldown",\n' +
      '      "name": "text",\n      "params": { "minutes": n, "rounds": n, "rest_s": n, "work_s": n },\n' +
      '      "exercises": [ { "name": "text", "sets": [ { "reps": n, "kg": n, "time_s": n, "side": "each" } ] } ]\n    }\n  ],\n' +
      '  "target_rpe": 0-10,\n  "notes": "text"\n}\n\nA set needs reps or time_s. Done fields (done_reps, done_kg, done_time_s) are written by the log.') + '</pre></div>';
    panel.onclick = function (ev) { if (ev.target === panel || ev.target.hasAttribute('data-x')) panel.remove(); };
    els().body.appendChild(panel);
  }

  function more(action) {
    var st = S;
    if (action === 'format') return doFormat();
    if (action === 'schema') return schemaPanel();
    if (action === 'template') {
      if (!flatExercises().length) { toast('Add an exercise first'); return; }
      if (!canSave(st)) { toast('Fix the JSON first'); return; }
      var nm0 = (($('#v2-se-name') || {}).value || st.name || '').trim() || 'My template';
      dialog({ title: 'Save as template', body: 'Name the template.', input: nm0, yes: 'Save', no: 'Cancel', danger: false }, function (nm) {
        if (!nm) { toast('Name the template first'); return; }
        return fetchJson('/api/workout-templates', { method: 'POST', body: { name: nm, exercises: flatExercises(), session_type: 'strength' } })
          .then(function (r) { toast(r.ok ? 'Saved as template' : 'Could not save template'); });
      });
      return;
    }
    if (action === 'phone') {
      if (st.sessionId && st.mode === SESSION_EDITOR_MODE_PLANNED) global.open('/m/gym/' + encodeURIComponent(st.sessionId), '_blank', 'noopener');
      return;
    }
    if (action === 'duplicate') {
      if (!st.sessionId) { toast('Save the session first'); return; }
      var req = st.mode === SESSION_EDITOR_MODE_PLANNED
        ? fetchJson('/api/planned-sessions/' + encodeURIComponent(st.sessionId) + '/duplicate', { method: 'POST', body: { planned_date: st.day || st.ctx.planned_date } })
        : fetchJson('/api/workouts/' + encodeURIComponent(st.sessionId) + '/duplicate', { method: 'POST', body: { workout_date: st.day } });
      return req.then(function (r) { if (!r.ok) throw new Error(); toast('Duplicated'); if (st.onSaved) st.onSaved(); })
        .catch(function () { toast('Could not duplicate'); });
    }
    if (action === 'delete') {
      if (!st.sessionId) { close(); return; }
      var url = (st.mode === SESSION_EDITOR_MODE_PLANNED ? '/api/planned-sessions/' : '/api/workouts/') + encodeURIComponent(st.sessionId);
      var doDel = function () {
        return fetchJson(url, { method: 'DELETE' }).then(function (r) {
          if (!r.ok) throw new Error();
          var cb = st.onSaved; close(); if (cb) cb();
        }).catch(function () { toast('Could not delete'); });
      };
      dialog({ title: 'Delete this session?', body: 'This cannot be undone.', yes: 'Delete', no: 'Keep' }, doDel);
      return;
    }
  }

  // ── type change (#2333): the backend owner returns the whole changed session; nothing saved until Save ──
  function applyTypeResult(st, session, name) {
    st.name = name || st.name;
    var nm = $('#v2-se-name'); if (nm) nm.value = st.name || '';
    var ta = $('#v2-se-json'), text = fmt(ensureBlocks(clone(session)));
    if (ta) ta.value = text;
    setText(text, { immediate: true });
  }
  function changeType(key) {
    var st = S;
    if (!st || st.syntax || !st.lastValid || !key) { toast('Fix the JSON first'); refresh(); return; }
    var before = { text: st.text, name: st.name || '' };
    fetchJson('/api/sessions/change-type', { method: 'POST', body: { session: st.lastValid, new_type: key, name: st.name || null, done: st.mode !== SESSION_EDITOR_MODE_PLANNED } })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
      .then(function (res) {
        if (S !== st) return;
        if (!res.ok) { toast((res.body && res.body.detail && res.body.detail.error) || 'Could not change the type'); refresh(); return; }
        var b = res.body;
        function apply() {
          if (S !== st) return;
          st.undo = before; st.notice = b.notice || ('Changed to ' + (b.label || 'a new type') + '.'); st.typeKey = b.type_key;
          applyTypeResult(st, b.session_v2, b.name);
          st.chosenType = key; // sent as session_subtype on Save; any later edit of the content clears it
        }
        if (b.confirm) { // #2413 another kind with content: ask first; Keep leaves everything as it was
          dialog({ title: b.confirm.title, body: b.confirm.body, yes: b.confirm.yes, no: b.confirm.no }, apply);
          refresh();
          return;
        }
        apply();
      }).catch(function () { toast('Could not change the type'); });
  }
  /** #2343 A zone change can move the session to another type: the backend owner re-types it before saving. */
  function reclassifyAfterEdit(before) {
    var st = S;
    if (!st || st.syntax || !st.lastValid || st.lastValid.kind !== 'run') return;
    var undo = { text: fmt(ensureBlocks(clone(before))), name: st.name || '' };
    fetchJson('/api/sessions/reclassify', { method: 'POST', body: { session: st.lastValid, before: before, name: st.name || null } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (b) {
        if (S !== st || !b || !b.changed) return;
        st.undo = undo; st.notice = b.notice; st.typeKey = b.type_key;
        applyTypeResult(st, b.session_v2, b.name);
      }).catch(function () { /* the save classifies again */ });
  }
  function undoType() {
    var st = S;
    if (!st || !st.undo) return;
    var u = st.undo;
    st.undo = null; st.notice = null; st.typeKey = null; st.chosenType = null;
    st.name = u.name;
    var nm = $('#v2-se-name'); if (nm) nm.value = u.name;
    var ta = $('#v2-se-json'); if (ta) ta.value = u.text;
    setText(u.text, { immediate: true });
  }

  function save() {
    var st = S;
    if (!st || !canSave(st) || st.saving) return;
    st.saveError = null;
    doFormat(); // Format also runs on save
    var obj = ensureBlocks(clone(st.lastValid));
    var name = (($('#v2-se-name') || {}).value || '').trim() || st.name || 'Strength session';
    var day = st.day;
    if (!day) {
      st.saveError = 'Pick a day before saving.'; refresh();
      return;
    }
    var planned = st.mode === SESSION_EDITOR_MODE_PLANNED;
    var url, method, payload;
    if (planned) {
      payload = { planned_date: day, session_type: obj.kind || st.ctx.session_type || undefined, name: name, notes: obj.notes || st.ctx.notes || null, session_v2: obj };
      if (st.chosenType) payload.session_subtype = st.chosenType; // #2343 the type chosen in the editor pill
      if (st.sessionId) { url = '/api/planned-sessions/' + encodeURIComponent(st.sessionId); method = 'PATCH'; }
      else { url = '/api/planned-sessions'; method = 'POST'; payload.plan_source = st.ctx.plan_source === 'coach' ? 'coach' : 'user'; }
    } else {
      url = '/api/workouts/' + encodeURIComponent(st.sessionId); method = 'PATCH';
      payload = { name: name, workout_date: day, session_v2: obj };
    }
    var btn = $('#v2-se-save');
    st.saving = true;
    if (btn) { btn.disabled = true; btn.setAttribute('data-label', btn.textContent); btn.textContent = 'Saving…'; }
    fetchJson(url, { method: method, body: payload }).then(function (r) {
      if (r.ok) return r.json();
      return r.json().catch(function () { return {}; }).then(function (b) {
        var d = b && b.detail;
        if (d && d.errors) { setSchemaErrors(S, d.errors); refresh(); throw new Error('Not saved: the session has errors'); }
        if (r.status >= 500) throw new Error('Could not save. Something went wrong on our side. Try again in a moment.');
        var why = typeof d === 'string' ? d : (d && d.error) || '';
        throw new Error('Could not save' + (why ? ': ' + why : ' (' + r.status + ')') + '.');
      });
    }).then(function () {
      var cb = st.onSaved; close(); if (cb) cb();
      try { global.dispatchEvent(new CustomEvent('plan:changed')); } catch (err) { /* ignore */ }
    }).catch(function (err) {
      st.saving = false;
      if (btn) { btn.textContent = btn.getAttribute('data-label') || 'Save'; btn.disabled = !canSave(S); }
      if (S === st) { st.saveError = (err && err.message) || 'Could not save'; refresh(); }
    });
  }

  // ── event wiring ────────────────────────────────────────────────────────────
  function closeMenus(except) {
    var ms = els().body.querySelectorAll('.se-menu');
    Array.prototype.forEach.call(ms, function (m) { if (m !== except) m.hidden = true; });
  }

  /** Tapping a preview row never changes the tab: in Form it focuses the row's fields, in JSON it jumps to the lines. */
  function focusRow(si, ei) {
    var st = S;
    st.hlRow = { si: si, ei: ei };
    if (st.tab !== 'form') { jumpTo(si); return; }
    var inp = $('#se-form [data-f-ex="' + si + ':' + ei + '"]');
    if (inp) { st.selSi = si; if (inp.scrollIntoView) inp.scrollIntoView({ block: 'nearest' }); inp.focus(); var cards = $('#se-cards'); if (cards) cards.innerHTML = renderBlocks(st); }
    else jumpTo(si);
  }

  function wireType() {
    var tsel = $('#v2-se-type');
    if (tsel) tsel.onchange = function () { changeType(tsel.value); };
  }

  function wire() {
    var e = els(), st = S;
    var ta = $('#v2-se-json');
    $('#v2-se-close').onclick = requestClose;
    $('#v2-se-cancel').onclick = requestClose;
    $('#v2-se-save').onclick = save;
    ta.oninput = function () { st.chosenType = null; setText(ta.value); };
    ta.onscroll = function () {
      var g = $('#se-gutter'); if (g) g.style.transform = 'translateY(' + (-ta.scrollTop) + 'px)';
      var hl = $('#se-hl'); if (hl) hl.hidden = true;
    };
    var name = $('#v2-se-name');
    name.oninput = function () { st.name = name.value; };
    var day = $('#v2-se-day');
    day.onchange = function () { st.day = day.value; var l = $('#se-day-lbl'); if (l) l.textContent = (day.value ? fmtDay(day.value) : 'Pick a day') + ' ▾'; };
    wireType();
    var ub = $('#se-undo-type'); if (ub) ub.onclick = undoType;
    var rpe = $('#v2-se-rpe');
    rpe.onchange = function () {
      mutate(function (obj) { if (rpe.value) obj.target_rpe = Number(rpe.value); else delete obj.target_rpe; });
    };
    Array.prototype.forEach.call(e.body.querySelectorAll('[data-tab]'), function (b) {
      b.onclick = function () { switchTab(b.getAttribute('data-tab'), true); };
    });
    $('#se-add-sec').onclick = function () { var m = $('#se-sec-menu'); closeMenus(m); m.hidden = !m.hidden; if (!m.hidden && m.firstChild) m.firstChild.focus(); };
    $('#se-sec-menu').onclick = function (ev) {
      var b = ev.target.closest('[data-snip]'); if (!b) return;
      $('#se-sec-menu').hidden = true; insertSnippet(b.getAttribute('data-snip'));
    };
    $('#se-add-ex').onclick = function () {
      var m = $('#se-picker');
      if (!m.hidden) { pickerClose(); return; }
      pickerOpen(sectionAtCursor(), this);
    };
    $('#se-pk-q').oninput = function () { if (P) { P.q = this.value; P.idx = 0; pickerRender(); } };
    $('#se-pk-q').onkeydown = pickerKey;
    $('#se-pk-list').onmousedown = function (ev) { ev.preventDefault(); };
    $('#se-pk-list').onclick = function (ev) {
      var b = ev.target.closest('[data-pk]'); if (b) pickerChoose(+b.getAttribute('data-pk'));
    };
    $('#se-more').onclick = function () { var m = $('#se-more-menu'); closeMenus(m); m.hidden = !m.hidden; this.setAttribute('aria-expanded', String(!m.hidden)); };
    $('#se-more-menu').onclick = function (ev) {
      var b = ev.target.closest('[data-more]'); if (!b || b.disabled) return;
      this.hidden = true; more(b.getAttribute('data-more'));
    };
    var cards = $('#se-cards');
    cards.onclick = function (ev) {
      var c = ev.target.closest('.se-card'); if (!c) return;
      var si = parseInt(c.getAttribute('data-si'), 10), row = ev.target.closest('[data-ei]');
      if (row) { focusRow(si, parseInt(row.getAttribute('data-ei'), 10)); return; }
      jumpTo(si);
    };
    cards.onkeydown = function (ev) {
      if (ev.key !== 'Enter' && ev.key !== ' ') return;
      var c = ev.target.closest('.se-card'); if (c) { ev.preventDefault(); jumpTo(parseInt(c.getAttribute('data-si'), 10)); }
    };
    wireForm();
  }

  /** One Form field change as an edit of the parsed JSON. Pure: tests drive every Form field through it. */
  function formEdit(t) {
    var v, a = function (n) { return t.getAttribute(n); };
    if ((v = a('data-f-name')) != null) return function (o) { o.sections[+v].name = t.value; };
    if ((v = a('data-f-type')) != null) return function (o) { o.sections[+v].type = t.value; };
    if ((v = a('data-f-kind')) != null) return function (o) {
      var sec = o.sections[+v], auto = isAutoRunName(sec.name);
      sec.kind = t.value; sec.type = RUN_KIND_TYPE[t.value];
      if (t.value === 'reps' && !sec.recovery_kind) sec.recovery_kind = 'jog';
      if (auto) sec.name = autoRunName(sec.kind, sec.zone);
    };
    if ((v = a('data-f-zone')) != null) return function (o) {
      var sec = o.sections[+v], auto = isAutoRunName(sec.name);
      sec.zone = t.value;
      if (auto) sec.name = autoRunName(runKind(sec), sec.zone);
    };
    if ((v = a('data-f-recovery')) != null) return function (o) { o.sections[+v].recovery_kind = t.value; };
    if ((v = a('data-f-param')) != null) {
      var p = v.split(':');
      return function (o) {
        var params = o.sections[+p[0]].params = o.sections[+p[0]].params || {};
        // one owner per number: minutes or km, work in seconds or metres (the other is not stored).
        // Clearing the chosen one hands over to the other: the backend's worked-out value becomes the stored one.
        var pair = { minutes: 'distance_km', distance_km: 'minutes', work_s: 'work_m', work_m: 'work_s' }[p[1]];
        var hand = t.getAttribute('data-handover');
        if (t.value === '') {
          delete params[p[1]];
          if (pair && hand != null && hand !== '') params[pair] = Number(hand);
        } else {
          params[p[1]] = Number(t.value);
          if (pair) delete params[pair];
        }
      };
    }
    return null;
  }

  function wireForm() {
    var form = $('#se-form');
    if (!form) return;
    form.onchange = function (ev) {
      var t = ev.target, v, q;
      if ((v = t.getAttribute('data-f-ex')) != null) { q = v.split(':'); return mutate(function (o) { o.sections[+q[0]].exercises[+q[1]].name = t.value; }); }
      if ((v = t.getAttribute('data-f-sets')) != null) {
        q = v.split(':');
        return mutate(function (o) {
          var ex = o.sections[+q[0]].exercises[+q[1]], n = Math.max(1, Math.floor(Number(t.value) || 1)), sets = ex.sets || [{}];
          while (sets.length < n) sets.push(clone(sets[sets.length - 1] || {}));
          sets.length = n;
          ex.sets = sets;
        });
      }
      if ((v = t.getAttribute('data-f-reps')) != null) {
        q = v.split(':');
        return mutate(function (o) {
          (o.sections[+q[0]].exercises[+q[1]].sets || []).forEach(function (set) { if (t.value === '') delete set.reps; else set.reps = Number(t.value); });
        });
      }
      var edit = formEdit(t);
      if (edit) {
        var before = S && S.lastValid ? clone(S.lastValid) : null;
        if (mutate(edit) && t.hasAttribute('data-f-zone') && before) reclassifyAfterEdit(before);
      }
    };
    form.onclick = function (ev) {
      var b = ev.target.closest('button'); if (!b) return;
      var rm = b.getAttribute('data-f-rm'), add = b.getAttribute('data-f-add'), rs = b.getAttribute('data-f-rmsec');
      if (rs != null) { removeSection(+rs); return; }
      if (rm) { var q = rm.split(':'); mutate(function (o) { o.sections[+q[0]].exercises.splice(+q[1], 1); }, { rebuild: true }); }
      if (add != null) pickerOpen(+add, b);
    };
    form.addEventListener('pointerdown', function (ev) {
      var g = ev.target.closest && ev.target.closest('[data-drag]');
      if (!g || ev.button > 0) return;
      ev.preventDefault();
      startDrag(ev, g);
    });
    form.addEventListener('focusin', function (ev) {
      var fs = ev.target.closest && ev.target.closest('[data-fsi]');
      if (fs && S) S.selSi = +fs.getAttribute('data-fsi');
      var t = ev.target, v = t.getAttribute && (t.getAttribute('data-f-ex') || t.getAttribute('data-f-sets') || t.getAttribute('data-f-reps'));
      if (!v || !S) return;
      var q = v.split(':'), hl = { si: +q[0], ei: +q[1] };
      if (S.hlRow && S.hlRow.si === hl.si && S.hlRow.ei === hl.ei) return;
      S.hlRow = hl;
      var c = $('#se-cards'); if (c) c.innerHTML = renderBlocks(S);
    });
    form.oninput = function (ev) {
      var t = ev.target, v = t.getAttribute && t.getAttribute('data-f-ex');
      if (v == null) return;
      if (!t.value.trim()) { pickerClose(); return; }
      pickerOpen(+v.split(':')[0], t, { q: t.value, auto: true, input: t });
    };
    form.onkeydown = function (ev) {
      var g = ev.target.getAttribute && ev.target.getAttribute('data-drag');
      if (g != null && (ev.key === 'ArrowUp' || ev.key === 'ArrowDown')) {
        ev.preventDefault();
        moveTo(+g, +g + (ev.key === 'ArrowUp' ? -1 : 1), true);
        return;
      }
      if (P && P.auto && ev.target.getAttribute && ev.target.getAttribute('data-f-ex') != null) pickerKey(ev);
    };
  }

  // ── open ────────────────────────────────────────────────────────────────────
  function startState(mode, ctx, session, opts) {
    var picking = !session && mode === SESSION_EDITOR_MODE_PLANNED;
    var obj = picking ? null : ensureBlocks(session || {});
    var text = picking ? '' : fmt(obj);
    var st = {
      picking: picking, onlyType: opts.onlyType || null,
      mode: mode, ctx: ctx, onSaved: opts.onSaved || null, sessionId: opts.sessionId || null,
      name: ctx.name || '', day: ctx.planned_date || '', tab: savedTab() === 'json' ? 'json' : 'form', text: text, lastValid: obj, syntax: null, schema: null,
      est: ctx.estimate && ctx.estimate.minutes != null ? ctx.estimate : null, derived: ctx.derived || null, hlIdx: null,
      orig: { text: text, name: ctx.name || '', day: ctx.planned_date || '' },
    };
    S = st;
    showDrawer();
    render();
    var tq = st.picking && st.onlyType ? '?only=' + encodeURIComponent(st.onlyType)
      : (mode !== SESSION_EDITOR_MODE_PLANNED && obj && obj.kind ? '?done_kind=' + encodeURIComponent(obj.kind) : '');
    fetchJson('/api/sessions/types' + tq).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (b) {
        if (!b || S !== st) return;
        st.types = b.groups;
        if (st.picking) { render(); return; }
        var sel = $('#v2-se-type'); if (sel) { var pill = sel.parentNode; pill.outerHTML = typeSelect(st); wireType(); }
      })
      .catch(function () { /* the pill stays inert without the list */ });
    // the last tab this user chose on this device; Form the first time (#2349)
    if (!meId && global.fetchCurrentUser) {
      global.fetchCurrentUser().then(function (u) {
        if (!u || !u.id) return;
        meId = String(u.id);
        if (S === st && !st.tabTouched && savedTab() && savedTab() !== st.tab) switchTab(savedTab());
      }).catch(function () { /* the default tab stays */ });
    }
    // real values on the session line stay until the first edit; then derived values take over
    if (!st.picking) scheduleValidate(true);
    if (opts.focusSection != null && !st.picking) jumpTo(opts.focusSection);
  }

  function loadingHtml(msg) {
    return '<div class="se"><div class="se-loading" role="status" aria-live="polite">' + esc(msg || 'Loading session') + '</div></div>';
  }

  function failHtml(msg, retry) {
    var e = els();
    if (!e.body) return;
    e.body.innerHTML = '<div class="se"><div class="se-loading"><p class="se-bad" role="alert">' + esc(msg) + '</p>' +
      '<span class="se-foot-r"><button type="button" class="rv-btn rv-btn--sm rv-btn--primary" id="se-retry">Retry</button><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-fail-close">Close</button></span></div></div>';
    $('#se-retry').onclick = retry;
    $('#se-fail-close').onclick = close;
  }

  function openPlanned(opts) {
    prevFocus = document.activeElement;
    var e0 = els();
    if (e0.body && !opts.row) e0.body.innerHTML = loadingHtml();
    showDrawer();
    var planned = opts.plannedDate || opts.weekStart || '';
    var q = '?planned_date=' + encodeURIComponent(planned) + '&week_start=' + encodeURIComponent(opts.weekStart || planned);
    if (opts.sessionId) q += '&session_id=' + encodeURIComponent(opts.sessionId);
    var row = opts.row || null;
    if (row && (row.session_v2 || row.structure)) {
      // render first from data the drawer already has; context fills in rule hints afterwards
      var est0 = row.estimated_tss != null ? { minutes: row.estimated_duration_min != null ? row.estimated_duration_min : null, tss: row.estimated_tss } : null;
      var ctx0 = { name: row.name || '', planned_date: planned, week_start: opts.weekStart || planned, session_type: row.session_type || 'strength',
        session_id: opts.sessionId || row.id || null, estimate: est0 && est0.minutes != null ? est0 : null, library: [], rules: null };
      startState(SESSION_EDITOR_MODE_PLANNED, ctx0, row.session_v2 || row.structure, { onSaved: opts.onSaved, sessionId: ctx0.session_id });
      var mine = S;
      fetchJson('/api/exercises/library').then(function (r) { return r.ok ? r.json() : null; })
        .then(function (lib) { if (lib && S === mine) mine.ctx.library = lib; }).catch(function () {});
      fetchJson('/api/plan/revamp-planned-editor/context' + q)
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (c) {
          if (!c || S !== mine) return;
          mine.ctx.rules = c.rules; mine.ctx.tiles = c.tiles; mine.ctx.race_week = c.race_week;
          if (!(mine.ctx.library && mine.ctx.library.length)) mine.ctx.library = c.library || [];
          if (mine.est == null && c.estimate) mine.est = c.estimate;
          if (c.derived) mine.derived = c.derived;
          var w = warnings(mine), lbl = document.getElementById('se-day-lbl');
          if (w.length && lbl && lbl.parentNode && !lbl.parentNode.querySelector('.se-dot')) {
            var dot = document.createElement('span'); dot.className = 'se-dot';
            dot.title = w.map(function (r) { return r.message || r.rule_id; }).join(' · ');
            lbl.parentNode.insertBefore(dot, lbl);
          }
        }).catch(function () { /* hints are optional */ });
      return;
    }
    fetchJson('/api/plan/revamp-planned-editor/context' + q)
      .then(function (r) { if (!r.ok) throw new Error('Could not open editor (' + r.status + ')'); return r.json(); })
      .then(function (ctx) {
        ctx.week_start = ctx.week_start || opts.weekStart;
        if (!opts.plannedDate) ctx.planned_date = ctx.planned_date || '';
        // #2413 no saved session: no kind and no sections until the user picks a type
        var existing = ctx.session_id ? (ctx.session_v2 || ctx.structure) : null;
        if (!ctx.session_id) ctx.session_type = null;
        startState(SESSION_EDITOR_MODE_PLANNED, ctx, existing, { onSaved: opts.onSaved, sessionId: ctx.session_id || opts.sessionId, onlyType: opts.onlyType });
      })
      .catch(function (err) { failHtml(err.message || 'Could not open session editor', function () { openPlanned(opts); }); });
  }

  function openLogged(opts) {
    if (!els().body) { // page without the editor drawer: fall back to the older form drawer
      if (global.V2StrengthDrawer && global.V2StrengthDrawer.openEdit) { global.V2StrengthDrawer.openEdit(opts.workoutId); return; }
      if (global.V2SessionDrawer) global.V2SessionDrawer.open({ workoutId: opts.workoutId, kind: 'strength' });
      return;
    }
    prevFocus = document.activeElement;
    els().body.innerHTML = loadingHtml();
    showDrawer();
    fetchJson('/api/workouts/' + encodeURIComponent(opts.workoutId))
      .then(function (r) { if (!r.ok) throw new Error('Could not open editor (' + r.status + ')'); return r.json(); })
      .then(function (w) {
        var pf = w.editor_prefill || null;
        var ctx = { name: w.name || '', planned_date: w.workout_date || '', week_start: w.workout_date || '', session_type: 'strength', library: [], rules: null };
        if (pf && pf.minutes != null && pf.tss != null) { ctx.estimate = { minutes: pf.minutes, tss: pf.tss }; ctx.real_values = true; }
        startState(SESSION_EDITOR_MODE_LOGGED, ctx, (pf && pf.session_v2) || w.session_v2 || { sections: [] }, { onSaved: opts.onSaved, sessionId: w.id || opts.workoutId, focusSection: opts.focusSection });
        // exercise library for + Exercise (planned-editor context carries it)
        fetchJson('/api/plan/revamp-planned-editor/context?planned_date=' + encodeURIComponent(w.workout_date || ''))
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (c) { if (c && S) S.ctx.library = c.library || []; })
          .catch(function () { /* free-text entry still works */ });
      })
      .catch(function (err) { failHtml(err.message || 'Could not open session editor', function () { openLogged(opts); }); });
  }

  global.V2SessionEditor = {
    MODES: { PLANNED: SESSION_EDITOR_MODE_PLANNED, LOGGED: SESSION_EDITOR_MODE_LOGGED },
    LOGGED_DELEGATE_MARKER: LOGGED_DELEGATE_MARKER,
    openPlanned: openPlanned,
    openLogged: openLogged,
    close: close,
    // pure helpers, used by tests
    _core: {
      ensureBlocks: ensureBlocks, sectionLines: sectionLines, applyText: applyText, setSchemaErrors: setSchemaErrors,
      renderBlocks: renderBlocks, formEdit: formEdit, formHtml: formHtml, canSave: canSave, errorFor: errorFor, snippets: SNIPPETS, format: fmt, metaText: metaText,
      runSnippets: RUN_SNIPPETS, snippetIndex: snippetIndex, moveSection: moveSection, autoRunName: autoRunName, isAutoRunName: isAutoRunName,
    },
  };
})(typeof window !== 'undefined' ? window : this);
