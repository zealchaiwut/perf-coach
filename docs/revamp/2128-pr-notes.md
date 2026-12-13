# #2128 — editor opens instantly (PR notes)

**Endpoint choice:** added `GET /api/exercises/library` (light pool listing, ETag, memory cache cleared on admin pool edits).
`library-search` is kept for typeahead.

## Timings (context endpoint, seeded week, in-process TestClient, best of 3)

| Session | Before (parent commit) | After |
|---|---|---|
| Edit on Light strength Mon 14 Dec | 1262 ms | 15 ms |
| Edit on Afternoon Workout Thu 17 Dec (seeded slot) | 1165 ms | 15 ms |

Seeded data has 150 library exercises; dev data (22.8 s before) is not reachable from this environment, so the dev-DB
timing still has to be taken by the tester. The editor itself renders from the drawer row with no blocking request
(Playwright: content within 300 ms of clicking Edit even though context is still loading).

## Changes in this pass
- Week target/phase, chronic baseline and historical baseline are computed once per context request and passed down.
- `evaluate()` accepts `meta`, `chronic`, `baseline`; `revamp_week_load()` accepts `meta`.
- Editor: rules evaluate on open (background), then 400 ms debounced after valid changes; picking one exercise
  evaluates only that exercise.
- Timing tests run on an in-memory SQLite schema (`tests/_sqlite_seed__2128.py`) so budgets are enforced without Postgres.
- Playwright click-through: `tests/e2e_sprint_g/test_2128_editor_open.py`.

## Known
- `tests/e2e_sprint_g` has failures that also fail on the parent commit (e.g. `test_click_each_card_type_opens_the_one_drawer`).
- `tests/test_plan_editor_ui__1103.py` fails/errors without these changes too.
