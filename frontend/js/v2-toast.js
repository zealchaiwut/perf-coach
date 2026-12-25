/* #2101 Toast with an action (Undo). Mock: WeekClick (B) — dark pill, lime underlined action. */
(function () {
  'use strict';
  var timer = null;

  function show(message, opts) {
    opts = opts || {};
    var el = document.getElementById('v2-toast-action');
    if (!el) {
      el = document.createElement('div');
      el.id = 'v2-toast-action';
      el.className = 'v2-toast-action';
      el.setAttribute('role', 'status');
      el.setAttribute('aria-live', 'polite');
      document.body.appendChild(el);
    }
    if (timer) window.clearTimeout(timer);
    el.textContent = '';
    el.appendChild(document.createTextNode(message));
    if (opts.actionLabel && opts.onAction) {
      el.appendChild(document.createTextNode(' · '));
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'v2-toast-action-btn';
      b.textContent = opts.actionLabel;
      b.onclick = function () { hide(); opts.onAction(); };
      el.appendChild(b);
    }
    if (window.A11y && /fail|error|couldn|could not|can.t|unable/i.test(String(message))) window.A11y.announce(message, { assertive: true });
    el.classList.add('is-visible');
    timer = window.setTimeout(hide, opts.ms || 8000);
  }

  function hide() {
    var el = document.getElementById('v2-toast-action');
    if (el) el.classList.remove('is-visible');
    if (timer) { window.clearTimeout(timer); timer = null; }
  }

  window.V2Toast = { show: show, hide: hide };
})();
