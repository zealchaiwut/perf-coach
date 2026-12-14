# Code State — sprint-132

_Deterministic snapshot generated at sprint finish. Do not hand-edit — regenerated each sprint._

## Module Map

- **`services/`** — Sprint lifecycle management and agent orchestration
- **`scripts/`** — CLI helpers for ticket, branch, and sprint lifecycle operations
- **`tests/`** — Pytest test suite (unit and integration)
- **`docs/`** — Project documentation
- **`alembic/`** — Database migration scripts

## Recent Deltas (sprint-132)

Files changed: **4**

- `(root)/` — 2 file(s)
- `docs/` — 1 file(s)
- `tests/` — 1 file(s)

## Hot Files (last 90 days)

| File | Commits |
|------|---------|
| `backend/main.py` | 524 |
| `frontend/pages/training-log.html` | 241 |
| `backend/models.py` | 150 |
| `frontend/js/training-log.js` | 144 |
| `CHANGELOG.md` | 119 |
| `frontend/js/training-plan.js` | 106 |
| `README.md` | 93 |
| `frontend/pages/home.html` | 75 |
| `frontend/pages/weight.html` | 72 |
| `frontend/js/training-performance.js` | 59 |
| `frontend/js/weight.js` | 54 |
| `frontend/js/home.js` | 54 |
| `frontend/js/nav.js` | 47 |
| `SCHEMA.md` | 46 |
| `backend/services/plan_suggestions.py` | 43 |
| `frontend/pages/habits.html` | 41 |
| `frontend/pages/settings.html` | 39 |
| `docs/architecture/code-state.md` | 38 |
| `frontend/js/habits.js` | 38 |
| `frontend/js/training.js` | 36 |

## Generated

Sprint: `sprint-132`  
Timestamp: `2026-08-07T12:14:33Z`  
_Generated deterministically — no LLM required._

## Home speed (sprint 171)

- DB pool: recycle 240 s, startup warm-up and 60 s keep-alive (`backend/db.py`, lifespan in `backend/main.py`); env vars in `.env.example`.
- Home bundle: `python scripts/build_home_bundle.py` rebuilds `frontend/js/home-bundle.js` and `frontend/css/home-bundle.css` from the marker blocks in `v2-home.html`; rebuild after editing Home JS/CSS. Versioned (`?v=`) `/js` and `/css` files are served immutable.
- Home snapshot: server-side stale-while-revalidate (`home_cache.get_swr`, `X-Snapshot-Age`) plus a client localStorage copy (`pc_home_v4_snap:*`).
