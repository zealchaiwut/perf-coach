(function () {
  var VALID_SECTIONS = ["profile", "thresholds", "training-rules", "integrations", "queue", "about"];
  var DEFAULT_SECTION = "integrations";

  var QUEUE_LABELS = {
    strava_sync: "Strava sync",
    stryd_sync: "Stryd sync",
    garmin_sync: "Garmin sync",
    backfill: "Performance backfill",
    banister_refit: "Banister refit",
    precompute: "Load recompute",
  };
  var queueLoaded = false;

  function esc(s) {
    return window.AppCommon.escapeHtml(s);
  }

  function fmtTime(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "—";
    var days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var hh = String(d.getHours()).padStart(2, "0");
    var mm = String(d.getMinutes()).padStart(2, "0");
    return days[d.getDay()] + " " + d.getDate() + " " + months[d.getMonth()] + " " + hh + ":" + mm;
  }

  function renderQueue(jobs) {
    var body = document.getElementById("queue-body");
    if (!body) return;
    if (!jobs || !jobs.length) {
      body.innerHTML = "<p class=\"queue-empty\">No background jobs yet. Syncs and recomputes will appear here.</p>";
      return;
    }
    var rows = jobs.map(function (j) {
      var label = QUEUE_LABELS[j.job_type] || j.job_type;
      var status = j.status || "queued";
      var attempts = j.attempts && j.max_attempts ? j.attempts + "/" + j.max_attempts : "";
      var err =
        status === "failed" && j.error
          ? '<div class="queue-error">' + esc(j.error) + "</div>"
          : "";
      return (
        '<li class="queue-item"><div class="queue-item-main"><span class="queue-label">' +
        esc(label) +
        '</span><span class="queue-status queue-status--' +
        esc(status) +
        '">' +
        esc(status) +
        '</span></div><div class="queue-item-meta"><span>Queued ' +
        esc(fmtTime(j.created_at)) +
        "</span>" +
        (j.finished_at ? "<span>Finished " + esc(fmtTime(j.finished_at)) + "</span>" : "") +
        (attempts ? "<span>Attempt " + esc(attempts) + "</span>" : "") +
        "</div>" +
        err +
        "</li>"
      );
    }).join("");
    body.innerHTML = '<ul class="queue-list">' + rows + "</ul>";
  }

  function loadQueue() {
    var body = document.getElementById("queue-body");
    var stamp = document.getElementById("queue-updated");
    if (body) body.innerHTML = "<p class=\"queue-empty\">Loading…</p>";
    return fetch("/api/queue", { credentials: "same-origin" })
      .then(function (r) {
        return r.ok ? r.json() : { jobs: [] };
      })
      .then(function (data) {
        renderQueue(data.jobs || []);
        queueLoaded = true;
        if (stamp) {
          stamp.textContent =
            "Updated " + window.SettingsFmt.clock(new Date());
        }
      })
      .catch(function () {
        if (body) body.innerHTML = "<p class=\"queue-empty\">Could not load the queue. Try Refresh.</p>";
      });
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

    var ids = sectionId === "profile" ? ["profile", "thresholds", "device-zones"] : [sectionId];
    var target = document.getElementById("section-" + sectionId);
    ids.forEach(function (id) {
      var el = document.getElementById("section-" + id);
      if (el) { el.style.display = "block"; el.classList.add("active"); }
    });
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
    if (sectionId === "queue" && !queueLoaded) loadQueue();
    if (sectionId === "integrations" && window._v2SettingsRefreshIntegrations) {
      window._v2SettingsRefreshIntegrations();
    }
  }

  // Hash aliases: menu/deep links → section ids. #stryd-password opens Connections
  // and focuses the field once the Stryd card has rendered it (#2072).
  var HASH_ALIASES = {
    "phone-app": "training-rules",
    "connections": "integrations",
    "zones": "profile", "thresholds": "profile",
    "data": "queue",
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
      if (window.location.hash !== "#" + section) window.location.hash = section;
      else activateSection(section);
    });
  });

  window.addEventListener("hashchange", function () {
    activateSection(getSectionFromHash());
  });

  var queueRefresh = document.getElementById("queue-refresh");
  if (queueRefresh) queueRefresh.addEventListener("click", function () { loadQueue(); });

  activateSection(getSectionFromHash());
})();