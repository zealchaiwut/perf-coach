(function (global) {
  'use strict';

  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  // Kept so the planned-session editor can detect that logged edits delegate here.
  var MODE_KEY = 'v2-strength-editor-mode';
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var RPE_LABELS = { 1: 'Very easy', 2: 'Easy', 3: 'Light', 4: 'Moderate', 5: 'Steady', 6: 'Firm', 7: 'Hard', 8: 'Very hard', 9: 'Near max', 10: 'Max' };
  var dryTimer = null;
  var dirty = false;
  var state = {
    workout: null,
    detail: null,
    exercises: [],     // [{name, section_id, section_format, sets:[{reps, kg, rest}]}]
    advanced: false,
    jsonText: '[]',
    jsonError: null,
    dry: null,
    versions: [],
    viewOnly: false,
    plannedId: null,
    library: [],
    suggestion: [],
    loading: false,
  };

  // ── helpers ────────────────────────────────────────────────────────────────
  function els() {
    return {
      backdrop: document.getElementById('v2-drawer-backdrop'),
      drawer: document.getElementById('v2-drawer'),
      body: document.getElementById('v2-drawer-body'),
    };
  }

  function toast(msg) {
    var el = document.getElementById('v2-toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('is-visible');
    setTimeout(function () { el.classList.remove('is-visible'); }, 2800);
  }

  function fmtDate(iso) {
    var p = String(iso || '').split('-');
    if (p.length !== 3) return iso || '';
    return parseInt(p[2], 10) + ' ' + MONTHS[+p[1] - 1] + ' ' + p[0];
  }

  function parseDate(txt) {
    var t = String(txt || '').trim();
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(t);
    if (m) return t;
    m = /^(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{4})$/.exec(t);
    if (!m) return null;
    var mi = MONTHS.indexOf(m[2].charAt(0).toUpperCase() + m[2].slice(1, 3).toLowerCase());
    if (mi < 0) return null;
    return m[3] + '-' + ('0' + (mi + 1)).slice(-2) + '-' + ('0' + parseInt(m[1], 10)).slice(-2);
  }

  function fmtDur(sec) {
    if (!sec) return '—';
    return Math.round(sec / 60) + ' min';
  }

  function fmtKg(n) {
    if (n == null || isNaN(n)) return '—';
    return Math.round(Number(n)).toLocaleString('en-US') + ' kg';
  }

  function skeleton() {
    return '<div class="v3-str-skel" aria-busy="true" aria-label="Loading session">' +
      '<div class="v3-str-skel-bar" style="width:55%"></div>' +
      '<div class="v3-str-skel-tiles"><i></i><i></i><i></i><i></i></div>' +
      '<div class="v3-str-skel-bar"></div><div class="v3-str-skel-bar"></div></div>';
  }

  function showDrawer() {
    var e = els();
    if (e.backdrop) { e.backdrop.hidden = false; e.backdrop.classList.add('is-open'); }
    if (e.drawer) { e.drawer.hidden = false; e.drawer.classList.add('is-open'); }
    if (global.A11y && e.drawer) global.A11y.open(e.drawer, { onClose: close, canClose: function () { return !document.querySelector('.v2-inline-confirm'); } });
  }

  var discardOk = false;

  function close() {
    if (dirty && !discardOk) {
      var fb = document.querySelector('.rv-drawer-foot');
      if (fb && global.V2InlineConfirm) {
        global.V2InlineConfirm.ask(fb, { message: 'Discard unsaved changes?', yes: 'Discard', no: 'Keep editing' }, function () { discardOk = true; close(); discardOk = false; });
        return;
      }
    }
    var e = els();
    if (e.drawer) { e.drawer.classList.remove('is-open'); e.drawer.hidden = true; }
    if (e.backdrop) { e.backdrop.classList.remove('is-open'); e.backdrop.hidden = true; }
    if (global.A11y && e.drawer) global.A11y.close(e.drawer);
    dirty = false;
  }

  function markDirty() {
    dirty = true;
    var save = document.getElementById('v2-str-save');
    if (save) save.disabled = !canSave();
  }

  // ── exercise model ─────────────────────────────────────────────────────────
  function toModel(list) {
    return (list || []).map(function (ex) {
      var sets = Array.isArray(ex.sets) ? ex.sets : [];
      return {
        name: ex.name || '',
        section_id: ex.section_id != null ? ex.section_id : null,
        section_format: ex.section_format || null,
        pair_label: ex.pair_label || null,
        sets: sets.map(function (s) {
          return { reps: s.reps != null ? s.reps : '', kg: s.kg != null ? s.kg : (s.weight != null ? s.weight : (s.weight_kg != null ? s.weight_kg : '')), rest: s.rest != null ? s.rest : '' };
        }),
      };
    });
  }

  function toPayload() {
    var out = [];
    state.exercises.forEach(function (ex) {
      var name = (ex.name || '').trim();
      if (!name) return;
      var o = { name: name, sets: [] };
      if (ex.section_id != null && ex.section_format) {
        o.section_id = ex.section_id; o.section_format = ex.section_format;
        if (ex.pair_label) o.pair_label = ex.pair_label;
      }
      ex.sets.forEach(function (s) {
        var reps = String(s.reps).trim();
        if (reps === '') return;
        var set = { reps: /^\d+$/.test(reps) ? parseInt(reps, 10) : reps };
        var kg = s.kg === '' || s.kg == null ? 0 : Number(s.kg);
        set = { kg: isNaN(kg) ? 0 : kg, reps: set.reps };
        if (s.rest !== '' && s.rest != null && !isNaN(Number(s.rest))) set.rest = Math.round(Number(s.rest));
        o.sets.push(set);
      });
      out.push(o);
    });
    return out;
  }

  function canSave() {
    if (!dirty) return false;
    var w = state.workout || {};
    if (!(w.name || '').trim()) return false;
    if (state.advanced && state.jsonError) return false;
    return true;
  }

  function renumberSections() {
    // Contiguous exercises that share a section_id are a superset; singles are straight.
    var counts = {};
    state.exercises.forEach(function (ex) { if (ex.section_id != null) counts[ex.section_id] = (counts[ex.section_id] || 0) + 1; });
    var pair = {};
    state.exercises.forEach(function (ex) {
      if (ex.section_id != null && counts[ex.section_id] < 2) { ex.section_id = null; ex.section_format = null; ex.pair_label = null; }
    });
    state.exercises.forEach(function (ex) {
      if (ex.section_id == null) return;
      pair[ex.section_id] = (pair[ex.section_id] || 0) + 1;
      ex.pair_label = 'A' + pair[ex.section_id];
    });
  }

  function groupWithPrevious(i) {
    if (i < 1) return;
    var a = state.exercises[i - 1], b = state.exercises[i];
    if (b.section_id != null && b.section_id === a.section_id) {
      // Ungroup this one.
      b.section_id = null; b.section_format = null;
    } else {
      var sid = a.section_id != null ? a.section_id : (Date.now() % 100000);
      a.section_id = sid; a.section_format = 'superset';
      b.section_id = sid; b.section_format = 'superset';
    }
    renumberSections();
  }

  // ── live TSS preview ───────────────────────────────────────────────────────
  function scheduleDry() {
    if (dryTimer) clearTimeout(dryTimer);
    dryTimer = setTimeout(runDry, 350);
  }

  function runDry() {
    var w = state.workout || {};
    var ex = toPayload();
    if (!ex.length) { state.dry = null; paintPreview(); return Promise.resolve(); }
    var body = {
      exercises: ex,
      duration_seconds: w.duration_seconds || null,
      session_effort: w.session_effort || null,
      strength_tss_method: w.strength_tss_method || null,
    };
    if (w.id) body.workout_id = w.id; else body.workout_date = w.workout_date;
    return fetch('/api/sessions/dry-run', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
      body: JSON.stringify(body),
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      state.dry = d; paintPreview();
    }).catch(function () { state.dry = null; paintPreview(); });
  }

  function previewHtml() {
    var d = state.dry, w = state.workout || {};
    if (!d) return '<span class="v3-str-prev-muted">Add a set to preview TSS</span>';
    var old = w.tss != null ? Math.round(w.tss) : null;
    var nu = d.session_tss != null ? Math.round(d.session_tss) : '—';
    return '<span>TSS' + (old != null && old !== nu ? ' <s>' + esc(String(old)) + '</s> →' : '') +
      ' <strong>' + esc(String(nu)) + '</strong></span>' +
      (d.week_tss_total != null ? '<span class="v3-str-prev-muted">Week ' + esc(String(Math.round(d.week_tss_total))) +
        (d.week_target_tss != null ? ' / ' + esc(String(Math.round(d.week_target_tss))) : '') + '</span>' : '');
  }

  function paintPreview() {
    var host = document.getElementById('v2-str-preview');
    if (host) host.innerHTML = previewHtml();
  }

  // ── editor ─────────────────────────────────────────────────────────────────
  function setRow(ei, si, s) {
    return '<div class="v3-str-set" data-ei="' + ei + '" data-si="' + si + '">' +
      '<span class="v3-str-set-n">' + (si + 1) + '</span>' +
      '<label><span>Reps</span><input inputmode="numeric" data-f="reps" value="' + esc(String(s.reps)) + '"></label>' +
      '<label><span>kg</span><input inputmode="decimal" data-f="kg" value="' + esc(String(s.kg)) + '"></label>' +
      '<label><span>Rest s</span><input inputmode="numeric" data-f="rest" value="' + esc(String(s.rest)) + '"></label>' +
      '<button type="button" class="rv-btn rv-btn--icon" data-rm-set aria-label="Remove set ' + (si + 1) + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>';
  }

  function exerciseCard(ex, ei) {
    var grouped = ex.section_id != null && ex.section_format === 'superset';
    return '<div class="v3-str-excard' + (grouped ? ' is-superset' : '') + '" draggable="true" data-ei="' + ei + '">' +
      '<div class="v3-str-exhead"><span class="v3-str-grip" aria-hidden="true">⋮⋮</span>' +
      (grouped ? '<span class="v3-str-superset-tag">' + esc(ex.pair_label || 'Superset') + '</span>' : '') +
      '<strong>' + esc(ex.name) + '</strong><span class="v3-str-spacer"></span>' +
      (ei > 0 ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-group="' + ei + '">' + (grouped && state.exercises[ei - 1].section_id === ex.section_id ? 'Ungroup' : 'Group') + '</button>' : '') +
      '<button type="button" class="rv-btn rv-btn--icon" data-rm-ex="' + ei + '" aria-label="Remove ' + esc(ex.name) + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      ex.sets.map(function (s, si) { return setRow(ei, si, s); }).join('') +
      '<div class="v3-str-setbtns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-add-set="' + ei + '">Add set</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-dup-set="' + ei + '"' + (ex.sets.length ? '' : ' disabled') + '>Duplicate last set</button></div></div>';
  }

  function renderEdit() {
    var w = state.workout || {};
    var cur = w.session_effort || 7;
    var rpeOpts = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (n) {
      return '<option value="' + n + '"' + (n === cur ? ' selected' : '') + '>' + n + ' · ' + RPE_LABELS[n] + '</option>';
    }).join('');
    var advanced = state.advanced
      ? '<textarea id="v2-str-json" class="rv-json-editor" rows="12" spellcheck="false">' + esc(state.jsonText) + '</textarea>' +
        (state.jsonError ? '<p class="rv-section-state" role="alert">' + esc(state.jsonError) + '</p>' : '')
      : '';
    return (
      '<header class="rv-drawer-head"><h2 id="v2-drawer-title">' + esc(w.id ? 'Edit session' : 'New strength session') + '</h2>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-str-close">Close</button></header>' +
      '<div class="v3-str-preview" id="v2-str-preview">' + previewHtml() + '</div>' +
      '<section class="v3-str-card v3-str-fields">' +
      '<label class="v3-str-field v3-str-field--wide"><span>Name</span><input id="v2-str-name" value="' + esc(w.name || 'Strength session') + '"></label>' +
      '<label class="v3-str-field"><span>Date</span><input id="v2-str-date" value="' + esc(fmtDate(w.workout_date)) + '" placeholder="1 Dec 2026"></label>' +
      '<label class="v3-str-field"><span>Duration (min)</span><input id="v2-str-dur" inputmode="numeric" value="' + esc(String(w.duration_seconds ? Math.round(w.duration_seconds / 60) : 52)) + '"></label>' +
      '<label class="v3-str-field"><span>RPE</span><select id="v2-str-rpe" class="v3-str-pill">' + rpeOpts + '</select></label>' +
      '</section>' +
      '<section class="v3-str-card"><h3>Exercises</h3>' +
      (state.suggestion.length && !state.exercises.length
        ? '<p class="v3-str-backfill">Notes name ' + esc(state.suggestion.join(', ')) + '. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v2-str-backfill">Turn notes into exercises</button></p>' : '') +
      '<div id="v2-str-exlist">' + state.exercises.map(exerciseCard).join('') + '</div>' +
      '<div class="v3-str-picker"><input id="v2-str-lib-q" placeholder="Search exercise library" autocomplete="off" role="combobox" aria-expanded="false">' +
      '<ul id="v2-str-lib-list" class="v3-str-lib" role="listbox" hidden></ul></div></section>' +
      '<label class="v3-str-card v3-str-field v3-str-field--wide"><span>Notes</span><textarea id="v2-str-notes" rows="2">' + esc(w.remarks || '') + '</textarea></label>' +
      '<details class="v3-str-card"' + (state.advanced ? ' open' : '') + ' id="v2-str-adv"><summary>Advanced</summary>' +
      '<p class="v3-str-sub">Raw exercise JSON. Edits here replace the form above.</p>' + advanced + '</details>' +
      '<footer class="rv-drawer-foot">' +
      '<button type="button" class="rv-btn rv-btn--primary" id="v2-str-save"' + (canSave() ? '' : ' disabled') + '>Save</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-str-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-str-template"' + (state.exercises.length ? '' : ' disabled') + '>Save as template</button>' +
      (w.id ? '<button type="button" class="rv-btn rv-btn--danger" id="v2-str-del">Delete</button>' : '') +
      '</footer>'
    );
  }

  function syncJson() {
    state.jsonText = JSON.stringify(toPayload(), null, 2);
    state.jsonError = null;
  }

  function readFields() {
    var w = state.workout || (state.workout = {});
    var n = document.getElementById('v2-str-name');
    var d = document.getElementById('v2-str-date');
    var u = document.getElementById('v2-str-dur');
    var r = document.getElementById('v2-str-rpe');
    var no = document.getElementById('v2-str-notes');
    if (n) w.name = n.value;
    if (d) { var iso = parseDate(d.value); if (iso) w.workout_date = iso; }
    if (u) w.duration_seconds = (parseInt(u.value, 10) || 0) * 60;
    if (r) w.session_effort = parseInt(r.value, 10);
    if (no) w.remarks = no.value;
  }

  function rerenderEdit() {
    readFields();
    syncJson();
    var e = els();
    e.body.innerHTML = renderEdit();
    bindEdit();
    scheduleDry();
  }

  function bindEdit() {
    var e = els();
    var b = e.body;
    b.querySelector('#v2-str-close').onclick = close;
    b.querySelector('#v2-str-cancel').onclick = close;
    ['#v2-str-name', '#v2-str-date', '#v2-str-dur', '#v2-str-rpe', '#v2-str-notes'].forEach(function (sel) {
      var el = b.querySelector(sel);
      if (!el) return;
      el.addEventListener('input', function () { readFields(); markDirty(); scheduleDry(); });
      el.addEventListener('change', function () {
        readFields(); markDirty(); scheduleDry();
        if (sel === '#v2-str-date') el.value = fmtDate((state.workout || {}).workout_date);
      });
    });
    b.querySelectorAll('.v3-str-set input').forEach(function (inp) {
      inp.addEventListener('input', function () {
        var row = inp.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets[+row.getAttribute('data-si')][inp.getAttribute('data-f')] = inp.value;
        syncJson(); markDirty(); scheduleDry();
      });
    });
    function act(attr, fn) {
      b.querySelectorAll('[' + attr + ']').forEach(function (btn) {
        btn.onclick = function () { fn(parseInt(btn.getAttribute(attr), 10), btn); markDirty(); rerenderEdit(); markDirty(); };
      });
    }
    act('data-add-set', function (ei) { state.exercises[ei].sets.push({ reps: '', kg: '', rest: '' }); });
    act('data-dup-set', function (ei) {
      var s = state.exercises[ei].sets; if (s.length) s.push(Object.assign({}, s[s.length - 1]));
    });
    act('data-rm-set', function () {});
    b.querySelectorAll('[data-rm-set]').forEach(function (btn) {
      btn.onclick = function () {
        var row = btn.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets.splice(+row.getAttribute('data-si'), 1);
        rerenderEdit(); markDirty();
      };
    });
    act('data-rm-ex', function (ei) { state.exercises.splice(ei, 1); renumberSections(); });
    act('data-group', function (ei) { groupWithPrevious(ei); });

    // Drag to reorder / group: dropping a card onto another joins its superset.
    var dragFrom = null;
    b.querySelectorAll('.v3-str-excard').forEach(function (card) {
      card.addEventListener('dragstart', function (ev) {
        dragFrom = +card.getAttribute('data-ei');
        if (ev.dataTransfer) { ev.dataTransfer.effectAllowed = 'move'; ev.dataTransfer.setData('text/plain', String(dragFrom)); }
      });
      card.addEventListener('dragover', function (ev) { ev.preventDefault(); });
      card.addEventListener('drop', function (ev) {
        ev.preventDefault();
        var to = +card.getAttribute('data-ei');
        if (dragFrom == null || dragFrom === to) return;
        var moved = state.exercises.splice(dragFrom, 1)[0];
        state.exercises.splice(to, 0, moved);
        dragFrom = null;
        renumberSections();
        rerenderEdit(); markDirty();
      });
    });

    // Library picker with search.
    var q = b.querySelector('#v2-str-lib-q');
    var list = b.querySelector('#v2-str-lib-list');
    var searchTimer = null;
    function addExercise(name) {
      state.exercises.push({ name: name, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] });
      rerenderEdit(); markDirty();
    }
    function paintLib(rows, term) {
      var items = rows.map(function (r) {
        return '<li role="option" data-name="' + esc(r.name) + '">' + esc(r.name) + '</li>';
      });
      if (term && !rows.some(function (r) { return r.name.toLowerCase() === term.toLowerCase(); })) {
        items.push('<li role="option" data-name="' + esc(term) + '" class="v3-str-lib-custom">Add “' + esc(term) + '”</li>');
      }
      list.innerHTML = items.join('');
      list.hidden = !items.length;
      q.setAttribute('aria-expanded', items.length ? 'true' : 'false');
      list.querySelectorAll('li').forEach(function (li) {
        li.onmousedown = function (ev) { ev.preventDefault(); addExercise(li.getAttribute('data-name')); };
      });
    }
    if (q) {
      q.addEventListener('input', function () {
        var term = q.value.trim();
        if (searchTimer) clearTimeout(searchTimer);
        if (!term) { list.hidden = true; return; }
        searchTimer = setTimeout(function () {
          fetch('/api/exercises/library-search?q=' + encodeURIComponent(term), { credentials: 'include' })
            .then(function (r) { return r.ok ? r.json() : []; })
            .then(function (rows) { paintLib(rows, term); })
            .catch(function () { paintLib([], term); });
        }, 150);
      });
      q.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' && q.value.trim()) {
          ev.preventDefault();
          var first = list.querySelector('li');
          addExercise(first ? first.getAttribute('data-name') : q.value.trim());
        }
      });
    }

    // Advanced JSON toggle.
    var adv = b.querySelector('#v2-str-adv');
    if (adv) adv.addEventListener('toggle', function () {
      if (adv.open === state.advanced) return;
      state.advanced = adv.open;
      rerenderEdit();
    });
    var ta = b.querySelector('#v2-str-json');
    if (ta) ta.addEventListener('input', function () {
      state.jsonText = ta.value;
      try {
        var parsed = JSON.parse(ta.value);
        if (!Array.isArray(parsed)) throw new Error('Root must be a list of exercises.');
        state.exercises = toModel(parsed);
        state.jsonError = null;
        validateAdvanced(ta.value);
        scheduleDry();
      } catch (err) {
        state.jsonError = 'That isn’t valid exercise JSON yet.';
      }
      markDirty();
      var save = document.getElementById('v2-str-save');
      if (save) save.disabled = !canSave();
    });

    var bf = b.querySelector('#v2-str-backfill');
    if (bf) bf.onclick = applyBackfill;
    var save = b.querySelector('#v2-str-save');
    if (save) save.onclick = saveWorkout;
    var tmpl = b.querySelector('#v2-str-template');
    if (tmpl) tmpl.onclick = saveAsTemplate;
    var del = b.querySelector('#v2-str-del');
    if (del) del.onclick = deleteWorkout;
  }

  // Server-side check of hand-edited JSON (limits, set shapes) — Advanced only.
  var validateTimer = null;
  function validateAdvanced(text) {
    if (validateTimer) clearTimeout(validateTimer);
    validateTimer = setTimeout(function () {
      fetch('/api/sessions/validate-exercises', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify({ text: text }),
      }).then(function (r) { return r.json(); }).then(function (p) {
        if (!state.advanced || state.jsonText !== text) return;
        state.jsonError = p.valid ? null : ((p.errors && p.errors[0] && p.errors[0].message) || 'Invalid exercises');
        var save = document.getElementById('v2-str-save');
        if (save) save.disabled = !canSave();
        var host = document.getElementById('v2-str-adv');
        var old = host && host.querySelector('[role=alert]');
        if (old) old.remove();
        if (state.jsonError && host) host.insertAdjacentHTML('beforeend', '<p class="rv-section-state" role="alert">' + esc(state.jsonError) + '</p>');
      }).catch(function () {});
    }, 400);
  }

  function applyBackfill() {
    if (!state.suggestion.length) return;
    state.exercises = state.suggestion.map(function (n) {
      return { name: n, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] };
    });
    if (state.viewOnly) { state.viewOnly = false; }
    dirty = true;
    state.suggestion = [];
    showDrawer();
    rerenderEdit();
    markDirty();
  }

  function render() {
    var e = els();
    if (!e.body) return;
    e.body.innerHTML = renderEdit();
    bindEdit();
    scheduleDry();
  }

  function bindEdit() {
    var e = els();
    var b = e.body;
    b.querySelector('#v2-str-close').onclick = close;
    b.querySelector('#v2-str-cancel').onclick = close;
    ['#v2-str-name', '#v2-str-date', '#v2-str-dur', '#v2-str-rpe', '#v2-str-notes'].forEach(function (sel) {
      var el = b.querySelector(sel);
      if (!el) return;
      el.addEventListener('input', function () { readFields(); markDirty(); scheduleDry(); });
      el.addEventListener('change', function () {
        readFields(); markDirty(); scheduleDry();
        if (sel === '#v2-str-date') el.value = fmtDate((state.workout || {}).workout_date);
      });
    });
    b.querySelectorAll('.v3-str-set input').forEach(function (inp) {
      inp.addEventListener('input', function () {
        var row = inp.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets[+row.getAttribute('data-si')][inp.getAttribute('data-f')] = inp.value;
        syncJson(); markDirty(); scheduleDry();
      });
    });
    function act(attr, fn) {
      b.querySelectorAll('[' + attr + ']').forEach(function (btn) {
        btn.onclick = function () { fn(parseInt(btn.getAttribute(attr), 10), btn); markDirty(); rerenderEdit(); markDirty(); };
      });
    }
    act('data-add-set', function (ei) { state.exercises[ei].sets.push({ reps: '', kg: '', rest: '' }); });
    act('data-dup-set', function (ei) {
      var s = state.exercises[ei].sets; if (s.length) s.push(Object.assign({}, s[s.length - 1]));
    });
    act('data-rm-set', function () {});
    b.querySelectorAll('[data-rm-set]').forEach(function (btn) {
      btn.onclick = function () {
        var row = btn.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets.splice(+row.getAttribute('data-si'), 1);
        rerenderEdit(); markDirty();
      };
    });
    act('data-rm-ex', function (ei) { state.exercises.splice(ei, 1); renumberSections(); });
    act('data-group', function (ei) { groupWithPrevious(ei); });

    // Drag to reorder / group: dropping a card onto another joins its superset.
    var dragFrom = null;
    b.querySelectorAll('.v3-str-excard').forEach(function (card) {
      card.addEventListener('dragstart', function (ev) {
        dragFrom = +card.getAttribute('data-ei');
        if (ev.dataTransfer) { ev.dataTransfer.effectAllowed = 'move'; ev.dataTransfer.setData('text/plain', String(dragFrom)); }
      });
      card.addEventListener('dragover', function (ev) { ev.preventDefault(); });
      card.addEventListener('drop', function (ev) {
        ev.preventDefault();
        var to = +card.getAttribute('data-ei');
        if (dragFrom == null || dragFrom === to) return;
        var moved = state.exercises.splice(dragFrom, 1)[0];
        state.exercises.splice(to, 0, moved);
        dragFrom = null;
        renumberSections();
        rerenderEdit(); markDirty();
      });
    });

    // Library picker with search.
    var q = b.querySelector('#v2-str-lib-q');
    var list = b.querySelector('#v2-str-lib-list');
    var searchTimer = null;
    function addExercise(name) {
      state.exercises.push({ name: name, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] });
      rerenderEdit(); markDirty();
    }
    function paintLib(rows, term) {
      var items = rows.map(function (r) {
        return '<li role="option" data-name="' + esc(r.name) + '">' + esc(r.name) + '</li>';
      });
      if (term && !rows.some(function (r) { return r.name.toLowerCase() === term.toLowerCase(); })) {
        items.push('<li role="option" data-name="' + esc(term) + '" class="v3-str-lib-custom">Add “' + esc(term) + '”</li>');
      }
      list.innerHTML = items.join('');
      list.hidden = !items.length;
      q.setAttribute('aria-expanded', items.length ? 'true' : 'false');
      list.querySelectorAll('li').forEach(function (li) {
        li.onmousedown = function (ev) { ev.preventDefault(); addExercise(li.getAttribute('data-name')); };
      });
    }
    if (q) {
      q.addEventListener('input', function () {
        var term = q.value.trim();
        if (searchTimer) clearTimeout(searchTimer);
        if (!term) { list.hidden = true; return; }
        searchTimer = setTimeout(function () {
          fetch('/api/exercises/library-search?q=' + encodeURIComponent(term), { credentials: 'include' })
            .then(function (r) { return r.ok ? r.json() : []; })
            .then(function (rows) { paintLib(rows, term); })
            .catch(function () { paintLib([], term); });
        }, 150);
      });
      q.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' && q.value.trim()) {
          ev.preventDefault();
          var first = list.querySelector('li');
          addExercise(first ? first.getAttribute('data-name') : q.value.trim());
        }
      });
    }

    // Advanced JSON toggle.
    var adv = b.querySelector('#v2-str-adv');
    if (adv) adv.addEventListener('toggle', function () {
      if (adv.open === state.advanced) return;
      state.advanced = adv.open;
      rerenderEdit();
    });
    var ta = b.querySelector('#v2-str-json');
    if (ta) ta.addEventListener('input', function () {
      state.jsonText = ta.value;
      try {
        var parsed = JSON.parse(ta.value);
        if (!Array.isArray(parsed)) throw new Error('Root must be a list of exercises.');
        state.exercises = toModel(parsed);
        state.jsonError = null;
        validateAdvanced(ta.value);
        scheduleDry();
      } catch (err) {
        state.jsonError = 'That isn’t valid exercise JSON yet.';
      }
      markDirty();
      var save = document.getElementById('v2-str-save');
      if (save) save.disabled = !canSave();
    });

    var bf = b.querySelector('#v2-str-backfill');
    if (bf) bf.onclick = applyBackfill;
    var save = b.querySelector('#v2-str-save');
    if (save) save.onclick = saveWorkout;
    var tmpl = b.querySelector('#v2-str-template');
    if (tmpl) tmpl.onclick = saveAsTemplate;
    var del = b.querySelector('#v2-str-del');
    if (del) del.onclick = deleteWorkout;
  }

  // Server-side check of hand-edited JSON (limits, set shapes) — Advanced only.
  var validateTimer = null;
  function validateAdvanced(text) {
    if (validateTimer) clearTimeout(validateTimer);
    validateTimer = setTimeout(function () {
      fetch('/api/sessions/validate-exercises', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify({ text: text }),
      }).then(function (r) { return r.json(); }).then(function (p) {
        if (!state.advanced || state.jsonText !== text) return;
        state.jsonError = p.valid ? null : ((p.errors && p.errors[0] && p.errors[0].message) || 'Invalid exercises');
        var save = document.getElementById('v2-str-save');
        if (save) save.disabled = !canSave();
        var host = document.getElementById('v2-str-adv');
        var old = host && host.querySelector('[role=alert]');
        if (old) old.remove();
        if (state.jsonError && host) host.insertAdjacentHTML('beforeend', '<p class="rv-section-state" role="alert">' + esc(state.jsonError) + '</p>');
      }).catch(function () {});
    }, 400);
  }

  function applyBackfill() {
    if (!state.suggestion.length) return;
    state.exercises = state.suggestion.map(function (n) {
      return { name: n, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] };
    });
    if (state.viewOnly) { state.viewOnly = false; }
    dirty = true;
    state.suggestion = [];
    showDrawer();
    rerenderEdit();
    markDirty();
  }

  function render() {
    var e = els();
    if (!e.body) return;
    e.body.innerHTML = renderEdit();
    bindEdit();
  }

  // ── persistence ────────────────────────────────────────────────────────────
  function saveAsTemplate() {
    readFields();
    if (!state.exercises.length) return;
    var w = state.workout || {};
    var fb = document.querySelector('.rv-drawer-foot');
    if (!state.templateName) {
      if (fb && global.V2InlineConfirm) {
        global.V2InlineConfirm.ask(fb, { message: 'Template name', input: w.name || 'My template', yes: 'Save', no: 'Cancel', danger: false }, function (v) {
          if (!v) return;
          state.templateName = v; saveAsTemplate(); state.templateName = null;
        });
      }
      return;
    }
    var name = state.templateName;
    if (!name) return;
    var csrf = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    csrf('/api/workout-templates', {
      method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name, exercises: toPayload(), session_type: 'strength', tss_estimate: w.tss != null ? w.tss : null }),
    }).then(function (r) { if (!r.ok) throw new Error('fail'); return r.json(); })
      .then(function (data) {
        if (data && data.id) {
          csrf('/api/workout-templates/' + encodeURIComponent(data.id) + '/touch', { method: 'POST', credentials: 'include' }).catch(function () {});
        }
        toast('Template saved');
      }).catch(function () { toast('Could not save template'); });
  }

  function patchBody() {
    var w = state.workout || {};
    return {
      name: (w.name || '').trim(),
      duration_seconds: w.duration_seconds || 0,
      session_effort: w.session_effort,
      remarks: w.remarks || '',
      exercises_json: toPayload(),
    };
  }

  function saveWorkout() {
    readFields();
    if (!canSave()) return;
    var w = state.workout || {};
    var isNew = !w.id;
    var saveBtn = document.getElementById('v2-str-save');
    if (saveBtn) saveBtn.disabled = true;
    if (isNew) {
      var postBody = patchBody();
      postBody.workout_date = w.workout_date;
      postBody.workout_type = w.workout_type || 'strength';
      var plannedId = state.plannedId || w.planned_id;
      return fetch('/api/workouts', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify(postBody),
      }).then(function (r) { if (!r.ok) throw new Error('Save failed'); return r.json(); })
        .then(function (nw) {
          if (!plannedId) return nw;
          return fetch('/api/planned-sessions/' + encodeURIComponent(plannedId) + '/match', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
            body: JSON.stringify({ workout_id: nw.id }),
          }).then(function () { return nw; });
        }).then(function (nw) {
          dirty = false; state.plannedId = null;
          toast('Saved');
          close();
          if (global.V2TrainingLogReload) global.V2TrainingLogReload();
          showSaved(nw.id);
        }).catch(function () { toast('Save failed'); if (saveBtn) saveBtn.disabled = false; });
    }
    return fetch('/api/workouts/' + w.id, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
      body: JSON.stringify(patchBody()),
    }).then(function (r) { if (!r.ok) throw new Error('Save failed'); return r.json(); })
      .then(function (nw) {
        dirty = false;
        toast('Saved');
        if (global.V2TrainingLogReload) global.V2TrainingLogReload();
        showSaved(nw.id);
      }).catch(function () { toast('Save failed'); if (saveBtn) saveBtn.disabled = false; });
  }

  function deleteWorkout() {
    if (!state.workout || !state.workout.id) return;
    if (!state.deleteOk) {
      var fb = document.querySelector('.rv-drawer-foot');
      if (fb && global.V2InlineConfirm) {
        global.V2InlineConfirm.ask(fb, { message: 'Delete this session?', yes: 'Delete', no: 'Keep' }, function () { state.deleteOk = true; deleteWorkout(); state.deleteOk = false; });
      }
      return;
    }
    fetch('/api/workouts/' + state.workout.id, { method: 'DELETE', credentials: 'include' }).then(function () {
      dirty = false;
      close();
      if (global.V2TrainingLogReload) global.V2TrainingLogReload();
    });
  }

  function loadWorkout(id) {
    return fetch('/api/workouts/' + id, { credentials: 'include' }).then(function (r) {
      if (!r.ok) throw new Error('load');
      return r.json();
    });
  }

  // After a save, hand back to the one session drawer (#2102).
  function showSaved(id) {
    if (global.V2SessionDrawer) global.V2SessionDrawer.open({ workoutId: id, kind: 'strength' });
  }

  function openEdit(idOrNull, defaults) {
    state.viewOnly = false;
    dirty = false;
    state.plannedId = null;
    state.advanced = false;
    state.dry = null;
    state.suggestion = [];
    showDrawer();
    var e = els();
    if (e.body) e.body.innerHTML = skeleton();
    if (idOrNull) {
      return loadWorkout(idOrNull).then(function (w) {
        state.workout = w;
        state.detail = w.strength_detail || null;
        state.suggestion = w.notes_exercise_suggestion || [];
        state.viewOnly = false;
        var src = (w.exercises_json && w.exercises_json.length) ? w.exercises_json
          : ((state.detail && state.detail.groups) || []).reduce(function (acc, g) {
            return acc.concat(g.exercises.map(function (c) { return { name: c.name, sets: c.sets, section_id: c.section_id, section_format: c.section_format, pair_label: c.pair_label }; }));
          }, []);
        state.exercises = toModel(src);
        syncJson();
        render();
        scheduleDry();
      }).catch(function () { toast('Could not load this session'); close(); });
    }
    state.workout = defaults || { name: 'Strength session', workout_date: global.AppCommon.todayISO(), session_effort: 7, duration_seconds: 52 * 60 };
    state.plannedId = defaults && defaults.planned_id ? defaults.planned_id : null;
    state.exercises = toModel(defaults && defaults.exercises_json ? defaults.exercises_json : []);
    syncJson();
    render();
    scheduleDry();
    return Promise.resolve();
  }

  global.V2StrengthDrawer = {
    openEdit: openEdit,
    close: close,
    MODE_KEY: MODE_KEY,
    isStrengthType: function (t) {
      t = (t || '').toLowerCase();
      return t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0 || t.indexOf('plyo') >= 0 || t.indexOf('mobility') >= 0;
    },
    // Exposed for tests / the phone Gym tab so both build the same structure.
    _toPayload: function (exercises) { state.exercises = toModel(exercises); return toPayload(); },
  };
})(window);
