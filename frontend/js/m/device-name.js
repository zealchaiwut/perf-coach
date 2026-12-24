/* #2369: a useful device name for new sign-ins ("Android · Chrome"), never just "Phone". Pure; the shell sends it. */
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MDeviceName = api;
})(typeof window !== "undefined" ? window : this, function () {
  "use strict";
  function os(ua) {
    if (/iPhone|iPod/i.test(ua)) return "iPhone";
    if (/iPad/i.test(ua)) return "iPad";
    if (/Android/i.test(ua)) return "Android";
    if (/Windows/i.test(ua)) return "Windows";
    if (/Macintosh|Mac OS X/i.test(ua)) return "Mac";
    if (/Linux|CrOS/i.test(ua)) return "Linux";
    return "";
  }
  function browser(ua) {
    if (/EdgA?\/|Edg\//i.test(ua)) return "Edge";
    if (/SamsungBrowser/i.test(ua)) return "Samsung Internet";
    if (/Firefox|FxiOS/i.test(ua)) return "Firefox";
    if (/OPR\/|Opera/i.test(ua)) return "Opera";
    if (/CriOS|Chrome\//i.test(ua)) return "Chrome";
    if (/Safari\//i.test(ua)) return "Safari";
    return "";
  }
  /** user-agent string -> "Android · Chrome"; "Phone" only when the agent says nothing. */
  function deviceName(ua) {
    ua = String(ua || "");
    var parts = [os(ua), browser(ua)].filter(Boolean);
    return parts.length ? parts.join(" · ") : "Phone";
  }
  return { deviceName: deviceName };
});
