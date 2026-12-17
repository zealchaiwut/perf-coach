# Sprint N (sprint-175): PRD blockers, consistency fixes, release checklist

## Context

The 16 Dec review of UAT says the revamp isn't ready for PRD yet. The core flows work on real data, but six blockers remain:

1. Strava isn't configured on the UAT server, so it hasn't synced since 10 Dec.
2. Draft sessions don't open.
3. Home, Performance and Season are 3–8 times over the speed budget.
4. A few numbers a user would act on are wrong: next-week draft TSS, the Home race card week target, strength anchor targets, the half-marathon trend.
5. The race link shows the race name on the calendar but not on the Log list.
6. Home Your days lists today's session twice.

There are also format and layout slips, and the release checklist doesn't exist yet. This sprint fixes them and ends with a release dry run on a PRD copy.

Review: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md. Labels: sprint-175, revamp-v3, sprint-n-prd, area, P0 where marked.

## N-1 → #2213

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend + ops

## Problem
- Settings › Connections on UAT shows: Strava Disconnected · Strava OAuth is not configured on this server: Set STRAVA_CLIENT_ID, STRAVA_CLIENT_SECRET, STRAVA_STATE_SECRET in .env.
- The last Strava sync was 10 Dec 17:05. Since then only Stryd data arrives: the 16 Dec run has no max HR or elevation.
- PRD would fail the same way if its env misses a value.

## Scope
Required env list
- One list of required env vars per provider and feature (Strava, Stryd, LLM transport, Google Drive sleep, Hermes, REVAMP_UI, database URLs, the worker), in one new module, backend/config_required.py. Today the names are read ad hoc in backend/main.py and backend/services/strava.py; .env.example is the current reference.
- docs/release/env.md (new) is generated from that list.

Start-up check
- On start, check the list. For a provider the user has connected, a missing secret:
  - logs an error;
  - shows a red banner on Settings › Connections and in the sync pill, naming the missing variable (never its value);
  - is reported by a new health endpoint GET /api/health/config as ok or missing, with names only (the existing health routes are in backend/main.py).
- The server still starts, so the other providers keep working.

Parity check
- New scripts/env_parity.py compares two env files (or two running servers via /api/health/config) and prints missing or extra names only.
- It is used in the release checklist (N-12).

UAT
- Set the Strava values on the UAT server (the owner provides the secrets; the agent does not invent them).
- Then run Sync now, and backfill Strava from 10 Dec so the 10–16 Dec runs get their Strava fields and are merged with Stryd as usual.
- If the secrets are not available to the agent, stop after the code and write the exact steps for the owner in the PR.

## Acceptance
- [ ] With a Strava variable removed, Settings and the sync pill name it, and /api/health/config reports it.
- [ ] With the variables set, Strava syncs. The Wed 16 Dec run shows max HR and both sources.
- [ ] env_parity.py output for UAT vs PRD is in the PR.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 1.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-2 → #2214

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: frontend
Board: WeekClick (board 12b), SessionDrawer (board 15)

## Problem
- Clicking the draft Easy 35 min on Sat 19 Dec shows Could not load session.
- GET /api/planned-sessions/{id}/drawer (backend/main.py) returns 200, so the drawer code fails to read the draft response.
- Kept planned sessions and done sessions open fine.

## Scope
- Find the failing branch in the shared drawer (frontend/js/v2-session-drawer.js and frontend/js/lib/session-drawer-view.js) for state draft. Likely a missing field (no plan_source, no sections, no matched workout), or a draft id path. Rebuild frontend/js/home-bundle.js after the change.
- Drafts open the planned variant with:
  - a Draft chip;
  - Day, Duration and TSS tiles;
  - the section cards;
  - the footer Keep, Edit and Discard (Discard with an inline confirm).
- The drawer never shows a bare Could not load session. On a real failure, show the reason and a Retry button, and log the response to the console with the session id.
- Add Playwright: open a draft from the Week board, the next-week strip, Home Your days, and the Log calendar.

## Acceptance
- [ ] On UAT, the Sat 19 Dec draft and the Thu 24 Dec next-week draft open with their tiles and sections, and Keep works from the drawer.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 2.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-3 → #2215

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend

## Problem (measured on UAT, 16 Dec)
- /api/home/revamp?part=fast: 2.5 s.
- ?part=slow: 3.3 s.
- /api/performance/page: 6.5 s.
- /api/v2/season/overview: 3.8 s.
- /api/sync/status: 0.7–0.9 s.
- Budgets from sprint J: snapshot 120 ms, cold 900 ms. Status shows Loading… cards for several seconds.

## Scope
Measure first
- Add per-section timing (ms and query count) to the Home builder (backend/services/revamp_home.py, build_home_v4), the Performance page (backend/routers/performance_axes.py) and Season overview (backend/routers/v3_season.py, backend/services/season_overview.py), logged on every live compute.
- Put the numbers before the change in the PR.

Home
- Find why the durable snapshot (backend/services/home_cache.py get_or_snapshot, and the summary_cache table) is not served:
  - is the precompute worker running on UAT;
  - is the snapshot key or signature changing every call;
  - is it dropped by too-wide invalidation?
- Fix it so a normal load is a snapshot read.

Performance page and Season overview
- Serve from the existing durable caches the worker already warms: performance_scores in summary_cache, radar, race predictions, race_list, projection.
- Add a snapshot for each like Home (one SELECT), with the same invalidation hooks.

sync/status
- /api/sync/status (backend/main.py) reads the stored provider state; no live provider call in this request.

Budgets (on UAT data)
- Snapshot under 150 ms.
- Cold under 900 ms for Home, under 1.5 s for Performance and Season.
- sync/status under 100 ms.
- A test fails above the measured query-count ceiling plus 10 percent.

Frontend
- Status cards render from the first response; no extra round trips for the two Loading… cards.

## Acceptance
- [ ] A before and after table for each endpoint on UAT (warm, snapshot, cold).
- [ ] Status shows no Loading… after first paint.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 3.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-4 → #2216

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend

## Problem
- Next-week drafts Easy 35 min (Thu 24, Sat 26 Dec) show ~118 TSS on the Week next-week strip and Home.
- The same session this week is ~29 TSS.

## Scope
- Draft TSS comes from the same estimator as planned sessions (type, duration, intensity): backend/services/training_load.py estimate_planned_session_metrics, shown through backend/services/revamp_home.py planned_tss_display. Never from a share of the week budget.
- Find where next-week drafts get 118 (likely backend/services/week_draft.py, which writes target_tss and estimated_tss from a passed tss, for example a recovery week target split across few sessions) and remove that path.
- Add a guard in the estimator owner: an Easy run's TSS per hour is within the user's easy range, from the existing estimate.
- Re-estimate every existing draft in the database once, with a report of before and after.

## Acceptance
- [ ] On UAT, every Easy 35 min draft shows the same estimate (about 29 TSS) on Week, the next-week strip and Home.
- [ ] Tests cover this week, next week, and a recovery week.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 4.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-5 → #2217

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend
Board: HomeE (Next goal race)

## Problem
- The Home race card checklist says Bangsaen21 week target 263 TSS.
- The Week board and Season say 114 for 14–20 Dec (274 with the race).
- 263 is the target for the week of 21 Dec: the card reads the next week instead of the race week.

## Scope
- The checklist line (backend/services/revamp_home.py _v4_race_checklist) reads the race week's target from the same function the Week header uses, revamp_week_load in backend/services/revamp_load_plan.py, for the week that contains the race date.
- Say race not included, the same as the Week header.
- Same-number test: Home race card week target equals the Week header target for that week.

## Acceptance
- [ ] On UAT, the line reads Bangsaen21 week target 114 TSS (race not included).

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 4.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-6 → #2218

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend
Board: HomeE (This week strip)

Note: M-5 (#2202) targeted the same bug and shipped in sprint 173 after the review was taken. Check UAT first; if the strip is already right, this issue is the race-week test plus the UAT check below.

## Scope
- Same as M-5:
  - done shows 0 when nothing is done;
  - the target comes from the Week header function (revamp_week_load in backend/services/revamp_load_plan.py);
  - the number card and the strip match.
- On UAT for 14–20 Dec it reads 81 / 114 TSS · race 160 apart.

## Acceptance
- [ ] The strip equals the Week header on UAT.
- [ ] A test covers a race week.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 4.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-7 → #2219

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend
Board: Status (strength anchors), HomeE (strength anchors)

## Problem
- Single-leg deadlift target 58.4 kg (0.65 × body weight 89.8 kg) against a best e1RM of 13.3 kg.
- Calf raise target 107.7 kg (1.20 × body weight).
- That keeps the Strength axis at 23. The ratios look set for bilateral barbell lifts.

## Scope
- In the anchor owner, backend/services/axis_strength.py (normalize_anchor_lifts holds the default anchors, strength_ratio applies target_factor × trend mass), each anchor exercise carries its own body-weight ratio and a laterality flag:
  - single-leg or single-arm exercises use per-side load;
  - dumbbell exercises count the load as logged (per hand or total, as the exercise defines).
- Review the default ratios for the anchors in the library. Document each one with its source or reasoning in docs/calculations (strength anchors).
- Exercises with no sensible body-weight ratio (for example a calf raise on a machine) use a ratio to the user's own best over the last 90 days instead, and say so in the UI.
- Recompute the Strength axis once after the change, and report the old and new score.

UI
- The Status anchors row shows target, best e1RM and the ratio basis in one line, with no overlapping text: Not logged yet currently overlaps the Log link.

## Acceptance
- [ ] On UAT, single-leg deadlift and calf raise show targets that a 13 kg per-side lifter can reach, with the basis shown.
- [ ] The Strength score changes, with the explanation in the PR.
- [ ] No overlapping text in the anchors rows.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 4.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-8 → #2220

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend
Board: HomeE (Next goal race)

## Problem
- Home compares Adda Half (2:25:34, a C race run as a long run) with the Bangsaen21 estimate 1:58:34.
- It reads as a huge improvement, but it is not a like-for-like comparison.

## Scope
- The trend uses the last same-distance race run at race effort: A or B, or a C race marked raced. Skip C races marked train through or long run.
- If none qualifies, show the last race-effort result at any distance, converted through the existing race-equivalence function (backend/services/riegel.py riegel_project / riegel_half_equivalent). Otherwise hide the line.
- The rule lives in the race results owner (find where the Home race card builds this line, near _v4_race_checklist in backend/services/revamp_home.py, and move the selection rule into the race results service), so Season can reuse it.

## Acceptance
- [ ] On UAT, the line skips Adda and shows Nan Half 2:06:41 (1 Nov) → 1:58:34, or hides if Nan is not race effort.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, item 4.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-9 → #2221

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: backend + frontend
Board: HomeE (Your days), TrainingLog, SessionDrawer

## Problem
- The Log calendar shows Adda Half Marathon for 13 Dec, but the Log list shows Night Run · RACE.
- Home Your days lists Intervals 8 × 2 mins twice: under still to review and again under today.

## Scope
Display name
- One helper, workout_display_name, in backend/services/revamp_home.py beside the existing display_name (which only cleans a raw name string and stays as is): the race name when race-linked (source name as subtitle), otherwise the workout name.
- Every list, card, drawer and review row uses it: Log list, Log calendar, Week, Home, review panel, phone.

Suggested type
- A run with only an inferred type shows that type as a dashed suggested pill in the drawer header and review rows, with one-tap confirm.
- Today the card shows Intervals while the drawer pills are empty.

Your days
- A session appears once.
- If today's done session is unreviewed, it shows under today with the to review tag. The still to review group only lists earlier days.
- Dedupe by workout id in _v4_your_days (backend/services/revamp_home.py, called from build_home_v4).

## Acceptance
On UAT:
- [ ] the Log list shows Adda Half Marathon with Night Run as subtitle;
- [ ] the Wed 16 run appears once in Your days;
- [ ] its drawer shows Intervals as a suggested pill that confirms in one tap.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 1, items 5 and 6.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-10 → #2222

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: frontend

## Scope
- Dates:
  - Home next-week drafts show 2026-12-24: use Thu 24 Dec;
  - grep all pages for ISO dates in the UI.
- TSS: whole numbers everywhere (29.0 TSS, ~118.0 TSS → 29 TSS). Format through the shared helper (backend/services/score_format.py on the server, the matching frontend helper on the client).
- Durations: 35:00 → 35 min. Use format_duration_hms (backend/services/revamp_home.py) or the shared duration helper.
- Weights: e1RM 13.33 kg → 13.3 kg. One decimal for loads, through one helper.
- Source badges:
  - cards show letters S, D, R while the legend shows icons;
  - use the legend's icons (Strava, Stryd, Coach, Mine, Race) on every card, with a tooltip.
- Drawer footer: the workout id with copy moves into ⋯ More › Copy session id.
- Home Load balance: the missing space in 2 qualityAim about 2 easy. Make the line two parts.
- Log calendar week cell: 0 TSS · 0 km must not wrap; use a smaller line or two fixed rows.
- Home race card season line: names wrap to 3 or 4 lines. Use short names (from the race's short name field, or the first word plus year), and show at most the next four races.
- A lint test fails on an ISO date pattern, .0 TSS, or a raw mm:ss duration in rendered pages (Playwright text scan).

## Acceptance
- [ ] A Playwright text scan of Home, Week, Log, Season, Status and Trends on UAT finds none of the patterns above.
- [ ] Screenshots in the PR.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 2.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-11 → #2223

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: frontend
Board: TrainingWeekV2, HomeE

## Scope
- Week header: the ‹ and › buttons sit together on the left of the week title. Today › sits far right of the title block.
- Trends › Weekly load card: full width, or paired with a second card of equal height, with no empty half row.
- Home Strength anchors card: with two anchors, show the trend line for the first one and the rest as rows, with no empty area. Follow the board.
- Home Daily check-in: with no weight data, the 14-day trend area shows Log a weight to start your trend, not an empty box.
- Check each page at 390 px: no horizontal scroll, and nothing clipped.

## Acceptance
- [ ] Side by side with the boards on UAT at 1440 and 390 px.
- [ ] No empty half rows or blank boxes.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 3.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: none


## N-12 → #2224

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: ops + backend

## Scope
Write docs/release/checklist.md, then run it end to end on a fresh copy of PRD (scripts/copy_prd_to_uat.py, into a throwaway database). Record every result in docs/release/dry-run-<date>.md:
- Env parity: env_parity.py (N-1) between the target PRD env and UAT. No missing names.
- Migrations: apply every migration since the last PRD release in order. Record time, row counts before and after, and any lock longer than 5 s.
- Backfills on the copy, with counts and a sample check of 10 rows each:
  - session schema 2 conversion and its report;
  - race-link backfill;
  - draft TSS re-estimate (N-4);
  - strength axis recompute (N-7);
  - job retention prune (job_queue and worker_job_runs, added in #2208).
- Speed: the N-3 budgets measured on the copy, cold and warm, for Home, Week, Log, Season, Status and the editor.
- Feature flag: REVAMP_UI on for the PRD user only. With it off, legacy pages work, verified by a quick Playwright pass.
- Backup and rollback:
  - take a backup;
  - test the restore into another throwaway database (docs/backup-restore.md);
  - write the rollback steps (previous tag, migration down or restore).
- Docs:
  - update docs/pre-production-review-status.md (last updated 2 Aug) to the current state;
  - changelog entries for all sprints since the last PRD release.
- Post-deploy smoke test script (new scripts/smoke_prd.py, read-only checks plus one reversible write on a test record):
  - providers connected;
  - Home, Week, Log, Season and Status return 200 within budget;
  - a done session, a draft and a race drawer load;
  - numbers equal across screens for today.
- Do not deploy to PRD in this issue. End with a go or no-go summary for the owner.

## Acceptance
- [ ] checklist.md and dry-run-<date>.md are committed.
- [ ] Every item is green, or has an owner-facing note.
- [ ] The smoke script passes against UAT.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: section 5.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: #2213, #2214, #2215, #2216, #2217, #2218, #2219, #2220, #2221, #2222, #2223


## N-13 → #2225

> Every value comes from the function that already owns it, and every screen shows the same number for the same thing (Home, Week, Log, Season, Status, Trends, phone). Never add a second calculation. Fix a wrong number in its owner so every screen is fixed at once, and add a test that compares two screens for the same user and day.

Area: frontend

## Scope
Playwright on UAT data:
- Strava status and the Wed 16 run fields;
- open drafts from four places;
- the Home and Performance timing assertions;
- draft TSS equal across screens;
- the race card week target equal to the Week header;
- anchor targets and the score;
- the race-linked name in the Log list;
- the Your days dedupe;
- the suggested type pill;
- the format text scan;
- the layout checks at 1440 and 390.

Fail on:
- browser dialogs;
- console errors;
- text under 11 px;
- any value that differs between two screens.

Screenshots saved to docs/revamp/qa/<date>/sprint-n/.

## Acceptance
- [ ] All checks pass, and the screenshots are attached.

## Rules
- Evidence: docs/revamp/reviews/gap-2026-12-16-prd-readiness.md records what was seen on UAT (http://100.103.104.41:9001) on Wed 16 Dec 2026, with request timings. This issue's section: all sections.
- Design source: the design canvas at https://claude.ai/artifact/NEpYPsNTGH7ZPemzyk7nco (copies in docs/revamp/mocks/v3/). Where this issue and a board disagree, the board wins for layout and this issue wins for numbers and rules.
- Real data: acceptance runs on the UAT database as well as seeded data. These sessions are real: Intervals 8 × 2 mins x Incline 3% on Wed 16 Dec; the draft Easy 35 min on Sat 19 Dec; the next-week drafts on Thu 24 and Sat 26 Dec; Adda Half Marathon on Sun 13 Dec (Strava name Night Run); Bangsaen21 on Sun 20 Dec.
- No browser dialogs. TSS as a whole number with its unit. Dates as Sat 19 Dec. No text under 11 px. Playwright clicks real buttons inside every card or drawer it touches. Screenshots at 1440 and 390 px.

Depends on: #2213, #2214, #2215, #2216, #2217, #2218, #2219, #2220, #2221, #2222, #2223


