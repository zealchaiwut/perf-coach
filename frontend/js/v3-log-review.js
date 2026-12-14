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
    var days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    var dow = days[new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])).getUTCDay()];
    return dow + " " + parseInt(p[2], 10) + " " + months[parseInt(p[1], 10) - 1];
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
  var finishing = false;
  var bound = false;

  function boot() {
    var host = document.getElementById("v3-log-review");
    if (!host) return;
    fetch("/api/workouts/review-queue", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (rows) {
        var items = Array.isArray(rows) ? rows : (rows && (rows.items || rows.workouts)) || [];
        queue = items;
        idx = 0;
        bind();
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
      if (finishing) {
        finishing = false;
        host.hidden = false;
        host.classList.add("v3-review--done");
        host.innerHTML = '<p class="v3-rv-all" role="status">All reviewed</p>';
        setTimeout(function () { host.hidden = true; host.innerHTML = ""; host.classList.remove("v3-review--done"); }, 2000);
        return;
      }
      host.hidden = true;
      host.innerHTML = "";
      return;
    }
    host.hidden = false;
    host.classList.remove("v3-review--done");
    if (idx >= queue.length) idx = 0;
    var w = queue[idx];
    var savedRpe = w.session_effort || w.rpe || w.suggested_rpe;
    var sugRpe = w.rpe_suggested && !(w.session_effort || w.rpe);
    var tss = w.tss != null ? Math.max(0, Math.round(w.tss)) : null;
    var rawKm = w.km != null ? w.km : w.distance_km;
    var km = rawKm != null ? (Math.round(Number(rawKm) * 10) / 10).toFixed(1) : "—";
    var dur = clock(w.duration_seconds);
    var pace = (rawKm > 0 && w.duration_seconds > 0) ? clock(w.duration_seconds / Number(rawKm)) + " /km" : "";
    var pm = w.plan_match && (w.plan_match.planned_name || w.plan_match.name);
    var against = pm ? "Matched " + pm : "Unplanned";
    var typeOpts = TYPES.map(function (t) {
      return '<option value="' + esc(t) + '"' + (typeSelected(w, t) ? " selected" : "") + ">" + esc(t) + "</option>";
    }).join("");
    var rpeOpts = "";
    for (var i = 1; i <= 10; i++) {
      rpeOpts += '<option value="' + i + '"' + (savedRpe === i ? " selected" : "") + ">" + i + "</option>";
    }
    var MAXDOTS = 7;
    var shown = Math.min(queue.length, MAXDOTS);
    var dots = "";
    for (var d = 0; d < shown; d++) {
      var cur = d === idx || (idx >= MAXDOTS && d === MAXDOTS - 1);
      dots += '<button type="button" class="v3-dot' + (cur ? " on" : "") + '" data-dot="' + (cur && d !== idx ? idx : d) +
        '" aria-label="Session ' + (d + 1) + '"' + (cur ? ' aria-current="true"' : "") + "></button>";
    }
    if (queue.length > MAXDOTS) dots += '<span class="v3-dot-more">+' + (queue.length - MAXDOTS) + "</span>";
    host.innerHTML =
      '<div class="v3-rv-l1"><strong>' + esc(w.name_display || w.name || "Session") + "</strong> " +
      (w.subtitle ? '<span class="rv-subtitle">' + esc(w.subtitle) + "</span> " : "") +
      '<span class="v3-rv-date">' + esc(fmtDay(w.date || w.workout_date)) + "</span></div>" +
      '<p class="rv-subtitle v3-rv-l2">' + esc(String(km)) + " km · " + esc(dur) +
      (pace ? " · " + esc(pace) : "") + (tss != null ? " · " + tss + " TSS" : "") +
      " · " + esc(against) + "</p>" +
      '<div class="v3-rv-row">' +
      '<select class="rv-input v3-pill" id="v3-review-type" data-type-pill aria-label="Type">' + typeOpts + "</select>" +
      '<select class="rv-input v3-pill' + (sugRpe ? " v3-pill--suggested" : "") + '" id="v3-review-rpe" data-rpe aria-label="RPE">' +
      '<option value="">RPE</option>' + rpeOpts + "</select>" +
      (sugRpe ? '<button type="button" class="rv-btn v3-rv-confirm" id="v3-review-confirm" data-confirm-rpe="' + esc(w.id) + '">Confirm RPE ' + esc(w.suggested_rpe) + "</button>" : "") +
      '<input class="rv-input v3-rv-note" id="v3-review-notes" aria-label="Note" placeholder="Note" value="' + esc(w.remarks || w.notes || "") + '">' +
      '<button type="button" class="rv-btn rv-btn-primary btn-primary" id="v3-review-save" data-id="' + esc(w.id) + '">Done · next</button></div>' +
      '<div class="v3-rv-foot"><button type="button" class="v3-rv-skip" id="v3-review-skip">Skip review</button>' +
      (queue.length > 1 ? '<div class="v3-dots" role="group" aria-label="Sessions waiting">' + dots + "</div>" : "") + "</div>" +
      '<p class="rv-subtitle" id="v3-review-error" role="alert" hidden></p>';
    Array.prototype.forEach.call(host.querySelectorAll("[data-dot]"), function (b) {
      b.onclick = function () { idx = parseInt(b.getAttribute("data-dot"), 10); render(); };
    });
    document.getElementById("v3-review-save").onclick = function () { save(w, host, true); };
    var cf = document.getElementById("v3-review-confirm");
    if (cf) cf.onclick = function () { save(w, host, false); };  /* POST /review adopts the plan RPE */
    document.getElementById("v3-review-skip").onclick = function () { save(w, host, false); };
  }

  function fail() {
    var e = document.getElementById("v3-review-error");
    if (!e) return;
    e.hidden = false;
    e.innerHTML = 'Could not save <button type="button" class="rv-btn" id="v3-review-retry">Retry</button>';
    document.getElementById("v3-review-retry").onclick = function () {
      var b = document.getElementById("v3-review-save");
      if (b) b.click();
    };
  }

  function save(w, host, withEdits) {
    var send = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
    var jsonHdr = { "Content-Type": "application/json" };
    function ok(r) { if (!r || !r.ok) throw new Error("save failed"); return r; }
    var patch = Promise.resolve();
    if (withEdits) {
      var typeSel = document.getElementById("v3-review-type");
      var rpeSel = document.getElementById("v3-review-rpe");
      var rawType = typeSel ? typeSel.value.toLowerCase() : "";
      var body = {
        remarks: document.getElementById("v3-review-notes").value,
        session_effort: rpeSel && rpeSel.value ? parseInt(rpeSel.value, 10) : undefined
      };
      if (rawType === "strength") body.workout_type = "strength";
      else if (TYPE_MAP[rawType]) body.run_subtype = TYPE_MAP[rawType];
      patch = send("/api/workouts/" + encodeURIComponent(w.id), {
        method: "PATCH", credentials: "same-origin", headers: jsonHdr, body: JSON.stringify(body)
      }).then(ok);
    }
    patch.then(function () {
      return send("/api/workouts/" + encodeURIComponent(w.id) + "/review", {
        method: "POST", credentials: "same-origin"
      }).then(ok);
    }).then(function () {
      queue.splice(idx, 1);
      if (idx >= queue.length) idx = 0;
      finishing = queue.length === 0;
      if (window.RevampUI) window.RevampUI.showToast("Saved");
      render();
    }).catch(fail);
  }

  function move(delta) {
    if (queue.length < 2) return;
    idx = (idx + delta + queue.length) % queue.length;
    render();
  }
  function bind() {
    var host = document.getElementById("v3-log-review");
    if (bound || !host) return;
    bound = true;
    document.addEventListener("keydown", function (e) {
      var t = e.target, tag = t && t.tagName;
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
      if (e.key === "ArrowLeft") { move(-1); e.preventDefault(); }
      else if (e.key === "ArrowRight") { move(1); e.preventDefault(); }
    });
    var x0 = null;
    host.addEventListener("touchstart", function (e) { x0 = e.touches[0].clientX; }, { passive: true });
    host.addEventListener("touchend", function (e) {
      if (x0 == null) return;
      var dx = e.changedTouches[0].clientX - x0;
      x0 = null;
      if (Math.abs(dx) > 40) move(dx < 0 ? 1 : -1);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
