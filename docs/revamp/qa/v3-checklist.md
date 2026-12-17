# V3 mock visual checklist

Date: 2026-11-30. Screenshots: run `node scripts/visual_check.mjs` → `docs/revamp/qa/{date}/`.

| Mock | Block | present | matches | notes |
|---|---|---|---|---|
| Season.dc.html | 1 · Races cards (badge, name, RPE, target, est/TSS) | yes | yes | `v3-season.js` raceCard |
| Season.dc.html | Four-halves warning + Race TSS IF table | yes | yes | RPE 5–9 table |
| Season.dc.html | 2 · Season timeline SVG | yes | yes | month axis, race dots, Today |
| Season.dc.html | 3 · Load plan stacked bars + CTL | yes | yes | race lime stack, phase bands |
| Season.dc.html | Calibrate 3×2 grid + Apply | yes | yes | live preview |
| Season.dc.html | Weeks table, phase words, integer CTL | yes | yes | phase_label |
| Season.dc.html | 4 · Projections under weeks | yes | yes | projection wrap moved |
| SeasonSettings.dc.html | Day roles, hours, strength, load, races, blocked, guardrails | yes | yes | 680px drawer |
| RaceEdit.dc.html | Two-column modal, RPE grid, h:mm:ss, preview, delete | yes | yes | 1040px / full-screen 390 |
| Status.dc.html | Status \| What to work on | yes | yes | 2.1fr / 1fr |
| Status.dc.html | Strength anchors + A-race readiness | yes | yes | row 2 |
| Status.dc.html | Power/wt stale in Not counted yet | yes | yes | power_to_weight |
| TrainingLog.dc.html | Review card above calendar | yes | yes | lime border |
| TrainingLog.dc.html | Planned sessions / races, no DONE chips | yes | yes | dashed planned |
| TrainingWeek.dc.html | No baseline × factor card | yes | yes | Target / Planned / Done |
| TrainingWeek.dc.html | Drafted sessions + Redraft | yes | yes | week_draft |
| SessionEditor.dc.html | Fixed 860px drawer, blocks, Form/JSON | yes | yes | |
| RunDetail.dc.html | Notes, TSS, against the plan, splits | yes | yes | v2-run-drawer extra |
| Trends.dc.html | 8/16/season/1yr + /api/trends | yes | yes | planned CTL line |
| Home.dc.html | One renderer, no raw seconds | yes | yes | v2-home.js not loaded |
| Settings.dc.html | Opens on Connections, needs attention | yes | yes | 48h stale |
| Android.dc.html | Fixed bottom bar, week, gym list, review | yes | yes | safe-area |
