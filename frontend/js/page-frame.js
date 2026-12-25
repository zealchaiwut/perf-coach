/* #2381: one page frame. Paints the shared subtitle (date + phase) from the backend
   into every [data-page-subtitle]; no date or phase maths here. */
(function () {
  "use strict";
  function paint(text) {
    var els = document.querySelectorAll("[data-page-subtitle]");
    for (var i = 0; i < els.length; i++) els[i].textContent = text;
  }
  function load() {
    if (!document.querySelector("[data-page-subtitle]")) return;
    fetch("/api/page-frame", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d && d.subtitle) paint(d.subtitle); else paint(""); })
      .catch(function () { paint(""); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
})();
