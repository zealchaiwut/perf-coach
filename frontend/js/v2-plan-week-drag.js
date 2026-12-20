/* #2101 Week board drag-to-move. Mock: WeekClick (B).
   Pure helpers live here; the board supplies the data and the save callback. */
(function () {
  'use strict';

  var WD3 = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  /* "Fri 18 Dec" */
  function fmtDay(iso) {
    var p = String(iso || '').split('-');
    if (p.length !== 3) return iso;
    var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
    return WD3[d.getUTCDay()] + ' ' + (+p[2]) + ' ' + MON[+p[1] - 1];
  }

  function itemTss(it) {
    var done = String(it.status || '').indexOf('done') === 0;
    var v = done ? it.logged_tss : it.estimated_tss;
    return v ? Number(v) : 0;
  }

  /* Total TSS on a day: board items plus drafts. */
  function dayTotal(data, date) {
    var sum = 0;
    ((data.days || []).filter(function (d) { return d.date === date; })[0] || { items: [] }).items.forEach(function (it) { sum += itemTss(it); });
    (data.drafts || []).forEach(function (it) { if (it.planned_date === date) sum += itemTss(it); });
    return Math.round(sum);
  }

  function isRaceDay(data, date) {
    var day = (data.days || []).filter(function (d) { return d.date === date; })[0];
    return !!(day && (day.items || []).some(function (it) {
      return String(it.kind || '').toLowerCase() === 'race' || String(it.run_subtype || '').toLowerCase() === 'race';
    }));
  }

  /* The dragged card's own TSS and name, looked up by planned id. */
  function findSession(data, id) {
    var found = null;
    (data.days || []).forEach(function (d) { (d.items || []).forEach(function (it) { if (String(it.id) === String(id)) found = it; }); });
    (data.drafts || []).forEach(function (it) { if (String(it.id) === String(id)) found = it; });
    return found;
  }

  function isHard(it) {
    var t = (String(it.run_subtype || '') + ' ' + String(it.intensity || '') + ' ' + String(it.session_type || '')).toLowerCase();
    return /tempo|interval|threshold|vo2|hard|race|long/.test(t);
  }

  function dayOf(data, date) {
    return (data.days || []).filter(function (d) { return d.date === date; })[0] || null;
  }

  /* Amber notes for a drop target. Never blocks; only a race day refuses. */
  function dropWarnings(data, id, date, wl) {
    var out = [];
    var it = findSession(data, id);
    var add = it ? Math.round(itemTss(it)) : 0;
    var day = dayOf(data, date);
    if (day && day.is_preferred_rest) out.push('preferred rest day');
    var target = wl && wl.target_tss != null ? Number(wl.target_tss) : null;
    var from = it && (it.planned_date || it.date);
    var inWeek = (data.days || []).some(function (d) { return d.date === from; });
    if (target && wl && wl.planned_tss != null && !inWeek) {
      var over = Math.round(Number(wl.planned_tss) + add - target);
      if (over > target * 0.05) out.push('over target by ' + over + ' TSS');
    }
    if (it && isHard(it)) {
      var t = Date.parse(date + 'T00:00:00Z');
      var hardHrs = Number(data.hard_days_apart_hours) || 48;
      var near = (data.days || []).some(function (d) {
        if (d.date === date || d.date === from) return false;
        return Math.abs(Date.parse(d.date + 'T00:00:00Z') - t) < hardHrs * 3600e3 + 1 && (d.items || []).some(isHard);
      });
      if (near) out.push('hard days closer than ' + hardHrs + ' h');
    }
    return out;
  }

  function dropLabel(data, id, date) {
    var it = findSession(data, id);
    var add = it ? Math.round(itemTss(it)) : 0;
    var cur = dayTotal(data, date);
    return { head: 'Drop on ' + fmtDay(date), total: 'day total ' + cur + ' → ' + (cur + add) + ' TSS' };
  }

  function shortName(name) { return String(name || 'session'); }

  /* ctx: {data(), move(id, date, isDraft), longPressMs}. Binds desktop DnD + touch long-press. */
  function bind(host, ctx) {
    var drag = null;

    function days() { return host.querySelectorAll('.wk-day'); }

    function clearMarks() {
      days().forEach(function (col) {
        col.classList.remove('wk-day--valid', 'wk-day--refuse', 'wk-day--over');
        var d = col.querySelector('.wk-drop');
        if (d) d.remove();
      });
      host.querySelectorAll('.sc--moving').forEach(function (c) { c.classList.remove('sc--moving'); });
    }

    function start(card) {
      var data = ctx.data();
      drag = { id: card.getAttribute('data-planned-id'), from: card.getAttribute('data-date'), draft: card.getAttribute('data-sc-state') === 'draft' };
      card.classList.add('sc--moving');
      days().forEach(function (col) {
        var date = col.getAttribute('data-date');
        if (date === drag.from) return;
        col.classList.add(isRaceDay(data, date) ? 'wk-day--refuse' : 'wk-day--valid');
      });
    }

    function over(col) {
      if (!drag) return false;
      var data = ctx.data();
      var date = col.getAttribute('data-date');
      if (date === drag.from || isRaceDay(data, date)) return false;
      col.classList.add('wk-day--over');
      if (!col.querySelector('.wk-drop')) {
        var l = dropLabel(data, drag.id, date);
        l.warnings = dropWarnings(data, drag.id, date, ctx.weekLoad ? ctx.weekLoad() : null);
        var el = document.createElement('div');
        el.className = 'wk-drop';
        el.innerHTML = '<span></span><span class="wk-drop-t"></span>' + (l.warnings.length ? '<span class="wk-drop-w"></span>' : '');
        el.children[0].textContent = l.head;
        el.children[1].textContent = l.total;
        if (l.warnings.length) el.children[2].textContent = l.warnings.join(' · ');
        col.appendChild(el);
      }
      return true;
    }

    function leave(col) {
      col.classList.remove('wk-day--over');
      var d = col.querySelector('.wk-drop');
      if (d) d.remove();
    }

    function drop(col) {
      if (!drag) return;
      var date = col.getAttribute('data-date');
      var d = drag;
      drag = null;
      clearMarks();
      if (isRaceDay(ctx.data(), date)) { ctx.refuse(date); return; }
      if (date === d.from) return;
      ctx.move(d.id, date, d.draft, d.from);
    }

    function end() { drag = null; clearMarks(); }

    host.querySelectorAll('.sc[draggable="true"]').forEach(function (card) {
      card.addEventListener('dragstart', function (ev) {
        start(card);
        ev.dataTransfer.effectAllowed = 'move';
        ev.dataTransfer.setData('text/plain', card.getAttribute('data-planned-id'));
      });
      card.addEventListener('dragend', end);

      /* Touch: long-press, then drag. */
      var timer = null;
      var active = false;
      card.addEventListener('touchstart', function () {
        timer = window.setTimeout(function () { active = true; start(card); card.classList.add('sc--lifted'); }, ctx.longPressMs || 450);
      }, { passive: true });
      card.addEventListener('touchmove', function (ev) {
        if (!active) { window.clearTimeout(timer); return; }
        ev.preventDefault();
        var t = ev.touches[0];
        var el = document.elementFromPoint(t.clientX, t.clientY);
        var col = el && el.closest ? el.closest('.wk-day') : null;
        days().forEach(function (c) { if (c !== col) leave(c); });
        if (col) over(col);
      }, { passive: false });
      function touchEnd(ev) {
        window.clearTimeout(timer);
        if (!active) return;
        active = false;
        card.classList.remove('sc--lifted');
        var t = ev.changedTouches && ev.changedTouches[0];
        var el = t && document.elementFromPoint(t.clientX, t.clientY);
        var col = el && el.closest ? el.closest('.wk-day') : null;
        if (col && col.getAttribute('data-date') === card.getAttribute('data-date')) { end(); if (ctx.onLongPress) ctx.onLongPress(card); }
        else if (col) drop(col); else end();
      }
      card.addEventListener('touchend', touchEnd);
      card.addEventListener('touchcancel', function () { window.clearTimeout(timer); active = false; card.classList.remove('sc--lifted'); end(); });
    });

    days().forEach(function (col) {
      col.addEventListener('dragover', function (ev) {
        if (!drag) return;
        if (over(col)) ev.preventDefault();
        else ev.dataTransfer.dropEffect = 'none';
      });
      col.addEventListener('dragleave', function (ev) { if (!col.contains(ev.relatedTarget)) leave(col); });
      col.addEventListener('drop', function (ev) { ev.preventDefault(); drop(col); });
    });
  }

  window.V2PlanWeekDrag = { bind: bind, fmtDay: fmtDay, dayTotal: dayTotal, isRaceDay: isRaceDay, dropLabel: dropLabel, dropWarnings: dropWarnings, findSession: findSession, shortName: shortName };
})();
