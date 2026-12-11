/* #2104 Standalone strength session page. One renderer: SessionDrawerView
   (shared with the drawer), fed by GET /api/workouts/{id} -> strength_board. */
(function () {
  "use strict";
  var V = window.SessionDrawerView;
  var root = document.getElementById("sv-root");

  function esc(s) { return window.AppCommon.escapeHtml(s); }
  function fail(msg) {
    root.setAttribute("aria-busy", "false");
    root.innerHTML = '<p class="sv-msg" role="alert">' + esc(msg) + "</p>";
  }

  function paint(w) {
    var board = w.strength_board || { tiles: [], sections: [], last3: null };
    var d = {
      typeLabel: "Strength",
      source: w.source ? (/strava|stryd/i.test(w.source) ? w.source : "Logged on phone") : "Logged",
      name: w.name || "Strength",
      date: w.workout_date,
    };
    root.setAttribute("aria-busy", "false");
    root.innerHTML = '<div class="sd" data-sd-variant="strength"><div class="sd-body">' +
      V.titleBlock(d, "strength") + V.strengthTiles(board.tiles) + V.strengthBoard(board, window.FitnessSignalTable ? window.FitnessSignalTable.render(w, { kind: 'strength' }) : "") +
      "</div></div>";
    if (window.FitnessSignalTable) window.FitnessSignalTable.wire(root);
  }

  var id = new URLSearchParams(window.location.search).get("id");
  if (!id) { fail("No session selected."); return; }
  fetch("/api/workouts/" + encodeURIComponent(id), { credentials: "same-origin" })
    .then(function (r) {
      if (r.status === 404) throw new Error("Session not found.");
      if (!r.ok) throw new Error("Could not load session.");
      return r.json();
    })
    .then(paint)
    .catch(function (e) { fail(e.message || "Could not load session."); });
})();
