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
