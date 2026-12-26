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
;/* --- /js/lib/week-changed.js --- */
/* week-changed (#2260): one small client event for every plan write.
   Wraps window.fetch; after a successful POST/PUT/PATCH/DELETE to a plan-affecting route it fires
   window "week-changed" with detail.week_start (when the request names one). Readers reload from their owner. */
(function () {
  "use strict";
  if (window._weekChangedPatched) return;
  window._weekChangedPatched = true;
  var PREFIXES = ["/api/planned-sessions", "/api/week-draft", "/api/plan", "/api/races", "/api/load-plan", "/api/plan-settings", "/api/v2/" + "season", "/api/workouts", "/api/sync"];
  var orig = window.fetch.bind(window);
  function path(u) { try { return new URL(typeof u === "string" ? u : u.url, location.origin).pathname; } catch (e) { return ""; } }
  function weekOf(u, body) {
    try { var w = new URL(typeof u === "string" ? u : u.url, location.origin).searchParams.get("week_start"); if (w) return w; } catch (e) {}
    try { if (typeof body === "string") { var j = JSON.parse(body); return j.week_start || j.planned_date || j.date || null; } } catch (e) {}
    return null;
  }
  window.fetch = function (input, init) {
    var method = String((init && init.method) || (typeof input === "object" && input && input.method) || "GET").toUpperCase();
    var p = path(input), hit = method !== "GET" && method !== "HEAD" && PREFIXES.some(function (x) { return p.indexOf(x) === 0; });
    var pr = orig(input, init);
    if (!hit) return pr;
    return pr.then(function (res) {
      if (res && res.ok) window.dispatchEvent(new CustomEvent("week-changed", { detail: { week_start: weekOf(input, init && init.body) } }));
      return res;
    });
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
;/* --- /js/lib/optimistic.js --- */
/* #2266 Shared optimistic-UI pattern: animate at once, send, reconcile or revert (shake + Retry toast).
   Week board and Home Your days both use it. No TSS/CTL maths here: only the temporary optimistic sum is
   computed by callers and replaced by the server's values on reconcile. */
(function () {
  'use strict';

  function reduced() { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }

  function toast(msg, opts) {
    if (window.V2Toast) window.V2Toast.show(msg, opts || {});
    else if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast(msg);
  }

  /* opts: {cls: class added at once, request: fn -> Promise, onSuccess(res), onRevert(), failMsg, ms}
     Returns the request promise (resolves with onSuccess's value, or null after a revert). */
  function act(el, opts) {
    if (el && el.classList.contains('opt-inflight')) return Promise.resolve(null);
    if (el) {
      el.classList.add('opt-inflight');
      el.setAttribute('aria-busy', 'true');
      if (opts.cls) el.classList.add(opts.cls);
    }
    function done() {
      if (!el) return;
      el.classList.remove('opt-inflight');
      el.removeAttribute('aria-busy');
    }
    return Promise.resolve().then(opts.request).then(function (res) {
      done();
      if (el && opts.cls && opts.clearOnSuccess) el.classList.remove(opts.cls);
      return opts.onSuccess ? opts.onSuccess(res) : res;
    }).catch(function () {
      done();
      if (el) {
        if (opts.cls) el.classList.remove(opts.cls);
        if (!reduced()) {
          el.classList.add('opt-shake');
          window.setTimeout(function () { el.classList.remove('opt-shake'); }, 400);
        }
      }
      if (opts.onRevert) opts.onRevert();
      toast(opts.failMsg || 'Could not save. Your change was undone.', {
        actionLabel: 'Retry', ms: 8000,
        onAction: function () { act(el, opts); },
      });
      return null;
    });
  }

  /* Count a number element from its old value to the new one (~300 ms). Reduced motion: instant. */
  function countUp(el, to, from, fmt) {
    if (!el) return;
    fmt = fmt || function (n) { return String(Math.round(n)); };
    if (el._optRaf) { window.cancelAnimationFrame(el._optRaf); el._optRaf = 0; }
    from = Number(from);
    to = Number(to);
    if (reduced() || !isFinite(from) || !isFinite(to) || from === to) { el.textContent = fmt(to); return; }
    var t0 = window.performance.now();
    (function step(t) {
      var p = Math.min(1, (t - t0) / 300);
      el.textContent = fmt(from + (to - from) * p);
      if (p < 1) el._optRaf = window.requestAnimationFrame(step); else el._optRaf = 0;
    })(t0);
  }

  /* Before a repaint: snapshot [data-count] numbers and [data-bar] widths under root. */
  function snapshot(root) {
    var s = { counts: {}, bars: {} };
    if (!root) return s;
    root.querySelectorAll('[data-count]').forEach(function (n) { s.counts[n.getAttribute('data-count')] = Number(n.getAttribute('data-val')); });
    root.querySelectorAll('[data-bar]').forEach(function (n) { s.bars[n.getAttribute('data-bar')] = n.style.width; });
    return s;
  }

  /* After a repaint: animate numbers and bars from the snapshot to the freshly painted values. */
  function play(root, snap) {
    if (!root || !snap) return;
    root.querySelectorAll('[data-count]').forEach(function (n) {
      var k = n.getAttribute('data-count');
      if (k in snap.counts) countUp(n, Number(n.getAttribute('data-val')), snap.counts[k]);
    });
    if (reduced()) return;
    root.querySelectorAll('[data-bar]').forEach(function (n) {
      var k = n.getAttribute('data-bar');
      if (!(k in snap.bars) || snap.bars[k] === n.style.width) return;
      var to = n.style.width;
      n.style.width = snap.bars[k];
      void n.offsetWidth;
      n.classList.add('opt-bar');
      n.style.width = to;
    });
  }

  /* Stagger a class over cards, 60 ms apart. */
  function stagger(els, cls, ms) {
    Array.prototype.forEach.call(els, function (e, i) {
      if (reduced()) { e.classList.add(cls); return; }
      window.setTimeout(function () { e.classList.add(cls); }, i * (ms || 60));
    });
  }

  window.OptimisticUI = { act: act, countUp: countUp, snapshot: snapshot, play: play, stagger: stagger, reduced: reduced, toast: toast };
})();
;/* --- /js/v2-toast.js --- */
/* #2101 Toast with an action (Undo). Mock: WeekClick (B) — dark pill, lime underlined action. */
(function () {
  'use strict';
  var timer = null;

  function show(message, opts) {
    opts = opts || {};
    var el = document.getElementById('v2-toast-action');
    if (!el) {
      el = document.createElement('div');
      el.id = 'v2-toast-action';
      el.className = 'v2-toast-action';
      el.setAttribute('role', 'status');
      el.setAttribute('aria-live', 'polite');
      document.body.appendChild(el);
    }
    if (timer) window.clearTimeout(timer);
    el.textContent = '';
    el.appendChild(document.createTextNode(message));
    if (opts.actionLabel && opts.onAction) {
      el.appendChild(document.createTextNode(' · '));
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'v2-toast-action-btn';
      b.textContent = opts.actionLabel;
      b.onclick = function () { hide(); opts.onAction(); };
      el.appendChild(b);
    }
    if (window.A11y && /fail|error|couldn|could not|can.t|unable/i.test(String(message))) window.A11y.announce(message, { assertive: true });
    el.classList.add('is-visible');
    timer = window.setTimeout(hide, opts.ms || 8000);
  }

  function hide() {
    var el = document.getElementById('v2-toast-action');
    if (el) el.classList.remove('is-visible');
    if (timer) { window.clearTimeout(timer); timer = null; }
  }

  window.V2Toast = { show: show, hide: hide };
})();
;/* --- /js/v2-plan-week-drag.js --- */
/* #2101 Week board drag-to-move. Mock: WeekClick (B).
   Pure helpers live here; the board supplies the data and the save callback. */
(function () {
  'use strict';

  var WD3 = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  /* "Fri 18 Dec" */
  function fmtDay(iso) {
    var p = String(iso || '').split('-');
    if (p.length !== 3) return iso;
    var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
    return WD3[d.getUTCDay()] + ' ' + (+p[2]) + ' ' + MON[+p[1] - 1];
  }

  function itemTss(it) {
    var done = String(it.status || '').indexOf('done') === 0;
    var v = done ? it.logged_tss : it.estimated_tss;
    return v ? Number(v) : 0;
  }

  /* Total TSS on a day: board items plus drafts. */
  function dayTotal(data, date) {
    var sum = 0;
    ((data.days || []).filter(function (d) { return d.date === date; })[0] || { items: [] }).items.forEach(function (it) { sum += itemTss(it); });
    (data.drafts || []).forEach(function (it) { if (it.planned_date === date) sum += itemTss(it); });
    return Math.round(sum);
  }

  function isRaceDay(data, date) {
    var day = (data.days || []).filter(function (d) { return d.date === date; })[0];
    return !!(day && (day.items || []).some(function (it) {
      return String(it.kind || '').toLowerCase() === 'race' || String(it.run_subtype || '').toLowerCase() === 'race';
    }));
  }

  /* The dragged card's own TSS and name, looked up by planned id. */
  function findSession(data, id) {
    var found = null;
    (data.days || []).forEach(function (d) { (d.items || []).forEach(function (it) { if (String(it.id) === String(id)) found = it; }); });
    (data.drafts || []).forEach(function (it) { if (String(it.id) === String(id)) found = it; });
    return found;
  }

  function isHard(it) {
    var t = (String(it.run_subtype || '') + ' ' + String(it.intensity || '') + ' ' + String(it.session_type || '')).toLowerCase();
    return /tempo|interval|threshold|vo2|hard|race|long/.test(t);
  }

  function dayOf(data, date) {
    return (data.days || []).filter(function (d) { return d.date === date; })[0] || null;
  }

  /* Amber notes for a drop target. Never blocks; only a race day refuses. */
  function dropWarnings(data, id, date, wl) {
    var out = [];
    var it = findSession(data, id);
    var add = it ? Math.round(itemTss(it)) : 0;
    var day = dayOf(data, date);
    if (day && day.is_preferred_rest) out.push('preferred rest day');
    var target = wl && wl.target_tss != null ? Number(wl.target_tss) : null;
    var from = it && (it.planned_date || it.date);
    var inWeek = (data.days || []).some(function (d) { return d.date === from; });
    if (target && wl && wl.planned_tss != null && !inWeek) {
      var over = Math.round(Number(wl.planned_tss) + add - target);
      if (over > target * 0.05) out.push('over target by ' + over + ' TSS');
    }
    if (it && isHard(it)) {
      var t = Date.parse(date + 'T00:00:00Z');
      var hardHrs = Number(data.hard_days_apart_hours) || 48;
      var near = (data.days || []).some(function (d) {
        if (d.date === date || d.date === from) return false;
        return Math.abs(Date.parse(d.date + 'T00:00:00Z') - t) < hardHrs * 3600e3 + 1 && (d.items || []).some(isHard);
      });
      if (near) out.push('hard days closer than ' + hardHrs + ' h');
    }
    return out;
  }

  function dropLabel(data, id, date) {
    var it = findSession(data, id);
    var add = it ? Math.round(itemTss(it)) : 0;
    var cur = dayTotal(data, date);
    return { head: 'Drop on ' + fmtDay(date), total: 'day total ' + cur + ' → ' + (cur + add) + ' TSS' };
  }

  function shortName(name) { return String(name || 'session'); }

  /* ctx: {data(), move(id, date, isDraft), longPressMs}. Binds desktop DnD + touch long-press. */
  function bind(host, ctx) {
    var drag = null;

    function days() { return host.querySelectorAll('.wk-day'); }

    function clearMarks() {
      days().forEach(function (col) {
        col.classList.remove('wk-day--valid', 'wk-day--refuse', 'wk-day--over');
        var d = col.querySelector('.wk-drop');
        if (d) d.remove();
      });
      host.querySelectorAll('.sc--moving').forEach(function (c) { c.classList.remove('sc--moving'); });
    }

    function start(card) {
      var data = ctx.data();
      drag = { id: card.getAttribute('data-planned-id'), from: card.getAttribute('data-date'), draft: card.getAttribute('data-sc-state') === 'draft' };
      card.classList.add('sc--moving');
      days().forEach(function (col) {
        var date = col.getAttribute('data-date');
        if (date === drag.from) return;
        col.classList.add(isRaceDay(data, date) ? 'wk-day--refuse' : 'wk-day--valid');
      });
    }

    function over(col) {
      if (!drag) return false;
      var data = ctx.data();
      var date = col.getAttribute('data-date');
      if (date === drag.from || isRaceDay(data, date)) return false;
      col.classList.add('wk-day--over');
      if (!col.querySelector('.wk-drop')) {
        var l = dropLabel(data, drag.id, date);
        l.warnings = dropWarnings(data, drag.id, date, ctx.weekLoad ? ctx.weekLoad() : null);
        var el = document.createElement('div');
        el.className = 'wk-drop';
        el.innerHTML = '<span></span><span class="wk-drop-t"></span>' + (l.warnings.length ? '<span class="wk-drop-w"></span>' : '');
        el.children[0].textContent = l.head;
        el.children[1].textContent = l.total;
        if (l.warnings.length) el.children[2].textContent = l.warnings.join(' · ');
        col.appendChild(el);
      }
      return true;
    }

    function leave(col) {
      col.classList.remove('wk-day--over');
      var d = col.querySelector('.wk-drop');
      if (d) d.remove();
    }

    function drop(col) {
      if (!drag) return;
      var date = col.getAttribute('data-date');
      var d = drag;
      drag = null;
      clearMarks();
      if (isRaceDay(ctx.data(), date)) { ctx.refuse(date); return; }
      if (date === d.from) return;
      ctx.move(d.id, date, d.draft, d.from);
    }

    function end() { drag = null; clearMarks(); }

    host.querySelectorAll('.sc[draggable="true"]').forEach(function (card) {
      card.addEventListener('dragstart', function (ev) {
        start(card);
        ev.dataTransfer.effectAllowed = 'move';
        ev.dataTransfer.setData('text/plain', card.getAttribute('data-planned-id'));
      });
      card.addEventListener('dragend', end);

      /* Touch: long-press, then drag. */
      var timer = null;
      var active = false;
      card.addEventListener('touchstart', function () {
        timer = window.setTimeout(function () { active = true; start(card); card.classList.add('sc--lifted'); }, ctx.longPressMs || 450);
      }, { passive: true });
      card.addEventListener('touchmove', function (ev) {
        if (!active) { window.clearTimeout(timer); return; }
        ev.preventDefault();
        var t = ev.touches[0];
        var el = document.elementFromPoint(t.clientX, t.clientY);
        var col = el && el.closest ? el.closest('.wk-day') : null;
        days().forEach(function (c) { if (c !== col) leave(c); });
        if (col) over(col);
      }, { passive: false });
      function touchEnd(ev) {
        window.clearTimeout(timer);
        if (!active) return;
        active = false;
        card.classList.remove('sc--lifted');
        var t = ev.changedTouches && ev.changedTouches[0];
        var el = t && document.elementFromPoint(t.clientX, t.clientY);
        var col = el && el.closest ? el.closest('.wk-day') : null;
        if (col && col.getAttribute('data-date') === card.getAttribute('data-date')) { end(); if (ctx.onLongPress) ctx.onLongPress(card); }
        else if (col) drop(col); else end();
      }
      card.addEventListener('touchend', touchEnd);
      card.addEventListener('touchcancel', function () { window.clearTimeout(timer); active = false; card.classList.remove('sc--lifted'); end(); });
    });

    days().forEach(function (col) {
      col.addEventListener('dragover', function (ev) {
        if (!drag) return;
        if (over(col)) ev.preventDefault();
        else ev.dataTransfer.dropEffect = 'none';
      });
      col.addEventListener('dragleave', function (ev) { if (!col.contains(ev.relatedTarget)) leave(col); });
      col.addEventListener('drop', function (ev) { ev.preventDefault(); drop(col); });
    });
  }

  window.V2PlanWeekDrag = { bind: bind, fmtDay: fmtDay, dayTotal: dayTotal, isRaceDay: isRaceDay, dropLabel: dropLabel, dropWarnings: dropWarnings, findSession: findSession, shortName: shortName };
})();
;/* --- /js/v2-plan-week-card-menu.js --- */
/* #2101 Card ⋯ menu + Move to… day picker for the Week board. Mock: WeekClick (B).
   ctx: {data(), act(name, card, extra)} — the board performs the actions. */
(function () {
  'use strict';

  var openEl = null;

  function close() {
    if (openEl) { openEl.remove(); openEl = null; }
    document.removeEventListener('click', onDoc, true);
    document.removeEventListener('keydown', onKey, true);
  }
  function onDoc(ev) { if (openEl && !openEl.contains(ev.target)) close(); }
  function onKey(ev) {
    if (!openEl) return;
    if (ev.key === 'Escape') { var a = openEl._anchor; close(); if (a && a.focus) a.focus(); return; }
    var items = Array.prototype.slice.call(openEl.querySelectorAll('[role="menuitem"]:not([disabled])'));
    var i = items.indexOf(document.activeElement);
    var step = ev.key === 'ArrowDown' || ev.key === 'ArrowRight' ? 1 : (ev.key === 'ArrowUp' || ev.key === 'ArrowLeft' ? -1 : 0);
    if (step) { ev.preventDefault(); ev.stopPropagation(); items[(i + step + items.length) % items.length].focus(); }
  }

  /* Items by card state. Done: Open, Change type and RPE, Unlink from plan. */
  function itemsFor(state) {
    if (state === 'done' || state === 'partial' || state === 'instead_of' || state === 'unplanned') {
      return [['open', 'Open'], ['retype', 'Change type and RPE'], ['unlink', 'Unlink from plan']];
    }
    if (state === 'draft') {
      return [['open', 'Open'], ['edit', 'Edit'], ['move', 'Move to…'], ['duplicate', 'Duplicate'], ['keep', 'Keep'], ['discard', 'Discard']];
    }
    if (state === 'planned' || state === 'missed') {
      return [['open', 'Open'], ['edit', 'Edit'], ['move', 'Move to…'], ['duplicate', 'Duplicate'], ['skip', 'Skip…'], ['delete', 'Delete']];
    }
    return [['open', 'Open']];
  }

  function place(menu, anchor) {
    var r = anchor.getBoundingClientRect();
    menu.style.top = Math.min(window.innerHeight - 8, r.bottom + window.scrollY + 4) + 'px';
    menu.style.left = Math.max(8, Math.min(window.innerWidth - 220, r.right + window.scrollX - 200)) + 'px';
  }

  function build(anchor, label) {
    close();
    var m = document.createElement('div');
    m.className = 'wk-cm';
    m.setAttribute('role', 'menu');
    if (label) m.setAttribute('aria-label', label);
    m._anchor = anchor;
    document.body.appendChild(m);
    place(m, anchor);
    openEl = m;
    window.setTimeout(function () {
      document.addEventListener('click', onDoc, true);
      document.addEventListener('keydown', onKey, true);
    }, 0);
    return m;
  }

  function btn(menu, label, cb, extraClass) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'wk-cm-i' + (extraClass ? ' ' + extraClass : '');
    b.setAttribute('role', 'menuitem');
    b.textContent = label;
    b.onclick = function (ev) { ev.stopPropagation(); cb(); };
    menu.appendChild(b);
    return b;
  }

  /* Day picker: this week and next, 14 days, race days disabled. */
  function openMove(card, anchor, ctx) {
    var data = ctx.data();
    var from = card.getAttribute('data-date');
    var D = window.V2PlanWeekDrag;
    var m = build(anchor, 'Move to…');
    var h = document.createElement('div');
    h.className = 'wk-cm-h';
    h.textContent = 'Move to…';
    m.appendChild(h);
    var base = new Date(data.week_start + 'T00:00:00Z');
    var first = null;
    for (var i = 0; i < 14; i++) {
      var d = new Date(base.getTime() + i * 86400000).toISOString().slice(0, 10);
      (function (date) {
        var race = D.isRaceDay(data, date);
        var b = btn(m, D.fmtDay(date) + (race ? ' · race' : ''), function () {
          close();
          ctx.act('move-to', card, { date: date });
        });
        if (date === from || race) b.disabled = true;
        else if (!first) first = b;
      })(d);
    }
    if (first) first.focus();
  }

  function openMenu(card, anchor, ctx) {
    var m = build(anchor, 'Session actions');
    var first = null;
    itemsFor(card.getAttribute('data-sc-state')).forEach(function (it) {
      var b = btn(m, it[1], function () {
        if (it[0] === 'move') { openMove(card, anchor, ctx); return; }
        close();
        ctx.act(it[0], card);
      });
      if (!first) first = b;
    });
    if (first) first.focus();
  }

  /* Adds the ⋯ trigger to every card and wires M on a focused card. */
  function bind(host, ctx) {
    host.querySelectorAll('.sc[data-sc-state]').forEach(function (card) {
      if (card.classList.contains('sc--ghost') || card.querySelector('.wk-cm-t')) return;
      var t = document.createElement('span');
      t.className = 'wk-cm-t';
      t.setAttribute('role', 'button');
      t.setAttribute('tabindex', '0');
      t.setAttribute('aria-haspopup', 'menu');
      t.setAttribute('aria-label', 'Session actions');
      t.textContent = '⋯';
      function openIt(ev) { ev.preventDefault(); ev.stopPropagation(); openMenu(card, t, ctx); }
      t.addEventListener('click', openIt);
      t.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') openIt(ev); });
      card.appendChild(t);
      card.addEventListener('keydown', function (ev) {
        if (ev.target !== card || (ev.key !== 'm' && ev.key !== 'M')) return;
        var st = card.getAttribute('data-sc-state');
        if (st !== 'planned' && st !== 'draft' && st !== 'missed') return;
        ev.preventDefault();
        openMove(card, t, ctx);
      });
    });
  }

  window.V2PlanWeekCardMenu = { bind: bind, openMenu: openMenu, openMove: openMove, itemsFor: itemsFor, close: close };
})();
;/* --- /js/lib/recovery-popover.js --- */
/* #2264 Recovery popover: one component for the Week board and the race editor.
   RecoveryPopover.open(anchor, {race:{id,name,race_date,priority}, effective, default, firstDay, onSaved(res)})
   No maths here: the live note comes from POST /api/load-plan/preview (changed_days). */
(function () {
  'use strict';
  var DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function esc(s) { return window.AppCommon.escapeHtml(s); }
  function dow(iso) { return DOW[new Date(iso + 'T12:00:00Z').getUTCDay()]; }
  function plural(n) { return n + ' day' + (n === 1 ? '' : 's'); }
  function cf(url, opts) {
    var f = window.csrfFetch || function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return f(url, Object.assign({ credentials: 'same-origin' }, opts || {}));
  }
  /* "Tue–Sat" from a sorted list of ISO dates (labels only). */
  function rangeText(dates) {
    if (!dates || !dates.length) return '';
    var first = dow(dates[0]), last = dow(dates[dates.length - 1]);
    return dates.length === 1 || first === last ? first : first + '–' + last;
  }
  function toastText(old, now, res) {
    var days = (res && res.redrafted_days) || [];
    return 'Recovery ' + old + ' → ' + now + ' day' + (now === 1 ? '' : 's') +
      (days.length ? ' · ' + rangeText(days) + ' re-drafted' : '');
  }

  function open(anchor, opt) {
    close();
    var race = opt.race || {};
    var def = opt.default;
    var orig = opt.effective;
    var cur = orig;
    var timer = null;
    var pop = document.createElement('div');
    pop.className = 'rec-pop';
    pop.id = 'rec-pop';
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-label', 'Change recovery');
    if (!reduce) pop.classList.add('rec-pop--anim');
    function chip(label, val, on) {
      return '<button type="button" class="rec-chip' + (on ? ' on' : '') + '" data-chip="' + val + '">' + esc(label) + '</button>';
    }
    function paint() {
      pop.innerHTML =
        '<div class="rec-head"><b>' + esc(race.name || 'Race') + '</b><span class="rec-sub">' + esc(race.race_date || '') + '</span></div>' +
        '<div class="rec-row"><span class="rec-lbl">Recovery after this race</span>' +
        '<div class="rec-stp"><button type="button" class="rec-sb" data-step="-1" aria-label="Fewer days"' + (cur <= 0 ? ' disabled' : '') + '>−</button>' +
        '<b id="rec-val">' + plural(cur) + '</b>' +
        '<button type="button" class="rec-sb" data-step="1" aria-label="More days"' + (cur >= 7 ? ' disabled' : '') + '>+</button></div></div>' +
        '<div class="rec-hint">' + (def != null ? 'default ' + esc(race.priority || '') + ' · ' + plural(def) : '') +
        (def != null && cur !== def ? ' <button type="button" class="rec-link" id="rec-reset">Reset to default</button>' : '') + '</div>' +
        '<p class="rec-note" id="rec-note" aria-live="polite"></p>' +
        (opt.firstDay ? '<div class="rec-chips">' + chip('Fresh · 1 day', 1, cur === 1) + chip('OK · 2 days', 2, cur === 2) +
          chip('Tired · ' + (def != null ? plural(def) : 'default'), def == null ? 0 : def, def != null && cur === def) + '</div>' : '') +
        '<div class="rec-foot"><button type="button" class="rv-btn rv-btn--secondary" id="rec-cancel">Cancel</button>' +
        '<button type="button" class="rv-btn rv-btn--primary" id="rec-save">Save and re-draft the week</button></div>';
      wire();
      preview();
    }
    function set(n) { cur = Math.max(0, Math.min(7, n)); paint(); }
    function preview() {
      var note = pop.querySelector('#rec-note');
      if (cur === orig) { note.textContent = 'No change.'; return; }
      clearTimeout(timer);
      timer = setTimeout(function () {
        cf('/api/load-plan/preview', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ race_id: race.id, race_recovery_days: cur })
        }).then(function (r) { return r.json(); }).then(function (p) {
          var ch = p.changed_days || [];
          var toTrain = ch.filter(function (c) { return c.from === 'recovery'; }).map(function (c) { return c.date; });
          var toRec = ch.filter(function (c) { return c.to === 'recovery'; }).map(function (c) { return c.date; });
          var bits = [];
          if (toTrain.length) bits.push(rangeText(toTrain) + ' become' + (toTrain.length === 1 ? 's' : '') + ' training day' + (toTrain.length === 1 ? '' : 's'));
          if (toRec.length) bits.push(rangeText(toRec) + ' become' + (toRec.length === 1 ? 's' : '') + ' recovery');
          note.textContent = bits.length ? bits.join(' · ') : 'No days change.';
        }).catch(function () { note.textContent = ''; });
      }, 200);
    }
    function wire() {
      pop.querySelectorAll('[data-step]').forEach(function (b) { b.onclick = function () { set(cur + parseInt(b.getAttribute('data-step'), 10)); }; });
      pop.querySelectorAll('[data-chip]').forEach(function (b) { b.onclick = function () { set(parseInt(b.getAttribute('data-chip'), 10)); }; });
      var rs = pop.querySelector('#rec-reset');
      if (rs) rs.onclick = function () { set(def); };
      pop.querySelector('#rec-cancel').onclick = close;
      pop.querySelector('#rec-save').onclick = save;
    }
    function save() {
      var btn = pop.querySelector('#rec-save');
      btn.disabled = true;
      /* default => store null so the race follows its priority default */
      var body = { recovery_days: (def != null && cur === def) ? null : cur };
      cf('/api/races/' + encodeURIComponent(race.id), {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
      }).then(function (r) { if (!r.ok) throw new Error('save ' + r.status); return r.json(); })
        .then(function (res) {
          close();
          var msg = toastText(orig, cur, res.recovery_redraft);
          if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast(msg);
          if (opt.onSaved) opt.onSaved(res, msg);
        }).catch(function () {
          btn.disabled = false;
          var note = pop.querySelector('#rec-note');
          if (note) note.textContent = 'Could not save. Try again.';
        });
    }
    document.body.appendChild(pop);
    var r = anchor.getBoundingClientRect();
    pop.style.top = Math.round(r.bottom + window.scrollY + 6) + 'px';
    pop.style.left = Math.max(8, Math.min(Math.round(r.left + window.scrollX), window.innerWidth - 340)) + 'px';
    paint();
    setTimeout(function () { document.addEventListener('click', onDoc, true); document.addEventListener('keydown', onKey, true); }, 0);
    function onDoc(e) { if (!pop.contains(e.target) && !anchor.contains(e.target)) close(); }
    function onKey(e) { if (e.key === 'Escape') close(); }
    open._off = function () { document.removeEventListener('click', onDoc, true); document.removeEventListener('keydown', onKey, true); clearTimeout(timer); };
  }
  function close() {
    var p = document.getElementById('rec-pop');
    if (p) p.remove();
    if (open._off) { open._off(); open._off = null; }
  }

  var st = document.createElement('style');
  st.textContent =
    '.rec-pop{position:absolute;z-index:90;width:320px;background:#fff;border-radius:14px;box-shadow:0 6px 24px rgba(13,30,67,.18);padding:14px;color:#0b1530;font-size:13.5px}' +
    '.rec-pop--anim{animation:rec-in .16s ease-out}@keyframes rec-in{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}' +
    '@media (prefers-reduced-motion:reduce){.rec-pop--anim{animation:none}}' +
    '.rec-head{display:flex;justify-content:space-between;gap:8px;margin-bottom:10px}.rec-sub,.rec-hint{color:#56627f;font-size:12px}' +
    '.rec-row{display:flex;justify-content:space-between;align-items:center;gap:8px}.rec-stp{display:flex;align-items:center;gap:8px}' +
    '.rec-sb{width:32px;height:32px;border-radius:8px;border:1px solid #c3cbdb;background:#fff;font-size:16px;cursor:pointer}.rec-sb:disabled{opacity:.4;cursor:default}' +
    '.rec-link{appearance:none;background:none;border:0;color:#0F4C81;font:inherit;font-weight:700;cursor:pointer;padding:0}' +
    '.rec-note{min-height:18px;margin:8px 0;font-weight:600}.rec-chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}' +
    '.rec-chip{appearance:none;border:1px solid #c3cbdb;background:#fff;border-radius:999px;padding:5px 10px;font:inherit;font-size:12px;font-weight:700;cursor:pointer}' +
    '.rec-chip.on{background:#0b1530;color:#e4ff52;border-color:#0b1530}.rec-foot{display:flex;justify-content:flex-end;gap:8px}';
  document.head.appendChild(st);

  window.RecoveryPopover = { open: open, close: close, toastText: toastText, rangeText: rangeText };
})();
;/* --- /js/v3-season-strip.js --- */
/* #2279 The Season load chart as a shared component: Performance > Season and the Week board strip both call
   V3SeasonStrip.render(weeks, {today, current_week, openWeek}). Layout only; every number comes from the payload. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  function fmtDay(iso) {
    if (!iso) return "";
    var p = String(iso).slice(0, 10).split("-");
    if (p.length < 3) return String(iso);
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return parseInt(p[2], 10) + " " + months[parseInt(p[1], 10) - 1];
  }
  function renderPlanChart(weeks, o) {
    o = o || {};
    if (!weeks.length) return '<p class="rv-subtitle">Apply a plan to see weekly targets.</p>';
    var today = String((o.today || "")).slice(0, 10);
    var cw = o.current_week || null;
    var openWeek = o.openWeek ? String(o.openWeek).slice(0, 10) : "";
    var past = [], future = [], current = null;
    weeks.forEach(function (w) {
      var ws = String(w.week_start || "").slice(0, 10);
      var we = String(w.week_end || "").slice(0, 10);
      if (openWeek) {
        if (ws < openWeek) past.push(w);
        else if (ws > openWeek) future.push(w);
        else current = w;
      } else if (today && we && we < today) past.push(w);
      else if (today && ws && ws > today) future.push(w);
      else current = w;
    });
    var zoneGap = 6, thisMul = current ? (o.narrow ? 6 : 3.2) : 0;
    var narrow = !!o.narrow;
    var plotL = 56, plotR = 1410, base = 570, axisTop = 70;
    var slotPx = 0;
    if (narrow) {
      /* #2384 phones: draw for the real width, 1 unit = 1 screen px, about 6 weeks in view, the rest scrolls. */
      var vw = Math.max(280, o.px || 340);
      slotPx = Math.max(44, Math.floor((vw - plotL - 8) / 8.5));
      plotR = plotL + slotPx * (past.length + thisMul + future.length) + zoneGap * 2;
    }
    var slots = past.length + thisMul + future.length;
    if (slots < 1) slots = 1;
    var zones = (past.length ? 1 : 0) + (current ? 1 : 0) + (future.length ? 1 : 0);
    var gaps = Math.max(0, zones - 1) * zoneGap;
    var slotW = (plotR - plotL - gaps) / slots;
    var cursor = plotL;
    var pastX = 0, pastW = 0, thisX = 0, thisW = 0, futX = 0, futW = 0;
    if (past.length) {
      pastX = cursor;
      pastW = past.length * slotW;
      cursor += pastW + ((current || future.length) ? zoneGap : 0);
    }
    if (current) {
      thisX = cursor;
      thisW = thisMul * slotW;
      cursor += thisW + (future.length ? zoneGap : 0);
    }
    if (future.length) {
      futX = cursor;
      futW = future.length * slotW;
    }
    var visible = 2 + 3.2 + 4;
    var chartW = o.fit ? 100 : (slots > visible ? (slots / visible * 100) : 100);
    var vbW = narrow ? Math.round(plotR + 16) : 1440;
    var vbH = 660;

    function n(v) { var x = Number(v); return isFinite(x) ? x : 0; }
    function yTss(v) {
      var c = Math.max(0, Math.min(500, n(v)));
      return base - (c / 500) * (base - axisTop);
    }
    function hTss(v) { return Math.max(0, base - yTss(v)); }
    function barGeom(i, origin) {
      var bw = Math.max(16, slotW * 0.58);
      var inner = Math.max(12, bw - 8);
      var sx = origin + i * slotW;
      var bx = sx + (slotW - bw) / 2;
      return { bw: bw, inner: inner, bx: bx, ix: bx + (bw - inner) / 2, cx: sx + slotW / 2 };
    }
    function weekTitle(w) {
      var planned = Math.round(n(w.training_tss) + n(w.race_tss));
      var done = w.done_tss == null ? 0 : Math.round(n(w.done_tss));
      var bits = done + " TSS done of " + planned + " planned";
      if (w.phase) bits += " · " + w.phase;
      var bt = w.base_targets;
      if (bt) bits += " · Base targets: " + bt.run_count + " runs, " + bt.z2_minutes + " Z2 min, " + bt.strides_sessions + " strides, " + bt.strength_sessions + " strength" + (bt.km ? ", " + bt.km + " km" : "");
      if (n(w.done_race_tss) > 0) bits += " · race done " + Math.round(n(w.done_race_tss));
      return bits;
    }
    function phaseHead(p) {
      var raw = String(p || "").trim();
      if (!raw) return "";
      var key = raw.toLowerCase().replace(/-/g, " ").replace(/_/g, " ");
      var map = {
        "mini taper": "MINI-TAPER", "race week": "RACE WEEK", build: "BUILD", peak: "PEAK",
        taper: "TAPER", recovery: "RECOVERY", deload: "DELOAD", blocked: "BLOCKED"
      };
      return map[key] || raw.toUpperCase();
    }
    function rangeLabel(ws, we) {
      var months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
      var a = String(ws || "").split("-");
      var b = String(we || "").split("-");
      if (a.length < 3 || b.length < 3) return fmtDay(ws);
      if (a[1] === b[1]) return parseInt(a[2], 10) + " \u2013 " + parseInt(b[2], 10) + " " + months[parseInt(b[1], 10) - 1];
      return parseInt(a[2], 10) + " " + months[parseInt(a[1], 10) - 1] + " \u2013 " + parseInt(b[2], 10) + " " + months[parseInt(b[1], 10) - 1];
    }
    function addDays(iso, k) {
      var p = String(iso).split("-");
      var dt = new Date(Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]) + k));
      return dt.toISOString().slice(0, 10);
    }

    var svg = '<svg class="v3-svg v3-plan-svg' + (narrow ? ' v3-plan-svg--px' : '') + '" viewBox="0 0 ' + vbW + ' ' + vbH + '" role="group" aria-label="Weekly load plan" style="' + (narrow ? 'width:' + vbW + 'px;min-width:' + vbW + 'px' : '--v3-chart-w:' + chartW.toFixed(2) + '%') + '">';
    svg += '<defs><pattern id="v3st" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">';
    svg += '<rect width="7" height="7" fill="#ffd2bf"></rect><rect width="3" height="7" fill="#FF6F3C" opacity="0.45"></rect></pattern></defs>';
    if (past.length) {
      svg += '<rect x="' + pastX.toFixed(1) + '" y="40" width="' + pastW.toFixed(1) + '" height="550" rx="10" fill="#f4f5f7"></rect>';
      svg += '<text x="' + (pastX + 10).toFixed(1) + '" y="58" font-size="12" font-weight="800" fill="#7a8499" letter-spacing="1.2">PAST</text>';
    }
    if (current) {
      svg += '<rect data-this-week="1" x="' + thisX.toFixed(1) + '" y="30" width="' + thisW.toFixed(1) + '" height="564" rx="14" fill="#fff4ee" stroke="#FF6F3C" stroke-width="1.5"></rect>';
    }
    if (future.length) {
      svg += '<rect x="' + futX.toFixed(1) + '" y="40" width="' + futW.toFixed(1) + '" height="550" rx="10" fill="#f3f7fc"></rect>';
      svg += '<text x="' + (futX + 10).toFixed(1) + '" y="58" font-size="12" font-weight="800" fill="#7a8499" letter-spacing="1.2">PLAN AHEAD</text>';
    }
    var grid;
    for (grid = 0; grid <= 500; grid += 100) {
      var gy = yTss(grid);
      svg += '<line x1="' + plotL + '" y1="' + gy.toFixed(1) + '" x2="' + plotR + '" y2="' + gy.toFixed(1) + '" stroke="#eef2fb" stroke-width="1"></line>';
      svg += '<text x="48" y="' + (gy + 4).toFixed(1) + '" font-size="12" fill="#9aa6c2" text-anchor="end">' + grid + "</text>";
    }

    past.forEach(function (w, i) {
      var planned = n(w.training_tss) + n(w.race_tss);
      var done = n(w.done_tss);
      var raceDone = Math.min(done, n(w.done_race_tss));
      var g = barGeom(i, pastX);
      var top = Math.min(yTss(planned), yTss(done));
      var delta = Math.round(done - planned);
      var chip = delta >= 0 ? ("+" + delta) : ("\u2212" + Math.abs(delta));
      var chipFill = delta >= 0 ? "#e3f6dc" : "#fde4e4";
      var chipInk = delta >= 0 ? "#2d8a3e" : "#b91c1c";
      var chipW = Math.max(44, 10 + String(chip).length * 8);
      svg += '<g data-week="' + esc(String(w.week_start).slice(0, 10)) + '" tabindex="0" role="img">';
      svg += "<title>" + esc(weekTitle(w)) + "</title>";
      if (planned > 0) {
        svg += '<rect x="' + g.bx.toFixed(1) + '" y="' + yTss(planned).toFixed(1) + '" width="' + g.bw.toFixed(1) + '" height="' + hTss(planned).toFixed(1) + '" fill="none" stroke="#6b7280" stroke-width="1.5" stroke-dasharray="4 3" rx="3"></rect>';
      }
      if (done > 0) {
        svg += '<rect x="' + g.ix.toFixed(1) + '" y="' + yTss(done).toFixed(1) + '" width="' + g.inner.toFixed(1) + '" height="' + hTss(done).toFixed(1) + '" fill="#6b7280" rx="3"></rect>';
      }
      if (raceDone > 0) {
        svg += '<rect x="' + g.ix.toFixed(1) + '" y="' + yTss(done).toFixed(1) + '" width="' + g.inner.toFixed(1) + '" height="' + hTss(raceDone).toFixed(1) + '" fill="#374151" rx="3"></rect>';
      }
      svg += '<text x="' + g.cx.toFixed(1) + '" y="' + (top - 10).toFixed(1) + '" text-anchor="middle" font-size="13" font-weight="700" fill="#0b1530" font-family="JetBrains Mono, ui-monospace, monospace">' + Math.round(done) + "</text>";
      svg += '<text x="' + g.cx.toFixed(1) + '" y="588" text-anchor="middle" font-size="12" font-weight="600" fill="#7a8499">' + esc(fmtDay(w.week_start)) + "</text>";
      svg += '<rect x="' + (g.cx - chipW / 2).toFixed(1) + '" y="598" width="' + chipW + '" height="20" rx="10" fill="' + chipFill + '"></rect>';
      svg += '<text x="' + g.cx.toFixed(1) + '" y="612" text-anchor="middle" font-size="12" font-weight="800" fill="' + chipInk + '" font-family="JetBrains Mono, ui-monospace, monospace">' + chip + "</text>";
      svg += "</g>";
    });

    future.forEach(function (w, i) {
      var train = n(w.training_tss);
      var race = n(w.race_tss);
      var total = train + race;
      var g = barGeom(i, futX);
      var stackTop = yTss(total);
      svg += '<g data-week="' + esc(String(w.week_start).slice(0, 10)) + '" tabindex="0" role="img">';
      svg += "<title>" + esc(weekTitle(w)) + "</title>";
      if (train > 0) {
        var trainY = base - hTss(train);
        svg += '<rect x="' + g.bx.toFixed(1) + '" y="' + trainY.toFixed(1) + '" width="' + g.bw.toFixed(1) + '" height="' + hTss(train).toFixed(1) + '" fill="#0F4C81" rx="3"></rect>';
      }
      if (race > 0) {
        var raceY = base - hTss(train) - hTss(race);
        svg += '<rect x="' + g.bx.toFixed(1) + '" y="' + raceY.toFixed(1) + '" width="' + g.bw.toFixed(1) + '" height="' + hTss(race).toFixed(1) + '" fill="#7aa6d6" rx="3"></rect>';
        if (hTss(race) >= 28) {
          svg += '<text x="' + g.cx.toFixed(1) + '" y="' + (raceY + Math.min(hTss(race) / 2, 22) + 4).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#ffffff">\uD83C\uDFC1 ' + Math.round(race) + "</text>";
        }
      }
      if (total > 0) {
        svg += '<text x="' + g.cx.toFixed(1) + '" y="' + (stackTop - 10).toFixed(1) + '" text-anchor="middle" font-size="12.5" font-weight="700" fill="#0F4C81" font-family="JetBrains Mono, ui-monospace, monospace">' + Math.round(total) + "</text>";
      }
      svg += '<text x="' + g.cx.toFixed(1) + '" y="588" text-anchor="middle" font-size="12" font-weight="600" fill="#7a8499">' + esc(fmtDay(w.week_start)) + "</text>";
      svg += "</g>";
    });

    if (current) {
      var info = cw || {};
      var ws = String(info.week_start || current.week_start || "").slice(0, 10);
      var we = String(info.week_end || current.week_end || "").slice(0, 10);
      var phase = phaseHead(info.phase || current.phase);
      var head = "THIS WEEK \u00b7 " + (info.span || rangeLabel(ws, we)) + (phase ? " \u00b7 " + phase : "");
      var doneN = Math.round(n(info.done_tss != null ? info.done_tss : current.done_tss));
      var targetN = info.target_tss == null ? null : Math.round(n(info.target_tss));
      var plannedN = Math.round(n(info.planned_remaining_tss));
      var missedN = Math.round(n(info.missed_tss));
      var raceN = Math.round(n(info.race_tss != null ? info.race_tss : current.race_tss));
      var planN = (targetN == null ? 0 : targetN) + raceN;
      var pct = planN ? Math.round(100 * doneN / planN) : (info.pace_pct != null ? info.pace_pct : null);
      var pace = info.pace || "on pace";
      var missedInk = missedN > 0 ? "#b91c1c" : "#2d8a3e";
      svg += '<g data-week="' + esc(ws) + '" tabindex="0" role="img">';
      svg += "<title>" + esc(weekTitle(current)) + "</title>";
      svg += '<text x="' + (thisX + 14).toFixed(1) + '" y="52" font-size="12" font-weight="800" fill="#FF6F3C">' + esc(head) + "</text>";
      svg += '<text x="' + (thisX + 14).toFixed(1) + '" y="84" font-size="26" font-weight="700" fill="#0b1530" font-family="JetBrains Mono, ui-monospace, monospace">' + doneN;
      svg += '<tspan font-size="14" font-weight="600" fill="#7a8499"> / ' + (planN ? planN : "\u2014") + " TSS</tspan></text>";
      if (pct != null) {
        svg += '<text x="' + (thisX + thisW - 14).toFixed(1) + '" y="72" text-anchor="end" font-size="12" font-weight="800" fill="#FF6F3C">' + pct + "% \u00b7 " + esc(pace) + "</text>";
      }
      var trackX = thisX + 14, trackW = Math.max(40, thisW - 28), trackY = 96;
      var doneW = 0, planW = 0;
      if (planN) {
        doneW = Math.max(0, Math.min(trackW, trackW * doneN / planN));
        planW = Math.max(0, Math.min(trackW - doneW, trackW * plannedN / planN));
      }
      svg += '<rect x="' + trackX.toFixed(1) + '" y="' + trackY + '" width="' + trackW.toFixed(1) + '" height="10" rx="5" fill="#ffe4d6"></rect>';
      if (doneW > 0) svg += '<rect x="' + trackX.toFixed(1) + '" y="' + trackY + '" width="' + doneW.toFixed(1) + '" height="10" rx="5" fill="#FF6F3C"></rect>';
      if (planW > 0) svg += '<rect x="' + (trackX + doneW).toFixed(1) + '" y="' + trackY + '" width="' + planW.toFixed(1) + '" height="10" rx="5" fill="url(#v3st)"></rect>';
      svg += '<text x="' + (thisX + 14).toFixed(1) + '" y="122" font-size="12" font-weight="600" fill="#7a8499">';
      svg += 'done <tspan fill="#FF6F3C" font-weight="700">' + doneN + "</tspan>";
      svg += ' \u00b7 planned <tspan fill="#0b1530" font-weight="700">' + plannedN + "</tspan>";
      if (!narrow) svg += ' \u00b7 missed <tspan fill="' + missedInk + '" font-weight="700">' + missedN + "</tspan>";
      if (narrow) {
        svg += '</text><text x="' + (thisX + 14).toFixed(1) + '" y="140" font-size="12" font-weight="600" fill="#56627f">missed <tspan fill="' + missedInk + '" font-weight="700">' + missedN + "</tspan>";
      }
      svg += ' \u00b7 race <tspan fill="#0b1530" font-weight="700">' + raceN + "</tspan></text>";

      var days = (info.days || []).slice();
      if (days.length < 7 && ws) {
        var letters = "MTWTFSS";
        days = [];
        for (var di = 0; di < 7; di++) {
          days.push({ date: addDays(ws, di), letter: letters[di], state: "empty", done_tss: 0, planned_tss: 0, race_tss: 0 });
        }
      }
      var pad = 14, daySlot = (thisW - pad * 2) / 7, dayW = Math.max(10, daySlot * 0.62);
      var maxDay = 1;
      days.forEach(function (d) { maxDay = Math.max(maxDay, n(d.done_tss), n(d.planned_tss), n(d.race_tss), n(d.draft_tss)); });
      var dayScale = Math.min(2, (base - 168) / maxDay);
      var todayIdx = info.today_index;
      days.forEach(function (d, i) {
        var cx = thisX + pad + i * daySlot + daySlot / 2;
        var bx = cx - dayW / 2;
        var state = d.state || "empty";
        var val = state === "done" ? n(d.done_tss) : (state === "race" ? n(d.race_tss) : (state === "draft" ? n(d.draft_tss) : n(d.planned_tss)));
        var h = state === "empty" ? 3 : Math.max(8, val * dayScale);
        var y = base - h;
        if (state === "empty") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + (base - 3) + '" width="' + dayW.toFixed(1) + '" height="3" rx="1" fill="#f5c2ad"></rect>';
        } else if (state === "done") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="#FF6F3C"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#0b1530">' + Math.round(val) + "</text>";
        } else if (state === "planned") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="url(#v3st)"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#FF6F3C">~' + Math.round(val) + "</text>";
        } else if (state === "draft") {
          svg += '<rect data-day-state="draft" x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="#fff4ee" stroke="#FF6F3C" stroke-width="1.5" stroke-dasharray="4 3"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#FF6F3C">~' + Math.round(val) + "</text>";
        } else if (state === "missed") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="none" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="4 3"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 16).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#b91c1c">' + Math.round(val) + "</text>";
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 4).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#b91c1c">missed</text>';
        } else if (state === "race") {
          svg += '<rect x="' + bx.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + dayW.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="4" fill="#ffffff" stroke="#FF6F3C" stroke-width="2"></rect>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y + h / 2).toFixed(1) + '" text-anchor="middle" font-size="12" fill="#FF6F3C">\uD83C\uDFC1</text>';
          svg += '<text x="' + cx.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-size="12" font-weight="700" fill="#FF6F3C">' + Math.round(val) + "</text>";
        }
        var onToday = todayIdx === i;
        svg += '<text x="' + cx.toFixed(1) + '" y="588" text-anchor="middle" font-size="12" font-weight="' + (onToday ? "800" : "600") + '" fill="' + (onToday ? "#FF6F3C" : "#7a8499") + '">' + esc(d.letter || "") + "</text>";
        if (onToday) {
          var pillW = 52, pillX = Math.max(thisX + 6, Math.min(cx - pillW / 2, thisX + thisW - pillW - 6));
          var lineTop = Math.min(y, 150) - 22;
          if (lineTop < 132) lineTop = 132;
          svg += '<line x1="' + cx.toFixed(1) + '" y1="' + (lineTop + 20) + '" x2="' + cx.toFixed(1) + '" y2="' + (base + 4) + '" stroke="#FF6F3C" stroke-width="2" stroke-dasharray="2 3"></line>';
          svg += '<rect x="' + pillX.toFixed(1) + '" y="' + lineTop + '" width="' + pillW + '" height="20" rx="10" fill="#FF6F3C"></rect>';
          svg += '<text x="' + (pillX + pillW / 2).toFixed(1) + '" y="' + (lineTop + 14) + '" text-anchor="middle" font-size="12" font-weight="800" fill="#ffffff">TODAY</text>';
        }
      });
      svg += '<text x="' + (thisX + thisW / 2).toFixed(1) + '" y="636" text-anchor="middle" font-size="12" font-weight="800" fill="#FF6F3C">\u25cf ' + esc(fmtDay(ws)) + " \u00b7 bars here are per day</text>";
      svg += "</g>";
    }
    svg += "</svg>";
    return svg;
  }
  global.V3SeasonStrip = { render: renderPlanChart };
})(typeof window !== "undefined" ? window : this);
;/* --- /js/lib/blocked-dates.js --- */
/* #2261 Blocked dates: one shared range list + in-page calendar popover (no browser dialogs).
   BlockedDates.html(ranges)           -> list markup (chips + "+ Add dates")
   BlockedDates.bind(root, opts)       -> wires it; opts:
     get()                -> current ranges array
     validate(ranges)     -> Promise<{ok, error}>   (server owns the rules, 422 shown inline)
     commit(ranges)       -> called with the new list once validated (or on remove)
     races()              -> [{race_date}] marked on the calendar
     today()              -> ISO date (defaults to the browser's today)
   Keyboard in the calendar: arrows move the day, Enter picks, Esc closes. */
(function (global) {
  'use strict';
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var LABELS_DEFAULT = ['Travel', 'Sick', 'Work', 'Other'];
  var MODES = { easy: 'Easy only', none: 'No training' };

  function esc(s) { return global.AppCommon.escapeHtml(s == null ? '' : s); }
  function iso(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function parse(s) { var p = String(s).slice(0, 10).split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function addDays(s, n) { var d = parse(s); d.setDate(d.getDate() + n); return iso(d); }
  function fmt(s) { var d = parse(s); return d.getDate() + ' ' + MONTHS[d.getMonth()]; }
  function modeOf(r) { return r.mode === 'easy' ? 'easy' : 'none'; }
  function mondayOf(s) { var d = parse(s); var off = (d.getDay() + 6) % 7; d.setDate(d.getDate() - off); return iso(d); }

  function html(ranges, today, o) {
    o = o || {};
    var t = o.keepPast ? '0000-00-00' : (today || iso(new Date()));
    var live = (ranges || []).map(function (r, i) { return { r: r, i: i }; }).filter(function (x) { return String(x.r.end).slice(0, 10) >= t; });
    return '<div class="bd" data-bd>' +
      '<div class="bd-list">' + live.map(function (x) {
        return '<span class="bd-chip"><button type="button" class="bd-edit" data-bd-edit="' + x.i + '" aria-label="Edit ' + esc(x.r.label || 'Blocked') + '">' +
          '<b>' + esc(x.r.label || o.defaultLabel || 'Blocked') + '</b> · ' + esc(fmt(String(x.r.start)) + ' – ' + fmt(String(x.r.end))) + (o.modes === false ? '' : ' · ' + MODES[modeOf(x.r)]) + '</button>' +
          '<button type="button" class="rv-btn rv-btn--icon" data-bd-del="' + x.i + '" aria-label="Remove ' + esc(x.r.label || 'Blocked') + '"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span>';
      }).join('') + '<button type="button" class="rv-btn rv-btn--secondary bd-add" data-bd-add>' + esc(o.addText || '+ Add dates') + '</button></div>' +
      '<div class="bd-host" data-bd-host></div></div>';
  }

  function bind(root, opts) {
    var LABELS = opts.labels || LABELS_DEFAULT, MODELESS = opts.modes === false;
    var wrap = root.querySelector('[data-bd]');
    if (!wrap) return null;
    var host = wrap.querySelector('[data-bd-host]');
    var today = (opts.today && opts.today()) || iso(new Date());
    var st = null;

    function close() { st = null; host.innerHTML = ''; if (opts.onClose) opts.onClose(); }

    function paint(focusDay) {
      if (!st) return;
      var races = {};
      ((opts.races && opts.races()) || []).forEach(function (r) { if (r && r.race_date) races[String(r.race_date).slice(0, 10)] = 1; });
      var curWeek = mondayOf(today);
      var months = [0, 1].map(function (k) {
        var first = parse(st.month); first.setMonth(first.getMonth() + k, 1);
        var lead = (first.getDay() + 6) % 7;
        var n = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
        var cells = '';
        for (var z = 0; z < lead; z++) cells += '<span></span>';
        for (var d = 1; d <= n; d++) {
          var c = new Date(first.getFullYear(), first.getMonth(), d), s = iso(c);
          var lo = st.start, hi = st.end || st.start;
          if (hi && lo && hi < lo) { var tmp = lo; lo = hi; hi = tmp; }
          var inr = lo && s >= lo && s <= hi;
          var cls = 'bd-day' + (inr ? ' on' : '') + (mondayOf(s) === curWeek ? ' wk' : '') + (s === today ? ' today' : '');
          cells += '<button type="button" class="' + cls + '" data-bd-day="' + s + '" tabindex="' + (s === st.cursor ? 0 : -1) + '"' +
            (races[s] ? ' title="Race day"' : '') + ' aria-label="' + esc(fmt(s)) + (races[s] ? ', race day' : '') + '"' +
            (inr ? ' aria-pressed="true"' : '') + '>' + d + (races[s] ? '<i class="bd-race" aria-hidden="true"></i>' : '') + '</button>';
        }
        return '<div class="bd-month"><b>' + MONTHS[first.getMonth()] + ' ' + first.getFullYear() + '</b>' +
          '<div class="bd-grid"><em>M</em><em>T</em><em>W</em><em>T</em><em>F</em><em>S</em><em>S</em>' + cells + '</div></div>';
      }).join('');
      var isFree = !opts.labels && LABELS.indexOf(st.label) < 0;
      host.innerHTML = '<div class="bd-pop" role="dialog" aria-label="Blocked dates">' +
        '<div class="bd-nav"><button type="button" class="rv-btn rv-btn--icon" data-bd-nav="-1" aria-label="Earlier months">‹</button>' +
        '<span class="rv-subtitle">' + (st.start ? (st.end ? fmt(st.start) + ' – ' + fmt(st.end) : 'Now click the last day') : 'Click the first day') + '</span>' +
        '<button type="button" class="rv-btn rv-btn--icon" data-bd-nav="1" aria-label="Later months">›</button></div>' +
        '<div class="bd-months">' + months + '</div>' +
        '<div class="bd-row">' + LABELS.map(function (l) {
          return '<button type="button" class="v3-chip-c bd-chipbtn' + (st.label === l ? ' on' : '') + '" data-bd-label="' + l + '">' + l + '</button>';
        }).join('') + (opts.labels ? '' : '<input class="rv-input bd-free" data-bd-free maxlength="30" placeholder="Other label" aria-label="Label" value="' + (isFree ? esc(st.label) : '') + '">') + '</div>' +
        (MODELESS ? '' : '<div class="bd-row">' + Object.keys(MODES).map(function (m) {
          return '<button type="button" class="v3-chip-c bd-chipbtn' + (st.mode === m ? ' on' : '') + '" data-bd-mode="' + m + '">' + MODES[m] + '</button>';
        }).join('') + '</div>') +
        '<div class="bd-err" data-bd-err role="alert"' + (st.error ? '' : ' hidden') + '>' + esc(st.error || '') + '</div>' +
        '<div class="bd-row bd-foot"><button type="button" class="rv-btn rv-btn--secondary" data-bd-cancel>Cancel</button>' +
         (st.index != null ? '<button type="button" class="rv-btn rv-btn--secondary bd-remove" data-bd-remove>Remove</button>' : '') +
        '<button type="button" class="rv-btn" data-bd-save' + (st.start ? '' : ' disabled') + '>Save</button></div></div>';
      wire();
      if (focusDay) { var el = host.querySelector('[data-bd-day="' + focusDay + '"]'); if (el) el.focus(); }
    }

    function pick(s) {
      if (!st.start || st.end) { st.start = s; st.end = null; }
      else if (s < st.start) { st.end = st.start; st.start = s; }
      else st.end = s;
      st.cursor = s;
      st.error = '';
      paint(s);
    }

    function moveCursor(delta) {
      var next = addDays(st.cursor, delta);
      st.cursor = next;
      var m0 = parse(st.month), m1 = new Date(m0.getFullYear(), m0.getMonth() + 1, 1), nd = parse(next);
      if (nd < m0) st.month = iso(new Date(nd.getFullYear(), nd.getMonth(), 1));
      else if (nd >= new Date(m1.getFullYear(), m1.getMonth() + 1, 1)) st.month = iso(new Date(nd.getFullYear(), nd.getMonth() - 1, 1));
      paint(next);
    }

    function wire() {
      var pop = host.querySelector('.bd-pop');
      pop.onkeydown = function (e) {
        if (e.key === 'Escape') { e.stopPropagation(); close(); var a = wrap.querySelector('[data-bd-add]'); if (a) a.focus(); return; }
        var t = e.target;
        if (!(t && t.getAttribute && t.getAttribute('data-bd-day'))) return;
        var d = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
        if (d) { e.preventDefault(); moveCursor(d); }
        else if (e.key === 'Enter') { e.preventDefault(); pick(t.getAttribute('data-bd-day')); }
      };
      pop.querySelectorAll('[data-bd-day]').forEach(function (b) { b.onclick = function () { pick(b.getAttribute('data-bd-day')); }; });
      pop.querySelectorAll('[data-bd-nav]').forEach(function (b) {
        b.onclick = function () { var m = parse(st.month); m.setMonth(m.getMonth() + parseInt(b.getAttribute('data-bd-nav'), 10), 1); st.month = iso(m); paint(); };
      });
      pop.querySelectorAll('[data-bd-label]').forEach(function (b) { b.onclick = function () { st.label = b.getAttribute('data-bd-label'); paint(); }; });
      pop.querySelectorAll('[data-bd-mode]').forEach(function (b) { b.onclick = function () { st.mode = b.getAttribute('data-bd-mode'); paint(); }; });
      var free = pop.querySelector('[data-bd-free]');
      if (free) free.oninput = function () { st.label = free.value; };
      pop.querySelector('[data-bd-cancel]').onclick = close;
      var rm = pop.querySelector('[data-bd-remove]');
      if (rm) rm.onclick = function () {
        var i = st.index;
        close();
        opts.commit((opts.get() || []).filter(function (_, j) { return j !== i; }), { op: 'remove', index: i });
      };
      pop.querySelector('[data-bd-save]').onclick = save;
    }

    function save() {
      if (!st.start) return;
      var lab = String(st.label || '').trim() || (opts.labels ? opts.labels[0] : 'Travel');
      var rec = MODELESS ? { start: st.start, end: st.end || st.start, label: lab } : { start: st.start, end: st.end || st.start, label: lab, mode: st.mode };
      var list = (opts.get() || []).slice();
      if (st.index != null) list[st.index] = Object.assign({}, list[st.index], rec); else list.push(rec);
      Promise.resolve(opts.validate ? opts.validate(list) : { ok: true }).then(function (res) {
        if (res && res.ok === false) {
          st.error = res.error || 'Those dates are not valid';
          var el = host.querySelector('[data-bd-err]');
          if (el) { el.textContent = st.error; el.hidden = false; }
          return;
        }
        var idx = st.index;
        close();
        opts.commit(list, { op: idx != null ? 'edit' : 'add', index: idx != null ? idx : list.length - 1 });
      });
    }

    function open(index) {
      var cur = index != null ? (opts.get() || [])[index] : null;
      var start = cur ? String(cur.start).slice(0, 10) : null;
      st = {
        index: index, start: start, end: cur ? String(cur.end).slice(0, 10) : null,
        label: cur ? (cur.label || LABELS[0]) : LABELS[0], mode: cur ? modeOf(cur) : 'none',
        cursor: start || today, error: ''
      };
      var m = parse(st.cursor);
      st.month = iso(new Date(m.getFullYear(), m.getMonth(), 1));
      paint(st.cursor);
    }

    var add = wrap.querySelector('[data-bd-add]');
    if (add) add.onclick = function () { open(null); };
    wrap.querySelectorAll('[data-bd-edit]').forEach(function (b) { b.onclick = function () { open(parseInt(b.getAttribute('data-bd-edit'), 10)); }; });
    wrap.querySelectorAll('[data-bd-del]').forEach(function (b) {
      b.onclick = function () {
        var i = parseInt(b.getAttribute('data-bd-del'), 10);
        opts.commit((opts.get() || []).filter(function (_, j) { return j !== i; }), { op: 'remove', index: i });
      };
    });
    return { open: open, close: close };
  }

  /* #2325: open the popover for one existing range from a tag (no list markup on the page). */
  function openFor(anchor, opts, index) {
    var float = document.createElement('div');
    float.className = 'bd-float';
    float.innerHTML = '<div class="bd" data-bd><div class="bd-host" data-bd-host></div></div>';
    document.body.appendChild(float);
    var r = anchor.getBoundingClientRect();
    float.style.cssText = 'position:absolute;z-index:60;top:' + Math.round(r.bottom + window.scrollY + 6) + 'px;left:' +
      Math.max(8, Math.round(r.left + window.scrollX)) + 'px';
    var userClose = opts.onClose;
    var api = bind(float, Object.assign({}, opts, { onClose: function () { if (float.parentNode) float.parentNode.removeChild(float); if (userClose) userClose(); } }));
    if (api) api.open(index);
    return api;
  }

  global.BlockedDates = { html: html, bind: bind, openFor: openFor };
})(window);
;/* --- /js/plan-settings-base-blocks.js --- */
/* V-3 Plan settings > Base blocks. Lists blocks, add / edit / remove (shared BlockedDates calendar picker),
   the suggested block after an A race with Confirm, and per-block weekly targets with steppers, the
   suggestion beside each value and Reset to suggestion. Every number comes from /api/base-blocks (owner:
   backend/services/base_targets.py); this file only lays out and sends edits. */
(function (global) {
  "use strict";
  var esc = function (s) { return global.AppCommon.escapeHtml(s == null ? "" : String(s)); };
  var API = "/api/base-blocks";
  var LABELS = ["Base", "Off-season"];
  var FIELDS = [
    { key: "run_count", title: "Runs", unit: " a week", step: 1, lo: 1, hi: 7 },
    { key: "z2_minutes", title: "Z2 minutes", unit: " min", step: 15, lo: 0, hi: 1500 },
    { key: "strides_sessions", title: "Strides", unit: " a week", step: 1, lo: 0, hi: 7 },
    { key: "strength_sessions", title: "Strength", unit: " a week", step: 1, lo: 0, hi: 7 },
    { key: "km", title: "Distance", unit: " km", step: 5, lo: 0, hi: 400, optional: true }
  ];
  var csrf = function (url, opts) {
    if (global.AppCommon && global.AppCommon.fetchWithCsrf) return global.AppCommon.fetchWithCsrf(url, opts);
    return fetch(url, Object.assign({ credentials: "same-origin" }, opts || {}));
  };
  function json(url, method, body) {
    return csrf(url, { method: method, headers: { "Content-Type": "application/json" }, body: body == null ? undefined : JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, status: r.status, body: j }; }, function () { return { ok: r.ok, status: r.status, body: {} }; }); });
  }
  function get(url) { return fetch(url, { credentials: "same-origin" }).then(function (r) { return r.json(); }); }
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function day(s) { var p = String(s).slice(0, 10).split("-"); return (+p[2]) + " " + MONTHS[+p[1] - 1] + " " + p[0]; }

  function value(f, t) { return t[f.key] == null ? "none" : (f.key === "km" ? Number(t[f.key]).toFixed(0) : t[f.key]) + f.unit; }
  function stepper(blockId, f, cur, sug) {
    var id = blockId + "-" + f.key;
    return '<div class="v3-rw" data-bb-row="' + esc(f.key) + '"><div class="v3-rl"><b>' + esc(f.title) + '</b><span class="bb-sugg">suggested ' +
      esc(sug == null ? "none" : (f.key === "km" ? Number(sug).toFixed(0) : sug) + f.unit) + '</span></div>' +
      '<div class="v3-stp"><button type="button" class="rv-btn rv-btn--icon" data-bb-step="' + esc(f.key) + '" data-dir="-1" aria-label="Less ' + esc(f.title) + '">−</button>' +
      '<b id="' + esc(id) + '-lab">' + esc(value(f, { [f.key]: cur })) + '</b>' +
      '<button type="button" class="rv-btn rv-btn--icon" data-bb-step="' + esc(f.key) + '" data-dir="1" aria-label="More ' + esc(f.title) + '">+</button></div></div>';
  }
  function blockHtml(b, wk) {
    var first = (wk && (wk.filter(function (w) { return w.kind === "build"; })[0] || wk[0])) || {};
    var sug = first.suggested || {};
    var rows = FIELDS.map(function (f) {
      var cur = b.targets && b.targets[f.key] != null ? b.targets[f.key] : (sug[f.key] != null ? sug[f.key] : null);
      return stepper(b.id, f, cur, sug[f.key]);
    }).join("");
    return '<div class="bb-block" data-bb-block="' + esc(b.id) + '"><div class="v3-rw"><div class="v3-rl"><b>' + esc(b.label) + '</b><span>' +
      esc(day(b.start_date) + " – " + day(b.end_date)) + '</span></div>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-bb-remove="' + esc(b.id) + '">Remove</button></div>' + rows +
      '<div class="v3-rw"><span class="v3-xs rv-subtitle">Progression from your last weeks; a stepper sets every week of the block.</span>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-bb-reset="' + esc(b.id) + '">Reset to suggestion</button></div></div>';
  }
  function suggestHtml(s) {
    if (!s) return "";
    return '<div class="bb-suggest" data-bb-suggest><span>Suggested after ' + esc(s.race_name || "your A race") + ': <b>' + esc(s.label) + "</b> " +
      esc(day(s.start_date) + " – " + day(s.end_date)) + '</span><button type="button" class="rv-btn" data-bb-confirm>Confirm</button></div>';
  }

  function mount(host) {
    if (!host) return;
    var st = { blocks: [], weeks: {}, suggestion: null };
    function paint() {
      var list = st.blocks.map(function (b) { return blockHtml(b, st.weeks[b.id]); }).join("");
      host.innerHTML = '<span class="rv-label">Base blocks</span>' + suggestHtml(st.suggestion) +
        (list || '<p class="rv-subtitle" data-bb-empty>No base blocks. Weeks outside a block keep the normal TSS plan.</p>') +
        (global.BlockedDates ? global.BlockedDates.html(st.blocks.map(function (b) { return { start: b.start_date, end: b.end_date, label: b.label }; }), null,
          { modes: false, keepPast: true, addText: "+ Add block", defaultLabel: "Base" }) : "") +
        '<p class="bb-err rv-subtitle" data-bb-err role="alert" hidden></p>';
      wire();
    }
    function err(msg) { var e = host.querySelector("[data-bb-err]"); if (e) { e.textContent = msg || ""; e.hidden = !msg; } }
    function fail(res) {
      var d = res && res.body && res.body.detail;
      err(typeof d === "string" ? d : (d && d.error ? d.field + ": " + d.error : "Could not save the block"));
    }
    function load() {
      return Promise.all([get(API), get(API + "/suggestion")]).then(function (r) {
        st.blocks = (r[0] && r[0].blocks) || [];
        st.suggestion = r[1] && r[1].suggestion;
        return Promise.all(st.blocks.map(function (b) {
          return get(API + "/" + b.id + "/targets").then(function (t) { st.weeks[b.id] = t.weeks || []; });
        }));
      }).then(paint, function () { host.innerHTML = '<p class="rv-subtitle">Could not load base blocks.</p>'; });
    }
    function wire() {
      var c = host.querySelector("[data-bb-confirm]");
      if (c) c.onclick = function () {
        var s = st.suggestion;
        json(API, "POST", { start_date: s.start_date, end_date: s.end_date, label: s.label, after_race_id: s.after_race_id }).then(function (r) { r.ok ? load() : fail(r); });
      };
      host.querySelectorAll("[data-bb-remove]").forEach(function (b) {
        b.onclick = function () { json(API + "/" + b.getAttribute("data-bb-remove"), "DELETE").then(function (r) { r.ok ? load() : fail(r); }); };
      });
      host.querySelectorAll("[data-bb-reset]").forEach(function (b) {
        b.onclick = function () { json(API + "/" + b.getAttribute("data-bb-reset"), "PATCH", { targets: {}, week_overrides: {} }).then(function (r) { r.ok ? load() : fail(r); }); };
      });
      host.querySelectorAll("[data-bb-step]").forEach(function (b) {
        b.onclick = function () {
          var el = b.closest("[data-bb-block]"), id = el.getAttribute("data-bb-block"), key = b.getAttribute("data-bb-step"), dir = +b.getAttribute("data-dir");
          var f = FIELDS.filter(function (x) { return x.key === key; })[0], blk = st.blocks.filter(function (x) { return x.id === id; })[0];
          var wk = st.weeks[id] || [], first = wk.filter(function (w) { return w.kind === "build"; })[0] || wk[0] || {};
          var cur = blk.targets && blk.targets[key] != null ? blk.targets[key] : (first.suggested || {})[key];
          var next = Math.max(f.lo, Math.min(f.hi, (cur == null ? 0 : Number(cur)) + dir * f.step));
          var targets = Object.assign({}, blk.targets || {}); targets[key] = next;
          json(API + "/" + id, "PATCH", { targets: targets }).then(function (r) { r.ok ? load() : fail(r); });
        };
      });
      if (global.BlockedDates) global.BlockedDates.bind(host, {
        labels: LABELS, modes: false,
        get: function () { return st.blocks.map(function (b) { return { start: b.start_date, end: b.end_date, label: b.label }; }); },
        races: function () { return []; },
        commit: commit
      });
    }
    function commit(list, meta) {
      var r = list[meta.index], b = st.blocks[meta.index];
      var call = meta.op === "remove" ? json(API + "/" + b.id, "DELETE")
        : meta.op === "edit" ? json(API + "/" + b.id, "PATCH", { start_date: r.start, end_date: r.end, label: r.label })
        : json(API, "POST", { start_date: r.start, end_date: r.end, label: r.label });
      call.then(function (res) { load().then(function () { if (!res.ok) fail(res); }); });
    }
    load();
    return { reload: load };
  }
  global.PlanSettingsBaseBlocks = { mount: mount };
})(window);
;/* --- /js/plan-settings-body-guard.js --- */
/* V-4 Plan settings > Weight (file name avoids the weight-page JS guard): on / off, goal weight, bands (% of body weight per week). Numbers and validation
   live in backend/services/weight_guard.py (API /api/weight-guard/settings); this file only lays out and sends edits. */
(function (global) {
  "use strict";
  var esc = function (s) { return global.AppCommon.escapeHtml(s == null ? "" : String(s)); };
  var API = "/api/weight-guard/settings";
  function send(method, body) {
    var opts = { method: method, credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined };
    var f = global.AppCommon && global.AppCommon.fetchWithCsrf ? global.AppCommon.fetchWithCsrf(API, opts) : fetch(API, opts);
    return f.then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); });
  }
  function band(label, key, v) {
    return '<div class="v3-rw"><div class="v3-rl"><b>' + esc(label) + '</b><span>% of body weight lost per week</span></div>' +
      '<span><input type="number" step="0.05" min="0" max="3" aria-label="' + esc(label) + ' low" data-wg-lo="' + key + '" value="' + esc(v[0]) + '" style="width:4.5em"> – ' +
      '<input type="number" step="0.05" min="0" max="3" aria-label="' + esc(label) + ' high" data-wg-hi="' + key + '" value="' + esc(v[1]) + '" style="width:4.5em"> %</span></div>';
  }
  function mount(host) {
    if (!host) return;
    function paint(st) {
      host.innerHTML = '<span class="rv-label">Weight</span>' +
        '<div class="v3-rw"><div class="v3-rl"><b>Weight guard</b><span>Trend and deficit warnings from your training signals. No food logging.</span></div>' +
        '<label><input type="checkbox" data-wg-enabled' + (st.enabled ? " checked" : "") + '> On</label></div>' +
        (st.enabled ? '<div class="v3-rw"><div class="v3-rl"><b>Goal weight</b><span>Optional</span></div><span><input type="number" step="0.1" data-wg-goal aria-label="Goal weight kg" value="' +
          esc(st.goal_weight_kg == null ? "" : st.goal_weight_kg) + '" style="width:5.5em"> kg</span></div>' +
          band("Base / off-season", "base", st.bands.base) + band("Build", "build", st.bands.build) +
          '<div class="v3-rw"><div class="v3-rl"><b>Peak, taper, race week</b><span>Maintenance, no deficit</span></div><span class="v3-mono">0 %</span></div>' +
          '<div class="v3-rw"><div class="v3-rl"><b>Use check-in sleep answer</b><span>Poor sleep raises the first warning</span></div><label><input type="checkbox" data-wg-sleep' + (st.sleep ? " checked" : "") + '> On</label></div>' +
          '<div class="v3-rw"><span class="rv-subtitle" data-wg-err hidden></span><button type="button" class="rv-btn rv-btn--secondary" data-wg-save>Save weight settings</button></div>' : "");
      var en = host.querySelector("[data-wg-enabled]");
      en.onchange = function () { send("PUT", { enabled: en.checked }).then(function (r) { if (r.ok) paint(r.body); }); };
      var save = host.querySelector("[data-wg-save]");
      if (save) save.onclick = function () {
        var bands = {};
        ["base", "build"].forEach(function (k) { bands[k] = [parseFloat(host.querySelector('[data-wg-lo="' + k + '"]').value), parseFloat(host.querySelector('[data-wg-hi="' + k + '"]').value)]; });
        var g = host.querySelector("[data-wg-goal]").value;
        var body = { bands: bands, sleep: host.querySelector("[data-wg-sleep]").checked };
        if (g === "") body.clear_goal = true; else body.goal_weight_kg = parseFloat(g);
        send("PUT", body).then(function (r) {
          if (r.ok) return paint(r.body);
          var e = host.querySelector("[data-wg-err]"), d = r.body && r.body.detail;
          e.textContent = (d && d.error) || "Could not save"; e.hidden = false;
        });
      };
    }
    fetch(API, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(paint, function () { host.innerHTML = '<p class="rv-subtitle">Could not load weight settings.</p>'; });
  }
  global.PlanSettingsWeight = { mount: mount };
})(window);
;/* --- /js/v3-season-readiness.js --- */
/* BB-6 (#2359): race readiness, compare, race warnings and Races nearby on the Season page (boards 24b, 24c, 24d).
   Every value and every sentence comes from the backend (race_readiness_checks, race_readiness_records,
   race_warnings, race_warning_actions). This file only draws them and sends the user's choices. No maths here. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s == null ? "" : s); };
  function api(url, opts) {
    if (global.AppCommon && global.AppCommon.fetchWithCsrf) return global.AppCommon.fetchWithCsrf(url, opts);
    return fetch(url, Object.assign({ credentials: "same-origin" }, opts || {}));
  }
  function postJson(url, body) {
    return api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  }
  function json(r) { if (!r.ok) throw new Error("http " + r.status); return r.json(); }
  function relayout() { document.dispatchEvent(new CustomEvent("v3:relayout")); }

  // Red and amber always come with an icon and a word, never colour alone.
  var STATUS = {
    ready: { icon: "✓", word: "Ready", cls: "ok" },
    watch: { icon: "!", word: "Watch", cls: "watch" },
    not_ready: { icon: "✕", word: "Not ready", cls: "bad" },
    neutral: { icon: "–", word: "Not checked", cls: "off" }
  };
  var LEVEL = { red: { icon: "✕", word: "Red" }, amber: { icon: "!", word: "Amber" } };

  function levelMark(level) {
    var l = LEVEL[level];
    if (!l) return "";
    return '<span class="v3-wmark v3-wmark--' + esc(level) + '" title="' + (level === "red" ? "Warning" : "Watch") + '" data-race-mark="' + esc(level) + '">' +
      '<i aria-hidden="true">' + l.icon + "</i>" + (level === "red" ? "Warning" : "Watch") + "</span>";
  }

  // ── Readiness row on race detail ──────────────────────────────────────────
  function tileHtml(c) {
    var s = STATUS[c.status] || STATUS.neutral;
    return '<div class="v3-rd-tile v3-rd-tile--' + s.cls + '" data-check="' + esc(c.key) + '">' +
      '<span class="v3-rd-th"><i class="v3-rd-ic" aria-hidden="true">' + s.icon + "</i><b>" + esc(c.label) + '</b></span>' +
      '<span class="v3-rd-tx">' + esc(c.text) + "</span>" +
      '<span class="v3-rd-st">' + esc(s.word) + "</span></div>";
  }

  function rowHtml(rd) {
    var key = rd.verdict_key;
    var s = STATUS[key] || STATUS.neutral;
    return '<section class="v3-rd" data-readiness-row role="button" tabindex="0" aria-label="Open the full readiness list">' +
      '<div class="v3-rd-head"><span class="rv-label">Race readiness</span>' +
      '<span class="v3-rd-verdict v3-rd-verdict--' + s.cls + '"><i aria-hidden="true">' + s.icon + "</i>" + esc(rd.verdict) + "</span>" +
      '<span class="v3-sm">' + esc(rd.ready_count) + " of " + esc(rd.counted) + ' ready</span>' +
      '<span class="v3-rd-more">Full list ›</span></div>' +
      '<div class="v3-rd-tiles">' + (rd.checks || []).map(tileHtml).join("") + "</div>" +
      (rd.next_step ? '<p class="v3-rd-next"><b>Most useful next:</b> ' + esc(rd.next_step) + "</p>" : "") + "</section>";
  }

  function modal(inner, label) {
    var host = document.createElement("div");
    host.className = "v3-rd-modal";
    host.innerHTML = '<div class="v3-drawer-bg" data-rd-close></div><div class="v3-rd-box" role="dialog" aria-label="' + esc(label) + '">' + inner + "</div>";
    document.body.appendChild(host);
    function close() { host.remove(); document.removeEventListener("keydown", onKey); }
    function onKey(e) { if (e.key === "Escape") close(); }
    document.addEventListener("keydown", onKey);
    host.querySelectorAll("[data-rd-close]").forEach(function (b) { b.onclick = close; });
    return { el: host, close: close };
  }

  function fullList(race, rd, hooks) {
    var inner = '<div class="v3-rd-mh"><div><span class="rv-label">Race readiness</span><h2 class="v3-rd-title">' + esc(race.name) + "</h2></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-rd-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<p class="v3-rd-sub"><b>' + esc(rd.verdict) + "</b> · " + esc(rd.ready_count) + " of " + esc(rd.counted) + " ready</p>" +
      '<ul class="v3-rd-list">' + (rd.checks || []).map(function (c) {
        var s = STATUS[c.status] || STATUS.neutral;
        return '<li class="v3-rd-li v3-rd-li--' + s.cls + '"><i class="v3-rd-ic" aria-hidden="true">' + s.icon + "</i><div><b>" + esc(c.label) + " · " + esc(s.word) + "</b>" +
          "<p>" + esc(c.text) + "</p>" + (c.next_step ? '<p class="v3-rd-fix">' + esc(c.next_step) + "</p>" : "") + "</div></li>";
      }).join("") + "</ul>" +
      (rd.next_step ? '<p class="v3-rd-next"><b>Most useful next:</b> ' + esc(rd.next_step) + "</p>" : "") +
      '<div class="v3-rd-mf"><button type="button" class="rv-btn rv-btn--secondary" data-rd-compare>Compare with an earlier race</button></div>';
    var m = modal(inner, "Race readiness");
    m.el.querySelector("[data-rd-compare]").onclick = function () { m.close(); compare(race); };
    if (hooks && hooks.onOpen) hooks.onOpen(m);
  }

  // ── Compare ───────────────────────────────────────────────────────────────
  var UNITS = { avg_load_4w: " TSS", longest_run_km: " km", avg_hr: " bpm", temperature_c: " °C" };
  function val(key, v) {
    if (v == null) return '<span class="v3-cmp-ns">not saved</span>';
    var n = Number(v);
    var s = key === "freshness" ? (n > 0 ? "+" + n : String(n)) : String(n);
    return esc(s + (UNITS[key] || ""));
  }

  function compareBody(race, out) {
    if (!out.this || !out.other) return '<p class="v3-rd-sub">' + esc(out.summary || "No earlier race to compare with.") + "</p>";
    var rows = out.rows.map(function (r) {
      var diff = r.verdict === "different";
      var word = r.verdict == null ? "not saved" : r.verdict;
      return '<tr class="' + (diff ? "v3-cmp-diff" : "") + '" data-cmp-row="' + esc(r.key) + '"><th scope="row">' + esc(r.label) + "</th><td>" + val(r.key, r.a) + "</td><td>" + val(r.key, r.b) + "</td>" +
        '<td class="v3-cmp-v">' + (diff ? '<i aria-hidden="true">●</i> ' : "") + esc(word) + "</td></tr>";
    }).join("");
    return '<table class="v3-cmp"><thead><tr><th></th><th>' + esc(out.this.name) + " · " + esc(out.this.date.slice(0, 4)) + "</th><th>" + esc(out.other.name) + " · " + esc(out.other.date.slice(0, 4)) +
      "</th><th></th></tr></thead><tbody>" + rows + "</tbody></table>" +
      (out.this.calculated_later || out.other.calculated_later ? '<p class="v3-sm">Marked “calculated later”: built from your history, not saved on the day before.</p>' : "") +
      '<p class="v3-rd-next">' + esc(out.summary) + "</p>";
  }

  function compare(race, otherId) {
    var m = modal('<div class="v3-rd-mh"><div><span class="rv-label">Compare race eves</span><h2 class="v3-rd-title">' + esc(race.name) + "</h2></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-rd-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div data-cmp-host><p class="v3-sm">Loading…</p></div>', "Compare");
    function load(oid) {
      var host = m.el.querySelector("[data-cmp-host]");
      api("/api/races/" + encodeURIComponent(race.id) + "/compare" + (oid ? "?other=" + encodeURIComponent(oid) : ""))
        .then(json).then(function (out) {
          var cur = oid || (out.other && out.other.race_id) || "";
          var opts = (out.options || []).map(function (o) {
            return '<option value="' + esc(o.id) + '"' + (o.id === cur ? " selected" : "") + ">" + esc(o.name) + " · " + esc(o.date) + "</option>";
          }).join("");
          host.innerHTML = '<label class="v3-cmp-pick">Compare with <select class="v3-in" data-cmp-pick aria-label="Other race">' + opts + "</select></label>" + compareBody(race, out);
          var sel = host.querySelector("[data-cmp-pick]");
          if (sel) sel.onchange = function () { load(sel.value); };
        }).catch(function () { host.innerHTML = '<p class="v3-ql-err" role="alert">Could not load the comparison. Nothing was changed.</p>'; });
    }
    load(otherId);
  }

  // ── After a race: temperature, asked once ─────────────────────────────────
  function askTemperature(race, slot) {
    api("/api/races/" + encodeURIComponent(race.id) + "/readiness-record").then(json).then(function (rec) {
      if (!rec.ask_temperature) return;
      var box = document.createElement("div");
      box.className = "v3-rd v3-rd-temp";
      box.setAttribute("data-temp-ask", "1");
      box.innerHTML = '<span class="rv-label">After the race</span><p class="v3-rd-sub">What was the temperature or weather on race day? It makes your next comparison better.</p>' +
        '<div class="v3-rd-temprow"><label class="v3-f">Temperature °C<input class="v3-in v3-mono" type="number" step="0.5" min="-30" max="60" data-temp-in style="max-width:120px"></label>' +
        '<button type="button" class="rv-btn rv-btn--primary" data-temp-save>Save</button><button type="button" class="rv-btn rv-btn--secondary" data-temp-skip>Skip</button></div>' +
        '<p class="v3-sm" data-temp-msg role="status"></p>';
      slot.appendChild(box);
      relayout();
      function done() { box.remove(); relayout(); }
      box.querySelector("[data-temp-skip]").onclick = function () {
        postJson("/api/races/" + encodeURIComponent(race.id) + "/result-temperature", { skip: true }).then(json).then(done)
          .catch(function () { box.querySelector("[data-temp-msg]").textContent = "Could not save. Nothing was changed."; });
      };
      box.querySelector("[data-temp-save]").onclick = function () {
        var v = parseFloat(box.querySelector("[data-temp-in]").value);
        if (isNaN(v)) { box.querySelector("[data-temp-msg]").textContent = "Type a temperature, or Skip."; return; }
        postJson("/api/races/" + encodeURIComponent(race.id) + "/result-temperature", { temperature_c: v }).then(json).then(done)
          .catch(function () { box.querySelector("[data-temp-msg]").textContent = "Could not save. Nothing was changed."; });
      };
    }).catch(function () {});
  }

  // ── Races nearby on an existing A race ────────────────────────────────────
  function nearbyHtml(c, undone) {
    return '<section class="v3-nb" data-nearby-card><div class="v3-nb-head"><span class="rv-label">Races nearby</span><b>' + esc(c.race_name) + " · A race</b>" +
      '<span class="v3-wmark v3-wmark--amber"><i aria-hidden="true">!</i>' + esc(c.count) + " to watch</span></div>" +
      '<ul class="v3-nb-list">' + c.races.map(function (r) {
        return "<li><b>" + esc(r.name) + '</b> <span class="v3-sm">' + esc(r.days_before) + " days before · " + esc(r.priority) + " · RPE " + esc(r.planned_rpe == null ? "–" : r.planned_rpe) + "</span></li>";
      }).join("") + "</ul>" +
      '<p class="v3-rd-sub">' + esc(c.text) + "</p>" +
      '<div class="v3-nb-act"><button type="button" class="rv-btn rv-btn--secondary" data-nb-dismiss>Dismiss</button>' +
      (c.can_set_all ? '<button type="button" class="rv-btn rv-btn--primary" data-nb-set>Set all to RPE 6</button>' : "") +
      (c.can_undo ? '<button type="button" class="rv-btn rv-btn--secondary" data-nb-undo>Undo</button>' : "") + "</div>" +
      '<p class="v3-sm" data-nb-msg role="status"></p></section>';
  }

  function nearby(race, slot, reload) {
    function paint() {
      api("/api/races/" + encodeURIComponent(race.id) + "/nearby").then(json).then(function (o) {
        var old = slot.querySelector("[data-nearby-card]");
        if (old) old.remove();
        if (!o.card) { relayout(); return; }
        slot.insertAdjacentHTML("beforeend", nearbyHtml(o.card));
        var card = slot.querySelector("[data-nearby-card]");
        function act(url, msg, refresh) {
          postJson(url).then(json).then(function () {
            if (refresh && reload) reload(); else paint();
          }).catch(function () { var m = card.querySelector("[data-nb-msg]"); if (m) m.textContent = "Could not do that. Nothing was changed."; });
        }
        var d = card.querySelector("[data-nb-dismiss]"), s = card.querySelector("[data-nb-set]"), u = card.querySelector("[data-nb-undo]");
        if (d) d.onclick = function () { act("/api/races/" + encodeURIComponent(race.id) + "/nearby/dismiss", "", false); };
        if (s) s.onclick = function () { act("/api/races/" + encodeURIComponent(race.id) + "/nearby/set-all", "", true); };
        if (u) u.onclick = function () { act("/api/races/" + encodeURIComponent(race.id) + "/nearby/undo", "", true); };
        relayout();
      }).catch(function () {});
    }
    paint();
  }

  // ── Mount on race detail ──────────────────────────────────────────────────
  var seq = 0;
  function mount(race, opts) {
    var slot = document.querySelector("[data-readiness-slot]");
    if (!slot || !race || !race.id) return;
    var my = ++seq;
    slot.innerHTML = "";
    if (race.done) {
      slot.innerHTML = '<div class="v3-rd-actions"><button type="button" class="rv-btn rv-btn--secondary" data-rd-open-compare>Compare with another race</button></div>';
      slot.querySelector("[data-rd-open-compare]").onclick = function () { compare(race); };
      askTemperature(race, slot);
      return;
    }
    api("/api/races/" + encodeURIComponent(race.id) + "/readiness").then(json).then(function (body) {
      if (my !== seq) return;
      var rd = body.readiness;
      if (rd && rd.window && rd.window.show) {
        slot.insertAdjacentHTML("afterbegin", rowHtml(rd));
        var row = slot.querySelector("[data-readiness-row]");
        function open() { fullList(race, rd); }
        row.onclick = open;
        row.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };
        var urlWant = new URLSearchParams(location.search).get("readiness");
        if (urlWant) open();
      }
      if ((race.priority || "A") === "A") nearby(race, slot, opts && opts.reload);
      relayout();
    }).catch(function () { /* the rest of the race detail stays */ });
  }

  // ── Add / edit race: warning with timeline and three choices ──────────────
  function timelineHtml(tl) {
    return '<ol class="v3-wl-tl">' + tl.map(function (t, i) {
      return "<li>" + (i > 0 && t.days_after_previous != null ? '<span class="v3-wl-gap">' + esc(t.days_after_previous) + " days</span>" : "") +
        "<b>" + esc(t.name) + '</b><span class="v3-sm">' + esc(t.date) + (t.priority ? " · " + esc(t.priority) : "") + "</span></li>";
    }).join("") + "</ol>";
  }

  function warnHtml(res, d) {
    var level = res.level;
    var l = LEVEL[level];
    var choices = res.choices;
    var chosen = d.warnChoice || "";
    function ch(key, extra) {
      var c = choices[key];
      return '<button type="button" class="v3-wl-ch' + (chosen === key ? " on" : "") + '" data-warn-choice="' + key + '" aria-pressed="' + (chosen === key ? "true" : "false") + '">' +
        "<b>" + esc(c.label) + '</b><span class="v3-sm">' + esc(c.text) + "</span>" + (extra || "") + "</button>";
    }
    var offer = choices && choices.easier && choices.easier.recovery_offer;
    var offerHtml = "";
    if (chosen === "easier" && offer) {
      offerHtml = '<label class="v3-wl-offer"><input type="checkbox" data-warn-offer' + (d.warnOffer ? " checked" : "") + "> " + esc(offer.text) + " Tick to confirm; it changes the recovery days of that race.</label>";
    }
    var easierExtra = choices && choices.easier && choices.easier.goal_time_seconds && chosen === "easier"
      ? '<span class="v3-sm">Goal set to ' + esc(d.warnGoalText || "") + "</span>" : "";
    return '<section class="v3-wl v3-wl--' + esc(level) + '" data-race-warn="' + esc(level) + '" role="alert">' +
      '<div class="v3-wl-head"><span class="v3-wmark v3-wmark--' + esc(level) + '"><i aria-hidden="true">' + l.icon + "</i>" + (level === "red" ? "Warning" : "Watch") + "</span></div>" +
      res.warnings.map(function (w) { return '<p class="v3-wl-tx">' + esc(w.text) + "</p>"; }).join("") +
      (res.timeline && res.timeline.length > 1 ? timelineHtml(res.timeline) : "") +
      (choices ? '<div class="v3-wl-chs">' + ch("make_b") + ch("easier", easierExtra) + ch("keep") + "</div>" + offerHtml : "") +
      '<p class="v3-sm">Warnings never block you from saving.</p></section>';
  }

  function checkForm(host, d, clock) {
    var box = host.querySelector("#v3-r-warn");
    if (!box) return;
    var seqNo = (d.warnSeq = (d.warnSeq || 0) + 1);
    if (!d.race_date || !d.distance_km) { box.innerHTML = ""; return; }
    postJson("/api/race-warnings", { id: d.id || null, name: d.name || null, date: d.race_date, distance_km: Number(d.distance_km), priority: d.priority,
      planned_rpe: d.planned_rpe || null, goal_time_seconds: d.goal_time_seconds || null })
      .then(json).then(function (res) {
        if (seqNo !== d.warnSeq) return;
        d.warnRes = res;
        if (!res.warnings || !res.warnings.length) { box.innerHTML = ""; d.warnChoice = ""; return; }
        if (res.choices && res.choices.easier && res.choices.easier.goal_time_seconds) d.warnGoalText = clock(res.choices.easier.goal_time_seconds);
        box.innerHTML = warnHtml(res, d);
        wireChoices(host, d, clock);
      }).catch(function () { if (seqNo === d.warnSeq) box.innerHTML = ""; });
  }

  function wireChoices(host, d, clock) {
    var box = host.querySelector("#v3-r-warn");
    box.querySelectorAll("[data-warn-choice]").forEach(function (b) {
      b.onclick = function () {
        var key = b.getAttribute("data-warn-choice"), c = d.warnRes.choices[key];
        d.warnChoice = key;
        if (key === "make_b") { d.priority = "B"; d.warnOffer = false; d.repaintKeepWarn = true; d.repaint(); return; }
        if (key === "easier") { if (c.goal_time_seconds) d.goal_time_seconds = c.goal_time_seconds; d.priority = "A"; d.repaintKeepWarn = true; d.repaint(); return; }
        d.priority = "A"; d.warnOffer = false; d.repaintKeepWarn = true; d.repaint();
      };
    });
    var off = box.querySelector("[data-warn-offer]");
    if (off) off.onchange = function () { d.warnOffer = off.checked; };
  }

  // Called after a successful save: the confirmed recovery offer is applied to the marathon through the normal race endpoint.
  function afterSave(d) {
    var res = d && d.warnRes, offer = res && res.choices && res.choices.easier && res.choices.easier.recovery_offer;
    if (d && d.warnChoice === "easier" && d.warnOffer && offer) {
      return api("/api/races/" + encodeURIComponent(offer.race_id), { method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_days: offer.recovery_days }) }).catch(function () {});
    }
    return Promise.resolve();
  }

  global.SeasonReadiness = { mount: mount, compare: compare, levelMark: levelMark, checkForm: checkForm, warnHtml: warnHtml, afterSave: afterSave, wireChoices: wireChoices };
})(window);
;/* --- /js/v3-season.js --- */
/* V3 Season tab, plan-settings drawer, race modal. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  var csrfFetch = function (url, opts) {
    if (global.AppCommon && global.AppCommon.fetchWithCsrf) return global.AppCommon.fetchWithCsrf(url, opts);
    return fetch(url, Object.assign({ credentials: "same-origin" }, opts || {}));
  };
  var SEASON_API = "/api/season";
  var OVERVIEW_API = "/api/v2/season/overview";
  var SEASON_UI_API = "/api/v2/season/ui";
  var LOAD_PLAN_API = "/api/load-plan";
  var LOAD_PLAN_PREVIEW = "/api/load-plan/preview";
  var LOAD_PLAN_APPLY = "/api/load-plan/apply";
  var PLAN_SETTINGS_API = "/api/plan-settings";
  var RACES_API = "/api/races";
  var WEEK_DRAFT_API = "/api/week-draft";
  var WEEK_DRAFT_PREVIEW = "/api/week-draft/preview";
  var PHASE = {
    build: "Build", easier: "Deload", mini_taper: "Mini-taper", recovery: "Recovery",
    blocked: "Blocked", peak: "Peak", taper: "Taper", race_week: "Race week"
  };
  var ROLE_CYCLE = ["run", "quality", "long", "strength", "rest"];
  var DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  var DIST_CHIPS = [
    { km: 5, label: "5K" }, { km: 10, label: "10K" },
    { km: 21.1, label: "21.1 km" }, { km: 42.2, label: "42.2 km" }
  ];
  var RPE_IF = [
    { rpe: 5, label: "easy long", if: "0.72" },
    { rpe: 6, label: "steady", if: "0.76" },
    { rpe: 7, label: "MP work", if: "0.80" },
    { rpe: 8, label: "marathon race", if: "0.80" },
    { rpe: 9, label: "half race", if: "0.90" }
  ];
  var PHASE_COLOR = {
    build: "#1f3b8a", easier: "#1f3b8a", peak: "#0b1530", mini_taper: "#8ba7e6",
    recovery: "#c3cbdb", blocked: "#c3cbdb", taper: "#f2c99a", race_week: "#f2c99a",
    Build: "#1f3b8a", Easier: "#1f3b8a", Deload: "#1f3b8a", Peak: "#0b1530", "Mini-taper": "#8ba7e6",
    Recovery: "#c3cbdb", Blocked: "#c3cbdb", Taper: "#f2c99a", "Race week": "#f2c99a"
  };
  var state = {
    season: null, plan: null, settings: null, startingCtl: 41, previewTimer: 0, raceDraft: null,
    overview: null, selectedRaceId: null, hoverWeek: null, gearOpen: false, dirty: false,
    savedSettings: null, weeksTable: false, hoverTimer: 0, histAll: false, addFor: null
  };

  function tab() {
    var q = new URLSearchParams(location.search);
    return q.get("tab") === "status" ? "status" : "season";
  }

  function parseClock(s) {
    var raw = String(s == null ? "" : s).trim();
    if (!raw) return null;
    var p = raw.split(":");
    if (p.length === 3) {
      return (parseInt(p[0], 10) || 0) * 3600 + (parseInt(p[1], 10) || 0) * 60 + (parseInt(p[2], 10) || 0);
    }
    if (p.length === 2) return (parseInt(p[0], 10) || 0) * 60 + (parseInt(p[1], 10) || 0);
    var n = parseInt(raw, 10);
    return isNaN(n) ? null : n;
  }

  function clock(sec) {
    if (sec == null || sec === "" || isNaN(sec)) return "—";
    sec = Math.max(0, Math.round(Number(sec)));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    if (h) return h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
    return m + ":" + String(s).padStart(2, "0");
  }

  function fmtDay(iso) {
    if (!iso) return "";
    var p = String(iso).slice(0, 10).split("-");
    if (p.length < 3) return String(iso);
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return parseInt(p[2], 10) + " " + months[parseInt(p[1], 10) - 1];
  }

  function distKm(km) {
    if (km == null || km === "") return "";
    var n = Number(km);
    if (!isFinite(n)) return "";
    return (Math.round(n * 10) / 10).toFixed(n % 1 ? 1 : (n === Math.round(n) ? 0 : 1)).replace(/\.0$/, "") + (n === Math.round(n) && n !== 5 && n !== 10 ? (n % 1 ? "" : "") : "");
  }

  function kmLabel(km) {
    if (km == null) return "";
    var n = Number(km);
    if (!isFinite(n)) return "";
    if (n >= 20.5 && n <= 21.6) return "21.1 km";
    if (n >= 41.5 && n <= 42.6) return "42.2 km";
    var one = Math.round(n * 10) / 10;
    return (one % 1 === 0 ? String(Math.round(one)) : one.toFixed(1)) + " km";
  }

  function phaseWords(w) {
    if (!w) return "";
    if (w.phase_label) return w.phase_label;
    return PHASE[w.phase] || String(w.phase || "").replace(/_/g, " ");
  }

  function priColor(p) {
    if (p === "A") return "#0b1530";
    if (p === "B") return "#b45309";
    return "#0f766e";
  }

  function rpeChipClass(n) {
    n = parseInt(n, 10) || 0;
    if (n <= 3) return "v3-rpe v3-rpe--easy";
    if (n <= 6) return "v3-rpe v3-rpe--mod";
    return "v3-rpe v3-rpe--hard";
  }

  function badgeHtml(pri, done) {
    var bg = done && pri === "A" ? "#8792a8" : priColor(pri);
    var fg = pri === "A" && !done ? "#e4ff52" : "#fff";
    return '<span class="v3-pr" style="background:' + bg + ";color:" + fg + '">' + esc(pri || "?") + "</span>";
  }

  function skeleton() {
    var root = document.getElementById("v3-season-root");
    if (!root) return;
    root.innerHTML = '<div class="v3-v4 v3-skel" aria-busy="true"><div class="v3-v4-split"><section class="rv-card" style="min-height:280px"></section><section class="rv-card" style="min-height:280px"></section></div><section class="rv-card" style="min-height:320px"></section></div>';
  }

  function raceCard(r) {
    var done = !!(r.done || r.status === "done" || r.result_sec || r.chip_time_sec || r.actual_time_seconds);
    var pri = r.priority || "A";
    var rpeN = r.planned_rpe;
    var rpe = done ? "done" : ("RPE " + (rpeN != null ? rpeN : ""));
    var target = clock(r.target_sec || r.goal_sec || r.goal_time_seconds);
    var tss = r.race_tss_estimate != null ? Math.round(r.race_tss_estimate) : (r.race_tss != null ? Math.round(r.race_tss) : "—");
    var estSec = r.status_estimate_sec;
    var est = pri === "C" ? "" : clock(estSec);
    var gap = (estSec != null && (r.target_sec || r.goal_sec || r.goal_time_seconds))
      ? Number(estSec) - Number(r.target_sec || r.goal_sec || r.goal_time_seconds)
      : null;
    var estColor = gap == null ? "" : (gap <= 0 ? "#15803d" : "#b91c1c");
    var note = r.plan_note || "";
    if (!note && pri === "A" && !done) note = "Peak + 3-week taper";
    if (!note && pri === "B" && !done) note = "5-day mini-taper · recalibrates";
    var meta = [fmtDay(r.race_date)];
    if (r.distance_km != null) meta.push(kmLabel(r.distance_km));
    var cardCls = "v3-rc";
    if (pri === "B" && !done) cardCls += " v3-rc--b";
    if (pri === "A" && !done) cardCls += " v3-rc--a";
    if (done) cardCls += " v3-rc--done";
    var rightLabel = done ? "Result" : (pri === "C" ? "TSS" : "Est · TSS");
    var rightVal = done
      ? '<b class="v3-big" style="color:#b91c1c">' + clock(r.result_sec || r.chip_time_sec || r.actual_time_seconds) + "</b>"
      : (pri === "C"
        ? '<b><span class="v3-ts">' + esc(String(tss)) + "</span></b>"
        : '<b><span style="color:' + estColor + '">' + esc(est) + '</span> <span class="v3-ts">' + esc(String(tss)) + "</span></b>");
    var g = r.estimate_guard || (r.estimate && r.estimate.guard) || null;
    var guardHtml = "";
    if (g && g.applied && !done && pri !== "C") {
      var hms = function (x) { return clock(x); };
      var tip = "Uncapped " + hms(g.uncapped_sec) + " · best recent marathon-equivalent " + hms(g.best_equiv_sec) +
        " · floor " + hms(g.floor_sec) + ". Lifts after a " + g.long_run_km + " km run is logged.";
      guardHtml = '<span class="v3-rp" data-estimate-guard title="' + esc(tip) + '">' + esc(g.note || "Capped by recent results") + "</span>";
    }
    return (
      '<button type="button" class="' + cardCls + '" data-race-id="' + esc(r.id) + '">' +
      '<span class="v3-rt">' + badgeHtml(pri, done) + '<span class="v3-rn">' + esc(r.name) + "</span>" +
      '<span class="' + (done ? "v3-rpe" : rpeChipClass(rpeN)) + '">' + esc(rpe) + "</span></span>" +
      '<span class="v3-rm">' + esc(meta.join(" · ")) + "</span>" +
      '<span class="v3-tg3"><span class="v3-tv"><i>Target</i><b class="v3-big">' + esc(target) + "</b></span>" +
      '<span class="v3-tv v3-tr"><i title="Time × intensity² × 100. RPE 5 = 0.72, 6 = 0.76, 7–8 = 0.80, 9 = 0.90.">' +
      rightLabel + "</i>" + rightVal + "</span></span>" +
      (note && !done ? '<span class="v3-rp">' + esc(note) + "</span>" : "") +
      guardHtml +
      "</button>"
    );
  }

  // BB-4: warnings come from the backend (race_warnings owner); this only draws them.
  function raceWarningsHtml() {
    var by = ov().race_warnings || {};
    var items = [];
    Object.keys(by).forEach(function (id) {
      (by[id].warnings || []).forEach(function (w) { items.push(w); });
    });
    if (!items.length) return "";
    var seen = {};
    return items.filter(function (w) { var k = w.rule + "|" + (w.earlier_id || "") + "|" + (w.later_id || ""); if (seen[k]) return false; seen[k] = 1; return true; })
      .sort(function (x, y) { return (x.level === "red" ? 0 : 1) - (y.level === "red" ? 0 : 1); })
      .map(function (w) {
        return '<div class="v3-warn v3-warn--' + esc(w.level) + '" data-race-warning="' + esc(w.rule) + '"><span class="v3-chip-check">' +
          (w.level === "red" ? "check" : "watch") + "</span><span>" + esc(w.text) + "</span></div>";
      }).join("");
  }

  // V-3: habit targets of a base week, as given by the overview (owner: base_targets).
  function baseTipHtml(w) {
    var t = w && w.base_targets;
    if (!t) return "";
    var bits = [t.run_count + " runs", t.z2_minutes + " Z2 min", t.strides_sessions + " strides", t.strength_sessions + " strength"];
    if (t.km) bits.push(t.km + " km");
    return '<div class="v3-mono" data-base-tip style="color:#e4ff52">Base targets · ' + esc(bits.join(" · ")) + "</div>";
  }

  function ov() { return state.overview || {}; }
  (function () { try { var q = new URLSearchParams(location.search).get("race"); if (q) state.selectedRaceId = q; } catch (e) { /* no URL params */ } })();
  // BB-6: the backend's warning level for a race (race_warnings owner), drawn as a mark with an icon and a word.
  /* #2384 phones and tablets (1024 px and narrower): charts are drawn for the real width, not scaled down. */
  function isNarrow() { return window.innerWidth <= 1024; }
  function chartPx() {
    var root = document.getElementById("v3-season-root");
    var w = root && root.clientWidth ? root.clientWidth : window.innerWidth;
    return Math.max(280, Math.min(w, window.innerWidth) - 36);
  }

  function warnMark(id) {
    var w = (ov().race_warnings || {})[id];
    return w && w.level && global.SeasonReadiness ? global.SeasonReadiness.levelMark(w.level) : "";
  }

  function listedRaces() {
    return (ov().races || collectSeasonRaces());
  }

  function selectedRace() {
    var races = listedRaces();
    var id = state.selectedRaceId;
    var found = races.filter(function (r) { return r.id === id; })[0];
    if (found && (showCompleted() || !found.done)) return found;
    var nextA = races.filter(function (r) { return r.priority === "A" && !r.done; })[0];
    var upcoming = races.filter(function (r) { return !r.done; });
    return nextA || upcoming[0] || races[races.length - 1] || null;
  }

  /* #2384 phones: the load chart opens with this week in view. */
  function scrollChartToNow() {
    if (!isNarrow()) return;
    var tl = document.querySelector(".v3-tl-scroll"), td = tl && tl.querySelector('line[stroke-dasharray="3 3"]');
    if (td) tl.scrollLeft = Math.max(0, td.x1.baseVal.value - 120);
    var sc = document.querySelector(".v3-plan-card .v3-chart-scroll");
    var band = sc && sc.querySelector("[data-this-week]");
    if (!band) return;
    var svg = sc.querySelector("svg"), vb = svg.viewBox.baseVal;
    var k = svg.getBoundingClientRect().width / vb.width;
    sc.scrollLeft = Math.max(0, band.x.baseVal.value * k - 36);
  }
  var narrowWas = null, narrowTimer = null;
  window.addEventListener("resize", function () {
    clearTimeout(narrowTimer);
    narrowTimer = setTimeout(function () {
      var n = isNarrow(), w = window.innerWidth;
      if (narrowWas === null) { narrowWas = n; state._lastW = w; return; }
      if ((n !== narrowWas || (n && Math.abs(w - (state._lastW || w)) > 40)) && ov().weeks) { narrowWas = n; state._lastW = w; renderSeason(); }
    }, 200);
  });

  function renderSeason() {
    var root = document.getElementById("v3-season-root");
    if (!root) return;
    var current = ov().current || {};
    var weeks = ov().weeks || (state.plan && state.plan.weeks) || [];
    var applied = (ov().summary && ov().summary.applied_to_training_at) || (state.plan && state.plan.applied_on);
    var range = (current.start || (state.plan && state.plan.season_start))
      ? (fmtDay(current.start || state.plan.season_start) + " → " + fmtDay(current.end || state.plan.season_end))
      : "";
    var sel = selectedRace();
    if (sel) state.selectedRaceId = sel.id;
    root.innerHTML =
      '<div class="v3-v4">' +
      renderPlanCard(weeks, range, applied) +
      '<div class="v3-v4-cols" id="v3-v4-cols">' +
      '<div class="v3-v4-col v3-v4-col--l">' + renderRaceList() + renderQualityLadders() + "</div>" +
      '<div class="v3-v4-col v3-v4-col--r">' + renderRaceDetail(sel) +
      '<section class="rv-card v3-card v3-gl" id="v3-goal-ladder"><span class="rv-label">Goal ladder</span><p class="v3-sm">Loading\u2026</p></section></div>' +
      "</div></div>";
    narrowWas = isNarrow(); state._lastW = window.innerWidth;
    bindV4();
    scrollChartToNow();
    if (global.SeasonReadiness && sel) global.SeasonReadiness.mount(sel, { reload: function () { return load(); } });
    loadGoalLadder();
    wireQualityLadders();
    syncRaceCardHeight();
    fitColumns();
  }

  // X-8: one collapsed chip ("⚠ 2 checks ›") instead of a banner per week. Text comes from the backend.
  function renderPlanWarnings() {
    var plan = state.plan || {};
    var items = plan.checks || (plan.warnings || []).map(function (m) { return { text: m }; });
    if (!items.length) return "";
    var n = items.length;
    var open = !!state.checksOpen;
    return '<div class="v3-checks" data-plan-checks>' +
      '<button type="button" class="v3-checks-chip" data-checks-toggle aria-expanded="' + (open ? "true" : "false") + '">' +
      "\u26A0 " + n + (n === 1 ? " check" : " checks") + " \u203A</button>" +
      '<ul class="v3-checks-list"' + (open ? "" : " hidden") + ">" +
      items.map(function (c) {
        return '<li title="' + esc(c.detail || "") + '">' + esc(c.text) + "</li>";
      }).join("") + "</ul></div>";
  }

  function legendHidden() { return isNarrow() && !state.legendOpen; }
  function legendToggle() {
    if (!isNarrow()) return "";
    return '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm v3-legend-btn" data-legend-toggle aria-expanded="' +
      (state.legendOpen ? "true" : "false") + '">Legend</button>';
  }

  function renderPlanCard(weeks, range, applied) {
    return '<section class="rv-card v3-card v3-plan-card" style="position:relative">' +
      '<div class="v3-card-h"><div class="v3-card-h-col"><span class="rv-label">Season &amp; load plan' +
      (range ? ' <span class="v3-range">· ' + esc(range) + "</span>" : "") + "</span>" +
      '<span class="rv-subtitle">Each season ends on its A race. Hover a week to see its sessions. Click to open it in Training.</span></div>' +
      '<div class="v3-card-h-actions">' +
      (applied ? '<span class="v3-applied">Applied to Training · ' + esc(fmtDay(applied)) + "</span>" : "") +
      '<button type="button" class="v3-gear' + (state.gearOpen ? " is-open" : "") + (state.dirty ? " is-dirty" : "") +
      '" id="v3-gear" aria-label="Load plan settings" aria-expanded="' + (state.gearOpen ? "true" : "false") +
      '"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0 1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l-.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06.06a2 2 0 1 1 2.83 2.83l.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg></button></div></div>' +
      renderPlanWarnings() +
      renderTimeline() +
      '<div class="v3-chart-block"><div class="v3-chart-scroll">' + renderPlanChart(weeks) + '</div>' +
      legendToggle() +
      '<div class="v3-legend"' + (legendHidden() ? " hidden" : "") + ">" +
      '<span class="v3-k"><i class="v3-sw" style="background:#6b7280"></i>done (past)</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--dash"></i>planned (past)</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#374151"></i>race done</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#FF6F3C"></i>done this week</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--stripe"></i>still planned</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--race"></i>race ahead</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#0F4C81"></i>planned training</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#7aa6d6"></i>planned race</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#e3f6dc"></i>+50 / <i class="v3-sw" style="background:#fde4e4"></i>\u221218 done vs plan</span></div></div>' +
      renderOutcome(weeks) +
      (state.weeksTable ? renderWeeksTable(weeks) : "") +
      (state.gearOpen ? renderCalibratePopover() : "") +
      "</section>";
  }

  function collectSeasonRaces() {
    var seasons = (state.season && state.season.seasons) || [];
    var idx = 0;
    seasons.forEach(function (s, i) { if (s.is_current) idx = i; });
    var out = [];
    var seen = {};
    seasons.forEach(function (s, i) {
      if (i !== idx && i !== idx - 1) return;
      (s.races || []).forEach(function (r) {
        if (r.id && seen[r.id]) return;
        if (r.id) seen[r.id] = true;
        out.push(r);
      });
    });
    out.sort(function (a, b) {
      var ad = a.done || a.status === "done" ? 0 : 1;
      var bd = b.done || b.status === "done" ? 0 : 1;
      if (ad !== bd) return ad - bd;
      return String(a.race_date) < String(b.race_date) ? -1 : 1;
    });
    return out;
  }

  function parkProjection() {
    var wrap = document.getElementById("v2-perf-projection-wrap");
    if (wrap) wrap.hidden = true;
  }

  function showCTargets() {
    return !!(ov().ui && ov().ui.show_c_race_targets);
  }

  function showCompleted() {
    return true; // toggle removed (#2069); the History tab lists them.
  }

  function visibleRaces() {
    var races = listedRaces();
    if (showCompleted()) return races;
    return races.filter(function (r) { return !r.done; });
  }

  function tssChip(r) {
    var n = r.tss != null ? Math.round(r.tss) : (r.race_tss_estimate != null ? Math.round(r.race_tss_estimate) : "");
    if (n === "") return "";
    var real = r.tss_source === "real" || r.done;
    return '<span class="v3-ts' + (real ? " v3-ts--real" : "") + '">' + esc(String(n)) + "</span>";
  }

  function errPct(v) {
    if (v == null) return "";
    return (v > 0 ? "+" : (v < 0 ? "\u2212" : "")) + Math.abs(v).toFixed(1) + "%";
  }

  function histRowHtml(r, sel) {
    var ran = r.chip_time_seconds != null || r.result_sec != null;
    var cls = "v3-rl-row v3-hist-row" + (sel && sel.id === r.id ? " is-on" : "") + (ran ? "" : " is-dns");
    var chip = ran ? esc(r.chip_time || r.result_time || clock(r.result_sec)) : "DNS";
    var bc = r.estimate_source === "backcast"
      ? '<span class="v3-bc" tabindex="0" role="img" aria-label="Backcast estimate" title="Backcast: the estimate was not stored before the race">b</span>' : "";
    var est = r.estimate ? esc(r.estimate) + bc : "\u2014";
    var use = r.has_calibration
      ? '<button type="button" class="v3-tgl v3-use' + (r.calibration_excluded ? "" : " on") + '" role="switch" aria-checked="' + (r.calibration_excluded ? "false" : "true") +
        '" title="' + (r.calibration_used ? "Used for estimate \u00b7 " + Number(r.calibration_weight).toFixed(1) : (r.calibration_excluded ? "Not used for the estimate" : "Counts towards your race estimate")) +
        '" aria-label="Use ' + esc(r.name) + ' in your race estimate" data-use-race="' + esc(r.id) + '" data-excluded="' + (r.calibration_excluded ? "1" : "0") + '"></button>'
      : '<span class="v3-use-none" title="No calibration for this race">\u2014</span>';
    var err = r.estimate_error_pct != null ? esc(errPct(r.estimate_error_pct)) : "\u2014";
    return '<div class="' + cls + '" data-select-race="' + esc(r.id) + '" role="button" tabindex="0">' +
      '<span class="v3-hs-date v3-mono">' + esc(r.date_label || fmtDay(r.date || r.race_date)) + "</span>" +
      '<span class="v3-rl-name"><b title="' + esc(r.name) + '">' + esc(r.name) + '</b><span class="v3-rm v3-rl-meta">' + esc(kmLabel(r.distance_km)) + ' · <button type="button" class="v3-link v3-hist-cmp" data-compare-race="' + esc(r.id) + '" aria-label="Compare ' + esc(r.name) + ' with another race">Compare</button></span></span>' +
      '<span class="v3-mono v3-rl-result">' + chip + "</span>" +
      '<span class="v3-mono v3-hs-est">' + est + "</span>" +
      '<b class="v3-hist-err v3-mono">' + err + "</b>" +
      '<span class="v3-hs-use">' + use + "</span></div>";
  }

  function raceRowHtml(r, sel, hoverId, gc) {
    var done = !!r.done;
    var pri = r.priority || "A";
    var on = sel && sel.id === r.id;
    var hl = hoverId && hoverId === r.id;
    var cls = "v3-rl-row";
    if (on) cls += " is-on";
    else if (pri === "B" && !done) cls += " is-b";
    else if (pri === "A" && !done) cls += " is-a";
    if (done) cls += " is-done";
    if (hl) cls += " is-hover";
    var time = done
      ? '<span class="v3-mono v3-rl-result">' + esc(r.result_time || clock(r.result_sec)) + "</span>"
      : (pri === "C" && !showCTargets()
        ? '<span class="muted" style="font-size:12px">' + esc(r.run_as || r.role || "long run") + "</span>"
        : '<span class="v3-mono" style="font-weight:700">' + esc(r.goal_time || clock(r.goal_sec)) + "</span>");
    var estInner = "";
    if (!done && pri !== "C") {
      estInner = '<span class="v3-mono" style="font-weight:700;color:' +
        ((r.estimate_sec != null && r.goal_sec != null && r.estimate_sec > r.goal_sec) ? "#b91c1c" : (on ? "#e4ff52" : "#0b1530")) +
        '">' + esc(r.estimate || clock(r.estimate_sec)) + "</span>";
    }
    var rpe = done
      ? '<span class="v3-rpe">done</span>'
      : '<span class="' + rpeChipClass(r.planned_rpe) + '">RPE ' + esc(String(r.planned_rpe)) + "</span>";
    var extra = "";
    if (gc && gc.race_id === r.id) {
      extra = '<div class="v3-gc-inline">Est ' + esc(clock(gc.gap_sec)) + ' slower than goal · <a href="#v3-goal-check" class="v3-lk" data-scroll-goal>Review goal ›</a></div>';
    }
    var meta = (r.date_label || fmtDay(r.date || r.race_date)) + " · " + kmLabel(r.distance_km);
    /* #2384 phones and tablets: line 2 = date, distance, goal or estimate, warning mark. */
    var goalEst = done ? "" : (pri === "C" ? "" : (r.estimate || r.estimate_sec != null ? "Est " + esc(r.estimate || clock(r.estimate_sec)) : (r.goal_time || r.goal_sec ? "Goal " + esc(r.goal_time || clock(r.goal_sec)) : "")));
    var m2 = '<span class="v3-rm v3-rl-m2">' + esc(meta) + (goalEst ? " · " + goalEst : "") + warnMark(r.id) + "</span>";
    return '<div class="' + cls + '" data-select-race="' + esc(r.id) + '" data-edit-race="1" role="button" tabindex="0" title="' + esc(r.name) + '">' +
      '<span class="v3-rl-name"><span class="v3-rl-name-line">' + badgeHtml(pri, done) +
      "<b title=\"" + esc(r.name) + "\">" + esc(r.name) + "</b>" + warnMark(r.id) + "</span>" +
      '<span class="v3-rm v3-rl-meta">' + esc(meta) + " · " + rpe + "</span>" + m2 + "</span>" +
      '<span class="v3-rl-time">' + time + "</span>" +
      '<span class="v3-rl-est">' + estInner + "</span>" +
      '<span class="v3-rl-tss">' + tssChip(r) + "</span>" +
      '<button type="button" class="v3-rl-consult" data-race-consult="' + esc(r.id) + '" aria-label="Consult" title="Copy 3 months, including race and PB points, for Claude"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg></button></div>' + extra;
  }

  function lastLine(l) {
    if (!l) return "No scored session yet";
    var ex = l.reps_total ? l.reps_on_target + "/" + l.reps_total + " reps on target" : (l.execution_pct != null ? l.execution_pct + "% executed" : "scored");
    var rpe = l.rpe != null ? " · RPE " + l.rpe + " vs plan " + l.planned_rpe : "";
    return l.step + " · " + l.date_label + " · " + ex + rpe;
  }

  function nextLine(l) {
    var n = l.next_planned;
    if (n) return "Next planned " + n.date_label + " · " + n.state;
    return l.not_planned_reason || "Not planned yet";
  }

  // One ladder component, shared by Performance › Season and Plan settings › Advanced (board 21a).
  // Every figure and every decision comes from the API; nothing is computed here.
  function ladderBannerHtml(b) {
    var rows = Object.keys(b.sessions || {}).map(function (k) {
      return (b.sessions[k] || []).slice(0, 1).map(function (x) {
        return '<li><b>' + esc(b.steps[k]) + "</b> from " + esc(x.name) + " · " + esc(x.date) + " · " + esc(x.reps) + "</li>";
      }).join("");
    }).join("");
    return '<div class="v3-ql-banner" role="status"><div class="v3-ql-bt"><b>' + esc(b.text) + "</b>" +
      (rows ? '<ul class="v3-ql-based">' + rows + "</ul>" : '<span class="v3-ql-src">' + esc((b.sources || []).join(" · ")) + "</span>") + "</div>" +
      '<span class="v3-ql-acts"><button type="button" class="rv-btn rv-btn--text" data-lq-change>Adjust</button>' +
      '<button type="button" class="rv-btn rv-btn--primary rv-btn--sm" data-lq-confirm>Confirm all</button></span></div>';
  }

  function ladderLastText(l) {
    if (l.last) return "Last: " + l.last.date_label + (l.last.name ? " \u00b7 " + l.last.name : "");
    var sf = l.plan && l.plan.suggested_from;
    return sf ? "Suggested from " + fmtDay(sf) : "No session yet";
  }

  function ladderStatusHtml(l) {
    var p = l.plan || {};
    var cur = (l.steps.filter(function (x) { return x.id === l.current; })[0] || {}).id || l.current;
    if (p.status === "in_plan") {
      return '<a class="v3-ql-status is-in" href="/training-log?tab=plan&week=' + esc(p.week_start || "") + '&highlight=' + esc(p.date || "") + '">\u2713 In plan \u00b7 ' + esc(p.date_label) + "</a>";
    }
    if (p.status === "priority") {
      return '<span class="v3-ql-status is-prio">\u2713 First in next draft</span><button type="button" class="v3-lk" data-lq-undo>Undo</button>';
    }
    return '<button type="button" class="rv-btn rv-btn--primary rv-btn--sm v3-ql-add" data-lq-add="' + esc(l.slot) + '" data-step="' + esc(cur) + '" aria-haspopup="dialog">+ Add to plan</button>';
  }

  function ladderRowHtml(l) {
    var nodes = l.steps.map(function (s) {
      return '<button type="button" class="v3-ql-step ' + esc(s.status) + '" data-lq-step="' + esc(s.id) + '" data-slot="' + esc(l.slot) +
        '" aria-expanded="false" title="' + esc(s.label || "") + '"><i>' + esc(s.id) + "</i></button>";
    }).join("");
    var curStep = l.steps.filter(function (x) { return x.id === l.current; })[0] || {};
    var d = curStep.detail || {};
    return '<div class="v3-ql-row" data-slot="' + esc(l.slot) + '">' +
      '<div class="v3-ql-name"><b>' + esc(l.title || l.slot) + "</b><span>" + esc(ladderLastText(l)) + "</span></div>" +
      '<div class="v3-ql-track">' + nodes + "</div>" +
      '<div class="v3-ql-foot"><div class="v3-ql-cur-line"><b>' + esc(d.title || l.now_text) + "</b>" + (d.at ? '<span class="v3-mono">' + esc(d.at) + "</span>" : "") + "</div>" +
      '<div class="v3-ql-stat">' + ladderStatusHtml(l) + "</div></div>" +
      '<div class="v3-ql-detail" role="dialog" hidden></div></div>';
  }

  function ladderSummaryHtml(q) {
    if (!q || !(q.ladders || []).length) return "";
    return (q.banner ? ladderBannerHtml(q.banner) : "") + q.ladders.map(ladderRowHtml).join("") +
      '<p class="v3-ql-rules" id="v3-ql-rules" hidden>' + esc(q.rules || "") + "</p>";
  }

  // Add to plan (#2336): Next draft (default) or This week. What This week replaces and why it is off come from the API.
  function addToPlanPopover(root, btn, reload, fail) {
    var slot = btn.getAttribute("data-lq-add"), step = btn.getAttribute("data-step");
    var row = btn.closest(".v3-ql-row"), box = row.querySelector(".v3-ql-detail");
    if (!box.hidden && box.getAttribute("data-add") === slot) { box.hidden = true; return; }
    box.setAttribute("data-add", slot); box.removeAttribute("data-step");
    box.classList.add("v3-ql-add-pop");
    box.innerHTML = '<p class="v3-sm">Loading\u2026</p>'; box.hidden = false;
    csrfFetch("/api/plan/session-priority/options?slot=" + encodeURIComponent(slot) + "&step=" + encodeURIComponent(step))
      .then(function (r) { if (!r.ok) throw new Error("opts"); return r.json(); })
      .then(function (o) {
        var tw = o.this_week || {};
        var twSub = tw.available
          ? (tw.replaces ? "Replaces " + esc(tw.replaces.title) + " on " + esc(tw.replaces.label) + ". You see it as a draft first." : "Goes in a free quality place. You see it as a draft first.")
          : esc(tw.reason || "Not possible this week.");
        box.innerHTML = '<div class="v3-ql-pophead"><b>Add ' + esc(step) + " " + esc(row.querySelector(".v3-ql-name b").textContent) + '</b></div>' +
          '<label class="v3-ql-opt"><input type="radio" name="ap-' + esc(slot) + '" value="next" checked><span><b>Next draft, first priority</b><small>The next draft places ' + esc(step) + ' first, then fills the rest.</small></span></label>' +
          '<label class="v3-ql-opt' + (tw.available ? "" : " is-off") + '"><input type="radio" name="ap-' + esc(slot) + '" value="week"' + (tw.available ? "" : " disabled") + '><span><b>This week</b><small>' + twSub + "</small></span></label>" +
          '<div class="v3-ql-popact"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-ap-cancel>Cancel</button><button type="button" class="rv-btn rv-btn--lime" data-ap-go>Add</button></div>';
        box.querySelector("[data-ap-cancel]").onclick = function () { box.hidden = true; btn.focus(); };
        box.querySelector("[data-ap-go]").onclick = function () {
          var which = box.querySelector("input:checked").value;
          var body = { slot: slot, step: step };
          if (which === "week" && tw.week_start) body.week = tw.week_start;
          csrfFetch("/api/plan/session-priority", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
            .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
            .then(function (x) {
              if (!x.ok) { box.querySelector(".v3-ql-popact").insertAdjacentHTML("beforebegin", '<p class="v3-ql-err" role="alert">' + esc((x.j && (x.j.reason || (typeof x.j.detail === "string" && x.j.detail))) || "Could not add it.") + "</p>"); return; }
              if (which === "week" && x.j.proposed) {
                location.href = "/training-log?tab=plan&week=" + encodeURIComponent(x.j.week_start) + "&highlight=" + encodeURIComponent(x.j.date);
              } else reload();
            }).catch(fail);
        };
        var first = box.querySelector("input:checked"); if (first) first.focus();
      }).catch(function () { box.innerHTML = '<p class="v3-ql-err" role="alert">Could not load the options. Nothing was changed.</p>'; });
  }

  function ladderWire(root, q, reload) {
    function post(slot, step) {
      return csrfFetch("/api/plan/ladder-state", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(step ? { slot: slot, step: step } : { slot: slot }) }).then(function (r) { if (!r.ok) throw new Error("ladder"); });
    }
    function fail() { var m = root.querySelector(".v3-ql-msg"); if (m) m.textContent = "Could not save. Nothing was changed."; }
    var c = root.querySelector("[data-lq-confirm]");
    if (c) c.onclick = function () {
      Promise.all(Object.keys(q.banner.steps).map(function (k) { return post(k, q.banner.steps[k]); })).then(reload).catch(fail);
    };
    root.querySelectorAll("[data-lq-undo]").forEach(function (u) {
      u.onclick = function () {
        csrfFetch("/api/plan/session-priority", { method: "DELETE" }).then(function (r) { if (!r.ok) throw new Error("undo"); }).then(reload).catch(fail);
      };
    });
    root.querySelectorAll("[data-lq-add]").forEach(function (b) {
      b.onclick = function () { addToPlanPopover(root, b, reload, fail); };
    });
    var ch = root.querySelector("[data-lq-change]");
    if (ch) ch.onclick = function () { var f = root.querySelector("[data-lq-step]"); if (f) f.focus(); };
    root.querySelectorAll("[data-lq-step]").forEach(function (b) {
      b.onclick = function () {
        var slot = b.getAttribute("data-slot"), id = b.getAttribute("data-lq-step");
        var l = q.ladders.filter(function (x) { return x.slot === slot; })[0];
        var st = l.steps.filter(function (x) { return x.id === id; })[0];
        var box = b.closest(".v3-ql-row").querySelector(".v3-ql-detail");
        if (!box.hidden && box.getAttribute("data-step") === id && !box.getAttribute("data-add")) { box.hidden = true; b.setAttribute("aria-expanded", "false"); return; }
        box.setAttribute("data-step", id); box.removeAttribute("data-add"); box.classList.remove("v3-ql-add-pop");
        box.innerHTML = '<div class="v3-ql-pophead"><b>' + esc(id) + " · " + esc(st.detail.title) + '</b><span class="v3-ql-popmeta">' +
          esc(st.detail.minutes) + " min · " + esc(st.detail.km) + ' km</span></div><ul>' +
          st.detail.lines.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>" +
          (st.status === "current" && !l.unconfirmed ? '<span class="v3-ql-cur">Current step</span>' : '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-lq-set>Set as current step</button>');
        box.hidden = false;
        b.setAttribute("aria-expanded", "true");
        var set = box.querySelector("[data-lq-set]");
        if (set) set.onclick = function () { post(slot, id).then(reload).catch(fail); };
      };
    });
  }

  function renderQualityLadders() {
    var q = ov().quality_ladders || {};
    if (!(q.ladders || []).length) return "";
    return '<section class="rv-card v3-card v3-ql" id="v3-quality-ladders"><div class="v3-ql-hd"><h2 class="rv-label v3-ql-title">Quality ladders</h2>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-ql-how" aria-expanded="false" aria-controls="v3-ql-rules">How steps move</button></div>' + ladderSummaryHtml(q) +
      '<span class="v3-xs v3-ql-msg" role="status"></span></section>';
  }

  function wireQualityLadders() {
    var root = document.getElementById("v3-quality-ladders");
    if (!root) return;
    ladderWire(root, ov().quality_ladders, function () { return load(); });
    var how = root.querySelector("#v3-ql-how"), rules = root.querySelector("#v3-ql-rules");
    if (how && rules) how.onclick = function () {
      rules.hidden = !rules.hidden; how.setAttribute("aria-expanded", rules.hidden ? "false" : "true"); fitColumns();
    };
  }

  function renderRaceList() {
    var savingHtml = state.saving ? '<p class="rv-subtitle" id="v3-saving" role="status">Saving…</p>' : "";
    return savingHtml + renderRaceListInner();
  }

  var HIST_LIMIT = 4;

  function raceTab(upcomingN) {
    var t = null;
    try { t = sessionStorage.getItem("v3-race-tab"); } catch (e) { /* private mode */ }
    if (t !== "upcoming" && t !== "history") t = null;
    if (!upcomingN) return "history";
    return t || "upcoming";
  }

  function setRaceTab(t) {
    try { sessionStorage.setItem("v3-race-tab", t); } catch (e) { /* private mode */ }
    state.histAll = false;
  }

  function renderRaceListInner() {
    var all = listedRaces();
    var upcoming = all.filter(function (r) { return !r.done; });
    var past = all.filter(function (r) { return r.done; }).sort(function (a, b) {
      return String(b.date || b.race_date) < String(a.date || a.race_date) ? -1 : 1;
    });
    var sel = selectedRace();
    var hoverId = state.hoverWeek && state.hoverWeek.race_id;
    var gc = (ov().goal_checks || [])[0];
    var onC = showCTargets();
    var tab = raceTab(upcoming.length);
    var tabs = '<div class="v3-rl-tabs" role="tablist" aria-label="Races">' + [["upcoming", "Upcoming", upcoming.length], ["history", "History", past.length]].map(function (t) {
      return '<button type="button" class="v3-rl-tab' + (tab === t[0] ? " is-on" : "") + '" role="tab" aria-selected="' + (tab === t[0]) + '" data-race-tab="' + t[0] + '">' +
        t[1] + " \u00b7 " + t[2] + "</button>";
    }).join("") + "</div>";
    var head, body, foot = "";
    if (tab === "history") {
      var shown = state.histAll ? past : past.slice(0, HIST_LIMIT);
      head = '<div class="v3-rl-head v3-hist-head"><span class="v3-hd">Date</span><span class="v3-hd">Race</span><span class="v3-hd">Chip</span><span class="v3-hd">Estimate</span><span class="v3-hd">Error</span><span class="v3-hd">Use</span></div>';
      body = shown.length ? shown.map(function (r) { return histRowHtml(r, sel); }).join("") : '<p class="rv-subtitle">No finished races yet.</p>';
      if (past.length > HIST_LIMIT) {
        foot = '<button type="button" class="v3-lk v3-show-all" id="v3-hist-all">' + (state.histAll ? "Show fewer" : "Show all " + past.length) + "</button>";
      }
      foot += '<p class="v3-xs v3-use-note">Use = counts towards your race estimate</p>';
    } else {
      head = '<div class="v3-rl-head"><span class="v3-hd">Race</span><span class="v3-hd">Time</span><span class="v3-hd">Est</span><span class="v3-hd v3-rl-tss">TSS</span><span class="v3-hd" aria-hidden="true"></span></div>';
      body = upcoming.length ? upcoming.map(function (r) { return raceRowHtml(r, sel, hoverId, gc); }).join("") : '<p class="rv-subtitle">No upcoming races. Add one.</p>';
    }
    return '<section class="rv-card v3-card v3-v4-races" id="v3-races"><div class="v3-card-h"><div class="v3-card-h-col"><span class="rv-label">Races</span>' +
      '<span class="rv-subtitle">Pick a race to see its plan and estimate.</span></div>' +
      '<div class="v3-card-h-actions"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-add-race">+ Add race</button></div></div>' +
      tabs +
      (tab === "upcoming" ? '<div class="v3-rl-toggles"><button type="button" class="v3-tgl v3-tgl-labeled' + (onC ? " on" : "") +
        '" role="switch" aria-checked="' + (onC ? "true" : "false") + '" id="v3-c-targets"><span class="v3-tk"></span><span class="v3-tgl-t">C-race targets</span></button></div>' : "") +
      head + '<div class="v3-rl-scroll">' + body + "</div>" + foot +
      '<div class="v3-rl-bottom">' +
      (tab === "upcoming" ? raceWarningsHtml() : "") +
      raceTssKey() +
      '<button type="button" class="v3-k-tip v3-tss-tip" tabindex="0" aria-label="How race time and TSS are counted" data-tip="Time is the finish for a completed race, or the goal for one still ahead. Race TSS = hours \u00d7 IF\u00b2 \u00d7 100. IF from planned RPE: 5 \u00b7 0.72 \u00b7 6 \u00b7 0.76 \u00b7 7 \u00b7 0.80 \u00b7 8 \u00b7 0.80 \u00b7 9 \u00b7 0.90. Real TSS replaces the estimate after the race.">?</button></div></div></section>';
  }

  function raceTssKey() {
    var t = ov().race_tss_totals || {};
    return '<div class="v3-tss-key"><span>Season race TSS \u00b7 ' + esc(String(t.done != null ? t.done : 0)) + " done \u00b7 " +
      esc(String(t.estimated != null ? t.estimated : 0)) + " still estimated</span>";
  }

  function basedOnLine(r) {
    var b = r.based_on;
    if (!b || !b.races || !b.races.length) return "";
    var parts = b.races.map(function (x) {
      return esc(x.name) + " " + esc(fmtDay(x.race_date)) + " (" + Number(x.share).toFixed(1) + ")";
    });
    return '<p class="rv-subtitle v3-based-on" id="v3-based-on">Based on: ' + parts.join(" \u00b7 ") + " \u2192 " + esc(errPct(b.correction_pct)) + "</p>";
  }

  function renderPastDetail(r) {
    var splitsNote = (r.goal_sec != null && r.result_sec != null)
      ? (r.result_sec <= r.goal_sec ? "Beat goal by " : "Missed goal by ") + clock(Math.abs(r.result_sec - r.goal_sec)) +
        " \u00b7 goal pace " + pacePerKm(r.goal_sec, r.distance_km) + " vs actual " + pacePerKm(r.result_sec, r.distance_km)
      : "";
    var excl = r.has_calibration
      ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-cal-exclude" data-excluded="' + (r.calibration_excluded ? "1" : "0") +
        '">' + (r.calibration_excluded ? "Include again" : "Exclude from calibration") + "</button>"
      : "";
    var run = r.workout_id
      ? '<p class="rv-subtitle">Matched run \u00b7 <a href="#" class="v3-lk" data-open-run="' + esc(r.workout_id) + '">Open session \u203a</a></p>'
      : '<p class="rv-subtitle">No matched run.</p>';
    return '<div class="v3-past-view" id="v3-past-view"><div class="v3-kpis">' +
      '<div class="v3-kpi"><i>Result</i><b>' + esc(r.chip_time || r.result_time || clock(r.result_sec)) + "</b></div>" +
      '<div class="v3-kpi"><i>Race-eve estimate</i><b>' + esc(r.estimate || "\u2014") + "</b><span>" +
      (r.estimate_source === "backcast" ? "backcast" : "") + "</span></div>" +
      '<div class="v3-kpi"><i>Error</i><b>' + esc(errPct(r.estimate_error_pct) || "\u2014") + "</b></div>" +
      '<div class="v3-kpi"><i>Calibration weight</i><b>' + (r.calibration_used ? Number(r.calibration_weight).toFixed(2) : "\u2014") +
      "</b><span>" + (r.calibration_excluded ? "excluded" : (r.calibration_used ? "used" : "left out")) + "</span></div></div>" +
      (splitsNote ? '<p class="rv-subtitle">Splits vs goal: ' + esc(splitsNote) + "</p>" : "") + run +
      '<div class="v3-past-actions"><button type="button" class="rv-btn rv-btn--secondary" id="v3-recalibrate-past">Recalibrate</button>' + excl +
      '<span id="v3-past-slot"></span></div></div>';
  }

  // #2358: both columns end on one line. The gap-to-goal chart takes the spare height (220-420 px); layout only, no domain maths.
  var GAP_MIN = 220, GAP_MAX = 420, fitBusy = false;
  function fitColumns(pass) {
    var cols = document.getElementById("v3-v4-cols");
    var body = cols && cols.querySelector(".v3-gap-body");
    var svg = body && body.querySelector("svg.v3-gap-svg");
    var sel = selectedRace();
    if (!cols || !svg || !sel || fitBusy || window.innerWidth <= 1000) return;
    var l = cols.querySelector(".v3-v4-col--l"), r = cols.querySelector(".v3-v4-col--r");
    cols.classList.add("is-measuring");
    var diff = l.offsetHeight - r.offsetHeight, h0 = svg.getBoundingClientRect().height;
    cols.classList.remove("is-measuring");
    var w = svg.getBoundingClientRect().width, vb = svg.viewBox.baseVal;
    if (!h0 || !w || !vb || !vb.width) return;
    var scale = w / vb.width, target = Math.max(GAP_MIN, Math.min(GAP_MAX, h0 + diff));
    if (Math.abs(target - h0) < 3) return;
    var cur = state.gapPlotH || GAP_PLOT_H;
    state.gapPlotH = Math.max(80, cur + (target - h0) / scale);
    fitBusy = true;
    body.innerHTML = renderEstimateChart(sel, true);
    fitBusy = false;
    if (!pass) fitColumns(1);
  }
  document.addEventListener("v3:relayout", function () { state.gapPlotH = null; fitColumns(); });
  var fitTimer = null;
  window.addEventListener("resize", function () {
    clearTimeout(fitTimer);
    fitTimer = setTimeout(function () { state.gapPlotH = null; var b = document.querySelector("#v3-v4-cols .v3-gap-body"); var sel = selectedRace(); if (b && sel) { b.innerHTML = renderEstimateChart(sel, true); fitColumns(); } }, 150);
  });

  function syncRaceCardHeight() {
    var card = document.querySelector(".v3-v4-races");
    if (!card) return;
    card.style.maxHeight = "";
    card.style.height = "";
  }

  function pacePerKm(sec, km) {
    if (!sec || !km) return "";
    var p = Math.round(sec / km);
    var m = Math.floor(p / 60), s = p % 60;
    return m + ":" + String(s).padStart(2, "0") + " /km";
  }

  function renderRaceDetail(r) {
    if (!r) return '<section class="rv-card v3-card"><p class="rv-subtitle">Pick a race.</p></section>';
    var pri = r.priority || "A";
    var done = !!r.done;
    var days = r.days != null ? r.days : "";
    var meta = [r.date_label || fmtDay(r.date || r.race_date), kmLabel(r.distance_km), r.role || "", r.notes || "", days !== "" ? ("in " + days + " days") : ""].filter(Boolean).join(" · ");
    var gapSec = (r.estimate_sec != null && r.goal_sec != null) ? r.estimate_sec - r.goal_sec : null;
    var gapGood = gapSec != null && gapSec <= 0;
    var tiles = "";
    if (pri === "C" && !done) {
      tiles = '<div class="v3-kpis v3-kpis-c"><div class="v3-kpi"><i>Planned effort</i><b>RPE ' + esc(String(r.planned_rpe)) + "</b><span>IF " + (r.if != null ? Number(r.if).toFixed(2) : "") + "</span></div>" +
        '<div class="v3-kpi"><i>Run as</i><b>' + esc(r.run_as || r.role || "long run") + "</b><span>replaces the long run</span></div>" +
        '<div class="v3-kpi"><i>Race TSS</i><b>' + esc(String(r.tss != null ? r.tss : "—")) + "</b><span>estimated</span></div></div>" +
        '<p class="rv-subtitle">This week in Training · <a class="v3-lk" href="/v2/training/plan?week=' + esc(String(r.date || r.race_date || "").slice(0, 10)) + '">Open week</a></p>';
    } else if (done) {
      tiles = '<div class="v3-kpis"><div class="v3-kpi"><i>Result</i><b style="color:#b91c1c">' + esc(r.result_time || clock(r.result_sec)) + "</b></div>" +
        '<div class="v3-kpi"><i>Race TSS</i><b>' + esc(String(r.tss != null ? r.tss : "—")) + "</b><span>real</span></div>" +
        '<div class="v3-kpi"><i>Estimate on the day</i><b>' + esc(r.estimate || "—") + "</b></div></div>";
    } else {
      tiles = '<div class="v3-kpis">' +
        '<div class="v3-kpi"><i>Goal</i><b>' + esc(r.goal_time || clock(r.goal_sec)) + "</b><span>" + esc(pacePerKm(r.goal_sec, r.distance_km)) + "</span></div>" +
        '<div class="v3-kpi"><i>Estimate</i><b style="color:' + (gapGood ? "#15803d" : "#b91c1c") + '">' + esc(r.estimate || clock(r.estimate_sec)) + "</b><span>" +
        (r.estimate_range_sec ? ("±" + clock(r.estimate_range_sec)) : "") + "</span></div>" +
        '<div class="v3-kpi"><i>Gap</i><b style="color:' + (gapGood ? "#15803d" : "#b91c1c") + '">' +
        (gapSec == null ? "—" : ((gapGood ? "−" : "+") + clock(Math.abs(gapSec)))) + "</b><span>" + (gapGood ? "on track" : "behind") + "</span></div>" +
        '<div class="v3-kpi"><i>Planned effort</i><b>RPE ' + esc(String(r.planned_rpe)) + "</b><span>IF " + (r.if != null ? Number(r.if).toFixed(2) : "") + "</span></div>" +
        '<div class="v3-kpi"><i>Race TSS</i><b>' + esc(String(r.tss != null ? r.tss : "—")) + "</b><span>est. from " + esc(r.estimate || clock(r.estimate_sec)) + "</span></div></div>";
      var mv = r.estimate_move;
      if (mv && mv.delta_sec) {
        var G = global.SeasonGapChart || {};
        var signed = G.formatGapMinutes ? G.formatGapMinutes(mv.delta_sec / 60) : clock(Math.abs(mv.delta_sec));
        tiles += '<span class="rv-subtitle">Moved ' + signed + " since " + esc(fmtDay(mv.since)) + ": " +
          esc(mv.reason || "fitness inputs changed") + "</span>";
      }
    }
    if (!done && r.pacing_plan_label) tiles += '<p class="rv-subtitle" id="v3-race-pacing"><b>' + esc(r.pacing_plan_label) + "</b></p>";
    var chart = (pri === "A" || pri === "B") && !done ? renderEstimateChart(r) : "";
    var basedOn = !done ? basedOnLine(r) : "";
    var pastView = done ? renderPastDetail(r) : "";
    var goalCheck = (pri === "A" || pri === "B") && !done ? renderGoalCheck(r) : "";
    return '<section class="rv-card v3-card v3-v4-race-panel"><div class="v3-card-h v3-race-head"><div class="v3-race-id">' +
      badgeHtml(pri, done).replace("v3-pr", "v3-pr v3-pr-lg") +
      '<div class="v3-race-name"><span class="v3-race-title">' + esc(r.name) + '</span><span class="v3-rm v3-race-meta">' + esc(meta) + "</span></div></div>" +
      '<span class="v3-race-actions"><button type="button" class="rv-btn rv-btn--secondary" id="v3-edit-race">Edit race</button>' +
      ((pri === "A" || pri === "B") && !done ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-recalibrate">Recalibrate</button>' : "") +
      "</span></div>" + tiles + '<div class="v3-readiness-slot" data-readiness-slot></div>' + chart + goalCheck +
      (done && r.id ? '<section class="v3-pacing-check" hidden data-pacing-url="/api/races/' + encodeURIComponent(r.id) + '/pacing-check"></section>' : "") + "</section>";
  }

  function pillName(name) {
    var s = String(name || "");
    if (/osaka/i.test(s)) return "Osaka";
    if (/bangsaen\s*21/i.test(s) || /bangsaen21/i.test(s)) return "Bangsaen21";
    return s.replace(/\s+Marathon$/i, "").replace(/\s+Half.*$/i, "") || s;
  }

  function renderGapPills(r) {
    var abs = listedRaces().filter(function (x) {
      return !x.done && (x.priority === "A" || x.priority === "B");
    });
    if (abs.length < 2) return "";
    return '<span class="v3-gap-pills">' + abs.map(function (x) {
      return '<button type="button" class="v3-gap-pill' + (x.id === r.id ? " is-on" : "") +
        '" data-select-race="' + esc(x.id) + '">' + esc(pillName(x.name)) + "</button>";
    }).join("") + "</span>";
  }

  var GAP_PLOT_H = 280;
  function renderEstimateChart(r, onlySvg) {
    var G = global.SeasonGapChart || {};
    var proj = ((ov().projections || []).filter(function (p) { return p.race_id === r.id; })[0]) || {};
    var series = proj.series || [];
    var goal = proj.goal_sec || r.goal_sec;
    var now = r.estimate_sec || proj.forecast_sec;
    var lo = proj.range_low_sec;
    var hi = proj.range_high_sec;
    var results = proj.results || [];
    var todayIso = (ov().today || "").slice(0, 10);
    var start = proj.x_start || todayIso;
    var end = proj.x_end || String(r.date || r.race_date || "").slice(0, 10);
    var title = '<div class="v3-gap-h"><span class="rv-label">Gap to goal · ' + esc(r.name) +
      "</span>" + renderGapPills(r) +
      '<div class="v3-legend"><span class="v3-k"><i class="v3-sw v3-sw--est"></i>Estimate</span>' +
      '<span class="v3-k"><i class="v3-sw" style="background:#dbe6fb"></i>Forecast range</span>' +
      '<span class="v3-k"><i class="v3-sw v3-sw--goal"></i>Goal</span></div></div>';
    if (!goal) {
      return title + '<div class="v3-gap-empty"><p class="rv-subtitle">Set a goal to see the gap</p>' +
        '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-set-goal-chart">Set a goal</button></div>';
    }
    var gapNow = G.gapMinutes(now, goal);
    var gapLo = G.gapMinutes(lo, goal);
    var gapHi = G.gapMinutes(hi, goal);
    var histStart = series[0] && series[0].date;
    var carried = (G.carryForward && series.length)
      ? G.carryForward(series, histStart || start, todayIso || end)
      : series.slice();
    var gaps = [];
    carried.forEach(function (p) {
      var g = G.gapMinutes(p.value, goal);
      if (g != null) gaps.push(g);
    });
    [gapNow, gapLo, gapHi, 0].forEach(function (g) { if (g != null) gaps.push(g); });
    var gmin = Math.min.apply(null, gaps);
    var gmax = Math.max.apply(null, gaps);
    var ticks = G.gapTicks(gmin, gmax);
    gmin = ticks[0];
    gmax = ticks[ticks.length - 1];
    var narrowG = isNarrow();
    var plotTop = 48, plotH = state.gapPlotH || GAP_PLOT_H, plotBot = plotTop + plotH, x0 = 88, x1 = 1148, svgW = 1400, plotW = x1 - x0;
    if (narrowG) { plotH = 220; plotBot = plotTop + plotH; svgW = Math.max(chartPx(), 640); x0 = 52; x1 = svgW - 150; plotW = x1 - x0; }
    function x(iso) { return G.xForDate(iso, start, end, x0, x1, todayIso, 0.1); }
    function y(gap) {
      return plotTop + ((gmax - gap) / Math.max(1e-6, gmax - gmin)) * plotH;
    }
    var y0 = y(0);
    var nx = todayIso ? x(todayIso) : x0;
    var pastW = Math.max(0, Math.min(plotW, nx - x0));
    var futW = Math.max(0, x1 - nx);
    var svg = '<div class="v3-chart-scroll v3-gap-scroll"><svg class="v3-svg v3-gap-svg' + (narrowG ? ' v3-gap-svg--px' : '') + '" viewBox="0 0 ' + svgW + ' @@H@@" role="img" aria-label="Gap to goal"' + (narrowG ? ' style="width:' + svgW + 'px;min-width:' + svgW + 'px"' : "") + '>';
    svg += '<defs><clipPath id="v3-gap-plot"><rect x="' + x0 + '" y="' + plotTop + '" width="' + plotW + '" height="' + plotH + '"></rect></clipPath></defs>';
    svg += '<rect x="' + x0 + '" y="' + plotTop + '" width="' + pastW + '" height="' + Math.max(0, y0 - plotTop) +
      '" fill="#ececec"></rect>';
    svg += '<rect x="' + x0 + '" y="' + y0 + '" width="' + pastW + '" height="' + Math.max(0, plotBot - y0) +
      '" fill="#e8ebe8"></rect>';
    if (futW > 0) {
      svg += '<rect x="' + nx + '" y="' + plotTop + '" width="' + futW + '" height="' + Math.max(0, y0 - plotTop) +
        '" fill="#fde8e8" fill-opacity="0.4"></rect>';
      svg += '<rect x="' + nx + '" y="' + y0 + '" width="' + futW + '" height="' + Math.max(0, plotBot - y0) +
        '" fill="#dff5d6" fill-opacity="0.4"></rect>';
    }
    ticks.forEach(function (tk) {
      var yy = y(tk);
      svg += '<line x1="' + x0 + '" y1="' + yy + '" x2="' + x1 + '" y2="' + yy + '" stroke="#eef1f7"></line>';
      svg += '<text x="' + (x0 - 12) + '" y="' + (yy + 5) + '" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="16" fill="#56627f">' +
        G.formatGapTick(tk) + "</text>";
    });
    svg += '<line x1="' + x0 + '" y1="' + plotBot + '" x2="' + x1 + '" y2="' + plotBot + '" stroke="#dfe5f1"></line>';
    svg += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#15803d" stroke-width="1.5" stroke-dasharray="5 4"></line>';
    svg += '<text x="' + (x0 + 8) + '" y="' + (y0 - 8) + '" font-size="16" font-weight="700" fill="#15803d">Goal ' +
      esc(clock(goal)) + "</text>";
    if (now && lo != null && hi != null && todayIso && futW >= 40) {
      svg += '<polygon points="' + nx + "," + y(gapNow) + " " + x1 + "," + y(gapHi) + " " + x1 + "," + y(gapLo) +
        '" fill="#dbe6fb"></polygon>';
    }
    if (carried.length >= 2) {
      var xy = carried.map(function (p) { return { x: x(p.date), y: y(G.gapMinutes(p.value, goal)) }; });
      var pastXy = [];
      var futXy = [];
      xy.forEach(function (p, i) {
        if (p.x <= nx) pastXy.push(p);
        if (p.x >= nx) futXy.push(p);
        if (i && xy[i - 1].x < nx && p.x > nx) {
          var mid = { x: nx, y: xy[i - 1].y };
          pastXy.push(mid);
          futXy.unshift(mid);
        }
      });
      if (pastXy.length && pastXy[pastXy.length - 1].x < nx) {
        pastXy.push({ x: nx, y: pastXy[pastXy.length - 1].y });
      }
      function gapPoly(pts, color) {
        if (pts.length < 2) return "";
        var stepped = G.stepPoints(pts);
        return '<polyline points="' + stepped.map(function (pt) { return pt.x + "," + pt.y; }).join(" ") +
          '" fill="none" stroke="' + color + '" stroke-width="2.5" stroke-linejoin="round" clip-path="url(#v3-gap-plot)"></polyline>';
      }
      svg += gapPoly(pastXy, "#8b93a7");
      svg += gapPoly(futXy, "#1f3b8a");
    }
    var resultXs = results.map(function (res) { return x(res.date); });
    (G.monthFirsts ? G.monthFirsts(start, end) : []).forEach(function (iso) {
      var mx = x(iso);
      if (resultXs.some(function (rx) { return Math.abs(rx - mx) < 56; })) return;
      svg += '<text x="' + mx + '" y="' + (plotBot + 18) + '" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="16" fill="#56627f">' +
        esc(fmtDay(iso).replace(/^\d+\s/, "1 ")) + "</text>";
    });
    svg += '<text x="' + x1 + '" y="' + (plotBot + 18) + '" text-anchor="end" font-size="16" font-weight="700" fill="#7a3a10">Race day</text>';
    svg += '<line x1="' + x1 + '" y1="' + (plotTop - 8) + '" x2="' + x1 + '" y2="' + plotBot + '" stroke="#b45309" stroke-width="1.5" stroke-dasharray="4 4"></line>';
    if (now && todayIso) {
      if (futW >= 24) {
        svg += '<line x1="' + nx + '" y1="' + y(gapNow) + '" x2="' + x1 + '" y2="' + y(gapNow) +
          '" stroke="#1f3b8a" stroke-width="2" stroke-dasharray="5 5"></line>';
      }
      svg += '<line x1="' + nx + '" y1="' + (plotTop - 8) + '" x2="' + nx + '" y2="' + plotBot + '" stroke="#0b1530" stroke-width="1"></line>';
      svg += '<circle cx="' + nx + '" cy="' + y(gapNow) + '" r="5.5" fill="#1f3b8a" stroke="#fff" stroke-width="2"></circle>';
      var flip = nx > x1 - 200;
      var nowX = flip ? nx - 10 : nx + 10;
      var nowAnchor = flip ? "end" : "start";
      svg += '<text x="' + nowX + '" y="' + (plotTop - 14) + '" text-anchor="' + nowAnchor +
        '" font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" fill="#0b1530">Now ' +
        G.formatGapMinutes(gapNow) + "</text>";
      svg += '<text x="' + nowX + '" y="' + (plotTop + 6) + '" text-anchor="' + nowAnchor +
        '" font-family="JetBrains Mono, monospace" font-size="16" fill="#8792a8">' + esc(clock(now)) + "</text>";
      if (lo != null && hi != null && gapLo != null && gapHi != null) {
        var rawYs = [y(gapHi), y(gapNow), y(gapLo)];
        var placedYs = G.placeForecastLabels(rawYs, 20, plotTop + 14, plotBot - 8);
        var labs = [
          { y: placedYs[0], fill: "#56627f", t: G.formatGapMinutes(gapHi) + " (" + clock(hi) + ")" },
          { y: placedYs[1], fill: "#0b1530", t: G.formatGapMinutes(gapNow) + " (" + clock(now) + ")" },
          { y: placedYs[2], fill: "#56627f", t: G.formatGapMinutes(gapLo) + " (" + clock(lo) + ")" }
        ];
        svg += '<g font-family="JetBrains Mono, monospace" font-size="16" font-weight="700" text-anchor="start">';
        labs.forEach(function (lb) {
          svg += '<text x="' + (x1 + 14) + '" y="' + (lb.y + 5) + '" fill="' + lb.fill + '">' + esc(lb.t) + "</text>";
        });
        svg += "</g>";
      }
    }
    var placedLabs = results.map(function (res) {
      return { x: x(res.date), res: res };
    }).sort(function (a, b) { return a.x - b.x; });
    var rowGap = 58, labelBase = plotBot + 26, maxRow = 0;
    var rowEnd = [-1e9, -1e9];
    placedLabs.forEach(function (p) {
      var res = p.res;
      p.line1 = fmtDay(res.date) + " · " + kmLabel(res.distance_km);
      p.line2 = res.real_time || clock(res.actual_sec);
      p.w = Math.max(p.line1.length, p.line2.length) * (narrowG ? 7.5 : 9.6) + 22;
      p.row = rowEnd[0] <= p.x - p.w / 2 ? 0 : (rowEnd[1] <= p.x - p.w / 2 ? 1 : (rowEnd[0] <= rowEnd[1] ? 0 : 1));
      rowEnd[p.row] = p.x + p.w / 2;
      if (p.row > maxRow) maxRow = p.row;
    });
    placedLabs.forEach(function (p) {
      var res = p.res;
      var rx = p.x;
      var dayEst = null;
      carried.forEach(function (pt) { if (pt.date <= res.date) dayEst = pt.value; });
      var eq = res.equivalent_sec;
      var deltaMin = (dayEst != null && eq != null) ? Math.round((eq - dayEst) / 60) : null;
      var asMarathon = Number(r.distance_km) >= 40;
      var vs = deltaMin == null ? "" : ((deltaMin >= 0 ? "+" : "−") + Math.abs(deltaMin) + " min vs estimate");
      var tip = (asMarathon ? ("as marathon " + clock(res.marathon_sec || eq)) : ("as " + kmLabel(r.distance_km) + " " + clock(eq))) +
        (vs ? " · " + vs : "");
      var base = labelBase + p.row * rowGap;
      svg += '<g text-anchor="middle"><title>' + esc(tip) + "</title>";
      svg += '<line x1="' + rx + '" y1="' + (plotTop - 8) + '" x2="' + rx + '" y2="' + plotBot +
        '" stroke="#8792a8" stroke-width="1" stroke-dasharray="3 4"></line>';
      svg += '<line x1="' + rx + '" y1="' + plotBot + '" x2="' + rx + '" y2="' + base + '" stroke="#0b1530" stroke-width="1.5"></line>';
      svg += '<circle cx="' + rx + '" cy="' + base + '" r="5" fill="#0b1530"></circle>';
      svg += '<text x="' + rx + '" y="' + (base + 20) + '" font-size="15" font-weight="700" fill="#33405e">' +
        esc(p.line1) + "</text>";
      svg += '<text x="' + rx + '" y="' + (base + 38) + '" font-size="15" font-weight="700" fill="#33405e">' +
        esc(p.line2) + "</text></g>";
    });
    var svgH = labelBase + (placedLabs.length ? maxRow * rowGap + 48 : 8) + 8;
    svg = svg.replace("@@H@@", String(svgH));
    svg += "</svg></div>";
    if (series.length < 2 || (proj.history_start && proj.history_start > start)) {
      svg += '<span class="rv-subtitle">Estimate history starts ' + esc(fmtDay(proj.history_start || (series[0] && series[0].date) || todayIso)) + "</span>";
    }
    return onlySvg ? svg : title + '<div class="v3-gap-body">' + svg + "</div>";
  }

  function goalCheckFor(r) {
    if (!r) return null;
    var checks = ov().goal_checks || [];
    for (var i = 0; i < checks.length; i++) {
      if (String(checks[i].race_id) === String(r.id)) return checks[i];
    }
    return null;
  }

  function renderGoalCheck(r) {
    var gc = goalCheckFor(r);
    if (!gc) return "";
    var keep = clock(gc.goal_sec).replace(/:00$/, "").replace(/^(\d+:\d+):\d+$/, "$1");
    return '<div class="v3-gc" id="v3-goal-check" title="' + esc(gc.name) + " \u00b7 goal check \u00b7 " + esc(clock(gc.goal_sec)) + " goal, " + esc(clock(gc.estimate_sec)) + ' estimate">' +
      '<span class="v3-gc-text">' + esc(gc.reason) + "</span>" +
      '<span class="v3-gc-btns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-keep-goal">Keep ' + esc(keep) + "</button>" +
      '<button type="button" class="rv-btn rv-btn--primary rv-btn--sm" id="v3-set-goal">Set ' + esc(clock(gc.suggested_sec)) + "</button></span></div>";
  }

  function renderCalibratePopover() {
    var s = settingsOf();
    var peak = s.peak_ctl || 58;
    var ramp = s.max_ramp_ctl || 4;
    var every = s.easier_every || 3;
    var factors = s.a_taper_factors || [0.77, 0.61, 0.39];
    var days = s.b_mini_taper_days || 5;
    var pct = Math.round((s.b_mini_taper_pct || 0.3) * 100);
    var taperLabel = factors.length + " wk · " + factors.map(function (f) { return Math.round(f * 100); }).join("/") + "%";
    return '<div class="v3-cal-pop" id="v3-cal-pop" role="dialog" aria-label="Calibrate the load plan">' +
      '<div class="v3-card-h"><span class="rv-label">Calibrate the load plan</span>' +
      '<button type="button" class="rv-btn rv-btn--icon" id="v3-cal-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<span class="rv-subtitle" style="font-size:12px">The chart redraws as you change these. Nothing reaches Training until you apply.</span>' +
      '<div class="v3-cal-grid v3-cal-grid-2">' +
      calRow("Peak fitness (CTL)", "v3-peak-ctl", String(Math.round(peak))) +
      calRow("Max ramp / week", "v3-max-ramp", "+" + ramp + " CTL") +
      calRow("Deload every", "v3-easier", every + "rd week") +
      calRow("A-race taper", "v3-taper", taperLabel) +
      calRow("B-race mini-taper", "v3-mini", days + " days · −" + pct + "%") +
      blockedDatesBlock(s) + "</div>" +
      '<div class="v3-cal-foot"><a href="#" class="v3-lk" id="v3-all-settings">All plan settings ›</a>' +
      '<span style="display:flex;gap:8px"><button type="button" class="rv-btn rv-btn--secondary" id="v3-cal-reset">Reset</button>' +
      '<button type="button" class="rv-btn rv-btn--lime" id="v3-apply-plan-pop">Apply to Training</button></span></div></div>';
  }

  function seasonToast(msg) {
    if (global.RevampUI && global.RevampUI.showToast) global.RevampUI.showToast(msg);
    else if (global.V2Toast && global.V2Toast.show) global.V2Toast.show(msg);
  }

  function copyRaceConsult(btn) {
    var id = btn.getAttribute("data-race-consult");
    if (!id || btn.disabled) return;
    var label = btn.textContent;
    btn.disabled = true;
    btn.textContent = "…";
    csrfFetch("/api/races/" + encodeURIComponent(id) + "/consult")
      .then(function (r) {
        if (!r.ok) throw new Error("export failed");
        return r.text();
      })
      .then(function (text) {
        if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error("clipboard");
        return navigator.clipboard.writeText(text);
      })
      .then(function () { seasonToast("Copied — paste it into Claude"); })
      .catch(function () { seasonToast("Could not copy the consult export"); })
      .then(function () {
        btn.disabled = false;
        btn.textContent = label;
      });
  }

  function bindV4() {
    parkProjection();
    var gear = document.getElementById("v3-gear");
    if (gear) gear.onclick = function (e) { e.stopPropagation(); state.gearOpen = !state.gearOpen; renderSeason(); };
    var close = document.getElementById("v3-cal-close");
    if (close) close.onclick = function () { state.gearOpen = false; renderSeason(); };
    var reset = document.getElementById("v3-cal-reset");
    if (reset) reset.onclick = function () {
      if (state.savedSettings) state.settings = { settings: JSON.parse(JSON.stringify(state.savedSettings)) };
      state.dirty = false;
      csrfFetch(OVERVIEW_API).then(function (r) { return r.json(); }).then(function (body) {
        applyOverview(body); renderSeason();
      });
    };
    var all = document.getElementById("v3-all-settings");
    if (all) all.onclick = function (e) { e.preventDefault(); openSettings(); };
    bindCalibrate();
    var apply = document.getElementById("v3-apply-plan");
    if (apply) apply.onclick = applyPlan;
    var applyPop = document.getElementById("v3-apply-plan-pop");
    if (applyPop) applyPop.onclick = applyPlan;
    var add = document.getElementById("v3-add-race");
    if (add) add.onclick = function () { openRaceModal(null); };
    document.querySelectorAll("[data-select-race]").forEach(function (btn) {
      btn.onclick = function (e) {
        if (e.target.closest && e.target.closest("[data-race-consult]")) return;
        var rid = btn.getAttribute("data-select-race");
        selectRace(rid);
        // #2233: a race-list row also opens the edit drawer; the detail panel follows the selection.
        if (btn.getAttribute("data-edit-race")) openRaceModal(rid);
      };
      btn.onkeydown = function (e) {
        if (e.target !== btn) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          var rid = btn.getAttribute("data-select-race");
          selectRace(rid);
          if (btn.getAttribute("data-edit-race")) openRaceModal(rid);
        }
      };
    });
    document.querySelectorAll("[data-race-consult]").forEach(function (btn) {
      btn.onclick = function (e) {
        e.preventDefault();
        e.stopPropagation();
        copyRaceConsult(btn);
      };
    });
    var cTgl = document.getElementById("v3-c-targets");
    if (cTgl) cTgl.onclick = function () {
      var next = !showCTargets();
      csrfFetch(SEASON_UI_API, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ show_c_race_targets: next })
      }).then(function () {
        if (!state.overview.ui) state.overview.ui = {};
        state.overview.ui.show_c_race_targets = next;
        renderSeason();
      });
    };
    document.querySelectorAll("[data-compare-race]").forEach(function (b) {
      b.onclick = function (e) {
        e.stopPropagation();
        var rid = b.getAttribute("data-compare-race"), r = listedRaces().filter(function (x) { return String(x.id) === rid; })[0];
        if (r && global.SeasonReadiness) global.SeasonReadiness.compare(r);
      };
      b.onkeydown = function (e) { e.stopPropagation(); };
    });
    document.querySelectorAll("[data-race-tab]").forEach(function (b) {
      b.onclick = function () { setRaceTab(b.getAttribute("data-race-tab")); renderSeason(); };
    });
    var histAll = document.getElementById("v3-hist-all");
    if (histAll) histAll.onclick = function () { state.histAll = !state.histAll; renderSeason(); };
    document.querySelectorAll("[data-use-race]").forEach(function (b) {
      b.onclick = function (e) {
        e.stopPropagation();
        var rid = b.getAttribute("data-use-race"), excl = b.getAttribute("data-excluded") !== "1";
        b.disabled = true;
        csrfFetch("/api/races/" + encodeURIComponent(rid) + "/calibration/exclude", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ excluded: excl })
        }).then(function (r) { if (!r.ok) throw new Error("exclude"); return load(); })
          .catch(function () { b.disabled = false; seasonToast("Could not change that race. Nothing was changed."); });
      };
      b.onkeydown = function (e) { e.stopPropagation(); };
    });
    var recPast = document.getElementById("v3-recalibrate-past");
    if (recPast) recPast.onclick = function () {
      var r = selectedRace();
      if (!r) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(r.id) + "/calibrate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actual_time_seconds: r.result_sec != null ? r.result_sec : r.chip_time_seconds })
      }).then(function () { load(); });
    };
    var exc = document.getElementById("v3-cal-exclude");
    if (exc) exc.onclick = function () {
      var r = selectedRace();
      if (!r) return;
      csrfFetch("/api/races/" + encodeURIComponent(r.id) + "/calibration/exclude", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ excluded: exc.getAttribute("data-excluded") !== "1" })
      }).then(function () { load(); });
    };
    document.querySelectorAll("[data-open-run]").forEach(function (a) {
      a.onclick = function (e) {
        e.preventDefault();
        if (global.V2SessionDrawer) global.V2SessionDrawer.open({ workoutId: a.getAttribute("data-open-run") });
      };
    });
    var edit = document.getElementById("v3-edit-race");
    if (edit) edit.onclick = function () { var r = selectedRace(); if (r) openRaceModal(r.id); };
    var setGoalChart = document.getElementById("v3-set-goal-chart");
    if (setGoalChart) setGoalChart.onclick = function () { var r = selectedRace(); if (r) openRaceModal(r.id); };
    var rec = document.getElementById("v3-recalibrate");
    if (rec) rec.onclick = function () {
      var r = selectedRace();
      if (!r) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(r.id) + "/calibrate", { method: "POST" })
        .then(function () { load(); });
    };
    var keep = document.getElementById("v3-keep-goal");
    if (keep) keep.onclick = function () {
      var gc = goalCheckFor(selectedRace());
      if (!gc) return;
      var body = { goal_check_keep: {} };
      body.goal_check_keep[gc.race_id] = gc.estimate_sec;
      csrfFetch(SEASON_UI_API, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
        .then(function () { load(); });
    };
    var setg = document.getElementById("v3-set-goal");
    if (setg) setg.onclick = function () {
      var gc = goalCheckFor(selectedRace());
      if (!gc) return;
      csrfFetch(RACES_API + "/" + encodeURIComponent(gc.race_id), {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ goal_time_seconds: gc.suggested_sec })
      }).then(function () { load(); });
    };
    var tbl = document.getElementById("v3-weeks-table");
    if (tbl) tbl.onclick = function (e) { e.preventDefault(); state.weeksTable = !state.weeksTable; renderSeason(); };
    document.querySelectorAll("[data-scroll-goal]").forEach(function (a) {
      a.onclick = function (e) {
        e.preventDefault();
        var el = document.getElementById("v3-goal-check");
        if (el) el.scrollIntoView({ behavior: "smooth" });
      };
    });
    document.querySelectorAll("[data-week]").forEach(function (g) {
      g.addEventListener("mouseenter", function () { hoverWeek(g.getAttribute("data-week")); });
      g.addEventListener("mouseleave", function () { hoverWeek(null); });
      g.addEventListener("focus", function () { hoverWeek(g.getAttribute("data-week")); });
      g.addEventListener("click", function () {
        var ws = g.getAttribute("data-week");
        if (state.hoverWeek && state.hoverWeek.week_start === ws) {
          location.href = "/v2/training/plan?week=" + encodeURIComponent(ws);
        } else {
          hoverWeek(ws);
        }
      });
    });
    document.querySelectorAll("[data-legend-toggle]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.legendOpen = !state.legendOpen;
        b.setAttribute("aria-expanded", state.legendOpen ? "true" : "false");
        var l = b.parentNode.querySelector(".v3-legend");
        if (l) l.hidden = !state.legendOpen;
      });
    });
    document.querySelectorAll("[data-checks-toggle]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.checksOpen = !state.checksOpen;
        b.setAttribute("aria-expanded", state.checksOpen ? "true" : "false");
        var l = b.parentNode.querySelector(".v3-checks-list");
        if (l) l.hidden = !state.checksOpen;
      });
    });
    if (!state._v4Bound) {
      state._v4Bound = true;
      document.addEventListener("keydown", onV4Key);
      document.addEventListener("mousedown", onV4Outside);
    }
  }

  function onV4Key(e) {
    if (e.key === "Escape" && state.gearOpen) {
      state.gearOpen = false;
      renderSeason();
    }
  }
  function onV4Outside(e) {
    if (!state.gearOpen) return;
    var pop = document.getElementById("v3-cal-pop");
    var gear = document.getElementById("v3-gear");
    if (pop && !pop.contains(e.target) && gear && !gear.contains(e.target)) {
      state.gearOpen = false;
      renderSeason();
    }
  }

  function hoverWeek(ws) {
    if (!ws) { state.hoverWeek = null; paintHover(); return; }
    var weeks = ov().weeks || [];
    var w = weeks.filter(function (x) { return x.week_start === ws; })[0];
    state.hoverWeek = w || { week_start: ws };
    paintHover();
  }

  function paintHover() {
    document.querySelectorAll("[data-week]").forEach(function (g) {
      var on = state.hoverWeek && g.getAttribute("data-week") === state.hoverWeek.week_start;
      g.setAttribute("opacity", on || !state.hoverWeek ? "1" : "0.4");
    });
    document.querySelectorAll("[data-select-race]").forEach(function (row) {
      row.classList.toggle("is-hover", !!(state.hoverWeek && state.hoverWeek.race_id === row.getAttribute("data-select-race")));
    });
    var tip = document.getElementById("v3-week-tip");
    if (tip) tip.remove();
    if (!state.hoverWeek) return;
    var host = document.querySelector(".v3-plan-card .v3-chart-scroll");
    if (!host) return;
    var w = state.hoverWeek;
    var tot = (w.training_tss || 0) + (w.race_tss || 0);
    var raceNames = (w.races || []).map(function (rr) { return String(rr.name || "").trim(); }).filter(Boolean);
    var sess = (w.key_sessions || "").split(" · ").filter(Boolean).filter(function (s) {
      return raceNames.indexOf(String(s).trim()) < 0;
    });
    var raceLine = (w.races || []).map(function (rr) { return (rr.name || "") + " · " + (rr.priority || ""); }).join(" · ");
    var div = document.createElement("div");
    div.id = "v3-week-tip";
    div.className = "v3-week-tip";
    div.innerHTML = "<b>Week of " + esc(fmtDay(w.week_start)) + " · " + esc(w.phase || "") + "</b>" +
      '<div class="v3-mono" style="color:#e4ff52">' + Math.round(w.training_tss || 0) + " training + " +
      Math.round(w.race_tss || 0) + " race = " + Math.round(tot) + " TSS</div>" +
      sess.map(function (s) { return "<div>" + esc(s) + "</div>"; }).join("") +
      (raceLine ? '<div style="color:#e4ff52;font-weight:700">' + esc(raceLine) + "</div>" : "") + baseTipHtml(w);
    var tipW = 260;
    var ws = String(w.week_start || "").slice(0, 10);
    var g = host.querySelector('[data-week="' + ws + '"]');
    var band = host.querySelector("[data-this-week]");
    var hostBox = host.getBoundingClientRect();
    function toHost(x) { return x - hostBox.left + host.scrollLeft; }
    var left = 12;
    if (g && band) {
      var gb = g.getBoundingClientRect();
      var bb = band.getBoundingClientRect();
      var barMid = gb.left + gb.width / 2;
      var thisL = toHost(bb.left);
      var thisR = toHost(bb.right);
      if (barMid >= bb.right - 1) left = Math.max(toHost(gb.left), thisR + 10);
      else if (barMid <= bb.left + 1) left = Math.min(toHost(gb.left), thisL - tipW - 10);
      else left = thisR + 10;
      var overlaps = left < thisR && (left + tipW) > thisL;
      if (overlaps) {
        if (host.scrollWidth - thisR >= tipW + 16) left = thisR + 10;
        else left = Math.max(8, thisL - tipW - 10);
      }
    }
    var maxL = Math.max(8, host.scrollWidth - tipW - 8);
    if (left < 8) left = 8;
    if (left > maxL) left = maxL;
    div.style.left = left + "px";
    div.style.top = "48px";
    div.style.width = tipW + "px";
    host.appendChild(div);
  }

  function selectRace(id) {
    state.selectedRaceId = id;
    var u = new URL(location.href);
    u.searchParams.set("tab", "season");
    u.searchParams.set("race", id);
    history.replaceState({}, "", u.toString());
    renderSeason();
  }

  function applyOverview(body) {
    state.overview = body;
    state.season = { current: body.current, seasons: body.seasons, today: body.today };
    state.plan = Object.assign({}, body.plan || {}, { weeks: body.weeks || [] });
    state.settings = { settings: body.settings, starting_ctl: body.summary && body.summary.starting_ctl };
    if (!state.savedSettings) state.savedSettings = JSON.parse(JSON.stringify(settingsOf()));
    if (body.summary && body.summary.starting_ctl != null) state.startingCtl = body.summary.starting_ctl;
  }

  function fitSeasonName(name, maxPx) {
    var s = String(name || "Season");
    var maxChars = Math.floor(Math.max(0, maxPx) / 8.4);
    if (s.length <= maxChars) return s;
    if (maxChars <= 1) return "…";
    return s.slice(0, Math.max(1, maxChars - 1)) + "…";
  }

  function renderTimeline() {
    var seasons = (ov().seasons || (state.season && state.season.seasons) || []);
    var races = listedRaces();
    if (!seasons.length && !races.length) return '<p class="rv-subtitle">No A race yet.</p>';
    function utcMs(iso) {
      var t = Date.parse(String(iso || "").slice(0, 10) + "T00:00:00Z");
      return isNaN(t) ? null : t;
    }
    var stamps = [];
    seasons.forEach(function (s) {
      [s.start, s.end].forEach(function (iso) {
        var t = utcMs(iso);
        if (t != null) stamps.push(t);
      });
    });
    races.forEach(function (r) {
      var t = utcMs(r.date || r.race_date);
      if (t != null) stamps.push(t);
    });
    var todayIso = ov().today || (state.season && state.season.today);
    var todayMs = utcMs(todayIso);
    if (todayMs != null) stamps.push(todayMs);
    if (!stamps.length) stamps.push(Date.UTC(2026, 7, 1), Date.UTC(2027, 1, 28));
    var minT = Math.min.apply(null, stamps);
    var maxT = Math.max.apply(null, stamps);
    var minD = new Date(minT);
    var t0 = Date.UTC(minD.getUTCFullYear(), minD.getUTCMonth(), 1);
    var t1 = maxT;
    if (t1 <= t0) t1 = t0 + 86400000 * 28;
    var narrowTl = isNarrow(), tlW = narrowTl ? Math.max(chartPx(), 720) : 1240;
    var plotL = 60, plotR = tlW - 50, span = plotR - plotL;
    function tx(iso) {
      var t = utcMs(iso);
      if (t == null) return plotL;
      return plotL + ((t - t0) / (t1 - t0)) * span;
    }
    var monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var months = [];
    var cursor = t0;
    while (cursor <= t1) {
      var md = new Date(cursor);
      months.push({ label: monthNames[md.getUTCMonth()], x: plotL + ((cursor - t0) / (t1 - t0)) * span });
      cursor = Date.UTC(md.getUTCFullYear(), md.getUTCMonth() + 1, 1);
    }
    var svg = '<svg class="v3-svg' + (narrowTl ? ' v3-tl-svg--px' : '') + '" viewBox="0 0 ' + tlW + ' 150" role="img" aria-label="Season timeline"' + (narrowTl ? ' style="width:' + tlW + 'px;min-width:' + tlW + 'px"' : "") + '>';
    svg += '<g font-family="JetBrains Mono, monospace" font-size="12" fill="#56627f">';
    months.forEach(function (m) { svg += '<text x="' + m.x.toFixed(1) + '" y="140">' + m.label + "</text>"; });
    svg += "</g>";
    months.forEach(function (m, i) {
      if (!i || m.x >= plotR - 1) return;
      svg += '<line x1="' + m.x.toFixed(1) + '" y1="20" x2="' + m.x.toFixed(1) + '" y2="122" stroke="#eef1f7"></line>';
    });
    seasons.forEach(function (s, i) {
      if (!s.start || !s.end) return;
      var x = Math.max(plotL, tx(s.start)), x2 = Math.min(plotR, tx(s.end));
      var barW = Math.max(20, x2 - x);
      var fill = s.is_current ? "#0b1530" : "#dfe5f1";
      var ink = s.is_current ? "#e4ff52" : "#33405e";
      var name = s.name || (s.a_race_name ? s.a_race_name + " season" : "Season");
      var padR = (s.is_current && s.days_to_a != null) ? 72 : 16;
      var clipId = "v3-sz-" + i;
      svg += '<clipPath id="' + clipId + '"><rect x="' + x + '" y="56" width="' + barW + '" height="36" rx="8"></rect></clipPath>';
      svg += '<rect x="' + x + '" y="56" width="' + barW + '" height="36" rx="8" fill="' + fill + '"><title>' +
        esc(name) + "</title></rect>";
      svg += '<text clip-path="url(#' + clipId + ')" x="' + (x + 16) + '" y="79" font-size="15" font-weight="700" fill="' + ink + '"><title>' +
        esc(name) + "</title>" + esc(fitSeasonName(name, barW - 16 - padR)) + "</text>";
      if (s.is_current && s.days_to_a != null) {
        svg += '<text x="' + (x2 - 8) + '" y="79" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="12" font-weight="700" fill="#e3ecff">' +
          esc(String(s.days_to_a)) + " days</text>";
      }
      svg += '<line x1="' + x2 + '" y1="46" x2="' + x2 + '" y2="92" stroke="' + (s.is_current ? "#0b1530" : "#8792a8") +
        '" stroke-width="1.5" stroke-dasharray="2 3"></line>';
      svg += '<text x="' + x2 + '" y="110" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="12" font-weight="700" fill="' +
        (s.is_current ? "#0b1530" : "#56627f") + '">' + esc(fmtDay(s.end)) + "</text>";
    });
    seasons.forEach(function (s, i) {
      var rec = s.recovery;
      var next = seasons[i + 1];
      if (!rec || !next || !next.start) return;
      var rx = Math.max(tx(rec.start), tx(s.end || rec.start));
      var rEnd = Math.min(tx(rec.end || next.start), tx(next.start) - 4);
      var rw = rEnd - rx;
      if (rw < 10) return;
      var recClip = "v3-rec-" + i;
      svg += '<clipPath id="' + recClip + '"><rect x="' + rx + '" y="56" width="' + rw + '" height="36"></rect></clipPath>';
      svg += '<rect x="' + rx + '" y="56" width="' + rw + '" height="36" fill="#eef1f7"></rect>';
      if (rw >= 58) {
        svg += '<text clip-path="url(#' + recClip + ')" x="' + (rx + rw / 2) + '" y="78" text-anchor="middle" font-size="12" font-weight="700" fill="#56627f">deload</text>';
      }
    });
    var placed = [];
    races.forEach(function (r) {
      var iso = r.date || r.race_date;
      var x = Math.max(plotL + 10, Math.min(plotR, tx(iso)));
      var last = placed[placed.length - 1];
      if (last && Math.abs(x - last.x) < 12) {
        last.n += 1;
        last.pri = r.priority === "A" || last.pri === "A" ? "A" : r.priority;
        last.races.push(r);
        return;
      }
      placed.push({ x: x, pri: r.priority || "C", n: 1, past: !!r.done, races: [r] });
    });
    placed.forEach(function (d) {
      var tip = d.n > 1
        ? (d.n + " races: " + d.races.map(function (r) {
          return (r.name || "Race") + " " + fmtDay(r.date || r.race_date);
        }).join("\n"))
        : ((d.races[0] && d.races[0].name) || d.pri);
      svg += '<g><title>' + esc(tip) + "</title>";
      svg += '<circle cx="' + d.x + '" cy="34" r="' + (d.pri === "A" ? 12 : 10) + '" fill="' + priColor(d.pri) +
        '"' + (d.past ? ' opacity="0.55"' : "") + "></circle>";
      svg += '<text x="' + d.x + '" y="38" text-anchor="middle" font-size="12" font-weight="800" fill="' +
        (d.pri === "A" && !d.past ? "#e4ff52" : "#fff") + '">' + esc(d.n > 1 ? String(d.n) : (d.pri || "?")) + "</text></g>";
    });
    var todayIso = ov().today || (state.season && state.season.today);
    if (todayIso) {
      var txToday = tx(todayIso);
      svg += '<line x1="' + txToday + '" y1="16" x2="' + txToday + '" y2="122" stroke="#b91c1c" stroke-width="1.5" stroke-dasharray="3 3"></line>';
      svg += '<text x="' + (txToday + 6) + '" y="122" font-size="12" font-weight="700" fill="#b91c1c">Today</text>';
    }
    svg += "</svg>";
    if (!narrowTl) return svg;
    /* #2384 phones: labels that do not fit in the bars are listed here in full. */
    var list = seasons.map(function (s) {
      var nm = s.name || (s.a_race_name ? s.a_race_name + " season" : "Season");
      return "<li><b>" + esc(nm) + "</b> " + esc(fmtDay(s.start)) + " \u2192 " + esc(fmtDay(s.end)) + "</li>";
    }).concat(races.map(function (r) {
      return "<li><b>" + esc(r.priority || "") + "</b> " + esc(r.name) + " " + esc(fmtDay(r.date || r.race_date)) + "</li>";
    })).join("");
    return '<div class="v3-tl-scroll">' + svg + "</div>" + (list ? '<ul class="v3-tl-list">' + list + "</ul>" : "");
  }

  function renderPlanChart(weeks) {
    return global.V3SeasonStrip.render(weeks, { today: ov().today, current_week: ov().current_week, narrow: isNarrow(), px: chartPx() });
  }

  function settingsOf() {
    return (state.settings && (state.settings.settings || state.settings)) || (state.plan && state.plan.settings) || {};
  }

  function renderCalibrate() {
    var s = settingsOf();
    var peak = s.peak_ctl || 58;
    var ramp = s.max_ramp_ctl || 4;
    var every = s.easier_every || 3;
    var factors = s.a_taper_factors || [0.77, 0.61, 0.39];
    var days = s.b_mini_taper_days || 5;
    var pct = Math.round((s.b_mini_taper_pct || 0.3) * 100);
    var taperLabel = factors.length + " wk · " + factors.map(function (f) { return Math.round(f * 100); }).join("/") + "%";
    return '<div class="v3-cal-grid">' +
      calRow("Peak fitness (CTL)", "v3-peak-ctl", "CTL " + Math.round(peak)) +
      calRow("Max ramp / week", "v3-max-ramp", "+" + ramp + " CTL") +
      calRow("Deload every", "v3-easier", every + "rd week") +
      calRow("A-race taper", "v3-taper", taperLabel) +
      calRow("B-race mini-taper", "v3-mini", days + " days · −" + pct + "%") +
      blockedDatesBlock(s) + "</div>";
  }

  function blockedDatesBlock(s) {
    return '<div class="v3-ctl" style="grid-column:1/-1"><span class="v3-l">Blocked dates</span>' +
      global.BlockedDates.html(s.blocked_ranges || [], null) + "</div>";
  }

  // #2261: one Blocked dates component, shared by Calibrate and Plan settings. The server owns the rules.
  function bindBlockedDates(root, afterCommit) {
    if (!global.BlockedDates) return;
    global.BlockedDates.bind(root, {
      get: function () { return curSettings().blocked_ranges || []; },
      races: function () { return listedRaces(); },
      validate: function (list) {
        var s = Object.assign({}, curSettings(), { blocked_ranges: list });
        return csrfFetch(LOAD_PLAN_PREVIEW, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
        }).then(function (r) {
          if (r.ok) return { ok: true };
          return r.json().then(function (b) {
            var d = (b && b.detail) || {};
            return { ok: false, error: (typeof d === "string" ? d : d.error) || "Those dates are not valid" };
          }, function () { return { ok: false, error: "Those dates are not valid" }; });
        }, function () { return { ok: false, error: "Could not check those dates" }; });
      },
      commit: function (list) {
        var s = Object.assign({}, curSettings(), { blocked_ranges: list });
        if (state.draft) { afterCommit(s); return; }
        state.dirty = true;
        state.settings = { settings: s };
        afterCommit(s);
      }
    });
  }

  function calRow(label, id, value) {
    return '<div class="v3-ctl"><span class="v3-l">' + esc(label) + '</span><div class="v3-stp"><b id="' + id + '-lab">' +
      esc(value) + '</b><span class="v3-stp-btns"><button type="button" class="rv-btn rv-btn--icon" data-cal="' + id + '" data-dir="-1" aria-label="Lower">−</button>' +
      '<button type="button" class="rv-btn rv-btn--icon" data-cal="' + id + '" data-dir="1" aria-label="Raise">+</button></span></div></div>';
  }

  function renderOutcome(weeks) {
    var sum = ov().summary || {};
    var tsb = sum.race_day_tsb != null ? sum.race_day_tsb : (state.plan && state.plan.race_day_tsb);
    var peak = sum.biggest_week != null ? sum.biggest_week : (state.plan && state.plan.peak_week_tss);
    var longRun = "";
    var soFar = "";
    var kmTxt = function (k) { return String(Math.round(Number(k) * 10) / 10); };
    if (sum.planned_longest_km) {
      longRun = kmTxt(sum.planned_longest_km) + " km" + (sum.planned_longest_date ? " · " + fmtDay(sum.planned_longest_date) : "");
      if (sum.longest_run_km && Number(sum.longest_run_km) !== Number(sum.planned_longest_km)) {
        soFar = kmTxt(sum.longest_run_km) + " km" + (sum.longest_run_date ? " · " + fmtDay(sum.longest_run_date) : "");
      }
    } else if (sum.longest_run_km) {
      longRun = sum.longest_run_km + " km" + (sum.longest_run_date ? " · " + fmtDay(sum.longest_run_date) : "");
    } else {
      weeks.forEach(function (w) {
        if ((w.planned_km || 0) > 30) longRun = Math.round(w.planned_km) + " km · " + fmtDay(w.week_start);
      });
    }
    var tsbN = tsb == null ? "—" : ((Number(tsb) >= 0 ? "+" : "") + Math.round(Number(tsb)));
    var parts = [
      "Race-day TSB <b class=\"v3-mono\" style=\"color:#15803d\">" + esc(String(tsbN)) + "</b>",
      "Biggest week <b class=\"v3-mono\">" + esc(String(peak != null ? Math.round(peak) : "—")) + "</b>"
    ];
    if (longRun) parts.push("Longest run <b class=\"v3-mono\">" + esc(longRun) + "</b>" + (sum.planned_longest_km ? " (planned)" : ""));
    if (soFar) parts.push("Longest so far <b class=\"v3-mono\">" + esc(soFar) + "</b>");
    return '<div class="v3-outcome"><p class="v3-outcome-stats">' + parts.join(" · ") + "</p>" +
      '<span style="display:flex;gap:8px;align-items:center"><a href="#" class="v3-lk" id="v3-weeks-table">Weeks as a table</a>' +
      (state.gearOpen ? "" : '<button type="button" class="rv-btn rv-btn--lime" id="v3-apply-plan">Apply to Training</button>') + "</span></div>";
  }

  function bindCalibrate() {
    var set = document.getElementById("v3-open-settings");
    if (set) set.onclick = openSettings;
    bindBlockedDates(document, function () { bumpSetting("", 0); });
    document.querySelectorAll("[data-cal]").forEach(function (btn) {
      btn.onclick = function () {
        bumpSetting(btn.getAttribute("data-cal"), parseInt(btn.getAttribute("data-dir"), 10));
      };
    });
  }

  function bumpSetting(id, dir) {
    state.dirty = true;
    var s = Object.assign({}, settingsOf());
    if (id === "v3-peak-ctl") s.peak_ctl = Math.max(30, (s.peak_ctl || 58) + dir);
    if (id === "v3-max-ramp") s.max_ramp_ctl = Math.max(1, (s.max_ramp_ctl || 4) + dir);
    if (id === "v3-easier") s.easier_every = Math.max(2, (s.easier_every || 3) + dir);
    if (id === "v3-taper") {
      var n = (s.a_taper_factors || [0.77, 0.61, 0.39]).length + dir;
      n = Math.max(2, Math.min(4, n));
      var all = [0.85, 0.77, 0.61, 0.39];
      s.a_taper_factors = all.slice(all.length - n);
    }
    if (id === "v3-mini") s.b_mini_taper_days = Math.max(2, Math.min(7, (s.b_mini_taper_days || 5) + dir));
    state.settings = { settings: s };
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(function () {
      csrfFetch(LOAD_PLAN_PREVIEW, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      }).then(function (r) { return r.json(); }).then(function (p) {
        state.plan = p;
        if (state.overview && p.weeks) {
          state.overview.weeks = p.weeks.map(function (w) {
            var ws = w.week_start;
            if (ws && ws.isoformat) ws = ws;
            return {
              week_start: typeof ws === "string" ? ws.slice(0, 10) : ws,
              week_end: w.week_end,
              phase: w.phase_label || PHASE[w.phase] || w.phase,
              phase_key: w.phase,
              training_tss: w.training_tss,
              race_tss: w.race_tss,
              ctl_projected: w.ctl_end,
              ctl_end: w.ctl_end,
              tsb_end: w.tsb_end,
              races: w.races || [],
              key_sessions: w.key_sessions,
              blocked_reason: w.phase === "blocked" ? "travel" : null
            };
          });
          if (state.overview.summary) {
            if (p.race_day_tsb != null) state.overview.summary.race_day_tsb = Math.round(p.race_day_tsb);
            if (p.peak_week_tss != null) state.overview.summary.biggest_week = Math.round(p.peak_week_tss);
          }
        }
        renderSeason();
      });
    }, 300);
  }

  function renderWeeksTable(weeks) {
    if (!weeks.length) return "";
    return '<section class="rv-card v3-card"><span class="rv-label">Weeks</span>' +
      '<div class="v3-wk v3-wk-h"><span>Week</span><span>Phase</span><span>Target</span><span>Key sessions</span><span>Race</span></div>' +
      weeks.map(function (w, i) {
        var tgt = Math.round(Number(w.training_tss != null ? w.training_tss : w.target_tss) || 0);
        var raceBit = (w.race_tss ? ' <span class="rv-subtitle">+ race ' + Math.round(w.race_tss) + "</span>" : "");
        var chips = (w.races || []).map(function (rr) {
          return '<span class="v3-chip-pri" style="background:' + (rr.priority === "A" ? "#0b1530" : (rr.priority === "B" ? "#fff1dc" : "#e6f4f1")) +
            ";color:" + (rr.priority === "A" ? "#e4ff52" : (rr.priority === "B" ? "#7a3a10" : "#0f766e")) + '">' +
            esc(rr.priority) + "</span> " + esc(rr.name);
        }).join(" · ") || '<span class="rv-subtitle">—</span>';
        var keys = w.key_sessions
          || ((w.races || []).length ? (w.races || []).map(function (rr) { return rr.name; }).join(" · ")
            : (w.phase === "mini_taper" ? "Sharpener · light strength"
              : (w.phase === "recovery" || w.phase === "blocked" ? "Easy runs"
                : (w.phase === "race_week" ? "Shakeouts + race" : "Quality · long · 2 strength"))));
        return '<div class="v3-wk' + (i === 0 ? " v3-wk--on" : "") + '"><span class="v3-mono">' + esc(fmtDay(w.week_start)) +
          "</span><span>" + esc(phaseWords(w)) + '</span><span class="v3-mono"><b>' + tgt + "</b>" + raceBit +
          "</span><span>" + esc(keys) + "</span><span>" + chips + "</span></div>";
      }).join("") + "</section>";
  }

  function applyPlan() {
    var s = settingsOf();
    csrfFetch(LOAD_PLAN_APPLY, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
    }).then(function (r) { return r.json(); }).then(function () {
      state.dirty = false;
      state.gearOpen = false;
      load();
    });
  }

  function roleClass(role) {
    if (role === "quality") return "v3-dy v3-dy-q";
    if (role === "long") return "v3-dy v3-dy-l";
    if (role === "strength") return "v3-dy v3-dy-s";
    if (role === "rest") return "v3-dy v3-dy-r";
    return "v3-dy v3-dy-on";
  }

  var ROLE_SHORT = { run: "Easy", quality: "Qual", long: "Long", strength: "Str", rest: "Rest" };
  var ROLE_FULL = { run: "Easy run", quality: "Quality session", long: "Long run", strength: "Strength", rest: "Rest day" };
  var DAY_FULL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

  function curSettings() { return state.draft || settingsOf(); }

  function isDraftDirty() {
    return !!state.draft && JSON.stringify(state.draft) !== state.draftBase;
  }

  function watchDrawerHost() {
    if (global.A11y) global.A11y.watch(document.getElementById("v3-drawer-host"), { onClose: function () {
      if (document.getElementById("v3-r-save")) { var h = document.getElementById("v3-drawer-host"); h.hidden = true; h.innerHTML = ""; } else requestClose();
    }, canClose: function () { return !document.querySelector(".v2-inline-confirm"); } });
  }

  function closeDrawer() {
    var host = document.getElementById("v3-drawer-host");
    state.draft = null;
    state.draftBase = null;
    if (host) { host.hidden = true; host.innerHTML = ""; }
  }

  function requestClose() {
    var host = document.getElementById("v3-drawer-host");
    if (!isDraftDirty() || !host || !global.V2InlineConfirm) { closeDrawer(); return; }
    var slot = host.querySelector(".v3-drawer-confirm");
    global.V2InlineConfirm.ask(slot || host, {
      message: "Discard unsaved changes?", yes: "Discard", no: "Keep editing"
    }, function () { closeDrawer(); });
  }

  function hasGym(s, i) { return (s.gym_after_run_days || []).indexOf(i) >= 0; }

  function dayChip(role, i, s) {
    s = s && s.day_roles ? s : state.draft || {};
    var gym = role !== "rest" && role !== "strength" && hasGym(s, i);
    var label = (ROLE_FULL[role] || role) + (gym ? " + gym session after the run" : "");
    return '<span class="v3-dycol"><button type="button" class="' + roleClass(role) + '" data-day="' + i + '" title="' + esc(DAY_FULL[i] + ": " + label) +
      '" aria-label="' + esc(DAY_FULL[i] + ": " + label) + '">' + DAY_NAMES[i] +
      '<small>' + esc((ROLE_SHORT[role] || label) + (gym ? " + Str B" : "")) + "</small></button>" +
      (role === "rest" || role === "strength" ? "" :
        '<button type="button" class="v3-gym' + (gym ? " on" : "") + '" data-gym="' + i + '" aria-pressed="' + gym +
        '" aria-label="' + esc(DAY_FULL[i] + ": " + (gym ? "remove" : "add") + " gym session after the run") + '">' + (gym ? "−" : "＋") + "</button>") +
      "</span>";
  }

  var QUALITY_CHOICES = [["threshold", "Threshold"], ["intervals", "Intervals"], ["race_pace", "Race pace"]];

  function advancedHtml(s) {
    var chosen = s.quality_types && s.quality_types.length;
    return '<div class="v3-sec" id="v3-advanced"><span class="rv-label">Advanced</span>' +
      '<div class="v3-rw v3-rw--days"><div class="v3-rl"><b>Quality types</b><span>Which quality sessions the plan may use</span></div>' +
      '<label class="v3-rad"><input type="radio" name="v3-qt" value="phase"' + (chosen ? "" : " checked") + '> Let the phase decide <span class="v3-xs">(default)</span></label>' +
      '<label class="v3-rad"><input type="radio" name="v3-qt" value="choose"' + (chosen ? " checked" : "") + '> Choose</label>' +
      '<div class="v3-qchips" id="v3-qchips">' + QUALITY_CHOICES.map(function (c) {
        var on = chosen && s.quality_types.indexOf(c[0]) >= 0;
        return '<button type="button" class="v3-qchip' + (on ? " on" : "") + '" data-qt="' + c[0] + '" aria-pressed="' + !!on + '"' +
          (chosen ? "" : " disabled") + ">" + c[1] + "</button>";
      }).join("") + "</div></div>" +
      '<div class="v3-rw v3-rw--days"><div class="v3-rl"><b>Ladder starting steps</b><span>Suggested from your last 8 weeks · change if wrong</span></div>' +
      '<div id="v3-ladders"><span class="rv-subtitle">Checking your recent sessions</span></div></div>' +
      warnStepperRows(s) +
      switchRow("Refine drafts with AI", "Web only · max 4 a week · Python draft stays until you accept", "ai_refine_enabled", s.ai_refine_enabled) +
      switchRow("Let AI read my notes", "Review and check-in notes are sent to the configured model", "ai_read_notes", s.ai_read_notes) + "</div>";
  }

  var WARN_STEPS = [
    ["v3-warn-marathon", "warn_marathon_weeks", 8, 1, 26, "Marathon before an A race", "Weeks before an A race when a marathon, or a race over 4 hours, shows red"],
    ["v3-warn-a", "warn_a_weeks", 4, 1, 26, "A race before an A race", "Weeks before an A race when another A race shows red"],
    ["v3-warn-half", "warn_half_weeks", 3, 1, 26, "Hard half marathon", "Weeks after a half marathon raced hard (A, B or RPE 7+) that show amber"],
    ["v3-warn-many", "warn_many_weeks", 8, 1, 26, "Many races window", "Weeks counted for the many-races warning"],
    ["v3-warn-count", "warn_many_count", 3, 2, 20, "Many races count", "Races inside that window that show amber"]
  ];
  function warnStepperRows(s) {
    return WARN_STEPS.map(function (w) {
      var v = s[w[1]] == null ? w[2] : s[w[1]];
      return stepperRow(w[5], w[6], w[0], v + (w[1] === "warn_many_count" ? " races" : " wk"));
    }).join("");
  }

  function switchRow(title, sub, key, on) {
    return '<div class="v3-rw"><div class="v3-rl"><b>' + esc(title) + "</b><span>" + esc(sub) + "</span></div>" +
      '<button type="button" role="switch" class="v3-tgl' + (on ? " on" : "") + '" data-switch="' + key + '" aria-checked="' + !!on +
      '" aria-label="' + esc(title) + '"></button></div>';
  }

  function paintLadders() {
    var box = document.getElementById("v3-ladders");
    if (!box) return;
    var q = state.ladderPanel;
    box.innerHTML = ladderSummaryHtml(q) + '<span class="v3-xs v3-ql-msg" role="status"></span>';
    var ru = box.querySelector("#v3-ql-rules"); if (ru) ru.hidden = false;
    ladderWire(box, q, loadLadders);
  }

  // Goal ladder v2 (board 21b). Every figure and label arrives from /api/goal-ladder (goal_ladder.py); this only paints.
  var gl = { tile: "bq", setup: null, bq: null, time: null, year: null, race: "", margin: null, km: "", editing: false, msg: "" };

  function glTiles() {
    return [["marathon", "Marathon time", "for example sub-4 or 3:30"],
      ["bq", "Boston qualifier", "your standard by age and category, minus the cutoff margin"],
      ["custom", "Custom", "any distance and time, for example a half in 1:45"]].map(function (t) {
      return '<button type="button" class="v3-gl-tile' + (gl.tile === t[0] ? " on" : "") + '" data-tile="' + t[0] + '" aria-pressed="' + (gl.tile === t[0]) + '"><b>' +
        t[1] + '</b><span>' + t[2] + "</span></button>";
    }).join("");
  }
  function glStepper(id, text) {
    return '<div class="v3-gl-stp"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-stp="' + id + '-" aria-label="Decrease">−</button><b class="v3-mono" id="v3-gl-' + id + '">' +
      esc(text) + '</b><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-stp="' + id + '+" aria-label="Increase">+</button></div>';
  }
  function glFields() {
    var st = gl.setup, bq = gl.bq, f = function (l, inner) { return '<div class="v3-gl-fld"><label>' + l + "</label>" + inner + "</div>"; };
    var yearOpts = st.years.map(function (y) { return '<option value="y' + y + '"' + (gl.race === "" && gl.year === y ? " selected" : "") + ">" + (gl.tile === "bq" ? "Boston " : "") + y + "</option>"; }).join("");
    var raceOpts = gl.tile === "bq" ? "" : st.races.map(function (r) { return '<option value="r' + esc(r.id) + '"' + (gl.race === r.id ? " selected" : "") + ">" + esc(r.name) + " · " + esc(r.date) + "</option>"; }).join("");
    var target = f(gl.tile === "bq" ? "Target year" : "Target year or race", '<select class="v3-gl-inp" id="v3-gl-target" aria-label="Target year or race">' + yearOpts + raceOpts + "</select>");
    if (gl.tile === "bq") {
      var who = bq && bq.available
        ? esc(bq.category) + " · " + esc(bq.age) + ' <span class="v3-xs">from your profile</span>'
        : '<span class="v3-xs">' + esc(bq ? bq.error : "") + '</span> <a href="' + esc(st.profile_link) + '">Set it in Settings</a>';
      return target + f("Category · age on race day", '<div class="v3-gl-inp v3-gl-ro">' + who + "</div>") +
        f("Cutoff margin", glStepper("margin", bq && bq.available ? bq.margin : "–")) +
        '<div class="v3-gl-calc" id="v3-gl-calc">' + (bq && bq.available
          ? "Standard " + esc(bq.age_group) + " <b>" + esc(bq.standard) + "</b> − margin " + esc(bq.margin) + "<br>→ aim for <b>" + esc(bq.aim) + "</b> · about <b>" + esc(bq.pace) + "</b>"
          : "Add your birth date and category to see your aim.") + "</div>";
    }
    var tm = gl.time || {};
    return target + (gl.tile === "custom" ? f("Distance (km)", '<input class="v3-gl-inp" id="v3-gl-km" type="number" step="0.1" min="0.4" value="' + esc(gl.km) + '">') : "") +
      f("Goal time", glStepper("time", tm.valid ? tm.text : "–")) +
      '<div class="v3-gl-calc" id="v3-gl-calc">' + (tm.valid ? "Aim for <b>" + esc(tm.text) + "</b> · about <b>" + esc(tm.pace) + "</b>" : "Enter a time.") + "</div>";
  }
  function glSetup(host) {
    host.innerHTML = '<div class="v3-gl-top"><div><span class="rv-label">Goal ladder · set a goal</span><div class="v3-sm">Pick a long goal. The app builds the steps between your current estimate and it.</div></div></div>' +
      '<div class="v3-gl-tiles">' + glTiles() + '</div><div class="v3-gl-fields">' + glFields() + "</div>" +
      '<div class="v3-gl-foot"><span class="v3-sm" id="v3-gl-msg" role="status">' + esc(gl.msg || "Steps are suggested every ~15 min from your estimate. You can edit them after saving.") + "</span>" +
      '<span class="v3-gl-btns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-cancel">Cancel</button><button type="button" class="rv-btn rv-btn--primary v3-gl-go" id="v3-gl-create">Create ladder</button></span></div>';
    host.querySelectorAll("[data-tile]").forEach(function (b) { b.onclick = function () { gl.tile = b.getAttribute("data-tile"); gl.msg = ""; glSetup(host); glRefresh(host); }; });
    var tg = host.querySelector("#v3-gl-target");
    if (tg) tg.onchange = function () {
      var v = tg.value;
      if (v.charAt(0) === "r") gl.race = v.slice(1); else { gl.race = ""; gl.year = parseInt(v.slice(1), 10); }
      glRefresh(host);
    };
    var km = host.querySelector("#v3-gl-km");
    if (km) km.onchange = function () { gl.km = km.value; glRefresh(host); };
    host.querySelectorAll("[data-stp]").forEach(function (b) {
      b.onclick = function () {
        var k = b.getAttribute("data-stp");
        if (k.indexOf("margin") === 0 && gl.bq) gl.margin = k.slice(-1) === "+" ? gl.bq.margin_next : gl.bq.margin_prev;
        if (k.indexOf("time") === 0 && gl.time && gl.time.valid) gl.time = { text: k.slice(-1) === "+" ? gl.time.next : gl.time.prev };
        glRefresh(host);
      };
    });
    host.querySelector("#v3-gl-cancel").onclick = function () { gl.editing = false; loadGoalLadder(); };
    host.querySelector("#v3-gl-create").onclick = function () { glCreate(host); };
  }
  function glRefresh(host) {
    var q = [];
    if (gl.tile === "bq") q.push("year=" + gl.year + (gl.margin != null ? "&margin=" + gl.margin : ""));
    else { q.push("time=" + encodeURIComponent((gl.time && gl.time.text) || "3:59:00")); if (gl.tile === "custom" && gl.km) q.push("km=" + encodeURIComponent(gl.km)); }
    csrfFetch("/api/goal-ladder/preview?" + q.join("&")).then(function (r) { return r.json(); }).then(function (d) {
      if (d.bq) { gl.bq = d.bq; if (gl.margin == null && d.bq.available) gl.margin = d.bq.margin_sec; }
      if (d.time) gl.time = d.time;
      glSetup(host);
    }).catch(function () {});
  }
  function glCreate(host) {
    var body = { type: gl.tile }, msg = host.querySelector("#v3-gl-msg");
    if (gl.tile === "bq") { body.target_year = gl.year; if (gl.margin != null) body.cutoff_margin_sec = gl.margin; }
    else {
      if (!gl.time || !gl.time.valid) { msg.textContent = "Enter a goal time."; return; }
      body.target_seconds = gl.time.sec;
      if (gl.tile === "custom") body.distance_km = parseFloat(gl.km);
      if (gl.race) {
        var r = gl.setup.races.filter(function (x) { return x.id === gl.race; })[0];
        if (r) body.steps = [{ target_sec: gl.time.sec, date: r.date, race_id: r.id }];
      } else body.target_year = gl.year;
    }
    csrfFetch("/api/goal-ladder", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) {
        if (x.ok) { gl.editing = false; loadGoalLadder(); }
        else msg.textContent = typeof x.j.detail === "string" ? x.j.detail : "Check the goal fields.";
      });
  }
  function glNode(n, i) {
    var st = n.kind === "now" ? "now" : (n.met || n.kind === "done" ? "met" : n.kind);
    var mark = n.kind === "now" ? "\u2713" : (st === "met" ? "\u2713" : String(n.step + 1));
    var pick = n.kind !== "now" && n.needs_race ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm v3-gl-pick" data-gl-pick="' + esc(String(n.step)) + '">Pick a race</button>' : "";
    return '<li class="v3-gl-node ' + esc(st) + '"' + (n.kind === "current" ? ' aria-current="step"' : "") + '><i class="v3-mono">' + esc(mark) + '</i>' +
      '<span class="v3-gl-nt"><b class="v3-mono">' + esc(n.pill) + "</b><span>" + esc(n.kind === "now" ? "estimate today" : n.sub) + "</span></span>" +
      (n.kind === "now" ? '<em class="v3-gl-tag">Now</em>' : (n.met ? '<em class="v3-gl-tag">Met</em>' : "")) + pick + "</li>";
  }
  function glCheck(c) {
    return '<div class="v3-gl-ck"><b>' + esc(c.label) + '</b><div class="v3-gl-bar"><i style="width:' + esc(c.pct) + '%"></i></div>' +
      '<span class="v3-mono v3-xs">' + esc(c.now) + " → <b>" + esc(c.need) + '</b></span><span class="v3-gl-st ' + esc(c.status.kind) + '">' + esc(c.status.text) + "</span></div>";
  }
  function glActive(host, d) {
    var b = d.board, cur = b.current;
    host.innerHTML = '<div class="v3-gl-top"><div><span class="rv-label">Goal ladder · ' + esc(b.goal_title) + '</span><div class="v3-sm">' + esc(b.sub) + "</div></div>" +
      '<span class="v3-gl-btns"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-edit">Edit steps</button><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-change">Change goal</button></span></div>' +
      '<div class="v3-gl-body"><ol class="v3-gl-nodes">' + b.nodes.map(glNode).join("") + "</ol>" +
      (cur ? '<div class="v3-gl-cur"><div class="v3-gl-curh"><div><span class="rv-label">To reach</span> <b>' + esc(cur.title) + '</b></div><span class="v3-mono">' + esc(cur.met_text) + "</span></div>" +
        '<div class="v3-gl-cks">' + cur.checkpoints.map(glCheck).join("") + "</div></div>" : '<p class="v3-sm">Every step is met.</p>') + "</div>";
    host.querySelectorAll("[data-gl-pick]").forEach(function (pb) { pb.onclick = function () { gl.editing = true; glStart(host); }; });
    host.querySelector("#v3-gl-change").onclick = function () { gl.editing = true; glStart(host); };
    host.querySelector("#v3-gl-edit").onclick = function () { gl.editing = true; glStart(host); };
  }
  function glStart(host) {
    var d = gl.payload, st = d.setup || gl.setup;
    if (!st) return;
    gl.setup = st; gl.year = gl.year || st.default_year; gl.bq = st.bq; gl.time = st.time; gl.margin = st.bq && st.bq.available ? st.bq.margin_sec : null; gl.race = "";
    glSetup(host);
  }
  function loadGoalLadder() {
    csrfFetch("/api/goal-ladder").then(function (r) { return r.json(); }).then(function (d) {
      var root = document.querySelector("#v3-season-root .v3-v4"), host = document.getElementById("v3-goal-ladder");
      if (d.bq_available === undefined) return;  // not a goal-ladder payload
      if (!host) {
        if (!root) return;
        host = document.createElement("section");
        host.className = "rv-card v3-card v3-gl";
        host.id = "v3-goal-ladder";
        root.appendChild(host);
      }
      gl.payload = d;
      if (d.setup) gl.setup = d.setup;
      if (d.board && !gl.editing) glActive(host, d);
      else if (d.goal && !d.board) host.innerHTML = '<span class="rv-label">Goal ladder</span><p class="v3-sm">' + esc(d.error || "No steps yet.") + '</p><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-gl-change">Change goal</button>';
      else if (d.setup || gl.setup) { if (!d.setup) d.setup = gl.setup; glStart(host); }
      var ch = host.querySelector("#v3-gl-change"); if (ch && !d.board) ch.onclick = function () { gl.editing = true; loadGoalLadder(); };
      fitColumns();
    }).catch(function () {});
  }

  function loadLadders() {
    csrfFetch("/api/plan/ladder-state").then(function (r) { return r.json(); }).then(function (d) {
      state.ladderPanel = d.panel || {};
      paintLadders();
    }).catch(function () { var b = document.getElementById("v3-ladders"); if (b) b.textContent = "Ladders unavailable."; });
  }

  function bindAdvanced(host, s) {
    host.querySelectorAll('input[name="v3-qt"]').forEach(function (r) {
      r.onchange = function () {
        s.quality_types = r.value === "phase" ? [] : (s.quality_types && s.quality_types.length ? s.quality_types : ["threshold", "intervals"]);
        host.querySelector("#v3-advanced").outerHTML = advancedHtml(s);
        bindAdvanced(host, s);
        debouncePreview();
      };
    });
    host.querySelectorAll("[data-qt]").forEach(function (b) {
      b.onclick = function () {
        var t = b.getAttribute("data-qt"), cur = (s.quality_types || []).slice(), i = cur.indexOf(t);
        if (i >= 0) { if (cur.length > 1) cur.splice(i, 1); } else cur.push(t);
        s.quality_types = cur;
        b.classList.toggle("on", cur.indexOf(t) >= 0);
        b.setAttribute("aria-pressed", cur.indexOf(t) >= 0);
        host.querySelectorAll("[data-qt]").forEach(function (x) {
          var on = cur.indexOf(x.getAttribute("data-qt")) >= 0; x.classList.toggle("on", on); x.setAttribute("aria-pressed", on);
        });
        debouncePreview();
      };
    });
    host.querySelectorAll("[data-switch]").forEach(function (b) {
      b.onclick = function () {
        var k = b.getAttribute("data-switch"); s[k] = !s[k];
        b.classList.toggle("on", !!s[k]); b.setAttribute("aria-checked", !!s[k]);
      };
    });
    loadLadders();
  }

  function taperChips(s) {
    return (s.a_taper_factors || []).map(function (f, i) {
      return '<label class="v3-tchip"><input type="number" min="10" max="100" step="1" inputmode="numeric" data-taper-week="' + i +
        '" value="' + Math.round(f * 100) + '" aria-label="Taper week ' + (i + 1) + ' percent of normal load"><span>%</span></label>';
    }).join("");
  }

  function openSettings() {
    csrfFetch(PLAN_SETTINGS_API).then(function (r) { return r.json(); }).then(function (data) {
      state.settings = data;
      state.startingCtl = data.starting_ctl != null ? data.starting_ctl : 41;
      state.draft = JSON.parse(JSON.stringify(settingsOf()));
      state.draftBase = JSON.stringify(state.draft);
      renderDrawer();
    });
  }

  function renderDrawer() {
    var host = document.getElementById("v3-drawer-host");
    if (!host) return;
    watchDrawerHost();
    host.hidden = false;
    var s = state.draft;
    var peakCtl = s.peak_ctl || 58;
    host.innerHTML =
      '<div class="v3-drawer-bg" data-close></div>' +
      '<div class="v3-drawer" role="dialog" aria-label="Plan settings">' +
      '<div class="v3-drawer-head"><div><span class="v3-drawer-title">Plan settings</span>' +
      '<span class="rv-subtitle">' + esc((state.plan && state.plan.season_name) || "Season") +
      " · used to build every week's target and draft</span></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<div class="v3-drawer-body">' +
      '<div class="v3-sec"><span class="rv-label">Your week</span>' +
      '<div class="v3-rw v3-rw--days"><div class="v3-rl"><b>Days by role</b><span>Tap a day to change · ＋ adds a gym session after a run · up to 2 quality days</span></div>' +
      '<div class="v3-days" id="v3-days">' +
      (s.day_roles || ROLE_CYCLE).map(function (r, i) { return dayChip(r, i, s); }).join("") + "</div></div>" +
      stepperRow("Time available", "Hours a week the plan can use at its biggest", "v3-hours", window.RvWords.duration((s.hours_available || 8) * 60)) +
      stepperRow("Minimum run days", "Gym moves onto a quality day before a run is dropped", "v3-minrun", (s.min_run_days == null ? 4 : s.min_run_days) + " days") +
      stepperRow("Strength sessions", "Lower A, upper/core B", "v3-str", (s.strength_count == null ? 2 : s.strength_count) + " a week") +
      stepperRow("Plyo sessions", "Plyometrics for Economy", "v3-plyo", (s.plyo_count == null ? 1 : s.plyo_count) + " a week") +
      "</div>" +
      '<div class="v3-sec"><span class="rv-label">Load</span>' +
      '<div class="v3-rw"><div class="v3-rl"><b>Starting fitness</b><span>From your data today</span></div>' +
      '<span class="v3-mono" style="font-size:16px;font-weight:700">CTL ' + Math.round(state.startingCtl) + "</span></div>" +
      stepperRow("Peak fitness to reach", "Suggested 56–60 for 4:30 from your history", "v3-peak", "CTL " + Math.round(peakCtl)) +
      stepperRow("Max ramp", "Above +5 a week raises injury risk", "v3-ramp", "+" + (s.max_ramp_ctl || 4) + " / wk") +
      stepperRow("Deload every", "An easier week every N weeks", "v3-ez-every", "every " + (s.easier_every || 3) + " wk") +
      stepperRow("Deload lighter by", "How much lighter the easier week is", "v3-ez-pct", "−" + Math.round((s.easier_pct || 0.25) * 100) + "%") +
      "</div>" +
      '<div class="v3-sec"><span class="rv-label">Around races</span>' +
      stepperRow("A-race taper length", "Marathon default 3 weeks", "v3-ataper-weeks", (s.a_taper_factors || []).length + " weeks") +
      '<div class="v3-rw"><div class="v3-rl"><b>A-race taper load per week</b><span>% of normal load, first week to race week</span></div>' +
      '<div class="v3-tchips" id="v3-tchips">' + taperChips(s) + "</div></div>" +
      stepperRow("B-race mini-taper days", "Days before a B race", "v3-btaper-days", (s.b_mini_taper_days || 5) + " days") +
      stepperRow("B-race mini-taper lighter by", "How much lighter those days are", "v3-btaper-pct", "−" + Math.round((s.b_mini_taper_pct || 0.3) * 100) + "%") +
      stepperRow("Recovery after A", "Easy days after an A race", "v3-rec-a",
        (s.recovery_after_a_days == null ? 14 : s.recovery_after_a_days) + " days") +
      stepperRow("Recovery after B", "Easy days after a B race", "v3-rec-b",
        (s.recovery_after_b_days == null ? 4 : s.recovery_after_b_days) + " days") +
      '<div class="v3-rw"><div class="v3-rl"><b>C races</b><span>Replace the week\'s long run or quality session</span></div>' +
      '<span class="v3-chip-c">train through</span></div></div>' +
      '<div class="v3-sec"><span class="rv-label">Blocked dates</span>' +
      global.BlockedDates.html(s.blocked_ranges || [], null) + "</div>" +
      '<div class="v3-sec"><span class="rv-label">Guardrails</span>' +
      '<div class="v3-rw"><div class="v3-rl"><b>Hard days apart</b></div><span class="v3-mono" style="font-weight:700">' +
      (s.hard_days_apart_hours || 48) + " h</span></div>" +
      '<div class="v3-rw"><div class="v3-rl"><b>Long run share</b><span>Of the week\'s TSS</span></div><span class="v3-mono" style="font-weight:700">≤ 30%</span></div>' +
      '<div class="v3-rw"><div class="v3-rl"><b>Weekly ceiling</b><span>Never plan above, from your 4-week load</span></div>' +
      '<span class="v3-mono" style="font-weight:700">' + (s.guardrail_mult || 1.3) + " × avg</span></div></div>" +
      '<div class="v3-sec" id="v3-base-blocks"></div>' +
      '<div class="v3-sec" id="v3-weight-guard"></div>' +
      advancedHtml(s) + "</div>" +
      '<div class="v3-drawer-foot"><div class="v3-drawer-confirm"></div>' +
      '<span class="rv-subtitle" id="v3-settings-preview">Changes stay a draft until you save.</span>' +
      '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" id="v3-settings-cancel">Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--primary" id="v3-settings-apply">Save and update plan</button></div></div></div>';
    host.querySelectorAll("[data-close]").forEach(function (el) { el.onclick = requestClose; });
    document.getElementById("v3-settings-cancel").onclick = closeDrawer;
    function paintDays() {
      document.getElementById("v3-days").innerHTML = (s.day_roles || ROLE_CYCLE).map(function (r, i) { return dayChip(r, i, s); }).join("");
      bindDays();
    }
    function bindDays() {
      host.querySelectorAll("[data-day]").forEach(function (btn) {
        btn.onclick = function () {
          var roles = (s.day_roles || ROLE_CYCLE).slice();
          var i = parseInt(btn.getAttribute("data-day"), 10), n = ROLE_CYCLE.indexOf(roles[i]);
          do {
            n = (n + 1) % ROLE_CYCLE.length;
            roles[i] = ROLE_CYCLE[n];
          } while (roles[i] === "quality" && roles.filter(function (r) { return r === "quality"; }).length > 2);
          s.day_roles = roles;
          if (roles[i] === "rest" || roles[i] === "strength") s.gym_after_run_days = (s.gym_after_run_days || []).filter(function (d) { return d !== i; });
          paintDays();
          debouncePreview();
        };
      });
      host.querySelectorAll("[data-gym]").forEach(function (btn) {
        btn.onclick = function () {
          var i = parseInt(btn.getAttribute("data-gym"), 10), g = (s.gym_after_run_days || []).slice(), at = g.indexOf(i);
          if (at >= 0) g.splice(at, 1); else g.push(i);
          s.gym_after_run_days = g.sort();
          paintDays();
          debouncePreview();
        };
      });
    }
    bindDays();
    host.querySelectorAll("[data-step]").forEach(function (btn) {
      btn.onclick = function () {
        stepSetting(s, btn.getAttribute("data-step"), parseInt(btn.getAttribute("data-dir"), 10));
        paintSettingsLabels(s);
        debouncePreview();
      };
    });
    bindTaperChips(host, s);
    bindAdvanced(host, s);
    bindBlockedDates(host, function (ns) { s.blocked_ranges = ns.blocked_ranges; renderDrawer(); });
    if (global.PlanSettingsBaseBlocks) global.PlanSettingsBaseBlocks.mount(document.getElementById("v3-base-blocks"));
    if (global.PlanSettingsWeight) global.PlanSettingsWeight.mount(document.getElementById("v3-weight-guard"));
    document.getElementById("v3-settings-apply").onclick = function () { saveSettings(s); };
    debouncePreview();
  }

  function bindTaperChips(host, s) {
    host.querySelectorAll("[data-taper-week]").forEach(function (inp) {
      inp.onchange = function () {
        var i = parseInt(inp.getAttribute("data-taper-week"), 10);
        var v = Math.max(10, Math.min(100, Math.round(Number(inp.value) || 0)));
        var f = (s.a_taper_factors || []).slice();
        f[i] = v / 100;
        s.a_taper_factors = f;
        inp.value = v;
        debouncePreview();
      };
    });
  }

  function stepperRow(title, sub, id, value) {
    return '<div class="v3-rw"><div class="v3-rl"><b>' + esc(title) + "</b><span>" + esc(sub) + "</span></div>" +
      '<div class="v3-stp"><button type="button" class="rv-btn rv-btn--icon" data-step="' + id + '" data-dir="-1" aria-label="Less ' + esc(title) + '">−</button>' +
      "<b id=\"" + id + "-lab\">" + esc(value) + "</b>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-step="' + id + '" data-dir="1" aria-label="More ' + esc(title) + '">+</button></div></div>';
  }

  function pctStep(cur, dflt, dir, lo, hi) {
    var v = Math.round((cur == null ? dflt : cur) * 100) + dir * 5;
    return Math.max(lo, Math.min(hi, v)) / 100;
  }

  function stepSetting(s, id, dir) {
    WARN_STEPS.forEach(function (w) {
      if (id === w[0]) s[w[1]] = Math.max(w[3], Math.min(w[4], (s[w[1]] == null ? w[2] : s[w[1]]) + dir));
    });
    if (id === "v3-hours") s.hours_available = Math.max(4, (s.hours_available || 8) + dir);
    if (id === "v3-minrun") s.min_run_days = Math.max(1, Math.min(7, (s.min_run_days == null ? 4 : s.min_run_days) + dir));
    if (id === "v3-str") s.strength_count = Math.max(0, Math.min(5, (s.strength_count == null ? 2 : s.strength_count) + dir));
    if (id === "v3-plyo") s.plyo_count = Math.max(0, Math.min(3, (s.plyo_count == null ? 1 : s.plyo_count) + dir));
    if (id === "v3-peak") s.peak_ctl = Math.max(30, (s.peak_ctl || 58) + dir);
    if (id === "v3-ramp") s.max_ramp_ctl = Math.max(1, (s.max_ramp_ctl || 4) + dir);
    if (id === "v3-ez-every") s.easier_every = Math.max(2, Math.min(8, (s.easier_every || 3) + dir));
    if (id === "v3-ez-pct") s.easier_pct = pctStep(s.easier_pct, 0.25, dir, 5, 50);
    if (id === "v3-ataper-weeks") {
      var f = (s.a_taper_factors || [0.77, 0.61, 0.39]).slice();
      var n = Math.max(2, Math.min(4, f.length + dir));
      var all = [0.85, 0.77, 0.61, 0.39];
      while (f.length > n) f.shift();
      while (f.length < n) f.unshift(all[Math.max(0, all.length - f.length - 1)]);
      s.a_taper_factors = f;
      var box = document.getElementById("v3-tchips");
      if (box) { box.innerHTML = taperChips(s); bindTaperChips(document, s); }
    }
    if (id === "v3-btaper-days") s.b_mini_taper_days = Math.max(2, Math.min(7, (s.b_mini_taper_days || 5) + dir));
    if (id === "v3-btaper-pct") s.b_mini_taper_pct = pctStep(s.b_mini_taper_pct, 0.3, dir, 5, 60);
    if (id === "v3-rec-a") s.recovery_after_a_days = Math.max(7, Math.min(28, (s.recovery_after_a_days == null ? 14 : s.recovery_after_a_days) + dir));
    if (id === "v3-rec-b") s.recovery_after_b_days = Math.max(0, Math.min(7, (s.recovery_after_b_days == null ? 4 : s.recovery_after_b_days) + dir));
  }

  function paintSettingsLabels(s) {
    WARN_STEPS.forEach(function (w) {
      setLab(w[0] + "-lab", (s[w[1]] == null ? w[2] : s[w[1]]) + (w[1] === "warn_many_count" ? " races" : " wk"));
    });
    setLab("v3-hours-lab", window.RvWords.duration((s.hours_available || 8) * 60));
    setLab("v3-minrun-lab", (s.min_run_days == null ? 4 : s.min_run_days) + " days");
    setLab("v3-str-lab", (s.strength_count == null ? 2 : s.strength_count) + " a week");
    setLab("v3-plyo-lab", (s.plyo_count == null ? 1 : s.plyo_count) + " a week");
    setLab("v3-peak-lab", "CTL " + Math.round(s.peak_ctl || 58));
    setLab("v3-ramp-lab", "+" + (s.max_ramp_ctl || 4) + " / wk");
    setLab("v3-ez-every-lab", "every " + (s.easier_every || 3) + " wk");
    setLab("v3-ez-pct-lab", "−" + Math.round((s.easier_pct || 0.25) * 100) + "%");
    setLab("v3-ataper-weeks-lab", (s.a_taper_factors || []).length + " weeks");
    setLab("v3-btaper-days-lab", (s.b_mini_taper_days || 5) + " days");
    setLab("v3-btaper-pct-lab", "−" + Math.round((s.b_mini_taper_pct || 0.3) * 100) + "%");
    setLab("v3-rec-a-lab", (s.recovery_after_a_days == null ? 14 : s.recovery_after_a_days) + " days");
    setLab("v3-rec-b-lab", (s.recovery_after_b_days == null ? 4 : s.recovery_after_b_days) + " days");
  }

  function setLab(id, t) {
    var el = document.getElementById(id);
    if (el) el.textContent = t;
  }

  function debouncePreview() {
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(function () {
      var s = Object.assign({}, curSettings());
      var rd = state.raceDraft;
      if (rd && rd.id && rd.recovery_days_default != null) {
        s.race_id = rd.id;
        s.race_recovery_days = effectiveRecovery(rd);
      }
      csrfFetch(LOAD_PLAN_PREVIEW, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      }).then(function (r) { return r.json(); }).then(function (p) {
        var el = document.getElementById("v3-settings-preview");
        var tsb = p.race_day_tsb;
        if (el) el.innerHTML = "Preview: peak week <b class=\"v3-mono\">" + Math.round(p.peak_week_tss || 0) +
          "</b> · race-day TSB <b class=\"v3-mono\" style=\"color:#15803d\">" +
          ((tsb >= 0 ? "+" : "") + Math.round(tsb || 0)) + "</b> · " + ((p.weeks || []).length) + " weeks";
        var rbox = document.getElementById("v3-r-preview-body");
        if (rbox && state.raceDraft) fillRacePreview(rbox, p);
      });
    }, 300);
  }

  function saveSettings(s) {
    if (state.saving) return;
    state.saving = true;
    var btn = document.getElementById("v3-settings-apply");
    if (btn) btn.disabled = true;
    csrfFetch(PLAN_SETTINGS_API, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
    }).then(function (r) {
      if (!r.ok) throw new Error("Could not save settings");
      return csrfFetch(LOAD_PLAN_APPLY, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(s)
      });
    }).then(function () { state.draftBase = JSON.stringify(s); location.reload(); }, function () {
      state.saving = false;
      if (btn) btn.disabled = false;
      var el = document.getElementById("v3-settings-preview");
      if (el) el.textContent = "Could not save settings. Nothing was changed.";
    });
  }

  function findRaceForModal(id) {
    if (id == null || id === "") return null;
    var sid = String(id);
    var found = listedRaces().filter(function (r) { return String(r.id) === sid; })[0] || null;
    if (found) return found;
    ((state.season && state.season.seasons) || []).forEach(function (s) {
      (s.races || []).forEach(function (r) { if (String(r.id) === sid) found = r; });
    });
    (((state.season && state.season.current) || {}).races || []).forEach(function (r) {
      if (String(r.id) === sid) found = r;
    });
    return found;
  }

  function addDaysISO(iso, n) {
    var p = String(iso || "").slice(0, 10).split("-");
    if (p.length < 3) return "";
    var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2]));
    if (isNaN(d.getTime())) return "";
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }

  function monthsBeforeISO(iso, months) {
    var p = String(iso || "").slice(0, 10).split("-");
    if (p.length < 3) return "";
    var y = +p[0];
    var m = +p[1] - 1 - months;
    var day = +p[2];
    var first = new Date(Date.UTC(y, m, 1));
    var last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate();
    first.setUTCDate(Math.min(day, last));
    return first.toISOString().slice(0, 10);
  }

  function suggestSeasonStart(raceDate, raceId) {
    var seasons = (ov().seasons) || [];
    var prev = null;
    seasons.forEach(function (s) {
      if (!s || !s.end) return;
      if (raceId && String(s.a_race_id) === String(raceId)) return;
      if (raceDate && String(s.end).slice(0, 10) >= String(raceDate).slice(0, 10)) return;
      if (!prev || String(s.end) > String(prev.end)) prev = s;
    });
    if (prev) {
      var after = prev.recovery && prev.recovery.end
        ? addDaysISO(prev.recovery.end, 1)
        : addDaysISO(prev.end, 1);
      if (after && (!raceDate || after < raceDate)) return after;
    }
    return monthsBeforeISO(raceDate, 6);
  }

  // BB-6: the add/edit warning. Shown when date, distance or priority changed (always for a new race).
  function warnCheck(host, d) {
    if (!global.SeasonReadiness) return;
    var o = d.orig;
    var changed = !o || o.race_date !== d.race_date || Number(o.distance_km) !== Number(d.distance_km) || o.priority !== d.priority;
    var box = host.querySelector("#v3-r-warn");
    if (!box) return;
    if (d.repaintKeepWarn && d.warnRes) { // a choice was just made: keep the warning and the choice on screen
      d.repaintKeepWarn = false;
      box.innerHTML = global.SeasonReadiness.warnHtml(d.warnRes, d);
      global.SeasonReadiness.wireChoices(host, d, clock);
      return;
    }
    if (!changed) { box.innerHTML = ""; return; }
    global.SeasonReadiness.checkForm(host, d, clock);
  }

  function openRaceModal(id) {
    var host = document.getElementById("v3-drawer-host");
    if (!host) return;
    watchDrawerHost();
    var existing = findRaceForModal(id);
    host.hidden = false;
    var r = existing || { name: "", race_date: "", distance_km: 21.1, priority: "C", planned_rpe: 6, goal_time_seconds: "", notes: "" };
    // Overview rows use `date` (not race_date) and `notes` is the plan line — skip that.
    state.raceDraft = {
      id: id,
      name: r.name || "",
      race_date: String(r.race_date || r.date || "").slice(0, 10),
      distance_km: r.distance_km || 21.1,
      priority: r.priority || "C",
      planned_rpe: r.planned_rpe || 6,
      goal_time_seconds: r.goal_time_seconds || r.target_sec || r.goal_sec || null,
      notes: r.run_as != null ? "" : (r.notes || ""),
      status_estimate_sec: r.status_estimate_sec || r.estimate_sec,
      season_start: r.season_start || "",
      season_start_custom: !!r.season_start,
      recovery_days: r.recovery_days != null ? r.recovery_days : null,
      recovery_days_default: r.recovery_days_default != null ? r.recovery_days_default : null,
      recovery_days_effective: r.recovery_days_effective != null ? r.recovery_days_effective : null,
      recovery_orig: r.recovery_days_effective != null ? r.recovery_days_effective : null,
      orig: existing ? { race_date: String(r.race_date || r.date || "").slice(0, 10), distance_km: r.distance_km, priority: r.priority } : null
    };
    paintRaceModal(host, existing);
  }

  // W-1: Pacing section. The backend owns suggestions (pacing_plan.suggest); JS only formats.
  function pacingHtml(d) {
    var pl = d.pacing || {};
    var sug = d.pacing_suggestion;
    var opts = sug && sug.options ? Object.keys(sug.options) : [];
    var type = pl.cap_type || "hr";
    var isPow = type === "power";
    var capVal = pl.cap_value != null ? (type === "pace" ? clock(pl.cap_value).replace(/^0:/, "") : pl.cap_value) : "";
    var thenVal = pl.then_target != null ? (isPow ? pl.then_target : clock(pl.then_target).replace(/^0:/, "")) : "";
    var rule = sug && sug.options && sug.options[type] ? sug.options[type].rule : "";
    return '<div class="v3-f" id="v3-r-pacing"><span>Pacing · start cap</span>' +
      '<div class="v3-grid-2b">' +
      '<label class="v3-f">First km<input class="v3-in v3-mono" id="v3-p-km" inputmode="decimal" value="' + esc(String(pl.cap_km != null ? pl.cap_km : (sug && sug.cap_km) || 5)) + '"></label>' +
      '<label class="v3-f">Cap by<select class="v3-in" id="v3-p-type">' +
      [["hr", "Heart rate"], ["power", "Power"], ["pace", "Pace"]].map(function (o) {
        return '<option value="' + o[0] + '"' + (o[0] === type ? " selected" : "") + ">" + o[1] + "</option>";
      }).join("") + "</select></label></div>" +
      '<div class="v3-grid-2b">' +
      '<label class="v3-f">Cap ' + (type === "hr" ? "(bpm, at most)" : type === "power" ? "(W, at most)" : "(m:ss/km, no faster)") +
      '<input class="v3-in v3-mono" id="v3-p-cap" value="' + esc(String(capVal)) + '"></label>' +
      '<label class="v3-f">Then ' + (isPow ? "(W)" : "(m:ss/km)") + '<input class="v3-in v3-mono" id="v3-p-then" value="' + esc(String(thenVal)) + '"></label></div>' +
      '<label class="v3-f">Pacing notes<input class="v3-in" id="v3-p-notes" value="' + esc(pl.notes || "") + '"></label>' +
      '<span class="rv-subtitle" id="v3-p-rule">' + (rule ? "Suggested: " + esc(rule) : (d.id ? (opts.length ? "" : "Set a goal time and thresholds in Settings for a suggestion.") : "Save the race to get a suggestion.")) + "</span>" +
      (rule ? '<button type="button" class="v3-link" id="v3-p-use">Use suggestion</button>' : "") +
      (d.pacing ? '<button type="button" class="v3-link" id="v3-p-clear">Clear pacing plan</button>' : "") +
      "</div>";
  }

  function loadPacing(d, host, existing) {
    if (!d.id || d.pacingLoaded) return;
    d.pacingLoaded = true;
    Promise.all([
      fetch(RACES_API + "/" + encodeURIComponent(d.id), { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : {}; }),
      fetch("/api/races/" + encodeURIComponent(d.id) + "/pacing-suggestion", { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; })
    ]).then(function (res) {
      if (state.raceDraft !== d) return;
      d.pacing = res[0].pacing_plan || null;
      d.pacing_suggestion = res[1];
      paintRaceModal(host, existing);
    }).catch(function () {});
  }

  function pacingPayload(d) {
    if (!d.pacing) return null;
    var p = d.pacing;
    return { cap_km: p.cap_km, cap_type: p.cap_type, cap_value: p.cap_value, then_target: p.then_target || null, notes: p.notes || null };
  }

  function effectiveRecovery(d) {
    if (d.recovery_days != null) return d.recovery_days;
    return d.recovery_days_default != null ? d.recovery_days_default : 0;
  }

  function recoveryRowHtml(d) {
    var n = effectiveRecovery(d);
    var def = d.recovery_days_default;
    var hint = def != null ? "default " + d.priority + " · " + def + " day" + (def === 1 ? "" : "s") : "";
    return '<div class="v3-f"><span>Recovery after this race</span><div class="v3-rec-row">' +
      '<div class="v3-stp"><button type="button" class="rv-btn rv-btn--icon" data-rec-step="-1" aria-label="Less">−</button>' +
      '<b id="v3-r-rec-lab">' + n + " day" + (n === 1 ? "" : "s") + "</b>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-rec-step="1" aria-label="More">+</button></div>' +
      '<span class="rv-subtitle" id="v3-r-rec-hint">' + esc(hint) + "</span>" +
      (d.recovery_days != null && d.recovery_days !== def
        ? '<button type="button" class="v3-link" id="v3-r-rec-reset">Reset to default</button>' : "") +
      (d.id && window.RecoveryPopover
        ? '<button type="button" class="v3-link" id="v3-r-rec-pop">Save and re-draft the week…</button>' : "") +
      "</div></div>";
  }

  function recoveryChipsHtml(d) {
    var def = d.recovery_days_default;
    var cur = d.recovery_days;
    function chip(label, val, on) {
      return '<button type="button" class="v3-rec-chip' + (on ? " on" : "") + '" data-rec-chip="' + val + '">' + esc(label) + "</button>";
    }
    return chip("Fresh · 1 day", "1", cur === 1) + chip("OK · 2 days", "2", cur === 2) +
      chip("Tired · " + (def != null ? def + (def === 1 ? " day" : " days") : "default"), "default", cur == null);
  }

  function paintRaceModal(host, existing) {
    var d = state.raceDraft;
    var today = (state.season && state.season.today) || "";
    var raceDay = d.race_date && today && d.race_date <= today;
    var rpeHint = d.planned_rpe >= 8 ? (d.planned_rpe + " = race effort.") : "5–6 = run it as a long run.";
    host.innerHTML =
      '<div class="v3-drawer-bg" data-close></div>' +
      '<div class="v3-modal" role="dialog" aria-label="Edit race">' +
      '<div class="v3-modal-head"><div class="v3-modal-head-l">' + badgeHtml(d.priority, false) +
      "<div><span class=\"v3-drawer-title\">" + (d.id ? "Edit race" : "Add race") + "</span>" +
      '<span class="rv-subtitle">' + esc((state.plan && state.plan.season_name) || "") + "</span></div></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<div class="v3-modal-cols">' +
      '<div class="v3-modal-left">' +
      '<div class="v3-grid-2"><label class="v3-f">Race name<input class="v3-in" id="v3-r-name" value="' + esc(d.name) + '"></label>' +
      '<label class="v3-f">Date<input class="v3-in v3-mono" id="v3-r-date" type="date" value="' + esc(d.race_date) + '"></label></div>' +
      '<div class="v3-f"><span>Distance</span><div class="v3-seg" id="v3-r-dist">' +
      DIST_CHIPS.map(function (c) {
        var on = Math.abs((d.distance_km || 0) - c.km) < 0.2;
        return '<button type="button" class="v3-sg' + (on ? " on" : "") + '" data-km="' + c.km + '">' + c.label + "</button>";
      }).join("") +
      '<button type="button" class="v3-sg' + (d.distance_other ? " on" : "") + '" data-km="other">Other…</button></div>' +
      (d.distance_other ? '<input class="v3-in v3-mono" id="v3-r-km" type="number" min="0.1" step="0.1" aria-label="Distance km" placeholder="Distance km" value="' + esc(d.distance_km || "") + '" style="max-width:140px">' : "") + '</div>' +
      '<div class="v3-f"><span>Priority · what the plan does around it</span><div class="v3-seg" id="v3-r-pri">' +
      priCard("A", "Season target", "Peak + full taper. Ends the season.", d.priority) +
      priCard("B", "Tune-up", "3–5 day mini-taper. Recalibrates.", d.priority) +
      priCard("C", "Train through", "No taper. Replaces a key session.", d.priority) +
      "</div></div>" +
      (d.priority === "A"
        ? '<label class="v3-f">Season starts<input class="v3-in v3-mono" id="v3-r-season-start" type="date" value="' +
          esc(d.season_start_custom ? (d.season_start || "") : suggestSeasonStart(d.race_date, d.id)) + '">' +
          '<span class="rv-subtitle">6 months before this race, or the day after the previous A race. Change the date to set it yourself.</span></label>'
        : "") +
      '<div id="v3-r-warn" class="v3-wl-slot" aria-live="polite"></div>' +
      '<div class="v3-grid-2b"><label class="v3-f">Target time<input class="v3-in v3-mono" id="v3-r-goal" value="' +
      esc(d.goal_time_seconds ? clock(d.goal_time_seconds) : "") + '" placeholder="h:mm:ss" style="font-size:18px;font-weight:700">' +
      '<span class="rv-subtitle" id="v3-r-pace"></span></label>' +
      '<div class="v3-f"><span>Planned effort · RPE</span><div class="v3-rpg" id="v3-r-rpe">' +
      [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (n) {
        return '<button type="button" class="rv-pick v3-rp' + (n === d.planned_rpe ? " on" : "") + '" data-rpe="' + n + '">' + n + "</button>";
      }).join("") + "</div><span class=\"rv-subtitle\" title=\"Est. TSS = time × intensity² × 100\">" + esc(rpeHint) + "</span></div></div>" +
      recoveryRowHtml(d) +
      statusEstBox(d) +
      pacingHtml(d) +
      '<label class="v3-f">Notes<input class="v3-in" id="v3-r-notes" placeholder="Course, start time, travel, shoes…" value="' + esc(d.notes || "") + '"></label>' +
      (raceDay
        ? '<div class="v3-after"><span class="rv-label">After the race</span><div class="v3-grid-2">' +
          '<label class="v3-f">Chip time<input class="v3-in v3-mono" id="v3-r-chip" placeholder="h:mm:ss"></label>' +
          '<span class="rv-subtitle">A synced run on that date is matched automatically.</span></div>' +
          '<div class="v3-f"><span>Recovery</span><div class="v3-rec-chips" id="v3-r-rec-chips">' + recoveryChipsHtml(d) + "</div></div></div>"
        : '<p class="rv-subtitle">Opens on race day</p>') +
      "</div>" +
      '<div class="v3-modal-right"><span class="rv-label">What this changes</span>' +
      '<div class="v3-pv" id="v3-r-preview-body"><p class="rv-subtitle">' + PV_EMPTY + '</p></div>' +
      '<p class="rv-subtitle" style="font-size:12px">Changes show on the Season chart as you edit and apply when you save.</p></div></div>' +
      (d.error ? '<p class="v3-r-error" id="v3-r-error" role="alert" style="color:#b91c1c;margin:8px 20px">' + esc(d.error) + "</p>" : "") +
      '<div class="v3-modal-foot">' +
      (d.id ? '<button type="button" class="rv-btn rv-btn--secondary" id="v3-r-del">Delete race</button>' : "<span></span>") +
      '<div class="v3-calibrate"><button type="button" class="rv-btn rv-btn--secondary" data-close>Cancel</button>' +
      '<button type="button" class="rv-btn rv-btn--primary" id="v3-r-save">Save and update plan</button></div></div></div>';
    host.querySelectorAll("[data-close]").forEach(function (el) {
      el.onclick = function () { host.hidden = true; host.innerHTML = ""; };
    });
    document.getElementById("v3-r-name").oninput = function (e) { d.name = e.target.value; };
    document.getElementById("v3-r-date").oninput = function (e) {
      d.race_date = e.target.value;
      if (d.priority === "A" && !d.season_start_custom) {
        var startEl = document.getElementById("v3-r-season-start");
        if (startEl) startEl.value = suggestSeasonStart(d.race_date, d.id);
      }
      debouncePreview();
      d.warnChoice = ""; warnCheck(host, d);
    };
    var seasonStartEl = document.getElementById("v3-r-season-start");
    if (seasonStartEl) seasonStartEl.oninput = function (e) {
      d.season_start = e.target.value;
      d.season_start_custom = true;
    };
    document.getElementById("v3-r-goal").oninput = function (e) {
      d.goal_time_seconds = parseClock(e.target.value);
      paintPace();
      debouncePreview();
    };
    document.getElementById("v3-r-notes").oninput = function (e) { d.notes = e.target.value; };
    loadPacing(d, host, existing);
    d.repaint = function () { paintRaceModal(host, existing); };
    warnCheck(host, d);
    function pacingRead() {
      var type = document.getElementById("v3-p-type").value;
      var cap = document.getElementById("v3-p-cap").value, then = document.getElementById("v3-p-then").value;
      var num = function (v, isTime) { return isTime ? parseClock(v) : (parseFloat(v) || null); };
      d.pacing = {
        cap_km: parseFloat(document.getElementById("v3-p-km").value) || 5,
        cap_type: type,
        cap_value: num(cap, type === "pace"),
        then_target: num(then, type !== "power"),
        notes: document.getElementById("v3-p-notes").value
      };
      if (!d.pacing.cap_value) d.pacing = null;
    }
    ["v3-p-km", "v3-p-cap", "v3-p-then", "v3-p-notes"].forEach(function (i) { document.getElementById(i).oninput = pacingRead; });
    document.getElementById("v3-p-type").onchange = function () {
      var t = this.value, o = d.pacing_suggestion && d.pacing_suggestion.options && d.pacing_suggestion.options[t];
      d.pacing = o ? { cap_km: d.pacing_suggestion.cap_km, cap_type: t, cap_value: o.cap_value, then_target: o.then_target, notes: (d.pacing && d.pacing.notes) || "" }
                   : Object.assign({}, d.pacing || { cap_km: 5 }, { cap_type: t, cap_value: null });
      paintRaceModal(host, existing);
    };
    var useBtn = document.getElementById("v3-p-use");
    if (useBtn) useBtn.onclick = function () {
      var t = document.getElementById("v3-p-type").value, o = d.pacing_suggestion.options[t];
      d.pacing = { cap_km: d.pacing_suggestion.cap_km, cap_type: t, cap_value: o.cap_value, then_target: o.then_target, notes: (d.pacing && d.pacing.notes) || "" };
      paintRaceModal(host, existing);
    };
    var clrBtn = document.getElementById("v3-p-clear");
    if (clrBtn) clrBtn.onclick = function () { d.pacing = null; d.pacingCleared = true; paintRaceModal(host, existing); };
    host.querySelectorAll("[data-km]").forEach(function (btn) {
      btn.onclick = function () {
        var km = btn.getAttribute("data-km");
        if (km === "other") { d.distance_other = true; paintRaceModal(host, existing); return; }
        d.distance_other = false;
        d.distance_km = parseFloat(km);
        paintRaceModal(host, existing);
        debouncePreview();
      };
    });
    var kmIn = document.getElementById("v3-r-km");
    if (kmIn) kmIn.oninput = function () {
      var v = parseFloat(kmIn.value);
      if (v > 0) { d.distance_km = v; debouncePreview(); }
    };
    host.querySelectorAll("[data-pri]").forEach(function (btn) {
      btn.onclick = function () { d.priority = btn.getAttribute("data-pri"); d.warnChoice = ""; paintRaceModal(host, existing); debouncePreview(); };
    });
    host.querySelectorAll("[data-rpe]").forEach(function (btn) {
      btn.onclick = function () { d.planned_rpe = parseInt(btn.getAttribute("data-rpe"), 10); paintRaceModal(host, existing); debouncePreview(); };
    });
    host.querySelectorAll("[data-rec-step]").forEach(function (btn) {
      btn.onclick = function () {
        var cur = effectiveRecovery(d);
        d.recovery_days = Math.max(0, Math.min(28, cur + parseInt(btn.getAttribute("data-rec-step"), 10)));
        paintRaceModal(host, existing);
      };
    });
    var recPop = document.getElementById("v3-r-rec-pop");
    if (recPop) recPop.onclick = function () {
      window.RecoveryPopover.open(recPop, {
        race: { id: d.id, name: d.name, race_date: d.race_date, priority: d.priority },
        effective: effectiveRecovery(d), "default": d.recovery_days_default,
        firstDay: false,
        onSaved: function () { host.hidden = true; host.innerHTML = ""; if (typeof load === "function") load(); }
      });
    };
    var recReset = document.getElementById("v3-r-rec-reset");
    if (recReset) recReset.onclick = function () { d.recovery_days = null; paintRaceModal(host, existing); };
    host.querySelectorAll("[data-rec-chip]").forEach(function (btn) {
      btn.onclick = function () {
        var v = btn.getAttribute("data-rec-chip");
        d.recovery_days = v === "default" ? null : parseInt(v, 10);
        paintRaceModal(host, existing);
      };
    });
    document.getElementById("v3-r-save").onclick = function () { saveRace(d.id); };
    var del = document.getElementById("v3-r-del");
    if (del) del.onclick = function () {
      window.V2InlineConfirm.ask(del.parentNode, {
        message: "Delete this race? A calibrating A race will recalibrate the projection.", yes: "Delete", no: "Keep"
      }, function () {
        csrfFetch(RACES_API + "/" + encodeURIComponent(d.id), { method: "DELETE" })
          .then(function () { location.reload(); });
      });
    };
    paintPace();
    debouncePreview();
  }

  function priCard(pri, title, sub, on) {
    return '<button type="button" class="v3-pri' + (on === pri ? " on" : "") + '" data-pri="' + pri + '">' +
      '<span class="v3-pri-h">' + badgeHtml(pri, false) + "<b>" + esc(title) + "</b></span>" +
      '<span class="rv-subtitle" style="font-size:12px">' + esc(sub) + "</span></button>";
  }

  function statusEstBox(d) {
    if (d.priority === "C") {
      return '<div class="v3-est"><span class="rv-label">From Status</span><span>Train through. No taper on the estimate.</span></div>';
    }
    var est = clock(d.status_estimate_sec);
    var gap = d.status_estimate_sec != null && d.goal_time_seconds
      ? d.status_estimate_sec - d.goal_time_seconds : null;
    var gapTxt = gap == null ? "" : ((gap >= 0 ? "+" : "") + clock(Math.abs(gap)) + " vs target");
    return '<div class="v3-est"><span class="rv-label">From Status</span>' +
      "<span>All-out estimate <b class=\"v3-mono\" style=\"color:" + (gap != null && gap > 0 ? "#b91c1c" : "#15803d") + '">' +
      esc(est) + "</b></span>" +
      (gapTxt ? '<span class="v3-gap">' + esc(gapTxt) + "</span>" : "") + "</div>";
  }

  function paintPace() {
    var el = document.getElementById("v3-r-pace");
    var d = state.raceDraft;
    if (!el || !d || !d.goal_time_seconds || !d.distance_km) return;
    var spk = d.goal_time_seconds / d.distance_km;
    el.textContent = clock(spk).replace(/^0:/, "") + " /km";
  }

  var PV_EMPTY = "Add a date to see what changes.";

  function finiteNum(v) {
    if (v == null || v === "") return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }

  // One label for a week from either list: the preview has phase (key) + phase_label,
  // the overview has phase (label) + phase_key.
  function weekPhaseLabel(w) {
    if (!w) return "";
    var l = w.phase_label || PHASE[w.phase_key] || PHASE[w.phase] || w.phase || "";
    return String(l).replace(/_/g, " ");
  }

  // Pure: rows for the weeks that change. Same fields both sides (training_tss, phase label);
  // a week with a value missing on either side, or already over, is left out.
  function racePreviewRows(before, after, todayIso) {
    var byStart = {};
    (before || []).forEach(function (w) { if (w && w.week_start) byStart[String(w.week_start).slice(0, 10)] = w; });
    var rows = [];
    (after || []).forEach(function (w) {
      if (!w || !w.week_start) return;
      var ws = String(w.week_start).slice(0, 10);
      var we = String(w.week_end || w.week_start).slice(0, 10);
      if (todayIso && we < todayIso) return;
      var prev = byStart[ws];
      if (!prev) return;
      var t0 = finiteNum(prev.training_tss), t1 = finiteNum(w.training_tss);
      var p0 = weekPhaseLabel(prev), p1 = weekPhaseLabel(w);
      if (t0 == null || t1 == null || !p0 || !p1) return;
      t0 = Math.round(t0); t1 = Math.round(t1);
      if (t0 === t1 && p0 === p1) return;
      rows.push({ week_start: ws, text: t0 + " → " + t1 + (p0 === p1 ? " · " + p1 : " · " + p0 + " → " + p1) });
    });
    return rows;
  }

  function racePreviewHtml(d, p, before, todayIso) {
    if (!d || !d.race_date || !(Number(d.distance_km) > 0)) return '<p class="rv-subtitle">' + PV_EMPTY + "</p>";
    var after = (p && p.weeks) || [];
    var rows = racePreviewRows(before, after, todayIso).map(function (r) {
      return pv("Week of " + fmtDay(r.week_start), r.text);
    });
    var week = null;
    after.forEach(function (w) {
      if (d.race_date >= w.week_start && d.race_date <= w.week_end) week = w;
    });
    var tss = week ? (week.races || []).map(function (x) { return finiteNum(x.tss) || 0; }).reduce(function (a, b) { return a + b; }, 0) : null;
    var tsb = finiteNum(p && p.race_day_tsb);
    return (tss != null ? pv("Est. TSS", Math.round(tss)) : "") +
      (rows.length ? rows.join("") : '<p class="rv-subtitle">No change to your plan.</p>') +
      (tsb != null ? pv("Race-day TSB", (tsb >= 0 ? "+" : "") + Math.round(tsb)) : "");
  }

  function fillRacePreview(box, p) {
    var today = ((state.overview && state.overview.today) || "").slice(0, 10);
    box.innerHTML = racePreviewHtml(state.raceDraft, p, (state.plan && state.plan.weeks) || [], today);
  }

  function pv(k, v) {
    return '<div class="v3-pv-row"><span>' + esc(k) + '</span><b class="v3-mono">' + esc(String(v)) + "</b></div>";
  }

  function recoveryToast(saved) {
    var rr = saved && saved.recovery_redraft;
    if (!rr) return;
    var days = rr.redrafted_days || [];
    var names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    function wd(iso) { return names[new Date(iso + "T00:00:00").getDay()]; }
    var span = days.length ? " · " + (days.length === 1 ? wd(days[0]) : wd(days[0]) + "–" + wd(days[days.length - 1])) + " re-drafted" : "";
    var el = document.createElement("div");
    el.className = "v3-toast";
    el.setAttribute("role", "status");
    el.textContent = "Recovery " + rr.old + " → " + rr.new + (rr.new === 1 ? " day" : " days") + span;
    el.style.cssText = "position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:#0b1530;color:#fff;padding:10px 16px;border-radius:10px;font-size:13px;font-weight:600;z-index:1000";
    document.body.appendChild(el);
    setTimeout(function () { el.remove(); }, 5000);
  }

  function saveRace(id) {
    // #2233: single-flight. A second click/tap/Enter while a save is in flight is a no-op.
    if (state.saving) return;
    var d = state.raceDraft;
    d.error = "";
    var body = {
      name: d.name,
      date: d.race_date,
      race_date: d.race_date,
      distance_km: d.distance_km,
      priority: d.priority,
      goal_time_seconds: d.goal_time_seconds,
      planned_rpe: d.planned_rpe,
      notes: d.notes,
      season_start: d.priority === "A" && d.season_start_custom ? (d.season_start || null) : null,
      recovery_days: d.recovery_days
    };
    if (id && d.pacingLoaded) body.pacing_plan = pacingPayload(d);
    var url = id ? (RACES_API + "/" + encodeURIComponent(id)) : RACES_API;
    state.saving = true;
    var saveBtn = document.getElementById("v3-r-save");
    if (saveBtn) saveBtn.disabled = true;
    var host = document.getElementById("v3-drawer-host");
    if (host) { host.hidden = true; host.innerHTML = ""; }
    renderSeason();
    csrfFetch(url, { method: id ? "PATCH" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) {
        if (r.ok) return r.json().catch(function () { return {}; });
        return r.json().catch(function () { return {}; }).then(function (j) {
          var det = j && j.detail;
          var msg = typeof det === "string" ? det : (det && (det.message || det.error)) || "Could not save the race.";
          throw new Error(msg);
        });
      })
      .then(function (saved) {
        return (global.SeasonReadiness ? global.SeasonReadiness.afterSave(d) : Promise.resolve()).then(function () { return saved; });
      })
      .then(function (saved) {
        return csrfFetch(OVERVIEW_API).then(function (r) { return r.json(); }).then(function (ov) { return { ov: ov, saved: saved }; });
      })
      .then(function (res) {
        state.saving = false;
        applyOverview(res.ov);
        renderSeason();
        recoveryToast(res.saved);
      })
      .catch(function (err) {
        state.saving = false;
        d.error = (err && err.message) || "Could not save the race.";
        var h = document.getElementById("v3-drawer-host");
        if (h) { h.hidden = false; paintRaceModal(h, null); }
        renderSeason();
      });
  }

  function bootTabs() {
    var seasonShell = document.getElementById("v3-season-root");
    var statusShell = document.getElementById("v2-perf-shell");
    if (!seasonShell) return; // #2318: loaded on the Week board only for the Plan settings drawer
    var t = tab();
    document.querySelectorAll("[data-v3-tab]").forEach(function (a) {
      a.classList.toggle("on", a.getAttribute("data-v3-tab") === t);
    });
    if (seasonShell) seasonShell.hidden = t !== "season";
    if (statusShell) statusShell.hidden = t === "season";
    var racesRow = document.getElementById("v2-perf-races-row");
    if (racesRow) racesRow.hidden = true;
    var coach = document.getElementById("v2-perf-coach");
    if (coach) coach.hidden = t === "status";
    if (t === "season") {
      skeleton();
      load();
    }
  }

  function load() {
    var failTimer = setTimeout(function () {
      var root = document.getElementById("v3-season-root");
      if (root && root.querySelector(".v3-skel")) {
        root.innerHTML = '<p class="rv-subtitle">Could not load season. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-retry">Retry</button></p>';
        var b = document.getElementById("v3-retry");
        if (b) b.onclick = load;
      }
    }, 8000);
    csrfFetch(OVERVIEW_API).then(function (r) {
      if (!r.ok) throw new Error("overview");
      return r.json();
    }).then(function (body) {
      clearTimeout(failTimer);
      applyOverview(body);
      var rid = new URLSearchParams(location.search).get("race");
      if (rid) state.selectedRaceId = rid;
      renderSeason();
      if (new URLSearchParams(location.search).get("settings") === "1") openSettings();
    }).catch(function () {
      var root = document.getElementById("v3-season-root");
      if (root) root.innerHTML = '<p class="rv-subtitle">Could not load season. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-retry">Retry</button></p>';
      var b = document.getElementById("v3-retry");
      if (b) b.onclick = load;
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootTabs);
  else bootTabs();
  global.V3Season = {
    load: load, openRaceModal: openRaceModal, openSettings: openSettings,
    parseClock: parseClock, clock: clock, fmtDay: fmtDay,
    _test: { state: state, saveRace: saveRace, openRaceModal: openRaceModal, racePreviewRows: racePreviewRows, racePreviewHtml: racePreviewHtml }
  };
})(typeof window !== "undefined" ? window : this);
;/* --- /js/refine-drawer.js --- */
/* AI refinement proposal UI (#2287 U-3): notice states + compare drawer. Renders what
   GET /api/week-draft/proposal returns; no numbers are computed here. Web only. */
(function () {
  'use strict';
  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };
  function cf(url, opts) {
    var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return f(url, opts);
  }
  function post(url, body) {
    return cf(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  }
  function fetchState(ws) {
    return cf('/api/week-draft/proposal?week=' + encodeURIComponent(ws), { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  function plural(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }

  function noticeHtml(s) {
    if (!s || !s.state || s.state === 'none') return '';
    var n = (s.changes || []).length, t;
    if (s.state === 'refining') t = '<span class="rf-spin" aria-hidden="true"></span>Refining with AI… <span class="rf-sub">Your Python draft is ready to use.</span>';
    else if (s.state === 'ready') t = '✨ AI refinement ready · ' + plural(n, 'change') + ' <button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-rf="review">Review</button><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf="dismiss">Dismiss</button>';
    else if (s.state === 'outdated') t = 'Outdated · You edited this week after the refinement started <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf="again">Refine again</button>';
    else t = '<span class="rf-sub">AI refinement did not finish. Your Python draft is unchanged.</span> <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf="again">Retry</button>';
    return '<div class="rf-notice rf-notice--' + esc(s.state) + '" data-rf-state="' + esc(s.state) + '" role="status">' + t + '</div>';
  }

  function startRefine(ws) { return post('/api/week-draft/refine', { week: ws }); }

  function bindNotice(host, s, ws, onChange) {
    host.addEventListener('click', function (e) {
      var b = e.target.closest('[data-rf]');
      if (!b || !host.contains(b)) return;
      var a = b.getAttribute('data-rf');
      if (a === 'review') openDrawer(s, ws, onChange);
      else if (a === 'dismiss') post('/api/week-draft/proposal/' + s.proposal_id + '/keep', {}).then(onChange);
      else if (a === 'again') startRefine(ws).then(onChange);
    });
  }

  function side(cls, label, text) {
    return '<div class="rf-side ' + cls + '"><div class="rf-h">' + label + '</div>' + esc(text) + '</div>';
  }
  function changeHtml(c) {
    return '<div class="rf-chg" data-rf-change="' + esc(c.id) + '" data-ids="' + esc((c.member_ids || [c.id]).join(',')) + '">' +
      '<div class="rf-chg-t"><b>' + esc(c.title) + '</b> <span class="rf-sub">' + esc(c.kind_line) + (c.member_ids && c.member_ids.length > 1 ? ' · linked' : '') + '</span></div>' +
      '<div class="rf-cmp">' + side('rf-py', 'PYTHON', c.python) + '<span class="rf-arrow">→</span>' + side('rf-ai', 'AI', c.ai) + '</div>' +
      (c.reason ? '<div class="rf-why">✨ ' + esc(c.reason) + '</div>' : '') +
      (c.result ? '<div class="rf-res">' + esc(c.result) + '</div>' : '') +
      '<div class="rf-row"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf-keep>Keep Python</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-rf-accept>Accept</button></div></div>';
  }

  function openDrawer(s, ws, onChange) {
    close();
    var ch = s.changes || [];
    var el = document.createElement('aside');
    el.id = 'rf-drawer'; el.className = 'rf-drawer'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', 'AI refinement review');
    el.innerHTML = '<div class="rf-dh"><b>AI refinement review</b><button type="button" class="rv-btn rv-btn--icon" data-rf-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<div class="rf-body">' + ch.map(changeHtml).join('') +
      (s.dropped ? '<div class="rf-drop">' + plural(s.dropped, 'suggestion') + ' dropped: not valid for this week.</div>' : '') + '</div>' +
      '<div class="rf-df"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-rf-keep-all>Keep Python for all</button>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-rf-accept-all>Accept all (' + ch.length + ')</button></div>';
    document.body.appendChild(el);
    var pid = s.proposal_id;
    function done(promise, card) {
      if (card) card.classList.add('rf-pending');
      return promise.then(function (r) {
        if (r.status === 409) { toast('The week changed. Refine again.'); close(); return onChange(); }
        if (!r.ok) { toast('Could not save. Try again.'); if (card) card.classList.remove('rf-pending'); return; }
        return r.json().then(function () { return refresh(); });
      });
    }
    function refresh() {
      return fetchState(ws).then(function (n) {
        if (n && n.state === 'ready' && n.changes.length) { s = n; openDrawerInPlace(); } else close();
        if (onChange) onChange();
      });
    }
    function openDrawerInPlace() { openDrawer(s, ws, onChange); }
    el.addEventListener('click', function (e) {
      var t = e.target, card = t.closest('[data-rf-change]');
      if (t.closest('[data-rf-close]')) return close();
      if (t.closest('[data-rf-accept-all]')) return done(post('/api/week-draft/proposal/' + pid + '/accept', {}), null);
      if (t.closest('[data-rf-keep-all]')) return done(post('/api/week-draft/proposal/' + pid + '/keep', {}), null);
      if (card && t.closest('[data-rf-accept]')) return done(post('/api/week-draft/proposal/' + pid + '/accept', { item_ids: card.getAttribute('data-ids').split(',') }), card);
      if (card && t.closest('[data-rf-keep]')) return done(post('/api/week-draft/proposal/' + pid + '/keep', { item_ids: card.getAttribute('data-ids').split(',') }), card);
    });
    document.addEventListener('keydown', onKey);
    var first = el.querySelector('button'); if (first) first.focus();
  }
  function onKey(e) { if (e.key === 'Escape') close(); }
  function close() {
    var d = document.getElementById('rf-drawer');
    if (d) d.remove();
    document.removeEventListener('keydown', onKey);
  }
  function toast(m) { if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast(m); }

  /* AI-changed cards keep a small chip with the reason (set by the board from the applied items). */
  function chip(reason) { return reason ? '<span class="rf-chip" title="' + esc(reason) + '">✨</span>' : ''; }

  window.RefineAI = { fetchState: fetchState, noticeHtml: noticeHtml, bindNotice: bindNotice, openDrawer: openDrawer,
    startRefine: startRefine, chip: chip, close: close,
    setChecked: function (v) { return cf('/api/plan-settings', { method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ai_refine_checked: !!v }) }); } };
})();
;/* --- /js/v3-guided-draft.js --- */
/* #2335 Draft the week menu + Guided draft dialog (boards 22c, 22d). Web Week board only.
   Every number on screen comes from /api/week-draft/defaults and /api/week-draft/preview; nothing is computed here.
   Only the answers the athlete changed are sent as options, so Next, Next, Create draft equals the quick draft. */
(function () {
  'use strict';
  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };
  var DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  var CYCLE = ['run', 'long', 'rest', 'none'];
  var DAY_LABEL = { run: 'Run', long: 'Long run', rest: 'Rest', none: 'Can’t train' };
  var LADDER_LABEL = { threshold: 'Threshold', intervals: 'Intervals', race_pace: 'Race pace' };
  var VARIANTS = [['easy', 'Easy'], ['faster_finish', 'Faster finish'], ['race_pace', 'With race pace']];
  var STEPS = ['Days', 'Sessions', 'Review'];

  function jfetch(url, body) {
    var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    var o = body === undefined ? {} : { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return f(url, o).then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { ok: r.ok, status: r.status, body: j }; }); });
  }
  function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

  /* ---------- the Draft the week ▾ menu ---------- */
  function menuHtml(rfs) {
    var enabled = !!(rfs && rfs.enabled);
    var reason = enabled ? '' : 'AI refinement is off. Turn it on in Plan settings.';
    return '<div class="gd-menu" id="gd-menu" role="menu" aria-label="Draft the week" hidden>' +
      '<button type="button" class="gd-mi" role="menuitem" id="gd-quick"><span class="gd-ico" aria-hidden="true">⚡</span><span><b>Quick draft</b><span class="gd-sm">Uses your plan settings. One tap.</span></span></button>' +
      '<button type="button" class="gd-mi" role="menuitem" id="gd-guided"><span class="gd-ico" aria-hidden="true">☑</span><span><b>Guided draft</b><span class="gd-sm">Three short steps: days, sessions, review.</span></span></button>' +
      '<div class="gd-sep"></div>' +
      '<label class="gd-mi gd-mi--chk' + (enabled ? '' : ' is-off') + '"><input type="checkbox" id="v3-refine-check" role="menuitemcheckbox"' + (enabled && rfs.checked ? ' checked' : '') + (enabled ? '' : ' disabled') + '>' +
      '<span><span class="gd-lbl">Then refine with AI</span>' + (reason ? '<span class="gd-sm" id="gd-refine-why">' + esc(reason) + '</span>' : '') + '</span></label>' +
      '</div>';
  }

  function bindMenu(root, api) {
    var btn = root.querySelector('#v3-draft-week'), menu = root.querySelector('#gd-menu');
    if (!btn || !menu) return;
    function items() { return Array.prototype.slice.call(menu.querySelectorAll('button,input:not(:disabled)')); }
    function close(refocus) {
      menu.hidden = true; btn.setAttribute('aria-expanded', 'false');
      document.removeEventListener('click', onDoc, true);
      if (refocus) btn.focus();
    }
    function onDoc(ev) { if (!menu.contains(ev.target) && !btn.contains(ev.target)) close(false); }
    btn.onclick = function () {
      if (!menu.hidden) { close(true); return; }
      menu.hidden = false; btn.setAttribute('aria-expanded', 'true');
      document.addEventListener('click', onDoc, true);
      var f = items()[0]; if (f) f.focus();
    };
    menu.addEventListener('keydown', function (ev) {
      var its = items(), i = its.indexOf(document.activeElement);
      if (ev.key === 'Escape') { ev.preventDefault(); close(true); }
      else if (ev.key === 'ArrowDown') { ev.preventDefault(); its[(i + 1) % its.length].focus(); }
      else if (ev.key === 'ArrowUp') { ev.preventDefault(); its[(i - 1 + its.length) % its.length].focus(); }
      else if (ev.key === 'Tab') close(false);
    });
    menu.querySelector('#gd-quick').onclick = function () { close(false); api.quick(); };
    menu.querySelector('#gd-guided').onclick = function () { close(false); api.guided(); };
  }

  /* ---------- the dialog ---------- */
  function open(opts) {
    var week = opts.week, S = { step: 0, d: null, a: null, prev: null, err: null, busy: false, confirm: false, refine: !!opts.refineChecked };
    var seq = 0, timer = null, opener = document.activeElement;
    var host = document.createElement('div');
    host.className = 'gd-back'; host.id = 'gd-dialog-host';
    host.innerHTML = '<div class="gd-dlg" role="dialog" aria-modal="true" aria-labelledby="gd-title" tabindex="-1"></div>';
    document.body.appendChild(host);
    var dlg = host.firstChild;

    function answers() { var a = S.a; return { days: a.days.slice(), run_count: a.run_count, strength_sessions: a.strength_sessions, hours: a.hours, quality: a.quality.slice(), long_minutes: a.long_minutes, long_variant: a.long_variant, strides: a.strides, plyo: a.plyo }; }
    function changed() {
      var d = S.d, a = S.a, o = {};
      if (!same(a.days, d.days)) o.days = a.days;
      if (a.run_count !== d.run_count && a.run_count >= 3) o.run_count = a.run_count; /* below 3 (blocked days) the marked days decide */
      if (a.strength_sessions !== d.strength_sessions) o.strength_sessions = a.strength_sessions;
      if (d.hours != null && a.hours !== d.hours) o.hours = a.hours;
      if (!same(a.quality, d.quality)) o.quality = a.quality;
      if (a.long_minutes !== d.long.suggested && a.long_minutes != null) o.long_minutes = a.long_minutes;
      if (a.long_variant !== d.long.variant) o.long_variant = a.long_variant;
      if (a.strides !== d.strides) o.strides = a.strides;
      if (a.plyo !== d.plyo) o.plyo = a.plyo;
      return o;
    }
    function dirty() { return Object.keys(changed()).length > 0; }

    function fetchPreview() {
      var my = ++seq;
      var o = changed();
      jfetch('/api/week-draft/preview', { week: week, keep_user: true, options: Object.keys(o).length ? o : null }).then(function (r) {
        if (my !== seq) return; /* an older reply never overwrites a newer one */
        if (r.ok) { S.prev = r.body; S.err = null; }
        else { var det = r.body && r.body.detail; S.err = (det && det.reason) || (typeof det === 'string' ? det : 'Could not build the preview.'); }
        paintBody();
      }).catch(function () { if (my === seq) { S.err = 'Could not build the preview.'; paintBody(); } });
    }
    function schedulePreview() { clearTimeout(timer); timer = setTimeout(fetchPreview, 250); }
    function touch() { paintBody(); schedulePreview(); }

    /* days <-> count */
    function runDays() { return S.a.days.filter(function (v) { return v === 'run' || v === 'long'; }).length; }
    function blockedDay(i) { var b = S.d && S.d.blocked_days; return (b && b[i]) || null; }
    function keptDay(i) { return !!(S.prev && (S.prev.kept_sessions || []).some(function (k) { return k.planned_date === dayIso(i); })); }
    function lockedDay(i) { var l = S.d && S.d.locked_days; return (l && l[i]) || null; }
    function dayIso(i) { var p = week.split('-'); var d = new Date(Date.UTC(+p[0], +p[1] - 1, +p[2] + i)); return d.toISOString().slice(0, 10); }
    function setCount(n) {
      var a = S.a; a.run_count = n;
      var guard = 14;
      while (runDays() < n && guard--) { var i = firstIdx(function (v, k) { return v === 'rest' && !keptDay(k) && !blockedDay(k) && !lockedDay(k); }); if (i < 0) break; a.days[i] = 'run'; }
      while (runDays() > n && guard--) { var j = lastIdx(function (v, k) { return v === 'run' && !keptDay(k) && !lockedDay(k); }); if (j < 0) break; a.days[j] = 'rest'; }
      a.run_count = Math.min(6, runDays());
    }
    function firstIdx(fn) { for (var i = 0; i < 7; i++) if (fn(S.a.days[i], i)) return i; return -1; }
    function lastIdx(fn) { for (var i = 6; i >= 0; i--) if (fn(S.a.days[i], i)) return i; return -1; }
    function cycleDay(i) {
      if (keptDay(i) || blockedDay(i) || lockedDay(i)) return;
      var a = S.a, cur = a.days[i], nxt = CYCLE[(CYCLE.indexOf(cur) + 1) % CYCLE.length];
      if (nxt === 'long') { for (var k = 0; k < 7; k++) if (a.days[k] === 'long' && k !== i) a.days[k] = 'run'; }
      a.days[i] = nxt;
      a.run_count = Math.min(6, runDays());
    }

    /* ---------- painting ---------- */
    function stepper() {
      return '<ol class="gd-steps" aria-label="Steps">' + STEPS.map(function (n, i) {
        var cls = i < S.step ? 'is-done' : (i === S.step ? 'is-cur' : '');
        return '<li class="gd-st ' + cls + '"' + (i === S.step ? ' aria-current="step"' : '') + '><i>' + (i < S.step ? '✓' : (i + 1)) + '</i>' + n + '</li>';
      }).join('') + '</ol>';
    }
    function seg(name, vals, cur, label) {
      return '<div class="gd-seg" role="radiogroup" aria-label="' + esc(label) + '">' + vals.map(function (v) {
        return '<button type="button" role="radio" aria-checked="' + (v[0] === cur ? 'true' : 'false') + '" class="' + (v[0] === cur ? 'is-on' : '') + '" data-seg="' + name + '" data-v="' + esc(String(v[0])) + '">' + esc(v[1]) + '</button>';
      }).join('') + '</div>';
    }
    function check(id, on, label, dis, why) {
      return '<label class="gd-chk' + (dis ? ' is-off' : '') + '"><input type="checkbox" id="' + id + '"' + (on ? ' checked' : '') + (dis ? ' disabled' : '') + '><span class="gd-cb" aria-hidden="true">✓</span><span>' + esc(label) + (why ? '<span class="gd-sm"> ' + esc(why) + '</span>' : '') + '</span></label>';
    }
    function dayRowsHtml() {
      var P = S.prev; if (!P) return '<div class="gd-sm">Building the preview…</div>';
      var by = {};
      (P.sessions || []).forEach(function (s) { var k = String(s.planned_date).slice(0, 10); (by[k] = by[k] || []).push(s); });
      (P.kept_sessions || []).forEach(function (s) { var k = s.planned_date; (by[k] = by[k] || []).push({ name: s.name, session_type: s.session_type, kept: true, structure: { duration_minutes: s.minutes } }); });
      return DAY_NAMES.map(function (n, i) {
        var list = (by[dayIso(i)] || []).filter(function (s) { return s.session_type !== 'rest'; }), lk = lockedDay(i);
        if (lk) list = (lk.names || []).map(function (nm) { return { name: nm, structure: {} }; });
        var txt = lk && !list.length ? 'Nothing done' : list.length ? list.map(function (s) { return esc(s.name) + (s.kept ? ' <span class="gd-tag">kept</span>' : lk ? ' <span class="gd-tag">done</span>' : ''); }).join(' + ') : (S.a.days[i] === 'none' ? 'Can’t train' : 'Rest');
        var mins = list.map(function (s) { return (s.structure || {}).duration_minutes; }).filter(Boolean).join(' + ');
        return '<div class="gd-pr"><b>' + n + '</b><span>' + txt + '</span><span class="gd-m">' + (mins && S.step > 0 ? esc(mins) + ' min' : '') + '</span></div>';
      }).join('');
    }
    function totalsHtml() {
      var P = S.prev; if (!P || !P.totals || S.step === 0) return '';
      var t = P.totals;
      return '<div class="gd-tot"><b>' + t.run_count + ' runs</b><span class="gd-mono">~' + t.run_km + ' km · ' + esc(t.duration_label) + '</span></div>';
    }
    function step1() {
      var a = S.a, d = S.d;
      return '<div class="gd-q"><div><div class="gd-ql">How many days do you want to run?</div>' + seg('count', [3, 4, 5, 6].map(function (n) { return [n, String(n)]; }), a.run_count, 'Runs per week') + '</div>' +
        '<div><div class="gd-ql">Which days? <span class="gd-sm">Tap a day to change it</span></div><div class="gd-d7">' + a.days.map(function (v, i) {
          var lk = lockedDay(i), kept = keptDay(i), blk = !lk && blockedDay(i), lock = kept || !!blk || !!lk, txt = lk ? (lk.names.length ? esc(lk.names[0]) : 'Rest') : blk ? esc(blk) : DAY_LABEL[v];
          return '<button type="button" class="gd-dy gd-dy--' + v + (kept ? ' is-kept' : '') + (blk ? ' is-blocked' : '') + '" data-day="' + i + '"' + (lock ? ' disabled aria-disabled="true"' : '') + ' aria-label="' + DAY_NAMES[i] + ': ' + (blk ? esc(blk) + ', blocked' : DAY_LABEL[v]) + (kept ? ', kept session' : '') + (lk ? ', locked, ' + (lk.state === 'done' ? 'done' : 'past') : '') + '"><small>' + DAY_NAMES[i] + '</small>' + txt + (lk ? '<em>🔒 ' + (lk.state === 'done' ? 'Done' : 'Past') + '</em>' : kept ? '<em>kept</em>' : '') + '</button>';
        }).join('') + '</div><div class="gd-sm">Run → Long run → Rest → Can’t train</div></div>' +
        '<div class="gd-two"><div><div class="gd-ql">Strength sessions</div>' + seg('strength', [0, 1, 2].map(function (n) { return [n, String(n)]; }), a.strength_sessions, 'Strength sessions') + '</div>' +
        '<div><div class="gd-ql">Hours this week</div>' + (d.hours != null ? '<div class="gd-stp"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-hrs="-0.5" aria-label="Fewer hours">−</button><b aria-live="polite">' + esc(String(a.hours)) + ' h</b><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-hrs="0.5" aria-label="More hours">+</button></div>' : '<div class="gd-sm">Set your weekly hours in Plan settings.</div>') + '</div></div></div>';
    }
    function step2() {
      var a = S.a, d = S.d, max = d.max_quality, full = a.quality.length >= max;
      var rows = [];
      var order = d.ladders.slice().sort(function (x, y) { var a = a_(x), b = a_(y); return a - b; });
      function a_(l) { var i = S.a.quality.indexOf(l.slot); return i < 0 ? 99 : i; }
      order.forEach(function (l) {
        var cur = l.steps.filter(function (s) { return s.id === l.current; })[0] || l.steps[0];
        if (!cur) return;
        var pos = a.quality.indexOf(l.slot), on = pos >= 0, blocked = !on && full;
        rows.push('<label class="gd-op' + (on ? ' is-on' : '') + (blocked ? ' is-off' : '') + '"><input type="checkbox" data-q="' + l.slot + '"' + (on ? ' checked' : '') + (blocked ? ' disabled' : '') + '><span class="gd-cb" aria-hidden="true">✓</span>' +
          '<span class="gd-grow"><b>' + esc(LADDER_LABEL[l.slot] + ' ' + cur.id + ' · ' + cur.title) + '</b><span class="gd-m">' + esc(cur.at || '') + '</span></span>' +
          '<span class="gd-prio">' + (on ? (pos === 0 ? '<span class="gd-pill">1st priority</span>' : '<span class="gd-sm">2nd</span>') : (blocked ? '<span class="gd-sm">Untick one to add this</span>' : '')) + '</span></label>');
      });
      var L = d.long, mins = [L.shorter, L.suggested, L.longest].filter(function (v, i, arr) { return v != null && arr.indexOf(v) === i; });
      return '<div class="gd-q"><div><div class="gd-ql">Which quality sessions? <span class="gd-sm">Up to ' + max + ' this week</span></div><div class="gd-ops">' + (rows.join('') || '<div class="gd-sm">No quality session fits this week.</div>') + '</div></div>' +
        '<div class="gd-two gd-two--w"><div><div class="gd-ql">Long run</div>' + seg('long', mins.map(function (m) { return [m, m + ' min']; }), a.long_minutes, 'Long run length') +
        '<div class="gd-chips" role="radiogroup" aria-label="Long run type">' + VARIANTS.map(function (v) { return '<button type="button" role="radio" aria-checked="' + (a.long_variant === v[0] ? 'true' : 'false') + '" class="gd-chip' + (a.long_variant === v[0] ? ' is-on' : '') + '" data-var="' + v[0] + '">' + v[1] + '</button>'; }).join('') + '</div></div>' +
        '<div><div class="gd-ql">Extras</div><div class="gd-col">' + check('gd-strides', a.strides, 'Strides') + check('gd-plyo', a.plyo, 'Plyo') + '</div></div></div></div>';
    }
    function step3() {
      var P = S.prev; if (!P) return '<div class="gd-sm gd-pad">Building the preview…</div>';
      var by = {};
      (P.sessions || []).forEach(function (s) { var k = String(s.planned_date).slice(0, 10); (by[k] = by[k] || []).push(s); });
      (P.kept_sessions || []).forEach(function (s) { var k = s.planned_date; (by[k] = by[k] || []).push({ name: s.name, session_type: s.session_type, kept: true, structure: { duration_minutes: s.minutes } }); });
      var cards = DAY_NAMES.map(function (n, i) {
        var iso = dayIso(i), list = (by[iso] || []).filter(function (s) { return s.session_type !== 'rest'; }), lk = lockedDay(i);
        if (lk) list = (lk.names || []).map(function (nm, ix) { return { name: nm, session_type: (lk.types || [])[ix] || 'run', kept: true, structure: {} }; });
        return '<div class="gd-day"><b>' + n.toUpperCase() + ' ' + (+iso.slice(8)) + '</b>' + (list.length ? list.map(function (s) {
          var st = s.structure || {}, sub = st.run_subtype, cls = s.session_type === 'strength' ? 'str' : (s.session_type === 'plyo' ? 'ply' : (sub === 'longrun' ? 'long' : (sub && sub !== 'easy' ? 'thr' : 'easy')));
          return '<div class="gd-card' + (s.kept ? ' is-kept' : '') + '"><span class="gd-pillt gd-pillt--' + cls + '">' + esc(s.session_type === 'strength' ? 'Strength' : s.session_type === 'plyo' ? 'Plyo' : 'Run') + '</span>' + (s.kept ? ' <span class="gd-tag">kept</span>' : '') +
            '<div class="gd-cn">' + esc(s.name) + '</div><span class="gd-mono gd-sm">' + (st.duration_minutes ? esc(String(st.duration_minutes)) + ' min' : '') + '</span></div>';
        }).join('') : '<div class="gd-free">Rest</div>') + '</div>';
      }).join('');
      var t = P.totals || {};
      return '<div class="gd-rev"><div class="gd-days">' + cards + '</div><div class="gd-sum"><span><b>' + t.run_km + ' km</b> <span class="gd-sm">run</span></span><span><b>' + esc(t.duration_label) + '</b> <span class="gd-sm">' + (t.hours_cap ? 'of ' + t.hours_cap + ' h' : 'planned') + '</span></span><span><b>' + t.strength_count + '</b> <span class="gd-sm">strength</span></span>' +
        (P.checks || []).map(function (c) { return '<span class="gd-ck ' + (c.ok ? 'is-ok' : 'is-warn') + '">' + (c.ok ? '✓ ' : '! ') + esc(c.text) + '</span>'; }).join('') + '</div>' +
        ((P.draft_notes || []).length ? '<ul class="gd-notes">' + P.draft_notes.map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') + '</ul>' : '') + '</div>';
    }
    function footHtml() {
      if (S.confirm) return '<div class="gd-ft" role="alertdialog" aria-label="Discard your answers"><span class="gd-grow gd-strong">Close without creating a draft? Your answers will be lost.</span><button type="button" class="rv-btn rv-btn--secondary" id="gd-keep">Keep editing</button><button type="button" class="rv-btn rv-btn--danger" id="gd-discard">Close</button></div>';
      var last = S.step === 2;
      return '<div class="gd-ft">' + (last ? check('gd-refine', S.refine, 'Refine with AI after', !opts.refineEnabled, opts.refineEnabled ? '' : '(AI refinement is off)') : '') + '<span class="gd-grow"></span>' +
        (S.err ? '<span class="gd-err" role="alert">' + esc(S.err) + '</span>' : '') +
        '<button type="button" class="rv-btn rv-btn--secondary" id="gd-back">' + (S.step === 0 ? 'Cancel' : 'Back') + '</button>' +
        (last ? '<button type="button" class="rv-btn rv-btn--primary" id="gd-create"' + (S.busy || S.err || !S.prev ? ' disabled' : '') + '>' + (S.busy ? 'Creating…' : 'Create draft') + '</button>'
          : '<button type="button" class="rv-btn rv-btn--primary" id="gd-next">Next</button>') + '</div>';
    }
    function paintShell() {
      dlg.innerHTML = '<div class="gd-hd"><h3 id="gd-title">Guided draft · ' + esc(opts.weekLabel || week) + '</h3>' + stepper() + '<button type="button" class="rv-btn rv-btn--icon" id="gd-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div id="gd-body"></div><div id="gd-foot"></div>';
      paintBody();
    }
    function paintBody() {
      var b = dlg.querySelector('#gd-body'), f = dlg.querySelector('#gd-foot');
      if (!b || !S.a) return;
      var active = document.activeElement, key = active && active.getAttribute && (active.getAttribute('data-day') ? 'day:' + active.getAttribute('data-day') : (active.id || '')), sel = active && active.getAttribute && (active.getAttribute('data-seg') ? 'seg:' + active.getAttribute('data-seg') + ':' + active.getAttribute('data-v') : (active.getAttribute('data-var') ? 'var:' + active.getAttribute('data-var') : (active.getAttribute('data-q') ? 'q:' + active.getAttribute('data-q') : (active.getAttribute('data-hrs') ? 'hrs:' + active.getAttribute('data-hrs') : ''))));
      b.className = 'gd-wb' + (S.step === 2 ? ' gd-wb--wide' : '');
      b.innerHTML = S.step === 2 ? step3() : ((S.step === 0 ? step1() : step2()) + '<div class="gd-pv"><div class="gd-lab">Your week so far</div>' + dayRowsHtml() + totalsHtml() + (S.err ? '<div class="gd-err" role="alert">' + esc(S.err) + '</div>' : '') + '</div>');
      f.innerHTML = footHtml();
      var st = dlg.querySelector('.gd-steps'); if (st) st.outerHTML = stepper();
      bind();
      var again = sel ? dlg.querySelector(sel.indexOf('seg:') === 0 ? '[data-seg="' + sel.split(':')[1] + '"][data-v="' + sel.split(':')[2] + '"]' : sel.indexOf('var:') === 0 ? '[data-var="' + sel.slice(4) + '"]' : sel.indexOf('q:') === 0 ? '[data-q="' + sel.slice(2) + '"]' : sel.indexOf('hrs:') === 0 ? '[data-hrs="' + sel.slice(4) + '"]' : '') : (key ? (key.indexOf('day:') === 0 ? dlg.querySelector('[data-day="' + key.slice(4) + '"]') : (key ? dlg.querySelector('#' + key) : null)) : null);
      if (again && !again.disabled) again.focus();
      else if (!dlg.contains(document.activeElement)) { var first = focusables()[0]; (first || dlg).focus(); }
    }
    function bind() {
      var $ = function (s) { return dlg.querySelector(s); };
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-seg]'), function (el) {
        el.onclick = function () {
          var k = el.getAttribute('data-seg'), v = +el.getAttribute('data-v');
          if (k === 'count') setCount(v); else if (k === 'strength') S.a.strength_sessions = v; else if (k === 'long') S.a.long_minutes = v;
          touch();
        };
      });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-day]'), function (el) { el.onclick = function () { cycleDay(+el.getAttribute('data-day')); touch(); }; });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-hrs]'), function (el) { el.onclick = function () { S.a.hours = Math.max(0.5, Math.min(30, Math.round((S.a.hours + +el.getAttribute('data-hrs')) * 2) / 2)); touch(); }; });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-var]'), function (el) { el.onclick = function () { S.a.long_variant = el.getAttribute('data-var'); touch(); }; });
      Array.prototype.forEach.call(dlg.querySelectorAll('[data-q]'), function (el) {
        el.onchange = function () {
          var slot = el.getAttribute('data-q'), q = S.a.quality;
          if (el.checked) { if (q.length < S.d.max_quality) q.push(slot); } else S.a.quality = q.filter(function (x) { return x !== slot; });
          touch();
        };
      });
      var st = $('#gd-strides'); if (st) st.onchange = function () { S.a.strides = st.checked; touch(); };
      var pl = $('#gd-plyo'); if (pl) pl.onchange = function () { S.a.plyo = pl.checked; touch(); };
      var rf = $('#gd-refine'); if (rf) rf.onchange = function () { S.refine = rf.checked; };
      var nx = $('#gd-next'); if (nx) nx.onclick = function () { S.step++; paintBody(); };
      var bk = $('#gd-back'); if (bk) bk.onclick = function () { if (S.step === 0) requestClose(); else { S.step--; paintBody(); } };
      var cx = $('#gd-close'); if (cx) cx.onclick = requestClose;
      var kp = $('#gd-keep'); if (kp) kp.onclick = function () { S.confirm = false; paintBody(); };
      var ds = $('#gd-discard'); if (ds) ds.onclick = close;
      var cr = $('#gd-create'); if (cr) cr.onclick = create;
    }
    function create() {
      if (S.busy) return;
      S.busy = true; paintBody();
      var o = changed();
      jfetch('/api/week-draft', { week: week, keep_user: true, options: Object.keys(o).length ? o : null }).then(function (r) {
        S.busy = false;
        if (!r.ok) { var det = r.body && r.body.detail; S.err = (det && det.reason) || (typeof det === 'string' ? det : 'Could not create the draft.'); paintBody(); return; }
        var refine = S.refine && opts.refineEnabled;
        close();
        if (opts.onCreated) opts.onCreated({ refine: refine });
      }).catch(function () { S.busy = false; S.err = 'Could not create the draft.'; paintBody(); });
    }
    function requestClose() { if (dirty() && !S.confirm) { S.confirm = true; paintBody(); var k = dlg.querySelector('#gd-keep'); if (k) k.focus(); } else close(); }
    function close() {
      clearTimeout(timer); seq++;
      document.removeEventListener('keydown', onKey, true);
      if (host.parentNode) host.parentNode.removeChild(host);
      var back = document.getElementById('v3-draft-week') || opener; /* the header may have repainted */
      if (back && back.focus) back.focus();
    }
    function focusables() { return Array.prototype.slice.call(dlg.querySelectorAll('button:not(:disabled),input:not(:disabled),[tabindex="0"]')); }
    function onKey(ev) {
      if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); if (S.confirm) { S.confirm = false; paintBody(); } else requestClose(); return; }
      if (ev.key === 'Tab') { /* focus stays in the dialog */
        var f = focusables(); if (!f.length) { ev.preventDefault(); return; }
        var first = f[0], last = f[f.length - 1];
        if (!dlg.contains(document.activeElement)) { ev.preventDefault(); first.focus(); }
        else if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
        else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
      }
    }
    document.addEventListener('keydown', onKey, true);
    host.addEventListener('mousedown', function (ev) { if (ev.target === host) requestClose(); });
    dlg.innerHTML = '<div class="gd-hd"><h3 id="gd-title">Guided draft</h3></div><div class="gd-pad gd-sm">Loading your defaults…</div>';
    dlg.focus();
    jfetch('/api/week-draft/defaults?week=' + encodeURIComponent(week)).then(function (r) {
      if (!r.ok) { dlg.innerHTML = '<div class="gd-hd"><h3 id="gd-title">Guided draft</h3><button type="button" class="rv-btn rv-btn--icon" id="gd-close" aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div class="gd-pad gd-err" role="alert">Could not load your defaults. Try Quick draft.</div>'; dlg.querySelector('#gd-close').onclick = close; dlg.querySelector('#gd-close').focus(); return; }
      S.d = r.body; S.a = { days: r.body.days.slice(), run_count: r.body.run_count, strength_sessions: r.body.strength_sessions, hours: r.body.hours, quality: r.body.quality.slice(), long_minutes: r.body.long.suggested, long_variant: r.body.long.variant || 'easy', strides: !!r.body.strides, plyo: !!r.body.plyo };
      paintShell(); fetchPreview();
    }).catch(function () { dlg.querySelector('.gd-pad').textContent = 'Could not load your defaults. Try Quick draft.'; });
    return { close: close };
  }

  window.V3GuidedDraft = { menuHtml: menuHtml, bindMenu: bindMenu, open: open };
})();
;/* --- /js/v2-plan-week-board.js --- */
(function () {
  'use strict';

  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };

  var rfState = null; /* #2287 proposal state for the viewed week */

  function csrfFetch(url, opts) {
    var fetchFn = window.AppCommon && window.AppCommon.fetchWithCsrf
      ? window.AppCommon.fetchWithCsrf
      : function (u, o) { return fetch(u, Object.assign({ credentials: 'same-origin' }, o || {})); };
    return fetchFn(url, opts);
  }

  function toast(msg) {
    if (window.RevampUI && window.RevampUI.showToast) {
      window.RevampUI.showToast(msg);
    }
  }

  var COACH_WEEK_EXAMPLE = [
    "Mon rest",
    "Tue easy 60min",
    "Wed interval 40min",
    "Thu tempo 50min",
    "Fri easy 45min",
    "Sat long 130min",
    "Sun rest",
  ].join("\n");

  var COACH_WEEK_PROMPT = [
    "# Coach week import — prompt + template",
    "",
    "Paste this into Claude (or any assistant) with your coach's week",
    "(notes, screenshot description, or a photo). Ask it to return only",
    "the import lines — nothing else. Then paste those lines into",
    "perf-coach → Training → Import coach week → Preview.",
    "",
    "---",
    "",
    "Convert the following training week into perf-coach import lines.",
    "",
    "Rules:",
    "- One session per line. No headings, bullets, markdown, or commentary.",
    "- Format: {Day} {type} {load}",
    "- Day: Mon Tue Wed Thu Fri Sat Sun (full names are also fine).",
    "- Type must be exactly one of: easy, long, tempo, interval, hills, race, rest.",
    "- Load is duration (60min or 1.5h), distance (18km), or repeats (2km x 7).",
    "- Prefer minutes when you know them. Distance-only lines work if a recent easy pace is on file.",
    "- Rest days are just: Sun rest",
    "- Two sessions on the same day → two lines with the same day.",
    "- Skip strength, gym, mobility, and notes that are not a run.",
    "- Do not invent sessions. If a day is blank, omit it or use rest.",
    "- If the coach wrote paces or watts, drop them — this format has no pace field.",
    "",
    "Example (this is a valid week):",
    "",
    COACH_WEEK_EXAMPLE,
    "",
    "Coach notes / photo transcription:",
    "",
    "[paste the week here]",
    "",
  ].join("\n");

  function downloadText(name, content, mime) {
    var blob = new Blob([content], { type: mime || "text/plain;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, 100);
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    var ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) { /* ignore */ }
    document.body.removeChild(ta);
    return Promise.resolve();
  }

  /* #2099: board items -> the shared SessionCard model (frontend/js/lib/session-card.js). */
  /* #2112: the payload card (backend week_view) maps 1:1 onto SessionCard; nothing is re-derived here. */
  function cardModel(item, isDraft) {
    var kind = (item.kind || '').toLowerCase();
    var st = item.status || 'planned';
    var state = isDraft ? 'draft' : (kind === 'race' ? 'race' : (item.state || st));
    var done = st === 'done';
    var moved = item.moved_from ? item.moved_from.label : null;
    var planName = item.instead_of ? item.instead_of.name : (done && item.plan_name && item.plan_name !== item.name ? item.plan_name : null);
    return {
      state: state, kind: kind, subtype: item.run_subtype, typeLabel: item.type_label, kindLabel: item.kind_label, detailLabel: item.detail_label, name: item.name, subtitle: item.subtitle, resultLabel: item.result_label, date: item.planned_date,
      plannedId: item.planned_id, workoutId: item.workout_id, raceId: item.race_id,
      source: item.source, sources: item.sources, planSource: done ? item.plan_source : null,
      durationMin: state === 'skipped' ? null : item.duration_min,
      distanceKm: state === 'skipped' ? null : item.distance_km,
      tss: state === 'skipped' ? null : item.tss, approx: isDraft || (!done && state !== 'race'),
      percent: item.percent, planName: planName, movedFrom: moved,
      skipReason: item.skip_reason, priority: item.priority,
      draggable: state === 'planned' || state === 'draft' || state === 'missed',
      slot: item.slot, ladderStep: item.ladder_step, why: item.why, paceLine: item.pace_line, powerLine: item.power_line,
      rpeLine: item.rpe_line, structureLine: item.structure_line, strengthRows: item.strength_rows,
    };
  }

    /* #2100 Training > Week v2. Mock: docs/revamp/mocks/v3/TrainingWeekV2.dc.html.
       Header card (nav, toolbar, four numbers, bar, rules) + board + next week. */
    var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    var WD3 = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

    function todayIso() {
      var ac = window.AppCommon || {};
      return ac.todayISO ? ac.todayISO() : new Date().toISOString().slice(0, 10);
    }

    function dayNum(iso) {
      var p = String(iso || '').split('-');
      return p.length === 3 ? String(parseInt(p[2], 10)) : iso;
    }

    /* "Mon 14" */
    function wkDay(iso) {
      var p = String(iso || '').split('-');
      if (p.length !== 3) return String(iso || '');
      return WD3[new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()] + ' ' + parseInt(p[2], 10);
    }

    function fmtWeekOf(start, end) {
      var a = String(start || '').split('-');
      var b = String(end || start || '').split('-');
      var ad = parseInt(a[2], 10);
      var bd = parseInt(b[2], 10);
      var am = parseInt(a[1], 10);
      var bm = parseInt(b[1], 10);
      if (!am) return start;
      if (am === bm) return ad + ' – ' + bd + ' ' + MONTHS[am - 1];
      return ad + ' ' + MONTHS[am - 1] + ' – ' + bd + ' ' + MONTHS[bm - 1];
    }

    function phaseLabel(phase) {
      var p = String(phase || '').replace(/_/g, ' ').trim();
      if (!p || p === 'general') return '';
      return p.replace(/\b\w/g, function (c) { return c.toUpperCase(); });
    }

    function weekRel(ws, today) {
      var ac = window.AppCommon || {};
      if (!ac.addDaysISO) return '';
      if (today >= ws && today <= ac.addDaysISO(ws, 6)) return 'this week';
      if (ws === ac.addDaysISO(today, 7 - ((new Date(today + 'T12:00:00Z').getUTCDay() + 6) % 7))) return 'next week';
      return '';
    }

    function farOut(ws, today) {
      var ac = window.AppCommon || {};
      if (!ac.addDaysISO || !ws || !today) return false;
      var dow = (new Date(today + 'T12:00:00Z').getUTCDay() + 6) % 7;
      return ws > ac.addDaysISO(today, -dow); /* any week after the current one */
    }

    function raceOfWeek(data) {
      var found = null;
      (data.days || []).forEach(function (d) {
        (d.items || []).forEach(function (it) {
          if (!found && String(it.kind || it.session_type || '').toLowerCase().indexOf('race') >= 0) found = { day: d, item: it };
        });
      });
      return found;
    }

    /* #2324: notes come from the payload; JS only lays them out (first 2, Show all for the rest). */
    function notesHtml(notes) {
      if (!notes.length) return '';
      var more = notes.length > 2;
      return '<blockquote class="wk-why" id="v3-draft-notes"><div class="wk-why-t">Why this draft</div><ul>' +
        notes.map(function (n, i) { return '<li' + (more && i >= 2 ? ' hidden data-why-extra=""' : '') + '>' + esc(n) + '</li>'; }).join('') + '</ul>' +
        (more ? '<button type="button" class="wk-link wk-link--btn" id="v3-why-toggle" aria-expanded="false">Show all (' + notes.length + ')</button>' : '') +
        '</blockquote>';
    }

    function headerHtml(data, wl, today) {
      wl = wl || {};
      var done = Math.round(wl.logged_tss || 0);
      var drafts = Math.round(data.draft_tss != null ? data.draft_tss : (data.drafts || []).reduce(function (a, it) { return a + (it.estimated_tss || 0); }, 0));
      var planned = Math.round(wl.planned_tss || 0);
      var ahead = planned + drafts;
      var aheadUnit = drafts && planned ? 'planned + draft' : (drafts ? 'draft' : 'planned');
      var target = Math.round(wl.target_tss || 0);
      var raceTss = Math.round(wl.race_tss || 0);
      var plan = target; /* #2252: one field — applied LoadPlanWeek.target_tss; race is its own segment */
      var race = raceOfWeek(data);
      var raceSub = race ? (String(race.day.label || '').slice(0, 3) + ' · ' + String(race.item.name || '').split(' ')[0]) : 'none this week';
      var phase = wl.phase_label || phaseLabel(wl.phase);
      var rel = weekRel(data.week_start, today);
      var raceBit = race ? (race.item.name || 'Race').replace(/\s+(half\s+)?marathon$/i, function (m, h) { return h ? ' Half' : ''; }) +
        ' (' + esc(String(race.item.priority || 'C')) + ') ' + String(race.day.label || '').slice(0, 3) : '';
      var sub = [phase, rel, raceBit].filter(Boolean).join(' · ');
      var nothing = !done && !planned && !drafts;
      var rules = nothing
        ? '<li class="wk-rule wk-rule--idle">Rules not checked yet</li>'
        : (data.checks || []).map(function (c) {
            var add = c.key === 'strength' && !c.ok
              ? ' · <button type="button" class="wk-link wk-link--btn" id="v2-rule-add-strength">+ Add strength</button>' : '';
            return '<li class="wk-rule" data-check="' + esc(c.key) + '"><b class="' + (c.ok ? 'wk-ok">✓' : 'wk-warn">!') + '</b><span>' + esc(c.text) + add + '</span></li>';
          }).join('');
      var showSk = window.V2TrainingPlan && window.V2TrainingPlan.showSkipped;
      var rfs = rfState;
      var menu =
        '<div class="wk-menu" id="v2-week-menu" hidden role="menu">' +
        (drafts ? '<button type="button" class="wk-menu-i" role="menuitem" id="v3-draft-accept-all">Keep all drafts</button>' +
          '<button type="button" class="wk-menu-i" role="menuitem" id="v3-draft-discard">Discard drafts</button>' : '') +
        (rfs && rfs.enabled ? '<button type="button" class="wk-menu-i" role="menuitem" id="v3-refine-now"' + (rfs.left <= 0 ? ' disabled' : '') + '>Refine with AI now <span class="rf-sub">' + rfs.left + ' of ' + rfs.max + ' left</span></button>' : '') +
        '<button type="button" class="wk-menu-i" role="menuitem" id="v2-coach-import-open">' + (data.coach_imported ? 'Re-import coach week' : 'Import coach week') + '</button>' +
        '<button type="button" class="wk-menu-i" role="menuitem" id="v2-week-export">Export</button>' +
        '<button type="button" class="wk-menu-i" role="menuitem" id="v2-plan-settings-menu">Plan settings</button>' +
        '</div>';
      function num(label, big, unit) {
        var nv = Number(big);
        var cnt = isFinite(nv) && String(big) !== '' ? ' data-count="' + esc(label) + '" data-val="' + nv + '"' : '';
        return '<div class="wk-num"><span class="wk-lbl">' + label + '</span><div class="wk-big"><span' + cnt + '>' + big + '</span> ' + unit + '</div></div>';
      }
      function oneDp(n) {
        var x = Math.round(Number(n) * 10) / 10;
        if (!isFinite(x)) x = 0;
        return Math.abs(x - Math.round(x)) < 0.05 ? String(Math.round(x)) : x.toFixed(1);
      }
      /* X-5: every width, number and the line text come from data.bars (backend owner); JS only paints. */
      function barHtml(b, key, code) {
        if (!b) return '';
        function seg(cls, k, w) { return w ? '<span class="' + cls + '" data-bar="' + code + k + '" style="width:' + w + '%"></span>' : ''; }
        var wrap = '<div class="wk-barwrap" title="' + esc(b.tooltip || b.line) + '"><div class="wk-bar wk-bar--' + key + (b.over ? ' wk-bar--over' : '') + '" role="img" aria-label="' + esc(b.unit + ': ' + b.line) + '">' +
          seg('wk-seg wk-seg--done', 'd', b.done_pct) + seg('wk-seg wk-seg--plan', 'p', b.planned_pct) +
          seg('wk-seg wk-seg--draft', 'f', b.draft_pct) + '</div>' +
          (b.target_pct != null ? '<span class="wk-tick" style="left:' + b.target_pct + '%"></span>' : '') + '</div>';
        return '<div class="wk-brow"><span class="wk-bl">' + esc(b.unit) + '</span>' + wrap +
          '<span class="wk-bn" title="' + esc(b.tooltip || b.line) + '">' + esc(b.text || b.line) + '</span></div>';
      }
      return '<div class="rv-card wk-head">' +
        '<div class="wk-head-top">' +
        '<div class="wk-nav">' +
        '<button type="button" class="wk-ib" id="v2-week-prev" aria-label="Previous week">‹</button>' +
        '<button type="button" class="wk-ib" id="v2-week-next" aria-label="Next week">›</button>' +
        '<div class="wk-nav-t"><span class="wk-range">' + esc(fmtWeekOf(data.week_start, data.week_end)) + '</span>' +
        '<span class="wk-sub" id="v2-week-sub">' + esc(sub) + ((data.days || []).some(function (d) { return d.recovery; }) ? ' \u00b7 <button type="button" class="wk-link wk-link--btn" data-rec-open="">Change recovery</button>' : '') + (nothing ? (sub ? ' · ' : '') + (farOut(data.week_start, today) ? 'Sessions are drafted week by week. Press Draft the week to plan this one now.' : 'Nothing planned yet') : '') + '</span></div>' +
        '</div>' +
        '<div class="wk-tools">' +
        '<span class="wk-more gd-wrap"><button type="button" class="rv-btn rv-btn--primary" id="v3-draft-week" aria-haspopup="menu" aria-expanded="false">Draft the week ▾</button>' +
        (window.V3GuidedDraft ? window.V3GuidedDraft.menuHtml(rfs) : '') + '</span>' +
        '<span class="wk-more"><button type="button" class="rv-btn rv-btn--secondary" id="v2-week-more" aria-haspopup="menu" aria-expanded="false" aria-label="More week actions">More ▾</button>' + menu + '</span>' +
        '</div></div>' +
        '<div id="rf-notice-host">' + (window.RefineAI ? window.RefineAI.noticeHtml(rfs) : '') + '</div>' +
        '<div class="wk-nums">' +
        num('Done', done, '<span class="wk-unit">TSS</span>') +
        num('Still ahead', ahead, '<span class="wk-unit">' + aheadUnit + '</span>') +
        num('Race', raceTss || '—', '<span class="wk-unit">' + esc(raceSub) + '</span>') +
        '<div class="wk-num"><span class="wk-lbl">Week target</span><div class="wk-big"><span' + (plan ? ' data-count="Week target" data-val="' + plan + '"' : '') + '>' + (plan || '—') + '</span>' +
        ' <a class="wk-link" href="/v2/performance?tab=season">from Season ›</a>' +
        ' <button type="button" class="rv-btn rv-btn--icon" id="v2-plan-settings-gear" aria-label="Plan settings" title="Plan settings"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h0a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h0a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v0a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg></button>' +
        (raceTss ? '<div class="wk-sub">+ race ' + raceTss + '</div>' : '') + '</div></div></div>' +
        '<div class="wk-prog">' + barHtml((data.bars || {}).km, 'km', 'k') + barHtml((data.bars || {}).tss, 'tss', 't') +
        ((data.bars || {}).strength_line ? '<div class="wk-sub" id="wk-strength-line">' + esc(data.bars.strength_line) + '</div>' : '') +
        '<div class="wk-legrow">' +
        '<ul class="wk-rules">' + rules + '</ul>' +
        (data.skipped_count ? '<button type="button" class="wk-chip-btn" id="v2-show-skipped" aria-pressed="' + (showSk ? 'true' : 'false') + '">' + (showSk ? 'Hide skipped' : 'Show skipped') + ' (' + data.skipped_count + ')</button>' : '') +
        '</div>' +
        notesHtml(wl.draft_notes || []) +
        '</div></div>';
    }

    /* #2325: every blocked tag is a button that opens the blocked-dates popover for its range. */
    function blockedTagHtml(day) {
      return '<button type="button" class="wk-rec-tag wk-rec-tag--btn" data-blocked-tag data-bd-open="' + esc(day.date) +
        '" data-bd-start="' + esc(day.blocked.start || day.date) + '" data-bd-end="' + esc(day.blocked.end || day.date) + '">' +
        esc(day.blocked.text || day.blocked.label) + '</button>';
    }

    function dayColHtml(day, data, today) {
      var past = day.date < today;
      var isToday = day.date === today;
      var hasRace = (day.items || []).some(function (it) { return String(it.kind || '').toLowerCase() === 'race'; });
      var body = (day.items || []).map(function (it) { return window.SessionCard.html(cardModel(it, false)); }).join('') +
        (data.drafts || []).filter(function (it) { return it.planned_date === day.date; }).map(function (it) {
          return window.SessionCard.html(cardModel(it, true));
        }).join('') +
        (day.ghosts || []).map(window.SessionCard.ghostHtml).join('');
      /* #2120: past -> Nothing done; today -> empty; future -> Free day (faint). No "Rest day" text. */
      var isEmpty = !body;  /* #2385: a day with no card is one thin line at every width below desktop */
      if (!body) body = '<div class="wk-empty' + (!past && !isToday ? ' wk-empty--faint' : '') + '">' + (past ? 'Nothing done' : (isToday ? '' : 'Free day')) + '</div>';
      if (day.recovery) {
        body = '<button type="button" class="wk-rec-tag wk-rec-tag--btn" data-recovery-tag data-rec-open="' + esc(day.date) + '">' +
          (day.recovery.race_name ? 'Recovery after ' + esc(day.recovery.race_name) + ' \u00b7 day ' : 'Recovery \u00b7 day ') +
          day.recovery.day + ' of ' + day.recovery.of + '</button>' + body;
      }
      if (day.blocked) {
        body = blockedTagHtml(day) + body;
      }
      var add = (!past && !isToday && !hasRace)
        ? '<button type="button" class="wk-add" data-add-date="' + esc(day.date) + '" aria-label="Add a session on ' + esc(wkDay(day.date) + ' ' + MONTHS[parseInt(day.date.split('-')[1], 10) - 1]) + '">+</button>'
        : '';
      return '<div class="wk-day' + (isToday ? ' wk-day--today' : '') + (past ? ' wk-day--past' : '') + (isEmpty ? ' wk-day--empty' : '') + '" data-date="' + esc(day.date) + '" data-weekday="' + day.weekday + '">' +
        '<div class="wk-dh"><span><span class="wk-dn">' + esc((day.label || '').toUpperCase()) + '</span> <span class="wk-dd">' + esc(dayNum(day.date)) + '</span></span>' +
        (isToday ? '<span class="wk-chip-today">TODAY</span>' : add) + '</div>' + body + '</div>';
    }

    /* T-6: pain notes show a notice here only (no automatic change this week); Clear dismisses it. */
    function painNoticeHtml(data) {
      var n = data && data.pain_notice;
      if (!n || !n.active) return '';
      return '<div class="wk-pain-notice" role="status" data-pain-notice>' +
        '<span class="wk-pain-text">' + esc(n.text || 'Check this: pain note') + '</span>' +
        '<button type="button" class="rv-btn rv-btn--text" data-pain-clear>Clear</button></div>';
    }

    function bindPainNotice(rootEl, data) {
      var b = rootEl.querySelector('[data-pain-clear]');
      if (!b) return;
      b.onclick = function () {
        b.disabled = true;
        csrfFetch('/api/plan/pain-notice/clear', { method: 'POST', credentials: 'same-origin' }).then(function (r) {
          if (!r.ok) throw new Error('clear failed');
          data.pain_notice = { active: false, flags: [], text: null };
          var el = rootEl.querySelector('[data-pain-notice]');
          if (el) el.remove();
          toast('Notice cleared');
        }).catch(function () { b.disabled = false; toast('Could not clear the notice'); });
      };
    }

    function boardHtml(data, today) {
      return painNoticeHtml(data) + '<div class="rv-card wk-board-card"><div class="wk-board">' +
        data.days.map(function (d) { return dayColHtml(d, data, today); }).join('') + '</div>' +
        '<div class="wk-legend"><div class="wk-leg">' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-done"></span>Done (placed on the day you did it)</span>' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-plan"></span>Planned</span>' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-draft"></span>Draft · not counted until kept</span>' +
        '<span class="wk-k"><span class="wk-sw wk-sw--l-race"></span>Race (fixed, from Season)</span></div>' +
        '<span class="wk-sub">Click any card to open it. Drag a planned or draft card to another day.</span></div></div>';
    }

    function nextWeekHtml(nextStart, nextEnd, board, wl) {
      var days = (board && board.days) || [];
      var drafts = (board && board.drafts) || [];
      var phase = phaseLabel(wl && wl.phase);
      var target = wl && wl.target_tss != null ? Math.round(wl.target_tss) : null;
      var raceTss = wl && wl.race_tss ? Math.round(wl.race_tss) : 0;
      var cells = days.map(function (day) {
        var items = day.items || [];
        var dayDrafts = drafts.filter(function (it) { return it.planned_date === day.date; });
        var raceIt = items.filter(function (it) { return String(it.kind || '').toLowerCase() === 'race'; })[0];
        var head = wkDay(day.date);
        var tags = (day.recovery ? '<span class="wk-rec-tag" data-recovery-tag-preview>' + esc(day.recovery.race_name ? 'Recovery after ' + day.recovery.race_name : 'Recovery') + ' \u00b7 day ' + day.recovery.day + ' of ' + day.recovery.of + '</span>' : '') +
          (day.blocked ? blockedTagHtml(day) : '');
        if (raceIt) {
          var tss = raceIt.estimated_tss ? Math.round(raceIt.estimated_tss) + ' TSS' : '';
          return '<div class="wk-mc wk-mc--race"><b>' + esc(head + ' · ') + '<span class="wk-pri">' + esc(raceIt.priority || 'C') + '</span></b>' +
            esc(raceIt.name || 'Race') + (tss ? '<span class="wk-mm">' + tss + '</span>' : '') + tags + '</div>';
        }
        var all = items.concat(dayDrafts);
        if (!all.length) return '<div class="wk-mc"><b>' + esc(head) + '</b>' + tags + '</div>';
        var names = all.map(function (it) { return it.name; }).filter(Boolean).join(' · ');
        var sum = all.reduce(function (a, it) { return a + (it.estimated_tss || 0); }, 0);
        var approx = dayDrafts.length && !items.length;
        return '<div class="wk-mc' + (dayDrafts.length ? ' wk-mc--dr' : '') + '"><b>' + esc(head) + '</b>' + esc(names) +
          (sum ? '<span class="wk-mm">' + (approx ? '~' : '') + Math.round(sum) + ' TSS</span>' : '') + tags + '</div>';
      }).join('');
      return '<div class="rv-card wk-next"><div class="wk-next-h">' +
        '<div class="wk-next-t"><span class="wk-lbl">Next week · ' + esc(fmtWeekOf(nextStart, nextEnd)) + (phase ? ' · ' + esc(phase) : '') + '</span>' +
        '<span class="wk-sub">Drafted from the phase. Nothing counts until you open the week and keep it.</span></div>' +
        '<div class="wk-next-r"><span class="wk-mm">' + (target != null ? 'target ' + target : '') + (raceTss ? ' · race ' + raceTss : '') + '</span>' +
        '<button type="button" class="wk-link wk-link--btn" id="v2-open-next-week">Open week ›</button></div></div>' +
        '<div class="wk-next-grid">' + cells + '</div></div>';
    }

  function mount(host, options) {
    var state = { weekStart: options.weekStart, dragId: null, onWeekChanged: options.onWeekChanged };
    var loadGen = 0;

    function weekQuery() {
      return '?week_start=' + encodeURIComponent(state.weekStart);
    }

    function friendlyBoardError(r) {
      if (!r) return 'Could not load this week. Check your connection.';
      if (r.status === 401 || r.status === 403) return 'Session expired — refresh and try again.';
      return 'Could not load this week. Try again.';
    }

    function load() {
      var gen = ++loadGen;
      if (!options.fetchWeek) {
        return Promise.reject(new Error(friendlyBoardError()));
      }
      return options.fetchWeek(state.weekStart, 'board,week_load').then(function (data) {
        if (gen !== loadGen) return null;
        return data;
      });
    }

    /* #2279 Season load strip: the Season chart renderer, 2 weeks back / viewed week / 4 ahead. */
    function paintStrip(data) {
      var host = document.getElementById('v3-week-strip');
      if (!host || !window.V3SeasonStrip || !data || !data.week_start) return;
      var ws = data.week_start;
      /* #2380 The strip loads on its own: the board is already painted. The host keeps its height
         (v3.css) and shows a plain placeholder, or a short message with Try again if the call fails. */
      function note(msg, retry) {
        host.innerHTML = '<div class="rv-card wk-strip-card wk-strip-card--note"><div class="wk-strip-head"><span class="wk-lbl">Season load</span></div>' +
          '<p class="wk-strip-msg">' + esc(msg) + '</p>' + (retry ? '<button type="button" class="rv-btn" id="v3-strip-retry">Try again</button>' : '') + '</div>';
        var rb = host.querySelector('#v3-strip-retry');
        if (rb) rb.onclick = function () { paintStrip(data); };
      }
      if (!host.querySelector('svg')) note('Loading season load…', false);
      var req = csrfFetch('/api/v2/season/strip?week=' + encodeURIComponent(ws), { credentials: 'same-origin' });
      req.then(function (r) { return r.ok ? r.json() : null; }).then(function (b) {
        if (state.weekStart !== ws) return;
        if (!b) { note('Season load could not be loaded.', true); return; }
        host.innerHTML = '<div class="rv-card wk-strip-card"><div class="wk-strip-head"><span class="wk-lbl">Season load</span>' +
          '<a class="wk-link" id="v3-strip-open-season" href="' + esc(b.season_url) + '">Open Season ›</a></div>' +
          '<div class="wk-strip-scroll">' + window.V3SeasonStrip.render(b.weeks || [], { today: b.today, current_week: b.current_week, openWeek: b.viewed_week, fit: true }) + '</div></div>';
        host.querySelectorAll('svg [data-week]').forEach(function (g) {
          g.style.cursor = 'pointer';
          g.addEventListener('click', function () { gotoWeek(g.getAttribute('data-week')); });
          g.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); gotoWeek(g.getAttribute('data-week')); } });
        });
      }).catch(function () { if (state.weekStart === ws) note('Season load could not be loaded.', true); });
    }

    function gotoWeek(iso) {
      if (!iso || iso === state.weekStart) return;
      state.weekStart = iso;
      if (state.onWeekChanged) state.onWeekChanged(iso);
      refresh();
    }

    function paintNextWeek(data) {
      var nextHost = document.getElementById('v3-week-bottom');
      if (!nextHost || !data || !data.week_start) return;
      var ac = window.AppCommon || {};
      var nextStart = ac.addDaysISO ? ac.addDaysISO(data.week_start, 7) : data.week_start;
      var nextEnd = ac.addDaysISO ? ac.addDaysISO(data.week_start, 13) : data.week_end;
      function paint(board, wl) {
        if (state.weekStart !== data.week_start) return;
        /* #2120: viewing next week -> show the week after only when it has sessions. */
        var viewingNext = weekRel(data.week_start, todayIso()) === 'next week';
        var has = ((board && board.days) || []).some(function (d) { return (d.items || []).length; }) || ((board && board.drafts) || []).length;
        if (viewingNext && !has) { nextHost.innerHTML = ''; return; }
        nextHost.innerHTML = nextWeekHtml(nextStart, nextEnd, board, wl);
        bindBlocked(nextHost, nextStart);
        var open = nextHost.querySelector('#v2-open-next-week');
        if (open) open.onclick = function () { shiftWeek(7); };
      }
      if (!options.fetchWeek) { paint({ days: [] }, null); return; }
      options.fetchWeek(nextStart, 'board,week_load').then(function (payload) {
        paint((payload && payload.board) || { days: [] }, payload && payload.week_load);
      }).catch(function () { paint({ days: [] }, null); });
    }

    function applyWeekLoad(wl) {
      state.lastWl = wl;
      if (state.data) paintHeader();
      return wl;
    }

    function applyPayload(payload) {
      if (!payload) return;
      if (payload.board && payload.week_load) payload.week_load.rules = payload.board.rules;
      if (payload.board && payload.rail) payload.board.coach_imported = !!payload.rail.coach_imported;
      if (payload.week_load !== undefined) state.lastWl = payload.week_load;
      if (payload.board) render(payload.board);
      else if (payload.week_load !== undefined) applyWeekLoad(payload.week_load);
    }

    function afterSave(info) {
      if (info && info.id) state.pulseId = info.id;
      if (window.V2TrainingPlan && window.V2TrainingPlan.weekCacheInvalidate) {
        window.V2TrainingPlan.weekCacheInvalidate(state.weekStart);
      }
      refresh();
    }

    function openNew(d, onlyType) {
      if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
        window.V2SessionEditor.openPlanned({
          plannedDate: d || '',
          onlyType: onlyType || null,
          weekStart: state.data ? state.data.week_start : state.weekStart,
          onSaved: function () { state.dropDate = d || ''; afterSave(); },
        });
      } else {
        toast('Session editor did not load. Refresh and try again.');
      }
    }

    /* #2134: toast with an Undo button (no browser dialogs). */
    function undoToast(msg, onUndo) {
      var old = document.getElementById('rv-undo-toast');
      if (old) old.remove();
      var el = document.createElement('div');
      el.id = 'rv-undo-toast';
      el.className = 'rv-undo-toast';
      el.setAttribute('role', 'status');
      el.innerHTML = '<span>' + esc(msg) + '</span><button type="button" class="rv-btn rv-btn--text rv-btn--sm" id="rv-undo-btn">Undo</button>';
      document.body.appendChild(el);
      var t = window.setTimeout(function () { el.remove(); }, 8000);
      el.querySelector('#rv-undo-btn').onclick = function () { window.clearTimeout(t); el.remove(); onUndo(); };
    }

    /* One optimistic request: caller animates first; on failure revert() runs, the card shakes, toast offers Retry. */
    function draftCall(url, method, body, el, revert, cls) {
      return window.OptimisticUI.act(el, {
        cls: cls,
        failMsg: 'Draft action failed. Try again.',
        request: function () {
          return csrfFetch(url, {
            method: method,
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: body ? JSON.stringify(body) : undefined
          }).then(function (r) {
            if (!r.ok) throw new Error('Draft action failed (' + r.status + ')');
            return r;
          });
        },
        onRevert: revert,
        onSuccess: function () { afterSave(); }
      });
    }

    /* Card-level request wrapper for skip / duplicate / unmatch etc. */
    function cardCall(el, cls, request, onDone, failMsg, revert) {
      return window.OptimisticUI.act(el, { cls: cls, request: request, failMsg: failMsg, onRevert: revert, onSuccess: onDone });
    }

    function loadProposal(ws) {
      if (!window.RefineAI) return;
      window.RefineAI.fetchState(ws).then(function (st) {
        if (!st || state.weekStart !== ws) return;
        rfState = st;
        paintHeader();
        if (st.state === 'refining') setTimeout(function () { if (state.weekStart === ws) loadProposal(ws); }, 4000);
      });
    }

    function paintHeader() {
      var headHost = document.getElementById('v2-plan-week-head') || host;
      var data = state.data;
      var snap = window.OptimisticUI ? window.OptimisticUI.snapshot(headHost) : null;
      headHost.innerHTML = headerHtml(data, state.lastWl, todayIso());
      bindHeader(headHost, data);
      if (snap) window.OptimisticUI.play(headHost, snap);
    }

    /* #2325: a blocked tag opens the shared blocked-dates popover on its range; saving persists the settings,
       then re-drafts the open days of that week with the optimistic animation. The server owns the rules. */
    function bindBlocked(rootEl, weekStart) {
      rootEl.querySelectorAll('[data-bd-open]').forEach(function (b) {
        b.onclick = function () {
          if (!window.BlockedDates) return;
          var start = b.getAttribute('data-bd-start'), end = b.getAttribute('data-bd-end');
          csrfFetch('/api/plan-settings', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (res) {
            var settings = (res && res.settings) || {};
            var ranges = (settings.blocked_ranges || []).map(function (x) {
              return { start: String(x.start || x.from).slice(0, 10), end: String(x.end || x.to).slice(0, 10), label: x.label, mode: x.mode };
            });
            var idx = -1;
            ranges.forEach(function (x, i) { if (idx < 0 && x.start <= start && x.end >= end) idx = i; });
            if (idx < 0) return;
            function put(list) {
              return csrfFetch('/api/plan-settings', {
                method: 'PUT', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ blocked_ranges: list })
              });
            }
            window.BlockedDates.openFor(b, {
              get: function () { return ranges; },
              races: function () { return []; },
              today: function () { return todayIso(); },
              validate: function (list) {
                return csrfFetch('/api/load-plan/preview', {
                  method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ blocked_ranges: list })
                }).then(function (r) {
                  if (r.ok) return { ok: true };
                  return r.json().then(function (j) { var d = (j && j.detail) || {}; return { ok: false, error: (typeof d === 'string' ? d : d.error) || 'Those dates are not valid' }; }, function () { return { ok: false, error: 'Those dates are not valid' }; });
                }, function () { return { ok: false, error: 'Could not check those dates' }; });
              },
              commit: function (list) {
                window.OptimisticUI.act(b, {
                  failMsg: 'Could not save the blocked dates.',
                  request: function () {
                    return put(list).then(function (r) {
                      if (!r.ok) throw new Error('Save failed (' + r.status + ')');
                      return csrfFetch('/api/week-draft', {
                        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ week: state.weekStart, keep_user: true })
                      });
                    }).then(function (r) {
                      if (!r.ok) throw new Error('Draft failed (' + r.status + ')');
                      return r.json();
                    });
                  },
                  onSuccess: function () { state.reveal = 'ltr'; afterSave(); }
                });
              }
            }, idx);
          }).catch(function () { toast('Could not open the blocked dates.'); });
        };
      });
    }

    function bindRecovery(rootEl, data) {
      rootEl.querySelectorAll('[data-rec-open]').forEach(function (b) {
        b.onclick = function () {
          var day = (data.days || []).filter(function (d) { return d.recovery && (!b.getAttribute('data-rec-open') || d.date === b.getAttribute('data-rec-open')); })[0];
          if (!day || !window.RecoveryPopover) return;
          var rc = day.recovery;
          window.RecoveryPopover.open(b, {
            race: { id: rc.race_id, name: rc.race_name, race_date: rc.race_date, priority: rc.priority },
            effective: rc.of, 'default': rc.default, firstDay: rc.day === 1,
            onSaved: function () {
              var board = document.querySelector('.wk-board');
              if (board && !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)) board.classList.add('wk-board--swap');
              afterSave();
              try { window.dispatchEvent(new CustomEvent('perf:plan-changed')); } catch (e) { /* older browsers */ }
            }
          });
        };
      });
    }

    function bindHeader(headHost, data) {
      function q(sel) { return headHost.querySelector(sel); }
      var prev = q('#v2-week-prev');
      var next = q('#v2-week-next');
      if (prev) prev.onclick = function () { shiftWeek(-7); };
      if (next) next.onclick = function () { shiftWeek(7); };
      var addStr = q('#v2-rule-add-strength');
      if (addStr) addStr.onclick = function () { openNew('', 'strength'); };
      var more = q('#v2-week-more');
      var menu = q('#v2-week-menu');
      function closeMenu() {
        if (!menu) return;
        menu.hidden = true;
        if (more) more.setAttribute('aria-expanded', 'false');
        document.removeEventListener('click', onDoc, true);
      }
      function onDoc(ev) { if (menu && !menu.contains(ev.target) && ev.target !== more) closeMenu(); }
      if (more && menu) {
        more.onclick = function () {
          var open = menu.hidden;
          menu.hidden = !open;
          more.setAttribute('aria-expanded', open ? 'true' : 'false');
          if (open) document.addEventListener('click', onDoc, true);
          else closeMenu();
        };
        menu.addEventListener('click', closeMenu);
      }
      bindRecovery(headHost, data);
      var rfHost = q('#rf-notice-host');
      if (rfHost && window.RefineAI) window.RefineAI.bindNotice(rfHost, rfState, data.week_start, function () { afterSave(); loadProposal(data.week_start); });
      var rfBox = q('#v3-refine-check');
      if (rfBox) rfBox.onchange = function () { window.RefineAI.setChecked(rfBox.checked); if (rfState) rfState.checked = rfBox.checked; };
      var rfNow = q('#v3-refine-now');
      if (rfNow) rfNow.onclick = function () {
        window.RefineAI.startRefine(data.week_start).then(function (r) {
          if (r.status === 429) toast('No AI refinements left this week.');
          loadProposal(data.week_start);
        });
      };
      var whyBtn = q('#v3-why-toggle');
      if (whyBtn) whyBtn.onclick = function () {
        var open = whyBtn.getAttribute('aria-expanded') !== 'true';
        document.querySelectorAll('#v3-draft-notes [data-why-extra]').forEach(function (li) { li.hidden = !open; });
        whyBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
        whyBtn.textContent = open ? 'Show fewer' : 'Show all';
      };
      var accAll = q('#v3-draft-accept-all');
      if (accAll) accAll.onclick = keepAll;
      function keepAll() {
        var cards = Array.prototype.slice.call(document.querySelectorAll('.wk-board .sc[data-sc-state="draft"]'));
        var O = window.OptimisticUI;
        O.stagger(cards, 'opt-keep', 60);
        O.act(accAll, {
          failMsg: 'Could not keep drafts. Reverted.',
          request: function () {
            return csrfFetch('/api/plan/weeks/' + data.week_start + '/accept-drafts', { method: 'POST', credentials: 'same-origin' })
              .then(function (r) { if (!r.ok) throw new Error('keep ' + r.status); return r.json(); });
          },
          onRevert: function () { cards.forEach(function (c) { c.classList.remove('opt-keep'); }); },
          onSuccess: function (res) {
            afterSave();
            undoToast('Kept ' + res.accepted + ' draft' + (res.accepted === 1 ? '' : 's') + '.', function () {
              draftCall('/api/plan/weeks/' + data.week_start + '/revert-drafts', 'POST', { ids: res.ids || [] });
            });
          }
        });
      }
      var disc = q('#v3-draft-discard');
      if (disc) disc.onclick = function () {
        var cards = Array.prototype.slice.call(document.querySelectorAll('.wk-board .sc[data-sc-state="draft"]'));
        cards.forEach(function (c) { c.classList.add('opt-fadeout'); });
        var ws = data.week_start;
        window.OptimisticUI.act(disc, {
          failMsg: 'Draft action failed. Try again.',
          request: function () {
            return csrfFetch('/api/plan/weeks/' + ws + '/drafts', { method: 'DELETE', credentials: 'same-origin' })
              .then(function (r) { if (!r.ok) throw new Error('Draft action failed (' + r.status + ')'); return r.json(); });
          },
          onRevert: function () { cards.forEach(function (c) { c.classList.remove('opt-fadeout'); }); },
          onSuccess: function (res) {
            afterSave();
            var n = (res && res.discarded) || 0;
            undoToast(n + ' draft' + (n === 1 ? '' : 's') + ' discarded.', function () {
              csrfFetch('/api/plan/weeks/' + ws + '/restore-drafts', {
                method: 'POST', credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ drafts: (res && res.drafts) || [] })
              }).then(function (r) { if (!r.ok) throw new Error('restore ' + r.status); afterSave(); })
                .catch(function () { toast('Could not restore the drafts.'); });
            });
          }
        });
      };
      var draftBtn = q('#v3-draft-week');
      function quickDraft() {
        {
          window.OptimisticUI.act(draftBtn, {
            failMsg: 'Could not draft the week.',
            request: function () {
              return csrfFetch('/api/week-draft', {
                method: 'POST',
                credentials: 'same-origin',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ week: data.week_start, keep_user: true })
              }).then(function (r) {
                if (!r.ok) throw new Error('Draft failed (' + r.status + ')');
                return r.json();
              });
            },
            onSuccess: function () {
              state.reveal = 'ltr';
              if (rfState && rfState.enabled && rfState.checked && window.RefineAI) window.RefineAI.startRefine(data.week_start).then(function () { loadProposal(data.week_start); });
              afterSave();
            }
          });
        }
      }
      if (draftBtn && window.V3GuidedDraft) {
        window.V3GuidedDraft.bindMenu(headHost, {
          quick: quickDraft,
          guided: function () {
            window.V3GuidedDraft.open({
              week: data.week_start, weekLabel: fmtWeekOf(data.week_start, data.week_end),
              refineEnabled: !!(rfState && rfState.enabled), refineChecked: !!(rfState && rfState.enabled && rfState.checked),
              onCreated: function (res) {
                state.reveal = 'ltr';
                if (res.refine && window.RefineAI) window.RefineAI.startRefine(data.week_start).then(function () { loadProposal(data.week_start); });
                afterSave();
              }
            });
          }
        });
      } else if (draftBtn) {
        if (!window.V3GuidedDraft && window.console) console.error('v3-guided-draft.js is not loaded: Draft the week falls back to quick draft (#2344)');
        draftBtn.onclick = quickDraft;
      }
      var skTog = q('#v2-show-skipped');
      if (skTog) skTog.addEventListener('click', function () {
        if (window.V2TrainingPlan && window.V2TrainingPlan.setShowSkipped) window.V2TrainingPlan.setShowSkipped(skTog.getAttribute('aria-pressed') !== 'true');
      });
      ['#v2-plan-settings-menu', '#v2-plan-settings-gear'].forEach(function (sel) {
        var b = q(sel);
        if (b) b.addEventListener('click', function () {
          var m = q('#v2-week-menu'); if (m) m.hidden = true;
          if (window.V3Season && window.V3Season.openSettings) window.V3Season.openSettings();
        });
      });
      var expBtn = q('#v2-week-export');
      if (expBtn) {
        expBtn.onclick = function () {
          var lines = ['Week of ' + fmtWeekOf(data.week_start, data.week_end)];
          (data.days || []).forEach(function (d) {
            var names = (d.items || []).map(function (it) { return it.name; }).join(', ');
            lines.push((d.label || d.date) + ': ' + (names || 'rest'));
          });
          var text = lines.join('\n');
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(function () { toast('Week copied'); });
          }
        };
      }
      var openImport = q('#v2-coach-import-open');
      if (openImport) openImport.onclick = function () { if (state.openCoachImport) state.openCoachImport(); };
    }

    function render(data) {
      var boardHost = document.getElementById('v2-plan-week-board') || host;
      state.data = data;
      var today = todayIso();
      if (state.lastWl) state.lastWl.draft_notes = [];
      paintHeader();
      loadProposal(data.week_start);
      boardHost.innerHTML = boardHtml(data, today);
      /* #2385: on a phone the days are a list that opens at today (first paint only; never after a move or refresh). */
      if (!state.scrolledToday && !new URLSearchParams(location.search).get('highlight') &&
          window.matchMedia && window.matchMedia('(max-width: 640px)').matches) {
        var todayEl = boardHost.querySelector('.wk-day--today');
        if (todayEl) { state.scrolledToday = true; todayEl.scrollIntoView({ block: 'start' }); }
      }
      // #2336: arriving from Season "Add to plan · This week" highlights the day that received the draft.
      var hlDay = new URLSearchParams(location.search).get('highlight');
      if (hlDay) {
        var hlEl = boardHost.querySelector('.wk-day[data-date="' + hlDay.replace(/[^0-9-]/g, '') + '"]');
        if (hlEl) { hlEl.classList.add('wk-day--hl'); hlEl.setAttribute('data-highlight', '1'); }
      }
      bindPainNotice(boardHost, data);
      paintNextWeek(data);
      paintStrip(data);
      var drafts = data.drafts || [];
      // #2080: show the drop note ("One easy run dropped to fit the target") under the bar.
      if (drafts.length && state.lastWl) {
        csrfFetch('/api/week-draft/preview', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ week: data.week_start, keep_user: true })
        }).then(function (r) { return r.ok ? r.json() : null; }).then(function (prev) {
          if (!prev || !prev.draft_notes || !prev.draft_notes.length || !state.lastWl) return;
          if (state.weekStart && state.weekStart !== data.week_start) return;
          state.lastWl.draft_notes = prev.draft_notes;
          paintHeader();
        }).catch(function () {});
      }

      boardHost.querySelectorAll('[data-add-date]').forEach(function (btn) {
        btn.onclick = function () { openNew(btn.getAttribute('data-add-date')); };
      });
      window.SessionCard.bind(boardHost, {
        weekStart: data.week_start,
        onSaved: afterSave,
        act: function (name, el) {
          if (name === 'move' || name === 'log') { window.SessionCard.open(el, { weekStart: data.week_start, onSaved: afterSave }); return; }
          cardAct(name, el);
        },
      });
      bindDnD(boardHost, data);
      bindRecovery(boardHost, data);
      bindBlocked(boardHost, state.weekStart);
      if (state.reveal) {
        var mode = state.reveal; state.reveal = null;
        var fresh = boardHost.querySelectorAll(mode === 'ltr' ? '.sc[data-sc-state="draft"]' : '.sc');
        Array.prototype.forEach.call(fresh, function (c) { c.style.animationDelay = ''; });
        if (!window.OptimisticUI.reduced()) {
          /* day by day, left to right */
          boardHost.querySelectorAll('.wk-day').forEach(function (col, i) {
            col.querySelectorAll('.sc[data-sc-state="draft"]').forEach(function (c) { c.classList.add('opt-fadein'); c.style.animationDelay = (i * 60) + 'ms'; });
          });
        }
      }
      if (state.dropDate != null) {
        var dd = state.dropDate; state.dropDate = null;
        var col = dd ? boardHost.querySelector('.wk-day[data-date="' + dd + '"]') : null;
        var cs = col ? col.querySelectorAll('.sc') : [];
        if (cs.length && !window.OptimisticUI.reduced()) cs[cs.length - 1].classList.add('opt-dropin');
      }
      if (state.settleId) {
        var sc = boardHost.querySelector('.sc[data-planned-id="' + state.settleId + '"]');
        state.settleId = null;
        if (sc && !window.OptimisticUI.reduced()) sc.classList.add('opt-settle');
      }
      if (state.pulseId) {
        var pc = boardHost.querySelector('.sc[data-planned-id="' + state.pulseId + '"]');
        state.pulseId = null;
        if (pc && !window.OptimisticUI.reduced()) pc.classList.add('opt-pulse');
      }
      bindCoachImport(document.getElementById('v2-plan-week-head') || host, data);
    }

    function bindCoachImport(host, data) {
      var panel = document.getElementById('v2-coach-import');
      var backdrop = document.getElementById('v2-coach-import-backdrop');
      var text = document.getElementById('v2-coach-import-text');
      var preview = document.getElementById('v2-coach-import-preview');
      var parseBtn = document.getElementById('v2-coach-import-parse');
      var commitBtn = document.getElementById('v2-coach-import-commit');
      var cancelBtn = document.getElementById('v2-coach-import-cancel');
      var photoInput = document.getElementById('v2-coach-import-photo');
      var photoHint = document.getElementById('v2-coach-import-photo-hint');
      var photoWrap = document.getElementById('v2-coach-import-photo-wrap');
      var examplePre = document.getElementById('v2-coach-import-example-pre');
      var useExampleBtn = document.getElementById('v2-coach-import-use-example');
      var downloadBtn = document.getElementById('v2-coach-import-download');
      var copyPromptBtn = document.getElementById('v2-coach-import-copy-prompt');
      var photoCaps = null;
      var parsedRows = [];
      if (examplePre) examplePre.textContent = COACH_WEEK_EXAMPLE;

      function close() {
        if (panel) panel.hidden = true;
        if (backdrop) backdrop.hidden = true;
      }
      function show() {
        if (panel) panel.hidden = false;
        if (backdrop) backdrop.hidden = false;
        parsedRows = [];
        if (commitBtn) commitBtn.disabled = true;
        if (preview) preview.innerHTML = '';
        fetch('/api/plan/coach-week-import/photo-capabilities', { credentials: 'include' })
          .then(function (r) { return r.json(); })
          .then(function (caps) {
            photoCaps = caps;
            if (photoHint) photoHint.textContent = caps.message || '';
            if (photoWrap) photoWrap.hidden = false;
            if (photoInput) {
              photoInput.disabled = !caps.vision_enabled;
            }
          })
          .catch(function () {
            if (photoHint) photoHint.textContent = '';
          });
      }
      state.openCoachImport = show;
      if (cancelBtn) cancelBtn.onclick = close;
      if (backdrop) backdrop.onclick = close;
      if (useExampleBtn) {
        useExampleBtn.onclick = function () {
          if (text) text.value = COACH_WEEK_EXAMPLE;
          if (text && text.focus) text.focus();
        };
      }
      if (downloadBtn) {
        downloadBtn.onclick = function () {
          downloadText("coach-week-import-prompt.md", COACH_WEEK_PROMPT, "text/markdown;charset=utf-8");
          toast("Downloaded template + prompt");
        };
      }
      if (copyPromptBtn) {
        copyPromptBtn.onclick = function () {
          copyText(COACH_WEEK_PROMPT).then(function () {
            toast("Prompt copied — paste it into Claude with your coach week");
          }).catch(function () {
            toast("Could not copy prompt");
          });
        };
      }

      function renderPreview(payload) {
        parsedRows = payload.rows || [];
        if (!preview) return;
        if (!payload.commit_allowed) {
          preview.innerHTML = '<p class="rv-subtitle" style="color:#b91c1c">Fix unparsed lines before import.</p>';
          if (commitBtn) commitBtn.disabled = true;
        } else if (commitBtn) {
          commitBtn.disabled = false;
        }
        var html = ['<table class="rv-subtitle" style="width:100%"><thead><tr><th>Day</th><th>Name</th><th>TSS</th><th></th></tr></thead><tbody>'];
        parsedRows.forEach(function (row, idx) {
          if (row.parse_status !== 'ok') {
            html.push('<tr><td colspan="4" style="color:#b91c1c">Unparsed: ' + esc(row.raw) + '</td></tr>');
            return;
          }
          var flag = row.inferred ? ' <span style="color:#b45309">inferred</span>' : '';
          html.push(
            '<tr data-idx="' + idx + '"><td>' + esc(row.planned_date) + '</td>' +
            '<td><input class="rv-input" data-field="name" value="' + esc(row.name) + '"></td>' +
            '<td><input class="rv-input" data-field="target_tss" style="width:72px" value="' + esc(String(row.target_tss)) + '"></td>' +
            '<td>' + flag + '</td></tr>'
          );
        });
        html.push('</tbody></table>');
        preview.innerHTML = html.join('');
        preview.querySelectorAll('tr[data-idx]').forEach(function (tr) {
          var i = parseInt(tr.getAttribute('data-idx'), 10);
          tr.querySelectorAll('input').forEach(function (inp) {
            inp.addEventListener('change', function () {
              var field = inp.getAttribute('data-field');
              if (field === 'target_tss') parsedRows[i].target_tss = parseFloat(inp.value, 10);
              else parsedRows[i][field] = inp.value;
            });
          });
        });
      }

      if (photoInput) {
        photoInput.onchange = function () {
          var file = photoInput.files && photoInput.files[0];
          if (!file || !photoCaps || !photoCaps.vision_enabled) return;
          var fd = new FormData();
          fd.append('file', file);
          fetch('/api/plan/coach-week-import/parse-photo?week_start=' + encodeURIComponent(data.week_start), {
            method: 'POST',
            credentials: 'include',
            body: fd,
          })
            .then(function (r) { return r.json().then(function (b) { return { ok: r.ok, body: b }; }); })
            .then(function (res) {
              if (!res.ok && !res.body.rows) {
                if (photoHint) photoHint.textContent = res.body.message || 'Photo import unavailable.';
                return;
              }
              renderPreview(res.body);
            });
        };
      }
      if (parseBtn) {
        parseBtn.onclick = function () {
          fetch('/api/plan/coach-week-import/parse', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ week_start: data.week_start, text: text ? text.value : '' }),
          }).then(function (r) {
            if (!r.ok) throw new Error('Could not parse coach week. Try again.');
            return r.json();
          }).then(renderPreview).catch(function (e) {
            if (preview) preview.innerHTML = '<p class="rv-subtitle" role="alert">' + esc(e.message || 'Could not parse coach week.') + '</p>';
            toast(e.message || 'Could not parse coach week');
          });
        };
      }
      if (commitBtn) {
        commitBtn.onclick = function () {
          fetch('/api/plan/coach-week-import/commit?return=sections', {
            method: 'POST',
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ week_start: data.week_start, rows: parsedRows }),
          }).then(function (r) {
            if (!r.ok) return r.json().then(function (d) { throw d; });
            return r.json();
          }).then(function (json) {
            close();
            applyReturned(json);
          }).catch(function () { toast('Import blocked — fix unparsed rows.'); });
        };
      }
    }

    function shiftWeek(days) {
      var ac = window.AppCommon || {};
      state.weekStart = ac.addDaysISO ? ac.addDaysISO(state.weekStart, days) : state.weekStart;
      if (state.onWeekChanged) state.onWeekChanged(state.weekStart);
      refresh();
    }

    function showBoardError(msg) {
      var boardHost = document.getElementById('v2-plan-week-board') || host;
      boardHost.innerHTML =
        '<div class="rv-card rv-plan-section-error" role="alert">' +
        '<p class="rv-subtitle">' + esc(msg) + '</p>' +
        '<button type="button" class="rv-btn rv-btn--secondary" id="v2-board-retry">Retry</button></div>';
      var btn = boardHost.querySelector('#v2-board-retry');
      if (btn) btn.onclick = refresh;
    }

    function clearRefreshing() {
      host.classList.remove("is-refreshing");
      host.removeAttribute("aria-busy");
    }
    function refresh() {
      return load().then(function (data) {
        clearRefreshing();
        if (!data) return;
        /* #2331: a 304 ({_notModified}) or any payload without a board must never reach render() (no days).
           Fall back to the last painted board, else force a fresh fetch once. */
        if (data.board && data.board.days) {
          applyPayload(data);
        } else if (data.days) {
          render(data);
        } else if (data._notModified && state.data && state.data.days && state.data.week_start === state.weekStart) {
          render(state.data);
        } else {
          showBoardError(friendlyBoardError());
        }
      }).catch(function (e) {
        clearRefreshing();
        showBoardError(e.message || friendlyBoardError());
      });
    }

    host._applyWeek = applyPayload;
    host._applyWeekLoad = applyWeekLoad;

    function applyReturned(payload) {
      if (payload && (payload.board || payload.week_load || payload.road_column || payload.warnings)) {
        if (window.V2TrainingPlan && window.V2TrainingPlan.applyMutation) {
          window.V2TrainingPlan.applyMutation(payload);
          return;
        }
        applyPayload(payload);
        return;
      }
      refresh();
    }

    function patchMove(id, targetDate, confirmWarnings, cb) {
      csrfFetch('/api/planned-sessions/' + encodeURIComponent(id) + '?return=sections', {
        method: 'PATCH',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ planned_date: targetDate, confirm_warnings: !!confirmWarnings }),
      }).then(function (r) { return r.json().then(function (b) { return { status: r.status, body: b }; }, function () { return { status: r.status, body: {} }; }); })
        .then(cb).catch(function () { cb({ status: 0, body: {} }); });
    }

    function errMsg(body, fallback) {
      var d = body && body.detail;
      if (typeof d === 'string') return d;
      if (d && d.plan_rules && d.plan_rules[0] && d.plan_rules[0].message) return d.plan_rules[0].message;
      return fallback;
    }

    function refreshAfterMove(payload) {
      if (window.V2TrainingPlan && window.V2TrainingPlan.weekCacheInvalidate) window.V2TrainingPlan.weekCacheInvalidate(state.weekStart);
      applyReturned(payload);
      // The Log calendar listens for this and reloads its month without a page reload.
      document.dispatchEvent(new CustomEvent('plan:changed', { detail: { weekStart: state.weekStart } }));
    }

    /* One PATCH moves a planned or draft card; a draft stays a draft. Undo patches it back. */
    function applyMove(id, targetDate, fromDate, quiet) {
      var D = window.V2PlanWeekDrag;
      var sess = D.findSession ? D.findSession(state.data || {}, id) : null;
      var cardEl = document.querySelector('.wk-board .sc[data-planned-id="' + id + '"]');
      var O = window.OptimisticUI;
      var failBody = null;
      if (cardEl) { cardEl.classList.add('opt-ghost', 'opt-inflight'); }
      function cleanup(failed) {
        if (!cardEl) { if (failed) revertMove(); return; }
        cardEl.classList.remove('opt-inflight');
        if (failed) { cardEl.classList.remove('opt-ghost'); revertMove(); }
      }
      function revertMove() {
        if (cardEl && !O.reduced()) { cardEl.classList.add('opt-shake'); window.setTimeout(function () { cardEl.classList.remove('opt-shake'); }, 400); }
        toast(errMsg(failBody, 'Could not move session'));
        if (window.V2Toast) window.V2Toast.show(errMsg(failBody, 'Could not move session'), { actionLabel: 'Retry', ms: 8000, onAction: function () { applyMove(id, targetDate, fromDate, quiet); } });
        refresh();
      }
      function doPatch(confirm, reason) {
        patchMove(id, targetDate, confirm, function (res) {
          if (res.status === 409 && res.body && res.body.detail && res.body.detail.needs_confirm && !confirm) {
            // The drop preview already showed the warning; move now and put the reason in the toast.
            doPatch(true, errMsg(res.body, ''));
            return;
          }
          if (res.status >= 400 || !res.status) {
            failBody = res.body;
            cleanup(true);
            return;
          }
          cleanup(false);
          state.settleId = id;
          refreshAfterMove(res.body);
          if (quiet) return;
          var name = (sess && sess.name) || 'session';
          var msg = 'Moved ' + name + ' to ' + D.fmtDay(targetDate) + (reason ? ' — ' + reason : '');
          if (window.V2Toast && fromDate) {
            window.V2Toast.show(msg, { actionLabel: 'Undo', ms: 8000, onAction: function () { applyMove(id, fromDate, targetDate, true); } });
          } else toast(msg);
        });
      }
      doPatch(false, '');
    }

    function refuseDrop() { toast("Race days can't take another session."); }

    function cardAct(name, el, extra) {
      var pid = el.getAttribute('data-planned-id');
      var wid = el.getAttribute('data-workout-id');
      var date = el.getAttribute('data-date');
      var ctx = { weekStart: state.data ? state.data.week_start : state.weekStart, onSaved: afterSave };
      if (name === 'open') window.SessionCard.open(el, ctx);
      else if (name === 'edit') {
        if (window.V2SessionEditor && window.V2SessionEditor.openPlanned) {
          window.V2SessionEditor.openPlanned({ sessionId: pid, plannedDate: date, weekStart: ctx.weekStart, onSaved: function () { state.pulseId = pid; afterSave(); } });
        } else toast('Session editor did not load. Refresh and try again.');
      } else if (name === 'move-to') applyMove(pid, extra.date, date);
      else if (name === 'duplicate') {
        cardCall(el, 'opt-pulse', function () {
          return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/duplicate', {
            method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: '{}',
          }).then(function (r) { if (!r.ok) throw new Error('dup'); return r; });
        }, function () { toast('Duplicated'); afterSave(); }, 'Could not duplicate session');
      } else if (name === 'skip') {
        cardCall(el, 'opt-skip', function () {
          return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/skip', {
            method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: '{}',
          }).then(function (r) { if (!r.ok) throw new Error('skip'); return r; });
        }, function () {
          afterSave();
          if (window.V2Toast) window.V2Toast.show('Skipped ' + (el.querySelector('.sc-name') ? el.querySelector('.sc-name').textContent : 'session'), {
            actionLabel: 'Undo', ms: 8000,
            onAction: function () { csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/unskip', { method: 'POST', credentials: 'same-origin' }).then(afterSave); },
          });
        }, 'Could not skip session');
      } else if (name === 'delete' || name === 'discard') {
        draftCall('/api/planned-sessions/' + encodeURIComponent(pid), 'DELETE', null, el, null, 'opt-fadeout');
      } else if (name === 'keep') draftCall('/api/plan/drafts/' + encodeURIComponent(pid) + '/accept', 'POST', {}, el, null, 'opt-keep');
      else if ((name === 'retype' || name === 'unlink') && wid) {
        if (name === 'unlink' && pid) {
          cardCall(el, null, function () {
            return csrfFetch('/api/planned-sessions/' + encodeURIComponent(pid) + '/unmatch', { method: 'POST', credentials: 'same-origin' })
              .then(function (r) { if (!r.ok) throw new Error('unlink'); return r; });
          }, function () { afterSave(); }, 'Could not unlink session');
        } else window.SessionCard.open(el, ctx);
      }
    }

    function bindDnD(host, data) {
      window.V2PlanWeekDrag.bind(host, {
        data: function () { return state.data || data; },
        weekLoad: function () { return state.lastWl; },
        move: function (id, date, isDraft, from) { applyMove(id, date, from); },
        refuse: refuseDrop,
      });
      window.V2PlanWeekCardMenu.bind(host, { data: function () { return state.data || data; }, act: cardAct });
    }

    if (options.initial && options.initial.board) {
      applyPayload(options.initial);
    } else if (!options.skipInitialFetch) {
      refresh();
    }
    if (!host._onLogRefresh) {
      var logTimer = 0;
      host._onLogRefresh = function () {
        clearTimeout(logTimer);
        logTimer = setTimeout(function () {
          host.classList.add("is-refreshing");
          host.setAttribute("aria-busy", "true");
          afterSave();
        }, 80);
      };
      window.addEventListener("v2:log-refresh", host._onLogRefresh);
      window.addEventListener("review:changed", host._onLogRefresh); // #2350
    }
  }

  window.V2PlanWeekBoard = { mount: mount, _test: { headerHtml: headerHtml, boardHtml: boardHtml, bindPainNotice: bindPainNotice, nextWeekHtml: nextWeekHtml } };
})();
;/* --- /js/weekly-targets-card.js --- */
/* V-3 Weekly targets card (Home + top of the Week board in base weeks).
   Renders the weekly_targets payload as given (owner: backend/services/weekly_targets.py). No maths here. */
(function (global) {
  "use strict";
  function esc(s) { return global.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); }
  function fmt(k, v) { return v == null ? "–" : (k === "km" ? Number(v).toFixed(1) : String(v)); }
  function line(it) {
    var bar = it.key === "z2_minutes"
      ? '<div class="wt-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + esc(it.pct || 0) + '"><i style="width:' + esc(it.pct || 0) + '%"></i></div>' : "";
    return '<div class="wt-line' + (it.met ? " wt-met" : "") + '" data-wt="' + esc(it.key) + '">' +
      '<span class="wt-k">' + (it.met ? "✓ " : "") + esc(it.label) + "</span>" +
      '<span class="wt-v"><b>' + esc(fmt(it.key, it.done)) + "</b> / " + esc(fmt(it.key, it.target)) + "</span>" + bar + "</div>";
  }
  function mix(m) {
    if (!m || !m.target) return "";
    var has = (m.z1 + m.z2 + m.z3) > 0;
    return '<div class="wt-line wt-mix" data-wt="intensity"><span class="wt-k">Intensity mix</span><span class="wt-v"><b>' +
      (has ? esc(m.z1 + " / " + m.z2 + " / " + m.z3) : "–") + "</b> vs " + esc(m.target.z1 + " / " + m.target.z2 + " / " + m.target.z3) + "</span></div>";
  }
  function html(w) {
    if (!w || !w.items) return "";
    var head = esc(w.label || "Base") + (w.week_no ? " · week " + esc(w.week_no) + (w.weeks_total ? " of " + esc(w.weeks_total) : "") : "");
    return '<section class="wt-card" data-weekly-targets aria-label="Weekly targets"><div class="wt-head"><span class="wt-title">Weekly targets</span><span class="wt-sub">' +
      head + "</span></div>" + w.items.map(line).join("") + mix(w.intensity) + "</section>";
  }
  function render(host, w) {
    if (!host) return;
    var h = html(w);
    host.innerHTML = h;
    host.hidden = !h;
  }
  global.WeeklyTargetsCard = { html: html, render: render };
})(window);
;/* --- /js/v2-training-plan.js --- */
(function () {
  'use strict';

  var esc = window.AppCommon ? window.AppCommon.escapeHtml.bind(window.AppCommon) : function (s) { return String(s); };

  var MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  var WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

  function isoParts(iso) {
    var p = String(iso || '').slice(0, 10).split('-');
    return { y: parseInt(p[0], 10), m: parseInt(p[1], 10), d: parseInt(p[2], 10) };
  }

  function fmtDayMon(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso || '';
    return p.d + ' ' + MONTHS_SHORT[p.m - 1];
  }

  function fmtNextUpDate(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso || '';
    var t = Date.UTC(p.y, p.m - 1, p.d);
    var wd = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][new Date(t).getUTCDay()];
    return wd + ' ' + p.d + ' ' + MONTHS_SHORT[p.m - 1];
  }

  function fmtHeaderDate(iso) {
    var p = isoParts(iso);
    if (!p.m) return iso || '';
    var t = Date.UTC(p.y, p.m - 1, p.d);
    var wd = WEEKDAYS[new Date(t).getUTCDay()];
    return wd + ', ' + p.d + ' ' + MONTHS_LONG[p.m - 1];
  }

  function daysBetween(a, b) {
    var pa = isoParts(a);
    var pb = isoParts(b);
    return Math.round((Date.UTC(pb.y, pb.m - 1, pb.d) - Date.UTC(pa.y, pa.m - 1, pa.d)) / 86400000);
  }

  function fmtWeekOf(start, end) {
    var a = isoParts(start);
    var b = isoParts(end || start);
    if (!a.m) return start;
    if (a.m === b.m) return a.d + ' – ' + b.d + ' ' + MONTHS_SHORT[a.m - 1];
    return a.d + ' ' + MONTHS_SHORT[a.m - 1] + ' – ' + b.d + ' ' + MONTHS_SHORT[b.m - 1];
  }

  function phaseName(phase) {
    return String(phase || '').replace(/_/g, ' ').replace(/\b\w/g, function (c) { return c.toUpperCase(); });
  }

  function phasePillStyle(phase) {
    var p = String(phase || '').toLowerCase();
    if (p === 'peak_hold' || p === 'peak') return 'background:#e3eaf8;color:#1f3b8a';
    if (p === 'taper' || p === 'mini-taper' || p === 'mini_taper') return 'background:#fff4d8;color:#6b4408';
    if (p === 'race_week' || p.indexOf('race') >= 0) return 'background:#fde8e8;color:#7a1a1a';
    if (p === 'recover') return 'background:#e6f6ec;color:#2d5e10';
    if (p === 'rebuild') return 'background:#eef2fb;color:#33405e';
    return 'background:#eef2fb;color:#33405e';
  }

  // v3: Baseline × Factor formula (rv-plan-formula-grid) lives on Season, not Week.
  // Legacy bookmark href="/v2/settings/plan" (plan settings drawer is on Season).

  function emptyPlanCard(host, label, message) {
    host.innerHTML =
      '<div class="rv-plan-road-head"><div><h2 class="rv-label">' + esc(label) + '</h2>' +
      '<p class="rv-chart-sub">' + esc(message) + '</p></div>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-plan-setup>Add an A race</button></div>';
  }

  function renderCompactNoRace(host, wl) {
    var logged = Math.round((wl && wl.logged_tss) || 0);
    var planned = Math.round((wl && wl.planned_tss) || 0);
    var target = Math.round((wl && wl.target_tss) || 0);
    var total = logged + planned;
    host.innerHTML =
      '<div class="rv-plan-road-head rv-plan-compact-load"><div><h2 class="rv-label">This week</h2>' +
      '<p class="rv-chart-sub">' + esc(String(total)) + ' / ' + esc(String(target)) +
      ' TSS · vs your 28-day average</p></div>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-plan-setup>Add an A race</button></div>';
  }

  function friendlySectionError(r) {
    if (!r) return 'Could not load this section. Check your connection.';
    if (r.status === 401 || r.status === 403) return 'Session expired — refresh and try again.';
    return 'Could not load this section. Try again.';
  }

  function sectionError(host, title, message, onRetry) {
    if (!host) return;
    // Real error goes to the console; users only ever see a plain message.
    if (message && typeof console !== 'undefined') console.error('[training-plan] ' + title + ':', message);
    message = 'This section could not load';
    host.innerHTML =
      '<div class="rv-card rv-plan-section-error" role="alert">' +
      '<p class="rv-subtitle"><strong>' + esc(title) + '</strong> — ' + esc(message) + '</p>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-section-retry>Retry</button></div>';
    var btn = host.querySelector('[data-section-retry]');
    if (btn && onRetry) btn.onclick = onRetry;
  }

  function readOkJson(r) {
    if (r.status === 204) return null;
    if (!r.ok) throw new Error(friendlySectionError(r));
    return r.json();
  }

  function patchRoadColumn(col) {
    var host = document.getElementById('v2-plan-road');
    if (!host || !col || !host._roadData || !host._roadData.columns) return;
    host._roadData.columns = host._roadData.columns.map(function (c) {
      return c.week_start === col.week_start ? col : c;
    });
    renderRoadChart(host._roadData, host, host._weekLoad);
  }

  // T-5: "Built from your check-in: …" / "Check-in not done · draft used defaults" (text built in Python).
  function renderCheckinLine(data) {
    var host = document.getElementById('v3-checkin-line');
    if (!host || !data || data.checkin_line === undefined) return;
    var l = data.checkin_line;
    host.hidden = !l;
    host.textContent = l ? l.text : '';
    host.setAttribute('data-kind', l ? l.kind : '');
  }

  // V-3: weekly targets card in base weeks (payload built in Python; null outside base weeks).
  function renderWeeklyTargets(data) {
    if (!data || data.weekly_targets === undefined || !window.WeeklyTargetsCard) return;
    window.WeeklyTargetsCard.render(document.getElementById('v3-weekly-targets'), data.weekly_targets);
  }

  // V-4: "Maintenance week" on peak / taper / race weeks when the weight guard is on (flag built in Python).
  function renderMaintenance(data) {
    var host = document.getElementById('v3-maintenance-week');
    if (!host || !data || data.maintenance_week === undefined) return;
    host.hidden = !data.maintenance_week;
    host.textContent = data.maintenance_week ? 'Maintenance week · no deficit' : '';
  }

  function applyMutation(payload) {
    if (!payload) return;
    var road = document.getElementById('v2-plan-road');
    var warnHost = document.getElementById('v2-plan-warnings');
    var board = document.getElementById('v2-plan-week-board');
    if (payload.road_column) patchRoadColumn(payload.road_column);
    if (payload.week_load !== undefined && road) road._weekLoad = payload.week_load;
    if (payload.warnings !== undefined) renderWarnings(warnHost, payload.warnings);
    if (board && board._applyWeek) board._applyWeek(payload);
    var ws = (payload.board && payload.board.week_start)
      || (payload.week_load && payload.week_load.week_start);
    if (window.V2TrainingPlan.weekCacheInvalidate) {
      window.V2TrainingPlan.weekCacheInvalidate(ws);
    }
    if (window.V2TrainingPlan.weekCachePut && (payload.board || payload.week_load)) {
      window.V2TrainingPlan.weekCachePut(ws, payload);
    }
  }

  function renderRoadChart(data, host, wl) {
    if (!host) return;
    host._roadData = data;
    if (wl) host._weekLoad = wl;
    if (data && data.mode === 'generic' && !(data.columns && data.columns.length)) {
      renderCompactNoRace(host, wl || host._weekLoad);
      return;
    }
    if (!data || !data.columns || !data.columns.length) {
      emptyPlanCard(host, 'Road to race', 'Add a planned A race to see the load plan.');
      return;
    }
    var cols = data.columns;
    var generic = data.mode === 'generic';
    var settings = Object.assign({}, data.defaults || {}, data.settings || {});
    var maxT = 1;
    cols.forEach(function (c) {
      maxT = Math.max(
        maxT,
        c.target_tss || 0,
        c.actual_tss || 0,
        (c.planned_tss || 0) + (c.actual_tss || 0) + (c.race_tss || 0)
      );
    });
    var BOX = 230;
    var PLOT = BOX * 0.88;
    var label = generic ? 'Road to race' : ('Road to ' + (data.race_name || 'race'));
    var chronic = data.chronic_baseline != null ? Math.round(data.chronic_baseline) : null;
    var title;
    var subLine = '';
    if (generic) {
      title = chronic != null
        ? ('Recent load · ' + chronic + ' TSS/wk reference')
        : 'Recent load';
      subLine = '<p class="rv-subtitle">28-day chronic</p>';
    } else {
      title = 'Load plan · ' + fmtDayMon(data.block_start) + ' → ' + fmtDayMon(data.race_date);
    }
    var peakTss = 0;
    var holdWeeks = 0;
    cols.forEach(function (c) {
      if (String(c.phase || '') === 'peak_hold') {
        holdWeeks += 1;
        if ((c.target_tss || 0) > peakTss) peakTss = c.target_tss;
      }
    });
    var tiles = [];
    if (!generic && data.race_name) {
      var weeksOut = Math.max(0, Math.round(daysBetween(
        (window.AppCommon && window.AppCommon.todayISO ? window.AppCommon.todayISO() : cols[0].week_start),
        data.race_date
      ) / 7));
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">A race</span><strong>' + esc(data.race_name) + ' · ' + esc(fmtDayMon(data.race_date)) + '</strong></div>');
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">To A race</span><strong>' + weeksOut + ' weeks</strong></div>');
      var bRace = data.b_race_name || (settings.b_race && settings.b_race.name) || '';
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">B race in block</span><strong>' +
        (bRace ? esc(bRace) : 'None') + '</strong></div>');
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">Ramp</span><strong>' +
        (settings.ramp_pct != null ? ('+' + Math.round(Number(settings.ramp_pct) * 100) + '% a week') : '—') +
        '</strong></div>');
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">Peak</span><strong>' +
        (holdWeeks
          ? (holdWeeks + ' week' + (holdWeeks === 1 ? '' : 's') + (peakTss ? ' · ' + Math.round(peakTss) + ' TSS' : ''))
          : '—') +
        '</strong></div>');
      var taper = settings.taper_factors || [];
      var taperLabel = '—';
      if (taper.length) {
        var t0 = Math.round(Number(taper[0]) * 100);
        var t1 = Math.round(Number(taper[taper.length - 1]) * 100);
        taperLabel = taper.length + ' week' + (taper.length === 1 ? '' : 's') + ' · ' + t0 + '% → ' + t1 + '%';
      }
      tiles.push('<div class="rv-plan-tile"><span class="rv-chart-sub">Taper</span><strong>' + taperLabel + '</strong></div>');
    }

    function valBottom(h) {
      return Math.min(h + 4, BOX - 16);
    }

    var bars = cols.map(function (c) {
      var tgt = c.target_tss || 0;
      var act = c.actual_tss || 0;
      var planned = c.planned_tss || 0;
      var race = c.race_tss || 0;
      var tgtH = tgt ? Math.max(8, (tgt / maxT) * PLOT) : 0;
      var actH = act ? Math.max(4, (act / maxT) * PLOT) : 0;
      var plH = planned ? Math.max(4, (planned / maxT) * PLOT) : 0;
      var raceH = race ? Math.max(4, (race / maxT) * PLOT) : 0;
      var isCur = c.state === 'current';
      var isRace = (c.race_items && c.race_items.length) || race;
      var tgtCls = 'rv-road-tgt';
      if (isRace) tgtCls += ' rv-road-tgt--race';
      else if (!generic && String(c.phase || '').indexOf('race') >= 0) tgtCls += ' rv-road-tgt--a-race';
      else if (c.state === 'future') tgtCls += ' rv-road-tgt--future';
      var inner = tgtH ? '<div class="' + tgtCls + '" style="height:' + tgtH + 'px"></div>' : '';
      if (c.state === 'done' && actH) {
        inner += '<div class="rv-road-act' + (c.over_target ? ' rv-road-act--over' : '') + '" style="height:' + actH + 'px"></div>';
      } else if (c.state !== 'done') {
        if (plH) inner += '<div class="rv-road-act rv-road-act--planned" style="height:' + plH + 'px"></div>';
        if (raceH) inner += '<div class="rv-road-act rv-road-act--race" style="height:' + raceH + 'px;bottom:' + plH + 'px"></div>';
      }
      var val = '';
      if (c.state === 'done' && act) {
        var delta = tgt ? Math.round(act - tgt) : 0;
        val = c.over_target && delta
          ? '<span class="rv-road-val rv-road-val--over" style="bottom:' + valBottom(actH) + 'px">' + Math.round(act) + ' · +' + delta + '</span>'
          : '<span class="rv-road-val" style="bottom:' + valBottom(actH) + 'px">' + Math.round(act) + '</span>';
      } else if (tgt) {
        var extra = race ? ' + race' : '';
        val = '<span class="rv-road-val" style="bottom:' + valBottom(Math.max(tgtH, plH + raceH)) + 'px">' + Math.round(planned || tgt) + extra + '</span>';
      }
      var call = '';
      if (c.race_items && c.race_items[0] && c.race_items[0].label) {
        call = '<span class="rv-road-call">' + esc(c.race_items[0].label) + '</span>';
      }
      return (
        '<div class="rv-road-col">' +
        '<div class="rv-road-box">' + inner + val + call + '</div>' +
        '<span class="rv-road-x' + (isCur ? ' is-current' : '') + '">' + esc(fmtDayMon(c.week_start)) + '</span></div>'
      );
    }).join('');

    var phaseHtml = '';
    if (!generic) {
      var phaseSpans = [];
      var i = 0;
      while (i < cols.length) {
        var ph = cols[i].phase || '';
        var j = i + 1;
        while (j < cols.length && (cols[j].phase || '') === ph) j += 1;
        if (ph) {
          phaseSpans.push(
            '<div class="rv-road-phase" style="grid-column: span ' + (j - i) + ';' + phasePillStyle(ph) + '">' +
            esc(phaseName(ph).toUpperCase()) + '</div>'
          );
        } else {
          phaseSpans.push('<div style="grid-column: span ' + (j - i) + '"></div>');
        }
        i = j;
      }
      if (phaseSpans.length) {
        phaseHtml = '<div class="rv-road-phases" style="grid-template-columns:repeat(' + cols.length + ',minmax(0,1fr))">' + phaseSpans.join('') + '</div>';
      }
    }

    var insight = '';
    (data.phase_overruns || []).forEach(function (ov) {
      insight += phaseName(ov.phase) + ' ran about ' + Math.round(ov.mean_over_pct) + '% over. ';
    });

    var hint = data.plan_hint
      ? '<p class="rv-plan-hint">' + esc(data.plan_hint) + ' <a href="/v2/performance?tab=season">Add an A race</a></p>'
      : '';
    var chip = data.changed_chip
      ? '<span class="rv-chip rv-chip--warn">' + esc(data.changed_chip) + '</span>'
      : '';

    host.innerHTML =
      '<div class="rv-plan-road-head">' +
      '<div class="rv-plan-head-copy"><h2 class="rv-label">' + esc(label) + '</h2>' +
      '<p class="rv-plan-road-title">' + esc(title) + '</p>' + subLine + '</div>' +
      '<div class="rv-plan-head-actions">' + chip +
      '<a href="/v2/performance?tab=season&settings=1" class="rv-plan-settings-link">Season settings</a></div></div>' +
      hint +
      (tiles.length ? '<div class="rv-plan-tiles">' + tiles.join('') + '</div>' : '') +
      '<div class="rv-road-grid" style="grid-template-columns:repeat(' + cols.length + ',minmax(0,1fr))">' + bars + '</div>' +
      phaseHtml +
      '<div class="rv-road-legend">' +
      '<span><i class="rv-road-swatch rv-road-swatch--done"></i>Done, on target</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--over"></i>Done, over target</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--planned"></i>Planned</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--race"></i>Race · estimated TSS</span>' +
      '<span><i class="rv-road-swatch rv-road-swatch--target"></i>Target</span>' +
      (insight ? '<span class="rv-road-insight">' + esc(insight.trim()) + '</span>' : '') +
      '</div>';
  }

  function mountWeekBoard(board, ws, state, fetchWeek) {
    if (!board || !window.V2PlanWeekBoard) return;
    window.V2PlanWeekBoard.mount(board, {
      weekStart: ws,
      onWeekChanged: function (w) { state.ws = w; },
      fetchWeek: fetchWeek,
      skipInitialFetch: true,
    });
  }

  function renderWarnings(host, w) {
    if (!host) return;
    if (!w) {
      host.innerHTML = '';
      host.hidden = true;
      return;
    }
    var parts = [];
    if (w.layout_error) {
      parts.push(
        '<p class="rv-hint--amber" role="alert"><strong>Plan layout</strong> — ' +
        esc(w.layout_error.message) + ' ' + esc(w.layout_error.hint_setting || '') + '</p>'
      );
    }
    (w.clashes || []).forEach(function (c) {
      var moveLabel = c.suggested_date ? 'Move to ' + fmtDayMon(c.suggested_date) : 'Move +1 week';
      parts.push(
        '<div class="rv-plan-callout rv-plan-callout--amber">' +
        '<span><b>' + esc(c.message) + '</b></span>' +
        ' <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-apply-warning="' + esc(c.id) + '">' + esc(moveLabel) + '</button></div>'
      );
    });
    host.innerHTML = parts.length ? parts.join('') : '';
    host.hidden = !parts.length;
    host.querySelectorAll('[data-apply-warning]').forEach(function (btn) {
      btn.onclick = function () {
        fetch('/api/plan/revamp-warnings/apply?return=sections', {
          method: 'POST',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ warning_id: btn.getAttribute('data-apply-warning') }),
        }).then(function (r) {
          if (!r.ok) throw new Error('Could not reschedule. Try again.');
          return r.json();
        }).then(function (json) {
          if (json.board || json.week_load || json.road_column) {
            applyMutation(json);
          } else {
            renderWarnings(host, json);
          }
          if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast('Rescheduled');
        }).catch(function (e) {
          if (window.RevampUI && window.RevampUI.showToast) {
            window.RevampUI.showToast(e.message || 'Could not reschedule.');
          }
        });
      };
    });
  }

  function renderRail(rail, data, warnings, wl) {
    if (!rail) return;
    var railData = data || {};
    var next = railData.next_up || [];
    var nextHtml = '<p class="rv-subtitle">No upcoming session in the next few days.</p>';
    function kindBar(it) {
      var kind = String((it && (it.kind || it.session_type)) || '').toLowerCase();
      if (kind.indexOf('race') >= 0) return '#c9d400';
      if (kind.indexOf('quality') >= 0) return '#fca5a5';
      if (kind === 'run') return '#86efac';
      return '#c4b5fd';
    }
    if (next.length) {
      var it = next[0];
      nextHtml =
        '<span class="rv-plan-next-bar" style="background:' + kindBar(it) + '"></span>' +
        '<div><p class="rv-plan-next-title">' + esc(it.name || it.title || 'Session') + '</p>' +
        '<p class="rv-subtitle">' + esc(fmtNextUpDate(it.date || it.planned_date || '')) + '</p></div>';
    }
    var ruleRows = [];
    if (wl && wl.mode === 'generic') {
      ruleRows.push('<p class="rv-subtitle">No A race on <a href="/v2/performance?tab=season">Season</a> yet — weekly targets come from there.</p>');
    } else {
      ruleRows.push(
        '<div class="rv-rule-row"><span class="rv-rule-state rv-rule-state--ok">OK</span>' +
        '<span>Weekly training target excludes race-day load when a race is on the plan.</span></div>'
      );
      ((warnings && warnings.clashes) || []).forEach(function (c) {
        ruleRows.push(
          '<div class="rv-rule-row"><span class="rv-rule-state rv-rule-state--warn">WARN</span>' +
          '<span>' + esc(c.message) + '</span></div>'
        );
      });
      if (warnings && warnings.layout_error) {
        ruleRows.push(
          '<div class="rv-rule-row"><span class="rv-rule-state rv-rule-state--block">BLOCK</span>' +
          '<span>' + esc(warnings.layout_error.message || 'Plan layout blocked') + '</span></div>'
        );
      }
    }
    var axis = railData.focus_label;
    var perf = axis
      ? ('<section class="rv-card rv-stack rv-plan-rail-card"><div class="rv-row"><span class="rv-label">From Performance</span>' +
        '<a href="/v2/performance" class="rv-plan-settings-link">Why</a></div>' +
        '<p class="rv-subtitle">Most room to grow: <strong>' + esc(axis) + '</strong>.</p></section>')
      : '';
    rail.innerHTML = perf;
    rail.hidden = !perf;
    var re = document.getElementById('v2-rail-reimport');
    if (re) {
      re.onclick = function (ev) {
        ev.preventDefault();
        var open = document.getElementById('v2-coach-import-open');
        if (open) open.click();
      };
    }
  }

  function renderUpcomingSubtitle(races) {
    var sub = document.getElementById('rv-training-subtitle');
    if (!sub) return;
    var ac = window.AppCommon || {};
    var today = ac.todayISO ? ac.todayISO() : new Date().toISOString().slice(0, 10);
    // #2381: the subtitle is the shared page frame (date + phase); race names live in race cards.
  }

  function init() {
    var road = document.getElementById('v2-plan-road');
    var board = document.getElementById('v2-plan-week-board');
    var shell = document.getElementById('v2-plan-shell');
    var ac = window.AppCommon || {};
    var anchor = ac.nowBangkok ? ac.nowBangkok() : new Date();
    var dow = anchor.getDay();
    var monOffset = dow === 0 ? -6 : 1 - dow;
    var qWeek = new URLSearchParams(location.search).get('week');
    var startIso = ac.todayISO ? ac.todayISO() : new Date().toISOString().slice(0, 10);
    if (qWeek && /^\d{4}-\d{2}-\d{2}$/.test(qWeek)) startIso = qWeek;
    var qDate = startIso.split('-');
    var qDow = qDate.length === 3 ? new Date(Date.UTC(+qDate[0], +qDate[1] - 1, +qDate[2])).getUTCDay() : dow;
    var qOff = qDow === 0 ? -6 : 1 - qDow;
    var state = { ws: ac.addDaysISO ? ac.addDaysISO(startIso, qWeek ? qOff : monOffset) : startIso };

    renderUpcomingSubtitle([]);

    if (window.V2SyncToolbar) {
      window.V2SyncToolbar.mount(document.getElementById('v2-sync-toolbar'), {});
    }

    var warnHost = document.getElementById('v2-plan-warnings');
    var rail = document.getElementById('v2-plan-rail');

    var weekCache = {};
    var prefetchOnce = false;

    function cachePut(ws, data) {
      if (!ws || !data) return;
      weekCache[ws] = { board: data.board, week_load: data.week_load, checkin_line: data.checkin_line, weekly_targets: data.weekly_targets, maintenance_week: data.maintenance_week };
    }
    function cacheGet(ws) {
      return weekCache[ws] || null;
    }
    function cacheInvalidate(ws) {
      if (ws) delete weekCache[ws];
      else weekCache = {};
    }
    window.V2TrainingPlan.weekCachePut = cachePut;
    window.V2TrainingPlan.weekCacheInvalidate = cacheInvalidate;

    var etags = {};
    var bodies = {};
    function fetchWeek(ws, sections) {
      var q = '/api/plan/revamp-week?week_start=' + encodeURIComponent(ws);
      if (sections) q += '&sections=' + encodeURIComponent(sections);
      if (window.V2TrainingPlan && window.V2TrainingPlan.showSkipped) q += '&include_skipped=1';
      var headers = {};
      if (etags[q]) headers['If-None-Match'] = etags[q];
      return fetch(q, { credentials: 'include', headers: headers }).then(function (r) {
        var tag = r.headers.get('ETag');
        if (tag) etags[q] = tag;
        if (r.status === 304) return bodies[q] || { _notModified: true };  // #2331: the last body for this URL, never a bare marker
        return readOkJson(r).then(function (b) { bodies[q] = b; return b; });
      });
    }

    function applyPage(data) {
      if (!data) return;
      if (data.week_load !== undefined && road) road._weekLoad = data.week_load;
      if (data.road !== undefined) renderRoadChart(data.road, road, data.week_load);
      if (data.warnings !== undefined) renderWarnings(warnHost, data.warnings);
      if (data.rail !== undefined) renderRail(rail, data.rail, data.warnings, data.week_load);
      if (data.upcoming_races !== undefined) renderUpcomingSubtitle(data.upcoming_races);
      if (board && board._applyWeek) board._applyWeek(data);
      renderCheckinLine(data);
      renderWeeklyTargets(data); renderMaintenance(data);
    }

    function navFetch(ws, sections) {
      var cached = cacheGet(ws);
      var req = fetchWeek(ws, sections || 'board,week_load').then(function (data) {
        if (data && data._notModified) return cached || data;
        cachePut(ws, data);
        if (cached && board && board._applyWeek && state.ws === ws) board._applyWeek(data);
        if (state.ws === ws) { renderCheckinLine(data); renderWeeklyTargets(data); renderMaintenance(data); }
        return data;
      });
      if (cached) {
        return Promise.resolve(cached);
      }
      return req;
    }

    function prefetchAdj(ws) {
      if (prefetchOnce) return;
      prefetchOnce = true;
      var idle = window.requestIdleCallback || function (cb) { setTimeout(cb, 1); };
      idle(function () {
        var prev = ac.addDaysISO ? ac.addDaysISO(ws, -7) : ws;
        var next = ac.addDaysISO ? ac.addDaysISO(ws, 7) : ws;
        [prev, next].forEach(function (w) {
          if (w && !cacheGet(w)) {
            fetchWeek(w, 'board,week_load').then(function (d) { cachePut(w, d); });
          }
        });
      });
    }

    function loadAll() {
      return fetchWeek(state.ws).then(function (data) {
        if (data && data._notModified) return;
        cachePut(state.ws, data);
        applyPage(data);
        prefetchAdj(state.ws);
      }).catch(function (e) {
        var msg = e.message || friendlySectionError();
        sectionError(road, 'Road to race', msg, loadAll);
        if (warnHost) {
          warnHost.hidden = false;
          sectionError(warnHost, 'Warnings', msg, loadAll);
        }
        sectionError(rail, 'Sidebar', msg, loadAll);
      });
    }

    mountWeekBoard(board, state.ws, state, navFetch);
    window.V2TrainingPlan.reload = loadAll;
    // #2081: Show skipped toggle (off by default) — drop cached weeks and refetch.
    window.V2TrainingPlan.setShowSkipped = function (on) {
      window.V2TrainingPlan.showSkipped = !!on;
      weekCache = {};
      etags = {};
      return loadAll();
    };
    loadAll();
  }

  window.V2TrainingPlan = {
    renderRoadChart: renderRoadChart,
    renderWarnings: renderWarnings,
    renderRail: renderRail,
    sectionError: sectionError,
    applyMutation: applyMutation,
    patchRoadColumn: patchRoadColumn,
  };

  document.addEventListener('DOMContentLoaded', init);
})();
//# sourceMappingURL=week-bundle.js.map
