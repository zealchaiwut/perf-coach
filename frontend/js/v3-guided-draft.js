/* #2335 Draft the week menu + Guided draft dialog (boards 22c, 22d). Web Week board only.
   Every number on screen comes from /api/week-draft/defaults and /api/week-draft/preview; nothing is computed here.
   Only the answers the athlete changed are sent as options, so Next, Next, Create draft equals the quick draft. */
(function () {
  'use strict';
  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };
  var DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  var CYCLE = ['run', 'long', 'rest', 'none'];
  var DAY_LABEL = { run: 'Run', long: 'Long run', rest: 'Rest', none: 'Can’t train' };
  var LADDER_LABEL = { threshold: 'Threshold', intervals: 'Intervals', race_pace: 'Race pace' };
  var VARIANTS = [['easy', 'Easy'], ['faster_finish', 'Faster finish'], ['race_pace', 'With race pace']];
  var STEPS = ['Days', 'Sessions', 'Review'];

  function jfetch(url, body) {
    var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    var o = body === undefined ? {} : { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return f(url, o).then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, body: j }; }); });
  }
  function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

  /* ---------- the Draft the week ▾ menu ---------- */
  function menuHtml(rfs) {
    var enabled = !!(rfs && rfs.enabled);
    var reason = enabled ? '' : 'AI refinement is off. Turn it on in Plan settings.';
    return '<div class="gd-menu" id="gd-menu" role="menu" aria-label="Draft the week" hidden>' +
      '<button type="button" class="gd-mi" role="menuitem" id="gd-quick"><span class="gd-ico" aria-hidden="true">⚡</span><span><b>Quick draft</b><span class="gd-sm">Uses your plan settings. One tap.</span></span></button>' +
      '<button type="button" class="gd-mi" role="menuitem" id="gd-guided"><span class="gd-ico" aria-hidden="true">☑</span><span><b>Guided draft</b><span class="gd-sm">Three short steps: days, sessions, review.</span></span></button>' +
      '<div class="gd-sep"></div>' +
      '<label class="gd-mi gd-mi--chk' + (enabled ? '' : ' is-off') + '"><input type="checkbox" id="v3-refine-check" role="menuitemcheckbox"' + (enabled && rfs.checked ? ' checked' : '') + (enabled ? '' : ' disabled') + '>' +
      '<span><span class="gd-lbl">Then refine with AI</span>' + (reason ? '<span class="gd-sm" id="gd-refine-why">' + esc(reason) + '</span>' : '') + '</span></label>' +
      '</div>';
  }

  function bindMenu(root, api) {
    var btn = root.querySelector('#v3-draft-week'), menu = root.querySelector('#gd-menu');
    if (!btn || !menu) return;
    function items() { return Array.prototype.slice.call(menu.querySelectorAll('button,input:not(:disabled)')); }
    function close(refocus) {
      menu.hidden = true; btn.setAttribute('aria-expanded', 'false');
      document.removeEventListener('click', onDoc, true);
      if (refocus) btn.focus();
    }
    function onDoc(ev) { if (!menu.contains(ev.target) && !btn.contains(ev.target)) close(false); }
    btn.onclick = function () {
      if (!menu.hidden) { close(true); return; }
      menu.hidden = false; btn.setAttribute('aria-expanded', 'true');
      document.addEventListener('click', onDoc, true);
      var f = items()[0]; if (f) f.focus();
    };
    menu.addEventListener('keydown', function (ev) {
      var its = items(), i = its.indexOf(document.activeElement);
      if (ev.key === 'Escape') { ev.preventDefault(); close(true); }
      else if (ev.key === 'ArrowDown') { ev.preventDefault(); its[(i + 1) % its.length].focus(); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); its[(i - 1 + its.length) % its.length].focus(); }
      else if (ev.key === 'Tab') close(false);
    });
    menu.querySelector('#gd-quick').onclick = function () { close(false); api.quick(); };
    menu.querySelector('#gd-guided').onclick = function () { close(false); api.guided(); };
  }

  /* ---------- the dialog ---------- */
  function open(opts) {
    var week = opts.week, S = { step: 0, d: null, a: null, prev: null, err: null, busy: false, confirm: false, refine: !!opts.refineChecked };
    var seq = 0, timer = null, opener = document.activeElement;
    var host = document.createElement('div');
    host.className = 'gd-back'; host.id = 'gd-dialog-host';
    host.innerHTML = '<div class="gd-dlg" role="dialog" aria-modal="true" aria-labelledby="gd-title" tabindex="-1"></div>';
    document.body.appendChild(host);
    var dlg = host.firstChild;

    function answers() { var a = S.a; return { days: a.days.slice(), run_count: a.run_count, strength_sessions: a.strength_sessions, hours: a.hours, quality: a.quality.slice(), long_minutes: a.long_minutes, long_variant: a.long_variant, strides: a.strides, plyo: a.plyo }; }
    function changed() {
      var d = S.d, a = S.a, o = {};
      if (!same(a.days, d.days)) o.days = a.days;
      if (a.run_count !== d.run_count && a.run_count >= 3) o.run_count = a.run_count; /* below 3 (blocked days) the marked days decide */
      if (a.strength_sessions !== d.strength_sessions) o.strength_sessions = a.strength_sessions;
      if (d.hours != null && a.hours !== d.hours) o.hours = a.hours;
      if (!same(a.quality, d.quality)) o.quality = a.quality;
      if (a.long_minutes !== d.long.suggested && a.long_minutes != null) o.long_minutes = a.long_minutes;
      if (a.long_variant !== d.long.variant) o.long_variant = a.long_variant;
      if (a.strides !== d.strides) o.strides = a.strides;
      if (a.plyo !== d.plyo) o.plyo = a.plyo;
      return o;
    }
    function dirty() { return Object.keys(changed()).length > 0; }

    function fetchPreview() {
      var my = ++seq;
      var o = changed();
      jfetch('/api/week-draft/preview', { week: week, keep_user: true, options: Object.keys(o).length ? o : null }).then(function (r) {
        if (my !== seq) return; /* an older reply never overwrites a newer one */
        if (r.ok) { S.prev = r.body; S.err = null; }
        else { var det = r.body && r.body.detail; S.err = (det && det.reason) || (typeof det === 'string' ? det : 'Could not build the preview.'); }
        paintBody();
      }).catch(function () { if (my === seq) { S.err = 'Could not build the preview.'; paintBody(); } });
    }
    function schedulePreview() { clearTimeout(timer); timer = setTimeout(fetchPreview, 250); }
    function touch() { paintBody(); schedulePreview(); }

    /* days <-> count */
    function runDays() { return S.a.days.filter(function (v) { return v === 'run' || v === 'long'; }).length; }
    function blockedDay(i) { var b = S.d && S.d.blocked_days; return (b && b[i]) || null; }
    function keptDay(i) { return !!(S.prev && (S.prev.kept_sessions || []).some(function (k) { return k.planned_date === dayIso(i); })); }
    function lockedDay(i) { var l = S.d && S.d.locked_days; return (l && l[i]) || null; }
    function dayIso(i) { var p = week.split('-'); var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2] + i)); return d.toISOString().slice(0, 10); }
    function setCount(n) {
      var a = S.a; a.run_count = n;
      var guard = 14;
      while (runDays() < n && guard--) { var i = firstIdx(function (v, k) { return v === 'rest' && !keptDay(k) && !blockedDay(k) && !lockedDay(k); }); if (i < 0) break; a.days[i] = 'run'; }
      while (runDays() > n && guard--) { var j = lastIdx(function (v, k) { return v === 'run' && !keptDay(k) && !lockedDay(k); }); if (j < 0) break; a.days[j] = 'rest'; }
      a.run_count = Math.min(6, runDays());
    }
    function firstIdx(fn) { for (var i = 0; i < 7; i++) if (fn(S.a.days[i], i)) return i; return -1; }
    function lastIdx(fn) { for (var i = 6; i >= 0; i--) if (fn(S.a.days[i], i)) return i; return -1; }
    function cycleDay(i) {
      if (keptDay(i) || blockedDay(i) || lockedDay(i)) return;
      var a = S.a, cur = a.days[i], nxt = CYCLE[(CYCLE.indexOf(cur) + 1) % CYCLE.length];
      if (nxt === 'long') { for (var k = 0; k < 7; k++) if (a.days[k] === 'long' && k !== i) a.days[k] = 'run'; }
      a.days[i] = nxt;
      a.run_count = Math.min(6, runDays());
    }

    /* ---------- painting ---------- */
    function stepper() {
      return '<ol class="gd-steps" aria-label="Steps">' + STEPS.map(function (n, i) {
        var cls = i < S.step ? 'is-done' : (i === S.step ? 'is-cur' : '');
        return '<li class="gd-st ' + cls + '"' + (i === S.step ? ' aria-current="step"' : '') + '><i>' + (i < S.step ? '✓' : (i + 1)) + '</i>' + n + '</li>';
      }).join('') + '</ol>';
    }
    function seg(name, vals, cur, label) {
      return '<div class="gd-seg" role="radiogroup" aria-label="' + esc(label) + '">' + vals.map(function (v) {
        return '<button type="button" role="radio" aria-checked="' + (v[0] === cur ? 'true' : 'false') + '" class="' + (v[0] === cur ? 'is-on' : '') + '" data-seg="' + name + '" data-v="' + esc(String(v[0])) + '">' + esc(v[1]) + '</button>';
      }).join('') + '</div>';
    }
    function check(id, on, label, dis, why) {
      return '<label class="gd-chk' + (dis ? ' is-off' : '') + '"><input type="checkbox" id="' + id + '"' + (on ? ' checked' : '') + (dis ? ' disabled' : '') + '><span class="gd-cb" aria-hidden="true">✓</span><span>' + esc(label) + (why ? '<span class="gd-sm"> ' + esc(why) + '</span>' : '') + '</span></label>';
    }
    function dayRowsHtml() {
      var P = S.prev; if (!P) return '<div class="gd-sm">Building the preview…</div>';
      var by = {};
      (P.sessions || []).forEach(function (s) { var k = String(s.planned_date).slice(0, 10); (by[k] = by[k] || []).push(s); });
      (P.kept_sessions || []).forEach(function (s) { var k = s.planned_date; (by[k] = by[k] || []).push({ name: s.name, session_type: s.session_type, kept: true, structure: { duration_minutes: s.minutes } }); });
      return DAY_NAMES.map(function (n, i) {
        var list = (by[dayIso(i)] || []).filter(function (s) { return s.session_type !== 'rest'; }), lk = lockedDay(i);
        if (lk) list = (lk.names || []).map(function (nm) { return { name: nm, structure: {} }; });
        var txt = lk && !list.length ? 'Nothing done' : list.length ? list.map(function (s) { return esc(s.name) + (s.kept ? ' <span class="gd-tag">kept</span>' : lk ? ' <span class="gd-tag">done</span>' : ''); }).join(' + ') : (S.a.days[i] === 'none' ? 'Can’t train' : 'Rest');
        var mins = list.map(function (s) { return (s.structure || {}).duration_minutes; }).filter(Boolean).join(' + ');
        return '<div class="gd-pr"><b>' + n + '</b><span>' + txt + '</span><span class="gd-m">' + (mins && S.step > 0 ? esc(mins) + ' min' : '') + '</span></div>';
      }).join('');
    }
    function totalsHtml() {
      var P = S.prev; if (!P || !P.totals || S.step === 0) return '';
      var t = P.totals;
      return '<div class="gd-tot"><b>' + t.run_count + ' runs</b><span class="gd-mono">~' + t.run_km + ' km · ' + esc(t.duration_label) + '</span></div>';
    }
    function step1() {
      var a = S.a, d = S.d;
      return '<div class="gd-q"><div><div class="gd-ql">How many days do you want to run?</div>' + seg('count', [3, 4, 5, 6].map(function (n) { return [n, String(n)]; }), a.run_count, 'Runs per week') + '</div>' +
        '<div><div class="gd-ql">Which days? <span class="gd-sm">Tap a day to change it</span></div><div class="gd-d7">' + a.days.map(function (v, i) {
          var lk = lockedDay(i), kept = keptDay(i), blk = !lk && blockedDay(i), lock = kept || !!blk || !!lk, txt = lk ? (lk.names.length ? esc(lk.names[0]) : 'Rest') : blk ? esc(blk) : DAY_LABEL[v];
          return '<button type="button" class="gd-dy gd-dy--' + v + (kept ? ' is-kept' : '') + (blk ? ' is-blocked' : '') + '" data-day="' + i + '"' + (lock ? ' disabled aria-disabled="true"' : '') + ' aria-label="' + DAY_NAMES[i] + ': ' + (blk ? esc(blk) + ', blocked' : DAY_LABEL[v]) + (kept ? ', kept session' : '') + (lk ? ', locked, ' + (lk.state === 'done' ? 'done' : 'past') : '') + '"><small>' + DAY_NAMES[i] + '</small>' + txt + (lk ? '<em>🔒 ' + (lk.state === 'done' ? 'Done' : 'Past') + '</em>' : kept ? '<em>kept</em>' : '') + '</button>';
        }).join('') + '</div><div class="gd-sm">Run → Long run → Rest → Can’t train</div></div>' +
        '<div class="gd-two"><div><div class="gd-ql">Strength sessions</div>' + seg('strength', [0, 1, 2].map(function (n) { return [n, String(n)]; }), a.strength_sessions, 'Strength sessions') + '</div>' +
        '<div><div class="gd-ql">Hours this week</div>' + (d.hours != null ? '<div class="gd-stp"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-hrs="-0.5" aria-label="Fewer hours">−</button><b aria-live="polite">' + esc(String(a.hours)) + ' h</b><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-hrs="0.5" aria-label="More hours">+</button></div>' : '<div class="gd-sm">Set your weekly hours in Plan settings.</div>') + '</div></div></div>';
    }
    function step2() {
      var a = S.a, d = S.d, max = d.max_quality, full = a.quality.length >= max;
      var rows = [];
      var order = d.ladders.slice().sort(function (x, y) { var a = a_(x), b = a_(y); return a - b; });
      function a_(l) { var i = S.a.quality.indexOf(l.slot); return i < 0 ? 99 : i; }
      order.forEach(function (l) {
        var cur = l.steps.filter(function (s) { return s.id === l.current; })[0] || l.steps[0];
        if (!cur) return;
        var pos = a.quality.indexOf(l.slot), on = pos >= 0, blocked = !on && full;
        rows.push('<label class="gd-op' + (on ? ' is-on' : '') + (blocked ? ' is-off' : '') + '"><input type="checkbox" data-q="' + l.slot + '"' + (on ? ' checked' : '') + (blocked ? ' disabled' : '') + '><span class="gd-cb" aria-hidden="true">✓</span>' +
          '<span class="gd-grow"><b>' + esc(LADDER_LABEL[l.slot] + ' ' + cur.id + ' · ' + cur.title) + '</b><span class="gd-m">' + esc(cur.at || '') + '</span></span>' +
          '<span class="gd-prio">' + (on ? (pos === 0 ? '<span class="gd-pill">1st priority</span>' : '<span class="gd-sm">2nd</span>') : (blocked ? '<span class="gd-sm">Untick one to add this</span>' : '')) + '</span></label>');
      });
      var L = d.long, mins = [L.shorter, L.suggested, L.longest].filter(function (v, i, arr) { return v != null && arr.indexOf(v) === i; });
      return '<div class="gd-q"><div><div class="gd-ql">Which quality sessions? <span class="gd-sm">Up to ' + max + ' this week</span></div><div class="gd-ops">' + (rows.join('') || '<div class="gd-sm">No quality session fits this week.</div>') + '</div></div>' +
        '<div class="gd-two gd-two--w"><div><div class="gd-ql">Long run</div>' + seg('long', mins.map(function (m) { return [m, m + ' min']; }), a.long_minutes, 'Long run length') +
        '<div class="gd-chips" role="radiogroup" aria-label="Long run type">' + VARIANTS.map(function (v) { return '<button type="button" role="radio" aria-checked="' + (a.long_variant === v[0] ? 'true' : 'false') + '" class="gd-chip' + (a.long_variant === v[0] ? ' is-on' : '') + '" data-var="' + v[0] + '">' + v[1] + '</button>'; }).join('') + '</div></div>' +
        '<div><div class="gd-ql">Extras</div><div class="gd-col">' + check('gd-strides', a.strides, 'Strides') + check('gd-plyo', a.plyo, 'Plyo') + '</div></div></div></div>';
    }
    function step3() {
      var P = S.prev; if (!P) return '<div class="gd-sm gd-pad">Building the preview…</div>';
      var by = {};
      (P.sessions || []).forEach(function (s) { var k = String(s.planned_date).slice(0, 10); (by[k] = by[k] || []).push(s); });
      (P.kept_sessions || []).forEach(function (s) { var k = s.planned_date; (by[k] = by[k] || []).push({ name: s.name, session_type: s.session_type, kept: true, structure: { duration_minutes: s.minutes } }); });
      var cards = DAY_NAMES.map(function (n, i) {
        var iso = dayIso(i), list = (by[iso] || []).filter(function (s) { return s.session_type !== 'rest'; }), lk = lockedDay(i);
        if (lk) list = (lk.names || []).map(function (nm, ix) { return { name: nm, session_type: (lk.types || [])[ix] || 'run', kept: true, structure: {} }; });
        return '<div class="gd-day"><b>' + n.toUpperCase() + ' ' + (+iso.slice(8)) + '</b>' + (list.length ? list.map(function (s) {
          var st = s.structure || {}, sub = st.run_subtype, cls = s.session_type === 'strength' ? 'str' : (s.session_type === 'plyo' ? 'ply' : (sub === 'longrun' ? 'long' : (sub && sub !== 'easy' ? 'thr' : 'easy')));
          return '<div class="gd-card' + (s.kept ? ' is-kept' : '') + '"><span class="gd-pillt gd-pillt--' + cls + '">' + esc(s.session_type === 'strength' ? 'Strength' : s.session_type === 'plyo' ? 'Plyo' : 'Run') + '</span>' + (s.kept ? ' <span class="gd-tag">kept</span>' : '') +
            '<div class="gd-cn">' + esc(s.name) + '</div><span class="gd-mono gd-sm">' + (st.duration_minutes ? esc(String(st.duration_minutes)) + ' min' : '') + '</span></div>';
        }).join('') : '<div class="gd-free">Rest</div>') + '</div>';
      }).join('');
      var t = P.totals || {};
      return '<div class="gd-rev"><div class="gd-days">' + cards + '</div><div class="gd-sum"><span><b>' + t.run_km + ' km</b> <span class="gd-sm">run</span></span><span><b>' + esc(t.duration_label) + '</b> <span class="gd-sm">' + (t.hours_cap ? 'of ' + t.hours_cap + ' h' : 'planned') + '</span></span><span><b>' + t.strength_count + '</b> <span class="gd-sm">strength</span></span>' +
        (P.checks || []).map(function (c) { return '<span class="gd-ck ' + (c.ok ? 'is-ok' : 'is-warn') + '">' + (c.ok ? '✓ ' : '! ') + esc(c.text) + '</span>'; }).join('') + '</div>' +
        ((P.draft_notes || []).length ? '<ul class="gd-notes">' + P.draft_notes.map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') + '</ul>' : '') + '</div>';
    }
    function footHtml() {
      if (S.confirm) return '<div class="gd-ft" role="alertdialog" aria-label="Discard your answers"><span class="gd-grow gd-strong">Close without creating a draft? Your answers will be lost.</span><button type="button" class="rv-btn rv-btn--secondary" id="gd-keep">Keep editing</button><button type="button" class="rv-btn rv-btn--danger" id="gd-discard">Close</button></div>';
      var last = S.step === 2;
      return '<div class="gd-ft">' + (last ? check('gd-refine', S.refine, 'Refine with AI after', !opts.refineEnabled, opts.refineEnabled ? '' : '(AI refinement is off)') : '') + '<span class="gd-grow"></span>' +
        (S.err ? '<span class="gd-err" role="alert">' + esc(S.err) + '</span>' : '') +
        '<button type="button" class="rv-btn rv-btn--secondary" id="gd-back">' + (S.step === 0 ? 'Cancel' : 'Back') + '</button>' +
        (last ? '<button type="button" class="rv-btn rv-btn--primary" id="gd-create"' + (S.busy || S.err || !S.prev ? ' disabled' : '') + '>' + (S.busy ? 'Creating…' : 'Create draft') + '</button>'
          : '<button type="button" class="rv-btn rv-btn--primary" id="gd-next">Next</button>') + '</div>';
    }
    function paintShell() {
      dlg.innerHTML = '<div class="gd-hd"><h3 id="gd-title">Guided draft · ' + esc(opts.weekLabel || week) + '</h3>' + stepper() + '<button type="button" class="rv-btn rv-btn--icon" id="gd-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div id="gd-body"></div><div id="gd-foot"></div>';
      paintBody();
    }
    function paintBody() {
      var b = dlg.querySelector('#gd-body'), f = dlg.querySelector('#gd-foot');
      if (!b || !S.a) return;
      var active = document.activeElement, key = active && active.getAttribute && (active.getAttribute('data-day') ? 'day:' + active.getAttribute('data-day') : (active.id || '')), sel = active && active.getAttribute && (active.getAttribute('data-seg') ? 'seg:' + active.getAttribute('data-seg') + ':' + active.getAttribute('data-v') : (active.getAttribute('data-var') ? 'var:' + active.getAttribute('data-var') : (active.getAttribute('data-q') ? 'q:' + active.getAttribute('data-q') : (active.getAttribute('data-hrs') ? 'hrs:' + active.getAttribute('data-hrs') : ''))));
      b.className = 'gd-wb' + (S.step === 2 ? ' gd-wb--wide' : '');
      b.innerHTML = S.step === 2 ? step3() : ((S.step === 0 ? step1() : step2()) + '<div class="gd-pv"><div class="gd-lab">Your week so far</div>' + dayRowsHtml() + totalsHtml() + (S.err ? '<div class="gd-err" role="alert">' + esc(S.err) + '</div>' : '') + '</div>');
      f.innerHTML = footHtml();
      var st = dlg.querySelector('.gd-steps'); if (st) st.outerHTML = stepper();
      bind();
      var again = sel ? dlg.querySelector(sel.indexOf('seg:') === 0 ? '[data-seg="' + sel.split(':')[1] + '"][data-v="' + sel.split(':')[2] + '"]' : sel.indexOf('var:') === 0 ? '[data-var="' + sel.slice(4) + '"]' : sel.indexOf('q:') === 0 ? '[data-q="' + sel.slice(2) + '"]' : sel.indexOf('hrs:') === 0 ? '[data-hrs="' + sel.slice(4) + '"]' : '') : (key ? (key.indexOf('day:') === 0 ? dlg.querySelector('[data-day="' + key.slice(4) + '"]') : (key ? dlg.querySelector('#' + key) : null)) : null);
      if (again && !again.disabled) again.focus();
      else if (!dlg.contains(document.activeElement)) { var first = focusables()[0]; (first || dlg).focus(); }
    }
    function bind() {
      var $ = function (s) { return dlg.querySelector(s); };
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-seg]'), function (el) {
        el.onclick = function () {
          var k = el.getAttribute('data-seg'), v = +el.getAttribute('data-v');
          if (k === 'count') setCount(v); else if (k === 'strength') S.a.strength_sessions = v; else if (k === 'long') S.a.long_minutes = v;
          touch();
        };
      });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-day]'), function (el) { el.onclick = function () { cycleDay(+el.getAttribute('data-day')); touch(); }; });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-hrs]'), function (el) { el.onclick = function () { S.a.hours = Math.max(0.5, Math.min(30, Math.round((S.a.hours + +el.getAttribute('data-hrs')) * 2) / 2)); touch(); }; });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-var]'), function (el) { el.onclick = function () { S.a.long_variant = el.getAttribute('data-var'); touch(); }; });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-q]'), function (el) {
        el.onchange = function () {
          var slot = el.getAttribute('data-q'), q = S.a.quality;
          if (el.checked) { if (q.length < S.d.max_quality) q.push(slot); } else S.a.quality = q.filter(function (x) { return x !== slot; });
          touch();
        };
      });
      var st = $('#gd-strides'); if (st) st.onchange = function () { S.a.strides = st.checked; touch(); };
      var pl = $('#gd-plyo'); if (pl) pl.onchange = function () { S.a.plyo = pl.checked; touch(); };
      var rf = $('#gd-refine'); if (rf) rf.onchange = function () { S.refine = rf.checked; };
      var nx = $('#gd-next'); if (nx) nx.onclick = function () { S.step++; paintBody(); };
      var bk = $('#gd-back'); if (bk) bk.onclick = function () { if (S.step === 0) requestClose(); else { S.step--; paintBody(); } };
      var cx = $('#gd-close'); if (cx) cx.onclick = requestClose;
      var kp = $('#gd-keep'); if (kp) kp.onclick = function () { S.confirm = false; paintBody(); };
      var ds = $('#gd-discard'); if (ds) ds.onclick = close;
      var cr = $('#gd-create'); if (cr) cr.onclick = create;
    }
    function create() {
      if (S.busy) return;
      S.busy = true; paintBody();
      var o = changed();
      jfetch('/api/week-draft', { week: week, keep_user: true, options: Object.keys(o).length ? o : null }).then(function (r) {
        S.busy = false;
        if (!r.ok) { var det = r.body && r.body.detail; S.err = (det && det.reason) || (typeof det === 'string' ? det : 'Could not create the draft.'); paintBody(); return; }
        var refine = S.refine && opts.refineEnabled;
        close();
        if (opts.onCreated) opts.onCreated({ refine: refine });
      }).catch(function () { S.busy = false; S.err = 'Could not create the draft.'; paintBody(); });
    }
    function requestClose() { if (dirty() && !S.confirm) { S.confirm = true; paintBody(); var k = dlg.querySelector('#gd-keep'); if (k) k.focus(); } else close(); }
    function close() {
      clearTimeout(timer); seq++;
      document.removeEventListener('keydown', onKey, true);
      if (host.parentNode) host.parentNode.removeChild(host);
      var back = document.getElementById('v3-draft-week') || opener; /* the header may have repainted */
      if (back && back.focus) back.focus();
    }
    function focusables() { return Array.prototype.slice.call(dlg.querySelectorAll('button:not(:disabled),input:not(:disabled),[tabindex="0"]')); }
    function onKey(ev) {
      if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); if (S.confirm) { S.confirm = false; paintBody(); } else requestClose(); return; }
      if (ev.key === 'Tab') { /* focus stays in the dialog */
        var f = focusables(); if (!f.length) { ev.preventDefault(); return; }
        var first = f[0], last = f[f.length - 1];
        if (!dlg.contains(document.activeElement)) { ev.preventDefault(); first.focus(); }
        else if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
        else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
      }
    }
    document.addEventListener('keydown', onKey, true);
    host.addEventListener('mousedown', function (ev) { if (ev.target === host) requestClose(); });
    dlg.innerHTML = '<div class="gd-hd"><h3 id="gd-title">Guided draft</h3></div><div class="gd-pad gd-sm">Loading your defaults…</div>';
    dlg.focus();
    jfetch('/api/week-draft/defaults?week=' + encodeURIComponent(week)).then(function (r) {
      if (!r.ok) { dlg.innerHTML = '<div class="gd-hd"><h3 id="gd-title">Guided draft</h3><button type="button" class="rv-btn rv-btn--icon" id="gd-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div class="gd-pad gd-err" role="alert">Could not load your defaults. Try Quick draft.</div>'; dlg.querySelector('#gd-close').onclick = close; dlg.querySelector('#gd-close').focus(); return; }
      S.d = r.body; S.a = { days: r.body.days.slice(), run_count: r.body.run_count, strength_sessions: r.body.strength_sessions, hours: r.body.hours, quality: r.body.quality.slice(), long_minutes: r.body.long.suggested, long_variant: r.body.long.variant || 'easy', strides: !!r.body.strides, plyo: !!r.body.plyo };
      paintShell(); fetchPreview();
    }).catch(function () { dlg.querySelector('.gd-pad').textContent = 'Could not load your defaults. Try Quick draft.'; });
    return { close: close };
  }

  window.V3GuidedDraft = { menuHtml: menuHtml, bindMenu: bindMenu, open: open };
})();
