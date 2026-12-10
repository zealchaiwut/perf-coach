# perf-coach sprint G: week board, one session drawer, strength sessions

**Date:** 2026-12-10
**Sprint label:** sprint-165
**Default labels:** revamp-v3, sprint-g-week, plus one area label per issue (area-training; area-pwa on G-11). P0 on G-1, G-2, G-3, G-6. GitHub already has P0 (case-insensitive), so that label is used. The manual label is not used, so dispatch can run these tickets.
**Status:** posted (#2097 to #2109)

## Context

This sprint rebuilds how a week and its sessions are shown and edited.

1. **Week board (Training › Week).**
   - Done sessions sit on the day they were done.
   - The board shows done, partial, moved, missed, instead-of, planned, draft and race states.
   - Every card can be clicked. Planned and draft cards can be dragged.
2. **One session drawer.** The same component is used from the Week board, the Log calendar and the Log list. It is built from today's run drawer and keeps every section that drawer has. Week planned sessions show a lighter version of the same drawer.
3. **One session JSON schema** for planned sessions, logged sessions, templates and the phone. Strength sessions are made of sections (warm-up, straight sets, superset, interval such as 40/20, EMOM, circuit, cool-down) with exercises and sets. Runs are made of sections (warm-up, main, cool-down) with targets.
4. **Strength.**
   - Breakdown view: identical sets grouped into one chip; under-plan sets in orange.
   - Editor: JSON first (60%), with section cards (40%) showing exercise names only.
   - The phone Gym tab runs the same sections.
5. **Runs.** The drawer shows sections only (plan vs done summary per section). Per-rep detail stays in Laps and Effort.
6. **Compact fitness signal.** Two rows: the 7 axes as End, Spd, Eco, Str, Mob, Pow, Dur, then score and change, with the reason in a tooltip.

Names checked against origin/develop (0b10d216). A Repo note line is added where a named file, route or table is needed. One difference: the existing exercise validator is POST /api/sessions/validate-exercises; G-1 names the new schema 2 route POST /api/sessions/validate as written. No [F-n] issues exist in the repo, so there was nothing to supersede or link.

## Prompts

### G-1 (p0) — #2097

```
Title: [G-1] One session JSON schema for plan, log, template and phone

Area: backend
Mock: docs/revamp/mocks/v3/StrengthEditor.dc.html (schema at the bottom), docs/revamp/mocks/v3/SessionDrawer.dc.html
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board StrengthEditor (schema at the bottom), SessionDrawer. The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: none
Repo note: on develop the exercise validator is validate_session_exercises in backend/services/session_exercises.py, exposed as POST /api/sessions/validate-exercises; strength saves go through backend/services/session_strength_save.py. Planned sessions store their JSON in planned_sessions.structure, logged strength in workout_exercises rows, templates in workout_templates.exercises.

Scope
Schema
- Planned sessions, logged workouts, workout templates and the phone bundle all use one JSON structure, versioned as schema_version 2.
- Session: kind (run, strength, plyo, mobility), sections[], notes, target_rpe, duration_minutes (derived if missing), target_tss (derived if missing).
- Section:
  - type: warmup, straight, superset, interval, emom, circuit, cooldown, run_main;
  - name: free text chosen by the user (Heavy, Superset A, 40/20);
  - params: minutes, rounds, rest_s, work_s, plus pace_target or power_target for runs;
  - exercises[] for strength sections.
- Exercise: name (library id when picked from the library, otherwise free text), sets[], notes.
- Set: reps or time_s, kg (optional), side (each, optional), rpe (optional).
- Logged values on the same set: done_reps, done_kg, done_time_s, done_at.
- Run sections carry targets (duration or distance, pace or power, HR cap) and, when done, a summary: elapsed time, distance, average pace, average HR, average power.
Validation
- POST /api/sessions/validate returns ok, or errors with JSON path and line number, plus derived duration and TSS.
- TSS estimate:
  - strength = duration × RPE factor;
  - run = the existing pace or power method;
  - no session estimates 0 unless it is mobility.
Migration
- Convert existing planned_sessions.structure, workout_exercises rows and workout_templates.exercises to schema 2.
- Keep the old columns read-only for one release.
- Strength workouts with only notes get sections: [] and keep their notes.
- Write a migration report: rows converted, rows skipped, with reasons.

Acceptance
- The JSON in StrengthEditor.dc.html validates and round-trips unchanged.
- Every existing planned session and logged workout of the last 12 weeks converts. The report lists any that didn't.
- Tests for each section type and for derived TSS.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-2 (p0) — #2098

```
Title: [G-2] Plan vs done: done, partial, moved, instead-of and missed

Area: backend
Mock: docs/revamp/mocks/v3/WeekScenarios.dc.html
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board WeekScenarios. The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2097
Repo note: plan matching lives in backend/services/plan_matching.py (with plan_match_apply.py and plan_match_payload.py); the week data comes from week_view in backend/services/week_view.py and from backend/services/revamp_week_board.py, served by GET /api/plan/revamp-week.

Scope
Placement and moved
- A done session is always placed on its own date (workout_date, Bangkok). Never on the plan's date.
- When it counts for a plan from another day, the plan's day keeps a ghost entry: done Wed →.
Status per matched pair, from the share of planned work done
- The share comes from duration, or distance for distance-based runs, or sets for strength.
- 80% or more: done.
- 30–79%: partial, with the percentage.
- Under 30%: the session is unplanned and the plan stays open.
Instead-of
- A different type done on the plan's day (for example, tempo on a long-run day) is marked instead_of.
- The plan counts as replaced, not missed.
Missed
- A planned day that has ended (23:59 Bangkok) with nothing counted is missed. Never a rest day.
Section summaries
- Runs: split the done run's laps or stream by the plan's section durations, in order, and return per section: elapsed, distance, average pace, average HR, and whether it is under plan.
- Strength: compare each logged set with its planned set and return under_plan when reps or kg are lower.
- API: week_view returns for each day the cards with state, the ghost entries and the section summaries.

Acceptance
- The five cases in WeekScenarios.dc.html come out with the states shown.
- On Thu 10 Dec 2026 the Afternoon Run sits on Thu.
- Tests for each threshold, moved, instead-of, missed at midnight, and no missed rest days.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-3 (p0) — #2099

```
Title: [G-3] Session card component: one card for the week board, Log calendar and phone

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/TrainingWeekStates.dc.html (section 1)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board TrainingWeekStates (section 1). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2098
Repo note: the Week board renders in frontend/js/v2-plan-week-board.js, the Log calendar in frontend/js/v2-training-log.js, and the phone shell is frontend/pages/m-shell.html with frontend/js/m/.

Scope
- One card component, used by the Week board, the Log calendar and the phone Week tab.
- States:
  - done: green left edge;
  - partial: orange edge, percentage chip and progress bar;
  - planned: solid border;
  - draft: dashed border, with Keep, Edit and discard;
  - race: lime, fixed;
  - missed: with Log it, Move and Skip;
  - skipped: shown only when Show skipped is on;
  - empty day: Free day or Nothing done, never Rest day.
- Contents:
  - type chip, name, one mono line of duration · distance · TSS;
  - one small note line (counts for… · moved from…, instead of…, planned: …);
  - the source at the top right (Coach, Mine, Strava, Stryd, as icon and label) with a tooltip.
- Every card is a button that opens the session drawer (G-6 (#2102)), including coach and draft cards on the Log calendar, which today don't respond to clicks.
- Ghost entries render as a faint dashed box.
- Delete the old card renderers in the Week board and the Log calendar.

Acceptance
- Every state in TrainingWeekStates.dc.html renders from real data.
- Clicking any card in the Week board or the Log calendar opens the drawer.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-4 — #2100

```
Title: [G-4] Training › Week v2: header card, toolbar, board and next week

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/TrainingWeekV2.dc.html
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board TrainingWeekV2. The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2099
Repo note: the Training Plan page is frontend/pages/v2-training-plan.html with frontend/js/v2-training-plan.js and frontend/js/v2-plan-week-board.js.

Scope
Header card
- Previous and next buttons with the week dates and phase.
- Four numbers: Done, Still ahead (planned + drafts), Race, Week target (with from Season ›).
- One bar: done solid, drafts striped, target tick (race not included), with a one-line legend.
- Rules as small ticks or warnings on the same row.
Toolbar
- Show skipped, + Add session, Draft the rest of the week (this replaces both Redraft and Suggest sessions), and More ▾ for Import coach week and Export.
Board
- 7 day columns using G-3 (#2099) cards.
- Today outlined. Past days greyed.
- A legend row under the board.
Next week
- Read-only draft cards (dashed), the target and race, and Open week ›.
- Delete the old target card, the separate rules row and the duplicate buttons.

Acceptance
- On Thu 10 Dec the header reads Done 107 · Still ahead (with the Sat draft) · Race 121 · Target 196.
- The board matches the Log calendar day by day.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-5 — #2101

```
Title: [G-5] Drag a planned or draft session to another day; card menu

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend + backend
Mock: docs/revamp/mocks/v3/WeekClick.dc.html (B), docs/revamp/mocks/v3/TrainingWeekStates.dc.html (sections 2 and 3)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board WeekClick (B), TrainingWeekStates (sections 2 and 3). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2099, #2100
Repo note: the Week board is frontend/js/v2-plan-week-board.js; the board data is GET /api/plan/revamp-week.

Scope
Drag
- Planned and draft cards are draggable. Done cards and races are not.
- While dragging:
  - the source day keeps a faint ghost;
  - valid days light up;
  - race days refuse the drop;
  - the target day shows its total before the drop (day total 15 → 47 TSS).
- The drop saves the new date and keeps the card's state (a draft stays a draft).
- Toast: Moved Sharpener to Fri 18 Dec · Undo, for 8 s.
- On touch: long-press, then drag.
Card menu
- A ⋯ on hover, or long-press on touch, with Open, Edit, Move to… (day picker for this week and next), Duplicate, Skip… and Delete.
- Drafts show Keep and Discard instead of Skip and Delete.
- Done cards show Open, Change type and RPE, Unlink from plan.
Keyboard
- Focus a card, press M to open Move to…, then arrows and Enter.

Acceptance
- Drag Sharpener from Wed to Fri, and the Week header and Log calendar update without a reload.
- Undo restores it.
- Dropping on a race day is refused.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-6 (p0) — #2102

```
Title: [G-6] One session drawer for Week and Log, built from today's run drawer

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/SessionDrawer.dc.html, docs/revamp/mocks/v3/WeekClick.dc.html (A)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board SessionDrawer, WeekClick (A). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2098, #2099
Repo note: today's drawers are frontend/js/v2-run-drawer.js (with frontend/js/lib/run-detail-view.js) and frontend/js/v2-strength-drawer.js; the Log opens them from frontend/js/v2-training-log.js.

Scope
Component
- One drawer component replaces the run detail drawer, the strength detail drawer and the Week quick drawer.
- Parts are shown or hidden by context, following the table at the bottom of SessionDrawer.dc.html.
Header
- Close, the pager (23 of 28, Log only), and icon buttons for Consult (chat bubble) and Camera, each with a tooltip and aria-label.
Summary
- Type and source chips, title (editable with the pencil), date and start time.
- Type and RPE as dropdown pills (Log only).
- Three tiles:
  - planned: day, duration and TSS, editable in place;
  - done run: distance ring, duration, average pace;
  - done strength: time, sets, TSS.
Plan line
- Planned: coach note.
- Done: Counts for … · moved from … · unlink, plus Match another plan….
Sections
- The G-7 (#2103) run sections or the G-8 (#2104) strength sections.
Fitness signal
- The G-9 (#2105) compact table (Log only).
Run details
- Keep every section of today's run drawer, in today's order, unchanged in content:
  - Load and intensity (the full 3 × 3 grid with the TSS method dropdown);
  - Effort;
  - Laps (1 km / Manual, Pace / Power and Cad · Len toggles, Zone 2 outlines, the lap table with the best lap highlighted);
  - Efficiency snapshot;
  - Route;
  - every section below Route.
Strength details
- Volume, and Last 3 times per lift.
Footer, pinned to the bottom
- Planned: Skip…, Delete, Edit, Done.
- Done: More, Edit.
Spacing
- 24 px inner padding (16 px under 640 px).
- Nothing touches the edges.
- No empty band under the footer.
Week quick drawer
- Opens over the board with a scrim, and the clicked card outlined.
- Done saves edits made in place.

Acceptance
- Opening the Afternoon Run from the Log shows every section that the old drawer showed, plus the plan line and the sections.
- Opening Sharpener from the Week shows the planned version.
- Opening Strength A from either shows the strength version.
- Screenshots of all three at 1440 and 390 px.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-7 — #2103

```
Title: [G-7] Run sections in the drawer: plan vs done per section, no per-rep rows

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/SessionDrawer.dc.html (Sections · plan vs done)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board SessionDrawer (Sections · plan vs done). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2098, #2102

Scope
- One card per run section (Warm-up, Main, Cool-down).
- The header line holds the section name and the plan target (for example, Main · 6 × 2 min · plan @ 5:20 /km).
- Done runs:
  - one row, Done, with a single summary chip: elapsed · distance · average pace · average HR;
  - green when within plan, orange when under plan.
- Planned runs: the card header only.
- No per-rep or per-lap rows. A grey line under the heading says Per-rep detail lives in Laps and Effort below.
- Section summaries come from G-2 (#2098).

Acceptance
- The Afternoon Run of 10 Dec shows three section cards with one summary each.
- Sharpener 4 × 400 m shows three header-only cards.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-8 — #2104

```
Title: [G-8] Strength breakdown: sections with grouped set chips on the right

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/StrengthSession.dc.html, docs/revamp/mocks/v3/SessionDrawer.dc.html (strength)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board StrengthSession, SessionDrawer (strength). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2097, #2102
Repo note: today's strength drawer is frontend/js/v2-strength-drawer.js; the standalone strength page is frontend/pages/strength-view.html with frontend/js/strength-view.js.

Scope
Section cards
- Badge for the type (WARM-UP, STRAIGHT SETS, SUPERSET, INTERVAL, COOL-DOWN), the user's section name, and one meta item on the right (6 min, rest 2:00, 3 rounds, 6 rounds).
Exercise rows
- One line per exercise: label (1, 2 or A1, A2 or B1, B2), name, and the set chips right-aligned on the same line.
- Identical consecutive sets merge into one chip: 3 × 8 /side @ 16 kg.
- A set that differs gets its own chip: Back squat shows 3 × 5 @ 70 kg and 4 @ 70 kg.
Chip colours
- Planned: grey.
- Done as planned: green.
- Under plan: orange.
- Legend at the top right of the Sections heading.
- Interval exercises show the work time (3 × 40 s). Stretches show time per side.
Tiles
- Time, Volume (kg), Sets (done / planned), RPE, TSS, each with the plan value under it.
Below the sections
- The G-9 (#2105) fitness signal.
- Last 3 times for the anchor lift.

Acceptance
- Strength A · lower renders exactly as StrengthSession.dc.html, from a logged session with one short set in Back squat and one in Heavy calf raise.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-9 — #2105

```
Title: [G-9] Compact fitness signal table

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/SessionDrawer.dc.html (Fitness signal in both drawers)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board SessionDrawer (Fitness signal in both drawers). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: none
Repo note: the current fitness signal rows render in frontend/js/v2-strength-drawer.js and frontend/js/lib/run-detail-view.js.

Scope
- Replace the 7-row fitness signal with a compact table.
- Row 1 headings: End, Spd, Eco, Str, Mob, Pow, Dur. The full name shows in a tooltip.
- Row 2 per axis:
  - score today, mono, 15 px;
  - under it the change: +2 in green, · for counted with no change, — for didn't count;
  - an axis that moved gets a light green background.
- Tooltip, on hover or tap: the reason, for example Back squat e1RM 82 kg, an anchor lift, or no rep at or above threshold pace.
- Title: Fitness signal · moved N of 7, with Performance › on the right.
- Used in the run and strength drawers and in StrengthSession.

Acceptance
- At 390 px the table fits on two rows without wrapping.
- Every score has a tooltip with its reason.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-10 — #2106

```
Title: [G-10] Strength editor: JSON first, section cards beside it, live sync

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/StrengthEditor.dc.html
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board StrengthEditor. The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2097, #2104
Repo note: today's editor is frontend/js/v2-session-editor.js.

Scope
Header line
- Name, editable in place.
- Day and RPE chips.
- An estimate chip (~40 min · ~34 TSS) and close.
- A check warning shows as a small dot on the day chip, with the detail on hover.
Body
- 60 : 40 columns.
- Left: JSON | Form tabs (JSON is the default), with + Section ▾ and + Exercise above the editor.
- Right: section cards in the G-8 (#2104) style showing exercise names only (no sets or loads). A superset lists A1 and A2 under it, an interval lists B1 and B2.
Live sync
- Every valid change redraws the cards.
- Clicking a card scrolls the JSON to that section and highlights it.
- Invalid JSON keeps the last valid cards, turns the affected card red with the line number, and blocks Save.
+ Section
- Inserts a snippet at the cursor: warm-up, straight, superset, interval (40/20), EMOM, circuit or cool-down.
+ Exercise
- Searches the library and inserts the exercise into the section at the cursor.
Form tab
- Edits the same JSON.
Footer
- ⋯ More (Save as template, Duplicate, Delete, JSON schema, Format), Cancel, and Save as the primary button.
- Format also runs on save.
- Under the cards: Valid · saves to the phone too, and Preview as the phone runs it ›.
Both entry points
- Used for planned sessions (from the Week drawer Edit) and logged sessions (from the Log drawer Edit).
- On a logged session, the done fields are shown read-only in the cards.

Acceptance
- Paste the mock JSON: five cards appear.
- Change superset rounds to 4: the card updates.
- Break a value: the Superset card turns red and Save is disabled.
- Save, and the Week, Log and phone all show the new sections.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-11 — #2107

```
Title: [G-11] Phone Gym tab runs the session sections and writes back sets

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Mock: docs/revamp/mocks/v3/StrengthSession.dc.html (phone)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board StrengthSession (phone). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2097, #2104
Repo note: the phone Gym tab is /m/gym, served by frontend/pages/m-shell.html with frontend/js/m/gym.js and frontend/js/m/gym-swap.js.

Scope
Header
- Section name and round (Superset A · round 2 of 3).
- A segment bar with one segment per section.
- A line with each section's state (Warm-up ✓ · Heavy ✓ · Superset · 40/20 · Cool-down).
How each section type runs
- straight: one row per set, with reps and kg fields and a tick; the rest timer starts on tick.
- superset: A1 and A2 per round, then one rest timer after the round.
- interval: a work / rest clock (40 s on, 20 s off) for the given rounds, with sound or vibration at each switch.
- emom and circuit: a round clock with the exercise list.
- warm-up and cool-down: a checklist.
Rest timer
- Big lime numbers, +15 s and Skip.
Next
- A preview card of the next section.
Saving
- Ticks write done_reps, done_kg and done_at into the session JSON.
- Works offline and syncs later.
- The desktop drawer shows the same chips (G-8 (#2104)).

Acceptance
- Log Strength A on the phone in airplane mode, reconnect: the desktop drawer shows the logged chips, including an under-plan set in orange.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-12 — #2108

```
Title: [G-12] Drawer actions for partial, moved and missed sessions

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend + backend
Mock: docs/revamp/mocks/v3/WeekScenarios.dc.html (drawers 1–3, cases 4 and 5)
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, board WeekScenarios (drawers 1–3, cases 4 and 5). The mock file in the repo is an exact copy of this board. Match it exactly.
Depends on: #2098, #2102
Repo note: plan matching and applying live in backend/services/plan_matching.py and backend/services/plan_match_apply.py.

Scope
Moved
- The plan line: Counts for Easy 35 min planned Tue 15 Dec, with the match reason (type and duration, one day later).
- Actions: Not this plan · unlink, and Match another plan….
Partial
- The section rows show plan vs done.
- Total: 35 of 60 min · 45 of 78 TSS.
- An optional Why cut short? select (tired, time, pain, weather).
- Actions: Count as done, Unlink, Keep as partial (the default).
- TSS always counts what was done.
Missed
- Three choices, each with its effect on the week shown before confirming:
  - Log it: opens the editor prefilled from the plan;
  - Move to…: a day picker showing each day's load;
  - Skip…: reason sick, travel, coach changed or other.
Instead-of
- Actions: Move the planned session to another day, or It was a separate session.
Today
- Nothing becomes missed before midnight Bangkok.

Acceptance
- Each case in WeekScenarios.dc.html can be resolved from its drawer, and the Week and Log update without a reload.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```

### G-13 — #2109

```
Title: [G-13] Sprint G visual and behaviour check

> The design is the canvas board named below (and its copy in docs/revamp/mocks/v3/). Match it exactly. Build this from the mock's structure, not on top of the old component. Delete the old markup and renderers it replaces. Before closing, attach the mock and the page side by side at 1440 px and 390 px. Every visible block in the board must exist with the same order, labels, spacing, colours and number formats. Anything left out must be listed in the PR with the reason.

Area: frontend
Design canvas: https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco, all boards in the Week and Strength rows. The mock files in docs/revamp/mocks/v3/ are exact copies.
Depends on: #2097 to #2108

Scope
Playwright tests on seeded data covering:
- the five WeekScenarios cases;
- click to drawer for each card type;
- drag and undo;
- editor live sync and invalid JSON;
- phone logging offline.
Screenshots
- Every mock in this sprint against its page, at 1440 and 390 px, saved to docs/revamp/qa/<date>/sprint-g/.
- Fail on console errors, text under 11 px, US or ISO dates, raw keys, and Loading… after 3 s.

Acceptance
- All tests pass on develop, and the screenshots are attached.

Rules
- Number formats: dates as Thu 10 Dec; times as h:mm:ss; pace as 7:56 /km; TSS as integers; no raw keys in the UI.
- Text size: no text under 11 px.
- Where this issue and the board disagree, the board wins, and the PR notes it.
```
