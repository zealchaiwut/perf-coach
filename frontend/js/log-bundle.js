;/* --- /js/lib/app-common.js --- */
// Shared escaping and date helpers (issue #1603).
//
// Two helpers were retyped on nearly every page, and the copies drifted:
//
//   escapeHtml — 28 separate definitions under six names (esc, _esc, _escHtml,
//     escapeHtml, escapeAttr, escAttr) plus one .replace() chain inlined at a
//     call site. Only 4 escaped the apostrophe, so a string
//     containing ' could break out of a single-quoted HTML attribute on most
//     pages while the identical content was safe on others. training-plan.js
//     held both variants in two closures — the file disagreed with itself.
//     training.js's escapeAttr did not escape & at all, which means data
//     containing "&lt;" rendered as "<".
//
//   todayISO — 11 files asked the DEVICE what day it is, not 2 as first
//     thought: some via local getters on `new Date()`, some via
//     `toISOString()`, which is UTC and therefore reports YESTERDAY during
//     Bangkok mornings. training-log.js's copy drives the is-today highlight,
//     the default `to` filter and the date picker's max — the "no future dates"
//     rule mirroring a backend constraint. This is the frontend half of the
//     same root cause as #1600, and it is a bug rather than a preference:
//     perf-coach is a single-timezone app and the backend now pins Bangkok
//     everywhere, so a device-local frontend can only disagree with it.
//
// No build step in this project (plain <script> tags served as FileResponse),
// so this attaches its API to `window.AppCommon` and must be loaded as a
// classic script BEFORE the page scripts. Page-level helpers keep their short
// local names and delegate here, so call sites are untouched and there is still
// exactly one implementation.
(function (global) {
  'use strict';

  var BANGKOK = 'Asia/Bangkok';

  // ── Escaping ──────────────────────────────────────────────────────────────

  var HTML_ENTITIES = {
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  };

  // Escapes all five characters. The apostrophe is included deliberately: this
  // codebase builds markup by string concatenation and uses single-quoted
  // attributes in places, so omitting it leaves an attribute-injection hole
  // that varies page to page.
  //
  // `&` must be replaced first, which the character-class approach gets right
  // for free — a sequence of .replace() calls that escapes & last will double
  // escape the entities it just produced.
  function escapeHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return HTML_ENTITIES[c];
    });
  }

  // Attribute values need exactly the same treatment as text content here.
  // Kept as a distinct name only because call sites use it; it is not a
  // weaker variant, which is what the old training.js/nav.js copies were.
  function escapeAttr(s) {
    return escapeHtml(s);
  }

  // ── Dates ─────────────────────────────────────────────────────────────────

  // Today in Bangkok, as YYYY-MM-DD. 'en-CA' is the locale trick that yields
  // ISO order; the timeZone option is what makes it independent of the device.
  function todayISO() {
    return new Date().toLocaleDateString('en-CA', { timeZone: BANGKOK });
  }

  // A Date whose LOCAL getters read Bangkok wall-clock time.
  //
  // Most call sites here don't want a string — they want to do arithmetic
  // (`d.setMonth(d.getMonth() - 3)`, `d.getDay()`, "90 days ago") and then
  // format. Handing them this lets that code stay exactly as written while
  // reading the right clock.
  //
  // The object is deliberately a lie about its own timezone: it holds Bangkok
  // wall time labelled as local. `getFullYear/getMonth/getDate/getDay/getHours`
  // are correct on it; **`toISOString()` and `getTime()` are not** — they would
  // re-apply the device offset. Use todayISO()/toISODate() to serialize.
  function nowBangkok() {
    return new Date(new Date().toLocaleString('en-US', { timeZone: BANGKOK }));
  }

  // Any Date rendered as a Bangkok YYYY-MM-DD.
  function toISODate(d) {
    var date = d instanceof Date ? d : new Date(d);
    if (isNaN(date.getTime())) return null;
    return date.toLocaleDateString('en-CA', { timeZone: BANGKOK });
  }

  // Shift an ISO date string by whole days without going through local time.
  // Parsing 'YYYY-MM-DD' with `new Date()` yields UTC midnight, so adding days
  // in UTC and formatting in UTC keeps the arithmetic exact — using the
  // Bangkok formatter here would shift the result back by a day.
  function addDaysISO(iso, n) {
    var d = new Date(iso + 'T00:00:00Z');
    if (isNaN(d.getTime())) return null;
    d.setUTCDate(d.getUTCDate() + Number(n || 0));
    return d.toISOString().slice(0, 10);
  }

  function readCsrfCookie() {
    var m = document.cookie.match(/(?:^|;\s*)csrf-token=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  function csrfToken() {
    var cached = readCsrfCookie();
    if (cached) return Promise.resolve(cached);
    return fetch('/api/csrf-token', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (body) {
        var t = (body && body.csrf_token) || '';
        if (t) {
          document.cookie = 'csrf-token=' + encodeURIComponent(t) + '; Path=/; SameSite=Lax';
        }
        return t || readCsrfCookie();
      })
      .catch(function () { return ''; });
  }

  function raceBadgeKind(r) {
    if (r && r.race_type === "checkpoint" && !r.priority) return "CP";
    return (r && r.priority) || "?";
  }

  function racePriorityBadge(r) {
    var kind = raceBadgeKind(r);
    var mod = kind === "CP" ? "cp" : String(kind).toLowerCase();
    return '<span class="rv-race-pr rv-race-pr--' + escapeHtml(mod) + '">' + escapeHtml(kind) + "</span>";
  }

  function fetchWithCsrf(url, options) {
    options = options || {};
    var method = (options.method || 'GET').toUpperCase();
    if (method === 'GET' || method === 'HEAD' || method === 'OPTIONS') {
      options.credentials = options.credentials || 'same-origin';
      return fetch(url, options);
    }
    return csrfToken().then(function (token) {
      options.credentials = options.credentials || 'same-origin';
      options.headers = Object.assign({}, options.headers || {});
      if (token) options.headers['X-CSRF-Token'] = token;
      return fetch(url, options);
    });
  }

  global.AppCommon = {
    escapeHtml: escapeHtml,
    escapeAttr: escapeAttr,
    todayISO: todayISO,
    nowBangkok: nowBangkok,
    toISODate: toISODate,
    addDaysISO: addDaysISO,
    raceBadgeKind: raceBadgeKind,
    racePriorityBadge: racePriorityBadge,
    csrfToken: csrfToken,
    fetchWithCsrf: fetchWithCsrf,
    TIMEZONE: BANGKOK
  };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/lib/a11y.js --- */
/* #2379 One dialog helper for every drawer, dialog and popover, plus screen-reader announcements.
   A11y.open(el, {onClose, initialFocus, trigger, modal})  focus moves in; Tab stays in; Escape closes the top one;
   A11y.close(el)  releases the page behind and returns focus.  A11y.announce(text, {assertive}) fills a live region. */
(function (global) {
  'use strict';
  var stack = [];
  var inertCount = typeof WeakMap === 'function' ? new WeakMap() : null;
  var FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

  function visible(n) { return !n.hidden && !(n.closest && n.closest('[hidden]')) && (n.offsetWidth || n.offsetHeight || n.getClientRects().length); }
  function focusables(el) { return [].slice.call(el.querySelectorAll(FOCUSABLE)).filter(visible); }

  function setInert(el, on) {
    var out = [];
    var node = el;
    while (node && node !== document.body && node.parentNode) {
      [].forEach.call(node.parentNode.children, function (sib) {
        if (sib === node || sib.tagName === 'SCRIPT' || sib.tagName === 'LINK' || sib.getAttribute('aria-live') || /backdrop|scrim/.test(sib.className || '') || sib.getAttribute('role') === 'status') return;
        out.push(sib);
      });
      node = node.parentNode;
    }
    out.forEach(function (n) {
      var c = (inertCount.get(n) || 0) + (on ? 1 : -1);
      if (c < 0) c = 0;
      inertCount.set(n, c);
      if (c > 0) n.setAttribute('inert', ''); else n.removeAttribute('inert');
    });
    return out;
  }

  function top() { return stack.length ? stack[stack.length - 1] : null; }

  function onKey(ev) {
    var t = top();
    if (!t || ev.defaultPrevented) return;
    if (ev.key === 'Escape') {
      if (t.opts.canClose && t.opts.canClose(ev) === false) return;
      ev.preventDefault();
      if (t.opts.onClose) t.opts.onClose(); else close(t.el);
    } else if (ev.key === 'Tab') {
      var f = focusables(t.el);
      if (!f.length) { ev.preventDefault(); t.el.focus(); return; }
      var first = f[0], last = f[f.length - 1], a = document.activeElement;
      if (!t.el.contains(a)) { ev.preventDefault(); first.focus(); }
      else if (ev.shiftKey && (a === first || a === t.el)) { ev.preventDefault(); last.focus(); }
      else if (!ev.shiftKey && a === last) { ev.preventDefault(); first.focus(); }
    }
  }

  function find(el) { for (var i = stack.length - 1; i >= 0; i--) if (stack[i].el === el) return i; return -1; }

  function open(el, opts) {
    if (!el) return;
    opts = opts || {};
    if (find(el) >= 0) return;
    var entry = { el: el, opts: opts, trigger: opts.trigger || document.activeElement, modal: opts.modal !== false };
    if (!el.hasAttribute('role')) el.setAttribute('role', 'dialog');
    if (inertCount) { inertCount.set(el, 0); el.removeAttribute('inert'); } // a dialog opened on top of another must be reachable
    if (entry.modal) { el.setAttribute('aria-modal', 'true'); if (inertCount) setInert(el, true); }
    if (!stack.length) document.addEventListener('keydown', onKey);
    stack.push(entry);
    if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
    var target = (typeof opts.initialFocus === 'string' ? el.querySelector(opts.initialFocus) : opts.initialFocus) || focusables(el)[0] || el;
    try { target.focus(); } catch (e) { /* ignore */ }
  }

  function close(el) {
    var i = find(el);
    if (i < 0) return;
    var entry = stack.splice(i, 1)[0];
    if (entry.modal && inertCount) setInert(el, false);
    if (!stack.length) document.removeEventListener('keydown', onKey);
    var t = entry.trigger;
    if (t && t.focus && document.contains(t)) { try { t.focus(); } catch (e) { /* ignore */ } }
  }

  /* Live regions: one polite, one assertive, created once. */
  function region(assertive) {
    var id = assertive ? 'a11y-live-assertive' : 'a11y-live-polite';
    var r = document.getElementById(id);
    if (!r) {
      r = document.createElement('div');
      r.id = id; r.className = 'sr-only';
      r.setAttribute('role', assertive ? 'alert' : 'status');
      r.setAttribute('aria-live', assertive ? 'assertive' : 'polite');
      r.setAttribute('aria-atomic', 'true');
      document.body.appendChild(r);
    }
    return r;
  }
  function announce(text, o) {
    var r = region(!!(o && o.assertive));
    r.textContent = '';
    global.setTimeout(function () { r.textContent = String(text == null ? '' : text); }, 30);
  }

  function skipLink() {
    if (document.querySelector('.a11y-skip')) return;
    var main = document.querySelector('main, [role="main"]');
    if (!main) return;
    if (!main.id) main.id = 'a11y-main';
    var a = document.createElement('a');
    a.className = 'a11y-skip'; a.href = '#' + main.id; a.textContent = 'Skip to content';
    a.addEventListener('click', function () { main.setAttribute('tabindex', '-1'); main.focus(); });
    document.body.insertBefore(a, document.body.firstChild);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', skipLink); else skipLink();

  /* For hosts whose content is swapped in and out by many code paths: open when a dialog appears, close when it is gone. */
  function watch(host, opts) {
    if (!host || host._a11yWatch || typeof MutationObserver !== 'function') return;
    var lastTrigger = null, active = null;
    document.addEventListener('focusin', function (e) { if (!host.contains(e.target)) lastTrigger = e.target; });
    function sync() {
      var dlg = !host.hidden && host.querySelector('[role="dialog"]');
      if (dlg && active !== dlg) {
        if (active) close(active);
        active = dlg;
        open(dlg, { trigger: lastTrigger || document.activeElement, onClose: opts && opts.onClose ? opts.onClose : function () { var b = host.querySelector('[data-close]'); if (b) b.click(); else { host.hidden = true; host.innerHTML = ''; } }, canClose: opts && opts.canClose });
      } else if (!dlg && active) { var a = active; active = null; close(a); }
    }
    host._a11yWatch = new MutationObserver(sync);
    host._a11yWatch.observe(host, { childList: true, attributes: true, attributeFilter: ['hidden'] });
  }

  /* Structure pass: heading per card, names for focusable chart groups, hidden decoration. Runs as content renders. */
  var CARD_LABELS = '.h4-card > .h4-lbl, .v3-card > .rv-label:first-child, .v3-card > .v3-card-h .rv-label:first-child, .v3-card-h-col > .rv-label:first-child';
  function textOf(n) { return (n.textContent || '').replace(/\s+/g, ' ').trim(); }
  function structure(root) {
    root = root || document;
    [].forEach.call(root.querySelectorAll(CARD_LABELS), function (n) {
      if (/^H[1-6]$/.test(n.tagName) || n.getAttribute('role') === 'heading') return;
      n.setAttribute('role', 'heading'); n.setAttribute('aria-level', '2');
    });
    [].forEach.call(root.querySelectorAll('svg [tabindex], svg[tabindex]'), function (g) {
      if (!g.getAttribute('aria-label') && !g.getAttribute('aria-labelledby')) {
        var t = g.querySelector('title');
        var name = t ? textOf(t) : '';
        if (name) g.setAttribute('aria-label', name);
        else g.removeAttribute('tabindex'); // nothing to say and nothing to do: not a tab stop
      }
      if (g.getAttribute('aria-label') && g.getAttribute('role') === 'img' && g.hasAttribute('data-week')) g.setAttribute('role', 'button');
    });
    [].forEach.call(root.querySelectorAll('button svg, a svg'), function (v) { if (!v.hasAttribute('aria-hidden') && !v.querySelector('title')) v.setAttribute('aria-hidden', 'true'); });
    [].forEach.call(root.querySelectorAll('button:not([aria-label]):not([aria-labelledby]), a[href]:not([aria-label]):not([aria-labelledby])'), function (b) {
      if (!textOf(b) && b.getAttribute('title')) b.setAttribute('aria-label', b.getAttribute('title'));
    });
    [].forEach.call(root.querySelectorAll('input:not([type="hidden"]):not([aria-label]):not([aria-labelledby]), select:not([aria-label]):not([aria-labelledby]), textarea:not([aria-label]):not([aria-labelledby])'), function (f) {
      if (f.id && document.querySelector('label[for="' + f.id + '"]')) return;
      if (f.closest('label')) return;
      var nm = f.getAttribute('placeholder') || f.getAttribute('title');
      if (nm) f.setAttribute('aria-label', nm);
    });
  }
  var structTimer = null;
  function scheduleStructure() { if (structTimer) return; structTimer = global.setTimeout(function () { structTimer = null; structure(); }, 50); }
  function startStructure() {
    structure();
    if (typeof MutationObserver === 'function') new MutationObserver(scheduleStructure).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', startStructure); else startStructure();

  global.A11y = { watch: watch, structure: structure, open: open, close: close, announce: announce, focusables: focusables, depth: function () { return stack.length; } };
})(window);
;/* --- /js/lib/stryd-state.js --- */
/* Shared Stryd state helper (#2083): one definition of "needs a password"
 * for Settings, the Training sync panel and the Home/sync chips. */
(function (global) {
  'use strict';

  // Accepts a /api/sync/status provider ({needs_reauth, ui_action, connected})
  // or a /api/stryd/status payload ({connected, status}).
  function isReauth(p) {
    if (!p || p.connected === false) return false;
    return p.sync_state === 'needs_signin' || p.needs_reauth === true || p.ui_action === 'reauth' || p.status === 'reauth_required';
  }

  function reauthLabel() { return 'Sign in again'; }

  global.StrydState = { isReauth: isReauth, reauthLabel: reauthLabel };
})(typeof window !== 'undefined' ? window : globalThis);
;/* --- /js/v2-sync-status.js --- */
// Shared GET /api/sync/status poller for the Settings-gear ring + Training Log pills.
(function (global) {
  "use strict";

  var FAST_MS = 5000;
  var SLOW_MS = 60000;
  var REUSE_MS = 5000;
  var FOCUS_MIN_MS = 30000;
  var timer = null;
  var lastPayload = null;
  var inflight = null;
  var lastFetchAt = 0;
  var lastFocusPollAt = 0;
  var popOpen = false;
  var popOpener = null;
  var bound = false;
  var lastPopHtml = "";

  function esc(s) {
    return global.AppCommon && global.AppCommon.escapeHtml
      ? global.AppCommon.escapeHtml(String(s))
      : String(s);
  }

  function toast(msg) {
    var el = document.getElementById("rv-toast") || document.getElementById("v2-toast");
    if (!el) return;
    el.textContent = msg;
    if (window.A11y && /fail|error|couldn|could not|can.t|unable/i.test(String(msg))) window.A11y.announce(msg, { assertive: true });
    el.classList.add("is-visible");
    setTimeout(function () { el.classList.remove("is-visible"); }, 3200);
  }

  function onSettingsPage() {
    return (window.location.pathname || "").indexOf("/v2/settings") === 0;
  }

  function providerName(key) {
    return key === "strava" ? "Strava" : "Stryd";
  }

  function syncUrl(key) {
    return key === "strava" ? "/api/strava/sync" : "/api/stryd/sync";
  }

  function startSync(url, label) {
    fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ full: false }),
    })
      .then(function (r) {
        if (r.status === 409) {
          toast("Sync already running");
          poll();
          return;
        }
        if (r.status === 422) {
          toast(label + " is not connected");
          return;
        }
        if (!r.ok) throw new Error("sync failed");
        toast("Syncing " + label + "\u2026");
        lastFetchAt = 0;
        if (lastPayload) {
          lastPayload.overall = "syncing";
          if (lastPayload.providers && lastPayload.providers[label.toLowerCase()]) {
            lastPayload.providers[label.toLowerCase()].ui_state = "syncing";
            lastPayload.providers[label.toLowerCase()].ui_label = "Syncing\u2026";
            lastPayload.providers[label.toLowerCase()].ui_action = null;
          }
          lastPayload.overall_label = "Settings \u00b7 syncing";
          paint(lastPayload);
        }
        if (global.SyncPoller) global.SyncPoller.start();
        poll();
      })
      .catch(function () { toast("Could not start " + label + " sync"); });
  }

  function startAll(providers) {
    providers = providers || {};
    ["strava", "stryd"].forEach(function (key) {
      var p = providers[key] || {};
      if (!p.connected) return;
      if (p.ui_action === "reauth" || p.ui_action === "reconnect") return;
      startSync(syncUrl(key), providerName(key));
    });
  }

  function ensurePopover() {
    var pop = document.getElementById("rv-sync-pop");
    if (pop) return pop;
    pop = document.createElement("div");
    pop.id = "rv-sync-pop";
    pop.className = "rv-sync-pop";
    pop.setAttribute("role", "dialog");
    pop.setAttribute("aria-label", "Sync status and settings");
    pop.hidden = true;
    document.body.appendChild(pop);
    return pop;
  }

  function popFocusables(pop) {
    return Array.prototype.filter.call(
      pop.querySelectorAll('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'),
      function (el) { return !el.hidden && el.offsetParent !== null; }
    );
  }

  function positionPopover() {
    var pop = document.getElementById("rv-sync-pop");
    var gear = document.getElementById("rv-sync-gear");
    if (!pop || !gear || pop.hidden) return;
    var rect = gear.getBoundingClientRect();
    pop.style.position = "fixed";
    pop.style.top = Math.round(rect.bottom + 8) + "px";
    if (window.innerWidth <= 600) {
      pop.style.left = "16px";
      pop.style.right = "16px";
      pop.style.width = "auto";
      pop.style.maxWidth = "none";
    } else {
      pop.style.right = Math.max(8, Math.round(window.innerWidth - rect.right)) + "px";
      pop.style.left = "auto";
      pop.style.width = "";
      pop.style.maxWidth = "";
    }
  }

  function paintGear(detail) {
    var btn = document.getElementById("rv-sync-gear");
    if (!btn) return;
    var overall = (detail && detail.overall) || "ok";
    var label = (detail && detail.overall_label) || "Settings";
    btn.className = "rv-tab rv-tab--util rv-sync-gear rv-sync-gear--" + overall +
      (onSettingsPage() ? " on" : "");
    btn.setAttribute("aria-label", label);
    btn.title = label;
    btn.setAttribute("aria-expanded", popOpen ? "true" : "false");
  }

  function paintPopover(detail) {
    var pop = document.getElementById("rv-sync-pop");
    if (!pop || pop.hidden) return;
    var providers = (detail && detail.providers) || {};
    var rows = ["strava", "stryd"].map(function (key) {
      var p = providers[key] || {};
      var state = p.ui_state || "ok";
      var right;
      if (p.ui_action === "reauth" || p.ui_action === "reconnect" ||
          (key === "stryd" && global.StrydState && global.StrydState.isReauth(p))) {
        right = '<a class="rv-sync-pop__action" href="/v2/settings#integrations">' +
          esc(p.sync_word || p.ui_label || "Sign in again") + "</a>";
      } else if (p.ui_action === "retry") {
        right = '<button type="button" class="rv-sync-pop__action rv-sync-pop__action-btn" data-sync-retry="' +
          key + '">' + esc(p.ui_label || "Retry") + "</button>";
      } else {
        right = '<span class="rv-sync-pop__time">' + esc(p.ui_label || "") + "</span>";
      }
      return '<div class="rv-sync-pop__row">' +
        '<span class="rv-sync-pop__dot rv-sync-pop__dot--' + esc(state) + '" aria-hidden="true"></span>' +
        "<span class=\"rv-sync-pop__name\">" + esc(providerName(key)) + "</span>" +
        right + "</div>";
    }).join("");
    var html = rows +
      '<div class="rv-sync-pop__foot">' +
      '<button type="button" class="rv-sync-pop__now" id="rv-sync-pop-now">Sync now</button>' +
      '<a class="rv-sync-pop__settings" href="/v2/settings">Settings \u203a</a></div>';
    if (html === lastPopHtml) return;
    lastPopHtml = html;
    pop.innerHTML = html;
  }

  function openPopover() {
    var gear = document.getElementById("rv-sync-gear");
    var pop = ensurePopover();
    popOpener = document.activeElement;
    popOpen = true;
    lastPopHtml = "";
    pop.hidden = false;
    paintPopover(lastPayload);
    positionPopover();
    if (gear) gear.setAttribute("aria-expanded", "true");
    if (window.A11y) window.A11y.open(pop, { modal: false, trigger: popOpener, onClose: closePopover });
    else { var first = popFocusables(pop)[0]; if (first) first.focus(); }
    if (!lastPayload) poll();
  }

  function closePopover() {
    var pop = document.getElementById("rv-sync-pop");
    var gear = document.getElementById("rv-sync-gear");
    var wasOpen = popOpen;
    popOpen = false;
    lastPopHtml = "";
    if (pop) pop.hidden = true;
    if (gear) gear.setAttribute("aria-expanded", "false");
    if (wasOpen && pop && window.A11y) window.A11y.close(pop);
    if (wasOpen && gear && gear.focus) gear.focus();
  }

  function togglePopover() {
    if (popOpen) closePopover();
    else openPopover();
  }

  function onDocClick(ev) {
    var gear = ev.target.closest && ev.target.closest("#rv-sync-gear");
    if (gear) {
      ev.preventDefault();
      ev.stopPropagation();
      togglePopover();
      return;
    }
    var pop = document.getElementById("rv-sync-pop");
    if (popOpen && pop && !pop.contains(ev.target)) closePopover();
  }

  function onDocKey(ev) {
    if (!popOpen) return;
    var pop = document.getElementById("rv-sync-pop");
    if (!pop) return;
    if (ev.key === "Escape") {
      ev.preventDefault();
      closePopover();
      return;
    }
    if (ev.key !== "Tab") return;
    var nodes = popFocusables(pop);
    if (!nodes.length) return;
    var first = nodes[0], last = nodes[nodes.length - 1];
    if (ev.shiftKey && document.activeElement === first) {
      ev.preventDefault();
      last.focus();
    } else if (!ev.shiftKey && document.activeElement === last) {
      ev.preventDefault();
      first.focus();
    }
  }

  function onPopClick(ev) {
    var retry = ev.target.closest && ev.target.closest("[data-sync-retry]");
    if (retry) {
      var key = retry.getAttribute("data-sync-retry");
      startSync(syncUrl(key), providerName(key));
      return;
    }
    if (ev.target.id === "rv-sync-pop-now" || (ev.target.closest && ev.target.closest("#rv-sync-pop-now"))) {
      startAll((lastPayload && lastPayload.providers) || {});
    }
  }

  function bindUi() {
    if (bound) return;
    bound = true;
    document.addEventListener("click", onDocClick);
    document.addEventListener("keydown", onDocKey);
    document.addEventListener("click", onPopClick);
    window.addEventListener("resize", positionPopover);
    window.addEventListener("scroll", positionPopover, true);
    window.addEventListener("popstate", closePopover);
  }

  function paint(detail) {
    lastPayload = detail || lastPayload;
    paintGear(lastPayload);
    paintPopover(lastPayload);
  }

  function emit(data) {
    var detail = {
      overall: (data && data.overall) || "ok",
      overall_label: (data && data.overall_label) || "Settings",
      status: (data && data.status) || "idle",
      providers: (data && data.providers) || {},
      raw: data,
    };
    lastPayload = detail;
    paint(detail);
    document.dispatchEvent(new CustomEvent("rv:sync-status", { detail: detail }));
  }

  function busy(detail) {
    if (!detail) return false;
    if (detail.overall === "syncing") return true;
    var st = String(detail.status || "").toLowerCase();
    return st === "running" || st === "pending";
  }

  function schedule() {
    if (timer) {
      clearTimeout(timer);
      timer = null;
    }
    if (document.hidden) return;
    var ms = busy(lastPayload) ? FAST_MS : SLOW_MS;
    timer = setTimeout(poll, ms);
  }

  function poll() {
    var now = Date.now();
    if (lastPayload && lastFetchAt && (now - lastFetchAt) < REUSE_MS) {
      paint(lastPayload);
      schedule();
      return Promise.resolve(lastPayload);
    }
    if (inflight) return inflight;
    inflight = fetch("/api/sync/status", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        lastFetchAt = Date.now();
        if (data) emit(data);
        return lastPayload;
      })
      .catch(function () { return lastPayload; })
      .then(function (detail) {
        inflight = null;
        schedule();
        return detail;
      });
    return inflight;
  }

  function onVisibility() {
    if (document.hidden) {
      if (timer) {
        clearTimeout(timer);
        timer = null;
      }
      return;
    }
    maybeFocusPoll();
  }

  function maybeFocusPoll() {
    var now = Date.now();
    if (lastFocusPollAt && (now - lastFocusPollAt) < FOCUS_MIN_MS) {
      schedule();
      return;
    }
    lastFocusPollAt = now;
    poll();
  }

  function init() {
    bindUi();
    ensurePopover();
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("focus", function () {
      if (!document.hidden) maybeFocusPoll();
    });
    lastFocusPollAt = Date.now();
    poll();
  }

  global.V2SyncStatus = {
    poll: poll,
    paint: paint,
    startSync: startSync,
    startAll: startAll,
    lastDetail: function () { return lastPayload; },
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})(window);
;/* --- /js/page-frame.js --- */
/* #2381: one page frame. Paints the shared subtitle (date + phase) from the backend
   into every [data-page-subtitle]; no date or phase maths here. */
(function () {
  "use strict";
  function paint(text) {
    var els = document.querySelectorAll("[data-page-subtitle]");
    for (var i = 0; i < els.length; i++) els[i].textContent = text;
  }
  function load() {
    if (!document.querySelector("[data-page-subtitle]")) return;
    fetch("/api/page-frame", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d && d.subtitle) paint(d.subtitle); else paint(""); })
      .catch(function () { paint(""); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
})();

/* #2381: shared words and empty-state helpers (display only; no data maths).
   RvWords.dash(why)      -> a dash that means "no value", with a tooltip saying why
   RvWords.empty(r, act)  -> the one empty-state component: short reason + optional action
   RvWords.duration(min)  -> "45 min" / "1 h 05" (race times stay h:mm:ss, see raceTime)
   RvWords.term(w, short) -> "Fitness (CTL)" on first use on the page, "Fitness" after */
(function (g) {
  "use strict";
  function esc(v) { return window.AppCommon.escapeHtml(v == null ? "" : String(v)); }
  var seen = {};
  g.RvWords = {
    dash: function (why) {
      var w = why || "No value yet";
      return '<span class="rv-dash" title="' + esc(w) + '" aria-label="' + esc(w) + '">\u2014</span>';
    },
    empty: function (reason, actionHtml) {
      return '<div class="rv-empty" role="status"><p class="rv-empty__reason">' + esc(reason) + "</p>" +
        (actionHtml ? '<div class="rv-empty__action">' + actionHtml + "</div>" : "") + "</div>";
    },
    duration: function (minutes) {
      if (minutes == null || minutes === "" || isNaN(Number(minutes))) return null;
      var m = Math.round(Number(minutes));
      if (m < 60) return m + " min";
      var mm = m % 60;
      return Math.floor(m / 60) + " h " + (mm < 10 ? "0" : "") + mm;
    },
    raceTime: function (sec) {
      if (sec == null || isNaN(Number(sec))) return null;
      sec = Math.round(Number(sec));
      var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
      return h + ":" + (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
    },
    term: function (word, short) {
      if (!short || seen[word]) return word;
      seen[word] = true;
      return word + " (" + short + ")";
    }
  };
})(window);

/* #2381: any element whose whole text is a lone dash gets a tooltip that says why.
   Display only. The reason comes from the nearest label in the same tile/row. */
(function () {
  "use strict";
  var DASHES = { "\u2014": 1, "\u2013": 1, "-": 1 };
  function label(el) {
    var box = el.closest("[class*='tile'],[class*='kpi'],[class*='row'],tr,li,div");
    if (!box) return "";
    var l = box.querySelector("i,.rv-label,[class*='lbl'],[class*='label'],th,label");
    var t = l && l !== el ? (l.textContent || "").trim() : "";
    return t.length && t.length < 40 ? t.toLowerCase() : "";
  }
  function annotate(root) {
    var svgs = (root || document).querySelectorAll("svg text");
    for (var k = 0; k < svgs.length; k++) {
      var tx = svgs[k];
      if (tx.children.length || !DASHES[(tx.textContent || "").trim()]) continue;
      var tt = document.createElementNS("http://www.w3.org/2000/svg", "title");
      tt.textContent = "No value yet for this axis";
      tx.appendChild(tt);
    }
    var els = (root || document).querySelectorAll("b,span,td,dd,div,strong");
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.children.length || el.hasAttribute("title") || el.closest("[title]")) continue;
      if (!DASHES[(el.textContent || "").trim()]) continue;
      var l = label(el);
      el.setAttribute("title", l ? "No " + l + " yet" : "No value yet");
    }
  }
  var timer = null;
  function schedule() { clearTimeout(timer); timer = setTimeout(function () { annotate(document); }, 150); }
  function start() {
    annotate(document);
    if (window.MutationObserver) new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  if (window.RvWords) window.RvWords.annotate = annotate;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
;/* --- /js/lib/visibility-poller.js --- */
// Shared visibility-aware poller (#2205, neon-cost).
//
// create({ poll, intervals, doc }) -> { start, pollNow, stop, isRunning }
//   poll():  returns a Promise of { active: bool, sig: string } (or null to stop).
//            A rejected promise counts as "unchanged" and polling continues.
// Behaviour: no requests while document.hidden; one immediate poll when the tab
// becomes visible again; delay backs off 3s -> 5s -> 10s -> 30s while sig is
// unchanged, resets to 3s when it changes; stops when active is false.
(function (global) {
  'use strict';

  var DEFAULT_INTERVALS = [3000, 5000, 10000, 30000];

  function create(opts) {
    var poll = opts.poll;
    var intervals = opts.intervals || DEFAULT_INTERVALS;
    var doc = opts.doc || (typeof document !== 'undefined' ? document : null);
    var timer = null;
    var running = false;
    var inFlight = false;
    var idx = 0;
    var lastSig = null;

    function hidden() { return !!(doc && doc.hidden); }
    function clearTimer() { if (timer) { clearTimeout(timer); timer = null; } }
    function schedule() {
      clearTimer();
      if (!running || hidden()) return;
      timer = setTimeout(tick, intervals[idx]);
    }
    function stop() {
      running = false;
      clearTimer();
      idx = 0;
      lastSig = null;
    }
    function tick() {
      timer = null;
      if (!running || inFlight || hidden()) return; // hidden: paused, resumes on visibilitychange
      inFlight = true;
      var p;
      try { p = Promise.resolve(poll()); } catch (e) { p = Promise.reject(e); }
      p.then(function (r) {
        inFlight = false;
        if (!running) return;
        if (!r || !r.active) { stop(); return; }
        if (lastSig !== null && r.sig === lastSig) {
          idx = Math.min(idx + 1, intervals.length - 1);
        } else {
          idx = 0;
        }
        lastSig = r.sig;
        schedule();
      }, function () {
        inFlight = false;
        if (!running) return;
        idx = Math.min(idx + 1, intervals.length - 1);
        schedule();
      });
    }
    function start() {
      if (running) return;
      running = true;
      schedule();
    }
    function pollNow() {
      running = true;
      clearTimer();
      tick();
    }

    if (doc && doc.addEventListener) {
      doc.addEventListener('visibilitychange', function () {
        if (!running) return;
        if (hidden()) { clearTimer(); return; }
        if (!timer && !inFlight) { clearTimer(); tick(); }
      });
    }

    return { start: start, pollNow: pollNow, stop: stop, isRunning: function () { return running; } };
  }

  global.VisibilityPoller = { create: create, DEFAULT_INTERVALS: DEFAULT_INTERVALS };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/lib/sync-poller.js --- */
// Shared /api/sync/status poller (perf/hot-paths Task 6).
//
// Five independent pollers used to exist (nav.js, training-log.js x2,
// settings.html x2), each with its own setInterval/setTimeout loop hitting
// the same endpoint. This module is the single home for that polling: one
// timer, subscriber callbacks, start-on-demand (only polls while a sync is
// actually in flight: running or pending/queued).
//
// No build step in this project (plain <script> tags, served as
// FileResponse), so this attaches to `window.SyncPoller` and must be loaded
// after visibility-poller.js and before any consumer (nav.js, training-log.js, settings.html).
(function (global) {
  'use strict';

  var _subscribers = [];

  function _isActive(status) {
    return status === 'running' || status === 'pending';
  }

  function _notify(data) {
    // Copy so a subscriber unsubscribing mid-notify doesn't skip callbacks.
    _subscribers.slice().forEach(function (cb) {
      try {
        cb(data);
      } catch (e) {
        /* one bad subscriber shouldn't break the others */
      }
    });
  }

  // Visibility-aware loop (#2205): paused on hidden tabs, backs off 3/5/10/30 s
  // while the status is unchanged, resets on change, stops when idle.
  function _pollOnce() {
    return fetch('/api/sync/status')
      .then(function (res) {
        return res.ok ? res.json() : null;
      })
      .then(function (data) {
        _notify(data);
        if (!data) return null;
        return {
          active: _isActive(data.status),
          sig: [data.status, data.phase, JSON.stringify(data.progress || null)].join('|'),
        };
      })
      .catch(function (e) {
        _notify(null);
        // A blip must not look like "sync finished": keep watching.
        throw e;
      });
  }

  var _loop = global.VisibilityPoller.create({ poll: _pollOnce });

  function stop() {
    _loop.stop();
  }

  function start() {
    _loop.start();
  }

  // Fire one immediate status check (page load, or right after a sync POST
  // returns 202/409) and begin polling if a job turns out active.
  function checkNow() {
    _loop.pollNow();
  }

  function subscribe(cb) {
    _subscribers.push(cb);
    return function unsubscribe() {
      var idx = _subscribers.indexOf(cb);
      if (idx !== -1) _subscribers.splice(idx, 1);
    };
  }

  // Promise-based "wait until the current sync finishes" helper, for call
  // sites that trigger a sync and need to await its completion rather than
  // subscribe to ongoing updates (e.g. sequential multi-provider syncs).
  // pending/queued is still in-flight — do not resolve until success, idle,
  // cancelled, or error.
  function waitForIdle() {
    return new Promise(function (resolve, reject) {
      var unsub = subscribe(function (data) {
        if (!data) return;
        if (data.status === 'error') {
          unsub();
          reject(new Error(data.error || 'Sync failed'));
          return;
        }
        if (_isActive(data.status)) return;
        unsub();
        resolve(data);
      });
      checkNow();
    });
  }

  global.SyncPoller = {
    subscribe: subscribe,
    checkNow: checkNow,
    waitForIdle: waitForIdle,
    start: start,
    stop: stop,
  };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/lib/v2-sync-toolbar.js --- */
(function (global) {
  'use strict';

  var BKK = 'Asia/Bangkok';

  function esc(s) {
    return global.AppCommon ? global.AppCommon.escapeHtml(String(s)) : String(s);
  }

  function parseIso(iso) {
    if (!iso) return null;
    try {
      return new Date(iso);
    } catch (e) {
      return null;
    }
  }

  function clockLabel(iso) {
    var ts = parseIso(iso);
    if (!ts) return '';
    var time = new Intl.DateTimeFormat('en-GB', {
      timeZone: BKK,
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(ts);
    var day = new Intl.DateTimeFormat('en-CA', { timeZone: BKK }).format(ts);
    var today = global.AppCommon && global.AppCommon.todayISO
      ? global.AppCommon.todayISO()
      : new Intl.DateTimeFormat('en-CA', { timeZone: BKK }).format(new Date());
    if (day === today) return time;
    var pretty = new Intl.DateTimeFormat('en-GB', {
      timeZone: BKK,
      day: 'numeric',
      month: 'short',
    }).format(ts);
    return pretty + ' ' + time;
  }

  function latestSuccess(providers) {
    var best = null;
    ['strava', 'stryd'].forEach(function (key) {
      var iso = (providers[key] || {}).last_success_at;
      if (!iso) return;
      if (!best || iso > best) best = iso;
    });
    return best;
  }

  function providerName(key) {
    return key === 'strava' ? 'Strava' : 'Stryd';
  }

  function failedLabel(key, p) {
    if (key === 'stryd' && isReauth(p)) return 'Sign in again';
    /* #2134: Strava reads the same canonical status as Stryd (sync_state / status_reason / ui_label). */
    if (p.sync_state === 'needs_signin' || p.ui_action === 'reauth') return p.sync_word || 'Sign in again';
    if (p.status_reason && p.sync_state === 'failed') return p.status_reason;
    return providerName(key) + ' sync failed';
  }

  function providerStateOf(p) {
    // #2122: one canonical status from the backend (sync_state) wins.
    if (p.sync_state === 'needs_signin') return 'failed';
    if (p.sync_state === 'syncing') return 'syncing';
    if (p.sync_state === 'failed') return 'failed';
    var ui = p.ui_state || p.state;
    if (ui === 'attention') return 'stale';
    return ui || 'ok';
  }

  // Settings › Connections, Stryd password field focused (settings-integrations.js reads ?focus=).
  var STRYD_REAUTH_HREF = '/v2/settings?focus=stryd-password#integrations';

  function isReauth(p) {
    return global.StrydState ? global.StrydState.isReauth(p) : !!(p && p.needs_reauth);
  }

  function rowTime(p) {
    if (p && p.sync_word && p.sync_word_state !== 'up_to_date') return p.sync_word;
    if (!p || p.connected === false) return 'Not connected';
    if (isReauth(p)) return 'Sign in again';
    return clockLabel(p.last_success_at) || 'Never';
  }

  function mount(container, opts) {
    opts = opts || {};
    var onRefresh = opts.onRefresh || function () {};
    var lastIdleSynced = null;
    var wasRunning = false;
    var lastDetail = null;
    var panelOpen = false;

    function toast(msg) {
      var el = document.getElementById('v2-toast') || document.getElementById('rv-toast');
      if (!el) return;
      el.textContent = msg;
      el.classList.add('is-visible');
      setTimeout(function () { el.classList.remove('is-visible'); }, 3200);
    }

    function ensureShell() {
      if (container.querySelector('#v2-sync-pills')) return;
      var onLog = typeof window !== 'undefined' && window.location && window.location.pathname.indexOf('/v2/training/log') >= 0;
      container.innerHTML =
        '<div class="rv-sync-pills" id="v2-sync-pills"></div>' +
        '<div class="rv-sync-widget" id="v2-sync-widget">' +
          '<button type="button" class="rv-btn rv-btn--secondary" id="v2-sync-now" aria-expanded="false" aria-controls="v2-sync-panel" title="Show sync options">' +
            '<span class="rv-sync-spinner" id="v2-sync-now-spin" hidden aria-hidden="true"></span>' +
            '<svg class="rv-sync-ico" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.3-5.7M20 4v5h-5"/></svg>' +
            '<span class="rv-sync-toggle-label">Sync now</span>' +
          '</button>' +
        '</div>' +
        (onLog
          ? '<button type="button" class="rv-btn rv-btn--primary" id="v2-log-strength"><span class="rv-lbl-long">Log a strength session</span><span class="rv-lbl-short" aria-hidden="true">Log strength</span></button>'
          : '');
      var logStr = document.getElementById('v2-log-strength');
      if (logStr) {
        logStr.addEventListener('click', function () {
          if (global.V2StrengthDrawer) global.V2StrengthDrawer.openEdit(null);
        });
      }
      ensurePanel();
      bindToggle();
    }

    function ensurePanel() {
      if (document.getElementById('v2-sync-panel')) return;
      var backdrop = document.createElement('div');
      backdrop.id = 'v2-sync-backdrop';
      backdrop.className = 'rv-sync-backdrop';
      backdrop.hidden = true;
      var panel = document.createElement('div');
      panel.id = 'v2-sync-panel';
      panel.className = 'rv-sync-panel';
      panel.hidden = true;
      panel.innerHTML =
        '<div class="rv-sync-row" data-provider="strava">' +
          '<div class="rv-sync-row-info">' +
            '<span class="rv-sync-row-logo rv-sync-row-logo--strava">St</span>' +
            '<div class="rv-sync-row-text">' +
              '<span class="rv-sync-row-name">Strava</span>' +
              '<span class="rv-sync-row-time" id="v2-sync-time-strava">…</span>' +
            '</div>' +
          '</div>' +
          '<button type="button" class="rv-sync-row-btn" id="v2-sync-btn-strava">Sync new</button>' +
        '</div>' +
        '<div class="rv-sync-row" data-provider="stryd">' +
          '<div class="rv-sync-row-info">' +
            '<span class="rv-sync-row-logo rv-sync-row-logo--stryd">S</span>' +
            '<div class="rv-sync-row-text">' +
              '<span class="rv-sync-row-name">Stryd</span>' +
              '<span class="rv-sync-row-time" id="v2-sync-time-stryd">…</span>' +
            '</div>' +
          '</div>' +
          '<button type="button" class="rv-sync-row-btn" id="v2-sync-btn-stryd">Sync new</button>' +
        '</div>';
      document.body.appendChild(backdrop);
      document.body.appendChild(panel);
      backdrop.addEventListener('click', closePanel);
      document.getElementById('v2-sync-btn-strava').addEventListener('click', function () {
        closePanel();
        startSync('/api/strava/sync', 'Strava');
      });
      document.getElementById('v2-sync-btn-stryd').addEventListener('click', function () {
        closePanel();
        if (this.getAttribute('data-reauth') === '1') { openReauthDialog(); return; }
        startSync('/api/stryd/sync', 'Stryd');
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && panelOpen) closePanel();
      });
      document.addEventListener('click', function (e) {
        if (!panelOpen) return;
        var toggle = document.getElementById('v2-sync-now');
        if (panel.contains(e.target) || (toggle && toggle.contains(e.target))) return;
        closePanel();
      });
      window.addEventListener('resize', positionPanel);
      window.addEventListener('scroll', positionPanel, true);
    }


    // ── Sign in again dialog (#2083) ────────────────────────────────────
    function openReauthDialog() {
      if (document.getElementById('v2-stryd-reauth')) return;
      var overlay = document.createElement('div');
      overlay.id = 'v2-stryd-reauth';
      overlay.className = 'rv-reauth-overlay';
      overlay.style.cssText = 'position:fixed;inset:0;z-index:1000;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.45);padding:16px;';
      overlay.innerHTML =
        '<form class="rv-reauth-dialog" role="dialog" aria-modal="true" aria-labelledby="v2-reauth-title" ' +
        'style="background:var(--rv-surface,#fff);color:inherit;border-radius:12px;padding:20px;width:100%;max-width:360px;box-sizing:border-box;">' +
        '<h2 id="v2-reauth-title" style="margin:0 0 12px;font-size:16px;">Sign in to Stryd again</h2>' +
        '<label for="v2-reauth-email" style="display:block;font-size:13px;margin-bottom:4px;">Email</label>' +
        '<input id="v2-reauth-email" type="email" readonly autocomplete="username" style="width:100%;box-sizing:border-box;margin-bottom:10px;font-size:14px;padding:8px;">' +
        '<label for="v2-reauth-password" style="display:block;font-size:13px;margin-bottom:4px;">Password</label>' +
        '<input id="v2-reauth-password" type="password" autocomplete="current-password" style="width:100%;box-sizing:border-box;font-size:14px;padding:8px;">' +
        '<p id="v2-reauth-error" role="alert" hidden style="color:#b3261e;font-size:13px;margin:8px 0 0;"></p>' +
        '<div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px;">' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-reauth-cancel">Cancel</button>' +
        '<button type="submit" class="rv-btn rv-btn--primary" id="v2-reauth-submit">Sign in</button>' +
        '</div></form>';
      document.body.appendChild(overlay);
      var form = overlay.querySelector('form');
      var emailEl = document.getElementById('v2-reauth-email');
      var pwEl = document.getElementById('v2-reauth-password');
      var errEl = document.getElementById('v2-reauth-error');
      var submit = document.getElementById('v2-reauth-submit');
      function close() { overlay.remove(); }
      function showErr(m) { errEl.textContent = m; errEl.hidden = !m; }
      document.getElementById('v2-reauth-cancel').addEventListener('click', close);
      overlay.addEventListener('click', function (e) { if (e.target === overlay) close(); });
      overlay.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
      fetch('/api/stryd/status').then(function (r) { return r.ok ? r.json() : null; })
        .then(function (st) { if (st && st.stryd_email) emailEl.value = st.stryd_email; })
        .catch(function () {});
      pwEl.focus();
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        showErr('');
        if (!pwEl.value) { showErr('Enter your password.'); return; }
        submit.disabled = true;
        (global.ensureCsrfReady ? global.ensureCsrfReady() : Promise.resolve())
          .then(function () {
            return fetch('/api/stryd/connect', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ email: emailEl.value, password: pwEl.value }),
            });
          })
          .then(function (r) {
            if (r.ok) {
              close();
              startSync('/api/stryd/sync', 'Stryd');
              return;
            }
            submit.disabled = false;
            showErr(r.status === 401 ? 'Wrong password. Try again.' : 'Stryd is unreachable. Try again later.');
            pwEl.select();
          })
          .catch(function () { submit.disabled = false; showErr('Could not reach the server.'); });
      });
    }

    function positionPanel() {
      var panel = document.getElementById('v2-sync-panel');
      var toggle = document.getElementById('v2-sync-now');
      if (!panel || !toggle || panel.hidden) return;
      var rect = toggle.getBoundingClientRect();
      panel.style.position = 'fixed';
      panel.style.top = (rect.bottom + 7) + 'px';
      var panelWidth = panel.offsetWidth || 224;
      var left = rect.left + rect.width / 2 - panelWidth / 2;
      left = Math.max(8, Math.min(left, window.innerWidth - panelWidth - 8));
      panel.style.right = 'auto';
      panel.style.left = left + 'px';
    }

    function openPanel() {
      var panel = document.getElementById('v2-sync-panel');
      var backdrop = document.getElementById('v2-sync-backdrop');
      var toggle = document.getElementById('v2-sync-now');
      if (!panel || !toggle) return;
      paintPanel(lastDetail);
      panel.hidden = false;
      if (backdrop) backdrop.hidden = false;
      positionPanel();
      toggle.setAttribute('aria-expanded', 'true');
      panelOpen = true;
      var first = panel.querySelector('button:not(:disabled)');
      if (first) first.focus();
    }

    function closePanel() {
      var panel = document.getElementById('v2-sync-panel');
      var backdrop = document.getElementById('v2-sync-backdrop');
      var toggle = document.getElementById('v2-sync-now');
      var wasOpen = panelOpen;
      if (panel) panel.hidden = true;
      if (backdrop) backdrop.hidden = true;
      if (toggle) toggle.setAttribute('aria-expanded', 'false');
      panelOpen = false;
      if (wasOpen && toggle) toggle.focus();
    }

    function bindToggle() {
      var toggle = document.getElementById('v2-sync-now');
      if (!toggle || toggle.dataset.bound === '1') return;
      toggle.dataset.bound = '1';
      toggle.addEventListener('click', function (e) {
        e.stopPropagation();
        if (toggle.disabled) return;
        if (panelOpen) closePanel();
        else openPanel();
      });
    }

    function paintPanel(detail) {
      var providers = (detail && detail.providers) || {};
      var running = !!(detail && (detail.overall === 'syncing' ||
        detail.status === 'running' || detail.status === 'pending'));
      ['strava', 'stryd'].forEach(function (key) {
        var p = providers[key] || {};
        var timeEl = document.getElementById('v2-sync-time-' + key);
        var btn = document.getElementById('v2-sync-btn-' + key);
        if (timeEl) {
          timeEl.textContent = key === 'stryd' && isReauth(p) ? 'Sign in again' : rowTime(p);
        }
        if (btn && key === 'stryd') {
          var reauth = isReauth(p);
          btn.textContent = reauth ? 'Sign in again' : 'Sync new';
          btn.setAttribute('data-reauth', reauth ? '1' : '0');
        }
        if (btn) {
          // needs_reauth is only true when the cached token no longer works,
          // so a stale auth_failed_at never blocks Sync new.
          var blocked = running || p.connected === false;
          btn.disabled = blocked;
        }
      });
    }

    function renderPills(detail) {
      ensureShell();
      var pills = document.getElementById('v2-sync-pills');
      if (!pills) return;
      var providers = (detail && detail.providers) || {};
      var parts = [];
      var ready = !!(detail && detail.raw);

      if (ready) {
        ['strava', 'stryd'].forEach(function (key) {
          var p = providers[key] || {};
          var name = providerName(key);
          var state = providerStateOf(p);
          var when = clockLabel(p.last_success_at);
          if (state === 'syncing') {
            parts.push(
              '<span class="rv-sync-pill rv-sync-pill--syncing">' +
              '<span class="rv-sync-dot rv-sync-dot--syncing" aria-hidden="true"></span>' +
              '<b>' + esc(name) + '</b><span>syncing…</span></span>'
            );
            return;
          }
          if (state === 'failed') {
            var title = p.last_error ? esc(p.last_error) : '';
            parts.push(
              '<a class="rv-sync-pill rv-sync-pill--failed" href="' + (key === 'stryd' && isReauth(p) ? STRYD_REAUTH_HREF : '/v2/settings#integrations') + '"' +
              (title ? ' title="' + title + '"' : '') + '>' +
              '<span class="rv-sync-dot rv-sync-dot--red" aria-hidden="true"></span>' +
              '<b>' + esc(name) + '</b><span>' + esc(failedLabel(key, p)) + '</span></a>'
            );
            return;
          }
          if (state === 'stale') {
            parts.push(
              '<a class="rv-sync-pill rv-sync-pill--stale" href="/v2/settings#integrations">' +
              '<span class="rv-sync-dot rv-sync-dot--amber" aria-hidden="true"></span>' +
              '<b>' + esc(name) + '</b><span>last synced ' + esc(when || 'unknown') + '</span></a>'
            );
            return;
          }
          if (p.connected === false) return;
          parts.push(
            '<span class="rv-sync-pill rv-sync-pill--ok">' +
            '<span class="rv-sync-dot rv-sync-dot--green" aria-hidden="true"></span>' +
            '<b>' + esc(name) + '</b>' +
            (when ? '<span>synced ' + esc(when) + '</span>' : '') +
            '</span>'
          );
        });
      }
      var cfgMissing = global.__cfgMissing || [];
      if (cfgMissing.length) {
        parts.unshift(
          '<a class="rv-sync-pill rv-sync-pill--failed" href="/v2/settings#integrations">' +
          '<span class="rv-sync-dot rv-sync-dot--red" aria-hidden="true"></span>' +
          '<b>Config</b><span>missing ' + esc(cfgMissing.join(', ')) + '</span></a>'
        );
      }
      pills.innerHTML = parts.join('');

      var running = !!(detail && (detail.overall === 'syncing' ||
        detail.status === 'running' || detail.status === 'pending'));
      var toggle = document.getElementById('v2-sync-now');
      if (toggle) {
        toggle.disabled = running;
        if (running) toggle.setAttribute('aria-busy', 'true');
        else toggle.removeAttribute('aria-busy');
        var label = toggle.querySelector('.rv-sync-toggle-label');
        if (label) label.textContent = running ? 'Syncing…' : 'Sync now';
        var spin = document.getElementById('v2-sync-now-spin');
        if (spin) spin.hidden = !running;
      }
      paintPanel(detail);
    }

    function startSync(url, label) {
      if (global.V2SyncStatus && typeof global.V2SyncStatus.startSync === 'function') {
        global.V2SyncStatus.startSync(url, label);
        return;
      }
      fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ full: false }),
      })
        .then(function (r) {
          if (r.status === 409) {
            toast('Sync already running');
            if (global.V2SyncStatus) global.V2SyncStatus.poll();
            return;
          }
          if (r.status === 422) {
            toast(label + ' is not connected');
            return;
          }
          if (!r.ok) throw new Error('sync failed');
          toast('Syncing ' + label + '…');
          if (global.SyncPoller) global.SyncPoller.start();
          if (global.V2SyncStatus) global.V2SyncStatus.poll();
        })
        .catch(function () { toast('Could not start ' + label + ' sync'); });
    }

    function handleDetail(detail) {
      lastDetail = detail || { status: 'idle', providers: {}, overall: 'ok' };
      renderPills(lastDetail);
      var running = !!(detail && (detail.overall === 'syncing' ||
        detail.status === 'running' || detail.status === 'pending'));
      if (wasRunning && !running) {
        onRefresh();
        var data = (detail && detail.raw) || {};
        if (data.items_synced != null && data.items_synced !== lastIdleSynced) {
          toast((data.items_synced || 0) + ' sessions synced');
          lastIdleSynced = data.items_synced;
        }
      }
      wasRunning = running;
    }

    function handleRaw(data) {
      if (global.V2SyncStatus && data) return;
      handleDetail({
        status: (data && data.status) || 'idle',
        providers: (data && data.providers) || {},
        overall: data && (data.status === 'running' || data.status === 'pending') ? 'syncing' : 'ok',
        raw: data,
      });
    }

    document.addEventListener('rv:sync-status', function (ev) {
      handleDetail(ev.detail);
    });
    ensureShell();
    renderPills({ status: 'idle', providers: {}, overall: 'ok' });
    if (global.V2SyncStatus) {
      if (global.V2SyncStatus.lastDetail()) {
        handleDetail(global.V2SyncStatus.lastDetail());
      } else if (typeof global.V2SyncStatus.poll === 'function') {
        global.V2SyncStatus.poll();
      }
    } else {
      fetch('/api/sync/status').then(function (r) { return r.ok ? r.json() : null; }).then(handleRaw);
    }
    if (global.SyncPoller) {
      global.SyncPoller.subscribe(handleRaw);
    }

    // #2213: name (never value) env vars missing for providers the user connected.
    fetch('/api/health/config').then(function (r) { return r.ok ? r.json() : null; }).then(function (cfg) {
      if (!cfg || !cfg.providers) return;
      var checks = ['strava', 'stryd'].filter(function (k) {
        return cfg.providers[k] && cfg.providers[k].status === 'missing';
      });
      if (!checks.length) return;
      return Promise.all(checks.map(function (k) {
        return fetch('/api/' + k + '/status').then(function (r) { return r.ok ? r.json() : null; })
          .then(function (st) { return st && st.connected ? cfg.providers[k].missing : []; })
          .catch(function () { return []; });
      })).then(function (lists) {
        global.__cfgMissing = [].concat.apply([], lists);
        if (global.__cfgMissing.length) renderPills({ status: 'idle', providers: {}, overall: 'ok' });
      });
    }).catch(function () {});
  }

  global.V2SyncToolbar = { mount: mount, clockLabel: clockLabel, rowTime: rowTime, STRYD_REAUTH_HREF: STRYD_REAUTH_HREF };
})(window);
;/* --- /js/lib/v2-feel-buttons.js --- */
(function (global) {
  'use strict';

  var TYPE_OPTIONS = [
    { key: 'easy', label: 'Easy', cls: 'is-easy', color: '#2d5e10' },
    { key: 'longrun', label: 'Long', cls: 'is-long', color: '#1f3b8a' },
    { key: 'tempo', label: 'Tempo', cls: 'is-tempo', color: '#7a3a10' },
    { key: 'interval', label: 'Intervals', cls: 'is-interval', color: '#7a1a1a' },
    { key: 'race', label: 'Race', cls: 'is-race', color: '#e4ff52' },
  ];
  var TYPE_BY_KEY = {};
  TYPE_OPTIONS.forEach(function (t) { TYPE_BY_KEY[t.key] = t; });

  var RPE_ANCHORS = {
    1: 'very easy',
    3: 'easy',
    5: 'steady',
    7: 'hard',
    9: 'very hard',
    10: 'max',
  };

  var openMenu = null;

  function typeLabelFor(subtype) {
    var t = TYPE_BY_KEY[subtype];
    return t ? t.label : 'Type';
  }

  function rpeLabelFor(rpe) {
    return rpe == null || rpe === '' ? 'RPE' : ('RPE ' + Number(rpe));
  }

  function rpeBand(n) {
    var v = Number(n);
    if (!isFinite(v)) return '';
    if (v <= 3) return 'easy';
    if (v <= 6) return 'steady';
    return 'hard';
  }

  function rpeColors(n) {
    var band = rpeBand(n);
    if (band === 'easy') return { bg: '#dff5d6', fg: '#2d5e10' };
    if (band === 'steady') return { bg: '#fff1dc', fg: '#7a3a10' };
    return { bg: '#fde8e8', fg: '#7a1a1a' };
  }

  function parseRpe(raw) {
    if (raw == null || raw === '') return null;
    var n = Number(raw);
    if (!isFinite(n) || n < 1 || n > 10) return null;
    return n;
  }

  function preview(opts) {
    opts = opts || {};
    var showType = !!opts.isRun;
    var typeLabel = showType ? typeLabelFor(opts.runSubtype) : null;
    var rpeLabel = rpeLabelFor(opts.rpe);
    return {
      showType: showType,
      typeLabel: typeLabel,
      typeText: showType ? (typeLabel + ' ▾') : null,
      rpeLabel: rpeLabel,
      rpeText: rpeLabel + ' ▾',
    };
  }

  function closeOpenMenu() {
    if (!openMenu) return;
    if (openMenu.onDocClick) document.removeEventListener('mousedown', openMenu.onDocClick, true);
    if (openMenu.onKey) document.removeEventListener('keydown', openMenu.onKey, true);
    if (openMenu.el && openMenu.el.parentNode) openMenu.el.parentNode.removeChild(openMenu.el);
    if (openMenu.pill) {
      openMenu.pill.setAttribute('aria-expanded', 'false');
      openMenu.pill.removeAttribute('aria-controls');
    }
    openMenu = null;
  }

  function positionMenu(menu, pill) {
    var rect = pill.getBoundingClientRect();
    var mw = menu.offsetWidth || 170;
    var mh = menu.offsetHeight || 0;
    var gap = 6;
    var left = Math.round(rect.right - mw);
    if (left < 8) left = 8;
    if (left + mw > window.innerWidth - 8) left = Math.max(8, window.innerWidth - mw - 8);
    var below = rect.bottom + gap;
    var above = rect.top - mh - gap;
    var top = below;
    if (below + mh > window.innerHeight - 8 && above > 8) top = above;
    menu.style.left = left + 'px';
    menu.style.top = Math.max(8, top) + 'px';
  }

  function patchFields(workoutId, body, onDone) {
    return fetch('/api/workouts/' + encodeURIComponent(workoutId), {
      method: 'PATCH',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
      .then(function (r) {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then(function (json) {
        if (onDone) onDone(json, false);
      })
      .catch(function () {
        if (onDone) onDone(undefined, true);
      });
  }

  function patchFeeling(workoutId, value, onDone) {
    return patchFields(workoutId, { feeling: value }, function (body, err) {
      if (err) {
        if (onDone) onDone(undefined, true);
        return;
      }
      var feeling = body && Object.prototype.hasOwnProperty.call(body, 'feeling')
        ? body.feeling
        : value;
      if (onDone) onDone(feeling, false, body);
    });
  }

  function showError(host, msg) {
    var err = host.querySelector('.rv-tag-err');
    if (!err) {
      err = document.createElement('span');
      err.className = 'rv-tag-err';
      err.setAttribute('role', 'alert');
      host.appendChild(err);
    }
    err.hidden = false;
    err.textContent = msg || 'Could not save';
  }

  function hideError(host) {
    var err = host.querySelector('.rv-tag-err');
    if (err) {
      err.hidden = true;
      err.textContent = '';
    }
  }

  function paintPills(host, state) {
    var typeBtn = host.querySelector('[data-tag="type"]');
    var rpeBtn = host.querySelector('[data-tag="rpe"]');
    if (typeBtn) {
      var sug = !state.runSubtype && state.suggestedSubtype ? TYPE_BY_KEY[state.suggestedSubtype] : null;
      var t = TYPE_BY_KEY[state.runSubtype] || sug;
      typeBtn.className = 'rv-tag-pill rv-tag-pill--type' + (t ? (' ' + t.cls) : '') + (sug ? ' rv-tag-pill--suggested' : '');
      typeBtn.setAttribute('data-suggested', sug ? 'true' : 'false');
      typeBtn.setAttribute('aria-label', sug ? 'Suggested run type ' + sug.label + ', tap to confirm' : 'Run type');
      typeBtn.innerHTML = '<span class="rv-tag-label">' + (t ? t.label : 'Type') + (sug ? ' ?' : '') +
        '</span><span class="rv-tag-caret" aria-hidden="true">▾</span>';
    }
    if (rpeBtn) {
      var set = state.rpe != null;
      var band = set ? rpeBand(state.rpe) : '';
      rpeBtn.className = 'rv-tag-pill rv-tag-pill--rpe' + (band ? (' is-rpe-' + band) : '');
      rpeBtn.innerHTML = '<span class="rv-tag-label">' + rpeLabelFor(state.rpe) +
        '</span><span class="rv-tag-caret" aria-hidden="true">▾</span>';
    }
  }

  function menuItem(opts) {
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'rv-tag-item' + (opts.current ? ' is-current' : '') + (opts.clear ? ' rv-tag-item--clear' : '');
    btn.setAttribute('role', opts.clear ? 'menuitem' : 'menuitemradio');
    if (!opts.clear) btn.setAttribute('aria-checked', opts.current ? 'true' : 'false');
    if (opts.html) btn.innerHTML = opts.html;
    else btn.textContent = opts.label || '';
    btn.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      if (opts.onPick) opts.onPick();
    });
    return btn;
  }

  function focusItem(menu, index) {
    var items = menu.querySelectorAll('[role="menuitemradio"], [role="menuitem"]');
    if (!items.length) return;
    var i = (index + items.length) % items.length;
    items[i].focus();
  }

  function itemIndex(menu, el) {
    var items = menu.querySelectorAll('[role="menuitemradio"], [role="menuitem"]');
    for (var i = 0; i < items.length; i += 1) if (items[i] === el) return i;
    return 0;
  }

  function openTypeMenu(host, pill, state, apply) {
    closeOpenMenu();
    var menu = document.createElement('div');
    menu.className = 'rv-tag-menu rv-tag-menu--type';
    menu.setAttribute('role', 'menu');
    menu.id = 'rv-tag-menu-' + String(state.workoutId || 'x');
    TYPE_OPTIONS.forEach(function (t) {
      menu.appendChild(menuItem({
        current: state.runSubtype === t.key,
        html: '<span class="rv-tag-dot rv-tag-dot--' + t.key + '" style="background:' + t.color + '"></span>' +
          '<span>' + t.label + '</span>',
        onPick: function () { apply({ run_subtype: t.key }); },
      }));
    });
    if (state.runSubtype) {
      var div = document.createElement('div');
      div.className = 'rv-tag-menu-div';
      menu.appendChild(div);
      menu.appendChild(menuItem({
        clear: true,
        label: 'Clear type',
        onPick: function () { apply({ run_subtype: null }); },
      }));
    }
    document.body.appendChild(menu);
    pill.setAttribute('aria-expanded', 'true');
    pill.setAttribute('aria-controls', menu.id);
    positionMenu(menu, pill);
    var current = menu.querySelector('.is-current') || menu.querySelector('[role="menuitemradio"]');
    if (current) current.focus();
    bindMenuChrome(menu, pill, null);
  }

  function openRpeMenu(host, pill, state, apply) {
    closeOpenMenu();
    var menu = document.createElement('div');
    menu.className = 'rv-tag-menu rv-tag-menu--rpe';
    menu.setAttribute('role', 'menu');
    menu.id = 'rv-tag-menu-rpe-' + String(state.workoutId || 'x');
    var n;
    for (n = 1; n <= 10; n += 1) {
      (function (val) {
        var c = rpeColors(val);
        var anchor = RPE_ANCHORS[val] || '';
        menu.appendChild(menuItem({
          current: Number(state.rpe) === val,
          html: '<span class="rv-tag-sq" style="background:' + c.bg + ';color:' + c.fg + '">' + val + '</span>' +
            '<span class="rv-tag-anchor">' + anchor + '</span>',
          onPick: function () { apply({ session_effort: val }); },
        }));
      })(n);
    }
    if (state.rpe != null) {
      var div = document.createElement('div');
      div.className = 'rv-tag-menu-div';
      menu.appendChild(div);
      menu.appendChild(menuItem({
        clear: true,
        label: 'Clear RPE',
        onPick: function () { apply({ session_effort: null }); },
      }));
    }
    document.body.appendChild(menu);
    pill.setAttribute('aria-expanded', 'true');
    pill.setAttribute('aria-controls', menu.id);
    positionMenu(menu, pill);
    var current = menu.querySelector('.is-current');
    if (current && current.scrollIntoView) {
      current.scrollIntoView({ block: 'nearest' });
      current.focus();
    } else {
      var first = menu.querySelector('[role="menuitemradio"]');
      if (first) first.focus();
    }
    bindMenuChrome(menu, pill, function (key) {
      if (key === '0') { apply({ session_effort: 10 }); return true; }
      if (key >= '1' && key <= '9') { apply({ session_effort: Number(key) }); return true; }
      return false;
    });
  }

  function bindMenuChrome(menu, pill, onDigit) {
    function onDocClick(e) {
      if (menu.contains(e.target) || pill.contains(e.target)) return;
      closeOpenMenu();
    }
    function onKey(e) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        closeOpenMenu();
        pill.focus();
        return;
      }
      if (onDigit && onDigit(e.key)) {
        e.preventDefault();
        e.stopPropagation();
        return;
      }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        e.stopPropagation();
        var dir = e.key === 'ArrowDown' ? 1 : -1;
        focusItem(menu, itemIndex(menu, document.activeElement) + dir);
      }
      if (e.key === 'Enter' || e.key === ' ') {
        if (document.activeElement && menu.contains(document.activeElement)) {
          e.preventDefault();
          e.stopPropagation();
          document.activeElement.click();
        }
      }
    }
    document.addEventListener('mousedown', onDocClick, true);
    document.addEventListener('keydown', onKey, true);
    openMenu = { el: menu, pill: pill, onDocClick: onDocClick, onKey: onKey };
  }

  function mount(host, opts) {
    if (!host) return null;
    if (typeof opts !== 'object' || opts === null) return null;
    var workoutId = opts.workoutId;
    if (!workoutId) return null;
    var state = {
      workoutId: workoutId,
      isRun: !!opts.isRun,
      runSubtype: opts.runSubtype || null,
      suggestedSubtype: opts.runSubtype ? null : (opts.suggestedSubtype || null),
      rpe: parseRpe(opts.rpe),
    };
    var onChange = opts.onChange;
    closeOpenMenu();
    host.classList.add('rv-feel', 'rv-session-tags');
    host.setAttribute('role', 'group');
    host.setAttribute('aria-label', 'Session type and RPE');
    host.innerHTML = '';
    if (!host._rvTagBound) {
      host._rvTagBound = true;
      host.addEventListener('click', function (e) { e.stopPropagation(); });
      host.addEventListener('mousedown', function (e) { e.stopPropagation(); });
      host.addEventListener('keydown', function (e) { e.stopPropagation(); });
    }

    function apply(body) {
      var prevSubtype = state.runSubtype;
      var prevRpe = state.rpe;
      hideError(host);
      if (Object.prototype.hasOwnProperty.call(body, 'run_subtype')) {
        state.runSubtype = body.run_subtype;
      }
      if (Object.prototype.hasOwnProperty.call(body, 'session_effort')) {
        state.rpe = body.session_effort;
      }
      paintPills(host, state);
      closeOpenMenu();
      patchFields(workoutId, body, function (json, err) {
        if (err) {
          state.runSubtype = prevSubtype;
          state.rpe = prevRpe;
          paintPills(host, state);
          showError(host);
          return;
        }
        if (json && Object.prototype.hasOwnProperty.call(json, 'run_subtype')) {
          state.runSubtype = json.run_subtype;
        }
        if (json && Object.prototype.hasOwnProperty.call(json, 'session_effort')) {
          state.rpe = json.session_effort;
        }
        paintPills(host, state);
        if (onChange) {
          onChange({
            field: Object.prototype.hasOwnProperty.call(body, 'run_subtype') ? 'run_subtype' : 'session_effort',
            runSubtype: state.runSubtype,
            rpe: state.rpe,
            tss: json && json.tss,
            body: json,
          });
        }
      });
    }

    if (state.isRun) {
      var typeBtn = document.createElement('button');
      typeBtn.type = 'button';
      typeBtn.setAttribute('data-tag', 'type');
      typeBtn.setAttribute('aria-haspopup', 'menu');
      typeBtn.setAttribute('aria-expanded', 'false');
      typeBtn.setAttribute('aria-label', 'Run type');
      typeBtn.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (openMenu && openMenu.pill === typeBtn) { closeOpenMenu(); return; }
        if (!state.runSubtype && state.suggestedSubtype) { apply({ run_subtype: state.suggestedSubtype }); return; }  // #2221 one-tap confirm
        openTypeMenu(host, typeBtn, state, apply);
      });
      host.appendChild(typeBtn);
    }

    var rpeBtn = document.createElement('button');
    rpeBtn.type = 'button';
    rpeBtn.setAttribute('data-tag', 'rpe');
    rpeBtn.setAttribute('aria-haspopup', 'menu');
    rpeBtn.setAttribute('aria-expanded', 'false');
    rpeBtn.setAttribute('aria-label', 'Session RPE');
    rpeBtn.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      if (openMenu && openMenu.pill === rpeBtn) { closeOpenMenu(); return; }
      openRpeMenu(host, rpeBtn, state, apply);
    });
    host.appendChild(rpeBtn);
    paintPills(host, state);
    return host;
  }

  function mountAlias(host, workoutIdOrOpts, current, onChange) {
    if (workoutIdOrOpts && typeof workoutIdOrOpts === 'object') {
      return mount(host, workoutIdOrOpts);
    }
    return mount(host, {
      workoutId: workoutIdOrOpts,
      isRun: !!(host && host.getAttribute('data-is-run') === '1'),
      runSubtype: host ? (host.getAttribute('data-run-subtype') || null) : null,
      rpe: host ? parseRpe(host.getAttribute('data-rpe')) : null,
      onChange: onChange,
    });
  }

  global.V2SessionTags = {
    mount: mount,
    preview: preview,
    patch: patchFields,
    typeLabelFor: typeLabelFor,
    rpeLabelFor: rpeLabelFor,
  };
  global.V2FeelButtons = { mount: mountAlias, patch: patchFeeling };

  var RUN_TYPES = [
    { key: 'easy', label: 'Easy' },
    { key: 'tempo', label: 'Tempo' },
    { key: 'interval', label: 'Intervals' },
    { key: 'longrun', label: 'Long run' },
    { key: 'race', label: 'Race' },
  ];
  var RUN_TYPE_TOAST = {
    easy: 'Marked as easy',
    tempo: 'Marked as tempo',
    interval: 'Marked as intervals',
    longrun: 'Marked as long run',
    race: 'Marked as race',
  };

  function patchRunType(workoutId, value, onDone) {
    return fetch('/api/workouts/' + encodeURIComponent(workoutId), {
      method: 'PATCH',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run_subtype: value }),
    })
      .then(function (r) {
        if (!r.ok) throw new Error();
        return r.json();
      })
      .then(function (body) {
        var subtype = body && Object.prototype.hasOwnProperty.call(body, 'run_subtype')
          ? body.run_subtype
          : value;
        if (onDone) onDone(subtype, false, body);
      })
      .catch(function () {
        if (onDone) onDone(undefined, true);
      });
  }

  function paintTypeBadge(subtype) {
    var group = document.querySelector('.rd4-typebadges');
    if (!group) return;
    var subLabel = null;
    RUN_TYPES.forEach(function (t) {
      if (t.key === subtype && t.key !== 'race') subLabel = t.label.toLowerCase();
    });
    group.innerHTML = subtype === 'race'
      ? '<span class="rd4-typebadge rd4-typebadge--race">RACE</span>'
      : '<span class="rd4-typebadge">RUN</span>' +
        (subLabel
          ? '<span class="rd4-typebadge rd4-subtypebadge">' + subLabel + '</span>'
          : '');
  }

  function renderTypeButtons(wrap, workoutId, current, onChange) {
    wrap.innerHTML = '';
    wrap.setAttribute('role', 'group');
    wrap.setAttribute('aria-label', 'Session type');
    var lab = document.createElement('span');
    lab.className = 'rd4-runtype-label';
    lab.textContent = 'Type';
    wrap.appendChild(lab);
    RUN_TYPES.forEach(function (t) {
      var on = current === t.key;
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'rv-feel-btn' + (t.key === 'race' ? ' rv-feel-btn--race' : '') + (on ? ' is-on' : '');
      btn.textContent = t.label;
      btn.title = on ? t.label + ' — tap to clear' : t.label;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        patchRunType(workoutId, on ? null : t.key, function (val, err) {
          if (err) return;
          renderTypeButtons(wrap, workoutId, val, onChange);
          paintTypeBadge(val);
          if (onChange) onChange(val);
          if (typeof window !== 'undefined' && window.dispatchEvent) {
            window.dispatchEvent(new CustomEvent('v2:log-refresh'));
          }
        });
      });
      wrap.appendChild(btn);
    });
  }

  function mountRunType(host, workoutId, current, onChange) {
    if (!host || !workoutId) return null;
    host.classList.add('rd4-runtype');
    renderTypeButtons(host, workoutId, current, onChange);
    return host;
  }

  global.V2RunTypeButtons = {
    mount: mountRunType,
    patch: patchRunType,
    toast: RUN_TYPE_TOAST,
  };
})(window);
;/* --- /js/lib/fitness-signal-table.js --- */
/* Compact fitness signal table (#2105, SessionDrawer mock).
 * Row 1: axis headings. Row 2: score today + what this session added.
 * Reasons live in the tooltip (title) and in a tap-to-open bubble. */
(function (global) {
  'use strict';
  var SHORT = { endurance: 'End', speed: 'Spd', economy: 'Eco', strength: 'Str', mobility: 'Mob', power_to_weight: 'Pow', durability: 'Dur' };
  var FULL = { endurance: 'Endurance', speed: 'Speed', economy: 'Economy', strength: 'Strength', mobility: 'Mobility', power_to_weight: 'Power/wt', durability: 'Durability' };
  var MOVED = { raised: 1, lowered: 1, first: 1 };

  var FOOT_RUN = "Top: axis · bottom: score today and what this run added (· counted, no change; — didn't count). Hover for why.";
  var FOOT_STRENGTH = "Hover or tap a score for why it moved or didn't.";

  function esc(s) { return global.AppCommon.escapeHtml(String(s)); }

  function deltaCell(row) {
    var st = row.status || 'not_counted';
    if (st === 'raised' || st === 'lowered' || st === 'first') {
      var n = Math.round(Number(row.delta) || 0);
      if (st === 'first' && !n) return { cls: 'flat', text: '·' };
      if (n > 0) return { cls: 'up', text: '+' + n };
      if (n < 0) return { cls: 'down', text: '−' + Math.abs(n) };
      return { cls: 'flat', text: '·' };
    }
    if (st === 'counted') return { cls: 'flat', text: '·' };
    return { cls: 'none', text: '—' };
  }

  /* #2387 movedOnly: full axis names, only the axes that moved, or "No change". */
  function renderMoved(rows, opts) {
    var moved = rows.filter(function (r) { return MOVED[r.status] && Math.round(Number(r.delta) || 0) !== 0; }); /* same rule as run_drawer.signal_block */
    var head = '<div class="fst-head"><span class="fst-lbl">Fitness signal</span><a class="fst-go" href="/v2/performance">Performance ›</a></div>';
    if (!moved.length) return '<section class="fst fst--moved">' + head + '<p class="fst-none">No change</p></section>';
    var items = moved.map(function (r) {
      var name = FULL[r.axis] || r.label || r.axis, d = deltaCell(r);
      var reason = name + ': ' + (r.reason || '');
      return '<li class="fst-m" title="' + esc(reason) + '"><span class="fst-mn">' + esc(name) + '</span> <b class="fst-d fst-d--' + d.cls + '">' + esc(d.text) + '</b>' +
        (r.reason ? '<span class="fst-mr">' + esc(r.reason) + '</span>' : '') + '</li>';
    }).join('');
    return '<section class="fst fst--moved">' + head + '<ul class="fst-ml">' + items + '</ul></section>';
  }

  function render(w, opts) {
    var rows = (w && w.axis_signal) || [];
    if (!rows.length) return '';
    if (opts && opts.movedOnly) return renderMoved(rows, opts);
    var summary = (w && w.axis_signal_summary) || {};
    var moved = summary.moved != null ? summary.moved : rows.filter(function (r) { return MOVED[r.status]; }).length;
    var heads = '', cells = '';
    rows.forEach(function (r, i) {
      var name = FULL[r.axis] || r.label || r.axis;
      var d = deltaCell(r);
      var on = !!MOVED[r.status];
      var reason = name + ': ' + (r.reason || '');
      heads += '<span class="fst-h" title="' + esc(name) + '">' + esc(SHORT[r.axis] || name.slice(0, 3)) + '</span>';
      cells += '<span class="fst-c' + (on ? ' is-moved' : '') + '" tabindex="0" title="' + esc(reason) + '" aria-label="' + esc(reason) + '">' +
        '<b class="fst-sc' + (r.score == null ? ' is-empty' : '') + '">' + (r.score == null ? '—' : esc(r.score)) + '</b>' +
        '<span class="fst-d fst-d--' + d.cls + '">' + esc(d.text) + '</span>' +
        '<span class="fst-bub" role="tooltip">' + esc(reason) + '</span></span>';
    });
    return '<section class="fst">' +
      '<div class="fst-head"><span class="fst-lbl">Fitness signal · moved ' + moved + ' of 7</span>' +
      '<a class="fst-go" href="/v2/performance">Performance ›</a></div>' +
      '<div class="fst-grid" role="table">' + heads + cells + '</div>' +
      '<span class="fst-foot">' + esc(opts && opts.kind === 'strength' ? FOOT_STRENGTH : FOOT_RUN) + '</span>' +
      '</section>';
  }

  function wire(container) {
    var card = container && container.querySelector ? container.querySelector('.fst') : null;
    if (!card) return;
    function closeAll(except) {
      card.querySelectorAll('.fst-c.is-open').forEach(function (c) { if (c !== except) c.classList.remove('is-open'); });
    }
    card.addEventListener('click', function (e) {
      var cell = e.target.closest ? e.target.closest('.fst-c') : null;
      if (!cell) return;
      var open = cell.classList.contains('is-open');
      closeAll(cell);
      if (open) cell.classList.remove('is-open'); else cell.classList.add('is-open');
    });
    if (global._fstOutside) document.removeEventListener('click', global._fstOutside);
    global._fstOutside = function (e) {
      if (!card.contains(e.target)) closeAll(null);
    };
    document.addEventListener('click', global._fstOutside);
  }

  global.FitnessSignalTable = { render: render, wire: wire };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/lib/run-detail-view.js --- */
/* Run detail view v4 — Training > Log side panel (read-only runs).
   Data: GET /api/workouts/{id}/full?streams=none
   Exposed as window.RunDetailView */
(function (win) {
  "use strict";

  var TF = win.TrainingFormat || {};

  /** Run-subtype display labels for the header subtype tag (run_subtype column). */
  var RD4_SUBTYPE_LABELS = {
    interval: "interval",
    longrun: "long run",
    easy: "easy",
    tempo: "tempo",
    race: "race",
  };

  // Zone-2 HR band defaults — read from window.Zone2 (zone2-constants.js)
  // so the same values and the same preference-fetch are shared with run-view
  // and run-builder (issue #1603). Fallback to 130/155 if the lib hasn't
  // loaded (defensive, should not happen in production).
  var _Z2 = (win.Zone2 || { ZONE2_HR_MIN: 130, ZONE2_HR_MAX: 155 });

  var BAND_COLORS = {
    threshold: "#f97316",
    tempo: "#fbbf24",
    steady: "#22c55e",
    easy: "#86efac",
    hard: "#ef4444",
    recovery: "#cbd5e1",
    break: "#94a3b8",
  };

  // Delegates to the shared escaper (issue #1603). The local copies
  // disagreed about the apostrophe, so identical content was safe on
  // some pages and attribute-injectable on others.
  function esc(s) {
    return win.AppCommon.escapeHtml(s);
  }

  function dash(v) {
    return v == null || v === "" ? "—" : String(v);
  }

  function pad(n) {
    return n < 10 ? "0" + n : String(n);
  }

  function fmtPace(secPerKm) {
    if (!secPerKm || !isFinite(secPerKm)) return "—";
    return Math.floor(secPerKm / 60) + ":" + pad(Math.round(secPerKm % 60));
  }

  function fmtDuration(sec) {
    if (sec == null || !isFinite(sec)) return "—";
    sec = Math.round(sec);
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    if (h > 0) return h + ":" + pad(m) + ":" + pad(s);
    return m + ":" + pad(s);
  }

  function fmtDateShort(iso) {
    if (!iso) return "—";
    var d = new Date(iso + (iso.length === 10 ? "T12:00:00" : ""));
    if (isNaN(d.getTime())) return iso;
    return d.toLocaleDateString("en-US", {
      weekday: "short",
      month: "short",
      day: "numeric",
    });
  }

  function fmtTime(iso) {
    if (!iso) return null;
    var d = new Date(iso);
    if (isNaN(d.getTime())) return null;
    return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  }

  function fmtSyncAt(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    var opts = {
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    };
    if (window.AppCommon && window.AppCommon.TIMEZONE) opts.timeZone = window.AppCommon.TIMEZONE;
    return d.toLocaleString("en-GB", opts);
  }

  function median(nums) {
    var a = nums.filter(function (v) {
      return v != null && isFinite(v);
    });
    if (!a.length) return null;
    a.sort(function (x, y) {
      return x - y;
    });
    var mid = Math.floor(a.length / 2);
    return a.length % 2 ? a[mid] : (a[mid - 1] + a[mid]) / 2;
  }

  function percentile(nums, p) {
    var a = nums.filter(function (v) { return v != null && isFinite(v); });
    if (!a.length) return null;
    a.sort(function (x, y) { return x - y; });
    var i = (p / 100) * (a.length - 1);
    var lo = Math.floor(i), hi = Math.ceil(i);
    if (lo === hi) return a[lo];
    return a[lo] + (i - lo) * (a[hi] - a[lo]);
  }

  function decodePolyline(encoded) {
    if (!encoded) return [];
    var coords = [];
    var index = 0;
    var lat = 0;
    var lng = 0;
    while (index < encoded.length) {
      var b;
      var shift = 0;
      var result = 0;
      do {
        b = encoded.charCodeAt(index++) - 63;
        result |= (b & 0x1f) << shift;
        shift += 5;
      } while (b >= 0x20);
      lat += result & 1 ? ~(result >> 1) : result >> 1;
      shift = 0;
      result = 0;
      do {
        b = encoded.charCodeAt(index++) - 63;
        result |= (b & 0x1f) << shift;
        shift += 5;
      } while (b >= 0x20);
      lng += result & 1 ? ~(result >> 1) : result >> 1;
      coords.push([lat / 1e5, lng / 1e5]);
    }
    return coords;
  }

  function polylineToSvgPath(coords, w, h, padPx) {
    if (!coords.length) return "";
    var lats = coords.map(function (c) {
      return c[0];
    });
    var lngs = coords.map(function (c) {
      return c[1];
    });
    var minLat = Math.min.apply(null, lats);
    var maxLat = Math.max.apply(null, lats);
    var minLng = Math.min.apply(null, lngs);
    var maxLng = Math.max.apply(null, lngs);
    var latR = maxLat - minLat || 0.001;
    var lngR = maxLng - minLng || 0.001;
    var innerW = w - padPx * 2;
    var innerH = h - padPx * 2;
    var scale = Math.min(innerW / lngR, innerH / latR);
    var parts = coords.map(function (c, i) {
      var x = padPx + (c[1] - minLng) * scale;
      var y = padPx + (maxLat - c[0]) * scale;
      return (i === 0 ? "M" : "L") + x.toFixed(1) + " " + y.toFixed(1);
    });
    return parts.join(" ");
  }

  function bandColor(band) {
    return BAND_COLORS[band] || BAND_COLORS.steady;
  }

  function labelBand(label) {
    var l = (label || "").toLowerCase();
    if (l.indexOf("warm") >= 0 || l.indexOf("cool") >= 0) return "steady";
    if (l.indexOf("tempo") >= 0) return "tempo";
    if (l.indexOf("threshold") >= 0) return "threshold";
    return "steady";
  }

  // Named-phase palette for the session-profile bars + zone brackets.
  // (warm-up/cool-down share the "easy" band but get distinct colors here.)
  var PHASE_NAME2 = { warmup: "Warm-up", steady: "Steady", tempo: "Tempo", threshold: "Threshold", cooldown: "Cool-down" };
  var PHASE_COLOR2 = { warmup: "#3b82f6", steady: "#22c55e", tempo: "#f59e0b", threshold: "#f97316", cooldown: "#a78bfa" };

  function phaseKey2(label, band) {
    var s = (label || "").toLowerCase().replace(/[^a-z]/g, "");
    if (s.indexOf("warm") === 0) return "warmup";
    if (s.indexOf("cool") === 0) return "cooldown";
    if (s.indexOf("tempo") === 0) return "tempo";
    if (s.indexOf("threshold") === 0) return "threshold";
    if (s.indexOf("steady") === 0 || s.indexOf("easy") === 0) return "steady";
    var b = (band || "").toLowerCase();
    if (b === "tempo") return "tempo";
    if (b === "hard" || b === "race" || b === "threshold") return "threshold";
    return "steady";
  }

  function fmtPaceSec2(sec) {
    if (sec == null) return "—";
    var mm = Math.floor(sec / 60), ss = Math.round(sec % 60);
    return mm + ":" + (ss < 10 ? "0" : "") + ss;
  }
  function gridSpans2(n) { var s = ""; for (var i = 0; i < n; i++) s += "<span></span>"; return s; }

  // Physiological intensity ranking — drives surge (up) vs dip (down) for
  // deviations in the variable/race regime; never hardcoded per session.
  var KEY_RANK2 = { cooldown: 0, warmup: 1, recovery: 0, easy: 1, steady: 2, tempo: 3, threshold: 4, hard: 5, race: 6 };
  function keyRank2(k) { var r = KEY_RANK2[k]; return r == null ? 2 : r; }
  function avg2(arr) {
    var v = arr.filter(function (x) { return x != null && !isNaN(x); });
    return v.length ? v.reduce(function (a, b) { return a + b; }, 0) / v.length : null;
  }
  function lapRange2(from1, to1) { return from1 === to1 ? "" + from1 : from1 + "–" + to1; }

  function normalizeStravaMetricSplit(split, index) {
    var row = normalizeStravaLap(
      {
        distance: split.distance,
        moving_time: split.moving_time,
        elapsed_time: split.elapsed_time,
        average_heartrate: split.average_heartrate,
        average_watts: split.average_watts,
        average_cadence: split.average_cadence,
        lap_index: split.split != null ? split.split : index + 1,
      },
      index
    );
    row.lap_type = "auto";
    row._lapSource = "strava-km";
    return row;
  }

  function normalizeStravaLap(lap, index) {
    var distM = lap.distance;
    var cad = lap.average_cadence;
    var cadSpm =
      cad != null ? (cad < 100 ? Math.round(cad * 2) : Math.round(cad)) : null;
    return {
      split_index: lap.lap_index != null ? lap.lap_index : index + 1,
      distance_km: distM != null ? distM / 1000 : null,
      duration_seconds:
        lap.moving_time != null ? lap.moving_time : lap.elapsed_time,
      avg_hr:
        lap.average_heartrate != null
          ? Math.round(lap.average_heartrate)
          : null,
      avg_power:
        lap.average_watts != null ? Math.round(lap.average_watts) : null,
      cadence_spm: cadSpm,
      stride_length_m: null,
      lap_type: "manual",
      _lapSource: "strava",
    };
  }

  function normalizeStrydLap(lap, index) {
    var distKm =
      lap.distance_km != null
        ? +lap.distance_km
        : lap.distance != null
          ? lap.distance / 1000
          : null;
    var dur =
      lap.duration_seconds ||
      lap.moving_time ||
      lap.elapsed_time ||
      lap.duration ||
      null;
    return {
      split_index:
        lap.index != null
          ? lap.index
          : lap.lap_index != null
            ? lap.lap_index
            : index + 1,
      distance_km: distKm,
      duration_seconds: dur,
      avg_hr:
        lap.avg_hr != null
          ? lap.avg_hr
          : lap.average_heart_rate != null
            ? Math.round(lap.average_heart_rate)
            : null,
      avg_power:
        lap.avg_power != null
          ? lap.avg_power
          : lap.average_power != null
            ? Math.round(lap.average_power)
            : lap.avg_power_w != null
              ? Math.round(lap.avg_power_w)
              : null,
      cadence_spm:
        lap.cadence_spm != null
          ? lap.cadence_spm
          : lap.average_cadence != null
            ? Math.round(lap.average_cadence)
            : null,
      stride_length_m:
        lap.stride_length_m != null ? +lap.stride_length_m : null,
      lap_type: "manual",
      _lapSource: "stryd",
    };
  }

  /** Manual/device laps: Stryd raw_payload.laps first, else Strava detail laps. */
  function collectManualLapSplits(strava, stryd) {
    var strydLaps =
      stryd && Array.isArray(stryd.laps) && stryd.laps.length ? stryd.laps : [];
    var stravaLaps =
      strava && Array.isArray(strava.laps) && strava.laps.length
        ? strava.laps
        : [];
    if (strydLaps.length) {
      return strydLaps
        .map(normalizeStrydLap)
        .sort(function (a, b) {
          return a.split_index - b.split_index;
        });
    }
    if (stravaLaps.length) {
      return stravaLaps
        .map(normalizeStravaLap)
        .sort(function (a, b) {
          return a.split_index - b.split_index;
        });
    }
    return [];
  }

  function tssSub(v) {
    return String(v || "computed").replace(/[\s·.•]+$/, "") || "computed";
  }

  function buildTssOptions(full, w, strava, stryd) {
    var computedTss = full.computed_tss;
    var tssMethod = full.tss_method || w.tss_method || "computed";
    var options = [];
    if (computedTss != null) {
      options.push({
        id: "computed",
        label: "Computed",
        sublabel: tssMethod,
        value: Math.round(computedTss),
        isEffort: false,
      });
    }
    if (stryd && stryd.tss != null) {
      options.push({
        id: "stryd",
        label: "Stryd",
        sublabel: "stress",
        value: Math.round(stryd.tss),
        isEffort: false,
      });
    }
    if (strava && strava.suffer_score != null) {
      options.push({
        id: "strava",
        label: "Strava",
        sublabel: "relative effort",
        value: Math.round(strava.suffer_score),
        isEffort: true,
      });
    }
    if (w.tss_source === "manual" && w.tss != null) {
      options.push({
        id: "manual",
        label: "Manual",
        sublabel: "user entry",
        value: Math.round(w.tss),
        isEffort: false,
      });
    }
    return options;
  }

  function pickDefaultTssId(options, w) {
    if (w && w.tss_source === "manual") {
      for (var m = 0; m < options.length; m++) {
        if (options[m].id === "manual") return "manual";
      }
    }
    for (var i = 0; i < options.length; i++) {
      if (options[i].id === "computed") return "computed";
    }
    return options.length ? options[0].id : null;
  }

  /** Share export always prefers app-computed TSS over Stryd/Strava stored values. */
  function resolveShareTssValue(stats, full, w) {
    if (full && full.computed_tss != null && isFinite(full.computed_tss)) {
      return String(Math.round(full.computed_tss));
    }
    if (stats && stats.TSS) return stats.TSS;
    if (w && w.tss != null) return String(Math.round(w.tss));
    return dash(null);
  }

  function tssOptionById(options, id) {
    for (var i = 0; i < options.length; i++) {
      if (options[i].id === id) return options[i];
    }
    return options[0] || null;
  }

  function renderTssTile(options, activeId) {
    var active = tssOptionById(options, activeId);
    if (!active) {
      return statTile("TSS", "—", "", { hero: true });
    }
    var lbl =
      active.isEffort
        ? "Relative effort · " + active.id
        : active.id === "computed"
          ? "TSS · " + tssSub(active.sublabel)
          : "TSS · " + active.id;
    var menu = options
      .map(function (o) {
        var cls =
          "rd4-tss-opt" + (o.id === activeId ? " rd4-tss-opt--on" : "");
        var line =
          o.isEffort
            ? o.label + " · " + o.sublabel
            : o.label + (o.sublabel ? " · " + o.sublabel : "");
        return (
          '<button type="button" class="' +
          cls +
          '" data-tss-source="' +
          esc(o.id) +
          '"><span class="rd4-tss-opt-lbl">' +
          esc(line) +
          '</span><span class="rd4-tss-opt-val">' +
          o.value +
          "</span></button>"
        );
      })
      .join("");
    return (
      '<div class="rd4-stat rd4-stat--hero rd4-stat--tss" id="rd4-tss-tile">' +
      '<div class="rd4-stat-lbl">' +
      esc(lbl) +
      ' <span class="rd4-tss-chev" aria-hidden="true">▾</span></div>' +
      '<div class="rd4-stat-val" id="rd4-tss-val">' +
      active.value +
      "</div>" +
      '<div class="rd4-tss-menu" id="rd4-tss-menu" hidden>' +
      menu +
      "</div></div>"
    );
  }

  function buildTssFootnote(options, activeId) {
    var active = tssOptionById(options, activeId);
    if (!active || active.id !== "computed") return "";
    var stryd = null;
    for (var i = 0; i < options.length; i++) {
      if (options[i].id === "stryd") stryd = options[i];
    }
    if (!stryd || stryd.value === active.value) return "";
    return (
      '<div class="rd4-tss-note">Stryd reports <strong>' +
      stryd.value +
      "</strong>; " +
      esc(tssSub(active.sublabel)) +
      " method computes <strong>" +
      active.value +
      "</strong></div>"
    );
  }

  function renderLapTableHead(withDuration) {
    return (
      "<th>Lap</th><th>Dist</th>" +
      (withDuration ? "<th>Dur</th>" : "") +
      "<th>Pace</th><th>HR</th><th>Pwr</th>" +
      '<th class="rd4-lap-col-detail">Cad</th>' +
      '<th class="rd4-lap-col-detail">Len</th>'
    );
  }

  function renderLapTableRows(lapMeta, opts) {
    opts = opts || {};
    var withDuration = !!opts.withDuration;
    // Are there multiple true sets? Governs "Set N" vs "S1·R3" wording.
    var maxSet = 0;
    lapMeta.forEach(function (m) { if (m.set && m.set > maxSet) maxSet = m.set; });
    var multiSet = maxSet > 1;

    return lapMeta
      .map(function (m) {
        var s = m.split || {};
        var rowCls = "rd4-lap-row";
        if (m.zone2) rowCls += " rd4-lap-row--z2";
        if (m.anomaly) rowCls += " rd4-lap-row--break";
        // Pair tint: alternate the background per work+rest pair so each
        // numbered pair reads as one unit. Recovery rows also carry the linked
        // class so a shared left accent brackets the pair.
        var isWork = m.role === "work";
        var isRec = m.role === "recovery";
        if (isWork || isRec) {
          rowCls += " rd4-lap-row--pair";
          if (m.rep && m.rep % 2 === 0) rowCls += " rd4-lap-row--pair-alt";
          if (isWork) rowCls += " rd4-lap-row--work";
          if (isRec) rowCls += " rd4-lap-row--rest";
        }

        // The "break" pill is redundant now that paired recovery laps show
        // "↳ rest"; the gray row tint (.rd4-lap-row--break) still dims rest laps.
        // Set/rep badge in the LAP column.
        var badge = "";
        if (isWork) {
          var lbl = multiSet ? ("S" + m.set + "·R" + m.rep) : ("Set " + m.rep);
          badge = '<span class="rd4-set-badge" title="interval rep ' + m.rep + '">' + esc(lbl) + "</span>";
        } else if (isRec) {
          badge = '<span class="rd4-rest-badge" title="rest after rep ' + m.rep + '">&#8627; rest</span>';
        }

        var paceCls = m.fastest ? " rd4-fastest" : "";
        return (
          "<tr class=\"" +
          rowCls +
          '">' +
          '<td class="rd4-lap-idcell">' +
          "<span class=\"rd4-lap-num\">" + m.index + "</span>" +
          badge +
          "</td>" +
          "<td>" +
          (s.distance_km != null ? parseFloat(s.distance_km).toFixed(2) : "—") +
          "</td>" +
          (withDuration
            ? "<td>" + fmtDuration(s.duration_seconds) + "</td>"
            : "") +
          '<td class="' +
          paceCls +
          '">' +
          fmtPace(m.paceSec) +
          "</td>" +
          "<td>" +
          dash(s.avg_hr) +
          "</td>" +
          "<td>" +
          dash(s.avg_power) +
          "</td>" +
          '<td class="rd4-lap-col-detail">' +
          dash(s.cadence_spm) +
          "</td>" +
          '<td class="rd4-lap-col-detail">' +
          (s.stride_length_m != null ? (+s.stride_length_m).toFixed(2) : "—") +
          "</td></tr>"
        );
      })
      .join("");
  }

  function buildLapMeta(splits, z2min, z2max, lapRoles) {
    var powers = splits.map(function (s) {
      return s.avg_power != null ? +s.avg_power : null;
    });
    var cadences = splits.map(function (s) {
      return s.cadence_spm != null ? +s.cadence_spm : null;
    });
    var medP = median(powers);
    var medC = median(cadences);
    var q3P = percentile(powers, 75);
    var q3C = percentile(cadences, 75);
    var paceSecs = splits.map(function (s) {
      var d = parseFloat(s.distance_km);
      return d && s.duration_seconds ? s.duration_seconds / d : null;
    });
    var minPace = paceSecs.filter(function (v) {
      return v != null;
    });
    minPace = minPace.length ? Math.min.apply(null, minPace) : null;

    var roles = lapRoles || null;
    return splits.map(function (s, i) {
      var d = parseFloat(s.distance_km);
      var paceSec = d && s.duration_seconds ? s.duration_seconds / d : null;
      var pwr = s.avg_power != null ? +s.avg_power : null;
      var cad = s.cadence_spm != null ? +s.cadence_spm : null;
      var stride = s.stride_length_m != null ? +s.stride_length_m : null;
      // Primary: both clearly below median (handles obvious rest laps).
      // Secondary OR: catches borderline rest laps in bimodal interval workouts
      // where the median falls between the two power clusters.
      var anomaly =
        (medP != null && pwr != null && pwr < medP * 0.78 &&
         medC != null && cad != null && cad < medC * 0.88) ||
        (q3P != null && pwr != null && pwr < q3P * 0.65 &&
         q3C != null && cad != null && cad < q3C * 0.86);
      // Backend interval role for this lap (0-based index), when confident.
      var role = roles ? roles[String(i)] : null;
      return {
        split: s,
        index: s.split_index != null ? s.split_index : i + 1,
        paceSec: paceSec,
        zone2:
          s.avg_hr != null && s.avg_hr >= z2min && s.avg_hr <= z2max,
        anomaly: anomaly,
        fastest: minPace != null && paceSec != null && paceSec <= minPace + 0.5,
        power: pwr,
        cadence: cad,
        stride: stride,
        // set/rep pairing from the backend (source of truth for numbering).
        role: role ? role.role : null,
        set: role ? role.set : null,
        rep: role ? role.rep : null,
      };
    });
  }

  /** Work reps for the interval summary — prefer Stryd manual 2 km presses. */
  function manualWorkLapsForInterval(manualLapMeta) {
    if (!manualLapMeta || !manualLapMeta.length) return [];
    var tagged = manualLapMeta.filter(function (m) {
      return m.role === "work";
    });
    if (tagged.length >= 2) return tagged;
    var byDist = manualLapMeta.filter(function (m) {
      if (m.role === "recovery") return false;
      var d =
        m.split && m.split.distance_km != null ? +m.split.distance_km : 0;
      return d >= 1.75 && !m.anomaly;
    });
    if (byDist.length >= 2) return byDist;
    return [];
  }

  function renderIntervalBlock(workLaps, repsPerSet) {
    if (!workLaps || !workLaps.length) return "";
    function avg(arr) {
      var vals = arr.filter(function (v) { return v != null && isFinite(v); });
      return vals.length ? vals.reduce(function (a, b) { return a + b; }, 0) / vals.length : null;
    }
    var avgDist = avg(workLaps.map(function (m) { return m.split.distance_km ? +m.split.distance_km : null; }));
    var avgDur = avg(workLaps.map(function (m) { return m.split.duration_seconds ? +m.split.duration_seconds : null; }));
    var avgPwr = avg(workLaps.map(function (m) { return m.power; }));
    var avgHR = avg(workLaps.map(function (m) { return m.split.avg_hr ? +m.split.avg_hr : null; }));
    var avgPace = avg(workLaps.map(function (m) { return m.paceSec; }));

    // Numbering: rep count is the work-lap count. When the backend detected
    // multiple sets, break it down (e.g. "Set 1: 4 reps · Set 2: 4 reps").
    var multiSet = Array.isArray(repsPerSet) && repsPerSet.length > 1;
    var summaryParts = [workLaps.length + " reps"];
    if (multiSet) {
      summaryParts.push(repsPerSet.map(function (n, i) { return "Set " + (i + 1) + ": " + n + " reps"; }).join(" · "));
    }
    if (avgDist != null) summaryParts.push("avg " + (avgDist * 1000).toFixed(0) + " m");
    if (avgDur != null) {
      var m = Math.floor(avgDur / 60), s = Math.round(avgDur % 60);
      summaryParts.push(m + ":" + (s < 10 ? "0" : "") + s);
    }
    if (avgPwr != null) summaryParts.push(Math.round(avgPwr) + " W avg");

    var rows = workLaps.map(function (m, ri) {
      var d = m.split.distance_km ? (+(m.split.distance_km) * 1000).toFixed(0) + " m" : "—";
      var dur = m.split.duration_seconds
        ? (function () { var mn = Math.floor(m.split.duration_seconds / 60), sc = m.split.duration_seconds % 60; return mn + ":" + (sc < 10 ? "0" : "") + sc; })()
        : "—";
      var pace = m.paceSec ? (function () { var mn = Math.floor(m.paceSec / 60), sc = Math.round(m.paceSec % 60); return mn + ":" + (sc < 10 ? "0" : "") + sc; })() : "—";
      var pwr = m.power != null ? Math.round(m.power) + " W" : "—";
      var hr = m.split.avg_hr != null ? m.split.avg_hr + " bpm" : "—";
      // Prefer the backend rep number; fall back to positional index.
      var repNum = (m.rep != null) ? m.rep : (ri + 1);
      var repLbl = (multiSet && m.set != null) ? ("S" + m.set + "·R" + repNum) : ("Set " + repNum);
      return "<tr><td>" + esc(repLbl) + "</td><td>" + d + "</td><td>" + dur + "</td><td>" + pace + "</td><td>" + pwr + "</td><td>" + hr + "</td></tr>";
    });

    var avgRow = "<tr class=\"rd4-int-avg-row\"><td>avg</td>"
      + "<td>" + (avgDist != null ? (avgDist * 1000).toFixed(0) + " m" : "—") + "</td>"
      + "<td>" + (avgDur != null ? (function () { var mn = Math.floor(avgDur / 60), sc = Math.round(avgDur % 60); return mn + ":" + (sc < 10 ? "0" : "") + sc; })() : "—") + "</td>"
      + "<td>" + (avgPace != null ? (function () { var mn = Math.floor(avgPace / 60), sc = Math.round(avgPace % 60); return mn + ":" + (sc < 10 ? "0" : "") + sc; })() : "—") + "</td>"
      + "<td>" + (avgPwr != null ? Math.round(avgPwr) + " W" : "—") + "</td>"
      + "<td>" + (avgHR != null ? Math.round(avgHR) + " bpm" : "—") + "</td></tr>";

    return '<section class="rd4-card rd4-int-card">'
      + '<h2 class="rd4-sec-title">Interval Set</h2>'
      + '<p class="rd4-int-summary">' + esc(summaryParts.join(" · ")) + '</p>'
      + '<div class="rd4-lap-scroll"><table class="rd4-lap-table rd4-int-table"><thead><tr>'
      + '<th>Rep</th><th>Dist</th><th>Time</th><th>Pace</th><th>Pwr</th><th>HR</th>'
      + '</tr></thead><tbody>'
      + rows.join("") + avgRow
      + '</tbody></table></div></section>';
  }

  function lapBandMap(detected, lapCount) {
    var map = {};
    if (!detected || !detected.confident || !detected.phases) return map;
    detected.phases.forEach(function (ph) {
      var band = ph.band || labelBand(ph.label);
      (ph.lap_indexes || []).forEach(function (idx) {
        map[idx + 1] = band;
      });
    });
    return map;
  }

  function computeHalves(laps) {
    var totalDur = laps.reduce(function (a, m) {
      return a + (m.split.duration_seconds || 0);
    }, 0);
    if (!totalDur) return null;
    var half = totalDur / 2;
    var elapsed = 0;
    var h1p = [],
      h1h = [],
      h2p = [],
      h2h = [];
    laps.forEach(function (m) {
      var dur = (m.split && m.split.duration_seconds) || 0;
      var mid = elapsed + dur / 2;
      var p = m.power;
      var hr = m.split.avg_hr;
      if (mid <= half) {
        if (p != null) h1p.push(p);
        if (hr != null) h1h.push(hr);
      } else {
        if (p != null) h2p.push(p);
        if (hr != null) h2h.push(hr);
      }
      elapsed += dur;
    });
    if (!h1p.length || !h2p.length || !h1h.length || !h2h.length) return null;
    var avg = function (arr) {
      return arr.reduce(function (a, b) {
        return a + b;
      }, 0) / arr.length;
    };
    var p1 = avg(h1p);
    var p2 = avg(h2p);
    var hr1 = avg(h1h);
    var hr2 = avg(h2h);
    var eff1 = p1 / hr1;
    var eff2 = p2 / hr2;
    if (!eff1) return null;
    var decPct = Math.round((1 - eff2 / eff1) * 100);
    return { eff1: eff1, eff2: eff2, p1: Math.round(p1), p2: Math.round(p2), hr1: Math.round(hr1), hr2: Math.round(hr2), decPct: decPct };
  }

  function sourcePill(src) {
    if (src === "strava")
      return '<span class="rd4-pill rd4-pill--strava">STRAVA</span>';
    if (src === "stryd")
      return '<span class="rd4-pill rd4-pill--stryd">STRYD</span>';
    return "";
  }

  function statTile(label, value, unit, opts) {
    opts = opts || {};
    var cls = "rd4-stat" + (opts.hero ? " rd4-stat--hero" : "");
    return (
      '<div class="' +
      cls +
      '">' +
      '<div class="rd4-stat-lbl">' +
      esc(label) +
      "</div>" +
      (opts.pill ? '<div class="rd4-stat-pill">' + opts.pill + "</div>" : "") +
      '<div class="rd4-stat-val">' +
      esc(value) +
      (unit ? '<span class="rd4-stat-unit">' + esc(unit) + "</span>" : "") +
      "</div></div>"
    );
  }

  function render(full, prefs, syncMeta) {
    syncMeta = syncMeta || {};
    var w = full.workout || {};
    var unified = full.unified || {};
    var strava = (full.sources && full.sources.strava) || null;
    var stryd = (full.sources && full.sources.stryd) || null;
    var detected = full.detected_profile || {};
    var computed = full.computed || {};

    var splits = (full.splits || [])
      .slice()
      .sort(function (a, b) {
        var ai = a.split_index != null ? +a.split_index : 0;
        var bi = b.split_index != null ? +b.split_index : 0;
        return ai - bi;
      });
    if (
      !splits.length &&
      strava &&
      Array.isArray(strava.splits_metric) &&
      strava.splits_metric.length
    ) {
      splits = strava.splits_metric.map(normalizeStravaMetricSplit);
    }
    var manualSplits = collectManualLapSplits(strava, stryd);

    var prefsRow = prefs && prefs.row ? prefs.row : {};
    var z2min =
      prefsRow.zone2_hr_min != null
        ? prefsRow.zone2_hr_min
        : _Z2.ZONE2_HR_MIN;
    var z2max =
      prefsRow.zone2_hr_max != null
        ? prefsRow.zone2_hr_max
        : _Z2.ZONE2_HR_MAX;

    var srcStrava =
      (w.source || "").indexOf("strava") >= 0 || !!(full.field_coverage && full.field_coverage.strava);
    var srcStryd =
      (w.source || "").indexOf("stryd") >= 0 || !!(full.field_coverage && full.field_coverage.stryd);

    var elevation =
      w.elevation_m != null ? w.elevation_m : unified.elevation_m;
    var maxHr = w.max_hr != null ? w.max_hr : unified.max_hr;
    var elevFromStrava = w.elevation_m == null && unified.elevation_m != null;
    var maxHrFromStrava = w.max_hr == null && unified.max_hr != null;

    var paceSec =
      w.duration_seconds && w.distance_km
        ? w.duration_seconds / w.distance_km
        : null;

    var startIso =
      (stryd && stryd.start_time) ||
      (strava && strava.start_time) ||
      null;
    var startTime = fmtTime(startIso);

    var tssOptions = buildTssOptions(full, w, strava, stryd);
    var defaultTssId = pickDefaultTssId(tssOptions, w);

    // Backend per-lap interval roles: aligned by 0-based position with the lap
    // set the backend ran detection on (detected.lap_source: "manual" laps for
    // interval sessions, else the stored "splits").
    var lapRoles =
      detected && detected.confident && detected.lap_roles
        ? detected.lap_roles
        : null;
    var profileLapSource =
      detected && detected.lap_source ? detected.lap_source : "splits";
    var rolesForManual = lapRoles && profileLapSource === "manual" ? lapRoles : null;
    var rolesForSplits = lapRoles && profileLapSource !== "manual" ? lapRoles : null;
    var distanceLapMeta = buildLapMeta(splits, z2min, z2max, rolesForSplits);
    var manualLapMeta = manualSplits.length
      ? buildLapMeta(manualSplits, z2min, z2max, rolesForManual)
      : [];
    var hasDistanceLaps = distanceLapMeta.length > 0;
    var hasManualLaps = manualLapMeta.length > 0;
    var defaultLapMode =
      profileLapSource === "manual" && hasManualLaps
        ? "manual"
        : hasDistanceLaps
          ? "distance"
          : hasManualLaps
            ? "manual"
            : "distance";

    var bandMap = lapBandMap(detected, distanceLapMeta.length);
    var halves = computeHalves(distanceLapMeta);

    var vi =
      computed.variability_index != null
        ? computed.variability_index
        : w.np && w.avg_power
          ? (w.np / w.avg_power).toFixed(2)
          : null;

    // ── 1 Header ──
    var srcBadges =
      (srcStrava
        ? '<span class="rd4-srcbadge rd4-srcbadge--strava">Strava</span>'
        : "") +
      (srcStryd
        ? '<span class="rd4-srcbadge rd4-srcbadge--stryd">Stryd</span>'
        : "");

    var header =
      '<section class="rd4-card rd4-header">' +
      '<div class="rd4-header-top">' +
      // Type badge + optional run-subtype tag, grouped left: [RUN] [INTERVAL].
      '<span class="rd4-typebadges">' +
      ((w.run_subtype || "").toLowerCase() === "race"
        ? '<span class="rd4-typebadge rd4-typebadge--race">RACE</span>'
        : '<span class="rd4-typebadge">RUN</span>' +
          (RD4_SUBTYPE_LABELS[(w.run_subtype || "").toLowerCase()]
            ? '<span class="rd4-typebadge rd4-subtypebadge">' +
              esc(RD4_SUBTYPE_LABELS[(w.run_subtype || "").toLowerCase()]) +
              "</span>"
            : "")) +
      "</span>" +
      '<div class="rd4-srcbadges">' +
      srcBadges +
      "</div></div>" +
      '<div class="rd4-title-wrap">' +
      '<h1 class="rd4-title" id="rd4-title">' +
      esc(w.name || "Run") +
      "</h1>" +
      (w.id ? '<button type="button" class="rd4-name-edit" id="rd4-name-edit" aria-label="Edit workout name" title="Edit name">&#9998;</button>' : "") +
      "</div>" +
      "" +
      '<div class="rd4-date">' +
      esc(fmtDateShort(w.workout_date)) +
      (startTime ? " · started " + esc(startTime) : "") +
      "</div>" +
      // Quick-tag effort feeling + session type — hosts; the Log tab mounts
      // the interactive rows after render.
      (w.id
        ? '<div class="rd4-tags">' +
          '<div class="rd4-feeling" id="rd4-feeling"></div>' +
          '<div class="rd4-runtype" id="rd4-runtype"></div>' +
          "</div>"
        : "") +
      buildHeroMetricsHtml(w, "rd4LiveDistGrad") +
      "</section>";

    // ── 2 Load & intensity ──
    var loadGrid =
      renderTssTile(tssOptions, defaultTssId) +
      statTile("Zone 2", dash(w.zone2_minutes), w.zone2_minutes != null ? "min" : "") +
      statTile(
        "Cadence",
        dash(w.avg_cadence_spm),
        w.avg_cadence_spm != null ? "spm" : "",
        { pill: w.avg_cadence_spm != null ? sourcePill("stryd") : "" },
      ) +
      statTile("Avg HR", dash(w.avg_hr), w.avg_hr != null ? "bpm" : "") +
      statTile(
        "NP",
        dash(w.np),
        w.np != null ? "W" : "",
        { pill: w.np != null ? sourcePill("stryd") : "" },
      ) +
      statTile(
        "Avg power",
        dash(w.avg_power),
        w.avg_power != null ? "W" : "",
        { pill: w.avg_power != null ? sourcePill("stryd") : "" },
      ) +
      statTile(
        "Max HR",
        dash(maxHr),
        maxHr != null ? "bpm" : "",
        { pill: maxHrFromStrava ? sourcePill("strava") : "" },
      ) +
      statTile(
        "Stride",
        dash(w.avg_stride_m),
        w.avg_stride_m != null ? "m" : "",
        { pill: w.avg_stride_m != null ? sourcePill("stryd") : "" },
      ) +
      statTile(
        "Elevation",
        dash(elevation),
        elevation != null ? "m" : "",
        { pill: elevFromStrava ? sourcePill("strava") : "" },
      );

    var tssNote = buildTssFootnote(tssOptions, defaultTssId);

    var load =
      '<section class="rd4-card"><h2 class="rd4-sec-title">Load &amp; intensity</h2>' +
      '<div class="rd4-stat-grid">' +
      loadGrid +
      "</div>" +
      tssNote +
      (vi != null
        ? '<div class="rd4-foot">Variability index <strong>' + esc(String(vi)) + "</strong></div>"
        : "") +
      "</section>";

    // ── 3 Power zones ──
    var pzBlock = "";
    var pz = (stryd && stryd.power_zones) || null;
    if (
      pz &&
      Array.isArray(pz.zones) &&
      pz.zones.length &&
      Array.isArray(pz.seconds_in_zones)
    ) {
      var totalSec = pz.seconds_in_zones.reduce(function (a, b) {
        return a + (b || 0);
      }, 0);
      var barSegs = "";
      var rows = "";
      var zoneColors = ["#86efac", "#bef264", "#fbbf24", "#fb923c", "#ef4444"];
      pz.zones.forEach(function (z, i) {
        var sec = pz.seconds_in_zones[i] || 0;
        var pct = totalSec ? Math.round((sec / totalSec) * 100) : 0;
        var mins = Math.round(sec / 60);
        var lo = z.power_low != null ? Math.round(z.power_low) : "—";
        var hi = z.power_high != null ? Math.round(z.power_high) : "—";
        barSegs +=
          '<div class="rd4-pz-seg" style="flex:' +
          (sec || 1) +
          " 1 0;background:" +
          (zoneColors[i] || "#ccc") +
          '" title="' +
          esc(z.name || "Zone") +
          '"></div>';
        rows +=
          '<div class="rd4-pz-row"><span class="rd4-pz-dot" style="background:' +
          (zoneColors[i] || "#ccc") +
          '"></span><span class="rd4-pz-name">' +
          esc(z.name || "Zone " + (i + 1)) +
          '</span><span class="rd4-pz-range">' +
          lo +
          "–" +
          hi +
          ' W</span><span class="rd4-pz-time">' +
          mins +
          'm</span><span class="rd4-pz-pct">' +
          pct +
          "%</span></div>";
      });
      pzBlock =
        '<section class="rd4-card"><h2 class="rd4-sec-title">Time in power zones ' +
        sourcePill("stryd") +
        '</h2><div class="rd4-pz-bar">' +
        barSegs +
        '</div><div class="rd4-pz-table">' +
        rows +
        "</div>" +
        (pz.ftp
          ? '<div class="rd4-foot">CP ' + Math.round(pz.ftp || pz.cp) + " W</div>"
          : "") +
        "</section>";
    }

    // ── 4 Session profile ──
    var profileBlock = "";
    if (distanceLapMeta.length) {
      var maxPow = Math.max.apply(null, distanceLapMeta.map(function (m) { return m.power || 0; }));
      var hasPhases = !!(detected.confident && detected.phases && detected.phases.length);
      var nLaps = distanceLapMeta.length;

      // Per-lap phase (1-based lap → {key,name}) from detected.phases' lap_indexes.
      var lapPhase2 = {};
      if (hasPhases) {
        detected.phases.forEach(function (ph) {
          var key = phaseKey2(ph.label, ph.band);
          (ph.lap_indexes || []).forEach(function (idx) {
            lapPhase2[idx + 1] = { key: key, name: PHASE_NAME2[key] };
          });
        });
      }

      // Per-lap band key (array position i → key).
      var keyOf = distanceLapMeta.map(function (m) {
        var ph = lapPhase2[m.index];
        return ph ? ph.key : phaseKey2(null, bandMap[m.index]);
      });

      // STEP 1 — smooth single-lap flickers between two same-band neighbours.
      for (var sm = 1; sm < nLaps - 1; sm++) {
        if (keyOf[sm] !== keyOf[sm - 1] && keyOf[sm - 1] === keyOf[sm + 1]) keyOf[sm] = "__dev:" + keyOf[sm];
      }
      var rawKey = keyOf.map(function (k) { return k.indexOf("__dev:") === 0 ? k.slice(6) : k; });
      var smoothKey = keyOf.map(function (k, idx) { return k.indexOf("__dev:") === 0 ? rawKey[idx - 1] : k; });

      function runsOf2(seq) {
        var r = [], cur = null;
        seq.forEach(function (k, idx) {
          if (!cur || cur.key !== k) { cur = { key: k, from: idx, to: idx }; r.push(cur); } else cur.to = idx;
        });
        return r;
      }
      function lapW(i) { var m = distanceLapMeta[i]; return (m && m.split && m.split.distance_km) || 0.01; }
      var paceVals = distanceLapMeta.map(function (m) { return m.paceSec; }).filter(function (x) { return x > 0; });
      var paceRange = { min: Math.min.apply(null, paceVals), max: Math.max.apply(null, paceVals) };
      function hpxOf(m) {
        // No power: height follows pace (faster = taller) so zones read over time, not a flat bar.
        var h = m.power && maxPow ? 25 + Math.round((m.power / maxPow) * 70)
          : m.paceSec && paceRange.max > paceRange.min ? 25 + Math.round(((paceRange.max - m.paceSec) / (paceRange.max - paceRange.min)) * 70) : 20;
        return Math.max(5, Math.round((h / 100) * 116));  // track is 120px (see .rd4-prof2-bars)
      }

      // STEP 2 — regime detection.
      var counts = {};
      rawKey.forEach(function (k) { counts[k] = (counts[k] || 0) + 1; });
      var domKey = null, domN = 0;
      Object.keys(counts).forEach(function (k) { if (counts[k] > domN) { domN = counts[k]; domKey = k; } });
      var domShare = nLaps ? domN / nLaps : 0;
      var devRuns = runsOf2(rawKey).filter(function (r) { return r.key !== domKey; });
      var shortDev = devRuns.filter(function (r) { return r.to - r.from + 1 <= 2; });
      // A low-intensity warm-up/cool-down bookend signals a deliberately
      // structured arc (warm-up → work → cool-down) → keep the bracket view.
      // Without one, a single dominant band is a *sustained* effort (a tempo
      // race, a steady block) → the headline reads better than many brackets.
      var LOW_BOOKEND = { warmup: 1, cooldown: 1, recovery: 1, easy: 1 };
      var lowBookend = !!(LOW_BOOKEND[smoothKey[0]] || LOW_BOOKEND[smoothKey[nLaps - 1]]);
      var variable = hasPhases && (
        detected.reps_detected != null ||
        domShare >= 0.65 ||
        (domShare >= 0.5 && !lowBookend) ||
        (shortDev.length >= 2 && domShare >= 0.45)
      );

      var head = '<section class="rd4-card"><h2 class="rd4-sec-title">Effort</h2>';

      if (!variable) {
        // ── STRUCTURED: lap bars only (phase brackets removed — crowded on mobile) ──
        var sBars = distanceLapMeta.map(function (m, i) {
          var k = smoothKey[i];
          var col = m.anomaly ? "#94a3b8" : PHASE_COLOR2[k] || bandColor(bandMap[m.index] || "steady");
          var z2 = m.zone2 ? " rd4-prof2-bar--z2" : "", brk = m.anomaly ? " rd4-prof2-bar--break" : "";
          return '<div class="rd4-cell2" style="flex:' + lapW(i) + ' 0 0">' +
            '<div class="rd4-prof2-bar' + z2 + brk + '" style="height:' + hpxOf(m) + "px;background:" + col + '"></div></div>';
        }).join("");
        profileBlock = head +
          '<div class="rd4-prof2-chart"><div class="rd4-grid2">' + gridSpans2(4) + "</div>" +
          '<div class="rd4-row2 rd4-prof2-bars">' + sBars + "</div></div>" +
          "</section>";
      } else {
        // ── VARIABLE / RACE: dominant headline + deviation chips ──
        var devDir = {};
        devRuns.forEach(function (r) {
          var dir = keyRank2(r.key) > keyRank2(domKey) ? "up" : "down";
          for (var i = r.from; i <= r.to; i++) devDir[i] = dir;
        });
        var vBars = distanceLapMeta.map(function (m, i) {
          var k = rawKey[i];
          var col = m.anomaly ? "#94a3b8" : PHASE_COLOR2[k] || bandColor(bandMap[m.index] || "steady");
          var mark = devDir[i] ? '<i class="rd4-dev-mark" style="color:' + col + '">' + (devDir[i] === "up" ? "▲" : "▼") + "</i>" : "";
          return '<div class="rd4-cell2" style="flex:' + lapW(i) + ' 0 0">' + mark +
            '<div class="rd4-prof2-bar" style="height:' + hpxOf(m) + "px;background:" + col + '"></div></div>';
        }).join("");

        var domIdx = [];
        for (var d2 = 0; d2 < nLaps; d2++) if (rawKey[d2] === domKey) domIdx.push(d2);
        var domPow = avg2(domIdx.map(function (i) { return distanceLapMeta[i].power; }));
        var hlNum = "";
        if (domPow != null) hlNum = '<div class="rd4-hl-num">' + Math.round(domPow) + '<span>W avg</span></div>';
        else {
          var domPace = avg2(domIdx.map(function (i) { return distanceLapMeta[i].paceSec; }));
          if (domPace != null) hlNum = '<div class="rd4-hl-num">' + fmtPaceSec2(domPace) + '<span>/km avg</span></div>';
        }
        var headline = '<div class="rd4-headline"><span class="rd4-hl-sw" style="background:' + (PHASE_COLOR2[domKey] || "#22c55e") + '"></span>' +
          '<div class="rd4-hl-t"><div class="rd4-hl-title">Sustained ' + esc(PHASE_NAME2[domKey] || domKey) + "</div>" +
          '<div class="rd4-hl-sub">' + domN + " of " + nLaps + " laps</div></div>" + hlNum + "</div>";

        var grp2 = {};
        devRuns.forEach(function (r) {
          var dir = keyRank2(r.key) > keyRank2(domKey) ? "up" : "down", gk = r.key + "|" + dir;
          if (!grp2[gk]) grp2[gk] = { key: r.key, dir: dir, runs: [], laps: [] };
          grp2[gk].runs.push(r);
          for (var i = r.from; i <= r.to; i++) grp2[gk].laps.push(i);
        });
        var chips = Object.keys(grp2).sort(function (a, b) { return (grp2[b].dir === "up") - (grp2[a].dir === "up"); }).map(function (gk) {
          var g = grp2[gk];
          var ranges = g.runs.map(function (r) { return lapRange2(r.from + 1, r.to + 1); }).join(", ");
          var gp = avg2(g.laps.map(function (i) { return distanceLapMeta[i].power; }));
          var pw = gp != null ? Math.round(gp) + " W · " : "";
          return '<span class="rd4-chip rd4-chip-' + g.dir + '"><span class="rd4-chip-ar">' + (g.dir === "up" ? "↑" : "↓") + "</span> " +
            esc(PHASE_NAME2[g.key] || g.key) + " ×" + g.runs.length + " · " + pw + "lap " + ranges + "</span>";
        }).join("");

        profileBlock = head +
          '<div class="rd4-prof2-chart"><div class="rd4-grid2">' + gridSpans2(4) + "</div>" +
          '<div class="rd4-row2 rd4-prof2-bars">' + vBars + "</div></div>" +
          headline + (chips ? '<div class="rd4-dev-chips">' + chips + "</div>" : "") + "</section>";
      }
    }

    // ── 5 Laps ──
    var lapsBlock = "";
    var activeLapMeta =
      defaultLapMode === "manual" && hasManualLaps
        ? manualLapMeta
        : hasDistanceLaps
          ? distanceLapMeta
          : manualLapMeta;
    if (activeLapMeta.length) {
      var lapTitle =
        hasDistanceLaps && hasManualLaps
          ? "Laps"
          : hasManualLaps
            ? "Laps · manual (" + manualLapMeta.length + ")"
            : "Laps · 1 km splits (" + distanceLapMeta.length + ")";
      var lapModeToggle =
        hasDistanceLaps && hasManualLaps
          ? '<div class="rd4-lapmode-toggle" id="rd4-lapmode-toggle">' +
            '<button type="button" class="rd4-lm-btn' +
            (defaultLapMode === "distance" ? " rd4-lm-btn--on" : "") +
            '" data-lap-mode="distance">1 km</button>' +
            '<button type="button" class="rd4-lm-btn' +
            (defaultLapMode === "manual" ? " rd4-lm-btn--on" : "") +
            '" data-lap-mode="manual">Manual</button>' +
            "</div>"
          : "";
      var showDetailCols = typeof localStorage !== "undefined" && localStorage.getItem("rd4_lap_detail_cols") === "1";
      var lapsCardClass = "rd4-card rd4-laps-card" + (showDetailCols ? "" : " rd4-hide-detail-cols");
      var colToggleHtml = '<div class="rd4-lapmode-toggle" id="rd4-col-toggle">' +
        '<button type="button" class="rd4-lm-btn' + (showDetailCols ? " rd4-lm-btn--on" : "") + '" id="rd4-col-toggle-btn">Cad · Len</button>' +
        "</div>";

      lapsBlock =
        '<section class="' + lapsCardClass + '"><div class="rd4-laps-head">' +
        '<h2 class="rd4-sec-title" id="rd4-laps-title">' +
        esc(lapTitle) +
        "</h2>" +
        '<div class="rd4-laps-controls">' +
        lapModeToggle +
        // Toggle switches only the BAR metric; HR is always drawn as the line.
        '<div class="rd4-metric-toggle" id="rd4-metric-toggle">' +
        '<button type="button" class="rd4-mt-btn rd4-mt-btn--on" data-metric="pace">Pace</button>' +
        '<button type="button" class="rd4-mt-btn" data-metric="power">Power</button>' +
        "</div>" +
        colToggleHtml +
        "</div></div>" +
        '<div class="rd4-chart2"><div class="rd4-grid2" id="rd4-lap-grid"></div>' +
        '<div class="rd4-row2 rd4-chart2-bars" id="rd4-lap-chart"></div>' +
        '<svg class="rd4-hr-svg" id="rd4-lap-hr" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"></svg>' +
        '<div class="rd4-lap-tip" id="rd4-lap-tip" hidden></div></div>' +
        '<div class="rd4-row2 rd4-axis2" id="rd4-lap-axis"></div>' +
        '<div class="rd4-chart2-legend" id="rd4-lap-legend"></div>' +
        '<div class="rv-z2-note rd4-z2-note"><span class="rd4-z2-swatch"></span> Zone 2 laps (HR ' +
        z2min +
        "–" +
        z2max +
        ") · grey = break / anomaly</div>" +
        '<div class="rd4-lap-scroll"><table class="rd4-lap-table"><thead><tr>' +
        renderLapTableHead(defaultLapMode === "manual") +
        '</tr></thead><tbody id="rd4-lap-tbody">' +
        renderLapTableRows(activeLapMeta, {
          withDuration: defaultLapMode === "manual",
        }) +
        "</tbody></table></div></section>";
    }

    // ── 5b Interval set ──
    var intervalsBlock = "";
    var intervalLapMeta =
      profileLapSource === "manual" && manualLapMeta.length
        ? manualLapMeta
        : hasManualLaps &&
            manualLapMeta.some(function (m) { return m.role === "work"; })
          ? manualLapMeta
          : activeLapMeta;
    var intervalWorkLaps = manualWorkLapsForInterval(manualLapMeta);
    var intervalHasRoles = intervalWorkLaps.some(function (m) {
      return m.role === "work";
    });
    // No auto-km fallback: aid-station walk km on a marathon look like
    // interval rests to extractIntervalSet. Show the card only for real
    // lap presses (2+ work laps) or a confident backend work-role profile.
    if (
      (!intervalWorkLaps || !intervalWorkLaps.length) &&
      intervalLapMeta.length &&
      detected &&
      detected.confident
    ) {
      intervalHasRoles = intervalLapMeta.some(function (m) {
        return m.role === "work";
      });
      if (intervalHasRoles) {
        intervalWorkLaps = intervalLapMeta.filter(function (m) {
          return m.role === "work";
        });
      }
    }
    if (intervalWorkLaps && intervalWorkLaps.length) {
      var repsPerSet = detected && detected.confident ? detected.reps_per_set : null;
      intervalsBlock = renderIntervalBlock(
        intervalWorkLaps,
        intervalHasRoles ? repsPerSet : null,
      );
    }

    // ── 6 Aerobic decoupling ──
    var decBlock = "";
    if (halves && halves.decPct > 0) {
      decBlock =
        '<section class="rd4-card rd4-dec"><h2 class="rd4-sec-title">Aerobic decoupling · power vs HR</h2>' +
        '<div class="rd4-dec-head"><span class="rd4-dec-pct">-' +
        halves.decPct +
        '%</span><p class="rd4-dec-copy">Efficiency dropped in the second half (HR ~' +
        halves.hr1 +
        " → " +
        halves.hr2 +
        " bpm, power " +
        halves.p1 +
        " → " +
        halves.p2 +
        " W).</p></div>" +
        '<div class="rd4-dec-tiles">' +
        '<div class="rd4-dec-tile"><div class="rd4-dec-val">' +
        halves.eff1.toFixed(2) +
        ' W/bpm</div><div class="rd4-dec-lbl">First half</div></div>' +
        '<div class="rd4-dec-tile"><div class="rd4-dec-val">' +
        halves.eff2.toFixed(2) +
        ' W/bpm</div><div class="rd4-dec-lbl">Second half</div></div>' +
        "</div></section>";
    }

    // ── 7 Efficiency snapshot ──
    var effIdx =
      w.avg_power && w.avg_hr ? (w.avg_power / w.avg_hr).toFixed(2) : null;
    var strideCad =
      w.avg_stride_m && w.avg_cadence_spm
        ? ((w.avg_stride_m * w.avg_cadence_spm) / 60).toFixed(2)
        : null;
    var effSnap =
      '<section class="rd4-card"><h2 class="rd4-sec-title">Efficiency snapshot</h2>' +
      '<div class="rd4-eff-grid">' +
      statTile("Power ÷ HR", dash(effIdx), effIdx ? "W/bpm" : "") +
      statTile(
        "Stride × cadence",
        dash(strideCad),
        strideCad ? "m/s" : "",
      ) +
      statTile("Variability index", dash(vi), "") +
      "</div>";
    var vo = stryd && stryd.vertical_oscillation_cm;
    var gct = stryd && stryd.ground_contact_time_ms;
    var lss = stryd && stryd.leg_spring_stiffness;
    var formHidden =
      srcStryd &&
      (!vo || vo === 0) &&
      (!gct || gct === 0) &&
      (!lss || lss === 0);
    if (formHidden) {
      effSnap +=
        '<p class="rd4-muted">Form dynamics (vertical oscillation, ground contact, leg-spring) came through as 0 from Stryd on this activity — hidden until populated.</p>';
    }
    effSnap += "</section>";

    // ── 7b Session signal ──
    var signalBlock = win.FitnessSignalTable ? win.FitnessSignalTable.render(w) : "";

    // ── 8 Route ──
    var routeBlock = "";
    var poly =
      unified.gps_polyline ||
      (strava && strava.map_polyline) ||
      null;
    if (poly) {
      var coords = decodePolyline(poly);
      var pathD = polylineToSvgPath(coords, 320, 140, 12);
      routeBlock =
        '<section class="rd4-card"><h2 class="rd4-sec-title">Route</h2>' +
        '<div class="rd4-map"><svg viewBox="0 0 320 140" class="rd4-map-svg" role="img" aria-label="Run route">' +
        '<path d="' +
        pathD +
        '" fill="none" stroke="#1e3a8a" stroke-width="2.5" stroke-linecap="round"/>' +
        "</svg>" +
        '<span class="rd4-map-badge">from Strava polyline</span></div>' +
        '<p class="rd4-muted">Elevation profile requires GPS stream (not stored).</p></section>';
    } else {
      routeBlock =
        '<section class="rd4-card"><h2 class="rd4-sec-title">Route</h2>' +
        '<div class="rd4-map-placeholder">No GPS polyline for this activity.</div></section>';
    }

    // ── 9 Source & sync ──
    var syncParts = [];
    if (syncMeta.stravaLatest && syncMeta.stravaLatest.synced_at) {
      var stravaSyncAt = fmtSyncAt(syncMeta.stravaLatest.synced_at);
      syncParts.push("Strava " + (stravaSyncAt || syncMeta.stravaLatest.synced_at));
    }
    if (syncMeta.strydLatest && syncMeta.strydLatest.synced_at) {
      var strydLatestAt = fmtSyncAt(syncMeta.strydLatest.synced_at);
      syncParts.push("Stryd " + (strydLatestAt || syncMeta.strydLatest.synced_at));
    }

    var strydMissing = srcStrava && !srcStryd;
    var strydSyncAt = fmtSyncAt(
      (syncMeta.strydLatest && syncMeta.strydLatest.synced_at) || ""
    );
    // #2122: shared Stryd sync_state / status_reason (same as pill, gear, Training).
    var strydState = syncMeta.strydSyncState || "";
    var strydNeedsSignin = strydState === "needs_signin";
    var strydReason = strydNeedsSignin
      ? "Sign in again"
      : strydState === "failed"
        ? syncMeta.strydStatusReason || "Sync failed"
        : "";
    var missingNote = strydMissing
      ? '<p class="rd4-src-missing">No Stryd data on this session' +
        (strydReason ? " · Stryd: " + esc(strydReason) : "") +
        (strydSyncAt ? " · last Stryd sync " + esc(strydSyncAt) : "") +
        '. <a href="/v2/settings#integrations">Sync from Settings → Integrations</a></p>'
      : "";
    var srcBlock =
      '<section class="rd4-card rd4-src"><h2 class="rd4-sec-title">Source &amp; sync</h2>' +
      '<div class="rd4-src-row">' +
      (w.strava_activity_url
        ? '<a class="rd4-srcbtn rd4-srcbtn--strava" href="' +
          esc(w.strava_activity_url) +
          '" target="_blank" rel="noopener">View on Strava</a>'
        : "") +
      (srcStryd
        ? ""
        : strydMissing
          ? '<a class="rd4-srcbtn rd4-srcbtn--missing" href="/v2/settings#integrations">' +
            (strydNeedsSignin ? "Sign in again" : "No Stryd on this session") +
            "</a>"
          : "") +
      "</div>" +
      missingNote +
      (syncParts.length ? '<p class="rd4-muted">Last sync ' + syncParts.join(", ") + "</p>" : "") +
      "</section>";

    // #2387 answer-first drawer: laps first, everything else closed. The backend
    // (full.run_drawer) decides which cards exist; this only draws them.
    var answerFirst = !!syncMeta.answerFirst && full.run_drawer;
    if (answerFirst) {
      var rdw = full.run_drawer, shw = rdw.show || {};
      var det = "";
      if (shw.power_zones) det += pzBlock;
      if (shw.efficiency) det += effSnap;
      if (shw.decoupling && rdw.decoupling) {
        var dc = rdw.decoupling;
        det += '<section class="rd4-card rd4-dec' + (dc.neutral ? " rd4-dec--neutral" : "") + '"><h2 class="rd4-sec-title">Efficiency and drift</h2>' +
          '<div class="rd4-dec-head"><span class="rd4-dec-pct">' + esc(String(dc.pct)) + '%</span><p class="rd4-dec-copy">' + esc(dc.sentence) + "</p></div>" +
          (halves
            ? '<div class="rd4-dec-tiles"><div class="rd4-dec-tile"><div class="rd4-dec-val">' + halves.eff1.toFixed(2) + ' W/bpm</div><div class="rd4-dec-lbl">First half</div></div>' +
              '<div class="rd4-dec-tile"><div class="rd4-dec-val">' + halves.eff2.toFixed(2) + ' W/bpm</div><div class="rd4-dec-lbl">Second half</div></div></div>'
            : "") +
          "</section>";
      }
      if (shw.signal && win.FitnessSignalTable) det += win.FitnessSignalTable.render(w, { kind: "run", movedOnly: true });
      if (shw.route) det += routeBlock;
      if (syncMeta.planSectionsHtml) det += syncMeta.planSectionsHtml;
      if (syncMeta.notesHtml) det += syncMeta.notesHtml;
      if (shw.source_sync) {
        det += '<section class="rd4-card rd4-src"><h2 class="rd4-sec-title">Source &amp; sync</h2>' +
          '<div class="rd4-src-row">' +
          (w.strava_activity_url ? '<a class="rd4-srcbtn rd4-srcbtn--strava" href="' + esc(w.strava_activity_url) + '" target="_blank" rel="noopener">View on Strava</a>' : "") +
          (strydMissing ? '<a class="rd4-srcbtn rd4-srcbtn--missing" href="/v2/settings#integrations">' + (strydNeedsSignin ? "Sign in again" : "No Stryd on this session") + "</a>" : "") +
          "</div>" + missingNote +
          (syncParts.length ? '<p class="rd4-muted">Last sync ' + esc(syncParts.join(", ")) + "</p>" : "") +
          "</section>";
      }
      var detSummary = [];
      if (shw.power_zones) detSummary.push("Power zones");
      if (shw.efficiency || shw.decoupling) detSummary.push("Efficiency");
      if (shw.signal) detSummary.push("Fitness signal");
      if (shw.source_sync) detSummary.push("Source and sync");
      return {
        html:
          '<div class="rd4-stack">' +
          (shw.laps ? lapsBlock : "") +
          (shw.interval_set ? intervalsBlock : "") +
          (det ? '<details class="sd-acc sd-more-detail" id="sd-more-detail"><summary><span>More detail <span class="sd-sp">' + esc(detSummary.join(" · ")) + '</span></span><span class="sd-sp">▾</span></summary>' +
          '<div class="sd-acc-in">' + det + "</div></details>" : "") +
          "</div>",
        lapSets: { distance: distanceLapMeta, manual: manualLapMeta },
        hasDistanceLaps: hasDistanceLaps,
        hasManualLaps: hasManualLaps,
        lapSource: profileLapSource,
        defaultLapMode: defaultLapMode,
        tssOptions: tssOptions,
        defaultTssId: defaultTssId,
        workout: w,
      };
    }

    return {
      html:
        '<div class="rd4-stack">' +
        (syncMeta.skipHeader ? "" : header) +
        (syncMeta.skipSignal ? "" : signalBlock) +
        load +
        pzBlock +
        profileBlock +
        lapsBlock +
        intervalsBlock +
        decBlock +
        effSnap +
        routeBlock +
        srcBlock +
        "</div>",
      lapSets: {
        distance: distanceLapMeta,
        manual: manualLapMeta,
      },
      hasDistanceLaps: hasDistanceLaps,
      hasManualLaps: hasManualLaps,
      lapSource: profileLapSource,
      defaultLapMode: defaultLapMode,
      tssOptions: tssOptions,
      defaultTssId: defaultTssId,
      workout: w,
    };
  }

  function wireInteractions(container, rendered) {
    if (!container) return;
    var w = rendered.workout;
    var lapSets = rendered.lapSets || { distance: [], manual: [] };
    var lapMode =
      rendered.defaultLapMode ||
      (rendered.hasDistanceLaps
        ? "distance"
        : rendered.hasManualLaps
          ? "manual"
          : "distance");
    var metric = "pace";
    var tssSource = rendered.defaultTssId;
    var tssOptions = rendered.tssOptions || [];

    function currentLaps() {
      return lapMode === "manual" ? lapSets.manual : lapSets.distance;
    }

    function refreshLapsUi() {
      var laps = currentLaps();
      var withDur = lapMode === "manual";
      var headRow = container.querySelector(".rd4-lap-table thead tr");
      if (headRow) headRow.innerHTML = renderLapTableHead(withDur);
      var tbody = container.querySelector("#rd4-lap-tbody");
      if (tbody) tbody.innerHTML = renderLapTableRows(laps, { withDuration: withDur });
      var title = container.querySelector("#rd4-laps-title");
      if (title) {
        if (lapMode === "manual") {
          title.textContent =
            "Laps · manual (" + lapSets.manual.length + ")";
        } else {
          title.textContent =
            "Laps · 1 km splits (" + lapSets.distance.length + ")";
        }
      }
      drawChart(metric);
    }

    function refreshTssUi() {
      var tile = container.querySelector("#rd4-tss-tile");
      if (!tile || !tssOptions.length) return;
      var active = tssOptionById(tssOptions, tssSource);
      if (!active) return;
      var lblEl = tile.querySelector(".rd4-stat-lbl");
      var valEl = container.querySelector("#rd4-tss-val");
      var lbl =
        active.isEffort
          ? "Relative effort · " + active.id
          : active.id === "computed"
            ? "TSS · " + tssSub(active.sublabel)
            : "TSS · " + active.id;
      if (lblEl) {
        lblEl.innerHTML =
          esc(lbl) + ' <span class="rd4-tss-chev" aria-hidden="true">▾</span>';
      }
      if (valEl) valEl.textContent = String(active.value);
      var note = container.querySelector(".rd4-tss-note");
      var noteHtml = buildTssFootnote(tssOptions, tssSource);
      if (noteHtml) {
        if (note) note.outerHTML = noteHtml;
        else {
          var grid = container.querySelector(".rd4-stat-grid");
          if (grid && grid.parentNode) {
            grid.insertAdjacentHTML("afterend", noteHtml);
          }
        }
      } else if (note) {
        note.remove();
      }
      tile.querySelectorAll(".rd4-tss-opt").forEach(function (btn) {
        btn.classList.toggle(
          "rd4-tss-opt--on",
          btn.getAttribute("data-tss-source") === tssSource,
        );
      });
    }

    function _copyText(text) {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        return navigator.clipboard.writeText(text).catch(function () {
          _copyTextFallback(text);
        });
      }
      _copyTextFallback(text);
      return Promise.resolve();
    }

    function _copyTextFallback(text) {
      try {
        var ta = document.createElement("textarea");
        ta.value = text;
        ta.setAttribute("readonly", "");
        ta.style.cssText = "position:absolute;left:-9999px;top:0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      } catch (_e) { /* no-op */ }
    }

    var cp = container.querySelector("#rd4-idcopy");
    if (cp && w.id) {
      cp.addEventListener("click", function () {
        _copyText(w.id).then(function () {
          cp.classList.add("rd4-idcopy--done");
          cp.setAttribute("title", "Copied!");
          cp.innerHTML = "✓";
          setTimeout(function () {
            cp.classList.remove("rd4-idcopy--done");
            cp.setAttribute("title", "Copy workout ID");
            cp.innerHTML = "&#x2398;";
          }, 1400);
        });
      });
    }

    // Inline workout name editing
    var nameEditBtn = container.querySelector("#rd4-name-edit");
    var titleEl = container.querySelector("#rd4-title");
    if (nameEditBtn && titleEl && w.id) {
      nameEditBtn.addEventListener("click", function () {
        var orig = titleEl.textContent;
        var inp = document.createElement("input");
        inp.type = "text";
        inp.className = "rd4-title-inp";
        inp.value = orig;
        inp.maxLength = 200;
        titleEl.style.display = "none";
        nameEditBtn.style.display = "none";
        titleEl.parentNode.insertBefore(inp, titleEl.nextSibling);
        inp.focus();
        inp.select();
        var done = false;
        function commit() {
          if (done) return;
          done = true;
          var val = inp.value.trim();
          if (!val || val === orig) { restore(orig); return; }
          fetch("/api/workouts/" + w.id, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
            body: JSON.stringify({ name: val }),
          })
            .then(function (r) {
              if (!r.ok) throw new Error("save failed");
              return r.json();
            })
            .then(function (updated) {
              var saved =
                (updated && updated.name) ||
                val;
              w.name = saved;
              restore(saved);
              if (win.TrainingLog && win.TrainingLog.patchWorkoutFromDetail) {
                win.TrainingLog.patchWorkoutFromDetail(updated || { id: w.id, name: saved });
              } else {
                var listRow = document.querySelector(
                  '.entry-row[data-workout-id="' + w.id + '"]',
                );
                if (listRow) {
                  var listTitle = listRow.querySelector(".ntitle");
                  if (listTitle) listTitle.textContent = saved;
                  listRow.dataset.workoutTitle = String(saved).toLowerCase();
                }
              }
              try { win.dispatchEvent(new CustomEvent("v2:log-refresh")); } catch (e) {}
            })
            .catch(function () {
            restore(orig);
          });
        }
        function restore(displayName) {
          if (inp.parentNode) inp.parentNode.removeChild(inp);
          titleEl.textContent = displayName;
          titleEl.style.display = "";
          nameEditBtn.style.display = "";
        }
        inp.addEventListener("keydown", function (e) {
          if (e.key === "Enter") { e.preventDefault(); commit(); }
          if (e.key === "Escape") { done = true; restore(orig); }
        });
        inp.addEventListener("blur", function () { setTimeout(commit, 120); });
      });
    }

    // One chart: bars for the chosen metric (pace|power) on their own scale +
    // HR as a line on its own independent scale. Dotted gridlines, lap axis,
    // and a legend giving each series' real range.
    function drawChart(m) {
      var chart = container.querySelector("#rd4-lap-chart");
      if (!chart) return;
      var barMetric = m === "power" ? "power" : "pace";
      var barColor = barMetric === "power" ? "#8b5cf6" : "#2563eb";
      var laps = currentLaps();

      var vals = laps.map(function (lap) {
        return barMetric === "power" ? lap.power : (lap.paceSec || null);
      });
      var nums = vals.filter(function (v) { return v != null && v > 0; });
      var mn = nums.length ? Math.min.apply(null, nums) : 0;
      var mx = nums.length ? Math.max.apply(null, nums) : 1;
      var rng = mx - mn || 1;

      // Multiple true sets? Governs the bar set-label wording.
      var chMaxSet = 0;
      laps.forEach(function (lap) { if (lap.set && lap.set > chMaxSet) chMaxSet = lap.set; });
      var chMultiSet = chMaxSet > 1;

      // (Set numbering lives on the table's "Set N" badges; the chart keeps
      // per-bar rep numbers + paired work/recovery tinting only — no under-axis
      // set chip, which overlapped the lap-number axis.)

      // Pixel heights against the chart's measured height — no CSS %-resolution.
      var CH = chart.clientHeight || 130;
      var barDurWeights = lapDurationFlexWeights(
        laps.map(function (lap) { return lapDurationSecondsFromMeta(lap); }),
      );

      chart.innerHTML = laps
        .map(function (lap, i) {
          var v = vals[i];
          var flexW = barDurWeights[i] != null ? barDurWeights[i] : 1;
          var cls = "rd4-cbar2";
          if (lap.zone2) cls += " rd4-cbar2--z2";
          if (lap.anomaly) cls += " rd4-cbar2--break";
          // Interval-pair styling: alternate tint per work rep so the reps stay
          // visually countable. Rep numbers are NOT drawn on the chart (they
          // clutter it and overlap the axis) — the table's "Set N" badges own
          // the numbering.
          var cellCls = "rd4-cell2";
          var repLbl = "";
          if (lap.role === "work") {
            cls += " rd4-cbar2--work";
            cellCls += " rd4-cell2--work" + (lap.rep && lap.rep % 2 === 0 ? " rd4-cell2--work-alt" : "");
          } else if (lap.role === "recovery") {
            cls += " rd4-cbar2--rest";
            cellCls += " rd4-cell2--rest";
          }
          if (v == null) {
            return '<div class="' + cellCls + '" data-i="' + i + '" style="flex:' + flexW + ' 0 0">' + repLbl + '<div class="' + cls + '" style="height:' + Math.round(0.05 * CH) + 'px;background:#e2e8f0"></div></div>';
          }
          // Pace: faster (smaller sec/km) = taller → invert. Power: more = taller.
          var norm = barMetric === "pace" ? 1 - (v - mn) / rng : (v - mn) / rng;
          var hpx = Math.max(4, Math.round((10 + norm * 86) / 100 * CH));
          return '<div class="' + cellCls + '" data-i="' + i + '" style="flex:' + flexW + ' 0 0">' + repLbl + '<div class="' + cls + '" style="height:' + hpx + "px;background:" + barColor + '"></div></div>';
        })
        .join("");

      // Hover: frame the bar under the cursor and show its lap values in a tip.
      var tip = container.querySelector("#rd4-lap-tip");
      var chart2 = chart.parentNode;
      function hideTip() {
        if (tip) tip.hidden = true;
        var hv = chart.querySelector(".rd4-cell2--hover");
        if (hv) hv.classList.remove("rd4-cell2--hover");
      }
      chart.onmousemove = function (e) {
        var cell = e.target.closest(".rd4-cell2");
        if (!cell || !tip) { hideTip(); return; }
        var li = +cell.getAttribute("data-i");
        var lap = laps[li];
        if (!lap) { hideTip(); return; }
        var paceTxt = lap.paceSec ? fmtPaceSec2(lap.paceSec) + "/km" : "—";
        var pwrTxt = lap.power != null ? lap.power + " W" : "—";
        var hrTxt = lap.split && lap.split.avg_hr != null ? lap.split.avg_hr + " bpm" : "—";
        tip.innerHTML =
          '<span class="rd4-lap-tip-h">Lap ' + lap.index + "</span>" +
          "<span>" + paceTxt + "</span><span>" + pwrTxt + "</span><span>" + hrTxt + "</span>";
        tip.hidden = false;
        var r2 = chart2.getBoundingClientRect();
        var x = e.clientX - r2.left;
        tip.style.left = Math.max(4, Math.min(x, r2.width - tip.offsetWidth - 4)) + "px";
        var cur = chart.querySelector(".rd4-cell2--hover");
        if (cur && cur !== cell) cur.classList.remove("rd4-cell2--hover");
        cell.classList.add("rd4-cell2--hover");
      };
      chart.onmouseleave = hideTip;

      // Labeled value gridlines: exactly 5 ticks from min→max (hard cap), placed
      // with the same normalization as the bars so lines and bar-tops share one
      // scale. Labels are rounded (nearest 5s / 5W) and de-duped.
      var gridEl = container.querySelector("#rd4-lap-grid");
      if (gridEl) {
        if (!nums.length) {
          gridEl.innerHTML = gridSpans2(4);
        } else {
          var GLINES = 5;
          var gridHtml = "";
          var seenLbl = {};
          for (var gi = 0; gi < GLINES; gi++) {
            var frac = gi / (GLINES - 1);            // 0 (=min value) … 1 (=max value)
            var tv = mn + frac * rng;
            var gnorm = barMetric === "pace" ? 1 - (tv - mn) / rng : (tv - mn) / rng;
            var top = 100 - (10 + gnorm * 86);
            var rounded = Math.round(tv / 5) * 5;    // nearest 5s (pace) / 5W (power)
            var glbl = barMetric === "power" ? rounded : fmtPaceSec2(rounded);
            if (seenLbl[glbl]) continue;             // drop duplicate labels when range is tiny
            seenLbl[glbl] = 1;
            gridHtml += '<div class="rd4-gl" style="top:' + top.toFixed(1) + '%"><span class="rd4-gl-lbl">' + glbl + "</span></div>";
          }
          gridEl.innerHTML = gridHtml;
        }
      }
      var axisEl = container.querySelector("#rd4-lap-axis");
      if (axisEl) {
        axisEl.innerHTML = laps.map(function (lap, i) {
          var flexW = barDurWeights[i] != null ? barDurWeights[i] : 1;
          return '<div class="rd4-cell2" style="flex:' + flexW + ' 0 0">' + lap.index + "</div>";
        }).join("");
      }

      // HR line — independent scale; missing laps omit a point (no fabrication)
      // but still occupy their bar width so later dots stay on the matching km.
      var hrs = laps.map(function (lap) { return lap.split && lap.split.avg_hr; });
      var hValid = hrs.filter(function (v) { return v != null && v > 0; });
      var hmin = hValid.length ? Math.min.apply(null, hValid) : 0;
      var hmax = hValid.length ? Math.max.apply(null, hValid) : 0;
      var svg = container.querySelector("#rd4-lap-hr");
      if (svg) svg.innerHTML = hrOverlayInner(hrs, barDurWeights);

      // legend with real ranges
      var legendEl = container.querySelector("#rd4-lap-legend");
      if (legendEl) {
        var barLabel = barMetric === "power"
          ? "Power (" + (nums.length ? mn + "–" + mx : "—") + " W)"
          : "Pace (" + (nums.length ? fmtPaceSec2(mn) + "–" + fmtPaceSec2(mx) : "—") + "/km)";
        var hrLabel = "HR (" + (hValid.length ? hmin + "–" + hmax : "—") + " bpm)";
        legendEl.innerHTML =
          '<span><i class="rd4-swatch2" style="background:' + barColor + '"></i>' + barLabel + "</span>" +
          '<span><i class="rd4-hr-key2"></i>' + hrLabel + "</span>";
      }
    }

    refreshLapsUi();

    var lapModeToggle = container.querySelector("#rd4-lapmode-toggle");
    if (lapModeToggle) {
      lapModeToggle.addEventListener("click", function (e) {
        var btn = e.target.closest(".rd4-lm-btn");
        if (!btn) return;
        lapMode = btn.getAttribute("data-lap-mode");
        lapModeToggle.querySelectorAll(".rd4-lm-btn").forEach(function (b) {
          b.classList.toggle("rd4-lm-btn--on", b === btn);
        });
        refreshLapsUi();
      });
    }

    if (win.FitnessSignalTable) win.FitnessSignalTable.wire(container);

    var toggle = container.querySelector("#rd4-metric-toggle");
    if (toggle) {
      toggle.addEventListener("click", function (e) {
        var btn = e.target.closest(".rd4-mt-btn");
        if (!btn) return;
        metric = btn.getAttribute("data-metric");
        toggle.querySelectorAll(".rd4-mt-btn").forEach(function (b) {
          b.classList.remove("rd4-mt-btn--on");
        });
        btn.classList.add("rd4-mt-btn--on");
        drawChart(metric);
      });
    }

    var colToggleBtn = container.querySelector("#rd4-col-toggle-btn");
    var lapsCardEl = container.querySelector(".rd4-laps-card");
    if (colToggleBtn && lapsCardEl) {
      colToggleBtn.addEventListener("click", function () {
        var hiding = lapsCardEl.classList.toggle("rd4-hide-detail-cols");
        colToggleBtn.classList.toggle("rd4-lm-btn--on", !hiding);
        try { localStorage.setItem("rd4_lap_detail_cols", hiding ? "0" : "1"); } catch (e) {}
      });
    }

    var tssTile = container.querySelector("#rd4-tss-tile");
    var tssMenu = container.querySelector("#rd4-tss-menu");
    if (tssTile && tssMenu) {
      tssTile.addEventListener("click", function (e) {
        if (e.target.closest(".rd4-tss-opt")) return;
        var open = !tssMenu.hidden;
        tssMenu.hidden = open;
        tssTile.classList.toggle("rd4-stat--tss-open", !open);
      });
      tssMenu.addEventListener("click", function (e) {
        var btn = e.target.closest(".rd4-tss-opt");
        if (!btn) return;
        tssSource = btn.getAttribute("data-tss-source");
        tssMenu.hidden = true;
        tssTile.classList.remove("rd4-stat--tss-open");
        refreshTssUi();
      });
      document.addEventListener("click", function (e) {
        if (!tssTile.contains(e.target)) {
          tssMenu.hidden = true;
          tssTile.classList.remove("rd4-stat--tss-open");
        }
      });
    }
  }

  // ── Share-card export (landscape screenshot) ─────────────────────────────
  // Purpose-built DOM for the camera button — not a clone of the live panel.
  // Left: title + 3 heroes + metric grid. Right: painted lap chart + truncated table.

  var SHARE_FEELINGS = [
    { key: "hard", icon: "😩" },
    { key: "ok", icon: "😐" },
    { key: "easy", icon: "😊" },
  ];

  function shareHeroTile(valueHtml, label) {
    return (
      '<div class="rd4-share-hero-tile"><div class="rd4-share-hero-val">' +
      valueHtml +
      '</div><div class="rd4-share-hero-lbl">' +
      esc(label) +
      "</div></div>"
    );
  }

  /**
   * Distance ring + Duration + Avg pace — shared by the live detail header
   * and the advanced share-card export.
   *
   * Note: .rd4-share-heroes / .rd4-share-hero-tile (run-detail-v4.css)
   * intentionally restate the hero-metric typography independently from
   * .rd4-stat--hero rather than sharing a base class, because this markup
   * also gets captured by html2canvas for the share image — see the CSS
   * comment above .rd4-share-heroes before consolidating the two.
   */
  function buildHeroMetricsHtml(w, gradId) {
    gradId = gradId || "rd4DistGrad";
    var distNum =
      w.distance_km != null
        ? String(parseFloat((+w.distance_km).toFixed(2)))
        : "—";
    var fill =
      w.distance_km != null
        ? Math.max(0.28, Math.min(0.92, (+w.distance_km) / 10))
        : 0.75;
    var r = 42;
    var c = 2 * Math.PI * r;
    var dash = (fill * c).toFixed(2);
    var gap = (c - fill * c).toFixed(2);

    var ring =
      '<div class="rd4-share-dist">' +
      '<svg class="rd4-share-dist-svg" viewBox="0 0 100 100" aria-hidden="true">' +
      "<defs>" +
      '<linearGradient id="' +
      esc(gradId) +
      '" x1="0%" y1="0%" x2="100%" y2="100%">' +
      '<stop offset="0%" stop-color="#c4b5fd"/>' +
      '<stop offset="55%" stop-color="#8b5cf6"/>' +
      '<stop offset="100%" stop-color="#6d28d9"/>' +
      "</linearGradient>" +
      "</defs>" +
      '<circle class="rd4-share-dist-track" cx="50" cy="50" r="' +
      r +
      '"/>' +
      '<circle class="rd4-share-dist-arc" cx="50" cy="50" r="' +
      r +
      '" stroke="url(#' +
      esc(gradId) +
      ')" ' +
      'stroke-dasharray="' +
      dash +
      " " +
      gap +
      '" ' +
      'transform="rotate(-90 50 50)"/>' +
      "</svg>" +
      '<div class="rd4-share-dist-inner">' +
      '<div class="rd4-share-dist-num">' +
      esc(distNum) +
      "</div>" +
      (w.distance_km != null
        ? '<div class="rd4-share-dist-unit">km</div>'
        : "") +
      '<div class="rd4-share-dist-lbl">Distance</div>' +
      "</div></div>";

    var dur = fmtDuration(w.duration_seconds);
    var paceSec =
      w.duration_seconds && w.distance_km
        ? w.duration_seconds / w.distance_km
        : null;
    var pace =
      fmtPace(paceSec) +
      (paceSec != null
        ? '<span class="rd4-share-hero-unit">/km</span>'
        : "");

    return (
      '<div class="rd4-share-heroes">' +
      ring +
      shareHeroTile(dur, "Duration") +
      shareHeroTile(pace, "Avg pace") +
      "</div>"
    );
  }

  function buildShareFeeling(feeling) {
    var row = document.createElement("div");
    row.className = "feel-row rd4-share-feel";
    SHARE_FEELINGS.forEach(function (f) {
      var span = document.createElement("span");
      span.className = "feel-btn" + (feeling === f.key ? " is-on" : "");
      span.textContent = f.icon;
      span.setAttribute("aria-hidden", "true");
      row.appendChild(span);
    });
    return row;
  }

  function buildShareHeroes(w) {
    var wrap = document.createElement("div");
    wrap.innerHTML = buildHeroMetricsHtml(w, "rd4ShareDistGrad");
    // buildHeroMetricsHtml already wraps in .rd4-share-heroes — unwrap once.
    var inner = wrap.firstElementChild;
    return inner || wrap;
  }

  function findCardByTitle(stack, pattern) {
    var cards = stack.querySelectorAll(".rd4-card");
    for (var i = 0; i < cards.length; i++) {
      var title = cards[i].querySelector(".rd4-sec-title");
      if (!title) continue;
      if (pattern.test(title.textContent.replace(/\s+/g, " ").trim())) {
        return cards[i];
      }
    }
    return null;
  }

  function findLoadCard(stack) {
    return findCardByTitle(stack, /^load\s*&\s*intensity$/i);
  }

  function findPowerZonesCard(stack) {
    return findCardByTitle(stack, /^time in power zones/i);
  }

  function stripCloneIds(root) {
    root.querySelectorAll("[id]").forEach(function (el) {
      el.removeAttribute("id");
    });
  }

  function buildShareMetrics(loadCard) {
    if (!loadCard) return null;
    var gridSrc = loadCard.querySelector(".rd4-stat-grid");
    if (!gridSrc) return null;

    var card = document.createElement("section");
    card.className = "rd4-card rd4-share-metrics";
    var grid = gridSrc.cloneNode(true);
    grid.querySelectorAll(".rd4-tss-chev, .rd4-tss-menu").forEach(function (el) {
      if (el.parentNode) el.parentNode.removeChild(el);
    });
    var tssTile = grid.querySelector(".rd4-stat--tss");
    if (tssTile) {
      tssTile.classList.remove("rd4-stat--tss", "rd4-stat--tss-open");
      tssTile.removeAttribute("id");
    }

    stripCloneIds(grid);
    card.appendChild(grid);
    return card;
  }

  function buildSharePowerZones(stack) {
    var src = findPowerZonesCard(stack);
    if (!src) return null;
    var card = src.cloneNode(true);
    card.classList.add("rd4-share-pz");

    var rows = card.querySelectorAll(".rd4-pz-row");
    var segs = card.querySelectorAll(".rd4-pz-seg");
    for (var i = 0; i < segs.length; i++) {
      var pctEl = rows[i] && rows[i].querySelector(".rd4-pz-pct");
      var pctTxt = pctEl ? pctEl.textContent.trim() : "";
      var pctNum = parseInt(pctTxt, 10);
      // Only label segments wide enough to read; tiny slivers stay unlabeled.
      if (pctTxt && isFinite(pctNum) && pctNum >= 4) {
        var label = document.createElement("span");
        label.className = "rd4-pz-seg-pct";
        label.textContent = pctTxt.indexOf("%") >= 0 ? pctTxt : pctTxt + "%";
        segs[i].appendChild(label);
      }
    }

    var table = card.querySelector(".rd4-pz-table");
    if (table && table.parentNode) table.parentNode.removeChild(table);

    stripCloneIds(card);
    return card;
  }

  /**
   * html2canvas mishandles .rd4-hr-svg's left:42px + calc(100%-42px) when the
   * chart is wider than the live panel — dots drift right of the bars. Nest the
   * SVG inside the bars row so it shares that box at 0/0/100%/100%.
   */
  function realignShareHrSvg(lapsCard) {
    var bars = lapsCard.querySelector(".rd4-chart2-bars");
    var svg = lapsCard.querySelector(".rd4-hr-svg");
    if (!bars || !svg) return;
    bars.appendChild(svg);
    svg.style.cssText =
      "position:absolute;inset:0;width:100%;height:100%;z-index:2;" +
      "overflow:visible;pointer-events:none;";
  }

  function buildShareLaps(stack) {
    var lapsSrc = stack.querySelector(".rd4-laps-card");
    if (!lapsSrc) return null;

    var laps = lapsSrc.cloneNode(true);
    laps.classList.add("rd4-hide-detail-cols", "rd4-share-laps");

    var controls = laps.querySelector(".rd4-laps-controls");
    if (controls && controls.parentNode) controls.parentNode.removeChild(controls);
    var tip = laps.querySelector(".rd4-lap-tip");
    if (tip && tip.parentNode) tip.parentNode.removeChild(tip);

    var title = laps.querySelector(".rd4-sec-title");
    if (title) {
      title.textContent = title.textContent
        .replace(/\s*·\s*/g, " — ")
        .replace(/^Laps/i, "LAPS")
        .toUpperCase();
    }

    var head = laps.querySelector(".rd4-laps-head");
    var liveSrc = stack.querySelector(".rd4-srcbadges");
    if (head && liveSrc) {
      var stryd = liveSrc.querySelector(".rd4-srcbadge--stryd");
      var strava = liveSrc.querySelector(".rd4-srcbadge--strava");
      var badge = stryd || strava;
      if (badge) {
        var wrap = document.createElement("div");
        wrap.className = "rd4-share-laps-src";
        wrap.appendChild(badge.cloneNode(true));
        head.appendChild(wrap);
      }
    }

    realignShareHrSvg(laps);
    stripCloneIds(laps);
    return laps;
  }

  function paceSecFromDisplay(paceTxt) {
    if (!paceTxt || paceTxt === "—") return null;
    var parts = String(paceTxt).trim().split(":");
    if (parts.length !== 2) return null;
    var m = parseInt(parts[0], 10);
    var s = parseInt(parts[1], 10);
    if (!isFinite(m) || !isFinite(s)) return null;
    return m * 60 + s;
  }

  function durationSecFromDisplay(durTxt) {
    if (!durTxt || durTxt === "—") return null;
    var parts = String(durTxt).trim().split(":");
    if (parts.length === 2) {
      var mm = parseInt(parts[0], 10);
      var ss = parseInt(parts[1], 10);
      if (!isFinite(mm) || !isFinite(ss)) return null;
      return mm * 60 + ss;
    }
    if (parts.length === 3) {
      var hh = parseInt(parts[0], 10);
      mm = parseInt(parts[1], 10);
      ss = parseInt(parts[2], 10);
      if (!isFinite(hh) || !isFinite(mm) || !isFinite(ss)) return null;
      return hh * 3600 + mm * 60 + ss;
    }
    return null;
  }

  /**
   * HR overlay SVG markup (viewBox 0..100). Missing/zero HR omits a point
   * (no fabrication) but still advances x so remaining dots sit on the
   * matching bars. Contiguous valid laps share one polyline; a hole starts
   * a new segment instead of a diagonal across empty km.
   *
   * Vertical band is 19..81 (span 62): the old 8..88 scale slammed the
   * lowest lap onto the baseline — a warm-up min-HR read like a dropped
   * zero — and jammed the mid-run plateau against the ceiling.
   */
  function hrOverlayInner(hrValues, weights) {
    if (!hrValues || !hrValues.length) return "";
    var n = hrValues.length;
    var hValid = [];
    var i;
    for (i = 0; i < n; i++) {
      var v = hrValues[i];
      if (v != null && v > 0) hValid.push(v);
    }
    if (!hValid.length) return "";
    var hmin = Math.min.apply(null, hValid);
    var hmax = Math.max.apply(null, hValid);
    var hrng = hmax - hmin || 1;
    var HR_PAD = 19;
    var HR_SPAN = 100 - 2 * HR_PAD;
    var segs = [];
    var cur = [];
    var cum = 0;
    for (i = 0; i < n; i++) {
      var w = weights && weights[i] != null ? weights[i] : 1 / n;
      var hv = hrValues[i];
      if (hv != null && hv > 0) {
        var x = (cum + w / 2) * 100;
        var y = 100 - (((hv - hmin) / hrng) * HR_SPAN + HR_PAD);
        cur.push(x.toFixed(2) + "," + y.toFixed(2));
      } else if (cur.length) {
        segs.push(cur);
        cur = [];
      }
      cum += w;
    }
    if (cur.length) segs.push(cur);
    var inner = "";
    segs.forEach(function (seg) {
      if (seg.length >= 2) {
        inner +=
          '<polyline points="' + seg.join(" ") +
          '" fill="none" stroke="#ef4444" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>';
      }
      // Round-cap zero-length dots: constant pixel size (non-scaling stroke),
      // so they stay round instead of stretching with the non-uniform viewBox.
      seg.forEach(function (p) {
        var xy = p.split(",");
        inner +=
          '<path d="M' + xy[0] + " " + xy[1] +
          'l0 0" stroke="#ef4444" stroke-width="6" stroke-linecap="round" vector-effect="non-scaling-stroke"/>';
      });
    });
    return inner;
  }

  /** Flex weights from lap durations (seconds); falls back to equal width. */
  function lapDurationFlexWeights(durationSecs) {
    if (!durationSecs || !durationSecs.length) return [];
    var durs = durationSecs.map(function (d) {
      return d != null && d > 0 ? d : null;
    });
    var known = durs.filter(function (d) { return d != null; });
    if (!known.length) {
      return durs.map(function () { return 1; });
    }
    var fallback = known.reduce(function (a, b) { return a + b; }, 0) / known.length;
    durs = durs.map(function (d) { return d != null && d > 0 ? d : fallback; });
    var total = durs.reduce(function (a, b) { return a + b; }, 0) || 1;
    return durs.map(function (d) { return d / total; });
  }

  function lapDurationSecondsFromMeta(lap) {
    if (!lap || !lap.split) return null;
    var d = lap.split.duration_seconds;
    return d != null && d > 0 ? d : null;
  }

  var SOCIAL_REST_BAR = "#94a3b8";

  /** Pace bar colour tiers — share-card legend; teal when faster than run avg. */
  function socialPaceBarColor(paceSec, estPaceSec, isRest) {
    if (isRest) return SOCIAL_REST_BAR;
    if (paceSec == null) return "#64748b";
    if (estPaceSec != null && paceSec < estPaceSec - 0.5) return "#14b8a6";
    if (paceSec <= 375) return "#f97316"; /* ≤ 6:15 */
    if (paceSec <= 400) return "#d97706"; /* ≤ 6:40 */
    return "#ef4444"; /* slower */
  }

  function socialPaceBarWidth(paceSec, minSec, maxSec) {
    if (paceSec == null || minSec == null || maxSec == null) return 8;
    var rng = maxSec - minSec || 1;
    var norm = 1 - (paceSec - minSec) / rng;
    return Math.max(12, Math.round(18 + norm * 72));
  }

  function parseSocialStatGrid(stack) {
    var loadCard = findLoadCard(stack);
    var out = {};
    if (!loadCard) return out;
    loadCard.querySelectorAll(".rd4-stat").forEach(function (tile) {
      var lblEl = tile.querySelector(".rd4-stat-lbl");
      var valEl = tile.querySelector(".rd4-stat-val");
      if (!lblEl || !valEl) return;
      var lbl = lblEl.textContent.replace(/\s+/g, " ").trim();
      var txt = "";
      valEl.childNodes.forEach(function (n) {
        if (n.nodeType === 3) txt += n.textContent;
      });
      txt = txt.replace(/\s+/g, " ").trim();
      var unitEl = valEl.querySelector(".rd4-stat-unit");
      var unit = unitEl ? unitEl.textContent.replace(/\s+/g, " ").trim() : "";
      if (!txt) txt = valEl.textContent.replace(/\s+/g, " ").trim();
      else if (unit) txt = txt + " " + unit;
      out[lbl] = txt;
    });
    var tssVal = loadCard.querySelector("#rd4-tss-val");
    if (tssVal) out.TSS = tssVal.textContent.trim();
    return out;
  }

  function shareLapTable(stack) {
    return (
      stack.querySelector(".rd4-laps-card .rd4-lap-table:not(.rd4-int-table)") ||
      stack.querySelector(".rd4-lap-table:not(.rd4-int-table)")
    );
  }

  function lapTableColumnIndex(stack) {
    var table = shareLapTable(stack);
    var map = {};
    if (!table) return map;
    table.querySelectorAll("thead th").forEach(function (th, i) {
      var key = th.textContent.replace(/\s+/g, " ").trim().toLowerCase();
      if (key) map[key] = i;
    });
    return map;
  }

  /** Share-card lap rows from the same lap meta the chart/table render uses. */
  function lapMetaToSocialRows(lapMeta) {
    if (!lapMeta || !lapMeta.length) return [];
    return lapMeta.map(function (m) {
      var s = m.split || {};
      var distKmRaw = s.distance_km != null ? parseFloat(s.distance_km) : null;
      var distTxt =
        distKmRaw != null && isFinite(distKmRaw) ? distKmRaw.toFixed(2) : "—";
      var durationSec =
        s.duration_seconds != null && isFinite(s.duration_seconds)
          ? s.duration_seconds
          : null;
      var durationTxt = fmtDuration(durationSec);
      var paceSec =
        m.paceSec != null && isFinite(m.paceSec)
          ? m.paceSec
          : distKmRaw && durationSec
            ? durationSec / distKmRaw
            : null;
      var paceTxt = fmtPace(paceSec);
      var hrVal = s.avg_hr != null ? s.avg_hr : null;
      var hrTxt = hrVal != null ? String(Math.round(hrVal)) : "—";
      var pwrVal =
        s.avg_power != null
          ? s.avg_power
          : m.power != null
            ? m.power
            : null;
      var pwrTxt = pwrVal != null ? String(Math.round(pwrVal)) : "—";
      return {
        index: String(m.index),
        dist: distTxt,
        duration: durationTxt,
        durationSec: durationSec,
        pace: paceTxt,
        hr: hrTxt,
        hrNum: hrVal != null ? parseInt(hrVal, 10) : NaN,
        power: pwrTxt,
        zone2: !!m.zone2,
        isRest: m.role === "recovery" || !!m.anomaly,
        paceSec: paceSec,
      };
    });
  }

  function resolveShareLapRows(stack, opts) {
    opts = opts || {};
    var lapSets = opts.lapSets;
    var lapMode = opts.lapMode;
    if (lapSets) {
      var useManual =
        lapMode === "manual" &&
        lapSets.manual &&
        lapSets.manual.length;
      var useDistance =
        !useManual &&
        lapSets.distance &&
        lapSets.distance.length;
      if (useManual) return lapMetaToSocialRows(lapSets.manual);
      if (useDistance) return lapMetaToSocialRows(lapSets.distance);
      if (lapSets.manual && lapSets.manual.length) {
        return lapMetaToSocialRows(lapSets.manual);
      }
      if (lapSets.distance && lapSets.distance.length) {
        return lapMetaToSocialRows(lapSets.distance);
      }
    }
    return parseSocialLapRows(stack);
  }

  function parseSocialLapRows(stack) {
    var table = shareLapTable(stack);
    var tbody = table && table.querySelector("tbody");
    if (!tbody) return [];
    var col = lapTableColumnIndex(stack);
    var distIdx = col.dist != null ? col.dist : 1;
    var durIdx =
      col.dur != null ? col.dur : col.time != null ? col.time : -1;
    var hasDur = durIdx >= 0;
    var paceIdx = col.pace != null ? col.pace : hasDur ? 3 : 2;
    var hrIdx = col.hr != null ? col.hr : hasDur ? 4 : 3;
    var pwrIdx = col.pwr != null ? col.pwr : hasDur ? 5 : 4;

    var rows = [];
    tbody.querySelectorAll("tr").forEach(function (tr) {
      var cells = tr.querySelectorAll("td");
      if (cells.length < 5) return;
      var lapNum = cells[0].querySelector(".rd4-lap-num");
      var distTxt =
        cells[distIdx] != null ? cells[distIdx].textContent.trim() : "—";
      var distKm = parseFloat(distTxt);
      var paceTxt =
        cells[paceIdx] != null ? cells[paceIdx].textContent.trim() : "—";
      var paceSec = paceSecFromDisplay(paceTxt);
      var durationTxt = durIdx >= 0 ? cells[durIdx].textContent.trim() : "—";
      var durationSec = durationSecFromDisplay(durationTxt);
      if (durationSec == null && paceSec != null && isFinite(distKm) && distKm > 0) {
        durationSec = Math.round(paceSec * distKm);
        durationTxt = fmtDuration(durationSec);
      }
      if (paceSec == null && durationSec != null && isFinite(distKm) && distKm > 0) {
        paceSec = durationSec / distKm;
        paceTxt = fmtPaceSec2(paceSec);
      }
      var hrTxt =
        cells[hrIdx] != null ? cells[hrIdx].textContent.trim() : "—";
      var pwrTxt =
        cells[pwrIdx] != null ? cells[pwrIdx].textContent.trim() : "—";
      rows.push({
        index: lapNum ? lapNum.textContent.trim() : cells[0].textContent.trim(),
        dist: distTxt,
        duration: durationTxt || "—",
        durationSec: durationSec,
        pace: paceTxt,
        hr: hrTxt,
        hrNum: parseInt(hrTxt, 10),
        power: pwrTxt,
        zone2: tr.classList.contains("rd4-lap-row--z2"),
        isRest:
          tr.classList.contains("rd4-lap-row--break") ||
          tr.classList.contains("rd4-lap-row--rest"),
        paceSec: paceSec,
      });
    });
    return rows;
  }

  function socialLapModeLabel(stack) {
    var title = stack.querySelector("#rd4-laps-title");
    if (!title) return "LAPS";
    var t = title.textContent.toLowerCase();
    if (t.indexOf("manual") >= 0) return "manual";
    if (t.indexOf("1 km") >= 0 || t.indexOf("splits") >= 0) return "lap1km";
    return "laps";
  }

  function buildSocialLapColumn(rows, estPaceSec) {
    if (!rows.length) return "";
    var paceSecs = rows
      .filter(function (r) { return !r.isRest; })
      .map(function (r) { return r.paceSec; })
      .filter(function (v) { return v != null; });
    var minP = paceSecs.length ? Math.min.apply(null, paceSecs) : null;
    var maxP = paceSecs.length ? Math.max.apply(null, paceSecs) : null;

    var html =
      '<div class="rd4-social-lap-head">' +
      '<span>LAP</span><span>DIST</span><span>TIME</span><span>PACE</span><span></span><span>HR</span><span>W</span>' +
      "</div>";

    rows.forEach(function (row) {
      var isRest = !!row.isRest;
      var barW = isRest ? 10 : socialPaceBarWidth(row.paceSec, minP, maxP);
      var barC = socialPaceBarColor(row.paceSec, estPaceSec, isRest);
      var rowCls = "rd4-social-lap-row";
      if (isRest) rowCls += " rd4-social-lap-row--rest";
      else if (row.zone2) rowCls += " rd4-social-lap-row--z2";
      html +=
        '<div class="' + rowCls + '">' +
        '<span class="rd4-social-lap-km">' + esc(row.index) + "</span>" +
        '<span class="rd4-social-lap-dist">' + esc(row.dist || "—") + "</span>" +
        '<span class="rd4-social-lap-time">' + esc(row.duration || "—") + "</span>" +
        '<span class="rd4-social-lap-pace">' + esc(row.pace) + "</span>" +
        '<span class="rd4-social-lap-bar"><i style="width:' + barW + "px;background:" + barC + '"></i></span>' +
        '<span class="rd4-social-lap-hr">' + esc(row.hr) + "</span>" +
        '<span class="rd4-social-lap-pwr">' + esc(row.power) + "</span>" +
        "</div>";
    });
    return html;
  }

  function applyDurationFlexToChart(chartRoot, durationSecs, hrValues) {
    var weights = lapDurationFlexWeights(durationSecs);
    if (!weights.length) return;
    var barRow = chartRoot.querySelector(".rd4-chart2-bars");
    if (barRow) {
      var barCells = barRow.querySelectorAll(".rd4-cell2");
      barCells.forEach(function (cell, i) {
        if (i >= weights.length) return;
        cell.style.flex = weights[i] + " 0 0";
      });
    }
    var axisRow = chartRoot.querySelector(".rd4-axis2");
    if (axisRow) {
      var axisCells = axisRow.querySelectorAll(".rd4-cell2");
      axisCells.forEach(function (cell, i) {
        if (i >= weights.length) return;
        cell.style.flex = weights[i] + " 0 0";
      });
    }
    var svg = chartRoot.querySelector(".rd4-hr-svg");
    if (!svg || !hrValues || !hrValues.length) return;
    svg.innerHTML = hrOverlayInner(hrValues, weights);
  }

  function buildSocialPowerZones(stack) {
    var pzCard = findPowerZonesCard(stack);
    if (!pzCard) return "";
    var bar = pzCard.querySelector(".rd4-pz-bar");
    if (!bar) return "";
    var segs = bar.querySelectorAll(".rd4-pz-seg");
    var rows = pzCard.querySelectorAll(".rd4-pz-row");
    var barHtml = "";
    segs.forEach(function (seg, i) {
      var pctEl = rows[i] && rows[i].querySelector(".rd4-pz-pct");
      var pct = pctEl ? pctEl.textContent.trim() : "";
      var bg = seg.style.background || "#64748b";
      var flex = seg.style.flex || "1 1 0";
      barHtml +=
        '<div class="rd4-social-pz-seg" style="flex:' + flex + ";background:" + bg + '">' +
        (pct && parseInt(pct, 10) >= 4 ? "<span>" + esc(pct) + "</span>" : "") +
        "</div>";
    });
    var ftp = "";
    var foot = pzCard.querySelector(".rd4-foot");
    if (foot) {
      var m = foot.textContent.match(/FTP\s+(\d+)/i);
      if (m) ftp = m[1];
    }
    return (
      '<div class="rd4-social-pz">' +
      '<div class="rd4-social-pz-head">' +
      '<span>TIME IN POWER ZONES</span>' +
      (ftp ? '<span class="rd4-social-pz-ftp">CP ' + esc(ftp) + " W</span>" : "") +
      "</div>" +
      '<div class="rd4-social-pz-bar">' + barHtml + "</div>" +
      "</div>"
    );
  }

  function fmtSocialDate(iso) {
    if (!iso) return "—";
    var d = new Date(iso + (iso.length === 10 ? "T12:00:00" : ""));
    if (isNaN(d.getTime())) return iso;
    var dd = pad(d.getDate());
    var mm = pad(d.getMonth() + 1);
    var yy = String(d.getFullYear()).slice(-2);
    return dd + "." + mm + "." + yy;
  }

  /** Pace/power lap chart for the portrait social card (cloned from live DOM). */
  function buildSocialLapChart(stack, lapRows) {
    var lapsSrc = stack.querySelector(".rd4-laps-card");
    if (!lapsSrc) return null;
    var chart = lapsSrc.querySelector(".rd4-chart2");
    if (!chart) return null;

    var wrap = document.createElement("div");
    wrap.className = "rd4-social-chart";

    wrap.appendChild(chart.cloneNode(true));
    var tip = wrap.querySelector(".rd4-lap-tip");
    if (tip && tip.parentNode) tip.parentNode.removeChild(tip);

    var axis = lapsSrc.querySelector(".rd4-axis2");
    if (axis) wrap.appendChild(axis.cloneNode(true));

    var legend = lapsSrc.querySelector(".rd4-chart2-legend");
    if (legend) wrap.appendChild(legend.cloneNode(true));

    realignShareHrSvg(wrap);
    stripCloneIds(wrap);

    lapRows = lapRows || parseSocialLapRows(stack);
    if (lapRows.length) {
      applyDurationFlexToChart(
        wrap,
        lapRows.map(function (r) { return r.durationSec; }),
        lapRows.map(function (r) {
          return isFinite(r.hrNum) ? r.hrNum : null;
        }),
      );
    }
    return wrap;
  }

  /**
   * Portrait social share card (IG / FB stories) — dark or light theme.
   * opts.theme: "dark" | "light"; opts.includeGraph adds the pace/HR lap chart.
   * Returns null when the panel is not an rd4 run view (caller falls back).
   */
  function buildShareCard(contentEl, opts) {
    opts = opts || {};
    if (!contentEl) return null;
    var stack = contentEl.querySelector(".rd4-stack");
    if (!stack) return null;

    var theme = opts.theme === "light" ? "light" : "dark";
    var includeGraph = !!opts.includeGraph;

    var w = opts.workout || {};
    var stats = parseSocialStatGrid(stack);
    var fullPayload = opts.full || null;
    var shareTss = resolveShareTssValue(stats, fullPayload, w);
    var lapRows = resolveShareLapRows(stack, {
      lapSets: opts.lapSets,
      lapMode: opts.lapMode,
    });
    var lapLabel =
      opts.lapMode === "manual"
        ? "manual"
        : opts.lapMode === "distance"
          ? "lap1km"
          : socialLapModeLabel(stack);

    var titleEl = stack.querySelector(".rd4-title");
    var title = titleEl ? titleEl.textContent.trim() : w.name || "Run";

    var subtypeEl = stack.querySelector(".rd4-subtypebadge");
    var typeLine = (subtypeEl ? subtypeEl.textContent.trim().toUpperCase() : "RUN");

    var dateEl = stack.querySelector(".rd4-date");
    var dateTxt = w.workout_date ? fmtSocialDate(w.workout_date) : "—";
    var startTxt = "";
    if (dateEl) {
      var m = dateEl.textContent.match(/started\s+(\d{1,2}:\d{2})/i);
      if (m) startTxt = m[1];
    }

    var heroTime = fmtDuration(w.duration_seconds);
    var dist =
      w.distance_km != null
        ? parseFloat((+w.distance_km).toFixed(2)) + " KM"
        : "—";
    var paceSec =
      w.duration_seconds && w.distance_km
        ? w.duration_seconds / w.distance_km
        : null;
    var pace = paceSec != null ? fmtPace(paceSec) + " /KM" : "—";
    var avgHr = w.avg_hr != null ? Math.round(w.avg_hr) + " BPM" : dash(w.avg_hr);

    var mid = Math.ceil(lapRows.length / 2);
    var colA = lapRows.slice(0, mid);
    var colB = lapRows.slice(mid);

    var z2min = _Z2.ZONE2_HR_MIN;
    var z2max = _Z2.ZONE2_HR_MAX;

    var root = document.createElement("div");
    root.className =
      "rd4-social" + (theme === "light" ? " rd4-social--light" : "");
    root.innerHTML =
      '<div class="rd4-social-top">' +
      '<div class="rd4-social-event">' + esc(title) + "</div>" +
      "</div>" +
      '<div class="rd4-social-meta">' +
      esc(typeLine) +
      " · FINISH · " +
      esc(dateTxt) +
      (startTxt ? " · " + esc(startTxt) : "") +
      "</div>" +
      '<div class="rd4-social-hero-time">' + esc(heroTime) + "</div>" +
      '<div class="rd4-social-hero-row">' +
      "<span>" + esc(dist) + "</span>" +
      "<span>" + esc(pace) + "</span>" +
      "<span>" + esc(avgHr) + "</span>" +
      "</div>";

    var estPaceLabel =
      paceSec != null ? fmtPaceSec2(paceSec) + "/km avg" : "run avg";

    if (includeGraph) {
      var chartEl = buildSocialLapChart(stack, lapRows);
      if (chartEl) root.appendChild(chartEl);
    }

    if (lapRows.length) {
      var lapsFrag = document.createElement("div");
      lapsFrag.innerHTML =
        '<div class="rd4-social-laps-title">' + esc(lapLabel) + "</div>" +
        '<div class="rd4-social-laps">' +
        '<div class="rd4-social-lap-col">' + buildSocialLapColumn(colA, paceSec) + "</div>" +
        '<div class="rd4-social-lap-col">' + buildSocialLapColumn(colB, paceSec) + "</div>" +
        "</div>" +
        '<div class="rd4-social-legend">' +
        '<span><i class="rd4-social-leg rd4-social-leg--rest"></i> Rest / recovery lap</span>' +
        '<span><i class="rd4-social-leg rd4-social-leg--z2"></i> HR zone 2 (' +
        z2min + "–" + z2max +
        ")</span>" +
        '<span><i class="rd4-social-leg rd4-social-leg--ahead"></i> faster than ' +
        esc(estPaceLabel) +
        "</span>" +
        '<span><i class="rd4-social-leg rd4-social-leg--fast"></i> ≤ 6:15</span>' +
        '<span><i class="rd4-social-leg rd4-social-leg--mid"></i> ≤ 6:40</span>' +
        '<span><i class="rd4-social-leg rd4-social-leg--slow"></i> slower</span>' +
        "</div>";
      while (lapsFrag.firstChild) root.appendChild(lapsFrag.firstChild);
    }

    var statsEl = document.createElement("div");
    statsEl.className = "rd4-social-stats";
    statsEl.innerHTML =
      statSocialTile("TSS", shareTss) +
      statSocialTile("NP", stats.NP || dash(w.np)) +
      statSocialTile("AVG PWR", stats["Avg power"] || dash(w.avg_power)) +
      statSocialTile("CADENCE", stats.Cadence || dash(w.avg_cadence_spm)) +
      statSocialTile("STRIDE", stats.Stride || dash(w.avg_stride_m)) +
      statSocialTile("ZONE 2", stats["Zone 2"] || dash(w.zone2_minutes));
    root.appendChild(statsEl);

    var pzHtml = buildSocialPowerZones(stack);
    if (pzHtml) {
      var pzFrag = document.createElement("div");
      pzFrag.innerHTML = pzHtml;
      while (pzFrag.firstChild) root.appendChild(pzFrag.firstChild);
    }

    return root;

    function statSocialTile(lbl, val) {
      return (
        '<div class="rd4-social-stat">' +
        '<div class="rd4-social-stat-val">' + esc(val) + "</div>" +
        '<div class="rd4-social-stat-lbl">' + esc(lbl) + "</div>" +
        "</div>"
      );
    }
  }

  // ── Simple overlay share card (transparent, for compositing on photos) ──

  var SIMPLE_ICON_PIN =
    '<svg class="rd4-simple-ico" viewBox="0 0 24 24" aria-hidden="true"><path fill="#f97316" d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5z"/></svg>';
  var SIMPLE_ICON_TIMER =
    '<svg class="rd4-simple-ico" viewBox="0 0 24 24" aria-hidden="true"><path fill="#f97316" d="M15 1H9v2h6V1zm-3 4a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 16a7 7 0 1 1 0-14 7 7 0 0 1 0 14zm.5-10.5H11v5l4.2 2.5.8-1.3-3.5-2.1V10.5z"/></svg>';
  var SIMPLE_ICON_RUN =
    '<svg class="rd4-simple-ico" viewBox="0 0 24 24" aria-hidden="true"><path fill="#f97316" d="M13.5 5.5a2 2 0 1 1 0-4 2 2 0 0 1 0 4zM9.8 8.9 7 23h2.1l1.8-8 2.1 2v6h2v-7.5l-2.1-2 .6-3A7.3 7.3 0 0 0 17 12v-2a5.5 5.5 0 0 1-4.3-1.8l-1.3-1.4a2.1 2.1 0 0 0-1.6-.7c-.5 0-.9.1-1.3.4L5 9.3l1.1 1.3 2.7-1.7z"/></svg>';

  function buildSimpleMiniGraph(stack) {
    var lapsSrc = stack.querySelector(".rd4-laps-card");
    if (!lapsSrc) return null;
    var chart = lapsSrc.querySelector(".rd4-chart2");
    if (!chart) return null;

    var wrap = document.createElement("div");
    wrap.className = "rd4-simple-graph";

    // Explicit top spacer — padding alone was still flush under html2canvas /
    // absolute chart overlays; a real block guarantees breathing room.
    var pad = document.createElement("div");
    pad.className = "rd4-simple-graph-pad";
    pad.setAttribute("aria-hidden", "true");
    wrap.appendChild(pad);

    var chartClone = chart.cloneNode(true);
    chartClone.classList.add("rd4-simple-chart");
    var tip = chartClone.querySelector(".rd4-lap-tip");
    if (tip && tip.parentNode) tip.parentNode.removeChild(tip);
    // Drop y-axis pace labels — chart only, no text axis on the overlay.
    chartClone.querySelectorAll(".rd4-gl-lbl").forEach(function (n) {
      if (n.parentNode) n.parentNode.removeChild(n);
    });
    wrap.appendChild(chartClone);
    // No x-axis (1…N) either — keeps the mini chart clean for photo overlay.
    realignShareHrSvg(wrap);
    stripCloneIds(wrap);
    return wrap;
  }

  /**
   * Compact transparent overlay card for dropping onto a photo.
   * Metrics always stack like the no-graph card; opts.includeGraph adds a
   * mini lap chart on the RIGHT of that same stack.
   */
  function buildSimpleShareCard(contentEl, opts) {
    opts = opts || {};
    if (!contentEl) return null;
    var stack = contentEl.querySelector(".rd4-stack");
    if (!stack) return null;

    var w = opts.workout || {};
    var includeGraph = !!opts.includeGraph;

    var dist =
      w.distance_km != null
        ? parseFloat((+w.distance_km).toFixed(2)) + " km"
        : "—";
    var dur = fmtDuration(w.duration_seconds);
    var paceSec =
      w.duration_seconds && w.distance_km
        ? w.duration_seconds / w.distance_km
        : null;
    var pace = paceSec != null ? fmtPace(paceSec) + "/km" : "—";
    var name = w.name || "Run";

    var root = document.createElement("div");
    root.className =
      "rd4-simple" + (includeGraph ? " rd4-simple--graph" : " rd4-simple--compact");

    function metricRow(icon, value) {
      return (
        '<div class="rd4-simple-row">' +
        icon +
        '<div class="rd4-simple-line">' +
        esc(value) +
        "</div></div>"
      );
    }

    var metrics = document.createElement("div");
    metrics.className = "rd4-simple-metrics";
    metrics.innerHTML =
      metricRow(SIMPLE_ICON_PIN, dist) +
      metricRow(SIMPLE_ICON_TIMER, dur) +
      metricRow(SIMPLE_ICON_RUN, pace) +
      '<div class="rd4-simple-row rd4-simple-row--name">' +
      '<div class="rd4-simple-line">' +
      esc(name) +
      "</div></div>";

    if (includeGraph) {
      var g = buildSimpleMiniGraph(stack);
      if (g) {
        root.appendChild(metrics);
        root.appendChild(g);
        return root;
      }
      root.classList.remove("rd4-simple--graph");
      root.classList.add("rd4-simple--compact");
    }

    root.appendChild(metrics);
    return root;
  }

  win.RunDetailView = {
    buildShareCard: buildShareCard,
    buildSimpleShareCard: buildSimpleShareCard,
    _lastLapSets: null,
    render: function (contentEl, full, prefs, syncMeta) {
      if (!contentEl) return false;
      try {
        var out = render(full, prefs, syncMeta || {});
        contentEl.innerHTML = out.html || "";
        win.RunDetailView._lastLapSets = out.lapSets || null;
        try {
          wireInteractions(contentEl, out);
        } catch (wireErr) {
          console.warn("run detail interactions failed", wireErr);
        }
        return (
          !!(out.html && out.html.length > 10) ||
          contentEl.childElementCount > 0
        );
      } catch (err) {
        console.error("run detail render failed", err);
        contentEl.innerHTML = "";
        return false;
      }
    },
  };
})(window);
;/* --- /js/lib/run-screenshot.js --- */
/**
 * Run session screenshot picker — same modal as v1 training-log:
 * Theme (Dark | Light), Graph (With graph | No graph), Laps (Manual | 1 km).
 */
(function (global) {
  "use strict";

  var _busy = false;
  var _ctx = { workout: {}, full: null, toast: null };

  function notify(msg) {
    if (_ctx.toast) {
      _ctx.toast(msg);
      return;
    }
    if (global.RevampUI && global.RevampUI.showToast) {
      global.RevampUI.showToast(msg);
    }
  }

  function loadHtml2Canvas() {
    if (typeof global.html2canvas === "function") {
      return Promise.resolve(global.html2canvas);
    }
    if (global._html2canvasPromise) return global._html2canvasPromise;
    global._html2canvasPromise = new Promise(function (resolve, reject) {
      var s = document.createElement("script");
      s.src = "/js/lib/html2canvas.min.js";
      s.onload = function () {
        if (typeof global.html2canvas === "function") resolve(global.html2canvas);
        else reject(new Error("html2canvas missing"));
      };
      s.onerror = function () {
        reject(new Error("html2canvas failed"));
      };
      document.head.appendChild(s);
    });
    return global._html2canvasPromise;
  }

  function slugifyScreenshotName(name) {
    return (
      String(name || "workout")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 60) || "workout"
    );
  }

  function screenshotFilename() {
    var w = _ctx.workout || {};
    var parts = [slugifyScreenshotName(w.name)];
    if (w.workout_date) parts.push(w.workout_date);
    return parts.join("-") + ".png";
  }

  function expandScreenshotOverflow(root) {
    var touched = [];
    if (!root) return touched;
    root.querySelectorAll("*").forEach(function (el) {
      var cs = window.getComputedStyle(el);
      var patch = {};
      if (
        cs.overflow === "auto" ||
        cs.overflow === "scroll" ||
        cs.overflow === "hidden"
      ) {
        patch.overflow = el.style.overflow;
        el.style.overflow = "visible";
      }
      if (cs.maxHeight && cs.maxHeight !== "none") {
        patch.maxHeight = el.style.maxHeight;
        el.style.maxHeight = "none";
      }
      if (Object.keys(patch).length) touched.push({ el: el, patch: patch });
    });
    return touched;
  }

  function restoreScreenshotOverflow(touched) {
    touched.forEach(function (item) {
      Object.keys(item.patch).forEach(function (key) {
        item.el.style[key] = item.patch[key];
      });
    });
  }

  function buildScreenshotClone(contentEl) {
    var stack = contentEl.querySelector(".rd4-stack");
    if (!stack) return contentEl.cloneNode(true);

    var out = document.createElement("div");
    out.className = "rd4-stack";

    var header = stack.querySelector(".rd4-header");
    if (header) out.appendChild(header.cloneNode(true));

    stack.querySelectorAll(".rd4-card").forEach(function (card) {
      if (
        card.classList.contains("rd4-header") ||
        card.classList.contains("rd4-laps-card")
      )
        return;
      var title = card.querySelector(".rd4-sec-title");
      if (!title) return;
      var label = title.textContent.replace(/\s+/g, " ").trim();
      if (/^load\s*&\s*intensity$/i.test(label)) {
        out.appendChild(card.cloneNode(true));
      }
    });

    var laps = stack.querySelector(".rd4-laps-card");
    if (laps) out.appendChild(laps.cloneNode(true));

    return out.childElementCount ? out : contentEl.cloneNode(true);
  }

  function applyScreenshotLapMode(contentEl, lapMode) {
    if (!contentEl || !lapMode) return;
    var toggle = contentEl.querySelector("#rd4-lapmode-toggle");
    if (!toggle) return;
    var target = toggle.querySelector(
      '.rd4-lm-btn[data-lap-mode="' + lapMode + '"]'
    );
    if (target && !target.classList.contains("rd4-lm-btn--on")) target.click();
  }

  function buildDetailCaptureRoot(contentEl, shotOpts) {
    shotOpts = shotOpts || {};
    applyScreenshotLapMode(contentEl, shotOpts.lapMode);
    var RD = global.RunDetailView;
    if (!RD) return buildScreenshotClone(contentEl);

    if (
      shotOpts.style === "simple" &&
      typeof RD.buildSimpleShareCard === "function"
    ) {
      var simple = RD.buildSimpleShareCard(contentEl, {
        workout: _ctx.workout || {},
        includeGraph: !!shotOpts.includeGraph,
      });
      if (simple) return simple;
    }

    if (typeof RD.buildShareCard === "function") {
      var share = RD.buildShareCard(contentEl, {
        workout: _ctx.workout || {},
        full: _ctx.full || null,
        lapSets: RD._lastLapSets || null,
        lapMode: shotOpts.lapMode || null,
        theme: shotOpts.theme === "light" ? "light" : "dark",
        includeGraph: !!shotOpts.includeGraph,
      });
      if (share) return share;
    }
    return buildScreenshotClone(contentEl);
  }

  /**
   * Single screenshot modal with live preview:
   *   Theme — Dark | Light
   *   Graph — With graph | No graph (pace/HR lap chart above the lap table)
   *   Laps  — Manual | 1 km (when both exist)
   * Resolves { style, theme, includeGraph, lapMode } or null if cancelled.
   */
  function promptScreenshotOptions(contentEl) {
    return new Promise(function (resolve) {
      var toggle = contentEl.querySelector("#rd4-lapmode-toggle");
      var hasLapChoice = !!(
        toggle && toggle.querySelectorAll(".rd4-lm-btn").length >= 2
      );

      var theme = "dark";
      var includeGraph = false;
      var lastLap = "manual";
      try {
        theme = localStorage.getItem("rd4_shot_theme") || "dark";
        if (theme !== "light") theme = "dark";
        if (localStorage.getItem("rd4_shot_graph") != null) {
          includeGraph = localStorage.getItem("rd4_shot_graph") !== "0";
        } else {
          var oldCard = localStorage.getItem("rd4_shot_card");
          includeGraph = oldCard === "simple_graph";
        }
        lastLap = localStorage.getItem("rd4_shot_lap") || "manual";
      } catch (e) {}

      var activeBtn =
        toggle &&
        (toggle.querySelector(".rd4-lm-btn--on") ||
          toggle.querySelector(".rd4-lm-btn"));
      var liveLap = activeBtn
        ? activeBtn.getAttribute("data-lap-mode")
        : "distance";
      if (lastLap !== "manual" && lastLap !== "distance")
        lastLap = liveLap || "manual";

      var lapMode = lastLap;

      var _shotModalReturnFocus = document.activeElement;
      function _restoreShotFocus() {
        var el = _shotModalReturnFocus;
        _shotModalReturnFocus = null;
        if (el && typeof el.focus === "function" && document.contains(el))
          el.focus();
      }

      var overlay = document.createElement("div");
      overlay.setAttribute("data-rd4-shot-modal", "1");
      overlay.style.cssText =
        "position:fixed;inset:0;background:rgba(0,0,0,0.4);z-index:9999;" +
        "display:flex;align-items:center;justify-content:center;padding:16px;" +
        "box-sizing:border-box;" +
        "--surface:#ffffff;--surface-2:#f9fafb;--text:#111827;--text-sub:#6b7280;" +
        "--border:#e5e7eb;--primary-dark:#2563eb;--ink:#0b1530;";

      var box = document.createElement("div");
      box.setAttribute("role", "dialog");
      box.setAttribute("aria-modal", "true");
      box.setAttribute("aria-label", "Screenshot options");
      box.style.cssText =
        "position:relative;background:var(--surface);border-radius:16px;padding:20px;max-width:760px;" +
        "width:100%;max-height:min(92vh,900px);overflow:auto;" +
        "box-shadow:0 12px 40px rgba(0,0,0,0.22);" +
        "display:grid;grid-template-columns:minmax(220px,260px) minmax(0,1fr);" +
        "gap:18px;align-items:start;font-family:'Inter Tight',system-ui,sans-serif;color:var(--text);";

      function closeModal() {
        if (!overlay.parentNode) return;
        document.body.removeChild(overlay);
        document.removeEventListener("keydown", onKey);
        _restoreShotFocus();
        resolve(null);
      }

      function onKey(e) {
        if (e.key === "Escape") {
          e.preventDefault();
          closeModal();
        }
      }

      var closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.setAttribute("aria-label", "Close");
      closeBtn.textContent = "✕";
      closeBtn.style.cssText =
        "position:absolute;top:10px;right:10px;z-index:2;" +
        "width:32px;height:32px;border:0;border-radius:8px;" +
        "background:transparent;color:var(--text-sub);cursor:pointer;" +
        "font-size:16px;line-height:1;display:flex;align-items:center;" +
        "justify-content:center;";
      closeBtn.addEventListener("mouseenter", function () {
        closeBtn.style.background = "var(--surface-2)";
        closeBtn.style.color = "var(--text)";
      });
      closeBtn.addEventListener("mouseleave", function () {
        closeBtn.style.background = "transparent";
        closeBtn.style.color = "var(--text-sub)";
      });
      closeBtn.addEventListener("click", function (e) {
        e.stopPropagation();
        closeModal();
      });
      box.appendChild(closeBtn);

      var controls = document.createElement("div");
      var previewCol = document.createElement("div");
      previewCol.style.cssText = "min-width:0;";

      function sectionTitle(text) {
        var p = document.createElement("p");
        p.textContent = text;
        p.style.cssText =
          "margin:0 0 10px;font-size:12px;font-weight:800;letter-spacing:.06em;" +
          "text-transform:uppercase;color:var(--text-sub);";
        return p;
      }

      function choiceBtn(group, label, value, getSel, setSel, onChange) {
        var b = document.createElement("button");
        b.type = "button";
        b.textContent = label;
        b.setAttribute("data-shot-group", group);
        b.setAttribute("data-shot-val", value);
        function paint() {
          var on = getSel() === value;
          var disabled = b.disabled;
          b.style.cssText =
            "display:block;width:100%;padding:11px;margin-bottom:8px;cursor:" +
            (disabled ? "default" : "pointer") +
            ";" +
            "border-radius:9px;font-size:14px;font-weight:600;" +
            "border:1.5px solid " +
            (on ? "var(--primary-dark)" : "var(--border)") +
            ";" +
            "background:" +
            (on ? "var(--primary-dark)" : "var(--surface)") +
            ";" +
            "color:" +
            (on ? "var(--surface)" : "var(--text)") +
            ";" +
            "opacity:" +
            (disabled ? "0.45" : "1") +
            ";";
        }
        paint();
        b._paint = paint;
        b.addEventListener("click", function () {
          if (b.disabled) return;
          setSel(value);
          Array.prototype.forEach.call(
            controls.querySelectorAll('[data-shot-group="' + group + '"]'),
            function (el) {
              el._paint && el._paint();
            }
          );
          if (onChange) onChange();
        });
        return b;
      }

      function cardNeedsLaps() {
        return true;
      }

      function applyLapModeIfNeeded() {
        if (!hasLapChoice || !cardNeedsLaps() || !toggle) return;
        var target = toggle.querySelector(
          '.rd4-lm-btn[data-lap-mode="' + lapMode + '"]'
        );
        if (target && !target.classList.contains("rd4-lm-btn--on"))
          target.click();
      }

      var previewLabel = sectionTitle("Preview");
      var previewStage = document.createElement("div");
      previewStage.className = "dp-shot-preview-stage";
      previewStage.style.cssText =
        "position:relative;border-radius:12px;overflow:hidden;" +
        "border:1px solid #e5e8ef;min-height:160px;" +
        "background-color:#f4f6fa;" +
        "background-image:linear-gradient(45deg,#e8ecf2 25%,transparent 25%)," +
        "linear-gradient(-45deg,#e8ecf2 25%,transparent 25%)," +
        "linear-gradient(45deg,transparent 75%,#e8ecf2 75%)," +
        "linear-gradient(-45deg,transparent 75%,#e8ecf2 75%);" +
        "background-size:16px 16px;" +
        "background-position:0 0,0 8px,8px -8px,-8px 0;";

      var previewHint = document.createElement("div");
      previewHint.style.cssText =
        "margin-top:8px;font-size:12px;color:var(--text-sub);font-weight:500;";
      previewHint.textContent = "Checkerboard shows transparency";

      function refreshPreview() {
        applyLapModeIfNeeded();
        previewStage.innerHTML =
          '<div style="padding:24px;text-align:center;color:var(--text-sub);font-size:13px;">Updating…</div>';
        requestAnimationFrame(function () {
          requestAnimationFrame(function () {
            var opts = {
              style: "full",
              theme: theme,
              includeGraph: includeGraph,
              lapMode: lapMode,
            };
            var node = buildDetailCaptureRoot(contentEl, opts);
            previewStage.innerHTML = "";
            if (!node) {
              previewStage.innerHTML =
                '<div style="padding:28px;text-align:center;color:var(--text-sub);font-size:13px;">Nothing to preview</div>';
              return;
            }

            var isSocial = node.classList.contains("rd4-social");
            var isSimple = node.classList.contains("rd4-simple");
            var naturalW = isSocial ? 1080 : isSimple ? 360 : 200;
            if (isSocial) node.style.width = "1080px";
            else node.style.width = "max-content";

            var scaleWrap = document.createElement("div");
            scaleWrap.style.cssText =
              "transform-origin:top left;will-change:transform;margin:8px;" +
              "display:inline-block;";
            scaleWrap.appendChild(node);
            previewStage.appendChild(scaleWrap);

            var measured =
              Math.ceil(node.offsetWidth) ||
              Math.ceil(node.getBoundingClientRect().width) ||
              naturalW;
            var measuredH =
              Math.ceil(node.offsetHeight) ||
              Math.ceil(node.getBoundingClientRect().height) ||
              200;

            if (isSimple) {
              previewStage.style.width = measured + 16 + "px";
              previewStage.style.maxWidth = "100%";
              previewStage.style.height = measuredH + 16 + "px";
              scaleWrap.style.transform = "none";
              scaleWrap.style.width = measured + "px";
            } else if (isSocial) {
              previewStage.style.width = "";
              previewStage.style.maxWidth = "100%";
              previewStage.style.backgroundColor =
                theme === "light" ? "#f4f6fa" : "#1a1a1a";
              var stageW = previewStage.clientWidth || 400;
              var scale = Math.min(1, (stageW - 16) / measured);
              scaleWrap.style.transform = "scale(" + scale + ")";
              scaleWrap.style.width = measured + "px";
              previewStage.style.height =
                Math.max(160, Math.ceil(measuredH * scale) + 16) + "px";
            } else {
              previewStage.style.width = "";
              previewStage.style.maxWidth = "";
              var stageW2 = previewStage.clientWidth || 400;
              var scale2 = Math.min(1, (stageW2 - 16) / measured);
              scaleWrap.style.transform = "scale(" + scale2 + ")";
              scaleWrap.style.width = measured + "px";
              previewStage.style.height =
                Math.max(120, Math.ceil(measuredH * scale2) + 16) + "px";
            }

            previewHint.style.display = "none";
          });
        });
      }

      function onOptionsChange() {
        syncLapSection();
        refreshPreview();
      }

      controls.appendChild(sectionTitle("Theme"));
      controls.appendChild(
        choiceBtn(
          "theme",
          "Dark",
          "dark",
          function () {
            return theme;
          },
          function (v) {
            theme = v;
          },
          onOptionsChange
        )
      );
      controls.appendChild(
        choiceBtn(
          "theme",
          "Light",
          "light",
          function () {
            return theme;
          },
          function (v) {
            theme = v;
          },
          onOptionsChange
        )
      );

      var graphWrap = document.createElement("div");
      graphWrap.style.cssText = "margin-top:8px;";
      graphWrap.appendChild(sectionTitle("Graph"));
      graphWrap.appendChild(
        choiceBtn(
          "graph",
          "With graph",
          "1",
          function () {
            return includeGraph ? "1" : "0";
          },
          function (v) {
            includeGraph = v === "1";
          },
          onOptionsChange
        )
      );
      graphWrap.appendChild(
        choiceBtn(
          "graph",
          "No graph",
          "0",
          function () {
            return includeGraph ? "1" : "0";
          },
          function (v) {
            includeGraph = v === "1";
          },
          onOptionsChange
        )
      );
      controls.appendChild(graphWrap);

      var lapsWrap = document.createElement("div");
      lapsWrap.style.cssText = "margin-top:8px;";
      lapsWrap.appendChild(sectionTitle("Laps"));
      var lapManual = choiceBtn(
        "lap",
        "Manual",
        "manual",
        function () {
          return lapMode;
        },
        function (v) {
          lapMode = v;
        },
        refreshPreview
      );
      var lapKm = choiceBtn(
        "lap",
        "1 km",
        "distance",
        function () {
          return lapMode;
        },
        function (v) {
          lapMode = v;
        },
        refreshPreview
      );
      lapsWrap.appendChild(lapManual);
      lapsWrap.appendChild(lapKm);
      controls.appendChild(lapsWrap);

      function syncLapSection() {
        var show = hasLapChoice;
        lapsWrap.style.display = show ? "" : "none";
        var need = cardNeedsLaps();
        [lapManual, lapKm].forEach(function (b) {
          b.disabled = !need;
          b._paint();
        });
        lapsWrap.style.opacity = need ? "1" : "0.55";
      }
      syncLapSection();

      var go = document.createElement("button");
      go.type = "button";
      go.textContent = "Save image";
      go.style.cssText =
        "display:block;width:100%;padding:12px;margin-top:14px;cursor:pointer;" +
        "border-radius:9px;font-size:14px;font-weight:700;border:0;" +
        "background:var(--ink);color:var(--surface);";
      go.addEventListener("click", function () {
        try {
          localStorage.setItem("rd4_shot_theme", theme);
          localStorage.setItem("rd4_shot_graph", includeGraph ? "1" : "0");
          localStorage.setItem("rd4_shot_lap", lapMode);
        } catch (e) {}
        applyLapModeIfNeeded();
        document.removeEventListener("keydown", onKey);
        document.body.removeChild(overlay);
        _restoreShotFocus();
        resolve({
          style: "full",
          theme: theme,
          includeGraph: includeGraph,
          lapMode: lapMode,
        });
      });
      controls.appendChild(go);

      previewCol.appendChild(previewLabel);
      previewCol.appendChild(previewStage);
      previewCol.appendChild(previewHint);

      box.appendChild(controls);
      box.appendChild(previewCol);

      var mq = window.matchMedia("(max-width: 640px)");
      function layoutModal() {
        if (mq.matches) {
          box.style.gridTemplateColumns = "1fr";
        } else {
          box.style.gridTemplateColumns = "minmax(220px,260px) minmax(0,1fr)";
        }
      }
      layoutModal();
      if (mq.addEventListener) mq.addEventListener("change", layoutModal);

      overlay.appendChild(box);
      overlay.addEventListener("click", function (e) {
        if (e.target === overlay) closeModal();
      });
      document.addEventListener("keydown", onKey);
      document.body.appendChild(overlay);
      closeBtn.focus();
      refreshPreview();
    });
  }

  function runCapture(contentEl, shotOpts) {
    return loadHtml2Canvas().then(function (h2c) {
      var clone = buildDetailCaptureRoot(contentEl, shotOpts);
      var isSocial = !!(
        clone &&
        clone.classList &&
        clone.classList.contains("rd4-social")
      );
      var isSimple = !!(
        clone &&
        clone.classList &&
        clone.classList.contains("rd4-simple")
      );
      var captureWidth = isSocial ? 1080 : isSimple ? 360 : 540;
      var bg = isSimple
        ? null
        : isSocial
          ? shotOpts.theme === "light"
            ? "#f8f6f1"
            : "#0a0a0a"
          : "#ffffff";

      var host = document.createElement("div");
      host.className =
        "dp-screenshot-capture" +
        (isSocial ? " dp-screenshot-capture--share" : "") +
        (isSimple ? " dp-screenshot-capture--simple" : "");
      host.setAttribute("aria-hidden", "true");
      host.style.cssText =
        "position:fixed;left:-10000px;top:0;width:" +
        (isSimple ? "max-content" : captureWidth + "px") +
        ";background:transparent;padding:0;box-sizing:border-box;pointer-events:none;";

      host.appendChild(clone);
      document.body.appendChild(host);

      if (isSimple) {
        var fitted = Math.ceil(clone.getBoundingClientRect().width);
        if (fitted > 40) {
          captureWidth = fitted + 4;
          host.style.width = captureWidth + "px";
        }
      }

      var overflowPatches = expandScreenshotOverflow(clone);

      return h2c(host, {
        backgroundColor: bg,
        scale: 2,
        logging: false,
        useCORS: true,
        width: captureWidth,
        windowWidth: captureWidth,
      })
        .then(function (canvas) {
          return new Promise(function (resolve, reject) {
            canvas.toBlob(function (blob) {
              if (!blob) {
                reject(new Error("empty blob"));
                return;
              }
              resolve(blob);
            }, "image/png");
          });
        })
        .then(function (blob) {
          var url = URL.createObjectURL(blob);
          var link = document.createElement("a");
          link.href = url;
          link.download = screenshotFilename();
          document.body.appendChild(link);
          link.click();
          link.remove();
          URL.revokeObjectURL(url);
          notify("Workout saved as image");
        })
        .finally(function () {
          restoreScreenshotOverflow(overflowPatches);
          if (host.parentNode) host.parentNode.removeChild(host);
        });
    });
  }

  function capture(contentEl, opts) {
    opts = opts || {};
    if (_busy) return;
    if (!contentEl || !contentEl.querySelector(".rd4-stack")) {
      notify("Nothing to capture yet.");
      return;
    }
    _busy = true;
    _ctx.workout = opts.workout || {};
    _ctx.full = opts.full || null;
    _ctx.toast = opts.toast || null;

    promptScreenshotOptions(contentEl)
      .then(function (shotOpts) {
        if (!shotOpts) {
          _busy = false;
          return;
        }
        requestAnimationFrame(function () {
          requestAnimationFrame(function () {
            runCapture(contentEl, shotOpts)
              .catch(function (err) {
                console.error("detail screenshot failed", err);
                notify("Could not save image. Try again.");
              })
              .finally(function () {
                _busy = false;
              });
          });
        });
      })
      .catch(function () {
        _busy = false;
      });
  }

  global.RunScreenshot = { capture: capture };
})(window);
;/* --- /js/lib/inline-confirm.js --- */
/* #2114 Inline confirm row. Replaces window.confirm / window.prompt on the Training screens.
   V2InlineConfirm.ask(host, { message, yes, no, input, danger }, onYes(value)) */
(function () {
  'use strict';
  function css() {
    if (document.getElementById('v2-inline-confirm-css')) return;
    var st = document.createElement('style');
    st.id = 'v2-inline-confirm-css';
    st.textContent = '.v2-inline-confirm{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:13px;font-weight:600;padding:8px 0;width:100%}';
    document.head.appendChild(st);
  }

  function ask(host, opts, onYes) {
    if (!host) return null;
    css();
    var old = host.querySelector('.v2-inline-confirm');
    if (old) old.remove();
    var row = document.createElement('div');
    row.className = 'v2-inline-confirm';
    row.setAttribute('role', 'alert');
    var msg = document.createElement('span');
    msg.textContent = opts.message || 'Are you sure?';
    row.appendChild(msg);
    var inp = null;
    if (opts.input != null) {
      inp = document.createElement('input');
      inp.className = 'rv-input';
      inp.setAttribute('aria-label', opts.message || 'Value');
      inp.value = opts.input;
      row.appendChild(inp);
    }
    var yes = document.createElement('button');
    yes.type = 'button';
    yes.className = 'rv-btn ' + (opts.danger === false ? 'rv-btn--primary' : 'rv-btn--danger');
    yes.setAttribute('data-ic', 'yes');
    yes.textContent = opts.yes || 'Yes';
    var no = document.createElement('button');
    no.type = 'button';
    no.className = 'rv-btn rv-btn--secondary';
    no.setAttribute('data-ic', 'no');
    no.textContent = opts.no || 'Keep';
    row.appendChild(yes);
    row.appendChild(no);
    yes.onclick = function () { var v = inp ? inp.value.trim() : true; row.remove(); onYes(v); };
    no.onclick = function () { row.remove(); if (opts.onNo) opts.onNo(); };
    host.appendChild(row);
    (inp || no).focus();
    return row;
  }
  window.V2InlineConfirm = { ask: ask };
})();
;/* --- /js/v2-strength-drawer.js --- */
(function (global) {
  'use strict';

  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  // Kept so the planned-session editor can detect that logged edits delegate here.
  var MODE_KEY = 'v2-strength-editor-mode';
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var RPE_LABELS = { 1: 'Very easy', 2: 'Easy', 3: 'Light', 4: 'Moderate', 5: 'Steady', 6: 'Firm', 7: 'Hard', 8: 'Very hard', 9: 'Near max', 10: 'Max' };
  var dryTimer = null;
  var dirty = false;
  var state = {
    workout: null,
    detail: null,
    exercises: [],     // [{name, section_id, section_format, sets:[{reps, kg, rest}]}]
    advanced: false,
    jsonText: '[]',
    jsonError: null,
    dry: null,
    versions: [],
    viewOnly: false,
    plannedId: null,
    library: [],
    suggestion: [],
    loading: false,
  };

  // ── helpers ────────────────────────────────────────────────────────────────
  function els() {
    return {
      backdrop: document.getElementById('v2-drawer-backdrop'),
      drawer: document.getElementById('v2-drawer'),
      body: document.getElementById('v2-drawer-body'),
    };
  }

  function toast(msg) {
    var el = document.getElementById('v2-toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('is-visible');
    setTimeout(function () { el.classList.remove('is-visible'); }, 2800);
  }

  function fmtDate(iso) {
    var p = String(iso || '').split('-');
    if (p.length !== 3) return iso || '';
    return parseInt(p[2], 10) + ' ' + MONTHS[+p[1] - 1] + ' ' + p[0];
  }

  function parseDate(txt) {
    var t = String(txt || '').trim();
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(t);
    if (m) return t;
    m = /^(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{4})$/.exec(t);
    if (!m) return null;
    var mi = MONTHS.indexOf(m[2].charAt(0).toUpperCase() + m[2].slice(1, 3).toLowerCase());
    if (mi < 0) return null;
    return m[3] + '-' + ('0' + (mi + 1)).slice(-2) + '-' + ('0' + parseInt(m[1], 10)).slice(-2);
  }

  function fmtDur(sec) {
    if (!sec) return '—';
    return Math.round(sec / 60) + ' min';
  }

  function fmtKg(n) {
    if (n == null || isNaN(n)) return '—';
    return Math.round(Number(n)).toLocaleString('en-US') + ' kg';
  }

  function skeleton() {
    return '<div class="v3-str-skel" aria-busy="true" aria-label="Loading session">' +
      '<div class="v3-str-skel-bar" style="width:55%"></div>' +
      '<div class="v3-str-skel-tiles"><i></i><i></i><i></i><i></i></div>' +
      '<div class="v3-str-skel-bar"></div><div class="v3-str-skel-bar"></div></div>';
  }

  function showDrawer() {
    var e = els();
    if (e.backdrop) { e.backdrop.hidden = false; e.backdrop.classList.add('is-open'); }
    if (e.drawer) { e.drawer.hidden = false; e.drawer.classList.add('is-open'); }
    if (global.A11y && e.drawer) global.A11y.open(e.drawer, { onClose: close, canClose: function () { return !document.querySelector('.v2-inline-confirm'); } });
  }

  var discardOk = false;

  function close() {
    if (dirty && !discardOk) {
      var fb = document.querySelector('.rv-drawer-foot');
      if (fb && global.V2InlineConfirm) {
        global.V2InlineConfirm.ask(fb, { message: 'Discard unsaved changes?', yes: 'Discard', no: 'Keep editing' }, function () { discardOk = true; close(); discardOk = false; });
        return;
      }
    }
    var e = els();
    if (e.drawer) { e.drawer.classList.remove('is-open'); e.drawer.hidden = true; }
    if (e.backdrop) { e.backdrop.classList.remove('is-open'); e.backdrop.hidden = true; }
    if (global.A11y && e.drawer) global.A11y.close(e.drawer);
    dirty = false;
  }

  function markDirty() {
    dirty = true;
    var save = document.getElementById('v2-str-save');
    if (save) save.disabled = !canSave();
  }

  // ── exercise model ─────────────────────────────────────────────────────────
  function toModel(list) {
    return (list || []).map(function (ex) {
      var sets = Array.isArray(ex.sets) ? ex.sets : [];
      return {
        name: ex.name || '',
        section_id: ex.section_id != null ? ex.section_id : null,
        section_format: ex.section_format || null,
        pair_label: ex.pair_label || null,
        sets: sets.map(function (s) {
          return { reps: s.reps != null ? s.reps : '', kg: s.kg != null ? s.kg : (s.weight != null ? s.weight : (s.weight_kg != null ? s.weight_kg : '')), rest: s.rest != null ? s.rest : '' };
        }),
      };
    });
  }

  function toPayload() {
    var out = [];
    state.exercises.forEach(function (ex) {
      var name = (ex.name || '').trim();
      if (!name) return;
      var o = { name: name, sets: [] };
      if (ex.section_id != null && ex.section_format) {
        o.section_id = ex.section_id; o.section_format = ex.section_format;
        if (ex.pair_label) o.pair_label = ex.pair_label;
      }
      ex.sets.forEach(function (s) {
        var reps = String(s.reps).trim();
        if (reps === '') return;
        var set = { reps: /^\d+$/.test(reps) ? parseInt(reps, 10) : reps };
        var kg = s.kg === '' || s.kg == null ? 0 : Number(s.kg);
        set = { kg: isNaN(kg) ? 0 : kg, reps: set.reps };
        if (s.rest !== '' && s.rest != null && !isNaN(Number(s.rest))) set.rest = Math.round(Number(s.rest));
        o.sets.push(set);
      });
      out.push(o);
    });
    return out;
  }

  function canSave() {
    if (!dirty) return false;
    var w = state.workout || {};
    if (!(w.name || '').trim()) return false;
    if (state.advanced && state.jsonError) return false;
    return true;
  }

  function renumberSections() {
    // Contiguous exercises that share a section_id are a superset; singles are straight.
    var counts = {};
    state.exercises.forEach(function (ex) { if (ex.section_id != null) counts[ex.section_id] = (counts[ex.section_id] || 0) + 1; });
    var pair = {};
    state.exercises.forEach(function (ex) {
      if (ex.section_id != null && counts[ex.section_id] < 2) { ex.section_id = null; ex.section_format = null; ex.pair_label = null; }
    });
    state.exercises.forEach(function (ex) {
      if (ex.section_id == null) return;
      pair[ex.section_id] = (pair[ex.section_id] || 0) + 1;
      ex.pair_label = 'A' + pair[ex.section_id];
    });
  }

  function groupWithPrevious(i) {
    if (i < 1) return;
    var a = state.exercises[i - 1], b = state.exercises[i];
    if (b.section_id != null && b.section_id === a.section_id) {
      // Ungroup this one.
      b.section_id = null; b.section_format = null;
    } else {
      var sid = a.section_id != null ? a.section_id : (Date.now() % 100000);
      a.section_id = sid; a.section_format = 'superset';
      b.section_id = sid; b.section_format = 'superset';
    }
    renumberSections();
  }

  // ── live TSS preview ───────────────────────────────────────────────────────
  function scheduleDry() {
    if (dryTimer) clearTimeout(dryTimer);
    dryTimer = setTimeout(runDry, 350);
  }

  function runDry() {
    var w = state.workout || {};
    var ex = toPayload();
    if (!ex.length) { state.dry = null; paintPreview(); return Promise.resolve(); }
    var body = {
      exercises: ex,
      duration_seconds: w.duration_seconds || null,
      session_effort: w.session_effort || null,
      strength_tss_method: w.strength_tss_method || null,
    };
    if (w.id) body.workout_id = w.id; else body.workout_date = w.workout_date;
    return fetch('/api/sessions/dry-run', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
      body: JSON.stringify(body),
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      state.dry = d; paintPreview();
    }).catch(function () { state.dry = null; paintPreview(); });
  }

  function previewHtml() {
    var d = state.dry, w = state.workout || {};
    if (!d) return '<span class="v3-str-prev-muted">Add a set to preview TSS</span>';
    var old = w.tss != null ? Math.round(w.tss) : null;
    var nu = d.session_tss != null ? Math.round(d.session_tss) : '—';
    return '<span>TSS' + (old != null && old !== nu ? ' <s>' + esc(String(old)) + '</s> →' : '') +
      ' <strong>' + esc(String(nu)) + '</strong></span>' +
      (d.week_tss_total != null ? '<span class="v3-str-prev-muted">Week ' + esc(String(Math.round(d.week_tss_total))) +
        (d.week_target_tss != null ? ' / ' + esc(String(Math.round(d.week_target_tss))) : '') + '</span>' : '');
  }

  function paintPreview() {
    var host = document.getElementById('v2-str-preview');
    if (host) host.innerHTML = previewHtml();
  }

  // ── editor ─────────────────────────────────────────────────────────────────
  function setRow(ei, si, s) {
    return '<div class="v3-str-set" data-ei="' + ei + '" data-si="' + si + '">' +
      '<span class="v3-str-set-n">' + (si + 1) + '</span>' +
      '<label><span>Reps</span><input inputmode="numeric" data-f="reps" value="' + esc(String(s.reps)) + '"></label>' +
      '<label><span>kg</span><input inputmode="decimal" data-f="kg" value="' + esc(String(s.kg)) + '"></label>' +
      '<label><span>Rest s</span><input inputmode="numeric" data-f="rest" value="' + esc(String(s.rest)) + '"></label>' +
      '<button type="button" class="rv-btn rv-btn--icon" data-rm-set aria-label="Remove set ' + (si + 1) + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>';
  }

  function exerciseCard(ex, ei) {
    var grouped = ex.section_id != null && ex.section_format === 'superset';
    return '<div class="v3-str-excard' + (grouped ? ' is-superset' : '') + '" draggable="true" data-ei="' + ei + '">' +
      '<div class="v3-str-exhead"><span class="v3-str-grip" aria-hidden="true">⋮⋮</span>' +
      (grouped ? '<span class="v3-str-superset-tag">' + esc(ex.pair_label || 'Superset') + '</span>' : '') +
      '<strong>' + esc(ex.name) + '</strong><span class="v3-str-spacer"></span>' +
      (ei > 0 ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-group="' + ei + '">' + (grouped && state.exercises[ei - 1].section_id === ex.section_id ? 'Ungroup' : 'Group') + '</button>' : '') +
      '<button type="button" class="rv-btn rv-btn--icon" data-rm-ex="' + ei + '" aria-label="Remove ' + esc(ex.name) + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      ex.sets.map(function (s, si) { return setRow(ei, si, s); }).join('') +
      '<div class="v3-str-setbtns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-add-set="' + ei + '">Add set</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-dup-set="' + ei + '"' + (ex.sets.length ? '' : ' disabled') + '>Duplicate last set</button></div></div>';
  }

  function renderEdit() {
    var w = state.workout || {};
    var cur = w.session_effort || 7;
    var rpeOpts = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (n) {
      return '<option value="' + n + '"' + (n === cur ? ' selected' : '') + '>' + n + ' · ' + RPE_LABELS[n] + '</option>';
    }).join('');
    var advanced = state.advanced
      ? '<textarea id="v2-str-json" class="rv-json-editor" rows="12" spellcheck="false">' + esc(state.jsonText) + '</textarea>' +
        (state.jsonError ? '<p class="rv-section-state" role="alert">' + esc(state.jsonError) + '</p>' : '')
      : '';
    return (
      '<header class="rv-drawer-head"><h2 id="v2-drawer-title">' + esc(w.id ? 'Edit session' : 'New strength session') + '</h2>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-str-close">Close</button></header>' +
      '<div class="v3-str-preview" id="v2-str-preview">' + previewHtml() + '</div>' +
      '<section class="v3-str-card v3-str-fields">' +
      '<label class="v3-str-field v3-str-field--wide"><span>Name</span><input id="v2-str-name" value="' + esc(w.name || 'Strength session') + '"></label>' +
      '<label class="v3-str-field"><span>Date</span><input id="v2-str-date" value="' + esc(fmtDate(w.workout_date)) + '" placeholder="1 Dec 2026"></label>' +
      '<label class="v3-str-field"><span>Duration (min)</span><input id="v2-str-dur" inputmode="numeric" value="' + esc(String(w.duration_seconds ? Math.round(w.duration_seconds / 60) : 52)) + '"></label>' +
      '<label class="v3-str-field"><span>RPE</span><select id="v2-str-rpe" class="v3-str-pill">' + rpeOpts + '</select></label>' +
      '</section>' +
      '<section class="v3-str-card"><h3>Exercises</h3>' +
      (state.suggestion.length && !state.exercises.length
        ? '<p class="v3-str-backfill">Notes name ' + esc(state.suggestion.join(', ')) + '. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v2-str-backfill">Turn notes into exercises</button></p>' : '') +
      '<div id="v2-str-exlist">' + state.exercises.map(exerciseCard).join('') + '</div>' +
      '<div class="v3-str-picker"><input id="v2-str-lib-q" placeholder="Search exercise library" autocomplete="off" role="combobox" aria-expanded="false">' +
      '<ul id="v2-str-lib-list" class="v3-str-lib" role="listbox" hidden></ul></div></section>' +
      '<label class="v3-str-card v3-str-field v3-str-field--wide"><span>Notes</span><textarea id="v2-str-notes" rows="2">' + esc(w.remarks || '') + '</textarea></label>' +
      '<details class="v3-str-card"' + (state.advanced ? ' open' : '') + ' id="v2-str-adv"><summary>Advanced</summary>' +
      '<p class="v3-str-sub">Raw exercise JSON. Edits here replace the form above.</p>' + advanced + '</details>' +
      '<footer class="rv-drawer-foot">' +
      '<button type="button" class="rv-btn rv-btn--primary" id="v2-str-save"' + (canSave() ? '' : ' disabled') + '>Save</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-str-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="v2-str-template"' + (state.exercises.length ? '' : ' disabled') + '>Save as template</button>' +
      (w.id ? '<button type="button" class="rv-btn rv-btn--danger" id="v2-str-del">Delete</button>' : '') +
      '</footer>'
    );
  }

  function syncJson() {
    state.jsonText = JSON.stringify(toPayload(), null, 2);
    state.jsonError = null;
  }

  function readFields() {
    var w = state.workout || (state.workout = {});
    var n = document.getElementById('v2-str-name');
    var d = document.getElementById('v2-str-date');
    var u = document.getElementById('v2-str-dur');
    var r = document.getElementById('v2-str-rpe');
    var no = document.getElementById('v2-str-notes');
    if (n) w.name = n.value;
    if (d) { var iso = parseDate(d.value); if (iso) w.workout_date = iso; }
    if (u) w.duration_seconds = (parseInt(u.value, 10) || 0) * 60;
    if (r) w.session_effort = parseInt(r.value, 10);
    if (no) w.remarks = no.value;
  }

  function rerenderEdit() {
    readFields();
    syncJson();
    var e = els();
    e.body.innerHTML = renderEdit();
    bindEdit();
    scheduleDry();
  }

  function bindEdit() {
    var e = els();
    var b = e.body;
    b.querySelector('#v2-str-close').onclick = close;
    b.querySelector('#v2-str-cancel').onclick = close;
    ['#v2-str-name', '#v2-str-date', '#v2-str-dur', '#v2-str-rpe', '#v2-str-notes'].forEach(function (sel) {
      var el = b.querySelector(sel);
      if (!el) return;
      el.addEventListener('input', function () { readFields(); markDirty(); scheduleDry(); });
      el.addEventListener('change', function () {
        readFields(); markDirty(); scheduleDry();
        if (sel === '#v2-str-date') el.value = fmtDate((state.workout || {}).workout_date);
      });
    });
    b.querySelectorAll('.v3-str-set input').forEach(function (inp) {
      inp.addEventListener('input', function () {
        var row = inp.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets[+row.getAttribute('data-si')][inp.getAttribute('data-f')] = inp.value;
        syncJson(); markDirty(); scheduleDry();
      });
    });
    function act(attr, fn) {
      b.querySelectorAll('[' + attr + ']').forEach(function (btn) {
        btn.onclick = function () { fn(parseInt(btn.getAttribute(attr), 10), btn); markDirty(); rerenderEdit(); markDirty(); };
      });
    }
    act('data-add-set', function (ei) { state.exercises[ei].sets.push({ reps: '', kg: '', rest: '' }); });
    act('data-dup-set', function (ei) {
      var s = state.exercises[ei].sets; if (s.length) s.push(Object.assign({}, s[s.length - 1]));
    });
    act('data-rm-set', function () {});
    b.querySelectorAll('[data-rm-set]').forEach(function (btn) {
      btn.onclick = function () {
        var row = btn.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets.splice(+row.getAttribute('data-si'), 1);
        rerenderEdit(); markDirty();
      };
    });
    act('data-rm-ex', function (ei) { state.exercises.splice(ei, 1); renumberSections(); });
    act('data-group', function (ei) { groupWithPrevious(ei); });

    // Drag to reorder / group: dropping a card onto another joins its superset.
    var dragFrom = null;
    b.querySelectorAll('.v3-str-excard').forEach(function (card) {
      card.addEventListener('dragstart', function (ev) {
        dragFrom = +card.getAttribute('data-ei');
        if (ev.dataTransfer) { ev.dataTransfer.effectAllowed = 'move'; ev.dataTransfer.setData('text/plain', String(dragFrom)); }
      });
      card.addEventListener('dragover', function (ev) { ev.preventDefault(); });
      card.addEventListener('drop', function (ev) {
        ev.preventDefault();
        var to = +card.getAttribute('data-ei');
        if (dragFrom == null || dragFrom === to) return;
        var moved = state.exercises.splice(dragFrom, 1)[0];
        state.exercises.splice(to, 0, moved);
        dragFrom = null;
        renumberSections();
        rerenderEdit(); markDirty();
      });
    });

    // Library picker with search.
    var q = b.querySelector('#v2-str-lib-q');
    var list = b.querySelector('#v2-str-lib-list');
    var searchTimer = null;
    function addExercise(name) {
      state.exercises.push({ name: name, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] });
      rerenderEdit(); markDirty();
    }
    function paintLib(rows, term) {
      var items = rows.map(function (r) {
        return '<li role="option" data-name="' + esc(r.name) + '">' + esc(r.name) + '</li>';
      });
      if (term && !rows.some(function (r) { return r.name.toLowerCase() === term.toLowerCase(); })) {
        items.push('<li role="option" data-name="' + esc(term) + '" class="v3-str-lib-custom">Add “' + esc(term) + '”</li>');
      }
      list.innerHTML = items.join('');
      list.hidden = !items.length;
      q.setAttribute('aria-expanded', items.length ? 'true' : 'false');
      list.querySelectorAll('li').forEach(function (li) {
        li.onmousedown = function (ev) { ev.preventDefault(); addExercise(li.getAttribute('data-name')); };
      });
    }
    if (q) {
      q.addEventListener('input', function () {
        var term = q.value.trim();
        if (searchTimer) clearTimeout(searchTimer);
        if (!term) { list.hidden = true; return; }
        searchTimer = setTimeout(function () {
          fetch('/api/exercises/library-search?q=' + encodeURIComponent(term), { credentials: 'include' })
            .then(function (r) { return r.ok ? r.json() : []; })
            .then(function (rows) { paintLib(rows, term); })
            .catch(function () { paintLib([], term); });
        }, 150);
      });
      q.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' && q.value.trim()) {
          ev.preventDefault();
          var first = list.querySelector('li');
          addExercise(first ? first.getAttribute('data-name') : q.value.trim());
        }
      });
    }

    // Advanced JSON toggle.
    var adv = b.querySelector('#v2-str-adv');
    if (adv) adv.addEventListener('toggle', function () {
      if (adv.open === state.advanced) return;
      state.advanced = adv.open;
      rerenderEdit();
    });
    var ta = b.querySelector('#v2-str-json');
    if (ta) ta.addEventListener('input', function () {
      state.jsonText = ta.value;
      try {
        var parsed = JSON.parse(ta.value);
        if (!Array.isArray(parsed)) throw new Error('Root must be a list of exercises.');
        state.exercises = toModel(parsed);
        state.jsonError = null;
        validateAdvanced(ta.value);
        scheduleDry();
      } catch (err) {
        state.jsonError = 'That isn’t valid exercise JSON yet.';
      }
      markDirty();
      var save = document.getElementById('v2-str-save');
      if (save) save.disabled = !canSave();
    });

    var bf = b.querySelector('#v2-str-backfill');
    if (bf) bf.onclick = applyBackfill;
    var save = b.querySelector('#v2-str-save');
    if (save) save.onclick = saveWorkout;
    var tmpl = b.querySelector('#v2-str-template');
    if (tmpl) tmpl.onclick = saveAsTemplate;
    var del = b.querySelector('#v2-str-del');
    if (del) del.onclick = deleteWorkout;
  }

  // Server-side check of hand-edited JSON (limits, set shapes) — Advanced only.
  var validateTimer = null;
  function validateAdvanced(text) {
    if (validateTimer) clearTimeout(validateTimer);
    validateTimer = setTimeout(function () {
      fetch('/api/sessions/validate-exercises', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify({ text: text }),
      }).then(function (r) { return r.json(); }).then(function (p) {
        if (!state.advanced || state.jsonText !== text) return;
        state.jsonError = p.valid ? null : ((p.errors && p.errors[0] && p.errors[0].message) || 'Invalid exercises');
        var save = document.getElementById('v2-str-save');
        if (save) save.disabled = !canSave();
        var host = document.getElementById('v2-str-adv');
        var old = host && host.querySelector('[role=alert]');
        if (old) old.remove();
        if (state.jsonError && host) host.insertAdjacentHTML('beforeend', '<p class="rv-section-state" role="alert">' + esc(state.jsonError) + '</p>');
      }).catch(function () {});
    }, 400);
  }

  function applyBackfill() {
    if (!state.suggestion.length) return;
    state.exercises = state.suggestion.map(function (n) {
      return { name: n, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] };
    });
    if (state.viewOnly) { state.viewOnly = false; }
    dirty = true;
    state.suggestion = [];
    showDrawer();
    rerenderEdit();
    markDirty();
  }

  function render() {
    var e = els();
    if (!e.body) return;
    e.body.innerHTML = renderEdit();
    bindEdit();
    scheduleDry();
  }

  function bindEdit() {
    var e = els();
    var b = e.body;
    b.querySelector('#v2-str-close').onclick = close;
    b.querySelector('#v2-str-cancel').onclick = close;
    ['#v2-str-name', '#v2-str-date', '#v2-str-dur', '#v2-str-rpe', '#v2-str-notes'].forEach(function (sel) {
      var el = b.querySelector(sel);
      if (!el) return;
      el.addEventListener('input', function () { readFields(); markDirty(); scheduleDry(); });
      el.addEventListener('change', function () {
        readFields(); markDirty(); scheduleDry();
        if (sel === '#v2-str-date') el.value = fmtDate((state.workout || {}).workout_date);
      });
    });
    b.querySelectorAll('.v3-str-set input').forEach(function (inp) {
      inp.addEventListener('input', function () {
        var row = inp.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets[+row.getAttribute('data-si')][inp.getAttribute('data-f')] = inp.value;
        syncJson(); markDirty(); scheduleDry();
      });
    });
    function act(attr, fn) {
      b.querySelectorAll('[' + attr + ']').forEach(function (btn) {
        btn.onclick = function () { fn(parseInt(btn.getAttribute(attr), 10), btn); markDirty(); rerenderEdit(); markDirty(); };
      });
    }
    act('data-add-set', function (ei) { state.exercises[ei].sets.push({ reps: '', kg: '', rest: '' }); });
    act('data-dup-set', function (ei) {
      var s = state.exercises[ei].sets; if (s.length) s.push(Object.assign({}, s[s.length - 1]));
    });
    act('data-rm-set', function () {});
    b.querySelectorAll('[data-rm-set]').forEach(function (btn) {
      btn.onclick = function () {
        var row = btn.closest('.v3-str-set');
        state.exercises[+row.getAttribute('data-ei')].sets.splice(+row.getAttribute('data-si'), 1);
        rerenderEdit(); markDirty();
      };
    });
    act('data-rm-ex', function (ei) { state.exercises.splice(ei, 1); renumberSections(); });
    act('data-group', function (ei) { groupWithPrevious(ei); });

    // Drag to reorder / group: dropping a card onto another joins its superset.
    var dragFrom = null;
    b.querySelectorAll('.v3-str-excard').forEach(function (card) {
      card.addEventListener('dragstart', function (ev) {
        dragFrom = +card.getAttribute('data-ei');
        if (ev.dataTransfer) { ev.dataTransfer.effectAllowed = 'move'; ev.dataTransfer.setData('text/plain', String(dragFrom)); }
      });
      card.addEventListener('dragover', function (ev) { ev.preventDefault(); });
      card.addEventListener('drop', function (ev) {
        ev.preventDefault();
        var to = +card.getAttribute('data-ei');
        if (dragFrom == null || dragFrom === to) return;
        var moved = state.exercises.splice(dragFrom, 1)[0];
        state.exercises.splice(to, 0, moved);
        dragFrom = null;
        renumberSections();
        rerenderEdit(); markDirty();
      });
    });

    // Library picker with search.
    var q = b.querySelector('#v2-str-lib-q');
    var list = b.querySelector('#v2-str-lib-list');
    var searchTimer = null;
    function addExercise(name) {
      state.exercises.push({ name: name, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] });
      rerenderEdit(); markDirty();
    }
    function paintLib(rows, term) {
      var items = rows.map(function (r) {
        return '<li role="option" data-name="' + esc(r.name) + '">' + esc(r.name) + '</li>';
      });
      if (term && !rows.some(function (r) { return r.name.toLowerCase() === term.toLowerCase(); })) {
        items.push('<li role="option" data-name="' + esc(term) + '" class="v3-str-lib-custom">Add “' + esc(term) + '”</li>');
      }
      list.innerHTML = items.join('');
      list.hidden = !items.length;
      q.setAttribute('aria-expanded', items.length ? 'true' : 'false');
      list.querySelectorAll('li').forEach(function (li) {
        li.onmousedown = function (ev) { ev.preventDefault(); addExercise(li.getAttribute('data-name')); };
      });
    }
    if (q) {
      q.addEventListener('input', function () {
        var term = q.value.trim();
        if (searchTimer) clearTimeout(searchTimer);
        if (!term) { list.hidden = true; return; }
        searchTimer = setTimeout(function () {
          fetch('/api/exercises/library-search?q=' + encodeURIComponent(term), { credentials: 'include' })
            .then(function (r) { return r.ok ? r.json() : []; })
            .then(function (rows) { paintLib(rows, term); })
            .catch(function () { paintLib([], term); });
        }, 150);
      });
      q.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' && q.value.trim()) {
          ev.preventDefault();
          var first = list.querySelector('li');
          addExercise(first ? first.getAttribute('data-name') : q.value.trim());
        }
      });
    }

    // Advanced JSON toggle.
    var adv = b.querySelector('#v2-str-adv');
    if (adv) adv.addEventListener('toggle', function () {
      if (adv.open === state.advanced) return;
      state.advanced = adv.open;
      rerenderEdit();
    });
    var ta = b.querySelector('#v2-str-json');
    if (ta) ta.addEventListener('input', function () {
      state.jsonText = ta.value;
      try {
        var parsed = JSON.parse(ta.value);
        if (!Array.isArray(parsed)) throw new Error('Root must be a list of exercises.');
        state.exercises = toModel(parsed);
        state.jsonError = null;
        validateAdvanced(ta.value);
        scheduleDry();
      } catch (err) {
        state.jsonError = 'That isn’t valid exercise JSON yet.';
      }
      markDirty();
      var save = document.getElementById('v2-str-save');
      if (save) save.disabled = !canSave();
    });

    var bf = b.querySelector('#v2-str-backfill');
    if (bf) bf.onclick = applyBackfill;
    var save = b.querySelector('#v2-str-save');
    if (save) save.onclick = saveWorkout;
    var tmpl = b.querySelector('#v2-str-template');
    if (tmpl) tmpl.onclick = saveAsTemplate;
    var del = b.querySelector('#v2-str-del');
    if (del) del.onclick = deleteWorkout;
  }

  // Server-side check of hand-edited JSON (limits, set shapes) — Advanced only.
  var validateTimer = null;
  function validateAdvanced(text) {
    if (validateTimer) clearTimeout(validateTimer);
    validateTimer = setTimeout(function () {
      fetch('/api/sessions/validate-exercises', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify({ text: text }),
      }).then(function (r) { return r.json(); }).then(function (p) {
        if (!state.advanced || state.jsonText !== text) return;
        state.jsonError = p.valid ? null : ((p.errors && p.errors[0] && p.errors[0].message) || 'Invalid exercises');
        var save = document.getElementById('v2-str-save');
        if (save) save.disabled = !canSave();
        var host = document.getElementById('v2-str-adv');
        var old = host && host.querySelector('[role=alert]');
        if (old) old.remove();
        if (state.jsonError && host) host.insertAdjacentHTML('beforeend', '<p class="rv-section-state" role="alert">' + esc(state.jsonError) + '</p>');
      }).catch(function () {});
    }, 400);
  }

  function applyBackfill() {
    if (!state.suggestion.length) return;
    state.exercises = state.suggestion.map(function (n) {
      return { name: n, section_id: null, section_format: null, sets: [{ reps: '', kg: '', rest: '' }] };
    });
    if (state.viewOnly) { state.viewOnly = false; }
    dirty = true;
    state.suggestion = [];
    showDrawer();
    rerenderEdit();
    markDirty();
  }

  function render() {
    var e = els();
    if (!e.body) return;
    e.body.innerHTML = renderEdit();
    bindEdit();
  }

  // ── persistence ────────────────────────────────────────────────────────────
  function saveAsTemplate() {
    readFields();
    if (!state.exercises.length) return;
    var w = state.workout || {};
    var fb = document.querySelector('.rv-drawer-foot');
    if (!state.templateName) {
      if (fb && global.V2InlineConfirm) {
        global.V2InlineConfirm.ask(fb, { message: 'Template name', input: w.name || 'My template', yes: 'Save', no: 'Cancel', danger: false }, function (v) {
          if (!v) return;
          state.templateName = v; saveAsTemplate(); state.templateName = null;
        });
      }
      return;
    }
    var name = state.templateName;
    if (!name) return;
    var csrf = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    csrf('/api/workout-templates', {
      method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name, exercises: toPayload(), session_type: 'strength', tss_estimate: w.tss != null ? w.tss : null }),
    }).then(function (r) { if (!r.ok) throw new Error('fail'); return r.json(); })
      .then(function (data) {
        if (data && data.id) {
          csrf('/api/workout-templates/' + encodeURIComponent(data.id) + '/touch', { method: 'POST', credentials: 'include' }).catch(function () {});
        }
        toast('Template saved');
      }).catch(function () { toast('Could not save template'); });
  }

  function patchBody() {
    var w = state.workout || {};
    return {
      name: (w.name || '').trim(),
      duration_seconds: w.duration_seconds || 0,
      session_effort: w.session_effort,
      remarks: w.remarks || '',
      exercises_json: toPayload(),
    };
  }

  function saveWorkout() {
    readFields();
    if (!canSave()) return;
    var w = state.workout || {};
    var isNew = !w.id;
    var saveBtn = document.getElementById('v2-str-save');
    if (saveBtn) saveBtn.disabled = true;
    if (isNew) {
      var postBody = patchBody();
      postBody.workout_date = w.workout_date;
      postBody.workout_type = w.workout_type || 'strength';
      var plannedId = state.plannedId || w.planned_id;
      return fetch('/api/workouts', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify(postBody),
      }).then(function (r) { if (!r.ok) throw new Error('Save failed'); return r.json(); })
        .then(function (nw) {
          if (!plannedId) return nw;
          return fetch('/api/planned-sessions/' + encodeURIComponent(plannedId) + '/match', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
            body: JSON.stringify({ workout_id: nw.id }),
          }).then(function () { return nw; });
        }).then(function (nw) {
          dirty = false; state.plannedId = null;
          toast('Saved');
          close();
          if (global.V2TrainingLogReload) global.V2TrainingLogReload();
          showSaved(nw.id);
        }).catch(function () { toast('Save failed'); if (saveBtn) saveBtn.disabled = false; });
    }
    return fetch('/api/workouts/' + w.id, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
      body: JSON.stringify(patchBody()),
    }).then(function (r) { if (!r.ok) throw new Error('Save failed'); return r.json(); })
      .then(function (nw) {
        dirty = false;
        toast('Saved');
        if (global.V2TrainingLogReload) global.V2TrainingLogReload();
        showSaved(nw.id);
      }).catch(function () { toast('Save failed'); if (saveBtn) saveBtn.disabled = false; });
  }

  function deleteWorkout() {
    if (!state.workout || !state.workout.id) return;
    if (!state.deleteOk) {
      var fb = document.querySelector('.rv-drawer-foot');
      if (fb && global.V2InlineConfirm) {
        global.V2InlineConfirm.ask(fb, { message: 'Delete this session?', yes: 'Delete', no: 'Keep' }, function () { state.deleteOk = true; deleteWorkout(); state.deleteOk = false; });
      }
      return;
    }
    fetch('/api/workouts/' + state.workout.id, { method: 'DELETE', credentials: 'include' }).then(function () {
      dirty = false;
      close();
      if (global.V2TrainingLogReload) global.V2TrainingLogReload();
    });
  }

  function loadWorkout(id) {
    return fetch('/api/workouts/' + id, { credentials: 'include' }).then(function (r) {
      if (!r.ok) throw new Error('load');
      return r.json();
    });
  }

  // After a save, hand back to the one session drawer (#2102).
  function showSaved(id) {
    if (global.V2SessionDrawer) global.V2SessionDrawer.open({ workoutId: id, kind: 'strength' });
  }

  function openEdit(idOrNull, defaults) {
    state.viewOnly = false;
    dirty = false;
    state.plannedId = null;
    state.advanced = false;
    state.dry = null;
    state.suggestion = [];
    showDrawer();
    var e = els();
    if (e.body) e.body.innerHTML = skeleton();
    if (idOrNull) {
      return loadWorkout(idOrNull).then(function (w) {
        state.workout = w;
        state.detail = w.strength_detail || null;
        state.suggestion = w.notes_exercise_suggestion || [];
        state.viewOnly = false;
        var src = (w.exercises_json && w.exercises_json.length) ? w.exercises_json
          : ((state.detail && state.detail.groups) || []).reduce(function (acc, g) {
            return acc.concat(g.exercises.map(function (c) { return { name: c.name, sets: c.sets, section_id: c.section_id, section_format: c.section_format, pair_label: c.pair_label }; }));
          }, []);
        state.exercises = toModel(src);
        syncJson();
        render();
        scheduleDry();
      }).catch(function () { toast('Could not load this session'); close(); });
    }
    state.workout = defaults || { name: 'Strength session', workout_date: global.AppCommon.todayISO(), session_effort: 7, duration_seconds: 52 * 60 };
    state.plannedId = defaults && defaults.planned_id ? defaults.planned_id : null;
    state.exercises = toModel(defaults && defaults.exercises_json ? defaults.exercises_json : []);
    syncJson();
    render();
    scheduleDry();
    return Promise.resolve();
  }

  global.V2StrengthDrawer = {
    openEdit: openEdit,
    close: close,
    MODE_KEY: MODE_KEY,
    isStrengthType: function (t) {
      t = (t || '').toLowerCase();
      return t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0 || t.indexOf('plyo') >= 0 || t.indexOf('mobility') >= 0;
    },
    // Exposed for tests / the phone Gym tab so both build the same structure.
    _toPayload: function (exercises) { state.exercises = toModel(exercises); return toPayload(); },
  };
})(window);
;/* --- /js/lib/csrf-fetch.js --- */
// CSRF-aware fetch + sendJSON + /api/auth/me (revamp pages; subset of nav.js).
(function () {
  "use strict";
  if (window._csrfFetchPatched) return;
  window._csrfFetchPatched = true;
  var _origFetch = window.fetch.bind(window);
  var _csrfBootstrap = null;

  function _readCsrfCookie() {
    var match = document.cookie.match(/(?:^|;\s*)csrf-token=([^;]*)/);
    return match ? decodeURIComponent(match[1]) : null;
  }

  function _writeCsrfCookie(token) {
    if (!token) return;
    var secure = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie =
      "csrf-token=" + encodeURIComponent(token) + "; Path=/; SameSite=Lax" + secure;
  }

  function _fetchCsrfToken() {
    return _origFetch("/api/csrf-token", { credentials: "same-origin" })
      .then(function (res) {
        if (!res.ok) return _readCsrfCookie();
        return res.json().then(function (body) {
          var token = (body && body.csrf_token) || _readCsrfCookie();
          if (token) _writeCsrfCookie(token);
          return _readCsrfCookie();
        });
      })
      .catch(function () {
        return _readCsrfCookie();
      });
  }

  function ensureCsrfReady() {
    var cookie = _readCsrfCookie();
    if (cookie) return Promise.resolve(cookie);
    if (!_csrfBootstrap) {
      _csrfBootstrap = _fetchCsrfToken().finally(function () {
        _csrfBootstrap = null;
      });
    }
    return _csrfBootstrap.then(function (token) {
      return token || _readCsrfCookie();
    });
  }

  function _attachCsrfHeader(opts, token) {
    if (!token) return opts;
    var headers = opts.headers || {};
    if (headers instanceof Headers) {
      headers = new Headers(headers);
      headers.set("X-CSRF-Token", token);
    } else {
      headers = Object.assign({}, headers, { "X-CSRF-Token": token });
    }
    return Object.assign({}, opts, { headers: headers, credentials: "same-origin" });
  }

  window.fetch = function (url, opts) {
    opts = opts || {};
    var method = (opts.method || "GET").toUpperCase();
    if (method === "POST" || method === "PATCH" || method === "DELETE" || method === "PUT") {
      return ensureCsrfReady().then(function (token) {
        return _origFetch(url, _attachCsrfHeader(opts, token || _readCsrfCookie()));
      });
    }
    return _origFetch(url, opts);
  };

  window.ensureCsrfReady = ensureCsrfReady;
  ensureCsrfReady().catch(function () {});

  window.sendJSON = function (method, url, body) {
    return fetch(url, {
      method: method,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: body == null ? undefined : JSON.stringify(body),
    }).then(function (r) {
      return r.json().then(function (data) {
        if (!r.ok) {
          var d = data && data.detail;
          var msg = "HTTP " + r.status;
          if (Array.isArray(d) && d.length) msg = d[0].msg || msg;
          else if (d && typeof d === "object") msg = d.error || msg;
          else if (d) msg = d;
          throw new Error(msg);
        }
        return data;
      });
    });
  };

  var _currentUserPromise = null;
  window.fetchCurrentUser = function () {
    if (_currentUserPromise) return _currentUserPromise;
    _currentUserPromise = ensureCsrfReady()
      .then(function () {
        return fetch("/api/auth/me", { credentials: "same-origin" });
      })
      .then(function (res) {
        if (res.status === 401 || res.status === 403) return null;
        if (!res.ok) throw new Error("auth/me error " + res.status);
        return res.json();
      });
    return _currentUserPromise;
  };
})();
;/* --- /js/revamp-ui.js --- */
(function () {
  "use strict";

  var lastFocus = null;

  function openDrawer(trigger) {
    var backdrop = document.getElementById("rv-drawer-backdrop");
    var drawer = document.getElementById("rv-drawer");
    if (!backdrop || !drawer) return;
    lastFocus = trigger || document.activeElement;
    backdrop.classList.add("is-open");
    drawer.classList.add("is-open");
    drawer.setAttribute("aria-hidden", "false");
    var closeBtn = drawer.querySelector("[data-rv-drawer-close]");
    if (closeBtn) closeBtn.focus();
  }

  function closeDrawer() {
    var backdrop = document.getElementById("rv-drawer-backdrop");
    var drawer = document.getElementById("rv-drawer");
    if (!backdrop || !drawer) return;
    backdrop.classList.remove("is-open");
    drawer.classList.remove("is-open");
    drawer.setAttribute("aria-hidden", "true");
    if (lastFocus && typeof lastFocus.focus === "function") {
      lastFocus.focus();
    }
  }

  function showToast(message) {
    var el = document.getElementById("rv-toast");
    if (!el) return;
    el.textContent = message;
    if (window.A11y && /fail|error|couldn|could not|can.t|unable/i.test(String(message))) window.A11y.announce(message, { assertive: true });
    el.classList.add("is-visible");
    window.setTimeout(function () {
      el.classList.remove("is-visible");
    }, 2800);
  }

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      closeDrawer();
    }
  });

  document.addEventListener("click", function (ev) {
    var openBtn = ev.target.closest("[data-rv-drawer-open]");
    if (openBtn) {
      ev.preventDefault();
      openDrawer(openBtn);
      return;
    }
    if (ev.target.closest("[data-rv-drawer-close]") || ev.target.id === "rv-drawer-backdrop") {
      closeDrawer();
    }
    var toastBtn = ev.target.closest("[data-rv-toast]");
    if (toastBtn) {
      showToast(toastBtn.getAttribute("data-rv-toast") || "Saved");
    }
  });

  function initAdminTab() {
    var tab = document.getElementById("rv-admin-tab");
    if (!tab) return;
    if (tab.querySelector('[aria-current="page"]')) {
      tab.hidden = false;
      return;
    }
    var me = window.fetchCurrentUser
      ? window.fetchCurrentUser()
      : fetch("/api/auth/me", { credentials: "same-origin" }).then(function (r) {
          return r.ok ? r.json() : null;
        });
    me.then(function (u) {
      if (u && u.can_open_admin) tab.hidden = false;
    }).catch(function () {});
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAdminTab);
  } else {
    initAdminTab();
  }

  window.RevampUI = { openDrawer: openDrawer, closeDrawer: closeDrawer, showToast: showToast, initAdminTab: initAdminTab };
})();
;/* --- /js/v2-nav.js --- */
// Shared primary nav for revamp pages + Settings gear with sync ring.
(function () {
  "use strict";

  var GEAR_SVG =
    '<svg class="rv-settings-gear" viewBox="0 0 24 24" fill="none" aria-hidden="true">' +
    '<path d="M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z" stroke="currentColor" stroke-width="1.8"/>' +
    '<path d="M19.4 13a7.8 7.8 0 0 0 .1-2l2-1.2-2-3.4-2.3.7a8 8 0 0 0-1.7-1L15 4h-4l-.5 2.1a8 8 0 0 0-1.7 1l-2.3-.7-2 3.4 2 1.2a7.8 7.8 0 0 0 0 2l-2 1.2 2 3.4 2.3-.7a8 8 0 0 0 1.7 1L11 20h4l.5-2.1a8 8 0 0 0 1.7-1l2.3.7 2-3.4-2-1.2Z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/>' +
    "</svg>";

  function currentArea() {
    var p = window.location.pathname || "";
    if (p.indexOf("/v2/home") === 0 || p === "/v2/home") return "home";
    if (p.indexOf("/v2/training") === 0) return "training";
    if (p.indexOf("/v2/performance") === 0) return "performance";
    if (p.indexOf("/v2/settings") === 0) return "settings";
    return "";
  }

  function renderNav(host) {
    var invert = host.getAttribute("data-rv-nav-invert") != null;
    var area = currentArea();
    var ulClass = "rv-tabnav" + (invert ? " rv-tabnav--invert" : "");

    function tab(href, label, key) {
      var on = area === key;
      return (
        "<li><a class=\"rv-tab" + (on ? " on" : "") + "\" href=\"" + href + "\"" +
        (on ? ' aria-current="page"' : "") + ">" + label + "</a></li>"
      );
    }

    var settingsOn = area === "settings";
    var html =
      "<ul class=\"" + ulClass + "\">" +
      tab("/v2/home", "Home", "home") +
      tab("/v2/training/plan", "Training", "training") +
      tab("/v2/performance", "Performance", "performance") +
      '<li id="rv-admin-tab" hidden><a class="rv-tab" href="/v2/training/admin">Admin <span class="rv-admin-badge">ADMINS ONLY</span></a></li>' +
      '<li class="rv-tabnav-divider" aria-hidden="true"></li>' +
      '<li class="rv-nav-util">' +
      '<button type="button" class="rv-tab rv-tab--util rv-sync-gear' + (settingsOn ? " on" : "") +
      '" id="rv-sync-gear" aria-haspopup="dialog" aria-expanded="false" aria-controls="rv-sync-pop"' +
      ' aria-label="Settings" title="Settings">' + GEAR_SVG + "</button></li>" +
      "</ul>";

    host.innerHTML = html;

    if (window.V2SyncStatus) {
      if (typeof window.V2SyncStatus.paint === "function" && window.V2SyncStatus.lastDetail()) {
        window.V2SyncStatus.paint(window.V2SyncStatus.lastDetail());
      } else if (typeof window.V2SyncStatus.poll === "function") {
        window.V2SyncStatus.poll();
      }
    } else {
      fetch("/api/sync/status", { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          var btn = document.getElementById("rv-sync-gear");
          if (!btn || !data) return;
          var overall = data.overall || "ok";
          var label = data.overall_label || "Settings";
          btn.className = "rv-tab rv-tab--util rv-sync-gear rv-sync-gear--" + overall +
            (settingsOn ? " on" : "");
          btn.setAttribute("aria-label", label);
          btn.title = label;
        })
        .catch(function () {});
    }

    var adminTab = document.getElementById("rv-admin-tab");
    if (adminTab && window.fetchCurrentUser) {
      if (adminTab.querySelector('[aria-current="page"]')) {
        adminTab.hidden = false;
        return;
      }
      window.fetchCurrentUser()
        .then(function (u) {
          if (u && u.can_open_admin) adminTab.hidden = false;
        })
        .catch(function () {});
    }
  }

  function ensurePwaMeta() {
    if (!document.querySelector('link[rel="manifest"]')) {
      var man = document.createElement("link");
      man.rel = "manifest";
      man.href = "/manifest.webmanifest";
      document.head.appendChild(man);
    }
    if (!document.querySelector('meta[name="theme-color"]')) {
      var theme = document.createElement("meta");
      theme.name = "theme-color";
      theme.content = "#1f3b8a";
      document.head.appendChild(theme);
    }
    if (!document.querySelector('link[rel="apple-touch-icon"]')) {
      var icon = document.createElement("link");
      icon.rel = "apple-touch-icon";
      icon.href = "/icons/icon-192.png";
      document.head.appendChild(icon);
    }
  }

  function init() {
    ensurePwaMeta();
    var host = document.getElementById("rv-primary-nav");
    if (host) renderNav(host);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
;/* --- /js/lib/race-link.js --- */
/* #2186: the ONE place that decides where a race card goes, and the only place that builds the Season race URL.
   A race with a linked run opens the shared session drawer; a race with no run yet opens Season. */
(function (global) {
  'use strict';
  function seasonHref(raceId) {
    return '/v2/performance?tab=season' + (raceId ? '&race=' + encodeURIComponent(raceId) : '');
  }
  /* o: {raceId, workoutId, date, sameDay}. Returns 'drawer' or 'season'. */
  function open(o) {
    o = o || {};
    if (o.workoutId && global.V2SessionDrawer) {
      global.V2SessionDrawer.open({ workoutId: o.workoutId, kind: 'race', raceId: o.raceId || null, date: o.date, sameDay: o.sameDay, onSaved: o.onSaved, runIds: o.runIds || [], weekStart: o.weekStart, card: o.card });
      return 'drawer';
    }
    global.location.href = seasonHref(o.raceId);
    return 'season';
  }
  global.RaceLink = { seasonHref: seasonHref, open: open };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/lib/session-card.js --- */
/* #2099 one session card for Training > Week, the Log calendar and the phone Week tab.
   Mock: docs/revamp/mocks/v3/TrainingWeekStates.dc.html (section 1).
   States: done | partial | planned | draft | race | missed | skipped | unplanned | instead_of. */
(function (global) {
  'use strict';
  function esc(s) { return global.AppCommon.escapeHtml(s == null ? '' : s); }
  var SRC = {
    coach: ['Coach', 'Coach plan'], mine: ['Mine', 'My plan'], user: ['Mine', 'My plan'],
    strava: ['Strava', 'Synced from Strava'], stryd: ['Stryd', 'Synced from Stryd'],
    season: ['from Season', 'Race from Season']
  };
  var DONE = { done: 1, done_auto: 1, done_manual: 1, partial: 1, unplanned: 1, instead_of: 1 };

  function typeLabel(kind, subtype, name) {
    kind = String(kind || '').toLowerCase();
    if (kind === 'race') return 'Race';
    if (kind === 'strength' || kind === 'support') return 'Strength';
    if (kind === 'plyo') return 'Plyo';
    if (kind === 'mobility') return 'Mobility';
    var hay = (String(subtype || '') + ' ' + String(name || '')).toLowerCase();
    if (/interval|repeat|vo2|fartlek/.test(hay)) return 'Intervals';
    if (/tempo|threshold/.test(hay)) return 'Tempo';
    if (/long/.test(hay)) return 'Long';
    return kind === 'quality_run' ? 'Tempo' : 'Easy';
  }
  function typeClass(label) {
    return { Easy: 't-easy', Long: 't-easy', Intervals: 't-q', Tempo: 't-q', Strength: 't-str', Run: 't-easy', Rest: 't-easy',
      Plyo: 't-str', Mobility: 't-str', Race: 't-race' }[label] || 't-easy';
  }
  function shortDate(iso) {
    if (!iso) return '';
    var d = new Date(iso + 'T12:00:00');
    return d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }).replace(',', '');
  }
  function weekday(iso) {
    return iso ? new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'short' }) : '';
  }
  /* "40 min · 4.6 km · 36 TSS" — one mono line; TSS integer. */
  function metaLine(c) {
    var p = [];
    if (c.resultLabel) p.push(c.resultLabel);
    /* #2388: a race with a result shows its time once; the minutes would repeat it. */
    if (c.durationMin && !c.resultLabel) p.push(Math.round(c.durationMin) + ' min');
    if (c.distanceKm != null) p.push((Math.round(c.distanceKm * 10) / 10) + ' km');
    if (c.rpe != null) p.push('RPE ' + c.rpe);
    if (c.tss != null) p.push((c.approx ? '~' : '') + Math.round(c.tss) + ' TSS');
    return p.join(' · ');
  }
  /* #2134: icons only (names in the tooltip); the group never wraps or clips at the card edge. */
  /* #2222: the legend's icons (inline SVG, 12px) instead of the letters C/M/S/D/R. */
  var _SV = '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true" focusable="false" fill="currentColor">';
  var ICON = {
    Coach: _SV + '<path d="M8 1l1.8 4.2L14 6l-3 3 .8 4.5L8 11.4 4.2 13.5 5 9 2 6l4.2-.8z"/></svg>',
    Mine: _SV + '<circle cx="8" cy="5" r="3"/><path d="M2.5 14c0-3 2.5-5 5.5-5s5.5 2 5.5 5z"/></svg>',
    Strava: _SV + '<path d="M8 1.5L12.5 10H9.8L8 6.5 6.2 10H3.5zM11 10.5l1.4 2.7 1.4-2.7z"/></svg>',
    Stryd: _SV + '<path d="M9.5 1L3 9h4l-1 6 7-8.5H9z"/></svg>',
    'from Season': _SV + '<path d="M3 1.5h1.5V15H3zM5 2.5h8l-2 3 2 3H5z"/></svg>'
  };
  function sourceHtml(c) {
    /* #2112: done cards show the activity's own source(s); a plan source only appears in the note line. */
    var keys = (c.sources && c.sources.length) ? c.sources : [c.source];
    var seen = {};
    var out = keys.map(function (k) {
      var key = String(k || '').toLowerCase();
      var s = SRC[key];
      if (!s || seen[s[0]]) return '';
      seen[s[0]] = 1;
      var tip = s[1];
      return '<span class="sc-src-i sc-src-i--' + esc(key === 'user' ? 'mine' : key) + '" role="img" title="' + esc(tip) +
        '" aria-label="' + esc(tip) + '">' + (ICON[s[0]] || esc(s[0].charAt(0))) + '</span>';
    }).join('');
    return out ? '<span class="sc-src">' + out + '</span>' : '';
  }
  function noteHtml(c) {
    var parts = [];
    if (c.planName && c.state !== 'instead_of') {
      parts.push('counts for ' + c.planName + (c.planSource === 'coach' ? ' (coach)' : '') + (c.movedFrom ? ' · moved from ' + c.movedFrom : ''));
    } else if (c.planName && c.state === 'instead_of') {
      parts.push('instead of ' + c.planName);
    } else if (c.movedFrom) {
      parts.push('moved from ' + c.movedFrom);
    }
    if (c.plannedNote) parts.push('planned: ' + c.plannedNote);
    return parts.length ? '<span class="sc-note">' + esc(parts.join(' · ')) + '</span>' : '';
  }
  /* #2279 slot pill + ladder step chip, then pace / power lines, structure line and strength rows (all text from the payload). */
  /* #2314: the detail pill (slot/variant + ladder step); never repeats the kind word. */
  function detailHtml(c, kindLabel) {
    var d = c.detailLabel;
    if (!d || String(d).toLowerCase() === String(kindLabel || '').toLowerCase()) return '';
    return '<span class="sc-detail" data-sc-detail>' + esc(d) + '</span>';
  }
  function linesHtml(c) {
    var out = '';
    if (c.paceLine) out += '<span class="sc-line sc-line--pace">' + esc(c.paceLine) + '</span>';
    if (c.powerLine) out += '<span class="sc-line sc-line--power">' + esc(c.powerLine) + '</span>';
    if (c.rpeLine) out += '<span class="sc-line sc-line--rpe">' + esc(c.rpeLine) + '</span>';
    if (c.structureLine) out += '<span class="sc-line sc-line--struct">' + esc(c.structureLine) + '</span>';
    if (c.strengthRows && c.strengthRows.length) {
      out += '<span class="sc-ex">' + c.strengthRows.map(function (r) {
        return '<span class="sc-ex-row"><span>' + esc(r.name) + '</span><b>' + esc(r.text) + '</b>' +
          (r.last ? '<i class="sc-ex-last">' + esc(r.last) + '</i>' : '') + '</span>';
      }).join('') + '</span>';
    }
    return out;
  }
  function whyHtml(c) {
    return c.why ? '<span class="sc-why" title="Why this session">' + esc(c.why) + '</span>' : '';
  }
  function dataAttrs(c) {
    return ' data-sc-state="' + esc(c.state) + '"' +
      (c.plannedId ? ' data-id="' + esc(c.plannedId) + '" data-planned-id="' + esc(c.plannedId) + '"' : '') +
      (c.workoutId ? ' data-workout-id="' + esc(c.workoutId) + '"' : '') +
      ' data-date="' + esc(c.date || '') + '" data-session-kind="' + esc(c.kind || '') + '"' +
      (c.raceId ? ' data-race-id="' + esc(c.raceId) + '"' : '');
  }

  /* c: {state, kind, name, date, plannedId, workoutId, raceId, subtype, source, durationMin, distanceKm,
         tss, approx, rpe, percent, planName, movedFrom, plannedNote, skipReason, priority, draggable} */
  function html(c) {
    /* #2314: one kind pill + one detail pill from the payload (kind_label / detail_label); the old type word is only the fallback. */
    var label = c.kindLabel || c.typeLabel || typeLabel(c.kind, c.subtype, c.name);
    var st = c.state || 'planned';
    var cls = 'sc sc--' + st.replace('_', '-');
    var ty = '<span class="sc-pills"><span class="sc-ty ' + typeClass(label) + '">' + esc(label + (st === 'race' && c.priority ? ' · ' + c.priority : '')) + '</span>' + detailHtml(c, label) + '</span>';
    var top, tail = '';
    if (st === 'draft') {
      top = ty + '<span class="sc-chip sc-chip--draft">Draft</span>';
      tail = '<span class="sc-actions">' +
        '<button type="button" class="sc-mini sc-mini--keep" data-sc-act="keep">Keep</button>' +
        '<button type="button" class="sc-mini" data-sc-act="edit">Edit</button>' +
        '<button type="button" class="rv-btn rv-btn--icon sc-mini" data-sc-act="discard" aria-label="Discard draft"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span>';
    } else if (st === 'missed') {
      top = ty + '<span class="sc-chip sc-chip--missed">Missed</span>';
      tail = '<span class="sc-actions">' +
        '<button type="button" class="sc-mini" data-sc-act="log">Log it</button>' +
        '<button type="button" class="sc-mini" data-sc-act="move">Move</button>' +
        '<button type="button" class="sc-mini" data-sc-act="skip">Skip</button></span>';
    } else if (st === 'skipped') {
      top = ty + '<span class="sc-chip sc-chip--skipped">' + esc('Skipped' + (c.skipReason ? ' · ' + String(c.skipReason).replace(/_/g, ' ') : '')) + '</span>';
    } else if (st === 'partial') {
      top = ty + '<span class="sc-chip sc-chip--partial">' + esc(c.percent) + '%</span>';
      tail = '<span class="sc-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + esc(c.percent) + '"><i style="width:' + Math.max(0, Math.min(100, c.percent || 0)) + '%"></i></span>';
    } else {
      top = ty + sourceHtml(c);
    }
    var inner = '<span class="sc-top">' + top + '</span>' +
      '<span class="sc-name">' + esc(c.name) + '</span>' +
      (c.subtitle ? '<span class="sc-sub">' + esc(c.subtitle) + '</span>' : '') +
      linesHtml(c) +
      (metaLine(c) ? '<span class="sc-meta">' + esc(metaLine(c)) + '</span>' : '') +
      noteHtml(c) + tail;
    /* #2383: tablet month cell shows only type + minutes or km (CSS hides the rest). */
    var brief = c.brief ? '<span class="sc-brief">' + esc(c.brief) + '</span>' : '';
    inner += brief;
    var drag = c.draggable ? ' draggable="true"' : '';
    // Draft/missed carry nested buttons, so the card is a div[role=button]; the rest are real buttons.
    var card;
    if (st === 'draft' || st === 'missed') {
      card = '<div class="' + cls + '" role="button" tabindex="0"' + drag + dataAttrs(c) + '>' + inner + '</div>';
    } else {
      card = '<button type="button" class="' + cls + '"' + drag + dataAttrs(c) + '>' + inner + '</button>';
    }
    return c.why ? card + whyHtml(c) : card;
  }
  function ghostHtml(g) {
    return '<div class="sc sc--ghost" aria-hidden="true" data-planned-id="' + esc(g.planned_id || '') + '">' + esc(g.label || '') + '</div>';
  }
  function emptyDayHtml(date, restLabel) {
    return '<button type="button" class="sc-empty" data-add-date="' + esc(date) + '">' + esc(restLabel || 'Free day') + ' · +</button>';
  }

  /* Every card opens the one session drawer (V2SessionDrawer). Done -> run/strength; planned/draft -> planned;
     race -> race page in Season. */
  function open(el, ctx) {
    ctx = ctx || {};
    var wid = el.getAttribute('data-workout-id');
    var pid = el.getAttribute('data-planned-id');
    var kind = el.getAttribute('data-session-kind') || '';
    var race = el.getAttribute('data-race-id');
    if (ctx.open) { ctx.open({ workoutId: wid, plannedId: pid, kind: kind, raceId: race, date: el.getAttribute('data-date') }); return; }
    if (race && global.RaceLink) { global.RaceLink.open({ raceId: race, workoutId: wid, date: el.getAttribute('data-date'), runIds: ctx.runIds, weekStart: ctx.weekStart, onSaved: ctx.onSaved, card: el }); return; }
    if ((wid || pid) && global.V2SessionDrawer) {
      global.V2SessionDrawer.open({ workoutId: wid, plannedId: pid, kind: kind, date: el.getAttribute('data-date'), runIds: ctx.runIds || [],
        weekStart: ctx.weekStart, onSaved: ctx.onSaved, card: el });
      return;
    }
    if (pid && global.V2SessionEditor && global.V2SessionEditor.openPlanned) {
      global.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: el.getAttribute('data-date'), weekStart: ctx.weekStart, onSaved: ctx.onSaved });
    }
  }
  /* ctx.act(name, el) handles Keep/Edit/Discard/Log it/Move/Skip. */
  function bind(root, ctx) {
    ctx = ctx || {};
    root.querySelectorAll('.sc[data-sc-state]').forEach(function (el) {
      el.addEventListener('click', function (ev) {
        var b = ev.target.closest('[data-sc-act]');
        if (b && el.contains(b)) { ev.stopPropagation(); if (ctx.act) ctx.act(b.getAttribute('data-sc-act'), el); return; }
        open(el, ctx);
      });
      el.addEventListener('keydown', function (ev) {
        if (ev.target === el && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); open(el, ctx); }
      });
    });
  }
  global.SessionCard = { html: html, ghostHtml: ghostHtml, emptyDayHtml: emptyDayHtml, bind: bind, open: open,
    typeLabel: typeLabel, shortDate: shortDate, weekday: weekday, metaLine: metaLine };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/lib/session-drawer-view.js --- */
/* #2102 Session drawer view: pure HTML builders for the one drawer (planned / done run / done strength).
   Mock: docs/revamp/mocks/v3/SessionDrawer.dc.html. No DOM, no fetches — the controller (v2-session-drawer.js) owns those. */
(function (global) {
  'use strict';
  var esc = global.AppCommon && global.AppCommon.escapeHtml ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function pad(n) { return (n < 10 ? '0' : '') + n; }

  /* "Thu 10 Dec" */
  function fmtDay(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
    if (!m) return '';
    var d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
    return DOW[d.getUTCDay()] + ' ' + (+m[3]) + ' ' + MON[+m[2] - 1];
  }
  /* "Wed 16" */
  function fmtDayShort(iso) { return fmtDay(iso).replace(/ [A-Z][a-z]{2}$/, ''); }
  /* h:mm:ss, or m:ss under an hour */
  function fmtDur(sec) {
    if (sec == null || !isFinite(sec) || sec <= 0) return '—';
    sec = Math.round(sec);
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h > 0 ? h + ':' + pad(m) + ':' + pad(s) : m + ':' + pad(s);
  }
  /* "7:56 /km" */
  function fmtPace(sec) {
    if (!sec || !isFinite(sec)) return '—';
    var t = Math.round(sec);
    return Math.floor(t / 60) + ':' + pad(t % 60) + ' /km';
  }
  function int(n) { return n == null || !isFinite(n) ? '—' : String(Math.round(n)); }
  function num(n) { return Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ','); }

  var CHIP = {
    Intervals: 'background:#fde4e4;color:#8a1c1c', Tempo: 'background:#fde4e4;color:#8a1c1c',
    Strength: 'background:#f1eaff;color:#5b21b6', Plyo: 'background:#f1eaff;color:#5b21b6', Mobility: 'background:#f1eaff;color:#5b21b6',
    Race: 'background:#f4ffb8;color:#4a5a00',
  };
  function chip(text, style) { return '<span class="sd-chip" style="' + (style || 'background:#eef2fb;color:#33405e') + '">' + esc(text) + '</span>'; }

  var ICON_CHAT = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
  var ICON_CAM = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>';

  /* pager: {index, total} for the Log, null for the Week. done: consult + screenshot only work on a done session (#2332). */
  var NOT_DONE = 'Available after the session is done';
  function header(pager, done) {
    var left = '<button type="button" class="rv-btn rv-btn--icon" id="sd-close" aria-label="Close" title="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button>';
    if (pager && pager.total > 1) {
      left += '<button type="button" class="rv-btn rv-btn--icon" id="sd-prev" aria-label="Newer session" title="Newer session"' + (pager.index <= 0 ? ' disabled' : '') + '>‹</button>' +
        '<span class="sd-sp">' + (pager.index + 1) + ' of ' + pager.total + '</span>' +
        '<button type="button" class="rv-btn rv-btn--icon" id="sd-next" aria-label="Older session" title="Older session"' + (pager.index >= pager.total - 1 ? ' disabled' : '') + '>›</button>';
    }
    var off = done === false ? ' disabled aria-disabled="true"' : '';
    return '<div class="sd-top"><span class="sd-row">' + left + '</span><span class="sd-row">' +
      '<button type="button" class="rv-btn rv-btn--icon" id="sd-consult" aria-label="Consult"' + off + ' title="' + (off ? NOT_DONE : 'Consult: ask the coach about this session') + '">' + ICON_CHAT + '</button>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="sd-camera" aria-label="Camera"' + off + ' title="' + (off ? NOT_DONE : 'Camera: add a photo') + '">' + ICON_CAM + '</button></span></div>';
  }

  function tile(label, valueHtml, sub) {
    return '<div class="sd-tile"><i>' + esc(label) + '</i><b>' + valueHtml + '</b>' + (sub ? '<span class="sd-sp" title="' + esc(sub) + '">' + esc(sub) + '</span>' : '') + '</div>';
  }

  function titleBlock(d, variant) {
    var chips = '';
    if (variant === 'planned') {
      chips = chip(d.typeLabel || 'Session', CHIP[d.typeLabel]) + (d.detailLabel && d.detailLabel !== d.typeLabel ? chip(d.detailLabel) : '') + (d.draft && !d.sourceLabel ? '' : chip(d.sourceLabel || 'Planned')) + (d.draft ? chip('Draft', 'background:#fff4d6;color:#7a5200') : '');
    } else {
      /* #2119: runs show only the source chip; Type and RPE pills carry the rest. */
      /* #2387: the source shows once, in the date line ("from Stryd"), not as a chip. */
      chips = d.race ? chip('Race · ' + d.race.priority, CHIP.Race) : ''; /* #2314: strength's one kind pill is the sd-typepill beside RPE */
    }
    var edit = variant !== 'planned' && d.workoutId
      ? '<button type="button" class="rv-btn rv-btn--icon" id="sd-name-edit" aria-label="Edit name" title="Edit name"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/></svg></button>' : '';
    var when = fmtDay(d.date) + (variant === 'planned' ? '' : (d.startTime ? ' · ' + d.startTime : '')) + (variant !== 'planned' && d.source ? ' · from ' + d.source : '');
    return '<div class="sd-title">' + (chips ? '<span class="sd-row sd-wrap">' + chips + '</span>' : '') +
      '<span class="sd-name-row"><span class="sd-name" id="sd-name">' + esc(d.race ? d.race.name : (d.name || 'Session')) + '</span>' + edit + '</span>' +
      '<span class="sd-sub">' + esc(when) + '</span></div>';
  }

  /* #2332 read-only: the day is a plain value; dragging the card moves it, Edit opens the editor. */
  function dayTile(d) { return '<b class="sd-dayval">' + esc(d.dayLabel || fmtDayShort(d.date)) + '</b>'; }

  /* #2332 a section name that only repeats its chip shows the chip alone. */
  function sectionName(name, badge) {
    var n = String(name || '').trim().toLowerCase().replace(/[^a-z0-9]/g, ''), b = String(badge || '').trim().toLowerCase().replace(/[^a-z0-9]/g, '');
    return n && n !== b ? name : '';
  }
  /* The design system alert: tone 'red' (role alert) or 'amber' (role status). html is already escaped. */
  function alertBox(tone, html, attrs) {
    return '<div class="ds-alert ds-alert--' + tone + '" role="' + (tone === 'red' ? 'alert' : 'status') + '"' + (attrs || '') + '>' + html + '</div>';
  }

  function sectionCard(s) {
    var badge = s.badgeStyle || 'background:#e3f6dc;color:#2d5e10';
    var head = '<div class="sd-sech"><span class="sd-sect"><span class="sd-badge" style="' + badge + '">' + esc(s.badge || 'RUN') + '</span>' +
      '<span class="sd-sn">' + esc(sectionName(s.name, s.badge || 'RUN')) + '</span></span>' + (s.sub ? '<span class="sd-sp">' + esc(s.sub) + '</span>' : '') + '</div>';
    var rows = (s.rows || []).map(function (r) {
      return '<div class="sd-ex' + (r.done ? ' sd-ex-done' : '') + (r.hl ? ' is-hl' : '') + '"' + (r.ei != null ? ' data-ei="' + r.ei + '"' : '') + '><span class="sd-lab">' + esc(r.label || '') + '</span><span class="sd-en">' + esc(r.name || '') + (r.last ? '<small class="sd-last">' + esc(r.last) + '</small>' : '') + '</span>' +
        (r.sets ? '<span class="sd-sets">' + r.sets.map(function (x) { return '<span class="sd-set' + (x.cls ? ' ' + x.cls : '') + '">' + esc(x.text) + '</span>'; }).join('') + '</span>' : '<span></span>') +
        '</div>';
    }).join('');
    return '<div class="sd-sec">' + head + rows + '</div>';
  }

  /* #2103 run sections: one card per section, plan target in the header, one Done chip.
     list: [{name, target, kind, done: {elapsed, distance_km, avg_pace, avg_hr, under_plan} | null}] */
  function runSections(list, sum) {
    list = list || [];
    if (!list.length) return '';
    var out = '<span class="sd-lbl">Sections · plan vs done' + (sum ? ' <span class="sd-sum">(' + esc(sum) + ')</span>' : '') + '</span><span class="sd-sub sd-sub-tight">Per-rep detail lives in Laps and Effort below.</span>';
    list.forEach(function (s) {
      var reps = s.kind === 'interval';
      var badge = reps ? { b: 'REPS', st: 'background:#fde4e4;color:#8a1c1c' } : { b: 'RUN', st: 'background:#e3f6dc;color:#2d5e10' };
      var rows = [];
      if (s.done) {
        var dn = s.done;
        var txt = [dn.elapsed, dn.distance_km != null ? parseFloat((+dn.distance_km).toFixed(2)) + ' km' : '', dn.avg_pace || '', dn.avg_hr ? dn.avg_hr + ' bpm' : '']
          .filter(Boolean).join(' · ');
        rows.push({ label: '', name: 'Done', sets: [{ text: txt, cls: dn.under_plan ? 'low' : 'ok' }], done: true });
      }
      out += sectionCard({ badge: badge.b, badgeStyle: badge.st, name: s.name, sub: s.target, rows: rows });
    });
    return out;
  }

  /* #2104 strength breakdown. Board: StrengthSession.dc.html.
     board: {tiles:[{label,value,sub}], sections:[{badge,badgeStyle,name,meta,rows:[{label,name,chips:[{text,status}]}]}], last3:{title,line}|null} */
  /* #2131: "29 min" / "3,410 kg" render as number + small unit on one line; "27 / 28" stays whole. */
  function tileValue(v) {
    var m = /^([\d,.]+)\s+([A-Za-z]+)$/.exec(String(v == null ? '' : v));
    return m ? '<span class="sd-num">' + esc(m[1]) + '</span><span class="sd-unit">' + esc(m[2]) + '</span>' : esc(v);
  }
  function strengthTiles(tiles) {
    return '<div class="sd-tiles sd-tiles5">' + (tiles || []).map(function (t) { return tile(t.label, tileValue(t.value), t.sub); }).join('') + '</div>';
  }
  function strengthSectionList(sections, state) {
    if (state === 'empty' || !sections || !sections.length) {
      return '<div class="sd-card sd-empty"><span class="sd-sub">No sets logged</span> · <a href="#" data-sd-act="log-sets">Log sets</a></div>';
    }
    if (state === 'planned') {
      var pl = '<div class="sd-sechead"><span class="sd-lbl">Not logged yet</span><button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="log-sets">Log sets</button></div>';
      sections.forEach(function (s) {
        pl += sectionCard({
          badge: s.badge, badgeStyle: s.badgeStyle, name: s.name, sub: s.meta,
          rows: (s.rows || []).map(function (r) {
            return { label: r.label, name: r.name, done: false, sets: (r.chips || []).map(function (c) { return { text: c.text, cls: '' }; }) };
          }),
        });
      });
      return pl;
    }
    var legend = '<span class="sd-legend"><span class="sd-set ok">done</span><span class="sd-set low">under plan</span><span class="sd-set">planned</span></span>';
    var out = '<div class="sd-sechead"><span class="sd-lbl">Sections</span>' + legend + '</div>';
    sections.forEach(function (s) {
      out += sectionCard({
        badge: s.badge, badgeStyle: s.badgeStyle, name: s.name, sub: s.meta,
        rows: (s.rows || []).map(function (r) {
          return { label: r.label, name: r.name, done: true, sets: (r.chips || []).map(function (c) { return { text: c.text, cls: c.status === 'planned' ? '' : c.status }; }) };
        }),
      });
    });
    return out;
  }
  function lastThree(l) {
    if (!l) return '';
    return '<div class="sd-card"><span class="sd-lbl">' + esc(l.title) + '</span><span class="sd-mono">' + esc(l.line) + '</span></div>';
  }
  /* Sections, then the fitness signal (HTML from the caller), then the anchor lift history. */
  function strengthBoard(board, signalHtml) {
    board = board || {};
    /* #2387 same closed details as a run: fitness signal and last three sit behind one row. */
    var inner = (signalHtml || '') + lastThree(board.last3);
    return strengthSectionList(board.sections, board.state) + (inner ? moreDetail('Fitness signal · last 3', inner) : '');
  }

  /* #2108 plan vs done actions. Board: WeekScenarios.dc.html (drawers 1-3, cases 4-5).
     a = GET /api/planned-sessions/{id}/drawer payload. */
  /* #2186 race session: Race · name · est vs ran, with the Season link (href from RaceLink, the one URL owner). */
  function racePlanLine(d) {
    var r = d.race, href = global.RaceLink ? global.RaceLink.seasonHref(r.id) : '#';
    return '<div class="sd-plan"><b>Race</b> · ' + esc(r.name) +
      (r.estimateSeconds ? ' · est ' + fmtDur(r.estimateSeconds) : '') + (r.resultSeconds ? ' vs ran ' + fmtDur(r.resultSeconds) : '') +
      ' · <a href="' + esc(href) + '" data-sd-season>Season ›</a></div>';
  }
  function planLine(d, variant) {
    if (d.race) return racePlanLine(d);
    if (variant === 'planned') {
      return d.coachNote ? '<div class="sd-plan"><b>Coach note</b> · ' + esc(d.coachNote) + '</div>' : '';
    }
    if (!d.plannedId) {
      return '<div class="sd-plan">Unplanned · <a href="#" data-sd-act="match">Match another plan…</a></div>';
    }
    var a = d.action || {};
    var s = '<b>Counts for</b> ' + esc(d.planName || a.name || 'plan');
    if (a.moved && a.plan_label) s += ' planned <b>' + esc(fmtDay(a.planned_date)) + '</b>.';
    if (d.plannedBy) s += ' · planned by ' + esc(d.plannedBy);
    if (d.movedFrom && !(a.moved && a.plan_label)) s += ' · moved from ' + esc(d.movedFrom);
    var reason = a.moved && a.match_reason ? '<br><span class="sd-sub">' + esc(a.match_reason) + '</span>' : '';
    var links = ' · <a href="#" data-sd-act="unlink">' + (a.moved ? 'Not this plan · unlink' : 'unlink') + '</a> · <a href="#" data-sd-act="match">Match another plan…</a>';
    return '<div class="sd-plan">' + s + reason + links + '</div>' + partialBlock(a) + insteadBlock(a);
  }

  /* Partial: plan vs done total, optional Why cut short?, three actions. */
  function partialBlock(a) {
    if (a.state !== 'partial' || !a.total) return '';
    var opts = '<option value="">Why cut short? (optional)</option>' + (a.short_reasons || []).map(function (r) {
      return '<option value="' + esc(r) + '"' + (a.short_reason === r ? ' selected' : '') + '>' + esc(r) + '</option>';
    }).join('');
    return '<div class="sd-plan sd-act-block"><span class="sd-between"><span>Total</span><b class="sd-mono">' + esc(a.total.text) + '</b></span>' +
      '<select class="rv-btn rv-btn--secondary rv-btn--sm sd-wide" data-sd-field="short_reason" aria-label="Why it was cut short">' + opts + '</select>' +
      '<span class="sd-row sd-end"><a href="#" class="sd-link" data-sd-act="count-done">Count as done</a>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="unlink">Unlink</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="keep-partial">Keep as partial</button></span></div>';
  }

  /* Instead-of: move the planned session, or say it was a separate one. */
  function insteadBlock(a) {
    if (a.state !== 'instead_of') return '';
    return '<div class="sd-plan sd-act-block"><span class="sd-row sd-wrap">' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="move-plan">Move ' + esc(a.name || 'planned session') + ' to another day…</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="separate">It was a separate session</button></span></div>';
  }

  /* Missed: three choices, each with its week effect before confirming. a.days = [{date,label,tss}]. */
  function missedBlock(a) {
    if (!a || a.state !== 'missed') return '';
    var fx = a.effects || {};
    var days = (a.days || []).map(function (x) {
      return '<option value="' + esc(x.date) + '">' + esc(x.label) + ' · ' + (x.tss > 0 ? int(x.tss) + ' TSS' : 'free') + '</option>';
    }).join('');
    var skip = (a.skip_reasons || []).map(function (r) { return '<option value="' + esc(r) + '">' + esc(String(r).replace('_', ' ')) + '</option>'; }).join('');
    return '<div class="sd-plan sd-rules">' +
      '<div class="sd-rule"><b>Log it</b><span>I did it but it didn\'t sync. Opens the session form prefilled from the plan.<span class="sd-sub sd-fx"> ' + esc(fx.log || '') + '</span></span></div>' +
      '<div class="sd-rule"><b>Move to…</b><span><select class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-field="move_day" aria-label="Move to day">' + days + '</select><span class="sd-sub sd-fx"> ' + esc(fx.move || '') + '</span></span></div>' +
      '<div class="sd-rule"><b>Skip…</b><span><select class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-field="skip_reason" aria-label="Skip reason">' + skip + '</select> Never counted as missed again.<span class="sd-sub sd-fx"> ' + esc(fx.skip || '') + '</span></span></div></div>' +
      '<span class="sd-row sd-end"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="skip-plan">Skip…</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="move-day">Move to…</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="log-it">Log it</button></span>';
  }

  /* #2118 planned strength: section cards, exercise names only. */
  function tplNotice(on) {
    if (!on) return '';
    // #2346: the link shows for every user who can tag their own templates (backend `can_tag_templates`);
    // "Ask your admin" only when the backend says the user cannot. Until we know, the link shows.
    if (window.fetchCurrentUser) window.fetchCurrentUser().then(function (u) {
      var can = !u || u.can_tag_templates !== false;
      Array.prototype.forEach.call(document.querySelectorAll('[data-sd-tpl-notice]'), function (el) {
        el.querySelector('[data-adm]').hidden = !can; el.querySelector('[data-nonadm]').hidden = can;
      });
    }).catch(function () {});
    return alertBox('amber', 'Using the basic template · <span data-adm>' +
      '<a href="/admin/plan-library?tab=templates&tag=untagged">tag your templates in Plan library</a></span>' +
      '<span data-nonadm hidden>Ask your admin to tag templates</span>', ' data-sd-tpl-notice');
  }
  function strengthPlanned(sections, fallback) {
    if (!sections || !sections.length) return '';
    return tplNotice(fallback) + '<span class="sd-lbl">Sections</span>' + sections.map(function (s) {
      return sectionCard({ badge: s.badge, badgeStyle: s.badgeStyle, name: s.name, sub: s.meta,
        rows: (s.rows || []).map(function (r) {
          var sets = [r.rx || r.sets_reps, r.rest].filter(Boolean).map(function (t) { return { text: t }; });
          if (r.hint) sets.push({ text: r.hint, cls: 'sd-hint' });
          return { label: r.label, name: r.name, sets: sets.length ? sets : null };
        }) });
    }).join('');
  }

  /* #2387 one sentence from the backend (run_drawer.verdict): {title, text, tone}. */
  function runVerdict(v) {
    if (!v) return '';
    return '<div class="sd-verdict sd-verdict--' + esc(v.tone || 'neutral') + '" id="sdVerdict"><b>' + esc(v.title) + '</b><span>' + esc(v.text) + '</span></div>';
  }
  /* #2387 closed "More detail" row; inner is already-built HTML. */
  function moreDetail(summary, inner) {
    return '<details class="sd-acc sd-more-detail" id="sdDetails"><summary><span>More detail <span class="sd-sp">' + esc(summary) + '</span></span><span class="sd-sp">▾</span></summary><div class="sd-acc-in">' + inner + '</div></details>';
  }

  /* variant: 'planned' | 'run' | 'strength'. */
  function body(variant, d) {
    d = d || {};
    var h = titleBlock(d, variant);
    var tiles;
    if (variant === 'planned') {
      tiles = tile('Day', dayTile(d)) +
        tile('Duration', d.durationMin != null ? '<span class="sd-num">' + Math.round(d.durationMin) + '</span><span class="sd-unit">min</span>' : '—') +
        tile('TSS', '<span class="sd-tss" id="sd-tss">~' + int(d.tss) + '</span> TSS');
    } else {
      h += '<div class="sd-pills" id="sd-pills"></div>';
      if (variant === 'run') {
        /* #2387 order: name/date/type/RPE/plan, five tiles, TSS note, one sentence. */
        tiles = tile('Distance', '<span class="sd-km">' + (d.distanceKm != null ? String(parseFloat((+d.distanceKm).toFixed(2))) : '—') + '</span>' + (d.distanceKm != null ? ' km' : '')) +
          tile('Time', esc(fmtDur(d.durationSec))) +
          tile('Pace', esc(d.paceSec ? fmtPace(d.paceSec) : '—')) +
          tile('Heart rate', d.avgHr ? esc(String(Math.round(d.avgHr))) + ' bpm' : '—') +
          tile('TSS', d.tss != null ? esc(String(Math.round(d.tss))) : '—');
        h += planLine(d, variant) + '<div class="sd-tiles sd-tiles5" id="sdTiles">' + tiles + '</div>' +
          (d.tssNote ? '<p class="sd-note">' + esc(d.tssNote) + '</p>' : '') + runVerdict(d.verdict) +
          '<div id="sd-run-sections"></div>';
        return h;
      } else {
        tiles = null;
      }
    }
    if (variant === 'planned' && d.changedFrom) h += '<p class="sd-changed" data-sd-changed>Changed from ' + esc(d.changedFrom) + '. ' + esc(d.changedNote || '') + '</p>';
    h += (tiles == null ? strengthTiles(d.tiles) : '<div class="sd-tiles">' + tiles + '</div>') + planLine(d, variant);
    if (variant === 'planned') {
      h += (d.action && d.action.state === 'missed' ? missedBlock(d.action) : '') + runSections(d.sections, d.sectionsSum) + strengthPlanned(d.strengthSections, d.templateFallback);
    } else if (variant === 'strength') {
      h += (d.sectionsHtml || '');
    } else {
      h += runSections(d.sections) + '<div id="sd-run-sections"></div>';
    }
    return h;
  }

  function footer(variant, isDraft) {
    if (variant === 'planned') {
      return '<div class="sd-foot"><button type="button" class="rv-btn rv-btn--sm rv-btn--danger" data-sd-act="' + (isDraft ? 'discard' : 'skip') + '">' + (isDraft ? 'Discard' : 'Skip') + '</button>' +
        '<span class="sd-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="edit">Edit</button>' +
        '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="' + (isDraft ? 'keep' : 'done') + '">' + (isDraft ? 'Keep' : 'Done') + '</button></span></div>';
    }
    return '<div class="sd-foot"><span class="sd-more"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="more" aria-haspopup="menu">⋯ More</button></span>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sd-act="edit">Edit</button></div>';
  }

  /* #2168 copy ids for debugging. ids: {session, workout, race, date}; missing ones are left out. */
  function idsText(ids) {
    ids = ids || {};
    return [['session', ids.session], ['workout', ids.workout], ['race', ids.race], ['date', ids.date]]
      .filter(function (p) { return p[1]; }).map(function (p) { return p[0] + '=' + p[1]; }).join(' ');
  }
  function idsFooter(ids) {
    ids = ids || {};
    var primary = ids.session || ids.workout || ids.race;
    if (!primary) return '';
    return '<div class="sd-ids"><span class="sd-ids-id">' + esc(String(primary).slice(0, 8)) + '…</span>' +
      '<button type="button" class="sd-ids-copy" data-sd-act="copy-ids" aria-label="Copy ids" title="Copy ids">copy</button></div>';
  }
  /* Clipboard with a hidden-textarea fallback for non-secure contexts (plain HTTP .local). Returns a promise of success. */
  function copyText(text) {
    var nav = global.navigator, doc = global.document;
    function fallback() {
      try {
        var ta = doc.createElement('textarea');
        ta.value = text; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
        doc.body.appendChild(ta); ta.select();
        var ok = doc.execCommand('copy');
        doc.body.removeChild(ta);
        return ok !== false;
      } catch (e) { return false; }
    }
    if (nav && nav.clipboard && nav.clipboard.writeText) {
      return nav.clipboard.writeText(text).then(function () { return true; }, function () { return fallback(); });
    }
    return Promise.resolve(fallback());
  }
  function copyIds(ids, toast) {
    var t = idsText(ids);
    if (!t) return Promise.resolve(false);
    return copyText(t).then(function (ok) { if (toast) toast(ok ? 'Copied' : 'Could not copy'); return ok; });
  }

  global.SessionDrawerView = {
    idsText: idsText, idsFooter: idsFooter, copyText: copyText, copyIds: copyIds,
    header: header, alertBox: alertBox, sectionName: sectionName, body: body, footer: footer, strengthBoard: strengthBoard, missedBlock: missedBlock, partialBlock: partialBlock, insteadBlock: insteadBlock, lastThree: lastThree, titleBlock: titleBlock, strengthTiles: strengthTiles, runVerdict: runVerdict, moreDetail: moreDetail,
    fmtDay: fmtDay, fmtDayShort: fmtDayShort, fmtDur: fmtDur, fmtPace: fmtPace, sectionCard: sectionCard, runSections: runSections,
  };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/session-refine.js --- */
/* #2315 Refine this session with AI, inside the session drawer. Renders what /api/session-refine/* returns;
   no numbers are computed here. When refinement is unavailable it says why and links to the place to fix it. */
(function (global) {
  'use strict';
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  function cf(url, opts) {
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    return f(url, Object.assign({ credentials: 'same-origin' }, opts || {}));
  }
  function post(url, body) {
    return cf(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  }
  function weekOf(row) { return row.planned_date; }

  /* The design system alert (#2332). Text, tone and link label come from the backend; red is role alert, amber role status. */
  function alertHtml(tone, inner, reason) {
    var t = tone === 'red' ? 'red' : 'amber';
    return '<div class="ds-alert ds-alert--' + t + '" role="' + (t === 'red' ? 'alert' : 'status') + '" data-sr-reason="' + esc(reason) + '">' + inner + '</div>';
  }
  function unavailableHtml(a) {
    return alertHtml(a.tone, '<span class="ds-alert-t">' + esc(a.message) + '</span>' +
      (a.href ? ' <a class="ds-alert-a" href="' + esc(a.href) + '">' + esc(a.link_label || 'Open') + '</a>' : ''), a.reason);
  }
  function failedHtml() {
    return alertHtml('red', '<span class="ds-alert-t">Could not check AI refinement.</span> <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sr-retry>Retry</button>', 'check_failed');
  }
  function changeHtml(c) {
    return '<div class="rf-chg" data-sr-change="' + esc(c.id) + '"><div class="rf-chg-t"><b>' + esc(c.kind_line) + '</b></div>' +
      '<div class="rf-cmp"><div class="rf-side rf-py"><div class="rf-h">PYTHON</div>' + esc(c.python) + '</div><span class="rf-arrow">→</span>' +
      '<div class="rf-side rf-ai"><div class="rf-h">AI</div>' + esc(c.ai) + '</div></div>' +
      (c.reason ? '<div class="rf-why">✨ ' + esc(c.reason) + '</div>' : '') + '</div>';
  }
  function proposalHtml(p) {
    if (!p.changes || !p.changes.length) return '<p class="sd-sub">' + esc(p.message || 'No change proposed.') + '</p>';
    return p.changes.map(changeHtml).join('') +
      '<div class="rf-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sr-keep>Keep</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sr-accept>Accept</button></div>';
  }

  function mount(host, row, onChange) {
    if (!host || !row || row.matched_workout_id || /^(done|missed|skipped|partial)/.test(row.status || '')) return;
    host.innerHTML = '<p class="sd-sub">Checking AI refinement…</p>';
    check();
    function check() { cf('/api/session-refine/availability?week=' + encodeURIComponent(weekOf(row)))
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
      .then(function (a) {
        if (!a) {
          host.innerHTML = failedHtml();
          host.querySelector('[data-sr-retry]').onclick = function () { host.innerHTML = '<p class="sd-sub">Checking AI refinement…</p>'; check(); };
          return;
        }
        if (!a.available) { host.innerHTML = unavailableHtml(a); return; }
        host.innerHTML = '<div class="sr-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-sr-go>Refine with AI</button>' +
          '<label class="sd-sub"><input type="checkbox" data-sr-move> Allow moving it</label>' +
          '<span class="sd-sub">' + esc(a.used) + ' of ' + esc(a.max) + ' used this week</span></div><div data-sr-out></div>';
        var out = host.querySelector('[data-sr-out]'), pid = null;
        host.querySelector('[data-sr-go]').onclick = function () {
          out.innerHTML = '<p class="sd-sub" role="status">Refining with AI…</p>';
          post('/api/session-refine/' + encodeURIComponent(row.id), { allow_move: host.querySelector('[data-sr-move]').checked })
            .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
            .then(function (x) {
              if (!x.ok) { out.innerHTML = '<p class="sd-sub" role="alert">' + esc((x.j && x.j.detail) || 'Could not refine.') + '</p>'; return; }
              pid = x.j.proposal_id; out.innerHTML = proposalHtml(x.j);
            }).catch(function () { out.innerHTML = '<p class="sd-sub" role="alert">Could not refine.</p>'; });
        };
        out.onclick = function (e) {
          var acc = e.target.closest('[data-sr-accept]'), keep = e.target.closest('[data-sr-keep]');
          if (!pid || !(acc || keep)) return;
          post('/api/session-refine/proposal/' + pid + (acc ? '/accept' : '/keep')).then(function (r) {
            if (!r.ok) { out.innerHTML = '<p class="sd-sub" role="alert">Could not apply: the session changed. Refine again.</p>'; return; }
            out.innerHTML = '<p class="sd-sub">' + (acc ? 'Applied.' : 'Kept as it was.') + '</p>';
            if (acc && onChange) onChange();
          });
        };
      }); }
  }
  global.SessionRefine = { mount: mount };
})(window);
;/* --- /js/v2-session-drawer.js --- */
/* #2102 One session drawer for Week and Log. Replaces v2-run-drawer.js, the strength view drawer and the Week quick drawer.
   open({workoutId, plannedId, kind, date, runIds, weekStart, onSaved, card}). Markup comes from lib/session-drawer-view.js. */
(function (global) {
  'use strict';
  var V = global.SessionDrawerView;
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var S = { fields: {}, ids: [], index: 0, ctx: {}, variant: null, data: null, lastFocus: null, seq: 0, payload: null, planned: null, cardEl: null };
  var prefsCache = null, shoesCache = null, prefsInflight = null, shoesInflight = null;

  function fetchPrefs() {
    if (prefsCache) return Promise.resolve(prefsCache);
    if (prefsInflight) return prefsInflight;
    prefsInflight = fetch('/api/user-preferences', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : { row: {} }; }).catch(function () { return { row: {} }; })
      .then(function (d) { prefsCache = d; prefsInflight = null; return d; });
    return prefsInflight;
  }
  function fetchShoes() {
    if (shoesCache) return Promise.resolve(shoesCache);
    if (shoesInflight) return shoesInflight;
    shoesInflight = fetch('/api/athlete-shoes', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : { shoes: [], default_shoe_id: null }; }).catch(function () { return { shoes: [], default_shoe_id: null }; })
      .then(function (d) { shoesCache = d; shoesInflight = null; return d; });
    return shoesInflight;
  }
  function clearLookups() { prefsCache = null; shoesCache = null; prefsInflight = null; shoesInflight = null; }

  function els() {
    return { backdrop: document.getElementById('v2-drawer-backdrop'), drawer: document.getElementById('v2-drawer'), body: document.getElementById('v2-drawer-body') };
  }
  function toast(msg) {
    if (global.RevampUI && global.RevampUI.showToast) { global.RevampUI.showToast(msg); return; }
    var el = document.getElementById('v2-toast') || document.getElementById('rv-toast');
    if (!el) return;
    el.textContent = msg; el.classList.add('is-visible');
    setTimeout(function () { el.classList.remove('is-visible'); }, 3200);
  }
  function send(url, opts) {
    opts = Object.assign({ credentials: 'same-origin' }, opts || {});
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    return f(url, opts);
  }
  function json(url, method, body) {
    return send(url, { method: method, headers: { 'Content-Type': 'application/json' }, body: body == null ? undefined : JSON.stringify(body) });
  }

  function isStrength(kind) { return !!(global.V2StrengthDrawer && global.V2StrengthDrawer.isStrengthType(kind)); }

  function show() {
    var e = els();
    if (e.backdrop) { e.backdrop.hidden = false; e.backdrop.classList.add('is-open'); e.backdrop.onclick = onBackdrop; }
    if (!S.scrollLocked) { S.scrollLocked = true; S.prevOverflow = document.body.style.overflow; document.body.style.overflow = 'hidden'; }
    if (e.drawer) { e.drawer.hidden = false; e.drawer.classList.add('is-open', 'sd-drawer'); }
    if (global.A11y && e.drawer) global.A11y.open(e.drawer, { trigger: S.lastFocus, onClose: close, canClose: canEsc });
  }
  function close() {
    var e = els();
    if (e.drawer) { e.drawer.classList.remove('is-open'); e.drawer.hidden = true; }
    if (e.backdrop) { e.backdrop.classList.remove('is-open'); e.backdrop.hidden = true; }
    if (global.A11y && e.drawer) global.A11y.close(e.drawer);
    if (S.scrollLocked) { S.scrollLocked = false; document.body.style.overflow = S.prevOverflow || ''; }
    if (S.cardEl) { S.cardEl.classList.remove('sc--open'); S.cardEl = null; }
    S.seq += 1;
  }
  /* #2345: only a click on the backdrop itself closes; toasts, menus and confirms sit above and never reach it. */
  function onBackdrop(ev) { if (ev.target === ev.currentTarget) close(); }
  /* A confirm or menu above the drawer takes the Escape first; an already-handled key (defaultPrevented) never closes it. A11y also skips handled keys. */
  function canEsc(ev) { return !(ev && ev.defaultPrevented) && !document.querySelector('.v2-inline-confirm, .se-menu:not([hidden])'); }

  function open(opts) {
    opts = opts || {};
    S.ctx = opts;
    S.ids = opts.runIds || [];
    S.index = opts.workoutId ? S.ids.indexOf(opts.workoutId) : -1;
    S.lastFocus = document.activeElement;
    if (S.cardEl) S.cardEl.classList.remove('sc--open');
    S.cardEl = opts.card || null;
    if (S.cardEl) S.cardEl.classList.add('sc--open');
    show();
    load(opts);
  }

  function pager() { return S.index >= 0 && S.ids.length > 1 ? { index: S.index, total: S.ids.length } : null; }
  /* #2167: other items of the same day, each a link (race -> season tab, session -> this drawer). */
  function sameDay() {
    var l = (S.ctx && S.ctx.sameDay) || [];
    if (!l.length) return '';
    return '<p class="sd-sub sd-sameday">Same day: ' + l.map(function (o, i) {
      return '<a href="#" data-sd-same="' + i + '">' + esc(o.label || 'Session') + '</a>';
    }).join(' · ') + '</p>';
  }
  function bindSameDay() {
    els().body.querySelectorAll('[data-sd-same]').forEach(function (a) {
      a.onclick = function (ev) {
        ev.preventDefault();
        var o = S.ctx.sameDay[+a.getAttribute('data-sd-same')];
        if (o.raceId && global.RaceLink) global.RaceLink.open({ raceId: o.raceId, workoutId: o.workoutId, date: o.date });
        else open({ workoutId: o.workoutId, plannedId: o.plannedId, date: o.date, kind: o.kind, sameDay: o.sameDay });
      };
    });
  }
  /* #2168 ids for the debug line; only ones that exist. */
  function currentIds() {
    var c = S.ctx || {}, d = S.data || {};
    return { session: d.plannedId || (S.planned && S.planned.id) || c.plannedId, workout: d.workoutId || c.workoutId, race: c.raceId, date: d.date || c.date };
  }
  function toastCopied(m) { if (global.V2Toast) global.V2Toast.show(m, { ms: 2000 }); else toast(m); }
  function frame(variant, bodyHtml) {
    var e = els();
    e.body.innerHTML = '<div class="sd" data-sd-variant="' + variant + '">' + V.header(variant === 'planned' ? null : pager(), variant !== 'planned' && variant !== 'loading') + sameDay() +
      '<div class="sd-body" id="sd-body">' + bodyHtml + '</div>' + (variant === 'loading' ? '' : V.footer(variant, variant === 'planned' && !!(S.planned && S.planned.plan_source === 'draft'))) + '</div>';
    bindChrome();
    bindSameDay();
  }
  function loading() {
    var row = '<div class="sd-sk-row"></div>';
    frame('loading', '<div class="sd-sk" aria-busy="true" aria-label="Loading session"><div class="sd-sk-head"></div><div class="sd-sk-tiles"><i></i><i></i><i></i><i></i></div>' + row + row + row + '</div>');
  }
  /* #2214 never a bare failure: show the reason, a Retry button, and log the response with the session id. */
  function failed(msg, err) {
    var c = S.ctx || {};
    try { console.error('[session-drawer] load failed', { session: c.plannedId || c.workoutId, date: c.date, reason: msg, error: err && (err.response || err.message || String(err)) }); } catch (e) { /* ignore */ }
    frame('loading', '<p class="sd-sub" role="alert">Could not load session: ' + esc(msg) + '</p>' +
      '<p><button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-sd-act="retry">Retry</button></p>');
  }
  function reason(e) {
    var m = (e && e.message) || '';
    if (m === 'missing') return 'this session is no longer in the plan.';
    if (m === 'planned') return 'the plan could not be read' + (e.status ? ' (HTTP ' + e.status + ')' : '') + '.';
    return m || 'unexpected response.';
  }

  function load(opts) {
    var seq = ++S.seq;
    loading();
    var p;
    if (opts.workoutId) {
      if (isStrength(opts.kind)) p = loadStrength(opts.workoutId);
      else p = loadRun(opts.workoutId);
    } else if (opts.plannedId) p = loadPlanned(opts);
    else p = Promise.reject(new Error('nothing to open'));
    p.then(function (fn) { if (seq === S.seq) fn(); })
      .catch(function (e) { if (seq === S.seq) failed(reason(e), e); });
  }

  // ── planned ────────────────────────────────────────────────────────────────
  function weekOptions(date, weekStart) {
    var base = weekStart || date; if (!base) return [];
    var d0 = new Date(base + 'T12:00:00'); var back = (d0.getDay() + 6) % 7; d0.setDate(d0.getDate() - back);
    var out = [];
    for (var i = 0; i < 7; i++) {
      var d = new Date(d0.getTime()); d.setDate(d.getDate() + i);
      var iso = d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
      out.push({ value: iso, label: V.fmtDay(iso) });
    }
    return out;
  }
  /* #2108: moved / partial / missed / instead-of payload for a plan; never blocks the drawer. */
  function fetchAction(pid) {
    if (!pid) return Promise.resolve(null);
    return fetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/drawer', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  function loadPlanned(opts) {
    var date = opts.date || '';
    return fetch('/api/planned-sessions?from=' + encodeURIComponent(date) + '&to=' + encodeURIComponent(date) + '&include_drafts=true', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) { var er = new Error('planned'); er.status = r.status; throw er; } return r.json(); })
      .then(function (data) { return fetchAction(opts.plannedId).then(function (a) { return [data, a]; }); })
      .then(function (pair) {
        var data = pair[0], action = pair[1];
        var row = null;
        (data.days || []).forEach(function (d) { (d.planned || []).forEach(function (s) { if (String(s.id) === String(opts.plannedId)) row = s; }); });
        if (!row) throw new Error('missing');
        return function () { paintPlanned(row, opts, action); };
      });
  }
  function paintPlanned(row, opts, action) {
    var st = row.structure || {};
    var coach = (row.plan_source || '').toLowerCase() === 'coach';
    var SC = global.SessionCard;
    var label = SC && SC.typeLabel ? SC.typeLabel(row.session_type, st.run_subtype, row.name) : 'Session';
    var dur = st.duration_minutes || st.duration_min || row.estimated_duration_min || null;
    var tss = st.target_tss != null ? st.target_tss : (row.estimated_tss != null ? row.estimated_tss : row.planned_tss);
    var d = {
      typeLabel: row.kind_label || label, detailLabel: row.detail_label || '', draft: row.plan_source === 'draft', sourceLabel: row.plan_source === 'draft' ? '' : 'Planned · ' + (coach ? 'Coach' : 'Mine'), name: row.name || 'Session', date: row.planned_date,
      dayLabel: V.fmtDayShort(row.planned_date), dayOptions: weekOptions(row.planned_date, opts.weekStart),
      durationMin: row.duration_minutes != null ? row.duration_minutes : dur, tss: tss, changedFrom: row.changed_from || '', changedNote: row.changed_note || '', sectionsSum: row.run_sections_sum || '', coachNote: coach ? (row.notes || '') : (row.notes || ''), sections: row.run_sections || [], strengthSections: row.strength_sections || [], templateFallback: !!row.template_fallback, editable: !coach, action: action,
    };
    S.variant = 'planned'; S.planned = row; S.data = d;
    frame('planned', V.body('planned', d));
    bindActionFields();
    var b = document.getElementById('sd-body');
    if (global.SessionRefine && b) { var rh = document.createElement('div'); rh.className = 'sr-host'; rh.setAttribute('data-sr-host', ''); b.appendChild(rh); global.SessionRefine.mount(rh, row, function () { if (opts.onSaved) opts.onSaved(); }); }
  }
  function bindActionFields() {
    var b = document.getElementById('sd-body'); if (!b) return;
    b.querySelectorAll('[data-sd-field="short_reason"],[data-sd-field="move_day"],[data-sd-field="skip_reason"]').forEach(function (el) {
      el.addEventListener('change', function () { S.fields[el.getAttribute('data-sd-field')] = el.value; });
    });
  }
  function fieldVal(name) { var el = document.querySelector('#sd-body [data-sd-field="' + name + '"]'); return el ? el.value : ''; }
  /* After any plan action the Week and Log refresh without a reload. */
  function changed() {
    saved();
    try { document.dispatchEvent(new CustomEvent('plan:changed')); } catch (e) { /* ignore */ }
  }
  function planAction(url, body, okMsg, failMsg, keepOpen) {
    return json(url, 'POST', body || {}).then(function (r) {
      if (!r.ok) throw new Error();
      toast(okMsg); changed();
      if (keepOpen) load(S.ctx); else close();
    }).catch(function () { toast(failMsg); });
  }
  // ── done run ───────────────────────────────────────────────────────────────
  function normalizeRun(full) {
    full = full || {};
    var w = Object.assign({}, full.workout || {});
    var splits = Array.isArray(full.splits) ? full.splits : [];
    var sources = full.sources || {};
    var src = (w.source || '').toLowerCase();
    var hasStrava = !!sources.strava || src.indexOf('strava') >= 0 || !!w.strava_activity_pk || !!w.strava_activity_url;
    var hasStryd = !!sources.stryd || src.indexOf('stryd') >= 0 || !!w.stryd_activity_pk;
    if (hasStrava && !sources.strava) sources.strava = {};
    return {
      workout: w, splits: splits, sources: { strava: sources.strava || null, stryd: sources.stryd || null },
      unified: full.unified || {}, run_sections: full.run_sections || [], computed: full.computed || {},
      field_coverage: full.field_coverage || { strava: hasStrava, stryd: hasStryd, has_splits: splits.length > 0 },
      detected_profile: full.detected_profile || {}, computed_tss: full.computed_tss != null ? full.computed_tss : null,
      tss_method: full.tss_method || w.tss_method || 'none', tss: full.tss != null ? full.tss : w.tss, tss_partial: !!full.tss_partial,
      race: full.race || null, tss_block: full.tss_block, plan_match: full.plan_match, plan_vs_actual: full.plan_vs_actual, session_signal: full.session_signal,
      aerobic_decoupling: full.aerobic_decoupling, intensity_zones: full.intensity_zones, form: full.form,
      run_drawer: full.run_drawer || null,
    };
  }
  function clock(iso) {
    if (!iso) return '';
    var d = new Date(iso); if (isNaN(d.getTime())) return '';
    return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  }
  function loadRun(id) {
    return Promise.all([
      fetch('/api/workouts/' + encodeURIComponent(id) + '/full?streams=none', { credentials: 'same-origin' }).then(function (r) { if (!r.ok) throw new Error('full'); return r.json(); }),
      fetchPrefs(), fetchShoes(),
    ]).then(function (res) {
      var pm = (res[0].plan_match || {}).planned_id;
      return fetchAction(pm).then(function (a) { return function () { paintRun(normalizeRun(res[0]), res[1], a); }; });
    });
  }
  function paintRun(payload, prefs, action) {
    var w = payload.workout || {};
    var pm = payload.plan_match || {};
    var sub = (w.run_subtype || '').toLowerCase();
    var d = {
      workoutId: w.id, typeLabel: sub === 'race' ? 'Race' : 'Run',
      source: payload.sources.strava ? 'Strava' : payload.sources.stryd ? 'Stryd' : (w.source || ''),
      name: w.name || 'Run', date: w.workout_date, startTime: clock(w.start_time), distanceKm: w.distance_km, durationSec: w.duration_seconds,
      paceSec: w.duration_seconds && w.distance_km ? w.duration_seconds / w.distance_km : null,
      sections: payload.run_sections || [],
      race: payload.race ? { id: payload.race.id, name: payload.race.name, priority: payload.race.priority, estimateSeconds: payload.race.estimate_seconds, resultSeconds: payload.race.result_seconds } : null,
      plannedId: pm.planned_id || null, action: action, planName: pm.planned_name || '', movedFrom: pm.moved_from ? V.fmtDay(pm.moved_from) : '',
      avgHr: w.avg_hr, tss: payload.tss, tssNote: (payload.run_drawer || {}).tss_note || '', verdict: (payload.run_drawer || {}).verdict || null,
    };
    if ((payload.run_drawer || {}).source_label) d.source = payload.run_drawer.source_label;
    S.variant = 'run'; S.data = d; S.payload = payload;
    frame('run', V.body('run', d));
    bindActionFields();
    mountTags(w, true);
    var host = document.getElementById('sd-run-sections');
    var detailHost = document.createElement('div');
    detailHost.id = 'v2-rd4-host'; detailHost.className = 'rd4-drawer-host';
    host.appendChild(detailHost);
    var syncMeta = { skipHeader: true, answerFirst: !!payload.run_drawer, planSectionsHtml: V.runSections(d.sections), notesHtml: notesCard(w) };
    if (global.V2SyncStatus && typeof global.V2SyncStatus.lastDetail === 'function') {
      var det = global.V2SyncStatus.lastDetail(); var prov = (det && det.providers) || {};
      if (prov.strava) syncMeta.stravaLatest = { synced_at: prov.strava.last_success_at };
      if (prov.stryd) { syncMeta.strydLatest = { synced_at: prov.stryd.last_success_at }; syncMeta.strydConnected = prov.stryd.connected !== false; syncMeta.strydSyncState = prov.stryd.sync_state || ''; syncMeta.strydStatusReason = prov.stryd.status_reason || ''; }
    }
    if (!global.RunDetailView || !global.RunDetailView.render) { detailHost.innerHTML = '<p class="sd-sub">Run detail module failed to load. Refresh the page.</p>'; return; }
    if (!global.RunDetailView.render(detailHost, payload, prefs, syncMeta)) {
      detailHost.innerHTML = '<p class="sd-sub">Could not render run detail.</p>'; return;
    }
    if (payload.run_drawer) { wireRunExtras(w); return; }
    appendRunExtras(detailHost, payload, w);
  }
  function notesCard(w) {
    return '<section class="rd4-card"><label class="sd-lbl" for="sd-run-notes">Notes</label><textarea class="sd-ta" id="sd-run-notes" rows="2">' + esc(w.remarks || w.notes || '') + '</textarea></section>';
  }
  /* Old payloads without run_drawer keep the old extras. */
  function appendRunExtras(host, payload, w) {
    var extra = document.createElement('div');
    extra.className = 'sd-extra';
    extra.innerHTML = notesCard(w) + (w.id ? '<section class="rd4-card" hidden data-pacing-url="/api/workouts/' + encodeURIComponent(w.id) + '/pacing-check"></section>' : '');
    host.appendChild(extra);
    wireRunExtras(w);
  }
  function wireRunExtras(w) {
    var notes = document.getElementById('sd-run-notes');
    if (notes && w.id) notes.addEventListener('change', function () { json('/api/workouts/' + encodeURIComponent(w.id), 'PATCH', { remarks: notes.value }); });
  }
  function mountTags(w, isRun) {
    var host = document.getElementById('sd-pills');
    var api = global.V2SessionTags || global.V2FeelButtons;
    if (host && api && w.id) api.mount(host, {
      workoutId: w.id, isRun: !!isRun, runSubtype: w.run_subtype, suggestedSubtype: w.inferred_run_subtype, rpe: w.session_effort,
      onChange: function () { surfacesChanged(); }
    });
    /* #2131: strength gets a Strength / Plyo / Mobility type pill beside RPE, no empty slot. */
    if (host && !isRun && w.id && !host.querySelector('.sd-typepill')) {
      var t = /^plyo/i.test(w.workout_type || '') ? 'Plyo' : /^mobility/i.test(w.workout_type || '') ? 'Mobility' : 'Strength';
      var pill = document.createElement('span');
      pill.className = 'sd-typepill';
      pill.textContent = t;
      host.insertBefore(pill, host.firstChild);
    }
  }

  // ── done strength ──────────────────────────────────────────────────────────
  function loadStrength(id) {
    return fetch('/api/workouts/' + encodeURIComponent(id), { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('w'); return r.json(); })
      .then(function (w) { return function () { paintStrength(w); }; });
  }
  function paintStrength(w) {
    var board = w.strength_board || { tiles: [], sections: [] };
    var pm = w.plan_match || {};
    var d = {
      workoutId: w.id, typeLabel: /^plyo/i.test(w.workout_type || '') ? 'Plyo' : /^mobility/i.test(w.workout_type || '') ? 'Mobility' : 'Strength',
      source: w.source ? (/strava|stryd/i.test(w.source) ? w.source.charAt(0).toUpperCase() + w.source.slice(1).toLowerCase() : 'Logged on phone') : 'Logged',
      name: w.name || 'Strength', date: w.workout_date, startTime: clock(w.start_time),
      tiles: board.tiles || [],
      plannedId: pm.planned_id || null, planName: pm.planned_name || '', plannedBy: pm.source === 'coach' || pm.source === 'support' ? 'Coach' : '',
      sectionsHtml: V.strengthBoard(board, signalHtml(w)),
    };
    S.variant = 'strength'; S.data = d; S.payload = { workout: w };
    frame('strength', V.body('strength', d));
    mountTags(w, false);
    if (global.FitnessSignalTable) global.FitnessSignalTable.wire(document.getElementById('sd-body'));
    var seq = S.seq;
    fetch('/api/workouts/' + encodeURIComponent(w.id) + '/session-versions', { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : { versions: [] }; })
      .then(function (p) {
        var vs = p.versions || [];
        var b = document.getElementById('sd-body');
        if (seq !== S.seq || !vs.length || !b) return;
        var li = vs.map(function (v) {
          return '<li>' + esc(V.fmtDay(String(v.saved_at || '').slice(0, 10))) + ' — ' + esc(v.summary_line || '') + ' (TSS ' + esc(String(Math.round(v.tss || 0))) + ')</li>';
        }).join('');
        b.insertAdjacentHTML('beforeend', '<details class="sd-acc"><summary><span>Edits to this session</span><span class="sd-sp">▾</span></summary><div class="sd-acc-in"><ul class="sd-hist">' + li + '</ul></div></details>');
      }).catch(function () {});
  }
  function signalHtml(w) {
    return global.FitnessSignalTable ? global.FitnessSignalTable.render(w, { kind: 'strength' }) : '';
  }

  /* #2332 Skip and Discard act at once and offer Undo (unskip / restore-drafts: the owners of the reverse). */
  function undoToast(msg, onUndo) {
    if (global.V2Toast) global.V2Toast.show(msg, { actionLabel: 'Undo', onAction: onUndo, ms: 8000 }); else toast(msg);
  }
  function skipNow(pid) {
    var cb = S.ctx && S.ctx.onSaved;
    json('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', 'POST', {}).then(function (r) { if (!r.ok) throw new Error(); close(); saved(); undoToast('Skipped', function () {
      json('/api/planned-sessions/' + encodeURIComponent(pid) + '/unskip', 'POST', {}).then(function (x) { if (!x.ok) throw new Error(); toast('Skip undone'); changed(); if (cb) cb(); }).catch(function () { toast('Could not undo'); });
    }); }).catch(function () { toast('Could not skip session'); });
  }
  function discardNow(pid) {
    send('/api/plan/drafts/' + encodeURIComponent(pid), { method: 'DELETE' }).then(function (r) { if (!r.ok) throw new Error(); return r.json(); }).then(function (j) {
      close(); changed();
      undoToast('Draft discarded', function () {
        json('/api/plan/weeks/' + encodeURIComponent(j.week_start) + '/restore-drafts', 'POST', { drafts: j.drafts || [] })
          .then(function (x) { if (!x.ok) throw new Error(); toast('Draft restored'); changed(); }).catch(function () { toast('Could not undo'); });
      });
    }).catch(function () { toast('Could not discard draft'); });
  }

  // ── chrome + actions ───────────────────────────────────────────────────────
  function bindChrome() {
    var q = function (id) { return document.getElementById(id); };
    if (q('sd-close')) q('sd-close').onclick = close;
    if (q('sd-prev')) q('sd-prev').onclick = function () { step(-1); };
    if (q('sd-next')) q('sd-next').onclick = function () { step(1); };
    if (q('sd-consult')) q('sd-consult').onclick = consult;
    if (q('sd-camera')) q('sd-camera').onclick = camera;
    if (q('sd-name-edit')) q('sd-name-edit').onclick = editName;
    var root = els().body;
    root.querySelectorAll('[data-sd-act]').forEach(function (a) {
      a.onclick = function (ev) { ev.preventDefault(); act(a.getAttribute('data-sd-act'), a); };
    });
  }
  function step(dir) {
    var i = S.index + dir;
    if (i < 0 || i >= S.ids.length) return;
    S.index = i;
    var o = Object.assign({}, S.ctx, { workoutId: S.ids[i], kind: '' });
    S.ctx = o;
    load(o);
  }
  function consult() {
    var id = (S.data && S.data.workoutId) || (S.planned && S.planned.id);
    if (!id) return;
    fetch('/api/sessions/' + encodeURIComponent(id) + '/consult-prompt', { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (data) {
        var label = data.kind === 'race' ? 'race debrief' : 'session review';
        var msg = 'Copied · ' + label + ' · ' + (data.chars || 0).toLocaleString() + ' chars' + (data.missing && data.missing.length ? ' · Not available: ' + data.missing.join(', ') : '');
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(data.prompt || '').then(function () { toast(msg); }).catch(function () { toast('Could not copy'); });
        else toast('Copy unavailable');
      }).catch(function () { toast('Could not build consult prompt'); });
  }
  function camera() {
    var host = document.getElementById('v2-rd4-host') || document.getElementById('sd-body');
    if (!host || !global.RunScreenshot || !global.RunScreenshot.capture) { toast('Screenshot picker failed to load. Refresh the page.'); return; }
    global.RunScreenshot.capture(host, { workout: (S.payload && S.payload.workout) || {}, full: S.payload, toast: toast });
  }
  function editName() {
    var el = document.getElementById('sd-name'); var w = S.data;
    if (!el || !w || !w.workoutId) return;
    var inp = document.createElement('input');
    inp.type = 'text'; inp.className = 'sd-in sd-name-in'; inp.value = el.textContent; inp.maxLength = 200;
    el.style.display = 'none'; el.parentNode.insertBefore(inp, el.nextSibling); inp.focus(); inp.select();
    var done = false;
    function restore(v) { if (inp.parentNode) inp.parentNode.removeChild(inp); el.textContent = v; el.style.display = ''; }
    function commit() {
      if (done) return; done = true;
      var v = inp.value.trim();
      if (!v || v === el.textContent) { restore(el.textContent); return; }
      json('/api/workouts/' + encodeURIComponent(w.workoutId), 'PATCH', { name: v }).then(function (r) {
        if (!r.ok) throw new Error(); return r.json();
      }).then(function (u) {
        restore((u && u.name) || v);
        if (w) w.name = (u && u.name) || v;
        if (global.TrainingLog && global.TrainingLog.patchWorkoutFromDetail) global.TrainingLog.patchWorkoutFromDetail(u || { id: w.workoutId, name: v });
        surfacesChanged();
      }).catch(function () { restore(el.textContent); toast('Could not rename'); });
    }
    inp.addEventListener('blur', commit);
    inp.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); commit(); }
      if (ev.key === 'Escape') { ev.stopPropagation(); done = true; restore(el.textContent); }
    });
  }
  function surfacesChanged() {
    try { window.dispatchEvent(new CustomEvent("v2:log-refresh")); } catch (e) {}
    if (S.ctx && S.ctx.onSaved) S.ctx.onSaved();
  }
  function saved() { surfacesChanged(); }
  function act(name, el) {
    if (name === 'retry') { load(S.ctx); return; }
    if (name === 'copy-ids') { V.copyIds(currentIds(), toastCopied); return; }
    var pid = S.planned ? S.planned.id : (S.data && S.data.plannedId);
    if (pid && S.data && S.data.action) {
      var A = S.data.action;
      if (name === 'keep-partial') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/partial', { action: 'keep', short_reason: fieldVal('short_reason') || null }, 'Kept as partial', 'Could not save', true); return; }
      if (name === 'count-done') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/partial', { action: 'count_as_done', short_reason: fieldVal('short_reason') || null }, 'Counted as done', 'Could not save', true); return; }
      if (name === 'separate') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/separate', {}, 'Marked as a separate session', 'Could not save', false); return; }
      if (name === 'skip-plan') { planAction('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', { reason: fieldVal('skip_reason') || 'other' }, 'Skipped', 'Could not skip session', false); return; }
      if (name === 'move-day' || name === 'move-plan') {
        var day = name === 'move-day' ? fieldVal('move_day') : '';
        if (!day) { var o2 = S.ctx; close(); if (global.V2SessionEditor && global.V2SessionEditor.openPlanned) global.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: A.planned_date, weekStart: o2.weekStart, onSaved: changed }); return; }
        json('/api/planned-sessions/' + encodeURIComponent(pid), 'PATCH', { planned_date: day, confirm_warnings: true }).then(function (r) {
          if (!r.ok) throw new Error(); toast('Moved to ' + V.fmtDay(day)); changed(); close();
        }).catch(function () { toast('Could not move session'); });
        return;
      }
      if (name === 'log-it') {
        var o = S.ctx; close();
        if (global.V2SessionEditor && global.V2SessionEditor.openLogged && A.workout_id) { global.V2SessionEditor.openLogged({ workoutId: A.workout_id, onSaved: changed }); return; }
        // The Log page owns "Log it late" (prefill + match on save); elsewhere open the plan in the editor.
        var ev = new CustomEvent('plan:log-it', { cancelable: true, detail: { plannedId: pid, date: A.planned_date } });
        if (document.dispatchEvent(ev) && global.V2SessionEditor && global.V2SessionEditor.openPlanned) {
          global.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: A.planned_date, weekStart: o.weekStart, onSaved: changed });
        }
        return;
      }
    }
    if (S.variant === 'planned') {
      if (name === 'keep' && S.planned && S.planned.plan_source === 'draft') {
        json('/api/plan/drafts/' + encodeURIComponent(pid) + '/accept', 'POST', {})
          .then(function (r) { if (!r.ok) throw new Error(); toast('Kept'); changed(); close(); }).catch(function () { toast('Could not keep session'); });
        return;
      }
      if (name === 'discard' && S.planned && S.planned.plan_source === 'draft') { discardNow(pid); return; }
      if (name === 'done') { close(); saved(); return; }
      if (name === 'skip') { skipNow(pid); return; }
      if (name === 'edit') {
        var o = S.ctx; close();
        if (global.V2SessionEditor && global.V2SessionEditor.openPlanned) global.V2SessionEditor.openPlanned({ row: S.planned, sessionId: pid, plannedDate: S.planned.planned_date, weekStart: o.weekStart, onSaved: o.onSaved });
        return;
      }
      return;
    }
    if (name === 'edit') {
      if (S.variant === 'strength' && global.V2SessionEditor && global.V2SessionEditor.openLogged) { var oe = S.ctx || {}; close(); global.V2SessionEditor.openLogged({ workoutId: S.data.workoutId, onSaved: oe.onSaved }); return; }
      if (S.variant === 'strength' && global.V2StrengthDrawer) { global.V2StrengthDrawer.openEdit(S.data.workoutId); return; }
      editName(); return;
    }
    if (name === 'log-sets' && S.variant === 'strength' && global.V2SessionEditor && global.V2SessionEditor.openLogged) { var ol = S.ctx || {}; close(); global.V2SessionEditor.openLogged({ workoutId: S.data.workoutId, onSaved: ol.onSaved, focusSection: 0 }); return; }
    if (name === 'unlink' && pid) {
      send('/api/planned-sessions/' + encodeURIComponent(pid) + '/unmatch', { method: 'POST' }).then(function (r) { if (!r.ok) throw new Error(); toast('Unlinked'); changed(); load(S.ctx); }).catch(function () { toast('Could not unlink session'); });
      return;
    }
    if (name === 'match') { toast('Pick the plan from the Week board, then use Log it.'); return; }
    if (name === 'more') {
      var wid = S.data && S.data.workoutId; if (!wid) return;
      if (S.data.race) { raceMenu(wid); return; }
      moreMenu(wid); return;
      send('/api/workouts/' + encodeURIComponent(wid) + '/duplicate', { method: 'POST' }).then(function (r) { if (!r.ok) throw new Error(); toast('Duplicated'); saved(); }).catch(function () { toast('Could not duplicate'); });
    }
  }

  /* #2222 ⋯ More: Duplicate / Copy session id (the id footer moved here). */
  function moreMenu(wid) {
    var foot = document.querySelector('.sd-more');
    if (!foot) return;
    var old = foot.querySelector('.sd-race-menu'); if (old) { old.remove(); return; }
    var m = document.createElement('div'); m.className = 'sd-race-menu'; m.setAttribute('role', 'menu');
    m.innerHTML = '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" role="menuitem" data-more-act="dup">Duplicate</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" role="menuitem" data-more-act="copy">Copy session id</button>';
    foot.appendChild(m);
    m.onclick = function (ev) {
      var a = ev.target.getAttribute('data-more-act'); if (!a) return;
      m.remove();
      if (a === 'copy') { V.copyIds(currentIds(), toastCopied); return; }
      send('/api/workouts/' + encodeURIComponent(wid) + '/duplicate', { method: 'POST' }).then(function (r) { if (!r.ok) throw new Error(); toast('Duplicated'); saved(); }).catch(function () { toast('Could not duplicate'); });
    };
  }

  /* #2186 race session ⋯ More: Unlink from race / Link another run (POST /api/races/{id}/workout, the owner). */
  function raceMenu(wid) {
    var r = S.data.race, foot = document.querySelector('.sd-more');
    if (!foot || foot.querySelector('.sd-race-menu')) return;
    var m = document.createElement('div'); m.className = 'sd-race-menu'; m.setAttribute('role', 'menu');
    m.innerHTML = '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" role="menuitem" data-race-act="unlink">Unlink from race</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" role="menuitem" data-race-act="relink">Link another run</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" role="menuitem" data-race-act="dup">Duplicate</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" role="menuitem" data-race-act="copy">Copy session id</button>';
    foot.appendChild(m);
    m.onclick = function (ev) {
      var a = ev.target.getAttribute('data-race-act'); if (!a) return;
      if (a === 'copy') { m.remove(); V.copyIds(currentIds(), toastCopied); return; }
      if (a === 'dup') { m.remove(); send('/api/workouts/' + encodeURIComponent(wid) + '/duplicate', { method: 'POST' }).then(function (x) { if (!x.ok) throw new Error(); toast('Duplicated'); saved(); }).catch(function () { toast('Could not duplicate'); }); return; }
      if (a === 'unlink') {
        json('/api/races/' + encodeURIComponent(r.id) + '/workout', 'POST', { workout_id: null })
          .then(function (x) { if (!x.ok) throw new Error(); toast('Unlinked from race'); changed(); close(); }).catch(function () { toast('Could not unlink'); });
        return;
      }
      m.innerHTML = '<span class="sd-sub">Pick the run in Season, then use Link run.</span><a class="sd-link" href="' + (global.RaceLink ? global.RaceLink.seasonHref(r.id) : '#') + '">Open Season ›</a>';
    };
  }

  global.V2SessionDrawer = { currentIds: currentIds, open: open, close: close, clearLookups: clearLookups, _state: S };
})(window);
;/* --- /js/pacing-check.js --- */
/* W-2 Pacing check section. All numbers come from /pacing-check (services/pacing_check.py);
   this file only formats and draws. Hydrates any [data-pacing-url] placeholder. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  function pace(s) { if (!s) return "—"; s = Math.round(s); return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }
  function clock(s) { s = Math.abs(Math.round(s)); var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60); return h ? h + ":" + ("0" + m).slice(-2) + ":" + ("0" + (s % 60)).slice(-2) : m + ":" + ("0" + (s % 60)).slice(-2); }

  function chart(c) {
    if (!c || !c.cap || !c.rest) return "";
    var max = Math.max(c.cap, c.rest) * 1.1;
    function bar(label, v, color, y) {
      return '<text x="0" y="' + (y + 14) + '" font-size="12" fill="currentColor">' + label + '</text>' +
        '<rect x="90" y="' + y + '" width="' + Math.round(v / max * 220) + '" height="18" rx="3" fill="' + color + '"></rect>' +
        '<text x="' + (96 + Math.round(v / max * 220)) + '" y="' + (y + 14) + '" font-size="12" fill="currentColor">' + pace(v) + '/km</text>';
    }
    return '<svg class="pc-chart" viewBox="0 0 380 56" width="100%" role="img" aria-label="First km versus rest pace">' +
      bar("First km", c.cap, "#0F4C81", 2) + bar("Rest", c.rest, "#8aa0bd", 30) + "</svg>";
  }

  function html(d) {
    var a = d.start_vs_rest, f = d.fade, b = d.cap_breaches, rows = [];
    rows.push("<li>First " + esc(d.cap_km) + " km: " + pace(a.cap.pace) + "/km" + (a.cap.hr ? ", HR " + a.cap.hr : "") + (a.cap.power ? ", " + a.cap.power + " W" : "") +
      " · rest: " + pace(a.rest.pace) + "/km" + (a.rest.hr ? ", HR " + a.rest.hr : "") + (a.rest.power ? ", " + a.rest.power + " W" : "") + "</li>");
    if (f.second_vs_first_pct != null) rows.push("<li>Second half " + (f.second_vs_first_pct >= 0 ? f.second_vs_first_pct + "% slower" : Math.abs(f.second_vs_first_pct) + "% faster") + " than the first" + (f.first_slow_km ? "; first slow km " + f.first_slow_km : "") + "</li>");
    if (b.km.length) rows.push("<li>Over the cap at km " + b.km.join(", ") + (b.peak_hr ? "; peak HR " + b.peak_hr : "") + "</li>");
    if (d.walk_breaks.length) rows.push("<li>Likely walk breaks at km " + d.walk_breaks.join(", ") + "</li>");
    var cmp = d.comparison;
    if (cmp) rows.push("<li>vs " + esc(cmp.name) + " (" + esc(cmp.date.slice(0, 4)) + "): " + (cmp.finish_delta_seconds >= 0 ? "+" : "−") + clock(cmp.finish_delta_seconds) +
      "; then " + pace(cmp.cap_pace) + " start, " + pace(cmp.rest_pace) + " rest" + (cmp.fade_pct != null ? ", fade " + cmp.fade_pct + "%" : "") + "</li>");
    return '<h3 class="rv-subtitle">Pacing check</h3><p id="pc-verdict"><b>' + esc(d.verdict) + "</b></p>" + chart(d.chart) + '<ul class="pc-list">' + rows.join("") + "</ul>";
  }

  function hydrate(el) {
    if (el.getAttribute("data-pc-done")) return;
    el.setAttribute("data-pc-done", "1");
    fetch(el.getAttribute("data-pacing-url"), { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (!d || !d.available) { el.hidden = true; return; }
      el.innerHTML = html(d); el.hidden = false;
    }).catch(function () { el.hidden = true; });
  }
  function scan() { Array.prototype.forEach.call(document.querySelectorAll("[data-pacing-url]"), hydrate); }
  global.PacingCheck = { html: html, scan: scan };
  if (typeof document !== "undefined") {
    new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
    scan();
  }
})(typeof window !== "undefined" ? window : this);
;/* --- /js/v2-session-editor.js --- */
/* #2106 Strength editor: JSON first, section cards beside it, live sync.
   Board: docs/revamp/mocks/v3/StrengthEditor.dc.html. One JSON (schema_version 2) is the
   source of truth; the cards, estimate and Form tab are all views of it.
   Used for planned sessions (Week drawer Edit) and logged sessions (Log drawer Edit). */
(function (global) {
  'use strict';

  /** @type {'planned'|'logged'} */
  var SESSION_EDITOR_MODE_PLANNED = 'planned';
  var SESSION_EDITOR_MODE_LOGGED = 'logged';
  var LOGGED_DELEGATE_MARKER = 'v2-strength-editor-mode';

  var esc = global.AppCommon.escapeHtml.bind(global.AppCommon);
  var S = null; // live editor state, one per open drawer
  var prevFocus = null;

  // ── section vocabulary (matches backend/services/strength_sections.py) ──────
  var BADGE = {
    warmup: ['WARM-UP', 'background:#e3f6dc;color:#2d5e10'],
    straight: ['STRAIGHT SETS', 'background:#0b1530;color:#e4ff52'],
    superset: ['SUPERSET', 'background:#ece8fb;color:#4b2a9a'],
    circuit: ['CIRCUIT', 'background:#ece8fb;color:#4b2a9a'],
    interval: ['INTERVAL', 'background:#fde4e4;color:#8a1c1c'],
    emom: ['INTERVAL', 'background:#fde4e4;color:#8a1c1c'],
    cooldown: ['COOL-DOWN', 'background:#dff0ff;color:#0f4c81'],
  };
  var LETTERED = { superset: 1, circuit: 1, interval: 1, emom: 1 };
  var TYPES = ['warmup', 'straight', 'superset', 'interval', 'emom', 'circuit', 'cooldown'];
  var LEGACY_TYPE = { hold: 'straight' };

  // ── run sections (#2322): lean stored shape, chips and numbers come from the backend ──
  var RUN_KIND_TYPE = { warmup: 'warmup', main: 'run_main', cooldown: 'cooldown', reps: 'interval' };
  var RUN_KIND_LABEL = { warmup: 'Warm-up', main: 'Main', reps: 'Reps', cooldown: 'Cool-down' };
  var RUN_ZONES = [['easy', 'Easy'], ['steady', 'Steady'], ['tempo', 'Tempo'], ['threshold', 'Threshold'], ['race_pace', 'Race pace'], ['hard', 'Hard']];
  var RECOVERY_KINDS = [['jog', 'Jog'], ['walk', 'Walk'], ['stand', 'Stand']];
  var RUN_BADGE = {
    warmup: 'background:#e3f6dc;color:#2d5e10', main: 'background:#0b1530;color:#e4ff52',
    reps: 'background:#fde4e4;color:#8a1c1c', cooldown: 'background:#dff0ff;color:#0f4c81',
  };
  function isRun(sec) { return !!sec && (sec.type === 'run_main' || (sec.kind && RUN_KIND_TYPE[sec.kind])); }
  function runKind(sec) {
    if (sec.kind && RUN_KIND_TYPE[sec.kind]) return sec.kind;
    return { warmup: 'warmup', cooldown: 'cooldown', interval: 'reps' }[sec.type] || 'main';
  }
  /** The derived row of section si (chip, pace, power, km) from the last validate / drawer payload. */
  function derivedRow(st, si) {
    var d = (st.derived && st.derived.sections) || (st.ctx && st.ctx.derived && st.ctx.derived.sections) || [];
    return d[si] || null;
  }
  function runChip(st, sec, si) {
    var row = derivedRow(st, si);
    return (row && row.chip) || RUN_KIND_LABEL[runKind(sec)];
  }

  var SNIPPETS = [
    { key: 'warmup', label: 'Warm-up', sec: { type: 'warmup', name: 'Warm-up', params: { minutes: 6 }, exercises: [{ name: 'Arm circles + band pull-apart', sets: [{ reps: 15 }, { reps: 15 }] }] } },
    { key: 'straight', label: 'Straight sets', sec: { type: 'straight', name: 'Straight sets', params: { rest_s: 120 }, exercises: [{ name: 'Back squat', sets: [{ reps: 5, kg: 60 }, { reps: 5, kg: 60 }, { reps: 5, kg: 60 }] }] } },
    { key: 'superset', label: 'Superset', sec: { type: 'superset', name: 'Superset', params: { rounds: 3, rest_s: 90 }, exercises: [{ name: 'Exercise A', sets: [{ reps: 8 }] }, { name: 'Exercise B', sets: [{ reps: 8 }] }] } },
    { key: 'interval', label: 'Interval (40/20)', sec: { type: 'interval', name: '40/20', params: { rounds: 6, work_s: 40, rest_s: 20 }, exercises: [{ name: 'Exercise A' }, { name: 'Exercise B' }] } },
    { key: 'emom', label: 'EMOM', sec: { type: 'emom', name: 'EMOM', params: { rounds: 10, work_s: 40, rest_s: 20 }, exercises: [{ name: 'Exercise A' }, { name: 'Exercise B' }] } },
    { key: 'circuit', label: 'Circuit', sec: { type: 'circuit', name: 'Circuit', params: { rounds: 3, rest_s: 60 }, exercises: [{ name: 'Exercise A', sets: [{ reps: 10 }] }, { name: 'Exercise B', sets: [{ reps: 10 }] }, { name: 'Exercise C', sets: [{ reps: 10 }] }] } },
    { key: 'cooldown', label: 'Cool-down', sec: { type: 'cooldown', name: 'Cool-down', params: { minutes: 5 }, exercises: [{ name: 'Calf stretch', sets: [{ time_s: 30, side: 'each' }] }] } },
  ];

  // + Section on a run (#2349): lean run sections only. Warm-up goes first, Cool-down last, the rest after the selected one.
  var RUN_SNIPPETS = [
    { key: 'r-warmup', label: 'Warm-up', hint: '10 min easy, goes first', sec: { type: 'warmup', kind: 'warmup', zone: 'easy', params: { minutes: 10 } } },
    { key: 'r-main', label: 'Main', hint: '20 min easy', sec: { type: 'run_main', kind: 'main', zone: 'easy', params: { minutes: 20 } } },
    { key: 'r-reps', label: 'Reps', hint: '6 × 2 min hard, 2 min jog', sec: { type: 'interval', kind: 'reps', zone: 'hard', recovery_kind: 'jog', params: { rounds: 6, work_s: 120, rest_s: 120 } } },
    { key: 'r-strides', label: 'Strides', hint: '6 × 20 s, 60 s easy', sec: { type: 'interval', kind: 'reps', name: 'Strides', zone: 'steady', recovery_kind: 'jog', params: { rounds: 6, work_s: 20, rest_s: 60 } } },
    { key: 'r-cooldown', label: 'Cool-down', hint: '10 min easy, goes last', sec: { type: 'cooldown', kind: 'cooldown', zone: 'easy', params: { minutes: 10 } } },
  ];
  /** Where a new section goes: Warm-up first, Cool-down last, the others after the selected section or before the cool-down. */
  function snippetIndex(sections, key, selected) {
    var n = sections.length;
    if (key === 'r-warmup') return 0;
    if (key === 'r-cooldown') return n;
    var at = selected == null || selected < 0 ? n : Math.min(selected + 1, n);
    var last = sections[n - 1];
    if (last && isRun(last) && runKind(last) === 'cooldown' && at > n - 1) at = n - 1;
    if (sections[0] && isRun(sections[0]) && runKind(sections[0]) === 'warmup' && at < 1) at = 1;
    return Math.max(at, 0);
  }
  function snippetsFor(st) {
    return st && st.lastValid && st.lastValid.kind === 'run' ? RUN_SNIPPETS : SNIPPETS;
  }
  function isRunSession(st) { return !!(st && st.lastValid && st.lastValid.kind === 'run'); }
  /** The name a run section gets from its kind and zone (an earlier or JSON-set name is kept). */
  var ZONE_LABEL = { easy: 'Easy', steady: 'Steady', tempo: 'Tempo', threshold: 'Threshold', race_pace: 'Race pace', hard: 'Hard' };
  function autoRunName(kind, zone) { return kind === 'main' ? (ZONE_LABEL[zone] || 'Main') : RUN_KIND_LABEL[kind]; }
  function isAutoRunName(name) {
    if (!name) return true;
    return Object.keys(RUN_KIND_LABEL).some(function (k) { return RUN_KIND_LABEL[k] === name; }) ||
      Object.keys(ZONE_LABEL).some(function (z) { return ZONE_LABEL[z] === name; });
  }
  /** Move section ``from`` so it ends at index ``to`` (pure; tests drive it). */
  function moveSection(sections, from, to) {
    if (from < 0 || from >= sections.length) return sections;
    to = Math.max(0, Math.min(sections.length - 1, to));
    var it = sections.splice(from, 1)[0];
    sections.splice(to, 0, it);
    return sections;
  }

  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function fmt(obj) { return JSON.stringify(obj, null, 2); }

  // ── pure model helpers (also exposed for tests) ─────────────────────────────
  function ensureBlocks(structure) {
    var out = Object.assign({}, structure || {});
    if (!Array.isArray(out.sections) || !out.sections.length) {
      out.sections = [{ type: 'straight', params: {}, exercises: out.exercises || [] }];
      delete out.exercises;
    }
    out.sections = out.sections.map(function (s) {
      var t = LEGACY_TYPE[s.type] || s.type || 'straight';
      if (isRun(s)) return Object.assign({}, s, { type: t, params: s.params || {} }); // #2322 run sections have no exercises
      return Object.assign({}, s, { type: t, params: s.params || {}, exercises: s.exercises || [] });
    });
    if (!out.schema_version) out.schema_version = 2;
    if (!out.kind) out.kind = 'strength';
    return out;
  }

  /** Start/end line (1-based) of every object in the top-level "sections" array. Tolerates broken JSON. */
  function sectionLines(text) {
    var out = [], stack = [], line = 1, i = 0, n = text.length;
    while (i < n) {
      var c = text[i];
      if (c === '\n') { line++; i++; continue; }
      if (c === '"') {
        var j = i + 1, s = '';
        while (j < n && text[j] !== '"') {
          if (text[j] === '\\') { s += text[j + 1] || ''; j += 2; continue; }
          if (text[j] === '\n') break;
          s += text[j++];
        }
        var k = j + 1;
        while (k < n && /\s/.test(text[k]) && text[k] !== '\n') k++;
        if (stack.length && text[k] === ':') stack[stack.length - 1].key = s;
        i = j + 1;
        continue;
      }
      if (c === '{' || c === '[') {
        var top = stack[stack.length - 1];
        var frame = { ch: c, parentKey: top ? top.key : null, sec: false };
        if (c === '{' && top && top.ch === '[' && top.parentKey === 'sections' && stack.length === 2) {
          frame.sec = true;
          out.push({ start: line, end: null });
        }
        stack.push(frame);
      } else if (c === '}' || c === ']') {
        var f = stack.pop();
        if (f && f.sec) out[out.length - 1].end = line;
      }
      i++;
    }
    var last = line;
    out.forEach(function (r) { if (r.end == null) r.end = last; });
    return out;
  }

  function parseErrorLine(err, text) {
    var m = /line (\d+)/.exec(err.message || '');
    if (m) return parseInt(m[1], 10);
    m = /position (\d+)/.exec(err.message || '');
    if (m) return text.slice(0, parseInt(m[1], 10)).split('\n').length;
    return 1;
  }

  function sectionAtLine(ranges, line) {
    var idx = -1;
    ranges.forEach(function (r, i) { if (r.start <= line) idx = i; });
    return idx;
  }

  /** Apply the current text to the state: parse, remember the last valid object. */
  function applyText(st, text) {
    st.text = text;
    st.syntax = null;
    try {
      var obj = JSON.parse(text);
      if (!obj || typeof obj !== 'object' || Array.isArray(obj)) throw new SyntaxError('session must be an object');
      st.lastValid = obj;
    } catch (err) {
      st.syntax = { line: parseErrorLine(err, text), message: String(err.message || 'invalid JSON').replace(/ in JSON.*$/, '') };
    }
    return st;
  }

  /** Errors from POST /api/sessions/validate: [{path, line, message}] */
  function setSchemaErrors(st, errors) {
    st.schema = errors && errors.length ? errors : null;
  }

  function errorFor(st, si) {
    if (st.syntax) {
      var ranges = sectionLines(st.text);
      var at = sectionAtLine(ranges, st.syntax.line);
      if (at < 0 && st.lastValid && st.lastValid.sections && st.lastValid.sections.length) at = 0;
      if (at === si) return { line: st.syntax.line, message: st.syntax.message };
      return null;
    }
    if (st.schema) {
      for (var i = 0; i < st.schema.length; i++) {
        var m = /^sections\[(\d+)\]/.exec(st.schema[i].path || '');
        if (m && parseInt(m[1], 10) === si) {
          var ranges2 = sectionLines(st.text);
          var pretty = st.text === fmt(st.lastValid);
          var line = pretty && st.schema[i].line ? st.schema[i].line : (ranges2[si] ? ranges2[si].start : 1);
          return { line: line, message: st.schema[i].message };
        }
      }
    }
    return null;
  }

  function canSave(st) {
    return !!(st && !st.picking && st.lastValid && !st.syntax && !st.schema && Array.isArray(st.lastValid.sections));
  }

  function metaText(sec) {
    var p = sec.params || {};
    var t = sec.type;
    if ((t === 'warmup' || t === 'cooldown') && p.minutes) return p.minutes + ' min';
    if (LETTERED[t] && p.rounds) return p.rounds + (p.rounds === 1 ? ' round' : ' rounds');
    if (t === 'straight' && p.rest_s) return 'rest ' + Math.floor(p.rest_s / 60) + ':' + ('0' + (p.rest_s % 60)).slice(-2);
    if (p.minutes) return p.minutes + ' min';
    return '';
  }

  function runSub(st, sec, si) {
    var row = derivedRow(st, si) || {}, p = sec.params || {}, out = [];
    if (p.rounds) out.push(p.rounds + ' ×');
    if (row.pace_text) out.push(row.pace_text);
    if (row.power_text) out.push(row.power_text);
    if (!out.length && p.minutes) out.push(p.minutes + ' min');
    return out.join(' · ');
  }

  function doneChip(set) {
    var reps = set.done_reps, kg = set.done_kg, t = set.done_time_s;
    if (reps == null && kg == null && t == null) return null;
    var parts = [];
    if (reps != null) parts.push(String(reps));
    if (kg != null) parts.push((parts.length ? '× ' : '') + kg + ' kg');
    if (t != null) parts.push(t + ' s');
    return parts.join(' ');
  }

  /** Rows of one section. ``pv`` is the backend preview of that section (#2333): the sets × reps @ RPE text and
   *  the last-time hint come from session_cards.strength_rows, never computed here. Done sets keep their style. */
  function cardRows(sec, letter, pv, si, hlRow) {
    var prows = (pv && pv.rows) || [];
    return (sec.exercises || []).map(function (ex, ei) {
      var done = (ex.sets || []).map(doneChip).filter(Boolean);
      var pr = prows.filter(function (r) { return r.name === ex.name; })[0] || prows[ei] || null;
      var sets = done.length ? [{ text: done.join(' · '), cls: 'ok' }] : (pr && pr.text ? [{ text: pr.text, cls: '' }] : null);
      return {
        label: (letter || '') + (ei + 1),
        name: ex.name || '',
        last: pr && pr.last ? pr.last : '',
        done: done.length > 0,
        hl: !!(hlRow && hlRow.si === si && hlRow.ei === ei),
        ei: ei,
        sets: sets,
      };
    });
  }

  function previewSections(st) {
    var pv = st.preview && st.preview.sections;
    return Array.isArray(pv) ? pv : [];
  }
  function totalHtml(st) {
    var t = st.preview && st.preview.total;
    var m = st.est && st.est.method ? st.est.method : 'Time × RPE factor, plus per-exercise weight where set in admin.';
    return t ? '<div class="se-total" title="' + esc(m) + '"><b>Total</b><span>' + esc(t) + '</span></div>' : '';
  }

  /** Right column: one card per section, exercise names only. The last valid cards stay while the text is broken. */
  function renderBlocks(st) {
    var obj = st.lastValid ? ensureBlocks(st.lastValid) : null;
    if (!obj) return '';
    var V = global.SessionDrawerView;
    var letter = 0;
    return obj.sections.map(function (sec, si) {
      var b = isRun(sec) ? [runChip(st, sec, si).toUpperCase(), RUN_BADGE[runKind(sec)]] : (BADGE[sec.type] || BADGE.straight);
      var ch = LETTERED[sec.type] ? String.fromCharCode(65 + (letter++ % 26)) : '';
      var pv = previewSections(st)[si] || null;
      var run = isRun(sec);
      // run sections: chip, minutes, pace and power from the backend, no repeated name (#2333)
      var sub = run ? (pv ? [pv.minutes, pv.pace, pv.power].filter(Boolean).join(' · ') || runSub(st, sec, si) : runSub(st, sec, si)) : (metaText(sec) || (pv && pv.minutes) || '');
      var card = {
        badge: b[0], badgeStyle: b[1], name: run ? '' : (sec.name || b[0].charAt(0) + b[0].slice(1).toLowerCase()),
        sub: sub, rows: cardRows(sec, ch, pv, si, st.hlRow),
      };
      var inner = V && V.sectionCard ? V.sectionCard(card) : '<div class="sd-sec"><b>' + esc(card.name) + '</b></div>';
      var err = errorFor(st, si);
      var cls = 'se-card' + (err ? ' is-err' : '') + (st.hlIdx === si ? ' is-hl' : '');
      return '<div class="' + cls + '" data-si="' + si + '" role="button" tabindex="0" aria-label="Jump to ' + esc(card.name) + ' in the JSON">' +
        inner + (err ? '<div class="se-err">Line ' + err.line + ' · ' + esc(err.message) + '</div>' : '') + '</div>';
    }).join('') + totalHtml(st);
  }

  // ── DOM plumbing ────────────────────────────────────────────────────────────
  function els() {
    return {
      backdrop: document.getElementById('v2-session-editor-backdrop'),
      drawer: document.getElementById('v2-session-editor'),
      body: document.getElementById('v2-session-editor-body'),
      closeBtn: document.getElementById('v2-session-editor-close'),
    };
  }
  function $(sel) { var e = els(); return e.body ? e.body.querySelector(sel) : null; }

  function showDrawer() {
    var e = els();
    if (e.backdrop) { e.backdrop.hidden = false; e.backdrop.classList.add('is-open'); }
    if (e.drawer) {
      e.drawer.hidden = false;
      e.drawer.classList.add('is-open');
      e.drawer.classList.add('se-drawer');
      // z-index comes from the shared scale (--z-sheet); geometry lives in session-editor.css
    }
    if (e.closeBtn) e.closeBtn.style.display = 'none'; // the header carries its own ✕
    if (e.backdrop) e.backdrop.onclick = requestClose;
    if (global.A11y && e.drawer) global.A11y.open(e.drawer, { trigger: prevFocus, onClose: requestClose, canClose: canEsc });
  }

  /** #2135 / #2349: unsaved edits => one centred dialog above the sheet; no edits => close at once. */
  function isDirty() {
    return !!(S && S.orig && (S.text !== S.orig.text || (S.name || '') !== S.orig.name || (S.day || '') !== S.orig.day));
  }
  var DLG = null; // { el, prev, done }
  /** Centred dialog over a dimmed scrim. The sheet behind is inert (no clicks, focus or scroll). Escape = the safe choice. */
  function dialog(opts, onYes) {
    if (DLG) return;
    var e = els(), host = document.body;
    var el = document.createElement('div');
    el.className = 'se-dlg-scrim';
    el.innerHTML = '<div class="se-dlg" role="alertdialog" aria-modal="true" aria-labelledby="se-dlg-t" aria-describedby="se-dlg-d">' +
      '<h3 id="se-dlg-t">' + esc(opts.title) + '</h3><p id="se-dlg-d">' + esc(opts.body || '') + '</p>' +
      (opts.input != null ? '<input class="se-in se-dlg-in" id="se-dlg-in" aria-label="' + esc(opts.title) + '" value="' + esc(opts.input) + '">' : '') +
      '<div class="se-dlg-act"><button type="button" class="rv-btn ' + (opts.danger === false ? 'rv-btn--secondary' : 'rv-btn--danger') + ' rv-btn--sm" data-dlg="yes">' + esc(opts.yes) + '</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-dlg="no">' + esc(opts.no) + '</button></div></div>';
    DLG = { el: el, prev: document.activeElement };
    host.appendChild(el);
    document.body.classList.add('se-dlg-open');
    if (e.drawer) { e.drawer.setAttribute('inert', ''); e.drawer.classList.add('se-dim'); }
    var yes = el.querySelector('[data-dlg="yes"]'), no = el.querySelector('[data-dlg="no"]'), inp = el.querySelector('#se-dlg-in');
    function shut(ok) {
      var d = DLG; if (!d) return;
      var val = inp ? inp.value.trim() : null;
      DLG = null;
      if (global.A11y) global.A11y.close(el);
      el.remove();
      document.body.classList.remove('se-dlg-open');
      if (e.drawer) { e.drawer.removeAttribute('inert'); e.drawer.classList.remove('se-dim'); }
      if (ok) { if (onYes) onYes(val); }
      else if (d.prev && d.prev.focus && document.contains(d.prev)) { try { d.prev.focus(); } catch (err) { /* ignore */ } }
    }
    yes.onclick = function () { shut(true); };
    no.onclick = function () { shut(false); };
    el.onclick = function (ev) { if (ev.target === el) shut(false); };
    el.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter' && inp && document.activeElement === inp) { ev.preventDefault(); shut(true); }
    });
    if (global.A11y) global.A11y.open(el, { trigger: DLG.prev, onClose: function () { shut(false); }, initialFocus: inp || no });
    else (inp || no).focus();
  }
  function requestClose() {
    if (DLG) return;
    if (!isDirty()) { close(); return; }
    var nm = (S && (S.name || (S.ctx && S.ctx.name))) || 'this session';
    dialog({ title: 'Discard your changes?', body: 'Your edits to ' + nm + ' are not saved yet.', yes: 'Discard', no: 'Keep editing' }, function () { close(); });
  }

  function close() {
    var e = els();
    if (e.drawer) { e.drawer.classList.remove('is-open'); e.drawer.hidden = true; }
    if (e.backdrop) { e.backdrop.classList.remove('is-open'); e.backdrop.hidden = true; }
    if (DLG) { if (global.A11y) global.A11y.close(DLG.el); DLG.el.remove(); DLG = null; }
    if (global.A11y && e.drawer) global.A11y.close(e.drawer);
    document.body.classList.remove('se-dlg-open');
    if (e.drawer) { e.drawer.removeAttribute('inert'); e.drawer.classList.remove('se-dim'); }
    var prev = prevFocus;
    S = null;
    prevFocus = null;
    if (prev && prev.focus) { try { prev.focus(); } catch (err) { /* ignore */ } }
  }

  /* The dialog owns the keyboard while it is open; an open menu closes first. */
  function canEsc() {
    var m = $('.se-menu');
    if (m && !m.hidden) { m.hidden = true; return false; }
    return !DLG;
  }

  function toast(msg) {
    if (global.RevampUI && global.RevampUI.showToast) global.RevampUI.showToast(msg);
  }

  function fetchJson(url, opts) {
    var o = Object.assign({ credentials: 'include' }, opts || {});
    if (o.body && typeof o.body !== 'string') {
      o.body = JSON.stringify(o.body);
      o.headers = Object.assign({ 'Content-Type': 'application/json' }, o.headers || {});
    }
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf : fetch;
    return f(url, o);
  }

  // ── date / chips ───────────────────────────────────────────────────────────
  function fmtDay(iso) {
    var p = String(iso || '').split('-');
    if (p.length !== 3) return iso || '';
    var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var wd = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
    return wd + ' ' + parseInt(p[2], 10) + ' ' + months[+p[1] - 1];
  }
  function weekDays(weekStart) {
    var out = [], p = String(weekStart || '').split('-');
    if (p.length !== 3) return out;
    var t = Date.UTC(+p[0], +p[1] - 1, +p[2]);
    for (var i = 0; i < 7; i++) {
      var iso = new Date(t + i * 86400000).toISOString().slice(0, 10);
      out.push({ iso: iso, label: fmtDay(iso) });
    }
    return out;
  }

  function estimateText(st) {
    if (!st.est) return '~— min · ~— TSS';
    return '~' + Math.round(st.est.minutes || 0) + ' min · ~' + Math.round(st.est.tss || 0) + ' TSS';
  }

  function fmtRange(ws) {
    var p = String(ws || '').split('-');
    if (p.length !== 3) return '';
    var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var a = Date.UTC(+p[0], +p[1] - 1, +p[2]), b = new Date(a + 6 * 86400000);
    var m = months[b.getUTCMonth()], ma = months[+p[1] - 1];
    return parseInt(p[2], 10) + (ma !== m ? ' ' + ma : '') + '-' + b.getUTCDate() + ' ' + m;
  }

  /** Estimate block: one row per section, total, method, week effect. Greyed when the JSON is invalid. */
  function estimateBlockHtml(st) {
    var est = st.est;
    if (!est || !est.sections) return '';
    var stale = !!(st.syntax || st.schema);
    var week = '';
    var t = st.ctx && st.ctx.tiles;
    if (t && t.week_planned != null) {
      var before = Math.round(t.week_planned);
      var base = t.week_planned - (st.ctx.session_id && t.session_tss != null ? t.session_tss : 0);
      var after = Math.round(base + (est.tss || 0));
      var lo = Math.min(before, after), hi = Math.max(before, after);
      var tgt = t.week_target != null ? Math.round(t.week_target) : null;
      var over = tgt != null && hi > tgt;
      week = '<div class="se-estweek' + (over ? ' is-over' : '') + '">Week ' + esc(fmtRange(st.ctx.week_start)) + ' · ' +
        (lo === hi ? lo : lo + ' to ' + hi) + ' TSS' + (tgt != null ? ' of ' + tgt + ' target' : '') + '</div>';
    }
    return week; // the total is shown once, in the preview; its method text is that line's tooltip (#2349)
  }

  function warnings(st) {
    var rules = (st.ctx && st.ctx.rules && st.ctx.rules.results) || [];
    return rules.filter(function (r) { return r.level === 'block' || r.level === 'warn'; });
  }

  // ── render ─────────────────────────────────────────────────────────────────
  function gutterHtml(text) {
    var n = text.split('\n').length, out = [];
    for (var i = 1; i <= n; i++) out.push(i);
    return out.join('\n');
  }

  function statusHtml(st) {
    if (st.syntax) return '<span class="se-bad">✕ Line ' + st.syntax.line + ' · ' + esc(st.syntax.message) + ' · Save is off until this is fixed</span>';
    if (st.schema) {
      var e0 = st.schema[0];
      return '<span class="se-bad">✕ Line ' + (e0.line || 1) + ' · ' + esc(e0.message) + ' · Save is off until this is fixed</span>';
    }
    return ''; // a valid session shows nothing (#2349)
  }

  /** #2343 a failed save stays until the next edit or save (refresh() no longer wipes it). */
  function saveErrorHtml(st) {
    return st.saveError ? '<div class="ds-alert ds-alert--red se-save-err" role="alert">' + esc(st.saveError) + '</div>' : '';
  }

  function daySelect(st) {
    var days = weekDays(st.ctx.week_start || st.ctx.planned_date);
    var cur = st.day;
    if (cur && !days.some(function (d) { return d.iso === cur; })) days.unshift({ iso: cur, label: fmtDay(cur) });
    var opts = '<option value="">Pick a day</option>' + days.map(function (d) {
      return '<option value="' + esc(d.iso) + '"' + (d.iso === cur ? ' selected' : '') + '>' + esc(d.label) + '</option>';
    }).join('');
    var w = warnings(st);
    var dot = w.length ? '<span class="se-dot" title="' + esc(w.map(function (r) { return r.message || r.rule_id; }).join(' · ')) + '"></span>' : '';
    return '<span class="se-chipsel">' + dot + '<span class="se-chiplbl" id="se-day-lbl">' + esc(cur ? fmtDay(cur) : 'Pick a day') + ' ▾</span>' +
      '<select id="v2-se-day" aria-label="Day">' + opts + '</select></span>';
  }

  function rpeSelect(st) {
    var cur = st.lastValid && st.lastValid.target_rpe != null ? st.lastValid.target_rpe : '';
    var opts = '<option value="">RPE</option>';
    for (var r = 1; r <= 10; r++) opts += '<option value="' + r + '"' + (Number(cur) === r ? ' selected' : '') + '>RPE ' + r + '</option>';
    return '<span class="se-chipsel"><span class="se-chiplbl" id="se-rpe-lbl">' + (cur !== '' ? 'RPE ' + esc(cur) : 'RPE') + ' ▾</span>' +
      '<select id="v2-se-rpe" aria-label="RPE">' + opts + '</select></span>';
  }

  /** #2333 The type pill: same size as day / RPE / estimate. The list comes from the backend owner. */
  function typeKeyOf(st) { return (st.preview && st.preview.type_key) || st.typeKey || ''; }
  function typeSelect(st) {
    var groups = st.types || [], cur = typeKeyOf(st);
    var lbl = (st.preview && st.preview.label) || '';
    groups.forEach(function (g) { g.types.forEach(function (t) { if (t.key === cur) lbl = t.label; }); });
    var opts = (cur ? '' : '<option value="" selected>Type</option>') + groups.map(function (g) {
      return '<optgroup label="' + esc(g.group) + '">' + g.types.map(function (t) {
        return '<option value="' + esc(t.key) + '"' + (t.key === cur ? ' selected' : '') + '>' + esc(g.group + ' · ' + t.label) + '</option>';
      }).join('') + '</optgroup>';
    }).join('');
    return '<span class="se-chipsel se-typepill"><span class="se-chiplbl" id="se-type-lbl">' + esc(lbl || 'Type') + ' ▾</span>' +
      '<select id="v2-se-type" aria-label="Session type">' + opts + '</select></span>';
  }
  function noticeHtml(st) {
    if (!st.notice) return '';
    return '<div class="se-notice" role="status"><span>' + esc(st.notice) + '</span>' +
      (st.undo ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-undo-type">Undo</button>' : '') + '</div>';
  }

  function runSelect(attr, si, opts, cur) {
    return '<select class="se-in" ' + attr + '="' + si + '">' + opts.map(function (o) {
      return '<option value="' + o[0] + '"' + (o[0] === cur ? ' selected' : '') + '>' + o[1] + '</option>';
    }).join('') + '</select>';
  }

  /** Run section form (#2322): only what the athlete decides; pace / power / km show read-only below. */
  function runFormHtml(st, sec, si) {
    var p = sec.params || {}, kind = runKind(sec), reps = kind === 'reps';
    var row = derivedRow(st, si) || {};
    // One chosen value is stored; the other is worked out by the backend and shown as AUTO (#2348).
    var PAIR = { minutes: 'distance_km', distance_km: 'minutes', work_s: 'work_m', work_m: 'work_s' };
    var AUTO_KEY = { minutes: 'minutes', distance_km: 'km', work_s: 'work_s', work_m: 'work_m' };
    function num(key, label) {
      var typed = p[key] != null && p[key] !== '', other = PAIR[key];
      if (!other) {
        return '<label class="se-f">' + label + '<input class="se-in" type="number" min="0" step="any" data-f-param="' + si + ':' + key + '" value="' + (typed ? esc(p[key]) : '') + '"></label>';
      }
      var auto = !typed && row[AUTO_KEY[key]] != null;
      var val = typed ? p[key] : (auto ? row[AUTO_KEY[key]] : '');
      var otherAuto = row[AUTO_KEY[other]];
      return '<label class="se-f' + (auto ? ' se-auto' : '') + '">' + label + (auto ? ' <span class="se-autotag">AUTO</span>' : '') +
        '<input class="se-in' + (auto ? ' se-in-auto' : '') + '" type="number" min="0" step="any" data-f-param="' + si + ':' + key + '"' +
        (typed && otherAuto != null ? ' data-handover="' + esc(otherAuto) + '"' : '') + ' value="' + esc(val) + '"></label>';
    }
    var kindSel = runSelect('data-f-kind', si, Object.keys(RUN_KIND_LABEL).map(function (k) { return [k, RUN_KIND_LABEL[k]]; }), kind);
    var facts = [row.pace_text, row.power_text, row.km != null ? row.km + ' km' : null].filter(Boolean);
    // no Name field: the name follows kind and zone; a name set earlier or in JSON is kept and shown
    var kept = sec.name && !isAutoRunName(sec.name) ? '<span class="se-nm" data-kept-name="' + si + '">' + esc(sec.name) + '</span>' : '';
    var fields = '<label class="se-f">Section' + kindSel + '</label>' +
      '<label class="se-f">Zone' + runSelect('data-f-zone', si, RUN_ZONES, sec.zone || 'easy') + '</label>' +
      (reps
        ? num('rounds', 'Reps') + num('work_s', 'Work (s)') + num('work_m', 'Work (m)') + num('rest_s', 'Recovery (s)') +
          '<label class="se-f">Recovery kind' + runSelect('data-f-recovery', si, RECOVERY_KINDS, sec.recovery_kind || 'jog') + '</label>'
        : num('minutes', 'Minutes') + num('distance_km', 'Km'));
    return '<div class="se-formsec se-runsec" data-fsi="' + si + '">' +
      '<div class="se-rowline">' + handleHtml(si, RUN_KIND_LABEL[kind]) + '<div class="se-formhead">' + fields + '</div>' + removeHtml(si, RUN_KIND_LABEL[kind]) + '</div>' +
      '<div class="se-derived" data-derived="' + si + '"><span class="se-chip">' + esc(runChip(st, sec, si)) + '</span>' + kept +
      (facts.length ? esc(facts.join(' · ')) : '<span class="se-note">Pace and power show once your thresholds are set.</span>') +
      (row.pace_note ? '<span class="se-note se-pacenote" data-pace-note="' + si + '">' + esc(row.pace_note) + '</span>' : '') + '</div></div>';
  }

  function handleHtml(si, label) {
    return '<button type="button" class="se-grip" data-drag="' + si + '" aria-label="Move ' + esc(label || 'section') + '. Press up or down arrow to reorder." title="Drag to reorder">⠿</button>';
  }
  function removeHtml(si, label) {
    return '<button type="button" class="rv-btn rv-btn--icon" data-f-rmsec="' + si + '" aria-label="Remove ' + esc(label || 'section') + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button>';
  }

  function formHtml(st) {
    var obj = st.lastValid ? ensureBlocks(st.lastValid) : null;
    if (!obj) return '<p class="se-note">Fix the JSON to use the form.</p>';
    return obj.sections.map(function (sec, si) {
      if (isRun(sec)) return runFormHtml(st, sec, si);
      var p = sec.params || {};
      function num(key, label, attr) {
        return '<label class="se-f">' + label + '<input class="se-in" type="number" min="0" ' + (attr || '') + ' data-f-param="' + si + ':' + key + '" value="' + (p[key] != null ? esc(p[key]) : '') + '"></label>';
      }
      var typeSel = '<select class="se-in" data-f-type="' + si + '">' + TYPES.map(function (t) { return '<option value="' + t + '"' + (t === sec.type ? ' selected' : '') + '>' + (BADGE[t][0]) + '</option>'; }).join('') + '</select>';
      var exs = (sec.exercises || []).map(function (x, xi) {
        var s0 = (x.sets || [])[0] || {};
        return '<div class="se-exrow"><input class="se-in" data-f-ex="' + si + ':' + xi + '" value="' + esc(x.name || '') + '" aria-label="Exercise name">' +
          '<label class="se-f se-f-n">Sets<input class="se-in" type="number" min="1" data-f-sets="' + si + ':' + xi + '" value="' + (x.sets || []).length + '"></label>' +
          (s0.time_s != null ? '' : '<label class="se-f se-f-n">Reps<input class="se-in" type="number" min="0" data-f-reps="' + si + ':' + xi + '" value="' + (s0.reps != null ? esc(s0.reps) : '') + '"></label>') +
          '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-f-rm="' + si + ':' + xi + '">Remove</button></div>';
      }).join('');
      var lbl = sec.name || (BADGE[sec.type] || BADGE.straight)[0];
      return '<div class="se-formsec" data-fsi="' + si + '"><div class="se-rowline">' + handleHtml(si, lbl) + '<div class="se-formhead">' +
        '<label class="se-f">Name<input class="se-in" data-f-name="' + si + '" value="' + esc(sec.name || '') + '"></label>' +
        '<label class="se-f">Type' + typeSel + '</label>' +
        num('rounds', 'Rounds', 'data-int-reps="' + si + '"') + num('minutes', 'Minutes') + num('work_s', 'Work s') + num('rest_s', 'Rest s') + '</div>' + removeHtml(si, lbl) + '</div>' +
        exs + (isRunSession(st) ? '' : '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-f-add="' + si + '">+ Exercise</button>') + '</div>';
    }).join('');
  }

  function moreMenu(st) {
    var phone = st.sessionId && st.mode === SESSION_EDITOR_MODE_PLANNED;
    return '<div class="se-menu" id="se-more-menu" role="menu" hidden>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="duplicate">Duplicate</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="template"' + (flatExercises().length ? '' : ' disabled aria-disabled="true"') + '>Save as template</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="phone"' + (phone ? '' : ' disabled aria-disabled="true" title="Save the session first"') + '>Preview as the phone runs it</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="schema">JSON schema</button>' +
      '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-more="format">Format</button>' +
      '<button type="button" class="rv-btn rv-btn--danger rv-btn--sm is-danger" role="menuitem" data-more="delete">Delete</button></div>';
  }

  function sectionMenuHtml(st) {
    var run = isRunSession(st);
    return snippetsFor(st).map(function (x) {
      return '<button type="button" class="rv-btn rv-btn--text rv-btn--sm" role="menuitem" data-snip="' + x.key + '">' + esc(x.label) + (run ? '<small>' + esc(x.hint) + '</small>' : '') + '</button>';
    }).join('');
  }

  function render() {
    var e = els();
    if (!e.body || !S) return;
    var st = S;
    if (st.picking) { renderPicking(st, e); return; }
    e.body.innerHTML =
      '<div class="se" data-mode="' + st.mode + '">' +
      '<header class="se-head"><input class="se-name" id="v2-se-name" aria-label="Session name" value="' + esc(st.name || '') + '" placeholder="Name this session">' +
      '<span class="se-head-r"><span class="se-pop"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-more" aria-haspopup="menu" aria-expanded="false">⋯ More</button>' + moreMenu(st) + '</span>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="v2-se-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span></header>' +
      '<div class="se-cols">' +
      '<span class="se-chips">' + daySelect(st) + typeSelect(st) + rpeSelect(st) + '<span class="se-est" id="se-est">' + esc(estimateText(st)) + '</span></span>' +
      '<div class="se-left"><div class="se-bar"><span class="se-seg" role="tablist">' +
      '<button type="button" role="tab" data-tab="json" class="' + (st.tab === 'json' ? 'on' : '') + '" aria-selected="' + (st.tab === 'json') + '">JSON</button>' +
      '<button type="button" role="tab" data-tab="form" class="' + (st.tab === 'form' ? 'on' : '') + '" aria-selected="' + (st.tab === 'form') + '">Form</button></span>' +
      '<span class="se-bar-r"><span class="se-pop"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-add-sec" aria-haspopup="menu">+ Section ▾</button>' +
      '<div class="se-menu" id="se-sec-menu" role="menu" hidden>' + sectionMenuHtml(st) + '</div></span>' +
      '<span class="se-pop"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-add-ex"' + (isRunSession(st) ? ' hidden' : '') + '>+ Exercise</button>' +
      '</span></span></div>' +
      '<div class="se-menu se-lib se-picker" id="se-picker" role="dialog" aria-label="Exercise picker" hidden><input class="se-in" id="se-pk-q" placeholder="Search exercises" aria-label="Search exercises" role="combobox" aria-expanded="true" aria-controls="se-pk-list" autocomplete="off"><div id="se-pk-list" role="listbox"></div></div>' +
      '<div class="se-json" id="se-json-wrap"' + (st.tab === 'json' ? '' : ' hidden') + '><div class="se-hl" id="se-hl" hidden></div><pre class="se-gutter" id="se-gutter" aria-hidden="true">' + gutterHtml(st.text) + '</pre>' +
      '<textarea id="v2-se-json" class="se-ta" spellcheck="false" aria-label="Session JSON">' + esc(st.text) + '</textarea></div>' +
      '<div class="se-form" id="se-form"' + (st.tab === 'form' ? '' : ' hidden') + '>' + (st.tab === 'form' ? formHtml(st) : '') + '</div>' +
      '<div class="se-live" id="se-live" role="status" aria-live="polite"></div></div>' +
      '<div class="se-right"><div id="se-notice">' + noticeHtml(st) + '</div><span class="sd-lbl">Preview · tap a row to edit it</span><div id="se-cards" class="se-cards">' + renderBlocks(st) + '</div>' +
      '<div class="se-estblock' + ((st.syntax || st.schema) ? ' is-stale' : '') + '" id="se-estblock">' + estimateBlockHtml(st) + '</div>' +
      '<div class="se-status" id="se-status" role="status">' + statusHtml(st) + saveErrorHtml(st) + '</div>' +
      '</div></div>' +
      '<footer class="se-foot"><span class="se-foot-r"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v2-se-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" id="v2-se-save"' + (canSave(st) ? '' : ' disabled') + '>Save</button></span></footer></div>';
    wire();
  }

  /** #2413 A new session has no kind: one question and the types in their groups. Save is off until one is picked. */
  function renderPicking(st, e) {
    var groups = st.types || [];
    var body = groups.length ? groups.map(function (g) {
      return '<div class="se-pick-grp"><span class="sd-lbl">' + esc(g.group) + '</span><span class="se-pick-row">' + g.types.map(function (t) {
        return '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-pick="' + esc(t.key) + '">' + esc(t.label) + '</button>';
      }).join('') + '</span></div>';
    }).join('') : '<p class="se-loading" role="status">Loading types</p>';
    e.body.innerHTML = '<div class="se" data-mode="' + st.mode + '" data-picking="1">' +
      '<header class="se-head"><h2 class="se-pick-q" id="se-pick-q">What do you want to plan?</h2><span class="se-head-r">' +
      '<span class="se-chips">' + daySelect(st) + typeSelect(st) + '</span>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="v2-se-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span></header>' +
      '<div class="se-pick" id="se-pick">' + body + '</div>' +
      '<footer class="se-foot"><span class="se-pick-hint" id="se-pick-hint">Pick a type first</span><span class="se-foot-r"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v2-se-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" id="v2-se-save" disabled>Save</button></span></footer></div>';
    $('#v2-se-close').onclick = requestClose;
    $('#v2-se-cancel').onclick = requestClose;
    var day = $('#v2-se-day');
    if (day) day.onchange = function () { st.day = day.value; var l = $('#se-day-lbl'); if (l) l.textContent = (day.value ? fmtDay(day.value) : 'Pick a day') + ' ▾'; };
    var tsel = $('#v2-se-type');
    if (tsel) tsel.onchange = function () { if (tsel.value) pickType(tsel.value); };
    var btns = e.body.querySelectorAll('[data-pick]');
    for (var i = 0; i < btns.length; i++) btns[i].onclick = function () { pickType(this.getAttribute('data-pick')); };
    if (btns.length) btns[0].focus();
  }
  function pickType(key) {
    var st = S;
    if (!st || !st.picking) return;
    fetchJson('/api/sessions/change-type', { method: 'POST', body: { session: { kind: null, sections: [] }, new_type: key, name: null } })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
      .then(function (res) {
        if (S !== st || !st.picking) return;
        if (!res.ok) { toast('Could not start that session. Try again.'); return; }
        var b = res.body, obj = ensureBlocks(clone(b.session_v2)), text = fmt(obj);
        st.picking = false; st.name = b.name || ''; st.typeKey = b.type_key; st.chosenType = key;
        st.text = text; st.lastValid = obj; st.syntax = null; st.schema = null;
        st.est = null; st.derived = null;
        st.orig = { text: '', name: '', day: st.day || '' }; // picking a type is already a change to keep or discard
        render();
        scheduleValidate(true);
        if (st.onlyType) { // the limit was for the first pick only: any type can follow
          st.onlyType = null;
          fetchJson('/api/sessions/types').then(function (r) { return r.ok ? r.json() : null; }).then(function (t) {
            if (!t || S !== st || st.picking) return;
            st.types = t.groups; var sel = $('#v2-se-type'); if (sel) { sel.parentNode.outerHTML = typeSelect(st); wireType(); }
          }).catch(function () { /* the pill keeps the short list */ });
        }
        if (b.focus_exercise) { var ax = $('#se-add-ex'); if (ax && !ax.hidden) ax.focus(); }
      }).catch(function () { toast('Could not start that session. Try again.'); });
  }

  /** Selector that finds the same Form control again after the form is redrawn. */
  function formKey(el) {
    for (var i = 0; i < el.attributes.length; i++) {
      var a = el.attributes[i];
      if (/^data-(f-|drag)/.test(a.name)) return '[' + a.name + '="' + a.value + '"]';
    }
    return null;
  }

  /** Redraw only what depends on the JSON (keeps the cursor in the textarea). */
  function refresh() {
    var st = S;
    if (!st) return;
    var cards = $('#se-cards'); if (cards) cards.innerHTML = renderBlocks(st);
    var nt = $('#se-notice'); if (nt) { nt.innerHTML = noticeHtml(st); var ub = $('#se-undo-type'); if (ub) ub.onclick = undoType; }
    var tl = $('#se-type-lbl');
    if (tl && st.types) {
      var tk = typeKeyOf(st), tsel = $('#v2-se-type');
      st.types.forEach(function (g) { g.types.forEach(function (t) { if (t.key === tk) { tl.textContent = t.label + ' ▾'; if (tsel) tsel.value = tk; } }); });
    }
    var stat = $('#se-status'); if (stat) stat.innerHTML = statusHtml(st) + saveErrorHtml(st);
    var save = $('#v2-se-save'); if (save) save.disabled = !!st.saving || !canSave(st);
    var sm = $('#se-sec-menu'); if (sm) { var key = isRunSession(st) ? 'run' : 'strength'; if (sm.getAttribute('data-for') !== key) { sm.innerHTML = sectionMenuHtml(st); sm.setAttribute('data-for', key); } }
    var ax = $('#se-add-ex'); if (ax) ax.hidden = isRunSession(st);
    var est = $('#se-est'); if (est) est.textContent = estimateText(st);
    var eb = $('#se-estblock');
    if (eb) { eb.innerHTML = estimateBlockHtml(st); eb.classList.toggle('is-stale', !!(st.syntax || st.schema)); }
    var g = $('#se-gutter'); if (g) g.textContent = gutterHtml(st.text);
    var rpe = $('#v2-se-rpe');
    if (rpe && st.lastValid) {
      rpe.value = st.lastValid.target_rpe != null ? String(st.lastValid.target_rpe) : '';
      var l = $('#se-rpe-lbl'); if (l) l.textContent = (rpe.value ? 'RPE ' + rpe.value : 'RPE') + ' ▾';
    }
    if (st.tab === 'form') {
      var f = $('#se-form');
      // never rebuild the form under a text field being typed in; the preview beside it already updated
      var ae = document.activeElement, typing = f && ae && f.contains(ae) && ae !== f && ae.tagName === 'INPUT';
      if (f && (st.rebuild || !typing)) {
        var keep = f.contains(ae) && ae.attributes ? formKey(ae) : null;
        f.innerHTML = formHtml(st);
        st.rebuild = false;
        if (keep) { var again = f.querySelector(keep); if (again) again.focus(); }
      }
    }
  }

  // ── validation (server is the source of truth for the schema) ───────────────
  var vTimer = null, vSeq = 0;
  function scheduleValidate(immediate) {
    clearTimeout(vTimer);
    var st = S;
    if (!st || st.syntax) return;
    var run = function () {
      var seq = ++vSeq, text = st.text;
      fetchJson('/api/sessions/validate', { method: 'POST', body: { text: text } })
        .then(function (r) { return r.json(); })
        .then(function (res) {
          if (!S || seq !== vSeq || S.text !== text) return;
          setSchemaErrors(S, res.ok ? null : res.errors);
          if (res.ok) { S.derived = res.derived || null; S.preview = res.preview || null; }
          S.est = res.ok ? { minutes: res.duration_minutes, tss: res.tss, sections: res.sections || [], method: res.method } : S.est;
          refresh();
          if (res.ok && !S.addedOnly) scheduleRules(S);
          S.addedOnly = false;
        })
        .catch(function () { /* offline: keep the last verdict; save re-validates server side */ });
    };
    if (immediate) run(); else vTimer = setTimeout(run, 250);
  }

  // ── rule evaluation: once on open (background), then 400 ms after valid changes ──
  var rTimer = null, rSeq = 0;
  function rulePayload(st, exercises) {
    var c = st.ctx || {};
    if (!c.planned_date) return null;
    var structure = { exercises: exercises };
    if (st.est && st.est.tss != null) structure.target_tss = st.est.tss;
    return { action: c.session_id ? 'edit' : 'create', session_id: c.session_id || null, planned_date: c.planned_date,
      session_type: c.session_type || 'strength', structure: structure, source: c.plan_source || 'support',
      estimated_tss: st.est && st.est.tss != null ? st.est.tss : null };
  }
  function runRules(st, exercises, added) {
    var body = rulePayload(st, exercises);
    if (!body) return;
    var seq = ++rSeq;
    fetchJson('/api/plan/rule-evaluate', { method: 'POST', body: body })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (res) {
        if (!res || S !== st || seq !== rSeq) return;
        var keep = added ? (((st.ctx.rules && st.ctx.rules.results) || [])) : [];
        st.ctx.rules = { level: res.level, results: added ? keep.concat(res.results || []) : (res.results || []) };
      }).catch(function () { /* hints are optional */ });
  }
  function scheduleRules(st) {
    clearTimeout(rTimer);
    if (!st || st.syntax || st.schema) return;
    rTimer = setTimeout(function () {
      if (S !== st || st.syntax || st.schema) return;
      runRules(st, flatExercises(), false);
    }, 400);
  }

  function setText(text, opts) {
    var st = S;
    if (!opts || !opts.keepError) st.saveError = null; // the next edit clears a failed save's message
    applyText(st, text);
    if (!st.syntax) st.schema = null; // a stale verdict must not block a text that parses; re-checked below
    st.hlIdx = null;
    refresh();
    if (!st.syntax) scheduleValidate(opts && opts.immediate);
  }

  function mutate(fn, opts) {
    var st = S;
    if (st && opts && opts.rebuild) st.rebuild = true;
    if (!st || st.syntax || !st.lastValid) { toast('Fix the JSON first'); return false; }
    var obj = ensureBlocks(clone(st.lastValid));
    var secsBefore = JSON.stringify(obj.sections);
    st.chosenType = null;
    fn(obj);
    // #2343 a stored target_tss wins over the sections; once they change the backend estimates from them
    if (obj.kind === 'run' && JSON.stringify(obj.sections) !== secsBefore) delete obj.target_tss;
    var ta = $('#v2-se-json');
    var text = fmt(obj);
    if (ta) ta.value = text;
    setText(text, { immediate: true });
    return true;
  }

  // ── cursor helpers ──────────────────────────────────────────────────────────
  function cursorLine() {
    var ta = $('#v2-se-json');
    if (!ta || S.tab !== 'json') return null;
    return ta.value.slice(0, ta.selectionStart || 0).split('\n').length;
  }
  function sectionAtCursor() {
    var line = cursorLine();
    var ranges = sectionLines(S.text);
    if (line == null) return S.tab === 'form' && S.selSi != null && S.selSi < ranges.length ? S.selSi : ranges.length - 1;
    var i = ranges.findIndex(function (r) { return line >= r.start && line <= r.end; });
    return i >= 0 ? i : sectionAtLine(ranges, line);
  }

  function jumpTo(si) {
    var st = S, ta = $('#v2-se-json');
    var ranges = sectionLines(st.text);
    var r = ranges[si];
    if (!r || !ta) return;
    st.selSi = si;
    if (st.tab === 'form') { // #2349 never changes the tab: scroll to the section in the Form and focus its first field
      var fs = $('#se-form [data-fsi="' + si + '"]');
      if (fs) {
        if (fs.scrollIntoView) fs.scrollIntoView({ block: 'nearest' });
        var f1 = fs.querySelector('select, input'); if (f1) f1.focus();
      }
      st.hlIdx = si;
      var cs = $('#se-cards'); if (cs) cs.innerHTML = renderBlocks(st);
      return;
    }
    var lines = ta.value.split('\n'), off = 0;
    for (var i = 0; i < r.start - 1; i++) off += lines[i].length + 1;
    var lh = parseFloat(global.getComputedStyle(ta).lineHeight) || 20;
    ta.scrollTop = Math.max(0, (r.start - 2) * lh);
    ta.focus();
    ta.setSelectionRange(off, off);
    var hl = $('#se-hl');
    if (hl) {
      hl.style.top = ((r.start - 1) * lh + 12 - ta.scrollTop) + 'px';
      hl.style.height = ((r.end - r.start + 1) * lh) + 'px';
      hl.hidden = false;
    }
    st.hlIdx = si;
    var cards = $('#se-cards'); if (cards) cards.innerHTML = renderBlocks(st);
  }

  var TAB_KEY = 'perf-coach:editor-tab:';
  var meId = null;
  function savedTab() {
    try { return meId ? global.localStorage.getItem(TAB_KEY + meId) : null; } catch (err) { return null; }
  }
  function rememberTab(tab) {
    try { if (meId) global.localStorage.setItem(TAB_KEY + meId, tab); } catch (err) { /* private mode */ }
  }
  function switchTab(tab, remember) {
    S.tab = tab;
    if (remember) S.tabTouched = true;
    if (remember) rememberTab(tab);
    var json = $('#se-json-wrap'), form = $('#se-form');
    if (json) json.hidden = tab !== 'json';
    if (form) { form.hidden = tab !== 'form'; if (tab === 'form') form.innerHTML = formHtml(S); }
    var tabs = els().body.querySelectorAll('[data-tab]');
    Array.prototype.forEach.call(tabs, function (b) {
      var on = b.getAttribute('data-tab') === tab;
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', String(on));
    });
  }

  // ── actions ─────────────────────────────────────────────────────────────────
  function flatExercises() {
    var out = [];
    ((S.lastValid && S.lastValid.sections) || []).forEach(function (sec) {
      (sec.exercises || []).forEach(function (ex) {
        var sets = ex.sets || [], s0 = sets[0] || {};
        out.push({ name: ex.name, sets: sets.length || 1, reps: s0.reps != null ? String(s0.reps) : null, weight_kg: s0.kg != null ? s0.kg : null });
      });
    });
    return out;
  }

  // ── exercise picker (shared by JSON tab, Form tab and name autocomplete) ─────
  var SUGGEST_GROUPS = {
    warmup: ['warmup'],
    straight: ['heavy_compound', 'standalone', 'accessories'],
    superset: ['superset', 'accessories'],
    interval: ['plyo', 'emom', 'bodyweight', 'isometric'],
    emom: ['plyo', 'emom', 'bodyweight', 'isometric'],
    circuit: ['plyo', 'emom', 'bodyweight', 'isometric'],
    cooldown: ['cooldown', 'stretch'],
  };
  var P = null; // { si, q, items, idx, auto, input }

  function sessionFocus() {
    var c = (S && S.ctx) || {};
    var re = /\b(lower|upper|full|core)\b/, m = null;
    [c.focus, c.pattern_focus, S && S.name, c.name].some(function (v) { m = String(v || '').toLowerCase().match(re); return !!m; });
    return m ? m[1] : '';
  }

  function sectionOf(si) {
    var secs = (S && S.lastValid && S.lastValid.sections) || [];
    return secs[si] || null;
  }

  function defaultsText(x) {
    var sets = x.default_sets || 3, reps = x.default_reps != null ? String(x.default_reps) : '8';
    var load = x.default_load ? String(x.default_load) : '';
    var tm = reps.match(/^(\d+)\s*s(ec)?$/i);
    var t = tm ? sets + ' × ' + tm[1] + ' s' : sets + ' × ' + reps;
    if (load && /\d/.test(load)) t += ' @ ' + load.replace(/\s*kg$/i, '') + ' kg';
    return t;
  }

  function pickerItems(si, q) {
    q = (q || '').trim().toLowerCase();
    var lib = (S && S.ctx && S.ctx.library) || [];
    var sec = sectionOf(si), type = sec ? sec.type : 'straight';
    var want = SUGGEST_GROUPS[type] || [];
    var have = {};
    ((sec && sec.exercises) || []).forEach(function (e) { have[String(e.name || '').toLowerCase()] = 1; });
    var focus = sessionFocus();
    var match = function (x) { return !q || String(x.name || '').toLowerCase().indexOf(q) >= 0; };
    var sugg = lib.filter(function (x) {
      return match(x) && !have[String(x.name || '').toLowerCase()] && (x.groups || []).some(function (g) { return want.indexOf(g) >= 0; });
    });
    var fr = function (x) { return focus && (x.focus_tags || []).indexOf(focus) >= 0 ? 0 : 1; };
    sugg.sort(function (a, b) { return fr(a) - fr(b) || String(a.name).localeCompare(String(b.name)); });
    var inS = {}; sugg.forEach(function (x) { inS[x.name] = 1; });
    var rest = lib.filter(function (x) { return match(x) && !inS[x.name]; });
    return { sugg: sugg, rest: rest, type: type, name: sec ? (sec.name || '') : '' };
  }

  function pickerItemHtml(x, i, raceWeek) {
    var note = raceWeek && x.race_week_safe === false ? '<span class="se-pk-note">race week</span>' : '';
    return '<button type="button" role="option" class="se-pk-item" id="se-pk-' + i + '" data-pk="' + i + '" aria-selected="false">' +
      '<span class="se-pk-n">' + esc(x.name) + note + '</span><span class="se-pk-d">' + esc(defaultsText(x)) + '</span></button>';
  }

  function pickerRender() {
    var list = $('#se-pk-list'); if (!list || !P) return;
    var g = pickerItems(P.si, P.q), rw = !!(S.ctx && S.ctx.race_week);
    var html = '', items = [];
    var add = function (arr, title) {
      if (!arr.length) return;
      html += '<div class="se-pk-h" role="presentation">' + esc(title) + '</div>';
      arr.forEach(function (x) { html += pickerItemHtml(x, items.length, rw); items.push(x); });
    };
    add(g.sugg, 'Suggested for ' + (g.name || BADGE[g.type] && BADGE[g.type][0].toLowerCase() || 'this section'));
    add(g.rest, 'All exercises');
    var q = (P.q || '').trim();
    if (q && !items.concat([]).some(function (x) { return String(x.name).toLowerCase() === q.toLowerCase(); })) {
      html += '<button type="button" role="option" class="se-pk-item se-pk-add" id="se-pk-' + items.length + '" data-pk="' + items.length + '" aria-selected="false"><span class="se-pk-n">Add “' + esc(q) + '”</span></button>';
      items.push({ name: q, custom: true });
    }
    P.items = items;
    if (P.idx >= items.length) P.idx = items.length - 1;
    if (P.idx < 0) P.idx = 0;
    list.innerHTML = html || '<p class="se-note">Type an exercise name.</p>';
    pickerMark();
  }

  function pickerMark() {
    var list = $('#se-pk-list'); if (!list) return;
    Array.prototype.forEach.call(list.querySelectorAll('[data-pk]'), function (b) {
      var on = +b.getAttribute('data-pk') === P.idx;
      b.classList.toggle('is-on', on); b.setAttribute('aria-selected', String(on));
      if (on && b.scrollIntoView) b.scrollIntoView({ block: 'nearest' });
    });
    var q = $('#se-pk-q'); if (q && P.items && P.items.length) q.setAttribute('aria-activedescendant', 'se-pk-' + P.idx);
  }

  function pickerClose() {
    var pk = $('#se-picker'); if (pk) pk.hidden = true;
    P = null;
  }

  function pickerOpen(si, anchor, opts) {
    var pk = $('#se-picker'); if (!pk) return;
    opts = opts || {};
    closeMenus(pk);
    P = { si: si, q: opts.q || '', items: [], idx: 0, auto: !!opts.auto, input: opts.input || null };
    var qi = $('#se-pk-q');
    qi.hidden = P.auto; qi.value = P.q;
    var host = pk.offsetParent && pk.offsetParent.getBoundingClientRect ? pk.offsetParent : els().body;
    var hr = host.getBoundingClientRect(), ar = anchor.getBoundingClientRect();
    pk.style.left = Math.max(8, Math.min(ar.left - hr.left, hr.width - 308)) + 'px';
    pk.style.top = (ar.bottom - hr.top + 4) + 'px';
    pk.hidden = false;
    pickerRender();
    if (!P.auto) qi.focus();
  }

  function pickerChoose(i) {
    if (!P || !P.items[i]) return;
    var x = P.items[i], si = P.si, input = P.input, auto = P.auto;
    pickerClose();
    if (auto && input) {
      var p = (input.getAttribute('data-f-ex') || '').split(':');
      mutate(function (o) { o.sections[+p[0]].exercises[+p[1]].name = x.name; });
      return;
    }
    insertExercise(x, si);
  }

  function pickerKey(ev) {
    if (!P) return;
    var n = (P.items || []).length;
    if (ev.key === 'ArrowDown') { ev.preventDefault(); if (n) { P.idx = (P.idx + 1) % n; pickerMark(); } }
    else if (ev.key === 'ArrowUp') { ev.preventDefault(); if (n) { P.idx = (P.idx - 1 + n) % n; pickerMark(); } }
    else if (ev.key === 'Enter') { if (n) { ev.preventDefault(); pickerChoose(P.idx); } }
    else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); var a = P.input; pickerClose(); if (a) a.focus(); }
  }

  /** Pool defaults → set objects (reps / time_s / kg). */
  function setsFromDefaults(x) {
    var n = Math.max(1, parseInt(x.default_sets, 10) || 3);
    var reps = x.default_reps != null ? String(x.default_reps) : '8';
    var set = {}, tm = reps.match(/^(\d+)\s*s(ec)?$/i);
    if (tm) set.time_s = +tm[1]; else set.reps = parseInt(reps, 10) || 8;
    var lm = String(x.default_load || '').match(/(\d+(?:\.\d+)?)\s*kg/i);
    if (lm) set.kg = +lm[1];
    var out = [];
    for (var i = 0; i < n; i++) out.push(clone(set));
    return out;
  }

  function insertExercise(x, si) {
    if (typeof x === 'string') x = { name: x, custom: true };
    if (si == null) si = sectionAtCursor();
    var ex = { name: x.name, sets: x.custom ? [{ reps: 8 }, { reps: 8 }, { reps: 8 }] : setsFromDefaults(x) };
    // only the picked exercise is evaluated (no full re-run of the session)
    if (S && S.ctx) { S.addedOnly = true; clearTimeout(rTimer); runRules(S, [{ name: x.name, sets: ex.sets.length, reps: String(ex.sets[0].reps || ex.sets[0].time_s || 8) }], true); }
    mutate(function (obj) {
      if (si < 0 || si >= obj.sections.length) si = obj.sections.length - 1;
      obj.sections[si].exercises.push(ex);
    }, { rebuild: true });
  }

  function insertSnippet(key) {
    var snip = snippetsFor(S).filter(function (x) { return x.key === key; })[0];
    if (!snip) return;
    var at = sectionAtCursor();
    var newIdx = -1;
    var ok = mutate(function (obj) {
      var sec = clone(snip.sec);
      if (isRunSession(S)) {
        if (!sec.name) sec.name = autoRunName(sec.kind, sec.zone);
        newIdx = snippetIndex(obj.sections, key, at);
      } else {
        newIdx = at < 0 ? obj.sections.length : at + 1;
      }
      obj.sections.splice(newIdx, 0, sec);
    }, { rebuild: true });
    if (ok && newIdx >= 0) { announce('Added ' + snip.label + ', section ' + (newIdx + 1)); jumpTo(newIdx); } // the tab stays as it is (#2349)
  }

  function announce(msg) { var l = $('#se-live'); if (l) l.textContent = msg; }

  /** Move section ``from`` to ``to``; the JSON, preview and Form follow. */
  function moveTo(from, to, focusHandle) {
    var n = ((S.lastValid && S.lastValid.sections) || []).length;
    if (to < 0 || to >= n || from === to) return;
    var label = '';
    if (!mutate(function (o) { label = sectionLabel(o.sections[from]); moveSection(o.sections, from, to); }, { rebuild: true })) return;
    S.selSi = to;
    announce(label + ' moved to position ' + (to + 1) + ' of ' + n);
    if (focusHandle) { var h = $('#se-form [data-drag="' + to + '"]'); if (h) h.focus(); }
  }
  function sectionLabel(sec) {
    if (!sec) return 'Section';
    if (isRun(sec)) return RUN_KIND_LABEL[runKind(sec)];
    return sec.name || (BADGE[sec.type] || BADGE.straight)[0];
  }

  /** Remove acts at once; Undo in the notice brings it back. */
  function removeSection(si) {
    var st = S, before = { text: st.text, name: st.name || '' }, label = '';
    if (!mutate(function (o) { label = sectionLabel(o.sections[si]); o.sections.splice(si, 1); }, { rebuild: true })) return;
    st.undo = before; st.notice = 'Removed ' + label + '.';
    var nt = $('#se-notice'); if (nt) { nt.innerHTML = noticeHtml(st); var ub = $('#se-undo-type'); if (ub) ub.onclick = undoType; }
    announce(st.notice);
  }

  // pointer drag (mouse, pen and touch) on the grip with a drop line
  function startDrag(ev, grip) {
    var form = $('#se-form'), from = +grip.getAttribute('data-drag');
    var secs = [].slice.call(form.querySelectorAll('.se-formsec'));
    var line = document.createElement('div'); line.className = 'se-dropline'; line.hidden = true;
    form.appendChild(line);
    var to = from, fr = form.getBoundingClientRect();
    // final index of the dragged section = how many of the others have their middle above the pointer
    function target(y) {
      var n = 0;
      for (var i = 0; i < secs.length; i++) {
        if (i === from) continue;
        var r = secs[i].getBoundingClientRect();
        if (r.top + r.height / 2 < y) n++;
      }
      return n;
    }
    function place(t) {
      // the line sits at the edge the section will land against
      var others = secs.filter(function (x, i) { return i !== from; });
      var r = t >= others.length ? others[others.length - 1].getBoundingClientRect() : others[t].getBoundingClientRect();
      var y = (t >= others.length ? r.bottom : r.top) - fr.top + form.scrollTop - 3;
      line.style.top = y + 'px'; line.hidden = false;
    }
    secs[from].classList.add('is-drag');
    try { grip.setPointerCapture(ev.pointerId); } catch (err) { /* not capturable */ }
    function move(e) { to = target(e.clientY); place(to); }
    function end() {
      grip.removeEventListener('pointermove', move); grip.removeEventListener('pointerup', end); grip.removeEventListener('pointercancel', cancel);
      line.remove(); secs[from].classList.remove('is-drag');
      if (to !== from) moveTo(from, to, false);
    }
    function cancel() { to = from; end(); }
    grip.addEventListener('pointermove', move); grip.addEventListener('pointerup', end); grip.addEventListener('pointercancel', cancel);
    place(from);
  }

  function doFormat() {
    if (S.syntax || !S.lastValid) { toast('Fix the JSON first'); return; }
    var text = fmt(S.lastValid);
    var ta = $('#v2-se-json'); if (ta) ta.value = text;
    setText(text, { immediate: true });
  }

  function schemaPanel() {
    var panel = document.createElement('div');
    panel.className = 'se-schema';
    panel.innerHTML = '<div class="se-schema-card" role="dialog" aria-label="JSON schema"><div class="se-schema-h"><b>JSON schema</b><button type="button" class="rv-btn rv-btn--icon" data-x><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><pre>' + esc(
      '{\n  "sections": [\n    {\n      "type": "warmup | straight | superset | interval | emom | circuit | cooldown",\n' +
      '      "name": "text",\n      "params": { "minutes": n, "rounds": n, "rest_s": n, "work_s": n },\n' +
      '      "exercises": [ { "name": "text", "sets": [ { "reps": n, "kg": n, "time_s": n, "side": "each" } ] } ]\n    }\n  ],\n' +
      '  "target_rpe": 0-10,\n  "notes": "text"\n}\n\nA set needs reps or time_s. Done fields (done_reps, done_kg, done_time_s) are written by the log.') + '</pre></div>';
    panel.onclick = function (ev) { if (ev.target === panel || ev.target.hasAttribute('data-x')) panel.remove(); };
    els().body.appendChild(panel);
  }

  function more(action) {
    var st = S;
    if (action === 'format') return doFormat();
    if (action === 'schema') return schemaPanel();
    if (action === 'template') {
      if (!flatExercises().length) { toast('Add an exercise first'); return; }
      if (!canSave(st)) { toast('Fix the JSON first'); return; }
      var nm0 = (($('#v2-se-name') || {}).value || st.name || '').trim() || 'My template';
      dialog({ title: 'Save as template', body: 'Name the template.', input: nm0, yes: 'Save', no: 'Cancel', danger: false }, function (nm) {
        if (!nm) { toast('Name the template first'); return; }
        return fetchJson('/api/workout-templates', { method: 'POST', body: { name: nm, exercises: flatExercises(), session_type: 'strength' } })
          .then(function (r) { toast(r.ok ? 'Saved as template' : 'Could not save template'); });
      });
      return;
    }
    if (action === 'phone') {
      if (st.sessionId && st.mode === SESSION_EDITOR_MODE_PLANNED) global.open('/m/gym/' + encodeURIComponent(st.sessionId), '_blank', 'noopener');
      return;
    }
    if (action === 'duplicate') {
      if (!st.sessionId) { toast('Save the session first'); return; }
      var req = st.mode === SESSION_EDITOR_MODE_PLANNED
        ? fetchJson('/api/planned-sessions/' + encodeURIComponent(st.sessionId) + '/duplicate', { method: 'POST', body: { planned_date: st.day || st.ctx.planned_date } })
        : fetchJson('/api/workouts/' + encodeURIComponent(st.sessionId) + '/duplicate', { method: 'POST', body: { workout_date: st.day } });
      return req.then(function (r) { if (!r.ok) throw new Error(); toast('Duplicated'); if (st.onSaved) st.onSaved(); })
        .catch(function () { toast('Could not duplicate'); });
    }
    if (action === 'delete') {
      if (!st.sessionId) { close(); return; }
      var url = (st.mode === SESSION_EDITOR_MODE_PLANNED ? '/api/planned-sessions/' : '/api/workouts/') + encodeURIComponent(st.sessionId);
      var doDel = function () {
        return fetchJson(url, { method: 'DELETE' }).then(function (r) {
          if (!r.ok) throw new Error();
          var cb = st.onSaved; close(); if (cb) cb();
        }).catch(function () { toast('Could not delete'); });
      };
      dialog({ title: 'Delete this session?', body: 'This cannot be undone.', yes: 'Delete', no: 'Keep' }, doDel);
      return;
    }
  }

  // ── type change (#2333): the backend owner returns the whole changed session; nothing saved until Save ──
  function applyTypeResult(st, session, name) {
    st.name = name || st.name;
    var nm = $('#v2-se-name'); if (nm) nm.value = st.name || '';
    var ta = $('#v2-se-json'), text = fmt(ensureBlocks(clone(session)));
    if (ta) ta.value = text;
    setText(text, { immediate: true });
  }
  function changeType(key) {
    var st = S;
    if (!st || st.syntax || !st.lastValid || !key) { toast('Fix the JSON first'); refresh(); return; }
    var before = { text: st.text, name: st.name || '' };
    fetchJson('/api/sessions/change-type', { method: 'POST', body: { session: st.lastValid, new_type: key, name: st.name || null, done: st.mode !== SESSION_EDITOR_MODE_PLANNED } })
      .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
      .then(function (res) {
        if (S !== st) return;
        if (!res.ok) { toast((res.body && res.body.detail && res.body.detail.error) || 'Could not change the type'); refresh(); return; }
        var b = res.body;
        function apply() {
          if (S !== st) return;
          st.undo = before; st.notice = b.notice || ('Changed to ' + (b.label || 'a new type') + '.'); st.typeKey = b.type_key;
          applyTypeResult(st, b.session_v2, b.name);
          st.chosenType = key; // sent as session_subtype on Save; any later edit of the content clears it
        }
        if (b.confirm) { // #2413 another kind with content: ask first; Keep leaves everything as it was
          dialog({ title: b.confirm.title, body: b.confirm.body, yes: b.confirm.yes, no: b.confirm.no }, apply);
          refresh();
          return;
        }
        apply();
      }).catch(function () { toast('Could not change the type'); });
  }
  /** #2343 A zone change can move the session to another type: the backend owner re-types it before saving. */
  function reclassifyAfterEdit(before) {
    var st = S;
    if (!st || st.syntax || !st.lastValid || st.lastValid.kind !== 'run') return;
    var undo = { text: fmt(ensureBlocks(clone(before))), name: st.name || '' };
    fetchJson('/api/sessions/reclassify', { method: 'POST', body: { session: st.lastValid, before: before, name: st.name || null } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (b) {
        if (S !== st || !b || !b.changed) return;
        st.undo = undo; st.notice = b.notice; st.typeKey = b.type_key;
        applyTypeResult(st, b.session_v2, b.name);
      }).catch(function () { /* the save classifies again */ });
  }
  function undoType() {
    var st = S;
    if (!st || !st.undo) return;
    var u = st.undo;
    st.undo = null; st.notice = null; st.typeKey = null; st.chosenType = null;
    st.name = u.name;
    var nm = $('#v2-se-name'); if (nm) nm.value = u.name;
    var ta = $('#v2-se-json'); if (ta) ta.value = u.text;
    setText(u.text, { immediate: true });
  }

  function save() {
    var st = S;
    if (!st || !canSave(st) || st.saving) return;
    st.saveError = null;
    doFormat(); // Format also runs on save
    var obj = ensureBlocks(clone(st.lastValid));
    var name = (($('#v2-se-name') || {}).value || '').trim() || st.name || 'Strength session';
    var day = st.day;
    if (!day) {
      st.saveError = 'Pick a day before saving.'; refresh();
      return;
    }
    var planned = st.mode === SESSION_EDITOR_MODE_PLANNED;
    var url, method, payload;
    if (planned) {
      payload = { planned_date: day, session_type: obj.kind || st.ctx.session_type || undefined, name: name, notes: obj.notes || st.ctx.notes || null, session_v2: obj };
      if (st.chosenType) payload.session_subtype = st.chosenType; // #2343 the type chosen in the editor pill
      if (st.sessionId) { url = '/api/planned-sessions/' + encodeURIComponent(st.sessionId); method = 'PATCH'; }
      else { url = '/api/planned-sessions'; method = 'POST'; payload.plan_source = st.ctx.plan_source === 'coach' ? 'coach' : 'user'; }
    } else {
      url = '/api/workouts/' + encodeURIComponent(st.sessionId); method = 'PATCH';
      payload = { name: name, workout_date: day, session_v2: obj };
    }
    var btn = $('#v2-se-save');
    st.saving = true;
    if (btn) { btn.disabled = true; btn.setAttribute('data-label', btn.textContent); btn.textContent = 'Saving…'; }
    fetchJson(url, { method: method, body: payload }).then(function (r) {
      if (r.ok) return r.json();
      return r.json().catch(function () { return {}; }).then(function (b) {
        var d = b && b.detail;
        if (d && d.errors) { setSchemaErrors(S, d.errors); refresh(); throw new Error('Not saved: the session has errors'); }
        if (r.status >= 500) throw new Error('Could not save. Something went wrong on our side. Try again in a moment.');
        var why = typeof d === 'string' ? d : (d && d.error) || '';
        throw new Error('Could not save' + (why ? ': ' + why : ' (' + r.status + ')') + '.');
      });
    }).then(function () {
      var cb = st.onSaved; close(); if (cb) cb();
      try { global.dispatchEvent(new CustomEvent('plan:changed')); } catch (err) { /* ignore */ }
    }).catch(function (err) {
      st.saving = false;
      if (btn) { btn.textContent = btn.getAttribute('data-label') || 'Save'; btn.disabled = !canSave(S); }
      if (S === st) { st.saveError = (err && err.message) || 'Could not save'; refresh(); }
    });
  }

  // ── event wiring ────────────────────────────────────────────────────────────
  function closeMenus(except) {
    var ms = els().body.querySelectorAll('.se-menu');
    Array.prototype.forEach.call(ms, function (m) { if (m !== except) m.hidden = true; });
  }

  /** Tapping a preview row never changes the tab: in Form it focuses the row's fields, in JSON it jumps to the lines. */
  function focusRow(si, ei) {
    var st = S;
    st.hlRow = { si: si, ei: ei };
    if (st.tab !== 'form') { jumpTo(si); return; }
    var inp = $('#se-form [data-f-ex="' + si + ':' + ei + '"]');
    if (inp) { st.selSi = si; if (inp.scrollIntoView) inp.scrollIntoView({ block: 'nearest' }); inp.focus(); var cards = $('#se-cards'); if (cards) cards.innerHTML = renderBlocks(st); }
    else jumpTo(si);
  }

  function wireType() {
    var tsel = $('#v2-se-type');
    if (tsel) tsel.onchange = function () { changeType(tsel.value); };
  }

  function wire() {
    var e = els(), st = S;
    var ta = $('#v2-se-json');
    $('#v2-se-close').onclick = requestClose;
    $('#v2-se-cancel').onclick = requestClose;
    $('#v2-se-save').onclick = save;
    ta.oninput = function () { st.chosenType = null; setText(ta.value); };
    ta.onscroll = function () {
      var g = $('#se-gutter'); if (g) g.style.transform = 'translateY(' + (-ta.scrollTop) + 'px)';
      var hl = $('#se-hl'); if (hl) hl.hidden = true;
    };
    var name = $('#v2-se-name');
    name.oninput = function () { st.name = name.value; };
    var day = $('#v2-se-day');
    day.onchange = function () { st.day = day.value; var l = $('#se-day-lbl'); if (l) l.textContent = (day.value ? fmtDay(day.value) : 'Pick a day') + ' ▾'; };
    wireType();
    var ub = $('#se-undo-type'); if (ub) ub.onclick = undoType;
    var rpe = $('#v2-se-rpe');
    rpe.onchange = function () {
      mutate(function (obj) { if (rpe.value) obj.target_rpe = Number(rpe.value); else delete obj.target_rpe; });
    };
    Array.prototype.forEach.call(e.body.querySelectorAll('[data-tab]'), function (b) {
      b.onclick = function () { switchTab(b.getAttribute('data-tab'), true); };
    });
    $('#se-add-sec').onclick = function () { var m = $('#se-sec-menu'); closeMenus(m); m.hidden = !m.hidden; if (!m.hidden && m.firstChild) m.firstChild.focus(); };
    $('#se-sec-menu').onclick = function (ev) {
      var b = ev.target.closest('[data-snip]'); if (!b) return;
      $('#se-sec-menu').hidden = true; insertSnippet(b.getAttribute('data-snip'));
    };
    $('#se-add-ex').onclick = function () {
      var m = $('#se-picker');
      if (!m.hidden) { pickerClose(); return; }
      pickerOpen(sectionAtCursor(), this);
    };
    $('#se-pk-q').oninput = function () { if (P) { P.q = this.value; P.idx = 0; pickerRender(); } };
    $('#se-pk-q').onkeydown = pickerKey;
    $('#se-pk-list').onmousedown = function (ev) { ev.preventDefault(); };
    $('#se-pk-list').onclick = function (ev) {
      var b = ev.target.closest('[data-pk]'); if (b) pickerChoose(+b.getAttribute('data-pk'));
    };
    $('#se-more').onclick = function () { var m = $('#se-more-menu'); closeMenus(m); m.hidden = !m.hidden; this.setAttribute('aria-expanded', String(!m.hidden)); };
    $('#se-more-menu').onclick = function (ev) {
      var b = ev.target.closest('[data-more]'); if (!b || b.disabled) return;
      this.hidden = true; more(b.getAttribute('data-more'));
    };
    var cards = $('#se-cards');
    cards.onclick = function (ev) {
      var c = ev.target.closest('.se-card'); if (!c) return;
      var si = parseInt(c.getAttribute('data-si'), 10), row = ev.target.closest('[data-ei]');
      if (row) { focusRow(si, parseInt(row.getAttribute('data-ei'), 10)); return; }
      jumpTo(si);
    };
    cards.onkeydown = function (ev) {
      if (ev.key !== 'Enter' && ev.key !== ' ') return;
      var c = ev.target.closest('.se-card'); if (c) { ev.preventDefault(); jumpTo(parseInt(c.getAttribute('data-si'), 10)); }
    };
    wireForm();
  }

  /** One Form field change as an edit of the parsed JSON. Pure: tests drive every Form field through it. */
  function formEdit(t) {
    var v, a = function (n) { return t.getAttribute(n); };
    if ((v = a('data-f-name')) != null) return function (o) { o.sections[+v].name = t.value; };
    if ((v = a('data-f-type')) != null) return function (o) { o.sections[+v].type = t.value; };
    if ((v = a('data-f-kind')) != null) return function (o) {
      var sec = o.sections[+v], auto = isAutoRunName(sec.name);
      sec.kind = t.value; sec.type = RUN_KIND_TYPE[t.value];
      if (t.value === 'reps' && !sec.recovery_kind) sec.recovery_kind = 'jog';
      if (auto) sec.name = autoRunName(sec.kind, sec.zone);
    };
    if ((v = a('data-f-zone')) != null) return function (o) {
      var sec = o.sections[+v], auto = isAutoRunName(sec.name);
      sec.zone = t.value;
      if (auto) sec.name = autoRunName(runKind(sec), sec.zone);
    };
    if ((v = a('data-f-recovery')) != null) return function (o) { o.sections[+v].recovery_kind = t.value; };
    if ((v = a('data-f-param')) != null) {
      var p = v.split(':');
      return function (o) {
        var params = o.sections[+p[0]].params = o.sections[+p[0]].params || {};
        // one owner per number: minutes or km, work in seconds or metres (the other is not stored).
        // Clearing the chosen one hands over to the other: the backend's worked-out value becomes the stored one.
        var pair = { minutes: 'distance_km', distance_km: 'minutes', work_s: 'work_m', work_m: 'work_s' }[p[1]];
        var hand = t.getAttribute('data-handover');
        if (t.value === '') {
          delete params[p[1]];
          if (pair && hand != null && hand !== '') params[pair] = Number(hand);
        } else {
          params[p[1]] = Number(t.value);
          if (pair) delete params[pair];
        }
      };
    }
    return null;
  }

  function wireForm() {
    var form = $('#se-form');
    if (!form) return;
    form.onchange = function (ev) {
      var t = ev.target, v, q;
      if ((v = t.getAttribute('data-f-ex')) != null) { q = v.split(':'); return mutate(function (o) { o.sections[+q[0]].exercises[+q[1]].name = t.value; }); }
      if ((v = t.getAttribute('data-f-sets')) != null) {
        q = v.split(':');
        return mutate(function (o) {
          var ex = o.sections[+q[0]].exercises[+q[1]], n = Math.max(1, Math.floor(Number(t.value) || 1)), sets = ex.sets || [{}];
          while (sets.length < n) sets.push(clone(sets[sets.length - 1] || {}));
          sets.length = n;
          ex.sets = sets;
        });
      }
      if ((v = t.getAttribute('data-f-reps')) != null) {
        q = v.split(':');
        return mutate(function (o) {
          (o.sections[+q[0]].exercises[+q[1]].sets || []).forEach(function (set) { if (t.value === '') delete set.reps; else set.reps = Number(t.value); });
        });
      }
      var edit = formEdit(t);
      if (edit) {
        var before = S && S.lastValid ? clone(S.lastValid) : null;
        if (mutate(edit) && t.hasAttribute('data-f-zone') && before) reclassifyAfterEdit(before);
      }
    };
    form.onclick = function (ev) {
      var b = ev.target.closest('button'); if (!b) return;
      var rm = b.getAttribute('data-f-rm'), add = b.getAttribute('data-f-add'), rs = b.getAttribute('data-f-rmsec');
      if (rs != null) { removeSection(+rs); return; }
      if (rm) { var q = rm.split(':'); mutate(function (o) { o.sections[+q[0]].exercises.splice(+q[1], 1); }, { rebuild: true }); }
      if (add != null) pickerOpen(+add, b);
    };
    form.addEventListener('pointerdown', function (ev) {
      var g = ev.target.closest && ev.target.closest('[data-drag]');
      if (!g || ev.button > 0) return;
      ev.preventDefault();
      startDrag(ev, g);
    });
    form.addEventListener('focusin', function (ev) {
      var fs = ev.target.closest && ev.target.closest('[data-fsi]');
      if (fs && S) S.selSi = +fs.getAttribute('data-fsi');
      var t = ev.target, v = t.getAttribute && (t.getAttribute('data-f-ex') || t.getAttribute('data-f-sets') || t.getAttribute('data-f-reps'));
      if (!v || !S) return;
      var q = v.split(':'), hl = { si: +q[0], ei: +q[1] };
      if (S.hlRow && S.hlRow.si === hl.si && S.hlRow.ei === hl.ei) return;
      S.hlRow = hl;
      var c = $('#se-cards'); if (c) c.innerHTML = renderBlocks(S);
    });
    form.oninput = function (ev) {
      var t = ev.target, v = t.getAttribute && t.getAttribute('data-f-ex');
      if (v == null) return;
      if (!t.value.trim()) { pickerClose(); return; }
      pickerOpen(+v.split(':')[0], t, { q: t.value, auto: true, input: t });
    };
    form.onkeydown = function (ev) {
      var g = ev.target.getAttribute && ev.target.getAttribute('data-drag');
      if (g != null && (ev.key === 'ArrowUp' || ev.key === 'ArrowDown')) {
        ev.preventDefault();
        moveTo(+g, +g + (ev.key === 'ArrowUp' ? -1 : 1), true);
        return;
      }
      if (P && P.auto && ev.target.getAttribute && ev.target.getAttribute('data-f-ex') != null) pickerKey(ev);
    };
  }

  // ── open ────────────────────────────────────────────────────────────────────
  function startState(mode, ctx, session, opts) {
    var picking = !session && mode === SESSION_EDITOR_MODE_PLANNED;
    var obj = picking ? null : ensureBlocks(session || {});
    var text = picking ? '' : fmt(obj);
    var st = {
      picking: picking, onlyType: opts.onlyType || null,
      mode: mode, ctx: ctx, onSaved: opts.onSaved || null, sessionId: opts.sessionId || null,
      name: ctx.name || '', day: ctx.planned_date || '', tab: savedTab() === 'json' ? 'json' : 'form', text: text, lastValid: obj, syntax: null, schema: null,
      est: ctx.estimate && ctx.estimate.minutes != null ? ctx.estimate : null, derived: ctx.derived || null, hlIdx: null,
      orig: { text: text, name: ctx.name || '', day: ctx.planned_date || '' },
    };
    S = st;
    showDrawer();
    render();
    var tq = st.picking && st.onlyType ? '?only=' + encodeURIComponent(st.onlyType)
      : (mode !== SESSION_EDITOR_MODE_PLANNED && obj && obj.kind ? '?done_kind=' + encodeURIComponent(obj.kind) : '');
    fetchJson('/api/sessions/types' + tq).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (b) {
        if (!b || S !== st) return;
        st.types = b.groups;
        if (st.picking) { render(); return; }
        var sel = $('#v2-se-type'); if (sel) { var pill = sel.parentNode; pill.outerHTML = typeSelect(st); wireType(); }
      })
      .catch(function () { /* the pill stays inert without the list */ });
    // the last tab this user chose on this device; Form the first time (#2349)
    if (!meId && global.fetchCurrentUser) {
      global.fetchCurrentUser().then(function (u) {
        if (!u || !u.id) return;
        meId = String(u.id);
        if (S === st && !st.tabTouched && savedTab() && savedTab() !== st.tab) switchTab(savedTab());
      }).catch(function () { /* the default tab stays */ });
    }
    // real values on the session line stay until the first edit; then derived values take over
    if (!st.picking) scheduleValidate(true);
    if (opts.focusSection != null && !st.picking) jumpTo(opts.focusSection);
  }

  function loadingHtml(msg) {
    return '<div class="se"><div class="se-loading" role="status" aria-live="polite">' + esc(msg || 'Loading session') + '</div></div>';
  }

  function failHtml(msg, retry) {
    var e = els();
    if (!e.body) return;
    e.body.innerHTML = '<div class="se"><div class="se-loading"><p class="se-bad" role="alert">' + esc(msg) + '</p>' +
      '<span class="se-foot-r"><button type="button" class="rv-btn rv-btn--sm rv-btn--primary" id="se-retry">Retry</button><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="se-fail-close">Close</button></span></div></div>';
    $('#se-retry').onclick = retry;
    $('#se-fail-close').onclick = close;
  }

  function openPlanned(opts) {
    prevFocus = document.activeElement;
    var e0 = els();
    if (e0.body && !opts.row) e0.body.innerHTML = loadingHtml();
    showDrawer();
    var planned = opts.plannedDate || opts.weekStart || '';
    var q = '?planned_date=' + encodeURIComponent(planned) + '&week_start=' + encodeURIComponent(opts.weekStart || planned);
    if (opts.sessionId) q += '&session_id=' + encodeURIComponent(opts.sessionId);
    var row = opts.row || null;
    if (row && (row.session_v2 || row.structure)) {
      // render first from data the drawer already has; context fills in rule hints afterwards
      var est0 = row.estimated_tss != null ? { minutes: row.estimated_duration_min != null ? row.estimated_duration_min : null, tss: row.estimated_tss } : null;
      var ctx0 = { name: row.name || '', planned_date: planned, week_start: opts.weekStart || planned, session_type: row.session_type || 'strength',
        session_id: opts.sessionId || row.id || null, estimate: est0 && est0.minutes != null ? est0 : null, library: [], rules: null };
      startState(SESSION_EDITOR_MODE_PLANNED, ctx0, row.session_v2 || row.structure, { onSaved: opts.onSaved, sessionId: ctx0.session_id });
      var mine = S;
      fetchJson('/api/exercises/library').then(function (r) { return r.ok ? r.json() : null; })
        .then(function (lib) { if (lib && S === mine) mine.ctx.library = lib; }).catch(function () {});
      fetchJson('/api/plan/revamp-planned-editor/context' + q)
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (c) {
          if (!c || S !== mine) return;
          mine.ctx.rules = c.rules; mine.ctx.tiles = c.tiles; mine.ctx.race_week = c.race_week;
          if (!(mine.ctx.library && mine.ctx.library.length)) mine.ctx.library = c.library || [];
          if (mine.est == null && c.estimate) mine.est = c.estimate;
          if (c.derived) mine.derived = c.derived;
          var w = warnings(mine), lbl = document.getElementById('se-day-lbl');
          if (w.length && lbl && lbl.parentNode && !lbl.parentNode.querySelector('.se-dot')) {
            var dot = document.createElement('span'); dot.className = 'se-dot';
            dot.title = w.map(function (r) { return r.message || r.rule_id; }).join(' · ');
            lbl.parentNode.insertBefore(dot, lbl);
          }
        }).catch(function () { /* hints are optional */ });
      return;
    }
    fetchJson('/api/plan/revamp-planned-editor/context' + q)
      .then(function (r) { if (!r.ok) throw new Error('Could not open editor (' + r.status + ')'); return r.json(); })
      .then(function (ctx) {
        ctx.week_start = ctx.week_start || opts.weekStart;
        if (!opts.plannedDate) ctx.planned_date = ctx.planned_date || '';
        // #2413 no saved session: no kind and no sections until the user picks a type
        var existing = ctx.session_id ? (ctx.session_v2 || ctx.structure) : null;
        if (!ctx.session_id) ctx.session_type = null;
        startState(SESSION_EDITOR_MODE_PLANNED, ctx, existing, { onSaved: opts.onSaved, sessionId: ctx.session_id || opts.sessionId, onlyType: opts.onlyType });
      })
      .catch(function (err) { failHtml(err.message || 'Could not open session editor', function () { openPlanned(opts); }); });
  }

  function openLogged(opts) {
    if (!els().body) { // page without the editor drawer: fall back to the older form drawer
      if (global.V2StrengthDrawer && global.V2StrengthDrawer.openEdit) { global.V2StrengthDrawer.openEdit(opts.workoutId); return; }
      if (global.V2SessionDrawer) global.V2SessionDrawer.open({ workoutId: opts.workoutId, kind: 'strength' });
      return;
    }
    prevFocus = document.activeElement;
    els().body.innerHTML = loadingHtml();
    showDrawer();
    fetchJson('/api/workouts/' + encodeURIComponent(opts.workoutId))
      .then(function (r) { if (!r.ok) throw new Error('Could not open editor (' + r.status + ')'); return r.json(); })
      .then(function (w) {
        var pf = w.editor_prefill || null;
        var ctx = { name: w.name || '', planned_date: w.workout_date || '', week_start: w.workout_date || '', session_type: 'strength', library: [], rules: null };
        if (pf && pf.minutes != null && pf.tss != null) { ctx.estimate = { minutes: pf.minutes, tss: pf.tss }; ctx.real_values = true; }
        startState(SESSION_EDITOR_MODE_LOGGED, ctx, (pf && pf.session_v2) || w.session_v2 || { sections: [] }, { onSaved: opts.onSaved, sessionId: w.id || opts.workoutId, focusSection: opts.focusSection });
        // exercise library for + Exercise (planned-editor context carries it)
        fetchJson('/api/plan/revamp-planned-editor/context?planned_date=' + encodeURIComponent(w.workout_date || ''))
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (c) { if (c && S) S.ctx.library = c.library || []; })
          .catch(function () { /* free-text entry still works */ });
      })
      .catch(function (err) { failHtml(err.message || 'Could not open session editor', function () { openLogged(opts); }); });
  }

  global.V2SessionEditor = {
    MODES: { PLANNED: SESSION_EDITOR_MODE_PLANNED, LOGGED: SESSION_EDITOR_MODE_LOGGED },
    LOGGED_DELEGATE_MARKER: LOGGED_DELEGATE_MARKER,
    openPlanned: openPlanned,
    openLogged: openLogged,
    close: close,
    // pure helpers, used by tests
    _core: {
      ensureBlocks: ensureBlocks, sectionLines: sectionLines, applyText: applyText, setSchemaErrors: setSchemaErrors,
      renderBlocks: renderBlocks, formEdit: formEdit, formHtml: formHtml, canSave: canSave, errorFor: errorFor, snippets: SNIPPETS, format: fmt, metaText: metaText,
      runSnippets: RUN_SNIPPETS, snippetIndex: snippetIndex, moveSection: moveSection, autoRunName: autoRunName, isAutoRunName: isAutoRunName,
    },
  };
})(typeof window !== 'undefined' ? window : this);
;/* --- /js/v2-training-log.js --- */
(function () {
  'use strict';

  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };
  var todayISO = window.AppCommon ? window.AppCommon.todayISO : function () { return new Date().toISOString().slice(0, 10); };

  /* Mutating calls need the CSRF header. A bare fetch is rejected and the card stays. */
  function csrfFetch(url, opts) {
    var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
      ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return fetchFn(url, opts);
  }

  var state = {
    month: null,
    filter: 'all',
    search: '',
    range: '8w',
    listFrom: null,
    listTo: null,
    openWeeks: {},
    openSkipped: {},
    showSkipped: false,
    runIds: [],
    showAllWeeks: false,
    expandedWeeks: {},
    raceLine: '',
    entriesByPlanId: {},
    rollupsByWeek: {},
    chartWeeks: [],
    weekCache: {},
    weekInflight: {},
    monthSeq: 0,
    miniOpen: false,
    chartSeq: 0,
    listSeq: 0,
    weekRollupSeq: {},
    blockStart: null,
    searchWeeks: [],
    allCursor: null,
    allLoading: false,
    knownRaces: [],
    view: 'list',
    listWeeksShown: 0,
  };
  var VIEW_KEY = 'perf-coach:log-view:';
  var meId = null;
  function savedView() {
    try { return meId ? window.localStorage.getItem(VIEW_KEY + meId) : null; } catch (e) { return null; }
  }
  function rememberView(v) {
    try { if (meId) window.localStorage.setItem(VIEW_KEY + meId, v); } catch (e) { /* private mode */ }
  }
  function applyView() {
    var isMonth = state.view === 'month';
    var m = document.getElementById('v2-month-section');
    var l = document.getElementById('v2-list-section');
    if (m) m.hidden = !isMonth;
    if (l) l.hidden = isMonth;
    document.querySelectorAll('#v2-view-switch [data-view]').forEach(function (b) {
      var on = b.getAttribute('data-view') === state.view;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('is-on', on);
    });
    if (isMonth && !state.monthLoaded) loadMonth();
  }
  function setView(v, remember) {
    state.view = v === 'month' ? 'month' : 'list';
    if (remember) rememberView(state.view);
    applyView();
  }
  var weekObserver = null;
  var monthCtrl = null;
  var chartCtrl = null;
  var searchTimer = null;

  function readQuery() {
    var q = new URLSearchParams(window.location.search);
    state.month = q.get('month') || todayISO().slice(0, 7);
    state.filter = q.get('filter') || 'all';
    state.search = q.get('search') || '';
    state.range = q.get('range') || '8w';
  }

  function writeQuery() {
    var q = new URLSearchParams();
    q.set('month', state.month);
    if (state.filter !== 'all') q.set('filter', state.filter);
    if (state.search) q.set('search', state.search);
    if (state.range !== '8w') q.set('range', state.range);
    var url = window.location.pathname + '?' + q.toString();
    window.history.replaceState({}, '', url);
  }

  function sectionLoading(el, msg) {
    el.innerHTML = '<div class="rv-skeleton-stack" role="status" aria-busy="true"><span class="rv-skeleton rv-skeleton--bar"></span>' +
      '<span class="rv-skeleton rv-skeleton--line"></span><span class="rv-skeleton rv-skeleton--line short"></span>' +
      '<span class="rv-subtitle">' + esc(msg || 'Loading…') + '</span></div>';
  }

  function sectionError(el, msg) {
    el.innerHTML = '<p class="rv-section-state" role="alert">' + esc(msg) + '</p>';
  }

  function monthShift(delta) {
    var parts = state.month.split('-');
    var d = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1 + delta, 1);
    state.month = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0');
    writeQuery();
    loadMonth();
  }

  var SKIP_LABELS = { sick: 'sick', travel: 'travel', coach_changed: 'coach changed', other: 'other' };
  function skipLabelText(item) {
    var r = item.skip_reason;
    if (!r) return 'Skipped';
    return 'Skipped \u00b7 ' + (SKIP_LABELS[r] || String(r).replace(/_/g, ' '));
  }

  /* #2090: every source marker is an icon with a tooltip (no bare letters). */
  var SRC_SVG = {
    coach: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M1 6l7-3.5L15 6l-7 3.5z M4 8v3c0 1 2 2 4 2s4-1 4-2V8" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>',
    mine: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><circle cx="8" cy="5" r="2.6" fill="currentColor"/><path d="M2.5 14c0-3 2.5-5 5.5-5s5.5 2 5.5 5z" fill="currentColor"/></svg>',
    strava: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M6.5 1L2.5 9h2.6l1.4-2.8L7.9 9h2.6z M10.5 9l-1.3 2.6L8 9H6l3.2 6L12.5 9z" fill="#fc4c02"/></svg>',
    stryd: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M9.5 1L3 9h4l-1 6 7-8.5H9z" fill="#2a6df4"/></svg>'
  };

  function listTypeChip(entry) {
    var t = (entry.type || 'run').toLowerCase();
    var sub = (entry.run_subtype || '').toLowerCase();
    if (entry.row_kind === 'missed_plan') return '<span class="rv-chip rv-chip--outline">MISSED</span>';
    if (t.indexOf('strength') >= 0) return '<span class="rv-chip rv-chip--who-support">STRENGTH</span>';
    if (t.indexOf('plyo') >= 0) return '<span class="rv-chip rv-chip--who-support">PLYO</span>';
    if (t.indexOf('mobility') >= 0) return '<span class="rv-chip rv-chip--who-support">MOBILITY</span>';
    if (t.indexOf('race') >= 0 || sub === 'race') return '<span class="rv-chip rv-chip--who-race">RACE</span>';
    if (sub === 'tempo' || sub === 'interval') return '<span class="rv-chip rv-chip--who-quality">QUALITY</span>';
    return '<span class="rv-chip rv-chip--who">RUN</span>';
  }

  /* #2388: a week that is still ahead and holds nothing is drawn thin. */
  function futureEmpty(week) {
    var today = todayISO();
    return (week.days || []).every(function (d) { return d.date > today && !(d.items || []).length; });
  }
  function itemType(kind, label, subtype, state_) {
    var l = String(label || '').toLowerCase();
    if (state_ === 'missed') return 'missed';
    if (kind === 'race' || subtype === 'race' || l === 'race') return 'race';
    if (/strength|plyo|mobility|support|lift/.test(l) || /strength|plyo|mobility/.test(String(kind || ''))) return 'strength';
    if (/interval|tempo|quality|threshold/.test(l) || /interval|tempo|threshold/.test(String(subtype || '')) || kind === 'quality_run') return 'quality';
    return 'easy';
  }
  function monthItemMatches(item) {
    var t = itemType(item.kind, item.kind_label || item.type_label, (item.run_subtype || '').toLowerCase(), item.state || item.status);
    if (!filterAllows(t)) return false;
    if (state.search && String(item.name || '').toLowerCase().indexOf(state.search.toLowerCase()) < 0) return false;
    return true;
  }
  function filterAllows(t) {
    var f = state.filter;
    if (f === 'all') return true;
    if (f === 'runs') return t === 'easy' || t === 'quality' || t === 'race';
    if (f === 'plyo' || f === 'mobility') return t === 'strength';
    return f === t;
  }

  function renderMonth(data) {
    state.monthLoaded = true;
    var body = document.getElementById('v2-month-body');
    var nav = document.getElementById('v2-month-nav');
    if (!body || !nav) return;
    var label = new Date(data.month + '-01').toLocaleString('en', { month: 'long', year: 'numeric' });
    nav.innerHTML =
      '<div class="rv-month-nav-controls">' +
      '<button type="button" class="rv-month-nav-btn" aria-label="Previous month" id="v2-month-prev">‹</button>' +
      '<span class="rv-month-nav-label">' + esc(label) + '</span>' +
      '<button type="button" class="rv-month-nav-btn" aria-label="Next month" id="v2-month-next">›</button>' +
      '<button type="button" class="rv-month-nav-btn rv-month-nav-today" id="v2-month-today">Today</button>' +
      '</div>' +
      '<span class="rv-month-nav-summary">So far: ' +
      Math.round(data.summary.tss_total || 0) + ' TSS · ' + (data.summary.distance_km || 0) + ' km · ' +
      (data.summary.session_count || 0) + ' sessions' +
      (data.summary.plan_kept_label ? ' · plan kept ' + esc(data.summary.plan_kept_label) : '') +
      '</span>';
    document.getElementById('v2-month-prev').onclick = function () { monthShift(-1); };
    document.getElementById('v2-month-next').onclick = function () { monthShift(1); };
    document.getElementById('v2-month-today').onclick = function () {
      state.month = todayISO().slice(0, 7);
      writeQuery();
      loadMonth();
    };

    var html = ['<div class="rv-month-grid" role="group" aria-label="Month calendar">'];
    ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].forEach(function (h) {
      html.push('<div class="rv-month-head">' + h + '</div>');
    });
    html.push('<div class="rv-month-head rv-month-head--week">Week</div>');
    state.knownRaces = [];
    var maxTss = 0, peakKm = 0;
    (data.weeks || []).forEach(function (wk) {
      var rr = wk.rollup || {};
      maxTss = Math.max(maxTss, Number(rr.tss_total) || 0);
      peakKm = Math.max(peakKm, Number(rr.distance_km) || 0);
    });
    (data.weeks || []).forEach(function (week) {
      week.days.forEach(function (day) {
        var cls = 'rv-month-day';
        if (!day.in_month) cls += ' rv-month-day--out rv-month-day--thin';
        else if (futureEmpty(week)) cls += ' rv-month-day--thin';
        if (day.is_today) cls += ' rv-month-day--today';
        html.push('<div class="' + cls + '">');
        html.push(
          '<div class="rv-month-daynum">' +
          esc(String(parseInt(day.date.slice(-2), 10))) +
          (day.is_today ? '<span class="rv-month-today-chip">TODAY</span>' : '') +
          '</div>'
        );
        (day.items || []).forEach(function (item) {
          if (!monthItemMatches(item)) return;
          if (item.kind === 'race') {
            state.knownRaces.push({ name: item.name, race_date: day.date });
          }
          var stt = item.kind === 'race' ? 'race' : (item.draft || item.status === 'draft') ? 'draft' : (item.state || item.status);
          var skipped = stt === 'skipped';
          html.push(window.SessionCard.html({
            state: stt, kind: item.kind, subtype: item.run_subtype, typeLabel: item.type_label, kindLabel: item.kind_label, detailLabel: item.detail_label, name: item.name, subtitle: item.subtitle, resultLabel: item.result_label, date: day.date,
            plannedId: item.planned_id, workoutId: item.workout_id, raceId: item.race_id,
            source: item.kind === 'race' ? 'season' : (item.workout_source || item.source), sources: item.sources,
            durationMin: skipped ? null : item.duration_min,
            distanceKm: skipped || item.distance_km == null ? null : Number(item.distance_km),
            tss: skipped || item.tss == null ? null : Number(item.tss), approx: item.status !== 'done' && item.kind !== 'race',
            percent: item.percent, movedFrom: item.moved_from ? item.moved_from.label : null,
            planName: item.instead_of ? item.instead_of.name : (item.status === 'done' && item.plan_name && item.plan_name !== item.name ? item.plan_name : null),
            skipReason: item.skip_reason, priority: item.priority,
            brief: skipped ? null : (item.distance_km != null ? (Math.round(Number(item.distance_km) * 10) / 10) + ' km' : (item.duration_min ? Math.round(item.duration_min) + ' min' : null))
          }));
        });
        (day.ghosts || []).forEach(function (g) { html.push(window.SessionCard.ghostHtml(g)); });
        html.push('</div>');
      });
      var r = week.rollup || {};
      var tm = week.target_meta || {};
      var cap = '';
      var capTone = '';
      var km = Number(r.distance_km) || 0;
      html.push(
        '<div class="rv-month-week">' +
        '<span class="rv-mono rv-month-week-lines"><span>' + Math.round(r.tss_total || 0) + ' TSS</span><span>' + (Math.round(km * 10) / 10) + ' km</span></span>' +
        '</div>'
      );
    });
    html.push('</div>');
    html.push(miniMonthHtml(data));
    html.push(
      '<div class="rv-month-legend">' +
            '<label class="rv-key rv-key--toggle"><input type="checkbox" data-show-skipped-toggle' + (state.showSkipped ? ' checked' : '') + '> Show skipped</label></div>'
    );
    body.innerHTML = html.join('');
    bindMiniMonth(body);
    var skTog = body.querySelector('[data-show-skipped-toggle]');
    if (skTog) skTog.addEventListener('change', function () { state.showSkipped = skTog.checked; loadMonth(); });
    window.SessionCard.bind(body, {
      runIds: state.runIds,
      onSaved: function () { loadMonth(); },
      act: function (name, el) {
        var pid = el.getAttribute('data-planned-id');
        var post = function (u, m) {
          csrfFetch(u, { method: m, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: m === 'POST' ? '{}' : undefined })
            .then(function (r) { if (!r.ok) throw new Error('save'); loadMonth(); })
            .catch(function () { toast('Could not update session'); });
        };
        if (name === 'keep') post('/api/plan/drafts/' + encodeURIComponent(pid) + '/accept', 'POST');
        else if (name === 'discard') post('/api/planned-sessions/' + encodeURIComponent(pid), 'DELETE');
        else if (name === 'skip') post('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', 'POST');
        else window.SessionCard.open(el, { runIds: state.runIds, onSaved: function () { loadMonth(); } });
      }
    });
  }

  /* #2383 phone month: seven equal columns, day number + up to three dots + race mark. Closed = current week only. */
  var DOT_KIND = { run: 'Run', quality: 'Quality run', support: 'Strength', race: 'Race' };
  function dotKind(item) {
    if (item.kind === 'race') return 'race';
    var lbl = String(item.kind_label || item.type_label || item.kind || '').toLowerCase();
    if (/strength|plyo|mobility|support|lift/.test(lbl)) return 'support';
    if (/interval|tempo|quality|threshold/.test(lbl) || item.kind === 'quality_run') return 'quality';
    return 'run';
  }
  function miniMonthHtml(data) {
    var today = todayISO();
    var thisMon = mondayISO(today);
    var h = ['<div class="rv-mini" id="v2-mini-month" data-open="' + (state.miniOpen ? '1' : '0') + '">'];
    h.push('<div class="rv-mini-grid" role="group" aria-label="Month, tap a day to jump to it in the list">');
    ['M', 'T', 'W', 'T', 'F', 'S', 'S'].forEach(function (d, i) {
      h.push('<span class="rv-mini-head" aria-hidden="true">' + d + '</span>');
    });
    (data.weeks || []).forEach(function (week) {
      var isCur = (week.days || []).some(function (d) { return d.date === today; }) ||
        ((week.days && week.days[0]) ? week.days[0].date === thisMon : false);
      week.days.forEach(function (day) {
        var items = (day.items || []).filter(function (it) { return it.status !== 'skipped' && it.state !== 'skipped'; });
        var kinds = items.map(dotKind);
        var race = kinds.indexOf('race') >= 0;
        var names = items.map(function (it) { return it.kind_label || it.type_label || it.name || 'Session'; });
        var d = new Date(day.date + 'T00:00:00');
        var spoken = d.toLocaleDateString('en', { weekday: 'long', day: 'numeric', month: 'long' }) +
          (day.is_today ? ', today' : '') + ': ' +
          (items.length ? items.length + (items.length === 1 ? ' session, ' : ' sessions, ') + names.join(', ') + (race ? ', race day' : '') : 'no sessions');
        var cls = 'rv-mini-day' + (day.in_month ? '' : ' is-out') + (day.is_today ? ' is-today' : '') + (race ? ' is-race' : '') + (isCur ? ' is-cur' : '');
        var dots = kinds.slice(0, 3).map(function (k) { return '<i class="rv-mini-dot rv-mini-dot--' + k + '" aria-hidden="true"></i>'; }).join('');
        h.push('<button type="button" class="' + cls + '" data-mini-date="' + esc(day.date) + '" aria-label="' + esc(spoken) + '">' +
          '<span class="rv-mini-num" aria-hidden="true">' + esc(String(parseInt(day.date.slice(-2), 10))) + '</span>' +
          '<span class="rv-mini-dots" aria-hidden="true">' + dots + '</span>' +
          (race ? '<span class="rv-mini-race" aria-hidden="true">R</span>' : '') + '</button>');
      });
    });
    h.push('</div><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm rv-mini-toggle" id="v2-mini-toggle" aria-expanded="' + (state.miniOpen ? 'true' : 'false') + '" aria-controls="v2-mini-month">' +
      (state.miniOpen ? 'Show this week only' : 'Show whole month') + '</button></div>');
    return h.join('');
  }
  function bindMiniMonth(body) {
    var mini = body.querySelector('#v2-mini-month');
    if (!mini) return;
    var tg = mini.querySelector('#v2-mini-toggle');
    tg.addEventListener('click', function () {
      state.miniOpen = !state.miniOpen;
      mini.setAttribute('data-open', state.miniOpen ? '1' : '0');
      tg.setAttribute('aria-expanded', state.miniOpen ? 'true' : 'false');
      tg.textContent = state.miniOpen ? 'Show this week only' : 'Show whole month';
    });
    mini.querySelectorAll('[data-mini-date]').forEach(function (b) {
      b.addEventListener('click', function () { jumpToDay(b.getAttribute('data-mini-date')); });
    });
  }
  function jumpToDay(date) {
    var ws = mondayISO(date);
    var go = function () {
      var el = document.querySelector('#v2-list-body [data-day="' + date + '"]') || document.getElementById('week-' + ws);
      if (!el) return;
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      if (el.focus) el.focus({ preventScroll: true });
    };
    if (state.expandedWeeks[ws] && document.getElementById('week-' + ws)) return go();
    state.expandedWeeks[ws] = true;
    var p = fetchWeek(ws);
    (p && p.then ? p : Promise.resolve()).then(function () { setTimeout(go, 0); });
  }

  document.addEventListener('plan:changed', function () { loadMonth(); });
  document.addEventListener('plan:log-it', function (ev) {
    if (ev.detail && ev.detail.plannedId) { ev.preventDefault(); logItLate(ev.detail.plannedId); }
  });
  function loadMonth() {
    var body = document.getElementById('v2-month-body');
    sectionLoading(body, 'Loading month…');
    var seq = ++state.monthSeq;
    if (monthCtrl) monthCtrl.abort();
    monthCtrl = new AbortController();
    fetch('/api/training/month?month=' + encodeURIComponent(state.month) + (state.showSkipped ? '&include_skipped=1' : ''), { signal: monthCtrl.signal })
      .then(function (r) { if (!r.ok) throw new Error('Month failed'); return r.json(); })
      .then(function (data) {
        if (seq !== state.monthSeq) return;
        renderMonth(data);
      })
      .catch(function (e) {
        if (e && e.name === 'AbortError') return;
        if (seq !== state.monthSeq) return;
        sectionError(body, 'Could not load month board.');
      });
  }

  var MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  var WEEKDAYS_SHORT = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT'];

  function isoParts(iso) {
    var p = String(iso || '').slice(0, 10).split('-');
    return { y: parseInt(p[0], 10), m: parseInt(p[1], 10), d: parseInt(p[2], 10) };
  }

  function fmtDayMonth(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso;
    return p.d + ' ' + MONTHS_SHORT[p.m - 1];
  }

  function weekdayIndex(iso) {
    var p = isoParts(iso);
    var t = Date.UTC(p.y, p.m - 1, p.d);
    return new Date(t).getUTCDay();
  }

  function fmtWeekRange(start, end) {
    var a = isoParts(start);
    var b = isoParts(end || start);
    if (!a.m) return start;
    if (a.m === b.m) return a.d + ' – ' + b.d + ' ' + MONTHS_SHORT[a.m - 1];
    return a.d + ' ' + MONTHS_SHORT[a.m - 1] + ' – ' + b.d + ' ' + MONTHS_SHORT[b.m - 1];
  }

  function topRoundRect(x, y, w, h, r, fill) {
    if (h <= 0) return '';
    if (r > h) r = h;
    if (r > w / 2) r = w / 2;
    return '<path d="M' + x + ',' + (y + h) + ' L' + x + ',' + (y + r) +
      ' Q' + x + ',' + y + ' ' + (x + r) + ',' + y +
      ' L' + (x + w - r) + ',' + y +
      ' Q' + (x + w) + ',' + y + ' ' + (x + w) + ',' + (y + r) +
      ' L' + (x + w) + ',' + (y + h) + ' Z" fill="' + fill + '"/>';
  }

  function isVolumeRaceItem(r) {
    var typ = String((r && r.race_type) || '').toLowerCase();
    var role = String((r && r.role) || '').toLowerCase();
    if (typ === 'checkpoint') return false;
    if (role === 'long_run') return false;
    return true;
  }

  function chartRace(wk) {
    var tss = Number(wk && wk.tss_race) || 0;
    var name = '';
    var we = (wk && wk.week_end) || (wk && wk.week_start) || '';
    (((wk && wk.race_items) || [])).forEach(function (r) {
      if (!isVolumeRaceItem(r)) return;
      var rd = r.race_date || '';
      var inWeek = rd && wk.week_start && rd >= wk.week_start && rd <= we;
      if (!inWeek) return;
      var rt = Number(r.tss);
      if (!isFinite(rt) || rt <= 0) return;
      tss = Math.max(tss, rt);
      if (!name && r.name) name = r.name;
    });
    return { tss: tss, name: name };
  }

  function paintChartLegend(weeks, uniformTarget) {
    var el = document.getElementById('v2-chart-legend');
    if (!el) return;
    var hasLift = weeks.some(function (w) {
      return ((w.tss_strength || 0) + (w.tss_support_other || 0)) > 0;
    });
    var hasRace = weeks.some(function (w) { return chartRace(w).tss > 0; });
    function swatch(color, label) {
      return '<span class="rv-key"><i class="rv-swatch" style="background:' + color + '"></i>' + label + '</span>';
    }
    var keys = [swatch('#1f3b8a', 'Run TSS')];
    if (hasLift) keys.push(swatch('#8b6fe0', 'Lift TSS'));
    if (hasRace) keys.push(swatch('#d4e400', 'Race'));
    var tLabel = uniformTarget != null ? ('Target ' + Math.round(uniformTarget)) : 'Target';
    keys.push('<span class="rv-key"><i class="rv-swatch rv-swatch--target"></i>' + tLabel + '</span>');
    el.innerHTML = keys.join('');
  }

  function drawChart(weeks) {
    var el = document.getElementById('v2-chart-body');
    if (!el) return;
    if (!weeks.length) {
      sectionError(el, 'No weekly data yet.');
      return;
    }
    if (weeks.length > 9) weeks = weeks.slice(-9);
    var LEFT = 60;
    var RIGHT = 1140;
    var BASE = 200;
    var TOP = 24;
    var PLOT = BASE - TOP;
    var BAR_W = 48;
    var n = weeks.length;
    var SLOT = (RIGHT - LEFT) / n;
    var thisMon = mondayISO(todayISO());
    var maxTss = 1;
    var targetVals = [];
    weeks.forEach(function (w) {
      var total = Number(w.tss_total) || 0;
      var planned = Number(w.planned_tss) || 0;
      var target = Number(w.target_tss);
      if (total > maxTss) maxTss = total;
      if (planned > maxTss) maxTss = planned;
      if (w.target_tss != null && isFinite(target) && target > 0) {
        targetVals.push(target);
        if (target > maxTss) maxTss = target;
      }
    });
    maxTss = Math.max(1, maxTss * 1.12);
    var uniform = targetVals.length === n && targetVals.every(function (t) { return t === targetVals[0]; });
    var uniformTarget = uniform ? targetVals[0] : null;
    function yTss(v) { return BASE - (v / maxTss) * PLOT; }
    function cx(i) { return LEFT + SLOT * (i + 0.5); }
    function r1(v) { return Math.round(v * 10) / 10; }

    var currentIdx = -1;
    var overCount = 0;
    var raceWeekIso = '';
    var raceWeekTss = 0;
    weeks.forEach(function (wk, i) {
      if (wk.week_start === thisMon || wk.partial) currentIdx = i;
      var total = Number(wk.tss_total) || 0;
      var tgt = Number(wk.target_tss);
      if (wk.target_tss != null && isFinite(tgt) && total > tgt) overCount += 1;
      var rt = chartRace(wk).tss;
      if (rt > raceWeekTss) {
        raceWeekTss = rt;
        raceWeekIso = wk.week_start;
      }
    });
    if (currentIdx < 0) currentIdx = n - 1;
    paintChartLegend(weeks, uniformTarget);

    var aria = 'Weekly TSS for ' + n + ' weeks';
    if (uniformTarget != null) aria += ', target ' + Math.round(uniformTarget);
    if (overCount) aria += ', ' + overCount + ' week' + (overCount === 1 ? '' : 's') + ' over target';
    if (raceWeekIso) aria += ', race week ' + fmtDayMonth(raceWeekIso);

    var parts = ['<svg viewBox="0 0 1160 240" style="width:100%;height:auto;display:block" role="img" aria-label="' + esc(aria) + '">'];
    if (currentIdx >= 0) {
      var shW = SLOT - 16;
      var shX = cx(currentIdx) - shW / 2;
      parts.push('<rect x="' + r1(shX) + '" y="14" width="' + r1(shW) + '" height="222" rx="10" fill="#f3f6fd"/>');
    }
    parts.push('<line x1="' + LEFT + '" y1="' + BASE + '" x2="' + RIGHT + '" y2="' + BASE + '" stroke="#dfe5f1"/>');
    if (uniformTarget != null) {
      var ty = yTss(uniformTarget);
      parts.push('<line x1="' + LEFT + '" y1="' + r1(ty) + '" x2="' + RIGHT + '" y2="' + r1(ty) + '" stroke="#0b1530" stroke-width="1.4" stroke-dasharray="6 5"/>');
      parts.push('<text x="' + RIGHT + '" y="' + r1(ty - 6) + '" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="12" fill="#0b1530">' + Math.round(uniformTarget) + '</text>');
    }

    weeks.forEach(function (wk, i) {
      var run = Number(wk.tss_run) || 0;
      var lift = (Number(wk.tss_strength) || 0) + (Number(wk.tss_support_other) || 0);
      var total = Number(wk.tss_total);
      if (!isFinite(total)) total = run + lift;
      var planned = Number(wk.planned_tss) || 0;
      var target = Number(wk.target_tss);
      var hasTarget = wk.target_tss != null && isFinite(target) && target > 0;
      var race = chartRace(wk);
      var raceTss = Math.min(race.tss, run);
      var runOnly = Math.max(0, run - raceTss);
      var x = cx(i) - BAR_W / 2;
      var plannedOnly = total <= 0 && planned > 0;
      if (!uniform && hasTarget) {
        var segW = SLOT - 16;
        var segX = cx(i) - segW / 2;
        var sty = yTss(target);
        parts.push('<line x1="' + r1(segX) + '" y1="' + r1(sty) + '" x2="' + r1(segX + segW) + '" y2="' + r1(sty) + '" stroke="#0b1530" stroke-width="1.4" stroke-dasharray="6 5"/>');
      }
      if (plannedOnly) {
        var ph = Math.max(4, (planned / maxTss) * PLOT);
        parts.push('<rect x="' + r1(x) + '" y="' + r1(BASE - ph) + '" width="' + BAR_W + '" height="' + r1(ph) + '" rx="5" fill="#f8faff" stroke="#8ba7e6" stroke-width="2" stroke-dasharray="5 4"/>');
      } else if (total <= 0) {
        parts.push('<rect x="' + r1(x) + '" y="' + (BASE - 4) + '" width="' + BAR_W + '" height="4" rx="2" fill="#eef1f7"/>');
      } else {
        var stack = [];
        if (runOnly > 0) stack.push({ tss: runOnly, fill: '#1f3b8a', race: false });
        if (raceTss > 0) stack.push({ tss: raceTss, fill: '#d4e400', race: true, name: race.name });
        if (lift > 0) stack.push({ tss: lift, fill: '#8b6fe0', race: false });
        if (!stack.length) stack.push({ tss: total, fill: '#1f3b8a', race: false });
        var cursor = BASE;
        stack.forEach(function (seg, si) {
          var h = (seg.tss / maxTss) * PLOT;
          var y = cursor - h;
          var top = si === stack.length - 1;
          if (top) parts.push(topRoundRect(r1(x), r1(y), BAR_W, r1(h), 5, seg.fill));
          else parts.push('<rect x="' + r1(x) + '" y="' + r1(y) + '" width="' + BAR_W + '" height="' + r1(h) + '" fill="' + seg.fill + '"/>');
          if (seg.race && h >= 22) {
            parts.push('<text class="rv-vol-racelabel" x="' + r1(cx(i)) + '" y="' + r1(y + h / 2 + 4) + '" text-anchor="middle" font-size="12" font-weight="800" fill="#4a5200" pointer-events="none">RACE</text>');
          }
          cursor = y;
        });
      }
      var labelVal;
      var labelFill;
      var labelY;
      if (plannedOnly) {
        labelVal = Math.round(planned);
        labelFill = '#1f3b8a';
        labelY = yTss(planned) - 7;
      } else if (total <= 0) {
        labelVal = 0;
        labelFill = '#8792a8';
        labelY = BASE - 7;
      } else {
        labelVal = Math.round(total);
        labelFill = '#0b1530';
        labelY = yTss(total) - 7;
      }
      parts.push('<text class="rv-vol-vallabel" x="' + r1(cx(i)) + '" y="' + r1(labelY) + '" font-family="JetBrains Mono, monospace" font-size="12" font-weight="600" text-anchor="middle" fill="' + labelFill + '">' + labelVal + '</text>');
    });

    weeks.forEach(function (wk, i) {
      var isCur = i === currentIdx;
      parts.push(
        '<text x="' + r1(cx(i)) + '" y="224" font-family="JetBrains Mono, monospace" font-size="12" fill="' +
        (isCur ? '#0b1530' : '#56627f') + '"' + (isCur ? ' font-weight="700"' : '') +
        ' text-anchor="middle">' + esc(fmtDayMonth(wk.week_start)) + '</text>'
      );
      var total = Number(wk.tss_total) || 0;
      var planned = Number(wk.planned_tss) || 0;
      var target = Number(wk.target_tss);
      var hasTarget = wk.target_tss != null && isFinite(target) && target > 0;
      var over = hasTarget && total > target;
      var under = hasTarget && total > 0 && total <= target;
      var race = chartRace(wk);
      var shown = total > 0 ? total : planned;
      var status = over ? ', over target' : (under ? ', under target' : (total <= 0 && planned > 0 ? ', planned' : ''));
      var ariaWeek = 'Week of ' + fmtDayMonth(wk.week_start) + ', ' + Math.round(shown) + ' TSS' + status;
      var title = fmtWeekRange(wk.week_start, wk.week_end);
      title += ', ' + Math.round(total) + ' TSS';
      if (hasTarget) {
        var pct = target > 0 ? Math.round((total / target) * 100) : 0;
        title += ', ' + pct + '% of ' + Math.round(target) + ' target';
      }
      if (race.name) title += ', ' + race.name;
      var hitW = SLOT - 4;
      var hitX = cx(i) - hitW / 2;
      parts.push(
        '<rect tabindex="0" role="button" aria-label="' + esc(ariaWeek) + '" x="' + r1(hitX) +
        '" y="14" width="' + r1(hitW) + '" height="222" fill="transparent" data-week="' + esc(wk.week_start) +
        '"><title>' + esc(title) + '</title></rect>'
      );
    });
    parts.push('</svg>');
    el.innerHTML = parts.join('');
    el.querySelectorAll('[data-week]').forEach(function (node) {
      function jump() {
        var ws = node.getAttribute('data-week');
        expandWeek(ws, true);
      }
      node.addEventListener('click', jump);
      node.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); jump(); } });
    });
  }

  function mondayISO(iso) {
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    var d = new Date(iso + 'T00:00:00Z');
    var wd = d.getUTCDay();
    var back = wd === 0 ? 6 : wd - 1;
    return add ? add(iso, -back) : iso;
  }

  function newestTwoMondays() {
    var thisMon = mondayISO(todayISO());
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    return [thisMon, add ? add(thisMon, -7) : thisMon];
  }

  function loadChart() {
    var el = document.getElementById('v2-chart-body');
    sectionLoading(el, 'Loading chart…');
    var end = todayISO();
    var fromW = window.AppCommon && window.AppCommon.addDaysISO
      ? window.AppCommon.addDaysISO(mondayISO(end), -7 * 8)
      : end;
    var seq = ++state.chartSeq;
    if (chartCtrl) chartCtrl.abort();
    chartCtrl = new AbortController();
    var timer = setTimeout(function () { chartCtrl.abort(); }, 25000);
    fetch('/api/weekly-rollup?from=' + encodeURIComponent(fromW) + '&to=' + encodeURIComponent(end), { signal: chartCtrl.signal })
      .then(function (r) { if (!r.ok) throw new Error('chart'); return r.json(); })
      .then(function (data) {
        clearTimeout(timer);
        if (seq !== state.chartSeq) return;
        var weeks = (data && data.weeks) || [];
        state.chartWeeks = weeks.slice();
        state.rollupsByWeek = {};
        weeks.forEach(function (w) { state.rollupsByWeek[w.week_start] = w; });
        if (data.upcoming_races && data.upcoming_races.length) {
          state.upcomingRaces = data.upcoming_races;
          state.nextRace = data.upcoming_races[0];
          state.raceLine = data.upcoming_races[0].name;
        } else if (data.next_race && data.next_race.name) {
          state.upcomingRaces = [data.next_race];
          state.nextRace = data.next_race;
          state.raceLine = data.next_race.name;
        } else {
          state.upcomingRaces = [];
          state.nextRace = null;
          state.raceLine = '';
        }
        state.blockStart = data.block_start || null;
        if (state.range === 'block' && !state.blockStart) {
          state.range = '8w';
          writeQuery();
        }
        renderFilters();
        paintSubtitle(null);
        drawChart(weeks);
        state.listReady = true;
        paintList();
      })
      .catch(function (e) {
        clearTimeout(timer);
        if (seq !== state.chartSeq) return;
        state.listReady = true;
        sectionError(el, e && e.name === 'AbortError' ? 'Chart timed out — try again.' : 'Could not load weekly volume.');
      });
  }

  function listRange() {
    var mondays = newestTwoMondays();
    var from = mondays[mondays.length - 1];
    var end = todayISO();
    return { from: from, to: end };
  }

  function entryType(entry) {
    var t = (entry.type || '').toLowerCase();
    if (entry.row_kind === 'missed_plan') return 'missed';
    if (t.indexOf('race') >= 0 || (entry.run_subtype || '').toLowerCase() === 'race' || entry.race_id) return 'race';
    if (t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0 || t.indexOf('plyo') >= 0 || t.indexOf('mobility') >= 0) return 'strength';
    var sub = (entry.run_subtype || '').toLowerCase();
    if (sub === 'tempo' || sub === 'interval' || sub === 'threshold') return 'quality';
    return 'easy';
  }

  function typeMatches(entry) {
    return filterAllows(entryType(entry));
  }

  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function fmtHms(sec) {
    if (sec == null || sec === '') return null;
    sec = Math.round(Number(sec));
    if (!isFinite(sec) || sec < 0) return null;
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    return h + ':' + pad2(m) + ':' + pad2(s);
  }

  function fmtMins(sec) {
    if (sec == null || sec === '') return null;
    var n = Math.round(Number(sec) / 60);
    if (!isFinite(n)) return null;
    return window.RvWords ? window.RvWords.duration(n) : n + ' min';
  }

  function fmtPaceSpk(spk) {
    if (!spk) return null;
    var total = Math.round(spk);
    var m = Math.floor(total / 60);
    var s = total % 60;
    return m + ':' + pad2(s) + ' /km';
  }

  function fmtKm(km) {
    if (km == null || km === '') return null;
    var n = Number(km);
    if (!isFinite(n)) return null;
    return n.toFixed(1) + ' km';
  }

  function isLogged(entry) {
    return entry.row_kind !== 'missed_plan' && String(entry.id || '').indexOf('plan:') !== 0;
  }

  function isRunType(entry) {
    return (entry.type || '').toLowerCase().indexOf('run') >= 0;
  }

  function isStrengthType(entry) {
    var t = (entry.type || '').toLowerCase();
    return t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0 || t.indexOf('gym') >= 0;
  }

  function phaseLabel(raw) {
    if (!raw) return '';
    return String(raw).replace(/_/g, '-').replace(/\s+/g, ' ').trim();
  }

  function sourceMark(kind, label) {
    return '<span class="rv-src-mark rv-src-mark--' + kind + '" title="' + esc(label) + '" aria-label="' + esc(label) + '"></span>';
  }

  function knownRaces(roll) {
    var seen = {};
    var out = [];
    function add(r) {
      if (!r) return;
      var name = r.name || '';
      var when = r.race_date || '';
      var key = when + '|' + name;
      if (!name && !when) return;
      if (seen[key]) return;
      seen[key] = 1;
      out.push({ name: name, race_date: when });
    }
    ((roll && roll.race_items) || []).forEach(add);
    Object.keys(state.rollupsByWeek || {}).forEach(function (ws) {
      (((state.rollupsByWeek[ws] || {}).race_items) || []).forEach(add);
    });
    (state.knownRaces || []).forEach(add);
    return out;
  }

  function isRaceLike(entry, roll) {
    var t = (entry.type || '').toLowerCase();
    if (t.indexOf('race') >= 0) return true;
    if ((entry.run_subtype || '').toLowerCase() === 'race') return true;
    var title = (entry.title || '').toLowerCase();
    return knownRaces(roll).some(function (r) {
      var n = String(r.name || '').toLowerCase();
      if (!n) return false;
      return r.race_date === entry.date && title.indexOf(n) >= 0;
    });
  }

  function headerPlannedTss(roll, entries) {
    var we = roll.week_end || '';
    if (we && we < todayISO()) return 0;
    var n = Number(roll.planned_tss_training) || 0;
    ((roll && roll.race_items) || []).forEach(function (r) {
      if (r.tss == null || r.tss_source === 'logged') return;
      var logged = (entries || []).some(function (e) {
        return isLogged(e) && e.date === r.race_date;
      });
      if (!logged) n += Number(r.tss) || 0;
    });
    return n;
  }

  function badgeChips(entry, roll) {
    var chips = [];
    var missed = entry.row_kind === 'missed_plan';
    if (missed) {
      chips.push('<span class="rv-chip rv-chip--missed">PLANNED, NOT DONE</span>');
      return chips.join('');
    }
    if (entry.row_kind === 'skipped_plan') return '';
    if (entry.has_strava) chips.push(sourceMark('strava', 'Strava'));
    if (entry.is_stryd_synced || entry.has_stryd) chips.push(sourceMark('stryd', 'Stryd'));
    if (isStrengthType(entry)) {
      chips.push('<span class="rv-chip rv-chip--who-support">STRENGTH</span>');
    }
    if (isRaceLike(entry, roll)) {
      chips.push('<span class="rv-chip rv-chip--race-flag">RACE</span>');
    } else if (entry.plan_match) {
      // note line is appended by planNoteLine() under the metrics
    } else if (
      isStrengthType(entry) &&
      (entry.source || '') === 'manual' &&
      entry.id &&
      String(entry.id).indexOf('plan:') !== 0
    ) {
      chips.push('<span class="rv-chip rv-chip--warn">UNPLANNED · TYPED AT THE GYM</span>');
    }
    if (entry.speed_signal != null) {
      chips.push('<span class="rv-chip rv-chip--warn">HARD EFFORT · SPEED SIGNAL</span>');
    }
    return chips.join('');
  }

  function planNoteLine(entry) {
    var pm = entry.plan_match;
    if (!pm || entry.row_kind === 'missed_plan' || entry.row_kind === 'skipped_plan') return '';
    var name = pm.planned_name || pm.name || '';
    if (!name) return '';
    var src = String(pm.source || pm.plan_source || 'coach').toLowerCase();
    return '<div class="rv-session-note">counts for ' + esc(name) + (src === 'coach' ? ' (coach)' : '') + '</div>';
  }

  function typeDot(entry) {
    if (entry.row_kind === 'missed_plan') return '<span class="rv-session-dot rv-session-dot--missed" aria-hidden="true"></span>';
    if (isStrengthType(entry) || (entry.type || '').toLowerCase().indexOf('plyo') >= 0 || (entry.type || '').toLowerCase().indexOf('mobility') >= 0) {
      return '<span class="rv-session-dot rv-session-dot--support" aria-hidden="true"></span>';
    }
    return '<span class="rv-session-dot rv-session-dot--run" aria-hidden="true"></span>';
  }

  function sessionMeta(entry) {
    var missed = entry.row_kind === 'missed_plan';
    if (missed) {
      var bits = [];
      if (entry.exercise_count) bits.push(esc(entry.exercise_count + ' exercises'));
      if (entry.tss != null) bits.push(esc(Math.round(entry.tss) + ' TSS planned'));
      return bits.join(' · ');
    }
    var tpe = (entry.type || '').toLowerCase();
    var strength = isStrengthType(entry) || tpe.indexOf('plyo') >= 0 || tpe.indexOf('mobility') >= 0;
    if (strength) {
      var sbits = [];
      var mins = fmtMins(entry.duration_seconds);
      if (mins) sbits.push(esc(mins));
      if (entry.sets_summary) sbits.push(esc(entry.sets_summary));
      else {
        if (entry.exercise_count) sbits.push(esc(entry.exercise_count + ' exercises'));
        if (entry.set_count) sbits.push(esc(entry.set_count + ' sets'));
      }
      return sbits.join(' · ');
    }
    var rbits = [];
    var dur = fmtHms(entry.duration_seconds);
    if (dur) rbits.push('<b>' + esc(dur) + '</b>');
    var km = fmtKm(entry.distance_km);
    if (km) rbits.push('<b>' + esc(km) + '</b>');
    var pace = fmtPaceSpk(entry.average_pace_seconds_per_km);
    if (pace) rbits.push(esc(pace));
    if (entry.avg_power) rbits.push(esc(Math.round(entry.avg_power) + ' W'));
    if (entry.avg_hr) rbits.push(esc('HR ' + Math.round(entry.avg_hr)));
    return rbits.join(' · ');
  }

  function paintSubtitle() { /* #2381: subtitle is the shared page frame (page-frame.js) */ }

  function prefillFromPlanned(entry) {
    var structure = entry.planned_structure || {};
    var exercises = structure.exercises || [];
    return {
      planned_id: (entry.plan_match && entry.plan_match.planned_id) || String(entry.id || '').replace('plan:', ''),
      name: entry.title || (entry.plan_match && entry.plan_match.planned_name) || 'Session',
      workout_type: entry.type || 'run',
      workout_date: entry.date,
      duration_seconds: entry.duration_seconds || null,
      exercises_json: exercises,
    };
  }

  function findEntryByPlanId(pid) {
    return state.entriesByPlanId[pid] || null;
  }

  function matchPlanned(pid, workoutId) {
    return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/match', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ workout_id: workoutId }),
    });
  }

  function logItLate(pid, entry) {
    entry = entry || findEntryByPlanId(pid) || {};
    var pre = prefillFromPlanned(entry);
    pre.planned_id = pid || pre.planned_id;
    var tpe = (pre.workout_type || '').toLowerCase();
    if (window.V2StrengthDrawer && window.V2StrengthDrawer.isStrengthType(tpe)) {
      window.V2StrengthDrawer.openEdit(null, {
        name: pre.name,
        workout_date: pre.workout_date,
        duration_seconds: pre.duration_seconds,
        exercises_json: pre.exercises_json,
        planned_id: pre.planned_id,
        workout_type: tpe.indexOf('plyo') >= 0 ? 'plyo' : 'strength',
      });
      return;
    }
    var body = {
      name: pre.name,
      workout_date: pre.workout_date,
      workout_type: pre.workout_type || 'run',
      duration_seconds: pre.duration_seconds,
    };
    csrfFetch('/api/workouts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify(body),
    })
      .then(function (r) { if (!r.ok) throw new Error('create'); return r.json(); })
      .then(function (w) {
        return matchPlanned(pre.planned_id, w.id).then(function () { return w; });
      })
      .then(function (w) {
        var ws = mondayISO(pre.workout_date || todayISO());
        fetchWeek(ws, { force: true });
        refreshWeekRollup(ws);
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: w.id, kind: w.workout_type || '', runIds: state.runIds.concat([w.id]) });
      })
      .catch(function () { toast('Could not open late log'); });
  }

  function renderSessionRow(entry, highlight, roll) {
    roll = roll || state.rollupsByWeek[mondayISO(entry.date)] || {};
    var missed = entry.row_kind === 'missed_plan';
    var skipped = entry.row_kind === 'skipped_plan';
    var tpe = (entry.type || '').toLowerCase();
    var run = isRunType(entry) && !missed && !skipped;
    var str = !missed && !skipped && window.V2StrengthDrawer && window.V2StrengthDrawer.isStrengthType(tpe);
    var race = isRaceLike(entry, roll);
    var rowCls = 'rv-session-row';
    if (missed) rowCls += ' rv-session-row--missed';
    if (skipped) rowCls += ' rv-session-row--skipped';
    if (highlight) rowCls += ' rv-session-row--today';
    if (race) rowCls += ' rv-session-row--race';
    if (run || str) rowCls += ' rv-session-row--clickable';
    var day = isoParts(entry.date).d;
    var wd = WEEKDAYS_SHORT[weekdayIndex(entry.date)] || '';
    var meta = sessionMeta(entry);
    var attrs = (run || str)
      ? ' data-run-id="' + esc(entry.id) + '" data-workout-type="' + esc(entry.type || '') + '" tabindex="0" role="group" aria-label="' + esc(entry.name || entry.type || 'Session') + ', open details"'
      : '';
    var feel = '';
    if (!missed && !skipped && entry.id && String(entry.id).indexOf('plan:') !== 0) {
      var isRun = isRunType(entry) ? '1' : '0';
      var subtype = entry.run_subtype || inferSubtype(entry);
      var rpe = entry.session_effort != null ? String(entry.session_effort) : '';
      feel = '<span class="rv-list-feel" data-feel-id="' + esc(entry.id) +
        '" data-is-run="' + isRun +
        '" data-run-subtype="' + esc(subtype) +
        '" data-rpe="' + esc(rpe) + '"></span>';
    }
    // #2132: strength rows carry the static strength type pill where run rows have theirs.
    var strPill = (str && feel) ? '<span class="rv-tag-pill rv-tag-pill--type rv-tag-pill--strength" data-strength-type-pill>Strength</span>' : '';
    var tssBlock;
    if (skipped) {
      tssBlock = '<span class="rv-session-tss-block"><span class="rv-skip-label">' + esc(skipLabelText(entry)) + '</span>' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-plan-unskip="' + esc(planIdOf(entry)) + '" data-week="' + esc(mondayISO(entry.date)) + '">Unskip</button></span>';
    } else if (missed) {
      var pid = (entry.plan_match && entry.plan_match.planned_id) || String(entry.id).replace('plan:', '');
      tssBlock =
        '<div class="rv-missed-actions">' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-log-late="' + esc(pid) + '">Log it late</button>' +
        '<select class="rv-skip-reason" data-skip-reason="' + esc(pid) + '" aria-label="Skip reason">' +
        '<option value="">Reason (optional)</option><option value="sick">Sick</option>' +
        '<option value="travel">Travel</option><option value="coach_changed">Coach changed it</option>' +
        '<option value="other">Other</option></select>' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-plan-skip="' + esc(pid) + '">Skip</button>' +
        '</div><span class="rv-session-tss-block" aria-hidden="true"></span>';
    } else {
      tssBlock =
        '<span class="rv-session-tss-block"><span class="rv-session-tss">' +
        (entry.tss != null ? Math.max(0, Math.round(entry.tss)) + ' <span class="rv-session-tss-unit">TSS</span>' : (str ? '<span class="rv-session-tss-unit">needs RPE</span>' : '')) +
        '</span></span>';
    }
    return (
      '<div class="' + rowCls + '"' + attrs + ' data-day="' + esc(entry.date) + '">' +
      '<span class="rv-session-date"><span class="rv-session-day">' + esc(String(day)) + '</span><span class="rv-session-wd">' + esc(wd) + '</span></span>' +
      '<div class="rv-session-main">' +
      '<div class="rv-session-title-row"><strong class="rv-session-title">' + esc(entry.display_name || entry.title || 'Session') + '</strong>' + badgeChips(entry, roll) + '</div>' +
      (entry.display_subtitle ? '<div class="rv-session-note">' + esc(entry.display_subtitle) + '</div>' : '') +
      (meta ? '<div class="rv-session-metrics">' + meta + '</div>' : '') +
      planNoteLine(entry) +
      '</div><div class="rv-session-right">' + strPill + feel + tssBlock + '</div></div>'
    );
  }

  function fmtSignedDelta(n) {
    var v = Math.round(Number(n) || 0);
    if (v > 0) return '+' + v;
    if (v < 0) return '\u2212' + Math.abs(v);
    return '0';
  }

  function weekBarHtml(roll, entries, opts) {
    opts = opts || {};
    var ws = roll.week_start;
    var we = roll.week_end || weekEndISO(ws);
    var today = todayISO();
    var thisMon = mondayISO(today);
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    var lastMon = add ? add(thisMon, -7) : thisMon;
    var isCurrent = ws === thisMon;
    var isLast = ws === lastMon;
    var logged = (entries || []).filter(isLogged);
    var emptyCurrent = isCurrent && !logged.length;
    var tss = Number(roll.tss_total) || 0;
    var tssCls = 'rv-log-wkbar-big';
    if (emptyCurrent) tssCls += ' rv-log-wkbar-big--empty';
    var phase = phaseLabel(roll.phase);
    var races = knownRaces(roll).filter(function (r) {
      return r.race_date && r.race_date >= ws && r.race_date <= we;
    });
    var raceName = races.length ? races[0].name : '';
    var sub = [];
    if (isCurrent) sub.push('This week');
    else if (isLast) sub.push('Last week');
    if (phase) sub.push(esc(phase));
    if (raceName) sub.push(esc(raceName) + ' week');
    var planned = headerPlannedTss(roll, entries);
    var plannedCount = (entries || []).filter(function (e) { return !isLogged(e); }).length;
    if (emptyCurrent) {
      if (plannedCount) sub.push(plannedCount + ' planned, nothing logged yet');
      else sub.push('nothing logged yet');
    } else {
      var sc = roll.session_count != null ? Number(roll.session_count) : logged.length;
      if (sc) sub.push(sc + (sc === 1 ? ' session' : ' sessions'));
    }
    // #2133: done training only; the race is shown separately and only while it is still ahead.
    var trainDone = Math.max(0, (Number(roll.tss_total) || 0) - (Number(roll.tss_race) || 0));
    var raceAhead = 0;
    (roll.race_items || []).forEach(function (r) {
      if (r.tss == null || r.tss_source === 'logged' || !r.race_date || r.race_date < today) return;
      raceAhead += Number(r.tss) || 0;
    });
    if (!(roll.race_items || []).length && we >= today) raceAhead = Math.max(0, Number(roll.race_planned_tss) || 0);
    if (raceAhead > 0) {
      sub.push('done ' + Math.round(trainDone) + ' \u00b7 race ahead ' + Math.round(raceAhead));
    } else if ((isCurrent || ws > thisMon) && planned > 0 && !emptyCurrent) {
      sub.push('planned ' + Math.round(planned));
    }
    var kmHtml = '';
    if (!emptyCurrent && roll.distance_km) {
      kmHtml = '<div class="rv-log-wkbar-stat"><span class="rv-log-wkbar-mid">' +
        esc(Number(roll.distance_km).toFixed(1)) +
        '</span><span class="rv-log-wkbar-unit">km</span></div>';
    }
    var cls = 'rv-log-wkbar' + (emptyCurrent ? ' rv-log-wkbar--empty' : '');
    var title = isCurrent ? 'This week' : (isLast ? 'Last week' : '');
    var km = Number(roll.distance_km) || 0;
    var totals = emptyCurrent
      ? '<span class="rv-log-wkbar-sub">' + (plannedCount ? plannedCount + ' planned, nothing logged yet' : 'nothing logged yet') + '</span>'
      : '<span class="rv-log-wkbar-sub"><b class="rv-log-wkbar-mid">' + Math.round(tss) + '</b> TSS' +
        (km ? ' \u00b7 <b class="rv-log-wkbar-mid">' + esc(km.toFixed(1)) + '</b> km' : '') + '</span>';
    var inner =
      '<span class="rv-log-wkbar-left">' + (title ? '<b class="rv-log-wkbar-title">' + title + '</b>' : '') +
      '<span class="rv-log-wkbar-range">' + esc(fmtWeekRange(ws, we)) + '</span></span>' + totals;
    if (opts.collapsed) {
      return '<button type="button" class="' + cls + ' rv-week-collapsed" aria-expanded="false" data-expand-week="' + esc(ws) + '">' + inner + '</button>';
    }
    return '<div class="' + cls + '">' + inner + '</div>';
  }

  function plannedEmptyCard(entries) {
    var counts = { run: 0, mobility: 0, race: 0, strength: 0, plyo: 0 };
    entries.forEach(function (e) {
      var t = (e.type || '').toLowerCase();
      if (t.indexOf('race') >= 0) counts.race += 1;
      else if (t.indexOf('mobility') >= 0) counts.mobility += 1;
      else if (t.indexOf('plyo') >= 0) counts.plyo += 1;
      else if (t.indexOf('strength') >= 0 || t.indexOf('lift') >= 0) counts.strength += 1;
      else counts.run += 1;
    });
    var chips = [];
    if (counts.run) chips.push('<span class="rv-chip rv-chip--who">' + counts.run + ' RUN</span>');
    if (counts.mobility) chips.push('<span class="rv-chip rv-chip--who-support">' + counts.mobility + ' MOBILITY</span>');
    if (counts.plyo) chips.push('<span class="rv-chip rv-chip--who-support">' + counts.plyo + ' PLYO</span>');
    if (counts.strength) chips.push('<span class="rv-chip rv-chip--who-support">' + counts.strength + ' STRENGTH</span>');
    if (counts.race) chips.push('<span class="rv-chip rv-chip--who-race">RACE</span>');
    return (
      '<div class="rv-planned-empty">' +
      '<span class="rv-chart-sub">' + entries.length + ' planned sessions, nothing logged yet</span>' +
      '<span class="rv-planned-empty-chips">' + chips.join('') + '</span>' +
      '<a class="rv-week-plan-link" href="/v2/training/plan">open in Plan</a></div>'
    );
  }

  function paintList() {
    state.entriesByPlanId = {};
    var el = document.getElementById('v2-list-body');
    if (!el) return;
    var weeks = (state.chartWeeks || []).slice().sort(function (a, b) {
      return (b.week_start || '').localeCompare(a.week_start || '');
    });
    if (!weeks.length) {
      var cachedKeys = Object.keys(state.weekCache);
      weeks = cachedKeys.sort().reverse().map(function (ws) {
        return state.rollupsByWeek[ws] || { week_start: ws, week_end: weekEndISO(ws) };
      });
    }
    var newest = newestTwoMondays();
    var maxTssView = 0;
    weeks.forEach(function (w) { maxTssView = Math.max(maxTssView, Number(w.tss_total) || 0); });
    var searching = !!state.search;
    if (searching) {
      weeks = (state.searchWeeks || []).slice().sort(function (a, b) {
        return (b.week_start || '').localeCompare(a.week_start || '');
      });
    }
    state.runIds = [];
    var loggedCount = 0;
    var today = todayISO();
    var highlightId = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (e.row_kind === 'missed_plan') {
          var pid = (e.plan_match && e.plan_match.planned_id) || String(e.id || '').replace('plan:', '');
          if (pid) state.entriesByPlanId[pid] = e;
        }
        if (isLogged(e)) {
          loggedCount += 1;
          if (e.date === today && highlightId == null) highlightId = e.id;
          if (highlightId == null) highlightId = e.id;
        }
        if (typeMatches(e) && isLogged(e) && isRunType(e)) state.runIds.push(String(e.id));
      });
    });
    paintSubtitle(loggedCount);
    var html = [];
    var shown = 0;
    weeks.forEach(function (roll, idx) {
      var ws = roll.week_start;
      var we = roll.week_end || weekEndISO(ws);
      var cache = state.weekCache[ws] || { loaded: false, entries: [], error: null };
      var entries = (cache.entries || []).filter(function (e) {
        if (!typeMatches(e)) return false;
        if (state.search && (e.title || '').toLowerCase().indexOf(state.search.toLowerCase()) < 0) return false;
        return true;
      });
      var expanded = searching || !!state.expandedWeeks[ws] || newest.indexOf(ws) !== -1;
      html.push('<section class="rv-week-block" id="week-' + esc(ws) + '" tabindex="-1">');
      html.push(weekBarHtml(roll, entries, { collapsed: !expanded, maxTss: maxTssView }));
      if (!expanded) {
        html.push('</section>');
        shown += 1;
        return;
      }
      if (state.weekInflight[ws] && !cache.loaded) {
        html.push('<p class="rv-section-state">Loading week…</p>');
      } else if (cache.error) {
        html.push(
          '<p class="rv-section-state" role="alert">Could not load this week. ' +
          '<button type="button" class="rv-btn rv-btn--secondary" data-retry-week="' + esc(ws) + '">Retry</button></p>'
        );
      } else {
        var logged = entries.filter(isLogged);
        var thisMon = mondayISO(todayISO());
        var emptyCurrent = ws === thisMon && !logged.length;
        if (emptyCurrent) {
          /* grey bar in weekBarHtml replaces the dashed planned-sessions card */
        } else if (logged.length) {
          var openAll = true;
          var visible = openAll ? entries : entries.slice(0, 3);
          html.push('<div class="rv-week-body"><div class="rv-week-sessions">');
          visible.forEach(function (entry) {
            html.push(renderSessionRow(entry, entry.id === highlightId, roll));
          });
          if (!openAll) {
            var rest = entries.slice(3);
            var restTss = 0;
            var restKm = 0;
            rest.forEach(function (e) {
              restTss += Number(e.tss) || 0;
              restKm += Number(e.distance_km) || 0;
            });
            html.push(
              '<button type="button" class="rv-week-more" data-week-more="' + esc(ws) + '">' +
              '<span>' + rest.length + ' more sessions this week</span>' +
              '<span class="rv-week-more-meta">' + Math.round(restTss) + ' TSS' +
              (restKm ? ' · ' + restKm.toFixed(1) + ' km' : '') + ' ›</span></button>'
            );
          }
          html.push('</div></div>');
        }
      }
      var skippedRows = (cache.skipped || []).filter(function (e) { return typeMatches(e); });
      if (!cache.error && skippedRows.length) {
        html.push('<div class="rv-week-skipped"><button type="button" class="rv-week-plan-link" aria-expanded="' + (state.openSkipped[ws] ? 'true' : 'false') +
          '" data-show-skipped="' + esc(ws) + '">' + skippedRows.length + ' skipped \u00b7 ' + (state.openSkipped[ws] ? 'hide' : 'show') + '</button>');
        if (state.openSkipped[ws]) {
          skippedRows.forEach(function (e) { html.push(renderSessionRow(e, false, roll)); });
        }
        html.push('</div>');
      }
      html.push('</section>');
      shown += 1;
      if (state.range === 'all' && !searching && idx === weeks.length - 1) {
        html.push('<div class="rv-older-sentinel" data-load-older-month="1" aria-hidden="true"></div>');
      }
    });
    if (!shown && !state.listReady) {
      sectionLoading(el, 'Loading sessions…');
      return;
    }
    if (!shown) {
      var inUse = filterLabels();
      var empty = inUse.length ? 'No sessions match ' + esc(inUse.join(' · ')) + '.' : 'No sessions match these filters.';
      el.innerHTML = window.RvWords.empty(empty, '<button type="button" class="rv-btn rv-btn--secondary" id="v2-clear-filters">Clear filters</button>');
      var clr = document.getElementById('v2-clear-filters');
      if (clr) clr.onclick = function () {
        state.filter = 'all';
        state.search = '';
        state.searchWeeks = [];
        writeQuery();
        renderFilters();
        paintList();
        if (state.monthLoaded) loadMonth();
      };
      return;
    }
    el.innerHTML = html.join('');
    el.querySelectorAll('[data-feel-id]').forEach(mountFeelHost);
    el.querySelectorAll('[data-plan-skip]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        var pid = btn.getAttribute('data-plan-skip');
        var sel = el.querySelector('[data-skip-reason="' + pid + '"]');
        var reason = sel && sel.value ? sel.value : null;
        csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason: reason }),
        })
          .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
          .then(function () {
            var prior = state.entriesByPlanId[pid];
            var ws = applySkipInPlace(pid);
            if (ws) refreshWeekRollup(ws);
            else paintList();
            toastUndo('Skipped planned session', function () {
              unskipPlanned(pid, ws);
            });
            loadMonth();
          })
          .catch(function () { toast('Could not skip session'); });
      });
    });
    el.querySelectorAll('[data-plan-unskip]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        unskipPlanned(btn.getAttribute('data-plan-unskip'), btn.getAttribute('data-week'));
      });
    });
    el.querySelectorAll('[data-show-skipped]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var k = btn.getAttribute('data-show-skipped');
        state.openSkipped[k] = !state.openSkipped[k];
        paintList();
      });
    });
    el.querySelectorAll('[data-log-late]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        var pid = btn.getAttribute('data-log-late');
        var row = btn.closest('.rv-session-row');
        var entry = findEntryByPlanId(pid);
        logItLate(pid, entry, row);
      });
    });
    el.querySelectorAll('[data-week-more]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.openWeeks[btn.getAttribute('data-week-more')] = true;
        paintList();
      });
    });
    el.querySelectorAll('[data-expand-week]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        expandWeek(btn.getAttribute('data-expand-week'), false);
      });
    });
    el.querySelectorAll('[data-retry-week]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        fetchWeek(btn.getAttribute('data-retry-week'), { force: true });
      });
    });
    bindWeekObserver(el);
    el.querySelectorAll('[data-run-id]').forEach(function (row) {
      function open(e) {
        if (e && e.target && e.target.closest && e.target.closest('.rv-list-feel, .rv-tag-menu')) return;
        var id = row.getAttribute('data-run-id');
        var wt = row.getAttribute('data-workout-type') || '';
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: id, kind: wt, runIds: state.runIds, onSaved: function () { loadList(true); } });
      }
      row.addEventListener('click', open);
      row.addEventListener('keydown', function (ev) {
        if (ev.target && ev.target.closest && ev.target.closest('.rv-list-feel, .rv-tag-menu')) return;
        if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); open(ev); }
      });
    });
  }

  var FILTERS = [
    ['all', 'All', null],
    ['easy', 'Easy, long', 'easy'],
    ['quality', 'Quality', 'quality'],
    ['strength', 'Strength', 'strength'],
    ['race', 'Races', 'race'],
    ['missed', 'Missed', 'missed']
  ];
  function filterLabels() {
    var out = [];
    FILTERS.forEach(function (f) { if (f[0] === state.filter && f[0] !== 'all') out.push(f[1]); });
    if (state.search) out.push('“' + state.search + '”');
    return out;
  }
  function renderFilters() {
    var el = document.getElementById('v2-list-filters');
    if (!el) return;
    el.innerHTML =
      '<div class="rv-chip-row rv-list-filter-chips">' + FILTERS.map(function (f) {
        var on = state.filter === f[0] ? ' is-on' : '';
        var dot = f[2] ? '<i class="rv-type-dot rv-type-dot--' + f[2] + '" aria-hidden="true"></i>' : '';
        return '<button type="button" class="rv-chip' + on + '" data-filter="' + f[0] + '" aria-pressed="' + (on ? 'true' : 'false') + '">' + dot + f[1] + '</button>';
      }).join('') + '</div>' +
      '<button type="button" class="rv-btn rv-btn--icon rv-list-search-btn" id="v2-search-open" aria-label="Search sessions" aria-expanded="' + (state.search ? 'true' : 'false') + '" aria-controls="v2-search"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/></svg></button>' +
      '<div class="rv-list-filter-tools' + (state.search ? ' is-open' : '') + '">' +
      '<label class="sr-only" for="v2-search">Search sessions</label>' +
      '<input type="search" class="rv-input rv-list-search" id="v2-search" placeholder="Search sessions" value="' + esc(state.search) + '"/>' +
      '<label class="sr-only" for="v2-range">Date range</label>' +
      '<select id="v2-range" class="rv-input rv-list-range"><option value="8w">Last 8 weeks</option>' +
      (state.blockStart ? '<option value="block">This block</option>' : '') +
      '<option value="all">All time</option></select></div>';
    var rangeEl = document.getElementById('v2-range');
    if (state.range === 'block' && !state.blockStart) state.range = '8w';
    rangeEl.value = state.range;
    var sOpen = document.getElementById('v2-search-open');
    sOpen.addEventListener('click', function () {
      var tools = el.querySelector('.rv-list-filter-tools');
      var on = tools.classList.toggle('is-open');
      sOpen.setAttribute('aria-expanded', on ? 'true' : 'false');
      if (on) document.getElementById('v2-search').focus();
    });
    el.querySelectorAll('[data-filter]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        state.filter = btn.getAttribute('data-filter');
        writeQuery();
        renderFilters();
        paintList();
        if (state.monthLoaded) loadMonth();
      });
    });
    document.getElementById('v2-search').addEventListener('input', function (ev) {
      var val = ev.target.value;
      if (searchTimer) clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        state.search = val.trim();
        writeQuery();
        runSearch();
        if (state.monthLoaded) loadMonth();
      }, 300);
    });
    document.getElementById('v2-range').addEventListener('change', function (ev) {
      state.range = ev.target.value;
      writeQuery();
      applyRange();
    });
  }

  function weekEndISO(ws) {
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    return add ? add(ws, 6) : ws;
  }

  function flattenWeekEntries(data) {
    var out = [];
    (data.weeks || []).forEach(function (wk) {
      (wk.entries || []).forEach(function (e) { out.push(e); });
    });
    return out;
  }

  function flattenWeekSkipped(data) {
    var out = [];
    (data.weeks || []).forEach(function (wk) {
      (wk.skipped || []).forEach(function (e) { out.push(e); });
    });
    return out;
  }

  function planIdOf(e) {
    return (e.plan_match && e.plan_match.planned_id) || e.planned_id || String(e.id || '').replace('plan:', '');
  }

  function applyLogPayload(data, expectedMondays) {
    (data.weeks || []).forEach(function (wk) {
      if (!wk.week_start) return;
      state.weekCache[wk.week_start] = { loaded: true, entries: wk.entries || [], skipped: wk.skipped || [], error: null };
    });
    (expectedMondays || []).forEach(function (ws) {
      if (!state.weekCache[ws] || !state.weekCache[ws].loaded) {
        state.weekCache[ws] = { loaded: true, entries: [], error: null };
      }
    });
  }

  function bindWeekObserver(root) {
    if (weekObserver) {
      weekObserver.disconnect();
      weekObserver = null;
    }
    if (!root || typeof IntersectionObserver === 'undefined') return;
    weekObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        if (en.target.getAttribute('data-load-older-month')) {
          loadOlderAllMonth();
          return;
        }
        var ws = en.target.getAttribute('data-expand-week');
        if (ws) expandWeek(ws, false);
      });
    }, { rootMargin: '200px' });
    root.querySelectorAll('[data-expand-week]').forEach(function (btn) {
      weekObserver.observe(btn);
    });
    root.querySelectorAll('[data-load-older-month]').forEach(function (node) {
      weekObserver.observe(node);
    });
  }

  // #2350: one mount for the row's type/RPE tags; a change also tells the review card, Home and Week board.
  function mountFeelHost(host) {
    var tagsApi = window.V2SessionTags || window.V2FeelButtons;
    if (!tagsApi) return;
    tagsApi.mount(host, {
      workoutId: host.getAttribute('data-feel-id'),
      isRun: host.getAttribute('data-is-run') === '1',
      runSubtype: host.getAttribute('data-run-subtype') || null,
      rpe: host.getAttribute('data-rpe'),
      onChange: function (next) {
        var id = host.getAttribute('data-feel-id');
        if (!next) return;
        if (next.field === 'run_subtype') applySubtypeInPlace(id, next.runSubtype);
        if (next.field === 'session_effort') applyRpeInPlace(id, next.rpe, { tss: next.tss });
        try {
          window.dispatchEvent(new CustomEvent('review:changed', { detail: {
            id: id, source: 'row', field: next.field, run_subtype: next.runSubtype, session_effort: next.rpe, tss: next.tss,
          } }));
        } catch (e) { /* ignore */ }
      },
    });
  }

  // #2350: the review card saved a field; update just that row and its week header, no month reload.
  window.addEventListener('review:changed', function (ev) {
    var d = ev && ev.detail;
    if (!d || d.source !== 'card' || !d.id) return;
    var hitWs = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) !== String(d.id)) return;
        hitWs = ws;
        if (d.field === 'run_subtype') e.run_subtype = d.run_subtype;
        if (d.field === 'session_effort') { e.session_effort = d.session_effort; if (d.tss != null) e.tss = d.tss; }
      });
    });
    var row = document.querySelector('.rv-session-row[data-run-id="' + d.id + '"]');
    var host = row && row.querySelector('.rv-list-feel');
    if (host) {
      if (d.field === 'run_subtype') host.setAttribute('data-run-subtype', d.run_subtype || '');
      if (d.field === 'session_effort') host.setAttribute('data-rpe', d.session_effort == null ? '' : String(d.session_effort));
      if (d.field === 'run_subtype' || d.field === 'session_effort') mountFeelHost(host);
    }
    if (d.tss != null) updateRowTssAndShare(d.id, d.tss, hitWs);
    if (row) {
      row.classList.add('rv-session-row--flash');
      setTimeout(function () { row.classList.remove('rv-session-row--flash'); }, 1200);
    }
    if (d.field === 'plan' && hitWs) fetchWeek(hitWs, { force: true }); // one week, not the month; plan label comes from the server
    if (hitWs && d.tss != null) refreshWeekRollup(hitWs);
  });

  function applyFeelInPlace(workoutId, feeling) {
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) === String(workoutId)) e.feeling = feeling;
      });
    });
  }

  function applySubtypeInPlace(workoutId, subtype) {
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) === String(workoutId)) e.run_subtype = subtype;
      });
    });
    var host = document.querySelector('.rv-list-feel[data-feel-id="' + workoutId + '"]');
    if (host) host.setAttribute('data-run-subtype', subtype || '');
  }

  function applyRpeInPlace(workoutId, rpe, extra) {
    extra = extra || {};
    var hitWs = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      (state.weekCache[ws].entries || []).forEach(function (e) {
        if (String(e.id) !== String(workoutId)) return;
        e.session_effort = rpe;
        if (extra.tss != null) e.tss = extra.tss;
        hitWs = ws;
      });
    });
    var host = document.querySelector('.rv-list-feel[data-feel-id="' + workoutId + '"]');
    if (host) host.setAttribute('data-rpe', rpe == null ? '' : String(rpe));
    if (extra.tss != null) updateRowTssAndShare(workoutId, extra.tss, hitWs);
    if (extra.tss != null && hitWs) refreshWeekRollup(hitWs);
  }

  function updateRowTssAndShare(workoutId, tss, ws) {
    var row = document.querySelector('.rv-session-row[data-run-id="' + workoutId + '"]');
    if (!row) return;
    var tssEl = row.querySelector('.rv-session-tss');
    if (tssEl) tssEl.textContent = String(Math.round(Number(tss)));
    var weekTss = Number((state.rollupsByWeek[ws] || {}).tss_total) || 0;
    if (weekTss <= 0) return;
    var pct = Math.round((Number(tss) / weekTss) * 100);
    var fill = row.querySelector('.rv-session-share-fill');
    var shareEl = row.querySelector('.rv-session-share');
    if (fill) fill.style.width = pct + '%';
    if (shareEl) shareEl.title = pct + '% share of week';
  }

  // #2081: one unskip path for the toast Undo and the inline Unskip button;
  // refetches the week and the calendar so every screen updates without a reload.
  function unskipPlanned(pid, ws) {
    return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/unskip', { method: 'POST', credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error(); })
      .then(function () {
        var p = ws ? fetchWeek(ws, { force: true }) : Promise.resolve();
        refreshWeekRollup(ws);
        loadMonth();
        return p;
      })
      .catch(function () { toast('Could not unskip session'); });
  }

  function applySkipInPlace(plannedId) {
    var hit = null;
    Object.keys(state.weekCache).forEach(function (ws) {
      var cache = state.weekCache[ws];
      if (!cache || !cache.entries) return;
      cache.entries = cache.entries.filter(function (e) {
        if (String(planIdOf(e)) === String(plannedId)) {
          hit = ws;
          // #2081: moves to the week's skipped list — never carries a Matched chip.
          cache.skipped = (cache.skipped || []).concat([Object.assign({}, e, { row_kind: 'skipped_plan', plan_match: null, planned_id: String(plannedId) })]);
          return false;
        }
        return true;
      });
    });
    delete state.entriesByPlanId[plannedId];
    paintList();
    return hit;
  }

  function refreshWeekRollup(ws) {
    if (!ws) return;
    var seq = (state.weekRollupSeq[ws] || 0) + 1;
    state.weekRollupSeq[ws] = seq;
    var ctrl = new AbortController();
    fetch('/api/weekly-rollup?week_start=' + encodeURIComponent(ws), { signal: ctrl.signal, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('rollup'); return r.json(); })
      .then(function (row) {
        if (seq !== state.weekRollupSeq[ws]) return;
        var prevDelta = (state.rollupsByWeek[ws] || {}).tss_delta_prev;
        if (row.tss_delta_prev == null && prevDelta != null) row.tss_delta_prev = prevDelta;
        state.rollupsByWeek[ws] = row;
        var found = false;
        state.chartWeeks = (state.chartWeeks || []).map(function (w) {
          if (w.week_start === ws) { found = true; return row; }
          return w;
        });
        if (!found) state.chartWeeks.push(row);
        drawChart(state.chartWeeks.slice());
        paintList();
      })
      .catch(function (err) {
        if (err && err.name === 'AbortError') return;
      });
  }

  function inferSubtype(entry) {
    if (entry.run_subtype) return entry.run_subtype;
    var t = String(entry.type || entry.workout_type || '').toLowerCase();
    var n = String(entry.title || entry.name || '').toLowerCase();
    if (t.indexOf('strength') >= 0) return 'strength';
    if (t.indexOf('plyo') >= 0) return 'plyo';
    if (/long/.test(n) || t.indexOf('long') >= 0) return 'longrun';
    if (/tempo/.test(n)) return 'tempo';
    if (/interval/.test(n)) return 'interval';
    if (/easy/.test(n)) return 'easy';
    if (t.indexOf('race') >= 0) return 'race';
    return '';
  }

  function fetchInitialWeeks(opts) {
    opts = opts || {};
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    var thisMon = mondayISO(todayISO());
    var mondays = newestTwoMondays();
    if (add) {
      mondays = [];
      for (var i = 0; i < 9; i++) mondays.push(add(thisMon, -7 * i));
    }
    newestTwoMondays().forEach(function (ws) { state.expandedWeeks[ws] = true; });
    var from = mondays[mondays.length - 1];
    var to = todayISO();
    var inflightKey = '_initial';
    var seq = ++state.listSeq;
    if (!opts.force && mondays.every(function (ws) {
      return state.weekCache[ws] && state.weekCache[ws].loaded;
    })) {
      paintList();
      return Promise.resolve();
    }
    if (!opts.force && state.weekInflight[inflightKey]) return state.weekInflight[inflightKey];
    if (state.weekInflight[inflightKey] && state.weekInflight[inflightKey].abort) {
      try { state.weekInflight[inflightKey].abort(); } catch (e) { /* ignore */ }
    }
    var ctrl = new AbortController();
    var url = '/api/training-log?from=' + encodeURIComponent(from) + '&to=' + encodeURIComponent(to) + '&include_plan=1';
    var p = fetch(url, { signal: ctrl.signal, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('list'); return r.json(); })
      .then(function (data) {
        if (seq !== state.listSeq) return;
        applyLogPayload(data, mondays);
        delete state.weekInflight[inflightKey];
        paintList();
      })
      .catch(function (err) {
        if (state.weekInflight[inflightKey] === p) delete state.weekInflight[inflightKey];
        if (err && err.name === 'AbortError') return;
        if (seq !== state.listSeq) return;
        mondays.forEach(function (ws) {
          state.weekCache[ws] = { loaded: false, entries: [], error: true };
        });
        paintList();
      });
    p.abort = function () { ctrl.abort(); };
    state.weekInflight[inflightKey] = p;
    paintList();
    return p;
  }

  function fetchWeek(ws, opts) {
    opts = opts || {};
    if (state.weekCache[ws] && state.weekCache[ws].loaded && !opts.force) {
      return Promise.resolve(state.weekCache[ws]);
    }
    if (state.weekInflight[ws] && !opts.force) return state.weekInflight[ws];
    if (state.weekInflight[ws] && state.weekInflight[ws].abort) {
      try { state.weekInflight[ws].abort(); } catch (e) { /* ignore */ }
    }
    var ctrl = new AbortController();
    var we = weekEndISO(ws);
    var url = '/api/training-log?from=' + encodeURIComponent(ws) + '&to=' + encodeURIComponent(we) + '&include_plan=1';
    state.weekCache[ws] = state.weekCache[ws] || { loaded: false, entries: [], error: null };
    state.weekCache[ws].error = null;
    var p = fetch(url, { signal: ctrl.signal, credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('list'); return r.json(); })
      .then(function (data) {
        if (state.weekInflight[ws] !== p) return;
        state.weekCache[ws] = { loaded: true, entries: flattenWeekEntries(data), skipped: flattenWeekSkipped(data), error: null };
        delete state.weekInflight[ws];
        paintList();
        return state.weekCache[ws];
      })
      .catch(function (err) {
        if (state.weekInflight[ws] === p) delete state.weekInflight[ws];
        if (err && err.name === 'AbortError') return;
        state.weekCache[ws] = { loaded: false, entries: [], error: true };
        paintList();
      });
    p.abort = function () { ctrl.abort(); };
    state.weekInflight[ws] = p;
    paintList();
    return p;
  }

  function expandWeek(ws, scroll) {
    state.expandedWeeks[ws] = true;
    fetchWeek(ws).then(function () {
      if (!scroll) return;
      var target = document.getElementById('week-' + ws);
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        target.focus();
      }
    });
    paintList();
  }

  function loadList(force) {
    var el = document.getElementById('v2-list-body');
    if (!el) return Promise.resolve();
    return fetchInitialWeeks({ force: !!force });
  }

  function searchBounds() {
    var end = todayISO();
    var add = window.AppCommon && window.AppCommon.addDaysISO;
    if (state.range === 'block' && state.blockStart) return { from: state.blockStart, to: end };
    if (state.range === 'all') return { from: add ? add(end, -365) : end, to: end };
    return { from: add ? add(mondayISO(end), -7 * 8) : end, to: end };
  }

  function runSearch() {
    if (!state.search) {
      state.searchWeeks = [];
      paintList();
      return;
    }
    var b = searchBounds();
    var seq = ++state.listSeq;
    var url = '/api/training-log?from=' + encodeURIComponent(b.from) +
      '&to=' + encodeURIComponent(b.to) +
      '&search=' + encodeURIComponent(state.search) +
      '&include_plan=1';
    fetch(url, { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('search'); return r.json(); })
      .then(function (data) {
        if (seq !== state.listSeq) return;
        state.searchWeeks = data.weeks || [];
        applyLogPayload(data, null);
        (state.searchWeeks || []).forEach(function (wk) {
          if (wk.week_start) state.expandedWeeks[wk.week_start] = true;
        });
        paintList();
      })
      .catch(function () {
        if (seq !== state.listSeq) return;
        state.searchWeeks = [];
        paintList();
      });
  }

  function mergeRollupWeeks(weeks) {
    (weeks || []).forEach(function (w) {
      if (!w || !w.week_start) return;
      state.rollupsByWeek[w.week_start] = w;
      var found = false;
      state.chartWeeks = (state.chartWeeks || []).map(function (cur) {
        if (cur.week_start === w.week_start) { found = true; return w; }
        return cur;
      });
      if (!found) state.chartWeeks.push(w);
    });
  }

  function monthBounds(ym) {
    var start = ym + '-01';
    var parts = ym.split('-');
    var lastDay = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10), 0).getDate();
    var end = ym + '-' + (lastDay < 10 ? '0' : '') + lastDay;
    var today = todayISO();
    if (end > today) end = today;
    return { from: mondayISO(start), to: end };
  }

  function prevMonth(ym) {
    var parts = ym.split('-');
    var d = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 2, 1);
    var m = d.getMonth() + 1;
    return d.getFullYear() + '-' + (m < 10 ? '0' : '') + m;
  }

  function loadOlderAllMonth() {
    if (state.range !== 'all' || state.search || state.allLoading) return;
    var cursor = state.allCursor || todayISO().slice(0, 7);
    var next = prevMonth(cursor);
    state.allLoading = true;
    var b = monthBounds(next);
    fetch('/api/weekly-rollup?from=' + encodeURIComponent(b.from) + '&to=' + encodeURIComponent(b.to), { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('month'); return r.json(); })
      .then(function (data) {
        state.allCursor = next;
        mergeRollupWeeks(data.weeks || []);
        state.allLoading = false;
        paintList();
      })
      .catch(function () { state.allLoading = false; });
  }

  function applyRange() {
    if (state.search) {
      runSearch();
      return;
    }
    if (state.range === 'all') {
      var oldest = (state.chartWeeks || []).reduce(function (acc, w) {
        if (!w.week_start) return acc;
        return !acc || w.week_start < acc ? w.week_start : acc;
      }, null);
      state.allCursor = (oldest || todayISO()).slice(0, 7);
    } else if (state.range === 'block' && state.blockStart) {
      fetch('/api/weekly-rollup?from=' + encodeURIComponent(state.blockStart) + '&to=' + encodeURIComponent(todayISO()), { credentials: 'same-origin' })
        .then(function (r) { if (!r.ok) throw new Error('block'); return r.json(); })
        .then(function (data) {
          mergeRollupWeeks(data.weeks || []);
          paintList();
        })
        .catch(function () { paintList(); });
    }
    loadList();
  }

  function toast(msg) {
    var t = document.getElementById('v2-toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('is-visible');
    setTimeout(function () { t.classList.remove('is-visible'); }, 2800);
  }

  // Toast with an Undo button, visible for 8 s (#2052).
  function toastUndo(msg, onUndo) {
    var t = document.getElementById('v2-toast');
    if (!t) return;
    t.textContent = msg + ' ';
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'rv-btn rv-btn--secondary rv-btn--sm';
    b.textContent = 'Undo';
    b.addEventListener('click', function () { t.classList.remove('is-visible'); onUndo(); });
    t.appendChild(b);
    t.classList.add('is-visible');
    setTimeout(function () { t.classList.remove('is-visible'); }, 8000);
  }

  function markRefreshing(on) {
    ["v2-month-section", "v2-list-section"].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      el.classList.toggle("is-refreshing", on);
      if (on) el.setAttribute("aria-busy", "true");
      else el.removeAttribute("aria-busy");
    });
  }
  function refreshAll() {
    if (window.V2SessionDrawer && window.V2SessionDrawer.clearLookups) window.V2SessionDrawer.clearLookups();
    markRefreshing(true);
    if (state.view === 'month') loadMonth();
    loadChart();
    var listed = loadList(true);
    Promise.resolve(listed).then(function () { markRefreshing(false); }, function () { markRefreshing(false); });
  }

  function init() {
    readQuery();
    state.view = 'list';
    applyView();
    if (window.fetchCurrentUser) {
      window.fetchCurrentUser().then(function (u) {
        if (!u || u.id == null) return;
        meId = String(u.id);
        var v = savedView();
        if (v === 'month' || v === 'list') setView(v, false);
      }).catch(function () {});
    }
    document.querySelectorAll('#v2-view-switch [data-view]').forEach(function (b) {
      b.addEventListener('click', function () { setView(b.getAttribute('data-view'), true); });
    });
    var qs = new URLSearchParams(window.location.search);
    var openLog = qs.get('log') === 'strength';
    var openLift = qs.get('lift');
    writeQuery();
    renderFilters();
    paintSubtitle(null);
    if (window.V2SyncToolbar) {
      window.V2SyncToolbar.mount(document.getElementById('v2-sync-toolbar'), { onRefresh: refreshAll });
    }
    refreshAll();
    if (state.search) runSearch();
    window.addEventListener('v2:log-refresh', refreshAll);
    window.V2TrainingLogReload = refreshAll;
    if (openLog && window.V2StrengthDrawer) {
      if (openLift) {
        // #2088: Status "Log a lift" opens the editor with that lift pre-added, dated today.
        window.V2StrengthDrawer.openEdit(null, {
          name: 'Strength session',
          workout_date: window.AppCommon.todayISO(),
          session_effort: 7,
          duration_seconds: 52 * 60,
          exercises_json: [{ name: openLift, sets: [{ reps: '', kg: '', rest: '' }] }],
        });
      } else {
        window.V2StrengthDrawer.openEdit(null);
      }
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();
;/* --- /js/v3-log-review.js --- */
/* #2189 Log review panel, design 19f. Queue: GET /api/workouts/review-queue.
   Save: type/RPE via V2SessionTags, then POST /api/workouts/{id}/review with the plan link. */
(function () {
  "use strict";
  var V = window.SessionDrawerView;
  var queue = [];
  var total = 0;
  var done = 0;
  var busy = false;
  var closed = false;
  var bound = false;
  var picker = null; // "plan" | "type" | null
  var cursor = 0;
  var noteOpen = false;
  var RPE = ["#e3f6dc", "#dff3c4", "#e7f0a4", "#f3e98a", "#f6d98a", "#f6c48a", "#f5b08a", "#f49a88", "#f18a86", "#ef7f86"];
  var TYPES = [
    { key: "easy", label: "Easy" },
    { key: "tempo", label: "Tempo" },
    { key: "interval", label: "Intervals" },
    { key: "longrun", label: "Long run" },
    { key: "race", label: "Race" },
  ];

  function esc(s) { return window.AppCommon ? window.AppCommon.escapeHtml(s == null ? "" : s) : String(s == null ? "" : s); }
  function host() { return document.getElementById("v3-log-review"); }
  function reduced() { return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); }
  function isStrength(w) { return (w.kind || "").toLowerCase() === "strength" || /strength|plyo|mobility/i.test(w.type || ""); }
  function send(url, opts) {
    var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
    opts.credentials = "same-origin";
    return f(url, opts);
  }
  function planOf(w) { return w.plan_link || { options: [] }; }
  function choiceOf(w) {
    if (Object.prototype.hasOwnProperty.call(w, "_planChoice")) return w._planChoice;
    var pl = planOf(w);
    if (pl.current_planned_id) return pl.current_planned_id;
    if (pl.suggested_planned_id) return pl.suggested_planned_id;
    return null;
  }
  function optionById(w, id) {
    var opts = planOf(w).options || [];
    for (var i = 0; i < opts.length; i++) if (opts[i].planned_id === id) return opts[i];
    return null;
  }
  function weekHead(pl) {
    function bit(iso) {
      if (!iso || iso.length < 10) return "";
      var months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
      return String(parseInt(iso.slice(8, 10), 10)) + " " + months[parseInt(iso.slice(5, 7), 10) - 1];
    }
    var a = bit(pl.week_start), b = bit(pl.week_end);
    if (a && b && a.slice(-3) === b.slice(-3)) return a.split(" ")[0] + " – " + b;
    return a && b ? a + " – " + b : "";
  }
  function metrics(w) {
    var p = [];
    if (w.km != null) p.push((Math.round(Number(w.km) * 10) / 10).toFixed(1) + " km");
    if (w.duration_seconds && V) p.push(V.fmtDur(w.duration_seconds));
    if (w.km > 0 && w.duration_seconds > 0 && V) p.push(V.fmtPace(w.duration_seconds / Number(w.km)));
    if (w.tss != null) p.push("<b>" + Math.max(0, Math.round(w.tss)) + " TSS</b>");
    return p.join(" · ");
  }
  function typeLabel(w) {
    if (w.race_id) return "Race";
    if (w.run_subtype) {
      var hit = TYPES.filter(function (t) { return t.key === w.run_subtype; })[0];
      return hit ? hit.label : (w.type_label || "Run");
    }
    return w.type_label || (isStrength(w) ? "Strength" : "Run");
  }
  function typeSuggested(w) { return !w.race_id && !!w.inferred_run_subtype && !w.run_subtype; }

  function planChipHtml(w) {
    var pl = planOf(w);
    var choice = choiceOf(w);
    var opt = choice ? optionById(w, choice) : null;
    function pretty(label) {
      var parts = String(label || "").split(" ");
      if (parts[0]) parts[0] = parts[0].charAt(0) + parts[0].slice(1).toLowerCase();
      return parts.join(" ");
    }
    var suggested = !pl.current_planned_id && pl.suggested_planned_id && choice === pl.suggested_planned_id;
    var solid = pl.current_planned_id && choice === pl.current_planned_id;
    if (!opt) {
      return '<button type="button" class="lr-chip lr-chip--neutral" id="lr-plan" aria-haspopup="listbox"><b>Not on the plan</b> ▾</button>';
    }
    var cls = "lr-chip lr-chip--plan" + (solid ? " lr-chip--solid" : " lr-chip--dash") + (suggested && !reduced() ? " lr-breathe" : "");
    var cap = suggested ? '<span class="lr-cap">PLAN · SUGGESTED</span>' : "";
    return '<button type="button" class="' + cls + '" id="lr-plan" aria-haspopup="listbox">' +
      '<span class="lr-dot" aria-hidden="true"></span><span class="lr-chip-t">' + cap +
      "<b>" + esc(pretty(opt.day_label)) + " · " + esc(opt.name) + "</b></span><span aria-hidden=\"true\">▾</span></button>";
  }

  function rpeHtml(w) {
    var cur = w.session_effort || (w.rpe_suggested ? w.suggested_rpe : null);
    var html = "";
    for (var n = 1; n <= 10; n++) {
      html += '<button type="button" class="rv-pick lr-rpe' + (cur === n ? " is-on" : "") + '" data-rpe="' + n +
        '" style="background:' + RPE[n - 1] + '" aria-label="RPE ' + n + '"' + (cur === n ? ' aria-pressed="true"' : "") + ">" + n + "</button>";
    }
    return html;
  }

  function cardHtml(w) {
    var step = Math.min(done + 1, total);
    var src = w.source ? '<span class="lr-src">' + esc(w.source) + "</span>" : "";
    var day = V ? V.fmtDay(w.date) : esc(w.date);
    var typeCls = "lr-chip lr-chip--type" + (typeSuggested(w) ? " lr-chip--dash" : " lr-chip--solid") + (typeSuggested(w) && !reduced() ? " lr-breathe lr-breathe--green" : "");
    var cap = typeSuggested(w) ? '<span class="lr-cap">SUGGESTED</span>' : "";
    var peeks = "";
    if (queue.length > 1) peeks += '<i class="lr-peek" aria-hidden="true"></i>';
    if (queue.length > 2) peeks += '<i class="lr-peek lr-peek--2" aria-hidden="true"></i>';
    return '<div class="lr-stack' + (peeks ? " lr-stack--peek" : "") + '">' + peeks +
      '<div class="lr-card" data-wid="' + esc(w.id) + '">' +
      '<div class="lr-left"><div class="lr-meta"><span class="lr-step" id="lr-step" aria-live="polite">' + step + " of " + total + "</span>" + src +
      '<span class="lr-day">' + esc(day) + "</span></div>" +
      '<div class="sd-name lr-name">' + esc(w.name_display || w.name || "Session") + "</div>" +
      '<p class="lr-metrics">' + metrics(w) + "</p></div>" +
      '<div class="lr-mid"><div class="lr-chips">' +
      '<span class="lr-anchor"><button type="button" class="' + typeCls + '" id="lr-type" aria-haspopup="listbox"><span class="lr-chip-t">' + cap + '<b>' + esc(typeLabel(w)) + '</b></span><span class="lr-caret" aria-hidden="true">▾</span></button>' +
      (picker === "type" ? menuHtml(w) : "") + "</span>" +
      '<span class="lr-anchor">' + planChipHtml(w) + (picker === "plan" ? menuHtml(w) : "") + "</span></div>" +
      '<div class="lr-rpes" id="lr-pills" role="group" aria-label="RPE">' + rpeHtml(w) + "</div></div>" +
      '<div class="lr-acts"><button type="button" class="rv-btn rv-btn--lime lr-save" id="v3-review-save">Save <span class="lr-check" aria-hidden="true">✓</span><span class="lr-key">Enter</span></button>' +
      '<div class="lr-acts-2"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm lr-ghost" id="v3-review-skip">Skip →</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm lr-ghost" id="lr-note">Note</button></div></div>' +
      '<div class="lr-note-row" id="lr-note-row"' + (noteOpen ? "" : " hidden") + '><input class="lr-note" id="v3-review-notes" aria-label="Note" placeholder="Note" value="' + esc(w.remarks || "") + '"></div>' +
      '<p class="lr-err" id="v3-review-error" role="alert" hidden></p>' +
      "</div></div>";
  }

  function menuHtml(w) {
    if (picker === "type") {
      var html = '<div class="lr-drop lr-drop--type" id="lr-drop" role="listbox">';
      TYPES.forEach(function (t, i) {
        html += '<button type="button" class="lr-opt' + (i === cursor ? " is-on" : "") + '" data-type="' + t.key + '" role="option">' + esc(t.label) + "</button>";
      });
      return html + "</div>";
    }
    if (picker !== "plan") return "";
    var pl = planOf(w);
    var html = '<div class="lr-drop" id="lr-drop" role="listbox"><div class="lr-drop-h"><b>THIS WEEK\'S PLAN · ' + esc(weekHead(pl)) +
      '</b><span>↑↓ then Enter</span></div>';
    (pl.options || []).forEach(function (o, i) {
      var on = i === cursor;
      html += '<button type="button" class="lr-opt' + (on ? " is-on" : "") + (o.selectable ? "" : " is-off") +
        '" data-plan="' + esc(o.planned_id) + '" role="option"' + (o.selectable ? "" : " disabled") + ">" +
        '<span class="lr-opt-d">' + esc(o.day_label) + "</span><span class=\"lr-opt-n\"><b>" + esc(o.name) +
        "</b><span>" + esc(o.reason || "") + "</span></span><span class=\"lr-opt-t\">" +
        (o.planned_tss == null ? "" : esc(String(o.planned_tss))) + "</span></button>";
    });
    var noneOn = cursor === (pl.options || []).length;
    html += '<div class="lr-drop-div"></div><button type="button" class="lr-opt lr-opt--none' + (noneOn ? " is-on" : "") +
      '" data-plan="" role="option"><span class="lr-opt-n"><b>＋ Not on the plan</b><span>an extra session · counts as unplanned TSS</span></span></button></div>';
    return html;
  }

  function render() {
    var h = host();
    if (!h) return;
    if (closed || !queue.length) { h.hidden = true; h.innerHTML = ""; return; }
    h.hidden = false;
    h.classList.remove("lr-done");
    h.innerHTML = cardHtml(queue[0]);
    wire(queue[0]);
  }

  function wire(w) {
    var $ = function (id) { return document.getElementById(id); };
    $("v3-review-save").onclick = function () { save(w); };
    $("v3-review-skip").onclick = skip;
    $("lr-type").onclick = function (e) { e.stopPropagation(); openPicker("type", w); };
    $("lr-plan").onclick = function (e) { e.stopPropagation(); openPicker("plan", w); };
    $("lr-note").onclick = function () {
      noteOpen = true;
      var row = $("lr-note-row");
      if (row) { row.hidden = false; var n = $("v3-review-notes"); if (n) n.focus(); }
    };
    hRpe(w);
    var drop = $("lr-drop");
    if (drop) {
      drop.onclick = function (e) { e.stopPropagation(); };
      drop.querySelectorAll("[data-type]").forEach(function (b) {
        b.onclick = function () { pickType(w, b.getAttribute("data-type")); };
      });
      drop.querySelectorAll("[data-plan]").forEach(function (b) {
        b.onclick = function () { if (b.disabled) return; pickPlan(w, b.getAttribute("data-plan") || null); };
      });
    }
    ["v3-review-save", "v3-review-skip"].forEach(function (id) {
      var b = $(id); if (!b) return;
      b.addEventListener("pointerdown", function () { b.classList.add("lr-press"); });
      ["pointerup", "pointerleave", "pointercancel"].forEach(function (ev) {
        b.addEventListener(ev, function () { b.classList.remove("lr-press"); });
      });
    });
  }

  function hRpe(w) {
    var box = document.getElementById("lr-pills");
    if (!box) return;
    box.querySelectorAll("[data-rpe]").forEach(function (b) {
      b.onclick = function () { setRpe(w, parseInt(b.getAttribute("data-rpe"), 10)); };
    });
  }

  // One shared event: the Log row, Home and the Week board listen to it. Values are what the server returned.
  function announce(w, field, body) {
    var d = { id: String(w.id), source: "card", field: field };
    if (body && body.tss != null) d.tss = body.tss;
    if (field === "session_effort") d.session_effort = body && body.session_effort !== undefined ? body.session_effort : w.session_effort;
    if (field === "run_subtype") d.run_subtype = body && body.run_subtype !== undefined ? body.run_subtype : w.run_subtype;
    if (field === "plan") d.plan_label = planLabel(w);
    if (field === "note") d.note = w.remarks || "";
    try { window.dispatchEvent(new CustomEvent("review:changed", { detail: d })); } catch (e) { /* ignore */ }
  }

  function planLabel(w) {
    var opt = choiceOf(w) ? optionById(w, choiceOf(w)) : null;
    return opt ? opt.name : "";
  }

  function setRpe(w, n) {
    var api = window.V2SessionTags;
    if (!api || !api.patch) { w.session_effort = n; render(); return; }
    var prev = { e: w.session_effort, s: w.rpe_suggested };
    function attempt() {
      api.patch(w.id, { session_effort: n }, function (body, err) {
        if (err) { w.session_effort = prev.e; w.rpe_suggested = prev.s; render(); return fail("Could not save RPE.", attempt); }
        w.session_effort = body && body.session_effort !== undefined ? body.session_effort : n;
        if (body && body.tss != null) w.tss = body.tss;
        w.rpe_suggested = false;
        render();
        announce(w, "session_effort", body);
      });
    }
    attempt();
  }

  function pickType(w, key) {
    var api = window.V2SessionTags;
    picker = null;
    function donePick(body) {
      w.run_subtype = body && body.run_subtype !== undefined ? body.run_subtype : key;
      w.inferred_run_subtype = null;
      if (body && body.tss != null) w.tss = body.tss;
      render();
      announce(w, "run_subtype", body);
    }
    if (!api || !api.patch) return donePick();
    function attempt() {
      api.patch(w.id, { run_subtype: key }, function (body, err) {
        if (err) { render(); return fail("Could not save the type.", attempt); }
        donePick(body);
      });
    }
    attempt();
  }

  // The other way: a change made in the Log row shows in the card when it is the same session.
  window.addEventListener("review:changed", function (ev) {
    var d = ev && ev.detail;
    if (!d || d.source !== "row" || !d.id) return;
    var hit = queue.filter(function (q) { return String(q.id) === String(d.id); })[0];
    if (!hit) return;
    if (d.field === "run_subtype") { hit.run_subtype = d.run_subtype; hit.inferred_run_subtype = null; }
    if (d.field === "session_effort") { hit.session_effort = d.session_effort; hit.rpe_suggested = false; }
    if (d.tss != null) hit.tss = d.tss;
    if (queue[0] === hit) render();
  });

  function openPicker(which, w) {
    picker = picker === which ? null : which;
    cursor = 0;
    if (which === "plan" && picker) {
      var id = choiceOf(w);
      var opts = planOf(w).options || [];
      var idx = opts.findIndex(function (o) { return o.planned_id === id; });
      cursor = idx >= 0 ? idx : opts.length;
    }
    render();
  }

  function pickPlan(w, id) {
    w._planChoice = id || null;
    picker = null;
    render();
  }

  function closePicker() { picker = null; render(); }

  function close() { closed = true; busy = false; picker = null; var h = host(); if (h) { h.hidden = true; h.innerHTML = ""; } }

  function advance(exitCls) {
    var h = host(), stage = h && h.querySelector(".lr-card");
    done += 1;
    queue.shift();
    noteOpen = false;
    picker = null;
    function next() {
      busy = false;
      if (!queue.length) return finish();
      render();
      var st = host() && host().querySelector(".lr-card");
      if (st && !reduced()) { st.classList.add("lr-entering"); setTimeout(function () { st.classList.remove("lr-entering"); }, 400); }
    }
    if (!stage || reduced()) return next();
    stage.classList.add(exitCls);
    setTimeout(next, 300);
  }

  function finish() {
    var h = host();
    if (!h) return;
    h.hidden = false;
    h.classList.add("lr-done");
    h.innerHTML = '<button type="button" class="lr-allbtn" id="lr-all"><span class="lr-all-t" role="status">All reviewed ✓</span></button>';
    var t = setTimeout(close, 1500);
    document.getElementById("lr-all").onclick = function () { clearTimeout(t); close(); };
  }

  function fail(msg, retry) {
    busy = false;
    var e = document.getElementById("v3-review-error");
    if (!e) return;
    e.hidden = false;
    e.textContent = msg || "Could not save. Press Save to retry.";
    if (retry) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "lr-retry"; b.id = "lr-retry"; b.textContent = "Retry";
      b.onclick = function () { e.hidden = true; retry(); };
      e.appendChild(b);
    }
  }

  function homeChanged() {
    try { window.dispatchEvent(new CustomEvent("review:changed", { detail: { remaining: queue.length } })); } catch (e) { /* ignore */ }
  }

  function linkBody(w) {
    if (!w.plan_link) return null;
    var pl = planOf(w);
    var choice = choiceOf(w);
    if (!choice) return { planned_id: null, link: "none" };
    if (choice === pl.current_planned_id) return { planned_id: choice, link: "keep" };
    return { planned_id: choice, link: "set" };
  }

  function save(w) {
    if (busy) return;
    busy = true;
    var noteEl = document.getElementById("v3-review-notes");
    var note = noteEl && noteOpen ? noteEl.value.trim() : "";
    var p = (note && note !== (w.remarks || ""))
      ? send("/api/workouts/" + encodeURIComponent(w.id), { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ remarks: note }) })
      : Promise.resolve({ ok: true });
    var body = linkBody(w);
    p.then(function (r) {
      if (r && r.ok === false) throw new Error("note");
      var opts = { method: "POST" };
      if (body) {
        opts.headers = { "Content-Type": "application/json" };
        opts.body = JSON.stringify(body);
      }
      return send("/api/workouts/" + encodeURIComponent(w.id) + "/review", opts);
    }).then(function (r) {
      if (r && r.status === 409) {
        return r.json().then(function (j) {
          var msg = (j && (j.detail || j.message)) || "That session can't be linked";
          return send("/api/workouts/" + encodeURIComponent(w.id) + "/plan-options", { method: "GET" }).then(function (g) {
            return (g && g.ok ? g.json() : null).then(function (fresh) {
              if (fresh) { w.plan_link = fresh; delete w._planChoice; }
              fail(typeof msg === "string" ? msg : "That session can't be linked");
            });
          });
        });
      }
      if (!r || !r.ok) throw new Error("review");
      if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast("Saved");
      if (note && note !== (w.remarks || "")) { w.remarks = note; announce(w, "note"); }
      if (body) announce(w, "plan");
      advance("lr-exit-left");
      homeChanged();
    }).catch(function () { fail(); });
  }

  function skip() {
    if (busy || !queue.length) return;
    busy = true;
    var w = queue[0];
    send("/api/workouts/" + encodeURIComponent(w.id) + "/review", { method: "POST" })
      .then(function (r) { if (!r || !r.ok) throw new Error(); advance("lr-exit-down"); homeChanged(); })
      .catch(function () { fail("Could not skip. Try again."); });
  }

  function moveCursor(w, dir) {
    if (picker === "type") {
      cursor = (cursor + dir + TYPES.length) % TYPES.length;
    } else if (picker === "plan") {
      var n = (planOf(w).options || []).length + 1;
      cursor = (cursor + dir + n) % n;
    }
    render();
  }

  function bind() {
    if (bound) return;
    bound = true;
    document.addEventListener("click", function () { if (picker) closePicker(); });
    document.addEventListener("keydown", function (e) {
      var h = host();
      if (!h || h.hidden || closed || e.ctrlKey || e.metaKey || e.altKey) return;
      var t = e.target, tag = t && t.tagName;
      var typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if (e.key === "Escape") {
        if (picker) { e.preventDefault(); closePicker(); return; }
        if (!document.querySelector(".rv-drawer:not([hidden])")) close();
        return;
      }
      if (picker && queue.length && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
        e.preventDefault();
        moveCursor(queue[0], e.key === "ArrowDown" ? 1 : -1);
        return;
      }
      if (picker && e.key === "Enter" && queue.length) {
        e.preventDefault();
        var w = queue[0];
        if (picker === "type") pickType(w, TYPES[cursor].key);
        else {
          var opts = planOf(w).options || [];
          if (cursor >= opts.length) pickPlan(w, null);
          else if (opts[cursor].selectable) pickPlan(w, opts[cursor].planned_id);
        }
        return;
      }
      if (typing || document.querySelector(".rv-drawer:not([hidden])")) return;
      if (e.key === "Enter") { if (tag === "BUTTON") return; e.preventDefault(); if (queue.length) save(queue[0]); }
      else if ((e.key === "s" || e.key === "S") && queue.length) { e.preventDefault(); skip(); }
      else if ((e.key === "p" || e.key === "P") && queue.length) { e.preventDefault(); openPicker("plan", queue[0]); }
      else if (/^[0-9]$/.test(e.key) && queue.length) {
        var n = e.key === "0" ? 10 : parseInt(e.key, 10);
        if (n >= 1) setRpe(queue[0], n);
      }
    });
  }

  function boot() {
    var h = host();
    if (!h) return;
    fetch("/api/workouts/review-queue", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (rows) {
        queue = Array.isArray(rows) ? rows : (rows && (rows.items || rows.workouts)) || [];
        total = queue.length; done = 0; closed = false; busy = false; picker = null; noteOpen = false;
        bind();
        render();
      })
      .catch(function () {
        h.hidden = false;
        h.innerHTML = '<p class="sd-sub">Could not load the sessions to review. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-review-retry">Retry</button></p>';
        document.getElementById("v3-review-retry").onclick = boot;
      });
  }

  window.V3LogReview = { reload: boot };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
//# sourceMappingURL=log-bundle.js.map
