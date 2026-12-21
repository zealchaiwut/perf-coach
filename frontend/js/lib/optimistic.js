/* #2266 Shared optimistic-UI pattern: animate at once, send, reconcile or revert (shake + Retry toast).
   Week board and Home Your days both use it. No TSS/CTL maths here: only the temporary optimistic sum is
   computed by callers and replaced by the server's values on reconcile. */
(function () {
  'use strict';

  function reduced() { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }

  function toast(msg, opts) {
    if (window.V2Toast) window.V2Toast.show(msg, opts || {});
    else if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast(msg);
  }

  /* opts: {cls: class added at once, request: fn -> Promise, onSuccess(res), onRevert(), failMsg, ms}
     Returns the request promise (resolves with onSuccess's value, or null after a revert). */
  function act(el, opts) {
    if (el && el.classList.contains('opt-inflight')) return Promise.resolve(null);
    if (el) {
      el.classList.add('opt-inflight');
      el.setAttribute('aria-busy', 'true');
      if (opts.cls) el.classList.add(opts.cls);
    }
    function done() {
      if (!el) return;
      el.classList.remove('opt-inflight');
      el.removeAttribute('aria-busy');
    }
    return Promise.resolve().then(opts.request).then(function (res) {
      done();
      if (el && opts.cls && opts.clearOnSuccess) el.classList.remove(opts.cls);
      return opts.onSuccess ? opts.onSuccess(res) : res;
    }).catch(function () {
      done();
      if (el) {
        if (opts.cls) el.classList.remove(opts.cls);
        if (!reduced()) {
          el.classList.add('opt-shake');
          window.setTimeout(function () { el.classList.remove('opt-shake'); }, 400);
        }
      }
      if (opts.onRevert) opts.onRevert();
      toast(opts.failMsg || 'Could not save. Your change was undone.', {
        actionLabel: 'Retry', ms: 8000,
        onAction: function () { act(el, opts); },
      });
      return null;
    });
  }

  /* Count a number element from its old value to the new one (~300 ms). Reduced motion: instant. */
  function countUp(el, to, from, fmt) {
    if (!el) return;
    fmt = fmt || function (n) { return String(Math.round(n)); };
    if (el._optRaf) { window.cancelAnimationFrame(el._optRaf); el._optRaf = 0; }
    from = Number(from);
    to = Number(to);
    if (reduced() || !isFinite(from) || !isFinite(to) || from === to) { el.textContent = fmt(to); return; }
    var t0 = window.performance.now();
    (function step(t) {
      var p = Math.min(1, (t - t0) / 300);
      el.textContent = fmt(from + (to - from) * p);
      if (p < 1) el._optRaf = window.requestAnimationFrame(step); else el._optRaf = 0;
    })(t0);
  }

  /* Before a repaint: snapshot [data-count] numbers and [data-bar] widths under root. */
  function snapshot(root) {
    var s = { counts: {}, bars: {} };
    if (!root) return s;
    root.querySelectorAll('[data-count]').forEach(function (n) { s.counts[n.getAttribute('data-count')] = Number(n.getAttribute('data-val')); });
    root.querySelectorAll('[data-bar]').forEach(function (n) { s.bars[n.getAttribute('data-bar')] = n.style.width; });
    return s;
  }

  /* After a repaint: animate numbers and bars from the snapshot to the freshly painted values. */
  function play(root, snap) {
    if (!root || !snap) return;
    root.querySelectorAll('[data-count]').forEach(function (n) {
      var k = n.getAttribute('data-count');
      if (k in snap.counts) countUp(n, Number(n.getAttribute('data-val')), snap.counts[k]);
    });
    if (reduced()) return;
    root.querySelectorAll('[data-bar]').forEach(function (n) {
      var k = n.getAttribute('data-bar');
      if (!(k in snap.bars) || snap.bars[k] === n.style.width) return;
      var to = n.style.width;
      n.style.width = snap.bars[k];
      void n.offsetWidth;
      n.classList.add('opt-bar');
      n.style.width = to;
    });
  }

  /* Stagger a class over cards, 60 ms apart. */
  function stagger(els, cls, ms) {
    Array.prototype.forEach.call(els, function (e, i) {
      if (reduced()) { e.classList.add(cls); return; }
      window.setTimeout(function () { e.classList.add(cls); }, i * (ms || 60));
    });
  }

  window.OptimisticUI = { act: act, countUp: countUp, snapshot: snapshot, play: play, stagger: stagger, reduced: reduced, toast: toast };
})();
