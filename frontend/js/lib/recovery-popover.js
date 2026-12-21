/* #2264 Recovery popover: one component for the Week board and the race editor.
   RecoveryPopover.open(anchor, {race:{id,name,race_date,priority}, effective, default, firstDay, onSaved(res)})
   No maths here: the live note comes from POST /api/load-plan/preview (changed_days). */
(function () {
  'use strict';
  var DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function esc(s) { return window.AppCommon.escapeHtml(s); }
  function dow(iso) { return DOW[new Date(iso + 'T12:00:00Z').getUTCDay()]; }
  function plural(n) { return n + ' day' + (n === 1 ? '' : 's'); }
  function cf(url, opts) {
    var f = window.csrfFetch || function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return f(url, Object.assign({ credentials: 'same-origin' }, opts || {}));
  }
  /* "Tue–Sat" from a sorted list of ISO dates (labels only). */
  function rangeText(dates) {
    if (!dates || !dates.length) return '';
    var first = dow(dates[0]), last = dow(dates[dates.length - 1]);
    return dates.length === 1 || first === last ? first : first + '–' + last;
  }
  function toastText(old, now, res) {
    var days = (res && res.redrafted_days) || [];
    return 'Recovery ' + old + ' → ' + now + ' day' + (now === 1 ? '' : 's') +
      (days.length ? ' · ' + rangeText(days) + ' re-drafted' : '');
  }

  function open(anchor, opt) {
    close();
    var race = opt.race || {};
    var def = opt.default;
    var orig = opt.effective;
    var cur = orig;
    var timer = null;
    var pop = document.createElement('div');
    pop.className = 'rec-pop';
    pop.id = 'rec-pop';
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-label', 'Change recovery');
    if (!reduce) pop.classList.add('rec-pop--anim');
    function chip(label, val, on) {
      return '<button type="button" class="rec-chip' + (on ? ' on' : '') + '" data-chip="' + val + '">' + esc(label) + '</button>';
    }
    function paint() {
      pop.innerHTML =
        '<div class="rec-head"><b>' + esc(race.name || 'Race') + '</b><span class="rec-sub">' + esc(race.race_date || '') + '</span></div>' +
        '<div class="rec-row"><span class="rec-lbl">Recovery after this race</span>' +
        '<div class="rec-stp"><button type="button" class="rec-sb" data-step="-1" aria-label="Fewer days"' + (cur <= 0 ? ' disabled' : '') + '>−</button>' +
        '<b id="rec-val">' + plural(cur) + '</b>' +
        '<button type="button" class="rec-sb" data-step="1" aria-label="More days"' + (cur >= 7 ? ' disabled' : '') + '>+</button></div></div>' +
        '<div class="rec-hint">' + (def != null ? 'default ' + esc(race.priority || '') + ' · ' + plural(def) : '') +
        (def != null && cur !== def ? ' <button type="button" class="rec-link" id="rec-reset">Reset to default</button>' : '') + '</div>' +
        '<p class="rec-note" id="rec-note" aria-live="polite"></p>' +
        (opt.firstDay ? '<div class="rec-chips">' + chip('Fresh · 1 day', 1, cur === 1) + chip('OK · 2 days', 2, cur === 2) +
          chip('Tired · ' + (def != null ? plural(def) : 'default'), def == null ? 0 : def, def != null && cur === def) + '</div>' : '') +
        '<div class="rec-foot"><button type="button" class="rv-btn rv-btn--secondary" id="rec-cancel">Cancel</button>' +
        '<button type="button" class="rv-btn rv-btn--primary" id="rec-save">Save and re-draft the week</button></div>';
      wire();
      preview();
    }
    function set(n) { cur = Math.max(0, Math.min(7, n)); paint(); }
    function preview() {
      var note = pop.querySelector('#rec-note');
      if (cur === orig) { note.textContent = 'No change.'; return; }
      clearTimeout(timer);
      timer = setTimeout(function () {
        cf('/api/load-plan/preview', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ race_id: race.id, race_recovery_days: cur })
        }).then(function (r) { return r.json(); }).then(function (p) {
          var ch = p.changed_days || [];
          var toTrain = ch.filter(function (c) { return c.from === 'recovery'; }).map(function (c) { return c.date; });
          var toRec = ch.filter(function (c) { return c.to === 'recovery'; }).map(function (c) { return c.date; });
          var bits = [];
          if (toTrain.length) bits.push(rangeText(toTrain) + ' become' + (toTrain.length === 1 ? 's' : '') + ' training day' + (toTrain.length === 1 ? '' : 's'));
          if (toRec.length) bits.push(rangeText(toRec) + ' become' + (toRec.length === 1 ? 's' : '') + ' recovery');
          note.textContent = bits.length ? bits.join(' · ') : 'No days change.';
        }).catch(function () { note.textContent = ''; });
      }, 200);
    }
    function wire() {
      pop.querySelectorAll('[data-step]').forEach(function (b) { b.onclick = function () { set(cur + parseInt(b.getAttribute('data-step'), 10)); }; });
      pop.querySelectorAll('[data-chip]').forEach(function (b) { b.onclick = function () { set(parseInt(b.getAttribute('data-chip'), 10)); }; });
      var rs = pop.querySelector('#rec-reset');
      if (rs) rs.onclick = function () { set(def); };
      pop.querySelector('#rec-cancel').onclick = close;
      pop.querySelector('#rec-save').onclick = save;
    }
    function save() {
      var btn = pop.querySelector('#rec-save');
      btn.disabled = true;
      /* default => store null so the race follows its priority default */
      var body = { recovery_days: (def != null && cur === def) ? null : cur };
      cf('/api/races/' + encodeURIComponent(race.id), {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
      }).then(function (r) { if (!r.ok) throw new Error('save ' + r.status); return r.json(); })
        .then(function (res) {
          close();
          var msg = toastText(orig, cur, res.recovery_redraft);
          if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast(msg);
          if (opt.onSaved) opt.onSaved(res, msg);
        }).catch(function () {
          btn.disabled = false;
          var note = pop.querySelector('#rec-note');
          if (note) note.textContent = 'Could not save. Try again.';
        });
    }
    document.body.appendChild(pop);
    var r = anchor.getBoundingClientRect();
    pop.style.top = Math.round(r.bottom + window.scrollY + 6) + 'px';
    pop.style.left = Math.max(8, Math.min(Math.round(r.left + window.scrollX), window.innerWidth - 340)) + 'px';
    paint();
    setTimeout(function () { document.addEventListener('click', onDoc, true); document.addEventListener('keydown', onKey, true); }, 0);
    function onDoc(e) { if (!pop.contains(e.target) && !anchor.contains(e.target)) close(); }
    function onKey(e) { if (e.key === 'Escape') close(); }
    open._off = function () { document.removeEventListener('click', onDoc, true); document.removeEventListener('keydown', onKey, true); clearTimeout(timer); };
  }
  function close() {
    var p = document.getElementById('rec-pop');
    if (p) p.remove();
    if (open._off) { open._off(); open._off = null; }
  }

  var st = document.createElement('style');
  st.textContent =
    '.rec-pop{position:absolute;z-index:90;width:320px;background:#fff;border-radius:14px;box-shadow:0 6px 24px rgba(13,30,67,.18);padding:14px;color:#0b1530;font-size:13.5px}' +
    '.rec-pop--anim{animation:rec-in .16s ease-out}@keyframes rec-in{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}' +
    '@media (prefers-reduced-motion:reduce){.rec-pop--anim{animation:none}}' +
    '.rec-head{display:flex;justify-content:space-between;gap:8px;margin-bottom:10px}.rec-sub,.rec-hint{color:#56627f;font-size:12px}' +
    '.rec-row{display:flex;justify-content:space-between;align-items:center;gap:8px}.rec-stp{display:flex;align-items:center;gap:8px}' +
    '.rec-sb{width:32px;height:32px;border-radius:8px;border:1px solid #c3cbdb;background:#fff;font-size:16px;cursor:pointer}.rec-sb:disabled{opacity:.4;cursor:default}' +
    '.rec-link{appearance:none;background:none;border:0;color:#0F4C81;font:inherit;font-weight:700;cursor:pointer;padding:0}' +
    '.rec-note{min-height:18px;margin:8px 0;font-weight:600}.rec-chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}' +
    '.rec-chip{appearance:none;border:1px solid #c3cbdb;background:#fff;border-radius:999px;padding:5px 10px;font:inherit;font-size:12px;font-weight:700;cursor:pointer}' +
    '.rec-chip.on{background:#0b1530;color:#e4ff52;border-color:#0b1530}.rec-foot{display:flex;justify-content:flex-end;gap:8px}';
  document.head.appendChild(st);

  window.RecoveryPopover = { open: open, close: close, toastText: toastText, rangeText: rangeText };
})();
