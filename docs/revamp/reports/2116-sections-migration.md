# #2116 sections migration (e55f74ea6de7) — report

Dry run needs the dev DB: `ENVIRONMENT=uat python scripts/migrate_session_schema_v2.py --planned-only --dry-run --report out.json`
(not run in this headless session: no database access). The migration itself writes
`docs/revamp/reports/2116-sections-migration-e55f74ea6de7.json` (converted, skipped with reason, examples).
Expected on dev: Light strength Mon 14 Dec (warm-up 6 min, main, cool-down), Short sharpener (warm-up, 4 × 400 m, cool-down), Plyo + heavy calf raise.
Rest days are skipped ("rest day has no structure"). Converted rows carry `migrated_by: h5_2116` so the downgrade removes exactly them.
