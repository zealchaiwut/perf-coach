/* Home v4 shell (#2148): one fetch of /api/home/revamp, rendered as given. No calculation here. */
(function () {
  "use strict";
  var KEY = "pc_home_v4_etag", REFRESH_MS = 60000;
  var prevReview = null;
  var FAST = "/api/home/revamp?part=fast", SLOW = "/api/home/revamp?part=slow"; // #2170: progressive paint
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); };
  var $ = function (id) { return document.getElementById(id); };
  // #2179: last good payload per part in localStorage (key per user + part, with saved-at and API version).
  var SNAP_PREFIX = "pc_home_v4_snap:", SNAP_VERSION = 1, SNAP_MAX_MS = 24 * 3600 * 1000, uid = null, fromCache = false;
  var SHAPE = { fast: ["header", "kpis"], slow: ["lower_cards"] };
  function snapKey(u, part) { return SNAP_PREFIX + u + ":" + part; }
  function validShape(part, d) { return !!d && typeof d === "object" && SHAPE[part].every(function (k) { return k in d; }); }
  function snapClear(keepUid) { // drop every saved snapshot (sign out / different user)
    try {
      Object.keys(localStorage).forEach(function (k) {
        if (k.indexOf(SNAP_PREFIX) === 0 && (!keepUid || k.indexOf(SNAP_PREFIX + keepUid + ":") !== 0)) localStorage.removeItem(k);
      });
    } catch (e) {}
  }
  function snapSave(part, d) {
    if (!uid) return;
    try { localStorage.setItem(snapKey(uid, part), JSON.stringify({ v: SNAP_VERSION, at: Date.now(), uid: uid, data: d })); } catch (e) {}
  }
  function snapLoad(part) { // newest-saved snapshot for any user, validated; null when absent / stale / wrong version or shape
    try {
      var best = null;
      Object.keys(localStorage).forEach(function (k) {
        if (k.indexOf(SNAP_PREFIX) !== 0 || k.slice(-(part.length + 1)) !== ":" + part) return;
        var r = JSON.parse(localStorage.getItem(k));
        if (!r || r.v !== SNAP_VERSION || typeof r.at !== "number" || Date.now() - r.at > SNAP_MAX_MS || r.at > Date.now() + 60000 || !validShape(part, r.data)) {
          localStorage.removeItem(k); return;
        }
        if (!best || r.at > best.at) best = r;
      });
      return best;
    } catch (e) { return null; }
  }
  function ago(ms) {
    var m = Math.max(1, Math.round(ms / 60000));
    return m < 60 ? m + " min ago" : (m < 120 ? "1 hour ago" : Math.round(m / 60) + " hours ago");
  }
  function staleHint(at) { // fixed-height line: showing or hiding it never moves the layout
    var el = $("h4-stale"); if (!el) return;
    el.textContent = at ? "Updated " + ago(Date.now() - at) : "";
    el.style.visibility = at ? "visible" : "hidden";
  }
  function paintCached() {
    var f = snapLoad("fast"); if (!f) return;
    uid = f.uid; fromCache = true; data = f.data; render(f.data); shellReady = true; staleHint(f.at);
    var s = snapLoad("slow");
    if (s && s.uid === f.uid) { slowData = s.data; renderSlow(s.data); }
  }
  function onFresh(r, part, d) { // fresh response: identify the user, drop other users' snapshots, save
    var u = r.headers.get("X-User-Id");
    if (u) { if (uid && uid !== u) snapClear(u); uid = u; snapClear(u); }
    if (validShape(part, d)) snapSave(part, d);
  }
  window.HomeV4Snap = { clear: snapClear, key: snapKey, VERSION: SNAP_VERSION };
  var data = null, loadedAt = 0, etag = null, slowData = null, slowEtag = null;

  function minus(n) { return n < 0 ? "−" + Math.abs(n) : String(n); }
  function points(vals, w, h, pad) { // series -> SVG coordinates only
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), span = hi - lo || 1;
    return vals.map(function (v, i) {
      var x = vals.length > 1 ? (w * i) / (vals.length - 1) : w;
      return [x.toFixed(1), (pad + (h - 2 * pad) * (1 - (v - lo) / span)).toFixed(1)];
    });
  }
  function spark(vals, color) {
    if (!vals || vals.length < 2) return '<svg viewBox="0 0 260 34" aria-hidden="true"></svg>';
    var p = points(vals, 260, 34, 5), line = p.map(function (q) { return q.join(","); }).join(" "), last = p[p.length - 1];
    return '<svg viewBox="0 0 260 34" preserveAspectRatio="none" aria-hidden="true"><polygon points="0,34 ' + line +
      ' 260,34" fill="' + color + '" opacity="0.08"/><polyline class="h4-draw" points="' + line + '" fill="none" stroke="' + color +
      '" stroke-width="2.2" vector-effect="non-scaling-stroke"/><circle cx="' + last[0] + '" cy="' + last[1] + '" r="3.5" fill="' + color + '"/></svg>';
  }
  function series(arr) { return (arr || []).map(function (t) { return t.value; }).filter(function (v) { return v != null; }); }
  function tick(n, color) {
    return n == null ? '<span class="h4-big">–</span>' :
      '<span class="h4-big h4-tick" style="--h4n:' + Math.round(n) + (color ? ";color:" + color : "") + '"></span>';
  }
  function card(i, cls, href, inner, label) {
    var tag = href ? "a" : "div";
    return "<" + tag + ' class="h4-card h4-kpi h4-in ' + cls + '" style="--i:' + i + '"' + (href ? ' href="' + esc(href) + '"' : "") +
      ' aria-label="' + esc(label) + '">' + inner + "</" + tag + ">";
  }
  function kpiCards(k) {
    var L = k.lines || {}, out = [];
    var fit = k.fitness || {}, fat = k.fatigue || {}, fr = k.freshness || {}, wk = k.week || {}, tot = wk.totals || {}, race = k.race, w = L.weight || {};
    out.push(card(0, "h4-c2", "/v2/trends", '<span class="h4-lbl">Fitness</span><div class="h4-val">' + tick(fit.value, "#9dbbff") + "</div>" +
      spark(series(fit.trend), "#9dbbff") + '<span class="h4-sm">' + esc(L.fitness || "") + "</span>", "Fitness"));
    out.push(card(1, "h4-c2", "/v2/trends", '<span class="h4-lbl">Fatigue</span><div class="h4-val">' + tick(fat.value) + "</div>" +
      spark(series(fat.trend), "#fb923c") + '<span class="h4-sm">' + esc(L.fatigue || "") + "</span>", "Fatigue"));
    out.push(card(2, "h4-c2", "/v2/trends", '<span class="h4-lbl">Freshness</span><div class="h4-val"><span class="h4-big" style="color:#86efac">' +
      (fr.value == null ? "–" : (fr.value > 0 ? "+" : "") + minus(fr.value)) + "</span></div>" +
      spark(series(fr.trend), "#86efac") + '<span class="h4-sm">' + esc(L.freshness || "") + "</span>", "Freshness"));
    var wl = L.week || {};
    out.push(card(3, "h4-c2", "/v2/training", '<span class="h4-lbl">This week</span><div class="h4-val">' + tick(tot.done_tss) +
      '<span class="h4-sm">' + (wl.of != null ? "/ " + esc(wl.of) + " TSS" : "TSS") + '</span></div><div class="h4-pbar h4-bar"><i style="--w:' +
      esc(wl.pct || 0) + '%"></i></div><span class="h4-sm">' + esc(wl.sub || "") + "</span>", "This week"));
    var rl = L.race || {};
    out.push(card(4, "h4-c2", race ? window.RaceLink.seasonHref(race.id) : null, race ? '<span class="h4-lbl">' + esc(race.name) + '</span><div class="h4-val">' +
      tick(race.days_to_race, "#fdba74") + '<span class="h4-sm">days</span></div><div class="h4-pbar h4-bar"><i style="--w:' + esc(rl.pct || 0) +
      '%;background:#fdba74"></i></div><span class="h4-sm">' + esc(rl.sub || "") + "</span>" :
      '<span class="h4-lbl">Next goal race</span><div class="h4-val"><span class="h4-big">–</span></div><span class="h4-sm">No race set</span>', "Next goal race"));
    out.push(card(5, "h4-c2", "#checkin", '<span class="h4-lbl">Weight \u00b7 ' + esc(w.label || "7-day average") + '</span><div class="h4-val"><span class="h4-big" data-ck-weight-num>' +
      (w.value == null ? "–" : esc(w.value)) + '</span><span class="h4-sm">kg</span></div>' +
      spark(series(w.trend), "#5eead4") + '<span class="h4-sm">' + esc(w.sub || "") + "</span>", "Weight, open check-in"));
    return out.join("");
  }
  function chip(cls, href, label, dot) {
    return '<a class="h4-chip ' + cls + '" href="' + esc(href) + '">' + (dot ? "<i></i>" : "") + esc(label) + "</a>";
  }
  var SYNC = { green: ["green", "up to date"], amber: ["amber", "needs attention"], red: ["red", "not connected"] };
  function chips(c) {
    c = c || {};
    var out = [];
    if (c.review_count) out.push('<a class="h4-chip h4-chip--review" href="#your-days"><i></i><span data-rc>' + esc(c.review_count) + "</span> to review</a>");
    (c.chips || []).forEach(function (x) {
      if (/^(strava|stryd)_/.test(x.id)) return;
      out.push(chip("", x.id === "weekly_checkin" ? "#checkin" : (x.href || "#"), x.id === "weekly_checkin" ? "Weekly check-in due" : x.label));
    });
    ["stryd", "strava"].forEach(function (s) {
      var st = (c.sync || {})[s]; if (!st) return;
      var m = SYNC[st] || SYNC.amber;
      out.push(chip("h4-chip--" + m[0], "/v2/settings#integrations", s.charAt(0).toUpperCase() + s.slice(1) + " · " + (((c.sync_words || {})[s]) || m[1]), true));
    });
    return out.join("");
  }
  function greeting(name) {
    var tz = window.AppCommon.TIMEZONE || "Asia/Bangkok", h = 9;
    try { h = parseInt(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hour12: false, timeZone: tz }).format(new Date()), 10); } catch (e) {}
    var hello = h < 12 ? "Good morning" : (h < 18 ? "Good afternoon" : "Good evening");
    return name ? hello + ", " + name : hello;
  }
  // Section name in payload.errors -> the card that shows it (#2165).
  var SECTION_HOST = { kpis: "h4-kpis", checkin: "checkin", your_days: "your-days", next_race: "next-race", week_strip: "week",
    signal: "signal", load_balance: "load", trends: "trend", anchors: "anchors", results: "results" };
  function sectionErrors(d) {
    (d.errors || []).forEach(function (name) {
      var host = SECTION_HOST[name] && $(SECTION_HOST[name]);
      if (!host) return;
      host.innerHTML = '<p class="h4-err" role="alert" style="color:#5f6b84;font-size:14px">Could not load state. ' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-h4-section-retry="' + esc(name) + '">Retry</button></p>';
      host.querySelector("[data-h4-section-retry]").addEventListener("click", function () { load(true); });
    });
  }
  function render(d) { // fast part: first paint
    var hd = d.header || {};
    $("h4-greet").textContent = greeting(hd.display_name);
    $("h4-date").textContent = hd.line || "";
    $("h4-chips").innerHTML = chips(d.chips);
    $("h4-kpis").innerHTML = kpiCards(d.kpis || {});
    window.HomeV4Checkin.render(d.checkin);
    window.HomeV4Days.render(d.your_days);
    window.HomeV4Race.render(d.next_race);
    window.HomeV4Week.render(d.week_strip);
    sectionErrors(d);
    window.HomeV4Motion.tickerFallback($("h4-kpis"));
    var rc = d.chips && d.chips.review_count, rn = typeof document.querySelector === "function" ? document.querySelector(".h4-chip--review [data-rc]") : null;
    if (rn && rc && window.HomeV4Motion.tick) { if (prevReview != null) rn.setAttribute("data-val", String(prevReview)); window.HomeV4Motion.tick(rn, rc); }
    prevReview = rc || 0;
  }
  function renderSlow(d) { // slow part: lower cards replace their skeletons in place
    window.HomeV4Lower.render(d.lower_cards);
    sectionErrors(d);
    $("h4-root").setAttribute("aria-busy", "false");
  }
  function fail() {
    $("h4-kpis").innerHTML = '<p class="h4-err" style="grid-column:1/-1">Could not load Home. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="h4-retry">Retry</button></p>';
    $("h4-retry").addEventListener("click", function () { load(true); });
  }
  function getPart(url, tag, force) {
    var headers = {}, known = tag === "slow" ? slowEtag : etag;
    if (known && !force) headers["If-None-Match"] = known;
    return fetch(url, { credentials: "same-origin", headers: headers }).then(function (r) {
      if (r.status === 304) return null;
      if (r.status === 401) snapClear(); // signed out elsewhere: never show saved numbers
      if (!r.ok) throw new Error(String(r.status));
      if (tag === "slow") slowEtag = r.headers.get("ETag"); else etag = r.headers.get("ETag");
      return r.json().then(function (d) { onFresh(r, tag, d); return d; });
    });
  }
  // #2175: both parts are requested in the same tick. Each renders on arrival; a slow part that
  // lands before the fast one is held (pendingSlow) until the shell is painted, never dropped.
  var shellReady = false, pendingSlow = null;
  function paintSlow(d) { slowData = d; renderSlow(d); }
  function slowDone() { if (!slowData) $("h4-root").setAttribute("aria-busy", "false"); }
  function slowErrorState() {
    ["trend", "signal", "load", "anchors", "results"].forEach(function (id) {
      var host = $(id); if (!host || host.querySelector(".h4-err")) return;
      host.innerHTML = '<p class="h4-err" role="alert" style="color:#5f6b84;font-size:14px">Could not load state. ' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-h4-slow-retry>Retry</button></p>';
      host.querySelector("[data-h4-slow-retry]").addEventListener("click", function () { load(true); });
    });
    $("h4-root").setAttribute("aria-busy", "false");
  }
  function onSlow(d) {
    if (!d) return slowDone();
    if (shellReady) paintSlow(d); else pendingSlow = d;
  }
  function loadSlow(force, retried) {
    return getPart(SLOW, "slow", force).then(onSlow).catch(function () {
      if (slowData) return slowDone();
      if (!retried) return new Promise(function (res) { setTimeout(res, 2000); }).then(function () { return loadSlow(force, true); });
      slowErrorState(); // only the slow cards; the fast part stays intact
    });
  }
  function loadFast(force) {
    return getPart(FAST, "fast", force).then(function (d) {
      loadedAt = Date.now();
      if (d) { data = d; render(d); }
      if (fromCache) { fromCache = false; staleHint(0); }
      shellReady = true;
      if (pendingSlow) { var p = pendingSlow; pendingSlow = null; paintSlow(p); }
    }).catch(function () { shellReady = true; if (!data) fail(); if (pendingSlow) { var p = pendingSlow; pendingSlow = null; paintSlow(p); } });
  }
  function load(force) {
    shellReady = !!data; // reloads: shell already painted
    var slow = loadSlow(force), fast = loadFast(force); // issued in the same tick
    return Promise.all([fast, slow]);
  }
  document.addEventListener("DOMContentLoaded", function () {
    window.HomeV4Motion.spotlight($("h4-grid"));
    window.HomeV4Race.init($("next-race"));
    window.HomeV4Week.init($("week"));
    window.HomeV4Checkin.init($("checkin"), function () { load(true); });
    window.HomeV4Days.init($("your-days"), function () { load(); });
    paintCached();
    load();
  });
  var weekTimer = null; // #2260: any plan write (Home or Week board) reloads the strip and Your days from the owner
  window.addEventListener("week-changed", function () {
    clearTimeout(weekTimer);
    weekTimer = setTimeout(function () { if (shellReady) load(true); }, 250);
  });
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && data && Date.now() - loadedAt > REFRESH_MS) load();
  });
  function setRefreshing(on) {
    ["week", "your-days"].forEach(function (id) {
      var el = $(id);
      if (!el) return;
      el.classList.toggle("h4-refreshing", on);
      if (on) el.setAttribute("aria-busy", "true");
      else el.removeAttribute("aria-busy");
    });
  }
  var logRefreshTimer = 0;
  function onLogRefresh() {
    clearTimeout(logRefreshTimer);
    logRefreshTimer = setTimeout(function () {
      setRefreshing(true);
      load(true).then(function () { setRefreshing(false); }, function () { setRefreshing(false); });
    }, 80);
  }
  window.addEventListener("v2:log-refresh", onLogRefresh);
  window.addEventListener("review:changed", onLogRefresh); // #2350: a cached Home never shows an old type/RPE
})();
