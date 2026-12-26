/* Home v4 "Your days" (#2149): renders your_days as given. Type/RPE pills are the shared V2SessionTags. */
(function () {
  "use strict";
  var esc = function (s) { return window.AppCommon.escapeHtml(s == null || typeof s === "object" ? "" : String(s)); };
  var host = null, onChanged = null, ctx = { runIds: [] };

  function pills(it, review) {
    var id = it.workout_id || (review ? it.id : null);
    if (!id) return "";
    var strength = /strength|plyo|lift|mobility/i.test(it.kind || it.type || "");
    return '<span class="h4-pills" data-feel-id="' + esc(id) + '" data-is-run="' + (strength ? 0 : 1) + '" data-run-subtype="' +
      esc(it.run_subtype || "") + '" data-rpe="' + esc(it.session_effort == null ? "" : it.session_effort) + '"></span>';
  }
  /* #2185: RPE that only came from the race plan: dashed pill + one-tap Confirm (POST /api/workouts/{id}/review). */
  function suggested(it) {
    if (!it.rpe_suggested || !it.workout_id) return "";
    return '<span class="h4-rpe-sug" data-rpe-suggested><span class="h4-rpe-sug__pill">RPE ' + esc(it.suggested_rpe) + ' · suggested</span>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-confirm-rpe="' + esc(it.workout_id) + '">Confirm</button></span>';
  }
  function when(it) {
    if (!it.start_label) return "";
    return '<span class="h4-sm h4-when">' + (it.is_night ? "Night run · " : "") + esc(it.start_label) + "</span>";
  }
  /* #2168 low-key copy-ids button; ids come from the row as given. */
  function copyBtn(it) {
    var o = { session: it.planned_id || (it.workout_id ? "" : (it.kind === "race" ? "" : it.id)), workout: it.workout_id, race: it.race_id, date: it.date };
    return '<button type="button" class="rv-btn rv-btn--icon" data-copy-ids="' + esc(JSON.stringify(o)) + '" aria-label="Copy ids" title="Copy ids"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></svg></button>';
  }
  function raceCard(it) {
    return '<div class="h4-q h4-q--dark" data-race-item="' + esc(it.race_id || "") + '"' + (it.workout_id ? ' data-race-wid="' + esc(it.workout_id) + '"' : "") + ' data-race-date="' + esc(it.date || "") + '"><i class="h4-beam" aria-hidden="true"></i><span class="h4-ty">Race</span>' +
      '<div class="h4-qt"><b>' + esc(it.name || "Race") + "</b>" + when(it) + '<span class="h4-sm">' + esc(it.metrics_line || "") + "</span></div>" +
      (it.tss_label ? '<b class="h4-mono">' + esc(it.tss_label) + "</b>" : "") +
      '<button type="button" class="rv-btn rv-btn--sm rv-btn--lime" data-raceplan="' + esc(it.race_id || "") + '">Race plan</button>' + copyBtn(it) + '</div>';
  }
  function row(it, review) {
    var strength = /strength|plyo|lift|mobility/i.test(it.kind || it.type || "");
    var sub = [it.subtitle, it.result_label, it.metrics_line, it.counts_for].filter(Boolean).join(" · ");
    var id = it.workout_id || it.id;
    return '<div class="h4-q' + (review ? " h4-q--rev" : "") + '" data-wid="' + esc(id) + '"' + (it.workout_id ? ' data-open-wid="' + esc(it.workout_id) + '"' : "") + '><div class="h4-qt"><b>' + esc(it.name || "Session") +
      (review ? ' <span class="h4-tag">to review</span>' : "") + '</b><span class="h4-sm">' + esc(sub) + "</span>" + when(it) + "</div>" + pills(it, review) + suggested(it) +
      (strength ? '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-logsets="' + esc(id) + '">Log sets</button>' :
        '<b class="h4-tss">' + esc(it.tss_label ? it.tss_label.replace(" TSS", "") : "") + ' <span class="h4-sm">' + (it.tss_label ? "TSS" : "") + "</span></b>") + copyBtn(it) + "</div>";
  }
  function node(cls, head, sub, body) {
    return '<div class="h4-tl' + cls + '"><div class="h4-tlh"><b>' + esc(head) + '</b><span class="h4-sm">' + esc(sub) + '</span></div><div class="h4-tlb">' + body + "</div></div>";
  }
  /* #2198: the check-in line on the right of the today row. The card's state (HomeV4Checkin.state) wins once it has
     loaded; before that the payload's checkin_summary fills in. sync() in home-v4-checkin.js keeps it current. */
  function ckLine(sum) {
    sum = sum || {};
    var st = window.HomeV4Checkin && window.HomeV4Checkin.state;
    var w = st && st.weight_kg != null ? st.weight_kg : sum.weight_kg, ft = st && st.feet != null ? st.feet : sum.feet;
    var done = w != null || ft != null || !!sum.logged;
    return '<span class="h4-ckline" data-ck-line>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-ck-jump data-ck-log' + (done ? " hidden" : "") + '>Log check-in</button>' +
      '<a class="h4-cklink" href="#checkin" data-ck-jump data-ck-done' + (done ? "" : " hidden") + '>Check-in done <span data-ck-sum>' + esc(sumText(w, ft)) + "</span></a></span>";
  }
  function sumText(w, ft) { return ft != null ? "feet " + ft : ""; } /* #2389: weight is shown in the check-in card only */
  function today(g) {
    var items = g.items || [], it = items[0], view = g.view || {};
    var title = g.state === "rest" || !it ? (view.title || "Rest day") : "Daily check-in";
    var fr = g.freshness, ft = fr != null && typeof fr === "object" ? (fr.line != null ? fr.line : fr.value) : fr;
    var f = ft != null && ft !== "" ? " · " + esc(ft) : "";
    return node(" h4-tl--cur", g.label, "today",
      '<div class="h4-q"><div class="h4-qt"><b>' + esc(title) + '</b><span class="h4-sm">check-in' + f + "</span></div>" +
      ckLine(g.checkin_summary) + '</div>' +
      items.map(function (i) { return i.kind === "race" ? raceCard(i) : row(i, false); }).join(""));
  }
  /* #2188: next three days; drafts dashed with Keep / Edit / ✕, kept sessions solid. */
  function draftRow(it) {
    var r = row(it, false);
    if (it.state !== "draft") return r;
    var id = esc(it.planned_id || it.id);
    return r.replace('<div class="h4-q"', '<div class="h4-q h4-q--draft" data-draft-row="' + id + '"').replace(/<\/div>$/,
      '<span class="h4-dact"><button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-keep-draft="' + id + '">Keep</button>' +
      '<button type="button" class="rv-btn rv-btn--secondary rv-btn--sm" data-edit-draft="' + id + '" data-date="' + esc(it.date) + '">Edit</button>' +
      '<button type="button" class="rv-btn rv-btn--icon" data-drop-draft="' + id + '" aria-label="Remove draft"><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span></div>');
  }
  function nextDays(g) {
    if (g.empty && !g.until_label) return ""; /* #2389: nothing to say -> no block (the week has no more sessions) */
    if (g.empty) {
      return node("", g.until_label ? "Nothing planned until " + g.until_label : "Nothing planned", "next days",
        '<div class="h4-q h4-q--empty"><div class="h4-qt"><b>Nothing planned until ' + esc(g.until_label || "later") + '</b><span class="h4-sm">Draft the rest of the week</span></div>' +
        '<button type="button" class="rv-btn rv-btn--sm rv-btn--lime" data-draft-week="' + esc(g.draft_week || "") + '">Draft the rest of the week</button></div>');
    }
    return (g.days || []).map(function (d) {
      var r = d.race, p = r && r.panel || {}, it = (d.items || [])[0] || {};
      if (r) {
        return node("", d.label, "planned", '<div class="h4-q h4-q--dark"><i class="h4-beam" aria-hidden="true"></i><span class="h4-ty">Race' + (r.priority ? " · " + esc(r.priority) : "") +
          '</span><div class="h4-qt"><b>' + esc(it.name || p.race_name) + '</b><span class="h4-sm">' + esc(r.line || "") + '</span></div><b class="h4-mono">' + esc(r.est_label || "") +
          '</b><button type="button" class="rv-btn rv-btn--sm rv-btn--lime" data-raceplan="' + esc(p.race_id || "") + '">Race plan</button></div>');
      }
      return node("", d.label, "planned", d.items.map(draftRow).join(""));
    }).join("");
  }
  function render(d) {
    var gs = (d && d.groups) || [], out = "", ids = [];
    gs.forEach(function (g) {
      (g.items || []).forEach(function (i) { if (i.workout_id || g.kind === "to_review") ids.push(i.workout_id || i.id); });
      if (g.kind === "last_done" && (g.items || []).length) out += node("", g.label, "done", g.items.map(function (i) { return row(i, false); }).join(""));
      else if (g.kind === "to_review") (g.days || []).forEach(function (dy) { out += node("", dy.label, "still to review", dy.items.map(function (i) { return row(i, true); }).join("")); });
      else if (g.kind === "today") out += today(g);
      else if (g.kind === "next_days") out += nextDays(g);
      else if (g.kind === "next_week" && (g.items || []).length) {
        out += node("", "Next week", "drafts", '<div class="h4-drafts">' + g.items.map(function (i) {
          return '<button type="button" class="h4-dr" data-draft="' + esc(i.planned_id || i.id) + '" data-date="' + esc(i.date) + '"><b>' + esc(i.date_label || i.date) + "</b>" + esc(i.name) +
            '<span class="h4-sm">' + esc(i.tss_label ? "~" + i.tss_label : "") + " · " + esc(i.state || "draft") + "</span></button>";
        }).join("") + "</div>");
      }
    });
    ctx.runIds = ids;
    var tg = gs.filter(function (g) { return g.kind === "today"; })[0];
    ctx.todayItems = tg ? tg.items || [] : [];
    var dropIn = ctx.dropIn; ctx.dropIn = false;
    host.innerHTML = '<div class="h4-hrow"><span class="h4-lbl">Your days</span><span class="h4-sm">done · today · next — review and log right here</span></div>' + out;
    mount();
  }
  /* #2200: a row's TSS ticks from its previous value to the new one; only changed rows animate. */
  var lastTss = {};
  function tickTss() {
    host.querySelectorAll("[data-wid] .h4-tss").forEach(function (el) {
      var id = el.closest("[data-wid]").getAttribute("data-wid"), n = parseFloat(el.textContent);
      if (isNaN(n)) return;
      var prev = lastTss[id]; lastTss[id] = n;
      if (prev == null || prev === n || M().isReduced()) return;
      var num = el.firstChild; if (!num || num.nodeType !== 3) return;
      var t0 = window.performance.now();
      (function step(t) { var p = Math.min(1, (t - t0) / 300); num.nodeValue = Math.round(prev + (n - prev) * p) + " "; if (p < 1) requestAnimationFrame(step); })(t0);
    });
  }
  function M() { return window.HomeV4Motion; }
  function toast(m) { if (window.V2Toast) window.V2Toast.show(m); else if (window.RevampUI) window.RevampUI.showToast(m); }
  function sameDayFor(wid) {
    var items = ctx.todayItems || [], out = [];
    if (items.length < 2) return out;
    items.forEach(function (i) {
      if (i.workout_id === wid) return;
      out.push({ label: i.name, workoutId: i.workout_id || null, plannedId: i.planned_id || null, raceId: i.kind === "race" ? i.race_id : null, date: i.date, kind: i.kind });
    });
    return out;
  }
  function mount() {
    var tags = window.V2SessionTags;
    if (tags) host.querySelectorAll("[data-feel-id]").forEach(function (h) {
      tags.mount(h, { workoutId: h.getAttribute("data-feel-id"), isRun: h.getAttribute("data-is-run") === "1",
        runSubtype: h.getAttribute("data-run-subtype") || null, rpe: h.getAttribute("data-rpe"),
        onChange: function () { var r = h.closest("[data-wid]"); if (r) { M().touch(r.getAttribute("data-wid"), "saved"); M().setState(r, "saved"); } if (onChanged) onChanged(); window.dispatchEvent(new CustomEvent("v2:log-refresh")); } });
    });
    host.querySelectorAll("[data-race-item]").forEach(function (c) {
      c.addEventListener("click", function (e) {
        if (e.target.closest("[data-raceplan],[data-copy-ids]")) return;
        var id = c.getAttribute("data-race-item");
        window.RaceLink.open({ raceId: id, workoutId: c.getAttribute("data-race-wid") || null, date: c.getAttribute("data-race-date") || null });
      });
    });
    host.querySelectorAll("[data-confirm-rpe]").forEach(function (b) {
      b.addEventListener("click", function (e) {
        e.stopPropagation();
        var send = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
        var row = b.closest("[data-wid]");
        b.disabled = true; M().setState(row, "pending");
        send("/api/workouts/" + encodeURIComponent(b.getAttribute("data-confirm-rpe")) + "/review", { method: "POST", credentials: "same-origin" })
          .then(function (r) {
            if (!r || !r.ok) throw new Error("fail");
            M().setState(row, "saved");
            var tag = row && row.querySelector(".h4-tag"); if (tag) tag.classList.add("h4-shrink");
            toast("RPE confirmed"); if (onChanged) onChanged(); window.dispatchEvent(new CustomEvent("v2:log-refresh"));
          })
          .catch(function () { b.disabled = false; M().setState(row, "error"); M().retry(row, function () { b.click(); }); });
      });
    });
    host.querySelectorAll("[data-copy-ids]").forEach(function (b) {
      b.addEventListener("click", function (e) {
        e.stopPropagation();
        var ids = {};
        try { ids = JSON.parse(b.getAttribute("data-copy-ids")); } catch (x) {}
        if (window.SessionDrawerView) window.SessionDrawerView.copyIds(ids, toast);
      });
    });
    host.querySelectorAll("[data-open-wid]").forEach(function (c) {
      c.addEventListener("click", function (e) {
        if (e.target.closest("button,input,a,.h4-pills")) return;
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: c.getAttribute("data-open-wid"), runIds: ctx.runIds, sameDay: sameDayFor(c.getAttribute("data-open-wid")) });
      });
    });
    host.querySelectorAll("[data-logsets]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ workoutId: b.getAttribute("data-logsets"), kind: "strength", runIds: ctx.runIds });
      });
    });
    host.querySelectorAll("[data-draft]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ plannedId: b.getAttribute("data-draft"), date: b.getAttribute("data-date") });
      });
    });
    function send(method, url, body) {
      var f = window.AppCommon && window.AppCommon.fetchWithCsrf ? window.AppCommon.fetchWithCsrf : fetch;
      return f(url, { method: method, credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined })
        .then(function (r) { if (!r || !r.ok) throw new Error("fail"); return r; });
    }
    function act(sel, attr, run, ok, leave) {
      host.querySelectorAll(sel).forEach(function (b) {
        b.addEventListener("click", function (e) {
          e.stopPropagation();
          var row = b.closest("[data-draft-row],[data-wid],.h4-q") || b;
          function go() {
            b.disabled = true; b.classList.add("is-pending"); M().setState(row, "pending"); M().clearRetry(row);
            /* #2266: animate at once (keep -> solid + lime tick, discard -> shrink), in-flight line, revert on failure */
            var oc = leave ? "opt-fadeout" : (sel.indexOf("keep") > -1 ? "opt-keep" : "");
            row.classList.add("opt-inflight"); if (oc && !M().isReduced()) row.classList.add(oc);
            run(b.getAttribute(attr)).then(function () {
              row.classList.remove("opt-inflight");
              b.classList.remove("is-pending");
              M().setState(row, "saved");
              if (leave) M().discard(row, function () { if (onChanged) onChanged(); });
              else { M().touch(b.getAttribute(attr), "saved"); if (onChanged) onChanged(); }
            }).catch(function () {
              b.disabled = false; b.classList.remove("is-pending", "opt-inflight"); row.classList.remove("opt-inflight", "opt-fadeout", "opt-keep");
              M().setState(row, "error"); M().retry(row, go);
              if (window.V2Toast) window.V2Toast.show("Could not save. Your change was undone.", { actionLabel: "Retry", ms: 8000, onAction: go });
            });
          }
          go();
        });
      });
    }
    act("[data-keep-draft]", "data-keep-draft", function (id) { return send("POST", "/api/plan/drafts/" + encodeURIComponent(id) + "/accept", {}); }, "Kept");
    act("[data-drop-draft]", "data-drop-draft", function (id) { return send("DELETE", "/api/planned-sessions/" + encodeURIComponent(id)); }, "Draft removed", true);
    act("[data-draft-week]", "data-draft-week", function (wk) { ctx.dropIn = true; return send("POST", "/api/week-draft", { week: wk || null, keep_user: true }).catch(function (e) { ctx.dropIn = false; throw e; }); }, "Week drafted");
    host.querySelectorAll("[data-edit-draft]").forEach(function (b) {
      b.addEventListener("click", function (e) {
        e.stopPropagation();
        if (window.V2SessionDrawer) window.V2SessionDrawer.open({ plannedId: b.getAttribute("data-edit-draft"), date: b.getAttribute("data-date") });
      });
    });
    host.querySelectorAll("[data-raceplan]").forEach(function (b) {
      b.addEventListener("click", function () {
        var id = b.getAttribute("data-raceplan");
        window.RaceLink.open({ raceId: id, workoutId: b.getAttribute("data-race-wid") || null });
      });
    });
    host.querySelectorAll("[data-ck-jump]").forEach(function (b) {
      b.addEventListener("click", function (e) {
        e.preventDefault();
        var card = document.getElementById("checkin");
        if (card && window.HomeV4Motion) window.HomeV4Motion.jumpTo(card, card.querySelector("[data-ck-weight]"));
      });
    });
    if (window.HomeV4Checkin) window.HomeV4Checkin.sync();
  }
  window.HomeV4Days = {
    init: function (el, refresh) { host = el; onChanged = refresh; },
    render: function (d) { if (host) render(d); }
  };
})();
