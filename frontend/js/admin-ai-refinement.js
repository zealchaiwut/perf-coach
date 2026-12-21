/* Admin AI refinement log, metrics and kill switch (/admin/ai-refinement) */
(function () {
  'use strict';
  var enabled = true;

  function csrf() {
    var m = document.cookie.match(/(?:^|;\s*)csrf-token=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : '';
  }
  function cell(tr, v, cls) {
    var td = document.createElement('td');
    td.textContent = v == null ? '–' : String(v);
    if (cls) td.className = cls;
    tr.appendChild(td);
  }
  function fill(id, rows) {
    var body = document.querySelector('#' + id + ' tbody');
    body.textContent = '';
    rows.forEach(function (r) {
      var tr = document.createElement('tr');
      r.forEach(function (v, i) { cell(tr, v, i ? 'n' : ''); });
      body.appendChild(tr);
    });
    if (!rows.length) { var tr = document.createElement('tr'); cell(tr, 'No data yet', 'muted'); body.appendChild(tr); }
  }
  function pct(x) { return x == null ? null : Math.round(x * 100) + '%'; }

  function render(d) {
    enabled = d.enabled;
    document.getElementById('state').textContent = enabled ? 'ON' : 'OFF (kill switch)';
    document.getElementById('toggle').textContent = enabled ? 'Turn off for everyone' : 'Turn on';
    var m = d.metrics;
    fill('cohorts', [['ai_accepted', 'AI-accepted'], ['python', 'Python']].map(function (c) {
      var x = m[c[0]];
      return [c[1], x.kept.finished, x.kept.kept_unchanged, pct(x.kept.share),
        x.outcomes.avg_execution_pct, x.outcomes.avg_rpe_vs_plan];
    }));
    fill('kinds', Object.keys(m.accept_rate_by_kind).sort().map(function (k) {
      var x = m.accept_rate_by_kind[k];
      return [k, x.proposed, x.valid, x.accepted, pct(x.accept_rate)];
    }));
    fill('jobs', d.jobs.map(function (j) {
      return [j.user, j.week_start, j.status, j.model, j.latency_ms,
        (j.tokens_in == null ? '–' : j.tokens_in) + ' / ' + (j.tokens_out == null ? '–' : j.tokens_out),
        j.edits_proposed + ' / ' + j.edits_valid + ' / ' + j.edits_accepted];
    }));
  }
  function load() {
    return fetch('/api/admin/ai-refinement', { headers: { Accept: 'application/json' } })
      .then(function (r) { if (r.status === 401 || r.status === 403) { location.href = '/admin'; throw 0; } return r.json(); })
      .then(render);
  }
  document.getElementById('toggle').addEventListener('click', function () {
    fetch('/api/admin/ai-refinement/kill-switch', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf() },
      body: JSON.stringify({ enabled: !enabled })
    }).then(load);
  });
  load();
})();
