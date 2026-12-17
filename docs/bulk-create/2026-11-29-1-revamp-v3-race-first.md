# perf-coach v3: race-first season

**Date:** 2026-11-29
**Sprint label:** sprint-155
**Default labels:** revamp-v3, manual (plus one area label per issue: area-season, area-training, area-home, area-pwa, area-settings)
**Status:** posted

## Context

v3 makes perf-coach race-first:
- The user enters races with a priority (A, B, C), a target time and a planned RPE.
- A season runs from the end of one A race's recovery to the next A race, and is named after it (`Osaka Marathon season`).
- The load plan (ramp, peak, A taper, B mini-taper, C train-through, blocked dates) is generated from the races plus plan settings.
- Weekly TSS targets are applied to Training.

Where things live:
- **Performance:** two sub-tabs, Season and Status.
- **Training:** Week, Log and Trends. It only runs the week it is given.
- **Home:** today.
- **Android PWA:** the week, sessions, gym mode with timers, and review. It works offline.

Mocks: `docs/revamp/mocks/v3/*.dc.html`. The mock owns the layout; the issue owns the rules and data.

**Implementation note:** issues are implemented manually in Cursor, not by Commander agents. Each issue body is the Cursor prompt. The `manual` label marks them as hand-implemented; Commander only dispatches tickets passed to it explicitly, so do not include them in a dispatch call.

These issues supersede the not-yet-implemented parts of the earlier prompts `cursor-fix-performance-v3-followups.md` (sections 3–4), `cursor-fix-season-road.md`, `cursor-feat-plan-setup-wizard.md` and `cursor-fix-training-plan-layout.md`.

**Conventions:**
- One owner per number (full table on `docs/revamp/mocks/v3/Main.dc.html`): races and weekly targets: Season; sessions: Training › Week; type, RPE and notes: Log; axis scores: Status. Other screens read these; they never recompute them.
- Dates `15 Nov` style, never ISO in the UI. Distances use one decimal for 21.1 and 42.2.
- Secondary buttons 40 px tall, icon buttons 36 px.
- No double-quote characters inside issue bodies.

**Names checked against the repo (`develop`, 493b060d) before posting** (a Repo note line is added in the issue body where reality differs):
- All named frontend files exist, including `v2-settings-legacy.js`, `v2-settings-plan.js`, `v2-settings-rules.js`, `v2-settings-sections.js` and `m/*.js` (body, gym, gym-swap, shell, status, store, sync, timer, today, tss).
- All named backend services exist. `race_tss_estimate.py` and `season.py` do not exist yet (new, as intended). `load_plan.py` already exists (legacy `compute_load_plan`), and `revamp_load_plan.py` already persists weekly targets in `load_plan_week_snapshots`: noted in V3-3.
- `Race` has `priority` (NOT NULL, default A), `race_type` (race or checkpoint), `goal_time_seconds`, `role`, `tss_if_override`; `RacePrediction` exists. `race_day_tss.py` already computes race-day TSS: noted in V3-1.
- The shared race badge helper already exists (`AppCommon.racePriorityBadge` in `frontend/js/lib/app-common.js`); no long_run → CP rule exists in `prBadge` or `v2-season-road.js`: noted in V3-1.
- Training › Week is `/v2/training/plan`; plan settings are `/v2/settings/plan`: noted in V3-3, V3-4, V3-11.
- V3-14: `zones` reader corrected to `intensity_distribution`.
- The v3 mocks are present in the working tree but untracked (not committed to `develop`).

## Prompts

```
Title: [V3-1] Races: priority, planned RPE and race TSS estimate (one source)

Mock
docs/revamp/mocks/v3/Season.dc.html (race cards) and RaceEdit.dc.html.

Scope
- Race gets planned_rpe (int 1-10, nullable; alembic migration). Defaults when null: A marathon 8, A or B half 9, C 6.
- New service race_tss_estimate.py: estimate_race_tss(race, status_estimate_sec) = hours x IF^2 x 100.
  - IF from planned RPE: 5 = 0.72, 6 = 0.76, 7 = 0.80, 8 = 0.80 for 42.2 km else 0.84, 9 = 0.90, 10 = 0.95.
  - Time = target time when RPE is 7 or lower, else the all-out estimate from race_finish_estimate.
  - Once the race is done, return the real workout TSS instead.
- Race badge helper shared by every screen: the letter is the priority (A/B/C), coloured A navy, B amber, C teal. CP only when race_type is checkpoint with no priority. Remove the long_run → CP rule in prBadge and v2-season-road.js.
- Race list payload per race: priority, planned_rpe, target_sec, status_estimate_sec (A and B only; null for C), race_tss_estimate, done result.

Acceptance criteria
- Pytest: Adda Half C, 2:06:00, RPE 6 → about 121 TSS. Bangsaen21 B, RPE 9, estimate 1:58:20 → about 160. Osaka A, RPE 8, estimate 4:27:54 → about 286.
- Pytest: a done race returns its real TSS.
- A C race with role long_run renders badge C everywhere (JS test).
- C races carry no status estimate in the payload.

Repo note: race-day TSS already exists in backend/services/race_day_tss.py (compute_race_day_tss, logged_race_tss, distance-based IF with Race.tss_if_override), so fold it into race_tss_estimate.py to keep one source; the target time column is Race.goal_time_seconds and the all-out estimate is estimate_race_finish; the shared badge helper already exists as AppCommon.racePriorityBadge (raceBadgeKind) in frontend/js/lib/app-common.js and prBadge delegates to it; no long_run → CP rule exists in prBadge or v2-season-road.js today, and Race.priority is NOT NULL (default A).

Depends on: none
---
Title: [V3-2] Season model: cut seasons at A races and name them

Mock
docs/revamp/mocks/v3/Season.dc.html (section 2, How the season is cut).

Scope
- New service season.py:
  - A season starts the day after the previous A race's recovery (A recovery days from plan settings, default 14) and ends on the next A race.
  - Before the first A race, the season starts at the first logged activity of the window.
  - Name: {A race name} season (e.g. Osaka Marathon season, Bangsaen42 Marathon season).
- GET /api/season returns:
  - the current season and the neighbouring ones;
  - their races (all priorities);
  - recovery spans;
  - today's position.
- Replace the block logic in season_road.py (_prev_a_race window) with this service. Redirect the Season road page to Performance › Season.

Acceptance criteria
- Pytest, with Bangsaen42 A (15 Nov) and Osaka A (28 Feb): two seasons, recovery 16-29 Nov, Osaka Marathon season starts 30 Nov, and Adda, Bangsaen21, RAM, Pocari and Khun Dan fall inside it.
- With an extra A race added in August: three seasons; nothing breaks with zero A races (one open season).

Repo note: revamp_plan_settings has no A recovery days setting yet (it stores ramp_pct, peak_hold_weeks, taper_factors, peak_tss), so default to 14 until V3-4 adds Recovery after; the Season road page is /v2/performance/season-road (v2-season-road.html), fed by GET /api/performance/season-road via build_season_road in season_road.py.

Depends on: V3-1
---
Title: [V3-3] Load plan generator: weekly targets from races + settings, applied to Training

Mock
docs/revamp/mocks/v3/Season.dc.html (section 3) and SeasonSettings.dc.html.

Scope
- New service load_plan.py: build_load_plan(season, settings, today) returns one row per week: week_start, phase, training_tss, race_tss (from V3-1), target_tss (sum), planned_km, ctl_end.
- Phases:
  - build;
  - easier week (every Nth week, minus X%);
  - B mini-taper (N days before, minus X%);
  - recovery (after A and B races);
  - blocked dates (easy only);
  - peak;
  - A taper (weeks and % per week);
  - race week.
  - C races are train-through: their TSS replaces the week's long run or quality session, and the week total stays on the ramp.
- Ramp: start at today's CTL, never exceed the max ramp per week, reach peak CTL before the taper. Cap every week at the guardrail ceiling (1.3 x 4-week average).
- Settings come from plan settings (V3-4); defaults: peak CTL 58, ramp +4/wk, easier week every 3rd at minus 25%, A taper 3 weeks 77/61/39%, B mini-taper 5 days minus 30%.
- Apply: persist targets per week (table load_plan_weeks). Training reads only these. Re-apply after any race or settings change, with a preview diff first.
- Fix the current bugs: B race in block shows None while a B race exists; rules engine says no race plan while an A race exists.
- precompute.py rebuilds the plan after sync when today's CTL moved.

Acceptance criteria
- Pytest, with the fixture races and CTL 41 on 29 Nov: Bangsaen21 week is a mini-taper; 21 Dec and 28 Dec are recovery and blocked; peak weeks are about 440; the taper is 3 weeks; race-day TSB is about +18 (within 3).
- Every row's target_tss = training_tss + race_tss.
- No week ramps CTL more than the setting.
- GET /api/load-plan matches what Training › Week reads for the same week.

Repo note: backend/services/load_plan.py already exists (legacy pure compute_load_plan with ramp, hold, taper, deload and ACWR ceiling), and backend/services/revamp_load_plan.py already freezes weekly targets and phases in table load_plan_week_snapshots (model LoadPlanWeekSnapshot, also read by mobile_bundle.py), so build_load_plan and load_plan_weeks must take over from these to keep one owner of weekly targets; Training › Week is /v2/training/plan, and the No race plan text comes from v2-training-plan.js (rule rows), not plan_rules_engine.py.

Depends on: V3-1, V3-2
---
Title: [V3-4] Plan settings drawer (replaces Training plan settings and the wizard)

Mock
docs/revamp/mocks/v3/SeasonSettings.dc.html.

Scope
- Drawer opened from Performance › Season. Sections:
  - Your week: day roles (run, quality, long, strength, rest), hours available, strength count.
  - Load: starting CTL (read-only), peak CTL, max ramp, easier week.
  - Around races: A taper, B mini-taper, recovery after, C = train through.
  - Blocked dates: add, edit, remove.
  - Guardrails.
- Footer preview: peak week, race-day TSB, weeks changed. Apply to Training calls V3-3 apply.
- Store in revamp_plan_settings (extend it; migrate existing values).
- Remove the plan wizard and Change plan settings from Training.

Acceptance criteria
- Changing peak CTL or taper updates the preview without saving; Apply persists and Training › Week shows the new target.
- A blocked range is honoured by the generator (pytest via V3-3).
- No settings UI is left on Training.

Repo note: Change plan settings on /v2/training/plan links to the separate page /v2/settings/plan (v2-settings-plan.js, with v2-settings-rules.js), and the wizard is v2-plan-wizard.js opened by /v2/training/plan?setup=1; revamp_plan_settings.py stores ramp_pct, peak_hold_weeks, taper_factors and peak_tss today.

Depends on: V3-3
---
Title: [V3-5] Performance › Season page

Mock
docs/revamp/mocks/v3/Season.dc.html.

Scope
- Performance gets sub-tabs Season and Status. Season is the default.
- Layout: races column about 20% on the left, everything else about 80% on the right. They stack below 1100 px.
- Race cards (three lines):
  - priority badge, name, RPE chip;
  - date, distance, role;
  - target time big on the left. On the right: Est + TSS on one line for A and B; TSS only for C; result + real TSS when done.
  - Click opens the race modal (V3-6). + Add opens it empty.
- Under the race list: the race TSS explanation card and the four-halves style warning when 3+ races fall within 7 weeks.
- Season cut timeline (V3-2): named seasons, recovery, race dots by priority, today.
- Load plan chart (V3-3): weekly bars coloured by phase, race TSS stacked in lime, CTL line, phase bands, race markers. Calibrate controls under the chart open the settings drawer (V3-4) or adjust in place.
- Weeks table, then the projections section (existing estimate chart and chain).

Acceptance criteria
- Every number comes from V3-1, V3-2 and V3-3 payloads (no client maths beyond layout).
- C cards never show an estimate.
- Matches the mock at 1440 px; the race column stacks above the plan at 390 px.

Depends on: V3-3, V3-4
---
Title: [V3-6] Add / edit race modal with plan preview

Mock
docs/revamp/mocks/v3/RaceEdit.dc.html.

Scope
- Fields: name, date, distance chips (5K, 10K, 21.1, 42.2, other), priority cards (A season target, B tune-up, C train through), target time with pace, planned RPE 1-10, notes.
- Read-only: the Status estimate and its gap for A and B.
- After race day: chip time, plus auto-match of a synced run on that date.
- Side panel What this changes: race TSS, the affected week's target before → after, taper dates, recalibrates yes/no, A-race TSB before → after. Uses V3-3 in preview mode.
- Footer: Delete (confirm), Cancel, Save and update plan.
- Same modal from Season race cards, the Log calendar race blocks, and Home race rows.

Acceptance criteria
- Changing priority or RPE updates the preview within 300 ms (debounced) without saving.
- Save reapplies the plan and refreshes Season, Week and Home.
- Delete of a calibrating race warns that the projection will recalibrate.

Depends on: V3-5
---
Title: [V3-7] Performance › Status sub-tab

Mock
docs/revamp/mocks/v3/Status.dc.html.

Scope
- Header strip: A race, days, goal, estimate, gap chip, Season link.
- Status card: radar (click a point or pill to select) and the details panel (score, 28-day change, 12-week history, breakdown, next step, anchors) for all 7 axes, as in the earlier v3 follow-up prompt.
- What to work on card: one focus block (with in this week's plan when Week has it), plus a Not counted yet list (0-6 rows), or All 7 axes are measured and fresh.
- Bottom row: Strength anchors (best set, when, next target) and A-race readiness (5 items, no toilet plan).
- Races and projections are not on Status (they live in Season).

Acceptance criteria
- Scores equal score_reader for every axis.
- Works with 0, 3 and 6 flagged axes.
- Readiness is hidden without an A race.
- Matches the mock at 1440 px.

Depends on: V3-5
---
Title: [V3-8] Training › Log: review card for the latest session

Mock
docs/revamp/mocks/v3/TrainingLog.dc.html (Ready to review card).

Scope
- The top of Log is the newest synced session without RPE or notes:
  - title, metrics, TSS with share of the week;
  - against the plan (planned name and TSS, delta chip);
  - reps at target (from laps when the session has reps);
  - a fitness signal one-liner (moved axes, link to details).
- Right side: type buttons (Easy, Long, Tempo, Intervals, Race), an RPE 1-10 grid, notes, Done · next to review, Open details.
- To review counter and filter chip (sessions missing RPE in the last 14 days).
- Saving uses PATCH run_subtype, session_effort and remarks. Strength RPE recomputes TSS when the method is effort_time.

Acceptance criteria
- After a sync, the newest unreviewed session shows. Done moves to the next one, or hides the card when none are left.
- Type and RPE written here show in the list, the drawer and the PWA.
- Pytest for the strength TSS recompute.

Repo note: the PATCH route is PATCH /api/workouts/{workout_id} (WorkoutPatch in backend/main.py), and the effort_time method lives in backend/services/strength_tss.py.

Depends on: none
---
Title: [V3-9] Log calendar with weekly volume in the week column

Mock
docs/revamp/mocks/v3/TrainingLog.dc.html (calendar card).

Scope
- One month view with previous / next / Today.
- Day cells list each session: type label, name, TSS and km. Colours: run, quality, strength / plyo / mobility, race.
- Future days show planned sessions dashed, from Training › Week. Planned races show as dashed lime blocks with priority, RPE and estimated TSS.
- Week column (about 300 px), on one shared scale for the month:
  - TSS bar stacked by kind (run, lift, race) with a target tick;
  - km bar with its own target tick;
  - the numbers (TSS / target, km / target) and a status (on target, minus N, A race week, recovery).
- Week targets from load_plan_weeks (V3-3). The planned km target is the sum of planned sessions' distance.
- Remove the separate weekly volume card from Log; Trends keeps the long history.
- Clicking a day opens the session; clicking a week scrolls the list.

Acceptance criteria
- Bars use one scale per month; targets match Training › Week.
- Planned races appear on their date.
- The current week is outlined.
- Matches the mock at 1440 px; at 390 px the calendar becomes a week list with the same bars.

Depends on: V3-3
---
Title: [V3-10] Log list: every session, Season targets on week bars

Mock
docs/revamp/mocks/v3/TrainingLog.dc.html (list).

Scope
- Filters: All, Runs, Strength, To review, Missed; search.
- Week bars: TSS, km, % of target with the phase name (from V3-3).
- Rows: date, name (to review chip), metrics, type and RPE pills (the compact dropdown design), TSS with share.
- Show every session; remove the 1 more sessions this week collapse.

Acceptance criteria
- No session is hidden.
- Week targets equal Training › Week.
- Pills save in place without a re-render.

Depends on: V3-8
---
Title: [V3-11] Training › Week: sessions only, target from Season

Mock
docs/revamp/mocks/v3/TrainingWeek.dc.html.

Scope
- Week header:
  - week range and phase;
  - target (read-only, from Season), planned, done;
  - a bar with a target tick;
  - rule chips (hard days 48 h apart, long run share, strength count, next race note).
- 7 day columns: planned and done sessions together. A done session replaces its plan card with a tick and real TSS; unplanned ones are added. Drag to move, + per day.
- Fill the week (existing suggestions, using the new target).
- Next week preview, drafted from the phase.
- Remove from Training: the load plan chart, ramp / peak / taper settings, the plan wizard and Road to Osaka.
- Fix: logged sessions currently don't show on the week board.

Acceptance criteria
- This week's logged sessions appear on their days.
- The target equals load_plan_weeks.
- No load plan or settings UI remains in Training.
- Matches the mock at 1440 px.

Repo note: Training › Week is the /v2/training/plan page (v2-training-plan.js with v2-plan-week-board.js); there is no separate Week route.

Depends on: V3-3
---
Title: [V3-12] Planned session editor with blocks

Mock
docs/revamp/mocks/v3/SessionEditor.dc.html.

Scope
- Drawer (860 px; full-screen sheet at 600 px and below):
  - chips, day context, name;
  - tiles (session, day, week vs target);
  - rule rows;
  - kind tabs; day, time and length; target RPE.
- Blocks: straight, superset (rounds, rest), EMOM (minutes, odd / even), 40/20 (rounds), hold (sets, rest), circuit.
  - Each block lists exercises with steppers for sets, reps, kg or seconds.
  - Drag handles; + Exercise; + Add block.
  - Form and JSON views edit one draft.
- Library search over the cached library. Blocked items are greyed with the reason; each result shows +delta → new week total.
- TSS panel: from blocks vs RPE x time, showing whether they agree.
- Store blocks in the session JSON (sections with type and params), so the PWA (V3-17) reads the same structure.
- Performance: no per-exercise rules evaluation. Open with a skeleton under 100 ms; the context route makes at most 15 queries.

Acceptance criteria
- Round-trip: save and reopen keeps every block and param (pytest).
- Week tiles update as you edit.
- The query-budget test passes.
- Old sessions without blocks open as one straight block.

Depends on: V3-11
---
Title: [V3-13] Session detail drawer (run)

Mock
docs/revamp/mocks/v3/RunDetail.dc.html.

Scope
- Header: close, newer / older with a counter, Edit, Consult. Title, date, phase, source chips.
- Type and RPE pills, notes, then tiles (distance, time, pace, TSS).
- Against the plan: planned description, rep table (pace, power, HR, time, on / fast / slow), and one sentence explaining the TSS delta.
- Fitness signal: 7 axes with reasons in tooltips, from session_axis_signal.
- Load and intensity tiles, time in power zones, per-km splits chart.

Acceptance criteria
- Reps are detected from laps for interval and tempo sessions; non-rep runs hide the rep table.
- The signal follows the existing session-signal rules (no number that contradicts its reason).
- Matches the mock.

Depends on: V3-8
---
Title: [V3-14] Training › Trends page

Mock
docs/revamp/mocks/v3/Trends.dc.html.

Scope
- Range chips: 8 wk, 16 wk, this season, 1 yr.
- Fitness, fatigue and freshness lines with the planned fitness line from V3-3, A race markers and the freshness band.
- Weekly volume by kind (easy, quality, long, race, strength), with planned weeks dashed; toggle TSS, km, hours.
- Intensity split (power or HR) for the last 4 weeks, with a note when easy is under 80%.
- Long run per week against the A-race long-run requirement.
- Strength sessions per week; run-type counts (from run_subtype).

Acceptance criteria
- All series come from existing readers (training_load, weekly_rollup, intensity_distribution, run_subtype); no new calculations in JS.
- Planned values come from load_plan_weeks.

Repo note: there is no zones reader; time in zones comes from backend/services/intensity_distribution.py (bounds in zone_constants.py), and run_subtype is a column on Workout.

Depends on: V3-3
---
Title: [V3-15] Home: today, this week, races

Mock
docs/revamp/mocks/v3/Home.dc.html.

Scope
- Today card:
  - planned session, or done + Review it (links to the Log review);
  - tomorrow line with the phase change.
- Form: CTL, ATL and TSB with one sentence.
- This week strip: planned and done per day vs target, with Plan next week.
- Races: the next three of any priority with days left, a C / B / A note, and the estimate for A and B.
- Daily basics (compact); a Focus one-liner linking to Status.
- Remove from Home: the radar, recent sessions, long-run ladder and road chart.
- Fix: Next race skips earlier B and C races.

Acceptance criteria
- Next races are ordered by date across priorities.
- Week numbers equal Training › Week.
- Matches the mock.

Depends on: V3-3, V3-8
---
Title: [V3-16] PWA: bottom bar and offline Week screen

Mock
docs/revamp/mocks/v3/Android.dc.html (screen 1).

Scope
- Bottom bar: Week, Gym, Log, Body (replaces the current nav). Week is the start screen.
- The bundle includes this week and next week with every session's blocks (V3-12 structure). An offline chip shows waiting outbox changes.
- Moving a session to another day works offline and syncs as one op.

Acceptance criteria
- In airplane mode, the app opens to the week, shows all sessions and allows a move.
- On reconnect the move syncs once (idempotent mutation id).

Depends on: V3-12
---
Title: [V3-17] PWA: session by blocks, gym sets and timers

Mock
docs/revamp/mocks/v3/Android.dc.html (screens 2-4).

Scope
- Session screen: blocks with their exercises and targets; Start keeps the screen on (Wake Lock).
- Set logging: big kg and reps steppers, last time's numbers, round progress, a Done button that advances (A1 → A2 → rest → next round), and a rest cue.
- Timer screen for EMOM (minute ring, odd / even task), 40/20 (work / rest), and hold (count-down with 3-2-1). Timestamp-based so it stays right when the phone locks.
- All set results are queued offline and posted as one workout on finish.

Acceptance criteria
- A full Strength A session can be logged in airplane mode and syncs into one workout with every set.
- Timers stay within 1 s after a 60 s lock (JS test with a mocked clock).

Depends on: V3-16
---
Title: [V3-18] PWA: review sheet after a session

Mock
docs/revamp/mocks/v3/Android.dc.html (screen 5).

Scope
- Bottom sheet after finishing a gym session or opening a synced run (Hermes deep link):
  - type buttons (Easy, Long, Tempo, Intervals, Race, Strength);
  - RPE grid 1-10;
  - notes;
  - Save, which syncs later if offline.
- Writes the same fields as the desktop review (V3-8).

Acceptance criteria
- Saved offline, it appears on desktop after sync.
- A second edit on the same session wins by timestamp.

Depends on: V3-8, V3-16
---
Title: [V3-19] Settings page

Mock
docs/revamp/mocks/v3/Settings.dc.html.

Scope
- Left nav: Connections, Profile, Zones, Phone app, Data.
- Connections: Strava, Stryd and Hermes, each with last sync, a status chip (connected or needs attention) and an action (Reconnect, Sync now, Edit). Strava shows needs attention when the last sync is over 48 h old.
- Profile and zones: weight trend and CP (read-only, with stale chip); max HR, Zone 2 ceiling, Zone 2 target.
- Phone app: install QR, offline status with the last bundle time, paired devices.
- Data: rebuild race predictions, recompute scores, export CSV.

Acceptance criteria
- Stale Strava shows needs attention.
- Reconnect runs the OAuth flow.
- Editing zones updates the next bundle and Trends.

Depends on: none
---
Title: [V3-20] Cleanup: old pages, routes and duplicate widgets

Scope
- Redirect Season road to Performance › Season. Remove v2-season-road.js once V3-2 and V3-5 ship.
- Remove from Training plan: the load plan chart, the wizard, and plan settings UI and routes that V3-4 replaced.
- Remove the Home radar and recent sessions; remove the separate weekly volume card from Log.
- Update docs/revamp README with the v3 page map from Main.dc.html.

Acceptance criteria
- No dead links (crawl test on all v2 pages).
- No JS module is loaded by no page.
- Contract tests pass.

Depends on: V3-5, V3-9, V3-11, V3-15
```

## Posted issues

| ID | Title | Area | Issue |
|---|---|---|---|
| V3-1 | Races: priority, planned RPE and race TSS estimate (one source) | area-season | #1985 |
| V3-2 | Season model: cut seasons at A races and name them | area-season | #1986 |
| V3-3 | Load plan generator: weekly targets from races + settings, applied to Training | area-season | #1987 |
| V3-4 | Plan settings drawer (replaces Training plan settings and the wizard) | area-season | #1988 |
| V3-5 | Performance › Season page | area-season | #1989 |
| V3-6 | Add / edit race modal with plan preview | area-season | #1990 |
| V3-7 | Performance › Status sub-tab | area-season | #1991 |
| V3-8 | Training › Log: review card for the latest session | area-training | #1992 |
| V3-9 | Log calendar with weekly volume in the week column | area-training | #1993 |
| V3-10 | Log list: every session, Season targets on week bars | area-training | #1994 |
| V3-11 | Training › Week: sessions only, target from Season | area-training | #1995 |
| V3-12 | Planned session editor with blocks | area-training | #1996 |
| V3-13 | Session detail drawer (run) | area-training | #1997 |
| V3-14 | Training › Trends page | area-training | #1998 |
| V3-15 | Home: today, this week, races | area-home | #1999 |
| V3-16 | PWA: bottom bar and offline Week screen | area-pwa | #2000 |
| V3-17 | PWA: session by blocks, gym sets and timers | area-pwa | #2001 |
| V3-18 | PWA: review sheet after a session | area-pwa | #2002 |
| V3-19 | Settings page | area-settings | #2003 |
| V3-20 | Cleanup: old pages, routes and duplicate widgets | area-training | #2004 |
