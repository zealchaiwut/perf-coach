/* More tab (#2241): install (Android prompt / iPhone 3-step guide) and the opt-in push toggle.
   No logic of its own: the server decides whether push exists (GET /api/mobile/push/config). */
(function (global) {
  "use strict";
  var deferredPrompt = null;
  var STEPS = [
    ["Tap Share", "at the bottom of Safari"],
    ["Choose Add to Home Screen", ""],
    ["Open perf-coach from the icon", "not Safari"]
  ];

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferredPrompt = e;
    var b = document.getElementById("m-install-android");
    if (b) b.hidden = false;
  });

  function isIos() { return /iphone|ipad|ipod/i.test(navigator.userAgent || ""); }
  function isStandalone() {
    return (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
  }
  function csrfHeaders() {
    var h = { "Content-Type": "application/json" };
    var m = document.cookie.match(/(?:^|; )csrf-token=([^;]+)/);
    if (m) h["X-CSRF-Token"] = decodeURIComponent(m[1]);
    return h;
  }
  function b64ToBytes(s) {
    var p = (s + "=".repeat((4 - (s.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
    var raw = atob(p), out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }

  function pushSupported() {
    return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  }

  /* Permission is requested only from this toggle, never on open. */
  function enablePush(publicKey) {
    return Notification.requestPermission().then(function (perm) {
      if (perm !== "granted") throw new Error("Notifications are blocked for this app.");
      return navigator.serviceWorker.ready;
    }).then(function (reg) {
      return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(publicKey) });
    }).then(function (sub) {
      return fetch("/api/mobile/push/subscribe", {
        method: "POST", credentials: "same-origin", headers: csrfHeaders(), body: JSON.stringify(sub.toJSON())
      }).then(function (r) { if (!r.ok) throw new Error("Could not turn on push."); });
    });
  }

  function disablePush() {
    return navigator.serviceWorker.ready.then(function (reg) {
      return reg.pushManager.getSubscription();
    }).then(function (sub) {
      if (!sub) return;
      var endpoint = sub.endpoint;
      return sub.unsubscribe().then(function () {
        return fetch("/api/mobile/push/unsubscribe", {
          method: "POST", credentials: "same-origin", headers: csrfHeaders(), body: JSON.stringify({ endpoint: endpoint })
        });
      });
    });
  }

  function paintPush(card) {
    if (!pushSupported()) return;
    if (isIos() && !isStandalone()) {
      card.innerHTML = '<b>New-run alerts</b><p class="m-muted">On iPhone, alerts work in the installed app (iOS 16.4 or later). Install it first.</p>';
      return;
    }
    fetch("/api/mobile/push/config", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (cfg) {
      if (!cfg || !cfg.enabled) return;
      return navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) {
        card.innerHTML = '<label class="m-row"><span><b>New-run alerts</b><br><span class="m-muted">Off by default. A note when a sync brings a new run.</span></span>' +
          '<input type="checkbox" id="m-push-toggle"' + (sub ? " checked" : "") + '></label><p class="m-muted" id="m-push-msg"></p>';
        var t = document.getElementById("m-push-toggle"), msg = document.getElementById("m-push-msg");
        t.addEventListener("change", function () {
          var p = t.checked ? enablePush(cfg.public_key) : disablePush();
          p.then(function () { msg.textContent = ""; }, function (e) { t.checked = !t.checked; msg.textContent = e.message || "Failed."; });
        });
      });
    }).catch(function () {});
  }

  function mount() {
    var root = document.getElementById("m-main");
    if (!root) return;
    var html = '<div class="m-card" id="m-push-card" hidden></div>' +
      '<div class="m-card"><label class="m-row"><span><b>Timer sound</b><br><span class="m-muted">A beep when a rest or interval ends. Vibration stays on.</span></span>' +
      '<input type="checkbox" id="m-sound-toggle" aria-label="Timer sound"></label></div>';
    if (!isStandalone()) {
      html += '<div class="m-card"><b>Install</b>' +
        '<button type="button" class="m-keep" id="m-install-android" hidden>Install app</button>' +
        (isIos() ? '<button type="button" class="m-keep" id="m-install-ios">Install on iPhone</button>' : "") + "</div>";
    }
    html += '<div class="m-card"><a href="/m/more/checkin">Check in</a> · <a href="/m/race">Race plan</a></div>';
    html += '<div class="m-card" id="m-ios-guide" hidden><b>Install perf-coach</b><ol>' +
      STEPS.map(function (s) { return "<li>" + s[0] + (s[1] ? " <span class=\"m-muted\">" + s[1] + "</span>" : "") + "</li>"; }).join("") +
      "</ol></div>";
    root.innerHTML = html;
    var snd = document.getElementById("m-sound-toggle");
    if (snd && global.MStore) {
      MStore.getMeta("gym-sound").then(function (v) { snd.checked = v !== false; });
      snd.addEventListener("change", function () { MStore.setMeta("gym-sound", snd.checked); });
    }
    var card = document.getElementById("m-push-card");
    card.hidden = false;
    paintPush(card);
    var a = document.getElementById("m-install-android");
    if (a) {
      a.hidden = !deferredPrompt;
      a.onclick = function () { if (deferredPrompt) { deferredPrompt.prompt(); deferredPrompt = null; a.hidden = true; } };
    }
    var i = document.getElementById("m-install-ios");
    if (i) i.onclick = function () { document.getElementById("m-ios-guide").hidden = false; };
    if (isIos() && /\/m\/more\/install/.test(location.pathname)) document.getElementById("m-ios-guide").hidden = false;
  }

  global.MMore = { mount: mount };
})(window);
