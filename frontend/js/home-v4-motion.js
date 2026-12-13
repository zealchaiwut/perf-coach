/* Home v4 motion helpers (#2148): spotlight, ticker fallback. Plain JS, no libs. */
/* global CSS, performance */
(function () {
  "use strict";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var fine = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  function spotlight(grid) {
    if (reduce || !fine || !grid) return;
    var raf = 0, ev = null;
    grid.addEventListener("pointermove", function (e) {
      ev = e;
      if (raf) return;
      raf = requestAnimationFrame(function () {
        raf = 0;
        var card = ev.target.closest && ev.target.closest(".h4-card");
        if (!card) return;
        var r = card.getBoundingClientRect();
        card.style.setProperty("--mx", (ev.clientX - r.left) + "px");
        card.style.setProperty("--my", (ev.clientY - r.top) + "px");
      });
    }, { passive: true });
  }
  function tickerFallback(root) {
    var ok = window.CSS && CSS.registerProperty && (window.CSS.supports ? CSS.supports("(--h4n: 1)") : true) && "CSSPropertyRule" in window;
    if (ok) return;
    root.querySelectorAll(".h4-tick").forEach(function (el) {
      var to = parseInt(el.style.getPropertyValue("--h4n"), 10) || 0;
      el.classList.add("h4-js");
      if (reduce) { el.textContent = to; return; }
      var t0 = performance.now();
      (function step(t) {
        var p = Math.min(1, (t - t0) / 1400);
        el.textContent = Math.round(to * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(step);
      })(t0);
    });
  }
  window.HomeV4Motion = { spotlight: spotlight, tickerFallback: tickerFallback };
})();
