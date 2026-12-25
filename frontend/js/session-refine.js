/* #2315 Refine this session with AI, inside the session drawer. Renders what /api/session-refine/* returns;
   no numbers are computed here. When refinement is unavailable it says why and links to the place to fix it. */
(function (global) {
  'use strict';
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  function cf(url, opts) {
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    return f(url, Object.assign({ credentials: 'same-origin' }, opts || {}));
  }
  function post(url, body) {
    return cf(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  }
  function weekOf(row) { return row.planned_date; }

  /* The design system alert (#2332). Text, tone and link label come from the backend; red is role alert, amber role status. */
  function alertHtml(tone, inner, reason) {
    var t = tone === 'red' ? 'red' : 'amber';
    return '<div class="ds-alert ds-alert--' + t + '" role="' + (t === 'red' ? 'alert' : 'status') + '" data-sr-reason="' + esc(reason) + '">' + inner + '</div>';
  }
  function unavailableHtml(a) {
    return alertHtml(a.tone, '<span class="ds-alert-t">' + esc(a.message) + '</span>' +
      (a.href ? ' <a class="ds-alert-a" href="' + esc(a.href) + '">' + esc(a.link_label || 'Open') + '</a>' : ''), a.reason);
  }
  function failedHtml() {
    return alertHtml('red', '<span class="ds-alert-t">Could not check AI refinement.</span> <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sr-retry>Retry</button>', 'check_failed');
  }
  function changeHtml(c) {
    return '<div class="rf-chg" data-sr-change="' + esc(c.id) + '"><div class="rf-chg-t"><b>' + esc(c.kind_line) + '</b></div>' +
      '<div class="rf-cmp"><div class="rf-side rf-py"><div class="rf-h">PYTHON</div>' + esc(c.python) + '</div><span class="rf-arrow">→</span>' +
      '<div class="rf-side rf-ai"><div class="rf-h">AI</div>' + esc(c.ai) + '</div></div>' +
      (c.reason ? '<div class="rf-why">✨ ' + esc(c.reason) + '</div>' : '') + '</div>';
  }
  function proposalHtml(p) {
    if (!p.changes || !p.changes.length) return '<p class="sd-sub">' + esc(p.message || 'No change proposed.') + '</p>';
    return p.changes.map(changeHtml).join('') +
      '<div class="rf-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sr-keep>Keep</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sr-accept>Accept</button></div>';
  }

  function mount(host, row, onChange) {
    if (!host || !row || row.matched_workout_id || /^(done|missed|skipped|partial)/.test(row.status || '')) return;
    host.innerHTML = '<p class="sd-sub">Checking AI refinement…</p>';
    check();
    function check() { cf('/api/session-refine/availability?week=' + encodeURIComponent(weekOf(row)))
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
      .then(function (a) {
        if (!a) {
          host.innerHTML = failedHtml();
          host.querySelector('[data-sr-retry]').onclick = function () { host.innerHTML = '<p class="sd-sub">Checking AI refinement…</p>'; check(); };
          return;
        }
        if (!a.available) { host.innerHTML = unavailableHtml(a); return; }
        host.innerHTML = '<div class="sr-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sr-go>Refine with AI</button>' +
          '<label class="sd-sub"><input type="checkbox" data-sr-move> Allow moving it</label>' +
          '<span class="sd-sub">' + esc(a.used) + ' of ' + esc(a.max) + ' used this week</span></div><div data-sr-out></div>';
        var out = host.querySelector('[data-sr-out]'), pid = null;
        host.querySelector('[data-sr-go]').onclick = function () {
          out.innerHTML = '<p class="sd-sub" role="status">Refining with AI…</p>';
          post('/api/session-refine/' + encodeURIComponent(row.id), { allow_move: host.querySelector('[data-sr-move]').checked })
            .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
            .then(function (x) {
              if (!x.ok) { out.innerHTML = '<p class="sd-sub" role="alert">' + esc((x.j && x.j.detail) || 'Could not refine.') + '</p>'; return; }
              pid = x.j.proposal_id; out.innerHTML = proposalHtml(x.j);
            }).catch(function () { out.innerHTML = '<p class="sd-sub" role="alert">Could not refine.</p>'; });
        };
        out.onclick = function (e) {
          var acc = e.target.closest('[data-sr-accept]'), keep = e.target.closest('[data-sr-keep]');
          if (!pid || !(acc || keep)) return;
          post('/api/session-refine/proposal/' + pid + (acc ? '/accept' : '/keep')).then(function (r) {
            if (!r.ok) { out.innerHTML = '<p class="sd-sub" role="alert">Could not apply: the session changed. Refine again.</p>'; return; }
            out.innerHTML = '<p class="sd-sub">' + (acc ? 'Applied.' : 'Kept as it was.') + '</p>';
            if (acc && onChange) onChange();
          });
        };
      }); }
  }
  global.SessionRefine = { mount: mount };
})(window);
