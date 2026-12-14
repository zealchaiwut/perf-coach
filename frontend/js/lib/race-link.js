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
