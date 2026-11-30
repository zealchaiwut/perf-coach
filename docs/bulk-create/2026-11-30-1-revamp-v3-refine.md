# perf-coach v3 refine: match the mocks

**Date:** 2026-11-30
**Sprint label:** sprint-156
**Default labels:** revamp-v3, v3-refine, manual (plus one area label per issue: area-season, area-training, area-home, area-pwa, area-settings)
**Status:** posted

## Context

The V3 sprint shipped the backend pieces: race RPE and TSS, the season service, load_plan_weeks, session_axis_signal, and the logged sessions on the week board. But most screens still render the old layouts with the new data bolted on, so they are far from `docs/revamp/mocks/v3/`.

Findings from a review of develop on 30 Nov 2026 at 1440 px and 390 px are in each issue. The biggest functional gap: no week has planned sessions, so Week, Home, the calendar and the phone are all empty or say Rest. R-1 fixes that and unblocks the rest.

**Names checked against origin/develop (493b060d) and feature/1985-v3-race-first (PR #2005, open, not merged).** origin/develop does not yet have the V3 backend (LoadPlanWeek, GET /api/season, v3_load_plan.py, v3 overlays). Names below were verified on the feature branch, which is where this refine work lands. A Repo note line is added in the issue body where a named file, function, route or setting differs or is missing.

Implementation note: issues are implemented manually in Cursor; each issue body is the Cursor prompt. The `manual` label keeps dispatch off these tickets.

**Conventions (also inlined at the top of every issue body):**
- Build from the mock's structure, not on top of the old page.
- Dates like 30 Nov (no ISO in the UI); times as h:mm:ss; distances at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.
- Skeleton within 100 ms; main content under 2 s; fetch in parallel; no card may stay on Loading… (error with Retry after 8 s).
- Mocks: `docs/revamp/mocks/v3/*.dc.html`. The mock owns layout, spacing, type sizes and copy; the issue owns rules and data.
- No double-quote characters inside issue bodies.

## Prompts

```
Title: [R-1] Draft each week's sessions from the season phase

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-3 #1987, V3-11 #1995
Mock: docs/revamp/mocks/v3/TrainingWeek.dc.html (days) and Season.dc.html (weeks table).

Seen on develop
- Week of 30 Nov has target 303 but zero planned sessions. Home, Training › Week, the Log calendar and the phone all show Rest for every day.

Scope
- New service week_draft.py: draft_week(week_start) builds planned sessions for that week from:
  - load_plan_weeks (target, phase);
  - plan settings day roles (quality, long, strength, rest days);
  - the strength count;
  - races in the week.
- Session mix by phase:
  - build: 1 quality, 1 long, easy runs, 2 strength, 1 plyo;
  - mini-taper: 1 short sharpener, easy runs, 1 light strength;
  - recovery and blocked: easy only, no quality;
  - peak: 1 quality, 1 long at peak distance;
  - taper: volume cut by the taper %, intensity kept;
  - race week: shakeouts plus the race.
- C races replace the long run; B and A races sit on their date with RPE and estimated TSS.
- The sum of planned TSS is within 5% of the target. Use the existing TSS estimator per session, so the numbers have one source.
- Auto-draft the current and next week when they are empty (on load_plan apply and on Monday 00:05 Bangkok). Never overwrite sessions the user added or moved; Redraft is a button with a preview.
- Strength sessions get blocks (warm-up, superset, EMOM or hold) from templates, so the editor and the phone have structure.

Acceptance criteria
- Pytest: for 30 Nov (build, 303), the drafted week has 7 days with 2 rest or easy days, 1 quality, 1 long, 2 strength, and a total within 5% of 303.
- For 7 Dec, Adda Half replaces the long run. For 14 Dec, the mini-taper has no quality session.
- Redraft keeps user-edited sessions (pytest).
- After this, Home Today, Week and /m/week show sessions for this week.

Repo note: week_draft.py and draft_week do not exist yet (new, as intended). Weekly targets live in table load_plan_weeks (model LoadPlanWeek) written by apply_load_plan in backend/services/v3_load_plan.py. Day roles already live on GET/PUT /api/plan-settings as day_roles. Training › Week is /v2/training/plan (v2-training-plan.js, v2-plan-week-board.js). /m/week is frontend/js/m/week.js. Strength JSON is session_exercises.ensure_blocks (sections list). There is no Monday 00:05 Bangkok job today. These V3 tables and routes are on feature/1985-v3-race-first (PR #2005), not yet on origin/develop.

Depends on: none
---
Title: [R-2] Load plan maths: reach peak CTL, 3-week taper, mini-taper and blocked weeks

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-3 #1987
Mock: docs/revamp/mocks/v3/Season.dc.html (load plan and weeks table).

Seen on develop (Osaka season, CTL about 40 on 30 Nov)
- Peak CTL never reaches the 58 setting; it ends at 50.7 on race week.
- The taper is 1 week (15 Feb), then race week shows 525 TSS (239 training + 286 race). The mock has 3 taper weeks at 77 / 61 / 39% and race-week training about 170.
- The 14 Dec mini-taper cuts training to 75 (minus 65%). The setting is minus 30% for 5 days, so expect about 110-130 training + 160 race.
- 28 Dec is labelled easier, not blocked travel (27 Dec - 1 Jan easy only).
- Build weeks after the holidays are flat (184-199 training), so the ramp never happens before the peak.

Scope
- Solve the ramp backwards from race day:
  - pick the peak CTL target;
  - place the taper weeks (A taper setting) and the peak weeks before them;
  - ramp from today's CTL with at most the max ramp per week;
  - insert easier weeks every Nth week;
  - apply mini-tapers, recovery and blocked ranges as local cuts.
  - If the peak can't be reached within the ramp limit, return reachable_peak and a warning instead of silently stopping short.
- The mini-taper cuts only the days inside the window by the setting %, not the whole week.
- Blocked ranges come from plan settings and show phase Blocked · {label}.
- Race-week target = training + race. The chart stacks them; the table shows both columns.
- Return CTL as an integer and TSB on race day.

Acceptance criteria
- Pytest with the fixture season and CTL 41:
  - weeks 1 and 8 Feb are within 5% of 440;
  - peak CTL is 56-60;
  - three taper weeks at about 77 / 61 / 39% of peak;
  - race-week training 150-190;
  - race-day TSB +15 to +20.
- The 14 Dec training is 100-140.
- 28 Dec shows Blocked · Travel.
- When the peak isn't reachable, the payload has reachable_peak and a warning string.

Repo note: build_load_plan and apply_load_plan live in backend/services/v3_load_plan.py, not load_plan.py (legacy). Settings keys are peak_ctl, max_ramp_ctl, easier_every, easier_pct, a_taper_factors, b_mini_taper_days, b_mini_taper_pct, blocked_ranges. reachable_peak is not in the payload today. POST /api/load-plan/preview and POST /api/load-plan/apply already exist. These live on feature/1985-v3-race-first (PR #2005), not yet on origin/develop.

Depends on: none
---
Title: [R-3] Performance › Season: match the mock

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-5 #1989
Mock: docs/revamp/mocks/v3/Season.dc.html.

Seen on develop
- Race cards: the Target label runs into its value in italics (Target2:06). Est · TSS wraps over three lines (Est · / TSS1:57:39 159). The done Bangsaen42 card is missing.
- The four-halves warning is plain text; the Race TSS card has no RPE → intensity table.
- How the season is cut is two chips, with no timeline.
- The load plan chart is bare bars: no axis, no values, no race segment, no CTL line, no phase bands, no race markers, no today line.
- The table shows mini_taper, race_week and CTL like 39.63.
- Calibrate is a button rather than the controls under the chart. No Applied to Training chip. The Projections section is missing.

Scope
- Race cards exactly as in the mock, three lines:
  - badge, name, RPE chip at the right;
  - date · distance · role in mono 11.5 px;
  - Target label (10 px uppercase) above the big target time on the left; on the right, Est · TSS label above a value row (estimate coloured by gap, then the TSS in a lime box). For C races, TSS only. Done races: Result and real TSS with a done tag.
  - B and A cards keep the one-line plan note. Clicking a card opens the race modal (R-5).
- Warning card: amber, with a check chip; shown when 3+ races fall within 7 weeks.
- Race TSS card: formula line plus the RPE 5-9 → intensity table with RPE chips.
- Season timeline SVG as in the mock: month axis, named seasons, the recover block, race dots by priority, Today line.
- Load plan chart as in the mock:
  - y axis 0 / 200 / 400;
  - bars coloured by phase with the race part stacked in lime and its value;
  - total label above each bar;
  - CTL line with now and peak labels, and race-day TSB;
  - week labels; phase bands under the axis; race markers on top; a blocked-week label.
- Calibrate controls: the 3 x 2 grid under the chart (peak, ramp, easier week, A taper, B mini-taper, blocked weeks), the outcome line (TSB, biggest week, longest run), and the Apply to Training button. The Applied chip with date sits at the top right of the card.
- Weeks table with phase names in words, target incl. race, key sessions and race chips (from R-1), CTL as an integer.
- Section 4, Projections: the existing estimate chart and chain moved here, under the weeks table.

Acceptance criteria
- Side-by-side screenshots at 1440 px match the mock block for block.
- No raw phase keys or decimals in the UI.
- Clicking any race card opens edit.

Repo note: overlay is frontend/js/v3-season.js on /v2/performance. GET /api/season and GET /api/load-plan exist. Payload phase keys are still mini_taper and race_week — the UI must show words. These live on feature/1985-v3-race-first (PR #2005), not yet on origin/develop.

Depends on: R-2
---
Title: [R-4] Plan settings drawer: all sections from the mock

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-4 #1988
Mock: docs/revamp/mocks/v3/SeasonSettings.dc.html.

Seen on develop
- The drawer has 4 plain inputs (peak CTL, max ramp, A and B recovery days) and a Classic plan settings link.
- Missing: day roles, hours, strength count, starting CTL, easier week, A taper, B mini-taper, C rule, blocked dates, guardrails, the preview footer.

Scope
- 680 px right drawer with the mock's sections.
  - Your week: 7 day-role toggles cycling run, quality, long, strength, rest, with a legend; hours stepper; strength + plyo stepper.
  - Load: starting CTL (read-only); peak with the suggested range; ramp; easier week (every N, minus %).
  - Around races: A taper (weeks and %), B mini-taper (days and %), recovery after A and B, C = train through.
  - Blocked dates: list with label, range and rule, plus + Block dates.
  - Guardrails (read-only values).
- All controls are steppers or toggles like the mock, not number inputs.
- The footer preview updates live (debounced 300 ms) through load_plan preview: peak week, race-day TSB, weeks changed. Cancel and Apply to Training.
- Remove the Classic plan settings link and the old settings page from navigation.

Acceptance criteria
- Every setting round-trips (pytest).
- Changing the A taper to 2 weeks updates the preview without saving.
- A blocked range added here shows as Blocked on the Season chart after Apply.

Repo note: GET/PUT /api/plan-settings and POST /api/load-plan/preview already exist. The Classic plan settings link is /v2/settings/plan (v2-settings-plan.js). The drawer currently renders four number inputs in frontend/js/v3-season.js. Settings keys include day_roles, hours_available, strength_count, peak_ctl, max_ramp_ctl, a_taper_factors, b_mini_taper_days, b_mini_taper_pct, blocked_ranges. These live on feature/1985-v3-race-first (PR #2005), not yet on origin/develop.

Depends on: R-2
---
Title: [R-5] Race add / edit modal: match the mock

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-6 #1990
Mock: docs/revamp/mocks/v3/RaceEdit.dc.html.

Seen on develop
- Plain form: the target is entered in seconds, priority is a dropdown, distance is a number field.
- No RPE grid, no Status estimate, no preview panel, no delete, no result section.
- Clicking a race card doesn't open edit.

Scope
- 1040 px modal, two columns:
  - Left: name and date; distance chips; three priority cards with what each does; target time as h:mm:ss with live pace; RPE 1-10 grid with the hint; From Status estimate and gap (A and B); notes; After the race chip time (enabled from race day) with the auto-match note.
  - Right: What this changes, from load_plan preview: race TSS, week target before → after, taper dates, recalibrates, A-race TSB before → after; plus warnings, e.g. a C race 7 days before a B race.
- Footer: Delete race (confirm), Cancel, Save and update plan.
- Opened from Season cards, + Add, Log calendar race blocks and Home race rows.

Acceptance criteria
- Typing 1:50:00 saves 6600 seconds.
- Priority and RPE changes update the preview within 300 ms.
- Delete asks for confirmation and reapplies the plan.
- Matches the mock at 1440 px; full-screen sheet at 390 px.

Repo note: target time column is Race.goal_time_seconds; planned_rpe is on Race. Create/update/delete races via POST/PUT/PATCH/DELETE /api/races in backend/main.py. Clicking a card does not open edit today. Preview is POST /api/load-plan/preview.

Depends on: R-3
---
Title: [R-6] Performance › Status: layout and missing cards

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-7 #1991
Mock: docs/revamp/mocks/v3/Status.dc.html.

Seen on develop
- What to work on is a full-width card under Status. The mock puts it in the right column (Status 2.1fr | What to work on 1fr, same height).
- Not counted yet lists Durability and Mobility but not Power/wt, which is stale (91, CP 5 weeks).
- The bottom shows three Loading… cards, then the check-in and decision history. Strength anchors and A-race readiness are missing.
- The details panel says the hard effort on 2026-11-29 (ISO date).

Scope
- Row 1: a grid with Status (radar + details) on the left and What to work on on the right, align-items stretch.
- Stale axes count as Not counted yet, with a stale chip and the Update CP action.
- Focus block: in this week's plan · {day} chip when R-1 drafted the work; otherwise Queue this work.
- Row 2: Strength anchors (lift, best set, when, next target) and A-race readiness (5 items) side by side.
- Move the check-in and decision history to the Coach area (or under Season), not Status.
- All dates as 29 Nov.

Acceptance criteria
- No Loading… after 2 s.
- Power/wt appears in Not counted yet while CP is over 28 days old.
- Matches the mock at 1440 px.

Repo note: Status is the Performance sub-tab in frontend/js/v2-performance.js. The axis key is power_to_weight (PERFORMANCE_AXES in backend/services/axis_spec.py), shown as Power/wt in the mock. Update CP already links to /v2/settings#thresholds.

Depends on: R-1
---
Title: [R-7] Log calendar: weekly volume in the week column, planned sessions and races

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-9 #1993
Mock: docs/revamp/mocks/v3/TrainingLog.dc.html (calendar card).

Seen on develop
- The calendar is the old one: DONE chips, distances like 21.869 km, minutes like 126.7 min, one coloured bar per week.
- No stacked volume, no km bar, no planned sessions on future days, no planned races. The separate weekly volume card is gone, so the stacked view was lost.

Scope
- Day cells: type label (RUN, TEMPO, LONG, INTERVALS, STRENGTH, RACE · A); name (one line, ellipsis); TSS · km with one decimal. No DONE chips (past means done).
- Future days: planned sessions from R-1 with dashed borders. Planned races: dashed lime blocks with RACE · priority · RPE, name and ~TSS.
- Week column, 300 px, one shared scale per month:
  - TSS / target with status;
  - TSS bar stacked run / lift / race with a target tick;
  - km / planned km;
  - a thinner km bar with a target tick.
  - The current week is outlined.
- Header: month name with prev / next / Today and month totals. Legend includes Planned, Planned race and the week-bar key.

Acceptance criteria
- Week numbers equal Training › Week for the same week.
- Planned races show on 13 and 20 Dec when viewing December.
- No raw decimals.
- Matches the mock at 1440 px.

Repo note: calendar is frontend/js/v2-training-log.js on /v2/training/log. Week targets from GET /api/load-plan?week=. Training › Week is /v2/training/plan.

Depends on: R-1
---
Title: [R-8] Log review card: full content and placement

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-8 #1992
Mock: docs/revamp/mocks/v3/TrainingLog.dc.html (Ready to review card).

Seen on develop
- The card sits below the calendar. It shows only the name, type and RPE buttons, notes and Save.
- The current type (Tempo) and RPE (7) are saved but not shown as selected.
- No metrics, no against the plan, no reps at target, no fitness signal line, no counter.

Scope
- Place it directly under the tab bar, above the calendar, with a lime 2 px border.
- Header: Ready to review, a synced time chip, N more to review ›.
- Left column:
  - name and metrics line;
  - three tiles: TSS with share of week; against the plan (planned name, TSS, delta chip); reps at target (from laps);
  - a fitness signal line (moved axes chips + Details ›).
- Right column:
  - type buttons with the saved one selected;
  - RPE grid coloured by band with the saved one selected;
  - notes input;
  - Done · next to review (primary) and Open details.
- Hide the card when nothing is left to review. To review · N chip in the list filters.

Acceptance criteria
- For a session with type Tempo and RPE 7, both show selected.
- Done advances to the next unreviewed session.
- Matches the mock at 1440 px.

Repo note: overlay is frontend/js/v3-log-review.js (host id=v3-log-review). PATCH /api/workouts/{workout_id} uses remarks, session_effort and run_subtype (WorkoutPatch) — not notes or rpe.

Depends on: R-1
---
Title: [R-9] Training › Week: replace the old load card, drafted sessions, next week

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-11 #1995
Mock: docs/revamp/mocks/v3/TrainingWeek.dc.html.

Seen on develop
- The Baseline x Factor = Training target and Guardrail card is still on top.
- The header says on target at 0 / 303.
- Days are empty except Rest day.
- From Performance says Most room to grow: —.
- Next week preview missing. Rules in play has one generic line.

Scope
- Remove the baseline x factor card.
- Week header card:
  - prev / next, week range, phase and week n of N, Osaka in N weeks;
  - Target (from Season ›), Planned with an on / over / under chip, Done;
  - striped planned bar with a target tick;
  - rule chips (hard days 48 h, long run share, strength count, next race note).
- 7 day columns with session cards (type chip, name, duration · TSS, note) from R-1, plus done sessions. Rest shows as a dashed Rest card.
- Fill the week bar (dark) with Suggest.
- Bottom row: next week mini grid (7 cells, race cell tinted) and a Not here any more note card.
- The From Performance card shows the real focus axis or is hidden.
- The header status uses planned vs target before the week starts, done vs target after.

Acceptance criteria
- 30 Nov shows the R-1 draft; the 0 / 303 on target text is gone.
- Next week shows Adda as a C race on Sunday.
- Matches the mock at 1440 px.

Repo note: Training › Week is /v2/training/plan with frontend/js/v2-training-plan.js and v2-plan-week-board.js. There is no separate Week route.

Depends on: R-1
---
Title: [R-10] Session editor: fixed drawer and blocks UI

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-12 #1996
Mock: docs/revamp/mocks/v3/SessionEditor.dc.html.

Seen on develop
- + New session or + on a day opens the drawer at the top of the document, so when the page is scrolled nothing seems to happen.
- It is the old editor: Week 0 / null, a single rest-day warning line, a flat library list with +wk deltas. No blocks, no kind tabs, no RPE, no Form / JSON.

Scope
- The drawer is position fixed, full height, 860 px, with backdrop and focus trap, Esc to close. It opens with a skeleton within 100 ms at any scroll position.
- Content as in the mock:
  - chips, day context, name;
  - dark tiles (session, day, week vs target, never null);
  - OK / WARN rule rows;
  - kind tabs; day, time and length selects; RPE chips;
  - Blocks with Form / JSON:
    - one card per block, with a header holding type select and rounds, rest or minutes steppers;
    - exercise rows with drag handle, name, steppers (sets, reps, kg or seconds) and remove;
    - + Exercise; colour tint per block type;
  - + Add block buttons;
  - library search with suggestions and blocked reasons;
  - the How TSS is worked out panel.
- Footer: Delete, Save as template, Save.
- Store blocks in the session JSON (same schema the phone reads).

Acceptance criteria
- Opening from a scrolled page shows the drawer in view.
- A strength session with superset, EMOM and hold blocks round-trips.
- The week tile shows the real target.
- Matches the mock at 1440 px.

Repo note: editor is frontend/js/v2-session-editor.js; context from backend/services/revamp_planned_editor.py. Blocks schema is session_exercises.ensure_blocks; SECTION_FORMATS are straight, superset, emom, interval, hold, circuit (40/20 maps to interval).

Depends on: R-1
---
Title: [R-11] Session detail drawer: plan vs done, notes, splits

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-13 #1997
Mock: docs/revamp/mocks/v3/RunDetail.dc.html.

Seen on develop
- The fitness signal card is good.
- Missing: notes input next to type and RPE, a TSS tile, the Against the plan card (planned description, rep table, TSS delta sentence), and the per-km splits chart.

Scope
- Add the notes input inline with the type and RPE pills. The tiles become distance, moving time, avg pace and TSS.
- Against the plan card: planned session from R-1 or the plan match; reps detected from laps with pace, power, HR, time and an on / fast / slow chip; one sentence on where the extra or missing TSS came from.
- Splits: a bar chart per km, with reps tinted.
- Keep the load and intensity grid and the zones bar.

Acceptance criteria
- Tempo 5 x 6 shows 5 rep rows.
- An easy run hides the rep table.
- Matches the mock.

Repo note: run drawer is frontend/js/v2-run-drawer.js plus frontend/js/lib/run-detail-view.js. Fitness signal is session_axis_signal in backend/services/session_axis_signal.py. Notes save as remarks; RPE saves as session_effort.

Depends on: R-1
---
Title: [R-12] Training › Trends: rebuild to the mock

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-14 #1998
Mock: docs/revamp/mocks/v3/Trends.dc.html.

Seen on develop
- The old Trends page: 7 range chips (including 4 wk, 3 mo, 6 mo), fitness lines without a plan line, a weekly load bar chart, Stryd form metric cards with broken sparklines (only tiny dashes render), and time in zone by month.
- It takes about 15 s to load.
- Missing: planned fitness line, A race markers, freshness band, volume by kind with planned weeks, intensity split with the 80% easy note, long run per week, strength per week, run types.

Scope
- Range chips: 8 wk, 16 wk, this season, 1 yr only.
- Cards as in the mock:
  - fitness / fatigue / freshness with the stat strip, today line, A markers, planned fitness dotted from load_plan_weeks, freshness band;
  - weekly volume by kind with a TSS / km / hours toggle and planned weeks dashed;
  - intensity split (power or HR) with time and % rows and a note when easy is under 80%;
  - long run vs the 3:30 line;
  - strength per week;
  - run types from run_subtype.
- Keep the Stryd form metrics as one optional card at the bottom with working sparklines.
- One /api/trends call returns everything for the range (no chained calls). Content within 2 s.

Acceptance criteria
- Loads within 2 s on the local DB.
- Every series is labelled.
- Planned values come from load_plan_weeks.
- Matches the mock at 1440 px.

Repo note: GET /api/trends does not exist yet (new, as intended). Today Trends is /v2/training/trends and chains /api/training-load, /api/weekly-rollup and intensity_distribution (backend/services/intensity_distribution.py). run_subtype is a column on Workout.

Depends on: R-2
---
Title: [R-13] Home: rebuild to the mock and stop the old renderer

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-15 #1999
Mock: docs/revamp/mocks/v3/Home.dc.html.

Seen on develop
- On load, a new Races card flashes with est 7059 (raw seconds). Then the old Home renders over it: Today Rest day, the old week list (all Rest), Long-run ladder, Next race Osaka with ISO date, Status radar card, Road to Osaka chart.
- It takes about 5 s before anything but Loading shows.
- No Form card.

Scope
- One renderer. Delete the old Home sections (long-run ladder, Status card, Road to Osaka, old next race).
- Row 1:
  - Today (dark): today's session from R-1, or done + Review it, or a rest day with tomorrow's session; tomorrow line.
  - Form: fitness, fatigue, freshness, phase chip, one sentence.
- Row 2:
  - This week: 7 cells with planned and done, TSS and tick, header TSS / target with Plan next week ›.
  - Races: next three of any priority, with badge, name · day date, note, est for A and B as h:mm:ss, days.
- Row 3: Daily basics (4 compact controls) and Focus (axis, score, plan note, Status ›).
- Keep the sync and check-in banners above.

Acceptance criteria
- No raw seconds.
- Races order is Adda, Bangsaen21, RAM (or by date).
- Content within 2 s with no flash of the old layout.
- Matches the mock at 1440 px.

Repo note: overlay is frontend/js/v3-home.js; the old renderer is still frontend/js/v2-home.js and must be stopped. Races come from GET /api/season. These live on feature/1985-v3-race-first (PR #2005), not yet on origin/develop.

Depends on: R-1
---
Title: [R-14] Settings: connections first and honest status

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-19 #2003
Mock: docs/revamp/mocks/v3/Settings.dc.html.

Seen on develop
- Opens on Profile.
- Strava shows a green Connected chip while the last sync is 3 days old (needs attention only in small text).
- Profile holds User ID and display-name fields first.
- Zones, Phone app and Data are separate long pages.

Scope
- Open on Connections.
- Each connection row: logo tile, name, last sync sentence, a status chip (connected green, needs attention amber when the last sync is over 48 h or the token is expiring within 2 days), a primary action (Reconnect or Sync now) and secondary actions behind a ⋯ menu (Sync all, custom range, reconcile, disconnect, sync history, data quality).
- Profile & zones card: weight trend, CP with stale chip, max HR, Zone 2 ceiling, Zone 2 target.
- Phone app card: install QR, offline status with the last bundle, paired devices.
- Data card: rebuild predictions, recompute scores, export.
- Move the rarely used fields (user ID, timezone, week start, height, athlete context) to Profile › More.

Acceptance criteria
- Strava with a 3-day-old sync shows needs attention.
- The page opens on Connections.
- Matches the mock at 1440 px.

Repo note: Settings is /settings. Strava last-sync already exists; the needs-attention chip when last sync is over 48 h is the work. CP is critical_power_w / power_to_weight.

Depends on: none
---
Title: [R-15] PWA: fixed bottom bar, week with sessions, gym, review

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Refines: V3-16 #2000, V3-17 #2001, V3-18 #2002
Mock: docs/revamp/mocks/v3/Android.dc.html.

Seen on develop at 430 x 930
- The Week · Gym · Log · Body bar renders in the middle of the screen under the header, not fixed at the bottom.
- Week shows This week and a hint, with no sessions.
- Gym shows an empty white card.
- Log opens a Review session sheet saying Nothing waiting over a blank page.

Scope
- Shell: a fixed bottom bar with icons and labels, the active pill in lime, and safe-area padding. Content scrolls above it.
- Week:
  - header with week range, phase, done / target, and an offline chip with the outbox count;
  - day rows with sessions from the bundle (R-1);
  - strength sessions as links;
  - a dark next session card.
- Session screen: block cards (warm-up, superset, EMOM, 40/20, hold) and a Start button (Wake Lock).
- Gym: set logging with kg and reps steppers, last time's numbers and round progress; timer screen for EMOM, 40/20 and hold.
  - When no session is in progress, Gym lists this week's strength sessions to start.
- Log: the list of recent sessions to review. Tapping one opens the review sheet (type grid, RPE 1-10, notes, Save). Nothing waiting only shows when there's nothing to review.

Acceptance criteria
- On a 412 x 915 viewport, the bar is at the bottom.
- Week shows the drafted sessions offline (airplane mode after one load).
- Strength A can be started and logged offline.
- The review sheet saves offline and syncs later.

Repo note: PWA shell is /m/week with frontend/js/m/shell.js (id=m-tabbar), m/week.js, m/gym.js, m/review.js. mobile_sync.SUPPORTED_OPS already includes move_session and review_session. 40/20 maps to session_exercises interval format.

Depends on: R-1, R-10
---
Title: [R-16] Visual QA pass against the v3 mocks

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, open the mock and the page side by side at 1440 px and 390 px, and attach both screenshots to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason.

Number formats: dates like 30 Nov (no ISO in the UI); times as h:mm:ss, never raw seconds; distances with at most one decimal; CTL as an integer; phase names in words (Mini-taper, Race week), never keys like mini_taper.

Loading: every page shows its skeleton within 100 ms and has its main content in under 2 s on the local DB. Fetch in parallel, never in a chain. No card may stay on Loading… (show an error with Retry after 8 s).

Mock: all of docs/revamp/mocks/v3/.

Scope
- Add a Playwright script (scripts/visual_check.mjs) that opens each v3 page at 1440 and 390 px, waits for content, and saves screenshots to docs/revamp/qa/{date}/.
- Write a checklist in docs/revamp/qa/v3-checklist.md: one row per mock block, with present, matches and notes.
- Fix any remaining spacing, type-size and copy differences found in the pass.

Acceptance criteria
- The checklist has no open rows marked missing.
- Screenshots are committed for every page.

Repo note: mocks are at docs/revamp/mocks/v3/*.dc.html (Home, Season, SeasonSettings, RaceEdit, Status, TrainingWeek, TrainingLog, SessionEditor, RunDetail, Trends, Settings, Android, Main). scripts/visual_check.mjs and docs/revamp/qa/ do not exist yet.

Depends on: R-3, R-4, R-5, R-6, R-7, R-8, R-9, R-10, R-11, R-12, R-13, R-14, R-15
```

## Posted issues

| ID | Title | Area | Issue |
|---|---|---|---|
| R-1 | Draft each week's sessions from the season phase | area-training | #2006 |
| R-2 | Load plan maths: reach peak CTL, 3-week taper, mini-taper and blocked weeks | area-season | #2007 |
| R-3 | Performance › Season: match the mock | area-season | #2008 |
| R-4 | Plan settings drawer: all sections from the mock | area-season | #2009 |
| R-5 | Race add / edit modal: match the mock | area-season | #2010 |
| R-6 | Performance › Status: layout and missing cards | area-season | #2011 |
| R-7 | Log calendar: weekly volume in the week column, planned sessions and races | area-training | #2012 |
| R-8 | Log review card: full content and placement | area-training | #2013 |
| R-9 | Training › Week: replace the old load card, drafted sessions, next week | area-training | #2014 |
| R-10 | Session editor: fixed drawer and blocks UI | area-training | #2015 |
| R-11 | Session detail drawer: plan vs done, notes, splits | area-training | #2016 |
| R-12 | Training › Trends: rebuild to the mock | area-training | #2017 |
| R-13 | Home: rebuild to the mock and stop the old renderer | area-home | #2018 |
| R-14 | Settings: connections first and honest status | area-settings | #2019 |
| R-15 | PWA: fixed bottom bar, week with sessions, gym, review | area-pwa | #2020 |
| R-16 | Visual QA pass against the v3 mocks | area-training | #2021 |
