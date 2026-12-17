/* #2101 Card ⋯ menu + Move to… day picker for the Week board. Mock: WeekClick (B).
   ctx: {data(), act(name, card, extra)} — the board performs the actions. */
(function () {
  'use strict';

  var openEl = null;

  function close() {
    if (openEl) { openEl.remove(); openEl = null; }
    document.removeEventListener('click', onDoc, true);
    document.removeEventListener('keydown', onKey, true);
  }
  function onDoc(ev) { if (openEl && !openEl.contains(ev.target)) close(); }
  function onKey(ev) {
    if (!openEl) return;
    if (ev.key === 'Escape') { var a = openEl._anchor; close(); if (a && a.focus) a.focus(); return; }
    var items = Array.prototype.slice.call(openEl.querySelectorAll('[role="menuitem"]:not([disabled])'));
    var i = items.indexOf(document.activeElement);
    var step = ev.key === 'ArrowDown' || ev.key === 'ArrowRight' ? 1 : (ev.key === 'ArrowUp' || ev.key === 'ArrowLeft' ? -1 : 0);
    if (step) { ev.preventDefault(); ev.stopPropagation(); items[(i + step + items.length) % items.length].focus(); }
  }

  /* Items by card state. Done: Open, Change type and RPE, Unlink from plan. */
  function itemsFor(state) {
    if (state === 'done' || state === 'partial' || state === 'instead_of' || state === 'unplanned') {
      return [['open', 'Open'], ['retype', 'Change type and RPE'], ['unlink', 'Unlink from plan']];
    }
    if (state === 'draft') {
      return [['open', 'Open'], ['edit', 'Edit'], ['move', 'Move to…'], ['duplicate', 'Duplicate'], ['keep', 'Keep'], ['discard', 'Discard']];
    }
    if (state === 'planned' || state === 'missed') {
      return [['open', 'Open'], ['edit', 'Edit'], ['move', 'Move to…'], ['duplicate', 'Duplicate'], ['skip', 'Skip…'], ['delete', 'Delete']];
    }
    return [['open', 'Open']];
  }

  function place(menu, anchor) {
    var r = anchor.getBoundingClientRect();
    menu.style.top = Math.min(window.innerHeight - 8, r.bottom + window.scrollY + 4) + 'px';
    menu.style.left = Math.max(8, Math.min(window.innerWidth - 220, r.right + window.scrollX - 200)) + 'px';
  }

  function build(anchor, label) {
    close();
    var m = document.createElement('div');
    m.className = 'wk-cm';
    m.setAttribute('role', 'menu');
    if (label) m.setAttribute('aria-label', label);
    m._anchor = anchor;
    document.body.appendChild(m);
    place(m, anchor);
    openEl = m;
    window.setTimeout(function () {
      document.addEventListener('click', onDoc, true);
      document.addEventListener('keydown', onKey, true);
    }, 0);
    return m;
  }

  function btn(menu, label, cb, extraClass) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'wk-cm-i' + (extraClass ? ' ' + extraClass : '');
    b.setAttribute('role', 'menuitem');
    b.textContent = label;
    b.onclick = function (ev) { ev.stopPropagation(); cb(); };
    menu.appendChild(b);
    return b;
  }

  /* Day picker: this week and next, 14 days, race days disabled. */
  function openMove(card, anchor, ctx) {
    var data = ctx.data();
    var from = card.getAttribute('data-date');
    var D = window.V2PlanWeekDrag;
    var m = build(anchor, 'Move to…');
    var h = document.createElement('div');
    h.className = 'wk-cm-h';
    h.textContent = 'Move to…';
    m.appendChild(h);
    var base = new Date(data.week_start + 'T00:00:00Z');
    var first = null;
    for (var i = 0; i < 14; i++) {
      var d = new Date(base.getTime() + i * 86400000).toISOString().slice(0, 10);
      (function (date) {
        var race = D.isRaceDay(data, date);
        var b = btn(m, D.fmtDay(date) + (race ? ' · race' : ''), function () {
          close();
          ctx.act('move-to', card, { date: date });
        });
        if (date === from || race) b.disabled = true;
        else if (!first) first = b;
      })(d);
    }
    if (first) first.focus();
  }

  function openMenu(card, anchor, ctx) {
    var m = build(anchor, 'Session actions');
    var first = null;
    itemsFor(card.getAttribute('data-sc-state')).forEach(function (it) {
      var b = btn(m, it[1], function () {
        if (it[0] === 'move') { openMove(card, anchor, ctx); return; }
        close();
        ctx.act(it[0], card);
      });
      if (!first) first = b;
    });
    if (first) first.focus();
  }

  /* Adds the ⋯ trigger to every card and wires M on a focused card. */
  function bind(host, ctx) {
    host.querySelectorAll('.sc[data-sc-state]').forEach(function (card) {
      if (card.classList.contains('sc--ghost') || card.querySelector('.wk-cm-t')) return;
      var t = document.createElement('span');
      t.className = 'wk-cm-t';
      t.setAttribute('role', 'button');
      t.setAttribute('tabindex', '0');
      t.setAttribute('aria-haspopup', 'menu');
      t.setAttribute('aria-label', 'Session actions');
      t.textContent = '⋯';
      function openIt(ev) { ev.preventDefault(); ev.stopPropagation(); openMenu(card, t, ctx); }
      t.addEventListener('click', openIt);
      t.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') openIt(ev); });
      card.appendChild(t);
      card.addEventListener('keydown', function (ev) {
        if (ev.target !== card || (ev.key !== 'm' && ev.key !== 'M')) return;
        var st = card.getAttribute('data-sc-state');
        if (st !== 'planned' && st !== 'draft' && st !== 'missed') return;
        ev.preventDefault();
        openMove(card, t, ctx);
      });
    });
  }

  window.V2PlanWeekCardMenu = { bind: bind, openMenu: openMenu, openMove: openMove, itemsFor: itemsFor, close: close };
})();
