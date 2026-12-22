/* W-2 Pacing check section. All numbers come from /pacing-check (services/pacing_check.py);
   this file only formats and draws. Hydrates any [data-pacing-url] placeholder. */
(function (global) {
  "use strict";
  var esc = global.AppCommon ? global.AppCommon.escapeHtml.bind(global.AppCommon) : function (s) { return String(s); };
  function pace(s) { if (!s) return "—"; s = Math.round(s); return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }
  function clock(s) { s = Math.abs(Math.round(s)); var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60); return h ? h + ":" + ("0" + m).slice(-2) + ":" + ("0" + (s % 60)).slice(-2) : m + ":" + ("0" + (s % 60)).slice(-2); }

  function chart(c) {
    if (!c || !c.cap || !c.rest) return "";
    var max = Math.max(c.cap, c.rest) * 1.1;
    function bar(label, v, color, y) {
      return '<text x="0" y="' + (y + 14) + '" font-size="12" fill="currentColor">' + label + '</text>' +
        '<rect x="90" y="' + y + '" width="' + Math.round(v / max * 220) + '" height="18" rx="3" fill="' + color + '"></rect>' +
        '<text x="' + (96 + Math.round(v / max * 220)) + '" y="' + (y + 14) + '" font-size="12" fill="currentColor">' + pace(v) + '/km</text>';
    }
    return '<svg class="pc-chart" viewBox="0 0 380 56" width="100%" role="img" aria-label="First km versus rest pace">' +
      bar("First km", c.cap, "#0F4C81", 2) + bar("Rest", c.rest, "#8aa0bd", 30) + "</svg>";
  }

  function html(d) {
    var a = d.start_vs_rest, f = d.fade, b = d.cap_breaches, rows = [];
    rows.push("<li>First " + esc(d.cap_km) + " km: " + pace(a.cap.pace) + "/km" + (a.cap.hr ? ", HR " + a.cap.hr : "") + (a.cap.power ? ", " + a.cap.power + " W" : "") +
      " · rest: " + pace(a.rest.pace) + "/km" + (a.rest.hr ? ", HR " + a.rest.hr : "") + (a.rest.power ? ", " + a.rest.power + " W" : "") + "</li>");
    if (f.second_vs_first_pct != null) rows.push("<li>Second half " + (f.second_vs_first_pct >= 0 ? f.second_vs_first_pct + "% slower" : Math.abs(f.second_vs_first_pct) + "% faster") + " than the first" + (f.first_slow_km ? "; first slow km " + f.first_slow_km : "") + "</li>");
    if (b.km.length) rows.push("<li>Over the cap at km " + b.km.join(", ") + (b.peak_hr ? "; peak HR " + b.peak_hr : "") + "</li>");
    if (d.walk_breaks.length) rows.push("<li>Likely walk breaks at km " + d.walk_breaks.join(", ") + "</li>");
    var cmp = d.comparison;
    if (cmp) rows.push("<li>vs " + esc(cmp.name) + " (" + esc(cmp.date.slice(0, 4)) + "): " + (cmp.finish_delta_seconds >= 0 ? "+" : "−") + clock(cmp.finish_delta_seconds) +
      "; then " + pace(cmp.cap_pace) + " start, " + pace(cmp.rest_pace) + " rest" + (cmp.fade_pct != null ? ", fade " + cmp.fade_pct + "%" : "") + "</li>");
    return '<h3 class="rv-subtitle">Pacing check</h3><p id="pc-verdict"><b>' + esc(d.verdict) + "</b></p>" + chart(d.chart) + '<ul class="pc-list">' + rows.join("") + "</ul>";
  }

  function hydrate(el) {
    if (el.getAttribute("data-pc-done")) return;
    el.setAttribute("data-pc-done", "1");
    fetch(el.getAttribute("data-pacing-url"), { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (!d || !d.available) { el.hidden = true; return; }
      el.innerHTML = html(d); el.hidden = false;
    }).catch(function () { el.hidden = true; });
  }
  function scan() { Array.prototype.forEach.call(document.querySelectorAll("[data-pacing-url]"), hydrate); }
  global.PacingCheck = { html: html, scan: scan };
  if (typeof document !== "undefined") {
    new MutationObserver(scan).observe(document.documentElement, { childList: true, subtree: true });
    scan();
  }
})(typeof window !== "undefined" ? window : this);
