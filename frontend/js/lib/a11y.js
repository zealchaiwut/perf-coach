/* #2379 One dialog helper for every drawer, dialog and popover, plus screen-reader announcements.
   A11y.open(el, {onClose, initialFocus, trigger, modal})  focus moves in; Tab stays in; Escape closes the top one;
   A11y.close(el)  releases the page behind and returns focus.  A11y.announce(text, {assertive}) fills a live region. */
(function (global) {
  'use strict';
  var stack = [];
  var inertCount = typeof WeakMap === 'function' ? new WeakMap() : null;
  var FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

  function visible(n) { return !n.hidden && !(n.closest && n.closest('[hidden]')) && (n.offsetWidth || n.offsetHeight || n.getClientRects().length); }
  function focusables(el) { return [].slice.call(el.querySelectorAll(FOCUSABLE)).filter(visible); }

  function setInert(el, on) {
    var out = [];
    var node = el;
    while (node && node !== document.body && node.parentNode) {
      [].forEach.call(node.parentNode.children, function (sib) {
        if (sib === node || sib.tagName === 'SCRIPT' || sib.tagName === 'LINK' || sib.getAttribute('aria-live') || /backdrop|scrim/.test(sib.className || '') || sib.getAttribute('role') === 'status') return;
        out.push(sib);
      });
      node = node.parentNode;
    }
    out.forEach(function (n) {
      var c = (inertCount.get(n) || 0) + (on ? 1 : -1);
      if (c < 0) c = 0;
      inertCount.set(n, c);
      if (c > 0) n.setAttribute('inert', ''); else n.removeAttribute('inert');
    });
    return out;
  }

  function top() { return stack.length ? stack[stack.length - 1] : null; }

  function onKey(ev) {
    var t = top();
    if (!t || ev.defaultPrevented) return;
    if (ev.key === 'Escape') {
      if (t.opts.canClose && t.opts.canClose(ev) === false) return;
      ev.preventDefault();
      if (t.opts.onClose) t.opts.onClose(); else close(t.el);
    } else if (ev.key === 'Tab') {
      var f = focusables(t.el);
      if (!f.length) { ev.preventDefault(); t.el.focus(); return; }
      var first = f[0], last = f[f.length - 1], a = document.activeElement;
      if (!t.el.contains(a)) { ev.preventDefault(); first.focus(); }
      else if (ev.shiftKey && (a === first || a === t.el)) { ev.preventDefault(); last.focus(); }
      else if (!ev.shiftKey && a === last) { ev.preventDefault(); first.focus(); }
    }
  }

  function find(el) { for (var i = stack.length - 1; i >= 0; i--) if (stack[i].el === el) return i; return -1; }

  function open(el, opts) {
    if (!el) return;
    opts = opts || {};
    if (find(el) >= 0) return;
    var entry = { el: el, opts: opts, trigger: opts.trigger || document.activeElement, modal: opts.modal !== false };
    if (!el.hasAttribute('role')) el.setAttribute('role', 'dialog');
    if (inertCount) { inertCount.set(el, 0); el.removeAttribute('inert'); } // a dialog opened on top of another must be reachable
    if (entry.modal) { el.setAttribute('aria-modal', 'true'); if (inertCount) setInert(el, true); }
    if (!stack.length) document.addEventListener('keydown', onKey);
    stack.push(entry);
    if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
    var target = (typeof opts.initialFocus === 'string' ? el.querySelector(opts.initialFocus) : opts.initialFocus) || focusables(el)[0] || el;
    try { target.focus(); } catch (e) { /* ignore */ }
  }

  function close(el) {
    var i = find(el);
    if (i < 0) return;
    var entry = stack.splice(i, 1)[0];
    if (entry.modal && inertCount) setInert(el, false);
    if (!stack.length) document.removeEventListener('keydown', onKey);
    var t = entry.trigger;
    if (t && t.focus && document.contains(t)) { try { t.focus(); } catch (e) { /* ignore */ } }
  }

  /* Live regions: one polite, one assertive, created once. */
  function region(assertive) {
    var id = assertive ? 'a11y-live-assertive' : 'a11y-live-polite';
    var r = document.getElementById(id);
    if (!r) {
      r = document.createElement('div');
      r.id = id; r.className = 'sr-only';
      r.setAttribute('role', assertive ? 'alert' : 'status');
      r.setAttribute('aria-live', assertive ? 'assertive' : 'polite');
      r.setAttribute('aria-atomic', 'true');
      document.body.appendChild(r);
    }
    return r;
  }
  function announce(text, o) {
    var r = region(!!(o && o.assertive));
    r.textContent = '';
    global.setTimeout(function () { r.textContent = String(text == null ? '' : text); }, 30);
  }

  function skipLink() {
    if (document.querySelector('.a11y-skip')) return;
    var main = document.querySelector('main, [role="main"]');
    if (!main) return;
    if (!main.id) main.id = 'a11y-main';
    var a = document.createElement('a');
    a.className = 'a11y-skip'; a.href = '#' + main.id; a.textContent = 'Skip to content';
    a.addEventListener('click', function () { main.setAttribute('tabindex', '-1'); main.focus(); });
    document.body.insertBefore(a, document.body.firstChild);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', skipLink); else skipLink();

  /* For hosts whose content is swapped in and out by many code paths: open when a dialog appears, close when it is gone. */
  function watch(host, opts) {
    if (!host || host._a11yWatch || typeof MutationObserver !== 'function') return;
    var lastTrigger = null, active = null;
    document.addEventListener('focusin', function (e) { if (!host.contains(e.target)) lastTrigger = e.target; });
    function sync() {
      var dlg = !host.hidden && host.querySelector('[role="dialog"]');
      if (dlg && active !== dlg) {
        if (active) close(active);
        active = dlg;
        open(dlg, { trigger: lastTrigger || document.activeElement, onClose: opts && opts.onClose ? opts.onClose : function () { var b = host.querySelector('[data-close]'); if (b) b.click(); else { host.hidden = true; host.innerHTML = ''; } }, canClose: opts && opts.canClose });
      } else if (!dlg && active) { var a = active; active = null; close(a); }
    }
    host._a11yWatch = new MutationObserver(sync);
    host._a11yWatch.observe(host, { childList: true, attributes: true, attributeFilter: ['hidden'] });
  }

  /* Structure pass: heading per card, names for focusable chart groups, hidden decoration. Runs as content renders. */
  var CARD_LABELS = '.h4-card > .h4-lbl, .v3-card > .rv-label:first-child, .v3-card > .v3-card-h .rv-label:first-child, .v3-card-h-col > .rv-label:first-child';
  function textOf(n) { return (n.textContent || '').replace(/\s+/g, ' ').trim(); }
  function structure(root) {
    root = root || document;
    [].forEach.call(root.querySelectorAll(CARD_LABELS), function (n) {
      if (/^H[1-6]$/.test(n.tagName) || n.getAttribute('role') === 'heading') return;
      n.setAttribute('role', 'heading'); n.setAttribute('aria-level', '2');
    });
    [].forEach.call(root.querySelectorAll('svg [tabindex], svg[tabindex]'), function (g) {
      if (!g.getAttribute('aria-label') && !g.getAttribute('aria-labelledby')) {
        var t = g.querySelector('title');
        var name = t ? textOf(t) : '';
        if (name) g.setAttribute('aria-label', name);
        else g.removeAttribute('tabindex'); // nothing to say and nothing to do: not a tab stop
      }
      if (g.getAttribute('aria-label') && g.getAttribute('role') === 'img' && g.hasAttribute('data-week')) g.setAttribute('role', 'button');
    });
    [].forEach.call(root.querySelectorAll('button svg, a svg'), function (v) { if (!v.hasAttribute('aria-hidden') && !v.querySelector('title')) v.setAttribute('aria-hidden', 'true'); });
    [].forEach.call(root.querySelectorAll('button:not([aria-label]):not([aria-labelledby]), a[href]:not([aria-label]):not([aria-labelledby])'), function (b) {
      if (!textOf(b) && b.getAttribute('title')) b.setAttribute('aria-label', b.getAttribute('title'));
    });
    [].forEach.call(root.querySelectorAll('input:not([type="hidden"]):not([aria-label]):not([aria-labelledby]), select:not([aria-label]):not([aria-labelledby]), textarea:not([aria-label]):not([aria-labelledby])'), function (f) {
      if (f.id && document.querySelector('label[for="' + f.id + '"]')) return;
      if (f.closest('label')) return;
      var nm = f.getAttribute('placeholder') || f.getAttribute('title');
      if (nm) f.setAttribute('aria-label', nm);
    });
  }
  var structTimer = null;
  function scheduleStructure() { if (structTimer) return; structTimer = global.setTimeout(function () { structTimer = null; structure(); }, 50); }
  function startStructure() {
    structure();
    if (typeof MutationObserver === 'function') new MutationObserver(scheduleStructure).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startStructure); else startStructure();

  global.A11y = { watch: watch, structure: structure, open: open, close: close, announce: announce, focusables: focusables, depth: function () { return stack.length; } };
})(window);
