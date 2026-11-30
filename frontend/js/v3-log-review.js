/* V3-8 / R2-9 Ready-to-review card: compact option B. */
(function () {
  "use strict";
  var TYPES = ["Easy", "Long", "Tempo", "Intervals", "Race", "Strength"];
  var TYPE_MAP = { easy: "easy", long: "longrun", tempo: "tempo", intervals: "interval", race: "race" };
  function esc(s) {
    return window.AppCommon ? window.AppCommon.escapeHtml(s) : String(s);
  }
  function clock(sec) {
    if (window.V3Season && window.V3Season.clock) return window.V3Season.clock(sec);
    if (sec == null) return "—";
    sec = Math.round(Number(sec));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    if (h) return h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
    return m + ":" + String(s).padStart(2, "0");
  }
  function fmtDay(iso) {
    if (!iso) return "";
    var p = String(iso).slice(0, 10).split("-");
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return parseInt(p[2], 10) + " " + months[parseInt(p[1], 10) - 1];
  }
  function subtypeOf(w) {
    return String(w.run_subtype || w.workout_type || "").toLowerCase();
  }
  function typeSelected(w, t) {
    var s = subtypeOf(w);
    if (t === "Long") return s.indexOf("long") === 0;
    if (t === "Intervals") return s.indexOf("interval") === 0;
    if (t === "Strength") return (w.workout_type || "").toLowerCase() === "strength";
    return s.indexOf(t.toLowerCase()) === 0;
  }
  function typeLabel(w) {
    for (var i = 0; i < TYPES.length; i++) if (typeSelected(w, TYPES[i])) return TYPES[i];
    return "Type";
  }
  var queue = [];
  var idx = 0;

  function boot() {
    var host = document.getElementById("v3-log-review");
    if (!host) return;
    fetch("/api/workouts/recent?hours=168", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (rows) {
        var items = Array.isArray(rows) ? rows : (rows && (rows.items || rows.workouts)) || [];
        queue = items.filter(function (w) { return !w.reviewed && w.session_effort == null; });
        if (!queue.length) queue = items.slice(0, 1);
        idx = 0;
        render();
      })
      .catch(function () {
        host.innerHTML = '<p class="rv-subtitle">Could not load the latest session. <button type="button" class="rv-btn" id="v3-review-retry">Retry</button></p>';
        var b = document.getElementById("v3-review-retry");
        if (b) b.onclick = boot;
      });
  }

  function render() {
    var host = document.getElementById("v3-log-review");
    if (!host) return;
    if (!queue.length) {
      host.hidden = true;
      host.innerHTML = "";
      return;
    }
    host.hidden = false;
    var w = queue[idx] || queue[0];
    var more = Math.max(0, queue.length - 1);
    var savedRpe = w.session_effort || w.rpe;
    var tss = w.tss != null ? Math.round(w.tss) : "—";
    var km = w.distance_km != null ? (Math.round(Number(w.distance_km) * 10) / 10) : "—";
    var dur = clock(w.duration_seconds);
    var against = (w.plan_match && (w.plan_match.planned_name || w.plan_match.name)) || "Unplanned";
    var reps = w.reps_at_target;
    var typeOpts = TYPES.map(function (t) {
      return '<option value="' + esc(t) + '"' + (typeSelected(w, t) ? " selected" : "") + ">" + esc(t) + "</option>";
    }).join("");
    var rpeOpts = "";
    for (var i = 1; i <= 10; i++) {
      rpeOpts += '<option value="' + i + '"' + (savedRpe === i ? " selected" : "") + ">" + i + "</option>";
    }
    host.innerHTML =
      '<div class="rv-row" style="justify-content:space-between;align-items:center">' +
      '<span class="rv-label">Ready to review</span>' +
      (more ? '<span class="rv-chip">' + more + " to review</span>" : "") + "</div>" +
      "<strong>" + esc(w.name || "Session") + "</strong>" +
      '<p class="rv-subtitle">' + esc(fmtDay(w.workout_date || w.date)) + " · " +
      esc(String(km)) + " km · " + esc(dur) + " · TSS " + esc(String(tss)) + "</p>" +
      '<div class="rv-row" style="gap:10px;flex-wrap:wrap">' +
      '<label class="rv-subtitle">Type <select class="rv-input" id="v3-review-type" data-type-pill>' + typeOpts + "</select></label>" +
      '<label class="rv-subtitle">RPE <select class="rv-input" id="v3-review-rpe" data-rpe>' +
      '<option value="">RPE</option>' + rpeOpts + "</select></label></div>" +
      '<p class="rv-subtitle">Against the plan · ' + esc(against) +
      (reps != null ? " · Reps at target " + esc(String(reps)) : "") + "</p>" +
      '<input class="rv-input" id="v3-review-notes" placeholder="Notes" value="' + esc(w.remarks || w.notes || "") + '">' +
      '<div class="rv-row"><button type="button" class="rv-btn" id="v3-review-save" data-id="' + esc(w.id) + '">Done · next</button></div>';
    document.getElementById("v3-review-save").onclick = function () { save(w, host); };
  }

  function save(w, host) {
    var typeSel = document.getElementById("v3-review-type");
    var rpeSel = document.getElementById("v3-review-rpe");
    var rawType = typeSel ? typeSel.value.toLowerCase() : "";
    var body = {
      remarks: document.getElementById("v3-review-notes").value,
      session_effort: rpeSel && rpeSel.value ? parseInt(rpeSel.value, 10) : undefined
    };
    if (rawType === "strength") body.workout_type = "strength";
    else if (TYPE_MAP[rawType]) body.run_subtype = TYPE_MAP[rawType];
    var send = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
    send("/api/workouts/" + encodeURIComponent(w.id), {
      method: "PATCH",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function () {
      queue.splice(idx, 1);
      if (idx >= queue.length) idx = 0;
      if (window.RevampUI) window.RevampUI.showToast("Saved");
      render();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
