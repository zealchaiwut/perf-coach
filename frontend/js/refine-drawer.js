/* AI refinement proposal UI (#2287 U-3): notice states + compare drawer. Renders what
   GET /api/week-draft/proposal returns; no numbers are computed here. Web only. */
(function () {
  'use strict';
  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };
  function cf(url, opts) {
    var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return f(url, opts);
  }
  function post(url, body) {
    return cf(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  }
  function fetchState(ws) {
    return cf('/api/week-draft/proposal?week=' + encodeURIComponent(ws), { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  function plural(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }

  function noticeHtml(s) {
    if (!s || !s.state || s.state === 'none') return '';
    var n = (s.changes || []).length, t;
    if (s.state === 'refining') t = '<span class="rf-spin" aria-hidden="true"></span>Refining with AI… <span class="rf-sub">Your Python draft is ready to use.</span>';
    else if (s.state === 'ready') t = '✨ AI refinement ready · ' + plural(n, 'change') + ' <button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-rf="review">Review</button><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf="dismiss">Dismiss</button>';
    else if (s.state === 'outdated') t = 'Outdated · You edited this week after the refinement started <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf="again">Refine again</button>';
    else t = '<span class="rf-sub">AI refinement did not finish. Your Python draft is unchanged.</span> <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf="again">Retry</button>';
    return '<div class="rf-notice rf-notice--' + esc(s.state) + '" data-rf-state="' + esc(s.state) + '" role="status">' + t + '</div>';
  }

  function startRefine(ws) { return post('/api/week-draft/refine', { week: ws }); }

  function bindNotice(host, s, ws, onChange) {
    host.addEventListener('click', function (e) {
      var b = e.target.closest('[data-rf]');
      if (!b || !host.contains(b)) return;
      var a = b.getAttribute('data-rf');
      if (a === 'review') openDrawer(s, ws, onChange);
      else if (a === 'dismiss') post('/api/week-draft/proposal/' + s.proposal_id + '/keep', {}).then(onChange);
      else if (a === 'again') startRefine(ws).then(onChange);
    });
  }

  function side(cls, label, text) {
    return '<div class="rf-side ' + cls + '"><div class="rf-h">' + label + '</div>' + esc(text) + '</div>';
  }
  function changeHtml(c) {
    return '<div class="rf-chg" data-rf-change="' + esc(c.id) + '" data-ids="' + esc((c.member_ids || [c.id]).join(',')) + '">' +
      '<div class="rf-chg-t"><b>' + esc(c.title) + '</b> <span class="rf-sub">' + esc(c.kind_line) + (c.member_ids && c.member_ids.length > 1 ? ' · linked' : '') + '</span></div>' +
      '<div class="rf-cmp">' + side('rf-py', 'PYTHON', c.python) + '<span class="rf-arrow">→</span>' + side('rf-ai', 'AI', c.ai) + '</div>' +
      (c.reason ? '<div class="rf-why">✨ ' + esc(c.reason) + '</div>' : '') +
      (c.result ? '<div class="rf-res">' + esc(c.result) + '</div>' : '') +
      '<div class="rf-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf-keep>Keep Python</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-rf-accept>Accept</button></div></div>';
  }

  function openDrawer(s, ws, onChange) {
    close();
    var ch = s.changes || [];
    var el = document.createElement('aside');
    el.id = 'rf-drawer'; el.className = 'rf-drawer'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'AI refinement review');
    el.innerHTML = '<div class="rf-dh"><b>AI refinement review</b><button type="button" class="rv-btn rv-btn--icon" data-rf-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<div class="rf-body">' + ch.map(changeHtml).join('') +
      (s.dropped ? '<div class="rf-drop">' + plural(s.dropped, 'suggestion') + ' dropped: not valid for this week.</div>' : '') + '</div>' +
      '<div class="rf-df"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf-keep-all>Keep Python for all</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-rf-accept-all>Accept all (' + ch.length + ')</button></div>';
    document.body.appendChild(el);
    var pid = s.proposal_id;
    function done(promise, card) {
      if (card) card.classList.add('rf-pending');
      return promise.then(function (r) {
        if (r.status === 409) { toast('The week changed. Refine again.'); close(); return onChange(); }
        if (!r.ok) { toast('Could not save. Try again.'); if (card) card.classList.remove('rf-pending'); return; }
        return r.json().then(function () { return refresh(); });
      });
    }
    function refresh() {
      return fetchState(ws).then(function (n) {
        if (n && n.state === 'ready' && n.changes.length) { s = n; openDrawerInPlace(); } else close();
        if (onChange) onChange();
      });
    }
    function openDrawerInPlace() { openDrawer(s, ws, onChange); }
    el.addEventListener('click', function (e) {
      var t = e.target, card = t.closest('[data-rf-change]');
      if (t.closest('[data-rf-close]')) return close();
      if (t.closest('[data-rf-accept-all]')) return done(post('/api/week-draft/proposal/' + pid + '/accept', {}), null);
      if (t.closest('[data-rf-keep-all]')) return done(post('/api/week-draft/proposal/' + pid + '/keep', {}), null);
      if (card && t.closest('[data-rf-accept]')) return done(post('/api/week-draft/proposal/' + pid + '/accept', { item_ids: card.getAttribute('data-ids').split(',') }), card);
      if (card && t.closest('[data-rf-keep]')) return done(post('/api/week-draft/proposal/' + pid + '/keep', { item_ids: card.getAttribute('data-ids').split(',') }), card);
    });
    document.addEventListener('keydown', onKey);
    var first = el.querySelector('button'); if (first) first.focus();
  }
  function onKey(e) { if (e.key === 'Escape') close(); }
  function close() {
    var d = document.getElementById('rf-drawer');
    if (d) d.remove();
    document.removeEventListener('keydown', onKey);
  }
  function toast(m) { if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast(m); }

  /* AI-changed cards keep a small chip with the reason (set by the board from the applied items). */
  function chip(reason) { return reason ? '<span class="rf-chip" title="' + esc(reason) + '">✨</span>' : ''; }

  window.RefineAI = { fetchState: fetchState, noticeHtml: noticeHtml, bindNotice: bindNotice, openDrawer: openDrawer,
    startRefine: startRefine, chip: chip, close: close,
    setChecked: function (v) { return cf('/api/plan-settings', { method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ai_refine_checked: !!v }) }); } };
})();
