# #2052 — rest days, skip, non-negative TSS (before / after)

Examples from the 6 Dec 2026 review (illustrative figures from the issue, not live data).

| Case | Before | After |
|---|---|---|
| Fri 4 Dec Rest | MISSED in calendar and Planned; Log it late + Skip in list | Plain "Rest" label; never missed, not listed, no actions. A session done that day is unplanned and the label goes. |
| Skip Strength A · lower / Plyo + heavy calf raise / easy run | `POST /skip` 422 "only mobility…" → "Could not skip session" | 200 for every type except rest; optional reason (sick, travel, coach_changed, other); greyed "Skipped · reason"; excluded from missed and planned TSS; 8 s Undo toast (`POST /unskip`). |
| 9 Dec Intervals 6 × 800 m / 12 Dec Easy 45 min | −3 and −2 TSS | 0 at minimum. Root cause: a negative block `duration_min` / `rest_min` (from a draft) fed `duration × tss_per_min`; negative durations are now ignored and every estimate is clamped at 0 (also in week_view totals and Log row). |

Schema: `planned_sessions.skip_reason` (migration 7d5ceaa9f935).
Tests: `tests/test_2052__rest_skip_tss.py`.

Undo: the toast restores the cached entry and refetches only that week's rollup (`refreshWeekRollup`), keeping the #1918 in-place contract.
