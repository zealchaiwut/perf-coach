# perf-coach Season tab V4 (race-detail layout)

**Date:** 2026-11-30
**Sprint label:** sprint-158
**Default labels:** revamp-v3, season-v4, manual (plus one area label per issue: backend or frontend; S-6 gets both)
**Status:** posted

## Context

The Season tab is being rebuilt to one chosen layout (V4, race detail). It has two rows:

- **Top: one card, Season & load plan.** It holds the season timeline and the weekly load plan chart, which has race TSS stacked on each bar. The calibration controls are hidden behind a gear button in the card's top right.
- **Bottom, left: the race list.**
- **Bottom, right: the detail of the selected race.** This shows goal, estimate, gap, effort and race TSS, the estimate-over-time chart, and how the estimate is built. Below it, a goal check card appears when an A or B race goal looks out of reach.

The page keeps every piece of information the old page had. The old weeks table, the separate Projections card, the duplicate race list with `c_race`, and the helper text under the tabs are removed.

Mocks: `docs/revamp/mocks/v3/Season.dc.html` (calibration closed) and `docs/revamp/mocks/v3/Season-calibrate.dc.html` (gear popover open). The mock owns layout, spacing, type sizes and copy. The issue owns rules and data.

Implementation note: issues are implemented manually in Cursor; each issue body is the Cursor prompt. The `manual` label marks them as hand-built. Commander has no label that blocks dispatch; dispatch only runs on tickets passed to it explicitly.

Overlap: no open issue starts with [R-, [R2- or [V3-. R-3, R2-4 (#2025) and R2-3 (#2024) are already closed, so nothing is superseded and S-1 is created. R2-5 (#2026) and R2-6 (#2027) are closed too; they are still linked in Related lines.

Names checked against develop (62579ddd, 30 Nov). A Repo note line is added where a named file, function, route or setting differs or is missing. The old Season page is frontend/js/v3-season.js mounted in frontend/pages/v2-performance.html; it embeds the old projections component from frontend/js/v2-performance.js into #v3-proj-slot.

## Prompts

```
Title: [S-1] Season overview API: one request for the whole tab
Labels: backend

Mock: docs/revamp/mocks/v3/Season.dc.html (page with calibration closed) and docs/revamp/mocks/v3/Season-calibrate.dc.html (same page with the gear popover open). The mock owns layout, spacing, type sizes and copy. This issue owns rules and data.
Depends on: none
Area: backend

Number formats the payload must make possible: dates as 30 Nov; times as h:mm:ss; TSS and CTL as integers; distances with one decimal (21.1 km); no raw keys in the UI (c_race, mini_taper, long_run), so phases, roles and notes come back in words.

Loading: the page shows a skeleton within 100 ms and content under 2 s on the local DB. This endpoint is the one request for the page, never a chain.

Why
The tab today makes several chained requests and different screens compute the weekly target differently (296, 303, 318 and 288 for the same week). The Season tab must read everything from one endpoint, and every target must come from load_plan_weeks.

Scope
- GET /api/v2/season/overview returns, for the current season and the one before it:
  - seasons: name ({A race} season), start, end (the A race date), recovery range, days to the A race;
  - races, with: id, name, priority, date, distance_km, role (in words), planned RPE, goal_time, estimate and range (A and B only), tss, tss_source (real or estimated), done, result_time, and notes (for example 5-day mini-taper, recalibrates);
  - weeks: week_start, phase (in words), training_tss, race_tss, race_id, ctl_projected, key_sessions (short text built from the drafted week; generic text only if no draft exists), blocked_reason;
  - summary: peak CTL and its week, race-day TSB, biggest week, longest run and its date, applied_to_training_at;
  - settings: peak CTL, max ramp, easier week every N, A taper weeks and steps, B mini-taper days and cut, blocked ranges;
  - projections: for each A and B race, the daily estimate series (date, value), results as marathon equivalents (date, label, real time, equivalent), goal, and the how-it's-built factors (endurance, speed, race-day fitness, model correction, last recalibration date).
- One weekly_target(session, user_id, week_start) function (backend/services/v3_load_plan.py) reading load_plan_weeks. Every other endpoint that returns a target calls it.
- Load plan maths:
  - Marathon A taper: 3 weeks at 77 / 61 / 39% of the peak week. Half A taper: 2 weeks.
  - B mini-taper: 5 days at −30%.
  - A C race replaces that week's long run.
  - Blocked ranges (travel 27 Dec – 1 Jan) make that week recovery-level with no quality.
  - Race week training load is the last taper step. Race TSS is shown separately, never added silently.
- Race TSS = hours × IF² × 100. IF from planned RPE: 5 = 0.72, 6 = 0.76, 7 = 0.80, 8 = 0.80 for a marathon (0.84 otherwise), 9 = 0.90, 10 = 0.95. Hours = goal time at RPE 7 or lower, else the estimate. After the race, the real TSS replaces the estimate and tss_source becomes real.

Acceptance
- One request returns the whole tab in under 500 ms on the local DB.
- Tests cover: taper steps, blocked week, B mini-taper, C race replacing the long run, race TSS from RPE, and the same target for one week from every endpoint.

Repo note: GET /api/v2/season/overview does not exist yet (new, as intended), and no route uses an /api/v2/ prefix today. The current Season routes are GET /api/season, GET /api/load-plan, POST /api/load-plan/preview, POST /api/load-plan/apply and GET/PUT /api/plan-settings in backend/routers/v3_season.py. weekly_target already exists with the signature (session, user_id, week_start). Settings keys in V3_PLAN_DEFAULTS are peak_ctl, max_ramp_ctl, easier_every, a_taper_factors, b_mini_taper_days, b_mini_taper_pct and blocked_ranges. Race TSS and this IF table already live in estimate_race_tss and if_from_planned_rpe (backend/services/race_tss_estimate.py). The races table has no tss_source or result_time column; derive them. The plan payload exposes applied_on, not applied_to_training_at.
---
Title: [S-2] Season tab shell and the Season & load plan card
Labels: frontend

> Build this from the mock's structure, not on top of the current Season page. Delete the old markup, CSS and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Mock: docs/revamp/mocks/v3/Season.dc.html (top card). The same page with the gear popover open is docs/revamp/mocks/v3/Season-calibrate.dc.html. The mock owns layout, spacing, type sizes and copy. This issue owns rules and data.
Depends on: {S-1}
Area: frontend

Number formats: dates as 30 Nov; times as h:mm:ss; TSS and CTL as integers; distances with one decimal (21.1 km); no raw keys in the UI (c_race, mini_taper, long_run).

Loading: skeleton within 100 ms; content under 2 s on the local DB. One request for the page (GET /api/v2/season/overview, {S-1}), never a chain. No card may stay on Loading…: show an error with Retry after 8 s.

Phone width (390 px): cards stack in this order: Season & load plan, Races, race detail, goal check. The chart scrolls sideways inside its card. The race list becomes full width.

Scope
Page shell
- Header: Performance, subtitle with date, season name and phase (for example Sunday 29 November · Osaka Marathon season · recovery done, Build 1 starts tomorrow).
- Season / Status tab switch on its own. No helper text next to it.
Card header
- Title Season & load plan · 30 Nov → 28 Feb. Subtitle: Each season ends on its A race. Hover a week to see its sessions. Click to open it in Training.
- Right side: Applied to Training · {date} chip, then the gear button (S-3).
Season timeline
- One date scale (month labels Aug to Mar) shared by the bars, race dots and the Today line.
- Each season bar ends exactly at its A race. Show a dotted end mark and the date under it (15 Nov, 28 Feb). Draw the recovery gap between seasons as a plain block labelled recover.
- The current season bar is navy with lime text and shows days to the A race (90 days) at its right end.
- Race dots above the bars, coloured by priority (A navy, B amber, C teal). Dots of the past season are faded. Dots closer than 12 px merge into one with a count.
- Red dashed Today line with label.
Load plan chart
- One bar per week. Training TSS is coloured by phase (Build, Peak, Mini-taper, Recovery, Taper). Race TSS is stacked on top in lime, with its value inside.
- The total on top of each bar. A priority dot above each race week.
- Phase band under the week labels (BUILD 1, MINI-TAPER, RECOVERY, BUILD 2, PEAK, TAPER, RACE). The travel week shows travel inside the bar.
- CTL line in amber. Label CTL 58 at the peak week, and TSB +18 at the right end, outside the bars.
- Legend above the chart.
Hover and click
- Hovering a week dims the other weeks, outlines the hovered bar and shows a dark tooltip: Week of 7 Dec · Build 1, then {training} training + {race} race = {total} TSS, one line per planned session, and the race line in lime.
- If the week has a race, highlight that race in the race list (S-4).
- On touch, the first tap shows the tooltip and a second tap opens the week.
- Click opens Training › Week for that week.
Footer row
- Race-day freshness TSB +18 · Biggest week 440 · Longest run 34 km · 7 Feb.
- Weeks as a table link: expands the weeks table under the chart (week, phase, target, key sessions, race). Collapsed by default.
- Apply to Training button (lime).

Acceptance
- The Osaka season bar ends at the 28 Feb dot.
- Hovering 7 Dec shows Adda Half in the tooltip and highlights Adda in the race list.
- No weeks table is visible until Weeks as a table is clicked.

Repo note: the current page is frontend/js/v3-season.js (renderTimeline, renderPlanChart, renderCalibrate, renderOutcome, renderWeeksTable) inside frontend/pages/v2-performance.html, whose tab helper text is the rv-subtitle Season plans across weeks. Status is where you stand today. Apply to Training is POST /api/load-plan/apply. Training › Week is /v2/training/plan, which reads no week parameter today; add one (for example ?week=2026-12-07) so the click opens that week. The V4 Season.dc.html is only an uncommitted local change and Season-calibrate.dc.html is untracked; develop still has the older Season mock.
---
Title: [S-3] Calibrate popover behind the gear
Labels: frontend

> Build this from the mock's structure, not on top of the current Season page. Delete the old markup, CSS and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Mock: docs/revamp/mocks/v3/Season-calibrate.dc.html (the Season page with the gear popover open). The closed state is docs/revamp/mocks/v3/Season.dc.html. The mock owns layout, spacing, type sizes and copy. This issue owns rules and data.
Depends on: {S-2}
Area: frontend
Related: plan settings drawer (R2-6 #2027, closed)

Number formats: dates as 30 Nov; times as h:mm:ss; TSS and CTL as integers; distances with one decimal (21.1 km); no raw keys in the UI (c_race, mini_taper, long_run).

Loading: skeleton within 100 ms; content under 2 s on the local DB. One request for the page (GET /api/v2/season/overview, {S-1}), never a chain. No card may stay on Loading…: show an error with Retry after 8 s.

Phone width (390 px): cards stack in this order: Season & load plan, Races, race detail, goal check. The chart scrolls sideways inside its card. The race list becomes full width.

Scope
- The gear button sits at the top right of the Season & load plan card, 38 px square, with aria-label Load plan settings and aria-expanded. Open state: navy background, white icon.
- Clicking it opens a popover anchored under the gear, 460 px wide, over the chart.
  - Header: Calibrate the load plan, and a close button.
  - Note: The chart redraws as you change these. Nothing reaches Training until you apply.
  - Six controls in two columns: peak fitness (CTL), max ramp per week, easier week every, A-race taper, B-race mini-taper, blocked weeks.
  - Footer: All plan settings › (opens the plan settings drawer), Reset, and Apply to Training.
- Each stepper change calls the load plan preview (debounce 300 ms) and redraws the chart and footer numbers. Changes stay local until Apply.
- Close on Escape, the close button or a click outside. If there are unapplied changes, keep them, and show a small dot on the gear until applied or reset.
- At 390 px the popover becomes a bottom sheet.
- Delete the always-visible calibration grid from the old page.

Acceptance
- On load, no calibration controls are visible. The gear opens them; Escape closes them.
- Raising peak CTL redraws the bars before applying. Reset restores the saved values.

Repo note: the load plan preview is POST /api/load-plan/preview and apply is POST /api/load-plan/apply (backend/routers/v3_season.py); saved values come from GET /api/plan-settings. The plan settings drawer is opened by openSettings in frontend/js/v3-season.js. The always-visible grid is renderCalibrate in the same file. docs/revamp/mocks/v3/Season-calibrate.dc.html is not on develop yet (untracked in the local checkout); commit it before starting.
---
Title: [S-4] Race list with C-race target toggle and even TSS chips
Labels: frontend

> Build this from the mock's structure, not on top of the current Season page. Delete the old markup, CSS and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Mock: docs/revamp/mocks/v3/Season.dc.html (Races card, bottom left). The same page with the gear popover open is docs/revamp/mocks/v3/Season-calibrate.dc.html. The mock owns layout, spacing, type sizes and copy. This issue owns rules and data.
Depends on: {S-1}
Area: frontend
Related: race modal (R2-5 #2026, closed)

Number formats: dates as 30 Nov; times as h:mm:ss; TSS and CTL as integers; distances with one decimal (21.1 km); no raw keys in the UI (c_race, mini_taper, long_run).

Loading: skeleton within 100 ms; content under 2 s on the local DB. One request for the page (GET /api/v2/season/overview, {S-1}), never a chain. No card may stay on Loading…: show an error with Retry after 8 s.

Phone width (390 px): cards stack in this order: Season & load plan, Races, race detail, goal check. The chart scrolls sideways inside its card. The race list becomes full width.

Scope
- Card header: Races, subtitle Pick a race to see its plan and estimate, C-race targets switch, + Add (opens the race modal).
- Table columns: priority badge, race (name, then date · distance), RPE chip, target, est, TSS.
  - Done races: grey badge, a done chip in the RPE column, result time in red in the target column, est empty.
  - C races: no estimate ever.
  - A and B rows have tinted backgrounds: A blue, B amber.
- C-race targets switch:
  - Default off. Saved per user (user setting, not local storage).
  - Off: C rows show how the race is run (long run, MP finish) in the target column, muted.
  - On: C rows show the target time.
- TSS column:
  - Every value is the same chip, same size.
  - Grey chip = real TSS (done race). Lime chip = estimated.
  - A small key under the list: TSS [grey] real [lime] estimated.
  - No plain large numbers.
- Selection:
  - Clicking a row selects it; the selected row is navy with white text and a lime estimate.
  - Default selection is the next A race.
  - Selection is kept in the URL (?race=id).
- Hover link with S-2: a week hover highlights its race row with a navy outline.
- B race with a goal check (S-6): one line under the row, Est 7:39 slower than goal · Review goal ›, which scrolls to the goal check card.
- Under the list:
  - the check note when several C races fall close together (for example Four halves in seven weeks. Keep C races at RPE 5–7 so they stay long runs);
  - one muted line with the race TSS formula and the RPE to IF values.

Acceptance
- Toggling C-race targets survives a reload.
- Bangsaen42 shows a grey 296 chip the same size as the lime chips.
- No row shows c_race or any other raw key.

Repo note: the race modal is openRaceModal in frontend/js/v3-season.js. Per-user settings already have GET and PATCH /api/user-preferences (backend/main.py) and GET and PUT /api/preferences (backend/routers/preferences.py); store the switch in one of them, not a new table.
---
Title: [S-5] Race detail panel with the estimate chart
Labels: frontend

> Build this from the mock's structure, not on top of the current Season page. Delete the old markup, CSS and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Mock: docs/revamp/mocks/v3/Season.dc.html (Osaka Marathon card, bottom right). The same page with the gear popover open is docs/revamp/mocks/v3/Season-calibrate.dc.html. The mock owns layout, spacing, type sizes and copy. This issue owns rules and data.
Depends on: {S-1}, {S-4}
Area: frontend
Related: race modal (R2-5 #2026, closed)

Number formats: dates as 30 Nov; times as h:mm:ss; TSS and CTL as integers; distances with one decimal (21.1 km); no raw keys in the UI (c_race, mini_taper, long_run).

Loading: skeleton within 100 ms; content under 2 s on the local DB. One request for the page (GET /api/v2/season/overview, {S-1}), never a chain. No card may stay on Loading…: show an error with Retry after 8 s.

Phone width (390 px): cards stack in this order: Season & load plan, Races, race detail, goal check. The chart scrolls sideways inside its card. The race list becomes full width.

Scope
Header
- Priority badge, race name, and one line with date · distance · role · taper note · days to go.
- Buttons: Edit race (opens the race modal), Recalibrate.
Five tiles
- Goal (with pace per km).
- Estimate (with ± range).
- Gap (green when faster than goal, red when slower, with on track or behind).
- Planned effort (RPE and IF).
- Race TSS (with est. from {time}, or real after the race).
Estimate over time (A and B races only)
- Legend: Estimate, Race as marathon time, Range, Goal.
- The estimate is a plain line. No circle on each day. Dots only at Now and at race results.
- Forecast from Now to race day as a dashed line with a widening range band. Label the band's top, middle and bottom values at race day.
- Goal as a green dashed line.
- Race results as amber diamonds:
  - a result outside the y range sits on the bottom edge with an arrow;
  - its label shows the real time;
  - labels sit below the axis in up to two rows so they never overlap.
- Muted line: Results slower than 4:50 sit on the bottom edge with an arrow (use the real bound).
How it's built
- One line: Endurance 46 + Speed 54 · race-day fitness ×0.98 · correction ×1.10 · recalibrated 15 Nov.
- Show details › expands the full chain (base paces, blend, race-day fitness, model correction, result) and the recalibration facts (last recalibrated, data, band confidence, model correction history). Collapsed by default.
Other race types
- C race selected: no chart. Show RPE, run as, race TSS, the week it sits in, and a link to that week in Training.
- Done race selected: result, real TSS, the estimate on the day, and the difference.
- Delete the old Races and projections card and the duplicate upcoming list.

Acceptance
- Selecting Bangsaen21 shows its own chart. Selecting a C race shows no estimate.
- No circles on the estimate line. No overlapping result labels.

Repo note: Recalibrate is POST /api/races/{race_id}/calibrate (with /calibrate/accept) in backend/main.py. The old Races and projections card is the v2 projections component from frontend/js/v2-performance.js (its estimate chart draws a circle per point around lines 712 and 740), mounted by v3-season.js into #v3-proj-slot with #v2-race-add and #v2-proj-recalibrate hidden. The duplicate upcoming list is built in v3-season.js around line 163.
---
Title: [S-6] Goal check card for A and B races
Labels: frontend,backend

> Build this from the mock's structure, not on top of the current Season page. Delete the old markup, CSS and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Mock: docs/revamp/mocks/v3/Season.dc.html (Bangsaen21 · goal check card). The same page with the gear popover open is docs/revamp/mocks/v3/Season-calibrate.dc.html. The mock owns layout, spacing, type sizes and copy. This issue owns rules and data.
Depends on: {S-5}
Area: frontend + backend

Number formats: dates as 30 Nov; times as h:mm:ss; TSS and CTL as integers; distances with one decimal (21.1 km); no raw keys in the UI (c_race, mini_taper, long_run).

Loading: skeleton within 100 ms; content under 2 s on the local DB. One request for the page (GET /api/v2/season/overview, {S-1}), never a chain. No card may stay on Loading…: show an error with Retry after 8 s.

Phone width (390 px): cards stack in this order: Season & load plan, Races, race detail, goal check. The chart scrolls sideways inside its card. The race list becomes full width.

Rule
- Show the card for an upcoming A or B race when the estimate is slower than the goal by more than 2%.
- Suggested goal = estimate × 0.98, rounded to the nearest 5 minutes for a half or marathon, and the nearest minute for shorter races.
Content
- Title: {race} · goal check, with the gap chip (+7:39).
- One mono line: Goal · Estimate ±range · RPE · TSS · taper note.
- Plain-language reason built from data:
  - the PB at that distance;
  - the most recent result at that distance;
  - weeks to race.
  - For example: Goal looks out of reach. 1:50 is 10 min under your PB (2:00:12), and your 1 Nov half was about 2:07. Three weeks can't close 7:39. 1:55 is a real PB attempt if Adda on 13 Dec stays at RPE 6.
  - The last sentence names the C race before it only when there is one in the 3 weeks before.
- Buttons:
  - Keep {goal}: hides the card until the estimate moves by more than 1 minute.
  - Set goal {suggested}: updates the race goal, recalculates race TSS, and refreshes the page.
- Under the race row in the list: Est {gap} slower than goal · Review goal ›.

Acceptance
- Bangsaen21 (goal 1:50:00, estimate 1:57:39) shows the card with 1:55:00 suggested.
- Osaka (estimate faster than goal) shows no card.
- After Set goal, the race list, the detail tiles and the race TSS all show the new goal.

Repo note: the race goal is races.goal_time_seconds, updated through the existing race update route in backend/main.py (the one the race modal uses). Nothing stores a dismissed goal check yet; Keep {goal} needs a stored estimate-at-dismissal per race.
---
Title: [S-7] Season tab cleanup and visual QA
Labels: frontend

> Build this from the mock's structure, not on top of the current Season page. Delete the old markup, CSS and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Mock: docs/revamp/mocks/v3/Season.dc.html (page with calibration closed) and docs/revamp/mocks/v3/Season-calibrate.dc.html (same page with the gear popover open). The mock owns layout, spacing, type sizes and copy. This issue owns rules and data.
Depends on: {S-2}, {S-3}, {S-4}, {S-5}, {S-6}
Area: frontend

Number formats: dates as 30 Nov; times as h:mm:ss; TSS and CTL as integers; distances with one decimal (21.1 km); no raw keys in the UI (c_race, mini_taper, long_run).

Loading: skeleton within 100 ms; content under 2 s on the local DB. One request for the page (GET /api/v2/season/overview, {S-1}), never a chain. No card may stay on Loading…: show an error with Retry after 8 s.

Phone width (390 px): cards stack in this order: Season & load plan, Races, race detail, goal check. The chart scrolls sideways inside its card. The race list becomes full width.

Scope
- Remove from the Season tab and its JS and CSS:
  - the numbered section labels (1 · Races and so on);
  - the old weeks table, the 4 · Projections stub, and the second Races and projections card with its duplicate Recalibrate and + Add a race;
  - the extra race-column cards (check note duplicates, Race TSS table);
  - the old estimate chart that draws a circle per day.
- Grep the rendered page for c_race, mini_taper, long_run, None, NaN, undefined, ISO dates and Loading… and fix every hit.
- Check keyboard use: Tab reaches race rows, the gear, popover controls and chart weeks (each week bar is focusable and shows its tooltip on focus).
- Screenshots: attach the mock and the page at 1440 px and 390 px, with the gear closed and open, and with a week hovered.

Acceptance
- Nothing on the page that is not in the mock, and nothing in the mock missing from the page (or listed in the PR with a reason).

Repo note: the numbered labels (1 · Races, 2 · How the season is cut, 3 · Load plan, 4 · Projections) and renderWeeksTable are in frontend/js/v3-season.js; the circle-per-day estimate chart is in frontend/js/v2-performance.js. No separate Race TSS table card was found on develop; if it is gone already, say so in the PR.
```

## Posted

| ID | Title | Area | GitHub |
|---|---|---|---|
| S-1 | Season overview API: one request for the whole tab | backend | #2039 |
| S-2 | Season tab shell and the Season & load plan card | frontend | #2040 |
| S-3 | Calibrate popover behind the gear | frontend | #2041 |
| S-4 | Race list with C-race target toggle and even TSS chips | frontend | #2042 |
| S-5 | Race detail panel with the estimate chart | frontend | #2043 |
| S-6 | Goal check card for A and B races | frontend, backend | #2044 |
| S-7 | Season tab cleanup and visual QA | frontend | #2045 |
