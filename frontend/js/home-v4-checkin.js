/* Home v4 Daily check-in (#2152): one state object shared with the inline check-in in Your days.
   Renders payload checkin as given; saves each field alone via PATCH /api/body-log. No calculation here. */
(function () {
  "use strict";
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); };
  var state = { weight_kg: null, lunch_rule: null, feet: null, steps: null, fields: {}, status: {}, dirty: false };
  var host = null, onChanged = null, timer = 0, pending = null;

  function set(daily) {
    daily = daily || {};
    ["weight_kg", "lunch_rule", "feet", "steps"].forEach(function (k) { if (daily[k] !== undefined) state[k] = daily[k]; });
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
      '<button type="button" class="h4-btn h4-savebtn" data-ck-save hidden>Save</button></span>' + status("weight_kg");
  }
  function validWeight(txt) {
    var f = fdef("weight_kg"), t = String(txt).trim().replace(",", ".");
    if (!/^\d+(\.\d+)?$/.test(t)) return { error: "Enter a number like 89.5" };
    var v = parseFloat(t), dec = (t.split(".")[1] || "").length;
    if (f.min != null && (v < f.min || v > f.max)) return { error: "Weight must be between " + f.min + " and " + f.max + " kg" };
    if (f.decimals != null && dec > f.decimals) return { error: "Use at most " + f.decimals + " decimal place" };
    return { value: v };
  }
  var clearTimers = {};
  function show(k, kind, msg) {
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
  function points(vals) { // series -> SVG coordinates only
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), span = hi - lo || 1;
    return vals.map(function (v, i) {
      return [(vals.length > 1 ? 260 * i / (vals.length - 1) : 260).toFixed(1), (5 + 30 * (1 - (v - lo) / span)).toFixed(1)];
    });
  }
  function spark(trend) {
    var vals = (trend || []).map(function (t) { return t.value; }).filter(function (v) { return v != null; });
    if (vals.length < 2) return '<svg width="100%" height="40" viewBox="0 0 260 40" aria-hidden="true"></svg>';
    var p = points(vals), line = p.map(function (q) { return q.join(","); }).join(" "), last = p[p.length - 1], c = "#0f766e";
    return '<svg width="100%" height="40" viewBox="0 0 260 40" preserveAspectRatio="none" aria-hidden="true"><polygon points="0,40 ' + line +
      ' 260,40" fill="' + c + '" opacity="0.08"/><polyline class="h4-draw" points="' + line + '" fill="none" stroke="' + c +
      '" stroke-width="2.2" vector-effect="non-scaling-stroke"/><circle cx="' + last[0] + '" cy="' + last[1] + '" r="3.5" fill="' + c + '"/></svg>';
  }
  function seg(attr, cur, opts) {
    return '<div class="h4-seg" role="group">' + opts.map(function (o) {
      var on = cur === o[0];
      return '<button type="button" ' + attr + '="' + o[1] + '" class="' + (on ? "on" : "") + '" aria-pressed="' + (on ? "true" : "false") + '">' + o[2] + "</button>";
    }).join("") + "</div>";
  }
  var OPT = ' <span class="h4-opt">OPTIONAL</span>';

  function render(d) {
    if (!host) return;
    d = d || {};
    if (!d.daily_basics) return;
    set(d.daily_basics);
    var c = d.card || {}, wk = d.weekly || {}, typing = document.activeElement && document.activeElement.hasAttribute("data-ck-weight");
    if (typing) { sync(); return; }
    host.innerHTML = '<div class="h4-hrow"><span class="h4-lbl">Daily check-in</span><span class="h4-sm">all optional · under 10 s</span></div>' +
      '<div class="h4-ckg"><div class="h4-fld"><span>' + lab("weight_kg", "Weight (kg)") + OPT + '</span><div class="h4-ckw">' + weightCtl() + '</div>' +
      spark(c.trend14) + '<span class="h4-sm">' + (c.weekly_change ? '<b class="h4-ckd">' + esc(c.weekly_change) + "</b> this week · 14-day trend" : "14-day trend") + "</span></div>" +
      '<div class="h4-ckr"><div class="h4-fld"><span>' + lab("lunch_rule", "Lunch rule") + OPT + "</span>" + seg("data-ck-lunch", state.lunch_rule, [[true, "yes", "Yes"], [false, "no", "No"]]) + "</div>" +
      '<div class="h4-fld"><span>' + lab("feet", "Feet numbness") + OPT + "</span>" + seg("data-feet", state.feet, [[0, 0, "0"], [1, 1, "1"], [2, 2, "2"], [3, 3, "3"]]) + "</div>" +
      '<div class="h4-fld"><span>' + lab("steps", "Steps") + '</span><span class="h4-mono h4-ckst">' + esc(c.steps_label == null ? "–" : c.steps_label) +
      ' <span class="h4-sm">' + (c.steps_label == null ? "no watch data yet" : "from the watch") + "</span></span></div></div></div>" +
      (c.weekly_due ? '<div class="h4-hrow h4-ckwk"><span class="h4-sub">Weekly check-in is due — sleep, stress, niggles, 1 min</span><a class="h4-btn h4-btn--navy" data-ck-weekly href="' +
        esc(c.weekly_href) + '">Do check-in</a></div>' : "");
    host.classList.remove("h4-slot");
    sync();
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
    document.querySelectorAll("[data-ck-lunch]").forEach(function (b) {
      var v = b.getAttribute("data-ck-lunch"), on = v === "toggle" ? state.lunch_rule === true : (v === "yes") === state.lunch_rule && state.lunch_rule != null;
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    });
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
      var l = e.target.closest("[data-ck-lunch]"), f = e.target.closest("[data-feet]");
      if (l) {
        var v = l.getAttribute("data-ck-lunch");
        save({ lunch_rule: v === "toggle" ? !state.lunch_rule : v === "yes" });
      } else if (f) { save({ feet: parseInt(f.getAttribute("data-feet"), 10) }); }
    });
  }
  window.HomeV4Checkin = { lab: lab, weightCtl: weightCtl, status: status, init: init, render: render, state: state, set: set, sync: sync };
})();
