/* V3-18 PWA review sheet after a session. */
(function (global) {
  "use strict";
  var TYPES = ["Easy", "Long", "Tempo", "Intervals", "Race", "Strength"];
  function esc(s) { return window.AppCommon ? window.AppCommon.escapeHtml(s) : String(s); }

  function paintSheet(sessionId, name) {
    var sheet = document.getElementById("m-sheet");
    if (!sheet) return;
    sheet.hidden = false;
    document.getElementById("m-sheet-title").textContent = name || "Review session";
    var list = document.getElementById("m-sheet-list");
    list.innerHTML =
      TYPES.map(function (t) { return '<button type="button" class="m-type" data-type="' + t + '">' + t + "</button>"; }).join("") +
      '<div class="m-rpe">' + [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (n) {
        return '<button type="button" data-rpe="' + n + '">' + n + "</button>";
      }).join("") + "</div>" +
      '<textarea id="m-review-notes" placeholder="Notes"></textarea>' +
      '<button type="button" class="m-primary" id="m-review-save">Save</button>';
    document.getElementById("m-review-save").onclick = function () {
      var typeBtn = list.querySelector("[data-type].on");
      var type = typeBtn ? typeBtn.getAttribute("data-type") : null;
      var rpeEl = list.querySelector("[data-rpe].on");
      var op = MStore.newOp("review_session", {
        session_id: sessionId,
        run_subtype: type,
        rpe: rpeEl ? parseInt(rpeEl.getAttribute("data-rpe"), 10) : null,
        notes: document.getElementById("m-review-notes").value,
        updated_at: Date.now()
      });
      MStore.putOutbox(op).then(function () {
        sheet.hidden = true;
        if (global.MSync && MSync.flush) MSync.flush();
      });
    };
    list.querySelectorAll("[data-type],[data-rpe]").forEach(function (b) {
      b.onclick = function () {
        var key = b.hasAttribute("data-type") ? "data-type" : "data-rpe";
        list.querySelectorAll("[" + key + "]").forEach(function (x) { x.classList.remove("on"); });
        b.classList.add("on");
      };
    });
  }

  function open(sessionId) {
    var main = document.getElementById("m-main");
    if (sessionId) {
      paintSheet(sessionId, "Review session");
      return;
    }
    MStore.getBundle().then(function (row) {
      var payload = (row && row.payload) || {};
      var recent = payload.recent_sessions || payload.to_review || payload.sessions || [];
      var waiting = recent.filter(function (s) { return !s.reviewed; });
      if (!waiting.length) {
        if (main) main.innerHTML = '<div class="m-card"><p>Nothing waiting on this phone. Open Log on the desktop to review synced runs.</p><a href="/v2/training/log">Open Log</a></div>';
        var sheet = document.getElementById("m-sheet");
        if (sheet) sheet.hidden = true;
        return;
      }
      if (main) {
        main.innerHTML = waiting.map(function (s) {
          return '<button type="button" class="m-week-card" data-review="' + esc(s.id) + '"><b>' +
            esc(s.name || "Session") + "</b><span>" + esc(s.date || s.planned_date || "") + "</span></button>";
        }).join("");
        main.querySelectorAll("[data-review]").forEach(function (btn) {
          btn.onclick = function () { paintSheet(btn.getAttribute("data-review"), btn.querySelector("b").textContent); };
        });
      }
    });
  }
  global.MReview = { open: open };
})(typeof window !== "undefined" ? window : this);
