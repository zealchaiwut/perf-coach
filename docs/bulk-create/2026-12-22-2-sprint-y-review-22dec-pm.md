# Sprint Y: 22 Dec evening review (run session data and editor, long-run sizing, Week board readability, quality ladders v2, goal ladder v2, Season polish)

Sprint label: sprint-189. Labels for every issue: revamp-v3, sprint-y-review-22dec-pm, an area label, P0 where marked.
Sprint X is merged. No QA issue in this sprint: the owner tests it by hand.

## Rules for every issue body

- No double-quote characters.
- **Design source (top of every issue):**
  > The design is on the canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco:
  > - **21a Quality ladders v2** and **21b Goal ladder v2** (row Review 22 Dec, at the bottom). These are the exact target for the two ladder issues;
  > - 20b Training › Week v3, 20e Plan settings v2, 20f Performance › Season, 14 Plan a strength session, 15 Session drawer, for everything else.
  >
  > Repo copies are in docs/revamp/mocks/v3/ (QualityLaddersV2, GoalLadderV2, TrainingWeekV3, PlanSettingsV2, TrainingSeason, StrengthEditor, SessionDrawer). Use the app's design system for every new element: card, label, chip, stepper, button and banner classes, type scale, and colours (navy #0b1530, lime #e4ff52, Classic Blue #0F4C81, teal-blue #3A8FB7, amber for warnings). No browser-default buttons, lists or form controls. Post a screenshot next to the board in every pull request.
- **Works for every user (top of every issue):**
  > Every value comes from that user's settings, profile or data. The owner's account is test data only.
- **One owner per number.** No pace, power, km, TSS or ladder maths in JS. Never copy a formula; import the owner. Update docs/revamp/specs/drafting-v2-spec.md when a rule changes.
- **Real-data check on UAT** with the owner's account:
  - the week of 21–27 Dec 2026 (recovery 1 day after Bangsaen21, Travel on Sun 27);
  - the session Wed 16 Dec Intervals 8 × 2 mins x Incline 3%;
  - the goal race Osaka Marathon (goal 4:30, pace 6:24/km);
  - the races list.

## Context

Found on the evening of 22 Dec after sprint X:
- **The session editor's Form doesn't match the JSON for run sessions.**
  - The drafted tempo's main section is type run_main in JSON, but the Form shows it as WARM-UP with only Minutes.
  - The section chip says STRAIGHT SETS (a strength type).
  - The JSON repeats the same values twice: params (minutes, distance_km, pace_target, power_target) and target (km, pace min / mid / max, zone, power min / mid / max, pace_text, power_text).
- **Editor header controls have different sizes** (the date, the RPE and the ~45 min · ~50 TSS chip).
- **Week board:**
  - the bars text reads 0 done · 0 planned · 27.1 draft / 22 km, which is hard to read;
  - the check line is one long run-on line;
  - the draft notes are a plain line of text;
  - the Travel · no training tag can't be clicked;
  - the kind / detail pills are still duplicated (Strength + STRENGTH, Tempo + THRESHOLD T1, Easy + EASY, Long + LONG, Plyo + PLYO P2);
  - the header says recovery · this week for a week that is recovery only on Mon.
- **Long run:** with the TSS caps gone, the long run in a 22 km recovery + travel week became 150 min / 17.5 km (long-run share 65%).
- **Quality ladders:**
  - unstyled;
  - the start suggestion ignores the 16 Dec intervals session (Intervals: no quality sessions in 8 weeks);
  - Race pace R1 shows the tempo zone (6:40–6:00) instead of the goal race pace.
- **Goal ladder:** a raw browser form at the bottom of the page.
- **Performance › Season:**
  - the 2 checks chip is grey with text larger than the card title;
  - the races card cuts race names and the RPE chip, and clips the C-race targets toggle label; completed races stay hidden behind Earlier · 8;
  - the gap-to-goal chart's race labels overlap under the axis.

## Issues

### Y-1 (p0)

```
Title: [Y-1] Run sessions: one lean data shape, pace and power derived at render, a run-section form that matches the JSON

Area: backend + frontend
Depends on: none
Boards: 14, 15, 20b

Scope
**Data shape (backend owner; spec update)**
- A run section stores only what the athlete or the plan decides:
  - name;
  - kind: warmup · main · cooldown · reps;
  - zone (easy · steady · tempo · threshold · race_pace · hard);
  - minutes or km;
  - for reps: count, work (seconds or metres), recovery (seconds) and recovery kind (jog · walk · stand).
- Pace range, power range, distance from minutes, and the texts are **derived when the session is read**, from the athlete profile zones (race_pace from the goal race pace). So a threshold change updates every future session.
- Remove the duplicated params and target blocks from stored structures. Add a migration that rewrites existing run drafts and planned runs to the lean shape. Done workouts are not touched.
- The week payload, the drawer payload and the phone bundle return the derived values next to the lean fields, so the UI never computes them.
**Editor (Plan a session, JSON and Form)**
- Run sections get their own form:
  - Name;
  - Kind (Warm-up · Main · Cool-down · Reps);
  - Zone;
  - Minutes or km;
  - for Reps: count, work and recovery.
  The derived pace / power / km show read-only under each section.
- The strength section form is unchanged.
- JSON and Form round-trip exactly: switching tabs never changes a value. A test edits each field in Form and checks the JSON, and the reverse.
- **Section chips:** run sections show Warm-up, Main · Tempo / Intervals / Long / Easy, Reps, Cool-down. Strength sections keep their types (Main · straight sets, Superset, EMOM, …). Never STRAIGHT SETS on a run.
- **Header controls** (date, RPE, time · TSS) use one pill size and style from the design system.

Acceptance
- On UAT the Wed 23 Dec tempo opens with Main · Tempo, 20 min, zone tempo, and shows 6:00–6:40/km · 267–297 W read-only. Editing in Form and switching to JSON shows the same values.
- After changing the threshold pace in Settings, the next view of the draft shows the new pace with no re-draft.
- Migration test on a copy of existing drafts.
```

### Y-2 (p0)

```
Title: [Y-2] Long-run sizing that follows the week, and a per-day week header

Area: backend + frontend
Depends on: none

Scope
**Long-run length rule** (one function in week_draft / session_builder; spec update):
- length = max(floor, min(growth cap, share cap)), where:
  - floor: the user's long-run minimum (default 60 min; recovery / blocked / taper weeks 45 min);
  - growth cap: recent longest + 10% (athlete profile);
  - share cap: about 35–40% of the week's planned run km (per-user setting, default 38%), converted to minutes with the long-run pace.
- So the floor wins over the share, and the share wins over growth.
- In recovery, blocked and taper weeks the long run follows the week's km, not the recent longest.
- The long-run share check (km) stays a warning only, and must be ok after this rule unless the floor forced it.
- The draft note explains which limit set the length (for example: Long run 60 min · floor, week is 22 km).

**Week header:** show the per-day phase_label (for example Recovery Mon · Build Tue–Sat · Travel Sun) instead of the whole-week phase. Use the same label in the season chart hover.

Acceptance
- On UAT the 21–27 Dec week drafts a long run of about 60–75 min, not 150. The header shows the per-day label.
- A normal build week (18–24 Jan) keeps its growth-based long run.
- Unit tests for each branch of the rule.
```

### Y-3

```
Title: [Y-3] Week board readability: plain bar numbers, checks as a list, draft notes as a quote block

Area: frontend + backend
Depends on: none
Board: 20b

Scope
- **Bars** (km then TSS, unchanged):
  - the right-side text becomes the value / target plus a short status, for example 27.1 / 22 km · 5.1 over, or 205 / 264 TSS · 59 to go;
  - done and planned appear only when above 0 (for example 6.2 done · 21.0 draft / 22 km);
  - the full breakdown is in a tooltip;
  - the draft colour key sits in the tooltip, not in a legend row.
- **Checks:** render the check payload as a two-column list, one check per line, ✓ green or ! amber, using the design system's list and chip styles. Links (+ Add strength) stay inline.
- **Draft notes:** render them as a quote block titled Why this draft, one bullet per note, with a left accent border. Collapsed to the first 2 notes when there are more, with Show all.
- The texts come from the backend payload; JS only lays them out.

Acceptance
- On UAT the 21–27 Dec week shows the new bar text, a two-column check list and the Why this draft block.
- Playwright screenshots at 1440 and 390 px.
```

### Y-4

```
Title: [Y-4] Pills without duplicates everywhere, and clickable blocked-day tags

Area: frontend + backend
Depends on: none
Board: 20b

Scope
- **Pills (finish X-6):** every session shows exactly one kind pill (Run · Strength · Plyo · Race) and one detail pill (Tempo T1 · Intervals I2 · Long · Easy · Easy + strides · Lower (A) · Upper / core (B) · Light · P2). The Draft / Planned / Done badge is separate.
  - The payload gives kind_label and detail_label from one owner; cards, drawer, Home Your days and the phone render them as given.
  - Remove every other label path that still prints the slot or type again in capitals.
- **Blocked-day tags:**
  - the Travel · no training tag (and every blocked or recovery tag) is a button;
  - a blocked tag opens the sprint R blocked-dates popover for that range: dates, label, mode, remove;
  - a recovery tag opens the recovery popover (sprint R, R-5);
  - saving re-drafts the open days with the optimistic animation.
- **Next week preview:** the preview row shows the blocked and recovery tags on its days too (for example Travel on Mon 28 – Fri 1).

Acceptance
- grep shows one label owner. No card shows the same word twice.
- On UAT, clicking Sun 27 Travel opens the popover with 27 Dec – 1 Jan, and changing the mode to Easy only re-drafts.
```

### Y-5 (p0)

```
Title: [Y-5] Quality ladders v2 exactly as board 21a, with a fixed start matcher and goal-pace race pace

Area: frontend + backend
Depends on: Y-1
Board: 21a (exact target)

Scope
**UI** (one component, used in Performance › Season and Plan settings › Advanced):
- **One horizontal track per ladder:**
  - done steps navy;
  - the NOW step large in lime with a ring;
  - the next step outlined, later steps grey;
  - the session label under every node (20′, 2×12′, 6×800, …).
- **Left:** the ladder name and a one-line description.
- **Right:**
  - a NOW card: step code, the session in words, pace and power, and when it is next planned (date and state) or why not (for example not in the plan this week: recovery);
  - below it, the last attempt (step, date, reps on target, RPE vs plan) and a decision chip (↑ stepped up · = repeat · ↓ stepped back · waiting for phase).
- **Tapping a node** opens a popover with the full session (warm-up, work, recovery, cool-down, minutes, TSS) and Set as current step.
- **A yellow confirm banner** while the starting steps are unconfirmed: the suggested steps, the sessions they are based on, Adjust and Confirm all.
- **How steps move ›** expands the rules line.
- Remove the current unstyled panel.
**Backend fixes**
- **Start-step matcher:** match by work-rep structure (rep count, rep duration or distance, work intensity from laps), not by the session name or exact distance, so time-based and incline reps count.
  - Wed 16 Dec 8 × 2 mins x Incline 3% must be found as an Intervals session about I1–I2.
  - Show the matched sessions in the banner.
- **Race pace steps** use the goal race pace from the next A race (goal time ÷ distance, ± 5 s/km), with power from the profile at that pace. Never the tempo zone.
- **The decision chip and the last-attempt line** come from the step-rule owner (sprint S, S-5). JS doesn't decide.

Acceptance
- Playwright screenshot next to board 21a.
- On UAT the banner suggests Intervals I2 (from 16 Dec), and Race pace shows 6:19–6:29/km for Osaka.
- Set as current step updates the next draft.
```

### Y-6 (p0)

```
Title: [Y-6] Goal ladder v2 exactly as board 21b: goal tiles, milestone row, checkpoints

Area: frontend + backend
Depends on: none
Board: 21b (exact target)

Scope
- **Replace the raw form** at the bottom of Performance › Season with the 21b card, placed below the races and ladders.
- **Empty state:**
  - three goal tiles (Marathon time · Boston qualifier · Custom), then the fields for the chosen tile with design-system controls: target year or race (a dropdown of the user's races and years), a time input with steppers, and for BQ the category · age on race day (read from the profile, with a link to set it if missing) and the cutoff margin stepper;
  - for BQ, a dark summary chip shows the standard, the margin and the exact aim (for example Standard M40–44 3:05:00 − margin 5:17 → aim 2:59:43 · 4:15/km). Computed by the goal ladder owner (sprint W, W-3);
  - Cancel and Create ladder.
- **Active state:**
  - one milestone row from Now (the current estimate) to the goal; the current step large in lime; each step with its time and its year or target race;
  - under it, the current step's checkpoints, each with a progress bar, now → needed (mono), and a status chip (in progress · by <month> · not started · ✓ met <date>);
  - a count of checkpoints met;
  - Edit steps and Change goal.
- **Weight** appears as a checkpoint only if the user has the weight feature on.
- Home's one-line goal card uses the same data.

Acceptance
- Playwright screenshots of both states next to board 21b.
- Creating a BQ goal for two test users with different ages and categories shows different aims.
- On UAT the owner's current step shows real checkpoint values.
```

### Y-7

```
Title: [Y-7] Performance › Season polish: amber checks chip on the type scale, races card layout, gap chart labels

Area: frontend
Depends on: none
Board: 20f

Scope
- **The checks chip** (sprint X, X-8): amber warning style from the design system (amber background, dark amber text). Its text and the expanded list follow the type scale: smaller than the SEASON & LOAD PLAN card label, with no browser-default button or bullets.
- **Races card:**
  - give the list enough width or let names wrap to 2 lines, so race names, the date · km line and the RPE chip are never cut;
  - fix the C-race targets toggle so its label is fully visible next to the switch;
  - the Earlier · N races row keeps the sprint R history design when opened, and stays collapsed by default (the owner prefers it collapsed);
  - check the card at 1440, 1280 and 1024 px.
- **Gap-to-goal chart:** race labels under the x-axis must not overlap. Stagger them on two rows or shorten them to the date with the details in the tooltip.

Acceptance
- Playwright screenshots at 1440, 1280 and 1024 px show no clipped text and no overlapping labels, next to board 20f.
```

## Posted issues (2026-12-22)

| ID | GitHub # | Title |
|----|----------|-------|
| Y-1 | #2322 | Run sessions: one lean data shape, pace and power derived at render, a run-section form that matches the JSON |
| Y-2 | #2323 | Long-run sizing that follows the week, and a per-day week header |
| Y-3 | #2324 | Week board readability: plain bar numbers, checks as a list, draft notes as a quote block |
| Y-4 | #2325 | Pills without duplicates everywhere, and clickable blocked-day tags |
| Y-5 | #2326 | Quality ladders v2 exactly as board 21a, with a fixed start matcher and goal-pace race pace |
| Y-6 | #2327 | Goal ladder v2 exactly as board 21b: goal tiles, milestone row, checkpoints |
| Y-7 | #2328 | Performance › Season polish: amber checks chip on the type scale, races card layout, gap chart labels |
