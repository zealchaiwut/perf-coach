# UAT test athlete (Lookout)

`scripts/seed_uat_test_athlete.py` creates/refreshes the synthetic user
`lookout-test` that `POST /auth/test-login` (#2067) logs in. Data: ~12 weeks of
runs (each with linked Strava + Stryd activities), a full planned week, an A
race with goal time, weight entries and PRs. All dates are relative to today.

## Run (UAT only)

    APP_ENV=uat ENVIRONMENT=uat .venv/bin/python scripts/seed_uat_test_athlete.py

The script exits 1 unless `APP_ENV=uat`. It is idempotent: it deletes and
re-creates only `lookout-test`'s rows with deterministic ids, so re-running
refreshes dates and keeps row counts identical. Re-run it daily/weekly (or
before each capture) so the "current week" plan never goes stale.

## Rotate LOOKOUT_UAT_TOKEN

1. Generate: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. Set `LOOKOUT_UAT_TOKEN` on the UAT Render service and redeploy/restart.
3. Update the same value in Lookout's secret store.
4. Verify: `curl -X POST -H "Authorization: Bearer <new>" $UAT_URL/auth/test-login`
   returns 200; the old token returns 401.

An unset/empty server token never authenticates.
