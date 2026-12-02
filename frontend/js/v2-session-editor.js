(function (global) {
  'use strict';

  /** @type {'planned'|'logged'} */
  var SESSION_EDITOR_MODE_PLANNED = 'planned';
  var SESSION_EDITOR_MODE_LOGGED = 'logged';
  var LOGGED_DELEGATE_MARKER = 'v2-strength-editor-mode';

  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var state = { ctx: null, onSaved: null, prevFocus: null, lastOpts: null };

  function els() {
    return {
      backdrop: document.getElementById('v2-session-editor-backdrop'),
      drawer: document.getElementById('v2-session-editor'),
      body: document.getElementById('v2-session-editor-body'),
      closeBtn: document.getElementById('v2-session-editor-close'),
    };
  }

  function showDrawer() {
    var e = els();
    if (e.backdrop) {
      e.backdrop.hidden = false;
      e.backdrop.classList.add('is-open');
    }
    if (e.drawer) {
      e.drawer.hidden = false;
      e.drawer.classList.add('is-open');
      e.drawer.style.position = 'fixed';
      e.drawer.style.top = '0';
      e.drawer.style.right = '0';
      e.drawer.style.height = '100%';
      e.drawer.style.zIndex = '70';
      e.drawer.style.overflow = 'auto';
    }
    document.addEventListener('keydown', onKey);
    if (e.closeBtn) e.closeBtn.onclick = close;
    if (e.backdrop) e.backdrop.onclick = close;
  }

  function close() {
    var e = els();
    if (e.drawer) {
      e.drawer.classList.remove('is-open');
      e.drawer.hidden = true;
    }
    if (e.backdrop) {
      e.backdrop.classList.remove('is-open');
      e.backdrop.hidden = true;
    }
    document.removeEventListener('keydown', onKey);
    var prev = state.prevFocus;
    state.ctx = null;
    state.prevFocus = null;
    if (prev && prev.focus) {
      try { prev.focus(); } catch (err) { /* ignore */ }
    }
  }

  function onKey(ev) {
    if (ev.key === 'Escape') {
      ev.preventDefault();
      close();
    }
  }

  function fmtDay(iso) {
    var p = String(iso || '').split('-');
    if (p.length !== 3) return iso || '';
    var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var wd = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
    return wd + ' ' + parseInt(p[2], 10) + ' ' + months[+p[1] - 1];
  }

  function weekDays(weekStart) {
    var out = [];
    var p = String(weekStart || '').split('-');
    if (p.length !== 3) return out;
    var t = Date.UTC(+p[0], +p[1] - 1, +p[2]);
    for (var i = 0; i < 7; i++) {
      var d = new Date(t + i * 86400000);
      var iso = d.toISOString().slice(0, 10);
      out.push({ iso: iso, label: fmtDay(iso) });
    }
    return out;
  }

  function liveTss(ctx) {
    var st = ensureBlocks(ctx.structure || {});
    if (st.target_tss != null && st.target_tss !== '') return Math.round(Number(st.target_tss) || 0);
    var min = Number(st.duration_minutes || ctx.duration_min || 0);
    var reps = 0;
    (st.sections || []).forEach(function (sec) {
      var p = sec.params || {};
      if ((sec.type || '') === 'interval') {
        reps += (Number(p.reps) || 0) * (Number(p.work_min) || 0);
        min = Math.max(min, reps + (Number(p.reps) || 0) * (Number(p.rest_min) || 0) + 20);
      }
    });
    var rpe = Number(ctx.rpe || 5);
    if (!min) min = 40;
    return Math.round(min * (rpe / 10) * (rpe / 10) * 100 / 60);
  }

  function liveKm(ctx) {
    var st = ensureBlocks(ctx.structure || {});
    if (st.distance_km != null) return Math.round(Number(st.distance_km) * 10) / 10;
    return null;
  }

  function renderRules(ctx) {
    var rules = (ctx.rules && ctx.rules.results) || [];
    if (!rules.length) return '<p class="rv-subtitle">No rule warnings for this day.</p>';
    return rules.map(function (r) {
      var col = r.level === 'block' ? '#b91c1c' : '#b45309';
      return '<p class="rv-subtitle" style="color:' + col + '">' + esc(r.message || r.rule_id) + '</p>';
    }).join('');
  }

  function renderLibrary(ctx) {
    return (ctx.library || []).map(function (ex) {
      var dis = ex.blocked ? ' disabled aria-disabled="true" tabindex="-1"' : '';
      var reason = ex.blocked ? ' title="' + esc(ex.block_reason || 'Blocked by plan rules') + '"' : '';
      var delta = ex.week_delta_tss != null ? ('+' + ex.week_delta_tss + ' wk') : '';
      return (
        '<button type="button" class="v3-se-lib-item v2-lib-pick" data-name="' + esc(ex.name) + '"' +
        dis + reason + '>' +
        '<span>' + esc(ex.name) + '</span><span>' + esc(delta) + '</span></button>'
      );
    }).join('');
  }

  function ensureBlocks(structure) {
    structure = Object.assign({}, structure || {});
    if (!structure.sections || !structure.sections.length) {
      structure.sections = [{ type: 'straight', params: {}, exercises: structure.exercises || [] }];
    }
    return structure;
  }

  function renderBlocks(structure) {
    return (structure.sections || []).map(function (sec, si) {
      var typ = sec.type || 'straight';
      var p = sec.params || {};
      var intervalRow = typ === 'interval'
        ? '<div class="rv-row" style="gap:8px;flex-wrap:wrap">' +
          '<label class="rv-subtitle">reps <input class="rv-input" style="width:64px" data-int-reps="' + si + '" value="' + esc(String(p.reps || 3)) + '"></label>' +
          '<span>×</span>' +
          '<label class="rv-subtitle">min <input class="rv-input" style="width:64px" data-int-work="' + si + '" value="' + esc(String(p.work_min || 10)) + '"></label>' +
          '<label class="rv-subtitle">rest <input class="rv-input" style="width:64px" data-int-rest="' + si + '" value="' + esc(String(p.rest_min || 2)) + '"></label>' +
          '<label class="rv-subtitle">pace/power <input class="rv-input" style="width:90px" data-int-pace="' + si + '" value="' + esc(p.target || p.target_pace || '') + '"></label>' +
          '</div>'
        : '';
      var ex = (sec.exercises || []).map(function (x, xi) {
        var sets = x.sets;
        var set0 = (Array.isArray(sets) && sets[0]) ? sets[0] : {};
        var nSets = Array.isArray(sets) ? sets.length : (x.sets || 3);
        var reps = set0.reps != null ? set0.reps : (x.reps || 10);
        var kg = set0.kg != null ? set0.kg : x.kg;
        return '<div class="rv-row" style="gap:8px;flex-wrap:wrap">' +
          '<span>⋮</span><input class="rv-input" data-ex-name="' + si + '-' + xi + '" value="' + esc(x.name || '') + '">' +
          '<span class="rv-subtitle">' + esc(String(nSets)) + ' × ' + esc(String(reps)) +
          (kg != null ? ' @ ' + esc(String(kg)) + ' kg' : '') + '</span>' +
          '<button type="button" class="rv-btn rv-btn--secondary" data-rm-ex="' + si + '-' + xi + '">Remove</button></div>';
      }).join('');
      return '<div class="v3-se-block v3-se-block--' + esc(typ) + '">' +
        '<div class="rv-row"><select data-sec-type="' + si + '">' +
        ['straight', 'superset', 'emom', 'interval', 'hold', 'circuit'].map(function (k) {
          return '<option' + (k === typ ? ' selected' : '') + '>' + k + '</option>';
        }).join('') + '</select>' +
        '<span class="rv-subtitle">' + esc(typ.toUpperCase()) + '</span></div>' +
        intervalRow +
        ex +
        '<button type="button" class="rv-btn rv-btn--secondary" data-add-ex="' + si + '">+ Exercise</button></div>';
    }).join('');
  }

  function render(ctx) {
    var e = els();
    if (!e.body) return;
    ctx.structure = ensureBlocks(ctx.structure);
    var t = ctx.tiles || {};
    var kind = (ctx.session_type || 'run').toLowerCase();
    var chips =
      '<span class="rv-chip">PLANNED</span>' +
      '<span class="rv-chip">' + esc((ctx.plan_source || 'support').toUpperCase()) + '</span>';
    var weekTgt = t.week_target != null ? Math.round(t.week_target) : 0;
    var weekPl = t.week_planned != null ? Math.round(t.week_planned) : 0;
    var sessTss = liveTss(ctx);
    var km = liveKm(ctx);
    var mins = (ctx.structure && ctx.structure.duration_minutes) || ctx.duration_min || '';
    var rules = ((ctx.rules && ctx.rules.results) || []).map(function (r) {
      var chip = r.level === 'block' ? 'v3-chip-q' : 'v3-chip-c';
      return '<div class="v3-se-rule"><span class="' + chip + '">' + (r.level === 'block' ? 'Warn' : 'Ok') + '</span>' +
        '<span class="rv-subtitle">' + esc(r.message || r.rule_id) + '</span></div>';
    }).join('') || '<p class="rv-subtitle">No warnings for this day.</p>';
    var days = weekDays(ctx.week_start || ctx.planned_date);
    var dayOpts = '<option value="">Pick a day</option>' + days.map(function (d) {
      return '<option value="' + esc(d.iso) + '"' + (d.iso === ctx.planned_date ? ' selected' : '') + '>' + esc(d.label) + '</option>';
    }).join('');
    var kinds = ['run', 'strength', 'plyo', 'mobility'];
    var kindBtns = kinds.map(function (k) {
      return '<button type="button" class="v3-sg' + (k === kind ? ' on' : '') + '" data-kind="' + k + '">' +
        (k === 'run' ? 'Run' : k === 'strength' ? 'Strength' : k === 'plyo' ? 'Plyo' : 'Mobility') + '</button>';
    }).join('');
    e.body.innerHTML =
      '<div class="v3-se">' +
      '<header class="v3-se-head"><div><span class="v3-drawer-title" id="v2-session-editor-title">Plan session</span>' +
      '<div class="v3-se-chips">' + chips + '</div></div></header>' +
      '<div class="v3-se-body">' +
      '<label class="v3-f">Title<input class="v3-in" id="v2-se-name" value="' + esc(ctx.name || '') + '"></label>' +
      '<div class="v3-se-meta">' +
      '<div class="v3-f">Type<div class="v3-seg">' + kindBtns + '</div></div>' +
      '<label class="v3-f">Day<select class="v3-in" id="v2-se-day">' + dayOpts + '</select></label></div>' +
      '<div class="v3-se-tiles">' +
      '<div class="v3-se-tile"><i>Session</i><b id="v2-se-live-tss">' + esc(String(sessTss)) + '</b><span>TSS</span></div>' +
      '<div class="v3-se-tile"><i>Duration</i><b id="v2-se-live-min">' + esc(String(mins || '—')) + '</b><span>min</span></div>' +
      '<div class="v3-se-tile"><i>Distance</i><b id="v2-se-live-km">' + esc(km != null ? String(km) : '—') + '</b><span>km</span></div>' +
      '<div class="v3-se-tile"><i>Week</i><b>' + esc(String(weekPl)) + '/' + esc(String(weekTgt)) + '</b><span>planned</span></div>' +
      '</div>' +
      '<section class="v3-sec"><span class="rv-label">Rules for this day</span>' + rules + '</section>' +
      '<div class="v3-seg"><button type="button" class="v3-sg on" data-kind-tab="form">Form</button>' +
      '<button type="button" class="v3-sg" data-kind-tab="json">JSON</button></div>' +
      '<section class="v3-sec" id="v2-se-blocks"><span class="rv-label">Blocks</span>' + renderBlocks(ctx.structure) +
      '<div class="v3-se-add">' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-add-kind="straight">Warm-up</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-add-kind="interval">Repeats</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-add-kind="straight">Cool-down</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-add-kind="superset">Superset</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-se-add-block">+ Block</button></div></section>' +
      '<pre class="rv-mono v3-se-json" id="v2-se-json" hidden>' + esc(JSON.stringify(ctx.structure, null, 2)) + '</pre>' +
      '<label class="v3-f">Notes<textarea class="v3-in v3-se-notes" id="v2-se-notes" rows="3">' + esc(ctx.notes || '') + '</textarea></label>' +
      '<section class="v3-sec"><span class="rv-label">Add from library</span>' +
      '<input class="v3-in" id="v2-se-lib-search" placeholder="Search">' +
      '<div class="v3-se-lib" id="v2-se-library">' + renderLibrary(ctx) + '</div></section>' +
      '</div>' +
      '<footer class="v3-se-foot">' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-se-del">Delete</button>' +
      '<span class="v3-se-foot-r">' +
      '<button type="button" class="v3-lk" id="v2-se-tpl">Save as template</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-se-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn" id="v2-se-save">Save</button></span></footer></div>';

    e.body.querySelector('#v2-se-cancel').onclick = close;
    e.body.querySelector('#v2-se-save').onclick = save;
    var addBlk = e.body.querySelector('#v2-se-add-block');
    if (addBlk) addBlk.onclick = function () {
      var st = ensureBlocks(ctx.structure);
      st.sections.push({ type: 'straight', params: {}, exercises: [] });
      ctx.structure = st;
      render(ctx);
    };
    e.body.querySelectorAll('[data-kind-tab]').forEach(function (b) {
      b.onclick = function () {
        var json = document.getElementById('v2-se-json');
        var blocks = document.getElementById('v2-se-blocks');
        var on = b.getAttribute('data-kind-tab') === 'json';
        if (json) json.hidden = !on;
        if (blocks) blocks.hidden = on;
        e.body.querySelectorAll('[data-kind-tab]').forEach(function (x) {
          x.classList.toggle('on', x === b);
        });
      };
    });
    e.body.querySelectorAll('[data-add-ex]').forEach(function (b) {
      b.onclick = function () {
        var si = parseInt(b.getAttribute('data-add-ex'), 10);
        var st = ensureBlocks(ctx.structure);
        st.sections[si].exercises = (st.sections[si].exercises || []).concat([{ name: 'New', sets: 3, reps: 10 }]);
        ctx.structure = st;
        render(ctx);
      };
    });
    e.body.querySelectorAll('[data-rm-ex]').forEach(function (b) {
      b.onclick = function () {
        var p = b.getAttribute('data-rm-ex').split('-');
        var st = ensureBlocks(ctx.structure);
        st.sections[parseInt(p[0], 10)].exercises.splice(parseInt(p[1], 10), 1);
        ctx.structure = st;
        render(ctx);
      };
    });
    e.body.querySelectorAll('[data-sec-type]').forEach(function (sel) {
      sel.onchange = function () {
        var st = ensureBlocks(ctx.structure);
        st.sections[parseInt(sel.getAttribute('data-sec-type'), 10)].type = sel.value;
        ctx.structure = st;
        render(ctx);
      };
    });
    function bumpLive() {
      var st = ensureBlocks(ctx.structure);
      var tssEl = document.getElementById('v2-se-live-tss');
      var minEl = document.getElementById('v2-se-live-min');
      var kmEl = document.getElementById('v2-se-live-km');
      if (tssEl) tssEl.textContent = String(liveTss(ctx));
      if (minEl) minEl.textContent = String(st.duration_minutes || ctx.duration_min || '—');
      var km = liveKm(ctx);
      if (kmEl) kmEl.textContent = km != null ? String(km) : '—';
    }
    e.body.querySelectorAll('[data-int-reps],[data-int-work],[data-int-rest],[data-int-pace]').forEach(function (inp) {
      inp.oninput = function () {
        var st = ensureBlocks(ctx.structure);
        var i = parseInt(inp.getAttribute('data-int-reps') || inp.getAttribute('data-int-work') || inp.getAttribute('data-int-rest') || inp.getAttribute('data-int-pace'), 10);
        st.sections[i].params = st.sections[i].params || {};
        if (inp.hasAttribute('data-int-reps')) st.sections[i].params.reps = Number(inp.value) || 0;
        if (inp.hasAttribute('data-int-work')) st.sections[i].params.work_min = Number(inp.value) || 0;
        if (inp.hasAttribute('data-int-rest')) st.sections[i].params.rest_min = Number(inp.value) || 0;
        if (inp.hasAttribute('data-int-pace')) st.sections[i].params.target = inp.value;
        var reps = Number(st.sections[i].params.reps || 0);
        var work = Number(st.sections[i].params.work_min || 0);
        st.duration_minutes = reps * work + reps * Number(st.sections[i].params.rest_min || 0) + 20;
        st.target_tss = liveTss(Object.assign({}, ctx, { structure: st }));
        ctx.structure = st;
        bumpLive();
      };
    });
    e.body.querySelectorAll('[data-kind]').forEach(function (b) {
      b.onclick = function () {
        ctx.session_type = b.getAttribute('data-kind');
        render(ctx);
      };
    });
    e.body.querySelectorAll('[data-add-kind]').forEach(function (b) {
      b.onclick = function () {
        var st = ensureBlocks(ctx.structure);
        var kind = b.getAttribute('data-add-kind') || 'straight';
        var sec = { type: kind, params: {}, exercises: [] };
        if (kind === 'interval') sec.params = { reps: 3, work_min: 10, rest_min: 2 };
        st.sections.push(sec);
        ctx.structure = st;
        render(ctx);
      };
    });
    var daySel = e.body.querySelector('#v2-se-day');
    if (daySel) daySel.onchange = function () { ctx.planned_date = daySel.value; };
    var notes = e.body.querySelector('#v2-se-notes');
    if (notes) notes.oninput = function () { ctx.notes = notes.value; };
    var first = e.body.querySelector('#v2-se-name');
    if (first) first.focus();
    var del = e.body.querySelector('#v2-se-del');
    if (del) del.onclick = function () {
      if (!ctx.session_id) { close(); return; }
      if (!confirm('Delete this planned session?')) return;
      fetch('/api/planned-sessions/' + encodeURIComponent(ctx.session_id), { method: 'DELETE', credentials: 'include' })
        .then(function () { if (state.onSaved) state.onSaved(); close(); });
    };
    var search = e.body.querySelector('#v2-se-lib-search');
    if (search) search.oninput = function () {
      var q = search.value.toLowerCase();
      e.body.querySelectorAll('.v2-lib-pick').forEach(function (btn) {
        btn.hidden = btn.getAttribute('data-name').toLowerCase().indexOf(q) < 0;
      });
    };
    e.body.querySelectorAll('.v2-lib-pick').forEach(function (btn) {
      btn.onclick = function (ev) {
        if (btn.disabled || btn.getAttribute('aria-disabled') === 'true') {
          ev.preventDefault();
          return;
        }
        var n = btn.getAttribute('data-name');
        if (!n) return;
        var structure = Object.assign({}, ctx.structure || {});
        var exercises = structure.exercises ? structure.exercises.slice() : [];
        exercises.push({ name: n, sets: 3, reps: '10' });
        structure.exercises = exercises;
        reloadContext(Object.assign({}, ctx, { structure: structure, name: e.body.querySelector('#v2-se-name').value }));
      };
      btn.onkeydown = function (ev) {
        if ((ev.key === 'Enter' || ev.key === ' ') && (btn.disabled || btn.getAttribute('aria-disabled') === 'true')) {
          ev.preventDefault();
        }
      };
    });
  }

  function reloadContext(partial) {
    var q =
      '?planned_date=' + encodeURIComponent(partial.planned_date) +
      '&week_start=' + encodeURIComponent(partial.week_start);
    if (partial.session_id) q += '&session_id=' + encodeURIComponent(partial.session_id);
    var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
      ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'include' }, o || {})); };
    fetchFn('/api/plan/revamp-planned-editor/context' + q, { credentials: 'include' })
      .then(function (r) {
        if (!r.ok) throw new Error('Could not load editor (' + r.status + ')');
        return r.json();
      })
      .then(function (ctx) {
        ctx.structure = partial.structure || ctx.structure;
        ctx.name = partial.name || ctx.name;
        state.ctx = ctx;
        render(ctx);
      })
      .catch(function (e) {
        if (window.RevampUI && window.RevampUI.showToast) {
          window.RevampUI.showToast(e.message || 'Could not load session editor');
        }
      });
  }

  function save() {
    var ctx = state.ctx;
    if (!ctx) return;
    var e = els();
    var name = e.body && e.body.querySelector('#v2-se-name') ? e.body.querySelector('#v2-se-name').value : ctx.name;
    var dayEl = e.body && e.body.querySelector('#v2-se-day');
    var notesEl = e.body && e.body.querySelector('#v2-se-notes');
    var structure = ensureBlocks(ctx.structure || {});
    structure.target_tss = liveTss(ctx);
    var payload = {
      planned_date: (dayEl && dayEl.value) || ctx.planned_date,
      session_type: ctx.session_type || 'run',
      name: name,
      notes: notesEl ? notesEl.value : ctx.notes,
      structure: structure,
      plan_source: ctx.plan_source === 'coach' ? 'coach' : 'user',
    };
    if (!payload.planned_date) {
      if (e.body) {
        var alert = document.createElement('p');
        alert.className = 'rv-subtitle';
        alert.setAttribute('role', 'alert');
        alert.textContent = 'Pick a day before saving.';
        e.body.insertBefore(alert, e.body.firstChild);
      }
      return;
    }
    var req = ctx.session_id
      ? fetch('/api/planned-sessions/' + encodeURIComponent(ctx.session_id), {
        method: 'PATCH',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      : fetch('/api/planned-sessions', {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
    req.then(function (r) {
      if (!r.ok) throw new Error('Could not save (' + r.status + ')');
      return r.json();
    }).then(function () {
      if (state.onSaved) state.onSaved();
      close();
    }).catch(function (err) {
      if (e.body) {
        e.body.insertAdjacentHTML('afterbegin', '<p class="rv-subtitle" role="alert">' + esc(err.message || 'Could not save') + '</p>');
      }
    });
  }

  function loadingHtml() {
    return '<div class="v3-se">' +
      '<header class="v3-se-head"><span class="v3-drawer-title" id="v2-session-editor-title">Plan session</span></header>' +
      '<div class="v3-se-loading" role="status" aria-live="polite">' +
      '<span class="v3-se-spin" aria-hidden="true"></span>' +
      '<span>Loading session</span></div></div>';
  }

  function openPlanned(opts) {
    state.onSaved = opts.onSaved || null;
    state.prevFocus = document.activeElement;
    state.lastOpts = opts;
    var e0 = els();
    if (e0.body) e0.body.innerHTML = loadingHtml();
    showDrawer();
    var planned = opts.plannedDate || opts.weekStart || '';
    var q =
      '?planned_date=' + encodeURIComponent(planned) +
      '&week_start=' + encodeURIComponent(opts.weekStart || planned);
    if (opts.sessionId) q += '&session_id=' + encodeURIComponent(opts.sessionId);
    var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
      ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'include' }, o || {})); };
    fetchFn('/api/plan/revamp-planned-editor/context' + q, { credentials: 'include' })
      .then(function (r) {
        if (!r.ok) throw new Error('Could not open editor (' + r.status + ')');
        return r.json();
      })
      .then(function (ctx) {
        ctx.week_start = ctx.week_start || opts.weekStart;
        if (!opts.plannedDate) ctx.planned_date = ctx.planned_date || '';
        if (!ctx.session_type) ctx.session_type = 'run';
        state.ctx = ctx;
        render(ctx);
      })
      .catch(function (err) {
        showDrawer();
        var elsNow = els();
        if (elsNow.body) {
          elsNow.body.innerHTML =
            '<div class="v3-se"><header class="v3-se-head"><span class="v3-drawer-title" id="v2-session-editor-title">Plan session</span></header>' +
            '<div class="v3-se-loading"><p class="rv-subtitle" role="alert">' + esc(err.message || 'Could not open session editor') +
            '</p><div class="v3-se-add"><button type="button" class="rv-btn" id="v3-se-retry">Retry</button>' +
            '<button type="button" class="rv-btn rv-btn--secondary" id="v3-se-close">Close</button></div></div></div>';
          var retry = elsNow.body.querySelector('#v3-se-retry');
          if (retry) retry.onclick = function () { openPlanned(opts); };
          var c = elsNow.body.querySelector('#v3-se-close');
          if (c) c.onclick = close;
        }
      });
  }

  function openLogged(opts) {
    if (global.V2StrengthDrawer && global.V2StrengthDrawer.openEdit) {
      global.V2StrengthDrawer.openEdit(opts.workoutId);
      return;
    }
    if (global.V2StrengthDrawer && global.V2StrengthDrawer.openView) {
      global.V2StrengthDrawer.openView(opts.workoutId);
    }
  }

  global.V2SessionEditor = {
    MODES: { PLANNED: SESSION_EDITOR_MODE_PLANNED, LOGGED: SESSION_EDITOR_MODE_LOGGED },
    LOGGED_DELEGATE_MARKER: LOGGED_DELEGATE_MARKER,
    openPlanned: openPlanned,
    openLogged: openLogged,
    close: close,
  };
})(window);