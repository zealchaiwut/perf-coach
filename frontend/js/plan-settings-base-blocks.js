/* V-3 Plan settings > Base blocks. Lists blocks, add / edit / remove (shared BlockedDates calendar picker),
   the suggested block after an A race with Confirm, and per-block weekly targets with steppers, the
   suggestion beside each value and Reset to suggestion. Every number comes from /api/base-blocks (owner:
   backend/services/base_targets.py); this file only lays out and sends edits. */
(function (global) {
  "use strict";
  var esc = function (s) { return global.AppCommon.escapeHtml(s == null ? "" : String(s)); };
  var API = "/api/base-blocks";
  var LABELS = ["Base", "Off-season"];
  var FIELDS = [
    { key: "run_count", title: "Runs", unit: " a week", step: 1, lo: 1, hi: 7 },
    { key: "z2_minutes", title: "Z2 minutes", unit: " min", step: 15, lo: 0, hi: 1500 },
    { key: "strides_sessions", title: "Strides", unit: " a week", step: 1, lo: 0, hi: 7 },
    { key: "strength_sessions", title: "Strength", unit: " a week", step: 1, lo: 0, hi: 7 },
    { key: "km", title: "Distance", unit: " km", step: 5, lo: 0, hi: 400, optional: true }
  ];
  var csrf = function (url, opts) {
    if (global.AppCommon && global.AppCommon.fetchWithCsrf) return global.AppCommon.fetchWithCsrf(url, opts);
    return fetch(url, Object.assign({ credentials: "same-origin" }, opts || {}));
  };
  function json(url, method, body) {
    return csrf(url, { method: method, headers: { "Content-Type": "application/json" }, body: body == null ? undefined : JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, status: r.status, body: j }; }, function () { return { ok: r.ok, status: r.status, body: {} }; }); });
  }
  function get(url) { return fetch(url, { credentials: "same-origin" }).then(function (r) { return r.json(); }); }
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function day(s) { var p = String(s).slice(0, 10).split("-"); return (+p[2]) + " " + MONTHS[+p[1] - 1] + " " + p[0]; }

  function value(f, t) { return t[f.key] == null ? "none" : (f.key === "km" ? Number(t[f.key]).toFixed(0) : t[f.key]) + f.unit; }
  function stepper(blockId, f, cur, sug) {
    var id = blockId + "-" + f.key;
    return '<div class="v3-rw" data-bb-row="' + esc(f.key) + '"><div class="v3-rl"><b>' + esc(f.title) + '</b><span class="bb-sugg">suggested ' +
      esc(sug == null ? "none" : (f.key === "km" ? Number(sug).toFixed(0) : sug) + f.unit) + '</span></div>' +
      '<div class="v3-stp"><button type="button" class="rv-btn rv-btn--icon" data-bb-step="' + esc(f.key) + '" data-dir="-1" aria-label="Less ' + esc(f.title) + '">−</button>' +
      '<b id="' + esc(id) + '-lab">' + esc(value(f, { [f.key]: cur })) + '</b>' +
      '<button type="button" class="rv-btn rv-btn--icon" data-bb-step="' + esc(f.key) + '" data-dir="1" aria-label="More ' + esc(f.title) + '">+</button></div></div>';
  }
  function blockHtml(b, wk) {
    var first = (wk && (wk.filter(function (w) { return w.kind === "build"; })[0] || wk[0])) || {};
    var sug = first.suggested || {};
    var rows = FIELDS.map(function (f) {
      var cur = b.targets && b.targets[f.key] != null ? b.targets[f.key] : (sug[f.key] != null ? sug[f.key] : null);
      return stepper(b.id, f, cur, sug[f.key]);
    }).join("");
    return '<div class="bb-block" data-bb-block="' + esc(b.id) + '"><div class="v3-rw"><div class="v3-rl"><b>' + esc(b.label) + '</b><span>' +
      esc(day(b.start_date) + " – " + day(b.end_date)) + '</span></div>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-bb-remove="' + esc(b.id) + '">Remove</button></div>' + rows +
      '<div class="v3-rw"><span class="v3-xs rv-subtitle">Progression from your last weeks; a stepper sets every week of the block.</span>' +
      '<button type="button" class="rv-btn rv-btn--secondary" data-bb-reset="' + esc(b.id) + '">Reset to suggestion</button></div></div>';
  }
  function suggestHtml(s) {
    if (!s) return "";
    return '<div class="bb-suggest" data-bb-suggest><span>Suggested after ' + esc(s.race_name || "your A race") + ': <b>' + esc(s.label) + "</b> " +
      esc(day(s.start_date) + " – " + day(s.end_date)) + '</span><button type="button" class="rv-btn" data-bb-confirm>Confirm</button></div>';
  }

  function mount(host) {
    if (!host) return;
    var st = { blocks: [], weeks: {}, suggestion: null };
    function paint() {
      var list = st.blocks.map(function (b) { return blockHtml(b, st.weeks[b.id]); }).join("");
      host.innerHTML = '<span class="rv-label">Base blocks</span>' + suggestHtml(st.suggestion) +
        (list || '<p class="rv-subtitle" data-bb-empty>No base blocks. Weeks outside a block keep the normal TSS plan.</p>') +
        (global.BlockedDates ? global.BlockedDates.html(st.blocks.map(function (b) { return { start: b.start_date, end: b.end_date, label: b.label }; }), null,
          { modes: false, keepPast: true, addText: "+ Add block", defaultLabel: "Base" }) : "") +
        '<p class="bb-err rv-subtitle" data-bb-err role="alert" hidden></p>';
      wire();
    }
    function err(msg) { var e = host.querySelector("[data-bb-err]"); if (e) { e.textContent = msg || ""; e.hidden = !msg; } }
    function fail(res) {
      var d = res && res.body && res.body.detail;
      err(typeof d === "string" ? d : (d && d.error ? d.field + ": " + d.error : "Could not save the block"));
    }
    function load() {
      return Promise.all([get(API), get(API + "/suggestion")]).then(function (r) {
        st.blocks = (r[0] && r[0].blocks) || [];
        st.suggestion = r[1] && r[1].suggestion;
        return Promise.all(st.blocks.map(function (b) {
          return get(API + "/" + b.id + "/targets").then(function (t) { st.weeks[b.id] = t.weeks || []; });
        }));
      }).then(paint, function () { host.innerHTML = '<p class="rv-subtitle">Could not load base blocks.</p>'; });
    }
    function wire() {
      var c = host.querySelector("[data-bb-confirm]");
      if (c) c.onclick = function () {
        var s = st.suggestion;
        json(API, "POST", { start_date: s.start_date, end_date: s.end_date, label: s.label, after_race_id: s.after_race_id }).then(function (r) { r.ok ? load() : fail(r); });
      };
      host.querySelectorAll("[data-bb-remove]").forEach(function (b) {
        b.onclick = function () { json(API + "/" + b.getAttribute("data-bb-remove"), "DELETE").then(function (r) { r.ok ? load() : fail(r); }); };
      });
      host.querySelectorAll("[data-bb-reset]").forEach(function (b) {
        b.onclick = function () { json(API + "/" + b.getAttribute("data-bb-reset"), "PATCH", { targets: {}, week_overrides: {} }).then(function (r) { r.ok ? load() : fail(r); }); };
      });
      host.querySelectorAll("[data-bb-step]").forEach(function (b) {
        b.onclick = function () {
          var el = b.closest("[data-bb-block]"), id = el.getAttribute("data-bb-block"), key = b.getAttribute("data-bb-step"), dir = +b.getAttribute("data-dir");
          var f = FIELDS.filter(function (x) { return x.key === key; })[0], blk = st.blocks.filter(function (x) { return x.id === id; })[0];
          var wk = st.weeks[id] || [], first = wk.filter(function (w) { return w.kind === "build"; })[0] || wk[0] || {};
          var cur = blk.targets && blk.targets[key] != null ? blk.targets[key] : (first.suggested || {})[key];
          var next = Math.max(f.lo, Math.min(f.hi, (cur == null ? 0 : Number(cur)) + dir * f.step));
          var targets = Object.assign({}, blk.targets || {}); targets[key] = next;
          json(API + "/" + id, "PATCH", { targets: targets }).then(function (r) { r.ok ? load() : fail(r); });
        };
      });
      if (global.BlockedDates) global.BlockedDates.bind(host, {
        labels: LABELS, modes: false,
        get: function () { return st.blocks.map(function (b) { return { start: b.start_date, end: b.end_date, label: b.label }; }); },
        races: function () { return []; },
        commit: commit
      });
    }
    function commit(list, meta) {
      var r = list[meta.index], b = st.blocks[meta.index];
      var call = meta.op === "remove" ? json(API + "/" + b.id, "DELETE")
        : meta.op === "edit" ? json(API + "/" + b.id, "PATCH", { start_date: r.start, end_date: r.end, label: r.label })
        : json(API, "POST", { start_date: r.start, end_date: r.end, label: r.label });
      call.then(function (res) { load().then(function () { if (!res.ok) fail(res); }); });
    }
    load();
    return { reload: load };
  }
  global.PlanSettingsBaseBlocks = { mount: mount };
})(window);
