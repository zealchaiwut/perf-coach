/* App shell: routes, SW registration, version toast. */
(function (global) {
  "use strict";

  function route() {
    var p = location.pathname || "";
    if (p.indexOf("/m/gym") === 0) return "gym";
    if (p.indexOf("/m/more") === 0) return "more";
    if (p.indexOf("/m/race") === 0) return "race";
    if (p.indexOf("/m/body") === 0) return "body";
    if (p.indexOf("/m/log") === 0) return "log";
    if (p.indexOf("/m/week") === 0) return "week";
    if (p === "/m" || p === "/m/" || p.indexOf("/m/today") === 0) return "week";
    return "week";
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

  function boot() {
    MStore.requestPersistence();
    window.addEventListener("online", paintOffline);
    window.addEventListener("offline", paintOffline);
    window.addEventListener("pc:sync", paintOffline);
    paintOffline();
    var r = route();
    var title = document.getElementById("m-title");
    document.body.classList.toggle("m-app--gym", r === "gym");
    if (title) title.textContent = r === "gym" ? "Gym" : r === "body" ? "Body" : r === "more" ? "More" : r === "race" ? "Race" : r === "log" ? "Log" : "Week";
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
        body: JSON.stringify({ label: "Phone" })
      }).then(function (r) {
        if (r.ok) return MStore.setMeta("device-remembered", true);
      }).catch(function () {});
    });
    MSync.boot();
    var bar = document.getElementById("m-tabbar");
    if (bar) {
      bar.querySelectorAll("a").forEach(function (a) {
        a.classList.toggle("on", a.getAttribute("data-tab") === (r === "race" ? "week" : r));
      });
    }
    if (r === "gym") MGym.mount();
    else if (global.MGym && MGym.offerResume && !global.__mResumeOffered) {
      global.__mResumeOffered = true;
      MGym.offerResume().then(function (shown) { if (!shown) mountTab(r); }, function () { mountTab(r); });
    }
    else mountTab(r);
    registerSw();
  }

  function mountTab(r) {
    if (r === "more" && /\/m\/more\/checkin/.test(location.pathname) && global.MBody) MBody.mount();
    else if (r === "more" && global.MMore) MMore.mount();
    else if (r === "body" && global.MBody) MBody.mount();
    else if (r === "race" && global.MRace) MRace.mount();
    else if (r === "week" && global.MWeek) MWeek.mount();
    else if (r === "log" && global.MReview) MReview.open(null);
    else if (global.MToday) MToday.mount();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  global.MShell = { route: route, boot: boot };
})(window);
