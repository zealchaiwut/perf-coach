/* #2354 Settings → Duplicate runs. Every number comes from GET /api/duplicates; no maths here. */
(function () {
  'use strict';
  var body = function () { return document.getElementById('dup-body'); };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function fmtDur(s) {
    if (s == null) return '–';
    var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? h + 'h ' + m + 'm' : m + 'm';
  }
  function runLine(r) {
    var parts = [r.name, r.distance_km != null ? r.distance_km.toFixed(2) + ' km' : null,
      fmtDur(r.duration_seconds), r.tss != null ? 'TSS ' + Math.round(r.tss) : null,
      (r.sources || []).join(' + ')];
    return parts.filter(Boolean).join(' · ');
  }
  function post(url, payload) {
    return fetch(url, { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
  }
  function act(btn, url, payload) {
    btn.disabled = true;
    post(url, payload).then(load).catch(function () { btn.disabled = false; btn.textContent = 'Failed, retry'; });
  }

  function pairCard(p) {
    var card = el('div', 'card dup-pair');
    card.appendChild(el('div', 'dup-date', p.date + (p.kind === 'likely' ? ' · likely the same run' : ' · possibly the same run')));
    card.appendChild(el('div', 'dup-run', runLine(p.a)));
    card.appendChild(el('div', 'dup-run', runLine(p.b)));
    var row = el('div', 'dup-actions');
    var m = el('button', 'btn-primary btn-sm', 'Merge');
    m.type = 'button';
    m.addEventListener('click', function () { act(m, '/api/duplicates/merge', { a_id: p.a.id, b_id: p.b.id }); });
    var k = el('button', 'btn-secondary btn-sm', 'Keep both');
    k.type = 'button';
    k.addEventListener('click', function () { act(k, '/api/duplicates/keep-both', { a_id: p.a.id, b_id: p.b.id }); });
    row.appendChild(m); row.appendChild(k); card.appendChild(row);
    return card;
  }

  function section(title, items, build) {
    if (!items.length) return null;
    var s = el('div', 'dup-section');
    s.appendChild(el('h2', 'dup-h', title));
    items.forEach(function (i) { s.appendChild(build(i)); });
    return s;
  }

  function render(data) {
    var b = body();
    b.textContent = '';
    var any = false;
    [section('Likely duplicates', data.likely || [], pairCard),
      section('Possible duplicates', data.possible || [], pairCard),
      section('Merged, can be undone', data.merges || [], function (m) {
        var card = el('div', 'card dup-pair');
        card.appendChild(el('div', 'dup-run', (m.workout_date || '') + ' · ' + (m.name || 'Run')));
        var u = el('button', 'btn-secondary btn-sm', 'Undo');
        u.type = 'button';
        u.addEventListener('click', function () { act(u, '/api/duplicates/undo', { merge_id: m.id }); });
        var row = el('div', 'dup-actions'); row.appendChild(u); card.appendChild(row);
        return card;
      })].forEach(function (s) { if (s) { b.appendChild(s); any = true; } });
    if (!any) b.appendChild(el('p', 'queue-empty', 'No duplicate runs found.'));
  }

  function load() {
    return fetch('/api/duplicates', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
      .then(render)
      .catch(function () { body().textContent = ''; body().appendChild(el('p', 'queue-empty', 'Could not load duplicates.')); });
  }
  window.PCDuplicates = { load: load };
})();
