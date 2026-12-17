# Changelog

## Sprint 178 — Phone app v2 foundations (sprint O): safe offline sync, never lose a gym session

- #2236: `POST /api/mobile/sync` replays phone changes through the same service functions as the web, with one set of mutation kinds in `backend/services/mobile_sync.py`, all routed through the #2238 conflict rules.
  - Kinds (`V2_KINDS`): `review.set_type`, `review.set_rpe`, `review.note`, `review.confirm_suggested`, `checkin.set`, `strength.log_session`, `gym.swap_recorded`, `planned.keep_draft`, `planned.discard_draft`. The older ops (`session_log`, `session_meta`, `weigh_in`, `move_session`, `review_session`, `check_in`) are still accepted and map onto the same handlers; there is no second handler per kind.
  - Each mutation returns `ok` (with the new `record` and `version`), `conflict` (with `reason` and `choices`; a web edit newer than the phone's op gives `web_newer` with the values `kept`) or `rejected` (with `error` and `field`). Nothing is dropped silently. A replayed `client_mutation_id` returns the stored result (`processed_mutations`).
  - Each applied v2 mutation invalidates the user's Home snapshot cache (`home_cache.invalidate`).
  - `workout_review.mark_reviewed` no longer calls `session.flush()`; the caller owns the flush.
  - The phone no longer calculates TSS: `frontend/js/m/tss.js` and `tests/js/test_m_tss.mjs` are removed, `gym.js` shows the server's value, and `sw.js` / `m-shell.html` drop the script.
  - Test: `tests/test_mobile_sync_v2__2236.py` (TestClient).

- #2237: the phone Gym session is saved on every action. New `frontend/js/m/gym-resume.js` (`MGymResume`) keeps the live session record, builds the resume summary (first section with an untouched set, plus round / exercise / set), recomputes the timer from the clock (not a tick counter) and holds a wake lock. After the app is closed, Gym offers resume, finish early or discard instead of losing the session. `gym.js`, `shell.js` and `m-shell.html` wire it in; `sw.js` caches the new script. Tests: `tests/frontend/gym-resume-2237.test.mjs`, `tests/e2e_sprint_o/test_gym_resume_2237.py` (Playwright).
- #2238: sync conflict rules, decided on the server in `backend/services/mobile_sync.py` and replayed through the same service functions as the web.
  - `SUPPORTED_OPS` now also covers `move_session`, `review_session` and `check_in`.
  - Moved or edited plan: `plan_conflict` compares the planned date and `updated_at` the phone saw with the server row. A moved or edited plan returns a conflict with `reason` (`plan_moved`, `plan_edited`, `plan_deleted`), `message`, `choices` and `plan`. The choices are `save_unplanned` or `count_for_new_date` (the plan was deleted: unplanned only). A resolution already chosen on the phone is never a conflict again.
  - Review: when the web has a newer review, the op returns `applied: false`, `reason: web_newer` and the values kept.
  - Check-in: `_apply_check_in` is last-write-wins per field against `daily_metrics`, using the `base` values the phone saw. The response lists `overwritten` and `kept` fields. A check-in with no fields is rejected.
  - Phone: a needs-attention card in the status sheet (`status.js`) shows each conflict with its choices. A choice goes up as a new mutation (`MSync.resolveConflict`) and the old op is dropped. A 401 keeps every queued change, sets `needsSignIn`, shows "Sign in to send" and stops retrying; `MSync.signedIn()` resumes sending. Pull-down and the "Sync now" button sync, because iPhone has no background sync.
  - Test: `tests/test_2238__sync_conflicts.py` (TestClient).
- #2235: `GET /api/mobile/bundle` is now v2, assembled from the same owner functions the web uses (no second logic on the phone). `backend/services/mobile_bundle.py` only selects, batches and serialises. Sections: `home` (`build_home_v4`), `what_now`, `week` (this week and next), `log` (last 21 days), `review`, `session_detail` (cached drawer summary per logged session, no streams), `race_day`, `gym`, `checkin`, `sync`. A failing section degrades to its default and is timed in the log; it never 500s the bundle. The ETag ignores `server_time` and `as_of`. The training-log query moved from `main.py` to the new `backend/services/training_log.py` (`build_training_log`), which `/api/training-log` and the bundle both call. Tests that read the old source location now point at `backend.services.training_log`.
- #2239: `what_now` is decided on the server. `revamp_home.what_now_rule` returns a primary action plus up to two `then` items (race morning window, gym today, review, check-in before 11:00 Bangkok, next session, else rest). The bundle also carries `WHAT_NOW_RULES`, so the phone re-runs only the clock part offline (drops Check in after the cutoff). Test: `tests/test_2239_what_now.py`.
- #2240: offline shell. `frontend/sw.js` precaches the phone pages and scripts (cache `pc-shell-v0.2.0-r3`, lookups ignore the `?v=` query). `store.js` adds `prune` (cache budget: 21 days of log and session detail, 14 days of plan), `storageUsage` and `requestPersistence`. `shell.js` shows an offline banner with the cached bundle's `server_time` and the count of changes waiting to send. Phone CSS slice in `m-v3.css`. Tests: `tests/test_2240_offline_shell.py`, `tests/js/test_m_offline_2240.mjs`.
- #2241: install and push. `frontend/manifest.webmanifest` gains four shortcuts (Gym, Review, Check in, Race plan). Opt-in Web Push after a sync that brings a new run: `backend/services/web_push.py` (fixed text "New run synced / Review it (20 s)", opens `/m/log/review`), called from `sync_runner` (`snapshot_run_ids`, `run_push_notifier`; a push failure never fails the sync). Endpoints: `GET /api/mobile/push/config`, `POST /api/mobile/push/subscribe` (409 when push is not configured, 422 on a bad subscription), `POST /api/mobile/push/unsubscribe`. The More tab has the push toggle (hidden without keys) and an install hint. New dependency `pywebpush==2.5.0`. Optional env `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` (see `docs/release/env.md`); without them push stays off. Test: `tests/test_2241_manifest_push.py`.
- Schema: one new migration, `732a3d7c2ec2_push_subscriptions` (table `push_subscriptions`: user, unique endpoint, `p256dh`, `auth`). It is #2241's; #2235, #2237, #2238, #2239 and #2240 add none.
## Sprint 177 — Race writes: duplicate guard and server-owned load-plan recompute

- #2233: one tap-happy Save no longer creates duplicate races. Server: new `backend/services/race_guard.py`; `POST /api/races` returns **409** when the user already has a race with the same name (case- and whitespace-insensitive) on the same date, and **409** ("A race was just added. Wait a few seconds.") for any new race within `RACE_CREATE_FREEZE_SECONDS` (30) of the user's previous create (clock is a seam, tested with a fake clock). `PATCH` skips the freeze but returns 409 on a rename that clashes on the same date. Frontend (`v3-season.js`): Save is single-flight, the drawer closes at once with a "Saving…" state on the race list, and on failure (including 409) it reopens with the entered values and the message inline. Clicking a Season race row opens the same drawer in edit mode (prefilled, Delete kept). Tests: `tests/test_2233__race_duplicate_guard.py`, `tests/js/test_v3_race_save.mjs`. Known limit: check-then-insert without a unique index; the optional `(user_id, lower(name), race_date)` index is not added.
- #2234: the server now owns the load-plan recompute after a race write. `race_calibration` calls `apply_load_plan(db, user_id, draft_settings=None, persist_settings=False)` and then `race_sync.drop_race_caches(user_id)`, which drops the Home/Season/Performance snapshots and the race-derived summary-cache rows (`derived:race_list:`, `derived:projection:`, `derived:race_estimate:`); both steps are best effort and logged. `v3-season.js` no longer POSTs the load-plan apply itself. Deleting a race now calls `race_sync.delete_race_dependents` (predictions, checkpoints, calibrations, and `a_race_id` cleared on load settings), so it does not rely on `ON DELETE CASCADE`. The worker runs a nightly check (`_check_load_plan_consistency_safe` → `race_sync.check_all_users`) that logs a warning for each user whose persisted `load_plan_weeks` differ from a fresh plan (log only). New repair script `scripts/recompute_load_plan.py --user-id <uuid> | --all`: **dry-run by default**, writes only with `--apply`, prints before/after `race_tss` and `target_tss` per changed week. Test: `tests/test_2234__race_server_recompute.py`.
- No schema migrations.

## Sprint 176 — Draft-queue poll capped by time

- #2210: the draft-queue poll in `frontend/js/training-plan.js` (`_startDraftQueuePoll`) now gives up after about 2 minutes of elapsed time (`DRAFT_QUEUE_POLL_MAX_MS` = 120000) instead of 40 tries. With the shared visibility backoff (#2205), 40 tries took about 17 minutes. A `cancelled` (or `canceled`) job is now final: polling stops and the UI shows "Draft job was cancelled". The visibility backoff is unchanged. Test: `tests/frontend/draft-queue-poll-2210.test.mjs`.
- No schema migrations.

## Sprint 175 — Draft TSS, race-week strip, strength anchors, race trend, one display name

- #2216: draft Easy-run TSS comes from the one estimator and is never inflated to the week budget. `week_draft._fit_to_target` scales runs down only; the estimator guard replaces an Easy run pin far above its intensity estimate. New one-off `scripts/reestimate_drafts.py` re-estimates stored drafts with a before/after report (dry-run by default). Test: `tests/test_2216__draft_tss_consistency.py`.
- #2218: the Home This-week strip target reads `revamp_week_load` (its `target_tss`, race excluded) — the same owner as the Week board header — so a race week shows the right target. Falls back to `None` on failure as before. Test: `tests/test_2218__week_strip_race_week.py`.
- #2219: strength anchors carry `target_factor`, `basis` (`body_weight` | `personal_best`) and `laterality` (`bilateral` | `per_side` | `dumbbell_as_logged`) in `axis_strength.py`. Single-leg deadlift is 0.20 × body weight per side; calf raise targets 1.00 × the user's own best e1RM of the last 90 days. Untouched legacy factors (0.6 / 1.2) migrate on read; user-edited factors are kept. Nothing stored; the score recomputes on read. See `docs/calculations/strength-anchors.md`. Test: `tests/test_2219__strength_anchor_targets.py`.
- #2220: the same-distance race trend no longer compares against races run as training. New `backend/services/race_results.py` owns the rule: a past race counts only if priority A/B, or a C race with a racing role (`race_roles.recalibrates`). If there is no same-distance race effort it falls back to the last race-effort result Riegel-converted to the target distance (`converted: true`), else the trend is hidden. Test: `tests/test_race_results_2220.py`.
- #2221: one `revamp_home.workout_display_name(w, race)`: the linked race's name, the source name as subtitle. Used by the review queue and `GET /api/workouts` (new `name_display` and `subtitle` fields on each item). Your days shows a session once: today's done session lives under today and "still to review" lists earlier days only, de-duplicated. Review-queue items gain `inferred_run_subtype` (shown as a suggested run-type pill when `run_subtype` is not set). Home bundle rebuilt (`scripts/build_home_bundle.py`). Test: `tests/test_2221__display_name_and_your_days_dedupe.py`.
- #2213: one required-env registry, `backend/config_required.py` (`REQUIRED_ENV`; names only, never values). New `GET /api/health/config` returns `{status, providers}` with `ok`/`missing` per provider (database, session, Strava, Stryd, Google Drive, LLM, optional Hermes/REVAMP_UI/worker). The web process logs an error at start-up for each provider a user has connected whose secrets are missing; `GET /api/strava/configured` now also returns `missing`. New `scripts/env_parity.py`. `docs/release/env.md` is generated (`python -m backend.config_required --write-doc`); the Settings → Integrations and sync toolbar show the missing names. Test: `tests/test_2213__config_required.py`.
- #2214: a draft session opens in the shared session drawer (`v2-session-drawer.js`, `session-drawer-view.js`); on a failed load the drawer shows the reason and a Retry button. Home bundle rebuilt. Tests: `tests/test_2214__draft_drawer.py` (TestClient, `include_drafts`), `tests/e2e/test_draft_session_drawer.py` (Playwright).
- #2215: speed. The Performance page and Season overview read durable snapshots (`performance_page`, `season_overview`, `home_cache`), with per-section timing. The worker now rewrites every active user's Home snapshots (full, fast, slow) every `HOME_SNAPSHOT_REFRESH_SECONDS` (default 300, under the 600 s `SNAPSHOT_MAX_AGE`) in `worker_app._home_snapshot_loop` via `precompute.warm_home_snapshots`, so a normal Home load is one SELECT instead of a live ~2.5 s compute. `GET /api/sync/status` runs one query for all pending/running jobs (was 13 queries, now about 10); Settings → Integrations no longer shows "Loading…" cards. Tests: `tests/test_2215__snapshots_and_budgets.py`, `tests/test_2215__query_count_budgets.py`, `tests/test_2215__cross_screen_consistency.py`.
- #2217: the Home race card's `race_week` block is sourced entirely from the week containing the race: `week_start`, `phase`, `target_tss` (`revamp_week_load`, the same owner as the Week header) and `sessions` (that week's board; the next-week board is reused only when the race is next week). Test: `tests/test_2217__race_card_week_target.py`. Screenshots: `docs/revamp/qa/2026-12-17/sprint-i/`.
- #2223: layout gaps. The week arrows sit together, the Trends load chart is full width, and Home empty states are tidied (`v3.css`, `revamp.css`, `home-bundle.css`, `v2-plan-week-board.js`, `v2-training-trends.js`; Home bundle rebuilt). Test: `tests/test_2223__layout_gaps.py`.
- #2222: shared display formats. `score_format.py` gains `display_tss` ("29 TSS"), `format_duration_min` ("35 min"), `format_load_kg` (one decimal, "13.3 kg") and `short_race_name` ("Adda Half Marathon 2026" → "Adda 2026"); `training-format.js` gains `formatLoadKg` for loads and e1RM. Used on Home, the session card, the plan fill preview, the session drawer and Training; day labels read "Thu 24 Dec", source badges carry legend icons, and the drawer id moved to the More menu. Home bundle rebuilt. Tests: `tests/test_2222__formats.py`, `tests/test_2222__format_lint_playwright.py`.
- #2224: PRD release prep. `docs/release/checklist.md` and the dry-run record `docs/release/dry-run-2026-12-17.md` (sprints 154 to 175 since the last PRD release, 9 migrations); new `scripts/smoke_prd.py`, the post-deploy smoke test (read-only checks plus one reversible weight write). Test: `tests/test_smoke_prd__2224.py`.
- #2225: Sprint N cross-screen check, `tests/e2e_sprint_n/test_sprint_n_check_2225.py` (in-process, no live HTTP). Seeds one figure and fails on dialogs, console errors, text under 11 px, or any cross-screen mismatch (draft TSS, week target, formats). Screenshots: `docs/revamp/qa/2026-12-17/sprint-n/`. The run against UAT data is an owner check at sign-off.
- No schema migrations.

## Sprint 174 — Neon cost: fewer idle queries, polling backoff, test guard, job retention

- #2204: the hourly Drive sleep sync scheduler thread in the web process is now opt-in. It starts only when `DRIVE_SLEEP_SYNC_ENABLED=1` (default `0`; declared in `.env.example` and `render.yaml`) so Neon can autosuspend. The manual sync path is unchanged. Test: `tests/test_2204__drive_sleep_sync_opt_in.py`.
- #2205: one shared visibility-aware poller, `frontend/js/lib/visibility-poller.js` (`VisibilityPoller.create`). No requests while the tab is hidden, one poll on return, delay backs off 3 → 5 → 10 → 30 s while the status is unchanged and resets on change. `sync-poller.js` (nav status bar, Log, Settings) and the draft-queue poll in `training-plan.js` use it; the script is loaded before `sync-poller.js` on every page that includes it. Test: `tests/frontend/visibility-poller.test.mjs`.
- #2206: worker queue polling costs less. `requeue_stale` runs at most once per `QUEUE_REQUEUE_STALE_INTERVAL_SECONDS` (default 300); `claim_next` still runs each tick. New `QUEUE_POLL_OFFWINDOW_INTERVAL_SECONDS` (default = idle interval, so unchanged) sets the idle poll outside `QUEUE_POLL_FAST_WINDOWS`; `0` means no idle polling outside windows (the worker wakes on `/internal/queue/wake`, a scheduled sync, or the next window start; on PRD queued jobs wait for the next window). The cadence is logged at start and on change. Test: `tests/test_2206__queue_poll_cadence.py`. See `docs/worker.md`.
- #2207: test guard. Live-Postgres tests are skipped when any of `DATABASE_URL`, `DATABASE_URL_UAT`, `DATABASE_URL_PRD`, `TEST_DATABASE_URL` points at a `neon.tech` host, unless `ALLOW_NEON_TESTS=1` (`tests/_neon_guard.py`, `tests/conftest.py`). `scripts/test_migrations.sh` refuses a Neon `TEST_DATABASE_URL` (it drops the schema) without the same override. New `docs/testing-without-neon.md`. Test: `tests/test_2207__neon_guard.py`.
- #2208: nightly retention. `_h_precompute_nightly` also calls `backend/job_retention.prune_finished_jobs`, deleting finished `job_queue` (done, failed, cancelled) and `worker_job_runs` (success, error, done, failed, cancelled) rows older than `JOB_RETENTION_DAYS` (default 30), 1000 per batch with a commit each; queued and running rows are never touched. A prune failure is logged and does not fail the batch. Test: `tests/test_2208__job_retention_prune.py`.
- No schema migrations. Operator note: set `DRIVE_SLEEP_SYNC_ENABLED=1` on any environment that still needs the hourly Drive sleep import.

## Sprint 173 — Sprint M (Home polish): check-in jump, lunch rule removed, motion, Last 8 weeks, week strip

- #2198: Your days no longer shows the check-in form in the today row. It shows a line (log, or the logged weight/feet summary) that jumps to the Daily check-in card. `revamp_home._v4_your_days` today group now carries `checkin_summary` (`{logged, weight_kg, feet}`, from `_v4_checkin_summary`) instead of `checkin`. New `frontend/js/home-v4-tooltip.js`: one shared help popover for every "?" (`data-h4-tip="text"`; closes on click-away and Esc, keyboard reachable); the check-in card uses it instead of its inline hints. The Your days panel is content height. Home bundle rebuilt (`scripts/build_home_bundle.py`). Tests: `tests/test_2198__checkin_summary.py`, `tests/frontend/home-v4-days-checkin-jump.test.mjs`, `tests/e2e_sprint_l/test_your_days_jump_2198.py`; `test_2187__checkin_labels.py` and the sprint K check-in/Your days e2e tests were updated for the removed inline form. Screenshots: `docs/revamp/qa/2026-12-15/sprint-m/`.
- #2199: the lunch rule is removed from Home, the check-in card (now two optional fields: weight, feet), `BODY_LOG_FIELDS`, `body_log_day_payload`, the body-log weekly rollup, the weekly check-in summary and `_daily_metric_dict`. Stored data is kept: the `daily_metrics.lunch_rule` column stays, and `PATCH` body-log still accepts `lunch_rule` from old clients (stored, never returned). Tests: `tests/test_body_log__1883.py`, `tests/test_weekly_checkin__1886.py`.
- #2200: feedback motion for every Your days action. `HomeV4Motion` (`home-v4-motion.js`) gains `setState` (`is-pending` → `is-saved` | `is-error` classes on the touched row only), `retry`/`clearRetry` (inline Retry button instead of a toast-only error), `touch`/`applyTouched` (after the re-render, flash only the acted-on row), `tick` (number count 300 ms), `stagger` (60 ms steps) and `discard` (fade out a dropped draft). Wired in `home-v4-days.js`: Keep/Drop draft, Draft week (new rows drop in), RPE confirm (tag shrinks away), feel-tag saves, per-row TSS ticks from old to new value, and the review-chip count ticks down in `home-v4.js`. The session drawer shows a shimmer skeleton (`.sd-sk*` in `session-drawer.css`) instead of "Loading session…". Animations use transform and opacity only; `prefers-reduced-motion` keeps the state classes and drops the animation. Styles are in `home-v4-days.css` (kept out of `home-v4-motion.css` for the Home CSS budget). Home bundle rebuilt. Tests: `tests/test_2200__your_days_motion.py`, `tests/e2e_sprint_l/test_your_days_motion_2200.py`.
- #2201: Last 8 weeks — both charts (weekly TSS, long run) use the same 8 week slots, same starts, same order. `long_run_ladder.last_weeks_slots` pads the long-run slots by week start on the server (null values for a week with no long run; `long_run_ladder_payload` returns them as `last8`, also when there is no A race, and fetches one window covering the block and the 8 weeks). `home_kpi_lines.trend_card` returns per-slot `week_start`, `month` (name under the first week of each month only), `empty`, a fuller `title` (week, TSS, km / long run, date), plus `avg_tss`, `avg_tss_pct`, `avg_ladder_label`, `avg_ladder_pct` for the average lines. Average rule: the current, unfinished week is excluded (`revamp_trends.build_weekly_load` and the long-run average). `home-v4-lower.js` draws the slots, average lines, month labels and empty stubs. Test: `tests/test_2201__last8weeks_slots.py`.
- #2202: This week strip and card show done/target TSS in a race week with nothing done. `week_strip_payload` reads totals from `board.totals` or `board.view.totals` (they were nested under `view`), takes the target from the v3 `weekly_target` (same owner as the Week board header, passed in as `week_target`) and defaults done to 0; the `week` KPI totals in `revamp_home._build_home_v4` carry the same `target_tss` and `done_tss`. The target is computed once in the board task (`week_target`) and shared by the KPI and the week strip, so both show one number; if `weekly_target` raises, it returns `None` and callers fall back to the board view totals instead of failing the section. Test: `tests/test_2202__week_strip_race_week_no_done.py`.
- #2203: Sprint M check — `tests/e2e_sprint_l/test_sprint_m_check_2203.py` runs Home on seeded data in-process; screenshots at 1440 and 390 in `docs/revamp/qa/2026-12-15/sprint-m/`. It also trims `home-v4-lower.css` under its 3000-byte budget (Home bundle rebuilt) and updates `test_sprint_l_check_2190.py` and `test_2153__lower_cards.py` for the removed lunch rule and new slot shape. Real-data (dev database) checks are operator-run.
- #2211: Home CSS is back under its 15 KB budget by merging duplicate rules in `home-v4.css`, `home-v4-lower.css` and `home-v4-motion.css` (no visual change intended); the Home bundle (`home-bundle.css`) was rebuilt. The progress ring keeps its stroke offset under `prefers-reduced-motion` (`!important` in `home-v4-motion.css`). Test: `tests/test_2211__home_ring_reduced_motion.py`.
- No schema migrations.

## Sprint 172 — Sprint L: race link, race card drawer, check-in labels, next days, Log review panel

- #2185: the race-day run is linked to its race. New nullable `races.workout_id` (FK `workouts.id`, `ON DELETE SET NULL`; migration `7f0bd31f08e0`, down revision `e55f74ea6de7`). `race_roles.link_race_workout` is the one owner of the link and `race_roles.auto_link_races` links by race date; it runs on sync (`sync_runner`) and on workout create. New `POST /api/races/{race_id}/workout` links (`{"workout_id": id}`) or unlinks (`{"workout_id": null}`); 400 bad id, 404 race or workout not found, and a workout already linked to another race is moved. The race dict gains `workout_id`. Home, Log and Season show the race name, Race type and result; a race run no longer shows a false "to review", and confirming the suggested race-plan RPE (`races.planned_rpe`) sets `session_effort`. After `alembic upgrade head`, run `scripts/backfill_race_links.py --env uat [--dry-run] [--user-id <UUID>]` once. Tests: `tests/test_race_link_surfaces__2185.py`, `tests/test_race_linker.py`.
- #2186: a race card with a linked run opens the session drawer, with the Season link inside it. `frontend/js/lib/race-link.js` (`RaceLink`) builds the Season URL; workout create/detail responses carry `race` (`race_roles.race_for_workout`). Tests: `tests/test_2186__race_card_opens_session_drawer.py`, `tests/frontend/race-link-2186.test.mjs`.
- #2187: Home check-in shows labels and help text taken from `body_log.BODY_LOG_FIELDS` (the weight range check in `main.py` now reads min/max from there, same 40–200 kg) and a visible save state. Styles live in `frontend/css/home-v4-checkin.css` to keep Home CSS under budget. Test: `tests/test_2187__checkin_labels.py`.
- #2188: Your days shows the next three days of planned/draft sessions; the empty state drafts the week. Test: `tests/test_2188__your_days_next_sessions.py`.
- #2189: the Log review panel (`v3-log-review.js`, `v3-log-review.css`) is rebuilt on the shared drawer parts, with motion between sessions. Test: `tests/test_2189__log_review_panel.py`.
- #2190: Sprint L check — `tests/e2e_sprint_l/` Playwright run on the seeded in-process harness (no live server); screenshots in `docs/revamp/qa/2026-12-14/sprint-l/`.
- Home bundle (`home-bundle.js/.css`) was rebuilt; re-run `scripts/build_home_bundle.py` after editing any Home JS/CSS.
- Schema: one migration (`7f0bd31f08e0`). Dev-data checks (race links after backfill, Home/Log/Season on real races) are operator-run in UAT.

## Sprint 171 — Home speed: pool cost, shared queries, one bundle, instant snapshot

- #2176: the fixed cost on every authenticated request. `backend/db.py` now reads `DB_POOL_RECYCLE` (default 240 s, was 3600, under the Neon idle timeout), `DB_POOL_PRE_PING` (default on), `DB_POOL_WARM` (3 connections opened at startup), `DB_KEEPALIVE_SECONDS` (60 s) and `DB_POOL_TRACE` (logs connect time; `home_v4 section=total:*` lines gain `connects`, `connect_ms`, `checkouts`). The app lifespan warms the pool and runs a `PoolKeepAlive` thread (`DB_POOL_KEEPALIVE=0` turns both off); it stops cleanly on shutdown. `get_current_user` and `GET /api/sync/status` run their blocking DB work in the threadpool (`_get_current_user_blocking`, `_get_sync_status_blocking`). Tests: `tests/test_pool_keepalive__2176.py`, `tests/test_auth_sync_query_count__2176.py` (query counts for `/api/auth/me` and `/api/sync/status`); the two `load_only` tests in `tests/test_query_tightening__1298.py` now read `_get_current_user_blocking`. UAT before/after timings are operator-measured.
- #2177: Home v4 sections share one daily-TSS query per request (`training_load.tss_window_scope`, was six) and memoise repeated lookups for the request (`request_memo.memoized`, e.g. `perf_a_race.next_a_race`). No number changes. Test: `tests/test_home_v4_query_counts.py`.
- #2178: one hashed Home bundle. `scripts/build_home_bundle.py` concatenates the files listed between the `home-bundle:js|css` markers in `frontend/pages/v2-home.html` into `frontend/js/home-bundle.js` (+ `.map`) and `frontend/css/home-bundle.css`; sources are unchanged. `/` Home serves the bundle tagged `?v=<content hash>` and falls back to the separate files when the bundle is missing. Any `/js/` or `/css/` file requested with `?v=` gets `Cache-Control: public, max-age=31536000, immutable`; files without `?v=` keep their headers. Re-run the build script after editing any Home JS/CSS. Test: `tests/test_2178__home_bundle.py`.
- #2179: Home shows the last snapshot at once. Frontend keeps the last good `fast` and `slow` payloads in localStorage (`pc_home_v4_snap:<user>:<part>`, version 1, dropped after 24 h or on shape mismatch, cleared on sign out/401/different user), shows an "Updated N min ago" hint in a fixed-height line and replaces it with the fresh response. Backend `home_cache.get_swr` serves a snapshot younger than 10 min immediately, refreshes it in one single-flight background thread once older than 30 s, and `GET /api/home/revamp` returns `X-Snapshot-Age` and `X-User-Id`; writes still invalidate per user. Test: `tests/test_2179__home_snapshot_swr.py`.
- No schema migrations.

## Sprint 169 — Home v4 on the page, legacy Home removed

- #2148–#2154: Home v4 is built on the page (`frontend/pages/v2-home.html`, `home-v4*.js`/`.css`): shell with 12-column grid, header, chips, six number cards and skeletons (#2148); Your days panel with in-place Type/RPE, Log sets, inline check-in and tomorrow race (#2149); Next goal race card (#2150); This week strip (#2151); Daily check-in card (#2152); lower cards — radar, load balance, last 8 weeks, strength anchors, season results, with `home_kpi_lines.py` (#2153); phone layout with 40px targets, no horizontal scroll and spotlight off on touch (#2154). Playwright checks in `tests/e2e_sprint_k/` run against a live server, not in the in-process suite.
- #2155: the legacy Home is removed (`home.html`, `home.js`, `v2-home.js`, the `home-*.js` card modules and the old `revamp_home` builders). `GET /api/home/revamp` always returns the v4 shape; `?v=4` is ignored. Home CSS trimmed under 15 KB. `scripts/home_speed_report.py` added for speed timings. `tests/test_fix_empty_catch_block_home__397.py` was deleted (it only covered the removed `home.js`) and `tests/BASELINE_FAILURES.txt` lost the entries that now pass because their code is gone. Test: `tests/test_2155__home_legacy_removed.py`. Operator-run, needing a browser and the dev database: the 30 KB minified JS budget, dev-data Playwright runs, screenshots and speed timings.
- No schema migrations.

## Sprint 168 — Home v4 data: next race, sections, speed

- #2139: Home v4 `next_race` card selects from the Season race functions (`race_list.upcoming_row`, `build_races_list`, `race_plan_panel`; no new model): next A/B race with estimate, goal, goal gap (`goal_gap_sec` and `goal_gap_pace_seconds_per_km`, now also on the Season race row so both pages show one number), goal splits, same-distance last race, race-week phase/target TSS/sessions and the season line. `start_time` is always `null` because the `races` table has no start-time column (none added). `race_plan_panel` reads `goal_time_seconds` with `getattr` so callers passing race-like objects without it keep working (`tests/test_home_next_race_2139.py`). The 12 Dec figures on dev data are checked by the operator in UAT.
- #2140: Home `signal`, `load_balance` trend (`acwr.acwr_week_end_trend`, 8 week-end points from `compute_acwr`), run mix (done runs in the last 14 days by `run_subtype`) and anchors history (`axis_strength.anchor_weekly_history`, 6 weeks of best e1RM plus `change_kg` in `get_anchors_view`). Tests: `tests/test_home_sections_2140.py`.
- #2141: Home v4 speed. `GET /api/home/revamp?v=4` is served from the durable snapshot `derived:home:v2` (the old shape keeps `derived:home:v1`, `home_cache.LEGACY_SNAPSHOT_KEY`), returns an `ETag` and answers `If-None-Match` with 304 (`Cache-Control: private, no-cache`). The compute worker warms the v4 snapshot in `precompute_user` (`home_v4`). Invalidation now also covers `/api/planned-sessions`, `/api/week-draft`, `/api/weight-entries`, `/api/weight-targets`, `/api/daily-metrics`, `/api/weekly-check-in`, `/api/performance/anchor-lifts` and `/api/strength-sessions`, and clears both snapshot keys. Tests: `tests/test_2141__home_cache_invalidation.py`, `test_2141__home_etag_payload.py`, `test_2141__home_query_budget.py`.
- Also in this sprint: #2137 Home v4 assembler (`revamp_home.build_home_v4`, `?v=4`), #2138 `your_days`. Field-to-owner map: `docs/revamp/home-v4-data.md`.
- No schema migrations.

## Sprint 167 — Sprint H fixes: clickable drawers, fast editor, Log rows, week board UX

- #2127: one z-index scale so drawers sit above the scrim and are clickable.
- #2128: editor opens from drawer data; light cached exercise library (`GET /api/exercises/library`); debounced rule evaluation, one rule evaluation and once-per-request week meta/baseline. Seeded timing tests.
- #2129: exercise picker with suggestions by section type, shared by the JSON and Form tabs (`+ Exercise`).
- #2130: Estimate block in the editor (per-section TSS, total, method, week effect); one estimator for card, drawer and editor TSS.
- #2131: session drawer rows on one line, unit tiles that do not wrap, Strength type pill.
- #2132: Log rows — pills beside TSS in one right group, fixed TSS column, skipped shown as a text link.
- #2133: Log header done + race ahead, "Still ahead" shows visible cards, one race estimate source, tempo/interval sessions never match a long run (`plan_matching`).
- #2134: week board UX — hover draft actions, "Keep all" with Undo (`POST /api/plan/weeks/{week_start}/accept-drafts` returns the kept ids; new `POST /api/plan/weeks/{week_start}/revert-drafts` takes `{"ids": [...]}` and puts them back to draft, ignoring invalid ids), wrapping subtitle, source icons. A rest day wins over any draft, including strength drafts (`week_draft.py`). Tests: `tests/test_2134__week_board_ux.py`, `tests/test_2134__week_draft_endpoints.py`.
- #2135: editor footer is never covered; closing with edits shows an inline discard bar instead of a browser dialog.
- #2136: Sprint I check — Playwright click-through for drawers, editor timing, `+ Exercise` groups and TSS consistency in `tests/e2e_sprint_i/` (and `tests/e2e_sprint_g/test_2134_draft_actions.py`), run against a live server, not part of the in-process suite. Screenshots under `docs/revamp/qa/2026-12-13/`.
- No schema migrations.

## Sprint 166 — Week/Log/drawer numbers, strength editor, one Stryd status, run type

- #2123: an unknown run type no longer matches a planned session on another day (`plan_matching` type check: both sides untyped still agree, otherwise types must be equal; same-day unknowns still pair). New `backend/services/run_type_inference.py` infers `interval` (alternating fast/slow laps) or `easy` (steady, max lap HR <= 149) from laps/HR for unreviewed runs with no stored `run_subtype`; it is surfaced as `inferred_run_subtype` in the workout dict and never overwrites a stored value. Strength "Save as template" asks for a name inline (`V2InlineConfirm`), is disabled with no exercises, and sends the CSRF token via `AppCommon.fetchWithCsrf`. Tests: `tests/test_2123__plan_matching_unknown_type.py`, `tests/test_2123__run_subtype_inference.py`, `tests/frontend/save-as-template-2123.test.mjs`.
- #2124: Sprint H QA — seeded Playwright scenarios, fail-on checks and screenshots in `tests/e2e_sprint_h/` (run against a live server, not part of the in-process suite; output in `docs/revamp/qa/2026-12-11/sprint-h/`). Fix: the strength editor no longer opens 560px wide (`session-editor.css`, cache-bust bump on the Plan and Log pages).
- Also in this sprint (see git history): #2112 one week payload for Week board, Log calendar/list and phone; #2113 week numbers; #2114 drag without browser pop-ups; #2115 strength drawer board; #2116 schema 2 session sections (second backfill migration); #2117 wide strength editor; #2118 week planned drawer; #2119 run drawer sections; #2120 week board details; #2121 Log week totals; #2122 one Stryd sync status (`sync_state`) across pill, gear and Training.
- No new schema migrations from #2123/#2124.

## Sprint 165 — Fitness signal table, strength editor, phone Gym, drawer actions

- #2105: one compact fitness signal table (`frontend/js/lib/fitness-signal-table.js`, `fitness-signal.css`) shared by the run drawer, strength drawer and StrengthSession, replacing the copies in `run-detail-view.js` / `run-detail-v4.css`. Rework to match the SessionDrawer mock: moved-axis background `#e3f6dc`, positive delta `#2d8a3e`, mono delta line, separate footer wording for run and strength, and first-time axes no longer show "new". Tests: `tests/test_session_axis_signal.py`.
- #2106: strength editor is JSON first with live section cards (`v2-session-editor.js`, `session-editor.css`); small backend support in `main.py` / `revamp_planned_editor.py`. Tests: `tests/test_2106__strength_editor.py`.
- #2107: phone Gym tab runs a session by sections and writes sets back (`frontend/js/m/gym-session.js`, `m-gym.css`, service-worker cache entries). Tests: `tests/test_2107__phone_gym_sections.py`, `tests/frontend/gym-session-2107.test.mjs`.
- #2108: drawer actions for partial, moved, missed and instead-of sessions. New endpoints `POST /api/planned-sessions/{id}/partial` (optional `short_reason`: tired/time/pain/weather, "count as done"), `POST /api/planned-sessions/{id}/separate` (unlink a matched workout; the matcher never re-pairs it) and `GET /api/planned-sessions/{id}/drawer`; logic in `backend/services/plan_actions.py`. Tests: `tests/test_2108__drawer_actions.py`.
- #2109: Sprint G Playwright checks on seeded data (`tests/e2e_sprint_g/`, run against a live server, not part of the in-process suite) with visual rules and mock-vs-page screenshots in `docs/revamp/qa/2026-12-11/sprint-g/`; the 9px run-drawer stat label is raised to the 11px minimum.
- Migration `66ba92d27445` adds `planned_sessions.short_reason`, `count_as_done` and `excluded_workout_ids` (idempotent).
- #2111: CI fixes on the sprint branch — `PlannedSession` queries in `main.py` now carry the `status != "draft"` filter (`tests/test_plan_source_drafts.py`), and `frontend/js/m/gym.js` uses the file-level `S` alias instead of the undefined global `MGymSession` (eslint `no-undef`). No behaviour or schema change.

## Unreleased — Cold Home snapshot

- #2092: `GET /api/home/revamp` reads a durable Home snapshot (`summary_cache` row `derived:home:v1`, keyed by Bangkok day, `backend/services/home_cache.py`) when the in-process cache is cold, instead of running ~75 queries on remote Neon. The compute worker writes it during `precompute_user` (`_warm_v2_derived`); the first live compute after a miss writes it too. Any plan/sync/body-log/race/workout/coach write (`should_invalidate`) and any finished sync (`sync_jobs._drop_home_cache`) deletes the snapshot; it is also ignored once older than 10 min (`SNAPSHOT_MAX_AGE`), which bounds staleness for writes the web process never sees. Measured on UAT Neon from a laptop: snapshot hit ~135 ms (5 calls, 124-143 ms) against 3.4-4.2 s live. The first load after a write still recomputes once (~3.5 s). No schema migrations. Tests: `tests/test_home_snapshot_2092.py`.

## Sprint 164 — Status anchors, Season layout, Log cards, Connections rows

- #2088: Status strength anchors are editable by kg. `PUT /api/performance/anchor-lifts` accepts `target_kg` (converted to `target_factor` using trend mass; 422 if no weigh-in or `target_kg <= 0`) as well as `target_factor`; each anchor carries `default_factor` so the UI can Reset, and lifts can be added/removed. `GET` anchor-lifts now returns the same view as the page's `anchors` section (`axis_strength.get_anchors_view`: best e1RM, ratio, score, `target_kg`, axis score). "Log a lift" prefills from the anchor.
- #2089: Season layout — load plan full width, race list (5/12) beside race detail (7/12), done tick on completed races, one-line footer (`v3-season.js`, `v3.css`).
- #2090: Log calendar cards show source icons with tooltips and a legend; skipped sessions are hidden; Season races always appear on their day (`training_month.race_month_item`, merged into the month grid with `kind: "race"` and priority).
- #2091: Settings → Connections rows — chip without email, one summary line; account, password and disconnect live under Details (`settings-integrations.js`).
- No schema migrations. Tests: `tests/test_2088__strength_anchors.py`, `test_season_layout_2089.py`, `test_log_cards_2090.py`, `test_2091__connection_rows.py`.

## Sprint 163 — Home fast and honest

- #2086: `GET /api/home/revamp` is served from a 60 s per-user in-process cache (`backend/services/home_cache.py`, keyed by user and Bangkok day). It is dropped on any successful-path POST/PUT/PATCH/DELETE under `/api/plan`, `/api/strava`, `/api/stryd`, `/api/sync`, `/api/races`, `/api/body-log`, `/api/workouts` or `/api/coach` (HTTP middleware in `main.py`) and when a sync job finishes (`sync_jobs.mark_success` / `mark_error`). The TTL bounds staleness for writes made by another process such as the compute worker. While `home_payload` runs, repeated reads (week board, week view, chronic load, provider status, plan settings, axis snapshot, A-race checklist) are memoised per request via `backend/services/request_memo.py` (`memo_scope` / `@memoized`; a no-op outside a scope). Cold payload on UAT Neon: 156 → 89 queries, ~6.9 s → ~3.85 s. The This week strip shows a dash instead of "Rest" for days without a planned session, the steps body font is fixed, and the Today link opens the week board. Tests: `tests/test_home_fast_honest_2086.py`, `tests/test_home_cold_path_2086.py`. No schema migrations.

## Sprint 161 — UAT test athlete for Lookout

- #2067: UAT-only `POST /auth/test-login` (`backend/routers/test_login.py`) gives an unattended client (Lookout screenshot capture) a normal session for the seeded `lookout-test` user. Auth is a bearer token matched against `LOOKOUT_UAT_TOKEN` (constant-time compare; an unset/empty server token never authenticates), with per-IP failure rate limiting. The router is registered only when `APP_ENV=uat`; elsewhere the route 404s and is absent from OpenAPI. Tests: `tests/test_2067_uat_test_login.py`
- #2068: idempotent `scripts/seed_uat_test_athlete.py` creates/refreshes `lookout-test` (~12 weeks of runs with linked Strava/Stryd activities, a planned week, an A race, weights, PRs; dates relative to today). Exits 1 unless `APP_ENV=uat`. Setup and token rotation: `docs/uat-test-athlete.md`
- No schema migrations.

## Sprint 162 — Revamp QA pass

- #2073: site-wide UI QA — `make ui-qa` (`scripts/ui_qa.py`, Playwright; needs a running server and `playwright install chromium`; env `UI_QA_BASE_URL`, `UI_QA_USER` default `uxmock`, `UI_QA_PASSWORD`) opens all 11 revamp/mobile pages at 1440 and 390 px and fails on `undefined`/`NaN`/`None` text, ISO or US-format dates, snake_case leakage, stuck "Loading…", text under 11 px, contrast below 4.5:1 and console errors. Screenshots and findings are written to `docs/revamp/qa/<date>/` (see `2026-12-09/FINDINGS.md`). Fixes from the first run: 10px text raised to 11px, contrast tokens darkened (`revamp.css`, `v3.css`, `m.css`, `nav.js`), pace `4:60 /km` rounding bug, and Season/Status no longer call `score-breakdown` for unscored axes (no more 409 console error). Pure checks are unit-tested in `tests/test_ui_qa_checks.py`. No schema migrations.

## Sprint 160 — Training/Home/phone revamp polish, strength detail & editor

- #2061: Training > Week header shows real numbers, real session names and a draft strip; skipped cards grey out (`revamp_week_board.py`, `v2-plan-week-board.js`)
- #2062: strength session detail drawer (TSS / duration / RPE / volume tiles, superset-grouped exercises with e1RM and change vs last, fitness signal, last-3 loads, notes backfill) and a form editor (set rows with optional rest, library search, supersets, live TSS, Advanced JSON). New `strength_detail.py` service and endpoint in `main.py`; the strength axis now reads canonical kg/reps sets
- #2063: Log calendar uses type-first labels and state badges; list view cleaned up
- #2064: Home loads from a single-request payload (`revamp_home.py`) with skeleton loading, chips, a form line, and a races section that includes the A race
- #2065: phone app — Week view counts from today, Gym shows the next strength session, Log review queue backed by `review_queue.py`; shared `frontend/js/m/format.js` helpers and service-worker cache entry
- No schema migrations this sprint. Screenshot/pixel ACs are verified visually at UAT.

## Sprint 159 — rest/skip, review queue, Stryd/Strava sync status, week progress, season footer

- #2052: rest days are never "missed" and carry no actions; any planned session type can be skipped with an optional reason (`sick`, `travel`, `coach_changed`, `other`) via `POST /api/plan/.../skip` and undone via `/unskip`. Skipped sessions render greyed as "Skipped · reason" and are excluded from missed and planned TSS. Planned-TSS estimates are clamped at 0 (negative block durations from drafts are ignored). The Undo toast restores the entry in place and refetches only that week's rollup (not the whole page). Migration `7d5ceaa9f935` adds `planned_sessions.skip_reason`. See `docs/rest-skip-tss-2052.md`
- #2053: the review queue now empties — new `workouts.reviewed_at` (migration `7ac66185a18a`), `GET /api/workouts/review-queue`, `POST /api/workouts/{id}/review` ("Skip review"), and a Retry action when a review save fails
- #2054: Stryd connection status has one source of truth (`sync_provider_status`); `auth_failed_at` is cleared by any successful Stryd call (`clear_stryd_auth_failed`), and the "Sign in again" link goes to the password field in Settings → Integrations
- #2055: Strava syncs incrementally every 2 hours from the compute worker (`STRAVA_SYNC_INTERVAL_SECONDS`, default 7200, independent of `WORKER_SYNC_TIMES`); a revoked/rejected refresh token raises `StravaReauthRequired` and surfaces a reconnect state; `POST /api/strava/sync-if-stale` starts a catch-up sync on page open when the last success is >6h old. See `docs/worker.md`
- #2056: week progress bar shows TSS bar + km for every week; the tick / over-under marker appears only when a target exists; future weeks show "Target N"
- #2057: Season footer shows the planned longest run; the readiness bar fills from the left; new `estimate_guard.py` caps an A-marathon race-day estimate at 0.9 × the best marathon-equivalent of the last 120 days unless a 30 km+ run has been logged since (note "Capped by recent results")

## Sprint 132 — PRD deploy-blocker fixes (render.yaml secret, release-doc rollback guidance)

- #1734: add `OAUTH_FERNET_KEY` to `render.yaml` for both `perf-coach-uat` and `perf-coach-prd` with `sync: false` — the OAuth-token encryption key (shipped in #1702, separate from `STRYD_FERNET_KEY`) was undeclared, so the `alembic upgrade head` preDeployCommand hard-failed on deploy. The key value must still be set manually in the Render dashboard per service; the secrets comment block now documents it alongside the Fernet key generation command
- #1735: make `docs/release-process.md` rollback guidance release-agnostic — Step 3c (pre-deploy snapshot) and Step 7 (rollback) no longer name specific column renames from a past release; they instead tell operators to inspect the new `alembic/versions/` migrations against the current PRD head for `op.drop_column` / `op.drop_table` / `op.alter_column` (rename) calls and treat any as destructive/unsafe for code-only rollback

## Sprint 130.1 — pre-PRD review hardening (security, LLM policy, migrations, session/weight fixes)

- #1702: encrypt Strava and Google OAuth tokens at rest — `strava_tokens` and `google_oauth_credentials` now store `access_token_encrypted` / `refresh_token_encrypted` (Fernet via new `OAUTH_FERNET_KEY`, separate from `STRYD_FERNET_KEY` so keys rotate independently). New `encrypt_oauth_token` / `decrypt_oauth_token` in `crypto.py`; `strava.py`, `google.py`, and the `_upsert_*` writers encrypt on write and decrypt on read. Migration `b1be92b4c4ff`; `OAUTH_FERNET_KEY` must be set in Render before applying
- #1705: add baseline HTTP security headers on every response via new middleware — `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Content-Security-Policy: frame-ancestors 'none'`, `Strict-Transport-Security: max-age=31536000; includeSubDomains`
- #1703: extend the CSRF double-submit check to admin-only endpoints — the admin session cookie (`ADMIN_COOKIE_NAME`) now also triggers the `X-CSRF-Token` requirement on mutating requests; `admin_login` sets the CSRF cookie and `admin_logout` clears it
- #1704: key login/admin lockout on the proxy-aware client IP — new `get_client_ip` reads the rightmost `X-Forwarded-For` entry (authoritative behind Render's reverse proxy, un-spoofable), falling back to `request.client.host`
- #1717: fail closed on missing `SESSION_SECRET` — the app now raises at startup instead of generating an ephemeral secret when `ENVIRONMENT` is not `local`/`test`
- #1696: fix IDOR on `GET /api/sync/strava/latest` and `/api/sync/stryd/latest` — a non-admin user passing another user's `user_id` now gets 403 instead of that user's sync history
- #1718: drop the unused client-supplied `user_id` from `POST /api/imports/sleep` — the endpoint derives the user from the session only
- #1695: remove the week-level LLM call from `plan_suggestions.py` (enforces "planning has no LLM") — `_call_llm` is now a stub returning `None`; `get_suggestions` / `get_suggestions_from_facts` always use the deterministic template/history fallback. `projection.py` docstring updated accordingly
- #1706 / #1714: migration hygiene — add `scripts/check_migration_ids.py` lint (blocks hand-authored sequential-letter revision ids) wired into the CI migrations-check gate, and add `CREATE INDEX CONCURRENTLY` for indexes on pre-existing live tables in the affected migrations
- #1701: document the already-applied-column-rename case in the migration rollback story (`docs/release-process.md`)
- #1694: document the PRD compute-worker deployment (`docs/worker.md` § Live PRD runbook); `render.yaml` keeps `BANISTER_REFIT_ENABLED=1` (in-process fallback ON) until a PRD worker is confirmed running
- #1697: window-proportional minimum-entry gate in `weight_stats()` — `min_entries` is now `max(3, min(MIN_N_DAYS, round(window_days × coverage_threshold / 100)))` instead of a hardcoded 21, so the 7-day "recalibrate maintenance" window can become readable
- #1698 / #1713: fix `get_weight_chart` deltas — remove the duplicate post-assignment that computed `delta_7d_kg` twice, and derive `delta_30d_kg` from `weekly_rate_ewma_kg × 4` when the EWMA rate is readable so the 7-day and 30-day figures stay consistent with the rate pill
- #1692: restore the Body Composition card — `compute_composition_trend` now emits the `latest` (lean/fat/body-fat trend means) and `verdict` keys the frontend card and timeline overlay expect
- #1693: block session refill that would silently destroy pinned rows — `fill_slot` short-circuits with `refill_blocked` / `refill_reason` when pinned rows exceed the slot maximum of 12 instead of falling through to a template that discards all pins
- #1699: generated session rows are stamped `state:"pending"` (not `"done"`) at creation, so `actual_tss` no longer populates before the athlete marks anything done; `structure_actual_spend` returns `None` until at least one row is explicitly done
- #1700: align frontend session-budget math with the backend refill contract on skipped-but-pinned rows — `sum_spend(only_done=True)` now counts only rows whose state is exactly `done`
- #1712: case-insensitive dedup in `fill_strength`'s `used` set (and `plan_pattern_fill` helpers) so a differently-cased name can't produce a duplicate exercise
- #1691: unhide the fuel food-logging panel (was wrapped in hidden markup, completely inaccessible)
- #1709: restore the proper HTML-escaping fallback in `plan-fill-preview.js` (previously weakened to satisfy a CI string-match)
- #1719: remove the orphaned adherence write in `fuel.js` targeting a DOM element that no longer exists
- #1711: delete dead code never called in production — `apply_swap` / `apply_add` (`session_swap.py`) and `merge_pinned_and_filled` (`session_pins.py`)
- #1707: sign-off note on the `weight_plans` table drop (historical non-active rows) — see `tests/test_1707_weight_plans_drop_sign_off.py`

## Sprint 129.1 — code-review follow-up fixes (readiness baseline, plan-duration plumbing, projection/schema cleanups)

- #1390: readiness `rhr_baseline` now uses a 30-**day** RHR window instead of 7 days, matching how readiness scores RHR — `get_home_readiness` and `_build_readiness_block` compute `rhr_30d_avg` and pass it as `rhr_baseline`, and `rolling_baseline` gains an `rhr_30d_avg` field alongside the existing `rhr_7d_avg`
- #1479: populate `planned_duration_seconds` on run payloads — new `_planned_duration_map` helper in `main.py` maps each run workout to its matched `PlannedSession`'s parsed block duration (via `plan_matching._planned_duration_seconds`), wired into the signal-scores, as-of, athlete-performance, weekly-summary, and projection run payloads. This activates the previously-inert endurance plan-short guard in `running_performance.py`; a workout with no matched session (or no parseable block duration) is absent from the map, so the guard's absolute-only fallback is unchanged
- #1465: give the injured branch of `undertrained_area_under_ramp` a structured `deferred_recovery: true` evidence entry so consumers can distinguish "defer, you are injured" from "load this area" without parsing the recommendation text (the code and severity stay the same; only the evidence gains the flag)
- #1277: drop the legacy `half_equivalent` / `half_equivalent_seconds` keys from the projection payload and the `compute_half_equivalent` module alias in `projection.py` — only the `half_race_equivalent*` names remain after the #1176 rename
- #1515: `/api/brief/today` reads `schema_version` from `daily_brief.SCHEMA_VERSION` instead of hardcoding `3`, so the endpoint tracks the constant automatically
- #1518: update the stale "SCHEMA_VERSION 2" docstrings in `daily_brief.py` (module and `build_brief`) to "SCHEMA_VERSION 3" to match the shipped schema
- #1459: `/api/plan/today` (worker) empty-state response now includes the AC-specified `session_type: null` field when no session is planned
- #1319: call `_emit_startup_info()` at `llm.py` import time (and fix the negated `not ... in` env check) so the LLM-coaching startup log actually fires
- #1560: deduplicate the Half-Equivalent column block in `training-performance.js` into a shared `_halfEquivCol(r)` helper used by both the planned and completed race cards
- #1415: refresh the weekly fuel card after a sync-deficit — `fuel.js` now also calls `_fuelLoadWeek()` (in addition to `_fuelLoadToday()`) so the weekly projection reflects the new deficit

## Sprint 128 — code-review follow-up cleanup (dead-code & unused-parameter removal)

- #1519: remove the unused `atl` parameter from `_load_interpretation` in `daily_brief.py` — the interpretation label is derived only from `tsb` (and `ctl`), so the signature is now `_load_interpretation(ctl, tsb)` and `_assemble_form` no longer passes `atl`
- #1565: drop the private-prefixed `_REGISTRY` and `_RUN_FILTER` names from `gap_analysis/engine.py`'s `__all__` — a leading-underscore name marked private should not be re-exported, so `__all__` is now just `["GapAnalysisFinding", "run_gap_analysis"]`
- #1590: remove the redundant timeout resolution in `worker_client.delegate_sync` / `delegate_backfill` — the `_post` helper already resolves the default, so both now pass `timeout=timeout` directly instead of the `timeout if timeout is not None else get_worker_timeout()` ternary (the env-configurable default from #1306 is unchanged)
- #1531: remove the unused `todayStr` parameter from `_buildHabitRow` in `frontend/js/habits.js` and its call site in `renderDailyGrid`
- #1511: remove the dead `worker_url` plumbing from `scripts/export_brief.py` — the CLI no longer computes or threads a worker URL (the daily brief is assembled in-process); `_build_brief` is called with just `for_date`/`user_id`, and `--worker-url` remains an accepted no-op kept for backward compatibility
- #1309: trim the multi-paragraph docstring on `activity_streams_to_strava_dict` to a single summary line
- #1301: document the private SQLAlchemy attributes referenced in `tests/test_memory_config_hardening__1292.py` (test-only clarifying comment)
- #1552: remove the unused `import pytest` from `tests/test_curve_data_non_emptiness_check__993.py` (guarded by regression test `test_remove_unused_import_pytest__1552.py`)
- #1564: replace the hardcoded `/Users/zeal-server` absolute path in `tests/test_1466_consistent_run_matching.py`'s subprocess `cwd=` arguments with a dynamic `pathlib.Path(__file__).resolve().parents[1]`, so its five `subprocess.run` calls are portable across clone directories (guarded by regression test `test_1564_fix_hardcoded_cwd_in_test_1466.py`)

## Sprint 127 — code-review follow-up hardening (strava detail promotion, per-set strength TSS prefs, migration reversibility, observability)

- #1307: promote the four most-accessed Strava detail scalars to columns on `strava_activities` — `sync_strava_activities` now writes `laps`, `splits_metric`, `best_efforts`, and `calories` alongside `detail_payload` at sync time, and `_strava_source_dict` reads them from the promoted columns (falling back to `detail_payload` only for rows synced before the columns existed, detected via `laps IS NULL`). Avoids loading the large deferred `detail_payload` blob for these fields on new rows. Migration `ad22fdb94551`
- #769: add `scale_constant` and `max_tss` columns to `user_preferences` and a thin caller `get_strength_tss_per_set_for_workout` in `tss.py` — reads the two per-set strength-TSS preferences from the user's row and delegates to `calculate_strength_tss_per_set_with_prefs`. Neither value is given a hardcoded default; a null preference yields a null TSS result with a reason string. Migration `1a199ee7593e`
- #545: unify the `source` field in `_workout_list_dict` — the workout-list serializer now returns `source or tss_source or "manual"` instead of a bare `source`, matching the training-log list endpoint so a null `source` no longer leaks to clients
- #939: bound the `HabitLog` query in `GET /api/habits/adherence` to the last 60 days (`log_date >= today − 60d`), so adherence no longer scans a habit's entire log history
- #1305: log (not silence) DB errors in the `get_sync_status` `worker_job_runs` fallback — the bare `except: pass` now emits a `warning` with the exception instead of swallowing it
- #992: restore INFO log level for performance-observability logging in `get_athlete_performance` — the `performance score request` log entry is emitted at `INFO` (guarded by `isEnabledFor(INFO)`) instead of `DEBUG`, so it is visible under the default log level again
- #1386: implement `downgrade()` in the `verdict_history` migration (`bf3b956dd2e0`) — was a no-op; now idempotently drops the `ix_verdict_history_user_date` index and `verdict_history` table, making the migration reversible
- #1393: remove dead/duplicate code from `training_verdict.py` — deleted the redefined `READINESS_LOW_TODAY` / `READINESS_LOW_TREND` constants, the unused `_VERDICT_ORDER` map, and the unreferenced `_downgrade_one` helper
- #1563: add the missing assertion to `test_debug_log_emitted_on_value_error` (AC3 was previously unverified — the test asserted nothing)
- #1300: add a positive assertion to `test_worker_app_not_gated` to complement the negative string check for the worker refit scheduler
- #835: fix a hardcoded absolute path in `test_no_consistency_module_duplicates_met_rule` (made portable via a `conftest.py` glob translation) so the assertion is no longer a no-op in CI
- #1414: include `auto_periodize` in the fuel `get_today_payload` — the payload returned by `GET /api/fuel/today` (and the recomputed `PUT /api/fuel/settings` response) now carries the `auto_periodize` flag, so the HTTP test asserting it is no longer checking an absent field
- #1411: skip the week-phase resolver DB lookup when `auto_periodize` is off — `get_today_payload` / `get_week_payload` only call `_resolve_week_phase_from_db` when `auto_periodize` is on; when off, the phase is set directly to `("base", "Base week — full deficit")` without querying the DB
- #1550: exclude the stray skip-only `test_weekly_coach_double_fire__1543.py` (merged under #618 before #1543's implementation landed) from collection via a `conftest.py` `pytest_ignore_collect` guard, so `--collect-only` no longer raises on machines without UAT env vars set

## Sprint 126 — code-review follow-up fixes (form-metrics window, habit form, gap phrasing, chart/calendar state)

- #1443: form-metrics rolling mean is now a 28-**calendar-day** window, not a 28-**run** window — `_rolling_mean` in `main.py` computes each row's trailing simple mean over the inclusive `[date − 27d, date]` calendar window (accepting either a `datetime.date` or an ISO string) instead of the previous fixed 28-row window. The `GET /api/training/form-metrics` `rolling_means` now reflect calendar-day windows; the endpoint docstring/response notes were updated accordingly
- #1471: render LLM coach phrasing in the improvement (gap) panel — the gap-finding evidence line in `training-performance.js` now shows `f.phrasing` when `f.phrasing_source !== "template"`, falling back to `f.evidence_text` when the phrasing is template-sourced or absent
- #1282: remove the hidden `plan-modal-type` `<select>` from `training-log.html` (added by backend ticket #1028) — replaced the `hidden`/`aria-hidden` select with an off-screen but accessible select (`aria-label="Entry type"`), and split the single "+ Add" button into "+ Add Race" / "+ Add Checkpoint" buttons wired to `openModal(null, "race")` / `openModal(null, "checkpoint")`
- #868: binary+weekly habit no longer silently hardcodes `weekly_target=7` with no UI feedback — the habit form now disables the "weekly" schedule option for `binary` habits (`_sfUpdateVisibility` resets a stray weekly selection back to daily), and `_sfFormToApiPayload` defensively maps any binary habit to `daily_checkmark`
- #853: `_hcalInitialized` reset on user switch — the habits page `userChanged` handler now resets `_hcalInitialized = false` and `hcalFetchedRange = null` before reloading, so switching users no longer shows the previous user's stale habit-calendar data
- #1255: `_activeTapDate` cleared on every tooltip hide — `WeightChart._hideTooltip` now nulls `_activeTapDate` so any hide path (not just the tap-toggle path) resets tap state

## Sprint 125 — daily-brief consolidation & code-review follow-up hardening

- #1508: `docs/features/api.md` documented `GET /api/planned-sessions` with the old flat-array shape; corrected to the week-bundle object `{from, to, days:[...]}` where each day carries `planned`/`unplanned` arrays, plus the `actual` matched-workout summary, `estimated_tss`/`estimated_distance_km`, and `plan_warnings`/`candidates` fields
- #1509: `_build_brief` no longer duplicated in `scripts/export_brief.py` — the full assembly (including `_assemble_coach`) lives in `backend/services/daily_brief.py`; the CLI is now a thin wrapper delegating to the service (four-arg signature and helper re-imports preserved for existing test patches)
- #1510: consistent non-UUID `user_id` handling in daily-brief assembly — `_build_highlights_md` now guards the `uuid.UUID(...)` conversion and returns `""` for non-UUID ids instead of raising, matching the empty-plan behaviour elsewhere
- #1517: batch week-plan lookups into one query — new `_get_plans_for_date_range` fetches all `PlannedSession` rows for `[today, Sunday]` in a single date-range query and passes a `plan_cache` to `_assemble_week_plan`, replacing the per-day `_get_plan_for_date` calls
- #1523: coach_plan timeline phases no longer invert (`start_date > end_date`) for near-term / available-load inputs — the hold phase anchors to the previous day when load is already available (`unlock_date <= today`), and any inverted/zero-length phase is dropped before sorting
- #1529: promote `weekly_coach_message` private helpers to public API — `load_inputs_for_user`, `build_projection_info`, and `format_hms` are now public (back-compat `_`-prefixed aliases kept); `coach_facts` imports the public names instead of reaching into privates
- #1530: deduplicate the `_TARGET_CTL` constant — `weekly_coach_message` now imports it from `coach_plan` rather than redefining the same per-distance target-CTL map
- #1555: degraded advisories no longer embed raw exception text — the gap-analysis and training-verdict error advisories show fixed user-friendly text ("… temporarily unavailable.") instead of interpolating the exception
- #1516: converge `week_plan` on a single shape `{"days": [...]}` across API, service, and docs — `GET /api/brief/today` normalizes the service's list to the canonical dict, dropping the old `_build_week_plan` seven-day builder in `main.py`

## Sprint 124 — endurance recalibration, habit-streak semantics, API/frontend consolidation

- #1331: Recalibrate endurance training-run path — runs were under-reading vs race-demonstrated fitness. In `running_performance.py` the HR-extrapolation exponent goes `1.5 → 2.5` (k=1.5 mapped easy runs at ~140/155 bpm to ~408 s/km equivalent vs the 360 threshold, ~48 s/km pessimistic; k=2.5 lands typical aerobic sessions within ~5–10 pts of race fitness) and the durability factor softens from `1 − dec/50` to `1 − dec/100` (20% decoupling now costs 20% instead of 60%). Bumps the persisted performance-score `formula_version` `vdot-v12 → vdot-v13`
- #836: Align `'weekly'` schedule_type semantics in habit streaks — `compute_streak` previously routed both `times_per_week` and `weekly` through `_weekly_streak` (count-per-week logic). A new `_weekly_day_streak` handles `weekly` as a specific-weekday habit (`schedule_target` = weekday index 0–6): one period per calendar week on that weekday, today treated as pending when it falls on the target day and isn't yet logged — matching `compute_consistency`. `times_per_week` still uses `_weekly_streak`
- #1601: S2 — API unification: fold the Hermes surface into the main API. The `_extract_target` planned-session helper (distance/duration/intensity extractor), previously duplicated verbatim in `backend/worker_app.py` and `backend/services/daily_brief.py`, is consolidated to one canonical `extract_session_target` in `daily_brief.py`; `worker_app.py` now imports it (back-compat alias `_extract_target` kept in both). Response shapes unchanged
- #1603: S4 — Frontend consolidation: one shared lib for escaping, dates, and formatting. `formatDurationCompact` (`"3h 3m"`, `"45m"`) moves into `frontend/js/lib/training-format.js`; both `training-log.js` call sites now delegate to it (month headers gain the space, `"3h3m" → "3h 3m"`). Zone-2 HR-band defaults move to `window.Zone2` (`zone2-constants.js`), consumed by `run-detail-view.js` with a 130/155 fallback; the dead `RUN_DETAIL_ZONE2_HR_MIN/MAX` constants are removed. Adds `ui-states.js` loading-state to the habits day grid and to run-view/sessions/strength-view pages

## Sprint 123.1 — code-review follow-up hardening (perf, plan-draft ops, reconcile, dead code, docs)

- #1578: `/api/athletes/{id}/performance` cold-cache path bounded — the cache-miss branch of `get_athlete_performance` no longer loads the athlete's entire run history plus a per-workout splits query. Runs are now capped to a trailing window (`_RUN_HISTORY_CAP_DAYS = 400`, covering the 90-day scoring window plus buffer) and all splits for the qualifying runs load in a single `IN (...)` query instead of N sequential per-workout queries. Peak in-request memory on a 512 MB dyno stays ≤ ~1 MB for the runs list, resolving the OOM observed in the 2026-07-22 incident
- #1579: SCHEMA.md backfilled with 6 tables missing since the 2026-07-22 release — `daily_briefs`, `plan_drafts`, `training_preferences`, `preference_proposals`, `user_custom_presets`, `preference_import_audits` — and the `weekly_coach_messages` `for_date` column / `(user_id, for_date)` uniqueness change (migration `d35f3915950e`). Documents that `d35f3915950e` is effectively one-way (downgrade fails once multiple per-day rows exist for one ISO week) and that its dedup DELETE is unaudited
- #1580: Smoke suite now catches schema drift — new unauthenticated `GET /api/health/schema` returns `{repo_head, db_head}` comparing the repo's expected Alembic head against the live DB's stamped version, so the smoke suite can probe for migration drift and multiple-head conditions
- #1582: Daily coach dedupe key mismatch fixed — a post-sync job and a scheduled batch job waking on the same calendar day no longer both fire LLM generation for the same user. `_run_daily_coach_batch` now short-circuits per user via `_daily_coach_message_exists(db, user_id, today)` (checks `WeeklyCoachMessage` on `(user_id, for_date)`) and records `skip_already_generated`
- #1583: Plan-draft refresh/regen endpoints gated on `pipeline_enabled()` — `POST /api/plan/draft/refresh` and the slot-regen route now return `400` (`plan pipeline not enabled; set PLAN_PIPELINE=skeleton_v2`) when the pipeline is disabled instead of enqueueing no-op jobs, and `enqueue_plan_draft` returns `None` immediately when the pipeline is off
- #1584: Reconcile no longer leaves a stale `workout.np` — when stream ingest finds power samples but NP compute returns `None` (samples present but insufficient), `_ingest_streams` now clears `workout.np` instead of preserving the previous value
- #1585: Plan-draft slot-op hardening — `move`/`swap`/`add` in `plan_skeleton_ops` reject out-of-range day offsets (block with `day out of range 0-6`); `remove`'s TSS redistribution re-applies the per-slot floor so the ceiling clamp can't push a slot below it; `update_draft_slot` accepts an optional `draft_version` and returns `409 stale_draft` on mismatch; and `replan_remaining_budget` scopes matched-workout TSS to the requesting user (`w.user_id == user_id`)
- #1587: Training-plan/log button-state bugs fixed — apply-draft button re-enables after a successful apply, the week loader's error path calls `onDone()` so the view no longer sticks on "Loading…", and the training-log "Load older workouts" trigger guards against a double-fire
- #1588: Dead code cleanup — removed unused `llm.llm_transport()`, `main._trigger_curve_rebuild_background()`, and an unused `start_date` local / stale `selectinload` and `date` imports

## Pre-release hardening — PRD merge-review blocker fixes (2026-07-22)

- Session-poisoning fixes: `plan_prefs_accessor.get_plan_prefs`, `plan_suggestions.assemble_facts` (prefs fetch), and `coach_narrative.generate_brief` (daily-brief persist) all swallowed exceptions from code paths that write to the DB without rolling back the caller's session. A prefs carry-forward race or a `(user_id, brief_date)` unique-constraint race left the shared Postgres session in an aborted-transaction state, turning every subsequent query in that request/job into `InFailedSqlTransaction` — including a 500 on a plain `GET /api/coach/brief`. Each site now rolls back on failure
- LLM atom hardening in `coach_narrative`: atom fields are coerced with `str()` before validation (GLM's `json_object` mode does not enforce types — an int/list field previously crashed `.strip()`), and each plain-path generation attempt is wrapped in try/except so a malformed payload counts as a failed attempt and falls through to the deterministic `_fallback()` instead of crashing `generate_brief` and 500ing the brief endpoint
- Removed dead `frontend/js/preferences.js` (322 lines): never loaded by any page and none of its DOM ids exist — the live preferences UI is inline in `training-plan.js`; the old `/preferences` page is a redirect stub

## Sprint 122 — code-review follow-up hardening (goal envelope, snapshot/recompute guards, weight-plan validation, habit calendar range)

- #1524: `GET` and `PUT /api/coach/goal` now return the same envelope — `PUT` previously returned the bare goal dict while `GET` wraps it as `{"goal": {...}}`. `put_active_goal` in `backend/routers/coach.py` now returns `{"goal": _goal_dict(goal)}`, so a client can read the created goal from `.goal` after a write exactly as it does after a read. Validation/behaviour otherwise unchanged (README API tables updated)
- #1432: `recompute_user_snapshots` guarded in `accept_calibration` — the CTL/ATL preference write already commits before the snapshot recompute, so a recompute error no longer 500s the endpoint. The recompute is now wrapped in `try/except Exception` (returning `snapshots_recomputed: 0` on failure); stale snapshots self-heal on next read via the existing `ctl_days`/`atl_days` mismatch guard
- #1434: Dropped the hardcoded `formula_version="1"` at the `_build_snap` call site in `backend/routers/projection.py`, so the prediction snapshot uses `prediction_snapshot.FORMULA_VERSION` as its single source of truth instead of a literal that could silently drift from the module constant
- #1420: Prediction-snapshot write failures are now logged — the `try/except` around `_write_snap` in `backend/routers/projection.py` no longer swallows errors with a bare `pass`; it logs at WARNING with `exc_info=True`. Snapshot failures still never break the projection response
- #1308: `WorkerUnavailable` 503 detail body no longer leaks env-var names — `backend/services/worker_client.py::_post` raises a generic `"Worker configuration error"` when `WORKER_BASE_URL`/`WORKER_SHARED_SECRET` are unset, logging the specific missing variable server-side at WARNING instead of returning it in the client-facing detail
- #896: `compute_plan_line` guards against `plan.goal_date=None` — `backend/services/weight_plan.py::compute_plan_line` now returns `[]` immediately when the plan has no `goal_date`, rather than passing `None` into date interpolation
- #894: `validate_weight_plan_required` now also guards `start_date` — the validator (`backend/models.py`) takes an optional `start_date` argument and returns `(None, "start_date is required")` when it is missing, matching the existing start/goal-weight checks
- #850: Habit calendar fetch range covers the displayed week strip — `_refreshHabitCal` in `frontend/js/habits.js` expands the fetch range to the union of the visible month and the week strip when the week crosses a month boundary, so week-strip navigation no longer fetches only the month range and misses days in the adjacent month

## Sprint 121 — code-review follow-up hardening (verdict guards, goal projection, weekly-habit calendar, worker timeout)

- #1473: `back_off` verdict guard now fails closed on a verdict-computation error — `gap_add_to_plan` previously blocked load-adding sessions only when the verdict was explicitly `back_off`, so a `None` verdict (load data unavailable / computation failed) fell through and *allowed* the session. It now returns `409 {"code": "verdict_unavailable"}` when the verdict cannot be computed, disabling load-adding sessions until load data is available
- #1399: `verdict_history` index direction drift fixed — `VerdictHistory.__table_args__` now declares `ix_verdict_history_user_date` on `(user_id, verdict_date DESC)` to match the descending index the migration actually creates (`bf3b956dd2e0`), so the model is the accurate source of truth and future autogenerate runs don't spuriously re-create the index
- #901: already-at-goal mapped to a distinct reason — `build_arrival_projection_response` now returns `reason: "already_at_goal"` (with `recent_rate` carried through) when `project_arrival` reports "already at or past goal", instead of collapsing it into the generic `insufficient_data` bucket. Other non-projectable reasons still surface as `insufficient_data`
- #849: history-calendar day status excludes weekly habits — `computeDayStatus`, `computeAllHabitsDaySummary`, and `computeSingleHabitDayStatus` in `frontend/js/habits.js` now consider only `daily_checkmark` habits for daily met/not-met logic. Weekly habits (`weekly_count` / `weekly_minutes`), which aren't expected to be logged every day, return `no-data` for a missing log rather than polluting the daily calendar with false `not-met` marks
- #1306: worker HTTP timeout is env-configurable — `backend/services/worker_client.py` reads `WORKER_TIMEOUT_SECONDS` (default `10`, non-integer falls back to `10`) via new `get_worker_timeout()`, applied to `_post`, `delegate_sync`, and `delegate_backfill`. Lets slow home-server links raise the timeout to avoid spurious 503s on long backfill / sync-delegation calls

## Sprint 120 — PR-endpoint curve fix, cadence-drift easy-run isolation, gap-analysis run-matching, phase-chip gating & half-marathon equivalent

- #993: Run-PR endpoint now checks `curve_data` non-emptiness, not just row existence — `get_athlete_run_personal_records` computed `curve_populated` as `session.get(_AthleteDurationCurve, uid) is not None`, so an athlete whose earlier rebuild found no power data (leaving a row with `curve_data={}`) skipped the rebuild and logged `duration_curve_populated=True` despite having no usable curve. It now gates on `bool(curve_row and curve_row.curve_data)` both before and after `_rebuild_athlete_duration_curve`, so a row with empty `curve_data` is retried when the athlete has run history and the pre-detection log reflects the true populated state. Thresholds still come from `_DEFAULT_DURATION_LADDER` via `fetch_and_compute_curves` — no values hardcoded
- #1173: Half-marathon-equivalent surfaced on race/checkpoint cards — `projection_service.race_to_dict` now includes `half_marathon_equivalent_seconds` (computed via `riegel_half_equivalent(actual_time_seconds, distance_km)`, `None` when no finish time or distance), matching the field already present in `_race_dict`. `frontend/js/training-performance.js` renders a new "Half Equivalent" column (`21.1 km equiv.`) on both upcoming and completed race cards when the value is present, so results across distances can be compared apples-to-apples
- #1412: Phase chip suppressed when auto_periodize is off — `fuel.py` `get_today_payload`/`get_week_payload` now force `week_phase = "base"` / `week_phase_reason = "Base week — full deficit"` whenever `settings["auto_periodize"]` is false, and `frontend/js/fuel.js` hides `fuel-phase-chip` when `week_phase === 'base'`. Users who have not opted into auto-periodization no longer see a misleading taper/ramp phase chip
- #1463: `cadence_drift` now isolates easy runs from the cadence baseline — both the recent-28d and long-baseline windows are filtered to an easy-run intensity band (power within ±`CADENCE_EASY_POWER_BAND_WIDTH_W`/2 = ±25 W around the lower of the two windows' mean power, anchoring to the lighter-effort mix). Runs without `power_w` are excluded; the recent window must have ≥ `MIN_RUNS_PER_WINDOW` powered runs to anchor the band, and the long baseline falls back to all cadence-valid runs when it has no power data at all (e.g. Garmin-only imports). Prevents interval/hard efforts from polluting the cadence-drop comparison
- #1466: Consistent `workout_type` run-matching in gap-analysis input gathering — new module constant `_RUN_FILTER = "lower(workout_type) LIKE '%run%'"` in `gap_analysis/engine.py` (exported via `__all__`) now backs the weekly training-load query, which previously used exact `workout_type = 'run'` and silently dropped subtypes (`trail_run`, `long_run`) and mixed-case variants (`Run`). All single-table gather queries now share the same predicate
- #1413: Narrow broad `except` in ramp computation — `_resolve_week_phase_from_db` in `fuel.py` now catches only `ValueError` (with a debug-level log) instead of bare `except Exception: pass`, so real bugs in `compute_load_plan`/`get_weekly_volume` are no longer silently swallowed; only the expected data-absent error falls back to the base phase
- #1389: Readiness recompute failures no longer 500 a committed metric write — `create_daily_metric`, `patch_daily_metric`, and `upsert_daily_metric` now wrap `_readiness_compute_and_store` in `try/except Exception` with a warning log (`exc_info=True`); the metric write already succeeded and the HTTP response is unaffected

## Sprint 114 — Race-based goal fallback & weekly-coach scheduler fixes

- #1541: Race-based fallback for active-goal resolution — new shared resolver `backend/services/goal_resolution.py::resolve_active_goal(user_id, db)` returns the active `PerformanceGoal` unchanged when one exists, otherwise falls back to the nearest qualifying A-priority Race (`status ∈ {planned, active}`, non-null `goal_time_seconds`, ordered by `race_date` asc nulls-last) wrapped in a duck-typed `_RaceGoalAdapter` exposing `user_id`/`race_date`/`race_distance`/`target_time`; `race_distance` is derived by nearest-bucket mapping (5 km→`5k`, 10 km→`10k`, 21.0975 km→`half`, 42.195 km→`marathon`). This lets users who set their goal via an A-race in the Plan tab receive coach output (weekly message, Hermes daily-brief coach block) without a `PerformanceGoal` record. `weekly_coach_message.py::_load_inputs_for_user` and `scripts/export_brief.py::_load_goal_for_user` now call the shared resolver instead of querying `PerformanceGoal` directly; `backend/routers/coach.py` and the `performance_goals` table are untouched
- #1542: Unified next-race resolution in `build_coach_facts()` — the next race is now resolved exactly once via `_resolve_next_race()` (A-priority planned/active first, then any planned/active race, both ordered by `race_date` asc nulls-last) and passed into `_enrich_load_context()`, `_dream_block()`, and `_estimate_for_a_race()`; those call sites no longer run their own independent `Race` queries. Fixes the inconsistency where Now/Load facts (ceiling TSS, deload flag, distance-based CTL-target label) ignored a B/C-priority race and silently assumed a marathon while Dream and finish-time projection referenced that race — all three sections now describe one consistent plan
- #1543: Weekly-coach scheduler double-fire fix — `_scheduler_loop()` in `backend/worker_app.py` no longer re-enqueues `weekly_coach` at the second wake time on multi-wake days. New helper `job_queue.has_done(dedupe_key)` checks for an existing `done` row, and the scheduler skips enqueue when the ISO-week job already completed (`enqueue()` alone only dedupes against queued/running rows, not completed ones). A failed or still-queued/running first run is unaffected — the skip is conditional on a `done` terminal state only, so a failed 06:00 run does not block the 18:00 retry. The misleading "06:00 + 18:00 only run once" comment is corrected

## Sprint 113 — Deterministic coach plan (goal → levers → weekly message → Home card)

- #1501: `PerformanceGoal` model + goal-setup flow — new `performance_goals` table (one active race goal per user) and `backend/routers/coach.py` with `GET /api/coach/goal` (returns the active goal or `{"goal": null}`) and `PUT /api/coach/goal` (deactivates any existing active goal, then inserts the new one). Body validated via Pydantic: `race_distance` ∈ `{5k, 10k, half, marathon}`, `target_time` a positive integer (seconds), `race_date` ISO `YYYY-MM-DD` and strictly in the future. Migration `f5413962c763_add_performance_goals_table` (check constraint `ck_performance_goals_race_distance_values`, index `ix_performance_goals_user_id`)
- #1502: Deterministic coach-plan lever & phase engine — new `backend/services/coach_plan.py` (`build_plan_state()`) translating training-load and weight signals into structured coaching state: load/weight levers, periodization timeline (phase + ACWR-convergence simulation, capped at `ACWR_CONVERGENCE_WEEKS_CAP` weeks), interaction constraints (deficit capped to zero during ramp; ACWR lock at `1.30`), and lever ranking. Pure rule/math logic — zero LLM imports (enforced by a static test); consumed by the weekly-message and daily-brief surfaces
- #1503: Deterministic race-time projection — new `backend/services/coach_projection.py` mapping recent running efforts to two finish-time forecasts: `current_predicted_sec` (Riegel projection from the best recent effort, exponent `1.06`, weight-adjusted to present body mass) and `plan_predicted_sec` (extends the current prediction through the coach-plan CTL ramp to race week via the CTL→pace model and target-weight adjustment). Confidence band narrows with more qualifying efforts (`max(BAND_MIN_SEC, BAND_BASE_SEC / sqrt(n_efforts))` scaled to race distance). No LLM calls
- #1504: Weekly coach-message generation + API — new `backend/services/weekly_coach_message.py` composes a structured 5-element weekly message from `coach_plan.build_plan_state()` + projection outputs (`compose_deterministic_message()` is pure; `_build_message()` tries an LLM warmth-rephrase layer and falls back to the deterministic text silently on any failure), persisted one-per-ISO-week in the new `weekly_coach_messages` table (upsert on `(user_id, for_week)`). New read routes `GET /api/coach/weekly-message` (latest) and `GET /api/coach/weekly-messages?limit=` (history, newest-first, 1–52). CLI runner `scripts/run_weekly_coach.py` generates messages for users. Migration `5b2f59e19e14_add_weekly_coach_messages_table`
- #1506: Habits split into Training and General sections — new `habits.section` column (`training` | `general`, default `general`, check constraint `ck_habits_section_values`), surfaced through all habit serializers (`_habit_dict`, `_habit_dict_v2`, `_habit_log`/week views, Home habits block) and accepted/validated on `POST`/`PATCH /api/habits` (422 on an invalid value). Habits UI (`frontend/js/habits.js`, `frontend/js/home-strip-habits.js`, `frontend/css/habits.css`) groups habits under Training vs General headers. Migration `f2334eacc205_add_habit_section` (adds the column, backfills existing rows to `general`, then sets NOT NULL + default)
- #1505: Coach card surfaced on Home dashboard — new `frontend/js/home-coach-card.js` registers `home-coach-card` in the gridstack REGISTRY (mobile 1-col, tablet 4-col, desktop 4-col spans) and fetches `/api/coach/goal` + `/api/coach/weekly-message` in parallel; renders goal line, projection banner, lever-status pills, Now-directive sentence, and a collapsible "Full message" section with `esc()`-escaped content. Skeleton state shown while both API calls are in-flight; quiet unavailable state (no error, no spinner) when no active goal is set, pointing to the Race goal card. `scripts/export_brief.py` gains `_assemble_coach()` (+ `_load_goal_for_user`, `_build_plan_state_for_user`, `_coach_lever_strings` helpers) that returns `{directive, projection, levers}` from the coach-plan engine when an active goal exists, or None otherwise; `_build_brief()` includes the `coach` key only when the result is non-None. `SCHEMA_VERSION` bumped 2 → 3 (minor addition, all pre-existing fields unchanged). `npx impeccable detect` passes with zero new violations

## Sprint 112 — Daily-brief shared service, SCHEMA_VERSION 3 contract & Hermes API reference

- #1496: Daily-brief assembly extracted into a shared service — new `backend/services/daily_brief.py` is now the single source of truth for building the Hermes coaching brief. It assembles the payload (today/tomorrow sessions, form CTL/ATL/TSB/ramp/flags/interpretation, recent-window adherence + load trend + weekly `highlights_md`, weight status, and gap-analysis/verdict/weight advisories) with **no HTTP calls** — plan data comes from the `PlannedSession` model directly, weight status from `compute_weight_status`, load from `training_load`, findings from the gap-analysis engine. Public entrypoint `build_brief(user_id, for_date)`; `scripts/export_brief.py` is now a thin CLI wrapper that calls it instead of duplicating the aggregation logic
- #1497: Brief contract enriched to `schema_version: 3` — the `form` block gains an `acwr` field (rounded 4dp, null when unavailable), and a new top-level `week_plan` array lists the remaining days of the current Asia/Bangkok week after tomorrow (through Sunday), each entry carrying `date` / `day` / `session_type` / `intensity` / `duration_min` / `planned`. `week_plan` is empty when tomorrow falls on a weekend or past this week's Sunday
- #1500: Hermes external-agent API reference — new `docs/features/api.md` documents the perf-coach endpoints called by the Hermes coaching assistant: authentication (session cookie for main-app port 9000, `Authorization: Bearer` token for worker port 9100), query parameters, response shapes (including the `GET /api/brief/today` daily-brief payload), and integration examples. Linked from the README API section
- #1499: Daily Brief widget cards on the Home grid — a new authenticated `GET /api/brief/today` endpoint returns the `build_brief` payload (stamped `schema_version: 3`) plus a `week_plan.days` array (7 days from today, each with `date` / `day` / `planned` / `session_type` / `duration_min`), and three new GridStack cards (`home-brief-form-card`, `home-brief-week-plan-card`, `home-brief-advisories-card`) registered in `frontend/js/home-grid.js` render from a **single** `GET /api/brief/today` fetch in `home.js init()`. Form card shows CTL/ATL/TSB (JetBrains Mono) + an ACWR pill coloured by `form.flags.acwr_state` (`--green-soft`/`--amber-soft`/`--red-soft`) and the `form.interpretation` line; Week Plan card lists each day as `Day  type  duration` (rest days as `Rest`); Advisories card renders `advisories[].text` bullets (warn-severity prefixed with a glyph, `(none)` when empty). Each card shows a skeleton while in-flight and degrades to a quiet "unavailable" message on fetch failure, leaving the rest of the Home page (including the Weight card) unaffected

## Sprint 111 — Hermes brief exporter & authenticated worker feel-entry write route

- #1483: Hermes brief exporter — new `scripts/export_brief.py` aggregates today/tomorrow planned sessions (from the worker `GET /api/plan/today`), form metrics (CTL/ATL/TSB/ramp/guardrail flags/interpretation from `training_load_snapshots`), recent-window adherence + load trend + weekly `highlights_md`, and gap-analysis/verdict advisories into a versioned (`schema_version: 1`) `perfcoach_brief.latest.json` snapshot. Written atomically (tempfile + `os.replace`) behind a `perfcoach_brief.lock` file lock so readers never see a partial file and concurrent runs exit with a clear error. Flags: `--date YYYY-MM-DD` (default today Asia/Bangkok), `--dry-run` (print to stdout, no file/lock I/O), `--env uat|prd`, `--user`, `--output`, `--worker-url`; exits non-zero with a stderr message when a data source (worker/DB) is unavailable. `actions` is a reserved empty list
- #1484: Authenticated `POST /feel-entry` write route on the compute worker (`backend/worker_app.py`, port 9100) — lets Hermes log session-feel/RPE into `workout_feel` without touching the webapp's own `POST /api/feel` route or auth flow. Guarded by a static bearer token (`Authorization: Bearer <WORKER_API_TOKEN>`; 401 on missing/wrong token, 503 when the env var is unset). Same validation as the webapp route: `feel_date` required (400 if missing/invalid), `rpe_1_to_10` an integer 1–10 when present, `notes` capped at 10,000 chars, at least one of RPE/notes required. On success inserts the row, runs the same `auto_link_feel_entries` logic (links to the same-day workout when exactly one exists; still succeeds with `workout_id: null` otherwise), and returns 201 with the full record. User resolution matches the read API (`?user=` → `WORKER_READ_API_USER` env → single active user). The webapp `POST /api/feel` route is unchanged. Documented in `docs/worker.md`

## Sprint 110 — Follow-up fixes: readiness cleanup, perf-card sparkline & block-delta, endurance guards, and the base_neglected gap rule

- #1272: Migration `145b95d5baf0` downgrade fix — `downgrade()` no longer relies on a module-level `_lap_type_was_added` flag to decide whether to drop `workout_splits.lap_type`. That flag never survived a real `alembic downgrade` (each run is a fresh process, so it was always re-initialised to `False`), so downgrade now deterministically reverts `lap_type` to nullable rather than conditionally dropping the column
- #1388: Nulling all wellness inputs via PATCH no longer leaves a stale `daily_readiness` row — when the readiness recompute job (`services/readiness/job.py`) finds all scored inputs are null (`result is None`), it now deletes any existing `daily_readiness` row for that user+date so the previous score is not left behind after the metrics are cleared
- #1395: `_upsert_verdict_history` no longer swallows exceptions silently — the best-effort verdict-history write now logs a warning with traceback (`exc_info=True`) on failure instead of a bare `pass`; the write remains non-fatal to the caller
- #1396: Readiness delete runs in the same transaction as the metric delete — `DELETE /api/daily-metrics/{uid}/{date}` no longer commits the metric delete and then opens a second session to clear `daily_readiness`; both deletes now share one session/commit, so a failure between them can no longer leave a stale readiness row
- #1430: Score-card sparkline wired to persisted history — the Endurance/Speed performance score cards render a sparkline from the persisted `history_trend` / `history_trend_dates` when present, falling back to the in-request `trend` / `trend_dates` only when history is absent (`frontend/js/training-performance.js`, `frontend/pages/training-log.html`)
- #1431: Block-delta pill uses the nearest prior score row — `_fetch_perf_block_delta` now selects the most recent `performance_score_history` row with `score_date <= block_start` (ordered by `score_date` desc, then `created_at` desc) instead of requiring an exact `today − 28d` match, so the delta pill is no longer hidden when the block-start day has no score row
- #1433: Endurance "cut materially short of plan" guard implemented — `compute_endurance_score` now excludes a run from the endurance pool when `planned_duration_seconds` is present and the session completed less than `PLAN_SHORT_CUT_RATIO` (75%) of it, catching long-plan sessions abandoned early even when they still exceed the absolute 40-minute minimum; sessions with `duration_seconds=None` remain excluded (no lap-level fallback)
- #1445: strength→non-strength workout edit no longer leaves stale `muscle_load_daily` rows — `PATCH /api/workouts/{id}` now recomputes strength muscle load when `"strength"` is in either the old or the new `workout_type` (previously only when the new type was strength), so switching a workout away from strength clears its stale contribution
- #1464: `base_neglected` Endurance gap rule — new load-mix rule (`backend/services/gap_analysis/rules/load_mix.py`) that fires (severity 2) when the Endurance score has decayed by more than `ENDURANCE_DECAY_THRESHOLD` (10 pts) over 8 weeks **and** easy-volume runs (runs with a null `speed_signal`) average fewer than `EASY_RUNS_MIN_PER_WEEK` (2/week) over 3 weeks; mirrors `speed_neglected` but anchored to Endurance with easy-run volume as evidence. The engine gathers new `endurance_score_history_8w` and `easy_runs_3w` inputs, an "Easy aerobic run" add-to-plan template is registered, and the finding is downgraded to severity 1 under a `back_off` verdict. Reference: `docs/calculations/gap-analysis.md`

## Sprint 109.1 — Worker read API (Hermes)

- #1449: Worker read API 1/5 — new read-only `GET /api/training/load?date=&user=` on the compute worker (port 9100) returns CTL/ATL/TSB/ACWR plus the persisted verdict for a date, reading from `training_load_snapshots` and `verdict_history` with no recomputation. If no snapshot exists for the requested date it returns the latest row ≤ that date (with its actual `snapshot_date`); 404 only when the user has no snapshots at all, `verdict` null when no verdict row for the date. `date` defaults to today (Asia/Bangkok); 422 on a non-`YYYY-MM-DD` date
- #1451: Worker read API 3/5 — new read-only `GET /api/plan/today?date=&user=` returns today's planned session(s) from `planned_sessions`, always HTTP 200 with `"planned": false` and an empty `sessions` list when nothing is planned so Hermes always gets a narratable answer; multiple sessions on one date come back as a list, each with `session_type` / `name` / `target` (distance/duration/intensity extracted from the session structure) / `note` / `status`
- #1453: Worker read API 5/5 — documented the read-only Hermes API in `docs/worker.md` (new "Read API (Hermes)" section): shared conventions (user resolution `?user=` → `WORKER_READ_API_USER` → single active user → 400; date defaults to Asia/Bangkok; no `X-Worker-Secret` — the tailnet/localhost binding is the access boundary, deliberate contrast with the secret-gated `/internal/*` routes) plus per-endpoint request/response examples. These routes are never deployed to Render

## Sprint 108 — Gap-finding coaching layer: improvement panel, LLM phrasing, add-to-plan, feedback, and muscle-aware planning

- #1374: Improvement panel — `GET /api/training/gap-analysis` now enriches each finding with human-readable `evidence_text`, a `has_template` flag (an add-to-plan template exists) and a `load_adding` flag, and returns findings ordered for a top-3 "what to improve" panel (severity desc, then code asc via `sort_findings_for_panel`). New `backend/services/gap_analysis/evidence_text.py`; rendered as the Improvement panel on the training performance tab (`frontend/js/training-performance.js`)
- #1375: LLM coach phrasing for gap findings — each finding gains a `phrasing` string (coach-voice one-liner) plus a `phrasing_source` (`llm` / `template`), produced by `backend/services/gap_analysis/phrasing.py` following the existing Groq pattern with a deterministic per-code template fallback (`templates.py`); fail-safe — a missing/errored LLM call always falls back to the template, never breaks the response
- #1376: One-tap add-to-plan — new `POST /api/training/gap-analysis/{code}/add-to-plan` creates a concrete `planned_sessions` row for a target date from the finding's code template (`get_template`). 201 with the planned-session dict; 404 when no template exists for the code; 409 when an identical gap-generated session already exists that week or when the current verdict is `back_off` and the template adds training load; 422 on a bad date. Surfaced as an "Add to plan" action on each panel finding
- #1377: Finding feedback (accept / dismiss with suppression window) — new `POST /api/training/gap-analysis/{code}/status` sets a finding `accepted` / `dismissed` / `active` (restore). Adds four suppression columns to `gap_findings` (`dismissed_at`, `dismissed_severity`, `accepted_at`, `accepted_evidence_hash`; migration `8d14fe27be6b`). The gap-analysis GET now partitions findings into `findings` (visible) and `muted` via `backend/services/gap_analysis/suppression.py`: a dismissal is honored until its window lapses or the evidence changes materially (`evidence_hash`), and an accepted finding whose evidence hash still matches stays muted. Response also carries the current `verdict`
- #1382: Muscle balance view — per-muscle-group load-state card on the training performance tab (`frontend/js/training-performance.js`), reading `GET /api/training/muscle-load` and rendering each group's acute/chronic/ACWR and classification (`overused` / `elevated` / `balanced` / `detraining` / `untrained` / `injured`) with a weekly series and per-source breakdown
- #1383: Muscle-aware planning guard — new `POST /api/training/plan-check` scores a planned-session draft (`session_type` + optional `structure`) against the user's current muscle-group classifications and returns `warnings` (a dominant group at/over the share threshold that is `overused` or `injured`) plus `suggestions` (untrained priority groups a strength session could target). Always 200 — informational, never blocking. Engine in `backend/services/plan_guard.py` (footprint estimator + `exercise_catalog` lookup); the training-plan editor (`frontend/js/training-plan.js`) attaches inline `plan_warnings` to each still-planned session. Formula reference: `docs/calculations/muscle-load.md`

## Sprint 107 — Gap analyzer: findings engine + run-economy, load-mix, and structural rules

- #1370: Gap analyzer core — new `gap_findings` table (one persistent row per `(user_id, week_start, code)`, migration `2bbdfbb8ea10`) and a rules engine under `backend/services/gap_analysis/`. Each finding carries a stable `code`, `severity` (1=note / 2=recommend / 3=priority), a short `recommendation`, machine-readable `evidence` (`[{metric, value, threshold, window}]`), an optional `target` (muscle group or session type), and a `status` (`active` / `accepted` / `dismissed`). Rules are pure functions registered with a `requires=[...]` input list; the engine gathers inputs from existing services, skips (never crashes on) rules whose inputs are absent or that raise — listing them in `skipped_rules` — and upserts findings preserving `status` on recompute. New `GET /api/training/gap-analysis` runs the engine for the session user (this ISO week) and returns `{week_start, computed_at, findings, skipped_rules}`. Contract/formula reference: `docs/calculations/gap-analysis.md`
- #1371: Gap analyzer rules A (run economy) — three rules over `run_form_metrics` and structural dose: `no_recent_plyo` / `plyo_deficit` (no plyometric work vs. `last_plyo_days_ago`), `gct_lengthening` (ground-contact time trending up across recent vs. prior/baseline windows), and `cadence_drift` (cadence drifting down). Each emits `evidence` with the observed metric, threshold, and lookback window
- #1372: Gap analyzer rules B (load mix) — three rules: `intensity_too_hard` (duration-weighted run-split distribution over 28 days skewed too far into high intensity, from `workout_splits.intensity_band`), `aerobic_durability_gap` (average long-run aerobic decoupling over 28 days above tolerance, from `workouts.decoupling_percent`), and `speed_neglected` (speed score falling over 56 days from `performance_score_history`, or too few speed/quality sessions in 21 days). Load-mix rules downgrade to severity 1 when the current `training_verdict` is `back_off`
- #1373: Gap analyzer rules C (structural) — three rules driven by injury history and muscle volume: `recurrent_niggle_area` (repeated injuries in the same body area over the last 90 days from `injury_log`), `undertrained_area_under_ramp` (priority muscle group with low chronic volume from `muscle_load_daily` while running TSS is ramping in `training_load`), and `strength_lapsed` (no recent strength work vs. `last_strength_days_ago`). Rules see `other_findings_codes` (codes of findings that fired earlier this run) so later rules can suppress themselves to avoid redundant recommendations

## Sprint 106 — Muscle-load ledger, run form metrics, structural dose stats

- #1367: Muscle-load ledger 1/3 — new `muscle_load_daily` table (`load_date` / `muscle_group` / `load` / `source ∈ {strength,run,plyo}`, one row per user+date+group+source, migration `a4cf1cbd5020`) records TSS-weighted daily load per muscle group. `backend/services/muscle_load.py` `recompute_strength_load_for_date` distributes each strength workout's TSS across muscle groups via `exercise_catalog` ratios and is recompute-idempotent (deletes + re-inserts the `(user, date, source)` rows, so re-running never double-counts). Fired automatically after every strength workout/session create/update/delete (`POST/PATCH/DELETE /api/workouts` and `/api/strength-sessions*`); failures are logged and never break the request. Backfill CLI `scripts/backfill_muscle_load.py`
- #1368: Run form metrics — new `run_form_metrics` table (`gct_ms` / `lss_kn_m` / `vertical_oscillation_cm` / `cadence_spm` / `power_w`, one row per `stryd_activity_pk`, migration `3bd978fbbf19`) extracts per-run Stryd running-dynamics out of `stryd_activities.form_metrics` JSONB into a queryable table. `backend/services/run_form_metrics_service.py` upserts rows incrementally on every Stryd sync (`sync_runner.py`; extraction failures never fail a sync) and supports a full historical backfill via the compute worker (`POST /internal/form-metrics/backfill`, worker job type `form_metrics_backfill`). New `GET /api/training/form-metrics?from=&to=` returns the per-run series plus 28-day trailing rolling means per metric (default last 90 days; 422 on bad/inverted range or range > 365 days)
- #1369: Structural dose stats — new `GET /api/training/structural-dose?weeks=` (1–52, default 8) returns per-week plyo and strength dose stats: plyo session count, foot contacts, dominant plyo phase, and de-duplicated `strength_days` (a date counts once whether it appears in `strength_sessions`, strength `workouts`, or both), plus `last_plyo_days_ago` / `last_strength_days_ago` recency and a 4-week `foot_contact_trend` (`rising`/`flat`/`falling`). Pure engine in `backend/services/structural_dose.py`
- #1380: Muscle-load ledger 3/3 — new `GET /api/training/muscle-load?weeks=` (1–52, default 8) computes per-muscle-group acute (7d) / chronic (28d) load and ACWR from `muscle_load_daily` (uncoupled variant, `CHRONIC_FLOOR = 5.0`), classifying each group `overused` (>1.5) / `elevated` (1.3–1.5) / `balanced` (0.8–1.3) / `detraining` (<0.8) / `untrained` (near-zero chronic on a priority group: calf, hamstring, glute, hip) / `inactive`, and marking groups touched by an active injury as `injured`. Response also carries a weekly-series for charting, per-group `source_breakdown`, and an `unclassified` list of exercise names with no catalog entry. Engine in `backend/services/muscle_load_acwr.py`; formula reference `docs/calculations/muscle-load.md`

## Sprint 104.2 — Body-measurement logging & plateau/diet-break detection

- #1358: Body measurements (waist & body-fat) — new `body_measurements` table (`waist_cm` / `body_fat_pct` nullable, one row per user + date, migration `da7cbe58ec60`) with CRUD endpoints `POST /api/body-measurements` (upsert by date), `GET /api/body-measurements?from=&to=`, `PATCH /api/body-measurements/{id}`, `DELETE /api/body-measurements/{id}`, plus CSV export `GET /api/exports/body-measurements`. Validation returns 422 unless at least one of waist (40–200 cm) or body-fat (3–60 %) is present. The Weight page gains a compact entry control (waist, optional bf%), a waist trend rendered against the weight series, and a "last measured N days ago" hint when nothing was logged in 7+ days. Unblocks the lean-mass-driven protein target (#1359)
- #1356: Plateau & diet-break detection — the weekly cut review (`GET /api/fuel/weekly-review`) adds a new `plateau` recommendation. Detection (in `backend/services/cut_review.py`): EWMA weekly rate better than −0.1 kg/wk (`PLATEAU_RATE_THRESHOLD_KG`) for ≥ 21 consecutive days (`PLATEAU_MIN_DAYS`) while an active cut plan exists AND logged intake was at/under budget on ≥ 70% of logged days in the window. The payload carries `plateau_days`, and the `action` text deep-links the fuel calibrate flow or suggests a 14-day diet break (set deficit to 0). Precedence is `insufficient_data` > `slow_down` > `plateau` > the rest, so plateau never overrides the higher-priority guards. Rendered on the Weight page (`frontend/js/fuel.js`)

## Sprint 104.1 — Weight-page north star: power-to-weight, weekly cut review, lean-mass-driven protein & cut guard

- #1355: Weekly cut review — new `GET /api/fuel/weekly-review` compares the trailing EWMA loss rate against the active plan's `target_rate_kg_per_week` and returns a deterministic `recommendation` (first-match-wins: `insufficient_data` / `slow_down` / `on_track` / `check_logging` / `recalibrate_maintenance` / `increase_deficit` / `ease_off`) plus `action` text, the `actual_rate_kg_per_week` / `plan_rate_kg_per_week` / `logging_adherence_pct` / `avg_intake_vs_budget_kcal` it was derived from, and an optional `suggested_deficit_delta_kcal` (±100 kcal step, clamped to `DEFICIT_KCAL_MAX`). Logic lives in `backend/services/cut_review.py` (pure `compute_cut_recommendation` + DB-backed `get_weekly_review`); the body-modifier %BW/wk guardrail takes absolute priority (`slow_down`), a fuel-logging adherence below 70% over 7 days yields `check_logging`, and fewer than 4 weigh-ins in 14 days yields `insufficient_data`. Surfaced on the Weight page
- #1359: Lean-mass-driven protein target and cut guard — lean mass is now derived at request time (`current_lean_mass_kg` in `backend/services/fuel.py`, precedence: latest `body_measurements.body_fat_pct` within 60 days → `ewma_weight × (1 − bf%)` → source `measured`; else `fuel_settings.lean_mass_kg` → `setting`; else `ewma_weight × 0.76` → `estimated`). When the source is `measured`, the protein target is computed from lean body mass (`lean_mass_kg × protein_g_per_kg`) instead of total weight; `lean_mass_kg` and `lean_mass_source` are exposed in the fuel payload. The weekly cut review adds a deterministic `losing_lean_mass` guard (`compute_losing_lean_mass_flag`) that fires when measured lean mass falls > 0.3 kg across the window. Ships the new `body_measurements` table (`waist_cm` / `body_fat_pct`, one row per user + date)
- #1360: Power-to-weight trend — new `GET /api/weight/power-to-weight?range=7D|30D|90D|6M|1Y|ALL` returns a dense daily W/kg series (`date`, `power_w`, `weight_kg` EWMA, `w_per_kg`) built from the user's threshold power (`ftp_w` in `user_preferences`) applied flat across the range (`power_basis: "flat_current"`); returns `available: false` when no FTP is configured, and `422` on an unknown range token. Pure series builder in `backend/services/power_to_weight.py`; surfaced as the north-star Power-to-weight card on the Weight page

## Sprint 104 — Fuel deficit linked to the weight plan, deficit periodization by training week phase

- #1354: Link weight plan to fuel deficit — the active `WeightPlan.target_rate_kg_per_week` now implies a daily calorie deficit (`abs(rate) × 7700 / 7`, rounded to nearest 10, clamped 0–750; `fuel.implied_deficit_kcal`). `GET /api/fuel/settings` now returns the active-plan linkage fields `plan_rate_kg_per_week`, `implied_deficit_kcal`, `deficit_gap_kcal`, and `consistency` (`aligned` when `|gap| ≤ 100`, else `mismatch`, or `no_plan`); the Weight page shows a mismatch banner with both numbers and a one-tap **Sync** button that calls the new `POST /api/fuel/settings/sync-deficit` (sets `deficit_kcal` to the implied value; 409 when no active plan)
- #1357: Deficit periodization — the fuel budget now respects the current training week phase. New `backend/services/fuel_periodize.py` resolves a phase (precedence race > taper > ramp > base) from planned A/B races, the training plan's taper window, and the load plan's current-week target TSS vs. the trailing-28d weekly average (ramp = target ≥ 1.1×): race/taper → maintenance (0 deficit), ramp → half deficit, base → full configured deficit. Gated by a new `auto_periodize` toggle on `fuel_settings` (default on); `GET /api/fuel/today` and `GET /api/fuel/week` now return `week_phase`, `week_phase_reason`, and `effective_deficit_kcal`, surfaced as a phase chip on the Weight page. The EA-floor hard stop is applied on top, unchanged
## Sprint 105 — Prediction snapshots, persisted score history + block deltas, closing the CTL/ATL calibration loop

- #1362: Prediction snapshots — persist the morning projection forecast once per day to a new `prediction_snapshots` table (first write of the day wins; same-day recomputes are no-ops) for forecast-vs-actual accuracy evaluation; payload holds per-race predicted finish times (with race ids), projected CTL at race date, and peak CTL + peak week; read back via `GET /api/projection/snapshots?from=&to=`
- #1361/#1365: Persisted performance score history + honest block deltas — new `performance_score_history` table stores daily endurance/speed scores with a `formula_version` stamp (write-through on each performance compute); score-card block-delta pills are now computed on the absolute scale from this persisted history (today − score at block start, same formula version only) instead of the misleading in-request relative `trend[]`, and hide when history doesn't reach back to block start; new `GET /api/performance/score-history?from=&to=` returns the persisted series (last 90 days by default, current formula version only)
- #1366: Close the CTL/ATL calibration loop — `training_load_snapshots` now records the `ctl_days`/`atl_days` that produced each row, so a snapshot computed with different constants is treated as a cache miss; accepting a calibration (`POST /api/races/{id}/calibrate/accept`) now backfills the full snapshot history with the new time constants immediately (`recompute_user_snapshots()`) and returns `snapshots_recomputed`. Removes the old "custom calibration always bypasses the cache" workaround
- #1363: Score re-anchor A — TDD test suite for absolute VDOT anchoring + Speed score (tests only; implementation to follow)
- #1364: Score re-anchor B — endurance aborted-session guard: sessions with `duration_seconds` at or below `MIN_ENDURANCE_QUALIFYING_SESSION_SECONDS` (2400 s / 40 min) are now excluded from the endurance/durability signal in `compute_endurance_score`, so a cut-short interval session can no longer raise Endurance (mirrors the 40-min minimum in `endurance_signal.py`). Adds `backend/services/formula_versions.py` (shared version constants) and bumps the persisted performance-score `formula_version` from `vdot-v11` to `vdot-v12` so history rows are written under the new version

## Sprint 103 — Readiness unification & auto-recompute, verdict v2 (readiness + injuries), verdict history, today recommendation

- #1348: Unify readiness behind the single canonical CV-based calculator (`services/readiness/calculator.py`) across all four readiness surfaces (`GET /api/home/readiness`, the home-summary readiness block, `GET /trends/summary`, and the compute job) — weights HRV 40% / RHR 20% / sleep_quality 20% / energy 20%, HRV baseline 7d, RHR baseline 30d; replaces the legacy sleep_hours/HRV/RHR/mood/energy formula. `ReadinessResult` now also returns per-signal `raw_scores`
- #1349: Auto-recompute readiness when daily metrics change — `POST/PATCH/PUT /api/daily-metrics` recompute and upsert that day's `daily_readiness`; `DELETE` clears it
- #1351: Verdict v2 — today's readiness score, the 7-day readiness trend, and active `injury_log` entries deterministically downgrade the load-only back_off/hold/build verdict (downgrade-only, never promote); each fired rule is recorded in a new `modifiers` list on the verdict and surfaced in the weekly-summary narrative. Ships the backing `injury_log` table migration (partial #1350; no ORM model/API/UI yet)
- #1352: Today recommendation — `GET /api/training/today-recommendation` combines today's planned session, today's readiness score, and the current training-load verdict into a deterministic `keep` / `downgrade` / `rest` / `no_plan` call with a one-line reason and optional `apply_patch` (pure engine in `backend/services/today_recommendation.py`); surfaced as a Today's recommendation card on the home page with a one-tap "convert to easy" apply for downgrades
- #1353: Persist the daily verdict + inputs to a new `verdict_history` table (upsert per user+date, today's computation only); read back via `GET /api/training/verdict-history?from=&to=`

## Sprint 102 — LLM coaching layer: Groq client, habit insights, readiness narrative, weekly summary, plan suggestions

- #1311: Groq LLM client service: httpx provider, JSON-schema output, llm_generations cache table, fail-safe off by default
- #1312: Coaching text via Groq: habit insights + nudges LLM-phrased with coaching_voice template fallback
- #1313: Readiness explanation: LLM 'why this score' narrative with rule-based fallback
- #1314: Weekly summary narrative: coach-style weekly report from load/guardrail/PR facts
- #1315: Training plan suggestions: LLM-proposed next-week sessions, validated + one-tap add, never auto-applied

## Sprint 101 — Query tightening, worker delegation, stream slimming, session hygiene

- #1294: Per-workout session hygiene in duration-curve rebuild and signal/TSS backfill loops
- #1295: Serve workout detail from downsampled activity_streams instead of decoding raw streams_payload per request
- #1296: Stryd calendar sync: stop materializing full lifetime per-point streams in one json.loads
- #1297: Route heavy paths (full syncs, performance backfill, threshold-save rebuilds) to compute worker
- #1298: Query tightening: date-bound + column-only loads for scores/PR/weekly/reconcile; drop avatar bytes from resolve_user

## Sprint 100 — Memory config hardening and deferred JSONB payload columns

- #1292: Memory config hardening for Render free tier (pool_size 10→3, max_overflow 20→2, sync pool workers 3→1, BANISTER_REFIT_ENABLED=0 on web dynos)
- #1293: Defer JSONB payload columns on StravaActivity, StrydActivity, ActivityStream to eliminate bulk-loading of large blobs on list queries

## Sprint 98.2 — Follow-up hardening: taper achievability fix, backfill count alignment, BKK-time guardrail, speed-score warning UI

- #685: Use the target_form parameter in the taper_recommendation achievability check (previously required but unused)
- #1028: Derive runs_processed from the recompute_user_running_tss return value so the count matches workouts actually processed in backfill
- #1212: Use today_bangkok() instead of date.today() for the body_modifier guardrail window
- #1218: Surface the speed-score low-data warning and confidence band in the UI
## Sprint 98.3 — Follow-up hardening: session-signal 40-min boundary fix

- #1093: Align `_compute_session_signals` 40-min threshold to use `<=` (matching `compute_endurance_signal`), so a run of exactly 2400 s reports "run under 40 min" instead of "insufficient data"

## Sprint 98.1 — Follow-up hardening: atomic session submit, Riegel consolidation, migration/backfill fixes

- #542: Pin Chart.js CDN to a specific version (4.4.4) in training-log.html
- #557: Add exc_info=True to autofill recompute warning in duplicate_workout
- #558: Remove pytest.skip stubs from test_default_recent_workout_type__525.py
- #797: Add backing migration for the races.updated_at server default (now())
- #1027: Return canonical 404 shape (top-level state key) from performance endpoint on missing athlete
- #1081: Guard compute_and_store_speed_signal against non-run workout types
- #1086: Emit WARNING in _filter_trailing_window for runs with unparseable workout_date
- #1123: Fix monthly digest form chip to use fitness_ctl_change/form_recovered
- #1176: Consolidate duplicate Riegel logic and the RIEGEL_EXPONENT constant into riegel.py
- #1196: Atomic batch submit for strength and plyo sessions (no partial save on per-exercise failure)
- #1209: Clarify body-modifier delta vs multiplier unit mismatch

## Sprint 98 — Follow-up hardening: treadmill NGP wiring, plan-router API prefix, schema defaults, and bug fixes

- #541: Dedicated endpoint for volume chart weekly aggregations
- #551: Add SRI hash to Chart.js CDN script in training-log.html
- #614: Validate strava_activity_url scheme before injecting into href in run-view
- #616: Remove hardcoded fallback thresholds from get_user_thresholds in tss.py
- #684: Move race priority/status defaults to DB schema or require caller to supply them
- #751: Primary A-race selection may pick past race in training-plan.js
- #752: Delete failure silently ignored in deleteEditing (training-plan.js)
- #762: Fix downgrade() lap_type column handling in migration 145b95d5baf0
- #780: Guard _update_duration_curves with try/except in reconcile_workouts
- #796: fetch_and_detect_records uses overall-average pace curve, not per-duration bests
- #800: Test file for unverified #705 in sprint branch may break test collection
- #804: Standardise zone vocabulary: buried/neutral/fresh vs accumulated_fatigue/optimal/freshness
- #815: Use per-user timezone in performance tab date helpers
- #1026: Sanitize error reason in performance endpoint error response
- #1041: Align backfill run-count filter with performance endpoint's exact workout_type match
- #1042: Avoid leaking raw exception messages in performance endpoint error response
- #1083: backfill_signals_for_athlete returns success dict on commit failure
- #1120: Weekly summary re-queries workouts instead of reusing volume service
- #1121: Monthly summary 424 trigger mismatches AC description
- #1136: plan router: _check_plan_access equates plan_id with user_id
- #1137: plan router: _resolve_user duplicates auth logic from main.py
- #1138: plan router routes missing /api/ prefix
- #1177: Reconcile plan_id convention between race and projection routes
- #1187: Reconcile polarized-split default high band bound (10 vs 15)
- #1188: Derive intensity rolling-window bar label from selected range
- #1189: De-duplicate intensity rolling-window aggregation and fix N+1 query
- #1197: Economy ceiling bonus params on projected_ctl_to_score_ceiling are never supplied by callers
- #1208: Wire body modifier into production score/projection pipeline
- #1210: Same-date weight upsert can still create duplicates
- #1213: weight_ewma docstring drift: default span and alpha<=0 handling
- #1219: Wire normalize_treadmill_signal into the activity-signal pipeline

## Sprint 96 — Banister impulse-response model, environmental normalization, and calibration surfacing

- #1162: Recalibrate score ceiling on B race entry
- #1163: Implement post-race confidence band tightening
- #1164: Track qualifying-signal density for speed score
- #1165: Surface calibration status: recency, sufficiency, and confidence
- #1166: Build fit-data collector with minimum-data gate
- #1168: Normalize training load for heat and humidity
- #1169: Normalize treadmill incline and NGP into activity signals
- #1170: Add periodic refit with versioning and rollback
- #1203: Implement Banister parameter fitting function with data gate and fallback
- #1204: Add per-user Banister parameter storage with versioned history
- #1205: Implement held-out MSE validation comparing fitted vs population Banister params

## Sprint 95 — Bodyweight EWMA trend, energy-availability proxy, and body-composition modifier

- #1153: Add daily bodyweight logging by date
- #1154: Compute bodyweight trend via EWMA smoothing
- #1155: Compute weekly percent bodyweight rate of change from EWMA
- #1157: Compute energy availability proxy and flag low state
- #1158: Model body-modifier sign-flip around deficit threshold
- #1159: Wire body modifier into power-to-weight score term
- #1160: Build weight-trend view with EWMA and weekly rate
- #1161: Surface guardrail warning when loss is excessive or EA is low

## Sprint 94 — Strength & plyo session logging and the economy ceiling model

- #1142: Add strength session logging table and model
- #1143: Add plyometric session logging with foot-contacts
- #1144: Add strength and plyo session CRUD API
- #1145: Build strength and plyo session entry UI
- #1146: Compute economy stimulus from strength and plyo load
- #1147: Model delayed ceiling lift via lagged stimulus ramp
- #1148: Wire economy ceiling bonus into projection score-ceiling hook
- #1149: Backfill economy model across historical sessions
- #1150: Show economy contribution in projection/score view
- #1151: Make economy priors tunable via config

## Sprint 93 — Intensity-band classification, distribution chart, and polarized-split check

- #1128: Classify each lap by intensity band
- #1129: Aggregate session time-in-band into low/moderate/high percentages
- #1130: Add rolling intensity distribution over trailing windows
- #1131: Add polarized-split target-band deviation check
- #1133: Build intensity-distribution stacked bar chart
- #1134: Add polarized-check indicator for on-target vs grey-zone

## Sprint 92 — Training plan model, projection engine, and race time-curve chart

- #1099: Add migration for races_checkpoints and planned_load tables
- #1100: Add races/checkpoints CRUD API to plan router
- #1101: Add ramp and taper parameters to plan model
- #1102: Generate planned-load schedule from ramp/taper params
- #1103: Build plan editor UI for races and checkpoints
- #1104: Add ramp/taper controls with schedule preview to plan editor
- #1105: Scaffold projection.py and roll CTL/ATL/TSB forward
- #1106: Map projected CTL to Endurance/Speed score ceiling
- #1107: Derive expressible score from TSB form factor
- #1108: Convert expressible score to estimated race finish time
- #1109: Add Riegel cross-distance equivalence for race entries
- #1110: Add widening confidence band to projection horizon
- #1111: Add B-race tightening hook to confidence band
- #1112: Expose training projection via plan API endpoint
- #1113: Render projected time-curve chart with confidence band
- #1114: Assemble projection screen with markers and scores
## Sprint 91 — Weekly/monthly summaries, rate guardrail, and summary digest card

- #1055: Add weekly summary aggregation endpoint
- #1056: Add monthly summary endpoint with supercompensation detection
- #1057: Add rate guardrail and stressor ramp check
- #1058: Add summary digest card to Log tab with weekly/monthly toggle
- #1060: Surface guardrail warning in summary cards

## Sprint 89 — Google Drive / Health Sync sleep file import

- #1032: Add sleep_records table and idempotent Alembic migration
- #1034: Parse Health Sync sleep CSV into sleep_records
- #1035: Add scheduled and on-demand sleep file sync from Google Drive
- #1038: Backfill historical sleep data on first Google Drive connect

## Sprint 88.1 — Lap classification order, frontend four-state rendering, and thresholds editor polish

- #1019: Classify laps before scoring in performance endpoint (fixes classification order so band is assigned before score computation)
- #1021: Render four explicit performance states in frontend (scored / needs_thresholds / building_baseline / error driven by top-level state field)
- #1022: Settings thresholds editor writes FTP, threshold heart rate, threshold pace (pace input now accepts numeric sec/km; blank inputs when no value stored)

## Sprint 88 — Performance state field, diagnostic logging, backfill pipeline, and fitness chart fix

- #1018: Add diagnostic INFO logging to performance endpoint (runs_considered, laps_with_band, threshold flags per request)
- #1020: Return explicit top-level state field from performance endpoint (scored / needs_thresholds / building_baseline / error)
- #1023: Add POST /api/performance/backfill and full backfill pipeline to recompute historical run TSS and duration curve
- #1024: Fix Fitness Fatigue Form chart building_baseline propagation from endurance/speed score readiness

## Sprint 87.5 — Same-as-last button state-ownership refactor

- #509: [follow-up] Remove side effect from _updateSameAsLastBtn (state mutation)

## Sprint 87.4 — Weight-page unit toggle follow-ups and main.py import cleanup

- #506: [follow-up] Move ZoneInfo and func imports to top-level in main.py
- #510: [follow-up] Remove dead variable _cardBEntryNotes in weight.js
- #512: [follow-up] _applyUnit() does not convert stepper displayed value on unit switch

## Sprint 87.2 — Weight timezone fix, chart tap-toggle, and inline-edit listener cleanup

- #505: [follow-up] Unify list_weight_entries default range to Bangkok timezone
- #536: [follow-up] Weight chart tap-to-show: touchend hides tooltip immediately
- #537: [follow-up] Weight inline-edit: remove onEscape listener explicitly on save success

## Sprint 86 — Habits timezone fix, weight validation, range-token clarity, and test coverage

- #450: Memoize autofill computation per source in GET /api/habits/week
- #451: Fix Bangkok timezone in best_streak() for consistency
- #452: Extract backfill window validation as reusable FastAPI dependency
- #453: Extract habits.html inline CSS to frontend/css/habits.css
- #470: Document habit tracking_type immutability constraint in slide-over PATCH path
- #471: Add comprehensive date parsing validation tests for habit log endpoint
- #472: Add type-safe weight computation tests for project_hit_date
- #473: Replace magic-number timedeltas with RANGE_OFFSETS constant in weight-chart endpoint
- #474: Verify WeightEntry.entry_date index exists for range=ALL queries
- #475: Document --accent WCAG contrast and add verification tests for log button
- #477: Validate goal vs start weight before saving target in _saveEditPanel
- #503: Remove dead user_id query param from calendar.js weight-entries GETs
- #504: Remove user_id from calendar.js weight-entries POST body
- #476: Add visual regression tests for progress card bar positioning

## Sprint 85 — Performance score states, PR reason strings, logging observability, and duration-curve gap fix

- #927: Add observability to diagnose null performance scores
- #928: Classify laps before scoring in performance endpoint
- #929: Surface needs_thresholds state when athlete has no thresholds set
- #930: Render four distinct score-card states on Performance tab
- #984: Add structured INFO logging to PR endpoint caller
- #985: Fix duration curve data gap: lap classification and threshold population
- #986: Return explicit reason string for uncomputable personal records
- #987: Add unit tests for PR endpoint caller: logging and empty-curve branch

## Sprint 83 — Performance observability, needs-thresholds state, auto-detected PRs, and lap-classification backfill

- #910: Add observability to diagnose null performance scores
- #911: Classify laps before scoring in performance endpoint
- #912: Surface needs_thresholds state in performance endpoint
- #913: Fix empty Personal Records for athletes with run history
- #914: Backfill lap classification and trigger recompute on threshold save

## Sprint 80 — Weight goal projection and what-if simulation

- #874: Add pure function compute_planned_series(plan, as_of_date)
- #876: Add pure function to project goal arrival date
- #877: Add simulate_what_if pure function for weight projection
- #878: Add projection endpoint for arrival date and rate
- #879: Add what-if simulation endpoint for goal rate preview
## Sprint 81 — Habit-outcome alignment function

- #881: Add align_habit_and_outcome pure function with lag support

## Sprint 79 — Weight plans table, plan-line recompute, and CRUD endpoints

- #861: Add weight_plans table: migration and SQLAlchemy models
- #863: Add recompute_plan_from_progress pure function
- #864: Add CRUD endpoints for user weight plan

## Sprint 78.1 — Create and Edit Habit form

- #832: Build Create and Edit Habit Form (Slide-Over/Modal)

## Sprint 78 — Habits page shell, Today quick-log, and history calendar

- #827: Build Habits page shell and Today quick-log surface
- #828: Wire Today quick-log writes with upsert and streak refresh
- #829: Add Habits history calendar with day-status cells
- #830: Add habit filter to history calendar view


## Sprint 77 — Habits v2 schema, streak/consistency services, and summary endpoint

- #821: Add habits and habit_logs migrations and SQLAlchemy models
- #822: Add is_period_met pure function for habit completion logic
- #823: Add compute_streak pure function for habit streaks
- #824: Add compute_consistency pure function for habit schedule adherence
- #826: Add habits summary endpoint with streaks and consistency

## Sprint 76 — Training > Performance sub-tab and settings thresholds/zones enhancements

- #810: Add Settings section for training thresholds and zones
- #811: Implement Training > Performance sub-tab with real data

## Sprint 75 — Performance curve, form projection, taper guidance, race readiness summary, and post-race calibration

- #709: Add performance_curve pure function to fitness model
- #710: Add forward form projection to target date
- #711: Add taper_recommendation function for race date guidance
- #712: Add peak-tracking and race-specificity progress functions
- #713: Add race-readiness summary endpoint with timeline_markers
- #714: Add post-race calibration of personal fitness constants

## Sprint 74 — Strength PR detection, race checkpoints, and run auto-detection

- #704: Add personal-record detection from run history
- #705: Add PR storage, on-ingest comparison, and records feed
- #706: Add races table, Alembic migration, and SQLAlchemy model
- #707: Add race_checkpoints table and SQLAlchemy model
- #708: Add CRUD and auto-detection for races and checkpoints

## Sprint 73 — Fitness model, ACWR, running performance scores, and performance chart

- #697: Add readiness endpoint exposing CTL, ATL, TSB tiles
- #698: Add fitness, fatigue, and form (CTL/ATL/TSB) model
- #701: Add Endurance and Speed Running Performance Scores
- #702: Add compute_acwr training-load guidance function
- #703: Add performance chart time-series API endpoint

## Sprint 72 — Per-workout duration curves, athlete daily load, and threshold accept-flow

- #692: Suggest thresholds automatically from duration curve
- #693: Add unified daily training load series endpoint
- #694: Compute power and pace duration curves per workout
- #695: Aggregate and expose per-athlete best-effort duration curve
- #696: Add accept-suggestion flow for thresholds

## Sprint 71 — Lap classifier rewrite, session profile improvements, and strength TSS with configurable RPE max

- #678: Add lap intensity classification for session-profile detection
- #681: Add interval and set detection to session-profile
- #682: Implement detect_session_profile with precedence and data-quality gate
- #683: Expose detected session profile on full workout endpoint
- #688: Add strength TSS via session-RPE method
- #689: Add per-set RPE refinement method for strength TSS

## Sprint 70 — Activity streams, normalized power, running TSS, and golden test fixture

- #665: Add power, cadence, stride, and lap-type columns via Alembic migration
- #667: Ingest activity streams on Strava and Stryd sync
- #668: Select stream channels when workout merges two sources
- #669: Add compute_normalized_power pure function
- #671: Compute and store normalized power during workout ingestion
- #672: Add golden test fixture for workout metric calculations
- #673: Add pure function for TSS calculation via power
- #674: Add pure running TSS pace calculation function
- #675: Add pure HR-based TSS calculation function

## Sprint 69 — Run view redesign, Strength detail, Training Plan tab, and Settings UI

- #643: Convert Log Workout to slide-over panel
- #644: Build STRENGTH body for Log-workout slide-over
- #646: Redesign Run detail view header and load block
- #647: Add Session Profile and Laps to Run Detail View
- #648: Add route strip to Run view and redesign Strength detail
- #650: Build Training > Plan Sub-Tab with Race Plan UI
- #651: Add Settings UI for Training Thresholds and Zone Ranges

## Sprint 68.1 — Mobile week-strip and close button polish

- #639: Add mobile week-strip to Training Log sub-tab
- #642: Change Training Log close button to grey

## Sprint 68 — Training page sub-tabs, Readiness widget, and Weekly Volume chart

- #636: Add Log/Plan/Performance sub-tabs to Training page
- #637: Build Training Log sub-tab with filter and search
- #640: Add Readiness Widget to Training Log Sub-Tab
- #641: Add Weekly Volume & Load Chart to Training Log

## Sprint 67 — Race targets, fitness projections, and race readiness endpoint

- #604: Add races table and SQLAlchemy model
- #605: Add CRUD endpoints for user race targets
- #606: Add performance_curve pure function to fitness model
- #607: Add forward form projection to a target date
- #608: Add taper_recommendation function for race-day form targeting
- #609: Add peak-line on-track assessment to form tracking
- #610: Add race specificity progress tracker function
- #611: Add GET /api/races/{id}/readiness combined endpoint

## Sprint 66.1 — Dual source badges, compact sync controls, and weight chart redesign

- #601: Show both Strava and Stryd badges on merged workouts (has_strava/has_stryd on training-log and workout-list responses)
- #602: Add compact sync controls with real last-sync times to Settings → Integrations
- #633: Redesign weight trend chart with three-zone axes (BMI zones, moving average, custom SVG v8)

## Sprint 66 — Performance Thresholds settings expansion and Zone 2 habit provisioning

- #596: Add Max HR field to Performance Thresholds settings (user_preferences.max_hr, default 190 bpm)
- #597: Add Threshold Pace, Zone 2 HR band, and Weekly Zone 2 Target to Settings (user_preferences)
- #598: Use user-preference HR band for Zone 2 detection in Run view (replaces hardcoded 130–155 bpm)
- #599: Add 'Track Zone 2' opt-in button to provision a Zone 2 habit from Settings (with server-side duplicate guard)

## Sprint 65 — Strength TSS, duration curves, threshold suggestions, and daily load series

- #588: Compute power and pace duration curves per workout
- #590: Add auto-threshold suggestion from duration curve
- #591: Add accept-suggestion flow for threshold values
- #592: Add session-RPE TSS method for strength sessions
- #593: Implement per-set RPE refinement for strength TSS
- #594: Combine Strength TSS Calculation into Single Service
- #595: Add unified daily training load series

## Sprint 64 — Running TSS persistence, lap classification, and session profile detection

- #581: Add compute_running_tss service with priority-based method selection
- #582: Persist and expose computed running TSS on workouts
- #583: Classify lap intensity bands for session-profile detection
- #584: Add phase grouping for session profile detection
- #585: Add interval and set detection to session-profile pipeline
- #586: Implement detect_session_profile with precedence and data-quality gate
- #587: Expose detected session profile on full workout endpoint

## Sprint 63.1 — Activity streams table and channel selection

- #572: Add activity_streams table and SQLAlchemy model
- #574: Select stream channels when merging two workout sources

## Sprint 63 — Activity streams, running TSS, normalized power, Run View/Builder

- #567: Add Run View and Run Builder screens with Stryd/lap support
- #568: Add running TSS computation service
- #573: Ingest activity streams on Strava and Stryd sync
- #575: Add compute_normalized_power pure calculation function
- #576: Store normalized power on workout record at ingest
- #577: Add golden fixture and regression tests for workout metrics
- #578: Add pure power-branch running TSS calculation
- #580: Add HR-based TSS pure function for running

## Sprint 61.1 — Training-log detail panel a11y and dead-UI removal

- #529: Remove dead UI and fix a11y in detail panel

## Sprint 61 — Training log charts, mobile polish, Strava source parity, JS refactor

- #527: Show workout metrics and badges on mobile viewports
- #528: Surface training load and weekly volume chart on log
- #530: Normalize Strava source attribution across list and detail
- #531: Extract shared JS module for training format helpers

## Sprint 60 — Training log UX: quick-add modal, week-strip, duplicate workout, split authoring

- #522: Add inline quick-add modal for workout logging
- #523: Make week-strip day pills interactive and accessible
- #524: Add repeat-last and duplicate workout to log
- #525: Default new workout type to most recent selection
- #526: Add manual split authoring to training log detail panel

## Sprint 59.1 — Weight chart body metrics + CSS cleanup

- #520: Add body metrics and selectable moving average window
- #517: Move inline styles to styles.css, remove dead CSS

## Sprint 59 — Weight page polish: mobile, performance, streak

- #515: Fix weight chart unreadable on mobile touch devices
- #516: Fix dead chart zones and stale width comment
- #518: Fix inline-edit flicker and heavy cancel on weight rows
- #519: Reduce _reload() from 5–6 calls to targeted partial reloads
- #521: Add logging streak and adherence indicator to weight page

## Sprint 56 — Weight page redesign v2 + habits polish

- #454: Allow Users to Edit Habits After Creation
- #455: Fix 500 error when saving today's habit count
- #456: Expand Habit Icon Library and Increase Icon Size
- #457: Extend active-target endpoint with plan math
- #458: Extend weight-chart endpoint with plan, milestones, and coach data
- #459: Rebuild weight-page hero: current + log-today cards
- #460: Rebuild progress card with stat-row and plan-aware milestones
- #461: Add slide-in Edit-target panel, remove /weight/targets page
- #463: Migrate weight page to gradient design language
- #464: Rebuild weight trend chart as custom SVG

## Sprint 55 — Home redesign v7

- #436: Investigate home page widgets and confirm API readiness
- #437: Build GET /api/home/summary aggregator endpoint
- #438: Add habit quick-check strip and log-today action to home page
- #439: Add home weight widget with stepper quick-log
- #440: Add Readiness tile, Training card, and Sleep card to home page
- #441: Add Performance PRs and Recent Workouts cards
- #442: Assemble home layout with gradient design language
- #443: Home redesign: actionable habit checks + weight quick-log, two-up summary grid, single-call load — docs updated, dead widget code removed, cross-links audited, smoke verification recorded

## Sprint 54 — Habits redesign

- #428: Migrate habits page to gradient design language (Inter Tight / JetBrains Mono, floating cards)
- #429: Add `GET /api/habits/week` single-batch endpoint
- #430: Add streaks and last-week summary to habits week API
- #431: Enforce Bangkok backfill window and add increment-log mode
- #432: Build habits page hero — 7-segment week wheel + stats cards
- #433: Build daily habits grid with tap-to-check, totals, and day score row
- #434: Build weekly habits card with auto-sync badges and manual log chip
- #435: Habits redesign: week wheel, daily grid with day scores, weekly habits with workout auto-sync — polish pass, docs, dead code removal, and smoke verification

## Sprint 53.1 — Weight redesign cleanup

- #427: Weight page redesign: plan-vs-actual tracking, milestone chart, stepper quick-log, coach strip — docs updated, Chart.js dead code removed, purge script added

## Sprint 53 — Weight page redesign

- #420: Investigate Weight Page and Add Plan Math to Active-Target
- #421: Extend weight-chart endpoint with plan series and milestones
- #422: Rebuild weight page hero with 2-card layout
- #423: Rebuild weight trend chart as custom SVG
- #424: Rebuild progress card with stat-row and plan-aware milestones
- #425: Rebuild recent entries as compact side-by-side card
- #426: Migrate weight page to home design language

Features shipped in Sprint 53:
- Weight page migrated to home gradient design language (Inter Tight / JetBrains Mono, gradient background, floating cards)
- Weight page hero rebuilt as 2-card layout: current weight hero + recent-entries side panel
- Custom SVG trend chart replacing Chart.js dependency; renders actuals, 7-day MA, and plan overlay
- Progress card rebuilt with stat-row and plan-aware milestones (25 % / 50 % / 75 % / goal)
- `GET /api/weight-chart` extended with `plan_series`, `future_milestones`, `today_marker`, `logged_today`, `today_delta_kg`
- `GET /api/weight-targets/active` extended with `plan_today_kg`, `gap_kg`, `gap_direction`, `gap_basis`, `milestones`
- `backend/services/weight_plan.py` — plan math service: `plan_at`, `compute_gap`, `generate_milestones`

## Sprint 52 — Mobile fast-log & code quality

- #394: Mobile-optimise daily metrics fast-log flow — new fast-log form on home page with stepper inputs, segmented energy/mood pills, 800ms auto-save debounce, and "Log today" CTA banner
- #397: Fix empty catch blocks in home.js — add inline comments to all bare `catch (_) {}` blocks
- #398: Use parameterised SQL in Alembic migration v5j6k7l8m9n0 — wrap `op.execute()` SQL in `sa.text()`
- #399: Document broad `except Exception` in strava_sync.py — explain why broad catch is required to prevent stuck jobs
- #400: Reduce DOM-coupling in Strava sync controls — extract `_stravaHistoryOpen`, `_stravaSinceDateValue`, `_stravaShowPreview` state variables
- #401: Add `--user_id` argument to `scripts/run_strava_sync.py` CLI runner; falls back to first Strava-token user when omitted
- #402: Rename `sbadge2` to `sbadgeStryd` in training-log.js
- #405: Fix Bangkok timezone in `currentMonday()` in home-habits widget — derive week boundary from Asia/Bangkok date, not browser local timezone

## Sprint 51 — Weight tracking shipping polish

- #407: Add weight_targets table and WeightTarget model
- #408: Add CRUD endpoints for weight entries
- #409: Add weight target management endpoints with state transitions
- #410: Add /api/weight-chart endpoint with 7-day moving average
- #412: Build weight page frontend (desktop + mobile)
- #413: Build weight target management page (/weight/targets)
- #414: Add CSV export endpoints and wire Export buttons
- #415: Final polish — weight tracking docs, links, empty states

Features shipped in Sprint 51:
- Weight tracking end-to-end: log weigh-ins, 7-day moving average chart, progress toward goal target, milestone timeline, CSV export
- Weight target management: set/edit/end targets, pace tracking, projected completion date, history with filter pills
- `docs/features/weight-tracking.md` reference — data model, all API endpoints, moving-average math, status_label thresholds, projection math, known limitations
- Visual mockups committed at `docs/mockups/weight-tracking-*.html` and `docs/mockups/weight-target-management-desktop.html`
- Empty-state hardening: no NaN/undefined on zero entries; graceful no-history state on /weight/targets
- Chart.js CDN loading placeholder; date validation rejects future dates >1 day ahead

## Sprint 50 — MVP daily-use foundation

- #383: MVP investigation and root-cause analysis of daily-use friction
- #384: zone2_minutes tracking on workouts
- #385: Unified habits schema (auto-fill sources, weekly targets, archive)
- #386: Habit logs table and API
- #387: Habits CRUD API
- #388: Habit log progress API
- #389: Auto-fill linked habits on workout save
- #390: Mobile workout logging form (390px, touch-friendly)
- #391: Weekly habits-and-targets progress widget on home page
- #392: Habits management page with CRUD, reorder, archive, and starter habits
- #393: MVP polish — Bangkok time, /api/healthz, docs

Features shipped in Sprint 50:
- Habits unified system: auto-fill from zone2_minutes and workouts, weekly targets, archive/restore
- zone2_minutes tracking: workout field, API, auto-fill to Zone 2 habit
- Mobile workout logging form: full 390px flow for runs, lifts, and other workouts
- Mobile daily metrics: quick-entry card on home, mobile-optimised form
- Weekly habits home widget: Mon–Sun grid, streak badges, Bangkok-timezone week boundary
- Bangkok timezone: all day-boundary and week-start calculations use Asia/Bangkok
- `/api/healthz` endpoint for Render health checks

## Sprint 49

### Strava activity sync

Full Strava sync pipeline delivered across sprint 49:

- #370: Strava OAuth connect / callback / disconnect / token-refresh flow
- #371: `strava_activities` cache table and pull worker
- #372: Reconcile Strava activities into `workouts` rows
- #373: `GET /api/sync/strava/dry-run` preview endpoint
- #374: `sync_jobs` table and SyncJob model
- #375: Strava activity sync orchestrator service (`sync_strava_activities`)
- #376: Background sync job registry and in-memory state machine
- #377: `GET /api/sync/strava/dry-run` integration (phase 2)
- #378: Stryd power data — TSS formula routing and workout enrichment
- #379: Strava sync controls UI — settings panel, preview, polling, home banner
- #380: Sync-status visibility, history UI, CLI runner, scheduled-sync placeholder, docs
- #381: Strava E2E polish — training-log `is_stryd_synced`, data-quality endpoint, settings panel docs
- #382: `POST /api/sync/strava` trigger endpoint with job tracking and polling URL

Features included in this sprint:
- Manual sync from Settings → Integrations → Strava (date picker, preview, run)
- Real-time sync-progress polling in the settings panel and nav status bar
- `GET /api/sync/history` endpoint returning paginated SyncJob history with duration
- Collapsible sync history panel in Settings (last 5 jobs, status badges, counters)
- Scheduled sync placeholder (coming soon) in Settings
- `scripts/run_strava_sync.py` CLI runner for cron or ad-hoc use
- Deduplication via upsert on `strava_activity_id` (idempotent re-runs)
- Sync history docs at `docs/integrations/strava.md`

## Sprint 48

- #356: Add user_preferences table with per-user FTP and thresholds
- #357: Add GET and PATCH user preferences endpoints
- #358: Verify and remediate personal_records table and endpoints
- #359: Add bulk insert and history endpoints for personal records
- #360: Build settings page shell with section navigation
- #361: Build profile section in settings page
- #362: Build performance thresholds settings section
- #363: Build personal records section in settings page
- #364: Settings Integrations and About sections
- #365: Cross-link settings, polish nav, and add integration tests

## Sprint 47

- #347: Audit home page widgets and document data dependencies
- #348: Add GET /api/home/recent-workouts endpoint
- #349: Add GET /api/home/weight-summary endpoint
- #350: Add GET /api/home/personal-records endpoint for PR widget
- #351: Add GET /api/home/readiness daily readiness endpoint
- #352: Add GET /api/home/weekly-summary endpoint
- #353: Wire Home Page Weight Widget to Real API
- #354: Wire PR and Readiness widgets to real API endpoints
- #355: Wire weekly summary widget and polish home page

## Sprint 44

- #339: Build weight page frontend with hero strip, chart, progress, milestones, and recent entries
- #340: Build weight target management page at /weight/targets with active target card, milestone timeline, history, and export
- #341: Add CSV export endpoints for weight entries and targets
- #342: Weight tracking feature polish — docs, empty states, loading placeholder, date validation, home page link, and CHANGELOG

## Sprint 36

- #262: Add load_context to training-log endpoint and load docs

## Sprint 19

- #151: Build training log page shell, week strip, and filter bar
- #152: Render grouped workout list with week summaries and rest days
- #153: Build Training Log detail panel with prev/next nav
- #154: Add CSV export and commit training log mockups

## Sprint 16

- #121: Add distance, duration, heart rate, and elevation to workouts
- #122: Rename /training_log to GET /api/training-log and populate real fields
- #123: Build Training Log page shell and top action bar
- #124: Build week strip navigation on Training Log page
- #125: Add filter bar to Training Log page
- #126: Render grouped workout list with weekly summaries on Training Log
- #127: Add rest-day rows to Training Log
- #128: Add CSV Export to Training Log Page
- #129: Polish Training Log: skeletons, errors, edit actions, mobile
- #130: Add Training Log workout detail side panel

## Sprint 11

- #56: Build Training Log page — shell, week strip, filter bar, and workout list
- #57: Show rest days in Training Log with daily_metrics data
- #66: Add Trends page shell with date-range picker
- #67: Add GET /trends/summary aggregation endpoint
- #68: Add Readiness-Over-Time Chart with 7-Day Rolling Average
- #71: Add TSS and readiness correlation overlay chart
- #72: Add weekly digest summary card to home dashboard
- #73: Add HRV and RHR trend chart with baseline band
- #74: Add Sleep, Energy, and Mood Trend Chart

## Sprint 82.2 — Habit adherence analytics and nudges

- #886: Add build_nudges pure function for habit adherence coaching
- #889: Add compute_adherence_breakdown pure function for habit stats
- #890: Add detect_slipping_habits pure function for trend detection
- #892: Build Habits page adherence and nudges UI









































































































































































































## Sprint 84 — Coaching voice, focus-aware habits, compact run view, and weekly check-in

- #915: Compact run detail view for higher information density
- #916: Add Snapshot mode to Run detail view
- #920: Apply coaching copy to habit logging surfaces; `GET /api/habits/summary` now returns `week_done` and `total_logs` per habit
- #922: Add shared coaching voice module (`backend/services/coaching_voice.py`) for consistent tone across all coaching surfaces
- #923: Apply coaching copy to weight chart surfaces; verdict banner references 7-day trend with concrete next-lever; projection line framed as forward path; what-if panel headline frames scenario as still-winnable; `frontend/js/lib/weight-voice.js` is the single copy source
- #925: Add focus-aware coaching: slipping warnings, minimum version, anchoring, keystone; adds `minimum_version` and `anchor_event` columns to `habits`
- #926: Build standalone weekly check-in view (`/weekly-check-in`); new `GET /api/weekly-check-in` endpoint






























































































