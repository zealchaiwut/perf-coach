/* App shell: routes, SW registration, version toast. */
(function (global) {
  "use strict";

  function route() {
    var p = location.pathname || "";
    if (p.indexOf("/m/gym") === 0) return "gym";
    if (p.indexOf("/m/more") === 0) return "more";
    if (p.indexOf("/m/race") === 0) return "race";
    if (p.indexOf("/m/body") === 0) return "more";
    if (p.indexOf("/m/log") === 0) return "log";
    return "home"; /* /m, /m/today and the old /m/week all open Home */
  }

  /* Old links keep working: /m/week -> Home, /m/body -> More. */
  function redirectOld() {
    var p = location.pathname || "";
    var to = /^\/m\/body/.test(p) ? "/m/more" : /^\/m\/week\/?$/.test(p) || /^\/m\/today\/?$/.test(p) ? "/m" : null;
    if (to) history.replaceState(null, "", to + (location.search || ""));
  }

  function showToast(text, action, onClick) {
    var el = document.getElementById("m-toast");
    if (!el) return;
    el.hidden = false;
    el.innerHTML = "<span>" + text + '</span><button type="button" id="m-toast-act">' + action + "</button>";
    document.getElementById("m-toast-act").addEventListener("click", onClick);
  }

  function registerSw() {
    if (!("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).then(function (reg) {
      if (!navigator.serviceWorker.controller && reg.waiting) {
        reg.waiting.postMessage({ type: "SKIP_WAITING" });
        return;
      }
      if (reg.waiting) maybeToast(reg);
      reg.addEventListener("updatefound", function () {
        var w = reg.installing;
        if (!w) return;
        w.addEventListener("statechange", function () {
          if (w.state === "installed" && navigator.serviceWorker.controller) maybeToast(reg);
        });
      });
    });
  }

  function maybeToast(reg) {
    MStore.getMeta("session-active").then(function (active) {
      if (active) return;
      showToast("New version ready.", "Refresh", function () {
        if (reg.waiting) reg.waiting.postMessage({ type: "SKIP_WAITING" });
        location.reload();
      });
    });
  }

  function hhmm(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    return (d.getHours() < 10 ? "0" : "") + d.getHours() + ":" + (d.getMinutes() < 10 ? "0" : "") + d.getMinutes();
  }

  /** Board 17b: offline banner with the as-of time of the cached bundle (server_time, not a phone calculation). */
  function paintOffline() {
    var el = document.getElementById("m-offline-banner");
    if (!el) return;
    if (navigator.onLine) { el.hidden = true; return; }
    Promise.all([MStore.getBundle(), MStore.listOutbox()]).then(function (r) {
      var asOf = r[0] && r[0].payload && r[0].payload.server_time;
      var n = (r[1] || []).length;
      el.hidden = false;
      el.textContent = "Offline" + (asOf ? " · showing data from " + hhmm(asOf) : "") +
        (n ? " · " + n + " change" + (n === 1 ? "" : "s") + " waiting · they send when you're back online" : "");
    });
  }

  /* The review count on the Log tab is the bundle's own (review.count). */
  function paintBadge() {
    MStore.getBundle().then(function (row) {
      var n = row && row.payload && row.payload.review && row.payload.review.count;
      var el = document.getElementById("m-badge-log");
      if (!el) return;
      el.hidden = !n;
      el.textContent = n || "";
    });
  }

  function boot() {
    MStore.requestPersistence();
    window.addEventListener("online", paintOffline);
    window.addEventListener("offline", paintOffline);
    window.addEventListener("pc:sync", paintOffline);
    paintOffline();
    redirectOld();
    var r = route();
    var title = document.getElementById("m-title");
    document.body.classList.toggle("m-app--gym", r === "gym");
    if (title) title.textContent = r === "gym" ? "Gym" : r === "more" ? "More" : r === "race" ? "Race" : r === "log" ? "Log" : "Home";
    MStatus.bind();
    MStore.getMeta("device-remembered").then(function (done) {
      if (done) return;
      return fetch("/api/auth/remember-device", {
        method: "POST",
        credentials: "same-origin",
        headers: (function () {
          var h = { "Content-Type": "application/json" };
          var m = document.cookie.match(/(?:^|; )csrf-token=([^;]+)/);
          if (m) h["X-CSRF-Token"] = decodeURIComponent(m[1]);
          return h;
        })(),
        body: JSON.stringify({ label: global.MDeviceName ? MDeviceName.deviceName(navigator.userAgent) : "Phone" })
      }).then(function (r) {
        if (!r.ok) return null;
        return r.json().then(function (d) { return MStore.setMeta("device-id", d && d.id); }).catch(function () {}).then(function () { return MStore.setMeta("device-remembered", true); });
      }).catch(function () {});
    });
    MSync.boot();
    var bar = document.getElementById("m-tabbar");
    if (bar) {
      bar.querySelectorAll("a").forEach(function (a) {
        a.classList.toggle("on", a.getAttribute("data-tab") === (r === "race" ? "home" : r));
      });
    }
    paintBadge();
    window.addEventListener("pc:bundle", paintBadge);
    if (r === "gym") MGym.mount();
    else {
      mountTab(r);
      if (global.MGym && MGym.offerResume) MGym.offerResume().catch(function () {});
    }
    registerSw();
  }

  function mountTab(r) {
    if (r === "more" && /\/m\/more\/sync/.test(location.pathname) && global.MSyncLog) MSyncLog.mount();
    else if (r === "more" && global.MMore) MMore.mount();
    else if (r === "race" && global.MHome) MHome.mountRace();
    else if (r === "log" && global.MReview) MReview.open(null);
    else if (global.MHome) MHome.mount();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  global.MShell = { route: route, boot: boot };
})(window);
