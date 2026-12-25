/* Home v4 Daily check-in (#2152): one state object shared with the inline check-in in Your days.
   Renders payload checkin as given; saves each field alone via PATCH /api/body-log. No calculation here. */
(function () {
  "use strict";
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); };
  var state = { weight_kg: null, feet: null, steps: null, fields: {}, status: {}, dirty: false };
  var host = null, onChanged = null, timer = 0, pending = null;

  function set(daily) {
    daily = daily || {};
    ["weight_kg", "feet", "steps"].forEach(function (k) { if (daily[k] !== undefined) state[k] = daily[k]; });
    if (daily.fields) state.fields = daily.fields;
  }
  /* Label and help text come from the field definitions (backend/services/body_log.py), never typed here. */
  function fdef(k) { return state.fields[k] || {}; }
  function label(k, fallback) { return fdef(k).label || fallback; }
  function help(k) {
    var h = fdef(k).help;
    return h ? '<button type="button" class="h4-help" data-h4-tip="' + esc(h) + '" aria-label="Help: ' + esc(label(k, k)) + '">?</button>' : "";
  }
  function lab(k, fallback) { return '<span class="h4-flab">' + esc(label(k, fallback)) + help(k) + "</span>"; }
  function status(k) { return '<span class="h4-st2" data-ck-status="' + k + '" aria-live="polite"></span>'; }
  function weightCtl() {
    return '<span class="h4-wctl"><input class="h4-inp" data-ck-weight inputmode="decimal" enterkeyhint="done" aria-label="' + esc(label("weight_kg", "Weight (kg)")) + '">' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-ck-save hidden>Save</button></span>' + status("weight_kg");
  }
  function validWeight(txt) {
    var f = fdef("weight_kg"), t = String(txt).trim().replace(",", ".");
    if (!/^\d+(\.\d+)?$/.test(t)) return { error: "Enter a number like 89.5" };
    var v = parseFloat(t), dec = (t.split(".")[1] || "").length;
    if (f.min != null && (v < f.min || v > f.max)) return { error: "Weight must be between " + f.min + " and " + f.max + " kg" };
    if (f.decimals != null && dec > f.decimals) return { error: "Use at most " + f.decimals + " decimal place" };
    return { value: v };
  }
  var clearTimers = {}, lastShown = {};
  function show(k, kind, msg) {
    lastShown[k] = kind;
    document.querySelectorAll('[data-ck-status="' + k + '"]').forEach(function (el) {
      el.className = "h4-st2 h4-st2--" + kind;
      el.innerHTML = kind === "saving" ? '<i class="h4-spin" aria-hidden="true"></i>Saving' :
        kind === "saved" ? "Saved ✓" :
        kind === "error" ? esc(msg || "Couldn't save") + (k ? ' · <button type="button" class="h4-retry" data-ck-retry="' + k + '">Retry</button>' : "") : esc(msg || "");
      if (kind === "invalid") el.className = "h4-st2 h4-st2--error";
    });
    document.querySelectorAll("[data-ck-weight]").forEach(function (i) {
      if (k === "weight_kg") i.classList.toggle("h4-bad", kind === "error" || kind === "invalid");
    });
    clearTimeout(clearTimers[k]);
    if (kind === "saved") clearTimers[k] = setTimeout(function () { show(k, "idle", ""); }, 2000);
  }
  function toast(m) { if (window.V2Toast) window.V2Toast.show(m); else if (window.RevampUI) window.RevampUI.showToast(m); }
  function seg(attr, cur, opts) {
    return '<div class="h4-seg" role="group">' + opts.map(function (o) {
      var on = cur === o[0];
      return '<button type="button" ' + attr + '="' + o[1] + '" class="' + (on ? "on" : "") + '" aria-pressed="' + (on ? "true" : "false") + '">' + o[2] + "</button>";
    }).join("") + "</div>";
  }
  /* The card view (card_view), checklist and plan come from the backend as given: this file only draws them. */
  var view = null, plan = null, checklist = null, message = null, editing = null, lastD = null;

  function tiles() {
    var items = (checklist && checklist.items) || [];
    return '<div class="h4-hb">' + items.map(function (it) {
      var bars = (it.week || []).map(function (w) {
        return "<i" + (w.done ? ' class="on"' : w.today ? ' class="td"' : "") + "></i>";
      }).join("");
      return '<button type="button" class="h4-ht' + (it.done ? " y" : "") + '" data-ck-tile="' + esc(it.key) + '" aria-pressed="' + (it.done ? "true" : "false") + '"' +
        (it.auto ? ' disabled title="Ticked for you"' : "") + '><span class="h4-hc" aria-hidden="true">' + (it.done ? "✓" : "") + "</span><b>" + esc(it.text || it.label) +
        "</b><em>" + esc(it.auto ? (it.note || "") + " · auto" : (it.note || "")) + '</em><span class="h4-pp" aria-hidden="true">' + bars + "</span></button>";
    }).join("") + "</div>";
  }
  function phaseBar() {
    var ph = (view && view.phases) || [];
    if (!ph.length) return "";
    var cols = ph.map(function (p) { return p.days + "fr"; }).join(" ");
    var mark = view.marker_pct;
    return '<div class="h4-phb" data-ck-phases><div class="h4-ph" style="grid-template-columns:' + cols + '">' + ph.map(function (p) {
      return '<span class="h4-ph-' + (p.kind === "Hold" ? "hold" : "lose") + (p.now ? " now" : "") + '"' + (p.now && mark != null ? ' style="--p:' + esc(p.marker_in_pct) + '%"' : "") + "></span>";
    }).join("") + '</div><div class="h4-pl" style="grid-template-columns:' + cols + '">' + ph.map(function (p) {
      return "<span><b>" + esc(p.label) + "</b><br>" + esc(p.reason && p.kind === "Hold" && p.guard ? "deficit guard" : p.until) + "</span>";
    }).join("") + "</div></div>";
  }
  function chart() {
    if (!view) return "";
    if (view.weights_in_14 === 0) return '<div class="h4-few"><span class="h4-sm h4-ck-empty" data-ck-trend-empty>Log a weight to start your trend</span></div>';
    var few = view.few_weights ? '<div class="h4-few" data-ck-few><span class="h4-sub">Log a weight on at least 3 days to see your 14-day trend. ' + esc(view.weights_in_14) + " so far.</span></div>" : "";
    if (!view.chart) return few;
    var c = view.chart, pts = function (a) { return a.map(function (q) { return q[0] + "," + q[1]; }).join(" "); };
    var band = "";
    if (c.band && c.band.length) {
      band = '<polygon class="h4-band" points="' + c.band.map(function (q) { return q[0] + "," + q[1]; }).join(" ") + " " +
        c.band.slice().reverse().map(function (q) { return q[0] + "," + q[2]; }).join(" ") + '"/>';
    }
    return '<svg class="h4-chart" width="100%" height="' + c.height + '" viewBox="0 0 ' + (c.width + 40) + " " + c.height + '" role="img" aria-label="14-day weight, dots are single days, line is the 7-day average" style="overflow:visible">' +
      c.grid.map(function (g) { return '<line x1="0" x2="' + c.width + '" y1="' + g.y + '" y2="' + g.y + '" class="h4-gl"/><text x="' + (c.width + 14) + '" y="' + (g.y + 4) + '" class="h4-gt">' + esc(g.label) + "</text>"; }).join("") +
      band + c.dots.map(function (d) { return '<circle cx="' + d.x + '" cy="' + d.y + '" r="4" class="h4-dot"><title>' + esc(d.date + " " + d.kg + " kg") + "</title></circle>"; }).join("") +
      (c.line.length > 1 ? '<polyline class="h4-avg" points="' + pts(c.line) + '"/>' : "") +
      (c.last ? '<circle cx="' + c.last[0] + '" cy="' + c.last[1] + '" r="6" class="h4-now"/>' : "") + "</svg>" + few;
  }
  function planPart() {
    if (!view || (!view.title && !plan)) return "";
    var hasGoal = !!plan;
    return '<div class="h4-ln"></div><div class="h4-sp"><div><div class="h4-big2" data-ck-title>' + esc(view.title || "Weight") + '</div><div class="h4-sub">' + esc(view.subtitle || "") + "</div></div>" +
      (hasGoal ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-ck-plan-edit>Edit plan</button>' : "") + "</div>" +
      (hasGoal ? phaseBar() : "") + chart() +
      (message ? '<div class="h4-msg" data-ck-msg>' + esc(message) + "</div>" : "");
  }
  function weightRow() {
    var w = state.weight_kg;
    return '<div class="h4-sp h4-toprow"><div class="h4-wcol"><div class="h4-sub">' + lab("weight_kg", "Weight (kg)") + '</div><div class="h4-wbox"><button type="button" class="h4-stp" data-ck-step="-0.1" aria-label="Minus 0.1 kg">−</button>' +
      '<input class="h4-inp h4-winp" data-ck-weight inputmode="decimal" enterkeyhint="done" aria-label="' + esc(label("weight_kg", "Weight (kg)")) + '" value="' + (w == null ? "" : esc(w)) + '" placeholder="kg">' +
      '<span class="h4-kg">kg</span><button type="button" class="h4-stp" data-ck-step="0.1" aria-label="Plus 0.1 kg">+</button></div></div>' +
      '<span class="h4-wsave">' + status("weight_kg") + '<button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-ck-save hidden>Save</button></span>' +
      '<div class="h4-feet"><div class="h4-sub">' + lab("feet", "Feet numbness") + "</div>" + seg("data-feet", state.feet, [[0, 0, "0"], [1, 1, "1"], [2, 2, "2"], [3, 3, "3"]]) + "</div></div>";
  }
  function editPanel() {
    var e = editing, ph = (view && view.phases) || [], av = (checklist && checklist.available) || [];
    var rl = plan.reach_labels && plan.reach_labels[String(e.speed)];
    return '<div class="h4-hrow"><span class="h4-lbl">Weight plan</span><button type="button" class="rv-btn rv-btn--icon" data-ck-plan-cancel aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<div class="h4-sp"><div><div class="h4-big2">Goal <span data-ck-goal-num>' + esc(e.goal) + '</span> kg</div><div class="h4-sub" data-ck-reach>' +
      (rl ? "You reach it around " + esc(rl) + "." : "Not reached inside your season at this speed.") + '</div></div>' +
      '<div class="h4-wbox"><button type="button" class="h4-stp" data-ck-goal="-0.5" aria-label="Goal minus 0.5 kg">−</button><b class="h4-kg2">' + esc(e.goal) + ' kg</b><button type="button" class="h4-stp" data-ck-goal="0.5" aria-label="Goal plus 0.5 kg">+</button></div></div>' +
      '<div class="h4-ln"></div>' + ph.map(function (p) {
        return '<div class="h4-pr"><span class="h4-pill h4-pill-' + (p.kind === "Hold" ? "hold" : "lose") + '">' + esc(p.kind) + "</span><span>" + esc(p.reason || "") + '</span><span class="h4-mono"><b>' +
          (p.kind === "Lose" ? esc(p.start_kg) + " → " + esc(p.target_kg) : "about " + esc(p.target_kg)) + "</b></span><span class=\"h4-sub\">" + esc(p.until) + "</span></div>";
      }).join("") +
      '<div class="h4-sp"><div><b>Speed when losing</b><div class="h4-sub">Slow enough to keep training well</div></div>' +
      seg("data-ck-speed", e.speed, (plan.speeds || []).map(function (x) { return [x, x, x + (x === e.speed ? " kg a week" : "")]; })) + "</div>" +
      '<div class="h4-sub">Phases follow your season. Race week, recovery and travel are always Hold.</div><div class="h4-ln"></div>' +
      '<b>Daily checklist</b> <span class="h4-sub">pick up to ' + esc(checklist.max_items) + "</span><div class=\"h4-chips2\">" + av.map(function (a) {
        var on = e.items.indexOf(a.key) >= 0;
        return '<button type="button" class="h4-chip2' + (on ? " on" : "") + '" data-ck-item="' + esc(a.key) + '" aria-pressed="' + (on ? "true" : "false") + '">' + esc(a.label) + "</button>";
      }).join("") + '</div><div class="h4-st2 h4-st2--error" data-ck-edit-err aria-live="polite"></div>' +
      '<div class="h4-actions"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-ck-plan-cancel>Cancel</button><button type="button" class="rv-btn rv-btn--sm rv-btn--primary" data-ck-plan-save>Save plan</button></div>';
  }
  var OPT = "";

  function render(d) {
    if (!host) return;
    d = d || {};
    if (!d.daily_basics) return;
    lastD = d;
    set(d.daily_basics);
    var b = d.daily_basics;
    plan = b.weight_plan || null; view = b.card_view || null; checklist = b.checklist || null; message = b.message || null;
    var c = d.card || {}, typing = document.activeElement && document.activeElement.hasAttribute("data-ck-weight");
    if (editing || typing || state.dirty) { sync(); return; }
    var count = view && view.item_count ? '<span class="h4-sm"><b class="h4-cnt" data-ck-count>' + esc(view.done_count) + " of " + esc(view.item_count) + "</b> today</span>" : "";
    host.innerHTML = '<div class="h4-hrow"><span class="h4-lbl">Daily check-in</span>' + count + "</div>" + weightRow() + tiles() +
      (c.steps_label != null ? '<div class="h4-sub h4-stepsline" data-ck-steps>Steps <b class="h4-mono">' + esc(c.steps_label) + "</b> from the watch</div>" : "") +
      planPart() +
      (c.weekly_due ? '<div class="h4-hrow h4-ckwk"><span class="h4-sub">Weekly check-in is due — sleep, stress, niggles, 1 min</span><a class="rv-btn rv-btn--sm rv-btn--primary" data-ck-weekly href="' +
        esc(c.weekly_href) + '">Do check-in</a></div>' : "");
    host.classList.remove("h4-slot");
    sync();
    if (lastShown.weight_kg === "saved") show("weight_kg", "saved"); /* the card was redrawn: keep the Saved sign */
  }
  function openEdit() {
    if (!plan) return;
    editing = { goal: plan.long_goal_kg, speed: plan.speed_kg_wk, items: ((checklist && checklist.items) || []).map(function (i) { return i.key; }) };
    host.innerHTML = editPanel();
  }
  function closeEdit() { editing = null; render(lastD); }
  function redraw() { host.innerHTML = editPanel(); }
  function savePlan() {
    var e = editing, err = host.querySelector("[data-ck-edit-err]"), f = window.AppCommon.fetchWithCsrf || fetch;
    var hdr = { "Content-Type": "application/json" }, jobs = [];
    if (e.goal !== plan.long_goal_kg) {
      jobs.push(f("/api/weight-targets/" + encodeURIComponent(plan.target_id), { method: "PATCH", credentials: "same-origin", headers: hdr, body: JSON.stringify({ target_weight_kg: e.goal }) }));
    }
    jobs.push(f("/api/body-log?date=" + encodeURIComponent(window.AppCommon.todayISO()), { method: "PATCH", credentials: "same-origin", headers: hdr,
      body: JSON.stringify({ checkin_items: e.items, weight_plan_speed_kg_wk: e.speed }) }));
    Promise.all(jobs).then(function (rs) {
      var bad = rs.filter(function (r) { return !r.ok; })[0];
      if (!bad) { editing = null; if (onChanged) onChanged(); return; }
      return bad.json().then(function (j) {
        var m = j && j.detail; if (m && typeof m === "object") m = m.error;
        err.textContent = m || "Couldn't save the plan"; 
      }, function () { err.textContent = "Couldn't save the plan"; });
    }).catch(function () { err.textContent = "Couldn't save the plan"; });
  }
  var tickBusy = {};
  function tick(key) {
    var it = ((checklist && checklist.items) || []).filter(function (i) { return i.key === key; })[0];
    if (!it || it.auto || tickBusy[key]) return;
    var was = it.done, body = { ticks: {} };
    body.ticks[key] = !was; it.done = !was; tickBusy[key] = true;
    var cnt = host.querySelector("[data-ck-count]");
    paintTile(key, it.done);
    (window.AppCommon.fetchWithCsrf || fetch)("/api/body-log?date=" + encodeURIComponent(window.AppCommon.todayISO()), {
      method: "PATCH", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    }).then(function (r) { if (!r.ok) throw new Error(); if (onChanged) onChanged(); })
      .catch(function () { it.done = was; paintTile(key, was); toast("Couldn't save that tick. Try again."); })
      .then(function () { tickBusy[key] = false; });
  }
  function paintTile(key, on) {
    var t = host.querySelector('[data-ck-tile="' + key + '"]');
    if (!t) return;
    t.classList.toggle("y", on); t.setAttribute("aria-pressed", on ? "true" : "false");
    t.querySelector(".h4-hc").textContent = on ? "✓" : "";
  }
  var stepTimer = 0;
  function step(delta) {
    var inp = document.querySelector("[data-ck-weight]");
    var cur = state.dirty && inp ? parseFloat(String(inp.value).replace(",", ".")) : state.weight_kg;
    if (cur == null || isNaN(cur)) cur = view && view.avg_7d_kg != null ? view.avg_7d_kg : null;
    if (cur == null) { if (inp) inp.focus(); return; }
    var nv = Number((cur + delta).toFixed(1)), f = fdef("weight_kg");
    if (f.min != null && (nv < f.min || nv > f.max)) return;
    state.dirty = true;
    document.querySelectorAll("[data-ck-weight]").forEach(function (i) { i.value = nv; });
    sync();
    clearTimeout(stepTimer);
    stepTimer = setTimeout(function () { var i = document.querySelector("[data-ck-weight]"); if (i) flushWeight(i); }, 1000);
  }
  /* Push the single state into every field on the page (this card and Your days). */
  function sync() {
    document.querySelectorAll("[data-ck-weight]").forEach(function (i) {
      if (document.activeElement !== i && !state.dirty) {
        i.value = state.weight_kg == null ? "" : state.weight_kg;
        i.placeholder = state.weight_kg == null ? "kg" : state.weight_kg + " kg";
      }
    });
    document.querySelectorAll("[data-ck-save]").forEach(function (b) { b.hidden = !state.dirty; });
    document.querySelectorAll("[data-ck-line]").forEach(function (ln) {
      var done = state.weight_kg != null || state.feet != null;
      var lg = ln.querySelector("[data-ck-log]"), dn = ln.querySelector("[data-ck-done]"), sm = ln.querySelector("[data-ck-sum]");
      if (lg) lg.hidden = done;
      if (dn) dn.hidden = !done;
      if (sm) sm.textContent = [state.weight_kg != null ? state.weight_kg + " kg" : null, state.feet != null ? "feet " + state.feet : null].filter(Boolean).join(", ");
    });
    document.querySelectorAll("[data-ck-weight-num]").forEach(function (n) { if (state.weight_kg != null) n.textContent = state.weight_kg; });
    document.querySelectorAll("[data-feet]").forEach(function (b) {
      var on = state.feet === parseInt(b.getAttribute("data-feet"), 10);
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }
  function save(body, key) {
    key = key || Object.keys(body)[0];
    var prev = {}; Object.keys(body).forEach(function (k) { prev[k] = state[k]; });
    set(body); sync(); show(key, "saving");
    return (window.AppCommon.fetchWithCsrf || fetch)("/api/body-log?date=" + encodeURIComponent(window.AppCommon.todayISO()), {
      method: "PATCH", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    }).then(function (r) {
      if (!r.ok) throw new Error();
      if (key === "weight_kg") { state.dirty = false; sync(); }
      show(key, "saved");
      if (onChanged) onChanged();
    }).catch(function () { lastFailed[key] = body; show(key, "error", "Couldn't save"); });
  }
  var lastFailed = {};
  function flushWeight(input) {
    clearTimeout(timer); timer = 0;
    if (String(input.value).trim() === "") { state.dirty = false; sync(); return; }
    var r = validWeight(input.value);
    if (r.error) { show("weight_kg", "invalid", r.error); return; }
    show("weight_kg", "idle", "");
    if (r.value === state.weight_kg) { state.dirty = false; sync(); return; }
    state.dirty = true;
    save({ weight_kg: r.value }, "weight_kg");
  }
  function init(el, refresh) {
    host = el; onChanged = refresh;
    var root = document.getElementById("h4-grid") || document;
    root.addEventListener("input", function (e) {
      var w = e.target.closest && e.target.closest("[data-ck-weight]");
      if (!w) return;
      state.dirty = true; sync();
      document.querySelectorAll("[data-ck-weight]").forEach(function (i) { if (i !== w) i.value = w.value; });
      clearTimeout(timer);
      timer = setTimeout(function () { flushWeight(w); }, 600);
    });
    root.addEventListener("change", function (e) {
      var w = e.target.closest && e.target.closest("[data-ck-weight]");
      if (w) flushWeight(w);
    });
    root.addEventListener("keydown", function (e) {
      var w = e.target.closest && e.target.closest("[data-ck-weight]");
      if (w && e.key === "Enter") { e.preventDefault(); flushWeight(w); }
    });
    root.addEventListener("click", function (e) {
      var sv = e.target.closest("[data-ck-save]");
      if (sv) { var inp = document.querySelector("[data-ck-weight]"); if (inp) flushWeight(inp); return; }
      var rt = e.target.closest("[data-ck-retry]");
      if (rt) {
        var rk = rt.getAttribute("data-ck-retry");
        if (lastFailed[rk]) save(lastFailed[rk], rk);
        return;
      }
      var f = e.target.closest("[data-feet]");
      if (f) { save({ feet: parseInt(f.getAttribute("data-feet"), 10) }); return; }
      var tl = e.target.closest("[data-ck-tile]");
      if (tl) { tick(tl.getAttribute("data-ck-tile")); return; }
      var sp = e.target.closest("[data-ck-step]");
      if (sp) { step(parseFloat(sp.getAttribute("data-ck-step"))); return; }
      if (e.target.closest("[data-ck-plan-edit]")) { openEdit(); return; }
      if (e.target.closest("[data-ck-plan-cancel]")) { closeEdit(); return; }
      if (e.target.closest("[data-ck-plan-save]")) { savePlan(); return; }
      var gl = e.target.closest("[data-ck-goal]");
      if (gl && editing) { editing.goal = Number((editing.goal + parseFloat(gl.getAttribute("data-ck-goal"))).toFixed(1)); redraw(); return; }
      var spd = e.target.closest("[data-ck-speed]");
      if (spd && editing) { editing.speed = parseFloat(spd.getAttribute("data-ck-speed")); redraw(); return; }
      var itm = e.target.closest("[data-ck-item]");
      if (itm && editing) {
        var k = itm.getAttribute("data-ck-item"), at = editing.items.indexOf(k);
        if (at >= 0) { if (editing.items.length > 1) editing.items.splice(at, 1); }
        else if (editing.items.length < checklist.max_items) editing.items.push(k);
        redraw();
      }
    });
  }
  window.HomeV4Checkin = { lab: lab, weightCtl: weightCtl, status: status, init: init, render: render, state: state, set: set, sync: sync };
})();
