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
  /* #2198: smooth-scroll to a card (header offset), pulse a ring (opacity only, ~1.2 s), focus a field.
     Reduced motion: instant jump, focus, no pulse. */
  function jumpTo(card, field) {
    var r = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var nav = document.querySelector("header, .nav, #nav"), off = (nav && nav.offsetHeight || 0) + 12;
    var y = card.getBoundingClientRect().top + (window.pageYOffset || 0) - off;
    window.scrollTo({ top: Math.max(0, y), behavior: r ? "auto" : "smooth" });
    if (field) { try { field.focus({ preventScroll: true }); } catch (e) { field.focus(); } }
    if (r) return;
    card.classList.remove("h4-pulse"); void card.offsetWidth; card.classList.add("h4-pulse");
    setTimeout(function () { card.classList.remove("h4-pulse"); }, 1300);
  }
  /* #2200: shared action feedback. States are classes on the touched element only:
     is-pending (pressed + shimmer) -> is-saved (green check flash) | is-error (shake + inline Retry).
     transform/opacity only, 150-300 ms; reduced motion = classes still set (state is visible), no animation (CSS). */
  function isReduced() { return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); }
  var touched = null;
  function setState(el, st) {
    if (!el) return;
    el.classList.remove("is-pending", "is-saved", "is-error");
    if (st) el.classList.add("is-" + st);
    if (st === "saved") setTimeout(function () { el.classList.remove("is-saved"); }, 900);
  }
  function retry(el, fn) {
    var b = el.querySelector(".h4-retry");
    if (!b) { b = document.createElement("button"); b.type = "button"; b.className = "h4-retry"; b.textContent = "Retry"; el.appendChild(b); }
    b.hidden = false;
    b.onclick = function () { b.hidden = true; fn(); };
  }
  function clearRetry(el) { var b = el && el.querySelector(".h4-retry"); if (b) b.hidden = true; }
  /* remember which row was acted on so the re-render can flash only it */
  function touch(id, st) { touched = id == null ? null : { id: String(id), st: st || "saved" }; }
  function applyTouched(root) {
    if (!touched || !root) return;
    var t = touched; touched = null;
    var el = root.querySelector('[data-wid="' + t.id + '"],[data-draft-row="' + t.id + '"]');
    if (el) setState(el, t.st);
  }
  /* number tick: count from the old value to the new (transform-free text swap, 300 ms, rAF) */
  function tick(el, to) {
    if (!el) return;
    var from = parseFloat(el.getAttribute("data-val"));
    el.setAttribute("data-val", String(to));
    if (isReduced() || isNaN(from) || from === to) { el.textContent = to; return; }
    var t0 = performance.now();
    (function step(t) {
      var p = Math.min(1, (t - t0) / 300);
      el.textContent = Math.round(from + (to - from) * p);
      if (p < 1) requestAnimationFrame(step);
    })(t0);
  }
  /* stagger: children get --i; CSS applies 60 ms steps */
  function stagger(root, sel) {
    if (!root) return;
    root.querySelectorAll(sel).forEach(function (n, i) { n.style.setProperty("--si", i); n.classList.add("h4-drop"); });
  }
  /* discard: fade the card, then close the gap by sliding a wrapper (grid-rows trick avoided; transform + opacity only) */
  function discard(el, done) {
    if (!el) { done(); return; }
    if (isReduced()) { done(); return; }
    el.classList.add("h4-leave");
    var fin = false;
    function end() { if (fin) return; fin = true; done(); }
    el.addEventListener("transitionend", end, { once: true });
    setTimeout(end, 320);
  }
  window.HomeV4Motion = { jumpTo: jumpTo, setState: setState, retry: retry, clearRetry: clearRetry, touch: touch,
    applyTouched: applyTouched, tick: tick, stagger: stagger, discard: discard, isReduced: isReduced, spotlight: spotlight, tickerFallback: tickerFallback };
})();
