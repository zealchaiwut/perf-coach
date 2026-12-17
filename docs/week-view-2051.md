# One week everywhere (#2051) — before / after, Sun 6 Dec 2026

Figures are the examples written in the issue, not live data.

| | Before | After |
|---|---|---|
| Home "This week" | Mon–Sat 7–13 Dec plus Sun 6 Dec, **345 of 315** | 30 Nov – 6 Dec only: done TSS **345**, target **315** |
| Phone Gym "This week" | listed 7 and 8 Dec | 30 Nov – 6 Dec, same days |
| Phone Week "Next" | Strength A · lower (missed, Mon 30 Nov) | first accepted session of Mon 7 Dec, or empty until drafts are accepted |
| Home Today | Long run 20 km (planned) | Sun 6 Dec **Tempo 6 × 6 min**, state `done` — it replaced the long run |
| Rest days | counted as missed | `rest` |

Every screen reads `backend/services/week_view.py`: Home, Training › Week, the Log calendar grid
(`training_month`, each day cell carries `state`), the Log list headers (`/api/weekly-rollup`) and `/m/*`.
Removed: `weekly_rollup` / `weekly_rollups` (now `week_view` / `week_views`) and `_build_training_week_block`
(Home `training_week` is adapted from `week_view`).
