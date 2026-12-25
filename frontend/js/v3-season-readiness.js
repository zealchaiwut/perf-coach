/* BB-6 (#2359): race readiness, compare, race warnings and Races nearby on the Season page (boards 24b, 24c, 24d).
   Every value and every sentence comes from the backend (race_readiness_checks, race_readiness_records,
   race_warnings, race_warning_actions). This file only draws them and sends the user's choices. No maths here. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s == null ? "" : s); };
  function api(url, opts) {
    if (global.AppCommon && global.AppCommon.fetchWithCsrf) return global.AppCommon.fetchWithCsrf(url, opts);
    return fetch(url, Object.assign({ credentials: "same-origin" }, opts || {}));
  }
  function postJson(url, body) {
    return api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  }
  function json(r) { if (!r.ok) throw new Error("http " + r.status); return r.json(); }
  function relayout() { document.dispatchEvent(new CustomEvent("v3:relayout")); }

  // Red and amber always come with an icon and a word, never colour alone.
  var STATUS = {
    ready: { icon: "✓", word: "Ready", cls: "ok" },
    watch: { icon: "!", word: "Watch", cls: "watch" },
    not_ready: { icon: "✕", word: "Not ready", cls: "bad" },
    neutral: { icon: "–", word: "Not checked", cls: "off" }
  };
  var LEVEL = { red: { icon: "✕", word: "Red" }, amber: { icon: "!", word: "Amber" } };

  function levelMark(level) {
    var l = LEVEL[level];
    if (!l) return "";
    return '<span class="v3-wmark v3-wmark--' + esc(level) + '" title="' + (level === "red" ? "Warning" : "Watch") + '" data-race-mark="' + esc(level) + '">' +
      '<i aria-hidden="true">' + l.icon + "</i>" + (level === "red" ? "Warning" : "Watch") + "</span>";
  }

  // ── Readiness row on race detail ──────────────────────────────────────────
  function tileHtml(c) {
    var s = STATUS[c.status] || STATUS.neutral;
    return '<div class="v3-rd-tile v3-rd-tile--' + s.cls + '" data-check="' + esc(c.key) + '">' +
      '<span class="v3-rd-th"><i class="v3-rd-ic" aria-hidden="true">' + s.icon + "</i><b>" + esc(c.label) + '</b></span>' +
      '<span class="v3-rd-tx">' + esc(c.text) + "</span>" +
      '<span class="v3-rd-st">' + esc(s.word) + "</span></div>";
  }

  function rowHtml(rd) {
    var key = rd.verdict_key;
    var s = STATUS[key] || STATUS.neutral;
    return '<section class="v3-rd" data-readiness-row role="button" tabindex="0" aria-label="Open the full readiness list">' +
      '<div class="v3-rd-head"><span class="rv-label">Race readiness</span>' +
      '<span class="v3-rd-verdict v3-rd-verdict--' + s.cls + '"><i aria-hidden="true">' + s.icon + "</i>" + esc(rd.verdict) + "</span>" +
      '<span class="v3-sm">' + esc(rd.ready_count) + " of " + esc(rd.counted) + ' ready</span>' +
      '<span class="v3-rd-more">Full list ›</span></div>' +
      '<div class="v3-rd-tiles">' + (rd.checks || []).map(tileHtml).join("") + "</div>" +
      (rd.next_step ? '<p class="v3-rd-next"><b>Most useful next:</b> ' + esc(rd.next_step) + "</p>" : "") + "</section>";
  }

  function modal(inner, label) {
    var host = document.createElement("div");
    host.className = "v3-rd-modal";
    host.innerHTML = '<div class="v3-drawer-bg" data-rd-close></div><div class="v3-rd-box" role="dialog" aria-label="' + esc(label) + '">' + inner + "</div>";
    document.body.appendChild(host);
    function close() { host.remove(); document.removeEventListener("keydown", onKey); }
    function onKey(e) { if (e.key === "Escape") close(); }
    document.addEventListener("keydown", onKey);
    host.querySelectorAll("[data-rd-close]").forEach(function (b) { b.onclick = close; });
    return { el: host, close: close };
  }

  function fullList(race, rd, hooks) {
    var inner = '<div class="v3-rd-mh"><div><span class="rv-label">Race readiness</span><h2 class="v3-rd-title">' + esc(race.name) + "</h2></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-rd-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>' +
      '<p class="v3-rd-sub"><b>' + esc(rd.verdict) + "</b> · " + esc(rd.ready_count) + " of " + esc(rd.counted) + " ready</p>" +
      '<ul class="v3-rd-list">' + (rd.checks || []).map(function (c) {
        var s = STATUS[c.status] || STATUS.neutral;
        return '<li class="v3-rd-li v3-rd-li--' + s.cls + '"><i class="v3-rd-ic" aria-hidden="true">' + s.icon + "</i><div><b>" + esc(c.label) + " · " + esc(s.word) + "</b>" +
          "<p>" + esc(c.text) + "</p>" + (c.next_step ? '<p class="v3-rd-fix">' + esc(c.next_step) + "</p>" : "") + "</div></li>";
      }).join("") + "</ul>" +
      (rd.next_step ? '<p class="v3-rd-next"><b>Most useful next:</b> ' + esc(rd.next_step) + "</p>" : "") +
      '<div class="v3-rd-mf"><button type="button" class="rv-btn rv-btn--secondary" data-rd-compare>Compare with an earlier race</button></div>';
    var m = modal(inner, "Race readiness");
    m.el.querySelector("[data-rd-compare]").onclick = function () { m.close(); compare(race); };
    if (hooks && hooks.onOpen) hooks.onOpen(m);
  }

  // ── Compare ───────────────────────────────────────────────────────────────
  var UNITS = { avg_load_4w: " TSS", longest_run_km: " km", avg_hr: " bpm", temperature_c: " °C" };
  function val(key, v) {
    if (v == null) return '<span class="v3-cmp-ns">not saved</span>';
    var n = Number(v);
    var s = key === "freshness" ? (n > 0 ? "+" + n : String(n)) : String(n);
    return esc(s + (UNITS[key] || ""));
  }

  function compareBody(race, out) {
    if (!out.this || !out.other) return '<p class="v3-rd-sub">' + esc(out.summary || "No earlier race to compare with.") + "</p>";
    var rows = out.rows.map(function (r) {
      var diff = r.verdict === "different";
      var word = r.verdict == null ? "not saved" : r.verdict;
      return '<tr class="' + (diff ? "v3-cmp-diff" : "") + '" data-cmp-row="' + esc(r.key) + '"><th scope="row">' + esc(r.label) + "</th><td>" + val(r.key, r.a) + "</td><td>" + val(r.key, r.b) + "</td>" +
        '<td class="v3-cmp-v">' + (diff ? '<i aria-hidden="true">●</i> ' : "") + esc(word) + "</td></tr>";
    }).join("");
    return '<table class="v3-cmp"><thead><tr><th></th><th>' + esc(out.this.name) + " · " + esc(out.this.date.slice(0, 4)) + "</th><th>" + esc(out.other.name) + " · " + esc(out.other.date.slice(0, 4)) +
      "</th><th></th></tr></thead><tbody>" + rows + "</tbody></table>" +
      (out.this.calculated_later || out.other.calculated_later ? '<p class="v3-sm">Marked “calculated later”: built from your history, not saved on the day before.</p>' : "") +
      '<p class="v3-rd-next">' + esc(out.summary) + "</p>";
  }

  function compare(race, otherId) {
    var m = modal('<div class="v3-rd-mh"><div><span class="rv-label">Compare race eves</span><h2 class="v3-rd-title">' + esc(race.name) + "</h2></div>" +
      '<button type="button" class="rv-btn rv-btn--icon" data-rd-close aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div data-cmp-host><p class="v3-sm">Loading…</p></div>', "Compare");
    function load(oid) {
      var host = m.el.querySelector("[data-cmp-host]");
      api("/api/races/" + encodeURIComponent(race.id) + "/compare" + (oid ? "?other=" + encodeURIComponent(oid) : ""))
        .then(json).then(function (out) {
          var cur = oid || (out.other && out.other.race_id) || "";
          var opts = (out.options || []).map(function (o) {
            return '<option value="' + esc(o.id) + '"' + (o.id === cur ? " selected" : "") + ">" + esc(o.name) + " · " + esc(o.date) + "</option>";
          }).join("");
          host.innerHTML = '<label class="v3-cmp-pick">Compare with <select class="v3-in" data-cmp-pick aria-label="Other race">' + opts + "</select></label>" + compareBody(race, out);
          var sel = host.querySelector("[data-cmp-pick]");
          if (sel) sel.onchange = function () { load(sel.value); };
        }).catch(function () { host.innerHTML = '<p class="v3-ql-err" role="alert">Could not load the comparison. Nothing was changed.</p>'; });
    }
    load(otherId);
  }

  // ── After a race: temperature, asked once ─────────────────────────────────
  function askTemperature(race, slot) {
    api("/api/races/" + encodeURIComponent(race.id) + "/readiness-record").then(json).then(function (rec) {
      if (!rec.ask_temperature) return;
      var box = document.createElement("div");
      box.className = "v3-rd v3-rd-temp";
      box.setAttribute("data-temp-ask", "1");
      box.innerHTML = '<span class="rv-label">After the race</span><p class="v3-rd-sub">What was the temperature or weather on race day? It makes your next comparison better.</p>' +
        '<div class="v3-rd-temprow"><label class="v3-f">Temperature °C<input class="v3-in v3-mono" type="number" step="0.5" min="-30" max="60" data-temp-in style="max-width:120px"></label>' +
        '<button type="button" class="rv-btn rv-btn--primary" data-temp-save>Save</button><button type="button" class="rv-btn rv-btn--secondary" data-temp-skip>Skip</button></div>' +
        '<p class="v3-sm" data-temp-msg role="status"></p>';
      slot.appendChild(box);
      relayout();
      function done() { box.remove(); relayout(); }
      box.querySelector("[data-temp-skip]").onclick = function () {
        postJson("/api/races/" + encodeURIComponent(race.id) + "/result-temperature", { skip: true }).then(json).then(done)
          .catch(function () { box.querySelector("[data-temp-msg]").textContent = "Could not save. Nothing was changed."; });
      };
      box.querySelector("[data-temp-save]").onclick = function () {
        var v = parseFloat(box.querySelector("[data-temp-in]").value);
        if (isNaN(v)) { box.querySelector("[data-temp-msg]").textContent = "Type a temperature, or Skip."; return; }
        postJson("/api/races/" + encodeURIComponent(race.id) + "/result-temperature", { temperature_c: v }).then(json).then(done)
          .catch(function () { box.querySelector("[data-temp-msg]").textContent = "Could not save. Nothing was changed."; });
      };
    }).catch(function () {});
  }

  // ── Races nearby on an existing A race ────────────────────────────────────
  function nearbyHtml(c, undone) {
    return '<section class="v3-nb" data-nearby-card><div class="v3-nb-head"><span class="rv-label">Races nearby</span><b>' + esc(c.race_name) + " · A race</b>" +
      '<span class="v3-wmark v3-wmark--amber"><i aria-hidden="true">!</i>' + esc(c.count) + " to watch</span></div>" +
      '<ul class="v3-nb-list">' + c.races.map(function (r) {
        return "<li><b>" + esc(r.name) + '</b> <span class="v3-sm">' + esc(r.days_before) + " days before · " + esc(r.priority) + " · RPE " + esc(r.planned_rpe == null ? "–" : r.planned_rpe) + "</span></li>";
      }).join("") + "</ul>" +
      '<p class="v3-rd-sub">' + esc(c.text) + "</p>" +
      '<div class="v3-nb-act"><button type="button" class="rv-btn rv-btn--secondary" data-nb-dismiss>Dismiss</button>' +
      (c.can_set_all ? '<button type="button" class="rv-btn rv-btn--primary" data-nb-set>Set all to RPE 6</button>' : "") +
      (c.can_undo ? '<button type="button" class="rv-btn rv-btn--secondary" data-nb-undo>Undo</button>' : "") + "</div>" +
      '<p class="v3-sm" data-nb-msg role="status"></p></section>';
  }

  function nearby(race, slot, reload) {
    function paint() {
      api("/api/races/" + encodeURIComponent(race.id) + "/nearby").then(json).then(function (o) {
        var old = slot.querySelector("[data-nearby-card]");
        if (old) old.remove();
        if (!o.card) { relayout(); return; }
        slot.insertAdjacentHTML("beforeend", nearbyHtml(o.card));
        var card = slot.querySelector("[data-nearby-card]");
        function act(url, msg, refresh) {
          postJson(url).then(json).then(function () {
            if (refresh && reload) reload(); else paint();
          }).catch(function () { var m = card.querySelector("[data-nb-msg]"); if (m) m.textContent = "Could not do that. Nothing was changed."; });
        }
        var d = card.querySelector("[data-nb-dismiss]"), s = card.querySelector("[data-nb-set]"), u = card.querySelector("[data-nb-undo]");
        if (d) d.onclick = function () { act("/api/races/" + encodeURIComponent(race.id) + "/nearby/dismiss", "", false); };
        if (s) s.onclick = function () { act("/api/races/" + encodeURIComponent(race.id) + "/nearby/set-all", "", true); };
        if (u) u.onclick = function () { act("/api/races/" + encodeURIComponent(race.id) + "/nearby/undo", "", true); };
        relayout();
      }).catch(function () {});
    }
    paint();
  }

  // ── Mount on race detail ──────────────────────────────────────────────────
  var seq = 0;
  function mount(race, opts) {
    var slot = document.querySelector("[data-readiness-slot]");
    if (!slot || !race || !race.id) return;
    var my = ++seq;
    slot.innerHTML = "";
    if (race.done) {
      slot.innerHTML = '<div class="v3-rd-actions"><button type="button" class="rv-btn rv-btn--secondary" data-rd-open-compare>Compare with another race</button></div>';
      slot.querySelector("[data-rd-open-compare]").onclick = function () { compare(race); };
      askTemperature(race, slot);
      return;
    }
    api("/api/races/" + encodeURIComponent(race.id) + "/readiness").then(json).then(function (body) {
      if (my !== seq) return;
      var rd = body.readiness;
      if (rd && rd.window && rd.window.show) {
        slot.insertAdjacentHTML("afterbegin", rowHtml(rd));
        var row = slot.querySelector("[data-readiness-row]");
        function open() { fullList(race, rd); }
        row.onclick = open;
        row.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };
        var urlWant = new URLSearchParams(location.search).get("readiness");
        if (urlWant) open();
      }
      if ((race.priority || "A") === "A") nearby(race, slot, opts && opts.reload);
      relayout();
    }).catch(function () { /* the rest of the race detail stays */ });
  }

  // ── Add / edit race: warning with timeline and three choices ──────────────
  function timelineHtml(tl) {
    return '<ol class="v3-wl-tl">' + tl.map(function (t, i) {
      return "<li>" + (i > 0 && t.days_after_previous != null ? '<span class="v3-wl-gap">' + esc(t.days_after_previous) + " days</span>" : "") +
        "<b>" + esc(t.name) + '</b><span class="v3-sm">' + esc(t.date) + (t.priority ? " · " + esc(t.priority) : "") + "</span></li>";
    }).join("") + "</ol>";
  }

  function warnHtml(res, d) {
    var level = res.level;
    var l = LEVEL[level];
    var choices = res.choices;
    var chosen = d.warnChoice || "";
    function ch(key, extra) {
      var c = choices[key];
      return '<button type="button" class="v3-wl-ch' + (chosen === key ? " on" : "") + '" data-warn-choice="' + key + '" aria-pressed="' + (chosen === key ? "true" : "false") + '">' +
        "<b>" + esc(c.label) + '</b><span class="v3-sm">' + esc(c.text) + "</span>" + (extra || "") + "</button>";
    }
    var offer = choices && choices.easier && choices.easier.recovery_offer;
    var offerHtml = "";
    if (chosen === "easier" && offer) {
      offerHtml = '<label class="v3-wl-offer"><input type="checkbox" data-warn-offer' + (d.warnOffer ? " checked" : "") + "> " + esc(offer.text) + " Tick to confirm; it changes the recovery days of that race.</label>";
    }
    var easierExtra = choices && choices.easier && choices.easier.goal_time_seconds && chosen === "easier"
      ? '<span class="v3-sm">Goal set to ' + esc(d.warnGoalText || "") + "</span>" : "";
    return '<section class="v3-wl v3-wl--' + esc(level) + '" data-race-warn="' + esc(level) + '" role="alert">' +
      '<div class="v3-wl-head"><span class="v3-wmark v3-wmark--' + esc(level) + '"><i aria-hidden="true">' + l.icon + "</i>" + (level === "red" ? "Warning" : "Watch") + "</span></div>" +
      res.warnings.map(function (w) { return '<p class="v3-wl-tx">' + esc(w.text) + "</p>"; }).join("") +
      (res.timeline && res.timeline.length > 1 ? timelineHtml(res.timeline) : "") +
      (choices ? '<div class="v3-wl-chs">' + ch("make_b") + ch("easier", easierExtra) + ch("keep") + "</div>" + offerHtml : "") +
      '<p class="v3-sm">Warnings never block you from saving.</p></section>';
  }

  function checkForm(host, d, clock) {
    var box = host.querySelector("#v3-r-warn");
    if (!box) return;
    var seqNo = (d.warnSeq = (d.warnSeq || 0) + 1);
    if (!d.race_date || !d.distance_km) { box.innerHTML = ""; return; }
    postJson("/api/race-warnings", { id: d.id || null, name: d.name || null, date: d.race_date, distance_km: Number(d.distance_km), priority: d.priority,
      planned_rpe: d.planned_rpe || null, goal_time_seconds: d.goal_time_seconds || null })
      .then(json).then(function (res) {
        if (seqNo !== d.warnSeq) return;
        d.warnRes = res;
        if (!res.warnings || !res.warnings.length) { box.innerHTML = ""; d.warnChoice = ""; return; }
        if (res.choices && res.choices.easier && res.choices.easier.goal_time_seconds) d.warnGoalText = clock(res.choices.easier.goal_time_seconds);
        box.innerHTML = warnHtml(res, d);
        wireChoices(host, d, clock);
      }).catch(function () { if (seqNo === d.warnSeq) box.innerHTML = ""; });
  }

  function wireChoices(host, d, clock) {
    var box = host.querySelector("#v3-r-warn");
    box.querySelectorAll("[data-warn-choice]").forEach(function (b) {
      b.onclick = function () {
        var key = b.getAttribute("data-warn-choice"), c = d.warnRes.choices[key];
        d.warnChoice = key;
        if (key === "make_b") { d.priority = "B"; d.warnOffer = false; d.repaintKeepWarn = true; d.repaint(); return; }
        if (key === "easier") { if (c.goal_time_seconds) d.goal_time_seconds = c.goal_time_seconds; d.priority = "A"; d.repaintKeepWarn = true; d.repaint(); return; }
        d.priority = "A"; d.warnOffer = false; d.repaintKeepWarn = true; d.repaint();
      };
    });
    var off = box.querySelector("[data-warn-offer]");
    if (off) off.onchange = function () { d.warnOffer = off.checked; };
  }

  // Called after a successful save: the confirmed recovery offer is applied to the marathon through the normal race endpoint.
  function afterSave(d) {
    var res = d && d.warnRes, offer = res && res.choices && res.choices.easier && res.choices.easier.recovery_offer;
    if (d && d.warnChoice === "easier" && d.warnOffer && offer) {
      return api("/api/races/" + encodeURIComponent(offer.race_id), { method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_days: offer.recovery_days }) }).catch(function () {});
    }
    return Promise.resolve();
  }

  global.SeasonReadiness = { mount: mount, compare: compare, levelMark: levelMark, checkForm: checkForm, warnHtml: warnHtml, afterSave: afterSave, wireChoices: wireChoices };
})(window);
