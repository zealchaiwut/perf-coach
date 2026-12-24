/* #2367 phone Gym swap (board 17m) and exercise picker for "+ Exercise". Offline: reads only the cached bundle. */
(function (root, factory) {
  var api = factory(root);
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MGymSwap = api;
})(typeof window !== "undefined" ? window : this, function (root) {
  "use strict";

  var st = null;

  function library(bundle) {
    var lib = (bundle && bundle.library) || [];
    return Array.isArray(lib) ? lib : lib.items || [];
  }

  function lc(s) { return String(s || "").toLowerCase(); }

  function usualFor(name, bundle) {
    var hist = (bundle && bundle.swap_history) || {};
    var row = hist[name] || hist[lc(name)];
    return row ? row.usual || row.replacement || row.name || null : null;
  }

  function matches(item, q) {
    if (!q) return true;
    var blob = [item.name].concat(item.aliases || []).concat(item.muscles || []).join(" ").toLowerCase();
    return blob.indexOf(lc(q)) !== -1;
  }

  function musclesOf(name, bundle) {
    var me = library(bundle).filter(function (x) { return lc(x.name) === lc(name); })[0];
    return (me && me.muscles) || [];
  }

  /** Alternatives for the same muscles, the usual swap first. A search looks at the whole list. */
  function candidates(bundle, fromName, query) {
    var usual = usualFor(fromName, bundle);
    var mine = musclesOf(fromName, bundle);
    var list = library(bundle).filter(function (x) { return lc(x.name) !== lc(fromName); });
    if (query) list = list.filter(function (x) { return matches(x, query); });
    else if (fromName) {
      list = list.filter(function (x) {
        return lc(x.name) === lc(usual) || (mine.length && (x.muscles || []).some(function (m) { return mine.indexOf(m) !== -1; }));
      });
    }
    list.sort(function (a, b) { return (lc(a.name) === lc(usual) ? 0 : 1) - (lc(b.name) === lc(usual) ? 0 : 1); });
    return { usual: usual, rows: list.slice(0, 12), muscles: mine };
  }

  function esc(v) { return root.AppCommon ? root.AppCommon.escapeHtml(v == null ? "" : String(v)) : String(v == null ? "" : v); }

  function close() {
    var h = typeof document !== "undefined" && document.getElementById("gs-swap-sheet");
    if (h) h.remove();
    st = null;
  }

  function render() {
    var host = document.getElementById("gs-swap-sheet");
    if (!host) return;
    var c = candidates(st.bundle, st.fromName, st.query);
    var swapping = !!st.fromName;
    var rows = c.rows.map(function (it) {
      var isUsual = c.usual && lc(it.name) === lc(c.usual);
      var last = root.MFormat ? MFormat.lastLine((st.bundle.last_numbers || {})[it.name]) : "";
      var sub = (isUsual ? "you swapped to this before" : (it.muscles || []).join(" · ")) + (last ? " · last " + last : "");
      return '<button type="button" class="gs-ol gs-pick' + (isUsual ? " usual" : "") + '" data-pick="' + esc(it.name) + '"><span class="gs-s">' + (isUsual ? "★" : "·") +
        '</span><div class="gs-nn"><b>' + esc(it.name) + "</b><span>" + esc(sub) + "</span></div></button>";
    }).join("") || '<div class="gs-sm">No matches.</div>';
    host.innerHTML = '<div class="mp-scrim" id="gs-s-scrim"></div><div class="mp-sheet" role="dialog" aria-label="' + (swapping ? "Swap exercise" : "Add exercise") + '"><span class="mp-grab"></span>' +
      '<b class="gs-h">' + (swapping ? "Swap " + esc(st.label || st.fromName) : "Add an exercise") + "</b>" +
      (swapping && c.muscles.length && !st.query ? '<span class="gs-sm">Same muscles: ' + esc(c.muscles.join(" · ")) + ". Sets and plan carry over.</span>" : "") +
      rows + '<input class="gs-search" id="gs-s-q" type="search" placeholder="🔍 Search the exercise list…" value="' + esc(st.query) + '" aria-label="Search the exercise list">' +
      (swapping ? '<button type="button" class="gs-only" id="gs-s-future" aria-pressed="' + (st.future ? "true" : "false") + '">' +
        (st.future ? "Also use in future sessions · tap for this session only" : "Only this session · the plan stays the same") + "</button>" : "") + "</div>";
    host.querySelector("#gs-s-scrim").addEventListener("click", close);
    var q = host.querySelector("#gs-s-q");
    q.addEventListener("input", function () {
      st.query = q.value;
      render();
      var again = document.getElementById("gs-s-q");
      again.focus();
      again.setSelectionRange(st.query.length, st.query.length);
    });
    var f = host.querySelector("#gs-s-future");
    if (f) f.addEventListener("click", function () { st.future = !st.future; render(); });
    host.querySelectorAll("[data-pick]").forEach(function (b) {
      b.addEventListener("click", function () {
        var done = st.onDone, future = st.future, from = st.fromName;
        close();
        done({ from: from, to: b.getAttribute("data-pick"), future: future });
      });
    });
  }

  /** opts: {bundle, fromName, label, onDone}. fromName null = pick an exercise to add. */
  function open(opts) {
    close();
    st = { bundle: opts.bundle, fromName: opts.fromName || null, label: opts.label, query: "", future: false, onDone: opts.onDone };
    var host = document.createElement("div");
    host.id = "gs-swap-sheet";
    document.body.appendChild(host);
    render();
  }

  return { open: open, close: close, usualFor: usualFor, matches: matches, candidates: candidates };
});
