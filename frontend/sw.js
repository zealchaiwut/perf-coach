/* PWA service worker. Cache name includes the repo VERSION. */
var CACHE = "pc-shell-v0.2.0-r6";
var PRECACHE = [
  "/m/week",
  "/m/today",
  "/m/gym",
  "/m/log",
  "/m/body",
  "/css/m.css",
  "/css/m-gym.css",
  "/css/m-v3.css",
  "/js/lib/app-common.js",
  "/js/lib/race-link.js",
  "/js/lib/session-card.js",
  "/js/m/format.js",
  "/js/m/store.js",
  "/js/m/sync.js",
  "/js/m/status.js",
  "/js/m/today.js",
  "/js/m/gym-session.js",
  "/js/m/gym-resume.js",
  "/js/m/gym.js",
  "/js/m/gym-swap.js",
  "/js/m/timer.js",
  "/js/m/body.js",
  "/js/m/week.js",
  "/js/m/review.js",
  "/js/m/more.js",
  "/js/m/race.js",
  "/js/m/shell.js",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/shortcut-gym-96.png",
  "/icons/shortcut-review-96.png",
  "/icons/shortcut-check-96.png",
  "/icons/shortcut-race-96.png",
  "/manifest.webmanifest"
];

// Pages are all the same shell; the HTML links assets with ?v= cache-busters, so
// lookups ignore the query string (the precache holds the current files).
var MATCH = { ignoreSearch: true };

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      return cache.addAll(PRECACHE.map(function (u) { return new Request(u, { cache: "reload" }); }));
    }).catch(function () {
      return undefined;
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) {
        return caches.delete(k);
      }));
    }).then(function () {
      return self.clients.claim();
    })
  );
});

function networkWithTimeout(request, ms) {
  var ctrl = new AbortController();
  var t = setTimeout(function () { ctrl.abort(); }, ms);
  return fetch(request, { signal: ctrl.signal, credentials: "same-origin" }).finally(function () {
    clearTimeout(t);
  });
}

self.addEventListener("fetch", function (event) {
  var req = event.request;
  var url = new URL(req.url);
  if (req.method !== "GET") return;

  if (url.pathname === "/api/mobile/bundle") {
    var firstLoad = req.headers.get("X-Bundle-First") === "1";
    event.respondWith(
      networkWithTimeout(req, firstLoad ? 10000 : 4000).catch(function () {
        return new Response("", { status: 504, statusText: "bundle-timeout" });
      })
    );
    return;
  }

  if (url.pathname.indexOf("/api/") === 0) {
    event.respondWith(fetch(req));
    return;
  }

  var isFont = url.hostname.indexOf("fonts.g") !== -1 || url.hostname.indexOf("gstatic") !== -1;
  if (isFont) {
    event.respondWith(
      caches.open(CACHE).then(function (cache) {
        return cache.match(req).then(function (hit) {
          var net = fetch(req).then(function (res) {
            if (res && res.ok) cache.put(req, res.clone());
            return res;
          }).catch(function () { return hit; });
          return hit || net;
        });
      })
    );
    return;
  }

  event.respondWith(
    caches.match(req, MATCH).then(function (hit) {
      if (hit) return hit;
      if (url.pathname.indexOf("/m/") === 0 || url.pathname === "/m") {
        return caches.match("/m/week", MATCH).then(function (shell) {
          return shell || fetch(req);
        });
      }
      return fetch(req).then(function (res) {
        return res;
      }).catch(function () {
        return caches.match("/m/week", MATCH);
      });
    })
  );
});

self.addEventListener("message", function (event) {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

/* Web Push (#2241): the server sends fixed text; the phone only shows it. */
self.addEventListener("push", function (event) {
  var d = {};
  try { d = event.data ? event.data.json() : {}; } catch (e) { d = {}; }
  event.waitUntil(self.registration.showNotification(d.title || "perf-coach", {
    body: d.body || "",
    icon: "/icons/icon-192.png",
    data: { url: d.url || "/m/week" }
  }));
});

self.addEventListener("notificationclick", function (event) {
  event.notification.close();
  var url = (event.notification.data && event.notification.data.url) || "/m/week";
  event.waitUntil(self.clients.openWindow(url));
});
