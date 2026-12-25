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
