(function () {
  /* ---- HTML escaping (XSS guard for user/API strings in innerHTML) ---- */
  // Delegates to the shared escaper (issue #1603). The local copies
  // disagreed about the apostrophe, so identical content was safe on
  // some pages and attribute-injectable on others.
  function esc(s) {
    return window.AppCommon.escapeHtml(s);
  }

  /* ---- Greeting ---- */

  function getGreetingPrefix() {
    var h = new Date().getHours();
    if (h < 12) return 'Good morning';
    if (h < 17) return 'Good afternoon';
    return 'Good evening';
  }

  function formatDateSubtitle() {
    var d = window.AppCommon.nowBangkok();
    var days = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
    var months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return days[d.getDay()] + ', ' + d.getDate() + ' ' + months[d.getMonth()];
  }

  function setGreetingText(name) {
    var el = document.getElementById('greeting-text');
    if (!el) return;
    el.textContent = getGreetingPrefix() + (name ? ', ' + name : '');
  }

  function setGreetingDate() {
    var el = document.getElementById('greeting-date');
    if (el) el.textContent = formatDateSubtitle();
  }

  function setNavAvatar(name) {
    var el = document.getElementById('nav-avatar');
    if (el && name) el.textContent = name.charAt(0).toUpperCase();
  }

  /* ---- Readiness card helpers ---- */

  // Returns today's date string (YYYY-MM-DD) in Asia/Bangkok timezone.
  function bangkokTodayStr() {
    return window.AppCommon.todayISO();
  }

  /* Recent workouts are rendered by home-readiness-training-sleep.js's
     renderRecentWorkoutsCard, into #home-recent-workouts-card (bottom of the
     right column — the top of that column is #home-next-up's Today's session
     card via HomeTodaySession). home.js passes summary.recent_workouts in via
     HomeRTS.render(summary, userId); it no longer fills the section here. */

  /* ---- Deep links (#log-metrics, #weight) from checklist / habits ---- */

  function _openLogMetricsPanel(focusFieldId) {
    var row = document.getElementById('row-log');
    if (!row) return;
    row.hidden = false;
    row.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (focusFieldId) {
      var input = document.getElementById(focusFieldId);
      if (input && input.focus) {
        setTimeout(function () { input.focus(); }, 300);
      }
    }
  }

  function _handleHomeDeepLink() {
    var hash = (window.location.hash || '').replace('#', '').toLowerCase();
    if (hash === 'log-metrics' || hash === 'metrics') {
      _openLogMetricsPanel('fm-sleep');
    } else if (hash === 'weight' || hash === 'this-morning') {
      var morning = document.getElementById('home-morning');
      if (morning) morning.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }

  window.addEventListener('hashchange', _handleHomeDeepLink);

  /* ---- Fast-log form (issue #394: mobile-optimised daily metrics) ---- */

  var _fastLogUserId = null;
  var _autoSaveTimer = null;
  var _afterMetricsSave = function () {};

  var _FM_STEPPERS = [
    { inputId: 'fm-rhr',    minusId: 'fm-rhr-minus',    plusId: 'fm-rhr-plus',    min: 30,  max: 120,   step: 1   },
    { inputId: 'fm-hrv',    minusId: 'fm-hrv-minus',    plusId: 'fm-hrv-plus',    min: 0,   max: 200,   step: 1   },
    { inputId: 'fm-sleep',  minusId: 'fm-sleep-minus',  plusId: 'fm-sleep-plus',  min: 0,   max: 12,    step: 0.5 },
    { inputId: 'fm-kcal',   minusId: 'fm-kcal-minus',   plusId: 'fm-kcal-plus',   min: 1,   max: 10000, step: 50  },
    { inputId: 'fm-weight', minusId: 'fm-weight-minus', plusId: 'fm-weight-plus', min: 30,  max: 200,   step: 1   },
  ];

  function _fmBuildPayload() {
    var rhr    = document.getElementById('fm-rhr')   ? document.getElementById('fm-rhr').value.trim()   : '';
    var hrv    = document.getElementById('fm-hrv')   ? document.getElementById('fm-hrv').value.trim()   : '';
    var sleep  = document.getElementById('fm-sleep') ? document.getElementById('fm-sleep').value.trim() : '';
    var kcal   = document.getElementById('fm-kcal')  ? document.getElementById('fm-kcal').value.trim()  : '';
    var quality = document.getElementById('fm-sleep-quality-val') ? document.getElementById('fm-sleep-quality-val').value : '';
    var energy = document.getElementById('fm-energy-val') ? document.getElementById('fm-energy-val').value : '';
    var mood   = document.getElementById('fm-mood-val')   ? document.getElementById('fm-mood-val').value   : '';
    var notes  = document.getElementById('fm-notes') ? document.getElementById('fm-notes').value.trim()  : '';

    var payload = {};
    if (rhr     !== '') payload.resting_hr    = parseInt(rhr, 10);
    if (hrv     !== '') payload.hrv           = parseInt(hrv, 10);
    if (sleep   !== '') payload.sleep_hours   = parseFloat(sleep);
    if (kcal    !== '') payload.kcal_intake   = parseInt(kcal, 10);
    if (quality !== '') payload.sleep_quality = parseInt(quality, 10);
    if (energy  !== '') payload.energy        = parseInt(energy, 10);
    if (mood    !== '') payload.mood          = parseInt(mood, 10);
    if (notes   !== '') payload.notes         = notes;
    return payload;
  }

  function _fmSaveWeight(todayStr) {
    var el = document.getElementById('fm-weight');
    if (!el) return Promise.resolve();
    var raw = el.value.trim();
    if (raw === '' || isNaN(parseFloat(raw))) return Promise.resolve();
    var val = parseFloat(raw);
    if (val < 30 || val > 200) return Promise.resolve();
    return fetch('/api/weight-entries', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ entry_date: todayStr, weight_kg: val })
    }).then(function (res) {
      if (res.status !== 409) return;
      return res.json().then(function (d) {
        if (!d || !d.existing_id) return;
        return fetch('/api/weight-entries/' + d.existing_id, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ weight_kg: val })
        });
      }).catch(function () {});
    }).catch(function () {});
  }

  async function _fmDoSave(userId, todayStr, silent) {
    var btn      = document.getElementById('fm-save');
    var feedback = document.getElementById('fm-feedback');
    var payload  = _fmBuildPayload();

    if (!silent && btn) { btn.disabled = true; btn.textContent = 'Saving…'; }
    if (feedback)       { feedback.className = 'fm-feedback'; feedback.textContent = ''; }

    try {
      var res = await fetch('/api/daily-metrics/' + encodeURIComponent(userId) + '/' + todayStr, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        var banner = document.getElementById('log-today-banner');
        if (banner) banner.style.display = 'none';
        await _fmSaveWeight(todayStr);
        if (window.UIStates) UIStates.showToast('Saved');
        if (feedback) {
          feedback.className = 'fm-feedback';
          feedback.textContent = 'Saved';
          setTimeout(function () { if (feedback) feedback.textContent = ''; }, 2000);
        }
        _afterMetricsSave();

      } else {
        var errData = null;
        try { errData = await res.json(); } catch (_) { /* non-JSON response body is fine */ }
        if (feedback) {
          feedback.className = 'fm-feedback fm-feedback--err';
          feedback.textContent = (errData && errData.detail)
            ? (typeof errData.detail === 'string' ? errData.detail : JSON.stringify(errData.detail))
            : 'Save failed (' + res.status + ')';
        }
      }
    } catch (_) {
      if (feedback) {
        feedback.className = 'fm-feedback fm-feedback--err';
        feedback.textContent = 'Network error. Try again.';
      }
    }

    if (!silent && btn) { btn.disabled = false; btn.textContent = 'Save'; }
  }

  function _fmScheduleAutoSave(userId, todayStr) {
    clearTimeout(_autoSaveTimer);
    _autoSaveTimer = setTimeout(function () {
      _fmDoSave(userId, todayStr, true);
    }, 800);
  }

  function _fmSelectPill(groupEl, val) {
    groupEl.querySelectorAll('.fm-pill').forEach(function (pill) {
      var isSelected = pill.dataset.val === String(val);
      pill.classList.toggle('active', isSelected);
      pill.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
    });
  }

  function _fmInitPills(groupId, hiddenId, userId, todayStr) {
    var group  = document.getElementById(groupId);
    var hidden = document.getElementById(hiddenId);
    if (!group || !hidden) return;
    group.querySelectorAll('.fm-pill').forEach(function (pill) {
      pill.addEventListener('click', function () {
        hidden.value = pill.dataset.val;
        _fmSelectPill(group, pill.dataset.val);
        _fmScheduleAutoSave(userId, todayStr);
      });
    });
  }

  function _fmInitStepper(cfg, userId, todayStr) {
    var input    = document.getElementById(cfg.inputId);
    var minusBtn = document.getElementById(cfg.minusId);
    var plusBtn  = document.getElementById(cfg.plusId);
    if (!input || !minusBtn || !plusBtn) return;

    function _step(delta) {
      var cur  = input.value === '' ? NaN : parseFloat(input.value);
      var next;
      if (isNaN(cur)) {
        next = delta > 0 ? cfg.min : cfg.max;
      } else {
        next = Math.min(cfg.max, Math.max(cfg.min, cur + delta));
        next = Math.round(next / cfg.step) * cfg.step;
        next = parseFloat(next.toFixed(2));
      }
      input.value = next;
      _fmScheduleAutoSave(userId, todayStr);
    }

    minusBtn.addEventListener('click', function () { _step(-cfg.step); });
    plusBtn.addEventListener('click',  function () { _step( cfg.step); });
    input.addEventListener('blur', function () { _fmScheduleAutoSave(userId, todayStr); });
  }

  function _fmPrefill(existing) {
    if (!existing) return;
    if (existing.resting_hr  != null) { var el = document.getElementById('fm-rhr');   if (el) el.value = existing.resting_hr; }
    if (existing.hrv         != null) { var el = document.getElementById('fm-hrv');   if (el) el.value = existing.hrv; }
    if (existing.sleep_hours != null) { var el = document.getElementById('fm-sleep'); if (el) el.value = existing.sleep_hours; }
    if (existing.kcal_intake != null) { var el = document.getElementById('fm-kcal');  if (el) el.value = existing.kcal_intake; }
    if (existing.sleep_quality != null) {
      var hidden = document.getElementById('fm-sleep-quality-val'); if (hidden) hidden.value = existing.sleep_quality;
      var group  = document.getElementById('fm-sleep-quality-pills'); if (group) _fmSelectPill(group, existing.sleep_quality);
    }
    if (existing.energy != null) {
      var hidden = document.getElementById('fm-energy-val'); if (hidden) hidden.value = existing.energy;
      var group  = document.getElementById('fm-energy-pills'); if (group) _fmSelectPill(group, existing.energy);
    }
    if (existing.mood != null) {
      var hidden = document.getElementById('fm-mood-val'); if (hidden) hidden.value = existing.mood;
      var group  = document.getElementById('fm-mood-pills'); if (group) _fmSelectPill(group, existing.mood);
    }
    if (existing.notes) { var el = document.getElementById('fm-notes'); if (el) el.value = existing.notes; }
  }

  async function initFastLogForm(userId) {
    _fastLogUserId = userId;
    var todayStr = bangkokTodayStr();

    var label = document.getElementById('fast-log-date-label');
    if (label) label.textContent = todayStr;

    var existing = null;
    try {
      var r = await fetch('/api/daily-metrics/' + encodeURIComponent(userId) + '/' + todayStr);
      if (r.ok) existing = await r.json();
    } catch (_) { /* network error, prefill with empty state */ }
    _fmPrefill(existing);

    _FM_STEPPERS.forEach(function (cfg) { _fmInitStepper(cfg, userId, todayStr); });
    _fmInitPills('fm-sleep-quality-pills', 'fm-sleep-quality-val', userId, todayStr);
    _fmInitPills('fm-energy-pills', 'fm-energy-val', userId, todayStr);
    _fmInitPills('fm-mood-pills',   'fm-mood-val',   userId, todayStr);

    var notesEl = document.getElementById('fm-notes');
    if (notesEl) notesEl.addEventListener('blur', function () { _fmScheduleAutoSave(userId, todayStr); });

    var form = document.getElementById('fast-log-form');
    if (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        clearTimeout(_autoSaveTimer);
        _fmDoSave(userId, todayStr, false);
      });
    }
    var cancel = document.getElementById('fm-cancel');
    if (cancel) {
      cancel.addEventListener('click', function () {
        var row = document.getElementById('row-log');
        if (row) row.hidden = true;
      });
    }
  }

  /* ---- Threshold banner ----
     Was its own raw-hex amber family (#fffbeb/#fcd34d/#b45309/#92400e/
     #78350f) — consolidated onto home.html's own --amber/--amber-soft
     tokens (re-audit #8), with --gold (the existing trophy-icon token)
     reused for the border so a third amber family doesn't get invented.
     tbanner-dismiss grows to a 44px hit area via padding + an equal
     negative margin (re-audit #9), same trick as .hc-brief-close, so the
     visible × glyph doesn't get bigger. */
  var _THRESHOLD_BANNER_CSS = [
    '#threshold-banner{display:flex;align-items:center;gap:8px;padding:9px 24px;',
      "background:var(--amber-soft,#fff0c4);border-bottom:1px solid var(--gold,#a67a2e);font-size:13px;font-weight:500;",
      "font-family:'Inter Tight',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;}",
    '#threshold-banner .tbanner-msg{flex:1;}',
    '#threshold-banner a{color:var(--amber,#6b4408);font-weight:600;text-decoration:underline;}',
    '#threshold-banner .tbanner-dismiss{margin-left:auto;background:none;border:none;',
      'cursor:pointer;font-size:16px;color:var(--amber,#6b4408);line-height:1;flex-shrink:0;',
      'padding:14px 8px;margin:-14px -4px;}',
    '#threshold-banner .tbanner-dismiss:hover{filter:brightness(0.75);}',
    '@media(max-width:880px){#threshold-banner{padding:9px 14px;}}'
  ].join('');

  function _showThresholdBanner() {
    if (document.getElementById('threshold-banner')) return;
    if (!document.getElementById('threshold-banner-styles')) {
      var style = document.createElement('style');
      style.id = 'threshold-banner-styles';
      style.textContent = _THRESHOLD_BANNER_CSS;
      document.head.appendChild(style);
    }
    var banner = document.createElement('div');
    banner.id = 'threshold-banner';
    banner.setAttribute('role', 'alert');
    banner.innerHTML =
      '<span class="tbanner-msg">Tip: set your FTP and threshold values in ' +
        '<a href="/settings#thresholds">Settings</a> for accurate training load</span>' +
      '<button class="tbanner-dismiss" type="button" aria-label="Dismiss">&#x2715;</button>';
    var syncBar = document.getElementById('sync-status-bar');
    var nav = document.querySelector('.global-nav');
    var ref = syncBar || nav;
    if (ref && ref.parentNode) {
      ref.parentNode.insertBefore(banner, ref.nextSibling);
    } else {
      document.body.insertBefore(banner, document.body.firstChild);
    }
    banner.querySelector('.tbanner-dismiss').addEventListener('click', function () {
      sessionStorage.setItem('threshold-banner-dismissed', '1');
      banner.remove();
    });
  }

  async function _checkThresholdBanner() {
    if (sessionStorage.getItem('threshold-banner-dismissed')) return;
    try {
      var r = await fetch('/api/user-preferences');
      if (!r.ok) return;
      var data = await r.json();
      var row = data.row;
      var needsBanner = !row
        || row.ftp_w == null
        || row.threshold_hr == null
        || row.threshold_pace_seconds_per_km == null;
      if (needsBanner) _showThresholdBanner();
    } catch (_) { /* network error, skip banner check */ }
  }

  /* ---- Strava stale sync banner ---- */

  function _showStravaStaleBanner(hoursAgo) {
    var container = document.getElementById('strava-stale-banner');
    // The container starts `hidden` in home.html (frontend/pages/home.html)
    // so it takes no layout space until a stale sync is actually detected —
    // this is the call that's supposed to reveal it. Bailing out because it
    // was still hidden (found live during the S1 UX review) meant this
    // banner could never render for anyone: nothing else ever cleared the
    // attribute, so every call hit this guard and returned immediately.
    if (!container) return;
    container.hidden = false;
    var days = Math.floor(hoursAgo / 24);
    var staleText = hoursAgo > 48
      ? (days + ' day' + (days === 1 ? '' : 's'))
      : (Math.round(hoursAgo) + ' hour' + (Math.round(hoursAgo) === 1 ? '' : 's'));
    container.innerHTML =
      '<div class="strava-stale-banner" id="strava-stale-banner-inner">' +
        '<span aria-hidden="true">&#9888;</span>' +
        '<span class="strava-stale-msg"><b>Strava hasn\'t synced in ' + staleText + '.</b> ' +
          'Every load number below is stale until it does.</span>' +
        '<button type="button" id="strava-stale-refresh">Sync now</button>' +
      '</div>';
    var btn = document.getElementById('strava-stale-refresh');
    if (btn) {
      btn.addEventListener('click', function () {
        btn.disabled = true;
        btn.textContent = 'Syncing…';
        fetch('/api/strava/sync', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
          .then(function (r) { return r.ok ? r.json() : Promise.reject(); })
          .then(function () {
            container.innerHTML = '<div class="strava-stale-banner strava-stale-banner--syncing">Sync started…</div>';
            if (window.syncBarRefresh) window.syncBarRefresh();
          })
          .catch(function () {
            btn.disabled = false;
            btn.textContent = 'Sync now';
            var msg = container.querySelector('.strava-stale-msg');
            if (msg) {
              msg.innerHTML = '<b>Sync failed.</b> Load numbers below are still stale. Try again.';
            }
          });
      });
    }
  }

  function _showStravaReconnectBanner() {
    var container = document.getElementById('strava-stale-banner');
    if (!container) return;
    container.hidden = false;
    container.innerHTML =
      '<div class="strava-stale-banner" id="strava-stale-banner-inner">' +
        '<span aria-hidden="true">&#9888;</span>' +
        '<span class="strava-stale-msg"><b>Strava needs to be reconnected.</b> ' +
          'Syncing is paused until you sign in again.</span>' +
        '<button type="button" id="strava-reconnect-home">Reconnect</button>' +
      '</div>';
    document.getElementById('strava-reconnect-home').addEventListener('click', function () {
      window.location.href = '/settings#integrations';
    });
  }

  async function _checkStravaStaleBanner() {
    try {
      // #2055: catch-up on open — server starts a sync only if the last one is >6h old.
      await fetch('/api/strava/sync-if-stale', { method: 'POST' }).catch(function () {});
      var statusRes = await fetch('/api/strava/status');
      if (!statusRes.ok) return;
      var status = await statusRes.json();
      if (!status.connected) return;
      try {
        var ssRes = await fetch('/api/sync/status');
        var ss = ssRes.ok ? await ssRes.json() : null;
        var sp = ss && ss.providers && ss.providers.strava;
        if (sp && (sp.needs_reauth || sp.ui_action === 'reauth')) { _showStravaReconnectBanner(); return; }
      } catch (_) { /* fall through to staleness checks */ }
      // #2084: alert when the last scheduled run is older than 6 hours.
      var schedRes = await fetch('/api/sync/scheduled-health');
      if (schedRes.ok) {
        var sched = await schedRes.json();
        if (sched.stale && sched.last_run_at) {
          _showStravaStaleBanner((Date.now() - new Date(sched.last_run_at).getTime()) / 3600000);
          return;
        }
      }
      var latestRes = await fetch('/api/sync/strava/latest');
      if (!latestRes.ok) return;
      var latest = await latestRes.json();
      if (!latest.synced_at) return;
      var diffMs = Date.now() - new Date(latest.synced_at).getTime();
      var hoursAgo = diffMs / 3600000;
      if (hoursAgo > 24) {
        _showStravaStaleBanner(hoursAgo);
      }
    } catch (_) { /* network error, skip stale banner check */ }
  }

  /* ---- Home Weight Widget ----
     The old full-width "current weight + stepper" card (#home-weight-widget,
     built on the shared weight-current-card.js component used elsewhere) is
     retired in home revamp v2 — its two jobs split into #home-morning's
     weigh-in row (quick-log stepper, same POST /api/weight-entries +
     PATCH-on-409 logic, now in home-morning.js) and the new
     #home-weight-trend card (trend/rate/coverage, home-weight-trend.js). */

  async function _renderBodyModifierGuardrail() {
    var el = document.getElementById('body-modifier-guardrail');
    if (!el) return;
    try {
      var res = await fetch('/api/body-modifier/guardrail');
      if (!res.ok) { el.innerHTML = ''; return; }
      var data = await res.json();
      if (data.guardrail_state !== 'warn') {
        el.innerHTML = '';
        return;
      }
      var msg = data.guardrail_message || 'You are in the penalty region. This is a performance and health risk.';
      el.innerHTML =
        '<div class="bm-guardrail">' +
          '<span class="bm-guardrail-icon" aria-hidden="true">&#9888;</span>' +
          '<span><span class="bm-guardrail-label">Performance risk:</span>' +
          '<span class="bm-guardrail-msg"> ' + _escHtml(msg) + '</span></span>' +
        '</div>';
    } catch (_) {
      el.innerHTML = '';
    }
  }

  // Delegates to the shared escaper (issue #1603).
  function _escHtml(s) {
    return window.AppCommon.escapeHtml(s);
  }

  /* ---- Weekly planned-sessions fetch (shared) ----
     One GET /api/home/summary for week_days, distributed to #home-morning's
     checklist session row, #home-next-up (HomeTodaySession), and
     #home-brief-week-plan-card — one fetch, three consumers. Checklist week
     is fetched once separately and shared across morning + week plan. */

  function _mondayOf(d) {
    var day = d.getDay(); // 0=Sun..6=Sat
    var diff = (day === 0 ? -6 : 1 - day);
    var m = new Date(d);
    m.setDate(d.getDate() + diff);
    m.setHours(0, 0, 0, 0);
    return m;
  }

  function _isoDate(d) {
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }

  function _fetchWeekPlannedSessions() {
    return fetch('/api/home/summary')
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) { return (s && Array.isArray(s.week_days)) ? s.week_days : []; })
      .catch(function () { return []; });
  }

  function _fetchChecklistWeek() {
    return fetch('/api/checklist/week')
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; });
  }

  /* ---- Init ---- */

  async function init() {
    setGreetingDate();
    var userId = null;

    // /api/home/summary resolves the user from the session cookie, not a
    // userId param, so it doesn't actually depend on fetchCurrentUser()'s
    // result — fire both immediately instead of waiting on auth first.
    var summaryPromise = fetch('/api/home/summary')
      .then(function (r) { return r.ok ? r.json() : {}; })
      .catch(function () { return {}; });

    try {
      var user = await window.fetchCurrentUser();
      if (!user) { window.location.href = '/login'; return; }
      var name = user.name || '';
      userId = user.id;
      setGreetingText(name);
      setNavAvatar(name);
    } catch (_) {
      setGreetingText('');
    }

    if (userId) {
      _checkThresholdBanner();
      _checkStravaStaleBanner();

      /* Single summary fetch — week_days / training_load / performance / race
         are folded into /api/home/summary (Phase B). */
      var summary = await summaryPromise;
      var weekDays = Array.isArray(summary.week_days) ? summary.week_days : [];
      var checklistWeek = await _fetchChecklistWeek();

      /* Readiness tile + training card + recent-workouts + performance
         widget + coach digest (home v2 / revamp v2) */
      if (window.HomeRTS) {
        HomeRTS.render(summary, userId);
      }

      /* Today checklist (#home-morning) + Today's session (#home-next-up) +
         week plan — shared week_days + checklistWeek payloads. */
      var morningEl = document.getElementById('home-morning');
      var nextUpEl = document.getElementById('home-next-up');
      var weekPlanEl = document.getElementById('home-brief-week-plan-card');

      function _morningCtx() {
        return {
          summary: summary,
          weekDays: weekDays,
          checklistWeek: checklistWeek,
          onRefresh: _reloadWeekState,
          onOpenSession: function () { window.location.href = '/log#plan'; },
          onMarkDone: function (sessionId) {
            fetch('/api/planned-sessions/' + sessionId + '/mark-done', { method: 'POST' })
              .then(function (r) { if (r.ok) return _reloadWeekState(); })
              .catch(function () {});
          },
          onWeightLogged: function () {
            fetch('/api/home/summary').then(function (r) { return r.ok ? r.json() : null; })
              .then(function (fresh) { if (fresh) { summary = fresh; _renderMorning(); } })
              .catch(function () {});
            if (window.HomeWeightTrend) HomeWeightTrend.render(document.getElementById('home-weight-trend'));
          },
          onHabitToggle: function () { _reloadWeekState(); }
        };
      }

      function _renderTodaySession() {
        if (!window.HomeTodaySession || !nextUpEl) return;
        HomeTodaySession.render(nextUpEl, {
          weekDays: weekDays,
          onOpen: function (sessionId) {
            window.location.href = sessionId
              ? '/log?tab=plan&session=' + encodeURIComponent(sessionId)
              : '/log#plan';
          },
          onMarkDone: function (sessionId) {
            fetch('/api/planned-sessions/' + sessionId + '/mark-done', { method: 'POST' })
              .then(function (r) { if (r.ok) return _reloadWeekState(); })
              .catch(function () {});
          }
        });
      }

      function _renderWeekPlan() {
        if (window.HomeBriefWeekPlanCard && weekPlanEl) {
          HomeBriefWeekPlanCard.render(weekPlanEl, weekDays, checklistWeek);
        }
      }

      function _reloadWeekState() {
        return Promise.all([
          _fetchWeekPlannedSessions(),
          _fetchChecklistWeek()
        ]).then(function (res) {
          weekDays = res[0];
          checklistWeek = res[1];
          _renderMorning();
          _renderTodaySession();
          _renderWeekPlan();
        });
      }

      function _renderMorning() {
        if (!morningEl) return;
        var ctx = _morningCtx();
        if (window.HomeTodayChecklist) {
          HomeTodayChecklist.render(morningEl, ctx).then(function (status) {
            if (status === 'error' && window.HomeMorning) {
              HomeMorning.render(morningEl, ctx);
            }
          });
          return;
        }
        if (window.HomeMorning) HomeMorning.render(morningEl, ctx);
      }

      _afterMetricsSave = function () {
        Promise.all([
          fetch('/api/home/summary').then(function (r) { return r.ok ? r.json() : null; }),
          _fetchChecklistWeek()
        ]).then(function (res) {
          var fresh = res[0];
          if (!fresh) return;
          summary = fresh;
          weekDays = Array.isArray(fresh.week_days) ? fresh.week_days : weekDays;
          checklistWeek = res[1];
          if (window.HomeRTS) HomeRTS.render(fresh, userId);
          _renderMorning();
          _renderWeekPlan();
          if (window.HomeWeightTrend) HomeWeightTrend.render(document.getElementById('home-weight-trend'));
        }).catch(function () {});
      };

      if (window.HomeTodayChecklist && typeof HomeTodayChecklist.showLoading === 'function') {
        HomeTodayChecklist.showLoading(morningEl);
      }
      _renderMorning();
      _renderTodaySession();
      _renderWeekPlan();

      /* Weight trend + Race — home revamp v2 (each fetches its own data). */
      if (window.HomeWeightTrend) HomeWeightTrend.render(document.getElementById('home-weight-trend'));
      if (window.HomeRaceCard) HomeRaceCard.render(document.getElementById('home-race-card'), summary.race || null);

      /* Body-modifier guardrail warning (issue #1161) */
      _renderBodyModifierGuardrail();

      /* Recent workouts (#home-recent-workouts-card) are rendered by
         HomeRTS.render (called above with summary.recent_workouts). */

      initFastLogForm(userId);
      _handleHomeDeepLink();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
