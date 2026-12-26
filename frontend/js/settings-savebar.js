/* Settings save bars (#2392): one bar per section, shown only after a change, "Saved" when done.
   It never decides what a value is: it only watches fields marked data-save-group, and presses the
   existing save button of the module that owns them (profile, thresholds, load method). */
(function () {
  "use strict";
  var TARGETS = {
    profile: { btn: "profile-save-btn", fb: "profile-feedback" },
    thresholds: { btn: "thresholds-save-btn", fb: "thresholds-feedback" },
    tss: { btn: "v2-settings-tss-save", fb: "v2-settings-tss-feedback" }
  };
  var FIELD = "[data-save-group]";

  function sections() { return Array.prototype.slice.call(document.querySelectorAll(".settings-section")); }
  function fields(sec) { return Array.prototype.slice.call(sec.querySelectorAll(FIELD)); }
  function snap(el) { if (!("saveOrig" in el.dataset)) el.dataset.saveOrig = el.value; }
  function changed(sec) {
    return fields(sec).filter(function (el) { return "saveOrig" in el.dataset && el.dataset.saveOrig !== el.value; });
  }
  function bar(sec) { return sec.querySelector("[data-savebar]"); }

  function paint(sec) {
    var b = bar(sec);
    if (!b || b.dataset.busy) return;
    var n = changed(sec).length;
    b.hidden = n === 0;
    b.classList.remove("is-saved");
    b.querySelector("[data-savebar-msg]").textContent = n + " change" + (n === 1 ? "" : "s") + " not saved";
    b.querySelector("[data-savebar-undo]").hidden = false;
    b.querySelector("[data-savebar-save]").hidden = false;
  }

  function anyDirty() { return sections().some(function (s) { return changed(s).length > 0; }); }

  function undo(sec) {
    changed(sec).forEach(function (el) {
      el.value = el.dataset.saveOrig;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    });
    paint(sec);
  }

  function finish(sec, ok, text) {
    var b = bar(sec);
    delete b.dataset.busy;
    if (ok) {
      fields(sec).forEach(function (el) { el.dataset.saveOrig = el.value; });
      b.classList.add("is-saved");
      b.querySelector("[data-savebar-msg]").textContent = "Saved";
      b.querySelector("[data-savebar-undo]").hidden = true;
      b.querySelector("[data-savebar-save]").hidden = true;
      setTimeout(function () { if (!changed(sec).length) b.hidden = true; }, 2500);
    } else {
      paint(sec);
      b.querySelector("[data-savebar-msg]").textContent = text || "Could not save. Check the fields above.";
    }
  }

  function save(sec) {
    var b = bar(sec);
    var groups = {};
    changed(sec).forEach(function (el) { groups[el.getAttribute("data-save-group")] = true; });
    var names = Object.keys(groups);
    if (!names.length) return;
    b.dataset.busy = "1";
    b.querySelector("[data-savebar-msg]").textContent = "Saving…";
    var pending = names.length, failed = null;
    names.forEach(function (g) {
      var t = TARGETS[g], fb = document.getElementById(t.fb);
      var done = false, timer;
      function settle(ok, msg) {
        if (done) return;
        done = true; clearTimeout(timer); obs.disconnect();
        if (!ok) failed = failed || msg;
        if (--pending === 0) finish(sec, !failed, failed);
      }
      var obs = new MutationObserver(function () {
        var txt = (fb.textContent || "").trim();
        if (!txt) return;
        if (/saved/i.test(txt)) settle(true);
        else settle(false, txt);
      });
      obs.observe(fb, { childList: true, characterData: true, subtree: true });
      timer = setTimeout(function () { settle(false, "Could not save. Try again."); }, 8000);
      fb.textContent = "";
      document.getElementById(t.btn).click();
    });
  }

  function init() {
    sections().forEach(function (sec) {
      var b = bar(sec);
      if (!b) return;
      sec.addEventListener("focusin", function (e) { if (e.target.matches && e.target.matches(FIELD)) snap(e.target); });
      var onEdit = function (e) {
        if (!e.target.matches || !e.target.matches(FIELD)) return;
        snap(e.target);
        paint(sec);
      };
      sec.addEventListener("input", onEdit);
      sec.addEventListener("change", onEdit);
      b.querySelector("[data-savebar-save]").addEventListener("click", function () { save(sec); });
      b.querySelector("[data-savebar-undo]").addEventListener("click", function () { undo(sec); });
    });
    window.addEventListener("beforeunload", function (e) {
      if (anyDirty()) { e.preventDefault(); e.returnValue = ""; }
    });
    document.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest("a[href]");
      if (!a || a.target === "_blank" || !anyDirty()) return;
      if (!window.confirm("You have changes that are not saved. Leave without saving?")) e.preventDefault();
    }, true);
  }

  window.SettingsSaveBar = {
    dirty: anyDirty,
    /* Called after a module (re)loads its fields from the server: what is shown is now the saved value. */
    reset: function (group) {
      document.querySelectorAll('[data-save-group="' + group + '"]').forEach(function (el) { el.dataset.saveOrig = el.value; });
      sections().forEach(paint);
    },
    confirmLeave: function () {
      return !anyDirty() || window.confirm("You have changes that are not saved. Leave without saving?");
    },
    /* A script that sets a field itself (not the user) goes through here so Undo knows the old value. */
    set: function (el, value) {
      snap(el); el.value = value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
