# Readiness / check-in spec (BB)

## BB-2 Weight plan and daily checklist (#2355)

Owner: `backend/services/weight_plan.py` (plan), `backend/services/checkin_checklist.py` (checklist),
`backend/services/weight_guard.py` (Hold/Lose rule). No maths in JS. No calories, grams or food are stored.

**Hold or Lose (one shared function, `weight_guard.hold_phase`).** Travel/blocked, recovery, taper and race week
are Hold. Every other phase, including peak weeks before the taper, is Lose. The deficit guard's week type uses the
same rule: only taper and race week are `maintenance`; peak is on the build band.

**Phases.** Built per day from `v3_load_plan.plan_from_user`, so a moved race, recovery or blocked range moves the
phases. Runs shorter than 14 days join their neighbour (taper and race week are never absorbed).

**Speed.** 0.25, 0.4 or 0.5 kg a week (default 0.4, `user_preferences.weight_plan_speed_kg_wk`). In build and peak
days it is capped at the upper `build` guard band (% of body weight). Phase targets come from the speed; the goal date
is a result. When the deficit guard warns, the current Lose phase shows as Hold for 4 days with the guard's reason.

**Goal floor.** A goal under BMI 18.5 for the user's height is refused (422, plain message) on create and patch.
Height missing: `needs_height` is true while a Lose phase exists, so the UI asks before it starts.

**Optional.** No active `WeightTarget` means `weight_plan` is null: the user sees the weight field, checklist, trend.

**Message (one line).** A one-day rise of 0.4 kg or more after a long run, hard day or travel gets a normal
explanation. The 7-day average decides the state. On Hold, within 1 kg of the target is the success state.

**Checklist.** Up to 4 of Exercise, Calories, Protein, Sleep, No soda, Vegetables (default first four,
`user_preferences.checkin_items`). Ticks are `HabitLog` rows on `Habit` rows in section `checkin`
(`checklist_role='off'`, so old habit views stay unchanged). Exercise self-ticks when any workout or strength
session is logged that day. Sleep self-ticks at `sleep_hours >= 7`. Calories text: Hold = Ate enough; Lose on a
rest/easy day = Small deficit; Lose on long, quality or race day and the day before a race = Fuel the run (logged
session first, else the plan). The week is seven states `done | open | not_done`; missed days are neutral.

**API.** `GET/PATCH /api/body-log` carry `weight_plan`, `next_step`, `message`, `checklist`. PATCH accepts `ticks`,
`checkin_items`, `weight_plan_speed_kg_wk`. No second check-in endpoint.

## BB-3 Daily check-in card (#2356, board 24a)

Owner of every number on the card: `weight_plan.card_view` (title, subtitle, phase bar and today's marker, 14-day chart
coordinates, goal date), delivered as `card_view` on `GET/PATCH /api/body-log`, plus `checklist` (per-item `week` bars)
and `message`. `home-v4-checkin.js` only draws what it is given; no maths in JS.

- Top row: weight with −/+ 0.1 kg and typing; saves on Enter, on leaving the field or 1 s after the last tap, with a
  Saved sign. Feet numbness 0 to 3. Steps are shown only when the watch gave a value.
- Tiles: a tap ticks, a second tap clears; shown at once, reverted with a toast if the save fails. Auto-ticked tiles
  (Exercise, Sleep) are not tappable.
- Chart: dots = single days, line = 7-day average, band = target. Under 3 weights in 14 days the card shows
  `few_weights` and asks for more instead of an empty chart.
- Edit plan opens inside the card: goal (PATCH `/api/weight-targets/{id}`), phases read only, speed, checklist items
  (PATCH `/api/body-log`). `plan.reach_by_speed` gives the date the goal is reached at each speed.
- The This week card no longer shows the weight line; no red text about weight on Home.
- Phone Home: same four tiles in a 2×2 grid; a tap queues a `check_in` op with `ticks`, applied by
  `mobile_sync._checkin`, so it works offline and syncs later.

## BB-4 Race readiness and race warnings (#2357, boards 24b and 24c)

Owners: `backend/services/race_warnings.py` (warning rules), `race_readiness_checks.py` (five checks, verdict, long-run
rule), `race_readiness_records.py` (saved record, comparison). No maths in JS; no total score.

**Readiness (`GET /api/races/{id}/readiness`, key `readiness`).** Five checks, each `ready | watch | not_ready` (or
`neutral`, which does not count) with a short text and a value: Fitness, Freshness, Long runs, Races nearby, Weather.
Also `ready_count`, `counted`, one `next_step` and a `verdict` (Ready, On the way, Not ready), never better than the
worst counted check. Projected values are for the day before the race, from the season plan (`plan_from_user`), or the
stored snapshot once that day has passed.
- Fitness: ready at or above the CTL before the last finished race of a similar distance (0.8 to 1.25 of the distance);
  watch up to 10 percent lower; else not ready. No earlier race: compared with today.
- Freshness (TSB): A race ready from +5 to +25; B race ready from 0; not checked (neutral) for a C race at RPE 6 or lower.
  Within 5 of the range is watch.
- Long runs: longest run in the 8 weeks before, done or planned, against `goal_ladder.step_checkpoints(...).longest_run_km`.
  Watch from 90 percent of the target. A race counts only when run easy at RPE 6 or lower (workout `session_effort`,
  else the linked race's `planned_rpe`; unknown effort does not count). The goal ladder reads the same function
  (`run_km_rows`), so a marathon run hard is not a met long run. Hidden (merged) duplicates are counted once.
- Races nearby: red warning is not ready, amber is watch.
- Weather: `races.expected_weather` cool | mild | hot. Not set is neutral. Hot is watch.

**Saved record (`race_readiness_records`, one per race).** Saved on the day before the race (nightly worker job,
`source = live`): the five checks, fitness, freshness, 4-week average load, longest run, races in the last 8 weeks and any
effort over 2 hours in the last 10 days. After the race: result, average heart rate and temperature (the activity's, else
`races.result_temperature_c`). Past races get the same record from history, `source = calculated_later`. When a BB-1 merge
changes history, `calculated_later` records are rebuilt (`dedupe.rebuild_after_change`); `live` records are not.
`GET /api/races/{id}/readiness-record`.

**Compare (`GET /api/races/{id}/compare?other=`).** Default: the same race name last year, else the last race of a
similar distance. Returns both records and a row per metric marked `about the same` or `different`
(tolerances: fitness 5%, freshness 5 points, load 10%, longest run 10%, race count exact, HR 3 bpm, temperature 3 degrees).
The summary names the biggest difference on record and never claims a cause.

**Warning rules (one owner).** Used by the add-race form (`POST /api/race-warnings`), the races card
(`race_warnings` in the season overview, `GET /api/race-warnings`), readiness, and the create/patch race responses
(`warnings`). Never blocks a save. Checked in both directions (the earlier and the later race).
- marathon, or any race over 4 hours, within 8 weeks before an A race: red
- another A race within 4 weeks before an A race: red
- half marathon (20 to 22.5 km) raced hard (A or B, or RPE 7+) within 3 weeks before another race: amber
- 3 or more races within 8 weeks before a race: amber
- a C race at RPE 6 or lower more than 1 week before: no warning by itself
Week numbers are per user in Plan settings > Advanced (`warn_marathon_weeks` 8, `warn_a_weeks` 4, `warn_half_weeks` 3,
`warn_many_weeks` 8, `warn_many_count` 3; `warn_easy_c_days` 7 has no screen).

## BB-6 Readiness and warnings on screen (#2359, boards 24b, 24c, 24d)

Owner of every value and sentence: `backend/services/race_warning_actions.py` (plus the BB-4 owners above). The screen
(`frontend/js/v3-season-readiness.js`, `home-v4-lower.js`) only draws and sends choices; no maths in JS.

- **Readiness window.** `readiness.window` on `GET /api/races/{id}/readiness`: shown from 10 weeks before an A race, 4 before a
  B race, 1 before a C race, upcoming races only. The row has five tiles and the next step; a tap opens the full list.
- **Compare.** `GET /api/races/{id}/compare?other=` adds `options` (the user's other races) for the picker. Opened from race
  detail and from a past race in History. Missing values read "not saved"; differing rows are highlighted with a dot and the word.
- **Temperature.** `readiness-record` returns `ask_temperature` for a finished race with no temperature and no earlier skip.
  `POST /api/races/{id}/result-temperature` saves `temperature_c` or `skip: true` (remembered; asked once).
- **Add/edit warning.** `POST /api/race-warnings` also returns `timeline` and, for an A race, `choices`: Make it a B race
  (priority B), Keep A with an easier goal (`goal_time_seconds`: 5 percent slower, rounded up to a whole minute; plus an
  optional offer of 14 recovery days after the marathon, applied only when the user ticks it), Keep A as it is. None blocks a save.
  The warning shows when date, distance or priority changed (always for a new race).
- **Races nearby (existing A race).** `GET /api/races/{id}/nearby`; `POST .../nearby/set-all` sets only planned C races near
  it to RPE 6 and stores the old values; `.../undo` restores them; `.../dismiss` is remembered in `revamp_load_settings.phase._ui`
  against a signature of the A race and the races near it, so it comes back when those change.
- **Marks.** A small mark with an icon and a word (Warning / Watch) on a race row; red and amber never rely on colour alone.
- **Home.** `lower_cards.load.ready` is set only while the nearest upcoming race is in its window; it replaces the 8-week line and
  the 14-day text, keeps the ratio and the bar, and links to `/v2/performance?tab=season&race=<id>`.
