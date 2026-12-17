# PRD release checklist

Run top to bottom on a fresh PRD copy (throwaway database), then repeat the
deploy-time items on PRD. Record results in `docs/release/dry-run-<date>.md`.
Never deploy PRD from the dry-run ticket; the owner decides on the go/no-go.

## 0. Throwaway copy
- [ ] Create an empty Neon branch or database. Point `DATABASE_URL_UAT` at it **only in a shell**. Never at the shared UAT database, because `scripts/copy_prd_to_uat.py` overwrites its target.
- [ ] `python scripts/copy_prd_to_uat.py`. Record per-table row counts.

## 1. Env parity
- [ ] `curl $UAT/api/health/config` and `curl $PRD/api/health/config`, then `python scripts/env_parity.py $UAT $PRD`. No missing names (see `docs/release/env.md`).
- [ ] Start-up refuses or shows a red banner when a connected provider's secrets are missing.

## 2. Migrations
- [ ] `alembic heads` returns exactly one head. `python scripts/check_migration_ids.py` passes.
- [ ] Row counts of every touched table before and after. Time `alembic upgrade head`. Note any lock over 5 s (`pg_locks` / `pg_stat_activity` in a second session).
- [ ] Migrations since the last PRD release, in order: list them with `git diff --name-only --diff-filter=A origin/master...HEAD -- alembic/versions`.

## 3. Backfills (on the copy: counts, plus a 10-row sample check each)
- [ ] Session schema 2 conversion: `scripts/migrate_session_schema_v2.py`, plus its report.
- [ ] Race-link backfill: `scripts/backfill_race_links.py`.
- [ ] Draft TSS re-estimate (N-4).
- [ ] Strength axis recompute (N-7): `scripts/backfill_muscle_load.py` and the axes recompute.
- [ ] Job retention prune of `job_queue` and `worker_job_runs` (#2208).

## 4. Speed (N-3 budgets, cold then warm)
- [ ] Home, Week, Log, Season, Status, editor. Record both timings. `scripts/home_speed_report.py` covers Home.

## 5. Feature flag
- [ ] `REVAMP_UI` on for the PRD user only. With it off, the legacy pages load (Playwright pass, real clicks).

## 6. Backup and rollback
- [ ] `python scripts/db_snapshot.py`, then restore into a second throwaway database (`docs/backup-restore.md`). Compare row counts.
- [ ] Rollback steps written down: previous tag, then either `alembic downgrade <rev>` or restore from the snapshot.

## 7. Docs
- [ ] `docs/pre-production-review-status.md` current. Changelog covers every sprint since the last PRD release.

## 8. Post-deploy smoke
- [ ] `SMOKE_USER=… SMOKE_PASSWORD=… python scripts/smoke_prd.py <base-url>` exits 0. Read-only checks plus one weight entry that is created and deleted.
- [ ] Manually: sync Strava and Stryd, open a done session, a draft and a race drawer, save an RPE.
