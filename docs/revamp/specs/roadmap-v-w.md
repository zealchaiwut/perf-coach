# Roadmap — sprint V (base phase) and sprint W

Rules that apply to every issue in sprints V and W. Copied from the issue texts.

## Rules for the sprint

- **Works for every user.** Nothing is fixed to one athlete. Every target, rate, goal and threshold is a per-user setting with a sensible default, or is derived from that user's own data. Use relative units where they matter (percent of body weight per week, not kg). The owner's account is only test data.
- **One owner per number.** Targets come from `build_load_plan` (`backend/services/v3_load_plan.py`) and the base-phase owner `base_targets` (`backend/services/base_targets.py`); weights from the Body weigh-in owner (`WeightEntry`, read through `weight_stats.py` / `body_log_weight_card.py`); zones from `athlete_profile`; race estimates from `race_finish_estimate.estimate_race_finish` (equivalents through `riegel.py`); splits from `WorkoutSplit` (read by `plan_vs_done.py` and `lap_classify`). No maths in JS beyond layout. Never copy a formula; import the owner.
- **Kept outside perf-coach:** food and calorie logging, and sleep tracking. Do not add either. The optional weekly check-in sleep answer that already exists may be read as an input.
- **Performance:** no query inside a loop; Home under 300 ms warm; `GET /api/plan/revamp-week` under 400 ms.
- **Queued:** V is dispatched after U is merged, W after V. If a name differs when you start, use the real owner rather than writing a new one.
- **Real-data check on UAT** with the owner's account: the off-season after Osaka Marathon (28 Feb 2027) through April 2027; weigh-ins on the phone Body tab; Bangsaen21 2026 and 2025 splits; Sydney Marathon (29 Aug 2027) as the next A race.

## V-1 Base blocks

- A user has zero or more **base blocks** (`start_date`, `end_date`, `label` = `Base` | `Off-season`), stored in `base_blocks`.
- `build_load_plan` treats a week inside a block as phase `base` (label "Base"). Per-day windows (recovery, blocked), B-race mini-taper, taper and race week still win over base.
- **Suggested block after an A race:** from the day after the race's recovery days to 8 weeks later, or to the day before the next A race's manual `season_start` (if set), or before the next A race, whichever is first. Never saved until the user confirms or edits it.
- **Weekly habit targets** (`base_targets(session, user_id, week_start)`): `run_count`, `z2_minutes`, `strides_sessions`, `strength_sessions`, `km` (optional), intensity mix 92 / 6 / 2.
  - Baseline = median of the user's own last 4–8 weeks (weeks with at least one run) before the block starts; defaults only when there is no history.
  - Progression: at most 10 % a week from the baseline; an easier week every `easier_every` (default 3) weeks at `1 - easier_pct` of the progression, which then continues uncut.
  - The first 2 weeks after an A race are recovery weeks at 55 % of baseline.
  - Every value is editable per block (`targets`) and per week (`week_overrides`).
- **Base-week TSS** = run TSS of the target minutes at the 92/6/2 mix, priced with the profile threshold pace (`week_slots.run_tss`), plus strength sessions at the strength TSS rate (`training_load`). The CTL projection and the season chart use it unchanged.
- **Z2 minutes** are `Workout.zone2_minutes` (reconcile.py): minutes in the user's Zone 2 heart-rate band. This is HR-band based; power band is not used.
