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

  function fmtMeta(s) {
    var bits = [MFormat.prettyDay(s.date)];
    if (s.km != null) bits.push(Number(s.km).toFixed(1) + " km");
    if (s.tss != null) bits.push(Math.round(s.tss) + " TSS");
    return bits.join(" · ");
  }

  function open(sessionId) {
    var main = document.getElementById("m-main");
    if (sessionId) {
      paintSheet(sessionId, "Review session");
      return;
    }
    if (main) main.innerHTML = '<div class="m-skel"></div><div class="m-skel"></div>';
    MStore.getBundle().then(function (row) {
      var payload = (row && row.payload) || {};
      // Same queue as desktop (#2053): bundle.review_queue; reviewed flag only on legacy payloads.
      var waiting = (payload.review_queue || []).filter(function (s) { return !s.reviewed_at; });
      var sub = document.getElementById("m-sub");
      if (sub) sub.textContent = waiting.length ? waiting.length + " to review" : "";
      if (!waiting.length) {
        if (main) main.innerHTML = '<div class="m-card"><b>All reviewed</b><p class="m-muted">Nothing waiting for a review.</p></div>';
        var sheet = document.getElementById("m-sheet");
        if (sheet) sheet.hidden = true;
        return;
      }
      if (main) {
        main.innerHTML = waiting.map(function (s) {
          return '<button type="button" class="m-week-card" data-review="' + esc(s.id) + '"><b>' +
            esc(s.name || "Session") + "</b><span>" + esc(fmtMeta(s)) + "</span></button>";
        }).join("");
        main.querySelectorAll("[data-review]").forEach(function (btn) {
          btn.onclick = function () { paintSheet(btn.getAttribute("data-review"), btn.querySelector("b").textContent); };
        });
      }
    });
  }
  global.MReview = { open: open };
})(typeof window !== "undefined" ? window : this);
