/* #2189 Log review panel, design 19f. Queue: GET /api/workouts/review-queue.
   Save: type/RPE via V2SessionTags, then POST /api/workouts/{id}/review with the plan link. */
(function () {
  "use strict";
  var V = window.SessionDrawerView;
  var queue = [];
  var total = 0;
  var done = 0;
  var busy = false;
  var closed = false;
  var bound = false;
  var picker = null; // "plan" | "type" | null
  var cursor = 0;
  var noteOpen = false;
  var RPE = ["#e3f6dc", "#dff3c4", "#e7f0a4", "#f3e98a", "#f6d98a", "#f6c48a", "#f5b08a", "#f49a88", "#f18a86", "#ef7f86"];
  var TYPES = [
    { key: "easy", label: "Easy" },
    { key: "tempo", label: "Tempo" },
    { key: "interval", label: "Intervals" },
    { key: "longrun", label: "Long run" },
    { key: "race", label: "Race" },
  ];

  function esc(s) { return window.AppCommon ? window.AppCommon.escapeHtml(s == null ? "" : s) : String(s == null ? "" : s); }
  function host() { return document.getElementById("v3-log-review"); }
  function reduced() { return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches); }
  function isStrength(w) { return (w.kind || "").toLowerCase() === "strength" || /strength|plyo|mobility/i.test(w.type || ""); }
  function send(url, opts) {
    var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
    opts.credentials = "same-origin";
    return f(url, opts);
  }
  function planOf(w) { return w.plan_link || { options: [] }; }
  function choiceOf(w) {
    if (Object.prototype.hasOwnProperty.call(w, "_planChoice")) return w._planChoice;
    var pl = planOf(w);
    if (pl.current_planned_id) return pl.current_planned_id;
    if (pl.suggested_planned_id) return pl.suggested_planned_id;
    return null;
  }
  function optionById(w, id) {
    var opts = planOf(w).options || [];
    for (var i = 0; i < opts.length; i++) if (opts[i].planned_id === id) return opts[i];
    return null;
  }
  function weekHead(pl) {
    function bit(iso) {
      if (!iso || iso.length < 10) return "";
      var months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
      return String(parseInt(iso.slice(8, 10), 10)) + " " + months[parseInt(iso.slice(5, 7), 10) - 1];
    }
    var a = bit(pl.week_start), b = bit(pl.week_end);
    if (a && b && a.slice(-3) === b.slice(-3)) return a.split(" ")[0] + " – " + b;
    return a && b ? a + " – " + b : "";
  }
  function metrics(w) {
    var p = [];
    if (w.km != null) p.push((Math.round(Number(w.km) * 10) / 10).toFixed(1) + " km");
    if (w.duration_seconds && V) p.push(V.fmtDur(w.duration_seconds));
    if (w.km > 0 && w.duration_seconds > 0 && V) p.push(V.fmtPace(w.duration_seconds / Number(w.km)));
    if (w.tss != null) p.push("<b>" + Math.max(0, Math.round(w.tss)) + " TSS</b>");
    return p.join(" · ");
  }
  function typeLabel(w) {
    if (w.race_id) return "Race";
    if (w.run_subtype) {
      var hit = TYPES.filter(function (t) { return t.key === w.run_subtype; })[0];
      return hit ? hit.label : (w.type_label || "Run");
    }
    return w.type_label || (isStrength(w) ? "Strength" : "Run");
  }
  function typeSuggested(w) { return !w.race_id && !!w.inferred_run_subtype && !w.run_subtype; }

  function planChipHtml(w) {
    var pl = planOf(w);
    var choice = choiceOf(w);
    var opt = choice ? optionById(w, choice) : null;
    function pretty(label) {
      var parts = String(label || "").split(" ");
      if (parts[0]) parts[0] = parts[0].charAt(0) + parts[0].slice(1).toLowerCase();
      return parts.join(" ");
    }
    var suggested = !pl.current_planned_id && pl.suggested_planned_id && choice === pl.suggested_planned_id;
    var solid = pl.current_planned_id && choice === pl.current_planned_id;
    if (!opt) {
      return '<button type="button" class="lr-chip lr-chip--neutral" id="lr-plan" aria-haspopup="listbox"><b>Not on the plan</b> ▾</button>';
    }
    var cls = "lr-chip lr-chip--plan" + (solid ? " lr-chip--solid" : " lr-chip--dash") + (suggested && !reduced() ? " lr-breathe" : "");
    var cap = suggested ? '<span class="lr-cap">PLAN · SUGGESTED</span>' : "";
    return '<button type="button" class="' + cls + '" id="lr-plan" aria-haspopup="listbox">' +
      '<span class="lr-dot" aria-hidden="true"></span><span class="lr-chip-t">' + cap +
      "<b>" + esc(pretty(opt.day_label)) + " · " + esc(opt.name) + "</b></span><span aria-hidden=\"true\">▾</span></button>";
  }

  function rpeHtml(w) {
    var cur = w.session_effort || (w.rpe_suggested ? w.suggested_rpe : null);
    var html = "";
    for (var n = 1; n <= 10; n++) {
      html += '<button type="button" class="rv-pick lr-rpe' + (cur === n ? " is-on" : "") + '" data-rpe="' + n +
        '" style="background:' + RPE[n - 1] + '" aria-label="RPE ' + n + '"' + (cur === n ? ' aria-pressed="true"' : "") + ">" + n + "</button>";
    }
    return html;
  }

  function cardHtml(w) {
    var step = Math.min(done + 1, total);
    var src = w.source ? '<span class="lr-src">' + esc(w.source) + "</span>" : "";
    var day = V ? V.fmtDay(w.date) : esc(w.date);
    var typeCls = "lr-chip lr-chip--type" + (typeSuggested(w) ? " lr-chip--dash" : " lr-chip--solid") + (typeSuggested(w) && !reduced() ? " lr-breathe lr-breathe--green" : "");
    var cap = typeSuggested(w) ? '<span class="lr-cap">SUGGESTED</span>' : "";
    var peeks = "";
    if (queue.length > 1) peeks += '<i class="lr-peek" aria-hidden="true"></i>';
    if (queue.length > 2) peeks += '<i class="lr-peek lr-peek--2" aria-hidden="true"></i>';
    return '<div class="lr-stack' + (peeks ? " lr-stack--peek" : "") + '">' + peeks +
      '<div class="lr-card" data-wid="' + esc(w.id) + '">' +
      '<div class="lr-left"><div class="lr-meta"><span class="lr-step" id="lr-step" aria-live="polite">' + step + " of " + total + "</span>" + src +
      '<span class="lr-day">' + esc(day) + "</span></div>" +
      '<div class="sd-name lr-name">' + esc(w.name_display || w.name || "Session") + "</div>" +
      '<p class="lr-metrics">' + metrics(w) + "</p></div>" +
      '<div class="lr-mid"><div class="lr-chips">' +
      '<span class="lr-anchor"><button type="button" class="' + typeCls + '" id="lr-type" aria-haspopup="listbox"><span class="lr-chip-t">' + cap + '<b>' + esc(typeLabel(w)) + '</b></span><span class="lr-caret" aria-hidden="true">▾</span></button>' +
      (picker === "type" ? menuHtml(w) : "") + "</span>" +
      '<span class="lr-anchor">' + planChipHtml(w) + (picker === "plan" ? menuHtml(w) : "") + "</span></div>" +
      '<div class="lr-rpes" id="lr-pills" role="group" aria-label="RPE">' + rpeHtml(w) + "</div></div>" +
      '<div class="lr-acts"><button type="button" class="rv-btn rv-btn--lime lr-save" id="v3-review-save">Save <span class="lr-check" aria-hidden="true">✓</span><span class="lr-key">Enter</span></button>' +
      '<div class="lr-acts-2"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm lr-ghost" id="v3-review-skip">Skip →</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm lr-ghost" id="lr-note">Note</button></div></div>' +
      '<div class="lr-note-row" id="lr-note-row"' + (noteOpen ? "" : " hidden") + '><input class="lr-note" id="v3-review-notes" aria-label="Note" placeholder="Note" value="' + esc(w.remarks || "") + '"></div>' +
      '<p class="lr-err" id="v3-review-error" role="alert" hidden></p>' +
      "</div></div>";
  }

  function menuHtml(w) {
    if (picker === "type") {
      var html = '<div class="lr-drop lr-drop--type" id="lr-drop" role="listbox">';
      TYPES.forEach(function (t, i) {
        html += '<button type="button" class="lr-opt' + (i === cursor ? " is-on" : "") + '" data-type="' + t.key + '" role="option">' + esc(t.label) + "</button>";
      });
      return html + "</div>";
    }
    if (picker !== "plan") return "";
    var pl = planOf(w);
    var html = '<div class="lr-drop" id="lr-drop" role="listbox"><div class="lr-drop-h"><b>THIS WEEK\'S PLAN · ' + esc(weekHead(pl)) +
      '</b><span>↑↓ then Enter</span></div>';
    (pl.options || []).forEach(function (o, i) {
      var on = i === cursor;
      html += '<button type="button" class="lr-opt' + (on ? " is-on" : "") + (o.selectable ? "" : " is-off") +
        '" data-plan="' + esc(o.planned_id) + '" role="option"' + (o.selectable ? "" : " disabled") + ">" +
        '<span class="lr-opt-d">' + esc(o.day_label) + "</span><span class=\"lr-opt-n\"><b>" + esc(o.name) +
        "</b><span>" + esc(o.reason || "") + "</span></span><span class=\"lr-opt-t\">" +
        (o.planned_tss == null ? "" : esc(String(o.planned_tss))) + "</span></button>";
    });
    var noneOn = cursor === (pl.options || []).length;
    html += '<div class="lr-drop-div"></div><button type="button" class="lr-opt lr-opt--none' + (noneOn ? " is-on" : "") +
      '" data-plan="" role="option"><span class="lr-opt-n"><b>＋ Not on the plan</b><span>an extra session · counts as unplanned TSS</span></span></button></div>';
    return html;
  }

  function render() {
    var h = host();
    if (!h) return;
    if (closed || !queue.length) { h.hidden = true; h.innerHTML = ""; return; }
    h.hidden = false;
    h.classList.remove("lr-done");
    h.innerHTML = cardHtml(queue[0]);
    wire(queue[0]);
  }

  function wire(w) {
    var $ = function (id) { return document.getElementById(id); };
    $("v3-review-save").onclick = function () { save(w); };
    $("v3-review-skip").onclick = skip;
    $("lr-type").onclick = function (e) { e.stopPropagation(); openPicker("type", w); };
    $("lr-plan").onclick = function (e) { e.stopPropagation(); openPicker("plan", w); };
    $("lr-note").onclick = function () {
      noteOpen = true;
      var row = $("lr-note-row");
      if (row) { row.hidden = false; var n = $("v3-review-notes"); if (n) n.focus(); }
    };
    hRpe(w);
    var drop = $("lr-drop");
    if (drop) {
      drop.onclick = function (e) { e.stopPropagation(); };
      drop.querySelectorAll("[data-type]").forEach(function (b) {
        b.onclick = function () { pickType(w, b.getAttribute("data-type")); };
      });
      drop.querySelectorAll("[data-plan]").forEach(function (b) {
        b.onclick = function () { if (b.disabled) return; pickPlan(w, b.getAttribute("data-plan") || null); };
      });
    }
    ["v3-review-save", "v3-review-skip"].forEach(function (id) {
      var b = $(id); if (!b) return;
      b.addEventListener("pointerdown", function () { b.classList.add("lr-press"); });
      ["pointerup", "pointerleave", "pointercancel"].forEach(function (ev) {
        b.addEventListener(ev, function () { b.classList.remove("lr-press"); });
      });
    });
  }

  function hRpe(w) {
    var box = document.getElementById("lr-pills");
    if (!box) return;
    box.querySelectorAll("[data-rpe]").forEach(function (b) {
      b.onclick = function () { setRpe(w, parseInt(b.getAttribute("data-rpe"), 10)); };
    });
  }

  // One shared event: the Log row, Home and the Week board listen to it. Values are what the server returned.
  function announce(w, field, body) {
    var d = { id: String(w.id), source: "card", field: field };
    if (body && body.tss != null) d.tss = body.tss;
    if (field === "session_effort") d.session_effort = body && body.session_effort !== undefined ? body.session_effort : w.session_effort;
    if (field === "run_subtype") d.run_subtype = body && body.run_subtype !== undefined ? body.run_subtype : w.run_subtype;
    if (field === "plan") d.plan_label = planLabel(w);
    if (field === "note") d.note = w.remarks || "";
    try { window.dispatchEvent(new CustomEvent("review:changed", { detail: d })); } catch (e) { /* ignore */ }
  }

  function planLabel(w) {
    var opt = choiceOf(w) ? optionById(w, choiceOf(w)) : null;
    return opt ? opt.name : "";
  }

  function setRpe(w, n) {
    var api = window.V2SessionTags;
    if (!api || !api.patch) { w.session_effort = n; render(); return; }
    var prev = { e: w.session_effort, s: w.rpe_suggested };
    function attempt() {
      api.patch(w.id, { session_effort: n }, function (body, err) {
        if (err) { w.session_effort = prev.e; w.rpe_suggested = prev.s; render(); return fail("Could not save RPE.", attempt); }
        w.session_effort = body && body.session_effort !== undefined ? body.session_effort : n;
        if (body && body.tss != null) w.tss = body.tss;
        w.rpe_suggested = false;
        render();
        announce(w, "session_effort", body);
      });
    }
    attempt();
  }

  function pickType(w, key) {
    var api = window.V2SessionTags;
    picker = null;
    function donePick(body) {
      w.run_subtype = body && body.run_subtype !== undefined ? body.run_subtype : key;
      w.inferred_run_subtype = null;
      if (body && body.tss != null) w.tss = body.tss;
      render();
      announce(w, "run_subtype", body);
    }
    if (!api || !api.patch) return donePick();
    function attempt() {
      api.patch(w.id, { run_subtype: key }, function (body, err) {
        if (err) { render(); return fail("Could not save the type.", attempt); }
        donePick(body);
      });
    }
    attempt();
  }

  // The other way: a change made in the Log row shows in the card when it is the same session.
  window.addEventListener("review:changed", function (ev) {
    var d = ev && ev.detail;
    if (!d || d.source !== "row" || !d.id) return;
    var hit = queue.filter(function (q) { return String(q.id) === String(d.id); })[0];
    if (!hit) return;
    if (d.field === "run_subtype") { hit.run_subtype = d.run_subtype; hit.inferred_run_subtype = null; }
    if (d.field === "session_effort") { hit.session_effort = d.session_effort; hit.rpe_suggested = false; }
    if (d.tss != null) hit.tss = d.tss;
    if (queue[0] === hit) render();
  });

  function openPicker(which, w) {
    picker = picker === which ? null : which;
    cursor = 0;
    if (which === "plan" && picker) {
      var id = choiceOf(w);
      var opts = planOf(w).options || [];
      var idx = opts.findIndex(function (o) { return o.planned_id === id; });
      cursor = idx >= 0 ? idx : opts.length;
    }
    render();
  }

  function pickPlan(w, id) {
    w._planChoice = id || null;
    picker = null;
    render();
  }

  function closePicker() { picker = null; render(); }

  function close() { closed = true; busy = false; picker = null; var h = host(); if (h) { h.hidden = true; h.innerHTML = ""; } }

  function advance(exitCls) {
    var h = host(), stage = h && h.querySelector(".lr-card");
    done += 1;
    queue.shift();
    noteOpen = false;
    picker = null;
    function next() {
      busy = false;
      if (!queue.length) return finish();
      render();
      var st = host() && host().querySelector(".lr-card");
      if (st && !reduced()) { st.classList.add("lr-entering"); setTimeout(function () { st.classList.remove("lr-entering"); }, 400); }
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
    h.innerHTML = '<button type="button" class="lr-allbtn" id="lr-all"><span class="lr-all-t" role="status">All reviewed ✓</span></button>';
    var t = setTimeout(close, 1500);
    document.getElementById("lr-all").onclick = function () { clearTimeout(t); close(); };
  }

  function fail(msg, retry) {
    busy = false;
    var e = document.getElementById("v3-review-error");
    if (!e) return;
    e.hidden = false;
    e.textContent = msg || "Could not save. Press Save to retry.";
    if (retry) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "lr-retry"; b.id = "lr-retry"; b.textContent = "Retry";
      b.onclick = function () { e.hidden = true; retry(); };
      e.appendChild(b);
    }
  }

  function homeChanged() {
    try { window.dispatchEvent(new CustomEvent("review:changed", { detail: { remaining: queue.length } })); } catch (e) { /* ignore */ }
  }

  function linkBody(w) {
    if (!w.plan_link) return null;
    var pl = planOf(w);
    var choice = choiceOf(w);
    if (!choice) return { planned_id: null, link: "none" };
    if (choice === pl.current_planned_id) return { planned_id: choice, link: "keep" };
    return { planned_id: choice, link: "set" };
  }

  function save(w) {
    if (busy) return;
    busy = true;
    var noteEl = document.getElementById("v3-review-notes");
    var note = noteEl && noteOpen ? noteEl.value.trim() : "";
    var p = (note && note !== (w.remarks || ""))
      ? send("/api/workouts/" + encodeURIComponent(w.id), { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ remarks: note }) })
      : Promise.resolve({ ok: true });
    var body = linkBody(w);
    p.then(function (r) {
      if (r && r.ok === false) throw new Error("note");
      var opts = { method: "POST" };
      if (body) {
        opts.headers = { "Content-Type": "application/json" };
        opts.body = JSON.stringify(body);
      }
      return send("/api/workouts/" + encodeURIComponent(w.id) + "/review", opts);
    }).then(function (r) {
      if (r && r.status === 409) {
        return r.json().then(function (j) {
          var msg = (j && (j.detail || j.message)) || "That session can't be linked";
          return send("/api/workouts/" + encodeURIComponent(w.id) + "/plan-options", { method: "GET" }).then(function (g) {
            return (g && g.ok ? g.json() : null).then(function (fresh) {
              if (fresh) { w.plan_link = fresh; delete w._planChoice; }
              fail(typeof msg === "string" ? msg : "That session can't be linked");
            });
          });
        });
      }
      if (!r || !r.ok) throw new Error("review");
      if (window.RevampUI && window.RevampUI.showToast) window.RevampUI.showToast("Saved");
      if (note && note !== (w.remarks || "")) { w.remarks = note; announce(w, "note"); }
      if (body) announce(w, "plan");
      advance("lr-exit-left");
      homeChanged();
    }).catch(function () { fail(); });
  }

  function skip() {
    if (busy || !queue.length) return;
    busy = true;
    var w = queue[0];
    send("/api/workouts/" + encodeURIComponent(w.id) + "/review", { method: "POST" })
      .then(function (r) { if (!r || !r.ok) throw new Error(); advance("lr-exit-down"); homeChanged(); })
      .catch(function () { fail("Could not skip. Try again."); });
  }

  function moveCursor(w, dir) {
    if (picker === "type") {
      cursor = (cursor + dir + TYPES.length) % TYPES.length;
    } else if (picker === "plan") {
      var n = (planOf(w).options || []).length + 1;
      cursor = (cursor + dir + n) % n;
    }
    render();
  }

  function bind() {
    if (bound) return;
    bound = true;
    document.addEventListener("click", function () { if (picker) closePicker(); });
    document.addEventListener("keydown", function (e) {
      var h = host();
      if (!h || h.hidden || closed || e.ctrlKey || e.metaKey || e.altKey) return;
      var t = e.target, tag = t && t.tagName;
      var typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if (e.key === "Escape") {
        if (picker) { e.preventDefault(); closePicker(); return; }
        if (!document.querySelector(".rv-drawer:not([hidden])")) close();
        return;
      }
      if (picker && queue.length && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
        e.preventDefault();
        moveCursor(queue[0], e.key === "ArrowDown" ? 1 : -1);
        return;
      }
      if (picker && e.key === "Enter" && queue.length) {
        e.preventDefault();
        var w = queue[0];
        if (picker === "type") pickType(w, TYPES[cursor].key);
        else {
          var opts = planOf(w).options || [];
          if (cursor >= opts.length) pickPlan(w, null);
          else if (opts[cursor].selectable) pickPlan(w, opts[cursor].planned_id);
        }
        return;
      }
      if (typing || document.querySelector(".rv-drawer:not([hidden])")) return;
      if (e.key === "Enter") { if (tag === "BUTTON") return; e.preventDefault(); if (queue.length) save(queue[0]); }
      else if ((e.key === "s" || e.key === "S") && queue.length) { e.preventDefault(); skip(); }
      else if ((e.key === "p" || e.key === "P") && queue.length) { e.preventDefault(); openPicker("plan", queue[0]); }
      else if (/^[0-9]$/.test(e.key) && queue.length) {
        var n = e.key === "0" ? 10 : parseInt(e.key, 10);
        if (n >= 1) setRpe(queue[0], n);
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
        total = queue.length; done = 0; closed = false; busy = false; picker = null; noteOpen = false;
        bind();
        render();
      })
      .catch(function () {
        h.hidden = false;
        h.innerHTML = '<p class="sd-sub">Could not load the sessions to review. <button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" id="v3-review-retry">Retry</button></p>';
        document.getElementById("v3-review-retry").onclick = boot;
      });
  }

  window.V3LogReview = { reload: boot };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
