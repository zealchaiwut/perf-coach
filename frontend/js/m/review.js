/* #2365 phone Log (17c), session detail (17j) and review (17d). Reads the cached bundle only; every change is queued
   in the outbox. The server owns every number (type, TSS, pace, HR validity, laps); this file only formats and lays out. */
(function (global) {
  "use strict";
  var F = global.MFormat;
  var TYPES = [["easy", "Easy"], ["longrun", "Long"], ["tempo", "Tempo"], ["interval", "Intervals"], ["race", "Race"]];
  var HINTS = ["", "very easy", "easy", "light", "steady", "moderate", "firm", "hard, could do 3 more", "very hard", "near max", "max"];
  var state = { filter: "all", queue: null, i: 0, bundle: null };

  function esc(s) { return global.AppCommon ? global.AppCommon.escapeHtml(String(s == null ? "" : s)) : String(s == null ? "" : s); }
  function main() { return document.getElementById("m-main"); }
  function setHead(title, sub) {
    var t = document.getElementById("m-title"), s = document.getElementById("m-sub");
    if (t) t.textContent = title;
    if (s) s.textContent = sub || "";
  }
  function go(path) { history.pushState(null, "", path); route(); }

  function waiting(b) { return (b.review_queue || []).filter(function (s) { return !s.reviewed_at; }); }
  function entriesOf(b) {
    var out = [];
    ((b.log && b.log.weeks) || []).forEach(function (w) { (w.entries || []).forEach(function (e) { if (!e.row_kind) out.push(e); }); });
    return out;
  }
  function findEntry(b, id) { return entriesOf(b).filter(function (e) { return String(e.id) === String(id); })[0] || null; }

  function chip(e) {
    var q = e.type_state === "suggested" ? "?" : "";
    return '<span class="m-chip m-ty-' + esc(F.typeClass({ session_type: e.type_label || e.kind_label })) + '">' + esc((e.type_label || e.kind_label || "Session") + q) + "</span>";
  }
  function meta(e) {
    var strength = F.isStrength(e);
    var bits = [F.shortDay(e.date)];
    if (e.distance_km) bits.push(Number(e.distance_km).toFixed(1) + " km");
    if (!strength && e.average_pace_seconds_per_km) bits.push(F.pace(e.average_pace_seconds_per_km) + " /km");
    if (strength && e.duration_seconds) bits.push(Math.round(e.duration_seconds / 60) + " min");
    if (strength && e.exercise_count) bits.push(e.exercise_count + " exercises");
    if (e.session_effort) bits.push("RPE " + e.session_effort);
    if (e.type_state === "suggested") bits.push("to review");
    return bits.join(" · ");
  }

  /* ---------- Log (17c) ---------- */
  function rowHtml(e, pending) {
    return '<button type="button" class="m-week-card m-log-row' + (pending[e.id] ? " m-log-row--review" : "") + '" data-open="' + esc(e.id) + '">' +
      chip(e) + "<b>" + esc(e.display_name || e.title || "Session") + "</b><span>" + esc(meta(e)) + "</span>" +
      '<span class="m-mono m-log-tss">' + (e.tss != null ? esc(Math.round(e.tss)) + " TSS" : "—") + "</span></button>";
  }
  function logHtml(b) {
    var pend = {};
    waiting(b).forEach(function (s) { pend[s.id] = 1; });
    var n = Object.keys(pend).length;
    var keep = function (e) {
      return state.filter === "runs" ? !F.isStrength(e) : state.filter === "strength" ? F.isStrength(e) : state.filter === "review" ? !!pend[e.id] : true;
    };
    var filters = [["all", "All"], ["runs", "Runs"], ["strength", "Strength"], ["review", "To review" + (n ? " " + n : "")]];
    var html = '<div class="m-filters" role="tablist">' + filters.map(function (f) {
      return '<button type="button" class="m-pill' + (state.filter === f[0] ? " m-pill--on" : "") + '" data-filter="' + f[0] + '">' + esc(f[1]) + "</button>";
    }).join("") + "</div>";
    if (n && state.filter === "review") html += '<a class="m-primary" href="/m/log/review">Review ' + n + " now ›</a>";
    var shown = 0;
    ((b.log && b.log.weeks) || []).slice().sort(function (a, c) { return a.week_start < c.week_start ? 1 : -1; }).forEach(function (w) {
      var rows = (w.entries || []).filter(function (e) { return !e.row_kind && keep(e); });
      if (!rows.length) return;
      shown += rows.length;
      var sm = w.summary || {};
      html += '<div class="m-card"><div class="m-row"><span class="m-kicker m-kicker--grey">' +
        esc((w.label === "This week" ? "THIS WEEK · " : "") + F.weekRange(w.week_start, w.week_end)) + '</span><span class="m-mono m-muted"><b>' +
        esc(Math.round(sm.total_tss || 0)) + "</b> TSS · " + esc((sm.total_distance_km || 0).toFixed(1)) + " km</span></div>" +
        rows.map(function (e) { return rowHtml(e, pend); }).join("") + "</div>";
    });
    if (!shown) html += '<div class="m-card"><b>' + (state.filter === "review" ? "All reviewed" : "Nothing logged yet") + '</b><p class="m-muted">' +
      (state.filter === "review" ? "Nothing waiting for a review." : "Sessions from the last 21 days show here.") + "</p></div>";
    return html + '<span class="m-muted m-foot">Pull down to sync · older weeks load when online</span>';
  }
  function showLog(b) {
    setHead("Log", "synced from Strava + Stryd");
    var m = main();
    m.innerHTML = logHtml(b);
    m.querySelectorAll("[data-filter]").forEach(function (x) {
      x.onclick = function () { state.filter = x.getAttribute("data-filter"); showLog(b); };
    });
    m.querySelectorAll("[data-open]").forEach(function (x) {
      x.onclick = function () { go("/m/log/" + encodeURIComponent(x.getAttribute("data-open"))); };
    });
  }

  /* ---------- Session detail (17j) ---------- */
  function tile(label, val) { return '<div class="m-tile"><span class="m-muted">' + label + '</span><b class="m-mono">' + esc(val == null || val === "" ? "—" : val) + "</b></div>"; }
  function detailHtml(b, id) {
    var e = findEntry(b, id), d = (b.session_detail || {})[id];
    if (!e) return '<a class="m-back" href="/m/log">‹ Log</a><div class="m-card"><b>Session not on this phone</b><p class="m-muted">Only the last 21 days are kept offline.</p></div>';
    var t = (d && d.tiles) || {}, strength = F.isStrength(e);
    var hr = t.avg_hr ? "HR " + t.avg_hr : "HR —";
    var html = '<a class="m-back" href="/m/log">‹ Log</a>' +
      '<div class="m-card"><div class="m-row"><span>' + chip(e) + (e.source ? ' <span class="m-chip">' + esc(String(e.source).charAt(0).toUpperCase() + String(e.source).slice(1)) + "</span>" : "") +
      '</span><span class="m-muted">' + esc(F.prettyDay(e.date)) + "</span></div><h2>" + esc(e.display_name || e.title || "Session") + "</h2>" +
      '<div class="m-tiles m-tiles--4">' + tile("km", t.distance_km != null ? Number(t.distance_km).toFixed(2) : "") +
      tile("time", F.clock(t.duration_seconds)) + tile(strength ? "sets" : "pace", strength ? (e.sets_summary || "") : F.pace(t.pace_seconds_per_km)) +
      tile("TSS", t.tss != null ? Math.round(t.tss) : "") + "</div>" +
      '<div class="m-row"><span class="m-chip">' + (e.session_effort ? "RPE " + esc(e.session_effort) : "RPE —") + '</span><span class="m-muted m-mono">' + esc(hr) + "</span></div></div>";
    var laps = (d && d.laps) || [];
    if (laps.length) {
      html += '<div class="m-card"><div class="m-row"><span class="m-kicker m-kicker--grey">LAPS · PACE</span><span class="m-muted">' + laps.length + ' laps</span></div><div class="m-laps">' +
        laps.map(function (l) { return '<i style="height:' + esc(l.bar_pct) + '%" title="' + esc(F.pace(l.pace_seconds_per_km)) + ' /km · ' + (l.avg_hr ? esc(l.avg_hr) + ' bpm' : 'HR —') + '"></i>'; }).join("") + "</div>" +
        "";
    html += "</div>";
    }
    var secs = (d && d.run_sections) || [];
    if (secs.length) {
      html += '<div class="m-card"><span class="m-kicker m-kicker--grey">SECTIONS · PLAN VS DONE</span>' + secs.map(function (s) {
        var x = s.done;
        return '<div class="m-next"><span><b>' + esc(s.name) + "</b><br><span class=\"m-muted\">" + esc(s.target || "") + (x ? " · done " + esc(x.elapsed) +
          (x.distance_km ? " · " + esc(Number(x.distance_km).toFixed(1)) + " km" : "") : " · not done") + "</span></span></div>";
      }).join("") + "</div>";
    }
    var sd = d && d.strength_detail;
    if (sd && (sd.groups || []).length) {
      html += '<div class="m-card"><span class="m-kicker m-kicker--grey">STRENGTH SETS</span>' + sd.groups.map(function (g) {
        return g.exercises.map(function (x) { return '<div class="m-next"><span><b>' + esc(x.name) + '</b></span><span class="m-mono">' + esc(x.summary) + "</span></div>"; }).join("");
      }).join("") + "</div>";
    }
    var href = (strength ? "/strength-view?id=" : "/run-view?id=") + encodeURIComponent(id);
    return html + '<a class="m-card m-card--glass m-web" href="' + href + '">Route, power stream and effort chart load when online · Open on web ›</a>';
  }
  function showDetail(b, id) {
    setHead("Session", "cached · works offline");
    main().innerHTML = detailHtml(b, id);
    main().querySelector(".m-back").onclick = function (ev) { ev.preventDefault(); go("/m/log"); };
  }

  /* ---------- Review (17d) ---------- */
  function suggestedType(s) { return s.run_subtype || s.inferred_run_subtype || null; }
  function reviewHtml(b) {
    var q = state.queue, s = q[state.i], n = q.length;
    var det = (b.session_detail || {})[s.id] || {}, t = det.tiles || {};
    var sug = suggestedType(s), rpe = state.pick.rpe;
    var isRun = !F.isStrength({ kind: s.kind }) && !s.race_id;
    var segs = q.map(function (_, k) { return "<i" + (k <= state.i ? ' class="on"' : "") + "></i>"; }).join("");
    var facts = [s.km != null ? Number(s.km).toFixed(1) + " km" : "", F.clock(s.duration_seconds), F.pace(t.pace_seconds_per_km) ? F.pace(t.pace_seconds_per_km) + " /km" : "",
      t.avg_hr ? "HR " + t.avg_hr : ""].filter(Boolean).join(" · ");
    var laps = det.laps || [];
    var html = '<div class="m-row m-rv-top"><span></span><button type="button" class="m-pill" id="m-rv-skip">Skip</button></div>' +
      '<div class="m-segs" aria-hidden="true">' + segs + "</div>" +
      '<div class="m-card"><div class="m-row"><span><span class="m-chip m-ty-' + esc(F.typeClass({ session_type: s.type_label })) + '">' + esc(s.type_label || "Run") + '</span> <span class="m-muted">' +
      esc([s.source, F.prettyDay(s.date)].filter(Boolean).join(" · ")) + "</span></span></div><h2>" + esc(s.name_display || s.name || "Session") + "</h2>" +
      '<span class="m-mono">' + esc(facts) + "</span>" +
      (laps.length ? '<div class="m-laps">' + laps.map(function (l) { return '<i style="height:' + esc(l.bar_pct) + '%"></i>'; }).join("") + "</div>" : "") + "</div>" +
      '<div class="m-card">';
    if (isRun) {
      html += '<span class="m-kicker m-kicker--grey">TYPE</span><div class="m-types">' + TYPES.map(function (x) {
        var on = state.pick.type === x[0];
        return '<button type="button" class="m-type' + (on ? " on" : "") + '" data-type="' + x[0] + '" aria-pressed="' + on + '">' + x[1] + (on && x[0] === sug && !s.run_subtype ? " ✓ suggested" : "") + "</button>";
      }).join("") + "</div>";
    }
    html += '<div class="m-row"><span class="m-kicker m-kicker--grey">HOW HARD? RPE</span><span class="m-muted">' + (rpe ? esc(rpe + " = " + HINTS[rpe]) : "") + "</span></div>" +
      '<div class="m-rpe">' + [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(function (k) {
        return '<button type="button" data-rpe="' + k + '" aria-pressed="' + (rpe === k) + '" class="' + (rpe === k ? "on" : "") + '">' + k + "</button>";
      }).join("") + '</div><textarea id="m-review-notes" class="m-note" placeholder="Note (optional)…">' + esc(state.pick.note) + "</textarea></div>" +
      '<div class="m-row m-rv-actions"><a class="m-keep" href="/m/log/' + encodeURIComponent(s.id) + '" id="m-rv-open">Open full session</a>' +
      '<button type="button" class="m-primary" id="m-rv-save">Save and next ✓</button></div>';
    return html;
  }
  function pickFor(s) {
    return { type: suggestedType(s), rpe: s.session_effort || s.suggested_rpe || null, note: s.remarks || "" };
  }
  function showReview(b) {
    var q = state.queue;
    if (!q || state.i >= q.length) { setHead("Log", "synced from Strava + Stryd"); go("/m/log"); return; }
    var s = q[state.i];
    setHead("Review · " + (state.i + 1) + " of " + q.length, "");
    var m = main();
    m.innerHTML = reviewHtml(b);
    var sync = function () { var ta = document.getElementById("m-review-notes"); if (ta) state.pick.note = ta.value; };
    m.querySelectorAll("[data-type]").forEach(function (x) { x.onclick = function () { sync(); state.pick.type = x.getAttribute("data-type"); showReview(b); }; });
    m.querySelectorAll("[data-rpe]").forEach(function (x) { x.onclick = function () { sync(); state.pick.rpe = parseInt(x.getAttribute("data-rpe"), 10); showReview(b); }; });
    document.getElementById("m-rv-skip").onclick = function () { state.i += 1; state.pick = state.queue[state.i] ? pickFor(state.queue[state.i]) : {}; showReview(b); };
    document.getElementById("m-rv-open").onclick = function (ev) { ev.preventDefault(); go("/m/log/" + encodeURIComponent(s.id)); };
    document.getElementById("m-rv-save").onclick = function () { sync(); save(b, s); };
  }
  /** Queue the review, then update the cached bundle at once so the badge and Home follow. */
  function save(b, s) {
    var p = state.pick, payload = { workout_id: s.id, reviewed: true, updated_at: new Date().toISOString() };
    if (p.type) payload.run_subtype = p.type;
    if (p.rpe) payload.rpe = p.rpe;
    if (p.note && p.note !== (s.remarks || "")) payload.notes = p.note;
    var op = MStore.newOp("review_session", payload);
    MStore.putOutbox(op).then(function () {
      return MStore.getBundle();
    }).then(function (row) {
      var pl = row && row.payload;
      if (pl) {
        pl.review_queue = (pl.review_queue || []).filter(function (x) { return x.id !== s.id; });
        pl.review = { count: pl.review_queue.length };
        if (pl.home) pl.home.review_count = pl.review_queue.length;
        var e = findEntry(pl, s.id);
        if (e) { e.type_state = "reviewed"; if (p.rpe) e.session_effort = p.rpe; if (p.type) e.run_subtype = p.type; }
        return MStore.setBundle(pl, null).then(function () { global.dispatchEvent(new CustomEvent("pc:bundle", { detail: pl })); return pl; });
      }
    }).then(function (pl) {
      if (global.MSync && MSync.flush) MSync.flush();
      state.i += 1;
      state.pick = state.queue[state.i] ? pickFor(state.queue[state.i]) : {};
      showReview(pl || b);
    });
  }

  function route() {
    var p = location.pathname.replace(/\/+$/, "");
    var main_ = main();
    if (main_) main_.innerHTML = '<div class="m-skel"></div><div class="m-skel"></div>';
    MStore.getBundle().then(function (row) {
      var b = (row && row.payload) || {};
      state.bundle = b;
      if (p === "/m/log/review") {
        if (!state.queue) { state.queue = waiting(b); state.i = 0; state.pick = state.queue[0] ? pickFor(state.queue[0]) : {}; }
        showReview(b);
        return;
      }
      state.queue = null;
      var m = /^\/m\/log\/([^/]+)$/.exec(p);
      if (m) showDetail(b, decodeURIComponent(m[1]));
      else showLog(b);
    });
  }

  function open() {
    window.addEventListener("popstate", route);
    window.addEventListener("pc:bundle", function (e) {
      if (location.pathname.replace(/\/+$/, "") === "/m/log") showLog(e.detail);
    });
    route();
  }
  global.MReview = { open: open };
})(typeof window !== "undefined" ? window : this);
