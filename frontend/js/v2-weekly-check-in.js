(function () {
  "use strict";

  // Weekly check-in, three steps, one open at a time (#2391, board 26e).
  // The backend owns every number and sentence (`data.steps`, `data.next_week`); this file only renders them
  // and remembers which step is open (PATCH open_step) so leaving and coming back continues there.
  var root = document.getElementById("wci-root");
  var weekLabel = document.getElementById("wci-week-label");
  var stepBar = document.getElementById("wci-steps");
  var state = null;
  var parsedItems = [];
  var discuss = false;
  var saveTimer = null;
  var esc = window.AppCommon && window.AppCommon.escapeHtml
    ? window.AppCommon.escapeHtml.bind(window.AppCommon)
    : function (s) { return String(s == null ? "" : s); };
  var CHECK = '<svg class="wci-check" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';

  function toast(msg) {
    var el = document.getElementById("rv-toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("is-visible");
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.classList.remove("is-visible"); }, 3200);
  }

  function setStatus(msg) {
    var el = document.getElementById("wci-live-status");
    if (el) el.textContent = msg || "";
  }

  function csrfFetch(url, opts) {
    if (window.AppCommon && typeof window.AppCommon.fetchWithCsrf === "function") {
      return window.AppCommon.fetchWithCsrf(url, opts);
    }
    return fetch(url, opts);
  }

  function patchJson(body) {
    return csrfFetch("/api/weekly-check-in", {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }).then(function (r) { if (!r.ok) throw new Error("save"); return r.json(); });
  }

  function debouncePatch(body, okToast) {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(function () {
      setStatus("Saving…");
      patchJson(body).then(function () {
        setStatus("Saved");
        if (okToast) toast(okToast);
      }).catch(function () { setStatus(""); toast("Could not save, try again"); });
    }, 300);
  }

  function segButtons(name, options, current, aria) {
    return '<div class="wci-seg wci-seg--fill" role="group" aria-label="' + esc(aria) + '">' +
      options.map(function (opt) {
        var on = String(current) === String(opt.value);
        return '<button type="button" class="rv-pick' +
          '" data-field="' + esc(name) + '" data-val="' + esc(opt.value) + '" aria-pressed="' + (on ? "true" : "false") + '">' +
          esc(opt.label) + "</button>";
      }).join("") + "</div>";
  }

  function stepsData() { return (state && state.steps) || {}; }
  function openStep() { return stepsData().open || 1; }

  // ── Rendering ──
  function closedCard(n, name, line) {
    return '<section class="rv-card wci-closed" data-checkin-step="' + n + '">' +
      '<div class="wci-closed-main">' + CHECK + '<b class="wci-closed-name">' + esc(name) + "</b>" +
      '<span class="rv-subtitle wci-closed-line">' + esc(line) + "</span></div>" +
      '<button type="button" class="rv-btn rv-btn--text" data-reopen="' + n + '" aria-label="Change ' + esc(name) + '">Change</button></section>';
  }

  function waitingCard(n, name, hint) {
    return '<section class="rv-card wci-waiting" data-checkin-step="' + n + '">' +
      '<div class="wci-closed-main"><b class="wci-closed-name">' + n + "</b><b class=\"wci-closed-name\">" + esc(name) + "</b>" +
      '<span class="rv-subtitle wci-closed-line">' + esc(hint) + "</span></div></section>";
  }

  function renderChanges(items) {
    if (!items || !items.length) return "";
    return '<div class="wci-changes"><h3 class="rv-label">Last week\'s changes</h3>' + items.map(function (c) {
      var st = c.status || "not_yet";
      var sub = [c.change_type, c.detail].filter(Boolean).join(" · ");
      return '<div class="wci-change" data-change="' + esc(c.id) + '">' +
        '<div class="wci-change-copy"><p class="wci-change-text">' + esc(c.text) + "</p>" +
        (sub ? '<p class="rv-subtitle">' + esc(sub) + "</p>" : "") + "</div>" +
        '<div class="wci-seg" role="group" aria-label="' + esc(c.text || "change") + ' status">' +
        [["done", "Done"], ["partly", "Partly"], ["not_yet", "Not yet"]].map(function (pair) {
          var on = st === pair[0];
          return '<button type="button" class="rv-pick' +
            '" data-status="' + pair[0] + '" aria-pressed="' + (on ? "true" : "false") + '">' + pair[1] + "</button>";
        }).join("") + "</div></div>";
    }).join("") + "</div>";
  }

  function renderTile(t) {
    var val = t.value == null ? RvWords.dash("Not available yet.") : esc(t.value);
    return '<div class="wci-tile' + (t.flag ? " is-flag" : "") + '" data-tile="' + esc(t.key) + '">' +
      '<span class="wci-tile-lbl">' + esc(t.label) + "</span>" +
      '<span class="rv-mono wci-tile-val">' + val + (t.value != null && t.unit ? '<span class="wci-tile-suf">' + esc(t.unit) + "</span>" : "") + "</span>" +
      (t.sub ? '<span class="rv-subtitle wci-tile-sub">' + esc(t.sub) + "</span>" : "") + "</div>";
  }

  function renderStep1(st) {
    return '<section class="rv-card rv-stack wci-open" id="step-1" data-checkin-step="1">' +
      '<h2 class="rv-title wci-open-title">Look back</h2>' +
      '<p class="wci-summary" id="wci-summary">' + esc(st.summary || "") + "</p>" +
      '<div class="wci-snap-grid">' + (st.tiles || []).map(renderTile).join("") + "</div>" +
      renderChanges(state.carried_changes) +
      '<div class="wci-actions"><button type="button" class="rv-btn rv-btn--primary" data-go="2">Next: three scores</button></div></section>';
  }

  function renderStep2(st) {
    var self = state.self_report || {};
    return '<section class="rv-card rv-stack wci-open" id="step-2" data-checkin-step="2">' +
      '<h2 class="rv-title wci-open-title">Three scores</h2>' +
      '<p class="rv-subtitle">Only what the app cannot see.</p>' +
      (st.scores || []).map(function (sc) {
        return '<div class="wci-score-row"><div><p class="wci-score-title">' + esc(sc.title) + "</p>" +
          '<p class="rv-subtitle">' + esc(sc.hint) + "</p></div>" +
          segButtons(sc.key, sc.options || [], self[sc.key], sc.title + " score") + "</div>";
      }).join("") +
      '<div class="wci-score-row"><label for="wci-note" class="wci-score-title">Anything else <span class="rv-subtitle">(optional)</span></label>' +
      '<textarea id="wci-note" rows="2" class="rv-input wci-textarea" placeholder="For example, travel next week">' +
      esc(self.note || "") + "</textarea></div>" +
      '<div class="wci-actions"><span class="rv-subtitle">Saved as you go</span>' +
      '<button type="button" class="rv-btn rv-btn--primary" data-go="3">Next: next week</button></div></section>';
  }

  var DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  var FOCUS = [["easier", "Easier week"], ["normal", "Normal"], ["push", "Push a bit"]];

  function pick(on, attrs, label, extra) {
    return '<button type="button" class="rv-pick" ' + attrs +
      ' aria-pressed="' + (on ? "true" : "false") + '">' + label + (extra || "") + "</button>";
  }

  function renderNextWeek(nw, done) {
    nw = nw || {};
    var blocked = {};
    (nw.blocked || []).forEach(function (b) { blocked[b.day] = b.mode; });
    var sore = {};
    (nw.soreness || []).forEach(function (x) { sore[x.area] = x.severity; });
    var hours = nw.hours != null ? nw.hours : nw.hours_default;
    var h = '<section class="rv-card rv-stack wci-open" id="wci-next" data-checkin-step="3">' +
      '<h2 class="rv-title wci-open-title">' + esc(nw.title || "Next week") + "</h2>" +
      '<p class="rv-subtitle">' + esc(nw.range_label || "") + (nw.started ? " has already started. Done sessions stay." : "") + "</p>" +
      '<div class="wci-score-row"><div><p class="wci-score-title">Days I can\'t train</p>' +
      '<p class="rv-subtitle">Tap again for easy only, again to clear</p></div>' +
      '<div class="wci-seg wci-seg--fill" role="group" aria-label="Days I can\'t train">' +
      DAYS.map(function (d, i) {
        var m = blocked[i];
        return pick(!!m, 'data-nw-day="' + i + '"', esc(d), m ? '<span class="wci-tile-suf">' + (m === "easy" ? "Easy" : "Off") + "</span>" : "");
      }).join("") + "</div></div>" +
      '<div class="wci-score-row"><div><p class="wci-score-title">Hours</p>' +
      '<p class="rv-subtitle">' + (nw.hours_default != null ? esc(RvWords.duration(Number(nw.hours_default) * 60)) + " in Plan settings" : "Not set in Plan settings") + "</p></div>" +
      '<div class="wci-seg" role="group" aria-label="Hours available">' +
      '<button type="button" class="rv-pick" data-nw-hours="-0.5" aria-label="Fewer hours">−</button>' +
      '<span class="rv-mono wci-hours" id="wci-hours" data-hours="' + esc(hours == null ? "" : hours) + '">' +
      (hours == null ? RvWords.dash("Hours not set yet. Use + to add some.") : esc(RvWords.duration(Number(hours) * 60))) + "</span>" +
      '<button type="button" class="rv-pick" data-nw-hours="0.5" aria-label="More hours">+</button></div></div>' +
      '<div class="wci-score-row"><div><p class="wci-score-title">Soreness</p><p class="rv-subtitle">Tap an area, again for light or real</p></div>' +
      '<div class="wci-seg wci-seg--fill" role="group" aria-label="Soreness">' +
      (nw.soreness_areas || []).map(function (a) {
        var sv = sore[a];
        return pick(!!sv, 'data-nw-sore="' + esc(a) + '"', esc(a.charAt(0).toUpperCase() + a.slice(1)), sv ? '<span class="wci-tile-suf">' + esc(sv) + "</span>" : "");
      }).join("") + pick(!(nw.soreness || []).length, 'data-nw-sore="none"', "None") + "</div></div>" +
      '<div class="wci-score-row"><div><p class="wci-score-title">Focus</p></div>' +
      '<div class="wci-seg wci-seg--fill" role="group" aria-label="Focus">' +
      FOCUS.map(function (f) { return pick((nw.focus || "normal") === f[0], 'data-field="nw-focus" data-val="' + f[0] + '"', f[1]); }).join("") + "</div></div>" +
      (nw.refine_available ? '<label class="rv-row rv-subtitle" id="wci-refine-row"><input type="checkbox" class="rv-check" id="wci-refine"' +
        (nw.refine_ai ? " checked" : "") + "> Refine with AI</label>" : "") +
      '<div class="wci-effects" id="wci-effects" aria-live="polite"><b class="wci-effects-title">What this changes in the draft</b>' +
      '<div id="wci-effects-body"></div></div>' +
      (done ? "" : '<div class="wci-actions"><button type="button" class="rv-btn rv-btn--secondary" id="wci-discuss" aria-expanded="' + (discuss ? "true" : "false") + '">Discuss with AI first</button>' +
        '<button type="button" class="rv-btn rv-btn--primary" id="wci-complete">Finish and draft the week</button></div>') +
      "</section>";
    return h;
  }

  function renderDiscuss(data) {
    return '<section class="rv-card rv-stack" id="wci-discuss-card">' +
      '<div class="rv-row"><h2 class="rv-label">Discuss with AI</h2></div>' +
      '<div class="wci-actions wci-actions--between"><span>1 &nbsp;Copy the week into your AI chat</span>' +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--secondary" id="wci-copy">Copy</button></div>' +
      '<label for="wci-paste" class="wci-score-title">2 &nbsp;Paste the answer here</label>' +
      '<textarea id="wci-paste" class="rv-input wci-textarea" rows="4" placeholder="Paste change list"></textarea>' +
      '<details class="wci-prompt-text"><summary>Show the text</summary>' +
      '<pre class="wci-preview" id="wci-preview" tabindex="0" aria-label="Text to copy">' + esc(data.prompt_preview || "") + "</pre></details>" +
      '<div class="wci-parse-actions"><button type="button" class="rv-btn rv-btn--secondary" id="wci-parse">Preview changes</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="wci-edit-paste" hidden>Edit before saving</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary" id="wci-apply" hidden>Save to week</button></div>' +
      '<div id="wci-parsed-panel" class="wci-parsed-panel" hidden aria-live="polite">' +
      '<p class="rv-label">Will be saved to this week</p><ul id="wci-parsed" class="rv-stack"></ul></div></section>';
  }

  function renderDone(nw) {
    return '<section class="rv-card rv-stack wci-done" id="wci-done" tabindex="-1">' +
      '<div class="wci-closed-main">' + CHECK + '<h2 class="rv-title wci-open-title">Done</h2></div>' +
      '<p class="rv-subtitle">' + esc((nw.title || "Next week") + " " + (nw.range_label || "") + " is drafted.") + "</p>" +
      '<div class="wci-effects"><b class="wci-effects-title">What changes next week</b><div id="wci-done-effects"></div></div></section>';
  }

  function renderError() {
    root.removeAttribute("aria-busy");
    root.innerHTML =
      '<section class="rv-card rv-stack">' +
      "<p class=\"rv-subtitle\">Could not load this week's check-in.</p>" +
      '<button type="button" class="rv-btn rv-btn--secondary" id="wci-retry">Try again</button></section>';
    var btn = document.getElementById("wci-retry");
    if (btn) btn.addEventListener("click", load);
  }

  function paintStepBar(st) {
    if (!stepBar) return;
    var cur = st.open || 1;
    stepBar.querySelectorAll(".wci-step").forEach(function (b) {
      var n = parseInt(b.getAttribute("data-step"), 10);
      var on = n === cur;
      b.classList.toggle("is-on", on);
      b.classList.toggle("is-done", n < cur || (st.completed && n <= 3));
      b.disabled = n > cur && !st.completed;
      if (on) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
  }

  function render(data, focusSel) {
    state = data;
    parsedItems = [];
    var st = data.steps || {};
    var cur = st.open || 1;
    var lines = st.lines || {};
    var names = {};
    (st.steps || []).forEach(function (s) { names[s.n] = s; });
    var done = !!st.completed;
    if (weekLabel && st.week_label) weekLabel.textContent = st.week_label;
    var html = "";
    [1, 2, 3].forEach(function (n) {
      var meta = names[n] || { name: "Step " + n, hint: "" };
      if (n === cur) {
        html += n === 1 ? renderStep1(st) : n === 2 ? renderStep2(st) : renderNextWeek(data.next_week, done);
        if (n === 3 && discuss && !done) html += renderDiscuss(data);
      } else if (n < cur) {
        html += closedCard(n, meta.name, lines[String(n)] || "");
      } else {
        html += waitingCard(n, meta.name, meta.hint);
      }
    });
    if (done && cur === 3) html += renderDone(data.next_week || {});
    root.removeAttribute("aria-busy");
    root.innerHTML = html;
    paintStepBar(st);
    bindAll();
    if (cur === 3) refreshEffects();
    if (focusSel) {
      var f = root.querySelector(focusSel);
      if (f) f.focus({ preventScroll: false });
    }
  }

  function goTo(n, focusSel) {
    if (!state) return;
    state.steps.open = n;
    discuss = discuss && n === 3;
    render(state, focusSel || "#step-" + n + " h2, #wci-next h2");
    var h = root.querySelector(".wci-open-title");
    if (h) { h.setAttribute("tabindex", "-1"); h.focus(); }
    patchJson({ open_step: n }).then(function () { setStatus("Saved"); }).catch(function () { toast("Could not save, try again"); });
  }

  // ── Next week block. All numbers and effect text come from the API; JS only renders. ──
  function nwState() { return (state && state.next_week) || {}; }

  function nwBody() {
    var nw = nwState();
    return { next_blocked: nw.blocked || [], next_hours: nw.hours, soreness: nw.soreness || [], focus: nw.focus || "normal" };
  }

  function nwSave() {
    var nw = nwState();
    var body = { next_blocked: nw.blocked || [], soreness: nw.soreness || [], focus: nw.focus || "normal" };
    if (nw.hours != null) body.next_hours = nw.hours;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(function () {
      patchJson(body).then(function () { setStatus("Saved"); }).catch(function () { toast("Could not save, try again"); });
    }, 300);
    refreshEffects();
  }

  function paintBlock(focusSel) {
    var host = document.getElementById("wci-next");
    if (!host) return;
    var tmp = document.createElement("div");
    tmp.innerHTML = renderNextWeek(nwState(), !!(state.steps && state.steps.completed));
    host.parentNode.replaceChild(tmp.firstChild, host);
    bindNextWeek();
    if (focusSel) {
      var f = document.querySelector(focusSel);
      if (f) f.focus();
    }
  }

  var effectsSeq = 0;
  function refreshEffects() {
    var seq = ++effectsSeq;
    csrfFetch("/api/weekly-check-in/preview", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(nwBody()),
    }).then(function (r) { if (!r.ok) throw new Error("preview"); return r.json(); })
      .then(function (p) {
        if (seq !== effectsSeq) return;
        var html = (p.effects || []).map(function (e) {
          return '<p class="wci-effect" data-effect="' + esc(e.key) + '"><strong>' + esc(e.title) + '</strong> <span class="rv-subtitle">· ' + esc(e.detail) + "</span></p>";
        }).join("") || '<p class="rv-subtitle">No changes to the draft.</p>';
        ["wci-effects-body", "wci-done-effects"].forEach(function (id) {
          var el = document.getElementById(id);
          if (el) el.innerHTML = html;
        });
      }).catch(function () {
        ["wci-effects-body", "wci-done-effects"].forEach(function (id) {
          var el = document.getElementById(id);
          if (el && seq === effectsSeq) el.innerHTML = '<p class="rv-subtitle">Could not load the preview.</p>';
        });
      });
  }

  function bindNextWeek() {
    var host = document.getElementById("wci-next");
    if (!host) return;
    host.querySelectorAll("[data-nw-day]").forEach(function (b) {
      b.addEventListener("click", function () {
        var nw = nwState(), d = parseInt(b.getAttribute("data-nw-day"), 10);
        var cur = (nw.blocked || []).filter(function (x) { return x.day === d; })[0];
        var rest = (nw.blocked || []).filter(function (x) { return x.day !== d; });
        if (!cur) rest.push({ day: d, mode: "none" });
        else if (cur.mode === "none") rest.push({ day: d, mode: "easy" });
        nw.blocked = rest.sort(function (a, c) { return a.day - c.day; });
        paintBlock('[data-nw-day="' + d + '"]'); nwSave();
      });
    });
    host.querySelectorAll("[data-nw-hours]").forEach(function (b) {
      b.addEventListener("click", function () {
        var nw = nwState();
        var cur = nw.hours != null ? nw.hours : (nw.hours_default || 0);
        var delta = b.getAttribute("data-nw-hours");
        nw.hours = Math.max(0.5, Math.min(40, cur + parseFloat(delta)));
        paintBlock('[data-nw-hours="' + delta + '"]'); nwSave();
      });
    });
    host.querySelectorAll("[data-nw-sore]").forEach(function (b) {
      b.addEventListener("click", function () {
        var nw = nwState(), a = b.getAttribute("data-nw-sore");
        if (a === "none") { nw.soreness = []; }
        else {
          var cur = (nw.soreness || []).filter(function (x) { return x.area === a; })[0];
          var rest = (nw.soreness || []).filter(function (x) { return x.area !== a; });
          if (!cur) rest.push({ area: a, severity: "light" });
          else if (cur.severity === "light") rest.push({ area: a, severity: "real" });
          nw.soreness = rest;
        }
        paintBlock('[data-nw-sore="' + a + '"]'); nwSave();
      });
    });
    host.querySelectorAll('[data-field="nw-focus"]').forEach(function (b) {
      b.addEventListener("click", function () {
        var v = b.getAttribute("data-val");
        nwState().focus = v;
        paintBlock('[data-field="nw-focus"][data-val="' + v + '"]'); nwSave();
      });
    });
    var refineBox = host.querySelector("#wci-refine");
    if (refineBox) {
      refineBox.addEventListener("change", function () { nwState().refine_ai = refineBox.checked; });
    }
    var dis = host.querySelector("#wci-discuss");
    if (dis) {
      dis.addEventListener("click", function () {
        discuss = !discuss;
        render(state, discuss ? "#wci-paste" : "#wci-discuss");
      });
    }
    var done = host.querySelector("#wci-complete");
    if (done) {
      done.addEventListener("click", function () {
        done.disabled = true;
        clearTimeout(saveTimer);
        var body = nwBody();
        patchJson({ next_blocked: body.next_blocked, next_hours: body.next_hours, soreness: body.soreness, focus: body.focus,
                    refine_ai: !!nwState().refine_ai, open_step: 3, complete: true })
          .then(function (d) {
            discuss = false;
            render(d, "#wci-done");
            toast(d.drafted && d.drafted.drafted ? (d.drafted.refinement && d.drafted.refinement.queued ? "Next week drafted · AI refinement queued" : "Next week drafted") : "Check-in saved; next week already has kept sessions, not re-drafted");
          }).catch(function () { done.disabled = false; toast("Could not complete, try again"); });
      });
    }
  }

  function bindAll() {
    root.querySelectorAll("[data-go]").forEach(function (b) {
      b.addEventListener("click", function () { goTo(parseInt(b.getAttribute("data-go"), 10)); });
    });
    root.querySelectorAll("[data-reopen]").forEach(function (b) {
      b.addEventListener("click", function () { goTo(parseInt(b.getAttribute("data-reopen"), 10)); });
    });

    root.querySelectorAll(".wci-change").forEach(function (row) {
      row.querySelectorAll("[data-status]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var id = row.getAttribute("data-change");
          var status = btn.getAttribute("data-status");
          row.querySelectorAll("[data-status]").forEach(function (b) {
            var on = b === btn;
            b.setAttribute("aria-pressed", on ? "true" : "false");
          });
          (state.carried_changes || []).forEach(function (c) { if (c.id === id) c.status = status; });
          var items = (state.carried_changes || []).map(function (c) { return { id: c.id, status: c.status }; });
          debouncePatch({ carried_changes: items }, "Saved");
        });
      });
    });

    root.querySelectorAll("[data-field]:not([data-field^='nw-'])").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var field = btn.getAttribute("data-field");
        var val = btn.getAttribute("data-val");
        btn.parentNode.querySelectorAll("[data-field]").forEach(function (b) {
          var on = b === btn;
          b.setAttribute("aria-pressed", on ? "true" : "false");
        });
        var payload = {};
        if (field === "feet") payload.feet = parseInt(val, 10);
        else payload[field] = val;
        state.self_report = state.self_report || {};
        state.self_report[field] = field === "feet" ? parseInt(val, 10) : val;
        debouncePatch(payload, "Scores saved");
      });
    });

    var note = root.querySelector("#wci-note");
    if (note) {
      note.addEventListener("input", function () { (state.self_report = state.self_report || {}).note = note.value; });
      note.addEventListener("blur", function () { debouncePatch({ note: note.value }, "Scores saved"); });
    }

    bindNextWeek();

    var copy = root.querySelector("#wci-copy");
    if (copy) {
      copy.addEventListener("click", function () {
        var text = (state && state.prompt_preview) || "";
        navigator.clipboard.writeText(text).then(function () { toast("Copied"); })
          .catch(function () { toast("Could not copy, select the text and copy manually"); });
      });
    }

    var parse = root.querySelector("#wci-parse");
    if (parse) {
      parse.addEventListener("click", function () {
        var raw = root.querySelector("#wci-paste").value;
        csrfFetch("/api/weekly-check-in/parse", {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ raw_text: raw }),
        }).then(function (r) { if (!r.ok) throw new Error("parse"); return r.json(); })
          .then(function (data) {
            parsedItems = data.items || [];
            var ul = root.querySelector("#wci-parsed");
            var panel = root.querySelector("#wci-parsed-panel");
            ul.innerHTML = parsedItems.map(function (it) {
              var kind = String(it.change_type || "review").toUpperCase();
              var chipCls = "wci-chip wci-chip--" + esc(String(it.change_type || "review"));
              var sub = it.review_date || it.keep || "";
              return '<li class="wci-parsed-row"><span class="' + chipCls + '">' + esc(kind) + "</span>" +
                "<span>" + esc(it.text) + "</span>" + (sub ? '<span class="rv-subtitle">' + esc(sub) + "</span>" : "") + "</li>";
            }).join("");
            if (panel) panel.hidden = parsedItems.length === 0;
            root.querySelector("#wci-apply").hidden = parsedItems.length === 0;
            root.querySelector("#wci-edit-paste").hidden = parsedItems.length === 0;
          }).catch(function () { toast("Could not parse reply"); });
      });
    }

    var editBtn = root.querySelector("#wci-edit-paste");
    if (editBtn) editBtn.addEventListener("click", function () { var ta = root.querySelector("#wci-paste"); if (ta) ta.focus(); });

    var apply = root.querySelector("#wci-apply");
    if (apply) {
      apply.addEventListener("click", function () {
        csrfFetch("/api/weekly-check-in/apply-paste", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ raw_text: root.querySelector("#wci-paste").value, items: parsedItems }),
        }).then(function (r) { if (!r.ok) throw new Error("apply"); return r.json(); })
          .then(function (d) {
            if (d.check_in) { d.check_in.steps.open = 3; render(d.check_in); }
            toast("Changes saved to next week");
          }).catch(function () { toast("Could not save paste"); });
      });
    }
  }

  if (stepBar) {
    stepBar.addEventListener("click", function (e) {
      var b = e.target.closest ? e.target.closest(".wci-step") : null;
      if (!b || b.disabled || !state) return;
      var n = parseInt(b.getAttribute("data-step"), 10);
      if (n !== openStep()) goTo(n);
    });
  }

  function load() {
    root.setAttribute("aria-busy", "true");
    root.innerHTML = '<div class="wci-skel" aria-hidden="true"><span></span><span></span><span></span></div>';
    fetch("/api/weekly-check-in", { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("load"); return r.json(); })
      .then(function (d) { render(d); })
      .catch(renderError);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", load);
  } else {
    load();
  }
})();
