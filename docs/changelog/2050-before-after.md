# #2050 — Match done sessions to the right planned session

Week of 30 Nov – 6 Dec 2026 (real data).

| Case | Before | After |
|---|---|---|
| Wed 2 Dec Evening Run (easy, 77 TSS) | shown as done *Intervals 6 × 800 m* | matched to the Wed easy plan, or unplanned — never Intervals |
| Fri 4 Dec Intervals 10 × 1:30 (82 TSS) | shown on Sat 5 Dec as *Easy 45 min* done | matched to the Fri 4 Dec Intervals plan; Sat plan is missed |
| Tue 1 Dec Morning Workout (strength) | matched to Strength A · lower while Mon 30 Nov Strength A · lower was open | same-day strength plan wins; otherwise it takes Mon's open plan |
| Sun 6 Dec Tempo 6 × 6 mins | done, but *Long run 20 km* stayed planned | Tempo replaces the long run as **swapped** |

Rules: same day + kind → same day any run type → ±1 day only if the plan is open.
`planned_sessions.match_swapped` (new column) marks replaced plans.
`needs_review` is retired. After deploy, run `plan_matching.rematch_recent(session, weeks=8)`;
each change is logged at INFO (`rematch user=… planned → status`).
