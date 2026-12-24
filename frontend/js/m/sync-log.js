/* Sync log (#2369, board 17p): needs attention first (with its choices), then waiting, then sent.
   Reads the phone's own outbox; a choice goes through MStatus.choose, the same owner the status sheet uses. */
(function (global) {
  "use strict";
  function esc(v) { return AppCommon.escapeHtml(v == null ? "" : String(v)); }
  function at(ts) { return ts ? MFormat.timeOfDay(typeof ts === "number" ? ts : Date.parse(ts)) : ""; }

  function attentionCard(op) {
    var info = op.conflict_info || {};
    var choices = info.choices && info.choices.length ? info.choices : [
      { id: "keep_phone", label: "Keep phone version" }, { id: "use_server", label: "Use server version" }];
    return '<div class="m-card m-card--red" data-needs-attention="' + esc(op.client_mutation_id) + '" data-synclog>' +
      '<div class="m-row"><span class="m-st m-st--warn">Needs you</span><span class="m-muted">' + esc(at(op.created_at)) + "</span></div>" +
      "<b>" + esc(MStatus.opLabel(op)) + "</b>" +
      '<span class="m-muted">' + esc(info.message || "Changed on the web while you were offline.") + "</span>" +
      '<div class="m-row m-choices">' + choices.map(function (c, i) {
        return '<button type="button" class="m-btn' + (i === choices.length - 1 ? " m-btn--ink" : "") + '" data-choice="' + esc(c.id) + '" data-mid="' + esc(op.client_mutation_id) + '">' + esc(c.label) + "</button>";
      }).join("") + "</div></div>";
  }

  function signInCard(n) {
    return '<div class="m-card m-card--amber" id="m-signin-card"><div class="m-row"><span class="m-st m-st--wait">Waiting</span><span class="m-muted">' +
      n + " change" + (n === 1 ? "" : "s") + "</span></div><b>Signed out while offline</b>" +
      '<span class="m-muted">Your ' + n + " change" + (n === 1 ? " is" : "s are") + " kept on this phone. Sign in to send " + (n === 1 ? "it" : "them") + '.</span>' +
      '<a class="m-btn m-btn--ink" href="/login?next=/m/more/sync">Sign in</a></div>';
  }

  function render(root, ops, sync, sent) {
    var bad = ops.filter(function (o) { return o.conflict; });
    var waiting = ops.filter(function (o) { return !o.conflict; });
    var html = '<div class="m-row"><a class="m-link m-back" href="/m/more">‹ More</a>' +
      (bad.length ? '<span class="m-st m-st--warn">' + bad.length + " need" + (bad.length === 1 ? "s" : "") + " attention</span>" : "") + "</div>" +
      "";
    html += bad.map(attentionCard).join("");
    if (sync && sync.needsSignIn && waiting.length) html += signInCard(waiting.length);
    else if (waiting.length) {
      html += '<div class="m-card"><span class="m-kicker m-kicker--grey">WAITING</span>' + waiting.map(function (op) {
        return '<div class="m-sheet-row"><span class="m-dot m-dot--amber"></span><span>' + esc(MStatus.opLabel(op)) + '</span><span class="m-mono">' + esc(at(op.created_at)) + "</span></div>";
      }).join("") + "</div>";
    }
    if (sent.length) {
      html += '<div class="m-card"><span class="m-kicker m-kicker--grey">SENT</span>' + sent.map(function (r) {
        return '<div class="m-sheet-row"><span class="m-dot m-dot--green"></span><span>' + esc(MStatus.opLabel(r)) + '</span><span class="m-mono">' + esc(at(r.at)) + "</span></div>";
      }).join("") + "</div>";
    }
    if (!bad.length && !waiting.length && !sent.length) html += '<div class="m-card"><span class="m-muted">Nothing has been sent from this phone yet.</span></div>';
    root.className = "m-main m-more";
    root.innerHTML = html;
    var sub = document.getElementById("m-sub");
    if (sub) sub.textContent = "nothing is ever dropped quietly";
  }

  function mount() {
    var root = document.getElementById("m-main");
    if (!root) return;
    var title = document.getElementById("m-title");
    if (title) title.textContent = "Sync log";
    function draw() {
      Promise.all([MStore.listOutbox(), MStore.getMeta("sent-log")]).then(function (r) {
        render(root, (r[0] || []).slice().sort(function (a, b) { return String(a.created_at).localeCompare(String(b.created_at)); }), MSync.snapshot(), r[1] || []);
      });
    }
    root.addEventListener("click", function (e) {
      var b = e.target.closest("[data-choice]");
      if (b) MStatus.choose(b.getAttribute("data-mid"), b.getAttribute("data-choice")).then(draw);
    });
    global.addEventListener("pc:sync", draw);
    draw();
  }

  global.MSyncLog = { mount: mount, render: render };
})(window);
