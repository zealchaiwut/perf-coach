(function () {
  var VALID_SECTIONS = ["profile", "training", "integrations", "phone", "data", "about"];
  var DEFAULT_SECTION = "integrations";

  var dataLoaded = false;

  function esc(s) {
    return window.AppCommon.escapeHtml(s);
  }

  function jsonOrNull(r) { return r.ok ? r.json() : null; }

  /* Data (#2392): every sentence and count comes from GET /api/settings/data. */
  function renderData(d) {
    var title = document.getElementById("data-title");
    var line = document.getElementById("data-line");
    var dups = document.getElementById("data-dups-line");
    var body = document.getElementById("queue-body");
    if (!d) {
      if (title) title.textContent = "Could not load this";
      if (line) line.textContent = "Try again in a moment.";
      return;
    }
    if (title) title.textContent = d.title;
    if (line) line.textContent = d.line;
    if (dups) dups.textContent = d.duplicates.line;
    if (!body) return;
    if (!d.jobs || !d.jobs.length) {
      body.innerHTML = "<p class=\"queue-empty\">No background jobs yet.</p>";
      return;
    }
    body.innerHTML = "<ul class=\"queue-list\">" + d.jobs.map(function (j) {
      return "<li class=\"queue-item\"><div class=\"queue-item-main\"><span class=\"queue-label\">" + esc(j.when) +
        "</span><span>" + esc(j.names) + "</span><span class=\"queue-status queue-status--" + esc(j.status) + "\">" +
        esc(j.status_word) + "</span></div></li>";
    }).join("") + "</ul>";
  }

  function loadData() {
    var stamp = document.getElementById("queue-updated");
    return fetch("/api/settings/data", { credentials: "same-origin" })
      .then(jsonOrNull)
      .catch(function () { return null; })
      .then(function (d) {
        renderData(d);
        dataLoaded = !!d;
        if (stamp && d) stamp.textContent = "Updated " + window.SettingsFmt.clock(new Date());
      });
  }

  function recalculate() {
    var btn = document.getElementById("data-recalc");
    var line = document.getElementById("data-line");
    btn.disabled = true;
    if (line) line.textContent = "Recalculating…";
    var go = function () {
      return fetch("/api/training-load/refresh", { method: "POST", credentials: "same-origin" });
    };
    return (window.ensureCsrfReady ? window.ensureCsrfReady(true) : Promise.resolve()).then(go)
      .then(function (r) {
        if (!r.ok) throw new Error("failed");
        if (window.RevampUI) window.RevampUI.showToast("Recalculated");
        return loadData();
      })
      .catch(function () { if (line) line.textContent = "Could not recalculate. Try again."; })
      .then(function () { btn.disabled = false; });
  }

  function toggleDuplicates() {
    var box = document.getElementById("dup-body");
    var btn = document.getElementById("data-dups-review");
    var open = box.hidden;
    box.hidden = !open;
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    btn.textContent = open ? "Hide" : "Review";
    if (open && window.PCDuplicates) window.PCDuplicates.load().then(loadData);
  }

  function activateSection(sectionId) {
    if (VALID_SECTIONS.indexOf(sectionId) === -1) sectionId = DEFAULT_SECTION;

    document.querySelectorAll(".settings-section").forEach(function (el) {
      el.classList.remove("active");
      el.style.display = "none";
    });
    document.querySelectorAll(".settings-nav-item").forEach(function (el) {
      el.classList.remove("active");
      el.setAttribute("aria-selected", "false");
      el.setAttribute("tabindex", "-1");
    });

    var el = document.getElementById("section-" + sectionId);
    if (el) { el.style.display = "block"; el.classList.add("active"); }
    document.querySelectorAll('[data-section="' + sectionId + '"]').forEach(function (navItem) {
      navItem.classList.add("active");
      navItem.setAttribute("aria-selected", "true");
      navItem.setAttribute("tabindex", "0");
      // #2386: on phones the tab row scrolls sideways; keep the active tab in view.
      var nav = navItem.parentNode;
      if (nav && nav.scrollWidth > nav.clientWidth) {
        nav.scrollLeft = navItem.offsetLeft - (nav.clientWidth - navItem.offsetWidth) / 2;
      }
    });
    if (sectionId === "data" && !dataLoaded) loadData();
    if (sectionId === "phone" && window._v2SettingsRefreshPhone) window._v2SettingsRefreshPhone();
    if (sectionId === "integrations" && window._v2SettingsRefreshIntegrations) {
      window._v2SettingsRefreshIntegrations();
    }
  }

  // Hash aliases: menu/deep links → section ids. #stryd-password opens Connections
  // and focuses the field once the Stryd card has rendered it (#2072).
  var HASH_ALIASES = {
    "phone-app": "phone",
    "connections": "integrations",
    "zones": "training", "thresholds": "training", "training-rules": "training",
    "queue": "data", "duplicates": "data",
    "stryd-password": "integrations",
  };

  function focusStrydPassword(tries) {
    var pw = document.getElementById("stryd-password");
    if (pw) {
      var det = pw.closest("details");
      if (det) det.open = true;
      pw.scrollIntoView({ block: "center" });
      pw.focus();
      return;
    }
    if (tries > 0) setTimeout(function () { focusStrydPassword(tries - 1); }, 250);
  }

  function getSectionFromHash() {
    var hash = window.location.hash.replace("#", "").trim();
    if (hash === "stryd-password") focusStrydPassword(20);
    return HASH_ALIASES[hash] || hash || DEFAULT_SECTION;
  }

  var navItems = Array.prototype.slice.call(document.querySelectorAll(".settings-nav-item"));
  navItems.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var section = btn.getAttribute("data-section");
      if (window.SettingsSaveBar && !window.SettingsSaveBar.confirmLeave()) return;
      if (window.location.hash !== "#" + section) window.location.hash = section;
      else activateSection(section);
    });
  });

  window.addEventListener("hashchange", function () {
    activateSection(getSectionFromHash());
  });

  var queueRefresh = document.getElementById("queue-refresh");
  if (queueRefresh) queueRefresh.addEventListener("click", function () { loadData(); });
  var recalc = document.getElementById("data-recalc");
  if (recalc) recalc.addEventListener("click", recalculate);
  var dupsBtn = document.getElementById("data-dups-review");
  if (dupsBtn) dupsBtn.addEventListener("click", toggleDuplicates);

  activateSection(getSectionFromHash());
})();