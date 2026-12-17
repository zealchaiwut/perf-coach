# perf-coach: gap review and PRD readiness, 16 Dec 2026

Checked in the browser on UAT, http://100.103.104.41:9001, Wed 16 Dec around 11:50. Pages checked:
- Training › Week (this week and next);
- Training › Log (calendar, list, review panel);
- Training › Trends;
- Home;
- Performance › Season and Status;
- Settings › Connections.

Sprint M (Home polish) is written but not run yet, so its items still show and are listed under 4.
Not tested: phone width (390 px), the PWA Gym tab offline, coach week import, Consult and Camera.

## Verdict: not ready for PRD yet

The core flows work end to end on real data:
- the Week board and Log calendar agree;
- drag works;
- the race link and race drawer work on the calendar;
- the session drawer is rich and loads;
- Season and Status are solid.

Six blockers below must be fixed and re-checked first, plus a release checklist (section 5). Estimate: one fix sprint, then the release pass.

## 1. Blockers (p0)

1. **Strava isn't configured on the UAT server.**
   - Settings › Connections shows Strava Disconnected · Strava OAuth is not configured on this server: Set STRAVA_CLIENT_ID, STRAVA_CLIENT_SECRET and STRAVA_STATE_SECRET in .env.
   - The last Strava sync was 10 Dec 17:05. Since then only Stryd data comes in: the 16 Dec run has no max HR or elevation, and runs show the Stryd source only.
   - This is an environment gap, so the same thing will happen on PRD unless secrets are checked at start-up.
   - Needs:
     - the env set on UAT;
     - a start-up check that refuses to start, or shows a red banner in Settings, when a connected provider's secrets are missing;
     - an env parity check between UAT and PRD.
2. **Draft sessions don't open.**
   - Clicking the Sat 19 draft Easy 35 min shows Could not load session.
   - GET /api/planned-sessions/{id}/drawer returns 200, so the drawer code fails to read the draft response.
   - Drafts are the main planning object, so this blocks planning.
3. **Speed is far over budget.**

   | Request | Time | Budget |
   |---|---|---|
   | Home /api/home/revamp?part=fast | 2.5 s | snapshot 120 ms, cold 900 ms (J-5) |
   | Home ?part=slow | 3.3 s | same as above |
   | Performance /api/performance/page | 6.5 s | — |
   | /api/v2/season/overview | 3.8 s | — |
   | /api/sync/status | 0.7–0.9 s | — |

   - The Status page shows Loading… cards for several seconds.
   - Needs: the precompute snapshot actually served, per-section timing, and budgets enforced for Performance too.
4. **Wrong numbers that a user would act on.**
   - Next week drafts Easy 35 min show ~118 TSS (Week next-week strip and Home). This week the same session is ~29 TSS.
   - The Home race card says Bangsaen21 week target 263 TSS. The Week board and Season say 114 (274 with the race). 263 is the week of 21 Dec.
   - The Home This week strip shows – / – TSS for 14–20 Dec (M-5, pending).
   - Strength anchors:
     - single-leg deadlift target 58.4 kg (0.65 × body weight 89.8 kg) against a best of 13.3 kg, which keeps Strength at 23;
     - calf raise target 107.7 kg;
     - the targets look built for bilateral lifts, so either the anchor or the ratio is wrong for single-leg moves.
   - Home half-marathon trend compares Adda (2:25:34, a C race run as a long run) with the Bangsaen21 estimate. It should skip races run as training (C, train through) or say so.
5. **The race link is half done.** The Log calendar shows Adda Half Marathon for 13 Dec, but the Log list still shows Night Run · RACE. Name and type must match on every surface (L-1 rule).
6. **Home Your days lists today's session twice:** Intervals 8 × 2 mins appears under still to review and again under today.

## 2. Data and wording consistency (p1)

- The Wed 16 run card shows Intervals (inferred), but the drawer header shows empty Type ▾ and RPE ▾ pills. Show the inferred type as a suggested pill (dashed) with one-tap confirm, the same as race RPE.
- Number formats break the rules:
  - raw ISO dates (2026-12-24) on Home next-week drafts;
  - decimal TSS (29.0 TSS, ~118.0 TSS);
  - a raw duration (35:00);
  - an e1RM with 2 decimals (13.33 kg).
- Source badges on cards are letters (S, D, R), but the legend shows icons (Strava, Stryd, Coach, Mine). Use the icons from the legend everywhere, or explain the letters.
- The session drawer footer shows the workout id with copy (a595e0fd… copy). That's a debug aid; hide it behind ⋯ More.
- Home Load balance line runs words together: 2 qualityAim about 2 easy…
- Status anchors row overlaps: Not logged yet sits on top of the Log link.
- Log calendar week cells wrap 0 TSS · 0 km onto two lines.
- Home race card season line: race names wrap to three or four lines (Khun Dan Half Marathon 2027). Use short names, or show only the next three races.

## 3. Layout gaps (p1)

- Week header: the ‹ and › buttons sit apart (› far right of the title block). Put them together.
- Trends › Weekly load card is half width, with an empty area to its right. Make it full width, or pair it with another card.
- Home Strength anchors card: large empty area when there are only two anchors.
- Home check-in card: the 14-day trend area is empty with no weight data. Needs an empty state (Log a weight to start the trend).

## 4. Already written, not run yet: sprint M

- Your days today row without the check-in form, jumping to the check-in card.
- Tooltips as popovers.
- Lunch rule removed.
- Feedback motion in Your days.
- Last 8 weeks average lines, month labels and even bars.
- This week – / – fix.

## 5. PRD release checklist (missing today)

- **Env parity:** list every required env var (Strava, Stryd, LLM transport, Drive, Hermes, REVAMP_UI) and diff UAT against PRD before release. Start-up fails loudly on missing provider secrets.
- **Migrations:** dry-run all migrations since the last PRD release on a fresh PRD copy (scripts/copy_prd_to_uat.py), including:
  - the session schema 2 conversion and its report;
  - drawer actions;
  - job retention.
- **Data backfills:** race-link backfill, sections migration, and the lunch rule left in place. Run on the PRD copy and diff the counts.
- **Performance:** budgets measured on the PRD copy, from a cold start and warm, for Home, Week, Log, Season, Status and the editor.
- **Feature flag:** REVAMP_UI on for the PRD user only; legacy pages still work with it off.
- **Rollback:** previous release tag, DB backup taken and restore tested (docs/backup-restore.md).
- **Docs:** refresh docs/pre-production-review-status.md (last updated 2 Aug) with this state; changelog for sprints since the last release.
- **Smoke test on PRD after deploy:**
  - sync Strava and Stryd;
  - open Home, Week, Log, Season and Status;
  - open a done session, a draft and a race;
  - save a weight and an RPE;
  - check the numbers against UAT.
