/* Outbox flusher + bundle refresh for the phone PWA. */
(function (global) {
  "use strict";
  var BACKOFF = [2000, 4000, 8000, 16000, 32000, 60000];
  var state = {
    waking: false,
    wakingSince: 0,
    lastSyncedAt: null,
    lastError: null,
    needsSignIn: false,
    offlineCopy: false,
    offlineAt: null
  };
  var flushTimer = null;
  var flushing = false;
  var bundleTimer = null;
  var bundleAttempts = 0;

  function emit() {
    global.dispatchEvent(new CustomEvent("pc:sync", { detail: snapshot() }));
  }

  function snapshot() {
    return {
      waking: state.waking,
      wakingSince: state.wakingSince,
      lastSyncedAt: state.lastSyncedAt,
      lastError: state.lastError,
      needsSignIn: state.needsSignIn,
      offlineCopy: state.offlineCopy,
      offlineAt: state.offlineAt
    };
  }

  function csrfHeaders() {
    var headers = { "Content-Type": "application/json" };
    var m = document.cookie.match(/(?:^|; )csrf-token=([^;]+)/);
    if (m) headers["X-CSRF-Token"] = decodeURIComponent(m[1]);
    return headers;
  }

  function markWaking(on) {
    state.waking = !!on;
    if (on && !state.wakingSince) state.wakingSince = Date.now();
    if (!on) state.wakingSince = 0;
    emit();
  }

  function timedFetch(url, opts, ms) {
    var ctrl = new AbortController();
    var t = setTimeout(function () { ctrl.abort(); }, ms || 4000);
    opts = opts || {};
    opts.signal = ctrl.signal;
    opts.credentials = "same-origin";
    var started = Date.now();
    return fetch(url, opts).then(function (r) {
      clearTimeout(t);
      if (Date.now() - started > 3000) markWaking(true);
      return r;
    }).catch(function (err) {
      clearTimeout(t);
      markWaking(true);
      throw err;
    });
  }

  function enqueue(op) {
    return MStore.putOutbox(op).then(function () {
      emit();
      scheduleFlush(0);
      return op;
    });
  }

  function nextDelay(attempts) {
    var i = Math.min(Math.max(attempts, 0), BACKOFF.length - 1);
    return BACKOFF[i];
  }

  function scheduleFlush(ms) {
    if (flushTimer) clearTimeout(flushTimer);
    flushTimer = setTimeout(flush, ms || 0);
  }

  function flush() {
    if (flushing) return Promise.resolve();
    flushing = true;
    var started = Date.now();
    return MStore.listOutbox().then(function (ops) {
      if (!ops || !ops.length) {
        markWaking(false);
        flushing = false;
        emit();
        return;
      }
      return timedFetch("/api/mobile/sync", {
        method: "POST",
        headers: csrfHeaders(),
        body: JSON.stringify({ ops: ops })
      }, 8000).then(function (r) {
        if (r.status === 401) {
          // Session expired: keep every queued change, wait for sign-in.
          state.needsSignIn = true;
          var e401 = new Error("signed_out");
          e401.signedOut = true;
          throw e401;
        }
        if (!r.ok) throw new Error("sync " + r.status);
        state.needsSignIn = false;
        markWaking(false);
        return r.json();
      }).then(function (body) {
        var results = (body && body.ops) || [];
        var chain = Promise.resolve();
        results.forEach(function (row, i) {
          var op = ops[i];
          if (!op) return;
          chain = chain.then(function () {
            if (row.status === "applied" || row.status === "duplicate" || row.status === "ok") {
              return MStore.deleteOutbox(op.client_mutation_id).then(function () { return rememberSent(op); });
            }
            op.attempts = (op.attempts || 0) + 1;
            op.last_error = row.error || row.status;
            op.conflict = row.status === "conflict";
            op.server_version = row.server_version || null;
            op.conflict_info = op.conflict
              ? { reason: row.reason || null, message: row.message || null, choices: row.choices || [], plan: row.plan || null }
              : null;
            return MStore.putOutbox(op);
          });
        });
        state.lastSyncedAt = Date.now();
        state.lastError = null;
        return chain;
      }).catch(function (err) {
        state.lastError = String(err && err.message || err);
        if (err && err.signedOut) return;  // no retry loop: sending resumes after sign-in
        if (Date.now() - started < 90000) scheduleFlush(nextDelay((ops[0] && ops[0].attempts) || 0));
      }).then(function () {
        flushing = false;
        emit();
        return MStore.listOutbox().then(function (left) {
          if (left && left.length && !state.waking) scheduleFlush(nextDelay(1));
        });
      });
    }).catch(function () {
      flushing = false;
    });
  }

  /** The Sync log's "Sent" list: the last few applied changes, kept on the phone only. */
  function rememberSent(op) {
    return MStore.getMeta("sent-log").then(function (list) {
      list = (list || []).filter(function (r) { return r.id !== op.client_mutation_id; });
      list.unshift({ id: op.client_mutation_id, op_type: op.op_type, payload: op.payload, at: Date.now() });
      return MStore.setMeta("sent-log", list.slice(0, 10));
    }).catch(function () {});
  }

  /** Resolve a conflict: the choice goes up as a NEW mutation; the old op is dropped. */
  function resolveConflict(clientMutationId, choiceId) {
    return MStore.listOutbox().then(function (ops) {
      var op = (ops || []).filter(function (o) { return o.client_mutation_id === clientMutationId; })[0];
      if (!op) return null;
      var next = MStore.newOp(op.op_type, Object.assign({}, op.payload, { resolution: choiceId }), op.base_version);
      next.created_at = op.created_at;  // keep ordering
      return MStore.putOutbox(next).then(function () {
        return MStore.deleteOutbox(op.client_mutation_id);
      }).then(function () { emit(); return flush(); });
    });
  }

  /** Called once the user signed in again: retry now. */
  function signedIn() {
    state.needsSignIn = false;
    emit();
    return flush();
  }

  function syncNow() {
    ping();
    return flush().then(refreshBundle);
  }

  function scheduleBundleRetry() {
    if (bundleTimer) return;
    bundleTimer = setTimeout(function () {
      bundleTimer = null;
      refreshBundle();
    }, nextDelay(bundleAttempts));
    bundleAttempts += 1;
  }

  function showStored(row) {
    state.offlineCopy = true;
    state.offlineAt = (row && row.fetched_at) || state.lastSyncedAt || Date.now();
    state.waking = false;
    state.wakingSince = 0;
    emit();
    scheduleBundleRetry();
    return row && row.payload;
  }

  function refreshBundle() {
    return MStore.getBundle().then(function (row) {
      var headers = {};
      var first = !row || !row.payload;
      if (row && row.etag) headers["If-None-Match"] = row.etag;
      if (first) headers["X-Bundle-First"] = "1";
      return timedFetch("/api/mobile/bundle?days=7", { headers: headers }, first ? 10000 : 4000).then(function (r) {
        if (r.status === 304) {
          state.offlineCopy = false;
          bundleAttempts = 0;
          state.lastSyncedAt = Date.now();
          markWaking(false);
          emit();
          return row && row.payload;
        }
        if (!r.ok) throw new Error("bundle " + r.status);
        var etag = r.headers.get("etag");
        return r.json().then(function (payload) {
          return MStore.setBundle(payload, etag).then(function () {
            state.offlineCopy = false;
            bundleAttempts = 0;
            state.lastSyncedAt = Date.now();
            markWaking(false);
            global.dispatchEvent(new CustomEvent("pc:bundle", { detail: payload }));
            emit();
            return payload;
          });
        });
      }).catch(function () {
        if (row && row.payload) return showStored(row);
        markWaking(true);
        scheduleBundleRetry();
        return null;
      });
    });
  }

  function ping() {
    return timedFetch("/api/mobile/ping", { method: "GET" }, 4000).catch(function () {
      markWaking(true);
    });
  }

  function boot() {
    global.addEventListener("online", function () { ping(); scheduleFlush(0); refreshBundle(); });
    global.addEventListener("pc:sync-now", function () { syncNow(); });
    global.addEventListener("pc:pull-refresh", function () { syncNow(); });
    // Pull-down on a page at the top: sync (iPhone has no Background Sync).
    var startY = null;
    document.addEventListener("touchstart", function (e) {
      startY = (global.scrollY || 0) <= 0 && e.touches[0] ? e.touches[0].clientY : null;
    }, { passive: true });
    document.addEventListener("touchend", function (e) {
      var t = e.changedTouches && e.changedTouches[0];
      if (startY != null && t && t.clientY - startY > 90) syncNow();
      startY = null;
    }, { passive: true });
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) { ping(); scheduleFlush(0); refreshBundle(); }
    });
    ping();
    scheduleFlush(200);
    refreshBundle();
  }

  global.MSync = {
    enqueue: enqueue,
    flush: flush,
    refreshBundle: refreshBundle,
    resolveConflict: resolveConflict,
    signedIn: signedIn,
    syncNow: syncNow,
    ping: ping,
    snapshot: snapshot,
    nextDelay: nextDelay,
    boot: boot,
    markWaking: markWaking
  };
})(window);
