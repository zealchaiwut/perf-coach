/* Home v4 "Your days" (#2149): renders your_days as given. Type/RPE pills are the shared V2SessionTags. */
(function () {
  "use strict";
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null ? "" : String(s)); };
  var host = null, onChanged = null, ctx = { runIds: [] };

  function pills(it, review) {
    var id = it.workout_id || (review ? it.id : null);
    if (!id) return "";
    var strength = /strength|plyo|lift|mobility/i.test(it.kind || it.type || "");
    return '<span class="h4-pills" data-feel-id="' + esc(id) + '" data-is-run="' + (strength ? 0 : 1) + '" data-run-subtype="' +
      esc(it.run_subtype || "") + '" data-rpe="' + esc(it.session_effort == null ? "" : it.session_effort) + '"></span>';
  }
  function row(it, review) {
    var strength = /strength|plyo|lift|mobility/i.test(it.kind || it.type || "");
    var sub = [it.metrics_line, it.counts_for].filter(Boolean).join(" · ");
    var id = it.workout_id || it.id;
    return '<div class="h4-q' + (review ? " h4-q--rev" : "") + '" data-wid="' + esc(id) + '"><div class="h4-qt"><b>' + esc(it.name || "Session") +
      (review ? ' <span class="h4-tag">to review</span>' : "") + '</b><span class="h4-sm">' + esc(sub) + "</span></div>" + pills(it, review) +
      (strength ? '<button type="button" class="h4-btn" data-logsets="' + esc(id) + '">Log sets</button>' :
        '<b class="h4-tss">' + esc(it.tss_label ? it.tss_label.replace(" TSS", "") : "") + ' <span class="h4-sm">' + (it.tss_label ? "TSS" : "") + "</span></b>") + "</div>";
  }
  function node(cls, head, sub, body) {
    return '<div class="h4-tl' + cls + '"><div class="h4-tlh"><b>' + esc(head) + '</b><span class="h4-sm">' + esc(sub) + '</span></div><div class="h4-tlb">' + body + "</div></div>";
  }
  function today(g) {
    var c = g.checkin || {}, it = (g.items || [])[0], view = g.view || {};
    var title = g.state === "rest" || !it ? (view.title || "Rest day") : it.name;
    var f = g.freshness != null ? " · " + esc(g.freshness) : "";
    return node(" h4-tl--cur", g.label, "today",
      '<div class="h4-q"><div class="h4-qt"><b>' + esc(title) + '</b><span class="h4-sm">check-in' + f + "</span></div>" +
      '<input class="h4-inp" id="h4-d-weight" inputmode="decimal" aria-label="Weight kg" placeholder="' + esc(c.weight_kg == null ? "kg" : c.weight_kg + " kg") +
      '" value="' + esc(c.weight_kg == null ? "" : c.weight_kg) + '">' +
      '<span class="h4-seg"><button type="button" id="h4-d-lunch" class="' + (c.lunch_rule ? "on" : "") + '" aria-pressed="' + (c.lunch_rule ? "true" : "false") + '">Lunch ✓</button></span>' +
      '<span class="h4-seg" role="group" aria-label="Feet numbness 0 to 3">' + [0, 1, 2, 3].map(function (n) {
        return '<button type="button" data-feet="' + n + '" class="' + (c.feet === n ? "on" : "") + '" aria-pressed="' + (c.feet === n ? "true" : "false") + '">' + n + "</button>";
      }).join("") + "</span></div>");
  }
  function tomorrow(g) {
    var r = g.race, it = (g.items || [])[0] || {};
    if (!r) return node("", g.label, "tomorrow", row(it, false));
    var p = r.panel || {};
    return node("", g.label, "tomorrow", '<div class="h4-q h4-q--dark"><i class="h4-beam" aria-hidden="true"></i><span class="h4-ty">Race' + (r.priority ? " · " + esc(r.priority) : "") +
      '</span><div class="h4-qt"><b>' + esc(it.name || p.race_name) + '</b><span class="h4-sm">' + esc(r.line || "") + '</span></div><b class="h4-mono">' + esc(r.est_label || "") +
      '</b><button type="button" class="h4-btn h4-btn--lime" data-raceplan="' + esc(p.race_id || "") + '">Race plan</button></div>');
  }
  function render(d) {
    var gs = (d && d.groups) || [], out = "", ids = [];
    gs.forEach(function (g) {
      (g.items || []).forEach(function (i) { if (i.workout_id || g.kind === "to_review") ids.push(i.workout_id || i.id); });
      if (g.kind === "last_done" && (g.items || []).length) out += node("", g.label, "done", g.items.map(function (i) { return row(i, false); }).join(""));
      else if (g.kind === "to_review") (g.days || []).forEach(function (dy) { out += node("", dy.label, "still to review", dy.items.map(function (i) { return row(i, true); }).join("")); });
      else if (g.kind === "today") out += today(g);
      else if (g.kind === "tomorrow") out += tomorrow(g);
      else if (g.kind === "next_week" && (g.items || []).length) {
        out += node("", "Next week", "drafts", '<div class="h4-drafts">' + g.items.map(function (i) {
          return '<button type="button" class="h4-dr" data-draft="' + esc(i.planned_id || i.id) + '" data-date="' + esc(i.date) + '"><b>' + esc(i.date_label || i.date) + "</b>" + esc(i.name) +
            '<span class="h4-sm">' + esc(i.tss_label ? "~" + i.tss_label : "") + " · " + esc(i.state || "draft") + "</span></button>";
        }).join("") + "</div>");
      }
    });
    ctx.runIds = ids;
    host.innerHTML = '<div class="h4-hrow"><span class="h4-lbl">Your days</span><span class="h4-sm">done · today · next — review and log right here</span></div>' + out;
    mount();
  }
  function toast(m) { if (window.V2Toast) window.V2Toast.show(m); else if (window.RevampUI) window.RevampUI.showToast(m); }
  function patchBody(body, key, btn) {
    var url = "/api/body-log?date=" + encodeURIComponent(window.AppCommon.todayISO());
    var prev = host.innerHTML;
    (window.AppCommon.fetchWithCsrf || fetch)(url, { method: "PATCH", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { if (!r.ok) throw new Error(); if (onChanged) onChanged(); })
      .catch(function () { toast("Could not save check-in"); });
    return prev;
  }
  function mount() {
    var tags = window.V2SessionTags;
    if (tags) host.querySelectorAll("[data-feel-id]").forEach(function (h) {
      tags.mount(h, { workoutId: h.getAttribute("data-feel-id"), isRun: h.getAttribute("data-is-run") === "1",
        runSubtype: h.getAttribute("data-run-subtype") || null, rpe: h.getAttribute("data-rpe"),
        onChange: function () { if (onChanged) onChanged(); window.dispatchEvent(new CustomEvent("v2:log-refresh")); } });
    });
    host.querySelectorAll("[data-logsets]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: b.getAttribute("data-logsets"), kind: "strength", runIds: ctx.runIds });
      });
    });
    host.querySelectorAll("[data-draft]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ plannedId: b.getAttribute("data-draft"), date: b.getAttribute("data-date") });
      });
    });
    host.querySelectorAll("[data-raceplan]").forEach(function (b) {
      b.addEventListener("click", function () { window.location.href = "/v2/performance/season-road"; });
    });
    var w = host.querySelector("#h4-d-weight");
    if (w) w.addEventListener("change", function () { var v = parseFloat(w.value); if (!isNaN(v)) patchBody({ weight_kg: v }); });
    var l = host.querySelector("#h4-d-lunch");
    if (l) l.addEventListener("click", function () {
      var on = !l.classList.contains("on");
      l.classList.toggle("on", on); l.setAttribute("aria-pressed", on ? "true" : "false");
      patchBody({ lunch_rule: on });
    });
    host.querySelectorAll("[data-feet]").forEach(function (b) {
      b.addEventListener("click", function () {
        host.querySelectorAll("[data-feet]").forEach(function (x) { x.classList.remove("on"); x.setAttribute("aria-pressed", "false"); });
        b.classList.add("on"); b.setAttribute("aria-pressed", "true");
        patchBody({ feet: parseInt(b.getAttribute("data-feet"), 10) });
      });
    });
  }
  window.HomeV4Days = {
    init: function (el, refresh) { host = el; onChanged = refresh; },
    render: function (d) { if (host) render(d); }
  };
})();
