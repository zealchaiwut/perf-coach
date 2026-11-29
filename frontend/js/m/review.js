/* V3-18 PWA review sheet after a session. */
(function (global) {
  "use strict";
  var TYPES = ["Easy", "Long", "Tempo", "Intervals", "Race", "Strength"];
  function open(sessionId) {
    var sheet = document.getElementById("m-sheet");
    if (!sheet) return;
    sheet.hidden = false;
    document.getElementById("m-sheet-title").textContent = "Review session";
    var list = document.getElementById("m-sheet-list");
    list.innerHTML =
      TYPES.map(function (t) { return '<button type="button" class="m-type" data-type="' + t + '">' + t + "</button>"; }).join("") +
      '<div class="m-rpe">' + [1,2,3,4,5,6,7,8,9,10].map(function (n) { return '<button type="button" data-rpe="' + n + '">' + n + "</button>"; }).join("") + "</div>" +
      '<textarea id="m-review-notes" placeholder="Notes"></textarea>' +
      '<button type="button" class="m-primary" id="m-review-save">Save</button>';
    document.getElementById("m-review-save").onclick = function () {
      var type = (list.querySelector("[data-type].on") || {}).getAttribute && list.querySelector("[data-type].on").getAttribute("data-type");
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
  global.MReview = { open: open };
})(typeof window !== "undefined" ? window : this);
