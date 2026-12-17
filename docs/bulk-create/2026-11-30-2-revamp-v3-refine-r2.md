# perf-coach v3 refine round 2: match the mocks and fix broken UX

**Date:** 2026-11-30
**Sprint label:** sprint-157
**Default labels:** revamp-v3, v3-refine, manual (plus one area label per issue). P0 on R2-1, R2-2, R2-3. GitHub already has P0 (case-insensitive), so that label is used.
**Status:** posted

## Context

Second review of develop on 30 Nov 2026, after the R sprint. Home and the Season tab were rebuilt and are closer to the mock. Plan settings and the race modal are usable. Everything else either still renders the old layout or is broken:

- the week still has no planned sessions, so Week, Home Today, the calendar's current week and the phone Week and Gym are empty;
- the session editor does not open at all (no error in the console);
- the weekly target for the same week reads 296, 303, 318 and 288 on different screens;
- Settings, Trends, the run drawer and the Log list are the old pages with small changes.

This round also lists the bad UX and UI found on each screen, not only the gaps to the mock. Fix both in the same issue.

Names checked against origin/develop and the local feature/2006-v3-refine stack (V3 + R work; PR #2005 still open, not on origin/develop). origin/develop does not have LoadPlanWeek, week_draft.py, GET /api/season or the v3 overlays. A Repo note line is added where a named file, function, route or setting differs or is missing.

Implementation note: issues are implemented manually in Cursor; each issue body is the Cursor prompt. The `manual` label keeps dispatch off these tickets.

## Prompts

```
Title: [R2-1] Week board: draft real sessions and make the header match the board

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-1 #2006, R-9 #2014
Mock: docs/revamp/mocks/v3/TrainingWeek.dc.html

Seen on develop (30 Nov)
- All seven days of 30 Nov – 6 Dec say Rest day; the next-week preview also says Rest for all days. R-1 drafting did not reach the page.
- The target card says 7 – 13 Dec while the board below shows 30 Nov – 6 Dec.
- Target card: Target 318, Planned 0, chip ON TARGET. The progress bar is empty with two unexplained ticks.
- Rules in play show OK for hard days, long run share and 2 strength sessions although nothing is planned.
- The race-load note is printed twice (in the card subtitle and again as a NOTE chip).
- A card titled Not here any more explains that things moved to Season. It is filler; delete it.
- Suggest sessions is a full-width dark bar between the toolbar and the board, styled like a primary action, and it does nothing visible.

Scope
- On first load of a week with no planned sessions, call draft_week(week_start) (from R-1) and render the result. Show a Draft this week button only if drafting fails, with the error.
- One week in view: the header card, the board and the toolbar all use the same week_start. The header reads Week of 30 Nov – 6 Dec · Build.
- Target card per the mock: target from load_plan_weeks, planned TSS, done TSS, one stacked bar (done solid, planned hatched) with the target tick. Status chip from planned vs target: under, on target (±5%), over. With 0 planned show Nothing planned yet, not ON TARGET.
- Rules: evaluate only on planned plus done sessions. With nothing planned show the rules greyed with Not checked yet.
- Day cells per the mock: planned card with type colour, title, minutes or km, TSS; done sessions replace the plan with a green tick and real TSS; race days show the dashed lime race card.
- Move Suggest sessions into the toolbar as a secondary button next to Redraft. Delete the Not here any more card and the duplicate note.
- Next-week preview shows the drafted sessions in small cards with the week target.

Acceptance
- 30 Nov – 6 Dec shows quality, long, easy, 2 strength and plyo sessions on the days set in Plan settings, and the planned total is within 10% of the target.
- The target shown here equals the one on Home, Log and Season for the same week.
- No status chip or rule shows OK for an empty week.

Repo note: draft_week(week_start, ...) exists in backend/services/week_draft.py but is pure (no DB writes). Persist with apply_draft via POST /api/week-draft, or auto_draft_empty_weeks. The Week page (/v2/training/plan, v2-training-plan.js + v2-plan-week-board.js) only drafts when Redraft is clicked; first load does not call it. load_plan_weeks is table LoadPlanWeek. These live on feature/2006-v3-refine / PR #2005 stack, not yet on origin/develop.

Depends on: none
---
Title: [R2-2] Session editor does not open

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-10 #2015
Mock: docs/revamp/mocks/v3/SessionEditor.dc.html

Seen on develop
- Clicking + New session in the toolbar or the + on any day does nothing. No drawer appears in the DOM and the console has no error. The only dialogs on the page are the coach import ones.
- R-10 asked for a fixed right drawer; it was not wired to these buttons.

Scope
- Wire + New session (no day preselected) and each day's + (day preselected) and a click on any planned card (edit) to one editor drawer.
- Drawer: fixed to the right, 560 px wide on desktop, full screen under 640 px, its own scroll, Escape and the close button close it, focus moves into it and back.
- Contents per the mock: type, day, title, blocks list (warm-up, repeats with reps × duration or distance at a target pace or power, recovery, cool-down; strength blocks as exercises with sets × reps × load and superset grouping), estimated duration, km and TSS updated live, notes, Save and Delete.
- Save updates the board without a reload and recalculates the target card.
- If the editor fails to load data, show the error inside the drawer, never fail silently.

Acceptance
- Add a Thursday tempo of 3 × 10 min, save, and it appears on Thursday with TSS; the planned total changes.
- Edit and delete work from a planned card. Keyboard only: Tab reaches every field, Escape closes.

Repo note: V2SessionEditor.openPlanned already exists in frontend/js/v2-session-editor.js and is called from #v2-week-new and [data-add-date] in v2-plan-week-board.js. The drawer host #v2-session-editor is in v2-training-plan.html. Failures in openPlanned only toast if RevampUI.showToast exists; otherwise they fail silently. CSS currently sets the drawer to min(860px, 100%), not 560 px. Context route is GET /api/plan/revamp-planned-editor/context.

Depends on: #2022
---
Title: [R2-3] One weekly target everywhere, and the load plan maths

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-2 #2007
Mock: docs/revamp/mocks/v3/Season.dc.html (load plan and weeks table)

Seen on develop (week of 30 Nov)
- Home: 296. Log list header: 303. Log calendar earlier weeks: 288 for every past week. Week page: 318. Season weeks table: 296.
- Log calendar shows -302.6 under 303 (decimal, and every past week has the same 288 target, which looks like a default, not the plan).
- A-race taper is 2 wk at 75/55% while the settings drawer says marathon default 3 weeks. It must be 3 weeks at 77/61/39%.
- No blocked weeks, although 27 Dec – 1 Jan is travel.
- Race week of Osaka shows 528 and race-day TSB +13.

Scope
- One function weekly_target(week_start) reading load_plan_weeks, used by every endpoint that returns a target. Remove every other target calculation and the 288 fallback. Weeks before the plan started show no target and no target tick.
- Training target vs race load: the stored target excludes race TSS. Screens show target and, if the week has a race, + race N. Never add them silently.
- Taper defaults by A-race distance: marathon 3 weeks at 77/61/39% of the peak week; half 2 weeks. The settings drawer default label and the generated plan must agree.
- Seed the travel block 27 Dec – 1 Jan as a blocked range so that week is recovery-level with no quality.
- Race week target = taper last step plus race TSS shown separately; check that the Osaka race week training load is about 39% of peak, not 528.
- Add unit tests for: taper steps, blocked week, B mini-taper −30% over 5 days, C race replacing the long run, and the same target returned for one week by every endpoint.

Acceptance
- The week of 30 Nov shows the same target on Home, Week, Log calendar, Log list and Season.
- Season shows a 3-week Osaka taper and a blocked week starting 28 Dec.

Repo note: weekly_target(week_start) does not exist yet (new, as intended). LoadPlanWeek.target_tss is currently training + race in v3_load_plan.build_load_plan. No 288 constant in code; generic_week_load / trailing_28d_avg in revamp_load_plan.py is the likely past-week source (chronic fallback is 300.0). Old taper_factors [0.75, 0.55] still live in revamp_load_plan.py; V3 defaults a_taper_factors [0.77, 0.61, 0.39] in v3_load_plan.V3_PLAN_DEFAULTS. blocked_ranges is a plan-settings key, currently default [].

Depends on: none
---
Title: [R2-4] Season tab: remove duplicates and fix the race list, timeline and charts

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-3 #2008
Mock: docs/revamp/mocks/v3/Season.dc.html

Seen on develop
Race column
- Each card has an extra amber mono line with the role (Long run, PB attempt, A race). The priority badge already says this; remove the line.
- Bangsaen21 shows 21 km; the race is 21.1 km. Show distance from race_type with one decimal.
- The finished Bangsaen42 (15 Nov, 5:29:32) is missing from the list. Show done races of the current and previous season at the top, greyed, with the real time and real TSS.
- Under the races there are extra cards (a check chip with a coaching note, and a Race TSS legend table). Move the RPE to IF table into a tooltip on the TSS label; move the note to Status › What to work on.
Timeline (How the season is cut)
- Dots of the previous season are coloured as B races and crowd each other. Colour by real priority; dots closer than 12 px merge into one with a count.
Load plan chart
- The CTL label sits on top of the bars. Put it at the right end of the line, outside the plot.
- Bottom labels overlap and clip. Show a date label every other week and the phase band name only where the band is wide enough.
Weeks table
- Key sessions read Quality · long · strength for every week. Use the drafted sessions from R2-1 (for example Tempo 3 × 10 · Long 24 km · 2 strength). Race weeks name the race.
Projections
- 4 · Projections is a stub, and then a second full Races and projections card repeats the race list with Estimate c_race for C races and a second Recalibrate and + Add a race.
- Keep one projections card per the mock: the Osaka estimate line over time with goal and real results, A and B races only. Delete the duplicate race list and buttons. No raw keys.
- The estimate chart draws a dot on every day. Draw the line, with dots only for races and the latest value.

Acceptance
- One + Add a race and one Recalibrate on the page. No raw keys. Bangsaen42 visible with its real time.
- Mock and page match at 1440 px and 390 px.

Repo note: races.race_type is race or checkpoint, not the distance. Distance is races.distance_km; format_distance_km in race_list.py already returns 21.1 for a half. Season UI is frontend/js/v3-season.js on /v2/performance?tab=season.

Depends on: #2024
---
Title: [R2-5] Race modal: live preview and race-day fields

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-5 #2010
Mock: docs/revamp/mocks/v3/RaceEdit.dc.html

Seen on develop
- The right panel What this changes holds only one sentence. The mock shows the affected weeks before and after (target, phase) and the season split.
- The estimated race TSS is not shown in the modal, though the card shows it.
- Chip time input (h:mm:ss) is shown for a race seven weeks away.
- Bangsaen21 opens with 21.1 km selected but the card shows 21 km.

Scope
- Live preview: on any change, call the load plan in preview mode and list the weeks that change with old → new target and phase, plus the race TSS estimate. Debounce 300 ms.
- Show Est. TSS next to Planned effort with the formula in a tooltip; C races show TSS only, no time estimate.
- Show the After the race section only on or after race day; before that show Opens on race day as one muted line.
- Save and update plan keeps the modal open until the save returns, then closes and refreshes the Season page in place.

Acceptance
- Changing Bangsaen21 from B to C shows the mini-taper weeks disappearing in the preview before saving.

Repo note: POST /api/load-plan/preview already exists. Race modal is V3Season.openRaceModal in v3-season.js. parseClock / clock already handle h:mm:ss.

Depends on: #2024
---
Title: [R2-6] Plan settings drawer fixes

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-4 #2009
Mock: docs/revamp/mocks/v3/SeasonSettings.dc.html

Seen on develop
- Days by role: the day chips are coloured but you can't tell which role each day has without reading the legend; Thu and Sat are filled dark with no label.
- A-race taper shows 2 wk while its hint says marathon default 3 weeks.
- Blocked dates is empty (travel 27 Dec – 1 Jan should be there after R2-3).
- Apply to Training appears both in the drawer footer and on the page.

Scope
- Days by role as a 7-column grid: each day shows its role word under the day (Quality, Long, Strength, Rest, Easy). Tap cycles the role.
- Steppers show units in words (3 weeks · 77 / 61 / 39%).
- Blocked dates list with date range, reason and remove.
- Footer: preview line (peak week, race-day TSB, weeks) plus Cancel and Save. Save applies to the plan; the separate Apply to Training stays only on the page.

Repo note: GET/PUT /api/plan-settings and POST /api/load-plan/preview exist. Keys: day_roles, a_taper_factors, blocked_ranges, hours_available, strength_count. Drawer is V3Season.openSettings in v3-season.js.

Depends on: #2024
---
Title: [R2-7] Status tab layout and copy

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-6 #2011
Mock: docs/revamp/mocks/v3/Status.dc.html

Seen on develop
- The radar column has a large empty area above the STATUS label; the label sits in the middle of the card. Put label and radar at the top.
- Lifted by the hard effort on 2026-11-29: ISO date. Use Sun 29 Nov and link to the run.
- History chart starts at a peak from 12 weeks ago and dives; no axis or dates, so it reads as a crash. Add first and last date labels and the 4-week mark.
- What to work on says Click a row to open it in Status while you are already in Status. Change to Queue the work to put it in next week's plan.
- Strength anchors card: two bare text inputs labelled TARGET X TREND MASS with values 0.6 and 1.2, a Save button, and a big empty area. Show each lift as a row: lift, best e1RM in the last 45 days, target (factor × trend mass in kg), score. Edit the factor in a small stepper. The card height must fit its content.
- A-race readiness: the progress bar is a thick pill under a mono 1 of 5 done; the done item CP not stale is last. Put done items first and greyed, use the mock's thin segmented bar, and show each not-started item's next step as a link (for example Plan a 30 km run).
- Mobility and Durability chips at the top look selectable but have no score. Show them with a dashed outline and not measured, with the action on click.

Repo note: Status is /v2/performance?tab=status, frontend/js/v2-performance.js. prettyIso already exists there; use it (or fmt like Sun 29 Nov) everywhere ISO still leaks. Axis key power_to_weight is already in AXIS_ORDER.

Depends on: none
---
Title: [R2-8] Home: today card, form, week and daily basics

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-13 #2018
Mock: docs/revamp/mocks/v3/Home.dc.html

Seen on develop
- Greeting has no name and the date has no weekday. Use Good afternoon, Zeal and Monday 30 Nov.
- Today card is empty: Today and Tomorrow · —. With R2-1 it must show today's planned session with blocks summary and a Start on phone link, and tomorrow's title.
- Form numbers (CTL, ATL, TSB) are unstyled body text and the Build chip stretches to full width. Use the mock's three mono numbers and a compact chip.
- This week shows TSS / target 296 / 296 with nothing logged, and an error line Could not load this week. Show 0 of 296 with the planned bar, and fix the failing request.
- Race days in the upcoming list are not right-aligned with the rows.
- Daily basics became four empty inputs (Weight, Sleep, Energy, Mood). The mock keeps my own checks: the lunch rule, steps and feet numbness. Restore those as checkboxes or counters per the mock and drop the generic mood inputs.
- Focus shows lowercase economy and a bare 28. Use Economy 28 / 100 with the one action from Status.
- Row grid columns differ between cards and there is a large empty area at the bottom right.

Acceptance
- No dash placeholders on a day with a planned session. Home target equals Week target.

Repo note: Home page is /v2/home and loads only frontend/js/v3-home.js (v2-home.js is not loaded). Daily basics historically lived in v2-home.js as dailyBasicsHtml. GET /api/home/revamp + /api/season + /api/load-plan + /api/training-load/current are fetched in parallel today.

Depends on: #2022, #2024
---
Title: [R2-9] Log review card: compact, with real numbers

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-8 #2013
Mock: docs/revamp/mocks/v3/TrainingLog.dc.html (review card) and docs/revamp/mocks/source/LogTypeFeel.dc.html (option B)

Seen on develop
- The card takes about 160 px of height with a pale green background and repeats the session title in large type.
- TSS, Against the plan and Reps at target all show — while the list shows 102 TSS for the same run. Subtitle reads TSS —.
- Type is six pills and RPE is ten number pills in two rows. I chose option B: one Type dropdown pill and one RPE dropdown pill, side by side.
- 3 more to review › is the only way to move on; Done · next to review is a secondary grey button.

Scope
- Compact card per option B: title, date, distance, time, TSS, then Type and RPE dropdown pills, a one-line notes field, and Done · next as the primary button. Show N to review as a counter.
- Against the plan compares with the planned session of that day (from R2-1); with no plan say Unplanned.
- Reps at target from the lap analysis when the session has reps; hide the cell otherwise.
- Use the same dropdown pills component as the list rows.

Repo note: Review card is frontend/js/v3-log-review.js, host #v3-log-review above the calendar in v2-training-log.html. It PATCHes remarks, session_effort, run_subtype.

Depends on: #2022
---
Title: [R2-10] Log calendar: weekly bars, planned week and race marks

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-7 #2012
Mock: docs/revamp/mocks/v3/TrainingLog.dc.html (calendar)

Seen on develop
- Week column shows one bar. The mock has two: a stacked TSS bar (run, strength, race) with the target tick, and a km bar.
- Over-target bars are red. Use amber for over and under, green for on target, as in the mock; red reads as an error.
- Current week 30 Nov is empty; it should show the drafted plan as dashed cards.
- Nan Marathon 2026 (Half) on 1 Nov is shown as RACE · A in lime. Check its priority in the DB; only Bangsaen42 was the A race of that season.
- Strength sessions show no TSS or minutes.
- The header subtitle reads Monday 30 November · Adda Half Marathon · 4 total, which is unclear. Use 13 days to Adda Half (C) · 90 days to Osaka (A).
- Legend chips are 10 px and low contrast.

Scope
- Week cell: TSS number, stacked TSS bar with target tick, km number with km bar, delta text as −5 under or +133 over (integers).
- Planned sessions dashed, planned races dashed lime, missed planned sessions marked missed after the day passes.

Repo note: Calendar is frontend/js/v2-training-log.js. Planned dashed + race dashed lime classes already exist in v3.css (v3-month-card--planned, v3-month-card--race).

Depends on: #2022, #2024
---
Title: [R2-11] Log list: load all weeks, fill pills, explain numbers

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-7 #2012
Mock: docs/revamp/mocks/v3/TrainingLog.dc.html (list)

Seen on develop
- Under several week headers the body shows Loading week… until you scroll to it, and some stay that way. Load the visible range in one request.
- Weeks before 9 Nov show empty Type · and RPE · pills and a strength row with only RPE and — for TSS. Backfill run type from run_subtype and show minutes for strength.
- The small % under each TSS (36%, 24%) has no label. Show it as share of week on hover, or remove it.
- Week headers mix colours: the current week is slate, others navy, over-target values are orange. Use one header style; colour only the delta.
- 30 Nov – 6 Dec header shows a bar with an unreadable blue label on navy.

Repo note: List lazy-load lives in v2-training-log.js (openAll is already true for in-week rows). WorkoutPatch fields include remarks, session_effort, run_subtype.

Depends on: #2024, #2030
---
Title: [R2-12] Run drawer: plan vs actual and cleanup

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-11 #2016
Mock: docs/revamp/mocks/v3/RunDetail.dc.html

Seen on develop
- A raw id (2631b251…cf2c2e) is printed under the title. Remove it.
- No comparison with the planned session. The mock opens with Planned vs Done per block (target pace or power vs actual, reps hit).
- Fitness signal lists all 7 axes including Mobility and Durability with — . Show the axes that moved first, then a single line Not affected: Strength, Mobility, Durability, Power/wt.
- Type buttons and the RPE chip duplicate the list row controls in a different style. Use the same dropdown pills.
- Power zones use FTP 297 W while Settings shows CP 279 W. Use one threshold and name it.
- Consult and the camera icon have no labels. Add text or a tooltip.
- The effort bar chart has no legend for its colours.

Repo note: Extra notes / TSS / against-the-plan / splits were injected in frontend/js/v2-run-drawer.js after RunDetailView.render. Axis key is power_to_weight.

Depends on: #2022
---
Title: [R2-13] Trends: loading, axes and empty cards

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-12 #2017
Mock: docs/revamp/mocks/v3/Trends.dc.html

Seen on develop
- The page is blank blue with a tiny Loading text for about 8 s. Show skeletons and load each card on its own.
- Fitness chart: y-axis has only 48 and 25 drawn over the line; the legend lists Planned fitness and Taper window but neither is drawn. Draw the planned CTL from load_plan_weeks dashed into the future and race markers.
- Weekly load: values only on some bars, x labels only first and last, no target tick, says lighter bars are planned down weeks but none are lighter.
- Decoupling per long run says No qualifying long runs in this range although Bangsaen42 (43.6 km) and an 19.7 km run are in range. Fix the filter; otherwise shrink the card to one line.
- Form metrics: 150.5spm, 400.6ms, 11.1kN/m — no spaces, too many decimals. Sparklines are 30 px squiggles; make them full width of the tile. The amber tile background has no explanation; say what it means (worse than 28 days ago).
- Time in zone bars have no percentages.

Repo note: GET /api/trends exists in backend/routers/v3_season.py and already attaches fitness.planned_ctl from LoadPlanWeek. Frontend is v2-training-trends.js; ranges are 8w / 16w / season / 1yr.

Depends on: none
---
Title: [R2-14] Settings: rebuild to the mock

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-14 #2019
Mock: docs/revamp/mocks/v3/Settings.dc.html

Seen on develop
- It is still the old Settings page, in a 770 px container while every other page is 1344 px.
- Dates are US format: Token expires 11/30/2026, Last synced 11/29/2026, 10:22:27 AM.
- Strava says Needs attention but has no Reconnect action; instead there are five equal buttons (Sync new, Sync all, Custom range…, Reconcile only, Disconnect).
- Data quality tables sit inside each connection card.
- The Phone app item in the side nav opens Training rules (#training-rules).
- Zones shows FTP 297 W; Status and Profile use CP 279 W.
- Hermes morning brief is missing.

Scope
- Layout and sections per the mock: Connections, Profile and zones, Phone app, Data. Same page width as other pages.
- Each connection: one row with logo, name, last sync as Thu 26 Nov 22:28 · 3 days ago, status chip, one primary action (Reconnect when attention is needed, else Sync now). Everything else (Sync all, custom range, reconcile, disconnect, sync history, data quality) goes under a More menu or an expandable Details.
- Phone app section: install hint with QR, offline bundle status and time, paired devices.
- One threshold power value named CP with its source and age; remove the separate FTP field or label it clearly if both are needed.

Repo note: Settings is /v2/settings. DEFAULT_SECTION in v2-settings-sections.js is already integrations. Strava Needs attention is flipped in settings-integrations.js when last sync is over 48 h or the token expires in under 2 days. Profile More details wrap extra fields.

Depends on: none
---
Title: [R2-15] Phone app: real content on every tab

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-15 #2020, V3-16 #2000, V3-17 #2001, V3-18 #2002
Mock: docs/revamp/mocks/v3/Android.dc.html

Seen on develop
- The layout stretches to the full window width; there is no max width, so on a tablet or desktop it is a very wide strip.
- Week: No sessions drafted for this week yet, and a grey helper line on blue that can't be read.
- Gym: dark background with one empty white bar. No sessions, no sets, no timer.
- Log: Nothing waiting while the desktop shows 3 runs to review.
- Body: the title Body appears twice (header and a back-button row). Weigh-in starts at 90.0 while the trend in Settings is 89.1; trend says not enough weigh-ins.
- Every header says from this phone, which means nothing to the user.
- Bottom nav labels are 10 px.

Scope
- Max width 480 px, centered.
- Week: the drafted week from R2-1 as a day list; tap opens the session with its blocks.
- Gym: today's strength session with exercises, supersets, set rows to tick with load and reps, rest and EMOM timer per the mock. Works offline from the bundle.
- Log: the same review queue as desktop with the compact review sheet.
- Body: one header, weigh-in stepper starting at the last weigh-in, trend from the same source as Settings.
- Remove from this phone. Nav labels 12 px minimum, 48 px tap height.

Repo note: PWA shell is /m/* via frontend/pages/m-shell.html, css in v3.css (fixed tabbar) plus frontend/css/m.css. Week / gym / review are frontend/js/m/week.js, gym.js, review.js. Gym with no session id already lists this week's strength sessions.

Depends on: #2022, #2023
---
Title: [R2-16] Mock vs page compare script and visual QA pass

> Build this screen from the mock's structure, not on top of the old page. Delete the old markup and renderers it replaces. Before closing, run scripts/mock_compare.py for this screen (added in R2-16; until it exists, take screenshots by hand) and attach the mock and page screenshots at 1440 px and 390 px to the PR. Every visible block in the mock must exist with the same order, labels and number formats. Anything left out must be listed in the PR with the reason. A PR that only adds data to an old layout is not done.

Number formats: dates like 30 Nov or Mon 30 Nov, never ISO (2026-11-29) or US (11/30/2026); times as h:mm:ss, clock times as 24 h 10:22; distances with at most one decimal; TSS and CTL as integers (−303 under, not -302.6 under 303); a space between number and unit (150 spm, 401 ms, 2.37 W/kg); phase names, race roles and run types in words, never keys (c_race, mini_taper, longrun).

Empty and loading: skeleton within 100 ms and main content under 2 s on the local DB; fetch in parallel; nothing stays on Loading… (error plus Retry after 8 s); an empty state says why and offers the one action that fixes it (for example Draft this week), never a bare dash grid or a blank card; never show a status that contradicts the data (Planned 0 with ON TARGET, Rules OK with nothing planned, 296 / 296 with nothing logged).

One number, one owner: a week's target comes only from load_plan_weeks. Home, Week, Log, Season and the phone must show the same target for the same week.

Follows: R-16 #2021
Mock: all of docs/revamp/mocks/v3/

Scope
- Add scripts/mock_compare.py: for each screen, open the mock file and the matching local route with Playwright at 1440 and 390 px, save both screenshots side by side into docs/revamp/qa/<date>/<screen>.png, and fail if the page has a console error or any text matching Loading…, undefined, NaN, null, None, an ISO date, or a snake_case key.
- Run it for Home, Season, Status, Week, editor, Log, run drawer, Trends, Settings and the four phone tabs. Attach the output folder to the PR.
- Fix anything it finds, or list it in the PR with the reason.

Repo note: scripts/visual_check.mjs from R-16 already screenshots local routes at 1440 and 390 if Playwright is installed; it does not open the mock files or fail on Loading… / ISO / snake_case. scripts/mock_compare.py does not exist yet (new, as intended).

Depends on: #2022, #2023, #2024, #2025, #2026, #2027, #2028, #2029, #2030, #2031, #2032, #2033, #2034, #2035, #2036
```

## Posted

| ID | Title | Area | GitHub |
|---|---|---|---|
| R2-1 | Week board: draft real sessions and make the header match the board | area-training | #2022 |
| R2-2 | Session editor does not open | area-training | #2023 |
| R2-3 | One weekly target everywhere, and the load plan maths | area-season | #2024 |
| R2-4 | Season tab: remove duplicates and fix the race list, timeline and charts | area-season | #2025 |
| R2-5 | Race modal: live preview and race-day fields | area-season | #2026 |
| R2-6 | Plan settings drawer fixes | area-season | #2027 |
| R2-7 | Status tab layout and copy | area-season | #2028 |
| R2-8 | Home: today card, form, week and daily basics | area-home | #2029 |
| R2-9 | Log review card: compact, with real numbers | area-training | #2030 |
| R2-10 | Log calendar: weekly bars, planned week and race marks | area-training | #2031 |
| R2-11 | Log list: load all weeks, fill pills, explain numbers | area-training | #2032 |
| R2-12 | Run drawer: plan vs actual and cleanup | area-training | #2033 |
| R2-13 | Trends: loading, axes and empty cards | area-training | #2034 |
| R2-14 | Settings: rebuild to the mock | area-settings | #2035 |
| R2-15 | Phone app: real content on every tab | area-pwa | #2036 |
| R2-16 | Mock vs page compare script and visual QA pass | area-training | #2037 |
