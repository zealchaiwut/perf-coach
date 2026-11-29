/* V3-8 latest-session review card on Training › Log. */
(function () {
  "use strict";
  var TYPES = ["Easy", "Long", "Tempo", "Intervals", "Race", "Strength"];
  function esc(s) {
    return window.AppCommon ? window.AppCommon.escapeHtml(s) : String(s);
  }
  function boot() {
    var host = document.getElementById("v3-log-review");
    if (!host) return;
    fetch("/api/workouts/recent?hours=168", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (rows) {
        var w = Array.isArray(rows) ? rows[0] : (rows && (rows.items || rows.workouts || [])[0]);
        if (!w) {
          host.innerHTML = '<span class="rv-label">Review</span><p class="rv-subtitle">No session to review.</p>';
          return;
        }
        var pills = TYPES.map(function (t) {
          var on = (w.run_subtype || w.workout_type || "").toLowerCase().indexOf(t.toLowerCase()) === 0;
          return '<button type="button" class="rv-chip' + (on ? " on" : "") + '" data-type="' + esc(t) + '">' + esc(t) + "</button>";
        }).join("");
        var rpe = "";
        for (var i = 1; i <= 10; i++) {
          rpe += '<button type="button" class="rv-chip" data-rpe="' + i + '">' + i + "</button>";
        }
        host.innerHTML =
          '<span class="rv-label">Review the latest session</span>' +
          "<strong>" + esc(w.name || "Session") + "</strong>" +
          '<div class="rv-row" style="flex-wrap:wrap">' + pills + "</div>" +
          '<div class="rv-row" style="flex-wrap:wrap">' + rpe + "</div>" +
          '<label class="rv-label">Notes<textarea class="rv-input" id="v3-review-notes" rows="2">' + esc(w.notes || w.feeling || "") + "</textarea></label>" +
          '<button type="button" class="rv-btn" id="v3-review-save" data-id="' + esc(w.id) + '">Save</button>';
        host.querySelectorAll("[data-type]").forEach(function (b) {
          b.onclick = function () {
            host.querySelectorAll("[data-type]").forEach(function (x) { x.classList.remove("on"); });
            b.classList.add("on");
          };
        });
        host.querySelectorAll("[data-rpe]").forEach(function (b) {
          b.onclick = function () {
            host.querySelectorAll("[data-rpe]").forEach(function (x) { x.classList.remove("on"); });
            b.classList.add("on");
          };
        });
        document.getElementById("v3-review-save").onclick = function () {
          var typeBtn = host.querySelector("[data-type].on");
          var rpeBtn = host.querySelector("[data-rpe].on");
          var typeMap = { easy: "easy", long: "longrun", tempo: "tempo", intervals: "interval", race: "race" };
          var rawType = typeBtn ? typeBtn.getAttribute("data-type").toLowerCase() : "";
          var body = {
            remarks: document.getElementById("v3-review-notes").value,
            session_effort: rpeBtn ? parseInt(rpeBtn.getAttribute("data-rpe"), 10) : undefined
          };
          if (rawType === "strength") body.workout_type = "strength";
          else if (typeMap[rawType]) body.run_subtype = typeMap[rawType];
          var send = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
          send("/api/workouts/" + encodeURIComponent(w.id), {
            method: "PATCH",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body)
          }).then(function () {
            if (window.RevampUI) window.RevampUI.showToast("Saved");
          });
        };
      })
      .catch(function () {
        host.innerHTML = '<p class="rv-subtitle">Could not load the latest session.</p>';
      });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
