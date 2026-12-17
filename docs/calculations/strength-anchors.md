# Strength anchors (#2219)

Owner: `backend/services/axis_strength.py`. Per anchor: ratio = best e1RM (45 d) / target.
Score = clamp(mean ratio × 100, 0, 100). Every screen reads this one function.

Each anchor carries `target_factor`, `basis` (`body_weight` | `personal_best`) and
`laterality` (`bilateral` | `per_side` | `dumbbell_as_logged`). Per-side lifts are
compared with the load logged per side; dumbbell lifts use the load as logged. The UI
shows the basis on every row ("0.20 × body weight, per side").

| Anchor | Basis | Factor | Reasoning |
|---|---|---|---|
| Single-leg deadlift | body weight, per side | 0.20 | Old 0.60 was a bilateral barbell ratio (58.4 kg at 89.8 kg). Practical per-hand/per-side strength standards for a trained runner sit near 0.15–0.25 × BW (≈ 18 kg at 89.8 kg), reachable by a 13 kg per-side lifter. Editable by the user. |
| Calf raise | personal best (90 d) | 1.00 | Machine/loaded calf raises have no sensible body-weight ratio (old 1.20 × BW = 107.7 kg). Target = 1.00 × the user's own best e1RM of the last 90 days, so it tracks progress against yourself. |

Stored lists still carrying the untouched legacy factors (0.6 / 1.2) migrate to these
on read; user-edited factors are kept. Custom anchors default to body weight, bilateral.

Old → new Strength score is reported in the PR (UAT recompute is on read; nothing stored).
