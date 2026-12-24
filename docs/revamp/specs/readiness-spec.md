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
