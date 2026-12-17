/* #2189 Log review panel on the shared session-drawer parts (board 15 SessionDrawer, 13 StrengthSession).
   Queue: GET /api/workouts/review-queue (same list as Home). Save: PATCH + POST /api/workouts/{id}/review. */
(function () {
  "use strict";
  var V = window.SessionDrawerView;
  var queue = [];
  var total = 0;      // size of the queue when the panel opened
  var done = 0;       // sessions saved or skipped so far
  var busy = false;
  var closed = false;
  var bound = false;
  var detail = {};    // workout id -> html of the section summaries / set chips

  function esc(s) { return window.AppCommon ? window.AppCommon.escapeHtml(s == null ? "" : s) : String(s == null ? "" : s); }
  function host() { return document.getElementById("v3-log-review"); }
  function reduced() { return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); }
  function isStrength(w) { return (w.kind || "").toLowerCase() === "strength" || /strength|plyo|mobility/i.test(w.type || ""); }
  function send(url, opts) {
    var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
    opts.credentials = "same-origin";
    return f(url, opts).then(function (r) { if (!r || !r.ok) throw new Error("request failed"); return r; });
  }
  function chip(t, st) { return '<span class="sd-chip" style="' + (st || "background:#eef2fb;color:#33405e") + '">' + esc(t) + "</span>"; }

  function metrics(w) {
    var p = [];
    if (w.km != null) p.push((Math.round(Number(w.km) * 10) / 10).toFixed(1) + " km");
    if (w.duration_seconds) p.push(V.fmtDur(w.duration_seconds));
    if (w.km > 0 && w.duration_seconds > 0) p.push(V.fmtPace(w.duration_seconds / Number(w.km)));
    if (w.tss != null) p.push(Math.max(0, Math.round(w.tss)) + " TSS");
    return p.join(" · ");
  }

  function cardHtml(w, step) {
    var strength = isStrength(w);
    var pm = w.plan_match && (w.plan_match.planned_name || w.plan_match.name);
    var typeChip = w.race_id ? chip("Race", "background:#f4ffb8;color:#4a5a00")
      : chip(w.type_label || (strength ? "Strength" : "Run"), strength ? "background:#f1eaff;color:#5b21b6" : "background:#e3f6dc;color:#2d5e10");
    var src = w.source ? chip(w.source) : "";
    var sub = w.subtitle ? '<span class="sd-sub">' + esc(w.subtitle) + "</span>" : "";
    return '<div class="lr-card" data-wid="' + esc(w.id) + '">' +
      '<div class="lr-title"><span class="sd-row sd-wrap">' + typeChip + src + "</span>" +
      '<span class="sd-name">' + esc(w.name_display || w.name || "Session") + "</span>" + sub +
      '<span class="sd-sub">' + esc(V.fmtDay(w.date)) + "</span></div>" +
      '<p class="lr-metrics sd-sp">' + esc(metrics(w)) + "</p>" +
      '<div class="sd-plan lr-counts">' + (pm ? "<b>Counts for</b> " + esc(pm) : "<b>Unplanned</b>") + "</div>" +
      '<div class="lr-detail" id="lr-detail">' + (detail[w.id] || "") + "</div>" +
      '<div class="sd-pills lr-pills" id="lr-pills"></div>' +
      '<div class="lr-row"><input class="sd-ta lr-note" id="v3-review-notes" aria-label="Note" placeholder="Note" value="' + esc(w.remarks || "") + '">' +
      (strength ? '<button type="button" class="sd-btn" id="lr-log-sets">Log sets</button>' : "") + "</div>" +
      '<p class="sd-sub" id="v3-review-error" role="alert" hidden></p>' +
      '<span class="lr-check" aria-hidden="true">✓</span></div>';
  }

  function frameHtml(w) {
    var step = Math.min(done + 1, total);
    return '<div class="lr-head"><span class="lr-step" id="lr-step" aria-live="polite">Review · ' + step + " of " + total + "</span>" +
      '<span class="lr-bar" role="progressbar" aria-valuemin="0" aria-valuemax="' + total + '" aria-valuenow="' + done + '"><i id="lr-fill" style="transform:scaleX(' + (done / total) + ')"></i></span>' +
      '<button type="button" class="sd-btn" id="lr-skip-top">Skip</button>' +
      '<button type="button" class="sd-ibn" id="lr-close" aria-label="Close review" title="Close">✕</button></div>' +
      '<div class="lr-stage" id="lr-stage">' + cardHtml(w) + "</div>" +
      '<div class="lr-foot"><button type="button" class="sd-btn" id="v3-review-skip">Skip</button>' +
      '<button type="button" class="sd-btn" id="lr-open">Open full session</button>' +
      '<button type="button" class="sd-btn sd-btnp lr-save" id="v3-review-save">Save and next</button></div>';
  }

  function mountPills(w) {
    var h = document.getElementById("lr-pills");
    var api = window.V2SessionTags || window.V2FeelButtons;
    if (!h || !api) return;
    api.mount(h, {
      workoutId: w.id, isRun: !isStrength(w), runSubtype: w.run_subtype, suggestedSubtype: w.inferred_run_subtype, rpe: w.session_effort || (w.rpe_suggested ? w.suggested_rpe : null),
      onChange: function (b) {
        if (b && b.field === "session_effort") w.session_effort = b.rpe;
        if (b && b.field === "run_subtype") w.run_subtype = b.runSubtype;
        var el = h.querySelector('[data-tag="rpe"]');
        if (el && b && b.field === "session_effort") { el.classList.remove("lr-tick"); void el.offsetWidth; el.classList.add("lr-tick"); }
      },
    });
  }

  function loadDetail(w) {
    if (detail[w.id] != null) return;
    detail[w.id] = "";
    var strength = isStrength(w);
    var url = "/api/workouts/" + encodeURIComponent(w.id) + (strength ? "" : "/full?streams=none");
    fetch(url, { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (p) {
      if (!p) return;
      var html = strength ? V.strengthBoard(p.strength_board || { tiles: [], sections: [] }, "") : V.runSections(p.run_sections || []);
      detail[w.id] = html;
      var cur = queue[0], el = document.getElementById("lr-detail");
      if (cur && cur.id === w.id && el) el.innerHTML = html;
    }).catch(function () {});
  }

  function render() {
    var h = host();
    if (!h) return;
    if (closed || !queue.length) { h.hidden = true; h.innerHTML = ""; return; }
    h.hidden = false;
    h.classList.remove("lr-done");
    var w = queue[0];
    h.innerHTML = frameHtml(w);
    wire(w);
  }

  function wire(w) {
    mountPills(w);
    loadDetail(w);
    var $ = function (id) { return document.getElementById(id); };
    $("v3-review-save").onclick = function () { save(w); };
    $("v3-review-skip").onclick = skip;
    $("lr-skip-top").onclick = skip;
    $("lr-close").onclick = close;
    $("lr-open").onclick = function () {
      if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: w.id, kind: isStrength(w) ? "strength" : "run", date: w.date, runIds: [] });
    };
    var ls = $("lr-log-sets");
    if (ls) ls.onclick = function () {
      if (window.V2StrengthDrawer && window.V2StrengthDrawer.openEdit) window.V2StrengthDrawer.openEdit(w.id);
      else if (window.V2SessionEditor && window.V2SessionEditor.openWorkout) window.V2SessionEditor.openWorkout({ workoutId: w.id });
    };
    ["v3-review-save", "v3-review-skip", "lr-skip-top", "lr-open"].forEach(function (id) {
      var b = $(id); if (!b) return;
      b.addEventListener("pointerdown", function () { b.classList.add("lr-press"); });
      ["pointerup", "pointerleave", "pointercancel"].forEach(function (ev) { b.addEventListener(ev, function () { b.classList.remove("lr-press"); }); });
    });
  }

  function close() { closed = true; busy = false; var h = host(); if (h) { h.hidden = true; h.innerHTML = ""; } }

  /* Move to the next card with the given exit class; plain swap when motion is reduced. */
  function advance(exitCls, withCheck) {
    var h = host(), stage = document.getElementById("lr-stage");
    done += 1;
    queue.shift();
    var fill = document.getElementById("lr-fill");
    if (fill) fill.style.transform = "scaleX(" + (done / total) + ")";
    if (withCheck && stage) stage.classList.add("lr-checked");
    function next() {
      busy = false;
      if (!queue.length) return finish();
      render();
      var st = document.getElementById("lr-stage");
      if (st && !reduced()) { st.classList.add("lr-enter"); setTimeout(function () { st.classList.remove("lr-enter"); }, 400); }
    }
    if (!stage || reduced()) return next();
    stage.classList.add(exitCls);
    setTimeout(next, 300);
  }

  function finish() {
    var h = host();
    if (!h) return;
    h.hidden = false;
    h.classList.add("lr-done");
    var dots = "";
    for (var i = 0; i < 12; i++) dots += '<i style="--a:' + (i * 30) + 'deg;--d:' + (i % 3) + '"></i>';
    h.innerHTML = '<button type="button" class="lr-allbtn" id="lr-all"><span class="lr-all-t" role="status">All reviewed ✓</span>' +
      (reduced() ? "" : '<span class="lr-confetti" aria-hidden="true">' + dots + "</span>") + "</button>";
    var t = setTimeout(close, 1500);
    document.getElementById("lr-all").onclick = function () { clearTimeout(t); close(); };
  }

  function fail(msg) {
    busy = false;
    var e = document.getElementById("v3-review-error");
    if (!e) return;
    e.hidden = false;
    e.textContent = msg || "Could not save. Press Save and next to retry.";
  }

  function homeChanged() {
    try { window.dispatchEvent(new CustomEvent("review:changed", { detail: { remaining: queue.length } })); } catch (e) { /* ignore */ }
  }

  function save(w) {
    if (busy) return;
    busy = true;
    var noteEl = document.getElementById("v3-review-notes");
    var note = noteEl ? noteEl.value : "";
    var p = note !== (w.remarks || "")
      ? send("/api/workouts/" + encodeURIComponent(w.id), { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ remarks: note }) })
      : Promise.resolve();
    p.then(function () { return send("/api/workouts/" + encodeURIComponent(w.id) + "/review", { method: "POST" }); })
      .then(function () {
        if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast("Saved");
        advance("lr-exit-left", true);
        homeChanged();
      }).catch(function () { fail(); });
  }

  function skip() {
    if (busy || !queue.length) return;
    busy = true;
    var w = queue[0];
    send("/api/workouts/" + encodeURIComponent(w.id) + "/review", { method: "POST" })
      .then(function () { advance("lr-exit-down", false); homeChanged(); })
      .catch(function () { fail("Could not skip. Try again."); });
  }

  function bind() {
    if (bound) return;
    bound = true;
    document.addEventListener("keydown", function (e) {
      var h = host();
      if (!h || h.hidden || closed || e.ctrlKey || e.metaKey || e.altKey) return;
      var t = e.target, tag = t && t.tagName;
      var typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if (e.key === "Escape") { if (!document.querySelector(".rv-drawer:not([hidden])")) close(); return; }
      if (typing || document.querySelector(".rv-drawer:not([hidden])")) return;
      if (e.key === "Enter") { if (tag === "BUTTON") return; e.preventDefault(); if (queue.length) save(queue[0]); }
      else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        if (queue.length < 2 || busy) return;
        e.preventDefault();
        if (e.key === "ArrowRight") queue.push(queue.shift()); else queue.unshift(queue.pop());
        render();
      } else if (/^[1-9]$/.test(e.key) && queue.length) {
        var w = queue[0], n = parseInt(e.key, 10);
        var api = window.V2SessionTags;
        if (api && api.patch) {
          api.patch(w.id, { session_effort: n }, function (b, err) {
            if (err) return;
            w.session_effort = n;
            mountPills(w);
            var el = document.querySelector('#lr-pills [data-tag="rpe"]');
            if (el) el.classList.add("lr-tick");
          });
        }
      }
    });
  }

  function boot() {
    var h = host();
    if (!h) return;
    fetch("/api/workouts/review-queue", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (rows) {
        queue = Array.isArray(rows) ? rows : (rows && (rows.items || rows.workouts)) || [];
        total = queue.length; done = 0; closed = false; busy = false;
        bind();
        render();
      })
      .catch(function () {
        h.hidden = false;
        h.innerHTML = '<p class="sd-sub">Could not load the sessions to review. <button type="button" class="sd-btn" id="v3-review-retry">Retry</button></p>';
        document.getElementById("v3-review-retry").onclick = boot;
      });
  }

  window.V3LogReview = { reload: boot };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
