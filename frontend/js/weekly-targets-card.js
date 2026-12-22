/* V-3 Weekly targets card (Home + top of the Week board in base weeks).
   Renders the weekly_targets payload as given (owner: backend/services/weekly_targets.py). No maths here. */
(function (global) {
  "use strict";
  function esc(s) { return global.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); }
  function fmt(k, v) { return v == null ? "–" : (k === "km" ? Number(v).toFixed(1) : String(v)); }
  function line(it) {
    var bar = it.key === "z2_minutes"
      ? '<div class="wt-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + esc(it.pct || 0) + '"><i style="width:' + esc(it.pct || 0) + '%"></i></div>' : "";
    return '<div class="wt-line' + (it.met ? " wt-met" : "") + '" data-wt="' + esc(it.key) + '">' +
      '<span class="wt-k">' + (it.met ? "✓ " : "") + esc(it.label) + "</span>" +
      '<span class="wt-v"><b>' + esc(fmt(it.key, it.done)) + "</b> / " + esc(fmt(it.key, it.target)) + "</span>" + bar + "</div>";
  }
  function mix(m) {
    if (!m || !m.target) return "";
    var has = (m.z1 + m.z2 + m.z3) > 0;
    return '<div class="wt-line wt-mix" data-wt="intensity"><span class="wt-k">Intensity mix</span><span class="wt-v"><b>' +
      (has ? esc(m.z1 + " / " + m.z2 + " / " + m.z3) : "–") + "</b> vs " + esc(m.target.z1 + " / " + m.target.z2 + " / " + m.target.z3) + "</span></div>";
  }
  function html(w) {
    if (!w || !w.items) return "";
    var head = esc(w.label || "Base") + (w.week_no ? " · week " + esc(w.week_no) + (w.weeks_total ? " of " + esc(w.weeks_total) : "") : "");
    return '<section class="wt-card" data-weekly-targets aria-label="Weekly targets"><div class="wt-head"><span class="wt-title">Weekly targets</span><span class="wt-sub">' +
      head + "</span></div>" + w.items.map(line).join("") + mix(w.intensity) + "</section>";
  }
  function render(host, w) {
    if (!host) return;
    var h = html(w);
    host.innerHTML = h;
    host.hidden = !h;
  }
  global.WeeklyTargetsCard = { html: html, render: render };
})(window);
