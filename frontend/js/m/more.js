/* More tab (#2369, board 17o): check-in history, sync, app settings, install, web app, sign out.
   Reads the cached bundle only; every card is drawn only when it has something to say. Formatting is MFormat. */
(function (global) {
  "use strict";
  var NOW = function () { return Date.now(); };

  function esc(v) { return AppCommon.escapeHtml(v == null ? "" : String(v)); }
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


  function chartSvg(pts) {
    pts = (pts || []).filter(function (w) { return w && w.kg != null; });
    if (pts.length < 2) return "";
    var kgs = pts.map(function (p) { return Number(p.kg); });
    var trends = pts.map(function (p) { return p.trend_kg != null ? Number(p.trend_kg) : Number(p.kg); });
    var lo = Math.min.apply(null, kgs.concat(trends)) - 0.3, hi = Math.max.apply(null, kgs.concat(trends)) + 0.3;
    var span = hi - lo || 1, w = 340, h = 110;
    function x(i) { return 10 + (i / (pts.length - 1)) * (w - 20); }
    function y(v) { return h - 10 - ((v - lo) / span) * (h - 20); }
    var dots = pts.map(function (p, i) { return '<circle cx="' + x(i).toFixed(1) + '" cy="' + y(Number(p.kg)).toFixed(1) + '" r="3" fill="#c7d7f5"></circle>'; }).join("");
    var line = trends.map(function (v, i) { return x(i).toFixed(1) + "," + y(v).toFixed(1); }).join(" ");
    return '<svg viewBox="0 0 ' + w + " " + h + '" class="m-chart" role="img" aria-label="Weight trend, 8 weeks">' + dots +
      '<polyline points="' + line + '" fill="none" stroke="#1f3b8a" stroke-width="2.5" stroke-linejoin="round"></polyline>' +
      '<circle cx="' + x(pts.length - 1).toFixed(1) + '" cy="' + y(trends[trends.length - 1]).toFixed(1) + '" r="5" fill="#1f3b8a"></circle></svg>';
  }

  /** Seven days from the bundle (server order is newest first). No card when no day has a weight or feet count. */
  function historyHtml(bundle) {
    var days = ((bundle.checkin && bundle.checkin.days) || []).slice().reverse();
    if (!days.some(function (d) { return d.weight_kg != null || d.feet != null; })) return "";
    return '<div class="m-card"><div class="m-row"><span class="m-kicker m-kicker--grey">CHECK-IN HISTORY</span><span class="m-muted">7 days</span></div>' +
      '<div class="m-hist">' + days.map(function (d) {
        return '<div><span class="m-muted">' + esc(MFormat.weekday(d.date)) + '</span><b class="m-mono">' + MFormat.weight(d.weight_kg) +
          '</b><span class="m-muted">feet ' + (d.feet == null ? "\u2014" : esc(d.feet)) + "</span></div>";
      }).join("") + "</div></div>";
  }

  function trendHtml(bundle) {
    var pts = (bundle.body && bundle.body.weeks8) || [];
    var svg = chartSvg(pts);
    if (!svg) return "";
    var b = bundle.body;
    return '<div class="m-card"><div class="m-row"><span class="m-kicker m-kicker--grey">WEIGHT TREND</span><span class="m-muted">8 weeks</span></div>' +
      (b.trend_kg != null ? '<div class="m-mono m-lg">' + MFormat.weight(b.trend_kg) + ' kg</div><span class="m-muted">' + ((b.numbers && b.numbers.trend && b.numbers.trend.label) || "Trend") + '</span>' : "") + svg +
      '<span class="m-muted">Dots are weigh-ins; the line is the smoothed trend.</span></div>';
  }

  function syncState(ops, snap) {
    var bad = ops.filter(function (o) { return o.conflict; }).length;
    if (bad) return { text: bad + " need" + (bad === 1 ? "s" : "") + " attention", cls: "m-st--warn" };
    if (snap && snap.needsSignIn) return { text: "sign in to send", cls: "m-st--warn" };
    if (ops.length) return { text: ops.length + " waiting", cls: "m-st--wait" };
    return { text: "all sent", cls: "m-st--ok" };
  }

  function syncHtml(ops, snap, usage) {
    var st = syncState(ops, snap);
    var last = snap && snap.lastSyncedAt ? "Last sync " + MFormat.timeOfDay(snap.lastSyncedAt) + " \u00b7 " : "";
    return '<div class="m-card"><div class="m-row"><span class="m-kicker m-kicker--grey">SYNC</span><span class="m-st ' + st.cls + '">' + st.text + "</span></div>" +
      '<div class="m-row"><span>' + last + "waiting " + ops.length + '</span><button type="button" class="m-btn m-btn--ink" id="m-more-sync">Sync now</button></div>' +
      '<div class="m-row"><span class="m-muted">' + (usage ? "Stored on this phone " + MFormat.megabytes(usage.usage) + " \u00b7 21 days" : "") +
      '</span><a class="m-link" href="/m/more/sync">Sync log \u203a</a></div></div>';
  }

  function toggleRow(label, id, hint) {
    return '<label class="m-row m-line"><span>' + label + (hint ? '<br><span class="m-muted">' + hint + "</span>" : "") +
      '</span><input type="checkbox" id="' + id + '" aria-label="' + esc(label) + '"></label>';
  }

  function appHtml(ios, android) {
    var rows = toggleRow("Gym sounds and flash", "m-sound-toggle", "A beep when a rest or interval ends. Vibration stays on.") +
      '<div id="m-push-row" hidden></div>';
    if (ios) rows += '<a class="m-row m-line m-link" href="/m/more/install"><span>Install on iPhone</span><span class="m-muted">How to \u203a</span></a>';
    if (android) rows += '<button type="button" class="m-row m-line m-linkbtn" id="m-install-android"><span>Install app</span><span class="m-muted">Add to home screen \u203a</span></button>';
    return '<div class="m-card"><span class="m-kicker m-kicker--grey">APP</span>' + rows + "</div>";
  }

  function signOutHtml(n) {
    return '<div class="m-card m-card--warn" id="m-signout-warn" hidden><b>' + n + " change" + (n === 1 ? "" : "s") + " waiting to sync</b>" +
      '<span class="m-muted">Signing out now leaves them on this phone until you sign in again.</span>' +
      '<div class="m-row"><button type="button" class="m-btn" id="m-signout-cancel">Stay signed in</button><button type="button" class="m-btn m-btn--ink" id="m-signout-go">Sign out anyway</button></div></div>' +
      '<button type="button" class="m-linkbtn m-signout" id="m-signout">Sign out of this phone</button>';
  }

  function signOut() {
    return MStore.getMeta("device-id").then(function (id) {
      var h = csrfHeaders();
      var drop = id ? fetch("/api/mobile/devices/" + encodeURIComponent(id), { method: "DELETE", credentials: "same-origin", headers: h }).catch(function () {}) : Promise.resolve();
      return drop.then(function () { return fetch("/api/auth/logout", { method: "POST", credentials: "same-origin", headers: h }); });
    }).catch(function () {}).then(function () { location.href = "/login"; });
  }

  function paintPush(card) {
    if (!pushSupported()) return;
    if (isIos() && !isStandalone()) {
      return;  /* the install guide covers iPhone alerts; no extra card */
    }
    fetch("/api/mobile/push/config", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (cfg) {
      if (!cfg || !cfg.enabled) return;
      return navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) {
        card.hidden = false;
        card.innerHTML = '<label class="m-row m-line"><span>Notify when a new run syncs</span>' +
          '<input type="checkbox" id="m-push-toggle" aria-label="Notify when a new run syncs"' + (sub ? " checked" : "") + '></label><p class="m-muted" id="m-push-msg"></p>';
        var t = document.getElementById("m-push-toggle"), msg = document.getElementById("m-push-msg");
        t.addEventListener("change", function () {
          var p = t.checked ? enablePush(cfg.public_key) : disablePush();
          p.then(function () { msg.textContent = ""; }, function (e) { t.checked = !t.checked; msg.textContent = e.message || "Failed."; });
        });
      });
    }).catch(function () {});
  }

  function installScreen(root) {
    var head = document.querySelector(".m-head");
    if (head) head.hidden = true;
    root.className = "m-main m-more";
    root.innerHTML = '<a class="m-link m-back" href="/m/more">\u2039 More</a>' + (MInstall.isIos() && !MInstall.isStandalone() ? MInstall.guideHtml() : "");
    if (!root.querySelector(".m-install")) location.replace("/m/more");
  }

  function paint(root, bundle, ops, usage) {
    var snap = MSync.snapshot();
    var kind = MInstall.kind();
    var html = historyHtml(bundle) + trendHtml(bundle) + syncHtml(ops, snap, usage) + appHtml(kind === "ios", kind === "android") +
      '<a class="m-card m-line m-link" href="/" id="m-web"><span>Open the full web app</span><span class="m-muted">\u203a</span></a>' + signOutHtml(ops.length);
    root.className = "m-main m-more";
    root.innerHTML = html;
    var sub = document.getElementById("m-sub");
    if (sub) MStore.getMeta("user-name").then(function (n) { sub.textContent = (MDeviceName.deviceName(navigator.userAgent)) + (n ? " \u00b7 signed in as " + n : ""); });
    var snd = document.getElementById("m-sound-toggle");
    MStore.getMeta("gym-sound").then(function (v) { snd.checked = v !== false; });
    snd.addEventListener("change", function () { MStore.setMeta("gym-sound", snd.checked); });
    document.getElementById("m-more-sync").addEventListener("click", function () { MSync.syncNow(); });
    var a = document.getElementById("m-install-android");
    if (a) a.addEventListener("click", function () { MInstall.prompt(); });
    var warn = document.getElementById("m-signout-warn");
    document.getElementById("m-signout").addEventListener("click", function () { if (ops.length) warn.hidden = false; else signOut(); });
    document.getElementById("m-signout-cancel").addEventListener("click", function () { warn.hidden = true; });
    document.getElementById("m-signout-go").addEventListener("click", signOut);
    paintPush(document.getElementById("m-push-row"));
  }

  function mount() {
    var root = document.getElementById("m-main");
    if (!root) return;
    if (/\/m\/more\/install/.test(location.pathname)) return installScreen(root);
    function draw() {
      Promise.all([MStore.getBundle(), MStore.listOutbox(), MStore.storageUsage ? MStore.storageUsage().catch(function () { return null; }) : null]).then(function (r) {
        paint(root, (r[0] && r[0].payload) || {}, r[1] || [], r[2]);
      });
    }
    draw();
    global.addEventListener("pc:bundle", draw);
    global.addEventListener("pc:install", draw);
    global.addEventListener("pc:sync", function () { if (!document.getElementById("m-signout-warn") || document.getElementById("m-signout-warn").hidden) draw(); });
    if (navigator.onLine) fetch("/api/auth/me", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (u) { if (u && u.name) MStore.setMeta("user-name", u.name); }).catch(function () {});
  }

  global.MMore = { mount: mount, historyHtml: historyHtml, trendHtml: trendHtml, syncState: syncState, appHtml: appHtml };
})(window);
