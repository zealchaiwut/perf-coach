(function () {
  "use strict";
  /* Load method (TSS) default. The Save bar presses #v2-settings-tss-save; Saved shows in the bar. */
  var sel = document.getElementById("v2-settings-tss-method");
  var fb = document.getElementById("v2-settings-tss-feedback");

  fetch("/api/user-preferences", { credentials: "include" })
    .then(function (r) { return r.json(); })
    .then(function (p) {
      var v = (p && p.row && p.row.tss_method_default) || (p && p.tss_method_default);
      if (sel && v) { sel.value = v; if (window.SettingsSaveBar) window.SettingsSaveBar.reset('tss'); }
    })
    .catch(function () {});

  var save = document.getElementById("v2-settings-tss-save");
  if (save) {
    save.onclick = function () {
      fetch("/api/user-preferences", {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tss_method_default: sel.value }),
      }).then(function (r) { if (fb) fb.textContent = r.ok ? "Saved." : "Could not save."; })
        .catch(function () { if (fb) fb.textContent = "Could not save."; });
    };
  }
})();
