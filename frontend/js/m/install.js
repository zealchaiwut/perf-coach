/* #2369: install state for the More card (boards 17q iPhone guide, Android prompt).
   The card exists only when the app can be installed and is not yet; otherwise nothing is drawn. */
(function (global) {
  "use strict";
  var deferred = null;
  var STEPS = [
    ["Tap <b>Share</b> ⬆︎ at the bottom of Safari"],
    ["Choose <b>Add to Home Screen</b> ⊞"],
    ["Open perf-coach <b>from the icon</b>, not Safari"]
  ];

  function ua() { return (global.navigator && navigator.userAgent) || ""; }
  function isIos() { return /iPhone|iPad|iPod/i.test(ua()); }
  function isStandalone() {
    return !!((global.matchMedia && matchMedia("(display-mode: standalone)").matches) || (global.navigator && navigator.standalone === true));
  }
  /** "ios" (guide), "android" (prompt captured), or null (installed or not possible): the card is hidden for null. */
  function kind() {
    if (isStandalone()) return null;
    if (isIos()) return "ios";
    return deferred ? "android" : null;
  }
  function prompt() {
    if (!deferred) return Promise.resolve(false);
    var d = deferred;
    deferred = null;
    d.prompt();
    return Promise.resolve(d.userChoice).catch(function () {}).then(function () { return true; });
  }
  function guideHtml() {
    return '<div class="m-install" id="m-ios-guide"><div class="m-install-head"><span class="m-install-ic">pc</span><h1>Install perf-coach</h1>' +
      '<span>iPhone doesn’t ask on its own · 3 steps in Safari</span></div>' +
      '<div class="m-card">' + STEPS.map(function (t, i) {
        return '<div class="m-row m-step"><span class="m-step-n">' + (i + 1) + "</span><span>" + t[0] + "</span></div>";
      }).join("") + "</div>" +
      '<div class="m-card"><span class="m-kicker m-kicker--grey">THEN</span><span class="m-muted">Allow notifications to hear about new runs · works offline after the first sync · keep iOS 18.4+ for the screen to stay on in the gym</span></div>' +
      '<span class="m-install-hint">Share is here ↓</span></div>';
  }

  if (global.addEventListener) {
    global.addEventListener("beforeinstallprompt", function (e) {
      e.preventDefault();
      deferred = e;
      global.dispatchEvent(new CustomEvent("pc:install"));
    });
    global.addEventListener("appinstalled", function () { deferred = null; global.dispatchEvent(new CustomEvent("pc:install")); });
  }
  global.MInstall = { kind: kind, prompt: prompt, guideHtml: guideHtml, isIos: isIos, isStandalone: isStandalone };
})(typeof window !== "undefined" ? window : globalThis);
