/* #2381: one page frame. Paints the shared subtitle (date + phase) from the backend
   into every [data-page-subtitle]; no date or phase maths here. */
(function () {
  "use strict";
  function paint(text) {
    var els = document.querySelectorAll("[data-page-subtitle]");
    for (var i = 0; i < els.length; i++) els[i].textContent = text;
  }
  function load() {
    if (!document.querySelector("[data-page-subtitle]")) return;
    fetch("/api/page-frame", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d && d.subtitle) paint(d.subtitle); else paint(""); })
      .catch(function () { paint(""); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
})();

/* #2381: shared words and empty-state helpers (display only; no data maths).
   RvWords.dash(why)      -> a dash that means "no value", with a tooltip saying why
   RvWords.empty(r, act)  -> the one empty-state component: short reason + optional action
   RvWords.duration(min)  -> "45 min" / "1 h 05" (race times stay h:mm:ss, see raceTime)
   RvWords.term(w, short) -> "Fitness (CTL)" on first use on the page, "Fitness" after */
(function (g) {
  "use strict";
  function esc(v) { return window.AppCommon.escapeHtml(v == null ? "" : String(v)); }
  var seen = {};
  g.RvWords = {
    dash: function (why) {
      var w = why || "No value yet";
      return '<span class="rv-dash" title="' + esc(w) + '" aria-label="' + esc(w) + '">\u2014</span>';
    },
    empty: function (reason, actionHtml) {
      return '<div class="rv-empty" role="status"><p class="rv-empty__reason">' + esc(reason) + "</p>" +
        (actionHtml ? '<div class="rv-empty__action">' + actionHtml + "</div>" : "") + "</div>";
    },
    duration: function (minutes) {
      if (minutes == null || minutes === "" || isNaN(Number(minutes))) return null;
      var m = Math.round(Number(minutes));
      if (m < 60) return m + " min";
      var mm = m % 60;
      return Math.floor(m / 60) + " h " + (mm < 10 ? "0" : "") + mm;
    },
    raceTime: function (sec) {
      if (sec == null || isNaN(Number(sec))) return null;
      sec = Math.round(Number(sec));
      var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
      return h + ":" + (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
    },
    term: function (word, short) {
      if (!short || seen[word]) return word;
      seen[word] = true;
      return word + " (" + short + ")";
    }
  };
})(window);

/* #2381: any element whose whole text is a lone dash gets a tooltip that says why.
   Display only. The reason comes from the nearest label in the same tile/row. */
(function () {
  "use strict";
  var DASHES = { "\u2014": 1, "\u2013": 1, "-": 1 };
  function label(el) {
    var box = el.closest("[class*='tile'],[class*='kpi'],[class*='row'],tr,li,div");
    if (!box) return "";
    var l = box.querySelector("i,.rv-label,[class*='lbl'],[class*='label'],th,label");
    var t = l && l !== el ? (l.textContent || "").trim() : "";
    return t.length && t.length < 40 ? t.toLowerCase() : "";
  }
  function annotate(root) {
    var svgs = (root || document).querySelectorAll("svg text");
    for (var k = 0; k < svgs.length; k++) {
      var tx = svgs[k];
      if (tx.children.length || !DASHES[(tx.textContent || "").trim()]) continue;
      var tt = document.createElementNS("http://www.w3.org/2000/svg", "title");
      tt.textContent = "No value yet for this axis";
      tx.appendChild(tt);
    }
    var els = (root || document).querySelectorAll("b,span,td,dd,div,strong");
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.children.length || el.hasAttribute("title") || el.closest("[title]")) continue;
      if (!DASHES[(el.textContent || "").trim()]) continue;
      var l = label(el);
      el.setAttribute("title", l ? "No " + l + " yet" : "No value yet");
    }
  }
  var timer = null;
  function schedule() { clearTimeout(timer); timer = setTimeout(function () { annotate(document); }, 150); }
  function start() {
    annotate(document);
    if (window.MutationObserver) new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  if (window.RvWords) window.RvWords.annotate = annotate;
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
