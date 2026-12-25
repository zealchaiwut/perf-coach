/* #2261 Blocked dates: one shared range list + in-page calendar popover (no browser dialogs).
   BlockedDates.html(ranges)           -> list markup (chips + "+ Add dates")
   BlockedDates.bind(root, opts)       -> wires it; opts:
     get()                -> current ranges array
     validate(ranges)     -> Promise<{ok, error}>   (server owns the rules, 422 shown inline)
     commit(ranges)       -> called with the new list once validated (or on remove)
     races()              -> [{race_date}] marked on the calendar
     today()              -> ISO date (defaults to the browser's today)
   Keyboard in the calendar: arrows move the day, Enter picks, Esc closes. */
(function (global) {
  'use strict';
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var LABELS_DEFAULT = ['Travel', 'Sick', 'Work', 'Other'];
  var MODES = { easy: 'Easy only', none: 'No training' };

  function esc(s) { return global.AppCommon.escapeHtml(s == null ? '' : s); }
  function iso(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function parse(s) { var p = String(s).slice(0, 10).split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function addDays(s, n) { var d = parse(s); d.setDate(d.getDate() + n); return iso(d); }
  function fmt(s) { var d = parse(s); return d.getDate() + ' ' + MONTHS[d.getMonth()]; }
  function modeOf(r) { return r.mode === 'easy' ? 'easy' : 'none'; }
  function mondayOf(s) { var d = parse(s); var off = (d.getDay() + 6) % 7; d.setDate(d.getDate() - off); return iso(d); }

  function html(ranges, today, o) {
    o = o || {};
    var t = o.keepPast ? '0000-00-00' : (today || iso(new Date()));
    var live = (ranges || []).map(function (r, i) { return { r: r, i: i }; }).filter(function (x) { return String(x.r.end).slice(0, 10) >= t; });
    return '<div class="bd" data-bd>' +
      '<div class="bd-list">' + live.map(function (x) {
        return '<span class="bd-chip"><button type="button" class="bd-edit" data-bd-edit="' + x.i + '" aria-label="Edit ' + esc(x.r.label || 'Blocked') + '">' +
          '<b>' + esc(x.r.label || o.defaultLabel || 'Blocked') + '</b> · ' + esc(fmt(String(x.r.start)) + ' – ' + fmt(String(x.r.end))) + (o.modes === false ? '' : ' · ' + MODES[modeOf(x.r)]) + '</button>' +
          '<button type="button" class="rv-btn rv-btn--icon" data-bd-del="' + x.i + '" aria-label="Remove ' + esc(x.r.label || 'Blocked') + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span>';
      }).join('') + '<button type="button" class="rv-btn rv-btn--secondary bd-add" data-bd-add>' + esc(o.addText || '+ Add dates') + '</button></div>' +
      '<div class="bd-host" data-bd-host></div></div>';
  }

  function bind(root, opts) {
    var LABELS = opts.labels || LABELS_DEFAULT, MODELESS = opts.modes === false;
    var wrap = root.querySelector('[data-bd]');
    if (!wrap) return null;
    var host = wrap.querySelector('[data-bd-host]');
    var today = (opts.today && opts.today()) || iso(new Date());
    var st = null;

    function close() { st = null; host.innerHTML = ''; if (opts.onClose) opts.onClose(); }

    function paint(focusDay) {
      if (!st) return;
      var races = {};
      ((opts.races && opts.races()) || []).forEach(function (r) { if (r && r.race_date) races[String(r.race_date).slice(0, 10)] = 1; });
      var curWeek = mondayOf(today);
      var months = [0, 1].map(function (k) {
        var first = parse(st.month); first.setMonth(first.getMonth() + k, 1);
        var lead = (first.getDay() + 6) % 7;
        var n = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
        var cells = '';
        for (var z = 0; z < lead; z++) cells += '<span></span>';
        for (var d = 1; d <= n; d++) {
          var c = new Date(first.getFullYear(), first.getMonth(), d), s = iso(c);
          var lo = st.start, hi = st.end || st.start;
          if (hi && lo && hi < lo) { var tmp = lo; lo = hi; hi = tmp; }
          var inr = lo && s >= lo && s <= hi;
          var cls = 'bd-day' + (inr ? ' on' : '') + (mondayOf(s) === curWeek ? ' wk' : '') + (s === today ? ' today' : '');
          cells += '<button type="button" class="' + cls + '" data-bd-day="' + s + '" tabindex="' + (s === st.cursor ? 0 : -1) + '"' +
            (races[s] ? ' title="Race day"' : '') + ' aria-label="' + esc(fmt(s)) + (races[s] ? ', race day' : '') + '"' +
            (inr ? ' aria-pressed="true"' : '') + '>' + d + (races[s] ? '<i class="bd-race" aria-hidden="true"></i>' : '') + '</button>';
        }
        return '<div class="bd-month"><b>' + MONTHS[first.getMonth()] + ' ' + first.getFullYear() + '</b>' +
          '<div class="bd-grid"><em>M</em><em>T</em><em>W</em><em>T</em><em>F</em><em>S</em><em>S</em>' + cells + '</div></div>';
      }).join('');
      var isFree = !opts.labels && LABELS.indexOf(st.label) < 0;
      host.innerHTML = '<div class="bd-pop" role="dialog" aria-label="Blocked dates">' +
        '<div class="bd-nav"><button type="button" class="rv-btn rv-btn--icon" data-bd-nav="-1" aria-label="Earlier months">‹</button>' +
        '<span class="rv-subtitle">' + (st.start ? (st.end ? fmt(st.start) + ' – ' + fmt(st.end) : 'Now click the last day') : 'Click the first day') + '</span>' +
        '<button type="button" class="rv-btn rv-btn--icon" data-bd-nav="1" aria-label="Later months">›</button></div>' +
        '<div class="bd-months">' + months + '</div>' +
        '<div class="bd-row">' + LABELS.map(function (l) {
          return '<button type="button" class="v3-chip-c bd-chipbtn' + (st.label === l ? ' on' : '') + '" data-bd-label="' + l + '">' + l + '</button>';
        }).join('') + (opts.labels ? '' : '<input class="rv-input bd-free" data-bd-free maxlength="30" placeholder="Other label" aria-label="Label" value="' + (isFree ? esc(st.label) : '') + '">') + '</div>' +
        (MODELESS ? '' : '<div class="bd-row">' + Object.keys(MODES).map(function (m) {
          return '<button type="button" class="v3-chip-c bd-chipbtn' + (st.mode === m ? ' on' : '') + '" data-bd-mode="' + m + '">' + MODES[m] + '</button>';
        }).join('') + '</div>') +
        '<div class="bd-err" data-bd-err role="alert"' + (st.error ? '' : ' hidden') + '>' + esc(st.error || '') + '</div>' +
        '<div class="bd-row bd-foot"><button type="button" class="rv-btn rv-btn--secondary" data-bd-cancel>Cancel</button>' +
         (st.index != null ? '<button type="button" class="rv-btn rv-btn--secondary bd-remove" data-bd-remove>Remove</button>' : '') +
        '<button type="button" class="rv-btn" data-bd-save' + (st.start ? '' : ' disabled') + '>Save</button></div></div>';
      wire();
      if (focusDay) { var el = host.querySelector('[data-bd-day="' + focusDay + '"]'); if (el) el.focus(); }
    }

    function pick(s) {
      if (!st.start || st.end) { st.start = s; st.end = null; }
      else if (s < st.start) { st.end = st.start; st.start = s; }
      else st.end = s;
      st.cursor = s;
      st.error = '';
      paint(s);
    }

    function moveCursor(delta) {
      var next = addDays(st.cursor, delta);
      st.cursor = next;
      var m0 = parse(st.month), m1 = new Date(m0.getFullYear(), m0.getMonth() + 1, 1), nd = parse(next);
      if (nd < m0) st.month = iso(new Date(nd.getFullYear(), nd.getMonth(), 1));
      else if (nd >= new Date(m1.getFullYear(), m1.getMonth() + 1, 1)) st.month = iso(new Date(nd.getFullYear(), nd.getMonth() - 1, 1));
      paint(next);
    }

    function wire() {
      var pop = host.querySelector('.bd-pop');
      pop.onkeydown = function (e) {
        if (e.key === 'Escape') { e.stopPropagation(); close(); var a = wrap.querySelector('[data-bd-add]'); if (a) a.focus(); return; }
        var t = e.target;
        if (!(t && t.getAttribute && t.getAttribute('data-bd-day'))) return;
        var d = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
        if (d) { e.preventDefault(); moveCursor(d); }
        else if (e.key === 'Enter') { e.preventDefault(); pick(t.getAttribute('data-bd-day')); }
      };
      pop.querySelectorAll('[data-bd-day]').forEach(function (b) { b.onclick = function () { pick(b.getAttribute('data-bd-day')); }; });
      pop.querySelectorAll('[data-bd-nav]').forEach(function (b) {
        b.onclick = function () { var m = parse(st.month); m.setMonth(m.getMonth() + parseInt(b.getAttribute('data-bd-nav'), 10), 1); st.month = iso(m); paint(); };
      });
      pop.querySelectorAll('[data-bd-label]').forEach(function (b) { b.onclick = function () { st.label = b.getAttribute('data-bd-label'); paint(); }; });
      pop.querySelectorAll('[data-bd-mode]').forEach(function (b) { b.onclick = function () { st.mode = b.getAttribute('data-bd-mode'); paint(); }; });
      var free = pop.querySelector('[data-bd-free]');
      if (free) free.oninput = function () { st.label = free.value; };
      pop.querySelector('[data-bd-cancel]').onclick = close;
      var rm = pop.querySelector('[data-bd-remove]');
      if (rm) rm.onclick = function () {
        var i = st.index;
        close();
        opts.commit((opts.get() || []).filter(function (_, j) { return j !== i; }), { op: 'remove', index: i });
      };
      pop.querySelector('[data-bd-save]').onclick = save;
    }

    function save() {
      if (!st.start) return;
      var lab = String(st.label || '').trim() || (opts.labels ? opts.labels[0] : 'Travel');
      var rec = MODELESS ? { start: st.start, end: st.end || st.start, label: lab } : { start: st.start, end: st.end || st.start, label: lab, mode: st.mode };
      var list = (opts.get() || []).slice();
      if (st.index != null) list[st.index] = Object.assign({}, list[st.index], rec); else list.push(rec);
      Promise.resolve(opts.validate ? opts.validate(list) : { ok: true }).then(function (res) {
        if (res && res.ok === false) {
          st.error = res.error || 'Those dates are not valid';
          var el = host.querySelector('[data-bd-err]');
          if (el) { el.textContent = st.error; el.hidden = false; }
          return;
        }
        var idx = st.index;
        close();
        opts.commit(list, { op: idx != null ? 'edit' : 'add', index: idx != null ? idx : list.length - 1 });
      });
    }

    function open(index) {
      var cur = index != null ? (opts.get() || [])[index] : null;
      var start = cur ? String(cur.start).slice(0, 10) : null;
      st = {
        index: index, start: start, end: cur ? String(cur.end).slice(0, 10) : null,
        label: cur ? (cur.label || LABELS[0]) : LABELS[0], mode: cur ? modeOf(cur) : 'none',
        cursor: start || today, error: ''
      };
      var m = parse(st.cursor);
      st.month = iso(new Date(m.getFullYear(), m.getMonth(), 1));
      paint(st.cursor);
    }

    var add = wrap.querySelector('[data-bd-add]');
    if (add) add.onclick = function () { open(null); };
    wrap.querySelectorAll('[data-bd-edit]').forEach(function (b) { b.onclick = function () { open(parseInt(b.getAttribute('data-bd-edit'), 10)); }; });
    wrap.querySelectorAll('[data-bd-del]').forEach(function (b) {
      b.onclick = function () {
        var i = parseInt(b.getAttribute('data-bd-del'), 10);
        opts.commit((opts.get() || []).filter(function (_, j) { return j !== i; }), { op: 'remove', index: i });
      };
    });
    return { open: open, close: close };
  }

  /* #2325: open the popover for one existing range from a tag (no list markup on the page). */
  function openFor(anchor, opts, index) {
    var float = document.createElement('div');
    float.className = 'bd-float';
    float.innerHTML = '<div class="bd" data-bd><div class="bd-host" data-bd-host></div></div>';
    document.body.appendChild(float);
    var r = anchor.getBoundingClientRect();
    float.style.cssText = 'position:absolute;z-index:60;top:' + Math.round(r.bottom + window.scrollY + 6) + 'px;left:' +
      Math.max(8, Math.round(r.left + window.scrollX)) + 'px';
    var userClose = opts.onClose;
    var api = bind(float, Object.assign({}, opts, { onClose: function () { if (float.parentNode) float.parentNode.removeChild(float); if (userClose) userClose(); } }));
    if (api) api.open(index);
    return api;
  }

  global.BlockedDates = { html: html, bind: bind, openFor: openFor };
})(window);
