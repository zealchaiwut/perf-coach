# ui-qa findings, 2026-12-08 (uxmock on UAT)

`make ui-qa` does NOT pass yet. 150 findings remain; first run had 165 real+false.

## Fixed in this branch
- Checker: text over the body radial-gradient was measured against white (1.00:1 false positives). It now uses the gradient stops.
- Text under 11 px: 14 `font-size: 10px` rules in `frontend/css/revamp.css` -> 11px (Training log type chips and TSS meta, badges, chips).
- Radar ring labels `50`/`75` 10 -> 11 (`backend/services/radar_svg.py`, fixtures updated). The last run used a server started before this edit, so these two may still show; rerun to confirm.
- Pace rendering `4:60 /km` (rounded seconds after taking the modulo) in `v2-training-log.js` and `v2-season-road.js`.

## Not fixed (reason)
- **Contrast (about 140 items):** white/muted text on the blue gradient shell (nav links, h1, subtitles: 2.7-3.2:1), muted calendar/pace text on cards (2.3-3.7:1), mobile tab bar (1.76:1), Status-tab axis buttons (3.13:1). Fixing these is a palette/token change across revamp.css and m.css; needs a design decision (darken the gradient or lighten the text tokens) rather than per-element patches. Some are checker approximations (gradient mid-point, `done` pill, `—`).
- **409 console error on Season/Status:** `GET /api/performance/score-breakdown?axis=endurance` returns 409 "scores not available" for this mock user. The API is correct by contract; `v2-performance.js` ignores it, but the browser logs it. Fix is either a 200 with a `not_available` body or skipping the fetch when the axis is unscored: a behaviour change outside this ticket.
