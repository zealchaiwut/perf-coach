// Revamp Home (P5-1): today hero, race plan panel, alert strip.
// APIs: GET /api/home/revamp (primary), GET /api/home/weight-card, GET /api/body-log/weekly-rollup.
(function () {
  "use strict";

  var esc = window.AppCommon && window.AppCommon.escapeHtml
    ? window.AppCommon.escapeHtml.bind(window.AppCommon)
    : function (s) { return String(s == null ? "" : s); };

  function csrfToken() {
    var m = document.cookie.match(/(?:^|;\s*)csrf-token=([^;]*)/);
    if (m) return Promise.resolve(decodeURIComponent(m[1]));
    return fetch("/api/csrf-token", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (b) { return (b && b.csrf_token) || ""; })
      .catch(function () { return ""; });
  }

  function fmtPace(spk) {
    if (spk == null) return "—";
    var m = Math.floor(spk / 60);
    var s = spk % 60;
    return m + ":" + (s < 10 ? "0" : "") + s + " /km";
  }

  function weekdayLong(iso) {
    var p = String(iso || "").slice(0, 10).split("-");
    if (p.length !== 3) return iso || "";
    var y = parseInt(p[0], 10);
    var m = parseInt(p[1], 10);
    var d = parseInt(p[2], 10);
    if (!y || !m || !d) return iso || "";
    try {
      return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-GB", {
        weekday: "long",
        day: "numeric",
        month: "long",
        timeZone: "UTC",
      });
    } catch (e) {
      return iso;
    }
  }

  function greetingText(name) {
    var tz = (window.AppCommon && window.AppCommon.TIMEZONE) || "Asia/Bangkok";
    var hour = 9;
    try {
      hour = parseInt(new Intl.DateTimeFormat("en-GB", {
        hour: "numeric",
        hour12: false,
        timeZone: tz,
      }).format(new Date()), 10);
    } catch (e) { /* keep morning */ }
    var hello = hour < 12 ? "Good morning" : (hour < 18 ? "Good afternoon" : "Good evening");
    return name ? hello + ", " + name : hello;
  }

  function recentWhoChip(who) {
    var w = String(who || "").toUpperCase();
    if (w.indexOf("SUPPORT") >= 0) return "rv-chip--who-support";
    return "rv-chip--who";
  }

  function tile(label, value) {
    return '<div class="rv-tile"><span class="rv-subtitle" style="font-size:12px;font-weight:700">' + esc(label) +
      '</span><span class="rv-mono" style="font-size:17px;font-weight:600">' + esc(value) + "</span></div>";
  }

  function alertTitle(id) {
    if (id === "weekly_checkin") return "Weekly check-in.";
    if (id === "review_due") return "Review due.";
    if (id === "week_planned_ceiling") return "Week is over the ceiling.";
    if (id === "sync_stale" || id === "sync") return "Sync needs attention.";
    return "";
  }

  function alertCta(id) {
    if (id === "weekly_checkin") return "Open check-in";
    if (id === "review_due") return "Record outcome";
    if (id === "week_planned_ceiling") return "Open plan";
    return "Open";
  }

  function renderAlerts(host, alerts) {
    if (!host) return;
    if (!alerts || !alerts.length) {
      host.hidden = true;
      host.innerHTML = "";
      return;
    }
    host.hidden = false;
    host.innerHTML = alerts.map(function (a) {
      var title = alertTitle(a.rule_id);
      return '<div class="rv-alert-strip" data-alert="' + esc(a.rule_id) + '">' +
        "<span>" + (title ? "<b>" + esc(title) + "</b> " : "") + esc(a.message) + "</span>" +
        '<a href="' + esc(a.href || "/v2/home") + '">' + esc(alertCta(a.rule_id)) + "</a></div>";
    }).join("");
  }

  function patchBodyLog(payload) {
    return csrfToken().then(function (token) {
      var headers = { "Content-Type": "application/json" };
      if (token) headers["X-CSRF-Token"] = token;
      return fetch("/api/body-log", {
        method: "PATCH",
        credentials: "same-origin",
        headers: headers,
        body: JSON.stringify(payload),
      });
    });
  }

  function dailyBasicsHtml(basics) {
    basics = basics || {};
    var w = basics.weight_kg;
    var wLogged = w != null ? '<span class="rv-daily-logged">Logged</span>' : "";
    var stepsVal = basics.steps != null ? esc(basics.steps) : "";
    return (
      '<aside class="rv-daily-basics" aria-label="Daily basics">' +
      '<div class="rv-daily-head"><h2 class="rv-label">Daily basics</h2>' +
      '<span class="rv-subtitle">under 10 s</span></div>' +
      '<div class="rv-daily-row"><label for="rv-db-weight">Morning weight' +
      '<span class="rv-subtitle"> feeds the 7-day average, not judged daily</span></label>' +
      '<div><input type="number" step="0.1" min="40" max="200" class="rv-daily-input" id="rv-db-weight" data-bl-field="weight_kg" value="' +
      (w != null ? esc(w) : "") + '" inputmode="decimal" aria-label="Morning weight in kilograms" />' +
      wLogged + "</div></div>" +
      '<div class="rv-daily-row"><span>Lunch rule<span class="rv-subtitle"> protein palm · ½ plate veg · rice for the day</span></span>' +
      '<div class="rv-daily-toggle" role="group" aria-label="Did lunch follow the rule" data-bl-field="lunch_rule">' +
      '<button type="button" data-val="true" aria-pressed="' + (basics.lunch_rule === true ? "true" : "false") +
      '" class="' + (basics.lunch_rule === true ? "is-on" : "") + '">Yes</button>' +
      '<button type="button" data-val="false" aria-pressed="' + (basics.lunch_rule === false ? "true" : "false") +
      '" class="' + (basics.lunch_rule === false ? "is-on" : "") + '">No</button>' +
      "</div></div>" +
      '<div class="rv-daily-row"><label for="rv-db-steps">Steps' +
      '<span class="rv-subtitle"> from the watch · walk after lunch and dinner</span></label>' +
      '<input type="number" min="0" step="1" class="rv-daily-input" id="rv-db-steps" data-bl-field="steps" value="' +
      stepsVal + '" inputmode="numeric" aria-label="Steps" /></div>' +
      '<div class="rv-daily-row"><span>Feet<span class="rv-subtitle"> numbness gone? 0 none · 3 still numb</span></span>' +
      '<div class="rv-daily-feet rv-daily-toggle" role="group" aria-label="Feet score 0 to 3" data-bl-field="feet">' +
      [0, 1, 2, 3].map(function (n) {
        return '<button type="button" data-val="' + n + '" aria-pressed="' + (basics.feet === n ? "true" : "false") +
          '" class="' + (basics.feet === n ? "is-on" : "") + '" aria-label="Feet ' + n + '">' + n + "</button>";
      }).join("") +
      "</div></div></aside>"
    );
  }

  function bindDailyBasics(host, reload) {
    if (!host) return;
    var weight = host.querySelector("#rv-db-weight");
    if (weight) {
      weight.addEventListener("change", function () {
        var v = parseFloat(weight.value, 10);
        if (!v || v < 40 || v > 200) return;
        patchBodyLog({ weight_kg: v }).then(function () { return reload(); });
      });
    }
    var steps = host.querySelector("#rv-db-steps");
    if (steps) {
      steps.addEventListener("change", function () {
        var v = parseInt(steps.value, 10);
        if (isNaN(v) || v < 0) return;
        patchBodyLog({ steps: v }).then(function () { return reload(); });
      });
    }
    host.querySelectorAll(".rv-daily-toggle").forEach(function (group) {
      var field = group.getAttribute("data-bl-field");
      group.querySelectorAll("button").forEach(function (btn) {
        btn.addEventListener("click", function () {
          var raw = btn.getAttribute("data-val");
          var payload = {};
          if (field === "lunch_rule") payload.lunch_rule = raw === "true";
          else if (field === "feet") payload.feet = parseInt(raw, 10);
          patchBodyLog(payload).then(function () { return reload(); });
        });
      });
    });
  }

  function supportBlocksHtml(blocks) {
    return (blocks || []).map(function (b) {
      var done = b.status === "done";
      return '<div class="rv-support-line">' +
        '<span' + (done ? ' style="text-decoration:line-through;color:var(--rv-secondary)"' : "") + ">" + esc(b.name) + "</span>" +
        (done ? '<span class="rv-chip rv-chip--done">DONE</span>' : (
          b.mark_done_allowed
            ? '<button type="button" class="rv-btn rv-btn--secondary" data-mark-done="' + esc(b.id) + '">Done</button>'
            : ""
        )) +
        "</div>";
    }).join("");
  }

  function syncAgeLabel(syncSummary) {
    syncSummary = syncSummary || {};
    var states = [syncSummary.strava, syncSummary.stryd].filter(Boolean);
    var best = null;
    states.forEach(function (s) {
      if (!s || !s.last_success_at) return;
      var t = Date.parse(s.last_success_at);
      if (!isNaN(t) && (best == null || t > best)) best = t;
    });
    if (best == null) return "";
    var hrs = Math.round((Date.now() - best) / 3600000);
    if (hrs < 1) return " · last sync just now";
    return " · last sync " + hrs + " h ago";
  }

  function headerPillText(data) {
    var card = data && data.next_race;
    var race = card && card.available ? (card.race || {}) : null;
    var dtr = race && (race.days_to_race != null ? race.days_to_race : card.days_to_race);
    var name = race && race.name;
    if (name && dtr != null) {
      if (dtr >= 14) {
        var weeks = Math.round(dtr / 7);
        return name + " · " + weeks + (weeks === 1 ? " week" : " weeks");
      }
      return name + " · " + dtr + (dtr === 1 ? " day" : " days");
    }
    return (data && data.header_race_pill) || "";
  }

  function renderHeaderPill(pillText) {
    var el = document.getElementById("rv-home-race-pill");
    if (!el) return;
    if (!pillText) {
      el.hidden = true;
      el.textContent = "";
      return;
    }
    el.hidden = false;
    el.textContent = pillText;
  }

  function renderDailyBasicsCard(host, basics, reload) {
    if (!host) return;
    host.hidden = false;
    host.innerHTML = dailyBasicsHtml(basics || {});
    bindDailyBasics(host, reload || load);
  }

  function renderHero(host, data, reload) {
    if (!host) return;
    var hero = data.hero || {};
    var session = hero.session;
    var racePlan = data.show_race_plan && data.race_plan;
    var main = "";

    if (hero.state === "rest") {
      main =
        '<div class="rv-home-hero-main">' +
        '<p class="rv-title" style="font-size:1.35rem">Rest day</p>' +
        '<p class="rv-subtitle">Recovery is on the plan.</p></div>';
    } else if (hero.state === "empty") {
      main =
        '<div class="rv-home-hero-main">' +
        '<p class="rv-subtitle">' + esc(hero.empty_copy || "Nothing planned today.") +
        ' <a href="' + esc(hero.plan_link || "/v2/training/plan") + '">Open plan</a></p></div>';
    } else if (session) {
      var tiles = session.tiles || {};
      var tileHtml = "";
      if (session.tiles_list && session.tiles_list.length) {
        tileHtml = session.tiles_list.map(function (t) {
          return tile(t.label, t.value);
        }).join("");
      } else {
        var tss = tiles.target_tss != null ? Math.round(tiles.target_tss) + " TSS" : "—";
        var dur = tiles.duration_min != null ? tiles.duration_min + " min" : "—";
        tileHtml = tile("Target", tss) + tile("Duration", dur) + tile("Effort", tiles.effort || "—");
      }
      var done = session.status === "done";
      var syncNote = session.run_auto_complete_note
        ? esc(session.run_auto_complete_note) + syncAgeLabel(data.sync_summary)
        : (done ? "Done" : "");
      main =
        '<div class="rv-home-hero-main">' +
        '<div class="rv-row" style="align-items:flex-start;gap:14px">' +
        '<span class="rv-home-bar" aria-hidden="true"></span>' +
        '<div><h2 class="rv-title rv-home-session-title' + (done ? " is-done" : "") + '">' +
        esc(session.name) + "</h2>" +
        '<p class="rv-subtitle">' + esc(session.source_subtitle || "") +
        (session.notes ? " · " + esc(session.notes) : "") + "</p></div></div>" +
        supportBlocksHtml(session.support_blocks) +
        '<div class="rv-home-tiles">' + tileHtml + "</div>" +
        '<div class="rv-row" style="border-top:1px solid var(--rv-hairline);padding-top:12px">' +
        '<span class="rv-subtitle">' + syncNote + "</span>" +
        (session.mark_done_allowed
          ? '<button type="button" class="rv-btn rv-btn--accent" data-mark-done="' + esc(session.id) + '">Mark done</button>'
          : "") +
        "</div></div>";
    } else {
      main =
        '<div class="rv-home-hero-main">' +
        '<p class="rv-subtitle">Nothing planned today. <a href="/v2/training/plan">Open plan</a></p></div>';
    }

    var aside = '<div class="rv-home-hero-aside">';
    if (racePlan) {
      var fuelMeta = racePlan.fuel_rehearsal_count != null
        ? "rehearsed " + racePlan.fuel_rehearsal_count + "×"
        : "";
      aside +=
        '<aside class="rv-home-race-plan" aria-labelledby="rv-race-plan-h">' +
        '<h2 id="rv-race-plan-h" class="rv-label">Race plan</h2>' +
        '<div class="rv-row rv-home-race-row"><span style="font-weight:600">' +
        esc(racePlan.fuel_timing || "Fuel") + '</span><span class="rv-mono rv-subtitle">' +
        esc(fuelMeta) + "</span></div>" +
        '<div class="rv-row rv-home-race-row"><span style="font-weight:600">Target pace</span><span class="rv-mono rv-subtitle">' +
        esc(racePlan.target_pace_label || fmtPace(racePlan.target_pace_seconds_per_km)) + "</span></div>" +
        '<div class="rv-row rv-home-race-row"><span style="font-weight:600">First 10 km, no faster than</span><span class="rv-mono rv-subtitle">' +
        esc(racePlan.first_10k_cap_label || fmtPace(racePlan.first_10k_cap_seconds_per_km)) + "</span></div>" +
        '<p class="rv-warn-box">' + esc(racePlan.reminder_copy || "") + "</p></aside>";
    } else {
      aside += dailyBasicsHtml(data.daily_basics);
    }
    aside += "</div>";

    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Today</span><a href="' +
      esc(hero.plan_link || "/v2/training/plan") + '">Open in Training</a></div>' +
      '<div class="rv-home-hero-grid">' + main + aside + "</div>";
    bindDailyBasics(host, reload || load);
  }

  function rateChipLabel(chip) {
    if (chip === "in_range") return "In range";
    if (chip === "too_fast") return "Too fast";
    if (chip === "slow") return "Slow";
    return "—";
  }

  var GET_HOME_WEIGHT_CARD = "/api/home/weight-card";
  var GET_BODY_LOG_WEEKLY = "/api/body-log/weekly-rollup";

  function fetchWeightCardFallback() {
    return fetch(GET_HOME_WEIGHT_CARD, { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; });
  }

  function renderWeightCard(host, card) {
    if (!host || !card) return;
    if (card.seven_day_avg_kg == null && !(card.sparkline_6w || []).some(function (p) { return p.value != null; })) {
      host.hidden = true;
      host.innerHTML = "";
      return;
    }
    host.hidden = false;
    var avg = card.seven_day_avg_kg;
    var rate = card.weekly_rate_kg;
    var chip = card.rate_chip || "unknown";
    var chipCls = chip === "in_range" ? "is-range" : chip === "too_fast" ? "is-fast" : "is-slow";
    var spark = (card.sparkline_6w || []).filter(function (p) { return p.value != null; });
    var maxV = spark.reduce(function (m, p) { return Math.max(m, p.value); }, 0) || 1;
    var bars = spark.map(function (p) {
      var h = Math.round((p.value / maxV) * 100);
      return '<span style="height:' + h + '%" title="' + esc(p.date) + '"></span>';
    }).join("");
    host.innerHTML =
      '<div class="rv-home-weight-head">' +
      '<h2 class="rv-label" id="rv-weight-h">Weight · 7-day average</h2>' +
      '<span class="rv-weight-chip ' + chipCls + '">' + esc(rateChipLabel(chip)) +
      (rate != null ? " · " + esc(rate) + " kg/wk" : "") + "</span>" +
      '<span class="rv-subtitle">' + esc(card.phase_label) + "</span></div>" +
      '<p class="rv-title rv-home-weight-avg">' +
      (avg != null ? esc(avg) + " kg" : "—") +
      '<span class="rv-subtitle">7-day avg</span></p>' +
      (card.eat_more_flag ? '<p class="rv-weight-eat-more">Eat more: ease the deficit.</p>' : "") +
      '<div class="rv-weight-spark" aria-hidden="true">' + bars + "</div>";
  }

  function kindDot(kind) {
    if (kind === "rest") return "#e2e8f0";
    if (kind === "race") return "#e4ff52";
    if (kind === "run" || (kind && kind.indexOf("run") === 0)) return "#fca5a5";
    if (kind === "strength" || kind === "plyo") return "#bbf7d0";
    return "#ddd6fe";
  }

  function ladderBarHeight(actual, scaleMax) {
    if (actual == null || !scaleMax) return 4;
    return Math.max(4, Math.round((actual / scaleMax) * 100));
  }

  function renderLadder(host, ladder) {
    if (!host) return;
    if (!ladder || !ladder.available) {
      host.hidden = true;
      host.innerHTML = "";
      return;
    }
    host.hidden = false;
    var scale = ladder.scale_max_seconds || ladder.need_seconds || 1;
    var chip =
      (ladder.qualifying_count != null ? ladder.qualifying_count : 0) +
      " / " +
      (ladder.qualifying_count_target || 2) +
      " at " +
      esc(ladder.need_label || "3:30");
    var red = ladder.red_state ? " rv-ladder--red" : "";
    var weeks = ladder.weeks || [];
    var n = Math.max(weeks.length, 1);
    var W = 360;
    var H = 120;
    var pad = 10;
    var gap = 5;
    var barW = Math.max(6, (W - pad * 2 - gap * (n - 1)) / n);
    var svgBars = weeks.map(function (w, i) {
      var pct = ladderBarHeight(w.actual_seconds, scale) / 100;
      var h = Math.max(4, Math.round((H - 20) * pct));
      var x = pad + i * (barW + gap);
      var y = H - 10 - h;
      var future = w.state === "future";
      var fill = future ? "none" : esc(w.bar_color || "#1f3b8a");
      var stroke = w.state === "current" ? "#0b1530" : (future ? "#94a3c4" : "none");
      var dash = future ? ' stroke-dasharray="3 3"' : "";
      var title = esc((w.actual_label || "—") + " / " + (w.target_label || "—"));
      return '<rect x="' + x.toFixed(1) + '" y="' + y + '" width="' + barW.toFixed(1) +
        '" height="' + h + '" rx="3" fill="' + fill + '" stroke="' + stroke +
        '" stroke-width="2"' + dash + '><title>' + title + "</title></rect>";
    }).join("");
    host.innerHTML =
      '<div class="rv-row rv-ladder-head' + red + '">' +
      '<h2 id="rv-ladder-h" class="rv-label">Long-run ladder</h2>' +
      '<span class="rv-chip">' + chip + "</span></div>" +
      '<p class="rv-subtitle">' + esc(ladder.a_race_name || "") +
      (ladder.a_race_date ? " · " + esc(ladder.a_race_date) : "") + "</p>" +
      '<svg class="rv-ladder-svg" viewBox="0 0 ' + W + " " + H +
      '" role="img" aria-label="Weekly longest run bars">' + svgBars + "</svg>" +
      '<div class="rv-ladder-refs rv-mono rv-subtitle">' +
      '<span>Need ' + esc(ladder.need_label || "3:30") + "</span>" +
      (ladder.prior_a_peak_label
        ? '<span>Prior A peak ' + esc(ladder.prior_a_peak_label) + "</span>"
        : "") +
      "</div>";
  }

  function renderWeek(host, week) {
    if (!host) return;
    if (!week) {
      host.innerHTML = '<p class="rv-subtitle rv-home-empty">Could not load this week.</p>';
      return;
    }
    var bar = week.load_bar;
    var barHtml = "";
    if (bar) {
      barHtml =
        '<div class="rv-row rv-week-load-row"><span class="rv-subtitle">' + esc(week.subtitle || "") + '</span>' +
        '<span class="rv-mono rv-week-tss">' + esc(bar.tss_label || "") + "</span></div>" +
        '<div class="rv-week-bar" role="presentation">' +
        '<span style="width:' + Math.min(bar.logged_pct, 100) + '%"></span>' +
        '<span style="width:' + Math.min(bar.planned_pct, 100) + '%"></span>' +
        '<span style="width:' + Math.min(bar.remaining_pct || 0, 100) + '%"></span></div>';
    }
    var rows = (week.days || []).map(function (day) {
      var primary = (day.items && day.items[0]) || { name: "Rest", kind: "rest" };
      var st = primary.status || "planned";
      var done = st === "done";
      var chips = "";
      if (day.is_today) chips += '<span class="rv-chip rv-chip--today">TODAY</span>';
      if (done) chips += '<span class="rv-chip rv-chip--done">DONE</span>';
      if (primary.race_priority === "A") chips += '<span class="rv-chip rv-chip--race">A RACE</span>';
      var extra = (day.items && day.items.length > 1) ? '<span class="rv-subtitle">+' + (day.items.length - 1) + "</span>" : "";
      var note = day.note || primary.notes;
      var noteHtml = note ? '<span class="rv-subtitle rv-week-day-note">' + esc(note) + "</span>" : "";
      var tss = primary.estimated_tss != null ? Math.round(primary.estimated_tss) + " TSS" : "—";
      var cls = "rv-week-day";
      if (day.is_today) cls += " is-today";
      if (day.is_race_day) cls += " is-race-day";
      return '<div class="' + cls + '">' +
        '<div class="rv-week-day-label"><span class="rv-weekday' + (day.is_today ? " rv-weekday--today" : "") + '">' + esc(day.weekday) + '</span>' +
        '<span class="rv-mono rv-day-num">' + esc(day.day_of_month) + "</span></div>" +
        '<div class="rv-week-day-body">' +
        '<span class="rv-kind-dot" style="background:' + kindDot(primary.kind) + '"></span>' +
        '<span class="rv-week-day-title' + (done ? " is-done" : "") + (day.is_today ? " is-today-title" : "") + '">' + esc(primary.name) + "</span>" +
        noteHtml + extra + chips + "</div>" +
        '<span class="rv-mono rv-subtitle rv-week-day-tss">' + esc(tss) + "</span></div>";
    }).join("");
    var notesHtml = "";
    host.innerHTML =
      '<div class="rv-row"><h2 id="rv-week-h" class="rv-label">This week</h2>' +
      '<a href="' + esc(week.plan_href || "/v2/training/plan") + '">Edit the week</a></div>' +
      barHtml + '<div class="rv-week-days">' + rows + "</div>" + notesHtml;
  }

  function renderNextRace(host, card) {
    if (!host) return;
    if (!card || !card.available) {
      host.hidden = false;
      host.innerHTML =
        '<div class="rv-row"><span class="rv-label">Next race</span>' +
        '<a href="/v2/performance">All races</a></div>' +
        '<p class="rv-subtitle rv-home-empty">No A race on the calendar yet.</p>';
      return;
    }
    host.hidden = false;
    var r = card.race || {};
    var raceLine = esc(r.name) + " · " + esc(r.race_date_label || r.race_date || "");
    var sub = r.subtitle || (r.priority === "A" ? "A race" : "Upcoming race");
    host.innerHTML =
      '<div class="rv-row"><span class="rv-label">Next race</span><a href="' + esc(card.href) + '">All races</a></div>' +
      '<div class="rv-row rv-next-race-hero">' +
      '<div><p class="rv-next-race-title">' + raceLine + '</p>' +
      '<p class="rv-subtitle">' + esc(sub) + "</p></div>" +
      '<span class="rv-mono rv-countdown">' + esc(card.days_to_race) +
      '<span class="rv-countdown-suffix"> d</span></span></div>' +
      '<div class="rv-home-tiles rv-next-race-tiles">' +
      tile("Goal", card.goal_time_label || "—") +
      '<div class="rv-tile rv-tile--estimate"><span class="rv-subtitle" style="font-size:12px;font-weight:700">Estimate</span>' +
      '<span class="rv-mono" style="font-size:15px;font-weight:600;color:#15803d">' + esc(card.estimate_time_label || "—") + "</span></div>" +
      tile("Range", card.range_label || "—") +
      "</div>";
  }

  function renderStatus(host, focus) {
    if (!host) return;
    if (!focus) {
      host.innerHTML =
        '<div class="rv-row"><h2 id="rv-status-h" class="rv-label">Status · same as Performance</h2>' +
        '<a href="/v2/performance">Performance</a></div>' +
        '<p class="rv-subtitle rv-home-empty">Status will show once Performance has a snapshot.</p>';
      return;
    }
    var axisLabel = focus && focus.axis ? esc(focus.axis.replace(/_/g, " ")) : "—";
    var advice = focus && focus.advice ? esc(focus.advice) : "See Performance for your full status.";
    host.innerHTML =
      '<div class="rv-row"><h2 id="rv-status-h" class="rv-label">Status · same as Performance</h2>' +
      '<a href="' + esc((focus && focus.href) || "/v2/performance") + '">Performance</a></div>' +
      '<div class="rv-focus-banner">' +
      '<p class="rv-label rv-focus-eyebrow">Most room to grow</p>' +
      '<p class="rv-focus-axis-line">' + axisLabel + "</p>" +
      '<p class="rv-subtitle rv-focus-advice">' + advice + "</p></div>" +
      '<div data-perf-radar data-size="small" class="rv-home-radar" aria-busy="true"></div>';
    var radar = host.querySelector("[data-perf-radar]");
    if (radar && window.PerfRadar) {
      window.PerfRadar.mount(radar, { size: "small", compactLegend: true });
    }
  }

  function renderRecent(host, sessions) {
    if (!host) return;
    var rows = (sessions || []).map(function (s) {
      var meta = [];
      if (s.distance_km != null) meta.push(s.distance_km.toFixed(1) + " km");
      if (s.duration_min != null) meta.push(Math.round(s.duration_min) + " min");
      if (s.tss != null) meta.push(Math.round(s.tss) + " TSS");
      var sub = esc(s.relative_date) + (meta.length ? " · " + esc(meta.join(" · ")) : "");
      var who = s.who
        ? '<span class="rv-chip ' + recentWhoChip(s.who) + '">' + esc(s.who) + "</span>"
        : "";
      return '<a class="rv-recent-row" href="' + esc(s.log_href) + '">' +
        '<div><span class="rv-recent-title">' + esc(s.name) + '</span>' +
        '<span class="rv-mono rv-recent-meta">' + sub + "</span></div>" + who + "</a>";
    }).join("");
    host.innerHTML =
      '<div class="rv-row"><h2 id="rv-recent-h" class="rv-label">Recent sessions</h2>' +
      '<a href="/v2/training/log">Training log</a></div>' +
      (rows || '<p class="rv-subtitle rv-home-empty">No recent sessions.</p>');
  }

  function copyConsult(btn, endpoint) {
    if (window.NavCopy && typeof window.NavCopy.copyForClaude === "function") {
      window.NavCopy.copyForClaude(btn, endpoint, "consult copied");
      return;
    }
    if (window.CopyForClaude && typeof window.CopyForClaude.copy === "function") {
      window.CopyForClaude.copy(btn, {
        endpoint: endpoint,
        toast: function (msg) { if (btn) btn.textContent = msg.indexOf("Could not") === 0 ? "Copy failed" : "Copied"; },
        okMsg: "Copied",
      });
      return;
    }
    btn.disabled = true;
    fetch(endpoint, { credentials: "same-origin" })
      .then(function (r) { return r.text(); })
      .then(function (text) {
        return navigator.clipboard.writeText(text);
      })
      .then(function () { btn.textContent = "Copied"; })
      .catch(function () { btn.textContent = "Copy failed"; })
      .finally(function () { btn.disabled = false; });
  }

  function renderCoach(host, coach) {
    if (!host || !coach) return;
    var checkin = coach.checkin || {};
    var review = coach.review_due;
    host.innerHTML =
      '<span class="rv-label">Coach</span>' +
      '<div class="rv-row" style="margin-top:8px">' +
      '<span class="rv-subtitle">Check-in: ' + esc(checkin.state === "done" ? "done this week" : "due") + "</span>" +
      '<button type="button" class="rv-btn rv-btn--secondary" id="rv-home-copy-consult">Copy for Claude</button></div>' +
      (review
        ? '<p class="rv-subtitle" style="margin-top:8px"><a href="/v2/performance#coach">Review due on Performance</a></p>'
        : "");
    var copyBtn = host.querySelector("#rv-home-copy-consult");
    if (copyBtn) {
      copyBtn.addEventListener("click", function () {
        copyConsult(copyBtn, coach.consult_endpoint || "/api/coach/consult");
      });
    }
  }

  function markDone(id) {
    return csrfToken().then(function (token) {
      var headers = {};
      if (token) headers["X-CSRF-Token"] = token;
      return fetch("/api/planned-sessions/" + encodeURIComponent(id) + "/mark-done", {
        method: "POST",
        credentials: "same-origin",
        headers: headers,
      });
    });
  }

  function renderRoad(host, data) {
    if (!host) return;
    if (!data || !data.columns || !data.columns.length) {
      host.hidden = true;
      host.innerHTML = "";
      return;
    }
    host.hidden = false;
    var name = data.race_name || "race";
    var maxT = 1;
    data.columns.forEach(function (c) {
      maxT = Math.max(maxT, c.target_tss || 0, c.actual_tss || 0, (c.planned_tss || 0) + (c.actual_tss || 0));
    });
    var bars = data.columns.map(function (c) {
      var h = Math.max(4, Math.round((((c.actual_tss || c.planned_tss || 0) / maxT) * 100)));
      var cls = "rv-home-road-col" + (c.state === "current" ? " is-current" : "") + (c.over_target ? " is-over" : "");
      return '<span class="' + cls + '" style="height:' + h + '%" title="' +
        esc(c.week_start) + " · " + esc(c.phase || "") + '"></span>';
    }).join("");
    host.innerHTML =
      '<div class="rv-row"><h2 id="rv-road-h" class="rv-label">Road to ' + esc(name) + "</h2>" +
      '<a href="/v2/training/plan">Open plan</a></div>' +
      '<div class="rv-home-road-bars" role="img" aria-label="Load to ' + esc(name) + '">' + bars + "</div>" +
      (data.race_date ? '<p class="rv-subtitle">' + esc(data.race_date) + "</p>" : "");
  }

  function load() {
    var alertsHost = document.getElementById("rv-home-alerts");
    var heroHost = document.getElementById("rv-home-today");
    var dateEl = document.getElementById("rv-home-date");
    fetch("/api/home/revamp", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
      .then(function (data) {
        var greet = document.getElementById("rv-home-greet");
        if (greet) greet.textContent = greetingText(data.greeting_name);
        if (dateEl) {
          var dateLine = weekdayLong(data.as_of);
          if (data.phase_note) dateLine += " · " + data.phase_note;
          dateEl.textContent = dateLine;
        }
        renderHeaderPill(headerPillText(data));
        renderAlerts(alertsHost, data.alerts);
        renderHero(heroHost, data, load);
        var weightHost = document.getElementById("rv-home-weight");
        if (data.weight_card) {
          renderWeightCard(weightHost, data.weight_card);
        } else {
          fetchWeightCardFallback().then(function (card) { renderWeightCard(weightHost, card); });
        }
        void GET_BODY_LOG_WEEKLY;
        renderWeek(document.getElementById("rv-home-week"), data.this_week);
        renderLadder(document.getElementById("rv-home-ladder"), data.long_run_ladder);
        renderRecent(document.getElementById("rv-home-recent"), data.recent_sessions);
        renderNextRace(document.getElementById("rv-home-next-race"), data.next_race);
        renderStatus(document.getElementById("rv-home-status"), data.focus);
        fetch("/api/plan/revamp-road-chart", { credentials: "same-origin" })
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (road) { renderRoad(document.getElementById("rv-home-road"), road); })
          .catch(function () { renderRoad(document.getElementById("rv-home-road"), null); });
      })
      .catch(function () {
        if (heroHost) heroHost.innerHTML = '<p class="rv-subtitle">Couldn\'t load Home. Try again.</p>';
        ["rv-home-week", "rv-home-recent", "rv-home-next-race", "rv-home-status"].forEach(function (id) {
          var el = document.getElementById(id);
          if (el) el.innerHTML = '<p class="rv-subtitle rv-home-empty">Could not load this card.</p>';
        });
      });
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest("[data-mark-done]");
    if (!btn) return;
    var psId = btn.getAttribute("data-mark-done");
    btn.disabled = true;
    markDone(psId).then(function () { return load(); }).catch(function () { btn.disabled = false; });
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", load);
  } else {
    load();
  }
})();