/* Home v4 shared help popover (#2198): one component for every "?" (data-h4-tip="text"). Absolutely positioned,
   arrow, closes on click-away and Esc, keyboard reachable. Never changes the layout of the element it belongs to. */
(function () {
  "use strict";
  var pop = null, owner = null;
  function close() {
    if (pop) { pop.remove(); pop = null; }
    if (owner) { owner.setAttribute("aria-expanded", "false"); owner.removeAttribute("aria-describedby"); owner = null; }
  }
  function open(btn) {
    close();
    pop = document.createElement("div");
    pop.className = "h4-pop"; pop.id = "h4-pop"; pop.setAttribute("role", "tooltip");
    pop.textContent = btn.getAttribute("data-h4-tip");
    document.body.appendChild(pop);
    var r = btn.getBoundingClientRect(), w = pop.offsetWidth, vw = document.documentElement.clientWidth;
    var left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), vw - w - 8);
    pop.style.left = (left + (window.pageXOffset || 0)) + "px";
    pop.style.top = (r.bottom + (window.pageYOffset || 0) + 8) + "px";
    pop.style.setProperty("--ax", (r.left + r.width / 2 - left) + "px");
    owner = btn; btn.setAttribute("aria-expanded", "true"); btn.setAttribute("aria-describedby", "h4-pop");
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-h4-tip]");
    if (b) { e.preventDefault(); if (owner === b) close(); else open(b); return; }
    if (pop && !pop.contains(e.target)) close();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && pop) { var o = owner; close(); if (o) o.focus(); }
  });
  window.addEventListener("resize", close);
  window.HomeV4Tooltip = { open: open, close: close };
})();
