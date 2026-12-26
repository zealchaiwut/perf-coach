/* Compact fitness signal table (#2105, SessionDrawer mock).
 * Row 1: axis headings. Row 2: score today + what this session added.
 * Reasons live in the tooltip (title) and in a tap-to-open bubble. */
(function (global) {
  'use strict';
  var SHORT = { endurance: 'End', speed: 'Spd', economy: 'Eco', strength: 'Str', mobility: 'Mob', power_to_weight: 'Pow', durability: 'Dur' };
  var FULL = { endurance: 'Endurance', speed: 'Speed', economy: 'Economy', strength: 'Strength', mobility: 'Mobility', power_to_weight: 'Power/wt', durability: 'Durability' };
  var MOVED = { raised: 1, lowered: 1, first: 1 };

  var FOOT_RUN = "Top: axis · bottom: score today and what this run added (· counted, no change; — didn't count). Hover for why.";
  var FOOT_STRENGTH = "Hover or tap a score for why it moved or didn't.";

  function esc(s) { return global.AppCommon.escapeHtml(String(s)); }

  function deltaCell(row) {
    var st = row.status || 'not_counted';
    if (st === 'raised' || st === 'lowered' || st === 'first') {
      var n = Math.round(Number(row.delta) || 0);
      if (st === 'first' && !n) return { cls: 'flat', text: '·' };
      if (n > 0) return { cls: 'up', text: '+' + n };
      if (n < 0) return { cls: 'down', text: '−' + Math.abs(n) };
      return { cls: 'flat', text: '·' };
    }
    if (st === 'counted') return { cls: 'flat', text: '·' };
    return { cls: 'none', text: '—' };
  }

  /* #2387 movedOnly: full axis names, only the axes that moved, or "No change". */
  function renderMoved(rows, opts) {
    var moved = rows.filter(function (r) { return MOVED[r.status] && Math.round(Number(r.delta) || 0) !== 0; }); /* same rule as run_drawer.signal_block */
    var head = '<div class="fst-head"><span class="fst-lbl">Fitness signal</span><a class="fst-go" href="/v2/performance">Performance ›</a></div>';
    if (!moved.length) return '<section class="fst fst--moved">' + head + '<p class="fst-none">No change</p></section>';
    var items = moved.map(function (r) {
      var name = FULL[r.axis] || r.label || r.axis, d = deltaCell(r);
      var reason = name + ': ' + (r.reason || '');
      return '<li class="fst-m" title="' + esc(reason) + '"><span class="fst-mn">' + esc(name) + '</span> <b class="fst-d fst-d--' + d.cls + '">' + esc(d.text) + '</b>' +
        (r.reason ? '<span class="fst-mr">' + esc(r.reason) + '</span>' : '') + '</li>';
    }).join('');
    return '<section class="fst fst--moved">' + head + '<ul class="fst-ml">' + items + '</ul></section>';
  }

  function render(w, opts) {
    var rows = (w && w.axis_signal) || [];
    if (!rows.length) return '';
    if (opts && opts.movedOnly) return renderMoved(rows, opts);
    var summary = (w && w.axis_signal_summary) || {};
    var moved = summary.moved != null ? summary.moved : rows.filter(function (r) { return MOVED[r.status]; }).length;
    var heads = '', cells = '';
    rows.forEach(function (r, i) {
      var name = FULL[r.axis] || r.label || r.axis;
      var d = deltaCell(r);
      var on = !!MOVED[r.status];
      var reason = name + ': ' + (r.reason || '');
      heads += '<span class="fst-h" title="' + esc(name) + '">' + esc(SHORT[r.axis] || name.slice(0, 3)) + '</span>';
      cells += '<span class="fst-c' + (on ? ' is-moved' : '') + '" tabindex="0" title="' + esc(reason) + '" aria-label="' + esc(reason) + '">' +
        '<b class="fst-sc' + (r.score == null ? ' is-empty' : '') + '">' + (r.score == null ? '—' : esc(r.score)) + '</b>' +
        '<span class="fst-d fst-d--' + d.cls + '">' + esc(d.text) + '</span>' +
        '<span class="fst-bub" role="tooltip">' + esc(reason) + '</span></span>';
    });
    return '<section class="fst">' +
      '<div class="fst-head"><span class="fst-lbl">Fitness signal · moved ' + moved + ' of 7</span>' +
      '<a class="fst-go" href="/v2/performance">Performance ›</a></div>' +
      '<div class="fst-grid" role="table">' + heads + cells + '</div>' +
      '<span class="fst-foot">' + esc(opts && opts.kind === 'strength' ? FOOT_STRENGTH : FOOT_RUN) + '</span>' +
      '</section>';
  }

  function wire(container) {
    var card = container && container.querySelector ? container.querySelector('.fst') : null;
    if (!card) return;
    function closeAll(except) {
      card.querySelectorAll('.fst-c.is-open').forEach(function (c) { if (c !== except) c.classList.remove('is-open'); });
    }
    card.addEventListener('click', function (e) {
      var cell = e.target.closest ? e.target.closest('.fst-c') : null;
      if (!cell) return;
      var open = cell.classList.contains('is-open');
      closeAll(cell);
      if (open) cell.classList.remove('is-open'); else cell.classList.add('is-open');
    });
    if (global._fstOutside) document.removeEventListener('click', global._fstOutside);
    global._fstOutside = function (e) {
      if (!card.contains(e.target)) closeAll(null);
    };
    document.addEventListener('click', global._fstOutside);
  }

  global.FitnessSignalTable = { render: render, wire: wire };
})(typeof window !== 'undefined' ? window : this);
