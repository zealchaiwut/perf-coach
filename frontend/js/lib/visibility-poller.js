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
