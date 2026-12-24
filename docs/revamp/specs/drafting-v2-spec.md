# Drafting spec: decisions so far (discussion with Zeal, 21 Dec 2026)

Becomes the sprint prompt once the discussion is finished. Mock the new layouts only after the discussion is done.

## Layers
- **Layer 1, Python, structure:** targets, which slot on which day, and each slot's minutes budget. **The week's planned km is the primary target** (X-1): drafting fills to `LoadPlanWeek.planned_km` (minutes convert through the athlete's paces; treadmill / time-based runs count by minutes). Run TSS is a soft check band, not a cap. Session count and intensity still scale with the week's TSS and hours.
- **Layer 2, Python, personal:** pace and power from thresholds, the variant and progression for each slot, strength loads from last numbers and anchors. It reads reviews, notes, RPE and the weekly check-in.
- **Layer 3, LLM, optional and minimal:** turns free-text notes into flags, picks between valid layer 2 options, and writes the one-line why. One call per week, in the worker queue, cached, with an 8 s timeout and the Python version as fallback. It uses the existing llm.py. Never numbers.

## Slot types (9) and their variants
Layer 1 only places the 9 slot types. Layer 2 picks the variant for each slot (by phase, week in the block, TSS budget and feedback), so drafting stays simple.

| # | Slot | Variants (picked by layer 2) | Hard day |
|---|---|---|---|
| 1 | Easy | recovery · easy · easy + strides | no |
| 2 | Long | long easy · long progression · long with race pace | yes |
| 3 | Threshold | tempo (90–100%) · threshold reps (100–106%) | yes |
| 4 | Intervals | VO2 reps · hills | yes |
| 5 | Race pace | goal-pace blocks · taper sharpener | yes (the sharpener is light) |
| 6 | Strength | A lower · B upper/core · light | no |
| 7 | Plyo | progression: pogo → bounds → drop jumps | no (never the day before quality) |
| 8 | Race | from Season | yes |
| 9 | Rest / blocked | rest role · Travel · recovery no-training | — |

## Quality per week
- **Km first, TSS a soft band (X-1, 22 Dec).** With a planned km, no session is shortened, dropped or added because of TSS (no long-run-share cut, no easy run dropped). The week payload's `targets` block (owner: `week_targets.py`) exposes run km (target, done, planned, draft), run TSS (band, done, planned, draft) and strength (target count, done count, gym load).
- **Minimums instead of caps (X-2, 22 Dec).** The long-run trim to a share of the week's TSS and the `_km_check` shrinking of easy minutes below the floors are removed. Floors are per-user settings with defaults: easy run `easy_min_minutes` 30 (recovery variant `recovery_easy_min_minutes` 20); long run `long_min_minutes` 60 and at least `long_recent_pct` (75%) of the recent longest run from the athlete profile, or `long_reduced_min_minutes` 45 in recovery, taper, race or blocked weeks. When the km target cannot hold every run at its floor, the lowest-priority easy run is dropped (not all runs shrunk) and a note names its day. The long-run share is a warning in the check line, based on km (`long_run_share_max`, default 40% of the week's run km), never a cut. Notes about a moved session are written after placement is final, so the note's day is the session's day. Owner: `week_draft.run_floors`, `_km_check`, `long_run_share_check`.
- **Run TSS band:** default ±20 %, per-user setting `run_tss_band_pct`. Outside it the check line shows a warning ("Run TSS 190 (band 160–240) · under the band") and nothing else changes.
- **Strength is tracked separately:** target is sessions per week (`strength_count`) with done / target; its TSS is shown as gym load and is never used to fill or cap run sessions. A logged strength session without detail gets an estimated TSS from effort × time (`strength_tss.from_effort_time`), marked estimated. CTL / ATL still include logged strength.
- **1 quality** under about 250 TSS, or in deload / taper weeks.
- **2 quality** from about 250 TSS in build / peak.
- The quality budget is 20–25% of week TSS, split about 55 / 45 between the main and the second session. At most about 20% of run time at threshold or harder.
- The phase picks the pair by default. Advanced setting: **Quality types I want** (chips).
- Hard days at least `hard_days_apart_hours` (48) apart, and no quality on the day before the long run.
- **Session order rules (X-3, 22 Dec).** One placement function (`week_draft.draft_week`) applies them:
  - the first open day after an A or B race, or after the last recovery day, is Easy (or Recovery), never quality;
  - a week that still contains recovery days has at most 1 quality slot, and only Threshold (tempo variant T1-T3), never Intervals or Race pace;
  - drafting mid-week (`today`): today and earlier days take no quality; today gets Easy or the gym session when free, quality comes later and the long run last;
  - when no day keeps the 48 h spacing from every hard session (including a long run forced off a blocked or recovery day, which takes the latest open run day), the **quality is dropped, never the long run**, and a week note says so ("Quality dropped · no day is 48 h from the other hard days").

## Days and doubles
- **Default layout:** Mon Strength A · Tue Intervals + Strength B · Wed Easy + strides · Thu Threshold · Fri Rest · Sat Easy · Sun Long.
- Configurable in Plan settings: Days by role allows Quality on two days.
- **Mid-week drafts (X-3):** today never takes the hardest session; strength or Easy goes there when free. Regression case: week of 21-27 Dec drafted on Tue 22 with Mon recovery and Sun Travel gives Tue gym, one tempo, long run Sat 26, Sun empty (Travel), hard days ok.
- **Doubles allowed:** run first, then gym (for example Intervals 50 min + Strength 30 min).
- **Minimum run days:** a setting, default 4. When the week needs both, strength shares a quality day rather than a run being dropped.

## Navigation (revised 21 Dec, 11:30)
- **Season stays in Performance, unchanged.** Performance › Season keeps today's Season & load plan chart, Calibrate and Plan settings. The only additions there: race history with calibration (R-8) and a quality ladders panel.
- **Training › Week gets a season load strip <NEW>.** It uses the same design as the Season chart:
  - 2 weeks back (done grey, dashed planned outline, race dark, done-vs-plan chip);
  - **this week opened Mon–Sun:** a coral panel with done / target TSS, % and on pace, done · planned · draft · missed · race, a bar per day (done solid, still planned striped, draft dashed, missed red dashed, race outlined) and Today;
  - 4 weeks ahead (planned training Classic Blue, planned race light blue with its TSS).
  - Click a week to open it; Open Season › goes to Performance › Season.
- The Training tabs stay Week · Log · Trends.
- Editing: sessions, recovery and blocked dates on the Week board; the season shape on Performance › Season. Both read the same backend owners.

## Intensity mix by phase (agreed: it shifts by phase)
Three zones by **run time**, mapped onto the app's lap bands:
- **Z1** easy + steady (below 90% of threshold);
- **Z2** tempo + threshold + marathon pace (90–106%);
- **Z3** hard / VO2 (above 106%).

Targets are guardrails ±5 points, not exact quotas. Marathon goal (pyramidal):

| Phase | Z1 | Z2 | Z3 |
|---|---|---|---|
| Early build | 85 | 10 | 5 |
| Mid build | 80 | 12 | 8 |
| Late build / peak | 78 | 17 | 5 |
| Taper | 80 | 12 | 8 |
| Deload / recovery | 92 | 6 | 2 |

- For a 5k / 10k goal, the peak phase shifts toward polarized: Z2 about 7%, Z3 up to 15%.
- Used by layer 1 when sizing quality slots, and shown as a check on the Week board (for example: Intensity 81 / 13 / 6 · on plan).
- Basis:
  - elite distance runners mostly train pyramidal, shifting toward polarized in competition, with marathoners more pyramidal (Casado 2022 review);
  - about 80% low intensity is typical (Seiler);
  - recreational runners improved with 80/20 polarized, but the difference from between-thresholds training wasn't significant (Muñoz 2014);
  - polarized is better only for VO2peak and in short blocks (Oliveira 2024 meta-analysis).

## Thresholds (agreed)
Current values (21 Dec):
- **CP:** 297 W, set 24 Nov. Pending suggestion: 279 W, from best 20-min power × 0.95.
- **Threshold HR:** 150, set 23 Nov.
- **Max HR:** 180.
- **Threshold pace:** 360 s/km (6:00/km), with no last-set date shown.
- **Zone 2 HR:** 130–149.

**Staying up to date: options a + b with confirmation.**
- Stryd CP is tracked automatically, with its age shown (cp_staleness).
- Threshold pace is proposed from races and test efforts (threshold_suggestions).
- Nothing changes until the user taps Accept.
- When a value changes, the next draft uses it and the drafted cards show: Paces updated from the new threshold (6:00 → 5:55/km).

**Every zone has a pace and power range from these two numbers** (pace = threshold pace ÷ ratio, power = CP × ratio). With today's values:

| Band | Ratio | Pace | Power |
|---|---|---|---|
| Easy | < 0.80 | slower than 7:30/km | < 238 W |
| Steady | 0.80–0.90 | 6:40–7:30 | 238–267 W |
| Tempo | 0.90–1.00 | 6:00–6:40 | 267–297 W |
| Threshold | 1.00–1.06 | 5:40–6:00 | 297–315 W |
| Hard / VO2 | ≥ 1.06 | faster than 5:40 | > 315 W |

The marathon goal (6:24/km) is about 0.94 of threshold pace, inside Tempo / Z2.

**Run cards show both, pace first:** for example, Easy 45 min · ~6.0 km · 7:30–8:00/km · 220–238 W. HR shows only when there is no power data.

**Consistency checks for the Thresholds page** (warnings, never automatic changes):
- **Zone 2 HR top (149) is about the same as threshold HR (150).** Zone 2 should end well below threshold (about 85–89% of threshold HR, which is 128–134). Ask the user, and suggest a corrected band.
- **Threshold HR is 83% of max HR (150 / 180).** The usual range is 88–92%. Either threshold HR is low or max HR is high: suggest a test or a check against a race.
- **CP 297 vs suggested 279 (−6%).** Show which run the 20-min best came from, and whether it was an all-out effort, before Accept.
- **Threshold pace and CP should agree.** Compare the power at threshold pace on recent steady runs with CP, and warn when they are more than about 5% apart.
- **Threshold pace has no last-set date.** Record its source and date like CP.

## Quality progression (agreed)
Ladders, one per slot:
- **Threshold:** T1 20 min tempo · T2 2×12 · T3 2×15 · T4 5×6 threshold · T5 4×8 · T6 3×10 · T7 2×20.
- **Intervals:** I1 8×60 s hills or 8×400 m · I2 6×800 m · I3 5×1 km · I4 4×1.2 km · I5 5×1.2 km · I6 3×1.6 km.
- **Race pace:** R1 2×15 min at marathon pace · R2 3×15 · R3 2×25 · R4 40 min continuous · taper sharpener 4×1 km.
- **Long variants:**
  - long easy: recent longest + at most 10%, capped at about 150 min;
  - progression: the last 20 → 30 min at steady;
  - long with race pace: 2×15 → 3×15 → 2×25 min at marathon pace in the last 6–8 weeks, with the longest (150–165 min) 3 weeks out.
- The slot's TSS budget sets the highest step; each step's TSS uses personal paces.

**Moving along the ladder uses the review RPE and the actual execution from laps** (Stryd laps and manual laps):
- **Execution** = the share of work reps whose average power is within ±3% of the target band, or pace within ±5 s/km (power first, pace if there is no power). It is computed by the backend from the lap owner; the UI shows it on the review card and in the session drawer (for example 5 of 6 reps on target).
- **Step up:** at least 90% of the work done, execution ≥ 80%, and RPE at or below plan.
- **Repeat:** execution 60–80%, or RPE 1–2 above plan, or the session was cut short.
- **Step back:** execution below 60%, or RPE 3+ above plan, or a pain note.
- **Faster than the band at or below the planned RPE on two sessions in a row:** suggest a threshold update (feeds the Accept flow), rather than only stepping up.
- **Deload week:** one step back, fewer reps. **A break of more than 10 days:** two steps back.
- **Starting step (agreed: option a):**
  - At go-live, the app matches the last 6–8 weeks of quality sessions to the nearest step of each ladder, using reps, durations and execution. For example, Wed 16 Dec Intervals 8 × 2 min incline 3% is about I1–I2, so Intervals starts at I2.
  - It shows the suggested starting step per ladder once for the user to confirm or change.
  - **Rep reading (#2337):** races never count (linked to a race, typed race, or a completed race of the same date and distance). Reps are read from the planned structure when the run is matched to a planned session, else from the laps (auto-laps that split one rep merge; warm-up, cool-down and recovery laps are left out), with the reps in the workout name only confirming the laps or breaking a tie. Effort is power against CP, else pace, else heart rate (heart rate on incline or treadmill sessions without power). Tempo-intensity reps of 5 min or longer are Threshold, not Intervals. The banner lists every session used with date, name and reps; with none it says so and suggests the first step. Unconfirmed suggestions are recalculated; confirmed or set steps never change.
  - A manual override per ladder lives in Plan settings › Advanced.

## Strength time (#2346)

One owner: `session_schema.strength_minutes`. Drafts, the drawer, the editor, week totals and TSS all use it.

- Time = warm-up + for each exercise: sets × (work + rest) + 1 min to change exercise. Work is `time_s`, else reps × 3 s; both sides count for one-sided (`side: each`) exercises.
- Rest, unless the section has its own `rest_s`: 150 s for heavy main lifts (6 reps or fewer, RPE 7 or higher); 75 s for other exercises; 45 s for core and holds.
- Warm-up: 8 min when the session has a heavy lift, else 5. A warm-up section in the session replaces it.
- A stored duration is used only when the session has no sets. Minutes typed in a section win. Done sessions keep their real duration.
- TSS follows the minutes by the existing RPE method. The basic templates (`slot_catalog.FALLBACK_STRENGTH`) store no duration or TSS: A about 45 min, B about 40, Light 20-25.

## Strength (agreed)
- **Use the existing strength templates.** No new hard-coded templates in week_draft.
  - The templates are managed in the admin plan library.
  - Each template gets a slot tag: Strength A · lower, Strength B · upper/core, Light, or Plyo step P1–P4.
  - Layer 2 picks by tag and phase: A/B alternate in build/peak, Light in deload/taper. Plyo steps follow the ladder.
- **Equipment:** full gym, with barbell and dumbbells the normal kit. Templates should stick to barbell, dumbbell and bodyweight exercises; the swap feature covers anything else.
- **Prescribed by sets × reps @ RPE, no weights.** For example: Back squat 3 × 5 @ RPE 8. The user picks the weight.
  - RPE by phase: build 7–8, peak 8, deload 6–7, taper 6.
  - Reps by phase: build 5–6, peak 3–5 on the main lifts.
  - Deload: about 20% fewer sets. Taper: Light only.
  - The card shows the last logged set as a hint only, for example last: 60 kg × 5 @ RPE 7. No suggested kg.
- **Anchors are tracked** (estimated 1RM trend from logged sets, through axis_strength) for progress views. They don't set the drafted weights.
- **Placement:** heavy A is never the day before the long run or intervals. Doing it on the same day after a quality run is fine.

## Feedback rules (agreed)
- **The current week's drafts and sessions never change automatically.**
  - Signals collect during the week and apply when the **next week is drafted**.
  - A pain note shows a notice on the Week board (no change). The user edits by hand if needed.
- **Two in a row:** single bad sessions don't trigger anything.

| Signal | Applied to next week's draft |
|---|---|
| RPE 2+ above plan on 2 sessions in a row | easy runs −10–15%; the quality slot repeats or drops a step (ladder rules) |
| Long run RPE ≥ 8 or cut short, 2 in a row | the long run repeats its length, no race-pace segments |
| Pain note (keyword rules; the optional LLM improves reading) | no plyo; the first quality becomes easy + strides; a check-this notice until cleared |
| Feet ≥ 2 in the check-in | no plyo; light calf work |
| Poor sleep 2+ nights or low motivation (check-in) | the second quality becomes easy + strides |
| Freshness very low (TSB under about −25) | one fewer hard day |
| Run type corrected to a lower type in review | counts as missed for the ladder |

- **Missed sessions are skipped, never made up.** A missed quality session repeats its step next time. A missed long run keeps the same length (no +10%).
- Every changed slot carries its reason on the card (for example: Adjusted: calf note on Sat review).

## Weekly check-in (agreed)
- **When:** the check-in opens **Sunday** (after the long run) for the coming week.
- **The Next week block has four fields:**
  - **Days I can't train:** they become that week's blocked dates (No training / Easy only).
  - **Hours available:** starts from the Plan settings value.
  - **Soreness:** chips (calf · achilles · shin · knee · hip · back · none), each light or real.
  - **Focus:** Normal · Easier week (about −15% target) · Push a bit (+5%, never above the ramp limit).
- **Completing the check-in drafts next week,** using these inputs plus the week's feedback signals. The draft shows: Built from your check-in: … .
- **No check-in:** the Monday 00:05 job drafts with defaults, and the Week board shows: Check-in not done · draft used defaults.
- **Late check-in** (after the Monday auto-draft): it re-drafts the week only while nothing in it has been kept or done yet.

## Layer 3: LLM improves the draft only (agreed direction)
- Keep the provider already configured in llm.py, with the fast tier. Sending notes to it is OK. There is a toggle in Advanced.
- **No coach messages or week summaries.** Conversation belongs to the consult feature.
- **The LLM's only output is structured draft edits.** Python checks and applies them:

| Edit | Example | Python check |
|---|---|---|
| **Flags from notes** | calf · real · from Sat review | area and severity from fixed lists |
| **Constraints from free text** (check-in note, review notes) | busy Wed → max 30 min · treadmill only this week · hotel gym Fri | constraint types from a fixed list: day off, max minutes, time of day, environment (treadmill / outdoor / hotel gym) |
| **Option pick per slot** | Thu Threshold: 2×15 tempo instead of 5×6, since last 2 threshold sessions were cut short | must be one of the 2–3 options layer 2 offered |
| **Day swap** | move Thu quality to Fri (note: busy Thu) | hard days ≥48 h apart, no quality the day before the long run, no blocked days |
| **Exercise swap from the library** | calf sore → swap single-leg calf raise for hip thrust | must be in the template's swap list / exercise library, and equipment must fit |
| **Variety** | when two options are equal, avoid repeating the last 3 weeks | — |

- **Every applied edit shows a reason chip on the card,** for example ✨ Moved from Thu · note: busy Thu. Rejected edits are logged, not shown.
- **Flow:**
  1. Python draft v1 shows at once.
  2. One LLM call (8 s timeout, cached) returns the edits.
  3. Python validates them (TSS band, hours, hard days, phases, library) and applies the valid ones as draft v2.
  4. The changed cards animate. On a timeout or invalid output, v1 stays.
- **Measuring whether it helps** (admin): the share of AI-edited slots kept unchanged by the user vs non-AI slots, and the execution / RPE outcome of AI-edited sessions.
- Limits unchanged: at most 4 calls a week, the fast model, about 2–4k tokens.

### AI refinement as a proposal (Zeal's flow, agreed)
- **Draft the week always writes the Python draft first, instantly.**
  - A checkbox next to the button, **Refine with AI** (remembered per user), queues a refinement job.
  - Refinement can also be started by hand: More › Refine with AI.
  - **Web (PC) only.** The phone app always uses Python drafts, for a quick session in the gym.
- **Automatic drafts are Python only:**
  - the Monday 00:05 auto-draft of the current week;
  - the draft made when the Sunday check-in is completed (it shows the same Refine with AI checkbox).
- **The result is saved as a proposal. It never overwrites drafts on its own.**
  - When it is ready, a notice shows on the Week board and on Home: AI refinement ready · 3 changes · Review.
  - **Compare view:** per session, Python vs AI side by side, with the reason chip. Accept or Keep Python for each session, plus Accept all.
  - **Linked edits are one change:** a day swap touches two days and is accepted or kept as a unit.
  - Every accepted change is validated again against the current week first.
- **Proposals go stale and are not applied** when the week is edited after the refinement started (a hash of the base drafts no longer matches). They show: Outdated · refine again. Sessions that are kept or done are left out. Proposals expire when the week ends.

### Technical design (no LangGraph)
- **History:** LangGraph and pydantic-ai ran the earlier plan-suggestion orchestrators and were removed on 31 Jul 2026 after their A/B comparison ended. A LangGraph coach-facts pipeline is parked.
- This job is a fixed, short pipeline: one model call with deterministic steps around it. A graph framework would add dependencies and latency for no gain.
- **Plain Python worker job, refine_week_draft, on the existing job_queue:**
  1. Context (Python): phase, ladder steps, last 2 weeks' execution and RPE, flags, notes text, check-in Next week block, constraints, equipment.
  2. Options (layer 2): 2–3 valid variants per slot, the swap lists, the allowed day moves.
  3. One call: llm.complete_structured(json_schema = DraftEdits, fast tier, 8 s timeout). The output is a list of typed edits: flag, constraint, pick, day_swap, exercise_swap, each with a reason of at most 60 characters.
  4. Validate (Python rules): option ids, the TSS band, hours, hard days 48 h, phases, the library, equipment. Invalid edits are dropped and logged.
  5. Optional single repair call with the validator's errors, if time is left in the budget. Off by default.
  6. Save the proposal and notify.
- **Tables:**
  - draft_proposals: id, user, week_start, base_hash, status (pending · ready · applied · stale · failed), model, latency_ms, tokens, created_at;
  - draft_proposal_items: proposal, session refs, kind, before / after JSON, reason, group_id, decision.
- **Admin metrics:** kept-unchanged rate of AI-accepted sessions vs Python sessions; the execution and RPE of each.

## Open points (to discuss next)
- Layer 3 scope and limits.

## X-4 (#2312): strength content comes from tagged templates

- `week_draft.py` holds no session literals. Strength and plyo content come through `template_slots` (tagged
  templates, `strength_a` / `strength_b` / `strength_light` / `plyo_p1..p4`) and `session_builder`.
- A tagged template keeps its sections (warm-up, main, superset, accessories, core) and prescription as written.
- `slot_catalog.FALLBACK_STRENGTH` is a last resort. The draft sets `structure.template_fallback`; the card and the
  drawer then show "Using the basic template · tag your templates in Plan library" (link to the admin plan library
  filtered to Needs tag). Non-admins see "Ask your admin to tag templates".
- The planned strength drawer shows each section's type, each exercise as sets × reps @ RPE, rest, and the last
  logged set as a grey hint.
- Admin plan library: "Needs tag" filter and a count badge (`untagged_count`).

## Session pills (#2314)

Each session card and drawer shows exactly two pills plus the state badge: a **kind** pill (Run, Strength, Plyo, Race, Rest) and a **detail** pill (slot or variant plus ladder step, e.g. `Intervals I1`, `Tempo T1`, `Long`, `Easy + strides`, `Lower (A)`, `Upper / core (B)`, `Light`, `P2`). The detail pill is omitted when it would repeat the kind word. Both come from the payload (`kind_label`, `detail_label`, built by `session_cards.kind_pill` / `detail_pill`); JS only renders them.

## Week board bars (X-5, #2313)

Replaces the four bars (thin TSS, thin km, stacked, dashed km). Two bars, km first, then TSS, each on one track: done (solid), planned or kept (medium), draft (striped). A target marker sits on the track (km = the week's planned km, TSS = the week target from Season); past it the bar continues in a warning tint. The right-hand line reads `0 done · 4.5 planned · 20.6 draft / 22 km`, with no legend row. Colours: km #3A8FB7, TSS #0F4C81. Targets come from the applied LoadPlanWeek via `week_targets`, never `week_load.prev_week`. All widths and text come from `board.bars` (`week_targets.week_bars`). A small line under the bars shows strength: `Strength 1 of 2 · gym load ~30 (estimated)`. The last-week compare rows are removed.

## Refine one session with AI (X-7, #2315)

- The session drawer has **Refine with AI** for one planned session, draft or kept (not done). Same pipeline as `refine_week_draft`, scoped to that session (`services/refine_session.py`): options from layer 2 for that slot, the allowed exercise swaps, and day moves only when the user ticks **Allow moving it**. One LLM call, validated by `refinement_validation.validate_edit`. It counts toward the weekly limit of 4.
- The result is a proposal in the drawer in the 20c compare layout (Python vs AI, reason, Accept or Keep). Accept re-validates and writes through `refinement_validation._write`. A kept session stays kept (its `plan_source` and status are not touched). A changed session makes the proposal stale.
- This changes the earlier rule "sessions that are kept or done are left out": kept sessions are now refinable **one at a time**. Whole-week refinement still skips them.
- When refinement is unavailable the drawer says why, with a link: user setting off (Plan settings › Advanced), AI off on this server (`LLM_COACH_ENABLED` or keys), switched off by admin (kill switch), or the weekly limit reached. Endpoints: `GET /api/session-refine/availability`, `POST /api/session-refine/{id}`, `POST /api/session-refine/proposal/{pid}/accept|keep`.

- **Season checks chip (X-8, 22 Dec).** Performance › Season shows one chip (`⚠ 2 checks ›`) that expands to a compact list, replacing a banner per capped week. Weeks that have ended produce no check. Text is plain words from `build_load_plan` (`checks[]`: `18 Jan · load held back to stay within 1.3x your recent weeks (CTL 32.7 instead of 34.2).`); the technical cause is the item's tooltip (`detail`). `warnings[]` stays for other callers. The chart and load rules are unchanged.

- **Quality ladders you can read at a glance (X-9, 22 Dec).** Each ladder on Performance › Season shows `Now: I2 · 8 × 2 min at 4:05–4:15/km · 280–300 W · next: I3 · 9 × 2 min`. Pace and power come from `session_builder.build_quality` (the owner of zone targets); the UI does no maths. Tapping a step shows its full session (warm-up, work, recovery, cool-down) and **Set as current step** (`POST /api/plan/ladder-state`, writes `user_ladder_state`, source `confirmed`). The last attempt line shows date, execution %, RPE and the decision (step up / repeat / step back) from `ladder_state.step_rule`. While any ladder is `suggested`, a banner shows the S-5 suggestion with its sources (`We suggest T2 · I2 · R1 from your last 8 weeks · Confirm · Change`); Confirm writes all three as `confirmed`. Until then drafts say `Unconfirmed start` instead of `stored ladder step`. The same component (`ladderSummaryHtml`) renders in Plan settings › Advanced, replacing the +/− stepper. `GET /api/plan/ladder-state` now also returns `panel` (the `season_panel` payload). Progression rules are unchanged.

## Week board menu (#2318, sprint 187)

- **More** holds Keep all drafts, Discard drafts, Refine with AI now, Import coach week, Export and **Plan settings** (the same drawer as Performance › Season). It no longer holds Show skipped.
- **Show skipped (N)** is a chip in the board legend row, shown only when the week has skipped sessions.
- A ⚙ next to the WEEK TARGET opens Plan settings.

## Run sections: lean stored shape (#2322)

A run section stores only what the athlete or the plan decides. Everything else is derived when the
session is read (`backend/services/run_derive.py`, the one owner), from the athlete's current thresholds
and, for `race_pace`, the goal race pace.

| Stored | Values |
|---|---|
| `name` | text |
| `kind` | `warmup` · `main` · `cooldown` · `reps` (`type` stays beside it: `warmup`, `run_main`, `cooldown`, `interval`) |
| `zone` | `easy` · `steady` · `tempo` · `threshold` · `race_pace` · `hard` |
| `params.minutes` **or** `params.distance_km` | one of the two, never both |
| reps: `params.rounds`, `params.work_s` **or** `params.work_m`, `params.rest_s`, `recovery_kind` | `jog` · `walk` · `stand` |

Never stored on a run section: `params.pace_target`, `params.power_target`, a `target` block, distance
derived from minutes. A threshold change therefore updates every future session on its next read, with no
re-draft. Derived values are returned next to the lean fields: `card_lines` (week payload, drafts),
`derived` on `GET /api/plan/revamp-planned-editor/context` and on `POST /api/sessions/validate`.

Chips (derived): `Warm-up`, `Main · Tempo / Intervals / Long / Easy / …`, `Reps`, `Cool-down`. Strength
sections keep their own types; `STRAIGHT SETS` never appears on a run. Pace reads fast–slow (`6:00–6:40/km`).

Migration `2a5dac0fac8e_lean_run_sessions` rewrites planned and draft run sessions (`session_v2` and the
mirrored `structure`). Done workouts are not touched. The downgrade is a no-op (dropped values were derived).

## Session type change and derived duration (#2330)
- **One owner:** `backend/services/session_type.py` (`apply_save`). Every save path (PATCH `/api/planned-sessions`, editor, phone, AI refinement) goes through it. PATCH accepts an explicit `session_subtype` (easy, recovery, easy_strides, tempo, threshold, intervals, race_pace, long, A_lower, B_upper_core, light, plyo).
- **New type:** slot, variant, ladder_step, why, target RPE and run_subtype change together; the name follows unless the athlete typed their own.
- **Sections-only save:** when the main section's zone no longer fits the stored slot (a tempo whose main section is now zone easy), the session is reclassified from the main section. The old slot is never left in place.
- **Ladders:** leaving a ladder slot drops `ladder_step`. Entering one takes the user's current step only when the work matches that step, otherwise no step. The ladder's stored step (`user_ladder_state`) never moves here.
- **`changed_from`:** payload field (for example "Tempo T1") for the drawer note on board 22a; hidden once the session is done.
- **Duration:** `duration_minutes` is the sum of the sections (`run_derive.section_seconds` for runs, section minutes for strength/plyo; a session with no section minutes keeps its stored duration). Applied on save and on read (`_planned_session_dict`, `training_load._planned_duration_minutes`). 
- **Repair:** `scripts/repair_session_types.py [--dry-run]` fixes planned and draft sessions, skips matched/done ones, is safe to run twice and prints a count.

## Fixed sessions: draft around what is kept (#2331)

`preview_week` and `apply_draft` load the week's kept (mine / support), coach and done sessions with
`week_draft.load_fixed_sessions` and pass them to `draft_week(fixed=...)`. Preview and apply therefore return the
same plan.

- Fixed sessions count towards run count, km, TSS, hours, quality sessions, strength, the long run and plyo. The
  draft fills only what is left. TSS and km come from `week_slots` (never recomputed elsewhere); a done workout
  keeps its own TSS and km.
- Placement rules see them: hard days 48 h apart, no quality the day before a long run (kept or drafted).
- A kept quality run uses a quality place; a kept easy run does not. A kept long run means no second long run.
  Races and done sessions earlier in the week are handled the same way.
- No draft is placed on a day that holds a fixed run, race or other session.
- A draft note says what was kept: "Built around your Wed run."

## Discard and Undo (#2331)

`DELETE /api/plan/weeks/{week_start}/drafts` returns `drafts` (the discarded rows' content, ids and days).
`POST /api/plan/weeks/{week_start}/restore-drafts` re-creates exactly those rows. Discard writes a
`week_draft_discards` row; `ensure_week_drafted` and the Monday auto-draft skip a week that has one. An explicit
Draft the week, or Undo, clears it.

## Session editor: type switch and full preview (#2333, board 22b)

- **Type pill** in the editor header (same size as day, RPE and the time · TSS chip). Types come from
  `GET /api/sessions/types` (`session_type.type_options`): Run · Easy, Tempo, Threshold, Intervals, Race pace, Long,
  Easy + strides, Recovery; Strength · Lower (A), Upper / core (B), Light; Plyo.
- Choosing one calls `POST /api/sessions/change-type` (`session_type.change_type`, a preview of `apply_save`; nothing
  is stored). It returns the whole session, name, label, zone, RPE and a change notice. The Form, JSON and preview
  update together. When the new type is a ladder slot and the work does not fit, the user's current ladder step is
  offered as the content. The editor keeps the old JSON for **Undo** inside the editor. Nothing is saved until Save.
- **Preview** text comes from `POST /api/sessions/validate` → `preview` (`session_cards.preview`): strength and plyo rows
  show `sets × reps @ RPE`, `× n s`, or `× kg` when the athlete entered kg, plus the last-time hint; run sections show
  chip, minutes, pace and power; the total line is `minutes · km · TSS` or `sets · minutes · TSS`. JS does no maths.
- The edited row is highlighted; tapping a preview row opens the Form and focuses its fields.
- Footer: More (Duplicate, Save as template, Delete with a confirm) left; Cancel and Save right. Cancel with unsaved
  changes asks first.

## Draft options and session priority (#2334, boards 22c to 22e)

**Options for one week.** `POST /api/week-draft` and `/api/week-draft/preview` take an optional `options` object. No options = the quick draft, unchanged.

| Option | Values | Reuses |
|---|---|---|
| `days` | 7 entries: `run`, `long`, `rest`, `none` (none = cannot train) | `none` days go through `checkin_next_week.draft_settings` (blocked ranges); the rest become the week's day roles |
| `run_count` | 3 to 6 | exact run count; km-first fitting so the fit step never adds or drops a run |
| `hours` | > 0 | `draft_settings` → `hours_available` → the hours cap |
| `strength_sessions` | 0 to 2 | strength mix |
| `quality` | ordered ladder slots, first = highest priority | replaces the phase pair for this week |
| `long_minutes`, `long_variant` | 30 to 150; `easy`, `faster_finish`, `race_pace` | the long-run growth cap and floors still apply |
| `strides`, `plyo` | on / off | |

Options override the check-in inputs and the plan settings for that week only; the settings are never written. The options used are stored in `week_draft_options` when the draft is applied, and `GET /api/week-draft/defaults` returns them as `stored_options`. A quick draft clears them.

**Refusals (422, `{field, reason}`):** unknown option, out-of-range value, a ladder listed twice, more runs than run days, quality in a week whose phase allows none, more quality than the week's maximum. **Placed as near as possible, with a note:** a long run longer than the growth cap (held to it), a quality list longer than the maximum (cut), a faster finish or race pace in a taper / recovery week (stays easy), a run count the days and the 48 h rule cannot hold. The 48 h rule, blocked and recovery days stay with `draft_week`.

**Defaults** (`GET /api/week-draft/defaults?week=`): the values quick draft would use (days, run count, hours, strength, quality order), the ladder steps with pace and power (`ladder_state._step_words`, the owner), the maximum quality sessions (`week_slots.quality_count`), and the long run as shorter / suggested / longest allowed.

**Session priority (Add to plan).** One row per user in `session_priority`: slot, step, target (`NULL` = next draft, or a given week). `week_slots.with_priority` gives it the first quality place in a build or peak week, before the phase's normal choice; the phase's choice for the same slot is dropped and the rest move down (threshold becomes second behind race pace in the late stage, intervals in the mid stage). In a recovery, taper, race or fully blocked week, or one with recovery days, it waits and the draft note says why. Quick draft, guided draft and the Monday auto-draft all read it.

Life of a priority: **added** (`POST /api/plan/session-priority`), **drafted** (row stays), **discarded** (row stays, so the next draft brings it back), **kept or done** (a kept, coach or done session with that slot and step ends it), **undone** (`DELETE /api/plan/session-priority`). For "this week" it proposes the session as a draft: it replaces a drafted quality session, never a kept, coach or done one; when the only place is a kept session or the phase allows none it answers 409 with a reason and `offer: next_draft`.

**Ladder-state payload.** Each ladder carries `plan`: `{status: in_plan, date, date_label, week_start, state}`, `{status: priority, step, target_week}` or `{status: none, can_add, suggested_from}`. `suggested_from` is the first build or peak week from the phase owner (`null` when it has none). The old waiting and not-in-plan phrases are gone from the app; `decision_chip` is empty when there has been no attempt.

## Draft the week menu and Guided draft dialog (#2335, boards 22c, 22d)

**Menu (web Week board only).** `Draft the week ▾` opens Quick draft (one tap, as before), Guided draft and the checkbox *Then refine with AI*. The checkbox keeps the old draft-and-refine behaviour (`RefineAI.setChecked` / `startRefine`) and is disabled, with the reason shown, when AI refinement is off. Home and the phone app keep the one-tap quick draft. Code: `frontend/js/v3-guided-draft.js`.

**Guided draft.** Three steps (Days, Sessions, Review) and a live preview. Every answer starts from `GET /api/week-draft/defaults`. The dialog sends **only the answers the athlete changed** as `options`, so Next, Next, Create draft posts no options and is the quick draft. The preview is `POST /api/week-draft/preview`, debounced (250 ms); a reply older than the latest request is ignored. The same options go to `POST /api/week-draft` on Create draft, so Step 3 is what is created.

**One owner per number.** The preview carries `totals` (`run_km`, `minutes`, `duration_label`, `run_count`, `strength_count`, `hours_cap`), `checks` (`hard_days`, `long_share`: `ok` + text) and `kept_sessions` (id, date, type, name, minutes). They come from `week_draft._review_summary`, reusing `hard_days_check`, `long_run_share_check` and `_item_km`. The dialog does no pace, power, km, TSS or duration maths.

**Behaviour.** Changing the run count adds or removes run days (never a kept day); tapping days (Run → Long run → Rest → Can't train) sets the count. At most `max_quality` sessions can be ticked; the other rows are disabled with "Untick one to add this". Kept sessions show on their day in every step, marked *kept*, and that day cannot be tapped. Back keeps the answers. Closing after a change asks first; Escape closes (or answers the question), Tab stays inside the dialog and focus returns to the button.


**Season 22e (#2336).** Performance › Season order: chart, then Races (tabs Upcoming · N / History · N; History shows the last 4, newest first, then Show all N; the tab is kept for the session; no upcoming races opens History) beside race detail, then Quality ladders beside the Goal ladder (one column under 1000 px). History's Use switch calls `POST /api/races/{id}/calibration/exclude`; a race without a calibration shows a dash. Add to plan popover: `GET /api/plan/session-priority/options?slot&step` returns `next_draft.available` and `this_week` `{available, replaces, reason, date, week_start}` (same rules as `propose_for_week`, changes nothing); This week then goes to `/training-log?tab=plan&week=<monday>&highlight=<date>`. Goal-ladder board nodes carry `step`, `met` (the estimate already meets the step), `race_id` and `needs_race` (a step without a race gets Pick a race). All maths stay in the owners (`ladder_state`, `session_priority`, `goal_ladder`).

## #2338 clean-up rules

- Cards show one kind pill and one detail pill; the separate slot / ladder-step row is removed from `session-card.js`.
- The Week header `phase_label` comes from `v3_load_plan.live_phase_label` (built by `phase_label_from_days`), not the stored `load_plan_weeks` label.
- Script/CSS `?v=` strings are content hashes written by `scripts/stamp_asset_versions.py` (run after `build_home_bundle.py`); `tests/test_2338__script_version_consistency.py` fails on drift.
- `#v3-week-strip` reserves its height; the service worker shows a "Server unavailable" page with Retry for desktop navigations, phone pages keep the shell.

- **Minutes <-> km: one pace owner (#2348, 23 Dec).** `run_derive.zone_pace` is the only place minutes and km are converted (derive_section, section_seconds, the duration / TSS estimate, drafts, week km, cards, drawer, phone). The pace is: race pace = goal race pace; otherwise the athlete's own time-weighted average pace for the zone over the last 8 weeks (`run_derive.average_zone_paces`, from laps; races, treadmill and trail runs excluded; needs at least 3 runs or 60 min in the zone), kept inside the zone range (or at its nearest edge); otherwise the middle of the zone range. The field the athlete typed (minutes or distance_km; work_s or work_m for reps) is the one stored and the other is worked out on read (shown as AUTO in the form). Clearing the typed one hands over to the worked-out one. The line under each section names the pace used and its source (`pace_note`). Changing the zone keeps the typed value.

## Run session editor, board 23a (#2349)

The editor for run, strength and plyo sessions has one header, footer, dialog and tab behaviour. Board 23a wins over 22b.

- **Header:** the name on the first line, **⋯ More** and **✕** on the right. More opens downwards: Duplicate, Save as template,
  Preview as the phone runs it, JSON schema, Format, Delete (red, last). The footer holds only **Cancel** and **Save**.
- **Right column, above Preview:** day, type, RPE and the minutes · TSS chip, all 36 px high on one line; under about 1000 px they
  wrap above the form. The total is shown once, in the preview; its method text is that line's tooltip. A valid session shows no
  status line; an error shows in red.
- **+ Section on a run:** Warm-up, Main, Reps, Strides, Cool-down, each a lean run section (kind, zone, minutes or km). Warm-up goes
  first, Cool-down goes last, the others after the selected section or before the cool-down. Defaults: 10 min easy, 20 min easy,
  6 × 2 min hard with 2 min jog, 6 × 20 s with 60 s easy, 10 min easy. Strength and plyo keep their own list.
- **Strength content never enters a run.** + Exercise is hidden on a run. `POST /api/sessions/validate` and the planned-session
  create / update endpoints refuse a strength section type or any exercises inside a run session (422, "A run can't hold strength
  exercises. Move them to a strength session."), whatever the source: Form, JSON, the phone or AI refinement. Changing a session
  from strength to run goes through the type change and is not affected. Done workouts are never touched.
- **Existing planned runs** that hold a strength warm-up or cool-down keep their minutes and become the lean run kind (migration
  `clean_run_strength_sections`, `run_derive.clean_planned_runs`). Any other strength section is kept and listed in the migration
  report, never deleted.
- **Form row of a run section:** drag handle, Section, Zone, Minutes, Km, remove. No Name field: the name follows kind and zone;
  a name set earlier or in JSON is kept and shown. Reps rows show count, work, recovery and recovery kind.
- **Reorder:** drag the handle (mouse, pen, touch) with a drop line; with the keyboard focus the handle and press up or down, the new
  position is announced. Works for strength sections too. **Remove** acts at once, with Undo.
- **Tabs:** adding, moving or removing a section, adding an exercise or tapping a preview row never changes the tab. In Form the new
  section scrolls into view and its first field takes the focus; in JSON the editor jumps to its lines. The last tab is remembered
  per user on this device; the first time the editor opens in Form.
- **Discard dialog:** a centred dialog above the sheet; the sheet behind is dimmed and inert (clicks, scroll, focus). Discard in red
  outline, Keep editing in navy with the focus. Escape means Keep editing. ✕, Cancel, Escape and a click outside use the same dialog,
  and so do Delete this session? and the template name.

## Log review card and the row below (#2350, board 23b)

- Type and plan chips are 36 px high with one radius and text size. RPE squares are 32 px; the chosen one is navy with lime text. The right column is 160 px: Save full width (36 px), Skip and Note two equal 32 px buttons below.
- Saving a type, RPE, note or plan link fires one `review:changed` window event with `{id, source, field, ...server values}`. `source` is `card` or `row`. The Log list updates that row and its week header in place with a short highlight (no month reload); Home and the Week board reload on the same event; the card follows a row change for the same session.
- A failed save puts the old value back and shows a red message with Retry. The entrance class is `lr-entering` (the Enter key label is `lr-key`).

## Duplicate runs and the fitness series (#2354)

- A pair is two runs of one user on one day from different sources. **Likely**: duration and distance both within 10 %. **Possible**: both within 30 %, or (when a metric is missing) overlapping in time. Nothing merges without the user; Keep both is stored in `workout_dedupe_decisions`.
- Merge keeps one run with the best data of both and moves splits, plan/race/review links to it; TSS counts once. The other row gets `workouts.hidden_at` (never deleted). `workout_merges.undo_json` restores the exact original rows on Undo.
- Every reader of `workouts` skips `hidden_at IS NOT NULL` (ORM filter in `models.py`; raw SQL carries the clause).
- reconcile.py falls back to the same likely rule when start times are missing or more than 5 minutes apart.
- Fitness: every CTL/ATL computation starts at the user's first TSS workout (`_canonical_series_start`), and a stale day makes all later days in the range stale. Stored series equals `compute_load_curves(daily_tss_series)` within 0.1.

## Season layout, board 24d (#2358)

- Below the season chart (unchanged): two columns, 5 : 7. Left: Races above Quality ladders. Right: race detail above Goal ladder. Under 1000 px: one column in the order races, race detail, quality ladders, goal ladder.
- Both columns end on the same line (2 px at most). The gap-to-goal chart takes the spare height, between 220 and 420 px, measured in `fitColumns` (`v3-season.js`). If the left column is the shorter one, the ladder rows and the goal-ladder checkpoint grid share the space evenly. It runs after every render, on resize and on "How steps move".
- One 16 px gap between all cards. Quality ladder rows are compact: step boxes fill the full width, status or Add to plan sits right of the current session, How steps move is top right. Goal ladder: steps left, checkpoints in a two by two grid right; Edit steps and Change goal stay on one line. Goal check is one line with Keep and Set.
- Race detail leaves its readiness row place between the figures and the gap chart (BB-6 fills it; layout needs no change then because the chart absorbs the height).
- Home: Daily check-in, Fitness signal and Load balance have equal heights and fill their cards (radar and load trend take the spare height). Rules for all pages: DESIGN.md "Page layout rules".

