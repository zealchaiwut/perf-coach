# Sprint K QA — #2155 (K-8)

Agent runs cannot reach the dev DB or a browser on dev data. Operator checklist:

- Screenshots 1440 / 390 vs boards 16f, 16g for Sat 12 Dec 2026 on dev data → save here.
- Playwright click-through on dev data (every pill/button/link; RPE change, weight entry, Log sets); fail on console errors, dialogs, text < 11 px, TSS without unit, cross-screen value mismatches.
- `scripts/home_speed_report.py --base <url> --cookie <session>`: cold / snapshot / warm timings and gzipped payload; first paint and time-to-data in a browser.
- Minify Home JS (`esbuild --minify`) and confirm < 30 KB (unminified is ~40 KB; unverified).

Static sizes at ship: Home CSS 15,038 B (budget 15,360; was 17,377).
