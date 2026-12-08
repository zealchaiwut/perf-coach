# ui-qa findings, 2026-12-09 (uxmock on UAT)

`make ui-qa` exits 0: 0 failures across 11 pages x 1440/390 px (22 screenshots here).

## Fixed
- Checker: text over the body radial-gradient is measured against the gradient stops (worst case), not white.
- Text under 11 px: 14 `font-size: 10px` rules in `revamp.css` -> 11px; radar ring labels 11px.
- Pace `4:60 /km` rounding bug in `v2-training-log.js` and `v2-season-road.js`.
- Contrast: gradient light stop `#5a8dee` -> `#3a6ad4` (white >= 4.5:1); nav/subtitle text white; `--rv-secondary`, `--text-tertiary` and muted greys (`#8792a8`, `#7a869f`, `#8a8a8a`, `#a3acbf`) darkened to >= 4.5:1 in `revamp.css`/`v3.css`/`nav.js`; mobile tab bar colour specificity bug (`v3.css`), `m.css` gradient stop and `.m-card` text colour; settings badge/log colours; "Draft this week" link on dark card.
- 409 console error on Season/Status: `v2-performance.js` no longer calls `score-breakdown` for an axis with no score; the existing not-available state is shown. API contract unchanged.

## Accepted findings
None.
