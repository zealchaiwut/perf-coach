# Sprint X: 22 Dec review fixes (km-first drafting, minimums, session order, strength templates, bars, pills, per-session AI, checks, ladders, Week menu)

Sprint label: sprint-187. Labels for every issue: revamp-v3, sprint-x-review-22dec, an area label, P0 where marked.
Sprints R to W are merged (develop at fd775e43). Names below were checked against develop on 2026-12-22.

## Rules for every issue body

- No double-quote characters.
- **Design source (top of every issue):**
  > The design is on the canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco:
  > - 20b Training › Week v3 (cards, bars, check line, header);
  > - 20c AI refinement review (the compare layout to reuse for one session);
  > - 20e Plan settings v2;
  > - 20f Performance › Season (chart unchanged, ladders panel);
  > - 19f review card stack (the collapse pattern).
  >
  > Repo copies are in docs/revamp/mocks/v3/, and the rules are in docs/revamp/specs/drafting-v2-spec.md and roadmap-v-w.md. This sprint changes the spec where it says so: update drafting-v2-spec.md in the same pull request. Post a screenshot next to the board in every pull request.
- **Works for every user (top of every issue):**
  > Every minimum, band and target is a per-user setting with a default, or derived from that user's data. The owner's account is test data only.
- **One owner per number.** No TSS, km, pace or ladder maths in JS. Never copy a formula; import the owner.
- **Real-data regression on UAT** with the owner's account. The week of 21–27 Dec 2026, drafted on Tue 22 Dec after setting Bangsaen21 recovery to 1 day, gave:
  - Tue 22 (today): Intervals I1 8 × 60 s plus Strength B;
  - Wed 23: Easy 15 min;
  - Thu 24: Strength A (kept) plus Tempo T1 20 min;
  - Fri 25: Long 76 min;
  - Sat 26: empty;
  - Sun 27: Travel.

  The notes said: long run moved to Sat, long run 150 → 76 min to stay within 30% of the week, easy minutes adjusted to fit 22 km. The check line showed hard days 1 too close and intensity 84 / 11 / 5 vs 92 / 6 / 2. Every drafting issue must fix this case and add it as a test.

## Context

Found on 22 Dec:
- **TSS works as a hard cap.**
  - The long-run share rule (LONG_RUN_SHARE_MAX = 0.30 of the week's TSS) cut the long run 150 → 76 min.
  - _km_check squeezed easy runs to 15 min to fit a small weekly km (recovery plus Travel).
  - Intent from the owner: km first, then TSS; run TSS and strength TSS tracked separately, with different priority, because strength is often skipped or logged without detail.
- **No order rules.**
  - The first open day after recovery got intervals.
  - A week still containing recovery days got 2 quality sessions.
  - The long run landed the day after a tempo, while its note said Sat.
- **Strength:** drafts use slot_catalog.FALLBACK_STRENGTH (3 exercises) because the user's templates are not tagged, and the old _STRENGTH_A / _STRENGTH_LIGHT / _PLYO literals are still in week_draft.py. The session drawer lists exercises without sets × reps @ RPE.
- **Week board bars:** 4 bars for 2 numbers.
  - The thin TSS and km bars show 0 / 287 and 0 / 35.6, which are last week's totals (week_load.prev_week).
  - A separate thick stacked bar and a dashed km bar have no clear labels.
- **Pills:** cards show the same word twice (Strength + STRENGTH, Intervals + INTERVALS).
- **AI refinement:** it is whole-week only and skips kept sessions. There is no way to refine one session, kept ones included. When it is unavailable, the UI just hides it with no reason.
- **Season chart checks:** each capped week is a full banner, including past weeks. Four banners on the owner's season.
- **Quality ladder:** step codes without meaning; the starting steps were never confirmed, so drafts say I1 / T1 · stored ladder step.
- **Week board More menu:** it holds Show skipped (a filter) and has no Plan settings. Plan settings only opens from the gear on Performance › Season.

## Issues

### X-1 (p0)

```
Title: [X-1] km first: the week's planned km is the drafting target, run TSS a soft band, strength tracked separately

Area: backend + frontend
Depends on: none

Scope
- **Weekly km is the primary target.** Drafting fills to the week's planned km (LoadPlanWeek.planned_km, per-day phases applied). Minutes convert through the athlete profile paces (treadmill or time-based runs count by minutes).
- **Run TSS is a soft check band** (default ±20%, per-user setting). Out of band it shows a warning in the check line and never shortens, drops or adds a session.
- **Strength is tracked separately:**
  - the target is sessions per week (the strength_count setting) plus done / target;
  - its TSS shows on its own line as gym load, and it is not used to fill or cap run sessions;
  - a strength session logged without detail gets an estimated TSS from effort × time (strength_tss.from_effort_time), marked estimated;
  - CTL / ATL still include logged strength.
- The week payload exposes: run km (target, done, planned, draft), run TSS (band, done, planned, draft), strength (target count, done count, gym load).
- Update drafting-v2-spec.md: Layers and Quality per week.

Acceptance
- The regression week drafts to its planned km with no session cut by TSS.
- A test user who skipped strength for 4 weeks gets the same run plan as one who did strength.
- Unit tests for the band warning.
```

### X-2 (p0)

```
Title: [X-2] Minimums instead of caps: easy and long-run floors, long-run share as a km warning

Area: backend
Depends on: X-1

Scope
- **Remove the hard caps that shorten sessions:**
  - the long-run trim to LONG_RUN_SHARE_MAX of the week's TSS;
  - _km_check shrinking easy minutes below the floors.
- **Floors** (per-user settings, defaults):
  - easy run at least 30 min (recovery variant at least 20 min);
  - long run at least 60 min and at least about 75% of the recent longest (athlete profile), except in recovery, taper, race or blocked weeks, where the floor is 45 min.
- When the km target can't hold every run at its floor, **drop the lowest-priority easy run** rather than shrinking all runs, and say so in a note.
- **Long-run share becomes a warning** based on km (default at most 40% of the week's run km), shown in the check line. Never a cut.
- **Notes must match the result:** every note about a moved or resized session is written after placement is final. A test asserts the note's day equals the session's day.

Acceptance
- The regression week has no easy run under 30 min and no long run under its floor.
- The long run is on the day the note says.
- Tests for the floors, the drop rule and the note consistency.
```

### X-3 (p0)

```
Title: [X-3] Session order rules: easy after a race or recovery, at most one tempo in a recovery week, hardest not first mid-week, 48 h always kept

Area: backend
Depends on: X-2

Scope
In draft_week placement (one ordering function):
- **After a race or recovery:** the first open day after an A or B race, or after the last recovery day, is Easy (or Recovery).
- **A week that still contains recovery days:** at most 1 quality slot, and only Threshold (tempo variant), never Intervals or Race pace. The intensity target for that week is computed over its open days.
- **Drafting mid-week (from today):** today gets Easy or the gym session when free; quality comes later in the week, the long run last; never the hardest session on today unless the user placed it.
- **Hard days stay at least hard_days_apart_hours apart.** When a blocked or recovery long-run day forces a move, pick the latest open run day that keeps the 48 h rule from every hard session. If none fits, drop the quality, not the long run, and say so.
- No quality the day before the long run (unchanged).
- Update drafting-v2-spec.md: Quality per week, Days and doubles.

Acceptance
- **Regression week:** Tue 22 Easy (or Strength B only), one tempo at most, the long run on Sat 26, Sun 27 Travel, hard days check ok.
- Tests for each rule with two test users (different day roles).
```

### X-4

```
Title: [X-4] Strength from the user's tagged templates, legacy literals removed, full prescription in the drawer

Area: backend + frontend
Depends on: none

Scope
- **Remove** _STRENGTH_A, _STRENGTH_LIGHT and _PLYO (and any other session literals) from week_draft.py. All strength and plyo content comes through session_builder from tagged templates (template_slots).
- **FALLBACK_STRENGTH** is a last resort only. When it is used, the card and the drawer show: Using the basic template · tag your templates in Plan library, with a link to the admin plan library filtered to untagged templates. Users who can't open admin see: Ask your admin to tag templates.
- **Admin plan library:** a Needs tag filter and a count badge. Tag the owner's existing lower and upper/core templates on UAT as strength_a / strength_b. Ask in the pull request if unsure; do not invent templates.
- **The session drawer shows the full prescription,** the same as the card: each section with its type, each exercise with sets × reps @ RPE, rest, and the last logged set as a grey hint. The section structure (warm-up, main, superset, accessories, core) is kept as in the template.

Acceptance
- grep finds no session literals in week_draft.py.
- On UAT the owner's next draft uses his tagged templates with all their sections.
- The drawer for Strength A shows Back squat 3 × 5 @ RPE 7.5 with the last set.
- A test user with untagged templates sees the fallback notice.
```

### X-5 (p0)

```
Title: [X-5] Week board: one bar per metric, with done, planned and draft on the same track against the week target

Area: frontend + backend
Depends on: X-1

Scope
- **Replace the four bars** (thin TSS, thin km, thick stacked, dashed km) with two bars, **km first, then TSS**:
  - on one track, left to right: done (solid), planned or kept (medium), draft (striped);
  - a target marker: km = the week's planned km, TSS = the week target from Season;
  - past the target, the bar continues in a warning tint.
- **The numbers line on the right,** for example: 0 done · 4.5 planned · 20.6 draft / 22 km. No separate legend row.
- **Colours:** km teal-blue #3A8FB7, TSS Classic Blue #0F4C81.
- **Fix the denominator bug:** the bars read the target owner (applied LoadPlanWeek / week target), never week_load.prev_week. Add a test.
- Strength gym load (X-1) is shown as a small separate line under the bars: Strength 1 of 2 · gym load ~30 (estimated).

Acceptance
- On UAT the regression week shows 264 as the TSS target and the plan's km as the km target.
- Done, planned and draft add up to the payload values.
- Playwright screenshots at 1440 and 390 px.
```

### X-6

```
Title: [X-6] One kind pill and one detail pill on cards and in the drawer

Area: frontend
Depends on: none

Scope
- **Each session shows exactly two pills:**
  - kind: Run, Strength, Plyo, Race, Rest;
  - detail: the slot or variant and the ladder step, for example Intervals I1, Tempo T1, Long, Easy, Easy + strides, Lower (A), Upper / core (B), Light, P2.
- The Draft / Planned / Done state stays as its own badge.
- Apply the same to Week board cards, Home Your days, the session drawer and the phone (from the same payload fields; no new derivation in JS).
- Remove the duplicated type label everywhere.

Acceptance
- No card or drawer shows the same word twice. Screenshot of the regression week.
```

### X-7

```
Title: [X-7] Refine this session with AI (kept sessions included), and say why AI refinement is unavailable

Area: frontend + backend
Depends on: X-4

Scope
- **Session drawer:** a Refine with AI button for one session, draft or kept (not done).
  - It runs the same pipeline as refine_week_draft, scoped to one session: options from layer 2 for that slot, the allowed exercise swaps, and day moves only if the user ticks Allow moving it.
  - One LLM call, validated by refinement_validation. It counts toward the weekly limit.
- **The result is a proposal shown in the drawer** in the board 20c compare layout (Python vs AI, the reason, Accept or Keep). Accepting writes through the planned-session update owner. Kept sessions stay kept.
- **When refinement is unavailable,** show why instead of hiding the controls: Turn on in Plan settings › Advanced (user setting off), AI is off on this server (LLM_COACH_ENABLED or keys), Switched off by admin (kill switch), or the limit is reached. Each message links to the place to change it.
- On UAT, verify the owner's ai_refine_enabled value and the kill switch, and report them in the pull request.

Acceptance
- On UAT, refining the kept Strength A on Thu 24 returns a validated proposal.
- Each unavailable reason shows correctly in tests.
```

### X-8

```
Title: [X-8] Season chart checks: one collapsed summary, future weeks only, plain words

Area: frontend + backend
Depends on: none

Scope
- **Replace the per-week banners** on Performance › Season (and anywhere else they show) with one summary chip, for example ⚠ 2 checks ›, that expands into a compact list (the 19f collapse pattern).
- **Drop checks for weeks that have ended.**
- **Plan warnings in plain words** from the backend, for example: 18 Jan · load held back to stay within 1.3× your recent weeks (CTL 32.7 instead of 34.2). Keep the technical cause in a tooltip.
- The chart itself is unchanged.

Acceptance
- The owner's season shows one chip with only the future checks.
- Screenshot next to board 20f.
```

### X-9

```
Title: [X-9] Quality ladders you can read at a glance, with step details, set-current and a confirm banner

Area: frontend + backend
Depends on: none

Scope
In the ladders panel on Performance › Season:
- **Each ladder** shows Now: <step code> · <session in words> at <pace / power from the profile> · next: <step> · <session>.
- **Tapping a step** shows its full session and lets the user Set as current step (writes user_ladder_state, source confirmed).
- **The last attempt** shows its date, execution, RPE and the decision (step up / repeat / step back).
- **Unconfirmed starting steps:** while any ladder is still unconfirmed, a banner shows the S-5 suggestion with its sources, for example We suggest T2 · I2 · R1 from your last 8 weeks · Confirm · Change. Drafts say Unconfirmed start instead of stored ladder step.
- The same ladder summary appears in Plan settings › Advanced (one component).

Acceptance
- On UAT the owner sees the banner, confirms, and the next draft uses the confirmed steps (Intervals I2 if the suggestion is I2).
- Screenshot.
```

### X-10

```
Title: [X-10] Week board menu: remove Show skipped from More, add Plan settings to More and next to the week target

Area: frontend
Depends on: none

Scope
- **More menu:** remove Show skipped. Keep Keep all drafts, Discard drafts, Refine with AI now, Import coach week and Export, and add **Plan settings** (opens the same drawer as Performance › Season).
- **Show skipped** becomes a small chip in the board legend row, shown only when the week has skipped sessions, for example Show skipped (2).
- A **⚙ next to the WEEK TARGET** (264 from Season ›) opens Plan settings.

Acceptance
- Playwright: Plan settings opens from More and from the ⚙. Show skipped works from the chip and is hidden with no skipped sessions.
```

### X-11

```
Title: [X-11] QA: 22 Dec review fixes on UAT

Area: frontend + backend
Depends on: X-1 to X-10

Scope
On UAT with the owner's account, take screenshots to docs/revamp/reviews/shots/sprint-x/ and write docs/revamp/reviews/sprint-x-qa.md:
1. Re-draft the regression week (21–27 Dec, recovery 1 day): show the result next to the 22 Dec result.
2. A normal build week (18–24 Jan) drafted to its km, with floors kept and the order rules met.
3. Strength from the tagged templates, and the drawer's full prescription.
4. The two bars with the correct targets.
5. Pills, Refine this session with AI on a kept session, and the unavailable messages.
6. Season checks collapsed, the ladders readable and confirmed, the More menu and the ⚙.
7. A second test user with different settings and no strength history.
8. Timings for draft preview and apply, and revamp-week.

Acceptance
- The QA doc is committed. Any failure is filed as a new issue linked to this sprint.
```

## Posted issues (2026-12-22)

| ID | GitHub # | Title |
|----|----------|-------|
| X-1 | #2309 | km first: the week's planned km is the drafting target, run TSS a soft band, strength tracked separately |
| X-2 | #2310 | Minimums instead of caps: easy and long-run floors, long-run share as a km warning |
| X-3 | #2311 | Session order rules: easy after a race or recovery, at most one tempo in a recovery week, hardest not first mid-week, 48 h always kept |
| X-4 | #2312 | Strength from the user's tagged templates, legacy literals removed, full prescription in the drawer |
| X-5 | #2313 | Week board: one bar per metric, with done, planned and draft on the same track against the week target |
| X-6 | #2314 | One kind pill and one detail pill on cards and in the drawer |
| X-7 | #2315 | Refine this session with AI (kept sessions included), and say why AI refinement is unavailable |
| X-8 | #2316 | Season chart checks: one collapsed summary, future weeks only, plain words |
| X-9 | #2317 | Quality ladders you can read at a glance, with step details, set-current and a confirm banner |
| X-10 | #2318 | Week board menu: remove Show skipped from More, add Plan settings to More and next to the week target |
| X-11 | #2319 | QA: 22 Dec review fixes on UAT |
