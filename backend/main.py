import base64 as _base64
import csv as _csv
import hashlib as _hashlib
import hmac as _hmac
import io as _io
import json as _json
import logging as _logging
import os
import secrets as _secrets
import threading as _threading
from concurrent.futures import ThreadPoolExecutor as _ThreadPoolExecutor
import time
import uuid as _uuid
from datetime import date as _date, datetime as _datetime, timezone as _timezone, timedelta as _timedelta
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlencode as _urlencode
import urllib.request as _urllib_request
import urllib.error as _urllib_error

from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import cast as _sa_cast, exc as sa_exc, func, or_, select, text
from sqlalchemy.types import DateTime as _sa_DateTime
from sqlalchemy.dialects.postgresql import insert as _pg_insert
from sqlalchemy.orm import Session, joinedload, load_only
from zoneinfo import ZoneInfo

from backend.auth import require_admin
from backend.db import check_db, engine, environment
from backend.utils.query_log import logged as _query_logged
from backend.utils.time import today_bangkok as _today_bangkok
from backend.models import (
    AppConfig, BodyMeasurement, DailyMetric, DailyReadiness, DriveSleepConnection,
    EconomyCeilingSnapshot, ExerciseCatalog, GoogleOAuthCredentials, Habit, HabitLog,
    PersonalRecord, Race, RaceCheckpoint, RemovedActivity, RunFormMetrics, SleepImport,
    StravaActivity, StravaToken, StrydActivity, StrydCredentials, SyncJob, TAPER_SHAPE_VALUES,
    TrainingLoadSnapshot, TrainingPlan, User, UserPreferences, VerdictHistory, WeightEntry,
    WeightTarget, Workout, WorkoutExercise, WorkoutFeel, WorkoutSplit,
    WorkoutTemplate, StrengthSession, PlyoSession, SummaryCache, PlannedSession,
    PlanExercise, PendingExercise,
)
from backend.models import (
    compute_goal_pace as _compute_goal_pace_tuple,
    RACE_TYPE_VALUES as _RACE_TYPE_VALUES,
)
from backend.services import race_list as _race_list_svc
from backend.services.race_roles import (
    ROLES as _RACE_ROLES,
    ROLE_LABELS as _RACE_ROLE_LABELS,
    RECALIBRATING_ROLES as _RECALIBRATING_ROLES,
    compute_role_result as _compute_role_result,
    pb_limit_warning as _pb_limit_warning,
    race_role as _race_role,
    try_auto_link_addon as _try_auto_link_addon,
)
from backend.services.workout_merge import compute_best_values
from backend.services.workout_types import WORKOUT_TYPE_RUN, WORKOUT_TYPE_STRENGTH
from backend.services.tss import compute_running_tss as _compute_running_tss
from backend.services.tss import compute_strength_tss as _compute_strength_tss
from backend.services.tss import STRENGTH_TSS_SCALE as _STRENGTH_TSS_SCALE, STRENGTH_TSS_MAX as _STRENGTH_TSS_MAX
from backend.services.tss import persist_running_tss as _persist_running_tss
from backend.services.session_tss import (
    session_tss as _session_tss,
    tss_dual_values_differ_notice as _tss_dual_values_differ_notice,
)
from backend.services.plan_match_payload import (
    is_missed_planned as _is_missed_planned,
    plan_match_map as _plan_match_map,
    planned_item_status as _planned_item_status,
    planned_source as _planned_source,
    planned_tss_estimate as _planned_tss_estimate,
)
from backend.services.sync_provider_status import (
    build_providers as _sync_build_providers,
    decorate_sync_status as _decorate_sync_status,
)
from backend.services.training_month import training_month as _training_month
from backend.services.training_month import skip_label as _skip_label
from backend.services.tss import recompute_user_running_tss as _recompute_user_running_tss
from backend.services.training_load import (
    current_load,
    daily_tss_series,
    daily_update,
    compute_load_curves,
    get_snapshot_series,
    recompute_user_snapshots,
    readiness_label as training_readiness_label,
    project_form,
    resolve_user_ewma_days,
    taper_recommendation,
    peak_tracking,
    compute_calibration_suggestions,
    FORM_BURIED_CEILING,
    FORM_FRESH_FLOOR,
    DEFAULT_TAPER_DAYS,
    TARGET_FORM_LOWER,
    PEAK_TRACKING_TOLERANCE,
    CTL_DAYS,
    ATL_DAYS,
    TIMING_TOLERANCE_WEEKS,
    CTL_ADJUSTMENT_DAYS_PER_WEEK,
    MIN_CTL_DAYS,
    MAX_CTL_DAYS,
    BASELINE_WINDOW_DAYS,
    BASELINE_MIN_WORKOUT_DAYS,
    get_weekly_volume as _get_weekly_volume,
)
from backend.services.specificity_progress import specificity_progress as _specificity_progress
from backend.services.daily_load import daily_load_series as _daily_load_series
from backend.services.load_plan import (
    compute_load_plan,
    ACWR_CEILING_MULT,
    DELOAD_CUT_FRACTION,
    is_deload_cycle_week,
    resolve_baseline_weeks_ago,
    resolve_baseline_seed,
)
from backend.services.feel_link import auto_link_feel_entries
from backend.services.weight_status import compute_status_label as _compute_status_label
from backend.services.weight_ewma import compute_ewma as _compute_ewma, DEFAULT_SPAN as _EWMA_DEFAULT_SPAN
from backend.services.weight_stats import weight_stats as _weight_stats
from backend.services.body_composition import compute_composition_trend as _compute_composition_trend
from backend.services.weight_plan import compute_gap as _compute_weight_gap, generate_milestones as _generate_weight_milestones, plan_at as _weight_plan_at, project_hit_date as _project_hit_date
# _weight_rollup / _ROLLUP_LOOKBACK_DAYS: the canonical "current weight" rule
# (>=2 entries in the trailing 7 days else a wider-lookback average, never a
# single raw entry). Home/Weight's headline current-weight figures delegate
# to this directly so they can never re-diverge from compute_gap's basis.
from backend.services.weight_plan import _weight_rollup as _weight_current_rollup, _ROLLUP_LOOKBACK_DAYS as _WEIGHT_ROLLUP_LOOKBACK_DAYS
from backend.services import sync_jobs as _sync_jobs
from backend.services import reconcile as _reconcile
from backend.services import sync_runner as _sync_runner
from backend.services import workout_reconcile as _workout_reconcile
from backend.services.habit_autofill import recompute_autofill_for_week as _recompute_autofill
from backend.services.habit_streak import compute_streak
from backend.services.habit_consistency import compute_consistency
from backend.services.checkpoint_detector import evaluate_checkpoint as _evaluate_checkpoint, is_run_workout as _is_run_workout
from backend.services.goal_habits import is_food_habit as _is_food_habit
from backend.utils.workout_types import (
    STRENGTH_SQL_PATTERNS as _STRENGTH_SQL_PATTERNS,
    is_strength_workout as _is_strength_workout,
)
from backend.services.riegel import riegel_half_equivalent as _riegel_half_equivalent
from backend.services.duration_curve_best_effort import get_athlete_duration_curve as _get_athlete_duration_curve
from backend.services.session_profile_caller import get_session_profile_for_workout as _get_session_profile
from backend.services.aerobic_decoupling import compute_decoupling as _compute_decoupling
from backend.services.heat_correction import (
    compute_heat_correction_factor as _compute_heat_correction_factor,
    apply_heat_correction_to_decoupling as _apply_heat_correction,
)
from backend.services.goal_arrival_caller import resolve_arrival_projection as _resolve_arrival_projection
from backend.services.performance_constants import NEEDS_THRESHOLDS_REASON as _NEEDS_THRESHOLDS_REASON
from backend.services.backfill_performance import backfill_performance_for_athlete as _backfill_performance_for_athlete
from backend.services.projection import project_fitness as _project_fitness, capped_form_factor as _capped_form_factor
from backend.services.score_ceiling import projected_ctl_to_score_ceiling as _projected_ctl_to_score_ceiling
from backend.services.economy_stimulus import compute_economy_stimulus as _compute_economy_stimulus
from backend.services.ceiling_bonus import compute_ceiling_bonus as _compute_ceiling_bonus, LAG_WINDOW_DAYS as _LAG_WINDOW_DAYS, LAG_PEAK_DAYS as _LAG_PEAK_DAYS
from backend.services.race_finish_estimator import score_to_estimated_finish_time as _score_to_estimated_finish_time
from backend.routers.projection import router as _plan_router
from backend.routers.strength_sessions import router as _strength_sessions_router
from backend.routers.fuel import router as _fuel_router
from backend.routers.injury_log import router as _injury_log_router
from backend.routers.coach import router as _coach_router
from backend.routers.preferences import router as _preferences_router
from backend.routers.decisions import router as _decisions_router
from backend.routers.admin import router as _admin_router
from backend.routers.performance_axes import router as _performance_axes_router
from backend.routers.athlete_shoes import router as _athlete_shoes_router
from backend.routers.mobile import router as _mobile_router
from backend.routers.v3_season import router as _v3_season_router
from backend.services.guardrail import get_guardrail_result
from backend.services.body_modifier import get_body_modifier_guardrail_for_user
from backend.services.lap_classify import aggregate_intensity_zones as _agg_zones
from backend.services.lap_classify import classify_laps as _classify_laps
from backend.services.intensity_distribution import compute_polarized_check as _compute_polarized_check
from backend.services import worker_client as _worker_client
from services.readiness.calculator import (
    compute_readiness as _canonical_readiness,
    HRV_WINDOW as _RDN_HRV_WINDOW,
    RHR_WINDOW as _RDN_RHR_WINDOW,
)
from services.readiness.job import compute_and_store as _readiness_compute_and_store
from backend.services.daily_brief import build_brief
import backend.services.daily_brief as _daily_brief_svc

# Ceiling TSB used when computing expressible scores from historical/projected TSB.
# 20.0 matches the representative value established in issue #1107.
_TIME_CURVE_CEILING_TSB: float = 20.0


def _derive_goal_pace(goal_time_seconds, distance_km):
    """Thin wrapper around compute_goal_pace that returns the pace int (or None)."""
    pace, _ = _compute_goal_pace_tuple(goal_time_seconds, distance_km)
    return pace


_start_time = time.monotonic()
_log = _logging.getLogger(__name__)

app = FastAPI()
app.include_router(_plan_router)
app.include_router(_strength_sessions_router)
app.include_router(_fuel_router)
app.include_router(_injury_log_router)
app.include_router(_coach_router)
app.include_router(_preferences_router)
app.include_router(_decisions_router)
app.include_router(_admin_router)
app.include_router(_performance_axes_router)
app.include_router(_athlete_shoes_router)
app.include_router(_mobile_router)
app.include_router(_v3_season_router)
# UAT-only test login (#2067): registered only when APP_ENV=uat.
from backend.routers.test_login import include_if_uat as _include_test_login
_include_test_login(app)


def _today_bkk() -> _date:
    """Return today's date in Asia/Bangkok (UTC+7) timezone.

    Kept as a short local alias because it appears ~50 times below, but it is
    now the SAME function the services and the worker call rather than a third
    private copy of the zone lookup.
    """
    return _today_bangkok()


# Serve static files (index.html, weight.html, habits.html, css/, js/)
_static_root = Path(__file__).parent.parent
app.mount("/css", StaticFiles(directory=str(_static_root / "frontend" / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(_static_root / "frontend" / "js")), name="js")
app.mount("/icons", StaticFiles(directory=str(_static_root / "frontend" / "icons")), name="icons")


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.middleware("http")
async def _no_cache_frontend(request, call_next):
    """Force browsers to revalidate HTML/JS/CSS instead of using heuristic
    caching. Without this, UAT keeps serving a stale page/script after a fix
    (e.g. an old disabled button) until the user manually hard-refreshes.
    `no-cache` still permits 304s via ETag, so unchanged files aren't re-sent.
    """
    response = await call_next(request)
    if not request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def _revamp_ui_enabled() -> bool:
    raw = os.getenv("REVAMP_UI", "1").strip().lower()
    return raw in ("1", "true", "yes")


_REVAMP_ROUTE_REDIRECTS: dict[str, str] = {
    "/home": "/v2/home",
    "/log": "/v2/training/log",
    "/training": "/v2/training/plan",
    "/settings": "/v2/settings",
}


def _revamp_legacy_escape_allowed() -> bool:
    deadline = os.getenv("REVAMP_LEGACY_DEADLINE", "2026-12-22").strip()
    try:
        from datetime import date as _date

        end = _date.fromisoformat(deadline)
    except ValueError:
        return False
    from datetime import date as _date

    return _date.today() <= end


@app.middleware("http")
async def _revamp_cutover_redirect(request: Request, call_next):
    """When revamp is default-on, send legacy app routes to /v2 (legacy=1 escape hatch)."""
    if not _revamp_ui_enabled():
        return await call_next(request)
    path = request.url.path
    target = _REVAMP_ROUTE_REDIRECTS.get(path)
    if not target:
        return await call_next(request)
    if request.query_params.get("legacy") == "1" and _revamp_legacy_escape_allowed():
        return await call_next(request)
    q = request.url.query
    url = target + (("?" + q) if q else "")
    return RedirectResponse(url=url, status_code=302)


def _is_guarded_path(path: str) -> bool:
    """Return True if this path requires authentication (HTML page guard only)."""
    if path == "/":
        return True
    if path == "/m" or path.startswith("/m/"):
        return True
    if path.startswith("/v2/") and _revamp_ui_enabled():
        return True
    clean = path.lstrip("/")
    if clean in _PAGES:
        return True
    if clean.endswith(".html") and clean[:-5] in _PAGES:
        return True
    return False


@app.middleware("http")
async def _auth_guard(request: Request, call_next):
    """Redirect unauthenticated browser requests to /login; return 401 for JSON clients."""
    if not _is_guarded_path(request.url.path):
        return await call_next(request)
    token = request.cookies.get(COOKIE_NAME)
    if token:
        try:
            read_session_cookie(token)
            return await call_next(request)
        except ValueError:
            pass
    from backend.services.device_sessions import DEVICE_COOKIE_NAME as _DEVICE_COOKIE

    if request.cookies.get(_DEVICE_COOKIE):
        return await call_next(request)
    accept = request.headers.get("accept", "")
    if "application/json" in accept:
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    return RedirectResponse(url="/login", status_code=302)


_CSRF_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# Authentication entry points are CSRF-exempt: login authenticates with
# username + password and *establishes* the session, so it has no pre-existing
# authenticated state to protect. A stale/leftover `session` cookie (e.g. from a
# prior deploy) must never lock a user out of re-authenticating.
_CSRF_EXEMPT_PATHS = frozenset({"/api/auth/login", "/auth/test-login"})


@app.middleware("http")
async def _csrf_protect(request: Request, call_next):
    """Require X-CSRF-Token header on all mutating requests that carry an auth cookie.

    Both the regular session cookie (COOKIE_NAME) and the admin session cookie
    (ADMIN_COOKIE_NAME) trigger the double-submit CSRF check, providing
    defense-in-depth on top of SameSite=Strict for admin-only endpoints.
    """
    if request.method not in _CSRF_SAFE_METHODS and request.url.path not in _CSRF_EXEMPT_PATHS:
        from backend.services.device_sessions import DEVICE_COOKIE_NAME as _DEVICE_COOKIE

        has_auth_cookie = (
            request.cookies.get(COOKIE_NAME)
            or request.cookies.get(ADMIN_COOKIE_NAME)
            or request.cookies.get(_DEVICE_COOKIE)
        )
        if has_auth_cookie:
            expected = request.cookies.get(CSRF_COOKIE_NAME)
            actual = request.headers.get("X-CSRF-Token")
            ok = bool(expected and actual and _hmac.compare_digest(expected, actual))
            if not ok and request.url.path.startswith("/api/mobile/"):
                raw = request.cookies.get(_DEVICE_COOKIE)
                if raw:
                    from backend.db import engine as _eng
                    from backend.services.device_sessions import csrf_header_ok, lookup_device
                    from sqlalchemy.orm import Session as _Sess

                    with _Sess(_eng) as _db:
                        row = lookup_device(_db, raw)
                        if row is not None and csrf_header_ok(row, actual, expected):
                            ok = True
                            request.state.device_session_row = row
            if not ok:
                return JSONResponse(
                    {"detail": "CSRF token missing or invalid"},
                    status_code=403,
                )
    return await call_next(request)


def _git_sha(default: str) -> str:
    """Return the deployed commit SHA.

    Render injects ``RENDER_GIT_COMMIT`` into every service automatically, so
    nothing needs to be declared in ``render.yaml`` for this to work. ``GIT_SHA``
    stays supported as a manual override for non-Render deploys.

    render.yaml used to set ``GIT_SHA: ${{RENDER_GIT_COMMIT}}``, which is GitHub
    Actions syntax — Render does not interpolate it, so both services reported
    the literal string ``${{RENDER_GIT_COMMIT}}`` as their version and there was
    no way to tell which commit was live.
    """
    return os.getenv("GIT_SHA") or os.getenv("RENDER_GIT_COMMIT") or default


@app.get("/api/health")
def health():
    """Return service liveness and environment metadata.

    Response schema (current — introduced in #155/#156):
        {
            "status":          "ok",
            "environment":     "uat" | "prd" | "local"  (ENVIRONMENT env var, defaults to "local"),
            "version":         "<commit sha>" | "unknown"  (GIT_SHA, else Render's RENDER_GIT_COMMIT),
            "db":              "ok" | "error",
            "uptime_seconds":  <int>
        }

    Always returns HTTP 200. "db" is "error" when SELECT 1 fails or times out
    (hard cap: 2 s). "status" is always "ok" regardless of db state.
    No authentication or user_id required.

    Breaking changes from the previous schema:
        - "database" key renamed to "db"
        - "version" field added (deploy SHA — see _git_sha)
        - "uptime_seconds" field added
    """
    return JSONResponse({
        "status": "ok",
        "environment": environment,
        "version": _git_sha("unknown"),
        "db": check_db(),
        "uptime_seconds": int(time.monotonic() - _start_time),
    })


@app.get("/api/health/schema")
def health_schema():
    """Return alembic drift info for the smoke suite (issue #1580).

    Compares the repo's expected migration head (from the bundled alembic
    migration files) with the version currently stamped in the live DB.
    No auth required — the revision IDs carry no sensitive info.

    Response shape:
        { "repo_head": "<hex>", "db_head": "<hex>" | null }
    """
    from alembic.config import Config as _AlembicConfig
    from alembic.script import ScriptDirectory as _ScriptDirectory

    _ini_path = Path(__file__).parent.parent / "alembic.ini"
    _cfg = _AlembicConfig(str(_ini_path))
    _script = _ScriptDirectory.from_config(_cfg)
    heads = _script.get_heads()
    repo_head = heads[0] if len(heads) == 1 else ",".join(sorted(heads))

    try:
        with engine.connect() as _conn:
            row = _conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).fetchone()
            db_head = row[0] if row else None
    except Exception:
        db_head = None

    return JSONResponse({"repo_head": repo_head, "db_head": db_head})


@app.get("/api/healthz")
def healthz():
    """Render health check ping. Returns {ok, version, env}."""
    return JSONResponse({
        "ok": True,
        "version": _git_sha("unset"),
        "env": environment,
    })


@app.get("/api/env")
def get_env():
    from urllib.parse import urlparse as _urlparse
    from backend.db import engine as _db_engine
    db_host = _urlparse(str(_db_engine.url)).hostname or "unknown"
    return JSONResponse({"environment": environment, "db_host": db_host})


@app.get("/api/environment")
def get_environment():
    return JSONResponse({"environment": environment})


@app.get("/api/about")
def get_about():
    """Return app metadata for the Settings About section.

    Response schema:
        {
            "app_version":        str  — contents of VERSION file; fallback "v0.0.1-dev"
            "git_sha":            str  — deploy SHA (see _git_sha); fallback "local-dev"
            "environment":        str  — current environment ("uat"/"prd"/"local")
            "changelog_available": bool — True when CHANGELOG.md exists in repo root
        }
    """
    version_file = _static_root / "VERSION"
    try:
        app_version = version_file.read_text().strip() if version_file.exists() else "v0.0.1-dev"
    except OSError:
        app_version = "v0.0.1-dev"

    changelog_file = _static_root / "CHANGELOG.md"
    changelog_available = changelog_file.exists()

    return JSONResponse({
        "app_version": app_version,
        "git_sha": _git_sha("local-dev"),
        "environment": environment,
        "changelog_available": changelog_available,
    })


# ── Legacy user-management endpoints (GET/POST/PATCH/DELETE /api/users) ────────
# Moved to backend/routers/admin.py (mounted below via app.include_router) so
# both this app and backend/worker_app.py can serve the admin surface.


# ── Auth endpoints ────────────────────────────────────────────────────────────

from backend.auth import (  # noqa: E402
    ADMIN_COOKIE_NAME,
    admin_lockout_check,
    admin_lockout_clear,
    admin_lockout_record,
    clear_admin_cookie,
    clear_session,
    COOKIE_NAME,
    CSRF_COOKIE_NAME,
    generate_csrf_token,
    get_admin_secret,
    get_client_ip,
    get_current_user,
    hash_api_token,
    hash_password,
    MIN_PASSWORD_LENGTH,
    read_admin_cookie,
    read_session_cookie,
    require_admin,
    require_user_admin,
    require_write,
    resolve_user,
    set_admin_cookie,
    set_csrf_cookie,
    set_session,
    verify_password,
)

_LOCKOUT_MAX_ATTEMPTS = 5
_LOCKOUT_WINDOW_SECONDS = 300  # 5 minutes
_lockout: dict = {}  # (username_lower, ip) -> {"count": int, "window_start": float}


def _lockout_key(username: str, ip: str) -> tuple:
    return (username.lower(), ip)


def _check_lockout(username: str, ip: str) -> None:
    key = _lockout_key(username, ip)
    entry = _lockout.get(key)
    if entry is None:
        return
    if time.time() - entry["window_start"] > _LOCKOUT_WINDOW_SECONDS:
        del _lockout[key]
        return
    if entry["count"] >= _LOCKOUT_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Try again later.")


def _record_failure(username: str, ip: str) -> None:
    key = _lockout_key(username, ip)
    now = time.time()
    entry = _lockout.get(key)
    if entry is None or now - entry["window_start"] > _LOCKOUT_WINDOW_SECONDS:
        _lockout[key] = {"count": 1, "window_start": now}
    else:
        entry["count"] += 1


def _clear_lockout(username: str, ip: str) -> None:
    _lockout.pop(_lockout_key(username, ip), None)


class LoginIn(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request):
    ip = get_client_ip(request)
    _check_lockout(body.username, ip)
    try:
        with Session(engine) as session:
            user = session.query(User).filter(User.name == body.username).first()
            if user is None or not user.password_hash or not verify_password(body.password, user.password_hash):
                _record_failure(body.username, ip)
                raise HTTPException(status_code=401, detail="Invalid credentials")
            _clear_lockout(body.username, ip)
            if not getattr(user, "is_active", True):
                raise HTTPException(status_code=403, detail="Account disabled")
            user_id, user_name, user_is_admin = str(user.id), user.name, bool(user.is_admin)
            # Stamp the successful login (best-effort; never blocks login).
            try:
                user.last_login_at = _datetime.now(_timezone.utc)
                session.commit()
            except sa_exc.SQLAlchemyError:
                session.rollback()
    except HTTPException:
        raise
    except sa_exc.SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Database error")
    resp = JSONResponse({"id": user_id, "name": user_name, "is_admin": user_is_admin})
    set_session(resp, user_id)
    return resp


@app.post("/api/auth/logout", status_code=204)
def logout():
    resp = Response(status_code=204)
    clear_session(resp)
    return resp


def _user_dict(user: User) -> dict:
    with Session(engine) as session:
        has_active = session.query(WeightTarget).filter(
            WeightTarget.user_id == user.id,
            WeightTarget.status == "active",
        ).first() is not None
    return {
        "id": str(user.id),
        "name": user.name,
        "is_admin": bool(user.is_admin),
        "has_active_weight_target": has_active,
    }


@app.get("/api/auth/me")
async def me(request: Request):
    user = await get_current_user(request)
    resp = JSONResponse(_user_dict(user))
    # Sessions created before CSRF middleware may lack csrf-token; issue one on
    # the next authenticated read so mutating requests stop failing with 403.
    if not request.cookies.get(CSRF_COOKIE_NAME):
        set_csrf_cookie(resp, generate_csrf_token())
    return resp


@app.get("/api/csrf-token")
async def get_csrf_token(request: Request):
    """Return the current CSRF token, setting a fresh one if the cookie is absent."""
    existing = request.cookies.get(CSRF_COOKIE_NAME)
    if existing:
        return JSONResponse({"csrf_token": existing})
    token = generate_csrf_token()
    resp = JSONResponse({"csrf_token": token})
    set_csrf_cookie(resp, token)
    return resp


# ── Avatar endpoints ──────────────────────────────────────────────────────────

_ALLOWED_AVATAR_MIMES = {"image/jpeg", "image/png", "image/webp"}
_MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB


@app.post("/api/users/me/avatar")
async def upload_avatar(request: Request, file: UploadFile = File(...)):
    user = await get_current_user(request)
    if file.content_type not in _ALLOWED_AVATAR_MIMES:
        raise HTTPException(status_code=415, detail="Unsupported media type. Allowed: JPEG, PNG, WebP")
    data = await file.read()
    if len(data) > _MAX_AVATAR_BYTES:
        raise HTTPException(status_code=413, detail="File too large. Maximum size is 2 MB")
    with Session(engine) as session:
        db_user = session.get(User, user.id)
        if db_user is None:
            raise HTTPException(status_code=404, detail="User not found")
        db_user.avatar = data
        db_user.avatar_mime = file.content_type
        session.commit()
    return JSONResponse({"ok": True})


@app.get("/api/users/{user_id}/avatar")
def get_avatar(user_id: str, _viewer: User = Depends(resolve_user)):
    """Serve a user's avatar bytes.

    Requires a session (#1601). This was the one avatar route with no auth at
    all — its siblings are /api/users/me/avatar and both require the session —
    so anyone who could guess or enumerate a UUID could read any user's photo.

    Kept readable across users on purpose rather than restricted to self: the
    nav renders other members' avatars in a multi-user instance. The fix is that
    you must be SOMEONE, not that you must be the subject.
    """
    try:
        uid = _uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user ID")
    with Session(engine) as session:
        user = session.get(User, uid)
        if user is None or not user.avatar:
            raise HTTPException(status_code=404, detail="No avatar set")
        return Response(
            content=bytes(user.avatar),
            media_type=user.avatar_mime or "image/jpeg",
            headers={"Cache-Control": "max-age=3600"},
        )


@app.delete("/api/users/me/avatar", status_code=204)
async def delete_avatar(request: Request):
    user = await get_current_user(request)
    with Session(engine) as session:
        db_user = session.get(User, user.id)
        if db_user is None:
            raise HTTPException(status_code=404, detail="User not found")
        db_user.avatar = None
        db_user.avatar_mime = None
        session.commit()
    return Response(status_code=204)


# ── API Token endpoints (issue #1759) ────────────────────────────────────────
#
# Scoped read-only tokens let machine callers (e.g. viral-radar) read data
# from the web service via Authorization: Bearer <token>. Tokens are stored
# as SHA-256 hashes only; the plaintext is returned once at creation.
#
# See docs/api-tokens.md for creation/revocation runbook and Render env-var
# guidance.


class _APITokenCreateIn(BaseModel):
    label: Optional[str] = None  # human-readable name for the token


@app.post("/api/auth/tokens", status_code=201)
def create_api_token(body: _APITokenCreateIn, user: User = Depends(resolve_user)):
    """Create a new read-only API token for the authenticated user.

    Returns the plaintext token once. Store it securely — it cannot be
    retrieved again. Subsequent requests use the plaintext in an
    ``Authorization: Bearer <token>`` header.
    """
    import secrets as _secrets_mod
    from backend.models import APIToken

    raw = _secrets_mod.token_hex(32)  # 256 bits of entropy
    token_hash = hash_api_token(raw)
    with Session(engine) as db:
        tok = APIToken(
            user_id=user.id,
            token_hash=token_hash,
            scope="read",
            label=body.label or None,
        )
        db.add(tok)
        db.commit()
        db.refresh(tok)
        tok_id = str(tok.id)
    return JSONResponse(
        {
            "id": tok_id,
            "token": raw,
            "scope": "read",
            "label": body.label,
            "note": "Store this token securely — it will not be shown again.",
        },
        status_code=201,
    )


@app.get("/api/auth/tokens")
def list_api_tokens(user: User = Depends(resolve_user)):
    """List the authenticated user's non-revoked API tokens (no plaintext)."""
    from backend.models import APIToken

    with Session(engine) as db:
        tokens = (
            db.query(APIToken)
            .filter(APIToken.user_id == user.id, APIToken.revoked_at.is_(None))
            .order_by(APIToken.created_at.desc())
            .all()
        )
        return JSONResponse(
            [
                {
                    "id": str(t.id),
                    "scope": t.scope,
                    "label": t.label,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in tokens
            ]
        )


@app.delete("/api/auth/tokens/{token_id}", status_code=204)
def revoke_api_token(token_id: str, user: User = Depends(resolve_user)):
    """Revoke an API token by id.

    Soft-deletes (sets revoked_at) so the audit trail is preserved.
    Only the token's owner can revoke it.
    """
    import datetime as _dt
    from backend.models import APIToken

    try:
        tid = _uuid.UUID(token_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid token id")
    with Session(engine) as db:
        tok = db.query(APIToken).filter(
            APIToken.id == tid, APIToken.user_id == user.id
        ).first()
        if tok is None:
            raise HTTPException(status_code=404, detail="Token not found")
        if tok.revoked_at is not None:
            raise HTTPException(status_code=409, detail="Token already revoked")
        tok.revoked_at = _dt.datetime.now(_dt.timezone.utc)
        db.commit()
    return Response(status_code=204)


# ── Weight endpoints (AC-1 through AC-4) ─────────────────────────────────────

# ── Weight entries CRUD endpoints ─────────────────────────────────────────────

# Optional weekly bioimpedance reading. Bounds match the CHECK constraint on
# weight_entries.body_fat_pct so the API rejects with a field message rather
# than letting the DB raise an IntegrityError.
_BODY_FAT_PCT_MIN = 3
_BODY_FAT_PCT_MAX = 70


def _validate_body_fat_pct(value):
    """422 unless the reading is None or inside the stored range."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HTTPException(status_code=422, detail="body_fat_pct must be a number")
    if not (_BODY_FAT_PCT_MIN <= value <= _BODY_FAT_PCT_MAX):
        raise HTTPException(
            status_code=422,
            detail=f"body_fat_pct must be between {_BODY_FAT_PCT_MIN} and {_BODY_FAT_PCT_MAX}",
        )


def _recompute_weigh_in_autofill(user_id, entry_date) -> None:
    """Tick the weigh-in habit off a weight write — real autofill, no tap.

    Best-effort by design, exactly like the workout write paths: a habit that
    failed to recompute must never cost the athlete the weigh-in itself. The
    worker's ``POST /weight-entry`` does the same thing on the Discord path.
    """
    try:
        _recompute_autofill(user_id, _week_start_bangkok(entry_date))
    except Exception as exc:
        _logging.getLogger(__name__).warning(
            "weigh-in autofill recompute failed for user %s date %s: %s", user_id, entry_date, exc
        )


class WeightEntriesCreateIn(BaseModel):
    entry_date: str  # YYYY-MM-DD
    entry_time: Optional[str] = None  # HH:MM or HH:MM:SS
    weight_kg: float
    body_fat_pct: Optional[float] = None
    notes: Optional[str] = None


class WeightEntriesPatchIn(BaseModel):
    user_id: Optional[str] = None    # forbidden — 422 if present in model_fields_set
    entry_date: Optional[str] = None  # forbidden — 422 if present in model_fields_set
    weight_kg: Optional[float] = None
    body_fat_pct: Optional[float] = None
    entry_time: Optional[str] = None
    notes: Optional[str] = None


def _weight_entry_dict(e: WeightEntry) -> dict:
    return {
        "id": str(e.id),
        "user_id": str(e.user_id),
        "entry_date": str(e.entry_date),
        "entry_time": str(e.entry_time) if e.entry_time is not None else None,
        "weight_kg": float(e.weight_kg),
        "body_fat_pct": float(e.body_fat_pct) if e.body_fat_pct is not None else None,
        "notes": e.notes,
        "source": e.source,
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "updated_at": e.updated_at.isoformat() if e.updated_at else None,
    }


def _parse_entry_time(entry_time_str: str):
    """Parse HH:MM or HH:MM:SS string to datetime.time; raises HTTPException on bad format."""
    from datetime import time as _time
    try:
        parts = entry_time_str.split(":")
        if len(parts) == 2:
            return _time(int(parts[0]), int(parts[1]))
        elif len(parts) == 3:
            return _time(int(parts[0]), int(parts[1]), int(parts[2]))
    except (ValueError, AttributeError):
        pass
    raise HTTPException(status_code=422, detail="Invalid entry_time; use HH:MM or HH:MM:SS")


@app.post("/api/weight-entries", status_code=201)
def create_weight_entry(body: WeightEntriesCreateIn, user: User = Depends(require_write)):
    uid = user.id

    if not (20 <= body.weight_kg <= 300):
        raise HTTPException(status_code=422, detail="weight_kg must be between 20 and 300")
    _validate_body_fat_pct(body.body_fat_pct)
    if body.notes is not None and len(body.notes) > 500:
        raise HTTPException(status_code=422, detail="notes must not exceed 500 characters")

    try:
        entry_date = _date.fromisoformat(body.entry_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid entry_date; use YYYY-MM-DD")
    if entry_date > _today_bkk() + _timedelta(days=1):
        raise HTTPException(status_code=422, detail="entry_date cannot be more than 1 day in the future")

    entry_time = _parse_entry_time(body.entry_time) if body.entry_time is not None else None

    with Session(engine) as session:
        entry = WeightEntry(
            user_id=uid,
            entry_date=entry_date,
            entry_time=entry_time,
            weight_kg=body.weight_kg,
            body_fat_pct=body.body_fat_pct,
            notes=body.notes,
            source="manual",
        )
        session.add(entry)
        try:
            session.commit()
        except sa_exc.IntegrityError:
            session.rollback()
            q = session.query(WeightEntry).filter(
                WeightEntry.user_id == uid,
                WeightEntry.entry_date == entry_date,
            )
            if entry_time is None:
                q = q.filter(WeightEntry.entry_time.is_(None))
            else:
                q = q.filter(WeightEntry.entry_time == entry_time)
            existing = q.first()
            return JSONResponse(
                status_code=409,
                content={
                    "error_code": "duplicate",
                    "existing_id": str(existing.id) if existing else None,
                },
            )
        session.refresh(entry)
        payload = _weight_entry_dict(entry)

    _recompute_weigh_in_autofill(uid, entry_date)
    return JSONResponse(status_code=201, content=payload)


@app.get("/api/weight-entries")
def list_weight_entries(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    uid = user.id

    today = _today_bkk()
    if from_date is None and to_date is None:
        from_d = today - _timedelta(days=89)
        to_d = today
    else:
        try:
            from_d = _date.fromisoformat(from_date) if from_date else today - _timedelta(days=89)
            to_d = _date.fromisoformat(to_date) if to_date else today
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid date format; use YYYY-MM-DD")

    if from_d > to_d:
        raise HTTPException(status_code=422, detail="from must not be after to")
    days_in_range = (to_d - from_d).days + 1
    if days_in_range > 365:
        raise HTTPException(status_code=422, detail="Date range cannot exceed 365 days")

    from sqlalchemy import nullslast
    with Session(engine) as session:
        rows = (
            session.query(WeightEntry)
            .filter(
                WeightEntry.user_id == uid,
                WeightEntry.entry_date >= from_d,
                WeightEntry.entry_date <= to_d,
            )
            .order_by(WeightEntry.entry_date.desc(), nullslast(WeightEntry.entry_time.desc()))
            .all()
        )

        entries = [_weight_entry_dict(r) for r in rows]
        count = len(entries)

        if count > 0:
            unique_dates = {r.entry_date for r in rows}
            weights = [float(r.weight_kg) for r in rows]
            first_date = str(min(unique_dates))
            last_date = str(max(unique_dates))
            min_kg = min(weights)
            max_kg = max(weights)
            avg_kg = round(sum(weights) / count, 4)
            days_logged_pct = round(len(unique_dates) / days_in_range * 100, 2)
        else:
            first_date = last_date = None
            min_kg = max_kg = avg_kg = None
            days_logged_pct = 0.0

        summary = {
            "first_date": first_date,
            "last_date": last_date,
            "min_kg": min_kg,
            "max_kg": max_kg,
            "avg_kg": avg_kg,
            "entries_logged": count,
            "days_in_range": days_in_range,
            "days_logged_pct": days_logged_pct,
        }

        # Weight-tracking state, so the app can say "paused" as plainly as the
        # Discord nudge does. tracking_state's docstring claimed four consumers
        # including "the weight card (copy)"; in reality only the worker nudge
        # and coach_export read it, so an athlete who uses the app rather than
        # replying in Discord had NO way to learn tracking had paused — the
        # "app gets quieter, not louder" reassurance was invisible (#1608).
        #
        # Best-effort: a state we could not compute must never cost the athlete
        # their weight history.
        tracking = None
        try:
            from backend.services.tracking_state import state_for_user

            tracking = state_for_user(session, uid, today)
        except Exception:
            _logging.getLogger(__name__).warning(
                "tracking state unavailable for user %s", uid, exc_info=True
            )

        return JSONResponse({
            "entries": entries,
            "count": count,
            "summary": summary,
            "tracking": tracking,
        })


class WeightEntryByDateIn(BaseModel):
    entry_date: str  # YYYY-MM-DD
    weight_kg: float
    body_fat_pct: Optional[float] = None
    notes: Optional[str] = None


@app.put("/api/weight-entries/by-date")
def upsert_weight_entry_by_date(body: WeightEntryByDateIn, user: User = Depends(resolve_user)):
    """Upsert a daily bodyweight entry for a given date (atomic).

    Uses INSERT ... ON CONFLICT DO UPDATE against the partial unique index
    ix_weight_entries_user_date_null_time so concurrent requests are handled
    safely by the DB with no SELECT-then-INSERT race window.
    """
    uid = user.id

    if not (20 <= body.weight_kg <= 300):
        raise HTTPException(status_code=422, detail="weight_kg must be between 20 and 300")
    _validate_body_fat_pct(body.body_fat_pct)
    if body.notes is not None and len(body.notes) > 500:
        raise HTTPException(status_code=422, detail="notes must not exceed 500 characters")

    try:
        entry_date = _date.fromisoformat(body.entry_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid entry_date; use YYYY-MM-DD")
    if entry_date > _today_bkk() + _timedelta(days=1):
        raise HTTPException(status_code=422, detail="entry_date cannot be more than 1 day in the future")

    conflict_updates = {
        "weight_kg": body.weight_kg,
        "updated_at": _datetime.now(_timezone.utc),
    }
    if body.notes is not None:
        conflict_updates["notes"] = body.notes
    # Omitted on an upsert means "leave the existing reading alone" — a plain
    # re-weigh must not silently wipe the week's bioimpedance number.
    if body.body_fat_pct is not None:
        conflict_updates["body_fat_pct"] = body.body_fat_pct

    with Session(engine) as session:
        stmt = (
            _pg_insert(WeightEntry)
            .values(
                user_id=uid,
                entry_date=entry_date,
                entry_time=None,
                weight_kg=body.weight_kg,
                body_fat_pct=body.body_fat_pct,
                notes=body.notes,
                source="manual",
            )
            .on_conflict_do_update(
                index_elements=["user_id", "entry_date"],
                index_where=WeightEntry.entry_time.is_(None),
                set_=conflict_updates,
            )
            .returning(WeightEntry.__table__.c.id)
        )
        row_id = session.execute(stmt).scalar_one()
        session.commit()
        entry = session.get(WeightEntry, row_id)
        payload = _weight_entry_dict(entry)

    _recompute_weigh_in_autofill(uid, entry_date)
    return JSONResponse(payload)


@app.patch("/api/weight-entries/{entry_id}")
def patch_weight_entry(entry_id: str, body: WeightEntriesPatchIn, user: User = Depends(resolve_user)):
    if "user_id" in body.model_fields_set or "entry_date" in body.model_fields_set:
        raise HTTPException(status_code=422, detail="user_id and entry_date cannot be changed")

    try:
        eid = _uuid.UUID(entry_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid entry_id")

    with Session(engine) as session:
        entry = session.get(WeightEntry, eid)
        if entry is None or entry.user_id != user.id:
            raise HTTPException(status_code=404, detail="Entry not found")

        if "weight_kg" in body.model_fields_set and body.weight_kg is not None:
            if not (20 <= body.weight_kg <= 300):
                raise HTTPException(status_code=422, detail="weight_kg must be between 20 and 300")
            entry.weight_kg = body.weight_kg

        if "body_fat_pct" in body.model_fields_set:
            # Explicit null clears the reading; a bad number is a 422, never a
            # DB-level IntegrityError.
            _validate_body_fat_pct(body.body_fat_pct)
            entry.body_fat_pct = body.body_fat_pct

        if "notes" in body.model_fields_set:
            if body.notes is not None and len(body.notes) > 500:
                raise HTTPException(status_code=422, detail="notes must not exceed 500 characters")
            entry.notes = body.notes

        if "entry_time" in body.model_fields_set:
            entry.entry_time = _parse_entry_time(body.entry_time) if body.entry_time is not None else None

        entry.updated_at = _datetime.now(_timezone.utc)

        try:
            session.commit()
        except sa_exc.IntegrityError:
            session.rollback()
            return JSONResponse(status_code=409, content={"error": "Duplicate entry for this user/date/time"})

        session.refresh(entry)
        return JSONResponse(_weight_entry_dict(entry))


@app.delete("/api/weight-entries/{entry_id}")
def delete_weight_entry(entry_id: str, user: User = Depends(resolve_user)):
    try:
        eid = _uuid.UUID(entry_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid entry_id")

    with Session(engine) as session:
        entry = session.get(WeightEntry, eid)
        if entry is None or entry.user_id != user.id:
            raise HTTPException(status_code=404, detail="Entry not found")
        deleted_date = entry.entry_date
        session.delete(entry)
        session.commit()

    # Deleting the day's only weigh-in must untick the habit too, or the grid
    # keeps claiming a number that no longer exists.
    _recompute_weigh_in_autofill(user.id, deleted_date)
    return JSONResponse({"deleted": True})


# ── Weight target endpoints ───────────────────────────────────────────────────

_WEIGHT_TARGET_PHASE_VALUES = frozenset({"cut", "bulk", "maintain"})


class WeightTargetCreateIn(BaseModel):
    start_weight_kg: float
    start_date: str        # YYYY-MM-DD
    target_weight_kg: float
    target_date: str       # YYYY-MM-DD
    notes: Optional[str] = None
    # Folded in from the retired weight_plans table (#1604). phase is
    # informational; target_rate_kg_per_week is an optional EXPLICIT rate
    # override — most goals leave it unset and let consumers derive the
    # implied rate from start/target weight and date instead.
    phase: Optional[str] = None                       # "cut" | "bulk" | "maintain"
    target_rate_kg_per_week: Optional[float] = None    # negative = losing weight


class WeightTargetPatchIn(BaseModel):
    start_weight_kg: Optional[float] = None   # forbidden — 422 if present
    start_date: Optional[str] = None          # forbidden — 422 if present
    target_weight_kg: Optional[float] = None
    target_date: Optional[str] = None
    notes: Optional[str] = None
    phase: Optional[str] = None
    target_rate_kg_per_week: Optional[float] = None


class WeightTargetEndIn(BaseModel):
    status: str   # "achieved" | "abandoned"


def _weight_target_dict(t: WeightTarget) -> dict:
    return {
        "id": str(t.id),
        "user_id": str(t.user_id),
        "start_weight_kg": float(t.start_weight_kg),
        "start_date": str(t.start_date),
        "target_weight_kg": float(t.target_weight_kg),
        "target_date": str(t.target_date),
        "status": t.status,
        "notes": t.notes,
        "phase": t.phase,
        "target_rate_kg_per_week": (
            float(t.target_rate_kg_per_week) if t.target_rate_kg_per_week is not None else None
        ),
        "end_weight_kg": float(t.end_weight_kg) if t.end_weight_kg is not None else None,
        "ended_at": t.ended_at.isoformat() if t.ended_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


def _compute_weight_target_active(t: WeightTarget, session) -> dict:
    """Return _weight_target_dict augmented with computed fields for the active target view."""
    base = _weight_target_dict(t)

    today = _today_bkk()
    target_date = t.target_date if isinstance(t.target_date, _date) else _date.fromisoformat(str(t.target_date))

    days_remaining = (target_date - today).days
    total_kg = float(t.start_weight_kg) - float(t.target_weight_kg)

    # Current weight basis: use the same value the gap calc and the YOU stat use
    # (7-day average by entry_date, latest within 14 days otherwise). The earlier
    # `created_at >= t.created_at` filter wrongly excluded weigh-ins logged before
    # the target was set, falling back to start_weight and reporting 0% progress.
    gap_data = _compute_weight_gap(t, session, today)
    current_basis_kg = gap_data.get("current_basis_kg")
    current_avg_kg = current_basis_kg
    current_weight = current_basis_kg if current_basis_kg is not None else float(t.start_weight_kg)

    kg_lost = float(t.start_weight_kg) - current_weight
    kg_to_go = current_weight - float(t.target_weight_kg)

    if total_kg != 0:
        progress_pct = round(min(max(kg_lost / total_kg * 100, 0), 100), 2)
    else:
        progress_pct = 100.0

    weeks_remaining = days_remaining / 7.0
    required_pace = round(kg_to_go / weeks_remaining, 4) if weeks_remaining > 0 else None

    # Current pace over the last 14 days of weigh-ins logged since the target was
    # created. Delegates to weight_plan.compute_current_pace_kg_per_week, which
    # was written specifically to mirror the copy that used to live here so the
    # worker read-API could report the same number — its docstring says exactly
    # that. main.py never called it and kept its own copy, so the claimed parity
    # was enforced by a comment and nothing else (#1601). The two bodies were
    # verified equivalent before this replaced one with the other.
    from backend.services.weight_plan import compute_current_pace_kg_per_week

    current_pace = compute_current_pace_kg_per_week(t, session, today)
    projected_end_date = None

    if current_pace is not None and current_pace > 0 and kg_to_go > 0:
        weeks_to_go = kg_to_go / current_pace
        projected_end_date = (today + _timedelta(weeks=weeks_to_go)).isoformat()

    status_label = _compute_status_label(t, current_avg_kg, today)

    milestones = _generate_weight_milestones(t, today)
    hit_date = _project_hit_date(t, session, today)

    base.update({
        "progress_pct": progress_pct,
        "kg_to_go": round(kg_to_go, 2),
        "days_remaining": days_remaining,
        "required_pace_kg_per_week": required_pace,
        "current_pace_kg_per_week": current_pace,
        "projected_end_date": projected_end_date,
        "status_label": status_label,
        "plan_today_kg": gap_data["plan_today_kg"],
        "gap_kg": gap_data["gap_kg"],
        "gap_direction": gap_data["gap_direction"],
        "gap_basis": gap_data["basis"],
        "projected_hit_date": hit_date.isoformat() if hit_date is not None else None,
        "milestones": milestones,
    })
    return base


def _weight_target_history_dict(t: WeightTarget) -> dict:
    """Return _weight_target_dict augmented with history computed fields."""
    base = _weight_target_dict(t)
    start_date = t.start_date if isinstance(t.start_date, _date) else _date.fromisoformat(str(t.start_date))

    achieved_weight_kg = float(t.end_weight_kg) if t.end_weight_kg is not None else None
    total_kg = float(t.start_weight_kg) - float(t.target_weight_kg)
    if achieved_weight_kg is not None and total_kg != 0:
        achieved_kg = float(t.start_weight_kg) - achieved_weight_kg
        achieved_pct = round(min(achieved_kg / total_kg * 100, 100), 2)
    else:
        achieved_pct = None

    if t.ended_at:
        ended_date = t.ended_at.date() if hasattr(t.ended_at, "date") else t.ended_at
        duration_days = (ended_date - start_date).days
    else:
        duration_days = None

    base.update({
        "achieved_weight_kg": achieved_weight_kg,
        "achieved_pct": achieved_pct,
        "duration_days": duration_days,
    })
    return base


@app.post("/api/weight-targets", status_code=201)
def create_weight_target(body: WeightTargetCreateIn, user: User = Depends(resolve_user)):
    uid = user.id

    if not (20 <= body.start_weight_kg <= 300):
        raise HTTPException(status_code=422, detail="start_weight_kg must be between 20 and 300")
    if not (20 <= body.target_weight_kg <= 300):
        raise HTTPException(status_code=422, detail="target_weight_kg must be between 20 and 300")
    if body.phase is not None and body.phase not in _WEIGHT_TARGET_PHASE_VALUES:
        raise HTTPException(
            status_code=422,
            detail=f"phase must be one of {sorted(_WEIGHT_TARGET_PHASE_VALUES)}",
        )
    if body.target_rate_kg_per_week is not None and body.target_rate_kg_per_week == 0:
        raise HTTPException(status_code=422, detail="target_rate_kg_per_week must be non-zero")

    try:
        start_date = _date.fromisoformat(body.start_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid start_date; use YYYY-MM-DD")
    if start_date > _today_bkk():
        raise HTTPException(status_code=422, detail="start_date cannot be in the future")

    try:
        target_date = _date.fromisoformat(body.target_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid target_date; use YYYY-MM-DD")
    if target_date <= start_date:
        raise HTTPException(status_code=422, detail="target_date must be after start_date")
    max_target = start_date.replace(year=start_date.year + 5)
    if target_date > max_target:
        raise HTTPException(status_code=422, detail="target_date cannot be more than 5 years after start_date")

    with Session(engine) as session:
        existing_active = (
            session.query(WeightTarget)
            .filter(WeightTarget.user_id == uid, WeightTarget.status == "active")
            .first()
        )
        if existing_active is not None:
            return JSONResponse(
                status_code=409,
                content={
                    "error_code": "active_target_exists",
                    "active_id": str(existing_active.id),
                    "message": "End or replace the active target first",
                },
            )

        target = WeightTarget(
            user_id=uid,
            start_weight_kg=body.start_weight_kg,
            start_date=start_date,
            target_weight_kg=body.target_weight_kg,
            target_date=target_date,
            notes=body.notes,
            status="active",
            phase=body.phase or "cut",
            target_rate_kg_per_week=body.target_rate_kg_per_week,
        )
        session.add(target)
        try:
            session.commit()
        except sa_exc.IntegrityError:
            session.rollback()
            existing = (
                session.query(WeightTarget)
                .filter(WeightTarget.user_id == uid, WeightTarget.status == "active")
                .first()
            )
            return JSONResponse(
                status_code=409,
                content={
                    "error_code": "active_target_exists",
                    "active_id": str(existing.id) if existing else None,
                    "message": "End or replace the active target first",
                },
            )
        session.refresh(target)
        return JSONResponse(status_code=201, content=_weight_target_dict(target))


@app.get("/api/weight-targets/active")
def get_active_weight_target(user: User = Depends(resolve_user)):
    uid = user.id
    with Session(engine) as session:
        target = (
            session.query(WeightTarget)
            .filter(WeightTarget.user_id == uid, WeightTarget.status == "active")
            .first()
        )
        if target is None:
            return JSONResponse({"target": None})

        return JSONResponse({"target": _compute_weight_target_active(target, session)})


@app.get("/api/weight-targets/arrival-projection")
def get_weight_target_arrival_projection(user: User = Depends(resolve_user)):
    """Return projected arrival date and rate for the user's active weight plan and goal."""
    with Session(engine) as session:
        result = _resolve_arrival_projection(user.id, session)
    return JSONResponse(result)


@app.get("/api/weight-targets/history")
def get_weight_target_history(
    status: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    uid = user.id
    with Session(engine) as session:
        q = session.query(WeightTarget).filter(
            WeightTarget.user_id == uid,
            WeightTarget.status != "active",
        )
        if status is not None:
            q = q.filter(WeightTarget.status == status)
        targets = q.order_by(WeightTarget.ended_at.desc()).all()

        return JSONResponse({"targets": [_weight_target_history_dict(t) for t in targets]})


@app.get("/api/weight-targets/history-summary")
def get_weight_target_history_summary(user: User = Depends(resolve_user)):
    """All-time stats, past attempts comparison, completed target rows, and total entry count."""
    uid = user.id
    with Session(engine) as session:

        completed_targets = (
            session.query(WeightTarget)
            .filter(WeightTarget.user_id == uid, WeightTarget.status != "active")
            .order_by(WeightTarget.ended_at.desc())
            .all()
        )

        active_target = (
            session.query(WeightTarget)
            .filter(WeightTarget.user_id == uid, WeightTarget.status == "active")
            .first()
        )

        total_entries = (
            session.query(func.count(WeightEntry.id))
            .filter(WeightEntry.user_id == uid)
            .scalar()
        ) or 0

        achieved = [t for t in completed_targets if t.status == "achieved"]
        all_count = len(completed_targets)
        achieved_count = len(achieved)
        success_pct = round(achieved_count / all_count * 100, 1) if all_count > 0 else 0.0

        total_kg_lost = 0.0
        for t in completed_targets:
            if t.end_weight_kg is not None:
                lost = float(t.start_weight_kg) - float(t.end_weight_kg)
                if lost > 0:
                    total_kg_lost += lost
        total_kg_lost = round(total_kg_lost, 2)

        avg_pace_kg_per_week = None
        paces = []
        for t in achieved:
            if t.end_weight_kg is not None and t.ended_at is not None:
                s_date = t.start_date if isinstance(t.start_date, _date) else _date.fromisoformat(str(t.start_date))
                e_date = t.ended_at.date() if hasattr(t.ended_at, "date") else t.ended_at
                days = (e_date - s_date).days
                if days > 0:
                    kg_lost = float(t.start_weight_kg) - float(t.end_weight_kg)
                    paces.append(kg_lost / (days / 7))
        if paces:
            avg_pace_kg_per_week = round(sum(paces) / len(paces), 2)

        current_day_count = None
        if active_target:
            s_date = active_target.start_date if isinstance(active_target.start_date, _date) else _date.fromisoformat(str(active_target.start_date))
            current_day_count = (_today_bkk() - s_date).days + 1

        past_attempts = []
        for t in achieved:
            if t.end_weight_kg is not None and t.ended_at is not None:
                s_date = t.start_date if isinstance(t.start_date, _date) else _date.fromisoformat(str(t.start_date))
                e_date = t.ended_at.date() if hasattr(t.ended_at, "date") else t.ended_at
                days = (e_date - s_date).days
                kg_lost = float(t.start_weight_kg) - float(t.end_weight_kg)
                pace = round(kg_lost / (days / 7), 2) if days > 0 else None
                past_attempts.append({
                    "day_count": days,
                    "kg_lost": round(kg_lost, 2),
                    "pace_kg_per_week": pace,
                })

        target_rows = []
        for t in completed_targets:
            s_date = t.start_date if isinstance(t.start_date, _date) else _date.fromisoformat(str(t.start_date))
            result_weight = float(t.end_weight_kg) if t.end_weight_kg is not None else None
            delta_kg = round(result_weight - float(t.start_weight_kg), 2) if result_weight is not None else None
            if t.ended_at:
                e_date = t.ended_at.date() if hasattr(t.ended_at, "date") else t.ended_at
                days = (e_date - s_date).days
                end_date_str = str(e_date)
            else:
                days = None
                end_date_str = None
            target_rows.append({
                "id": str(t.id),
                "status": t.status,
                "start_weight_kg": float(t.start_weight_kg),
                "target_weight_kg": float(t.target_weight_kg),
                "start_date": str(s_date),
                "end_date": end_date_str,
                "days": days,
                "result_weight_kg": result_weight,
                "delta_kg": delta_kg,
            })

        # "Targets set" is the total ever created — include the active one, else a
        # user with only a current (unfinished) target sees 0 and it looks broken.
        # success_pct / achieved stay relative to FINISHED targets only.
        targets_set = all_count + (1 if active_target else 0)

        return JSONResponse({
            "stats": {
                "targets_set": targets_set,
                "targets_achieved": achieved_count,
                "success_pct": success_pct,
                "total_kg_lost": total_kg_lost,
                "avg_pace_kg_per_week": avg_pace_kg_per_week,
                "current_day_count": current_day_count,
            },
            "past_attempts": past_attempts,
            "targets": target_rows,
            "total_entries": total_entries,
        })


@app.patch("/api/weight-targets/{target_id}")
def patch_weight_target(target_id: str, body: WeightTargetPatchIn, user: User = Depends(resolve_user)):
    if "start_weight_kg" in body.model_fields_set or "start_date" in body.model_fields_set:
        raise HTTPException(status_code=422, detail="start_weight_kg and start_date cannot be changed")

    try:
        tid = _uuid.UUID(target_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid target_id")

    with Session(engine) as session:
        target = session.get(WeightTarget, tid)
        if target is None or target.user_id != user.id:
            raise HTTPException(status_code=404, detail="Target not found")
        if target.status != "active":
            raise HTTPException(status_code=422, detail="Only active targets can be edited")

        if "target_weight_kg" in body.model_fields_set and body.target_weight_kg is not None:
            if not (20 <= body.target_weight_kg <= 300):
                raise HTTPException(status_code=422, detail="target_weight_kg must be between 20 and 300")
            target.target_weight_kg = body.target_weight_kg

        if "target_date" in body.model_fields_set and body.target_date is not None:
            try:
                target.target_date = _date.fromisoformat(body.target_date)
            except ValueError:
                raise HTTPException(status_code=422, detail="Invalid target_date; use YYYY-MM-DD")

        if "notes" in body.model_fields_set:
            target.notes = body.notes

        if "phase" in body.model_fields_set and body.phase is not None:
            if body.phase not in _WEIGHT_TARGET_PHASE_VALUES:
                raise HTTPException(
                    status_code=422,
                    detail=f"phase must be one of {sorted(_WEIGHT_TARGET_PHASE_VALUES)}",
                )
            target.phase = body.phase

        if "target_rate_kg_per_week" in body.model_fields_set:
            if body.target_rate_kg_per_week is not None and body.target_rate_kg_per_week == 0:
                raise HTTPException(status_code=422, detail="target_rate_kg_per_week must be non-zero")
            target.target_rate_kg_per_week = body.target_rate_kg_per_week

        target.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(target)
        return JSONResponse(_weight_target_dict(target))


@app.post("/api/weight-targets/{target_id}/end")
def end_weight_target(target_id: str, body: WeightTargetEndIn, user: User = Depends(resolve_user)):
    if body.status not in ("achieved", "abandoned"):
        raise HTTPException(status_code=422, detail="status must be 'achieved' or 'abandoned'")

    try:
        tid = _uuid.UUID(target_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid target_id")

    with Session(engine) as session:
        target = session.get(WeightTarget, tid)
        if target is None or target.user_id != user.id:
            raise HTTPException(status_code=404, detail="Target not found")
        if target.status != "active":
            raise HTTPException(status_code=422, detail="Only active targets can be ended")

        cutoff = _today_bkk() - _timedelta(days=7)
        recent_weight = (
            session.query(WeightEntry)
            .filter(
                WeightEntry.user_id == target.user_id,
                WeightEntry.entry_date >= cutoff,
            )
            .order_by(WeightEntry.entry_date.desc(), WeightEntry.created_at.desc())
            .first()
        )
        if recent_weight is None:
            raise HTTPException(
                status_code=422,
                detail="Log a recent weight before ending the target",
            )

        target.status = body.status
        target.end_weight_kg = recent_weight.weight_kg
        target.ended_at = _datetime.now(_timezone.utc)
        target.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(target)
        return JSONResponse(_weight_target_dict(target))


# ── Weight target what-if simulation ──────────────────────────────────────────

class WeightTargetWhatIfIn(BaseModel):
    assumed_rate: float


@app.post("/api/weight-targets/{goal_id}/what-if")
def weight_target_what_if(goal_id: str, body: WeightTargetWhatIfIn, user: User = Depends(resolve_user)):
    import math as _math
    from backend.services.weight_what_if import simulate_what_if as _simulate_what_if

    try:
        gid = _uuid.UUID(goal_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid goal_id")

    with Session(engine) as session:
        goal = session.get(WeightTarget, gid)
        if goal is None or goal.user_id != user.id or goal.status != "active":
            raise HTTPException(status_code=404, detail="No active goal found for the given goal_id")

        assumed_rate = body.assumed_rate

        if not _math.isfinite(assumed_rate):
            raise HTTPException(status_code=422, detail="assumed_rate must be a finite number")
        if assumed_rate == 0:
            raise HTTPException(status_code=422, detail="assumed_rate must be non-zero; a zero rate would never reach the goal")

        # Direction validation: rate must progress toward the target
        total_kg_signed = float(goal.target_weight_kg) - float(goal.start_weight_kg)
        if total_kg_signed == 0:
            raise HTTPException(status_code=422, detail="Goal has no direction (start and target weights are identical)")
        required_positive = total_kg_signed > 0
        if required_positive and assumed_rate < 0:
            raise HTTPException(
                status_code=422,
                detail="assumed_rate direction is invalid: goal requires a positive rate (weight gain) but a negative rate was provided",
            )
        if not required_positive and assumed_rate > 0:
            raise HTTPException(
                status_code=422,
                detail="assumed_rate direction is invalid: goal requires a negative rate (weight loss) but a positive rate was provided",
            )

        # Magnitude validation: cap at 10× implied goal rate or 20 kg/week hard cap
        total_weeks = max(1.0, abs((goal.target_date - goal.start_date).days) / 7.0)
        implied_rate = abs(total_kg_signed) / total_weeks
        magnitude_cap = min(implied_rate * 10, 20.0)
        if abs(assumed_rate) > magnitude_cap:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"assumed_rate magnitude ({abs(assumed_rate):.4g} kg/week) exceeds the allowed bound "
                    f"({magnitude_cap:.4g} kg/week); provide a more realistic rate"
                ),
            )

        # Fetch the most recent weight entry to anchor the simulation
        today = _today_bkk()
        latest_entry = (
            session.query(WeightEntry)
            .filter(WeightEntry.user_id == user.id, WeightEntry.entry_date <= today)
            .order_by(WeightEntry.entry_date.desc())
            .first()
        )
        if latest_entry is None:
            raise HTTPException(status_code=422, detail="No weight entries available to anchor the simulation; log a weight first")

        actual_trend = {today: float(latest_entry.weight_kg)}
        goal_weight_kg = float(goal.target_weight_kg)

    # All DB work is done — no further DB access below this line
    result = _simulate_what_if(
        actual_trend=actual_trend,
        goal_weight_kg=goal_weight_kg,
        assumed_rate_kg_per_week=assumed_rate,
        today=today,
    )

    if not result.get("projected_line"):
        reason = result.get("reason", "Simulation could not be completed")
        raise HTTPException(status_code=422, detail=reason)

    simulated_line = [
        {"date": str(pt["date"]), "weight": pt["weight"]}
        for pt in result["projected_line"]
    ]
    arrival_date = str(result["arrival_date"]) if result["arrival_date"] else None

    return JSONResponse({"simulated_line": simulated_line, "arrival_date": arrival_date})


# ── Training plan endpoints (issue #1101) ──────────────────────────────────────

class TrainingPlanCreateIn(BaseModel):
    name: str
    ramp_rate: Optional[float] = None
    taper_start: Optional[float] = None
    taper_length: Optional[float] = None
    taper_shape: Optional[str] = None


class TrainingPlanPatchIn(BaseModel):
    name: Optional[str] = None
    ramp_rate: Optional[float] = None
    taper_start: Optional[float] = None
    taper_length: Optional[float] = None
    taper_shape: Optional[str] = None


def _training_plan_dict(p: TrainingPlan) -> dict:
    return {
        "id": str(p.id),
        "user_id": str(p.user_id),
        "name": p.name,
        "ramp_rate": float(p.ramp_rate) if p.ramp_rate is not None else None,
        "taper_start": float(p.taper_start) if p.taper_start is not None else None,
        "taper_length": float(p.taper_length) if p.taper_length is not None else None,
        "taper_shape": p.taper_shape,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _validate_taper_shape(taper_shape: Optional[str]) -> None:
    if taper_shape is not None and taper_shape not in TAPER_SHAPE_VALUES:
        raise HTTPException(
            status_code=422,
            detail=f"taper_shape must be one of {list(TAPER_SHAPE_VALUES)} or null",
        )


def _validate_ramp_rate(ramp_rate: Optional[float]) -> None:
    if ramp_rate is not None and ramp_rate < 0:
        raise HTTPException(status_code=422, detail="ramp_rate must be >= 0")


def _validate_taper_length(taper_length: Optional[float]) -> None:
    if taper_length is not None and taper_length < 0:
        raise HTTPException(status_code=422, detail="taper_length must be >= 0")


@app.get("/api/plans")
def list_training_plans(user: User = Depends(resolve_user)):
    with Session(engine) as session:
        plans = session.query(TrainingPlan).filter(TrainingPlan.user_id == user.id).all()
        return JSONResponse([_training_plan_dict(p) for p in plans])


@app.post("/api/plans", status_code=201)
def create_training_plan(body: TrainingPlanCreateIn, user: User = Depends(resolve_user)):
    _validate_taper_shape(body.taper_shape)
    _validate_ramp_rate(body.ramp_rate)
    _validate_taper_length(body.taper_length)
    with Session(engine) as session:
        plan = TrainingPlan(
            user_id=user.id,
            name=body.name,
            ramp_rate=body.ramp_rate,
            taper_start=body.taper_start,
            taper_length=body.taper_length,
            taper_shape=body.taper_shape,
        )
        session.add(plan)
        session.commit()
        session.refresh(plan)
        return JSONResponse(status_code=201, content=_training_plan_dict(plan))


@app.get("/api/plans/{plan_id}")
def get_training_plan(plan_id: str, user: User = Depends(resolve_user)):
    try:
        pid = _uuid.UUID(plan_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid plan_id")
    with Session(engine) as session:
        plan = session.get(TrainingPlan, pid)
        if plan is None:
            raise HTTPException(status_code=404, detail="Training plan not found")
        if plan.user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        return JSONResponse(_training_plan_dict(plan))


@app.patch("/api/plans/{plan_id}")
def patch_training_plan(plan_id: str, body: TrainingPlanPatchIn, user: User = Depends(resolve_user)):
    try:
        pid = _uuid.UUID(plan_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid plan_id")
    _validate_taper_shape(body.taper_shape)
    _validate_ramp_rate(body.ramp_rate)
    _validate_taper_length(body.taper_length)
    with Session(engine) as session:
        plan = session.get(TrainingPlan, pid)
        if plan is None:
            raise HTTPException(status_code=404, detail="Training plan not found")
        if plan.user_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied")
        if body.name is not None:
            plan.name = body.name
        if body.ramp_rate is not None:
            plan.ramp_rate = body.ramp_rate
        if body.taper_start is not None:
            plan.taper_start = body.taper_start
        if body.taper_length is not None:
            plan.taper_length = body.taper_length
        if body.taper_shape is not None:
            plan.taper_shape = body.taper_shape
        session.commit()
        session.refresh(plan)
        return JSONResponse(_training_plan_dict(plan))


# ── Body-modifier guardrail endpoint (issue #1161) ────────────────────────────

@app.get("/api/body-modifier/guardrail")
def get_body_modifier_guardrail(user: User = Depends(resolve_user)):
    """Return the body-modifier guardrail warning state for the authenticated user.

    Warns when weight-loss velocity is excessive or energy availability (EA) falls
    into the penalty region.  The result is framed as a performance/health risk
    and auto-clears when both conditions return to safe bounds.

    Response keys:
      guardrail_state   — "warn" or "ok"
      guardrail_message — plain-English risk message (empty string when "ok")
      in_penalty_loss   — True when loss rate exceeds the penalty-zone threshold
      in_penalty_ea     — True when EA proxy is below the penalty-region boundary
    """
    result = get_body_modifier_guardrail_for_user(user.id)
    return JSONResponse(result)


# ── Weight chart endpoint ──────────────────────────────────────────────────────

def _advance_one_month(d: _date) -> _date:
    """Return same day-of-month in the next calendar month, clamped to month end."""
    month = d.month + 1
    year = d.year
    if month > 12:
        month = 1
        year += 1
    if month == 12:
        last_day = (_date(year + 1, 1, 1) - _timedelta(days=1)).day
    else:
        last_day = (_date(year, month + 1, 1) - _timedelta(days=1)).day
    return _date(year, month, min(d.day, last_day))


@app.get("/api/weight-chart")
def get_weight_chart(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    include_target: bool = Query(default=True),
    range_token: Optional[str] = Query(default=None, alias="range"),
    include_future_zone: bool = Query(default=False),
    user: User = Depends(resolve_user),
):
    uid = user.id

    # Day offsets for each range token use (N-1) so that both from_d and to_d
    # are included in the range (inclusive semantics): e.g. "7D" spans 7 days
    # from (today - 6) through today inclusive.  "ALL" is omitted because its
    # from_d is resolved dynamically from the earliest entry date.
    RANGE_OFFSETS = {
        "7D": 6,    # 7 days inclusive
        "30D": 29,  # 30 days inclusive
        "90D": 89,  # 90 days inclusive
        "6M": 183,  # ~6 calendar months inclusive
        "1Y": 364,  # 365 days inclusive
    }
    _VALID_RANGE_TOKENS = {*RANGE_OFFSETS, "ALL"}
    today = _today_bkk()
    if range_token is not None:
        if range_token not in _VALID_RANGE_TOKENS:
            raise HTTPException(
                status_code=422,
                detail=f"range must be one of: {', '.join(sorted(_VALID_RANGE_TOKENS))}",
            )
        to_d = today
        if range_token in RANGE_OFFSETS:
            from_d = today - _timedelta(days=RANGE_OFFSETS[range_token])
        else:  # ALL — from_d resolved inside session after earliest-entry lookup
            from_d = None
    elif from_date is None and to_date is None:
        from_d = today - _timedelta(days=89)
        to_d = today
    else:
        try:
            from_d = _date.fromisoformat(from_date) if from_date else today - _timedelta(days=89)
            to_d = _date.fromisoformat(to_date) if to_date else today
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid date format; use YYYY-MM-DD")

    # 365-day cap applies only for explicit from/to params; range tokens have predefined lengths
    if range_token is None and (to_d - from_d).days > 365:
        raise HTTPException(status_code=422, detail="Date range cannot exceed 365 days")

    with Session(engine) as session:
        user = session.get(User, uid)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")

        # Resolve ALL range token: from_d = earliest entry date (or 90-day fallback)
        if range_token == "ALL":
            _earliest = (
                session.query(WeightEntry)
                .filter(WeightEntry.user_id == uid)
                .order_by(WeightEntry.entry_date.asc())
                .first()
            )
            if _earliest is not None:
                from_d = (
                    _earliest.entry_date
                    if isinstance(_earliest.entry_date, _date)
                    else _date.fromisoformat(str(_earliest.entry_date))
                )
            else:
                from_d = today - _timedelta(days=89)

        # Fetch entries wide enough for trend MA (6 days before from) and delta stats (36 days before to).
        # Always extend upper bound to today so logged_today / today_marker are always accurate.
        fetch_start = min(from_d - _timedelta(days=6), to_d - _timedelta(days=36))
        fetch_end = max(to_d, today)
        all_entries = (
            session.query(WeightEntry)
            .filter(
                WeightEntry.user_id == uid,
                WeightEntry.entry_date >= fetch_start,
                WeightEntry.entry_date <= fetch_end,
            )
            .order_by(WeightEntry.entry_date.asc(), WeightEntry.entry_time.asc())
            .all()
        )

        # Map date → list of weights for MA computation
        date_weights: dict = {}
        for e in all_entries:
            d = e.entry_date if isinstance(e.entry_date, _date) else _date.fromisoformat(str(e.entry_date))
            date_weights.setdefault(d, []).append(float(e.weight_kg))

        def _ma_for_day(day: _date):
            # Chart-only helper (dense trend/today_marker.trend_kg series) —
            # a third naive-mean implementation, distinct from the two
            # headline-stat _ma closures unified onto _weight_rollup
            # elsewhere in this file. Left as-is: it draws the trend LINE's
            # shape day by day (nulls on data gaps are correct here), not a
            # "current weight" figure competing with compute_gap's basis.
            window_start = day - _timedelta(days=6)
            vals = []
            for offset in range(7):
                di = window_start + _timedelta(days=offset)
                if di in date_weights:
                    vals.extend(date_weights[di])
            if not vals:
                return None
            return round(sum(vals) / len(vals), 2)

        # Actuals: one object per real weight_entry row in [from_d, to_d]
        actuals = []
        for e in all_entries:
            d = e.entry_date if isinstance(e.entry_date, _date) else _date.fromisoformat(str(e.entry_date))
            if d < from_d or d > to_d:
                continue
            actuals.append({"date": str(d), "weight_kg": float(e.weight_kg), "entry_id": str(e.id)})

        # Trend: dense, one point per day in [from_d, to_d]; null when window is empty
        num_days = (to_d - from_d).days + 1
        trend = []
        for i in range(num_days):
            day = from_d + _timedelta(days=i)
            trend.append({"date": str(day), "weight_kg": _ma_for_day(day)})

        # EWMA series: compute on ALL fetched entries (includes warmup before from_d for
        # convergence) then build a dense daily series for [from_d, to_d] carrying the
        # last EWMA value forward on days without entries.
        _ewma_input = [
            {
                "date": (e.entry_date if isinstance(e.entry_date, _date) else _date.fromisoformat(str(e.entry_date))),
                "weight_kg": float(e.weight_kg),
            }
            for e in all_entries
        ]
        _ewma_raw_values = _compute_ewma(_ewma_input)
        _ewma_by_date: dict = {e["date"]: v for e, v in zip(_ewma_input, _ewma_raw_values)}
        ewma_series = []
        _last_ewma: float | None = None
        for i in range(num_days):
            day = from_d + _timedelta(days=i)
            if day in _ewma_by_date:
                _last_ewma = round(_ewma_by_date[day], 4)
            ewma_series.append({"date": str(day), "weight_kg": _last_ewma})

        # Stats: current weight and raw deltas (legacy fallback when rate unreadable)
        in_range = [e for e in all_entries if (
            from_d
            <= (e.entry_date if isinstance(e.entry_date, _date) else _date.fromisoformat(str(e.entry_date)))
            <= to_d
        )]
        current_weight_kg = float(in_range[-1].weight_kg) if in_range else None

        current_avg_kg = None
        for t in reversed(trend):
            if t["weight_kg"] is not None:
                current_avg_kg = t["weight_kg"]
                break

        pivot_7d = to_d - _timedelta(days=7)
        pivot_30d = to_d - _timedelta(days=30)
        entry_at_7d = None
        entry_at_30d = None
        for e in reversed(all_entries):
            ed = e.entry_date if isinstance(e.entry_date, _date) else _date.fromisoformat(str(e.entry_date))
            if entry_at_7d is None and ed <= pivot_7d:
                entry_at_7d = e
            if entry_at_30d is None and ed <= pivot_30d:
                entry_at_30d = e
            if entry_at_7d is not None and entry_at_30d is not None:
                break

        delta_7d_kg = (
            round(current_weight_kg - float(entry_at_7d.weight_kg), 2)
            if current_weight_kg is not None and entry_at_7d is not None
            else None
        )
        delta_30d_kg = (
            round(current_weight_kg - float(entry_at_30d.weight_kg), 2)
            if current_weight_kg is not None and entry_at_30d is not None
            else None
        )

        # Canonical OLS-on-EWMA rate — always the 30-day gate window so switching
        # chart range cannot unlock/lock conclusions independently of coverage.
        from backend.services.weight_stats import DEFAULT_WINDOW_DAYS as _RATE_WINDOW
        _rate = _weight_stats(session, uid, window_days=_RATE_WINDOW, as_of=to_d)
        weekly_rate_ewma_kg: float | None = _rate["rate_kg_wk"]
        if weekly_rate_ewma_kg is not None:
            weekly_rate_ewma_kg = round(weekly_rate_ewma_kg, 3)

        stats = {
            "current_weight_kg": current_weight_kg,
            "current_avg_kg": current_avg_kg,
            "delta_7d_kg": (
                weekly_rate_ewma_kg if _rate["readable"] and weekly_rate_ewma_kg is not None
                else delta_7d_kg
            ),
            # #1698 rate-pill-consistency: 'This mo' uses OLS rate × 4, same methodology as 'This wk'
            "delta_30d_kg": (
                round(weekly_rate_ewma_kg * 4, 2) if _rate["readable"] and weekly_rate_ewma_kg is not None
                else delta_30d_kg
            ),
            "weekly_rate_ewma_kg": weekly_rate_ewma_kg,
            "ewma_alpha": round(2.0 / (_EWMA_DEFAULT_SPAN + 1), 4),
            "rate": _rate,
            "trend_kg": _rate["trend_kg"],
            "rate_kg_wk": _rate["rate_kg_wk"],
            "ci_kg_wk": _rate["ci_kg_wk"],
            "state": _rate["state"],
            "readable": _rate["readable"],
            "gated": _rate["gated"],
            "gate_reason": _rate["gate_reason"],
            "days_needed": _rate["days_needed"],
            "coverage_pct": _rate["coverage_pct"],
            "needed_rate_kg_wk": _rate["needed_rate_kg_wk"],
        }
        # Always fetch active target (needed for plan_series / milestones / today_marker)
        active_target = (
            session.query(WeightTarget)
            .filter(WeightTarget.user_id == uid, WeightTarget.status == "active")
            .first()
        )

        # ── Plan series (one point per day across the whole displayed window;
        # omitted when no target) ─────────────────────────────────────────────
        # Spans the full [from_d, to_d] chart window, not just from the target's
        # own start_date onward — plan_at() already clamps to start_weight_kg
        # before start_date and target_weight_kg after target_date, so a date
        # before the plan existed renders as a flat line at the starting
        # weight rather than a fabricated trend. Previously this was gated to
        # start no earlier than the target's start_date, which meant a target
        # created partway through the displayed range (e.g. day 25 of a 30-day
        # chart) showed the plan line/ahead-behind shading for only the last
        # few days — most of the chart had no plan_series entries at all.
        if active_target is not None:
            _ps_days = (to_d - from_d).days + 1
            plan_series = [
                {
                    "date": str(from_d + _timedelta(days=i)),
                    "plan_kg": float(round(_weight_plan_at(active_target, from_d + _timedelta(days=i)), 2)),
                }
                for i in range(max(0, _ps_days))
            ]

        # ── Future milestones (always an array; exclude today row) ───────────────
        if active_target is not None:
            future_milestones = [
                m for m in _generate_weight_milestones(active_target, today)
                if m["kind"] != "today"
            ]
        else:
            future_milestones = []

        # ── Today marker ──────────────────────────────────────────────────────
        today_vals = date_weights.get(today, [])
        today_actual_kg = round(sum(today_vals) / len(today_vals), 2) if today_vals else None
        if active_target is not None:
            gap_data = _compute_weight_gap(active_target, session, today)
            today_marker = {
                "date": str(today),
                "actual_kg": today_actual_kg,
                "trend_kg": _ma_for_day(today),
                "plan_kg": gap_data["plan_today_kg"],
                "gap_kg": gap_data["gap_kg"],
                "gap_direction": gap_data["gap_direction"],
            }
        else:
            today_marker = {
                "date": str(today),
                "actual_kg": today_actual_kg,
                "trend_kg": _ma_for_day(today),
                "plan_kg": None,
                "gap_kg": None,
                "gap_direction": None,
            }

        # ── Logged today / today delta ─────────────────────────────────────────
        logged_today = today in date_weights
        yesterday = today - _timedelta(days=1)
        yesterday_vals = date_weights.get(yesterday, [])
        if today_vals and yesterday_vals:
            today_delta_kg = round(
                sum(today_vals) / len(today_vals) - sum(yesterday_vals) / len(yesterday_vals), 2
            )
        else:
            today_delta_kg = None

        # ── Past actuals: every weigh-in strictly before from_d (the "past" zone) ──
        # Greyed historical context. Downsampled to keep the payload bounded;
        # empty when there is no earlier history (e.g. the ALL range).
        _past_rows = (
            session.query(WeightEntry)
            .filter(WeightEntry.user_id == uid, WeightEntry.entry_date < from_d)
            .order_by(WeightEntry.entry_date.asc(), WeightEntry.entry_time.asc())
            .all()
        )
        _PAST_MAX = 150
        if len(_past_rows) > _PAST_MAX:
            _stride = len(_past_rows) / _PAST_MAX
            _past_rows = [_past_rows[int(i * _stride)] for i in range(_PAST_MAX)]
        past_actuals = [
            {
                "date": str(
                    e.entry_date if isinstance(e.entry_date, _date)
                    else _date.fromisoformat(str(e.entry_date))
                ),
                "weight_kg": float(e.weight_kg),
            }
            for e in _past_rows
        ]

        # plan_series is omitted (key absent) when no active target
        _composition_readings = [
            {
                "date": (
                    e.entry_date if isinstance(e.entry_date, _date)
                    else _date.fromisoformat(str(e.entry_date))
                ),
                "weight_kg": float(e.weight_kg),
                "body_fat_pct": float(e.body_fat_pct) if e.body_fat_pct is not None else None,
            }
            for e in all_entries
        ]
        composition = _compute_composition_trend(_composition_readings, to_d)

        result = {
            "range": {"from": str(from_d), "to": str(to_d)},
            "actuals": actuals,
            "past_actuals": past_actuals,
            "trend": trend,
            "ewma": ewma_series,
            "stats": stats,
            "composition": composition,
            "future_milestones": future_milestones,
            "today_marker": today_marker,
            "logged_today": logged_today,
            "today_delta_kg": today_delta_kg,
            "include_future_zone": include_future_zone,
        }
        if active_target is not None:
            result["plan_series"] = plan_series

        if include_target:
            target_block = None
            if active_target is not None:
                target_weight = float(active_target.target_weight_kg)
                target_date = (
                    active_target.target_date
                    if isinstance(active_target.target_date, _date)
                    else _date.fromisoformat(str(active_target.target_date))
                )
                proj_start_weight = current_weight_kg if current_weight_kg is not None else float(active_target.start_weight_kg)
                proj_start = today
                total_days = (target_date - proj_start).days

                if total_days <= 0:
                    projected_path = [{"date": str(target_date), "weight_kg": round(target_weight, 2)}]
                else:
                    projected_path = []
                    d = proj_start
                    while d <= target_date:
                        frac = (d - proj_start).days / total_days
                        w = proj_start_weight + (target_weight - proj_start_weight) * frac
                        projected_path.append({"date": str(d), "weight_kg": round(w, 2)})
                        d = _advance_one_month(d)
                    if projected_path[-1]["date"] != str(target_date):
                        projected_path.append({"date": str(target_date), "weight_kg": round(target_weight, 2)})

                start_date_d = (
                    active_target.start_date
                    if isinstance(active_target.start_date, _date)
                    else _date.fromisoformat(str(active_target.start_date))
                )
                target_block = {
                    "target_weight_kg": target_weight,
                    "target_date": str(target_date),
                    "start_weight_kg": float(active_target.start_weight_kg),
                    "start_date": str(start_date_d),
                    "projected_path": projected_path,
                }
            result["target"] = target_block

        return JSONResponse(result)


# ── Power-to-weight trend endpoint (issue #1360) ─────────────────────────────

from backend.services.power_to_weight import compute_power_to_weight_series as _compute_p2w_series  # noqa: E402

_P2W_RANGE_OFFSETS = {
    "7D": 6,
    "30D": 29,
    "90D": 89,
    "6M": 183,
    "1Y": 364,
}
_P2W_VALID_RANGES = {*_P2W_RANGE_OFFSETS, "ALL"}


@app.get("/api/weight/power-to-weight")
def get_power_to_weight(
    range_token: Optional[str] = Query(default=None, alias="range"),
    user: User = Depends(resolve_user),
):
    """Return a daily W/kg series for the selected range.

    Each point has date, power_w, weight_kg (EWMA), w_per_kg.
    Returns available:false when the user has no ftp_w configured.
    """
    uid = user.id
    today = _today_bkk()

    if range_token is not None and range_token not in _P2W_VALID_RANGES:
        raise HTTPException(
            status_code=422,
            detail=f"range must be one of: {', '.join(sorted(_P2W_VALID_RANGES))}",
        )

    if range_token is None:
        range_token = "30D"

    to_d = today
    if range_token in _P2W_RANGE_OFFSETS:
        from_d = today - _timedelta(days=_P2W_RANGE_OFFSETS[range_token])
    else:  # ALL — resolved after earliest-entry lookup below
        from_d = None

    with Session(engine) as session:
        # Fetch ftp_w from user_preferences
        prefs_row = (
            session.query(UserPreferences)
            .filter(UserPreferences.user_id == uid)
            .first()
        )
        ftp_w = prefs_row.ftp_w if prefs_row is not None else None

        if not ftp_w:
            return JSONResponse({"available": False, "power_basis": None, "series": [], "current": None})

        # Resolve ALL: use earliest weight entry date
        if from_d is None:
            earliest = (
                session.query(WeightEntry)
                .filter(WeightEntry.user_id == uid)
                .order_by(WeightEntry.entry_date.asc())
                .first()
            )
            if earliest is not None:
                from_d = (
                    earliest.entry_date
                    if isinstance(earliest.entry_date, _date)
                    else _date.fromisoformat(str(earliest.entry_date))
                )
            else:
                from_d = today - _timedelta(days=89)

        # Fetch weight entries with EWMA warmup (6 days before from_d for convergence)
        fetch_start = from_d - _timedelta(days=6)
        all_entries = (
            session.query(WeightEntry)
            .filter(
                WeightEntry.user_id == uid,
                WeightEntry.entry_date >= fetch_start,
                WeightEntry.entry_date <= to_d,
            )
            .order_by(WeightEntry.entry_date.asc(), WeightEntry.entry_time.asc())
            .all()
        )

        # Build EWMA-indexed daily series (same logic as /api/weight-chart)
        _ewma_input = [
            {
                "date": (
                    e.entry_date
                    if isinstance(e.entry_date, _date)
                    else _date.fromisoformat(str(e.entry_date))
                ),
                "weight_kg": float(e.weight_kg),
            }
            for e in all_entries
        ]
        _ewma_raw = _compute_ewma(_ewma_input)
        _ewma_by_date: dict = {
            e["date"]: v for e, v in zip(_ewma_input, _ewma_raw)
        }

        # Build dense daily series for [from_d, to_d]
        num_days = (to_d - from_d).days + 1
        ewma_series = []
        _last_ewma: Optional[float] = None
        for i in range(num_days):
            day = from_d + _timedelta(days=i)
            if day in _ewma_by_date:
                _last_ewma = round(_ewma_by_date[day], 4)
            ewma_series.append({"date": day, "weight_kg": _last_ewma})

        payload = _compute_p2w_series(ewma_series, ftp_w, from_d, to_d)
        return JSONResponse(payload)


# ── Home weight-summary endpoint ──────────────────────────────────────────────

_WEIGHT_SUMMARY_EMPTY = {
    "current_weight": None,
    "avg_7d": None,
    "delta_week": None,
    "delta_month": None,
    "target": None,
    "ma30": [],
}


@app.get("/api/home/weight-summary")
def get_home_weight_summary(user: User = Depends(resolve_user)):
    uid = user.id
    today = _today_bkk()
    # today-36 covers 7-day MA windows for all 30 sparkline days; the
    # current-weight rollup (avg_7d/delta_week/delta_month, below) needs its
    # own wider fetch since its wide-lookback fallback can reach back
    # _WEIGHT_ROLLUP_LOOKBACK_DAYS days from today-30 (delta_month's as-of).
    fetch_from = today - _timedelta(days=max(36, _WEIGHT_ROLLUP_LOOKBACK_DAYS + 30))

    try:
        with Session(engine) as session:
            entries = (
                session.query(WeightEntry)
                .filter(
                    WeightEntry.user_id == uid,
                    WeightEntry.entry_date >= fetch_from,
                )
                .order_by(WeightEntry.entry_date.asc())
                .all()
            )

            active_target = (
                session.query(WeightTarget)
                .filter(
                    WeightTarget.user_id == uid,
                    WeightTarget.status == "active",
                )
                .first()
            )
    except sa_exc.OperationalError:
        return JSONResponse(_WEIGHT_SUMMARY_EMPTY)

    # Build date → [weights] map for moving-average computation
    date_weights: dict = {}
    for e in entries:
        d = e.entry_date if isinstance(e.entry_date, _date) else _date.fromisoformat(str(e.entry_date))
        date_weights.setdefault(d, []).append(float(e.weight_kg))

    def _ma(day: _date):
        """7-day moving average ending on day (inclusive window [day-6, day]).
        Chart-only helper (ma30/sparkline dense series) — does NOT back any
        headline "current weight" figure; those delegate to _weight_rollup
        instead (see avg_7d/delta_week/delta_month below) so they can never
        disagree with compute_gap's basis."""
        vals = []
        for offset in range(7):
            di = day - _timedelta(days=6 - offset)
            if di in date_weights:
                vals.extend(date_weights[di])
        return round(sum(vals) / len(vals), 2) if vals else None

    # ma30: 30-day window of {date, value} items, nulls filtered out, oldest first
    ma30 = []
    for i in range(30):
        day = today - _timedelta(days=29 - i)
        v = _ma(day)
        if v is not None:
            ma30.append({"date": str(day), "value": v})

    # Current weight from most recent entry
    if entries:
        last = entries[-1]
        current_weight: Optional[float] = round(float(last.weight_kg), 2)
    else:
        current_weight = None

    # avg_7d / delta_week / delta_month: the headline "current weight" figures
    # delegate to _weight_rollup (>=2 entries in the trailing 7 days else a
    # wider-lookback average, never a single raw entry) — the same rule
    # compute_gap uses — instead of the chart-only _ma above.
    _rollup_rows = [(d, w) for d, ws in date_weights.items() for w in ws]
    avg_7d = _weight_current_rollup(_rollup_rows, today)["current_kg"]

    delta_week = None
    if avg_7d is not None:
        rollup_7d_ago = _weight_current_rollup(_rollup_rows, today - _timedelta(days=7))["current_kg"]
        if rollup_7d_ago is not None:
            delta_week = round(avg_7d - rollup_7d_ago, 2)

    delta_month = None
    if avg_7d is not None:
        rollup_30d_ago = _weight_current_rollup(_rollup_rows, today - _timedelta(days=30))["current_kg"]
        if rollup_30d_ago is not None:
            delta_month = round(avg_7d - rollup_30d_ago, 2)

    # sparkline: last 7 days of actual daily average weights (non-null days only)
    sparkline = []
    for i in range(7):
        day = today - _timedelta(days=6 - i)
        if day in date_weights:
            vals = date_weights[day]
            sparkline.append({"date": str(day), "value": round(sum(vals) / len(vals), 2)})

    # gap_kg and status_label at top level
    top_status_label: Optional[str] = None
    gap_kg: Optional[float] = None

    target_info = None
    if active_target:
        status_label = _compute_status_label(active_target, avg_7d, today)
        top_status_label = status_label
        target_w = float(active_target.target_weight_kg)
        start_w = float(active_target.start_weight_kg)
        direction = "down" if target_w < start_w else "up"
        total_kg = abs(start_w - target_w)
        if total_kg != 0:
            kg_changed = abs(start_w - (current_weight if current_weight is not None else start_w))
            progress_pct = round(min(max(kg_changed / total_kg * 100, 0), 100), 2)
        else:
            progress_pct = 100.0
        td = active_target.target_date if isinstance(active_target.target_date, _date) else _date.fromisoformat(str(active_target.target_date))
        sd = active_target.start_date if isinstance(active_target.start_date, _date) else _date.fromisoformat(str(active_target.start_date))
        total_days = (td - sd).days

        # Compute gap_kg: avg_7d vs expected trajectory at today
        if avg_7d is not None and total_days > 0:
            elapsed = (today - sd).days
            t_frac = elapsed / total_days
            expected_today = start_w + (target_w - start_w) * t_frac
            gap_kg = round(avg_7d - expected_today, 2)

        # plan: 7-day expected trajectory points for the sparkline window
        plan = []
        if total_days > 0:
            for i in range(7):
                day = today - _timedelta(days=6 - i)
                elapsed_i = (day - sd).days
                t_i = elapsed_i / total_days
                expected_i = start_w + (target_w - start_w) * t_i
                plan.append({"date": str(day), "value": round(expected_i, 2)})
        else:
            plan = []

        # kg_to_go: abs(current_weight - target_weight_kg)
        kg_to_go = round(abs((current_weight if current_weight is not None else start_w) - target_w), 2)

        target_info = {
            "direction": direction,
            "target_weight_kg": target_w,
            "target_date": str(td),
            "progress_pct": progress_pct,
            "status_label": status_label,
            "kg_to_go": kg_to_go,
        }
    else:
        plan = []

    return JSONResponse({
        "current_weight": current_weight,
        "last_entry_kg": current_weight,
        "avg_7d": avg_7d,
        "delta_week": delta_week,
        "weekly_rate_kg": delta_week,
        "delta_month": delta_month,
        "status_label": top_status_label,
        "gap_kg": gap_kg,
        "sparkline": sparkline,
        "plan": plan,
        "target": target_info,
        "ma30": ma30,
    })


# ── Home recent-workouts endpoint ─────────────────────────────────────────────

@app.get("/api/home/recent-workouts")
def get_home_recent_workouts(
    limit: int = Query(default=5, ge=1, le=10),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    with Session(engine) as session:
        user = session.get(User, uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        rows = (
            session.query(Workout)
            .filter(Workout.user_id == uid)
            .order_by(Workout.workout_date.desc(), Workout.created_at.desc())
            .limit(limit + 1)
            .all()
        )

    has_more = len(rows) > limit
    rows = rows[:limit]

    today = _today_bkk()

    def _rel(d):
        delta = (today - d).days
        if delta == 0:
            return "Today"
        if delta == 1:
            return "Yesterday"
        if delta < 7:
            return f"{delta} days ago"
        return d.isoformat()

    def _to_dict(w):
        d = {}
        try:
            d["id"] = str(w.id)
        except Exception:
            pass
        try:
            d["workout_date"] = w.workout_date.isoformat()
        except Exception:
            pass
        try:
            d["workout_type"] = w.workout_type
        except Exception:
            pass
        try:
            d["name"] = w.name
        except Exception:
            pass
        try:
            if w.distance_km is not None:
                d["distance_km"] = float(w.distance_km)
        except Exception:
            pass
        try:
            if w.duration_seconds is not None:
                d["duration_seconds"] = int(w.duration_seconds)
        except Exception:
            pass
        try:
            if w.avg_hr is not None:
                d["avg_hr"] = int(w.avg_hr)
        except Exception:
            pass
        try:
            if w.tss is not None:
                d["tss"] = float(w.tss)
        except Exception:
            pass
        try:
            if w.source is not None:
                d["source"] = w.source
        except Exception:
            pass
        try:
            d["is_stryd_synced"] = w.stryd_activity_pk is not None
        except Exception:
            pass
        try:
            d["relative_date"] = _rel(w.workout_date)
        except Exception:
            pass
        try:
            d["zone2_minutes"] = int(w.zone2_minutes) if w.zone2_minutes is not None else None
        except Exception:
            d["zone2_minutes"] = None
        return d

    return JSONResponse({
        "workouts": [_to_dict(w) for w in rows],
        "count": len(rows),
        "has_more": has_more,
    })


# ── Home personal-records endpoint ────────────────────────────────────────────

_PR_TRACK_META = {
    "half_marathon": {"name": "Half Marathon", "track_type": "time"},
    "10k": {"name": "10K", "track_type": "time"},
    "squat_1rm": {"name": "Squat 1RM", "track_type": "weight"},
}
_PR_DEFAULT_TRACKS = ["half_marathon", "10k", "squat_1rm"]


def _format_pr_time(seconds: float) -> str:
    total = int(seconds)
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _format_pr_weight(kg: float) -> str:
    if kg == int(kg):
        return f"{int(kg)} kg"
    return f"{kg} kg"


def _pr_trend(records, track_type: str) -> str:
    if len(records) < 2:
        return "no_data"
    latest = float(records[0].value_numeric)
    previous = float(records[1].value_numeric)
    if previous == 0:
        return "no_data"
    diff_pct = abs(latest - previous) / previous
    if diff_pct <= 0.01:
        return "stable"
    if track_type == "time":
        return "improving" if latest < previous else "declining"
    return "improving" if latest > previous else "declining"


@app.get("/api/home/personal-records")
def get_home_personal_records(
    tracks: str = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    track_list = [t.strip() for t in tracks.split(",")] if tracks else _PR_DEFAULT_TRACKS

    with Session(engine) as session:
        user = session.get(User, uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        try:
            all_records = (
                session.query(PersonalRecord)
                .filter(
                    PersonalRecord.user_id == uid,
                    PersonalRecord.track_key.in_(track_list),
                )
                .order_by(PersonalRecord.track_key, PersonalRecord.achieved_on.desc())
                .all()
            )
        except Exception:
            return JSONResponse({"tracks": []})

    grouped: dict = {}
    for r in all_records:
        grouped.setdefault(r.track_key, []).append(r)

    result = []
    for tk in track_list:
        meta = _PR_TRACK_META.get(tk, {})
        recs = grouped.get(tk, [])

        if not recs:
            result.append({
                "track_key": tk,
                "track_name": meta.get("name", tk),
                "track_type": meta.get("track_type", None),
                "current_value": None,
                "current_value_formatted": None,
                "achieved_on": None,
                "predicted_value": None,
                "predicted_value_formatted": None,
                "predicted_method": None,
                "trend": "no_data",
            })
            continue

        latest = recs[0]
        track_type = latest.track_type
        current_value = float(latest.value_numeric)
        formatted = _format_pr_time(current_value) if track_type == "time" else _format_pr_weight(current_value)

        # All-time best value
        if track_type == "time":
            pb_rec = min(recs, key=lambda r: float(r.value_numeric))
        else:
            pb_rec = max(recs, key=lambda r: float(r.value_numeric))
        pb_value = float(pb_rec.value_numeric)
        pb_formatted = _format_pr_time(pb_value) if track_type == "time" else _format_pr_weight(pb_value)
        pb_date = pb_rec.achieved_on.isoformat() if pb_rec.achieved_on else None

        # Improvement delta: only when latest entry IS the all-time best and a prior entry exists
        delta_formatted = None
        is_pr_improvement = False
        if pb_rec.id == recs[0].id and len(recs) >= 2:
            prev_val = float(recs[1].value_numeric)
            if track_type == "time":
                delta_secs = prev_val - pb_value
                if delta_secs > 0:
                    delta_formatted = "−" + _format_pr_time(delta_secs)
                    is_pr_improvement = True
            else:
                delta_diff = pb_value - prev_val
                if delta_diff > 0:
                    delta_formatted = "+" + _format_pr_weight(delta_diff)
                    is_pr_improvement = True

        result.append({
            "track_key": tk,
            "track_name": latest.track_name,
            "track_type": track_type,
            "current_value": current_value,
            "current_value_formatted": formatted,
            "achieved_on": latest.achieved_on.isoformat() if latest.achieved_on else None,
            "pb_value": pb_value,
            "pb_value_formatted": pb_formatted,
            "pb_date": pb_date,
            "delta_formatted": delta_formatted,
            "is_pr_improvement": is_pr_improvement,
            "predicted_value": None,
            "predicted_value_formatted": None,
            "predicted_method": None,
            "trend": _pr_trend(recs, track_type),
        })

    return JSONResponse({"tracks": result})


# ── Home readiness endpoint ───────────────────────────────────────────────────


def _readiness_score_label(score: Optional[int]) -> str:
    """Score label thresholds: ≥80 Excellent, 60-79 Good, 40-59 OK, 20-39 Caution, <20 Recovery."""
    if score is None:
        return "No data"
    if score >= 80:
        return "Excellent"
    if score >= 60:
        return "Good"
    if score >= 40:
        return "OK"
    if score >= 20:
        return "Caution"
    return "Recovery"


@app.get("/api/home/readiness")
def get_home_readiness(
    date: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    try:
        query_date = _date.fromisoformat(date) if date else _today_bkk()
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date format")

    # Fetch today's metrics and enough history for both HRV (7d) and RHR (30d) baselines
    rhr_baseline_start = query_date - _timedelta(days=_RDN_RHR_WINDOW)
    hrv_baseline_start = query_date - _timedelta(days=_RDN_HRV_WINDOW)
    baseline_end = query_date - _timedelta(days=1)

    with Session(engine) as session:
        user = session.get(User, uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        metrics = (
            session.query(DailyMetric)
            .filter(
                DailyMetric.user_id == uid,
                DailyMetric.metric_date == query_date,
            )
            .first()
        )

        baseline_rows = (
            session.query(DailyMetric)
            .filter(
                DailyMetric.user_id == uid,
                DailyMetric.metric_date >= rhr_baseline_start,
                DailyMetric.metric_date <= baseline_end,
            )
            .all()
        )

    def _avg(vals):
        non_null = [v for v in vals if v is not None]
        return round(sum(non_null) / len(non_null), 2) if non_null else None

    hrv_baseline_vals = [float(r.hrv) for r in baseline_rows if r.hrv is not None and r.metric_date >= hrv_baseline_start]
    rhr_baseline_vals = [float(r.resting_hr) for r in baseline_rows if r.resting_hr is not None]
    hrv_7d_avg = _avg(hrv_baseline_vals) if hrv_baseline_vals else None
    rhr_30d_avg = _avg(rhr_baseline_vals)
    rhr_7d_avg = _avg([float(r.resting_hr) for r in baseline_rows if r.resting_hr is not None and r.metric_date >= hrv_baseline_start])
    sleep_7d_avg_hours = _avg([float(r.sleep_hours) for r in baseline_rows if r.sleep_hours is not None and r.metric_date >= hrv_baseline_start])

    rolling_baseline = {
        "hrv_7d_avg": hrv_7d_avg,
        "rhr_7d_avg": rhr_7d_avg,
        "rhr_30d_avg": rhr_30d_avg,
        "sleep_7d_avg_hours": sleep_7d_avg_hours,
    }

    if metrics is None:
        contributors = [
            {"factor": "hrv", "value": None, "weight": 0.40, "impact": "neutral"},
            {"factor": "rhr", "value": None, "weight": 0.20, "impact": "neutral"},
            {"factor": "sleep_quality", "value": None, "weight": 0.20, "impact": "neutral"},
            {"factor": "energy", "value": None, "weight": 0.20, "impact": "neutral"},
        ]
        return JSONResponse({
            "date": query_date.isoformat(),
            "score": None,
            "score_label": "No data",
            "contributors": contributors,
            "rolling_baseline": rolling_baseline,
        })

    result = _canonical_readiness(
        hrv=float(metrics.hrv) if metrics.hrv is not None else None,
        resting_hr=float(metrics.resting_hr) if metrics.resting_hr is not None else None,
        sleep_quality=float(metrics.sleep_quality) if metrics.sleep_quality is not None else None,
        energy=float(metrics.energy) if metrics.energy is not None else None,
        hrv_baseline=hrv_baseline_vals,
        rhr_baseline=rhr_baseline_vals,
    )

    if result is None:
        contributors = [
            {"factor": "hrv", "value": float(metrics.hrv) if metrics.hrv is not None else None, "weight": 0.40, "impact": "neutral"},
            {"factor": "rhr", "value": float(metrics.resting_hr) if metrics.resting_hr is not None else None, "weight": 0.20, "impact": "neutral"},
            {"factor": "sleep_quality", "value": float(metrics.sleep_quality) if metrics.sleep_quality is not None else None, "weight": 0.20, "impact": "neutral"},
            {"factor": "energy", "value": float(metrics.energy) if metrics.energy is not None else None, "weight": 0.20, "impact": "neutral"},
        ]
        return JSONResponse({
            "date": query_date.isoformat(),
            "score": None,
            "score_label": "No data",
            "contributors": contributors,
            "rolling_baseline": rolling_baseline,
        })

    score = int(round(result.score))
    raw = result.raw_scores

    def _impact(key: str) -> str:
        v = raw.get(key, 50.0)
        if v > 50:
            return "positive"
        if v < 50:
            return "negative"
        return "neutral"

    contributors = [
        {"factor": "hrv", "value": float(metrics.hrv) if metrics.hrv is not None else None, "weight": 0.40, "impact": _impact("hrv")},
        {"factor": "rhr", "value": float(metrics.resting_hr) if metrics.resting_hr is not None else None, "weight": 0.20, "impact": _impact("rhr")},
        {"factor": "sleep_quality", "value": float(metrics.sleep_quality) if metrics.sleep_quality is not None else None, "weight": 0.20, "impact": _impact("sleep")},
        {"factor": "energy", "value": float(metrics.energy) if metrics.energy is not None else None, "weight": 0.20, "impact": _impact("energy")},
    ]

    factors_for_explanation = [
        {"factor": k, "value": contributors[i]["value"], "score": raw.get(k2, 50.0), "impact": contributors[i]["impact"]}
        for i, (k, k2) in enumerate([("hrv", "hrv"), ("rhr", "rhr"), ("sleep_quality", "sleep"), ("energy", "energy")])
    ]
    explanation_facts = {
        "score": score,
        "label": _readiness_score_label(score),
        "sleep_hours": float(metrics.sleep_hours) if metrics.sleep_hours is not None else None,
        "hrv": float(metrics.hrv) if metrics.hrv is not None else None,
        "rhr": float(metrics.resting_hr) if metrics.resting_hr is not None else None,
        "sleep_quality": float(metrics.sleep_quality) if metrics.sleep_quality is not None else None,
        "energy": float(metrics.energy) if metrics.energy is not None else None,
        "mood": float(metrics.mood) if metrics.mood is not None else None,
        "sleep_hours_baseline": rolling_baseline["sleep_7d_avg_hours"],
        "hrv_baseline": rolling_baseline["hrv_7d_avg"],
        "rhr_baseline": rolling_baseline["rhr_30d_avg"],
    }
    from backend.services.readiness_explanation import get_readiness_explanation
    explanation = get_readiness_explanation(
        user_id=str(uid),
        target_date=query_date.isoformat(),
        facts=explanation_facts,
        fallback_factors=factors_for_explanation,
    )

    return JSONResponse({
        "date": query_date.isoformat(),
        "score": score,
        "score_label": _readiness_score_label(score),
        "contributors": contributors,
        "rolling_baseline": rolling_baseline,
        "explanation": explanation,
    })


# ── Home weekly-summary endpoint ──────────────────────────────────────────────

_WK_TYPE_BUCKETS = ("run", "lift", "wod", "bike")


@app.get("/api/home/weekly-summary")
def get_home_weekly_summary(
    week_start: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    if week_start is None:
        _bkk = ZoneInfo("Asia/Bangkok")
        today_bkk = _datetime.now(_bkk).date()
        ws = today_bkk - _timedelta(days=today_bkk.weekday())
    else:
        try:
            ws = _date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid week_start format")

    we = ws + _timedelta(days=6)
    prev_ws = ws - _timedelta(days=7)
    prev_we = ws - _timedelta(days=1)

    with Session(engine) as session:
        user = session.get(User, uid)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        all_workouts = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= prev_ws,
                Workout.workout_date <= we,
            )
            .all()
        )

    current_week = [w for w in all_workouts if ws <= w.workout_date <= we]
    prev_week = [w for w in all_workouts if prev_ws <= w.workout_date <= prev_we]

    by_type = {k: 0 for k in _WK_TYPE_BUCKETS}
    for w in current_week:
        try:
            wt = (w.workout_type or "").lower()
            if wt in by_type:
                by_type[wt] += 1
        except Exception:
            pass

    def _safe_float(val):
        try:
            return float(val) if val is not None else None
        except Exception:
            return None

    def _safe_int(val):
        try:
            return int(val) if val is not None else None
        except Exception:
            return None

    def _sum_attr(workouts, attr, cast):
        try:
            vals = [cast(getattr(w, attr)) for w in workouts if getattr(w, attr, None) is not None]
            return sum(vals) if vals else None
        except Exception:
            return None

    distance_km = _sum_attr(current_week, "distance_km", _safe_float)
    if distance_km is not None:
        distance_km = round(distance_km, 3)

    dur_sec = _sum_attr(current_week, "duration_seconds", _safe_int)
    duration_minutes = round(dur_sec / 60.0, 1) if dur_sec is not None else None

    total_tss = _sum_attr(current_week, "tss", _safe_float)
    if total_tss is not None:
        total_tss = round(total_tss, 2)

    elevation_m = _sum_attr(current_week, "elevation_m", _safe_int)

    workout_dates_current = set(w.workout_date for w in current_week)
    rest_days = sum(
        1 for i in range(7)
        if (ws + _timedelta(days=i)) not in workout_dates_current
    )

    prev_distance = _sum_attr(prev_week, "distance_km", _safe_float) or 0.0
    prev_tss = _sum_attr(prev_week, "tss", _safe_float) or 0.0
    curr_distance_for_delta = distance_km if distance_km is not None else 0.0
    curr_tss_for_delta = total_tss if total_tss is not None else 0.0

    vs_prev_week = {
        "total_delta": len(current_week) - len(prev_week),
        "distance_km_delta": round(curr_distance_for_delta - prev_distance, 3),
        "tss_delta": round(curr_tss_for_delta - prev_tss, 2),
    }

    daily_load = []
    for i in range(7):
        day = ws + _timedelta(days=i)
        day_workouts = [w for w in current_week if w.workout_date == day]
        day_tss = _sum_attr(day_workouts, "tss", _safe_float)
        if day_tss is not None:
            day_tss = round(day_tss, 2)
        daily_load.append({
            "date": day.isoformat(),
            "tss": day_tss,
            "is_rest": day not in workout_dates_current,
        })

    return JSONResponse({
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "workouts": {
            "total": len(current_week),
            "by_type": by_type,
        },
        "distance_km": distance_km,
        "duration_minutes": duration_minutes,
        "total_tss": total_tss,
        "elevation_m": elevation_m,
        "rest_days": rest_days,
        "vs_prev_week": vs_prev_week,
        "daily_load": daily_load,
    })


# ── Weekly summary narrative endpoint (issue #1314) ──────────────────────────

@app.get("/api/weekly-summary")
def get_weekly_summary(
    week: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    """Return a coach-style weekly narrative + key facts.

    week: ISO date of the week's Monday (defaults to current week start).
    Response: {week_start, facts, narrative, source: "llm"|"fallback"}
    """
    from datetime import date as _date_cls, timedelta as _td
    from backend.services.weekly_summary import (
        assemble_facts,
        get_narrative,
        build_response,
    )
    from backend.services.guardrail import get_guardrail_result
    from backend.services.training_load import current_load, daily_tss_series as _dts
    from backend.services.training_verdict import compute_verdict

    uid = current_user.id

    if week is None:
        _bkk = ZoneInfo("Asia/Bangkok")
        today_bkk = _datetime.now(_bkk).date()
        week_start = today_bkk - _timedelta(days=today_bkk.weekday())
    else:
        try:
            week_start = _date_cls.fromisoformat(week)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid week format; use YYYY-MM-DD")

    week_end = week_start + _timedelta(days=6)
    prev_week_start = week_start - _timedelta(days=7)
    prev_week_end = week_start - _timedelta(days=1)

    with Session(engine) as session:
        from backend.models import PersonalRecord

        curr_workouts_orm = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= week_start,
                Workout.workout_date <= week_end,
            )
            .all()
        )
        prev_workouts_orm = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= prev_week_start,
                Workout.workout_date <= prev_week_end,
            )
            .all()
        )
        prs_orm = (
            session.query(PersonalRecord)
            .filter(
                PersonalRecord.user_id == uid,
                PersonalRecord.achieved_on >= week_start,
                PersonalRecord.achieved_on <= week_end,
            )
            .all()
        )

        def _w_dict(w):
            return {
                "workout_date": w.workout_date.isoformat() if w.workout_date else None,
                "tss": float(w.tss) if w.tss is not None else None,
                "distance_km": float(w.distance_km) if w.distance_km is not None else None,
                "duration_seconds": w.duration_seconds,
                "workout_type": w.workout_type or "",
            }

        curr_workouts = [_w_dict(w) for w in curr_workouts_orm]
        prev_workouts = [_w_dict(w) for w in prev_workouts_orm]
        prs = [
            {
                "track_name": pr.track_name,
                "track_key": pr.track_key,
                "value_numeric": str(pr.value_numeric),
                "achieved_on": pr.achieved_on.isoformat() if pr.achieved_on else None,
            }
            for pr in prs_orm
        ]

    # CTL/ATL/TSB/ACWR at week start and end — single source of truth
    # (backend/services/training_load.py; see docs/calculations/training-load.md).
    load_start = current_load(str(uid), as_of=prev_week_end)
    load_end = current_load(str(uid), as_of=week_end)

    # Guardrail flags for the current week
    guardrail = get_guardrail_result(str(uid), as_of_date=week_end)

    # Deterministic verdict (Part B) — computed here, in Python, from the
    # SAME snapshot load_end already is. The LLM never decides this; it only
    # explains it (see weekly_summary._build_prompt/validate_summary). Uses
    # week_end (capped at today) so a future-dated week query never asks
    # daily_tss_series for future days.
    _verdict_as_of = min(week_end, _today_bkk())
    _chronic_start = _verdict_as_of - _td(days=27)
    _chronic_series = _dts(str(uid), _chronic_start, _verdict_as_of)
    chronic_weekly = round(sum(v for _, v in _chronic_series) / 4.0, 1)
    with Session(engine) as _vsess:
        _readiness_today, _readiness_7d = _fetch_readiness_for_verdict(uid, _verdict_as_of, _vsess)
        _active_injuries = _fetch_active_injuries_for_verdict(uid, _vsess)
    verdict = compute_verdict(
        load_end,
        chronic_weekly=chronic_weekly,
        today=_verdict_as_of,
        readiness_today=_readiness_today,
        readiness_7d_mean=_readiness_7d,
        injury_log=_active_injuries,
    )
    if _verdict_as_of == _today_bkk():
        _upsert_verdict_history(uid, _verdict_as_of, verdict, readiness_score=_readiness_today)

    # Gap findings (issue #1378): query active findings for the week.
    # None when the analyzer has never run (key absent from facts → backward compat).
    # [] when analyzer ran but no active findings remain.
    from backend.models import GapFinding as _GapFinding
    with Session(engine) as _gfsess:
        _any_finding = _gfsess.query(_GapFinding).filter(
            _GapFinding.user_id == uid,
            _GapFinding.week_start == week_start,
        ).first()
        if _any_finding is not None:
            _active_findings_orm = (
                _gfsess.query(_GapFinding)
                .filter(
                    _GapFinding.user_id == uid,
                    _GapFinding.week_start == week_start,
                    _GapFinding.status == "active",
                )
                .order_by(_GapFinding.severity.desc())
                .all()
            )
            _gap_findings_for_facts = [
                {
                    "code": gf.code,
                    "severity": gf.severity,
                    "recommendation": gf.recommendation,
                    "evidence": gf.evidence or [],
                    "target": gf.target,
                }
                for gf in _active_findings_orm
            ]
        else:
            _gap_findings_for_facts = None

    facts = assemble_facts(
        week_start=week_start,
        current_workouts=curr_workouts,
        prev_workouts=prev_workouts,
        ctl_start=load_start["ctl"],
        ctl_end=load_end["ctl"],
        atl_start=load_start["atl"],
        atl_end=load_end["atl"],
        tsb_start=load_start["tsb"],
        tsb_end=load_end["tsb"],
        guardrail=guardrail,
        prs=prs,
        verdict=verdict,
        gap_findings=_gap_findings_for_facts,
    )

    narrative, source = get_narrative(user_id=str(uid), week_start=week_start.isoformat(), facts=facts)
    return JSONResponse(build_response(
        week_start=week_start.isoformat(),
        facts=facts,
        narrative=narrative,
        source=source,
    ))


# ── Home summary aggregator endpoint (issue #437) ────────────────────────────

_HOME_SUMMARY_LOG = _logging.getLogger(__name__)
_HOME_SUMMARY_TOP_N = 5


def _build_habits_block(uid, today_bkk, ws):
    """Return the habits block for the home summary, or None on any error."""
    week_dates = [ws + _timedelta(days=i) for i in range(7)]

    with Session(engine) as session:
        active_habits = (
            session.query(Habit)
            .filter(Habit.user_id == uid, Habit.is_archived.is_(False))
            .order_by(Habit.sort_order)
            .all()
        )
        all_logs = (
            session.query(HabitLog)
            .filter(HabitLog.user_id == uid, HabitLog.log_week_start == ws)
            .all()
        )

    if not active_habits:
        return None

    logs_by_habit: dict = {}
    for log in all_logs:
        logs_by_habit.setdefault(log.habit_id, []).append(log)

    daily_habits = [h for h in active_habits if h.tracking_type == "daily_checkmark"]

    # Compute day_scores for wheel
    num_daily = len(daily_habits)
    day_scores = []
    for d in week_dates:
        done = sum(
            1 for h in daily_habits
            if any(log.log_date == d for log in logs_by_habit.get(h.id, []))
        )
        day_scores.append({"date": d.isoformat(), "done": done, "of": num_daily})

    # Build wheel
    wheel = []
    for i, d in enumerate(week_dates):
        if d == today_bkk:
            state = "today"
        elif d > today_bkk:
            state = "future"
        else:
            ds = day_scores[i]
            if num_daily > 0 and ds["done"] == num_daily:
                state = "full"
            elif ds["done"] > 0:
                state = "partial"
            else:
                state = "zero"
        wheel.append({"date": d.isoformat(), "state": state})

    # Week totals
    elapsed_days = 0
    done_in_elapsed = 0
    done_total = 0
    for i, d in enumerate(week_dates):
        ds = day_scores[i]
        done_total += ds["done"]
        if d <= today_bkk:
            elapsed_days += 1
            done_in_elapsed += ds["done"]

    max_elapsed = num_daily * elapsed_days
    pct_elapsed = round(
        (done_in_elapsed / max_elapsed * 100.0) if max_elapsed > 0 else 0.0, 2
    )
    week_totals = {
        "daily_done": done_total,
        "daily_habits_count": num_daily,
        "pct_elapsed": pct_elapsed,
    }

    # Compute streaks for daily habits (one extra query, capped 365 days)
    from backend.services.habit_stats import _current_streak_from_dates as _cs
    streak_logs_by_habit: dict = {}
    if daily_habits:
        streak_lookback = today_bkk - _timedelta(days=365)
        with Session(engine) as _streak_session:
            streak_rows = (
                _streak_session.query(HabitLog)
                .filter(
                    HabitLog.user_id == uid,
                    HabitLog.habit_id.in_([h.id for h in daily_habits]),
                    HabitLog.log_date >= streak_lookback,
                    HabitLog.log_date <= today_bkk,
                )
                .all()
            )
        for lg in streak_rows:
            streak_logs_by_habit.setdefault(lg.habit_id, set()).add(lg.log_date)

    # Build daily_habits list with today_checked, week_count, streak, auto_fill_source
    daily_habits_data = []
    for h in daily_habits:
        habit_logs = logs_by_habit.get(h.id, [])
        logged_dates = {log.log_date for log in habit_logs}
        today_checked = today_bkk in logged_dates
        week_count = sum(1 for d in week_dates if d in logged_dates and d <= today_bkk)
        streak = _cs(today_bkk, streak_logs_by_habit.get(h.id, set()))
        daily_habits_data.append({
            "id": str(h.id),
            "name": h.name,
            "icon": h.icon,
            "color": h.color,
            "today_checked": today_checked,
            "week_count": week_count,
            "streak": streak,
            "auto_fill_source": h.auto_fill_source,
            "section": str(h.section) if h.section is not None else "general",
        })

    top_habits = daily_habits_data[:_HOME_SUMMARY_TOP_N]
    remaining_count = max(0, len(daily_habits_data) - _HOME_SUMMARY_TOP_N)

    return {
        "wheel": wheel,
        "pct_elapsed": pct_elapsed,
        "daily_habits": daily_habits_data,
        "week_totals": week_totals,
        "top_habits": top_habits,
        "remaining_count": remaining_count,
    }


def _build_weight_block(uid, today_bkk):
    """Return the weight block, or None when no active target exists."""
    # 36 covers the 14-point sparkline's own 7-day MA windows; the
    # current-weight rollup (seven_day_avg/weekly_rate_kg, below) needs its
    # own wider fetch since its wide-lookback fallback can reach back
    # _WEIGHT_ROLLUP_LOOKBACK_DAYS days from today-7 (weekly_rate_kg's as-of).
    fetch_from = today_bkk - _timedelta(days=max(36, _WEIGHT_ROLLUP_LOOKBACK_DAYS + 7))

    with Session(engine) as session:
        entries = (
            session.query(WeightEntry)
            .filter(
                WeightEntry.user_id == uid,
                WeightEntry.entry_date >= fetch_from,
            )
            .order_by(WeightEntry.entry_date.asc())
            .all()
        )
        active_target = (
            session.query(WeightTarget)
            .filter(WeightTarget.user_id == uid, WeightTarget.status == "active")
            .first()
        )

    if active_target is None:
        return None

    date_weights: dict = {}
    for e in entries:
        d = e.entry_date if isinstance(e.entry_date, _date) else _date.fromisoformat(str(e.entry_date))
        date_weights.setdefault(d, []).append(float(e.weight_kg))

    def _ma(day):
        """Chart-only helper (14-point sparkline) — does NOT back
        seven_day_avg/weekly_rate_kg below; those delegate to _weight_rollup
        so they can never disagree with compute_gap's basis."""
        vals = []
        for offset in range(7):
            di = day - _timedelta(days=6 - offset)
            if di in date_weights:
                vals.extend(date_weights[di])
        return round(sum(vals) / len(vals), 2) if vals else None

    logged_today = today_bkk in date_weights
    last_entry_kg = float(entries[-1].weight_kg) if entries else None
    current_kg = last_entry_kg

    # seven_day_avg / weekly_rate_kg: the headline "current weight" figures
    # delegate to _weight_rollup (>=2 entries in the trailing 7 days else a
    # wider-lookback average, never a single raw entry) — the same rule
    # compute_gap uses.
    _rollup_rows = [(d, w) for d, ws in date_weights.items() for w in ws]
    seven_day_avg = _weight_current_rollup(_rollup_rows, today_bkk)["current_kg"]
    rollup_7d_ago = _weight_current_rollup(_rollup_rows, today_bkk - _timedelta(days=7))["current_kg"]
    weekly_rate_kg = round(seven_day_avg - rollup_7d_ago, 2) if (seven_day_avg is not None and rollup_7d_ago is not None) else None

    # 14-point sparkline (recent trend)
    sparkline = []
    for i in range(14):
        day = today_bkk - _timedelta(days=13 - i)
        sparkline.append({"date": str(day), "value": _ma(day)})

    # 7-day plan sparkline
    plan_sparkline = []
    week_start = today_bkk - _timedelta(days=today_bkk.weekday())
    for i in range(7):
        day = week_start + _timedelta(days=i)
        plan_sparkline.append({
            "date": str(day),
            "plan_kg": float(round(_weight_plan_at(active_target, day), 2)),
        })

    # Gap analysis (inline to avoid extra DB session for compute_gap)
    target_w = float(active_target.target_weight_kg)
    start_w = float(active_target.start_weight_kg)
    basis_kg = seven_day_avg if seven_day_avg is not None else current_kg

    gap_kg = None
    gap_direction = "no_data"
    if basis_kg is not None:
        plan_today = float(round(_weight_plan_at(active_target, today_bkk), 2))
        raw_gap = round(basis_kg - plan_today, 2)
        gap_kg = raw_gap
        is_loss = target_w < start_w
        if abs(raw_gap) <= 0.2:
            gap_direction = "on_plan"
        elif is_loss:
            gap_direction = "behind" if raw_gap > 0 else "ahead"
        else:
            gap_direction = "ahead" if raw_gap > 0 else "behind"

    # Progress toward target
    total_kg = abs(start_w - target_w)
    if total_kg != 0 and current_kg is not None:
        kg_changed = abs(start_w - current_kg)
        progress_pct = round(min(max(kg_changed / total_kg * 100, 0), 100), 2)
    else:
        progress_pct = 100.0 if total_kg == 0 else None

    target_date = active_target.target_date if isinstance(active_target.target_date, _date) \
        else _date.fromisoformat(str(active_target.target_date))
    kg_to_go = round(abs(target_w - current_kg), 2) if current_kg is not None else None

    return {
        "current_kg": current_kg,
        "basis_kg": basis_kg,
        "gap_kg": gap_kg,
        "gap_direction": gap_direction,
        "sparkline": sparkline,
        "plan_sparkline": plan_sparkline,
        "seven_day_avg": seven_day_avg,
        "weekly_rate_kg": weekly_rate_kg,
        "progress_pct": progress_pct,
        "target_kg": target_w,
        "target_date": str(target_date),
        "kg_to_go": kg_to_go,
        "logged_today": logged_today,
        "last_entry_kg": last_entry_kg,
    }


def _build_readiness_block(uid, today_bkk):
    """Return readiness block for today, or {"logged": false} when no metrics exist."""
    baseline_end = today_bkk - _timedelta(days=1)
    rhr_baseline_start = today_bkk - _timedelta(days=_RDN_RHR_WINDOW)
    hrv_baseline_start = today_bkk - _timedelta(days=_RDN_HRV_WINDOW)

    with Session(engine) as session:
        metrics = (
            session.query(DailyMetric)
            .filter(DailyMetric.user_id == uid, DailyMetric.metric_date == today_bkk)
            .first()
        )
        baseline_rows = (
            session.query(DailyMetric)
            .filter(
                DailyMetric.user_id == uid,
                DailyMetric.metric_date >= rhr_baseline_start,
                DailyMetric.metric_date <= baseline_end,
            )
            .all()
        )

    if metrics is None:
        return {"logged": False}

    def _avg(vals):
        non_null = [v for v in vals if v is not None]
        return round(sum(non_null) / len(non_null), 2) if non_null else None

    hrv_baseline_vals = [float(r.hrv) for r in baseline_rows if r.hrv is not None and r.metric_date >= hrv_baseline_start]
    rhr_baseline_vals = [float(r.resting_hr) for r in baseline_rows if r.resting_hr is not None]
    hrv_7d_avg = _avg(hrv_baseline_vals) if hrv_baseline_vals else None
    rhr_30d_avg = _avg(rhr_baseline_vals)
    sleep_7d_avg = _avg([float(r.sleep_hours) for r in baseline_rows if r.sleep_hours is not None and r.metric_date >= hrv_baseline_start])

    result = _canonical_readiness(
        hrv=float(metrics.hrv) if metrics.hrv is not None else None,
        resting_hr=float(metrics.resting_hr) if metrics.resting_hr is not None else None,
        sleep_quality=float(metrics.sleep_quality) if metrics.sleep_quality is not None else None,
        energy=float(metrics.energy) if metrics.energy is not None else None,
        hrv_baseline=hrv_baseline_vals,
        rhr_baseline=rhr_baseline_vals,
    )

    if result is None:
        return {"logged": False}

    score = int(round(result.score))
    raw = result.raw_scores

    def _impact(key: str) -> str:
        v = raw.get(key, 50.0)
        if v > 50:
            return "positive"
        if v < 50:
            return "negative"
        return "neutral"

    factors = [
        {"factor": "hrv", "value": float(metrics.hrv) if metrics.hrv is not None else None,
         "impact": _impact("hrv"), "score": raw.get("hrv", 50.0)},
        {"factor": "rhr", "value": float(metrics.resting_hr) if metrics.resting_hr is not None else None,
         "impact": _impact("rhr"), "score": raw.get("rhr", 50.0)},
        {"factor": "sleep_quality", "value": float(metrics.sleep_quality) if metrics.sleep_quality is not None else None,
         "impact": _impact("sleep"), "score": raw.get("sleep", 50.0)},
        {"factor": "energy", "value": float(metrics.energy) if metrics.energy is not None else None,
         "impact": _impact("energy"), "score": raw.get("energy", 50.0)},
    ]
    top_factors = sorted(factors, key=lambda f: abs(f["score"] - 50), reverse=True)[:3]
    top_factors_clean = [{"factor": f["factor"], "value": f["value"], "impact": f["impact"]} for f in top_factors]

    explanation_facts = {
        "score": score,
        "label": _readiness_score_label(score),
        "sleep_hours": float(metrics.sleep_hours) if metrics.sleep_hours is not None else None,
        "hrv": float(metrics.hrv) if metrics.hrv is not None else None,
        "rhr": float(metrics.resting_hr) if metrics.resting_hr is not None else None,
        "sleep_quality": float(metrics.sleep_quality) if metrics.sleep_quality is not None else None,
        "energy": float(metrics.energy) if metrics.energy is not None else None,
        "mood": float(metrics.mood) if metrics.mood is not None else None,
        "sleep_hours_baseline": sleep_7d_avg,
        "hrv_baseline": hrv_7d_avg,
        "rhr_baseline": rhr_30d_avg,
    }
    from backend.services.readiness_explanation import get_readiness_explanation
    explanation = get_readiness_explanation(
        user_id=str(uid),
        target_date=str(today_bkk),
        facts=explanation_facts,
        fallback_factors=factors,
    )

    return {
        "logged": True,
        "score": score,
        "label": _readiness_score_label(score),
        "top_factors": top_factors_clean,
        "explanation": explanation,
        # Keys present in the canonical calculator's raw_scores after
        # baseline/missing renormalization: hrv, rhr, sleep, energy.
        "used_signals": sorted(raw.keys()),
    }


def _training_week_from_view(uid, today_bkk, ws):
    """Home ``training_week`` shape, read straight from week_view (#2051)."""
    from backend.services.week_view import week_view

    with Session(engine) as session:
        cur = week_view(session, uid, ws, today=today_bkk)
        prev = week_view(session, uid, ws - _timedelta(days=7), today=today_bkk)

    def _cnt(v):
        return sum(len(d["done"]) for d in v["days"])

    def _z2(v, days=None):
        vals = [x["zone2_minutes"] for d in (days or v["days"]) for x in d["done"] if x.get("zone2_minutes") is not None]
        return sum(vals) if vals else None

    km, pkm = cur["totals"]["km"], prev["totals"]["km"]
    z2, pz2 = _z2(cur), _z2(prev)
    daily = [
        {
            "date": d["date"],
            "tss": sum(x["tss"] for x in d["done"]) if d["done"] else None,
            "zone2_minutes": _z2(cur, [d]),
            "is_rest": not d["done"],
            "state": d["state"],
        }
        for d in cur["days"]
    ]
    return {
        "workouts_count": _cnt(cur),
        "distance_km": km if _cnt(cur) and km else None,
        "zone2_minutes": z2,
        "vs_last_week": {
            "workouts_count": _cnt(cur) - _cnt(prev),
            "distance_km": round((km or 0.0) - (pkm or 0.0), 3),
            "zone2_minutes": (z2 or 0) - (pz2 or 0),
        },
        "daily_load": daily,
    }


def _build_performance_block(uid):
    """Return top-3 PR tracks, or None when no records exist."""
    with Session(engine) as session:
        all_records = (
            session.query(PersonalRecord)
            .filter(
                PersonalRecord.user_id == uid,
                PersonalRecord.track_key.in_(_PR_DEFAULT_TRACKS),
            )
            .order_by(PersonalRecord.track_key, PersonalRecord.achieved_on.desc())
            .all()
        )

    grouped: dict = {}
    for r in all_records:
        grouped.setdefault(r.track_key, []).append(r)

    result = []
    for tk in _PR_DEFAULT_TRACKS:
        recs = grouped.get(tk, [])
        if not recs:
            continue
        meta = _PR_TRACK_META.get(tk, {})
        track_type = recs[0].track_type

        # PB: best-ever record (min time for time tracks, max value for weight tracks)
        if track_type == "time":
            pb_rec = min(recs, key=lambda r: float(r.value_numeric))
        else:
            pb_rec = max(recs, key=lambda r: float(r.value_numeric))

        pb_val = float(pb_rec.value_numeric)
        pb_fmt = _format_pr_time(pb_val) if track_type == "time" else _format_pr_weight(pb_val)

        most_recent = recs[0]  # ordered by achieved_on desc
        mr_val = float(most_recent.value_numeric)
        mr_fmt = _format_pr_time(mr_val) if track_type == "time" else _format_pr_weight(mr_val)

        # improvement vs pb
        if mr_val == pb_val:
            improvement = "—"
        elif track_type == "time":
            pct = (pb_val - mr_val) / pb_val * 100
            improvement = f"{pct:+.1f}%" if pct != 0 else "—"
        else:
            pct = (mr_val - pb_val) / pb_val * 100
            improvement = f"{pct:+.1f}%" if pct != 0 else "—"

        result.append({
            "name": recs[0].track_name,
            "track_meta": {"track_type": track_type, **meta},
            "pb_value_formatted": pb_fmt,
            "pb_date": pb_rec.achieved_on.isoformat() if pb_rec.achieved_on else None,
            "most_recent_formatted": mr_fmt,
            "improvement_vs_pb": improvement,
        })

    return result if result else None


def _build_recent_workouts_block(uid, today_bkk):
    """Return the most recent workouts (up to 12), or empty list when none exist.

    The Home "Next + Recent" card sizes itself to its grid track and backfills
    with recent workouts to fill the space (see loadRecentWorkoutsCard), so it
    needs more than the old fixed 3 to work with; the frontend caps how many it
    actually shows based on available card height.
    """
    with Session(engine) as session:
        rows = (
            session.query(Workout)
            .filter(Workout.user_id == uid)
            .order_by(Workout.workout_date.desc(), Workout.created_at.desc())
            .limit(12)
            .all()
        )

    def _rel(d):
        delta = (today_bkk - d).days
        if delta == 0:
            return "Today"
        if delta == 1:
            return "Yesterday"
        if delta < 7:
            return f"{delta} days ago"
        return d.isoformat()

    def _summary(w):
        parts = []
        try:
            if w.distance_km is not None:
                parts.append(f"{float(w.distance_km):.1f} km")
        except Exception:
            pass
        try:
            if w.duration_seconds is not None:
                mins = int(w.duration_seconds) // 60
                parts.append(f"{mins} min")
        except Exception:
            pass
        return " · ".join(parts) if parts else ""

    result = []
    for w in rows:
        try:
            z2 = int(w.zone2_minutes) if getattr(w, "zone2_minutes", None) is not None else None
        except Exception:
            z2 = None
        result.append({
            "name": getattr(w, "name", None) or getattr(w, "workout_type", "Workout"),
            "workout_type": getattr(w, "workout_type", None),
            "relative_day": _rel(w.workout_date),
            "summary": _summary(w),
            "zone2_minutes": z2,
        })
    return result


def _build_sleep_block(uid, today_bkk):
    """Return last-night sleep data, or {"logged": false} when not logged."""
    with Session(engine) as session:
        metrics = (
            session.query(DailyMetric)
            .filter(DailyMetric.user_id == uid, DailyMetric.metric_date == today_bkk)
            .first()
        )

    if metrics is None or metrics.sleep_hours is None:
        return {"logged": False}

    return {
        "logged": True,
        "hours": float(metrics.sleep_hours),
        "quality": int(metrics.sleep_quality) if metrics.sleep_quality is not None else None,
    }


@app.get("/api/home/summary")
def get_home_summary(current_user: User = Depends(resolve_user)):
    """Aggregated home-page summary: all seven data blocks in one request.

    Each block is computed independently; a failure in one block returns null
    for that block without affecting the rest. All date/time boundaries use
    Asia/Bangkok (UTC+7).
    """
    uid = current_user.id

    _BKK = ZoneInfo("Asia/Bangkok")
    today_bkk: _date = _datetime.now(_BKK).date()
    ws = _week_start_bangkok(today_bkk)

    with Session(engine) as session:
        user = session.get(User, uid)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    habits_block = None
    try:
        habits_block = _build_habits_block(uid, today_bkk, ws)
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary habits block error for user %s: %s", uid, _e)

    weight_block = None
    try:
        weight_block = _build_weight_block(uid, today_bkk)
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary weight block error for user %s: %s", uid, _e)

    readiness_block = None
    try:
        readiness_block = _build_readiness_block(uid, today_bkk)
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary readiness block error for user %s: %s", uid, _e)

    training_week_block = None
    try:
        training_week_block = _training_week_from_view(uid, today_bkk, ws)
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary training_week block error for user %s: %s", uid, _e)

    performance_block = None
    try:
        # Phase B: athlete Endurance/Speed scores (what HomeRTS actually renders).
        # Replaces the unused PR-tracks block that no Home JS read.
        performance_block = _resp_json_or_none(
            get_athlete_performance(str(uid), user=current_user)
        )
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary performance block error for user %s: %s", uid, _e)

    recent_workouts_block = None
    try:
        recent_workouts_block = _build_recent_workouts_block(uid, today_bkk)
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary recent_workouts block error for user %s: %s", uid, _e)

    sleep_block = None
    try:
        sleep_block = _build_sleep_block(uid, today_bkk)
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary sleep block error for user %s: %s", uid, _e)

    week_days = None
    try:
        week_end = ws + _timedelta(days=6)
        sessions = _resp_json_or_none(
            get_planned_sessions(
                from_date=ws.isoformat(), to_date=week_end.isoformat(), user=current_user
            )
        )
        week_days = (sessions or {}).get("days") or []
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary week_days block error for user %s: %s", uid, _e)
        week_days = []

    training_load = None
    try:
        training_load = _resp_json_or_none(get_readiness(user=current_user))
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary training_load block error for user %s: %s", uid, _e)

    if isinstance(readiness_block, dict) and training_load is not None:
        readiness_block = dict(readiness_block)
        readiness_block["training_load"] = training_load

    race_block = None
    try:
        race_block = _home_slim_primary_race(current_user)
    except Exception as _e:
        _HOME_SUMMARY_LOG.error("home/summary race block error for user %s: %s", uid, _e)

    return JSONResponse({
        "habits": habits_block,
        "weight": weight_block,
        "readiness": readiness_block,
        "training_week": training_week_block,
        "performance": performance_block,
        "recent_workouts": recent_workouts_block,
        "sleep": sleep_block,
        "week_days": week_days,
        "race": race_block,
    })


def _home_slim_primary_race(user) -> dict | None:
    """Primary A-race fields for the Home race card — never cold-computes the
    full plan bundle. Prefer a warm ``computed_cache``; else metadata only.
    """
    today = _today_bkk()
    with Session(engine) as session:
        plan = (
            session.query(TrainingPlan)
            .filter(TrainingPlan.user_id == user.id)
            .order_by(TrainingPlan.created_at.asc())
            .first()
        )
        races = []
        if plan and isinstance(plan.computed_cache, dict):
            races = plan.computed_cache.get("races") or []
        primary = None
        for r in races:
            if not isinstance(r, dict):
                continue
            if r.get("type") == "race" and r.get("priority") == "A" and r.get("status") != "done":
                primary = r
                break
        if primary is None:
            for r in races:
                if isinstance(r, dict) and r.get("type") == "race" and r.get("status") != "done":
                    primary = r
                    break
        if primary is not None:
            return {
                "id": primary.get("id"),
                "name": primary.get("name"),
                "date": primary.get("date"),
                "distance": primary.get("distance"),
                "priority": primary.get("priority"),
                "status": primary.get("status"),
                "type": primary.get("type"),
                "created_at": primary.get("created_at"),
                "goal_time_seconds": primary.get("goal_time_seconds"),
                "computed": primary.get("computed") or {},
            }

        # Cold path: race row only (no readiness recompute on the Home request).
        rows = (
            session.query(Race)
            .filter(
                Race.user_id == user.id,
                Race.race_type == "race",
                Race.status != "done",
                Race.race_date >= today,
            )
            .order_by(Race.race_date.asc())
            .all()
        )
        row = next((r for r in rows if r.priority == "A"), rows[0] if rows else None)
        if row is None:
            return None
        return {
            "id": str(row.id),
            "name": row.name,
            "date": row.race_date.isoformat() if row.race_date else None,
            "distance": float(row.distance_km) if row.distance_km is not None else None,
            "priority": row.priority,
            "status": row.status,
            "type": row.race_type,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "goal_time_seconds": row.goal_time_seconds,
            "computed": {"estimate": None},
        }


# ── Habit endpoints ───────────────────────────────────────────────────────────
from backend.services import habits_repo as _habits_repo  # noqa: E402

_VALID_TRACKING_TYPES = frozenset({
    "daily_checkmark", "weekly_count", "weekly_minutes", "weekly_quantity",
})
_VALID_AUTO_FILL_SOURCES = frozenset({
    "workout.zone2_minutes", "workout.run_count", "workout.lift_count",
    "workout.total_duration_minutes", "workout.distance_km",
    "coach.stretch_daily",
    "sleep.hours_min",
})

_CHECKLIST_ROLE_VALUES = frozenset({"core", "optional", "off"})


def _habit_checklist_role(h: Habit) -> str:
    role = getattr(h, "checklist_role", None)
    if isinstance(role, str) and role in _CHECKLIST_ROLE_VALUES:
        return role
    return "core"


def _habit_dict(h: Habit) -> dict:
    return {
        "id": str(h.id),
        "user_id": str(h.user_id),
        "name": h.name,
        "description": h.description,
        "tracking_type": h.tracking_type,
        "weekly_target": float(h.weekly_target) if h.weekly_target is not None else None,
        "unit": h.unit,
        "auto_fill_source": h.auto_fill_source,
        "icon": h.icon,
        "color": h.color,
        "sort_order": h.sort_order,
        "is_archived": h.is_archived,
        "section": str(h.section) if h.section is not None else "general",
        "checklist_role": _habit_checklist_role(h),
        "created_at": h.created_at.isoformat() if h.created_at else None,
        "updated_at": h.updated_at.isoformat() if h.updated_at else None,
    }


def _habit_dict_v2(h: Habit) -> dict:
    """Return a habit dict that includes both v2 fields and legacy fields."""
    try:
        tv = float(h.target_value) if h.target_value is not None else None
    except (TypeError, ValueError):
        tv = None
    try:
        wt = float(h.weekly_target) if h.weekly_target is not None else None
    except (TypeError, ValueError):
        wt = None
    return {
        "id": str(h.id),
        "user_id": str(h.user_id),
        "name": h.name,
        # v2 fields
        "habit_type": str(h.habit_type) if h.habit_type is not None else None,
        "schedule_type": str(h.schedule_type) if h.schedule_type is not None else None,
        "target_value": tv,
        "unit": h.unit,
        "active": bool(h.active),
        "display_order": h.display_order,
        # legacy fields retained for backward compat
        "tracking_type": h.tracking_type,
        "weekly_target": wt,
        "sort_order": h.sort_order,
        "is_archived": h.is_archived,
        "description": h.description,
        "icon": h.icon,
        "color": h.color,
        "auto_fill_source": h.auto_fill_source,
        "section": str(h.section) if h.section is not None else "general",
        "checklist_role": _habit_checklist_role(h),
        "created_at": h.created_at.isoformat() if h.created_at else None,
        "updated_at": h.updated_at.isoformat() if h.updated_at else None,
    }


def _habit_log_dict_v2(log: HabitLog) -> dict:
    """Return a habit log dict for the v2 API surface."""
    try:
        value = float(log.value) if log.value is not None else None
    except (TypeError, ValueError):
        value = None
    return {
        "id": str(log.id),
        "habit_id": str(log.habit_id),
        "user_id": str(log.user_id),
        "log_date": log.log_date.isoformat() if log.log_date else None,
        "value": value,
        "note": log.note,
        "created_at": log.created_at.isoformat() if log.created_at else None,
        "updated_at": log.updated_at.isoformat() if log.updated_at else None,
    }


_VALID_SECTION_VALUES = frozenset(("training", "general"))


def _validate_habit_business_rules(
    tracking_type: Optional[str],
    weekly_target: Optional[float],
    auto_fill_source: Optional[str],
    habit_type: Optional[str] = None,
    schedule_type: Optional[str] = None,
    target_value: Optional[float] = None,
    section: Optional[str] = None,
    checklist_role: Optional[str] = None,
) -> None:
    # v2 enum validations
    if checklist_role is not None and checklist_role not in _CHECKLIST_ROLE_VALUES:
        raise HTTPException(
            status_code=422,
            detail={
                "error": f"checklist_role must be one of {sorted(_CHECKLIST_ROLE_VALUES)}",
                "details": "",
            },
        )
    if section is not None and section not in _VALID_SECTION_VALUES:
        raise HTTPException(
            status_code=422,
            detail={"error": f"section must be one of {sorted(_VALID_SECTION_VALUES)}", "details": ""},
        )
    if habit_type is not None and habit_type not in _habits_repo.HABIT_TYPE_VALUES:
        raise HTTPException(
            status_code=422,
            detail={"error": f"habit_type must be one of {sorted(_habits_repo.HABIT_TYPE_VALUES)}", "details": ""},
        )
    if schedule_type is not None and schedule_type not in _habits_repo.SCHEDULE_TYPE_VALUES:
        raise HTTPException(
            status_code=422,
            detail={"error": f"schedule_type must be one of {sorted(_habits_repo.SCHEDULE_TYPE_VALUES)}", "details": ""},
        )
    if target_value is not None and target_value <= 0:
        raise HTTPException(
            status_code=422,
            detail={"error": "target_value must be positive", "details": ""},
        )
    # legacy validations
    if tracking_type is not None and tracking_type not in _VALID_TRACKING_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"tracking_type must be one of {sorted(_VALID_TRACKING_TYPES)}",
        )
    if weekly_target is not None and tracking_type is not None:
        if tracking_type == "daily_checkmark":
            if not (1 <= weekly_target <= 7):
                raise HTTPException(
                    status_code=422,
                    detail="weekly_target for daily_checkmark must be between 1 and 7",
                )
        elif tracking_type.startswith("weekly_"):
            if weekly_target <= 0:
                raise HTTPException(
                    status_code=422,
                    detail="weekly_target for weekly_* types must be > 0",
                )
    if auto_fill_source is not None and auto_fill_source not in _VALID_AUTO_FILL_SOURCES:
        raise HTTPException(
            status_code=422,
            detail=f"auto_fill_source must be one of {sorted(_VALID_AUTO_FILL_SOURCES)}",
        )


class HabitIn(BaseModel):
    name: str = Field(..., max_length=100)
    tracking_type: Optional[str] = None  # legacy (formerly required)
    habit_type: Optional[str] = None     # v2
    schedule_type: Optional[str] = None  # v2
    target_value: Optional[float] = None  # v2
    section: Optional[str] = None        # 'training' | 'general'
    description: Optional[str] = None
    weekly_target: Optional[float] = None
    unit: Optional[str] = None
    auto_fill_source: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    checklist_role: Optional[str] = None


class HabitPatch(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    habit_type: Optional[str] = None    # v2
    schedule_type: Optional[str] = None  # v2
    target_value: Optional[float] = None  # v2
    active: Optional[bool] = None        # v2
    display_order: Optional[int] = None  # v2
    section: Optional[str] = None        # 'training' | 'general'
    description: Optional[str] = None
    weekly_target: Optional[float] = None
    unit: Optional[str] = None
    auto_fill_source: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    sort_order: Optional[int] = None
    is_archived: Optional[bool] = None
    checklist_role: Optional[str] = None


class HabitReorderIn(BaseModel):
    sort_order: int


class HabitLogIn(BaseModel):
    habit_id: str
    user_id: Optional[str] = None
    logged_date: str  # YYYY-MM-DD


class HabitLogUpsertIn(BaseModel):
    habit_id: str
    log_date: str  # YYYY-MM-DD
    value: float
    note: Optional[str] = None


@app.get("/api/habits/summary")
def get_habits_summary(user: User = Depends(resolve_user)):
    """Return each active habit with streak and 30-day consistency stats."""
    from datetime import timedelta as _td
    today = _today_bkk()
    window_start = today - _td(days=29)

    with Session(engine) as session:
        active_habits = (
            session.query(Habit)
            .filter(
                Habit.user_id == user.id,
                Habit.is_archived.is_(False),
                Habit.active.is_(True),
            )
            .order_by(Habit.sort_order)
            .all()
        )

        if not active_habits:
            return JSONResponse({"habits": [], "reason": "No active habits found"})

        habit_ids = [h.id for h in active_habits]
        all_logs = (
            session.query(HabitLog)
            .filter(
                HabitLog.habit_id.in_(habit_ids),
                HabitLog.user_id == user.id,
            )
            .all()
        )

    logs_by_habit: dict = {}
    for log in all_logs:
        logs_by_habit.setdefault(log.habit_id, []).append(log)

    result = []
    for habit in active_habits:
        habit_logs = logs_by_habit.get(habit.id, [])
        streak_data = compute_streak(habit, habit_logs, today)
        consistency_data = compute_consistency(habit, habit_logs, window_start, today)
        entry = _habit_dict(habit)
        # No streaks near food (spec D8). Suppressed in the PAYLOAD, not the
        # template: a frontend guard is one refactor away from being dropped,
        # and the whole point is that a missed meal must never read as a broken
        # streak. is_food_habit() existed for this and had zero callers (#1600).
        food = _is_food_habit(habit)
        entry["current_streak"] = 0 if food else streak_data["current_streak"]
        entry["longest_streak"] = 0 if food else streak_data["longest_streak"]
        entry["streak_suppressed"] = food
        entry["consistency_percent"] = consistency_data["consistency_percent"]
        result.append(entry)

    # Correlation sentences — what the habit surface shows INSTEAD of streaks.
    # habit_evidence.py's own docstring calls itself exactly that, and
    # lean-program.md describes it rendering here, but nothing outside
    # coach_export ever built it (#1608). Combined with the streak bug (#1600)
    # the live app did the inverse of the design: fire-streaks on the food
    # habits, and never the sentence meant to replace them.
    #
    # Silence is correct when a comparison isn't readable — build_user_evidence
    # returns only readable ones, because "not enough data yet" three times is
    # worse than saying nothing. Best-effort: evidence is decoration, and a
    # failure here must not cost the athlete their habit grid.
    evidence: list = []
    try:
        from backend.services.habit_evidence import build_user_evidence

        with Session(engine) as _ev_session:
            evidence = build_user_evidence(_ev_session, user.id, today)
    except Exception:
        _logging.getLogger(__name__).warning(
            "habit evidence unavailable for user %s", user.id, exc_info=True
        )

    return JSONResponse({"habits": result, "evidence": evidence})


@app.get("/api/habits")
def get_habits(
    include_archived: bool = False,
    active: Optional[bool] = Query(None),
    user: User = Depends(resolve_user),
):
    with Session(engine) as session:
        from backend.services.checklist_habits import ensure_sleep_habit
        from backend.services.coach_habit_targets import ensure_coach_tracked_habits
        from backend.services.goal_habits import ensure_goal_habits

        ensure_coach_tracked_habits(session, user.id)
        # The lean program's three goal habits (weigh-in, protein-first,
        # long-run fuel). Idempotent and adopt-not-duplicate, so opening this
        # page is the whole bootstrap — the same shape as the line above.
        ensure_goal_habits(session, user.id)
        ensure_sleep_habit(session, user.id)
        session.commit()
        q = session.query(Habit).filter(Habit.user_id == user.id)
        if active is not None:
            # v2: filter by active field
            q = q.filter(Habit.active == active)
        elif not include_archived:
            # legacy: exclude is_archived habits
            q = q.filter(Habit.is_archived.is_(False))
        rows = q.order_by(Habit.sort_order).all()
        visible = [
            r for r in rows
            if include_archived or _habit_checklist_role(r) != "off"
        ]
        return JSONResponse([_habit_dict(r) for r in visible])


@app.post("/api/habits", status_code=201)
def post_habit(body: HabitIn, user: User = Depends(resolve_user)):
    if not body.tracking_type and not body.habit_type:
        return JSONResponse(
            status_code=422,
            content={"error": "Either tracking_type or habit_type must be provided", "details": ""},
        )
    _validate_habit_business_rules(
        tracking_type=body.tracking_type,
        weekly_target=body.weekly_target,
        auto_fill_source=body.auto_fill_source,
        habit_type=body.habit_type,
        schedule_type=body.schedule_type,
        target_value=body.target_value,
        section=body.section,
        checklist_role=body.checklist_role,
    )
    with Session(engine) as session:
        if body.auto_fill_source is not None:
            existing = (
                session.query(Habit)
                .filter(
                    Habit.user_id == user.id,
                    Habit.auto_fill_source == body.auto_fill_source,
                    Habit.is_archived.is_(False),
                )
                .first()
            )
            if existing is not None:
                return JSONResponse(
                    status_code=409,
                    content={
                        "error": "A habit with this auto_fill_source already exists",
                        "existing_habit_id": str(existing.id),
                    },
                )
        existing_name = (
            session.query(Habit)
            .filter(
                Habit.user_id == user.id,
                Habit.name == body.name.strip(),
                Habit.is_archived.is_(False),
            )
            .first()
        )
        if existing_name is not None:
            return JSONResponse(
                status_code=409,
                content={
                    "error": "An active habit with this name already exists",
                    "existing_habit_id": str(existing_name.id),
                },
            )
        try:
            habit = _habits_repo.create_habit(session, user.id, body.model_dump())
        except sa_exc.IntegrityError:
            # Backstop for the same race the two pre-checks above narrow but
            # cannot close (#1604 — matches ensure_goal_habits' fix): the two
            # partial unique indexes on habits((user_id, auto_fill_source))
            # and ((user_id, name)), both WHERE is_archived = false, are what
            # actually prevent the duplicate; this just turns the resulting
            # IntegrityError into a clean 409 instead of a 500.
            session.rollback()
            return JSONResponse(
                status_code=409,
                content={"error": "A habit with this name or auto_fill_source already exists"},
            )
        return JSONResponse(status_code=201, content=_habit_dict_v2(habit))


@app.patch("/api/habits/{habit_id}")
async def patch_habit(habit_id: str, request: Request, user: User = Depends(resolve_user)):
    try:
        raw = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")
    if "user_id" in raw or "tracking_type" in raw:
        raise HTTPException(status_code=422, detail="user_id and tracking_type cannot be updated")
    try:
        body = HabitPatch(**raw)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    # v2 + legacy validations
    _validate_habit_business_rules(
        tracking_type=None,
        weekly_target=None,
        auto_fill_source=body.auto_fill_source,
        habit_type=body.habit_type,
        schedule_type=body.schedule_type,
        target_value=body.target_value,
        section=body.section,
        checklist_role=body.checklist_role,
    )
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        try:
            habit = _habits_repo.update_habit(session, hid, user.id, body.model_dump(exclude_none=True))
        except sa_exc.IntegrityError:
            # A rename or un-archive (is_archived: false) collided with the
            # partial unique indexes on habits((user_id, name)) or
            # ((user_id, auto_fill_source)), both WHERE is_archived = false
            # (#1604). Same backstop as post_habit's — 409, not a 500.
            session.rollback()
            raise HTTPException(
                status_code=409,
                detail="An active habit with this name or auto_fill_source already exists",
            )
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        return JSONResponse(_habit_dict_v2(habit))


@app.delete("/api/habits/{habit_id}")
def delete_habit(
    habit_id: str,
    hard: bool = False,
    user: User = Depends(resolve_user),
):
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        habit = session.get(Habit, hid)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        if habit.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        if hard:
            session.query(HabitLog).filter(HabitLog.habit_id == hid).delete(
                synchronize_session=False
            )
            session.delete(habit)
            session.commit()
            return JSONResponse({"ok": True})
        else:
            habit = _habits_repo.archive_habit(session, hid, user.id)
            return JSONResponse(_habit_dict_v2(habit))


@app.post("/api/habits/{habit_id}/reorder")
def reorder_habit(
    habit_id: str,
    body: HabitReorderIn,
    user: User = Depends(resolve_user),
):
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        habit = session.get(Habit, hid)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        if habit.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        habit.sort_order = body.sort_order
        habit.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(habit)
        return JSONResponse(_habit_dict(habit))


# ── Habit log + progress endpoints (issue #388) ───────────────────────────────

def _bangkok_today() -> _date:
    return _datetime.now(ZoneInfo("Asia/Bangkok")).date()


def _week_start_bangkok(d: _date) -> _date:
    """Monday of the week containing d."""
    return d - _timedelta(days=d.weekday())


def _habit_log_dict(log: HabitLog) -> dict:
    return {
        "id": str(log.id),
        "habit_id": str(log.habit_id),
        "user_id": str(log.user_id),
        "log_date": log.log_date.isoformat(),
        "log_week_start": log.log_week_start.isoformat(),
        "value": float(log.value) if log.value is not None else None,
        "notes": log.notes,
        "source": log.source,
        "created_at": log.created_at.isoformat() if log.created_at else None,
        "updated_at": log.updated_at.isoformat() if log.updated_at else None,
    }


class HabitLogCreateIn(BaseModel):
    log_date: Optional[_date] = None
    value: Optional[float] = None
    notes: Optional[str] = None
    mode: str = "set"  # "set" or "add"


def _validate_backfill_window(log_date: _date) -> None:
    """Raise 422 if log_date is outside the current Bangkok week (Mon–today)."""
    today = _bangkok_today()
    week_monday = _week_start_bangkok(today)
    if log_date > today:
        raise HTTPException(
            status_code=422,
            detail={"error_code": "future_date"},
        )
    if log_date < week_monday:
        raise HTTPException(
            status_code=422,
            detail={"error_code": "past_week_locked", "message": "Past weeks are read-only"},
        )


def _validated_backfill_date(date: str = Query(...)) -> _date:
    """FastAPI dependency: parse a date query param and validate it against the backfill window.

    Raises 400 for unparseable strings; delegates window checks to _validate_backfill_window.
    Reusable by any endpoint that receives a date as a query string and needs backfill enforcement.
    """
    try:
        log_date = _date.fromisoformat(date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format; use YYYY-MM-DD")
    _validate_backfill_window(log_date)
    return log_date


def _get_computed_logs_from_workouts(workouts: list, auto_fill_source: str) -> list:
    """Compute autofill log entries from a pre-loaded workout list (pure, no DB).

    Used by both the per-habit progress endpoint (after DB query) and the week
    batch endpoint (after a single bulk workout fetch).
    """
    from collections import defaultdict
    date_values: dict = defaultdict(float)

    if auto_fill_source == "workout.zone2_minutes":
        for w in workouts:
            if w.zone2_minutes:
                date_values[w.workout_date.isoformat()] += float(w.zone2_minutes)
    elif auto_fill_source == "workout.run_count":
        for w in workouts:
            if "run" in (w.workout_type or "").lower():
                date_values[w.workout_date.isoformat()] += 1.0
    elif auto_fill_source == "workout.lift_count":
        # See backend/utils/workout_types — writes normalise to "strength", so
        # a substring test for "lift" never matched (issue #1607).
        for w in workouts:
            if _is_strength_workout(w.workout_type):
                date_values[w.workout_date.isoformat()] += 1.0
    elif auto_fill_source == "workout.total_duration_minutes":
        for w in workouts:
            if w.duration_seconds:
                date_values[w.workout_date.isoformat()] += w.duration_seconds / 60.0
    elif auto_fill_source == "workout.distance_km":
        for w in workouts:
            if w.distance_km:
                date_values[w.workout_date.isoformat()] += float(w.distance_km)

    return [
        {"date": d, "value": v, "source": auto_fill_source}
        for d, v in sorted(date_values.items())
    ]


def _get_computed_logs(
    session,
    user_id,
    week_start: _date,
    week_end: _date,
    auto_fill_source: str,
) -> list:
    """Derive per-date computed log entries from workouts for the given week."""
    base_q = session.query(Workout).filter(
        Workout.user_id == user_id,
        Workout.workout_date >= week_start,
        Workout.workout_date <= week_end,
    )

    if auto_fill_source == "workout.zone2_minutes":
        workouts = base_q.filter(Workout.zone2_minutes > 0).all()
    elif auto_fill_source == "workout.run_count":
        workouts = base_q.filter(Workout.workout_type.ilike("%run%")).all()
    elif auto_fill_source == "workout.lift_count":
        # SQL-side twin of _is_strength_workout. ilike("%lift%") missed every
        # row written as "strength" (issue #1607).
        workouts = base_q.filter(
            or_(*[Workout.workout_type.ilike(p) for p in _STRENGTH_SQL_PATTERNS])
        ).all()
    elif auto_fill_source == "workout.total_duration_minutes":
        workouts = base_q.filter(Workout.duration_seconds.isnot(None)).all()
    elif auto_fill_source == "workout.distance_km":
        workouts = base_q.filter(Workout.distance_km.isnot(None)).all()
    else:
        return []

    return _get_computed_logs_from_workouts(workouts, auto_fill_source)


def _aggregate_weekly_progress(manual_log_rows: list, computed_logs: list, weekly_target) -> dict:
    """Shared math: aggregate weekly progress from pre-loaded log data (no DB).

    Applies manual_override precedence: a log with source='manual_override' on
    a date that also has computed contributions replaces (not adds to) those
    computed values for that date only.

    Returns dict with keys: current_value, target, pct, is_complete.
    """
    manual_by_date: dict = {}
    for log in manual_log_rows:
        # workout_autofill rows are persisted only to drive the daily grid; the
        # live computed_logs already represents those workout values, so counting
        # the stored rows here too would double-count (issue: zone-2 172 vs ~100).
        if getattr(log, "source", None) == "workout_autofill":
            continue
        d = log.log_date.isoformat()
        if d not in manual_by_date:
            manual_by_date[d] = {"value": 0.0, "has_override": False}
        manual_by_date[d]["value"] += float(log.value)
        if log.source == "manual_override":
            manual_by_date[d]["has_override"] = True

    computed_by_date: dict = {}
    for entry in computed_logs:
        d = entry["date"]
        computed_by_date[d] = computed_by_date.get(d, 0.0) + entry["value"]

    current_value = 0.0
    for d in set(manual_by_date) | set(computed_by_date):
        m = manual_by_date.get(d, {"value": 0.0, "has_override": False})
        c = computed_by_date.get(d, 0.0)
        if m["has_override"]:
            current_value += m["value"]
        else:
            current_value += m["value"] + c

    target = float(weekly_target) if weekly_target is not None else None
    pct = None
    if target is not None and target > 0:
        pct = min(100.0, max(0.0, (current_value / target) * 100.0))
    is_complete = (current_value >= target) if target is not None else False

    return {
        "current_value": current_value,
        "target": target,
        "pct": pct,
        "is_complete": is_complete,
    }


@app.post("/api/habits/{habit_id}/log", status_code=201)
def post_habit_log_entry(
    habit_id: str,
    body: HabitLogCreateIn,
    user: User = Depends(resolve_user),
):
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        habit = session.get(Habit, hid)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        if habit.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        log_date = body.log_date if body.log_date is not None else _bangkok_today()
        _validate_backfill_window(log_date)
        is_checkmark = habit.tracking_type == "daily_checkmark"
        submitted_value = body.value if body.value is not None else 1.0
        log_week_start = _week_start_bangkok(log_date)
        existing = (
            session.query(HabitLog)
            .filter(HabitLog.habit_id == hid, HabitLog.log_date == log_date)
            .first()
        )
        if existing is not None:
            if is_checkmark:
                new_value = 1.0
            elif body.mode == "add":
                new_value = float(existing.value or 0) + submitted_value
            else:
                new_value = submitted_value
            if not is_checkmark and not (0 < new_value <= 10000):
                raise HTTPException(status_code=422, detail={"error_code": "value_out_of_range"})
            existing.value = new_value
            existing.notes = body.notes
            existing.updated_at = _datetime.now(_timezone.utc)
            session.commit()
            session.refresh(existing)
            saved_log = existing
        else:
            value = 1.0 if is_checkmark else submitted_value
            if not is_checkmark and not (0 < value <= 10000):
                raise HTTPException(status_code=422, detail={"error_code": "value_out_of_range"})
            log = HabitLog(
                habit_id=hid,
                user_id=user.id,
                log_date=log_date,
                log_week_start=log_week_start,
                value=value,
                notes=body.notes,
                source="manual",
            )
            session.add(log)
            session.commit()
            session.refresh(log)
            saved_log = log
        current_week_start = _week_start_bangkok(_bangkok_today())
        week_logs = (
            session.query(HabitLog)
            .filter(
                HabitLog.habit_id == hid,
                HabitLog.log_week_start == current_week_start,
            )
            .all()
        )
        week_current_value = sum(
            float(lg.value) for lg in week_logs if lg.value is not None
        )
        result = _habit_log_dict(saved_log)
        result["week_current_value"] = week_current_value
        return JSONResponse(status_code=201, content=result)


@app.delete("/api/habits/{habit_id}/log", status_code=204)
def delete_habit_log_entry(
    habit_id: str,
    log_date: _date = Depends(_validated_backfill_date),
    user: User = Depends(resolve_user),
):
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        habit = session.get(Habit, hid)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        if habit.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        log = (
            session.query(HabitLog)
            .filter(HabitLog.habit_id == hid, HabitLog.log_date == log_date)
            .first()
        )
        if log is None:
            raise HTTPException(status_code=404, detail="Log entry not found")
        session.delete(log)
        session.commit()
    return Response(status_code=204)


@app.get("/api/habits/{habit_id}/progress")
def get_habit_progress(
    habit_id: str,
    week_start: Optional[str] = Query(None),
    user: User = Depends(resolve_user),
):
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        habit = session.get(Habit, hid)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        if habit.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        if week_start is not None:
            try:
                ws = _date.fromisoformat(week_start)
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid week_start format")
        else:
            ws = _week_start_bangkok(_bangkok_today())
        we = ws + _timedelta(days=6)
        manual_log_rows = (
            session.query(HabitLog)
            .filter(HabitLog.habit_id == hid, HabitLog.log_week_start == ws)
            .all()
        )
        manual_logs = [
            {
                "date": log.log_date.isoformat(),
                "value": float(log.value),
                "notes": log.notes or "",
            }
            for log in manual_log_rows
        ]
        computed_logs: list = []
        if habit.auto_fill_source:
            computed_logs = _get_computed_logs(session, user.id, ws, we, habit.auto_fill_source)
        progress = _aggregate_weekly_progress(manual_log_rows, computed_logs, habit.weekly_target)
        return JSONResponse({
            "habit": _habit_dict(habit),
            "week_start": ws.isoformat(),
            "week_end": we.isoformat(),
            "target": progress["target"],
            "current_value": progress["current_value"],
            "percentage": progress["pct"],
            "manual_logs": manual_logs,
            "computed_logs": computed_logs,
            "is_complete": progress["is_complete"],
        })


# ── Per-habit detail summary endpoint (issue #831) ───────────────────────────

@app.get("/api/habits/{habit_id}/summary")
def get_habit_summary(
    habit_id: str,
    user: User = Depends(resolve_user),
):
    """Return per-habit stats for the detail panel.

    Includes current streak, longest streak, and consistency pct
    for the last 30 days."""
    from backend.services.habit_stats import (
        _current_streak_from_dates,
        _best_streak_from_dates,
    )
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")

    today = _today_bkk()
    lookback_30 = today - _timedelta(days=29)
    lookback_365 = today - _timedelta(days=365)

    with Session(engine) as session:
        habit = session.get(Habit, hid)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        if habit.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")

        all_logs = (
            session.query(HabitLog)
            .filter(
                HabitLog.habit_id == hid,
                HabitLog.user_id == user.id,
                HabitLog.log_date >= lookback_365,
                HabitLog.log_date <= today,
            )
            .all()
        )

    all_dates = {lg.log_date for lg in all_logs}
    sorted_dates = sorted(all_dates)

    # Same suppression as the list endpoint — the detail panel is a second way
    # to see the same habit and must not disagree with it.
    food_habit = _is_food_habit(habit)
    if habit.tracking_type == "daily_checkmark" and not food_habit:
        current_streak = _current_streak_from_dates(today, all_dates)
        longest_streak = _best_streak_from_dates(sorted_dates)
    else:
        current_streak = 0
        longest_streak = 0

    days_in_window = (today - lookback_30).days + 1  # 30 days
    days_checked = len([d for d in all_dates if lookback_30 <= d <= today])
    consistency_pct = (
        round(days_checked / days_in_window * 100.0, 1)
        if days_in_window > 0 else 0.0
    )

    return JSONResponse({
        "habit": _habit_dict(habit),
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "streak_suppressed": food_habit,
        "consistency_pct": consistency_pct,
        "days_checked": days_checked,
        "days_total": days_in_window,
    })


# ── Weekly checklist read model (WC-14) ─────────────────────────────────────

@app.get("/api/checklist/week")
def get_checklist_week(
    week_start: Optional[str] = Query(None),
    user: User = Depends(resolve_user),
):
    """Compose planned sessions, habits, fuel and sleep into days[] (no table)."""
    from backend.services.checklist_week import build_checklist_week

    if week_start is not None:
        try:
            ws = _date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid week_start; use YYYY-MM-DD")
        if ws.weekday() != 0:
            raise HTTPException(status_code=422, detail="week_start must be a Monday")
    else:
        ws = _week_start_bangkok(_bangkok_today())

    with Session(engine) as session:
        return JSONResponse(build_checklist_week(session, user.id, ws))


# ── Habits week-view batch endpoint (issue #429) ─────────────────────────────

@app.get("/api/habits/week")
def get_habits_week(
    week_start: Optional[str] = Query(None),
    user: User = Depends(resolve_user),
):
    """Return a single response covering the full habits week view.

    week_start defaults to the current Monday in Asia/Bangkok timezone.
    Non-Monday week_start values are rejected with 422.
    """
    _BANGKOK = ZoneInfo("Asia/Bangkok")
    today_bkk: _date = _datetime.now(_BANGKOK).date()

    if week_start is not None:
        try:
            ws = _date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid week_start; use YYYY-MM-DD")
        if ws.weekday() != 0:  # 0 = Monday
            raise HTTPException(
                status_code=422,
                detail="week_start must be a Monday (ISO weekday 0); received a non-Monday date",
            )
    else:
        ws = _week_start_bangkok(today_bkk)

    we = ws + _timedelta(days=6)
    is_current_week = (ws == _week_start_bangkok(today_bkk))
    week_dates = [ws + _timedelta(days=i) for i in range(7)]

    with Session(engine) as session:
        # Active habits ordered by sort_order
        active_habits = (
            session.query(Habit)
            .filter(Habit.user_id == user.id, Habit.is_archived.is_(False))
            .order_by(Habit.sort_order)
            .all()
        )
        # Archived habits that still have logs this week (show in history)
        archived_with_logs = (
            session.query(Habit)
            .join(HabitLog, HabitLog.habit_id == Habit.id)
            .filter(
                Habit.user_id == user.id,
                Habit.is_archived.is_(True),
                HabitLog.log_week_start == ws,
            )
            .distinct()
            .all()
        )
        all_habits = active_habits + archived_with_logs

        daily_habits = [h for h in all_habits if h.tracking_type == "daily_checkmark"]
        weekly_habits_list = [h for h in all_habits if h.tracking_type != "daily_checkmark"]

        # Bulk-load all logs for the week (single query)
        all_logs = (
            session.query(HabitLog)
            .filter(HabitLog.user_id == user.id, HabitLog.log_week_start == ws)
            .all()
        )
        logs_by_habit: dict = {}
        for log in all_logs:
            logs_by_habit.setdefault(log.habit_id, []).append(log)

        # Load workouts only when needed for autofill habits (single query)
        autofill_needed = [h for h in weekly_habits_list if h.auto_fill_source]
        if autofill_needed:
            week_workouts = (
                session.query(Workout)
                .filter(
                    Workout.user_id == user.id,
                    Workout.workout_date >= ws,
                    Workout.workout_date <= we,
                )
                .all()
            )
        else:
            week_workouts = []

        # Build daily_habits data
        daily_habits_data = []
        for habit in daily_habits:
            habit_logs = logs_by_habit.get(habit.id, [])
            logged_dates = {log.log_date for log in habit_logs}
            days = []
            for d in week_dates:
                if d in logged_dates:
                    state = "done"
                elif d > today_bkk:
                    state = "future"
                elif d == today_bkk:
                    state = "today_pending"
                else:
                    state = "missed"
                days.append({"date": d.isoformat(), "state": state})
            done_count = sum(1 for day in days if day["state"] == "done")
            target_val = float(habit.weekly_target) if habit.weekly_target is not None else 7.0
            daily_habits_data.append({
                "id": str(habit.id),
                "name": habit.name,
                "description": habit.description,
                "icon": habit.icon,
                "color": habit.color,
                "sort_order": habit.sort_order,
                "tracking_type": habit.tracking_type,
                "section": str(habit.section) if habit.section is not None else "general",
                "days": days,
                "total": {"done": done_count, "target": target_val},
            })

        # Build weekly_habits data
        autofill_cache: dict = {}  # memoize per unique auto_fill_source within this request
        weekly_habits_data = []
        for habit in weekly_habits_list:
            habit_logs = logs_by_habit.get(habit.id, [])
            computed_logs_w: list = []
            if habit.auto_fill_source:
                if habit.auto_fill_source not in autofill_cache:
                    autofill_cache[habit.auto_fill_source] = _get_computed_logs_from_workouts(
                        week_workouts, habit.auto_fill_source
                    )
                computed_logs_w = autofill_cache[habit.auto_fill_source]
            progress = _aggregate_weekly_progress(habit_logs, computed_logs_w, habit.weekly_target)

            # daily_breakdown: dates with any contribution (manual or autofill).
            # Skip stored workout_autofill rows — computed_logs_w below is their
            # live source of truth (counting both double-counts the value).
            breakdown: dict = {}
            for log in habit_logs:
                if getattr(log, "source", None) == "workout_autofill":
                    continue
                d = log.log_date.isoformat()
                breakdown.setdefault(d, {"date": d, "value": 0.0})
                breakdown[d]["value"] += float(log.value)
            for entry in computed_logs_w:
                d = entry["date"]
                breakdown.setdefault(d, {"date": d, "value": 0.0})
                breakdown[d]["value"] += entry["value"]
            daily_breakdown = sorted(breakdown.values(), key=lambda x: x["date"])

            tgt = progress["target"]
            cur = progress["current_value"]
            remaining = max(0.0, tgt - cur) if tgt is not None else None

            weekly_habits_data.append({
                "id": str(habit.id),
                "name": habit.name,
                "description": habit.description,
                "icon": habit.icon,
                "color": habit.color,
                "sort_order": habit.sort_order,
                "tracking_type": habit.tracking_type,
                "section": str(habit.section) if habit.section is not None else "general",
                "unit": habit.unit,
                "auto_fill_source": habit.auto_fill_source,
                "target": tgt,
                "current_value": cur,
                "pct": progress["pct"],
                "remaining": remaining,
                "is_complete": progress["is_complete"],
                "daily_breakdown": daily_breakdown,
            })

        # Build day_scores — denominator uses only daily_checkmark habits
        num_daily = len(daily_habits)
        day_scores = []
        for d in week_dates:
            done = sum(
                1 for h in daily_habits
                if any(log.log_date == d for log in logs_by_habit.get(h.id, []))
            )
            day_scores.append({"date": d.isoformat(), "done": done, "of": num_daily})

        # Build week_totals
        elapsed_days = 0
        done_in_elapsed = 0
        done_total = 0
        for i, d in enumerate(week_dates):
            ds = day_scores[i]
            done_total += ds["done"]
            if d <= today_bkk:
                elapsed_days += 1
                done_in_elapsed += ds["done"]

        max_elapsed = num_daily * elapsed_days
        pct_elapsed = round(
            (done_in_elapsed / max_elapsed * 100.0) if max_elapsed > 0 else 0.0, 2
        )
        max_full = num_daily * 7
        pct_full_week = round(
            (done_total / max_full * 100.0) if max_full > 0 else 0.0, 2
        )

        week_totals = {
            "daily_done": done_total,
            "daily_habits_count": num_daily,
            "elapsed_days": elapsed_days,
            "pct_elapsed": pct_elapsed,
            "pct_full_week": pct_full_week,
        }

        # Build wheel — today is always "today", future always "future"
        wheel = []
        for i, d in enumerate(week_dates):
            if d == today_bkk:
                state = "today"
            elif d > today_bkk:
                state = "future"
            else:
                ds = day_scores[i]
                if num_daily > 0 and ds["done"] == num_daily:
                    state = "full"
                elif ds["done"] > 0:
                    state = "partial"
                else:
                    state = "zero"
            wheel.append({"date": d.isoformat(), "state": state})

        # ── Streaks (batch: one extra query for all daily habits) ────────────
        from backend.services.habit_stats import compute_habit_streaks, week_summary as _week_summary
        streak_logs_by_habit: dict = {}
        if daily_habits:
            streak_lookback = today_bkk - _timedelta(days=365)
            streak_log_rows = (
                session.query(HabitLog)
                .filter(
                    HabitLog.user_id == user.id,
                    HabitLog.habit_id.in_([h.id for h in daily_habits]),
                    HabitLog.log_date >= streak_lookback,
                    HabitLog.log_date <= today_bkk,
                )
                .all()
            )
            for lg in streak_log_rows:
                streak_logs_by_habit.setdefault(lg.habit_id, set()).add(lg.log_date)
        streaks = compute_habit_streaks(daily_habits, streak_logs_by_habit, today_bkk)

        # ── Last-week summary ─────────────────────────────────────────────────
        last_week_ws = ws - _timedelta(days=7)
        last_week = _week_summary(user.id, last_week_ws, session=session)

        return JSONResponse({
            "week_start": ws.isoformat(),
            "week_end": we.isoformat(),
            "is_current_week": is_current_week,
            "daily_habits": daily_habits_data,
            "weekly_habits": weekly_habits_data,
            "day_scores": day_scores,
            "week_totals": week_totals,
            "wheel": wheel,
            "streaks": streaks,
            "last_week": last_week,
        })


@app.get("/api/habits/logs")
def get_habit_logs(
    from_date: str = Query(alias="from"),
    to_date: str = Query(alias="to"),
    habit_id: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    try:
        from_d = _date.fromisoformat(from_date)
        to_d = _date.fromisoformat(to_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format; use YYYY-MM-DD")
    hid_filter = None
    if habit_id is not None:
        try:
            hid_filter = _uuid.UUID(habit_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        q = session.query(HabitLog).filter(
            HabitLog.user_id == user.id,
            HabitLog.log_date >= from_d,
            HabitLog.log_date <= to_d,
        )
        if hid_filter is not None:
            q = q.filter(HabitLog.habit_id == hid_filter)
        rows = q.order_by(HabitLog.log_date.desc()).all()
        return JSONResponse([
            {
                "id": str(r.id),
                "habit_id": str(r.habit_id),
                "user_id": str(r.user_id),
                "logged_date": str(r.log_date),
                "value": float(r.value) if r.value is not None else None,
                "notes": r.notes,
            }
            for r in rows
        ])


@app.post("/api/habits/logs", status_code=201)
def post_habit_log(body: HabitLogIn, user: User = Depends(resolve_user)):
    try:
        hid = _uuid.UUID(body.habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        habit = session.get(Habit, hid)
        if habit is None or habit.user_id != user.id:
            raise HTTPException(status_code=404, detail="Habit not found")
        try:
            log_date = _date.fromisoformat(body.logged_date)
        except (ValueError, TypeError):
            raise HTTPException(status_code=400, detail="Invalid date format; use YYYY-MM-DD")
        log_week_start = _week_start_bangkok(log_date)
        log = HabitLog(
            habit_id=hid,
            user_id=user.id,
            log_date=log_date,
            log_week_start=log_week_start,
        )
        session.add(log)
        try:
            session.commit()
        except sa_exc.IntegrityError:
            session.rollback()
            return JSONResponse(
                status_code=409,
                content={"error": "Log already exists for this habit on this date"},
            )
        session.refresh(log)
        return JSONResponse(
            status_code=201,
            content={
                "id": str(log.id),
                "habit_id": str(log.habit_id),
                "user_id": str(log.user_id),
                "logged_date": str(log.log_date),
            },
        )


def _compute_habit_streak(session, hid, uid, window_dates, today):
    """Walk backwards from today (or yesterday if today is pending) to count the streak."""
    from datetime import timedelta
    check = today
    if check not in window_dates:
        yesterday = today - timedelta(days=1)
        if yesterday not in window_dates:
            return 0
        check = yesterday
    all_logs = (
        session.query(HabitLog.log_date)
        .filter(HabitLog.habit_id == hid, HabitLog.user_id == uid)
        .all()
    )
    all_dates = {row.log_date for row in all_logs}
    streak = 0
    while check in all_dates:
        streak += 1
        check = check - timedelta(days=1)
    return streak


@app.get("/api/habits/stats")
def get_habit_stats(
    habit_id: Optional[str] = None,
    days: int = Query(default=30, ge=1, le=365),
    user: User = Depends(resolve_user),
):
    uid = user.id

    from datetime import timedelta
    today = _today_bkk()
    window_start = today - timedelta(days=days - 1)

    # List mode: return stats for all active habits when habit_id is omitted
    if habit_id is None:
        with Session(engine) as session:
            habits = (
                session.query(Habit)
                .filter(Habit.user_id == uid, Habit.archived_at.is_(None))
                .order_by(Habit.display_order, Habit.created_at)
                .all()
            )
            result = []
            for habit in habits:
                hid = habit.id
                window_logs = (
                    session.query(HabitLog.log_date)
                    .filter(
                        HabitLog.habit_id == hid,
                        HabitLog.user_id == uid,
                        HabitLog.log_date >= window_start,
                        HabitLog.log_date <= today,
                    )
                    .all()
                )
                window_dates = {row.log_date for row in window_logs}
                days_completed = len(window_dates)
                completion_rate = round(days_completed / days, 4)
                streak = _compute_habit_streak(session, hid, uid, window_dates, today)
                result.append({
                    "habit_id": str(hid),
                    "habit_name": habit.name,
                    "streak": streak,
                    "completion_rate": completion_rate,
                    "days_completed": days_completed,
                    "days_total": days,
                })
            return JSONResponse(result)

    # Single-habit mode (existing behaviour)
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")

    with Session(engine) as session:
        window_logs = (
            session.query(HabitLog.log_date)
            .filter(
                HabitLog.habit_id == hid,
                HabitLog.user_id == uid,
                HabitLog.log_date >= window_start,
                HabitLog.log_date <= today,
            )
            .all()
        )
        window_dates = {row.log_date for row in window_logs}
        days_completed = len(window_dates)
        completion_rate = round(days_completed / days, 4)

        streak = _compute_habit_streak(session, hid, uid, window_dates, today)

        return JSONResponse({
            "streak": streak,
            "completion_rate": completion_rate,
            "days_completed": days_completed,
            "days_total": days,
        })


@app.delete("/api/habits/logs/{log_id}", status_code=204)
def delete_habit_log(log_id: str, user: User = Depends(resolve_user)):
    try:
        lid = _uuid.UUID(log_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid log_id")
    with Session(engine) as session:
        log = session.get(HabitLog, lid)
        if log is None:
            raise HTTPException(status_code=404, detail="Log not found")
        if log.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        session.delete(log)
        session.commit()
    return Response(status_code=204)


# ── Habit adherence and nudges endpoint ───────────────────────────────────────

from backend.services.habit_adherence import (  # noqa: E402
    build_adherence_payload as _build_adherence_payload,
)


@app.get("/api/habits/adherence")
def get_habits_adherence(user: User = Depends(resolve_user)):
    """Return per-habit adherence, trend, best/worst day, and nudge copy.

    Response always has exactly three top-level keys:
    ``building`` (bool), ``reason`` (str or null), ``habits`` (list).
    HTTP status is always 200.
    """
    uid = user.id
    today = _today_bkk()

    with Session(engine) as session:
        active_habits = (
            session.query(Habit)
            .filter(
                Habit.user_id == uid,
                Habit.is_archived.is_(False),
                Habit.active.is_(True),
            )
            .order_by(Habit.sort_order)
            .all()
        )

        habit_ids = [h.id for h in active_habits]

        logs_by_habit: dict = {}
        if habit_ids:
            log_cutoff = today - _timedelta(days=60)
            all_logs = (
                session.query(HabitLog)
                .filter(
                    HabitLog.habit_id.in_(habit_ids),
                    HabitLog.user_id == uid,
                    HabitLog.log_date >= log_cutoff,
                )
                .all()
            )
            for log in all_logs:
                logs_by_habit.setdefault(str(log.habit_id), []).append(log)

    payload = _build_adherence_payload(
        habits=active_habits,
        logs_by_habit=logs_by_habit,
        today=today,
    )
    return JSONResponse(payload)


# ── Habit insights endpoint ────────────────────────────────────────────────────

from backend.services.habit_insights import (  # noqa: E402
    build_insights as _build_insights,
    apply_llm_insights as _apply_llm_insights,
    OUTCOME_FIELDS as _INSIGHT_OUTCOME_FIELDS,
)


@app.get("/api/habits/insights")
def get_habit_insights(user: User = Depends(resolve_user)):
    """Return statistically confident habit-outcome correlation insights.

    Response always has exactly three top-level keys:
    ``insights`` (list), ``building`` (bool), ``reason`` (str or null).
    HTTP status is always 200.
    """
    uid = user.id

    with Session(engine) as session:
        active_habits = (
            session.query(Habit)
            .filter(
                Habit.user_id == uid,
                Habit.is_archived.is_(False),
                Habit.active.is_(True),
            )
            .order_by(Habit.sort_order)
            .all()
        )

        habit_ids = [h.id for h in active_habits]

        # Fetch all habit logs for active habits; convert value to float
        habit_logs_by_habit: dict = {}
        if habit_ids:
            all_logs = (
                session.query(HabitLog)
                .filter(
                    HabitLog.habit_id.in_(habit_ids),
                    HabitLog.user_id == uid,
                )
                .all()
            )
            for log in all_logs:
                key = str(log.habit_id)
                date_str = log.log_date.isoformat()
                habit_logs_by_habit.setdefault(key, {})[date_str] = (
                    float(log.value) if log.value is not None else 0.0
                )

        # Fetch outcome series from daily_metrics
        outcome_series_by_name: dict = {f: {} for f in _INSIGHT_OUTCOME_FIELDS}
        daily_rows = (
            session.query(DailyMetric)
            .filter(DailyMetric.user_id == uid)
            .all()
        )
        for row in daily_rows:
            date_str = row.metric_date.isoformat()
            for field in _INSIGHT_OUTCOME_FIELDS:
                val = getattr(row, field, None)
                if val is not None:
                    outcome_series_by_name[field][date_str] = float(val)

    insights, building, reason = _build_insights(
        habits=active_habits,
        habit_logs_by_habit=habit_logs_by_habit,
        outcome_series_by_name=outcome_series_by_name,
    )

    if not building and insights:
        insights = _apply_llm_insights(insights, user_id=str(uid))

    return JSONResponse({
        "insights": insights,
        "building": building,
        "reason": reason,
    })


# ── Adherence & nudges endpoint ───────────────────────────────────────────────

from backend.services.habit_adherence import (  # noqa: E402
    compute_adherence_breakdown as _compute_adherence_breakdown,
    detect_slipping_habits as _detect_slipping_habits,
)
from backend.services.habit_nudges import build_nudges as _build_nudges, apply_llm_nudges as _apply_llm_nudges  # noqa: E402
from backend.services.exercise_classifier import get_or_classify as _get_or_classify, normalize_name as _normalize_exercise_name  # noqa: E402


@app.get("/api/adherence-nudges")
def get_adherence_nudges(user: User = Depends(resolve_user)):
    """Return per-habit adherence breakdowns, slipping-habit flags, and coaching nudges.

    Response always has four top-level keys:
    ``per_habit`` (list), ``slipping_habits`` (list), ``nudges`` (list),
    ``building_state`` ({active, reason}).  HTTP status is always 200.
    All computation is delegated to compute_adherence_breakdown,
    detect_slipping_habits, and build_nudges.
    """
    from datetime import timedelta as _td

    uid = user.id
    today = _today_bkk()
    current_start = today - _td(days=29)
    prev_start = today - _td(days=59)
    prev_end = today - _td(days=30)

    with Session(engine) as session:
        active_habits = (
            session.query(Habit)
            .filter(
                Habit.user_id == uid,
                Habit.is_archived.is_(False),
                Habit.active.is_(True),
            )
            .order_by(Habit.sort_order)
            .all()
        )

        habit_ids = [h.id for h in active_habits]

        logs_by_habit: dict = {}
        if habit_ids:
            all_logs = (
                session.query(HabitLog)
                .filter(
                    HabitLog.habit_id.in_(habit_ids),
                    HabitLog.user_id == uid,
                )
                .all()
            )
            for log in all_logs:
                logs_by_habit.setdefault(str(log.habit_id), []).append(log)

    current_result = _compute_adherence_breakdown(
        active_habits, logs_by_habit, current_start, today
    )

    building_state = current_result["building_state"]

    if building_state["active"]:
        return JSONResponse({
            "per_habit": [],
            "slipping_habits": [],
            "nudges": [],
            "building_state": building_state,
        })

    current_per_habit = current_result["per_habit"]

    prev_result = _compute_adherence_breakdown(
        active_habits, logs_by_habit, prev_start, prev_end
    )
    prev_per_habit = prev_result["per_habit"]

    slipping_habits = _detect_slipping_habits(current_per_habit, prev_per_habit)

    adherence_breakdowns_by_name = {
        entry["name"]: {
            "weekday_pct": entry["weekday_pct"],
            "overall_avg": entry["overall_avg"],
        }
        for entry in current_per_habit
    }
    nudge_result = _build_nudges(adherence_breakdowns_by_name, slipping_habits)
    nudge_result = _apply_llm_nudges(
        nudge_result,
        adherence_breakdowns_by_name,
        slipping_habits,
        user_id=str(uid),
    )

    return JSONResponse({
        "per_habit": current_per_habit,
        "slipping_habits": slipping_habits,
        "nudges": nudge_result["nudges"],
        "building_state": building_state,
    })


# ── Habit v2 CRUD — GET by id, PUT habit-logs upsert, GET habit-logs ──────────

@app.get("/api/habits/{habit_id}")
def get_habit_by_id(habit_id: str, user: User = Depends(resolve_user)):
    """Return a single habit (including archived) or 404.
    MUST be registered after all static /api/habits/* routes."""
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    with Session(engine) as session:
        habit = _habits_repo.get_habit(session, hid, user.id)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        return JSONResponse(_habit_dict_v2(habit))


@app.put("/api/habit-logs")
def put_habit_log(body: HabitLogUpsertIn, user: User = Depends(resolve_user)):
    """Upsert a habit log for (habit_id, log_date); 422 if log_date is in the future."""
    try:
        hid = _uuid.UUID(body.habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    try:
        log_date = _date.fromisoformat(body.log_date)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid log_date; use YYYY-MM-DD")
    utc_today = _datetime.now(_timezone.utc).date()
    if log_date > utc_today:
        return JSONResponse(
            status_code=422,
            content={"error": "log_date cannot be in the future", "details": ""},
        )
    with Session(engine) as session:
        habit = _habits_repo.get_habit(session, hid, user.id)
        if habit is None:
            raise HTTPException(status_code=404, detail="Habit not found")
        log, was_inserted = _habits_repo.upsert_habit_log(
            session, hid, user.id, log_date, body.value, body.note
        )
        status = 201 if was_inserted else 200
        return JSONResponse(status_code=status, content=_habit_log_dict_v2(log))


@app.get("/api/habit-logs")
def get_habit_logs_v2(
    habit_id: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    user: User = Depends(resolve_user),
):
    """Return logs for a habit within an inclusive date range; 400 if dates missing."""
    if from_date is None or to_date is None:
        return JSONResponse(
            status_code=400,
            content={"error": "Both 'from' and 'to' query parameters are required", "details": ""},
        )
    if habit_id is None:
        return JSONResponse(
            status_code=400,
            content={"error": "habit_id query parameter is required", "details": ""},
        )
    try:
        hid = _uuid.UUID(habit_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid habit_id")
    try:
        from_d = _date.fromisoformat(from_date)
        to_d = _date.fromisoformat(to_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format; use YYYY-MM-DD")
    with Session(engine) as session:
        logs = _habits_repo.get_habit_logs(session, hid, user.id, from_d, to_d)
        return JSONResponse([_habit_log_dict_v2(lg) for lg in logs])



@app.get("/api/stats/active-streak")
def get_active_streak(current_user: User = Depends(resolve_user)):
    uid = current_user.id

    from datetime import timedelta
    from sqlalchemy import text as _sql_text
    today = _today_bkk()

    with Session(engine) as session:
        rows = session.execute(
            _sql_text("""
                SELECT DISTINCT d FROM (
                    SELECT entry_date AS d FROM weight_entries WHERE user_id = :uid
                    UNION
                    SELECT log_date AS d FROM habit_logs WHERE user_id = :uid
                    UNION
                    SELECT workout_date AS d FROM workouts WHERE user_id = :uid
                ) sub
                ORDER BY d
            """),
            {"uid": str(uid)},
        ).fetchall()

    if not rows:
        return JSONResponse({"current_streak": 0, "longest_streak": 0, "last_active_date": None})

    sorted_asc = [row[0] for row in rows]
    all_dates = set(sorted_asc)
    last_active = sorted_asc[-1]

    # Longest streak across all time
    longest = run = 1
    for i in range(1, len(sorted_asc)):
        if (sorted_asc[i] - sorted_asc[i - 1]).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    # Current streak (forgiving: if today has no entry, start from yesterday)
    check = today if today in all_dates else today - timedelta(days=1)
    current_streak = 0
    while check in all_dates:
        current_streak += 1
        check -= timedelta(days=1)

    return JSONResponse({
        "current_streak": current_streak,
        "longest_streak": longest,
        "last_active_date": str(last_active),
    })


# ── Page routes ───────────────────────────────────────────────────────────────
# Every page is served at a clean path (e.g. /home) AND its legacy .html path
# (/home.html), both backed by the same file. Add new pages here only.
_PAGES = {
    "home": "home.html",
    "weight": "weight.html",
    "habits": "habits.html",
    "log": "training-log.html",
    "training": "training.html",
    "settings": "settings.html",
    "preferences": "preferences.html",
    # The consult loop, start to finish — check-in, paste-back, and history —
    # in one page. Supersedes the standalone Decisions page (below).
    "coach": "coach.html",
    # Redirect shim only (-> /coach), same pattern as "preferences" above.
    # Route kept registered so old /decisions bookmarks still land somewhere
    # real instead of 404ing; decisions.html itself just redirects now.
    "decisions": "decisions.html",
    "run-view": "run-view.html",
    "run-builder": "run-builder.html",
    "strength-view": "strength-view.html",
    "sessions": "sessions.html",
}


def _make_page_handler(filename: str):
    def _serve_page():
        return FileResponse(str(_static_root / "frontend" / "pages" / filename))
    return _serve_page


for _clean, _file in _PAGES.items():
    _handler = _make_page_handler(_file)
    app.add_api_route("/" + _clean, _handler, include_in_schema=False)
    app.add_api_route("/" + _clean + ".html", _handler, include_in_schema=False)


def _serve_login():
    return FileResponse(str(_static_root / "frontend" / "pages" / "login.html"))

app.add_api_route("/login", _serve_login, include_in_schema=False)
app.add_api_route("/login.html", _serve_login, include_in_schema=False)


def _redirect_checklist_to_habits():
    """WC-20: retire standalone checklist artifact — one in-app surface."""
    return RedirectResponse(url="/habits", status_code=302)


app.add_api_route("/checklist", _redirect_checklist_to_habits, include_in_schema=False)
app.add_api_route("/checklist.html", _redirect_checklist_to_habits, include_in_schema=False)


def _serve_dev_mobile():
    """Local/UAT mobile preview frame (Chrome DevTools–style device width)."""
    env = os.getenv("ENVIRONMENT", "local").lower()
    if env not in ("uat", "local"):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(str(_static_root / "frontend" / "pages" / "dev-mobile.html"))


app.add_api_route("/dev/mobile", _serve_dev_mobile, include_in_schema=False)


_V2_ROUTE_FILES = {
    "/v2/home": "v2-home.html",
    "/v2/training/plan": "v2-training-plan.html",
    "/v2/training/log": "v2-training-log.html",
    "/v2/training/trends": "v2-training-trends.html",
    "/v2/performance": "v2-performance.html",
    "/v2/performance/check-in": "v2-weekly-check-in.html",
    "/v2/components": "v2-components.html",
    "/v2/settings/plan": "v2-settings-plan.html",
    "/v2/settings": "v2-settings.html",
}


def _serve_v2_page(filename: str):
    if not _revamp_ui_enabled():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(str(_static_root / "frontend" / "pages" / filename))


def _redirect_v2_training_root():
    if not _revamp_ui_enabled():
        raise HTTPException(status_code=404, detail="Not found")
    return RedirectResponse(url="/v2/training/plan", status_code=302)


for _v2_path, _v2_file in _V2_ROUTE_FILES.items():
    app.add_api_route(_v2_path, lambda f=_v2_file: _serve_v2_page(f), include_in_schema=False)


def _redirect_season_road():
    if not _revamp_ui_enabled():
        raise HTTPException(status_code=404, detail="Not found")
    return RedirectResponse(url="/v2/performance?tab=season", status_code=302)


app.add_api_route("/v2/performance/season-road", _redirect_season_road, include_in_schema=False)


@app.get("/v2/training/admin", include_in_schema=False)
async def serve_v2_training_admin(user: User = Depends(get_current_user)):
    if not _revamp_ui_enabled():
        raise HTTPException(status_code=404, detail="Not found")
    if not user.is_admin:
        forbidden = _static_root / "frontend" / "pages" / "v2-forbidden.html"
        return HTMLResponse(forbidden.read_text(encoding="utf-8"), status_code=403)
    return _serve_v2_page("v2-training-admin.html")


app.add_api_route("/v2/training", _redirect_v2_training_root, include_in_schema=False)


def _serve_sw():
    resp = FileResponse(
        str(_static_root / "frontend" / "sw.js"),
        media_type="application/javascript",
    )
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


def _serve_manifest():
    return FileResponse(
        str(_static_root / "frontend" / "manifest.webmanifest"),
        media_type="application/manifest+json",
    )


def _serve_m_shell():
    """Phone PWA shell — not gated by the revamp flag."""
    return FileResponse(str(_static_root / "frontend" / "pages" / "m-shell.html"))


app.add_api_route("/sw.js", _serve_sw, include_in_schema=False)
app.add_api_route("/manifest.webmanifest", _serve_manifest, include_in_schema=False)
app.add_api_route("/m", _serve_m_shell, include_in_schema=False)
app.add_api_route("/m/", _serve_m_shell, include_in_schema=False)
app.add_api_route("/m/{path:path}", _serve_m_shell, include_in_schema=False)


@app.get("/api/revamp-ui")
def get_revamp_ui_status():
    return JSONResponse({"enabled": _revamp_ui_enabled()})


def _serve_projection_redirect():
    # Projection was merged into the Training → Projection sub-tab
    # (issue #1226; tab renamed Plan → Projection in feature/performance-tab-rework;
    # later renamed Projection → Performance, 2026-07-09).
    return RedirectResponse(url="/log#performance", status_code=302)

app.add_api_route("/projection", _serve_projection_redirect, include_in_schema=False)
app.add_api_route("/projection.html", _serve_projection_redirect, include_in_schema=False)


@app.get("/")
def index():
    # Bare domain → the home dashboard (clean URL).
    return RedirectResponse(url="/home")


# ── Workout endpoints ─────────────────────────────────────────────────────────

class ExerciseIn(BaseModel):
    name: str
    # Training-block grouping (Warm-up / Heavy compound / Superset 1 / ...) —
    # same vocabulary as PlannedSession.structure.exercises[].block.
    block: Optional[str] = None
    sets: Optional[int] = None
    reps: Optional[int] = None
    weight_kg: Optional[float] = None
    duration: Optional[str] = None
    rpe: Optional[int] = None
    distance_km: Optional[float] = None
    duration_seconds: Optional[int] = None
    avg_hr: Optional[int] = None
    sets_json: Optional[str] = None  # JSON array of per-set detail (strength)


# Compound sources (e.g. 'strava,stryd') are supported so a single workout can carry data from multiple integrations.
_VALID_SOURCES = frozenset({"manual", "strava", "stryd", "strava,stryd", "stryd,strava"})


# Bounds match the CHECK constraint on workouts.drills_minutes so a bad value
# is a 422 with a field message, not a DB-level IntegrityError 500.
_DRILLS_MIN_MINUTES = 0
_DRILLS_MAX_MINUTES = 120


def _validate_drills_minutes(value):
    """422 unless drills_minutes is None or inside the stored range."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int):
        raise HTTPException(status_code=422, detail="drills_minutes must be a whole number of minutes")
    if not (_DRILLS_MIN_MINUTES <= value <= _DRILLS_MAX_MINUTES):
        raise HTTPException(
            status_code=422,
            detail=f"drills_minutes must be between {_DRILLS_MIN_MINUTES} and {_DRILLS_MAX_MINUTES}",
        )


class WorkoutIn(BaseModel):
    user_id: Optional[str] = None
    name: str
    workout_date: str  # YYYY-MM-DD
    workout_type: str
    remarks: Optional[str] = None
    tss: Optional[float] = None
    distance_km: Optional[float] = None
    duration_seconds: Optional[int] = None
    avg_hr: Optional[int] = None
    max_hr: Optional[int] = None
    elevation_m: Optional[int] = None
    zone2_minutes: Optional[int] = None
    source: Optional[str] = None
    strava_activity_url: Optional[str] = None
    exercises: list[ExerciseIn] = []
    exercises_json: Optional[list] = None
    session_effort: Optional[int] = None
    strength_tss_method: Optional[str] = None
    # Stryd workout-level aggregates (Run Builder SYNC fields)
    avg_power: Optional[int] = None
    max_power: Optional[int] = None
    np: Optional[int] = None
    avg_cadence_spm: Optional[int] = None
    avg_stride_m: Optional[float] = None
    # Environmental conditions for heat/humidity normalization (issue #1168)
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    # Did this session take on fuel? Tri-state on purpose: null = unknown, and
    # unknown must never read as "no". Only consulted for long runs, by the
    # long-run-fuel habit.
    fuelled: Optional[bool] = None
    first_gel_minute: Optional[int] = None
    # Running drills alongside this session — a duration only, no TSS.
    drills_minutes: Optional[int] = None


class WorkoutPatch(BaseModel):
    name: Optional[str] = None
    workout_date: Optional[str] = None
    workout_type: Optional[str] = None
    run_subtype: Optional[str] = None
    remarks: Optional[str] = None
    tss: Optional[float] = None
    distance_km: Optional[float] = None
    duration_seconds: Optional[int] = None
    avg_hr: Optional[int] = None
    max_hr: Optional[int] = None
    elevation_m: Optional[int] = None
    zone2_minutes: Optional[int] = None
    source: Optional[str] = None
    strava_activity_url: Optional[str] = None
    # Stryd workout-level aggregates (Run Builder SYNC fields)
    avg_power: Optional[int] = None
    max_power: Optional[int] = None
    np: Optional[int] = None
    avg_cadence_spm: Optional[int] = None
    avg_stride_m: Optional[float] = None
    # Environmental conditions for heat/humidity normalization (issue #1168)
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    # Self-reported effort feeling (issue #1241): 'hard' | 'ok' | 'easy' | null.
    feeling: Optional[str] = None
    # Did this session take on fuel? null clears it back to unknown.
    fuelled: Optional[bool] = None
    gel_count: Optional[int] = None
    first_gel_minute: Optional[int] = None
    fluid_level: Optional[str] = None
    stomach_ok: Optional[bool] = None
    shoe_id: Optional[str] = None
    # Running drills alongside this session. null clears it back to unknown.
    drills_minutes: Optional[int] = None
    tss_method_override: Optional[str] = None
    # Full exercise list to replace this workout's exercises (same shape as
    # WorkoutIn.exercises / the /exercises/replace endpoint). The Form editor
    # has always sent this on edit; before this field existed pydantic silently
    # dropped it, so per-exercise edits (e.g. RPE) never saved. None = leave
    # exercises untouched.
    exercises: Optional[list[ExerciseIn]] = None
    reset_synced_name: Optional[bool] = None
    exercises_json: Optional[list] = None
    session_effort: Optional[int] = None
    strength_tss_method: Optional[str] = None
    session_v2: Optional[dict] = None  # #2106 JSON-first editor (schema_version 2)


class WorkoutDuplicateIn(BaseModel):
    workout_date: str  # YYYY-MM-DD — the date the copy should land on


class ExercisePatchIn(BaseModel):
    name: Optional[str] = None
    block: Optional[str] = None
    sets: Optional[int] = None
    reps: Optional[int] = None
    weight_kg: Optional[float] = None
    duration: Optional[str] = None
    rpe: Optional[int] = None
    distance_km: Optional[float] = None
    duration_seconds: Optional[int] = None
    avg_hr: Optional[int] = None


class ExerciseReorderIn(BaseModel):
    ordered_ids: list[str]


def _validate_exercise(ex: ExerciseIn) -> None:
    name = ex.name.strip() if ex.name else ""
    if not name:
        raise HTTPException(status_code=422, detail="Exercise name is required")
    if ex.block is not None and len(ex.block) > 80:
        raise HTTPException(status_code=422, detail="block must be 80 characters or fewer")
    if ex.sets is not None and ex.sets <= 0:
        raise HTTPException(status_code=422, detail="sets must be > 0")
    if ex.rpe is not None and not (1 <= ex.rpe <= 10):
        raise HTTPException(status_code=422, detail="rpe must be between 1 and 10")
    if ex.distance_km is not None and ex.distance_km < 0:
        raise HTTPException(status_code=422, detail="distance_km must be >= 0")
    if ex.duration_seconds is not None and ex.duration_seconds < 0:
        raise HTTPException(status_code=422, detail="duration_seconds must be >= 0")
    if ex.avg_hr is not None and not (20 <= ex.avg_hr <= 250):
        raise HTTPException(status_code=422, detail="avg_hr must be between 20 and 250")
    if ex.sets_json is not None:
        if len(ex.sets_json) > 8000:
            raise HTTPException(status_code=422, detail="sets_json too large")
        try:
            parsed = _json.loads(ex.sets_json)
        except Exception:
            raise HTTPException(status_code=422, detail="sets_json must be valid JSON")
        if not isinstance(parsed, list):
            raise HTTPException(status_code=422, detail="sets_json must be a JSON array")


def _exercise_dict(e: WorkoutExercise) -> dict:
    return {
        "id": str(e.id),
        "display_order": e.display_order,
        "block": e.block,
        "name": e.name,
        "sets": e.sets,
        "reps": e.reps,
        "weight_kg": float(e.weight_kg) if e.weight_kg is not None else None,
        "duration": e.duration,
        "rpe": e.rpe,
        "distance_km": str(e.distance_km) if e.distance_km is not None else None,
        "duration_seconds": e.duration_seconds,
        "avg_hr": e.avg_hr,
        "sets_json": e.sets_json,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


def _best_values_dict(w: Workout) -> dict:
    bv = compute_best_values(w)
    dist = bv["best_distance_km"]
    return {
        "best_distance_km": float(dist) if dist is not None else None,
        "best_duration_seconds": bv["best_duration_seconds"],
        "best_avg_hr": bv["best_avg_hr"],
        "best_avg_power_w": bv["best_avg_power_w"],
        "best_tss": float(bv["best_tss"]) if bv["best_tss"] is not None else None,
        "best_name": bv["best_name"],
    }


def _normalize_workout_type(t: str | None) -> str | None:
    """Canonicalize run/strength type casing on write.

    Runs must be stored as lowercase 'run' so run-scoped queries (scoring,
    guardrail) match. Other types are passed through trimmed, unchanged.
    Run subtypes (interval/longrun/easy/tempo/race) are a SEPARATE column
    (``run_subtype``) — workout_type stays 'run' so the row keeps the full run
    pipeline (detail layout, decoupling, PRs, run counts).

    Strength must similarly be stored as lowercase 'strength' so
    strength-scoped queries (structural_dose, gap-analysis strength_lapsed
    rule) match — see issue #1369 follow-up. The manual-entry API previously
    passed 'Strength' through verbatim, which silently excluded those rows
    from case-sensitive `workout_type = 'strength'` queries.
    """
    if t is None:
        return None
    t = t.strip()
    if t.lower() in ("run", "running"):
        return WORKOUT_TYPE_RUN
    if t.lower() == "strength":
        return WORKOUT_TYPE_STRENGTH
    return t


# Allowed run-subtype values (issue: run subtype as its own column). None clears it.
_RUN_SUBTYPE_VALUES = {"interval", "longrun", "easy", "tempo", "race"}
_RUN_SUBTYPE_ALIASES = {
    "intervals": "interval",
    "long": "longrun",
    "long_run": "longrun",
    "long-run": "longrun",
}


def _canonical_run_subtype(value: str | None) -> str | None:
    """Map a PATCH/UI label onto the stored run_subtype, or None if invalid."""
    if value is None:
        return None
    key = value.strip().lower()
    if not key:
        return None
    key = _RUN_SUBTYPE_ALIASES.get(key, key)
    return key if key in _RUN_SUBTYPE_VALUES else None
# Self-reported effort feeling (issue #1241).
_FEELING_VALUES = frozenset({"hard", "ok", "easy"})


def _classified_manual_laps_map(session, run_workouts, prefs_dict) -> dict:
    from backend.services.workout_perf_helpers import classified_manual_laps_map
    return classified_manual_laps_map(session, run_workouts, prefs_dict)


def _planned_duration_map(session, workout_ids: list) -> dict:
    from backend.services.workout_perf_helpers import planned_duration_map
    return planned_duration_map(session, workout_ids)


def _splits_by_workout_map(session, workout_ids: list) -> dict:
    from backend.services.workout_perf_helpers import splits_by_workout_map
    return splits_by_workout_map(session, workout_ids)


def _workout_signal_scores(session, workout, exercises=None) -> dict:
    """Per-session scores for the fitness-signal card.

    Legacy keys (``endurance_score_current`` / ``*_delta``) stay for one
    release. The drawer reads ``axis_signal`` / ``axis_signal_summary``.
    """
    from backend.services.running_performance import (
        compute_endurance_score,
        compute_speed_score,
    )
    from backend.services.session_axis_signal import axis_signal_summary, session_axis_signal
    from backend.services.zone_constants import make_zone_constants
    from backend.services.lap_classify import classify_laps

    _today = _today_bkk()
    endurance_result = None
    speed_result = None
    extra: dict = {}

    if (workout.workout_type or "").lower() != "run" or workout.workout_date is None:
        rows = session_axis_signal(
            session, workout, _today, exercises=exercises
        )
        extra["axis_signal"] = rows
        extra["axis_signal_summary"] = axis_signal_summary(rows)
        return extra

    prefs_row = (
        session.query(UserPreferences)
        .filter(UserPreferences.user_id == workout.user_id)
        .first()
    )
    prefs_dict = {}
    if prefs_row is not None:
        prefs_dict = {
            "ftp_w": prefs_row.ftp_w,
            "threshold_hr": prefs_row.threshold_hr,
            "threshold_pace_seconds_per_km": prefs_row.threshold_pace_seconds_per_km,
            "aerobic_decoupling_threshold": getattr(prefs_row, "aerobic_decoupling_threshold", None),
            "duration_curve_bests": None,
        }
    zone_constants = make_zone_constants()
    try:
        compute_decoupling = _compute_decoupling
    except Exception:
        compute_decoupling = None

    _window_start = _today - _timedelta(days=89)
    run_workouts = (
        session.query(Workout)
        .options(load_only(
            Workout.id, Workout.user_id, Workout.workout_date, Workout.start_time,
            Workout.workout_type, Workout.duration_seconds, Workout.distance_km,
            Workout.tss, Workout.avg_hr, Workout.avg_power, Workout.name,
            Workout.speed_signal, Workout.speed_signal_basis,
            Workout.speed_signal_window_seconds, Workout.stryd_activity_pk,
        ))
        .filter(
            Workout.user_id == workout.user_id,
            Workout.workout_type == "run",
            Workout.workout_date >= _window_start,
        )
        .order_by(Workout.workout_date.asc(), Workout.start_time.asc().nulls_last())
        .all()
    )
    # Batch all splits in one query to avoid N+1 across the athlete's runs.
    wids = [wk.id for wk in run_workouts]
    splits_by_wk: dict = {}
    if wids:
        for s in (
            session.query(WorkoutSplit)
            .options(load_only(
                WorkoutSplit.workout_id, WorkoutSplit.split_index,
                WorkoutSplit.avg_power, WorkoutSplit.avg_hr,
                WorkoutSplit.distance_km, WorkoutSplit.duration_seconds,
                WorkoutSplit.intensity_band,
            ))
            .filter(WorkoutSplit.workout_id.in_(wids))
            .order_by(WorkoutSplit.split_index)
            .all()
        ):
            splits_by_wk.setdefault(s.workout_id, []).append(s)

    _ml_map = _classified_manual_laps_map(session, run_workouts, prefs_dict)
    _pdc_map = _planned_duration_map(session, wids)

    def _build(max_date):
        runs = []
        for wk in run_workouts:
            if wk.workout_date > max_date:
                continue
            splits = splits_by_wk.get(wk.id, [])
            laps = [
                {
                    "band": cls.get("band"),
                    "avg_power": s.avg_power,
                    "avg_hr": s.avg_hr,
                    "distance_km": float(s.distance_km) if s.distance_km is not None else None,
                    "duration_seconds": s.duration_seconds,
                }
                for s, cls in zip(splits, classify_laps(splits, prefs_dict))
            ]
            dpct = None
            if compute_decoupling is not None:
                try:
                    # Correct signature (workout, splits, threshold) → tuple,
                    # matching get_athlete_performance so the scores reconcile.
                    # (The old swapped-arg call silently produced dpct=None here,
                    #  making this path's endurance disagree with Performance.)
                    dres, _ = compute_decoupling(
                        {"workout_type": wk.workout_type},
                        [
                            {
                                "split_index": s.split_index,
                                "duration_seconds": s.duration_seconds,
                                "avg_hr": s.avg_hr,
                                "avg_power": s.avg_power,
                                "distance_km": float(s.distance_km) if s.distance_km is not None else None,
                            }
                            for s in splits
                        ],
                        (prefs_dict or {}).get("aerobic_decoupling_threshold"),
                    )
                    dpct = dres.get("decoupling_pct") if dres else None
                except Exception:
                    _log.warning(
                        "compute_decoupling failed for workout %s", wk.id, exc_info=True
                    )
                    dpct = None
            runs.append(
                {
                    "run_id": str(wk.id),
                    "workout_date": wk.workout_date.isoformat() if wk.workout_date else "",
                    "laps": laps,
                    "decoupling_pct": dpct,
                    "avg_power": wk.avg_power,
                    "avg_hr": wk.avg_hr,
                    "distance_km": float(wk.distance_km) if wk.distance_km is not None else None,
                    "duration_seconds": wk.duration_seconds,
                    "speed_signal": wk.speed_signal,
                    "speed_signal_basis": wk.speed_signal_basis,
                    "speed_signal_window_seconds": wk.speed_signal_window_seconds,
                    "manual_laps": _ml_map.get(wk.id, []),
                    "ftp_w": (prefs_dict or {}).get("ftp_w"),
                    "planned_duration_seconds": _pdc_map.get(wk.id),
                }
            )
        return runs

    # "One score everywhere": *_current is the athlete's score AS OF TODAY —
    # identical to the Performance tab (same body_modifier, same race floor).
    # *_delta is this run's MARGINAL contribution to that score
    # (run_contributions from running_performance._aggregate_and_shape — the
    # single source shared with the Performance-tab feed badges; never derive
    # a second delta here). None when this run didn't qualify for that score.
    from backend.services.body_modifier import get_body_modifier_for_user as _get_bm

    _bm = _get_bm(workout.user_id)
    _race_today = _latest_race_perf(session, workout.user_id, as_of=_today)
    today_runs = _build(_today)
    wid = str(workout.id)

    def _score_result(fn):
        r = fn(today_runs, prefs_dict or None, zone_constants, body_modifier=_bm, race_perf=_race_today)
        return r if isinstance(r, dict) else {}

    endurance_result = _score_result(compute_endurance_score)
    speed_result = _score_result(compute_speed_score)

    def _cur_delta(r):
        s = r.get("score")
        s = s if isinstance(s, (int, float)) and not isinstance(s, bool) else None
        delta = (r.get("run_contributions") or {}).get(wid)
        return s, delta

    e_cur, e_delta = _cur_delta(endurance_result)
    s_cur, s_delta = _cur_delta(speed_result)
    rows = session_axis_signal(
        session,
        workout,
        _today,
        endurance_result=endurance_result,
        speed_result=speed_result,
        exercises=exercises,
    )
    return {
        "endurance_score_current": round(e_cur, 1) if e_cur is not None else None,
        "endurance_score_delta": round(e_delta, 1) if e_delta is not None else None,
        "speed_score_current": round(s_cur, 1) if s_cur is not None else None,
        "speed_score_delta": round(s_delta, 1) if s_delta is not None else None,
        "axis_signal": rows,
        "axis_signal_summary": axis_signal_summary(rows),
    }


def _athlete_scores_as_of(session, user_id, as_of_date) -> dict:
    """Endurance/speed score for the athlete AS OF ``as_of_date``.

    Uses the SAME machinery as ``get_athlete_performance`` — all run workouts
    with ``workout_date <= as_of_date`` scored via compute_endurance_score /
    compute_speed_score so projection estimate_basis matches the Perf tab cards.

    Returns ``{"endurance": float|None, "speed": float|None}``.
    """
    from backend.services.running_performance import (
        compute_endurance_score,
        compute_speed_score,
    )
    from backend.services.zone_constants import make_zone_constants
    from backend.services.lap_classify import classify_laps

    if as_of_date is None:
        return {"endurance": None, "speed": None}

    prefs_row = (
        session.query(UserPreferences)
        .filter(UserPreferences.user_id == user_id)
        .first()
    )
    prefs_dict = {}
    if prefs_row is not None:
        prefs_dict = {
            "ftp_w": prefs_row.ftp_w,
            "threshold_hr": prefs_row.threshold_hr,
            "threshold_pace_seconds_per_km": prefs_row.threshold_pace_seconds_per_km,
            "aerobic_decoupling_threshold": getattr(prefs_row, "aerobic_decoupling_threshold", None),
            "duration_curve_bests": None,
        }
        curve_data = _get_athlete_duration_curve(user_id, session)
        prefs_dict["duration_curve_bests"] = curve_data or {}
    zone_constants = make_zone_constants()
    try:
        compute_decoupling = _compute_decoupling
    except Exception:
        compute_decoupling = None

    # Same history cap as get_athlete_performance (#1578) so projection
    # estimate_basis scores match the End/Speed cards on the Perf tab.
    _window_start = as_of_date - _timedelta(days=_RUN_HISTORY_CAP_DAYS)
    run_workouts = (
        session.query(Workout)
        .options(load_only(
            Workout.id, Workout.user_id, Workout.workout_date, Workout.start_time,
            Workout.workout_type, Workout.duration_seconds, Workout.distance_km,
            Workout.tss, Workout.avg_hr, Workout.avg_power, Workout.name,
            Workout.speed_signal, Workout.speed_signal_basis,
            Workout.speed_signal_window_seconds, Workout.stryd_activity_pk,
        ))
        .filter(
            Workout.user_id == user_id,
            Workout.workout_type == "run",
            Workout.workout_date >= _window_start,
            Workout.workout_date <= as_of_date,
        )
        .order_by(Workout.workout_date.asc(), Workout.start_time.asc().nulls_last())
        .all()
    )
    wids = [wk.id for wk in run_workouts]
    splits_by_wk: dict = {}
    if wids:
        for s in (
            session.query(WorkoutSplit)
            .options(load_only(
                WorkoutSplit.workout_id, WorkoutSplit.split_index,
                WorkoutSplit.avg_power, WorkoutSplit.avg_hr,
                WorkoutSplit.distance_km, WorkoutSplit.duration_seconds,
                WorkoutSplit.intensity_band,
            ))
            .filter(WorkoutSplit.workout_id.in_(wids))
            .order_by(WorkoutSplit.split_index)
            .all()
        ):
            splits_by_wk.setdefault(s.workout_id, []).append(s)

    _ml_map_asof = _classified_manual_laps_map(session, run_workouts, prefs_dict)
    _pdc_map_asof = _planned_duration_map(session, wids)

    runs = []
    for wk in run_workouts:
        if wk.workout_date is None or wk.workout_date > as_of_date:
            continue
        splits = splits_by_wk.get(wk.id, [])
        laps = [
            {
                "band": cls.get("band"),
                "avg_power": s.avg_power,
                "avg_hr": s.avg_hr,
                "distance_km": float(s.distance_km) if s.distance_km is not None else None,
                "duration_seconds": s.duration_seconds,
            }
            for s, cls in zip(splits, classify_laps(splits, prefs_dict))
        ]
        dpct = None
        if compute_decoupling is not None:
            try:
                # Correct signature (workout, splits, threshold) → tuple, matching
                # get_athlete_performance so the as-of scores reconcile with it.
                dres, _ = compute_decoupling(
                    {"workout_type": wk.workout_type},
                    [
                        {
                            "split_index": s.split_index,
                            "duration_seconds": s.duration_seconds,
                            "avg_hr": s.avg_hr,
                            "avg_power": s.avg_power,
                            "distance_km": float(s.distance_km) if s.distance_km is not None else None,
                        }
                        for s in splits
                    ],
                    (prefs_dict or {}).get("aerobic_decoupling_threshold"),
                )
                dpct = dres.get("decoupling_pct") if dres else None
            except Exception:
                _log.warning(
                    "compute_decoupling failed for workout %s", wk.id, exc_info=True
                )
                dpct = None
        runs.append(
            {
                "run_id": str(wk.id),
                "workout_date": wk.workout_date.isoformat() if wk.workout_date else "",
                "laps": laps,
                "decoupling_pct": dpct,
                "avg_power": wk.avg_power,
                "avg_hr": wk.avg_hr,
                "distance_km": float(wk.distance_km) if wk.distance_km is not None else None,
                "duration_seconds": wk.duration_seconds,
                "speed_signal": wk.speed_signal,
                "speed_signal_basis": wk.speed_signal_basis,
                "speed_signal_window_seconds": wk.speed_signal_window_seconds,
                "manual_laps": _ml_map_asof.get(wk.id, []),
                "ftp_w": (prefs_dict or {}).get("ftp_w"),
                "planned_duration_seconds": _pdc_map_asof.get(wk.id),
            }
        )

    _race_perf = _latest_race_perf(session, user_id, as_of=as_of_date)
    from backend.services.body_modifier import get_body_modifier_for_user as _get_bm

    _bm = _get_bm(user_id)

    def _score(fn):
        r = fn(
            runs,
            prefs_dict or None,
            zone_constants,
            race_perf=_race_perf,
            body_modifier=_bm,
        )
        s = r.get("score") if isinstance(r, dict) else None
        return s if isinstance(s, (int, float)) and not isinstance(s, bool) else None

    e = _score(compute_endurance_score)
    s = _score(compute_speed_score)
    return {
        "endurance": round(e, 1) if e is not None else None,
        "speed": round(s, 1) if s is not None else None,
    }


def _compute_session_signals(w: Workout) -> dict:
    """Derive display-ready signal fields for a workout.

    Returns the 5 flat keys required by issue #1052:
    endurance_signal, endurance_signal_note, speed_signal, speed_signal_note,
    contributes_to.
    """
    es = w.endurance_signal
    ss = w.speed_signal

    dur = w.duration_seconds or 0
    if es is None:
        if dur <= 40 * 60:
            endurance_note = "— run under 40 min"
        else:
            endurance_note = "— insufficient data"
    else:
        endurance_note = None

    speed_note = "— no hard effort" if ss is None else None

    has_endurance = es is not None
    has_speed = ss is not None
    if has_endurance and has_speed:
        hint = "feeds both endurance and speed training signals."
    elif has_endurance:
        hint = "feeds endurance through low drift, nothing to speed — expected for an easy run."
    elif has_speed:
        hint = "feeds speed, not endurance — short or high-intensity effort."
    else:
        hint = "No signal recorded for this session."

    from backend.services.score_reader import session_signal

    block = session_signal(w)["session_signal"]
    return {
        "session_signal": block,
        "endurance_signal": float(es) if es is not None else None,
        "endurance_signal_note": endurance_note,
        "speed_signal": float(ss) if ss is not None else None,
        "speed_signal_note": speed_note,
        "contributes_to": hint,
    }


def _inferred_subtype(w) -> str | None:
    """#2123: laps/HR-inferred run type, only while unreviewed and unset."""
    try:
        from backend.services.run_type_inference import displayed_run_subtype
        return None if w.run_subtype else displayed_run_subtype(w)
    except Exception:
        return None


def _workout_dict(w: Workout, exercises: list, prefs: UserPreferences | None = None) -> dict:
    from backend.services.strength_tss import canonical_from_workout_exercises

    strava_act = getattr(w, "strava_activity", None)
    _canon = canonical_from_workout_exercises(exercises) if exercises else None
    _tss = _session_tss(w, prefs=prefs, exercises=_canon)
    return {
        "id": str(w.id),
        "user_id": str(w.user_id),
        "name": w.name,
        "workout_date": str(w.workout_date),
        "workout_type": w.workout_type,
        "run_subtype": w.run_subtype,
        "inferred_run_subtype": _inferred_subtype(w),
        "remarks": w.remarks,
        "tss": int(_tss["tss"]) if _tss.get("tss") is not None else None,
        "tss_source": w.tss_source,
        "tss_method": _tss.get("method") or w.tss_method,
        "tss_power": int(_tss["tss_power"]) if _tss.get("tss_power") is not None else None,
        "tss_stryd": int(_tss["tss_stryd"]) if _tss.get("tss_stryd") is not None else None,
        "tss_method_override": getattr(w, "tss_method_override", None),
        "strength_tss_method": getattr(w, "strength_tss_method", None) or _tss.get("strength_tss_method"),
        "session_effort": getattr(w, "session_effort", None),
        "strength_tss_exercises": _tss.get("tss_exercises"),
        "strength_tss_effort_time": _tss.get("tss_effort_time"),
        "strength_tss_per_exercise": _tss.get("per_exercise") or [],
        "source": w.source,
        "strava_activity_pk": str(w.strava_activity_pk) if w.strava_activity_pk else None,
        "stryd_activity_pk": str(w.stryd_activity_pk) if w.stryd_activity_pk else None,
        "strava_activity_url": w.strava_activity_url,
        "is_stryd_synced": w.stryd_activity_pk is not None,
        "has_strava": "strava" in (w.source or "") or w.strava_activity_pk is not None,
        "has_stryd": "stryd" in (w.source or "") or w.stryd_activity_pk is not None,
        "distance_km": float(w.distance_km) if w.distance_km is not None else None,
        "duration_seconds": w.duration_seconds,
        "elapsed_time_seconds": getattr(w, "elapsed_time_seconds", None),
        "avg_hr": w.avg_hr,
        "max_hr": w.max_hr,
        "elevation_m": w.elevation_m,
        "zone2_minutes": w.zone2_minutes,
        "avg_power_w": strava_act.avg_power_w if strava_act else None,
        # Workout-level Stryd aggregates (null → render "—").
        "avg_power": w.avg_power,
        "max_power": w.max_power,
        "np": w.np,
        "avg_cadence_spm": w.avg_cadence_spm,
        "avg_stride_m": float(w.avg_stride_m) if w.avg_stride_m is not None else None,
        "temperature_c": w.temperature_c,
        "humidity_pct": w.humidity_pct,
        "flat_equivalent_pace": float(w.flat_equivalent_pace) if w.flat_equivalent_pace is not None else None,
        "feeling": w.feeling,
        "fuelled": w.fuelled,
        "gel_count": getattr(w, "gel_count", None),
        "first_gel_minute": getattr(w, "first_gel_minute", None),
        "fluid_level": getattr(w, "fluid_level", None),
        "stomach_ok": getattr(w, "stomach_ok", None),
        "shoe_id": str(w.shoe_id) if getattr(w, "shoe_id", None) else None,
        "drills_minutes": w.drills_minutes,
        "created_at": w.created_at.isoformat() if w.created_at else None,
        "exercises": [_exercise_dict(e) for e in exercises],
        "exercises_json": getattr(w, "exercises_json", None),
        "session_v2": _workout_session_v2(w),
        "recompute_pending": w.recompute_pending.isoformat() if getattr(w, "recompute_pending", None) else None,
        **_best_values_dict(w),
        **_compute_session_signals(w),
    }


def _strava_source_dict(sa, prebuilt_streams: dict | None = None) -> dict | None:
    """Full Strava capture for a workout: promoted columns + everything inside the
    detail_payload (laps, per-km splits, best efforts, GPS polyline) and the raw
    per-point streams. Nothing dropped — the union endpoint surfaces all of it.

    When ``prebuilt_streams`` is supplied (from the activity_streams table, already
    downsampled to ≤1 Hz), it is used directly and ``sa.streams_payload`` is never
    accessed, avoiding a 1-5 MB JSONB load per request (issue #1295).
    """
    if sa is None:
        return None
    if prebuilt_streams is not None:
        streams = prebuilt_streams
    else:
        streams = sa.streams_payload if isinstance(sa.streams_payload, dict) else {}

    # For rows synced after issue #1307 the four most-accessed detail scalars live
    # in promoted columns (laps, splits_metric, best_efforts, calories) so we never
    # need to load the full detail_payload blob for them.  For older rows all four
    # promoted columns are NULL; fall back to detail_payload in that case.
    # getattr: unit fixtures (SimpleNamespace) may omit the new columns.
    has_promoted = getattr(sa, "laps", None) is not None
    if has_promoted:
        laps = getattr(sa, "laps", None) or []
        splits_metric = getattr(sa, "splits_metric", None) or []
        best_efforts = getattr(sa, "best_efforts", None) or []
        calories = getattr(sa, "calories", None)
        detail = {}  # only accessed below for the un-promoted fields
    else:
        detail = getattr(sa, "detail_payload", None) or {}
        laps = detail.get("laps") or []
        splits_metric = detail.get("splits_metric") or []
        best_efforts = detail.get("best_efforts") or []
        calories = detail.get("calories")

    # Remaining detail fields that are not yet promoted — needs detail_payload
    # for both old and new rows (segment_efforts, description, gear, map polyline).
    if not has_promoted:
        raw = getattr(sa, "raw_payload", None) or {}
    else:
        raw = {}
    map_obj = detail.get("map") or raw.get("map") or {}

    return {
        "strava_activity_id": sa.strava_activity_id,
        "name": sa.name,
        "activity_type": sa.activity_type,
        "start_time": sa.start_time.isoformat() if sa.start_time else None,
        "distance_km": float(sa.distance_km) if sa.distance_km is not None else None,
        "duration_seconds": sa.duration_seconds,
        "avg_hr": sa.avg_hr,
        "max_hr": sa.max_hr,
        "elevation_m": sa.elevation_m,
        "avg_power_w": sa.avg_power_w,
        "max_power_w": sa.max_power_w,
        "avg_cadence": float(sa.avg_cadence) if sa.avg_cadence is not None else None,
        "suffer_score": sa.suffer_score,
        "device_name": sa.device_name,
        "external_id": sa.external_id,
        "is_stryd_synced": sa.is_stryd_synced,
        # full nested capture (Tier 2 detail)
        "laps": laps,
        "splits_metric": splits_metric,
        "best_efforts": best_efforts,
        "segment_efforts": detail.get("segment_efforts") or [],
        "calories": calories,
        "description": detail.get("description"),
        "gear": detail.get("gear"),
        "map_polyline": map_obj.get("polyline") or map_obj.get("summary_polyline"),
        # Tier 3 streams
        "stream_types": sorted(streams.keys()),
        "streams": streams,
    }


def _stryd_source_dict(sta) -> dict | None:
    """Full Stryd capture: power-based TSS + running dynamics Strava cannot give."""
    if sta is None:
        return None
    # Use pre-computed laps persisted at sync-time (issue #1295).  Avoids
    # materialising the full streams_payload (can be several MB) on every request.
    # Falls back to computing from streams_payload for rows synced before this change.
    manual_laps = getattr(sta, "manual_laps", None)
    if manual_laps is not None:
        laps = manual_laps
    else:
        from backend.services.stryd_laps import compute_manual_laps
        streams = sta.streams_payload if isinstance(sta.streams_payload, dict) else {}
        laps = compute_manual_laps(streams) or ((sta.raw_payload or {}).get("laps") or [])
    return {
        "stryd_activity_id": sta.stryd_activity_id,
        "name": sta.name,
        "start_time": sta.start_time.isoformat() if sta.start_time else None,
        "distance_km": float(sta.distance_km) if sta.distance_km is not None else None,
        "duration_seconds": sta.duration_seconds,
        "avg_power_w": sta.avg_power_w,
        "avg_hr": sta.avg_hr,
        "tss": sta.tss,
        "form_metrics": sta.form_metrics or {},
        "power_zones": sta.power_zones or {},
        "splits": sta.splits or [],
        "laps": laps,
    }


def _unified_workout_dict(w: Workout, strava: dict | None, stryd: dict | None) -> dict:
    """Best-of union across sources — one merged running view with provenance.

    Precedence: workout row (already best-merged by reconcile) wins for core
    fields; Stryd wins for power/TSS/dynamics; Strava wins for laps/GPS/effort.
    """
    def _pick(*vals):
        for v in vals:
            if v is not None:
                return v
        return None

    laps = strava["laps"] if strava else []
    # Per-distance splits: prefer Stryd power splits, else Strava per-km splits.
    splits = (stryd["splits"] if stryd and stryd["splits"] else (strava["splits_metric"] if strava else []))
    return {
        "distance_km": float(w.distance_km) if w.distance_km is not None else _pick(
            stryd and stryd["distance_km"], strava and strava["distance_km"]),
        "duration_seconds": _pick(w.duration_seconds, stryd and stryd["duration_seconds"], strava and strava["duration_seconds"]),
        "avg_hr": _pick(w.avg_hr, stryd and stryd["avg_hr"], strava and strava["avg_hr"]),
        "max_hr": _pick(w.max_hr, strava and strava["max_hr"]),
        "avg_power_w": _pick(stryd and stryd["avg_power_w"], strava and strava["avg_power_w"]),
        "max_power_w": _pick(strava and strava["max_power_w"]),
        "avg_cadence": _pick(strava and strava["avg_cadence"]),
        "elevation_m": _pick(w.elevation_m, strava and strava["elevation_m"]),
        "calories": _pick(strava and strava["calories"]),
        "tss": _pick(w.tss, stryd and stryd["tss"]),
        "tss_source": _pick(w.tss_source, "stryd" if (stryd and stryd["tss"] is not None) else None),
        "relative_effort": _pick(strava and strava["suffer_score"]),
        "laps": laps,
        "splits": splits,
        "gps_polyline": _pick(strava and strava["map_polyline"]),
        "has_gps_stream": bool(strava and "latlng" in strava["stream_types"]),
        "dynamics": stryd["form_metrics"] if stryd else {},
        "power_zones": stryd["power_zones"] if stryd else {},
        "best_efforts": strava["best_efforts"] if strava else [],
    }


def _downsample_streams(streams: dict, mode: str, target: int = 120) -> dict:
    """Shrink raw per-point streams for transport.

    mode='none' → {} ; 'full' → untouched ; 'summary' (default) → each series
    downsampled to ~target points plus min/max/avg (latlng/bool series keep
    points only). Keeps /full chart-ready without shipping thousands of points.
    """
    if not isinstance(streams, dict) or mode == "none":
        return {}
    if mode == "full":
        return streams
    out: dict = {}
    for k, v in streams.items():
        data = v.get("data") if isinstance(v, dict) else None
        if not isinstance(data, list) or not data:
            out[k] = {"n": 0, "data": []}
            continue
        n = len(data)
        step = max(1, n // target)
        entry = {"n": n, "data": data[::step]}
        if k != "latlng":
            nums = [x for x in data if isinstance(x, (int, float)) and not isinstance(x, bool)]
            if nums:
                entry["min"] = min(nums)
                entry["max"] = max(nums)
                entry["avg"] = round(sum(nums) / len(nums), 2)
        out[k] = entry
    return out


def _compute_derived(strava: dict | None, stryd: dict | None) -> dict:
    """Server-derived running metrics from the raw streams + sources.

    Assumptions are explicit in `_assumptions`: NP/IF treat the power stream as
    ~1 Hz and IF uses Stryd critical power when present. All keys omitted when
    their input stream is absent — never fabricated.
    """
    out: dict = {}
    streams = (strava or {}).get("streams") or {}

    def _series(name):
        v = streams.get(name)
        data = v.get("data") if isinstance(v, dict) else None
        return [x for x in data if isinstance(x, (int, float)) and not isinstance(x, bool)] if isinstance(data, list) else []

    watts = _series("watts")
    if watts:
        avg = sum(watts) / len(watts)
        win = min(30, len(watts))
        roll = [sum(watts[i:i + win]) / win for i in range(0, max(1, len(watts) - win + 1))]
        np_ = round((sum(p ** 4 for p in roll) / len(roll)) ** 0.25, 1) if roll else None
        out["normalized_power_w"] = np_
        out["avg_power_w"] = round(avg, 1)
        if np_ and avg:
            out["variability_index"] = round(np_ / avg, 3)
        cp = ((stryd or {}).get("power_zones") or {}).get("critical_power_w")
        if np_ and cp:
            out["intensity_factor"] = round(np_ / cp, 3)

    hr = _series("heartrate")
    vel = _series("velocity_smooth")
    if hr and vel and len(hr) == len(vel) and len(hr) >= 4:
        half = len(hr) // 2

        def _ratio(hs, vs):
            vv = [x for x in vs if x > 0]
            if not hs or not vv:
                return None
            return (sum(hs) / len(hs)) / (sum(vv) / len(vv))

        r1 = _ratio(hr[:half], vel[:half])
        r2 = _ratio(hr[half:], vel[half:])
        if r1 and r2:
            out["hr_decoupling_pct"] = round((r2 / r1 - 1) * 100, 1)

    pz = {k: v for k, v in ((stryd or {}).get("power_zones") or {}).items() if str(k).startswith("z")}
    if pz:
        out["time_in_power_zone_s"] = pz

    if out:
        out["_assumptions"] = "NP/IF assume ~1Hz power stream; IF uses Stryd critical power."
    return out


def _workout_list_dict(w: Workout, exercise_count: int) -> dict:
    src = w.source or ""
    return {
        "id": str(w.id),
        "workout_date": str(w.workout_date),
        "name": w.name,
        "workout_type": w.workout_type,
        "run_subtype": w.run_subtype,
        "remarks": w.remarks,
        "tss": w.tss,
        "tss_source": w.tss_source,
        "source": w.source or w.tss_source or "manual",
        "has_strava": "strava" in src or w.strava_activity_pk is not None,
        "has_stryd": "stryd" in src or w.stryd_activity_pk is not None,
        "strava_activity_url": w.strava_activity_url,
        "distance_km": float(w.distance_km) if w.distance_km is not None else None,
        "duration_seconds": w.duration_seconds,
        "avg_hr": w.avg_hr,
        "max_hr": w.max_hr,
        "elevation_m": w.elevation_m,
        "zone2_minutes": w.zone2_minutes,
        "exercise_count": exercise_count,
        "feeling": w.feeling,
        "fuelled": w.fuelled,
        "gel_count": getattr(w, "gel_count", None),
        "first_gel_minute": getattr(w, "first_gel_minute", None),
        "fluid_level": getattr(w, "fluid_level", None),
        "stomach_ok": getattr(w, "stomach_ok", None),
        "shoe_id": str(w.shoe_id) if getattr(w, "shoe_id", None) else None,
        "drills_minutes": w.drills_minutes,
        "created_at": w.created_at.isoformat() if w.created_at else None,
        **_best_values_dict(w),
    }


@app.get("/api/workouts")
def get_workouts(
    from_date: str = Query(alias="from"),
    to_date: str = Query(alias="to"),
    limit: Optional[int] = Query(default=None, ge=1, le=500),
    user: User = Depends(resolve_user),
):
    uid = user.id
    try:
        from_d = _date.fromisoformat(from_date)
        to_d = _date.fromisoformat(to_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format; use YYYY-MM-DD")
    with Session(engine) as session:
        # limit=1 existence probes (Log "Repeat last") must stay cheap — no
        # Strava/Stryd joinedload, no exercise counts.
        existence_only = limit == 1
        q = session.query(Workout)
        if not existence_only:
            q = q.options(
                joinedload(Workout.strava_activity),
                joinedload(Workout.stryd_activity),
            )
        q = (
            q.filter(
                Workout.user_id == uid,
                Workout.workout_date >= from_d,
                Workout.workout_date <= to_d,
            )
            .order_by(Workout.workout_date.desc(), Workout.created_at.desc())
        )
        if limit is not None:
            q = q.limit(limit)
        workouts = q.all()
        if existence_only:
            return JSONResponse([
                {"id": str(w.id), "workout_date": str(w.workout_date)}
                for w in workouts
            ])
        workout_ids = [w.id for w in workouts]
        exercise_counts: dict = {}
        if workout_ids:
            rows = (
                session.query(
                    WorkoutExercise.workout_id,
                    func.count().label("cnt"),
                )
                .filter(WorkoutExercise.workout_id.in_(workout_ids))
                .group_by(WorkoutExercise.workout_id)
                .all()
            )
            exercise_counts = {row.workout_id: row.cnt for row in rows}
        result = [
            _workout_list_dict(w, exercise_counts.get(w.id, 0))
            for w in workouts
        ]
        return JSONResponse(result)


def _recent_workout_dict(w) -> dict:
    """Compact recent-workout row for the 24h attach/override picker (issue #1242)."""
    dist = float(w.distance_km) if w.distance_km is not None else None
    dur_min = round(w.duration_seconds / 60) if w.duration_seconds else None
    bits = []
    if dur_min:
        bits.append(str(dur_min) + "min")
    if dist:
        bits.append(("%.1f" % dist) + " km")
    if w.tss is not None:
        bits.append(str(round(float(w.tss))) + " TSS")
    return {
        "id": str(w.id),
        "name": w.name,
        "workout_type": w.workout_type,
        "run_subtype": w.run_subtype,
        "source": w.source,
        "created_at": w.created_at.isoformat() if w.created_at else None,
        "start_time": w.start_time.isoformat() if w.start_time else None,
        "duration_seconds": w.duration_seconds,
        "distance_km": dist,
        "meta": " · ".join(bits),
    }


@app.get("/api/workouts/recent")
def get_recent_workouts(
    hours: int = Query(24, ge=1, le=168),
    user: User = Depends(resolve_user),
):
    """Workouts logged/synced in the last ``hours`` (default 24) for the user.

    Ordered newest-first by created_at (when it was logged or synced — catches a
    just-synced run and a just-entered manual workout alike). Includes manual
    entries (source='manual'). Powers the Plan card's attach/override picker.
    """
    cutoff = _datetime.now(_timezone.utc) - _timedelta(hours=hours)
    with Session(engine) as session:
        workouts = (
            session.query(Workout)
            .filter(
                Workout.user_id == user.id,
                Workout.created_at >= cutoff,
            )
            .order_by(Workout.created_at.desc())
            .all()
        )
        return JSONResponse([_recent_workout_dict(w) for w in workouts])


@app.get("/api/workouts/review-queue")
def get_review_queue(user: User = Depends(resolve_user)):
    """Unreviewed workouts dated in the last 7 days (Bangkok workout_date), oldest first (#2053).

    Keyed on workout_date, not created_at, so a re-sync of old activities never
    refills the queue.
    """
    from backend.services.review_queue import review_queue as _review_queue

    with Session(engine) as session:
        return JSONResponse(_review_queue(session, user.id, _today_bkk(), _plan_match_map))


def _review_queue_dict(w, plan_match) -> dict:
    return {
        "id": str(w.id),
        "date": w.workout_date.isoformat(),
        "name": w.name,
        "type": w.workout_type,
        "run_subtype": w.run_subtype,
        "km": float(w.distance_km) if w.distance_km is not None else None,
        "duration_seconds": w.duration_seconds,
        "tss": max(0, round(float(w.tss))) if w.tss is not None else None,
        "session_effort": w.session_effort,
        "remarks": w.remarks,
        "plan_match": plan_match,
    }


@app.post("/api/workouts/{workout_id}/review")
def mark_workout_reviewed(workout_id: str, user: User = Depends(resolve_user)):
    """Mark a workout reviewed (Done · next / Skip review). No RPE needed (#2053)."""
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        w = session.get(Workout, wid)
        if w is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if w.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        if w.reviewed_at is None:
            w.reviewed_at = _datetime.now(_timezone.utc)
            session.commit()
        return JSONResponse({"id": str(w.id), "reviewed_at": w.reviewed_at.isoformat()})


@app.get("/api/workouts/recent-type")
def get_recent_workout_type(user: User = Depends(resolve_user)):
    """Most recently logged workout_type for the session user (issue #525).

    Powers the quick-add form's default Type: the form pre-selects whatever the
    user logged last so they don't re-pick their usual type on every quick log.
    Returns ``{"workout_type": null}`` when the user has no workout history (the
    form then keeps its built-in default).

    The default is derived from the user's own workout history and scoped to the
    session user via ``resolve_user`` — so it is persisted per user, not per
    browser session, and never leaks across users.

    Registered before ``/api/workouts/{workout_id}`` so the literal path is not
    captured as a workout id.
    """
    with Session(engine) as session:
        row = (
            session.query(Workout.workout_type)
            .filter(Workout.user_id == user.id)
            .order_by(Workout.workout_date.desc(), Workout.created_at.desc())
            .first()
        )
    workout_type = row[0] if row and row[0] and row[0].strip() else None
    return JSONResponse({"workout_type": workout_type})


@app.get("/api/exercises/names")
def get_exercise_names(user: User = Depends(resolve_user)):
    """Distinct exercise names for the session user, for autocomplete (issue #531).

    Replaces the ~10 full workout-detail fetches loadSuggestions used to fire
    just to populate the exercise-name datalist — one query, names only.
    """
    with Session(engine) as session:
        rows = (
            session.query(WorkoutExercise.name)
            .join(Workout, WorkoutExercise.workout_id == Workout.id)
            .filter(
                Workout.user_id == user.id,
                WorkoutExercise.name.isnot(None),
            )
            .distinct()
            .order_by(WorkoutExercise.name)
            .all()
        )
        names = [r[0] for r in rows if r[0] and r[0].strip()]
        return JSONResponse(names)


# ── Removed (tombstoned) synced workouts ────────────────────────────────────
# Declared BEFORE /api/workouts/{workout_id} so "removed" isn't parsed as an id.

@app.get("/api/workouts/removed")
def list_removed_workouts(user: User = Depends(resolve_user)):
    """List synced activities the user removed from their log (restorable)."""
    with Session(engine) as session:
        rows = (
            session.query(RemovedActivity)
            .filter(RemovedActivity.user_id == user.id)
            .order_by(RemovedActivity.removed_at.desc())
            .all()
        )
        return JSONResponse([
            {
                "id": str(r.id),
                "source": r.source,
                "external_id": r.external_id,
                "name": r.workout_name,
                "workout_date": r.workout_date.isoformat() if r.workout_date else None,
                "removed_at": r.removed_at.isoformat() if r.removed_at else None,
            }
            for r in rows
        ])


@app.post("/api/workouts/removed/{removed_id}/restore", status_code=200)
def restore_removed_workout(removed_id: str, user: User = Depends(resolve_user)):
    """Clear a tombstone and rebuild the workout from the cached activity.

    Deletes the removed-activity row, then runs reconcile so the workout
    reappears (rebuilt from the still-cached Strava/Stryd activity).
    """
    try:
        rid = _uuid.UUID(removed_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid removed_id")
    with Session(engine) as session:
        row = session.get(RemovedActivity, rid)
        if row is None or row.user_id != user.id:
            raise HTTPException(status_code=404, detail="Removed workout not found")
        session.delete(row)
        session.commit()
    try:
        _reconcile.reconcile_workouts(user.id, user.id)
    except Exception as _rc_exc:
        _logging.getLogger(__name__).warning(
            "reconcile after restore failed for user %s: %s", user.id, _rc_exc
        )
    return JSONResponse({"restored": True})


@app.get("/api/workouts/{workout_id}")
def get_workout(workout_id: str, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        exercises = (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id == wid)
            .order_by(WorkoutExercise.display_order)
            .all()
        )
        data = _workout_dict(workout, exercises)
        data.update(_workout_signal_scores(session, workout, exercises=exercises))
        from backend.utils.workout_types import is_strength_workout as _is_str

        _wt = (workout.workout_type or "").strip().lower()
        data["plan_match"] = _plan_match_map(session, [wid]).get(str(wid))
        if _is_str(workout.workout_type) or _wt in ("plyo", "mobility"):
            from backend.services.strength_detail import build_detail, exercises_from_notes
            from backend.services.strength_tss import canonical_from_workout_exercises

            # exercises_json keeps superset section fields; rows are the fallback.
            canon = getattr(workout, "exercises_json", None) or (
                canonical_from_workout_exercises(exercises) if exercises else []
            )
            data["strength_detail"] = build_detail(
                session, workout, canon, data.get("axis_signal") or []
            )
            data["notes_exercise_suggestion"] = (
                exercises_from_notes(workout.remarks) if not exercises else []
            )
            try:  # #2104: strength board (tiles, section cards, anchor-lift history)
                from backend.services import session_schema as _ss
                from backend.services import strength_sections as _sts

                logged_v2 = workout.session_v2 if isinstance(workout.session_v2, dict) and workout.session_v2.get("sections") else (
                    _ss.convert_legacy(canon) if canon else None
                )
                _ps = (
                    session.query(PlannedSession)
                    .filter(PlannedSession.status != "draft", PlannedSession.matched_workout_id == wid, PlannedSession.user_id == workout.user_id)
                    .first()
                )
                plan_v2 = _ps.session_v2 if _ps is not None and isinstance(_ps.session_v2, dict) and _ps.session_v2.get("sections") else None
                data["strength_board"] = (
                    _sts.build_board(
                        session, workout, logged_v2, plan_v2,
                        _ss.derive_duration_minutes(plan_v2) if plan_v2 else None,
                    )
                )
            except Exception:
                _logging.getLogger(__name__).exception("strength_board failed for %s", wid)
                data["strength_board"] = None
            try:  # #2117: what the strength editor opens with (session JSON, else its plan)
                from backend.services.strength_editor_prefill import build_editor_prefill as _bep

                _pm = data.get("plan_match") or {}
                _pv2 = None
                if _pm.get("planned_id"):
                    _prow = session.get(PlannedSession, _uuid.UUID(_pm["planned_id"]))
                    if _prow is not None and _prow.user_id == workout.user_id and isinstance(_prow.session_v2, dict):
                        _pv2 = _prow.session_v2
                data["editor_prefill"] = _bep(
                    _workout_session_v2(workout), _pv2,
                    duration_seconds=workout.duration_seconds,
                    session_effort=workout.session_effort,
                    tss=data.get("tss"),
                )
            except Exception:
                _logging.getLogger(__name__).exception("editor_prefill failed for %s", wid)
                data["editor_prefill"] = None
        return JSONResponse(data)


@app.get("/api/workouts/{workout_id}/full")
def get_workout_full(
    workout_id: str,
    streams: str = Query("summary"),
    user: User = Depends(resolve_user),
):
    """Maximal union of a workout across every source.

    Returns the core workout, per-source blocks (full Strava detail+streams,
    full Stryd dynamics), a best-of merged `unified` view, a server-`computed`
    metrics block (Normalized Power, IF, HR decoupling, …), and `field_coverage`
    showing which source(s) supplied each metric. This is the read model the
    running-log detail UI will draw from — capture is complete; what to surface
    is a frontend decision.

    `streams` controls per-point payload size: `summary` (default, downsampled +
    min/max/avg), `full` (every point), or `none`.
    """
    if streams not in ("summary", "full", "none"):
        raise HTTPException(status_code=422, detail="streams must be one of: summary, full, none")
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        workout = (
            session.query(Workout)
            .options(
                joinedload(Workout.strava_activity),
                joinedload(Workout.stryd_activity),
            )
            .filter(Workout.id == wid)
            .one_or_none()
        )
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        exercises = (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id == wid)
            .order_by(WorkoutExercise.display_order)
            .all()
        )
        split_rows = (
            session.query(WorkoutSplit)
            .filter(WorkoutSplit.workout_id == wid)
            .order_by(WorkoutSplit.split_index)
            .all()
        )
        if not split_rows:
            from backend.services.reconcile import (
                fill_strava_km_splits_if_missing as _fill_strava_km,
                synthetic_split_rows as _synthetic_splits,
            )
            _sa = getattr(workout, "strava_activity", None)
            _wtype = (workout.workout_type or "").lower()
            _mapped = []
            if _sa is not None and "run" in _wtype:
                _mapped = _fill_strava_km(wid, _sa, user_id=str(user.id))
            if _mapped:
                split_rows = (
                    session.query(WorkoutSplit)
                    .filter(WorkoutSplit.workout_id == wid)
                    .order_by(WorkoutSplit.split_index)
                    .all()
                ) or _synthetic_splits(wid, _mapped)
        prefs = (
            session.query(UserPreferences)
            .filter(UserPreferences.user_id == workout.user_id)
            .first()
        )
        _is_run = (workout.workout_type or "").lower().find("run") >= 0
        if _is_run:
            # Read path: compute for response only — persist on writes/reconcile, not
            # here (concurrent list+detail commits caused Postgres deadlocks).
            tss_result = _compute_running_tss(workout, split_rows, prefs or UserPreferences())
        else:
            tss_result = _compute_running_tss(workout, split_rows, prefs or UserPreferences())
        from backend.models import ActivityStream as _ActivityStream
        from backend.services.activity_streams import activity_streams_to_strava_dict as _as_to_strava
        # Phase C: streams=none must not hydrate deferred GPS/power/HR arrays.
        # Pass {} (not None) so _strava_source_dict does not fall back to
        # sa.streams_payload.
        if streams == "none":
            _prebuilt_streams = {}
        else:
            _stream_row = session.get(_ActivityStream, workout.id)
            _prebuilt_streams = _as_to_strava(_stream_row) if _stream_row else None
        strava = _strava_source_dict(getattr(workout, "strava_activity", None), prebuilt_streams=_prebuilt_streams)
        stryd = _stryd_source_dict(getattr(workout, "stryd_activity", None))
        unified = _unified_workout_dict(workout, strava, stryd)
        # Derive metrics from the full streams BEFORE downsampling for transport.
        # Skip when streams=none — no stream arrays were loaded.
        if streams == "none":
            computed = {}
            _aerobic_result, _aerobic_reason = None, "streams=none"
        else:
            computed = _compute_derived(strava, stryd)
            # Compute aerobic decoupling from full streams (before downsampling).
            _decoupling_threshold = getattr(prefs, "aerobic_decoupling_threshold", None) if prefs else None
            _workout_dict_plain = {
                "workout_type": workout.workout_type,
                "duration_seconds": workout.duration_seconds,
                "avg_hr": workout.avg_hr,
            }
            _raw_streams = (strava or {}).get("streams") or {} if strava else {}
            _splits_plain = [
                {
                    "split_index": s.split_index,
                    "duration_seconds": s.duration_seconds,
                    "avg_hr": s.avg_hr,
                    "avg_power": s.avg_power,
                    "distance_km": float(s.distance_km) if s.distance_km is not None else None,
                }
                for s in split_rows
            ]
            _decoupling_input = _raw_streams if _raw_streams else (_splits_plain or None)
            _aerobic_result, _aerobic_reason = _compute_decoupling(
                _workout_dict_plain, _decoupling_input, _decoupling_threshold
            )
            # Apply heat/humidity correction when environmental data is present (AC4).
            if _aerobic_result is not None:
                _heat_factor, _heat_active = _compute_heat_correction_factor(
                    temperature_c=getattr(workout, "temperature_c", None),
                    humidity_pct=getattr(workout, "humidity_pct", None),
                )
                if _heat_active:
                    _aerobic_result = _apply_heat_correction(
                        _aerobic_result, _heat_factor, _decoupling_threshold
                    )
        if strava is not None:
            strava["streams"] = _downsample_streams(strava.get("streams") or {}, streams)
        coverage = {
            "strava": bool(strava),
            "stryd": bool(stryd),
            "has_laps": bool(unified["laps"]),
            "has_splits": bool(unified["splits"]),
            "has_gps": bool(unified["gps_polyline"]) or unified["has_gps_stream"],
            "has_streams": bool(strava and strava["stream_types"]),
            "has_dynamics": bool(unified["dynamics"]),
            "has_power": unified["avg_power_w"] is not None,
            "has_tss": unified["tss"] is not None,
        }
        # Authoritative TSS: manual entry wins; else app-computed (not Stryd stress).
        if workout.tss_source == "manual" and workout.tss is not None:
            authoritative_tss = int(workout.tss)
        elif tss_result.get("tss") is not None:
            authoritative_tss = int(round(tss_result["tss"]))
        elif workout.tss is not None:
            authoritative_tss = int(workout.tss)
        else:
            authoritative_tss = None
        # Manual lap presses expose real interval reps that stored 1 km splits hide;
        # pass them so detection/pairing runs on them.  Use the persisted manual_laps
        # column (issue #1295) to avoid re-materialising streams_payload.
        _manual_laps_for_profile = None
        try:
            _sta = getattr(workout, "stryd_activity", None)
            if _sta is not None:
                _persisted = getattr(_sta, "manual_laps", None)
                if _persisted is not None:
                    _mlaps = _persisted
                elif streams == "none":
                    # Phase C: do not touch deferred streams_payload.
                    _mlaps = []
                else:
                    _streams = _sta.streams_payload if isinstance(_sta.streams_payload, dict) else None
                    from backend.services.stryd_laps import compute_manual_laps as _cml
                    _mlaps = _cml(_streams) if _streams else []
            else:
                _mlaps = []
            if _mlaps:
                from types import SimpleNamespace as _SNS
                _manual_laps_for_profile = [
                    _SNS(
                        split_index=_i + 1,
                        duration_seconds=_l.get("duration_seconds"),
                        distance_km=_l.get("distance_km"),
                        avg_power=_l.get("avg_power"),
                        avg_hr=_l.get("avg_hr"),
                        lap_type="manual",
                    )
                    for _i, _l in enumerate(_mlaps)
                ]
        except Exception:
            _manual_laps_for_profile = None
        detected_profile = _get_session_profile(
            workout, split_rows, prefs, manual_laps=_manual_laps_for_profile
        )
        _prefs_dict_for_zones = {
            "ftp_w": prefs.ftp_w if prefs is not None else None,
            "threshold_hr": prefs.threshold_hr if prefs is not None else None,
            "threshold_pace_seconds_per_km": (
                prefs.threshold_pace_seconds_per_km if prefs is not None else None
            ),
        }
        intensity_zones = _agg_zones(split_rows, _prefs_dict_for_zones)
        _workout_block = _workout_dict(workout, exercises)
        _workout_block.update(_workout_signal_scores(session, workout, exercises=exercises))
        if (
            _is_run
            and workout.tss_source != "manual"
            and tss_result.get("tss") is not None
        ):
            _workout_block["tss"] = int(round(tss_result["tss"]))
            if tss_result.get("method") and tss_result["method"] != "none":
                _workout_block["tss_method"] = tss_result["method"]
        response_body: dict = {
            "workout": _workout_block,
            "splits": [_split_dict(s) for s in split_rows],
            "sources": {"strava": strava, "stryd": stryd},
            "unified": unified,
            "computed": computed,
            "field_coverage": coverage,
            "tss": authoritative_tss,
            "tss_method": tss_result["method"],
            "tss_partial": tss_result["partial"],
            "computed_tss": tss_result["tss"],
            "detected_profile": detected_profile,
            "aerobic_decoupling": _aerobic_result,
            "intensity_zones": intensity_zones,
        }
        if _aerobic_reason is not None:
            response_body["aerobic_decoupling_reason"] = _aerobic_reason
        # Stop detection + sensor glitches (revamp P6-2, #1876). Strava laps carry
        # real moving/elapsed per lap; fall back to stored splits.
        from backend.services import stop_detection as _sd
        _sd_laps = _sd.laps_from_strava(unified["laps"]) or _sd.laps_from_splits(split_rows)
        response_body["stop_detection"] = _sd.detect_stops_and_glitches(_sd_laps)
        _race = (
            session.query(Race)
            .filter(
                Race.user_id == workout.user_id,
                Race.race_date == workout.workout_date,
                Race.race_type == "race",
                Race.status == "done",
            )
            .first()
        )
        if _race is not None:
            response_body["race_result"] = _sd.race_result_time(
                _race.actual_time_seconds, workout.elapsed_time_seconds, workout.duration_seconds
            )
        _counted_tss = _session_tss(workout, prefs=prefs)
        response_body["tss_block"] = {
            **_counted_tss,
            "tss_dual_notice": _tss_dual_values_differ_notice(
                _counted_tss.get("tss_power"), _counted_tss.get("tss_stryd")
            ),
        }
        plan_match = _plan_match_map(session, [wid]).get(str(wid))
        response_body["plan_match"] = plan_match
        try:  # #2103: run section cards (plan target + one done summary each)
            from backend.services import plan_vs_done as _pvd
            _ps = (
                session.query(PlannedSession)
                .filter(PlannedSession.status != "draft", PlannedSession.matched_workout_id == wid, PlannedSession.user_id == workout.user_id)
                .first()
            )
            response_body["run_sections"] = _pvd.run_drawer_sections(_ps, split_rows) if _ps is not None else []
        except Exception:
            response_body["run_sections"] = []
        if plan_match and plan_match.get("planned_tss") is not None:
            actual_tss = _counted_tss.get("tss")
            planned_tss = float(plan_match["planned_tss"])
            delta = (float(actual_tss) - planned_tss) if actual_tss is not None else None
            pct = (
                round((delta / planned_tss) * 100, 1)
                if delta is not None and planned_tss > 0
                else None
            )
            response_body["plan_vs_actual"] = {
                "planned_tss": planned_tss,
                "actual_tss": actual_tss,
                "delta_tss": round(delta, 1) if delta is not None else None,
                "delta_pct": pct,
                "warn": abs(pct or 0) > 10 if pct is not None else False,
                "planned_name": plan_match.get("planned_name"),
            }
        else:
            response_body["plan_vs_actual"] = None
        form_row = (
            session.query(RunFormMetrics)
            .filter(RunFormMetrics.workout_id == wid, RunFormMetrics.user_id == workout.user_id)
            .first()
        )
        if form_row is not None:
            response_body["form"] = {
                "gct_ms": float(form_row.gct_ms) if form_row.gct_ms is not None else None,
                "lss_kn_m": float(form_row.lss_kn_m) if form_row.lss_kn_m is not None else None,
                "vertical_oscillation_cm": (
                    float(form_row.vertical_oscillation_cm)
                    if form_row.vertical_oscillation_cm is not None
                    else None
                ),
                "cadence_spm": float(form_row.cadence_spm) if form_row.cadence_spm is not None else None,
            }
        else:
            response_body["form"] = None
        response_body.update(_compute_session_signals(workout))
        return JSONResponse(response_body)


def _warm_load_after_write(user_id, *dates) -> None:
    """Refresh the training-load snapshot after a workout write.

    Phase 2: when PRECOMPUTE_ON_WRITE_ENABLED and the worker is in queue mode,
    offload the 180-day EWMA recompute to the worker (keeps the write response
    fast) — the worker warms today's snapshot, and current_load() falls back to
    an inline recompute if it reads before the worker catches up, so a brief lag
    is safe. Otherwise (flag off / http mode / enqueue failed) recompute inline,
    the prior behavior. Never raises."""
    clean = [d for d in dates if d is not None]
    if _worker_client.precompute_on_write_enabled():
        res = _worker_client.delegate_precompute(str(user_id), dates=clean)
        if res.get("queued"):
            return
    for d in clean:
        try:
            daily_update(str(user_id), d)
        except Exception as _exc:
            _logging.getLogger(__name__).warning(
                "daily_update failed for user %s date %s: %s", user_id, d, _exc, exc_info=True
            )


@app.post("/api/workouts", status_code=201)
def post_workout(body: WorkoutIn, user: User = Depends(resolve_user)):
    uid = user.id
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Workout name is required")
    if not body.workout_type or not body.workout_type.strip():
        raise HTTPException(status_code=422, detail="workout_type is required")
    try:
        workout_date = _date.fromisoformat(body.workout_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid workout_date; use YYYY-MM-DD")
    if workout_date > _today_bkk():
        raise HTTPException(status_code=422, detail="workout_date cannot be in the future")
    if body.tss is not None and body.tss < 0:
        raise HTTPException(status_code=422, detail="tss must be >= 0")
    if body.distance_km is not None and body.distance_km < 0:
        raise HTTPException(status_code=422, detail="distance_km must be >= 0")
    if body.duration_seconds is not None and body.duration_seconds < 0:
        raise HTTPException(status_code=422, detail="duration_seconds must be >= 0")
    if body.avg_hr is not None and not (20 <= body.avg_hr <= 250):
        raise HTTPException(status_code=422, detail="avg_hr must be between 20 and 250")
    if body.max_hr is not None and not (20 <= body.max_hr <= 250):
        raise HTTPException(status_code=422, detail="max_hr must be between 20 and 250")
    if body.zone2_minutes is not None and not (0 <= body.zone2_minutes <= 600):
        raise HTTPException(status_code=422, detail="zone2_minutes must be between 0 and 600")
    _validate_drills_minutes(body.drills_minutes)
    if body.first_gel_minute is not None and not (0 <= body.first_gel_minute <= 300):
        raise HTTPException(status_code=422, detail="first_gel_minute must be 0–300")
    if body.source is not None and body.source not in _VALID_SOURCES:
        raise HTTPException(status_code=422, detail="source must be one of: " + ", ".join(sorted(_VALID_SOURCES)))
    if body.strava_activity_url is not None and body.strava_activity_url != "":
        if not body.strava_activity_url.startswith("https://"):
            raise HTTPException(status_code=422, detail="strava_activity_url must use the https scheme")
    for ex in body.exercises:
        _validate_exercise(ex)
    with Session(engine) as session:
        workout = Workout(
            user_id=uid,
            name=name,
            workout_date=workout_date,
            workout_type=_normalize_workout_type(body.workout_type),
            remarks=body.remarks.strip() if body.remarks else None,
            tss=body.tss,
            tss_source='manual' if body.tss is not None else None,
            distance_km=body.distance_km,
            duration_seconds=body.duration_seconds,
            avg_hr=body.avg_hr,
            max_hr=body.max_hr,
            elevation_m=body.elevation_m,
            zone2_minutes=body.zone2_minutes,
            source=body.source,
            strava_activity_url=body.strava_activity_url,
            avg_power=body.avg_power,
            max_power=body.max_power,
            np=body.np,
            avg_cadence_spm=body.avg_cadence_spm,
            avg_stride_m=body.avg_stride_m,
            temperature_c=body.temperature_c,
            humidity_pct=body.humidity_pct,
            fuelled=body.fuelled,
            first_gel_minute=body.first_gel_minute,
            drills_minutes=body.drills_minutes,
        )
        session.add(workout)
        session.flush()
        exercises = []
        for i, ex in enumerate(body.exercises):
            e = WorkoutExercise(
                workout_id=workout.id,
                display_order=i,
                block=ex.block,
                name=ex.name.strip(),
                sets=ex.sets,
                reps=ex.reps,
                weight_kg=ex.weight_kg,
                duration=ex.duration,
                rpe=ex.rpe,
                distance_km=ex.distance_km,
                duration_seconds=ex.duration_seconds,
                avg_hr=ex.avg_hr,
                sets_json=ex.sets_json,
            )
            session.add(e)
            exercises.append(e)
        if body.exercises_json is not None:
            from backend.services.session_strength_save import validate_and_apply_json

            result, errors = validate_and_apply_json(
                session,
                workout,
                exercises=body.exercises_json,
                duration_seconds=body.duration_seconds,
                session_effort=body.session_effort,
                strength_tss_method=body.strength_tss_method,
            )
            if errors:
                session.rollback()
                raise HTTPException(status_code=422, detail={"errors": errors})
        session.commit()
        session.refresh(workout)
        exercises = (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id == workout.id)
            .order_by(WorkoutExercise.display_order)
            .all()
        )
        try:
            _persist_running_tss(workout.id, session)
            session.commit()
            session.refresh(workout)
        except Exception as _tss_exc:
            _logging.getLogger(__name__).warning(
                "persist_running_tss failed for workout %s: %s", workout.id, _tss_exc, exc_info=True
            )
        _warm_load_after_write(uid, workout_date)
        try:
            _recompute_autofill(uid, _week_start_bangkok(workout_date))
        except Exception as _af_exc:
            _logging.getLogger(__name__).warning(
                "autofill recompute failed for user %s week %s: %s", uid, workout_date, _af_exc
            )
        try:
            _run_checkpoint_autodetection(workout)
        except Exception as _cd_exc:
            _logging.getLogger(__name__).warning(
                "checkpoint autodetection failed for workout %s: %s", workout.id, _cd_exc, exc_info=True
            )
        try:
            _run_race_autocomplete(workout)
        except Exception as _ra_exc:
            _logging.getLogger(__name__).warning(
                "race auto-complete failed for workout %s: %s", workout.id, _ra_exc, exc_info=True
            )
        if workout.workout_type == "strength":
            try:
                from backend.services.muscle_load import recompute_strength_load_for_date as _rsl
                _rsl(uid, workout_date)
            except Exception as _ml_exc:
                _logging.getLogger(__name__).warning(
                    "muscle_load recompute failed for workout %s: %s", workout.id, _ml_exc, exc_info=True
                )
        return JSONResponse(status_code=201, content=_workout_dict(workout, exercises))


@app.patch("/api/workouts/{workout_id}")
def patch_workout(workout_id: str, body: WorkoutPatch, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    # Validate exercises up front so a bad exercise 422s before any field mutation.
    if body.exercises is not None:
        for _ex in body.exercises:
            _validate_exercise(_ex)
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        from backend.services.workout_overrides import clear_override, set_override

        _old_workout_date = workout.workout_date
        _old_workout_type = workout.workout_type
        if body.reset_synced_name:
            clear_override(workout, "name")
        if body.name is not None:
            name = body.name.strip()
            if not name:
                raise HTTPException(status_code=422, detail="Workout name is required")
            workout.name = name
            set_override(workout, "name", name)
        if body.workout_date is not None:
            try:
                d = _date.fromisoformat(body.workout_date)
            except ValueError:
                raise HTTPException(status_code=422, detail="Invalid workout_date; use YYYY-MM-DD")
            if d > _today_bkk():
                raise HTTPException(status_code=422, detail="workout_date cannot be in the future")
            workout.workout_date = d
        if body.workout_type is not None:
            t = body.workout_type.strip()
            if not t:
                raise HTTPException(status_code=422, detail="workout_type is required")
            workout.workout_type = _normalize_workout_type(t)
        if 'run_subtype' in body.model_fields_set:
            # None/empty clears it; otherwise must be one of the allowed values.
            rs = body.run_subtype
            if rs is None or (isinstance(rs, str) and rs.strip() == ""):
                workout.run_subtype = None
            else:
                canon = _canonical_run_subtype(rs)
                if canon is None:
                    raise HTTPException(
                        status_code=422,
                        detail="run_subtype must be one of: " + ", ".join(sorted(_RUN_SUBTYPE_VALUES)),
                    )
                workout.run_subtype = canon
        if body.remarks is not None:
            workout.remarks = body.remarks.strip() or None
        if 'tss' in body.model_fields_set:
            if body.tss is None:
                workout.tss = None
                workout.tss_source = None
            else:
                if body.tss < 0:
                    raise HTTPException(status_code=422, detail="tss must be >= 0")
                workout.tss = body.tss
                workout.tss_source = 'manual'
        if 'distance_km' in body.model_fields_set:
            if body.distance_km is not None and body.distance_km < 0:
                raise HTTPException(status_code=422, detail="distance_km must be >= 0")
            workout.distance_km = body.distance_km
            if body.distance_km is not None:
                set_override(workout, "distance_km", float(body.distance_km))
            else:
                clear_override(workout, "distance_km")
        if 'duration_seconds' in body.model_fields_set:
            if body.duration_seconds is not None and body.duration_seconds < 0:
                raise HTTPException(status_code=422, detail="duration_seconds must be >= 0")
            workout.duration_seconds = body.duration_seconds
            if body.duration_seconds is not None:
                set_override(workout, "duration_seconds", int(body.duration_seconds))
            else:
                clear_override(workout, "duration_seconds")
        if 'avg_hr' in body.model_fields_set:
            if body.avg_hr is not None and not (20 <= body.avg_hr <= 250):
                raise HTTPException(status_code=422, detail="avg_hr must be between 20 and 250")
            workout.avg_hr = body.avg_hr
            if body.avg_hr is not None:
                set_override(workout, "avg_hr", int(body.avg_hr))
            else:
                clear_override(workout, "avg_hr")
        if 'max_hr' in body.model_fields_set:
            if body.max_hr is not None and not (20 <= body.max_hr <= 250):
                raise HTTPException(status_code=422, detail="max_hr must be between 20 and 250")
            workout.max_hr = body.max_hr
        if 'elevation_m' in body.model_fields_set:
            workout.elevation_m = body.elevation_m
        if 'zone2_minutes' in body.model_fields_set:
            if body.zone2_minutes is not None and not (0 <= body.zone2_minutes <= 600):
                raise HTTPException(status_code=422, detail="zone2_minutes must be between 0 and 600")
            workout.zone2_minutes = body.zone2_minutes
        if 'source' in body.model_fields_set:
            if body.source is not None and body.source not in _VALID_SOURCES:
                raise HTTPException(status_code=422, detail="source must be one of: " + ", ".join(sorted(_VALID_SOURCES)))
            workout.source = body.source
        if 'strava_activity_url' in body.model_fields_set:
            if body.strava_activity_url is not None and body.strava_activity_url != "":
                if not body.strava_activity_url.startswith("https://"):
                    raise HTTPException(status_code=422, detail="strava_activity_url must use the https scheme")
            workout.strava_activity_url = body.strava_activity_url
        if 'avg_power' in body.model_fields_set:
            workout.avg_power = body.avg_power
        if 'max_power' in body.model_fields_set:
            workout.max_power = body.max_power
        if 'np' in body.model_fields_set:
            workout.np = body.np
        if 'avg_cadence_spm' in body.model_fields_set:
            workout.avg_cadence_spm = body.avg_cadence_spm
        if 'avg_stride_m' in body.model_fields_set:
            workout.avg_stride_m = body.avg_stride_m
        if 'temperature_c' in body.model_fields_set:
            workout.temperature_c = body.temperature_c
        if 'humidity_pct' in body.model_fields_set:
            workout.humidity_pct = body.humidity_pct
        if 'fuelled' in body.model_fields_set:
            # Explicit null returns it to unknown rather than to "no" — the
            # long-run-fuel habit only ticks on a literal True.
            workout.fuelled = body.fuelled
        if "gel_count" in body.model_fields_set:
            if body.gel_count is not None and not (0 <= body.gel_count <= 12):
                raise HTTPException(status_code=422, detail="gel_count must be 0–12")
            workout.gel_count = body.gel_count
            if body.gel_count is not None:
                workout.fuelled = body.gel_count > 0
        if "first_gel_minute" in body.model_fields_set:
            fg = body.first_gel_minute
            if fg is not None and not (0 <= fg <= 300):
                raise HTTPException(status_code=422, detail="first_gel_minute must be 0–300")
            workout.first_gel_minute = fg
        if "fluid_level" in body.model_fields_set:
            fl = body.fluid_level
            if fl is not None:
                fl = fl.strip().lower()
                if fl not in ("low", "ok", "high"):
                    raise HTTPException(status_code=422, detail="fluid_level must be low, ok, or high")
                workout.fluid_level = fl
            else:
                workout.fluid_level = None
        if "stomach_ok" in body.model_fields_set:
            workout.stomach_ok = body.stomach_ok
        if "shoe_id" in body.model_fields_set:
            from backend.models import AthleteShoe
            from backend.services.athlete_shoes import recompute_shoe_stats
            old_shoe = workout.shoe_id
            if body.shoe_id is None or body.shoe_id == "":
                workout.shoe_id = None
            else:
                try:
                    sid = _uuid.UUID(body.shoe_id)
                except ValueError:
                    raise HTTPException(status_code=422, detail="Invalid shoe_id") from None
                shoe = session.get(AthleteShoe, sid)
                if shoe is None or shoe.user_id != user.id:
                    raise HTTPException(status_code=422, detail="Unknown shoe_id")
                workout.shoe_id = sid
            session.flush()
            for sid in {old_shoe, workout.shoe_id}:
                if sid:
                    recompute_shoe_stats(session, user.id, sid)
        if 'drills_minutes' in body.model_fields_set:
            # Explicit null returns it to unknown, which is distinct from 0
            # ("logged the session, did no drills").
            _validate_drills_minutes(body.drills_minutes)
            workout.drills_minutes = body.drills_minutes
        if 'feeling' in body.model_fields_set:
            # None/empty clears it; otherwise must be one of the allowed values.
            fl = body.feeling
            if fl is None or (isinstance(fl, str) and fl.strip() == ""):
                workout.feeling = None
            else:
                fl = fl.strip().lower()
                if fl not in _FEELING_VALUES:
                    raise HTTPException(
                        status_code=422,
                        detail="feeling must be one of: " + ", ".join(sorted(_FEELING_VALUES)),
                    )
                workout.feeling = fl
        if "tss_method_override" in body.model_fields_set:
            ov = body.tss_method_override
            if ov is None or (isinstance(ov, str) and ov.strip() == ""):
                workout.tss_method_override = None
            else:
                ov = ov.strip().lower()
                if ov not in ("power", "stryd"):
                    raise HTTPException(
                        status_code=422,
                        detail="tss_method_override must be 'power' or 'stryd'",
                    )
                workout.tss_method_override = ov
        # Replace the exercise list when the client sent one (the Form editor
        # always does on edit) — same delete-and-recreate as /exercises/replace,
        # so per-exercise fields like rpe/sets_json actually persist.
        if body.exercises is not None:
            session.query(WorkoutExercise).filter(WorkoutExercise.workout_id == wid).delete()
            for i, ex in enumerate(body.exercises):
                session.add(WorkoutExercise(
                    workout_id=wid,
                    display_order=i,
                    block=ex.block,
                    name=ex.name.strip(),
                    sets=ex.sets,
                    reps=ex.reps,
                    weight_kg=ex.weight_kg,
                    duration=ex.duration,
                    rpe=ex.rpe,
                    distance_km=ex.distance_km,
                    duration_seconds=ex.duration_seconds,
                    avg_hr=ex.avg_hr,
                    sets_json=ex.sets_json,
                ))
        if body.session_v2 is not None:
            workout.session_v2 = _checked_session_v2(body.session_v2)
        if body.exercises_json is not None:
            from backend.services.session_strength_save import validate_and_apply_json

            if "session_effort" in body.model_fields_set and body.session_effort is not None:
                if not (1 <= body.session_effort <= 10):
                    raise HTTPException(status_code=422, detail="session_effort must be 1–10")
            if "strength_tss_method" in body.model_fields_set and body.strength_tss_method:
                sm = body.strength_tss_method.strip().lower()
                if sm not in ("exercises", "effort_time"):
                    raise HTTPException(status_code=422, detail="strength_tss_method must be exercises or effort_time")
            result, errors = validate_and_apply_json(
                session,
                workout,
                exercises=body.exercises_json,
                duration_seconds=body.duration_seconds if "duration_seconds" in body.model_fields_set else workout.duration_seconds,
                session_effort=body.session_effort if "session_effort" in body.model_fields_set else workout.session_effort,
                strength_tss_method=body.strength_tss_method if "strength_tss_method" in body.model_fields_set else workout.strength_tss_method,
            )
            if errors:
                raise HTTPException(status_code=422, detail={"errors": errors})
        elif "session_effort" in body.model_fields_set or "strength_tss_method" in body.model_fields_set:
            if "session_effort" in body.model_fields_set:
                if body.session_effort is not None and not (1 <= body.session_effort <= 10):
                    raise HTTPException(status_code=422, detail="session_effort must be 1–10")
                workout.session_effort = body.session_effort
            if "strength_tss_method" in body.model_fields_set:
                sm = (body.strength_tss_method or "").strip().lower() or None
                if sm and sm not in ("exercises", "effort_time"):
                    raise HTTPException(status_code=422, detail="strength_tss_method must be exercises or effort_time")
                workout.strength_tss_method = sm
        # Stamp updated_at so edits (e.g. marking a run as an interval) change the
        # workout-set fingerprint — the summary/performance cache signature
        # includes MAX(updated_at), so a type edit busts the cache and the
        # Performance Speed feed refreshes without waiting for a new sync.
        workout.updated_at = _datetime.now(_timezone.utc)
        from backend.services.data_version import bump_data_version

        bump_data_version(session, user.id)
        session.commit()
        exercises = (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id == wid)
            .order_by(WorkoutExercise.display_order)
            .all()
        )
        session.refresh(workout)
        try:
            _persist_running_tss(wid, session)
            session.commit()
            session.refresh(workout)
        except Exception as _tss_exc:
            _logging.getLogger(__name__).warning(
                "persist_running_tss failed for workout %s: %s", wid, _tss_exc, exc_info=True
            )
        if "session_effort" in body.model_fields_set:
            try:
                from backend.services.strength_tss import apply_effort_time_tss as _apply_effort_tss

                if _apply_effort_tss(session, workout):
                    session.commit()
                    session.refresh(workout)
            except Exception as _st_exc:
                _logging.getLogger(__name__).warning(
                    "apply_effort_time_tss failed for workout %s: %s", wid, _st_exc, exc_info=True
                )
        _warm_load_after_write(workout.user_id, _old_workout_date, workout.workout_date)
        try:
            for _ws in {_week_start_bangkok(_old_workout_date), _week_start_bangkok(workout.workout_date)}:
                _recompute_autofill(workout.user_id, _ws)
        except Exception as _af_exc:
            _logging.getLogger(__name__).warning(
                "autofill recompute failed for user %s: %s", workout.user_id, _af_exc
            )
        if "strength" in {_old_workout_type, workout.workout_type}:
            try:
                from backend.services.muscle_load import recompute_strength_load_for_date as _rsl
                for _ml_date in {_old_workout_date, workout.workout_date}:
                    _rsl(workout.user_id, _ml_date)
            except Exception as _ml_exc:
                _logging.getLogger(__name__).warning(
                    "muscle_load recompute failed for workout %s: %s", wid, _ml_exc, exc_info=True
                )
        return JSONResponse(_workout_dict(workout, exercises))


@app.delete("/api/workouts/{workout_id}", status_code=204)
def delete_workout(workout_id: str, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        _del_date = workout.workout_date
        _del_uid = workout.user_id
        _del_workout_type = workout.workout_type
        # Tombstone any linked synced activities so the next sync/reconcile does
        # NOT recreate this workout. Snapshot name/date for the Removed list.
        _tombstone_links = []
        if workout.strava_activity_pk is not None:
            sa_row = session.get(StravaActivity, workout.strava_activity_pk)
            if sa_row is not None:
                _tombstone_links.append(("strava", str(sa_row.strava_activity_id)))
        if workout.stryd_activity_pk is not None:
            st_row = session.get(StrydActivity, workout.stryd_activity_pk)
            if st_row is not None:
                _tombstone_links.append(("stryd", str(st_row.stryd_activity_id)))
        for _src, _ext in _tombstone_links:
            exists = (
                session.query(RemovedActivity.id)
                .filter(
                    RemovedActivity.user_id == _del_uid,
                    RemovedActivity.source == _src,
                    RemovedActivity.external_id == _ext,
                )
                .first()
            )
            if exists is None:
                session.add(RemovedActivity(
                    user_id=_del_uid,
                    source=_src,
                    external_id=_ext,
                    workout_name=workout.name,
                    workout_date=workout.workout_date,
                ))
        session.delete(workout)
        session.commit()
    # A deletion removes TSS from the series, so the load snapshot is now stale;
    # warm it (worker in queue mode, else inline). Previously nothing refreshed
    # it, so the next current_load() read paid the recompute.
    _warm_load_after_write(_del_uid, _del_date)
    try:
        _recompute_autofill(_del_uid, _week_start_bangkok(_del_date))
    except Exception as _af_exc:
        _logging.getLogger(__name__).warning(
            "autofill recompute failed for user %s week %s: %s", _del_uid, _del_date, _af_exc
        )
    if _del_workout_type == "strength":
        try:
            from backend.services.muscle_load import recompute_strength_load_for_date as _rsl
            _rsl(_del_uid, _del_date)
        except Exception as _ml_exc:
            _logging.getLogger(__name__).warning(
                "muscle_load recompute failed after delete for user %s date %s: %s",
                _del_uid, _del_date, _ml_exc, exc_info=True,
            )
    return Response(status_code=204)


# ── Planned sessions (new Plan tab — weekly training schedule) ────────────────
# Distinct from Projection's ramp/taper load model (TrainingPlan/PlannedLoad).
# Link-only: matched_workout_id → workouts.id; Log tab unchanged.

_PLANNED_SESSION_TYPES = {"run", "strength", "plyo", "stretch", "rest", "mobility", "race"}
_PLANNED_STATUSES = {
    "planned", "missed", "missed_auto", "missed_manual",
    "needs_review", "done_auto", "done_manual", "skipped",
}


class PlannedSessionIn(BaseModel):
    planned_date: str
    session_type: str
    name: Optional[str] = None
    structure: Optional[dict] = None
    notes: Optional[str] = None
    plan_source: Optional[str] = None
    session_v2: Optional[dict] = None  # #2106 JSON-first editor (schema_version 2)


class PlannedSessionPatch(BaseModel):
    planned_date: Optional[str] = None
    session_type: Optional[str] = None
    name: Optional[str] = None
    structure: Optional[dict] = None
    notes: Optional[str] = None
    confirm_warnings: Optional[bool] = False
    session_v2: Optional[dict] = None  # #2106 JSON-first editor (schema_version 2)


class PlanRuleEvaluateIn(BaseModel):
    action: str = "move"
    session_id: Optional[str] = None
    planned_date: str
    session_type: Optional[str] = None
    structure: Optional[dict] = None
    source: Optional[str] = None
    estimated_tss: Optional[float] = None


class PlannedSessionMatchIn(BaseModel):
    workout_id: str


def _validate_planned_tss(ptype: Optional[str], structure, session_v2=None) -> None:
    """#2113: a planned run or strength session never takes a TSS <= 0."""
    if (ptype or "").lower() not in ("run", "strength"):
        return
    for src in (structure, session_v2):
        if not isinstance(src, dict):
            continue
        for key in ("target_tss", "estimated_tss", "tss"):
            if key not in src or src[key] is None:
                continue
            try:
                val = float(src[key])
            except (TypeError, ValueError):
                val = 0.0
            if val <= 0:
                raise HTTPException(
                    status_code=422,
                    detail={"field": key, "error": "must be greater than 0 for planned runs and strength"},
                )


def _validate_planned_type(t: str) -> str:
    t = (t or "").strip().lower()
    if t not in _PLANNED_SESSION_TYPES:
        raise HTTPException(
            status_code=422,
            detail={"field": "session_type", "error": "must be one of: " + ", ".join(sorted(_PLANNED_SESSION_TYPES))},
        )
    return t


_PLAN_SOURCE_VALUES = frozenset({"coach", "support", "user", "mine"})


def _validate_plan_source(s: Optional[str], *, default: str = "support") -> str:
    if s is None or not str(s).strip():
        return default
    val = str(s).strip().lower()
    if val not in _PLAN_SOURCE_VALUES:
        raise HTTPException(
            status_code=422,
            detail={"field": "plan_source", "error": "must be one of: coach, support, user"},
        )
    return val


def _validate_planned_date(s: str) -> _date:
    try:
        return _date.fromisoformat((s or "").strip())
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail={"field": "planned_date", "error": "must be ISO YYYY-MM-DD"},
        )


def _workout_actual_summary(w) -> dict:
    """Compact actual-workout summary attached to a matched planned session.

    Includes the REAL logged exercises (name/sets/reps/weight/RPE, from
    WorkoutExercise) when present, so the Plan tab's session detail can show
    what actually happened at the gym instead of only the planned structure —
    and `needs_rpe` flags when any of them is missing an RPE, so the athlete
    is prompted to fill it in. Because this always reads live off the matched
    Workout row, editing that workout's exercises (e.g. adding RPE) on the Log
    tab is reflected here on the next Plan-tab load — no separate sync step.
    """
    dist = float(w.distance_km) if w.distance_km is not None else None
    dur_min = round(w.duration_seconds / 60) if w.duration_seconds else None
    bits = []
    if dur_min:
        bits.append(str(dur_min) + "min")
    if w.tss is not None:
        bits.append(str(round(float(w.tss))) + " TSS")
    elif dist:
        bits.append(("%.1f" % dist) + " km")

    exercises = []
    for e in sorted(w.exercises or [], key=lambda e: e.display_order):
        exercises.append({
            "id": str(e.id),
            "name": e.name,
            "sets": e.sets,
            "reps": e.reps,
            "weight_kg": float(e.weight_kg) if e.weight_kg is not None else None,
            "duration": e.duration,
            "rpe": e.rpe,
        })
    needs_rpe = any(e["rpe"] is None for e in exercises) if exercises else False

    return {
        "id": str(w.id),
        "name": w.name,
        "workout_type": w.workout_type,
        "run_subtype": w.run_subtype,
        "date": str(w.workout_date),
        "distance_km": dist,
        "duration_seconds": w.duration_seconds,
        "tss": float(w.tss) if w.tss is not None else None,
        "feeling": w.feeling,
        "meta": " · ".join(bits),
        "exercises": exercises,
        "needs_rpe": needs_rpe,
    }


def _workout_session_v2(w) -> Optional[dict]:
    """#2106: the logged session as schema 2 (stored copy, else converted from exercises_json)."""
    v2 = getattr(w, "session_v2", None)
    if isinstance(v2, dict) and v2.get("sections"):
        return v2
    canon = getattr(w, "exercises_json", None)
    if not canon:
        return None
    try:
        from backend.services.session_schema import convert_legacy

        return convert_legacy(canon, kind="strength")
    except Exception:
        return None


from backend.services.session_sections import mirror_structure  # noqa: E402


def _checked_session_v2(raw: dict) -> dict:
    """#2106: validate an editor session (schema 2); 422 with line numbers on error."""
    from backend.services.session_schema import validate_and_derive

    res = validate_and_derive(raw)
    if not res.get("ok"):
        raise HTTPException(status_code=422, detail={"errors": res["errors"]})
    return raw


def _planned_strength_sections(p) -> list:
    """#2118: section cards (names only, no sets) for a planned strength drawer.
    Uses session_v2 when present, else converts the legacy structure; never raises."""
    try:
        import copy as _c
        from backend.services import session_schema as _ss
        from backend.services import strength_sections as _sts

        v2 = p.session_v2 if isinstance(p.session_v2, dict) and p.session_v2.get("sections") else None
        if v2 is None and p.structure:
            v2 = _ss.convert_legacy(p.structure, kind="strength")
        if not v2 or not v2.get("sections"):
            return []
        v2 = _c.deepcopy(v2)
        for sec in v2.get("sections") or []:
            for ex in (sec or {}).get("exercises") or []:
                ex["sets"] = []
        out = _sts.build_sections(v2, None)
        for sec in out:
            for r in sec["rows"]:
                r["chips"] = []
        return out
    except Exception:
        return []


def _strength_v2_tss(p) -> Optional[int]:
    """#2130: TSS of a planned strength session from the one estimator
    (session_schema.validate_and_derive), or None when it has no v2 sections."""
    try:
        if p.session_type != "strength":
            return None
        v2 = p.session_v2 if isinstance(p.session_v2, dict) and p.session_v2.get("sections") else None
        if v2 is None:
            return None
        from backend.services import session_schema as _ss
        r = _ss.validate_and_derive(v2)
        return int(r["tss"]) if r.get("ok") else None
    except Exception:
        return None


def _planned_session_dict(p, matched=None, estimate_baseline=None) -> dict:
    d = {
        "id": str(p.id),
        "planned_date": str(p.planned_date),
        "session_type": p.session_type,
        "name": p.name,
        "structure": p.structure,
        "notes": p.notes,
        "plan_source": (p.plan_source or "user"),
        "status": p.status,
        "matched_workout_id": str(p.matched_workout_id) if p.matched_workout_id else None,
        "match_swapped": bool(getattr(p, "match_swapped", False)),
        "skip_reason": getattr(p, "skip_reason", None),
        "short_reason": getattr(p, "short_reason", None),
        "count_as_done": bool(getattr(p, "count_as_done", False)),
        "actual": _workout_actual_summary(matched) if matched is not None else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }
    if (p.session_type or "").lower() in ("run", "interval", "tempo", "long_run", "easy", "race"):
        try:  # #2103: header-only section cards for the session drawer
            from backend.services import plan_vs_done as _pvd
            d["run_sections"] = _pvd.run_drawer_sections(p, None)
        except Exception:
            d["run_sections"] = []
    if (p.session_type or "").lower() in ("strength", "plyo", "mobility"):
        d["strength_sections"] = _planned_strength_sections(p)
    # Exercise-level actual spend (non-skipped) — planned pin stays on structure.
    try:
        from backend.services.session_pins import structure_actual_spend
        spend = structure_actual_spend(p.structure)
        if spend:
            d["actual_tss"] = spend["actual_tss"]
            d["actual_duration_min"] = spend["actual_duration_min"]
            d["planned_tss"] = spend.get("planned_tss")
    except Exception:
        pass
    # Rough, formula-only (no LLM) estimated TSS/distance for a still-open,
    # still-ACHIEVABLE session, so a "what's coming this week" progress view
    # isn't blind to planned-but-not-logged work — see training_load.
    # estimate_planned_session_metrics. Excluded for: matched/done sessions
    # (the real actual numbers already cover that day — an estimate would
    # just be noise), explicitly missed sessions, and any unmatched session
    # whose date has already passed (effectively missed even before the
    # reconcile sweep flips its status) — none of those can still happen,
    # so counting them toward "TSS still coming" would overstate it.
    if (
        estimate_baseline is not None
        and matched is None
        and p.status not in ("missed", "skipped")
        and p.session_type != "mobility"
        and p.planned_date >= _today_bkk()
    ):
        from backend.services.training_load import estimate_planned_session_metrics as _est
        d.update(_est(estimate_baseline, p.session_type, p.structure))
        _v2_tss = _strength_v2_tss(p)
        if _v2_tss is not None:
            d["estimated_tss"] = _v2_tss  # #2130 one estimator: card, drawer and editor agree
    else:
        d["estimated_tss"] = None
        d["estimated_distance_km"] = None
    return d


def _ghost_workout_dict(w) -> dict:
    dist = float(w.distance_km) if w.distance_km is not None else None
    dur_min = round(w.duration_seconds / 60) if w.duration_seconds else None
    bits = []
    if dur_min:
        bits.append(str(dur_min) + "min")
    if dist:
        bits.append(("%.1f" % dist) + " km")
    return {
        "id": str(w.id),
        "name": w.name,
        "workout_type": w.workout_type,
        "run_subtype": w.run_subtype,
        "date": str(w.workout_date),
        "meta": " · ".join(bits) or "—",
    }


def _get_planned_session_or_404(session, ps_id: str, user: User):
    try:
        pid = _uuid.UUID(ps_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid planned_session id")
    row = session.get(PlannedSession, pid)
    if row is None:
        raise HTTPException(status_code=404, detail="Planned session not found")
    if row.user_id != user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    return row


@app.get("/api/planned-sessions")
def get_planned_sessions(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    include_skipped: bool = Query(default=False),
    user: User = Depends(resolve_user),
):
    """Week bundle: planned sessions (each with status + matched actual summary)
    plus unplanned/ghost workouts, grouped by day for the Plan tab.

    Shape:
      {"from","to","days":[{"date","dow","planned":[<session dict>...],
        "unplanned":[<ghost dict>...]}]}
    """
    from datetime import timedelta as _td
    from backend.services import plan_matching as _pm

    today = _today_bkk()
    # Default to the current Monday–Sunday ISO week.
    if from_date:
        start = _validate_planned_date(from_date)
    else:
        start = today - _td(days=today.weekday())
    if to_date:
        end = _validate_planned_date(to_date)
    else:
        end = start + _td(days=6)
    if end < start:
        raise HTTPException(status_code=422, detail={"field": "to", "error": "to must be >= from"})

    uid = user.id
    with Session(engine) as session:
        rows = (
            session.query(PlannedSession)
            .filter(
                PlannedSession.status != "draft",
                PlannedSession.user_id == uid,
                PlannedSession.planned_date >= start,
                PlannedSession.planned_date <= end,
            )
            .order_by(PlannedSession.planned_date, PlannedSession.created_at)
            .all()
        )
        matched_map = {}
        wanted = [r.matched_workout_id for r in rows if r.matched_workout_id is not None]
        if wanted:
            for w in session.query(Workout).filter(Workout.id.in_(wanted)).all():
                matched_map[w.id] = w

        ghost_ids = _pm.unplanned_workout_ids(session, uid, start, end)
        ghost_map = {}
        if ghost_ids:
            for w in session.query(Workout).filter(Workout.id.in_(list(ghost_ids))).all():
                ghost_map[w.id] = w

        # Once per request, not per session — feeds estimated_tss/
        # estimated_distance_km on each still-open (unmatched) row below.
        estimate_baseline = None
        if any(r.matched_workout_id is None for r in rows):
            from backend.services.training_load import estimate_historical_pace_and_tss as _est_baseline
            estimate_baseline = _est_baseline(uid, session)

        # Group by day across the full range (empty days included → Rest day UI).
        _DOW = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
        by_day = {}
        d = start
        while d <= end:
            by_day[d] = {"date": str(d), "dow": _DOW[d.weekday()], "planned": [], "unplanned": []}
            d += _td(days=1)
        for r in rows:
            bucket = by_day.get(r.planned_date)
            if bucket is None:
                continue
            if r.status == "skipped":
                # #2081: hidden by default (Home, phone); counted for the UI.
                bucket["skipped_count"] = bucket.get("skipped_count", 0) + 1
                if include_skipped is not True:
                    continue
            matched = matched_map.get(r.matched_workout_id) if r.matched_workout_id else None
            d = _planned_session_dict(r, matched, estimate_baseline)
            # Attach the ±1-day candidate pool so the UI can offer a confirm list
            # for a needs_review session even when the candidate is on an
            # adjacent day (ghosts only surface same-day workouts).
            if r.status == "needs_review":
                d["candidates"] = [_ghost_workout_dict(w) for w in _pm.review_candidates(session, uid, r)]
            bucket["planned"].append(d)
        for wid, w in ghost_map.items():
            bucket = by_day.get(w.workout_date)
            if bucket is not None:
                bucket["unplanned"].append(_ghost_workout_dict(w))

        days = [by_day[k] for k in sorted(by_day.keys())]

        # ── Plan-guard warnings per session (issue #1383) ─────────────────────
        # Compute once; attach plan_warnings to each still-planned session.
        try:
            from backend.services.muscle_load_acwr import compute as _cml
            from backend.services.plan_guard import (
                check_session as _pg_check,
                estimate_session_footprint as _pg_fp,
                extract_strength_exercise_names as _pg_ex_names,
                fetch_catalog_for_exercises as _pg_catalog,
            )
            _today_pg = _today_bkk()
            _ml_payload = _cml(uid, _today_pg)
            _group_stats = _ml_payload.get("groups", {})

            # Batch catalog lookup for all strength sessions in the week
            _all_strength_names: list[str] = []
            for _day in days:
                for _sess in _day["planned"]:
                    if _sess.get("session_type") == "strength" and _sess.get("structure"):
                        _all_strength_names.extend(_pg_ex_names(_sess["structure"]))
            _catalog_batch = _pg_catalog(_all_strength_names) if _all_strength_names else {}

            for _day in days:
                for _sess in _day["planned"]:
                    _stype = _sess.get("session_type", "")
                    _cat = _catalog_batch if _stype == "strength" else None
                    _fp = _pg_fp(_stype, _sess.get("structure"), catalog=_cat)
                    _chk = _pg_check(_stype, _fp, _group_stats)
                    _sess["plan_warnings"] = _chk.get("warnings", [])
        except Exception:
            # Never let plan-guard errors break the weekly bundle
            for _day in days:
                for _sess in _day["planned"]:
                    if "plan_warnings" not in _sess:
                        _sess["plan_warnings"] = []

        return JSONResponse({"from": str(start), "to": str(end), "days": days})


@app.post("/api/planned-sessions", status_code=201)
def create_planned_session(body: PlannedSessionIn, user: User = Depends(resolve_user)):
    ptype = _validate_planned_type(body.session_type)
    pdate = _validate_planned_date(body.planned_date)
    _validate_planned_tss(ptype, body.structure, body.session_v2)
    with Session(engine) as session:
        psrc = _validate_plan_source(body.plan_source)
        if psrc == "coach":
            raise HTTPException(status_code=403, detail="Coach source is set by import only.")
        v2 = _checked_session_v2(body.session_v2) if body.session_v2 is not None else None
        if v2 is None:
            from backend.services.session_sections import build_session_v2
            v2 = build_session_v2(ptype, body.name, body.structure, body.notes)
        row = PlannedSession(
            user_id=user.id,
            planned_date=pdate,
            session_type=ptype,
            name=(body.name or None),
            structure=(v2 if body.session_v2 is not None else mirror_structure(v2, body.structure)) if v2 is not None else body.structure,
            session_v2=v2,
            notes=(body.notes.strip() if body.notes else None),
            plan_source=psrc,
            status="planned",
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return JSONResponse(status_code=201, content=_planned_session_dict(row))


@app.post("/api/planned-sessions/bulk", status_code=201)
def create_planned_sessions_bulk(body: list[PlannedSessionIn], user: User = Depends(resolve_user)):
    if not isinstance(body, list) or not body:
        raise HTTPException(status_code=422, detail="Expected a non-empty array of sessions")
    created = []
    with Session(engine) as session:
        for item in body:
            ptype = _validate_planned_type(item.session_type)
            pdate = _validate_planned_date(item.planned_date)
            _validate_planned_tss(ptype, item.structure, item.session_v2)
            psrc = _validate_plan_source(item.plan_source, default="support")
            from backend.services.session_sections import build_session_v2
            v2 = build_session_v2(ptype, item.name, item.structure, item.notes)
            row = PlannedSession(
                user_id=user.id,
                planned_date=pdate,
                session_type=ptype,
                name=(item.name or None),
                structure=mirror_structure(v2, item.structure) if v2 is not None else item.structure,
                session_v2=v2,
                notes=(item.notes.strip() if item.notes else None),
                plan_source=psrc,
                status="planned",
            )
            session.add(row)
            created.append(row)
        session.commit()
        for row in created:
            session.refresh(row)
        return JSONResponse(status_code=201, content=[_planned_session_dict(r) for r in created])


def _attach_mutation_sections(
    payload: dict,
    session: Session,
    user_id,
    week_start: _date,
    *,
    today: Optional[_date] = None,
    return_mode: Optional[str] = None,
) -> dict:
    """Merge `{board, week_load, road_column, warnings}` when `?return=sections` (#1929)."""
    from backend.services.revamp_week import mutation_sections, wants_sections

    if not wants_sections(return_mode):
        return payload
    extra = mutation_sections(session, user_id, week_start=week_start, today=today)
    out = dict(payload)
    out.update(extra)
    return out


def _refuse_race_day(session, user_id, day) -> None:
    """#2101: a Season race fixes its day; planned/draft sessions cannot be dropped on it."""
    from backend.models import Race

    hit = session.query(Race.id).filter(Race.user_id == user_id, Race.race_date == day).first()
    if hit is not None:
        raise HTTPException(status_code=422, detail="Race days can't take another session.")


class PlannedSessionDuplicateIn(BaseModel):
    planned_date: Optional[str] = None


@app.post("/api/planned-sessions/{ps_id}/duplicate", status_code=201)
def duplicate_planned_session(
    ps_id: str,
    body: Optional[PlannedSessionDuplicateIn] = None,
    user: User = Depends(resolve_user),
):
    """#2101: copy a planned/draft session (same day unless planned_date is given)."""
    with Session(engine) as session:
        src = _get_planned_session_or_404(session, ps_id, user)
        day = _validate_planned_date(body.planned_date) if body and body.planned_date else src.planned_date
        _refuse_race_day(session, user.id, day)
        psrc = (src.plan_source or "user").lower()
        import copy as _copy
        from backend.services.session_sections import build_session_v2
        _dup_v2 = _copy.deepcopy(src.session_v2) if src.session_v2 else build_session_v2(
            src.session_type, src.name, src.structure, src.notes)
        row = PlannedSession(
            user_id=user.id,
            planned_date=day,
            session_type=src.session_type,
            name=src.name,
            structure=(_dup_v2 and mirror_structure(_dup_v2, src.structure)) or src.structure,
            session_v2=_dup_v2,
            notes=src.notes,
            plan_source="draft" if psrc == "draft" else ("user" if psrc == "coach" else psrc),
            # #2120: a duplicated draft stays a draft (it was landing as a kept, solid session)
            status="draft" if psrc == "draft" else "planned",
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return JSONResponse(status_code=201, content=_planned_session_dict(row))


@app.patch("/api/planned-sessions/{ps_id}")
def patch_planned_session(
    ps_id: str,
    body: PlannedSessionPatch,
    return_mode: Optional[str] = Query(default=None, alias="return"),
    user: User = Depends(resolve_user),
):
    from backend.services.plan_rules_engine import evaluate, summarize

    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        if (row.plan_source or "user").lower() == "coach":
            # #2101: a coach session may be moved to another day (drag / Move to…);
            # its content stays read-only.
            fields = body.model_fields_set - {"confirm_warnings", "planned_date"}
            if fields:
                raise HTTPException(
                    status_code=409,
                    detail="Coach-planned sessions are read-only on the board.",
                )
        moving = False
        new_date = None
        if body.planned_date is not None:
            new_date = _validate_planned_date(body.planned_date)
            moving = new_date != row.planned_date
        if moving and new_date is not None:
            _refuse_race_day(session, user.id, new_date)
            change = {
                "action": "move",
                "session_id": str(row.id),
                "planned_date": new_date.isoformat(),
                "session_type": row.session_type,
                "structure": row.structure,
                "source": row.plan_source or "support",
            }
            results = evaluate(user.id, change, session)
            level = summarize(results)
            if level == "block":
                raise HTTPException(status_code=422, detail={"plan_rules": results, "level": level})
            if level == "warn" and not body.confirm_warnings:
                raise HTTPException(
                    status_code=409,
                    detail={"plan_rules": results, "level": level, "needs_confirm": True},
                )
        if body.planned_date is not None and new_date is not None:
            if row.status == "missed" and new_date != row.planned_date:
                row.status = "planned"
            row.planned_date = new_date
        if body.session_type is not None:
            row.session_type = _validate_planned_type(body.session_type)
        _validate_planned_tss(
            row.session_type,
            body.structure if "structure" in body.model_fields_set else None,
            body.session_v2,
        )
        if body.name is not None:
            row.name = body.name or None
        if body.session_v2 is not None:
            # #2106: one JSON, every reader. structure mirrors it for the week board and phone.
            v2 = _checked_session_v2(body.session_v2)
            row.session_v2 = v2
            row.structure = v2
        elif "structure" in body.model_fields_set:
            row.structure = body.structure
        if body.notes is not None:
            row.notes = body.notes.strip() or None
        if (row.plan_source or "") == "draft" and body.model_fields_set & {"session_type", "name", "structure", "notes"}:
            # #2079: saving an edited draft turns it into a planned session.
            from backend.services.week_draft import accept_draft_row

            accept_draft_row(row)
        row.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(row)
        matched = session.get(Workout, row.matched_workout_id) if row.matched_workout_id else None
        payload = _planned_session_dict(row, matched)
        ws = row.planned_date - _timedelta(days=row.planned_date.weekday())
        payload = _attach_mutation_sections(
            payload, session, user.id, ws, today=_today_bkk(), return_mode=return_mode
        )
        return JSONResponse(payload)


@app.delete("/api/planned-sessions/{ps_id}", status_code=204)
def delete_planned_session(ps_id: str, user: User = Depends(resolve_user)):
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        if (row.plan_source or "user").lower() == "coach":
            raise HTTPException(status_code=409, detail="Coach-planned sessions cannot be deleted.")
        session.delete(row)
        session.commit()
    return Response(status_code=204)


@app.post("/api/planned-sessions/{ps_id}/match")
def match_planned_session(ps_id: str, body: PlannedSessionMatchIn, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(body.workout_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        workout = session.get(Workout, wid)
        if workout is None or workout.user_id != user.id:
            raise HTTPException(status_code=404, detail="Workout not found")
        row.matched_workout_id = wid
        row.status = "done_manual"
        row.updated_at = _datetime.now(_timezone.utc)
        from backend.services.plan_match_apply import (
            after_match_side_effects,
            apply_planned_session_to_workout,
        )
        _apply_stats = apply_planned_session_to_workout(session, row, workout)
        session.commit()
        session.refresh(row)
        session.refresh(workout)
        after_match_side_effects(user.id, workout, stats=_apply_stats)
        return JSONResponse(_planned_session_dict(row, workout))


@app.post("/api/planned-sessions/{ps_id}/unmatch")
def unmatch_planned_session(ps_id: str, user: User = Depends(resolve_user)):
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        # #2108: "Not this plan · unlink" — the matcher must not re-pair them.
        if row.matched_workout_id is not None:
            row.excluded_workout_ids = sorted(set(row.excluded_workout_ids or []) | {str(row.matched_workout_id)})
        row.matched_workout_id = None
        row.status = "planned"
        row.short_reason = None
        row.count_as_done = False
        row.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(row)
        return JSONResponse(_planned_session_dict(row))


# ── Drawer actions for partial / moved / missed / instead-of (#2108) ─────────
class PlannedPartialIn(BaseModel):
    action: str  # keep | count_as_done
    short_reason: Optional[str] = None


@app.post("/api/planned-sessions/{ps_id}/partial")
def resolve_partial_session(ps_id: str, body: PlannedPartialIn, user: User = Depends(resolve_user)):
    """Keep as partial (default) or Count as done; optional Why cut short?"""
    from backend.services.plan_actions import SHORT_REASONS
    if body.action not in ("keep", "count_as_done"):
        raise HTTPException(status_code=422, detail="action must be keep or count_as_done")
    if body.short_reason not in (None, "") and body.short_reason not in SHORT_REASONS:
        raise HTTPException(status_code=422, detail="short_reason must be one of: " + ", ".join(SHORT_REASONS))
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        if row.matched_workout_id is None:
            raise HTTPException(status_code=409, detail="Session is not linked to a workout")
        row.count_as_done = body.action == "count_as_done"
        row.short_reason = body.short_reason or None
        row.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(row)
        return JSONResponse(_planned_session_dict(row))


@app.post("/api/planned-sessions/{ps_id}/separate")
def mark_separate_session(ps_id: str, user: User = Depends(resolve_user)):
    """Instead-of: "It was a separate session" — unlink, plan goes back to open."""
    return unmatch_planned_session(ps_id, user)


@app.get("/api/planned-sessions/{ps_id}/drawer")
def planned_session_drawer(ps_id: str, user: User = Depends(resolve_user)):
    """What the drawer shows for a moved / partial / missed / instead-of session."""
    from backend.services import plan_actions as _pa
    from backend.services import plan_vs_done as _pvd
    from backend.services.plan_match_payload import is_missed_planned, planned_tss_estimate
    from backend.services.week_view import week_bounds
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        today = _today_bkk()
        out: dict = {"planned_id": str(row.id), "name": row.name, "planned_date": row.planned_date.isoformat(),
                     "plan_label": _pvd.day_label(row.planned_date), "state": "planned", "short_reasons": list(_pa.SHORT_REASONS),
                     "skip_reasons": list(_pa.SKIP_REASONS), "short_reason": row.short_reason}
        ptss = planned_tss_estimate(session, row)
        w = session.get(Workout, row.matched_workout_id) if row.matched_workout_id else None
        if w is not None:
            share = _pvd.share_of_plan(row, w)
            st, pct = _pvd.state_for_share(share)
            if getattr(row, "match_swapped", False):
                out["state"] = "instead_of"
            elif st == "partial" and not row.count_as_done:
                out["state"] = "partial"
            else:
                out["state"] = "done"
            out["percent"] = pct
            out["moved"] = w.workout_date != row.planned_date
            out["match_reason"] = _pa.match_reason(row, w)
            out["total"] = _pa.partial_total(row, w, ptss, w.tss)
            out["workout_id"] = str(w.id)
            out["workout_date"] = w.workout_date.isoformat()
        elif row.status == "skipped":
            out["state"] = "skipped"
        elif is_missed_planned(row, today) or row.status in ("missed", "missed_auto", "missed_manual"):
            # Never missed before the Bangkok day ends: is_missed_planned requires planned_date < today.
            out["state"] = "missed" if row.planned_date < today else "planned"
        if out["state"] == "missed":
            ws, we = week_bounds(row.planned_date)
            rows = session.query(PlannedSession).filter(
                PlannedSession.status != "draft", PlannedSession.user_id == user.id, PlannedSession.planned_date >= ws,
                PlannedSession.planned_date <= we + _timedelta(days=7), PlannedSession.status == "planned").all()
            plan_by_day: dict = {}
            for r in rows:
                plan_by_day[r.planned_date] = plan_by_day.get(r.planned_date, 0) + (planned_tss_estimate(session, r) or 0)
            done_by_day: dict = {}
            done_total = 0
            for wk in session.query(Workout).filter(Workout.user_id == user.id, Workout.workout_date >= ws,
                                                    Workout.workout_date <= we + _timedelta(days=7)).all():
                done_by_day[wk.workout_date] = done_by_day.get(wk.workout_date, 0) + float(wk.tss or 0)
                if wk.workout_date <= we:
                    done_total += int(round(float(wk.tss or 0)))
            pt = int(round(ptss or 0))
            out["planned_tss"] = pt
            out["days"] = _pa.day_loads(ws, plan_by_day, done_by_day)
            out["effects"] = {c: _pa.missed_effect(done_total, None, pt, c) for c in ("log", "move", "skip")}
        return JSONResponse(out)


@app.post("/api/planned-sessions/{ps_id}/miss")
def miss_planned_session(ps_id: str, user: User = Depends(resolve_user)):
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        row.matched_workout_id = None
        # missed_manual is excluded from future matching sweeps (part 3).
        row.status = "missed_manual"
        row.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(row)
        return JSONResponse(_planned_session_dict(row))


@app.post("/api/planned-sessions/{ps_id}/mark-done")
def mark_done_planned_session(ps_id: str, user: User = Depends(resolve_user)):
    """Manually mark a session complete with no linked workout data — for when
    sync never captured it (e.g. the watch wasn't started). Distinct from
    /match, which always links a real Workout row."""
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        row.matched_workout_id = None
        row.status = "done_manual"
        row.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(row)
        return JSONResponse(_planned_session_dict(row))


_SKIP_REASONS = ("sick", "travel", "coach_changed", "other")


class PlannedSkipIn(BaseModel):
    reason: Optional[str] = None


@app.post("/api/planned-sessions/{ps_id}/skip")
def skip_planned_session(
    ps_id: str,
    body: Optional[PlannedSkipIn] = None,
    user: User = Depends(resolve_user),
):
    """Skip any planned session, with an optional reason — never counted as
    missed or in planned TSS. Rest days are a label and cannot be skipped."""
    reason = body.reason if body else None
    if reason is not None and reason not in _SKIP_REASONS:
        raise HTTPException(status_code=422, detail="reason must be one of: " + ", ".join(_SKIP_REASONS))
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        if row.session_type == "rest":
            raise HTTPException(status_code=422, detail="rest days cannot be skipped")
        row.status = "skipped"
        row.skip_reason = reason
        row.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(row)
        return JSONResponse(_planned_session_dict(row))


@app.post("/api/planned-sessions/{ps_id}/unskip")
def unskip_planned_session(ps_id: str, user: User = Depends(resolve_user)):
    """Undo a skip (toast Undo, 8 s)."""
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        if row.status == "skipped":
            row.status = "planned"
            row.skip_reason = None
            row.updated_at = _datetime.now(_timezone.utc)
            session.commit()
            session.refresh(row)
        return JSONResponse(_planned_session_dict(row))


@app.post("/api/planned-sessions/reconcile")
def reconcile_planned_sessions(user: User = Depends(resolve_user)):
    """Run the planned-session matcher on demand for the current user."""
    from backend.services import plan_matching as _pm
    with Session(engine) as session:
        result = _pm.reconcile_user(session, user.id)
    return JSONResponse(result)


@app.post("/api/workouts/{workout_id}/duplicate", status_code=201)
def duplicate_workout(workout_id: str, body: WorkoutDuplicateIn, user: User = Depends(resolve_user)):
    """Create a full, independent copy of an existing workout on a new date.

    The copy carries over the workout's manual fields and every exercise
    (sets/reps/weights/etc.). It is recorded as a fresh manual entry: source is
    cleared and any Strava/Stryd links are dropped so the copy is independently
    editable and not subject to sync reconciliation (issue #524).
    """
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    try:
        new_date = _date.fromisoformat(body.workout_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid workout_date; use YYYY-MM-DD")
    if new_date > _today_bkk():
        raise HTTPException(status_code=422, detail="workout_date cannot be in the future")

    with Session(engine) as session:
        src = session.get(Workout, wid)
        if src is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if src.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")

        src_exercises = (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id == wid)
            .order_by(WorkoutExercise.display_order)
            .all()
        )

        src_splits = (
            session.query(WorkoutSplit)
            .filter(WorkoutSplit.workout_id == wid)
            .order_by(WorkoutSplit.split_index)
            .all()
        )

        copy = Workout(
            user_id=user.id,
            name=src.name,
            workout_date=new_date,
            workout_type=src.workout_type,
            remarks=src.remarks,
            tss=src.tss,
            tss_source='manual' if src.tss is not None else None,
            distance_km=src.distance_km,
            duration_seconds=src.duration_seconds,
            avg_hr=src.avg_hr,
            max_hr=src.max_hr,
            elevation_m=src.elevation_m,
            zone2_minutes=src.zone2_minutes,
            source='manual',
        )
        session.add(copy)
        session.flush()

        new_exercises = []
        for ex in src_exercises:
            e = WorkoutExercise(
                workout_id=copy.id,
                display_order=ex.display_order,
                block=ex.block,
                name=ex.name,
                sets=ex.sets,
                reps=ex.reps,
                weight_kg=ex.weight_kg,
                duration=ex.duration,
                rpe=ex.rpe,
                distance_km=ex.distance_km,
                duration_seconds=ex.duration_seconds,
                avg_hr=ex.avg_hr,
                sets_json=ex.sets_json,
            )
            session.add(e)
            new_exercises.append(e)

        for sp in src_splits:
            session.add(WorkoutSplit(
                workout_id=copy.id,
                split_index=sp.split_index,
                distance_km=sp.distance_km,
                duration_seconds=sp.duration_seconds,
                avg_hr=sp.avg_hr,
                avg_power=sp.avg_power,
                cadence_spm=sp.cadence_spm,
                stride_length_m=sp.stride_length_m,
                lap_type=sp.lap_type,
                intensity_band=sp.intensity_band,
            ))

        session.commit()
        session.refresh(copy)
        for e in new_exercises:
            session.refresh(e)

        _warm_load_after_write(user.id, new_date)
        try:
            _recompute_autofill(user.id, _week_start_bangkok(new_date))
        except Exception as _af_exc:
            _logging.getLogger(__name__).warning(
                "autofill recompute failed for user %s week %s: %s", user.id, new_date, _af_exc, exc_info=True
            )
        return JSONResponse(status_code=201, content=_workout_dict(copy, new_exercises))


@app.post("/api/workouts/{workout_id}/exercises/reorder", status_code=200)
def reorder_exercises(workout_id: str, body: ExerciseReorderIn, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        for order, eid_str in enumerate(body.ordered_ids):
            try:
                eid = _uuid.UUID(eid_str)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid exercise id: {eid_str}")
            ex = session.get(WorkoutExercise, eid)
            if ex is None or ex.workout_id != wid:
                raise HTTPException(status_code=404, detail=f"Exercise {eid_str} not found in this workout")
            ex.display_order = order
        session.commit()
        exercises = (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id == wid)
            .order_by(WorkoutExercise.display_order)
            .all()
        )
        session.refresh(workout)
        return JSONResponse(_workout_dict(workout, exercises))


@app.post("/api/workouts/{workout_id}/exercises", status_code=201)
def append_exercise(workout_id: str, body: ExerciseIn, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    _validate_exercise(body)
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        max_order = (
            session.query(WorkoutExercise.display_order)
            .filter(WorkoutExercise.workout_id == wid)
            .order_by(WorkoutExercise.display_order.desc())
            .first()
        )
        next_order = (max_order[0] + 1) if max_order is not None else 0
        ex = WorkoutExercise(
            workout_id=wid,
            display_order=next_order,
            block=body.block,
            name=body.name.strip(),
            sets=body.sets,
            reps=body.reps,
            weight_kg=body.weight_kg,
            duration=body.duration,
            rpe=body.rpe,
            distance_km=body.distance_km,
            duration_seconds=body.duration_seconds,
            avg_hr=body.avg_hr,
        )
        session.add(ex)
        session.commit()
        session.refresh(ex)
        return JSONResponse(status_code=201, content=_exercise_dict(ex))


@app.patch("/api/workouts/{workout_id}/exercises/{exercise_id}")
def patch_exercise(workout_id: str, exercise_id: str, body: ExercisePatchIn, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
        eid = _uuid.UUID(exercise_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id or exercise_id")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        ex = session.get(WorkoutExercise, eid)
        if ex is None or ex.workout_id != wid:
            raise HTTPException(status_code=404, detail="Exercise not found in this workout")
        if body.name is not None:
            name = body.name.strip()
            if not name:
                raise HTTPException(status_code=422, detail="Exercise name is required")
            ex.name = name
        if body.block is not None:
            if len(body.block) > 80:
                raise HTTPException(status_code=422, detail="block must be 80 characters or fewer")
            # Empty string clears the grouping.
            ex.block = body.block.strip() or None
        if body.sets is not None:
            if body.sets <= 0:
                raise HTTPException(status_code=422, detail="sets must be > 0")
            ex.sets = body.sets
        if body.reps is not None:
            ex.reps = body.reps
        if body.weight_kg is not None:
            ex.weight_kg = body.weight_kg
        if body.duration is not None:
            ex.duration = body.duration
        if body.rpe is not None:
            if not (1 <= body.rpe <= 10):
                raise HTTPException(status_code=422, detail="rpe must be between 1 and 10")
            ex.rpe = body.rpe
        if body.distance_km is not None:
            if body.distance_km < 0:
                raise HTTPException(status_code=422, detail="distance_km must be >= 0")
            ex.distance_km = body.distance_km
        if body.duration_seconds is not None:
            if body.duration_seconds < 0:
                raise HTTPException(status_code=422, detail="duration_seconds must be >= 0")
            ex.duration_seconds = body.duration_seconds
        if body.avg_hr is not None:
            if not (20 <= body.avg_hr <= 250):
                raise HTTPException(status_code=422, detail="avg_hr must be between 20 and 250")
            ex.avg_hr = body.avg_hr
        session.commit()
        session.refresh(ex)
        return JSONResponse(_exercise_dict(ex))


@app.delete("/api/workouts/{workout_id}/exercises/{exercise_id}", status_code=204)
def delete_exercise(workout_id: str, exercise_id: str, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
        eid = _uuid.UUID(exercise_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id or exercise_id")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        ex = session.get(WorkoutExercise, eid)
        if ex is None or ex.workout_id != wid:
            raise HTTPException(status_code=404, detail="Exercise not found in this workout")
        session.delete(ex)
        session.commit()
    return Response(status_code=204)


class ExercisesReplaceIn(BaseModel):
    exercises: list[ExerciseIn]


@app.post("/api/workouts/{workout_id}/exercises/replace", status_code=200)
def replace_exercises(workout_id: str, body: ExercisesReplaceIn, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    for ex in body.exercises:
        _validate_exercise(ex)
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        session.query(WorkoutExercise).filter(WorkoutExercise.workout_id == wid).delete()
        new_exercises = []
        for i, ex in enumerate(body.exercises):
            new_ex = WorkoutExercise(
                workout_id=wid,
                display_order=i,
                block=ex.block,
                name=ex.name.strip(),
                sets=ex.sets,
                reps=ex.reps,
                weight_kg=ex.weight_kg,
                duration=ex.duration,
                rpe=ex.rpe,
                distance_km=ex.distance_km,
                duration_seconds=ex.duration_seconds,
                avg_hr=ex.avg_hr,
                sets_json=ex.sets_json,
            )
            session.add(new_ex)
            new_exercises.append(new_ex)
        session.commit()
        for ex in new_exercises:
            session.refresh(ex)
        session.refresh(workout)
        return JSONResponse(_workout_dict(workout, new_exercises))


class ComputeTSSIn(BaseModel):
    session_rpe: Optional[int] = None  # 1-10; if provided, overrides workout.session_rpe


@app.post("/api/workouts/{workout_id}/compute-tss", status_code=200)
def compute_workout_tss(workout_id: str, body: ComputeTSSIn, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    if body.session_rpe is not None and not (1 <= body.session_rpe <= 10):
        raise HTTPException(status_code=422, detail="session_rpe must be between 1 and 10")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        exercises = (
            session.query(WorkoutExercise)
            .filter(WorkoutExercise.workout_id == wid)
            .order_by(WorkoutExercise.display_order)
            .all()
        )
        prefs = (
            session.query(UserPreferences)
            .filter(UserPreferences.user_id == workout.user_id)
            .first()
        ) or UserPreferences()

        # Build lightweight proxies so compute_strength_tss can do dict/attr access.
        # Apply module-level defaults for scale/max when user prefs are unset.
        class _WorkoutProxy:
            def __init__(self, w, rpe_override):
                self.duration_seconds = w.duration_seconds
                self.session_rpe = rpe_override if rpe_override is not None else getattr(w, 'session_rpe', None)
            def __getitem__(self, k):
                return getattr(self, k)

        class _PrefsProxy:
            def __init__(self, p):
                self.strength_tss_scale = getattr(p, 'strength_tss_scale', None) or _STRENGTH_TSS_SCALE
                self.strength_tss_max = getattr(p, 'strength_tss_max', None) or _STRENGTH_TSS_MAX
            def __getitem__(self, k):
                return getattr(self, k)

        from backend.services.strength_tss import (
            canonical_from_workout_exercises,
            is_strength_workout,
            strength_tss_block,
        )

        if body.session_rpe is not None:
            workout.session_effort = body.session_rpe

        if is_strength_workout(workout):
            canon = canonical_from_workout_exercises(exercises)
            result = strength_tss_block(workout, session=session, exercises=canon)
            if result.get("tss") is None:
                raise HTTPException(
                    status_code=422,
                    detail="Cannot compute strength TSS: missing exercises or effort/duration",
                )
            workout.tss = float(result["tss"])
            workout.tss_source = "calculated"
            workout.tss_method = result["method"]
            workout.strength_tss_method = result.get("strength_tss_method") or result["method"]
        else:
            proxy = _WorkoutProxy(workout, body.session_rpe)
            prefs_proxy = _PrefsProxy(prefs)
            result = _compute_strength_tss(proxy, exercises, prefs_proxy)

            if result["tss"] is None:
                raise HTTPException(
                    status_code=422,
                    detail="Cannot compute TSS: " + result.get("debug", {}).get("reason", "missing inputs")
                )

            workout.tss = result["tss"]
            workout.tss_source = "calculated"
            workout.tss_method = result["method"]
        session.commit()
        session.refresh(workout)
        return JSONResponse({
            **_workout_dict(workout, exercises),
            "tss_debug": result.get("debug"),
        })


# ── Exercise catalog endpoints ────────────────────────────────────────────────

def _catalog_dict(row: ExerciseCatalog) -> dict:
    return {
        "name": row.name,
        "body_parts": row.body_parts or [],
        "source": row.source,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


class ExerciseCatalogLookupIn(BaseModel):
    names: list[str]


class ExerciseCatalogPatchIn(BaseModel):
    body_parts: list[dict]  # [{part: str, ratio: float}, ...]


@app.post("/api/exercise-catalog/lookup-batch", status_code=200)
def lookup_exercise_catalog_batch(body: ExerciseCatalogLookupIn, user: User = Depends(resolve_user)):
    """Return catalog entries for given exercise names, classifying any unknowns via LLM.

    The LLM call is synchronous but fast (<2 s on Groq's fast tier). Unknown
    exercises with LLM disabled return {status: "pending"} so the UI can render
    gracefully without blocking. Existing and newly classified entries are saved
    once per unique normalised name.
    """
    from backend.services.llm import llm_enabled as _llm_enabled

    unique_keys = list({_normalize_exercise_name(n) for n in body.names if n and n.strip()})
    if not unique_keys:
        return JSONResponse({"results": {}})

    results = {}
    with Session(engine) as session:
        for key in unique_keys:
            entry = _get_or_classify(key, session)
            if entry is not None:
                results[key] = {**entry, "status": "ok"}
            else:
                results[key] = {"name": key, "body_parts": [], "source": None, "status": "pending" if not _llm_enabled() else "error"}
        try:
            session.commit()
        except Exception:
            session.rollback()
    return JSONResponse({"results": results})


@app.patch("/api/exercise-catalog/{name}", status_code=200)
def patch_exercise_catalog(name: str, body: ExerciseCatalogPatchIn, user: User = Depends(resolve_user)):
    """Manually override the body-part classification for an exercise."""
    from backend.services.exercise_classifier import _validate_body_parts, normalize_name as _norm

    key = _norm(name)
    if not key:
        raise HTTPException(status_code=400, detail="Exercise name is required")

    validated = _validate_body_parts(body.body_parts)
    if not validated:
        raise HTTPException(status_code=422, detail="body_parts must contain valid parts with positive ratios")

    from datetime import datetime, timezone as _tz
    with Session(engine) as session:
        row = session.query(ExerciseCatalog).filter_by(name=key).first()
        if row is None:
            row = ExerciseCatalog(name=key, body_parts=validated, source="manual",
                                  updated_at=datetime.now(_tz.utc))
            session.add(row)
        else:
            row.body_parts = validated
            row.source = "manual"
            row.updated_at = datetime.now(_tz.utc)
        session.commit()
        session.refresh(row)
        return JSONResponse(_catalog_dict(row))


@app.get("/api/exercise-catalog", status_code=200)
def list_exercise_catalog(user: User = Depends(resolve_user)):
    """Return the full exercise catalog (admin/debug view)."""
    with Session(engine) as session:
        rows = session.query(ExerciseCatalog).order_by(ExerciseCatalog.name).all()
        return JSONResponse([_catalog_dict(r) for r in rows])


# ── Workout template endpoints ────────────────────────────────────────────────

class WorkoutTemplateIn(BaseModel):
    name: str
    exercises: list
    session_type: Optional[str] = "strength"
    tss_estimate: Optional[float] = None


class WorkoutTemplatePatchIn(BaseModel):
    name: Optional[str] = None


def _template_dict(t: WorkoutTemplate) -> dict:
    return {
        "id": str(t.id),
        "user_id": str(t.user_id),
        "name": t.name,
        "exercises": t.exercises,
        "session_type": getattr(t, "session_type", None) or "strength",
        "tss_estimate": float(t.tss_estimate) if t.tss_estimate is not None else None,
        "last_used_at": t.last_used_at.isoformat() if t.last_used_at else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


@app.get("/api/workout-templates")
def get_workout_templates(user: User = Depends(resolve_user)):
    with Session(engine) as session:
        templates = (
            session.query(WorkoutTemplate)
            .filter(WorkoutTemplate.user_id == user.id)
            .order_by(
                WorkoutTemplate.last_used_at.desc().nullslast(),
                WorkoutTemplate.created_at.desc(),
            )
            .all()
        )
        return JSONResponse([_template_dict(t) for t in templates])


@app.post("/api/workout-templates", status_code=201)
def post_workout_template(body: WorkoutTemplateIn, user: User = Depends(resolve_user)):
    name = body.name.strip() if body.name else ""
    if not name:
        raise HTTPException(status_code=422, detail="Template name is required")
    if not body.exercises:
        raise HTTPException(status_code=422, detail="Template must have at least one exercise")
    exercises = [
        {
            "name": str(ex.get("name", "")).strip(),
            "sets": ex.get("sets"),
            "reps": ex.get("reps"),
            "weight_kg": ex.get("weight_kg"),
            "duration": ex.get("duration"),
            "rpe": ex.get("rpe"),
            # Run-segment templates carry distance/duration/HR (run builder)
            "distance_km": ex.get("distance_km"),
            "duration_seconds": ex.get("duration_seconds"),
            "avg_hr": ex.get("avg_hr"),
        }
        for ex in body.exercises
        if isinstance(ex, dict) and str(ex.get("name", "")).strip()
    ]
    if not exercises:
        raise HTTPException(status_code=422, detail="Template must have at least one named exercise")
    st = (body.session_type or "strength").strip().lower()
    if st not in ("strength", "mobility", "plyo", "stretch"):
        raise HTTPException(status_code=422, detail="session_type invalid")
    with Session(engine) as session:
        tmpl = WorkoutTemplate(
            user_id=user.id,
            name=name,
            exercises=exercises,
            session_type=st,
            tss_estimate=body.tss_estimate,
        )
        session.add(tmpl)
        session.commit()
        session.refresh(tmpl)
        return JSONResponse(status_code=201, content=_template_dict(tmpl))


@app.patch("/api/workout-templates/{template_id}")
def patch_workout_template(
    template_id: str, body: WorkoutTemplatePatchIn, user: User = Depends(resolve_user)
):
    try:
        tid = _uuid.UUID(template_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid template_id")
    with Session(engine) as session:
        tmpl = session.get(WorkoutTemplate, tid)
        if tmpl is None:
            raise HTTPException(status_code=404, detail="Template not found")
        if tmpl.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        if body.name is not None:
            name = body.name.strip()
            if not name:
                raise HTTPException(status_code=422, detail="Template name is required")
            tmpl.name = name
        session.commit()
        session.refresh(tmpl)
        return JSONResponse(_template_dict(tmpl))


@app.post("/api/workout-templates/{template_id}/touch")
def touch_workout_template(template_id: str, user: User = Depends(resolve_user)):
    from datetime import datetime, timezone

    try:
        tid = _uuid.UUID(template_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid template_id")
    with Session(engine) as session:
        tmpl = session.get(WorkoutTemplate, tid)
        if tmpl is None or tmpl.user_id != user.id:
            raise HTTPException(status_code=404, detail="Template not found")
        tmpl.last_used_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(tmpl)
        return JSONResponse(_template_dict(tmpl))


@app.delete("/api/workout-templates/{template_id}", status_code=204)
def delete_workout_template(template_id: str, user: User = Depends(resolve_user)):
    try:
        tid = _uuid.UUID(template_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid template_id")
    with Session(engine) as session:
        tmpl = session.get(WorkoutTemplate, tid)
        if tmpl is None:
            raise HTTPException(status_code=404, detail="Template not found")
        if tmpl.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        session.delete(tmpl)
        session.commit()
    return Response(status_code=204)


# ── Workout splits endpoints ──────────────────────────────────────────────────

class SplitIn(BaseModel):
    split_index: int
    distance_km: float
    duration_seconds: int
    avg_hr: Optional[int] = None
    avg_power: Optional[int] = None
    cadence_spm: Optional[int] = None
    stride_length_m: Optional[float] = None
    lap_type: Optional[str] = "auto"


class SplitsIn(BaseModel):
    splits: list[SplitIn]


def _split_dict(s: WorkoutSplit) -> dict:
    return {
        "id": str(s.id) if getattr(s, "id", None) is not None else None,
        "workout_id": str(s.workout_id),
        "split_index": s.split_index,
        "distance_km": str(s.distance_km),
        "duration_seconds": s.duration_seconds,
        "moving_time_seconds": s.moving_time_seconds,
        "elapsed_time_seconds": s.elapsed_time_seconds,
        "avg_hr": s.avg_hr,
        "avg_power": s.avg_power,
        "cadence_spm": s.cadence_spm,
        "stride_length_m": float(s.stride_length_m) if s.stride_length_m is not None else None,
        "lap_type": s.lap_type if s.lap_type is not None else "auto",
        "intensity_band": s.intensity_band,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


@app.get("/api/workouts/{workout_id}/splits")
def get_splits(workout_id: str, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        splits = (
            session.query(WorkoutSplit)
            .filter(WorkoutSplit.workout_id == wid)
            .order_by(WorkoutSplit.split_index)
            .all()
        )
        return JSONResponse([_split_dict(s) for s in splits])


@app.post("/api/workouts/{workout_id}/splits", status_code=201)
def replace_splits(workout_id: str, body: SplitsIn, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    for s in body.splits:
        if s.distance_km < 0:
            raise HTTPException(status_code=422, detail="distance_km must be >= 0")
        if s.duration_seconds < 0:
            raise HTTPException(status_code=422, detail="duration_seconds must be >= 0")
        if s.avg_hr is not None and not (20 <= s.avg_hr <= 250):
            raise HTTPException(status_code=422, detail="avg_hr must be between 20 and 250")
        if s.lap_type is not None and s.lap_type not in ("auto", "manual"):
            raise HTTPException(status_code=422, detail="lap_type must be 'auto' or 'manual'")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        session.query(WorkoutSplit).filter(WorkoutSplit.workout_id == wid).delete()
        new_splits = []
        for s in body.splits:
            split = WorkoutSplit(
                workout_id=wid,
                split_index=s.split_index,
                distance_km=s.distance_km,
                duration_seconds=s.duration_seconds,
                avg_hr=s.avg_hr,
                avg_power=s.avg_power,
                cadence_spm=s.cadence_spm,
                stride_length_m=s.stride_length_m,
                lap_type=s.lap_type if s.lap_type is not None else "auto",
            )
            session.add(split)
            new_splits.append(split)
        session.commit()
        for split in new_splits:
            session.refresh(split)
        new_splits.sort(key=lambda x: x.split_index)
        # Classify each lap by intensity band and persist to DB.
        try:
            from backend.services.lap_classify import classify_laps as _classify_laps_for_splits
            prefs_row = (
                session.query(UserPreferences)
                .filter(UserPreferences.user_id == workout.user_id)
                .first()
            )
            prefs_dict = {
                "ftp_w": prefs_row.ftp_w if prefs_row is not None else None,
                "threshold_hr": prefs_row.threshold_hr if prefs_row is not None else None,
                "threshold_pace_seconds_per_km": (
                    prefs_row.threshold_pace_seconds_per_km if prefs_row is not None else None
                ),
            }
            classifications = _classify_laps_for_splits(new_splits, prefs_dict)
            for split, clf in zip(new_splits, classifications):
                split.intensity_band = clf.get("band")
            session.commit()
        except Exception as _band_exc:
            _logging.getLogger(__name__).warning(
                "lap intensity band classification failed for workout %s: %s",
                wid, _band_exc, exc_info=True,
            )
        try:
            _persist_running_tss(wid, session)
            session.commit()
        except Exception as _tss_exc:
            _logging.getLogger(__name__).warning(
                "persist_running_tss failed for workout %s: %s", wid, _tss_exc, exc_info=True
            )
        return JSONResponse(status_code=201, content=[_split_dict(s) for s in new_splits])


@app.delete("/api/workouts/{workout_id}/splits", status_code=204)
def delete_splits(workout_id: str, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    with Session(engine) as session:
        workout = session.get(Workout, wid)
        if workout is None:
            raise HTTPException(status_code=404, detail="Workout not found")
        if workout.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        session.query(WorkoutSplit).filter(WorkoutSplit.workout_id == wid).delete()
        session.commit()
    return Response(status_code=204)


# ── Daily metrics endpoints ────────────────────────────────────────────────────

class DailyMetricIn(BaseModel):
    user_id: Optional[str] = None
    metric_date: str  # YYYY-MM-DD
    resting_hr: Optional[int] = None
    hrv: Optional[int] = None
    sleep_hours: Optional[float] = None
    sleep_quality: Optional[int] = None
    energy: Optional[int] = None
    mood: Optional[int] = None
    notes: Optional[str] = None
    kcal_intake: Optional[int] = None


class DailyMetricBody(BaseModel):
    resting_hr: Optional[int] = None
    hrv: Optional[int] = None
    sleep_hours: Optional[float] = None
    sleep_quality: Optional[int] = None
    energy: Optional[int] = None
    mood: Optional[int] = None
    notes: Optional[str] = None
    kcal_intake: Optional[int] = None


def _validate_metric_fields(
    resting_hr: Optional[int] = None,
    hrv: Optional[int] = None,
    sleep_hours: Optional[float] = None,
    sleep_quality: Optional[int] = None,
    energy: Optional[int] = None,
    mood: Optional[int] = None,
    kcal_intake: Optional[int] = None,
) -> None:
    if resting_hr is not None and not (20 <= resting_hr <= 200):
        raise HTTPException(status_code=422, detail={"field": "resting_hr", "error": "resting_hr must be between 20 and 200"})
    if hrv is not None and not (0 <= hrv <= 300):
        raise HTTPException(status_code=422, detail={"field": "hrv", "error": "hrv must be between 0 and 300"})
    if sleep_hours is not None and not (0 <= sleep_hours <= 24):
        raise HTTPException(status_code=422, detail={"field": "sleep_hours", "error": "sleep_hours must be between 0 and 24"})
    if sleep_quality is not None and not (1 <= sleep_quality <= 5):
        raise HTTPException(status_code=422, detail={"field": "sleep_quality", "error": "sleep_quality must be between 1 and 5"})
    if energy is not None and not (1 <= energy <= 5):
        raise HTTPException(status_code=422, detail={"field": "energy", "error": "energy must be between 1 and 5"})
    if mood is not None and not (1 <= mood <= 5):
        raise HTTPException(status_code=422, detail={"field": "mood", "error": "mood must be between 1 and 5"})
    if kcal_intake is not None and kcal_intake <= 0:
        raise HTTPException(status_code=422, detail={"field": "kcal_intake", "error": "kcal_intake must be a positive integer"})


def _daily_metric_dict(m: DailyMetric) -> dict:
    return {
        "id": str(m.id),
        "user_id": str(m.user_id),
        "metric_date": str(m.metric_date),
        "resting_hr": m.resting_hr,
        "hrv": m.hrv,
        "sleep_hours": float(m.sleep_hours) if m.sleep_hours is not None else None,
        "sleep_quality": m.sleep_quality,
        "energy": m.energy,
        "mood": m.mood,
        "notes": m.notes,
        "kcal_intake": m.kcal_intake,
        "lunch_rule": m.lunch_rule,
        "feet": m.feet,
        "steps": m.steps,
        "steps_source": m.steps_source,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


# ── Body log (P6-9) ─────────────────────────────────────────────────────────────


class BodyLogPatchIn(BaseModel):
    weight_kg: Optional[float] = None
    lunch_rule: Optional[bool] = None
    feet: Optional[int] = None
    steps: Optional[int] = None


def _validate_body_log_fields(
    *,
    weight_kg: Optional[float] = None,
    feet: Optional[int] = None,
    steps: Optional[int] = None,
) -> None:
    if weight_kg is not None and not (40 <= weight_kg <= 200):
        raise HTTPException(status_code=422, detail={"field": "weight_kg", "error": "weight_kg must be between 40 and 200"})
    if feet is not None and not (0 <= feet <= 3):
        raise HTTPException(status_code=422, detail={"field": "feet", "error": "feet must be between 0 and 3"})
    if steps is not None and steps < 0:
        raise HTTPException(status_code=422, detail={"field": "steps", "error": "steps must be a non-negative integer"})


@app.get("/api/body-log")
def get_body_log(
    log_date: Optional[str] = Query(default=None, alias="date"),
    user: User = Depends(resolve_user),
):
    from backend.services.body_log_store import body_log_day_payload

    today = _today_bkk()
    if log_date is None:
        md = today
    else:
        try:
            md = _date.fromisoformat(log_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date; use YYYY-MM-DD")
    with Session(engine) as session:
        return JSONResponse(body_log_day_payload(session, user.id, md))


@app.patch("/api/body-log")
def patch_body_log(
    body: BodyLogPatchIn,
    log_date: Optional[str] = Query(default=None, alias="date"),
    user: User = Depends(resolve_user),
):
    from backend.services.body_log_store import patch_body_log as _patch_body_log

    if not body.model_fields_set:
        raise HTTPException(status_code=422, detail="No fields to update")
    today = _today_bkk()
    if log_date is None:
        md = today
    else:
        try:
            md = _date.fromisoformat(log_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date; use YYYY-MM-DD")
    _validate_body_log_fields(
        weight_kg=body.weight_kg if "weight_kg" in body.model_fields_set else None,
        feet=body.feet if "feet" in body.model_fields_set else None,
        steps=body.steps if "steps" in body.model_fields_set else None,
    )
    with Session(engine) as session:
        payload = _patch_body_log(
            session,
            user.id,
            md,
            weight_kg=body.weight_kg if "weight_kg" in body.model_fields_set else None,
            lunch_rule=body.lunch_rule if "lunch_rule" in body.model_fields_set else None,
            feet=body.feet if "feet" in body.model_fields_set else None,
            steps=body.steps if "steps" in body.model_fields_set else None,
        )
    if "weight_kg" in body.model_fields_set:
        _recompute_weigh_in_autofill(user.id, md)
    return JSONResponse(payload)


@app.get("/api/body-log/weekly-rollup")
def get_body_log_weekly_rollup(
    week_start: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    from backend.services.body_log_store import body_log_week_rollup

    today = _today_bkk()
    if week_start is None:
        from backend.services.weekly_rollup import normalize_week_start

        ws = normalize_week_start(today)
    else:
        try:
            ws = _date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid week_start; use YYYY-MM-DD")
    with Session(engine) as session:
        return JSONResponse(body_log_week_rollup(session, user.id, ws))


@app.get("/api/home/weight-card")
def get_home_weight_card(user: User = Depends(resolve_user)):
    from backend.services.body_log_store import _weight_rows
    from backend.services.body_log_weight_card import weight_card_payload

    today = _today_bkk()
    fetch_from = today - _timedelta(days=120)
    with Session(engine) as session:
        rows = _weight_rows(session, user.id, fetch_from, today)
        return JSONResponse(weight_card_payload(session, user.id, weight_rows=rows, today=today))


@app.get("/api/daily-metrics")
def list_daily_metrics(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    from datetime import timedelta
    today = _today_bkk()
    if from_date is None and to_date is None:
        from_d = today - timedelta(days=29)
        to_d = today
    else:
        try:
            from_d = _date.fromisoformat(from_date) if from_date else today - timedelta(days=29)
            to_d = _date.fromisoformat(to_date) if to_date else today
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format; use YYYY-MM-DD")
    with Session(engine) as session:
        rows = (
            session.query(DailyMetric)
            .filter(
                DailyMetric.user_id == user.id,
                DailyMetric.metric_date >= from_d,
                DailyMetric.metric_date <= to_d,
            )
            .order_by(DailyMetric.metric_date.desc())
            .all()
        )
        return JSONResponse([_daily_metric_dict(r) for r in rows])


@app.get("/api/daily-metrics/{uid}/{metric_date}")
def get_daily_metric(uid: str, metric_date: str, user: User = Depends(resolve_user)):
    try:
        uid = _uuid.UUID(uid)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user_id")
    if uid != user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        md = _date.fromisoformat(metric_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid metric_date; use YYYY-MM-DD")
    with Session(engine) as session:
        row = (
            session.query(DailyMetric)
            .filter(DailyMetric.user_id == uid, DailyMetric.metric_date == md)
            .first()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Daily metric not found")
        return JSONResponse(_daily_metric_dict(row))


@app.post("/api/daily-metrics", status_code=201)
def create_daily_metric(body: DailyMetricIn, user: User = Depends(resolve_user)):
    try:
        md = _date.fromisoformat(body.metric_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid metric_date; use YYYY-MM-DD")
    if md > _today_bkk():
        raise HTTPException(status_code=422, detail="metric_date cannot be in the future")
    _validate_metric_fields(
        resting_hr=body.resting_hr,
        hrv=body.hrv,
        sleep_hours=body.sleep_hours,
        sleep_quality=body.sleep_quality,
        energy=body.energy,
        mood=body.mood,
        kcal_intake=body.kcal_intake,
    )
    with Session(engine) as session:
        row = DailyMetric(
            user_id=user.id,
            metric_date=md,
            resting_hr=body.resting_hr,
            hrv=body.hrv,
            sleep_hours=body.sleep_hours,
            sleep_quality=body.sleep_quality,
            energy=body.energy,
            mood=body.mood,
            notes=body.notes,
            kcal_intake=body.kcal_intake,
        )
        session.add(row)
        try:
            session.commit()
        except sa_exc.IntegrityError:
            session.rollback()
            return JSONResponse(
                status_code=409,
                content={"error": "A daily metric already exists for this user on this date; use PATCH to update it"},
            )
        session.refresh(row)
        result_dict = _daily_metric_dict(row)
    try:
        _readiness_compute_and_store(str(user.id), md)
    except Exception:
        _log.warning("readiness recompute failed after metric write (best-effort); caller unaffected", exc_info=True)
    return JSONResponse(status_code=201, content=result_dict)


@app.patch("/api/daily-metrics/{uid}/{metric_date}")
def patch_daily_metric(uid: str, metric_date: str, body: DailyMetricBody, user: User = Depends(resolve_user)):
    try:
        uid = _uuid.UUID(uid)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user_id")
    if uid != user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        md = _date.fromisoformat(metric_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid metric_date; use YYYY-MM-DD")
    if md > _today_bkk():
        raise HTTPException(status_code=422, detail="metric_date cannot be in the future")
    _validate_metric_fields(
        resting_hr=body.resting_hr,
        hrv=body.hrv,
        sleep_hours=body.sleep_hours,
        sleep_quality=body.sleep_quality,
        energy=body.energy,
        mood=body.mood,
        kcal_intake=body.kcal_intake,
    )
    with Session(engine) as session:
        row = (
            session.query(DailyMetric)
            .filter(DailyMetric.user_id == uid, DailyMetric.metric_date == md)
            .first()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Daily metric not found; use POST to create it")
        if body.resting_hr is not None:
            row.resting_hr = body.resting_hr
        if body.hrv is not None:
            row.hrv = body.hrv
        if body.sleep_hours is not None:
            row.sleep_hours = body.sleep_hours
        if body.sleep_quality is not None:
            row.sleep_quality = body.sleep_quality
        if body.energy is not None:
            row.energy = body.energy
        if body.mood is not None:
            row.mood = body.mood
        if body.notes is not None:
            row.notes = body.notes
        if body.kcal_intake is not None:
            row.kcal_intake = body.kcal_intake
        session.commit()
        session.refresh(row)
        result_dict = _daily_metric_dict(row)
    try:
        _readiness_compute_and_store(str(uid), md)
    except Exception:
        _log.warning("readiness recompute failed after metric write (best-effort); caller unaffected", exc_info=True)
    return JSONResponse(result_dict)


@app.put("/api/daily-metrics/{uid}/{metric_date}")
def upsert_daily_metric(uid: str, metric_date: str, body: DailyMetricBody, user: User = Depends(resolve_user)):
    try:
        uid = _uuid.UUID(uid)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user_id")
    if uid != user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        md = _date.fromisoformat(metric_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid metric_date; use YYYY-MM-DD")
    if md > _today_bkk():
        raise HTTPException(status_code=422, detail="metric_date cannot be in the future")
    _validate_metric_fields(
        resting_hr=body.resting_hr,
        hrv=body.hrv,
        sleep_hours=body.sleep_hours,
        sleep_quality=body.sleep_quality,
        energy=body.energy,
        mood=body.mood,
        kcal_intake=body.kcal_intake,
    )
    with Session(engine) as session:
        row = (
            session.query(DailyMetric)
            .filter(DailyMetric.user_id == uid, DailyMetric.metric_date == md)
            .first()
        )
        if row is None:
            row = DailyMetric(
                user_id=uid,
                metric_date=md,
                resting_hr=body.resting_hr,
                hrv=body.hrv,
                sleep_hours=body.sleep_hours,
                sleep_quality=body.sleep_quality,
                energy=body.energy,
                mood=body.mood,
                notes=body.notes,
                kcal_intake=body.kcal_intake,
            )
            session.add(row)
        else:
            row.resting_hr = body.resting_hr
            row.hrv = body.hrv
            row.sleep_hours = body.sleep_hours
            row.sleep_quality = body.sleep_quality
            row.energy = body.energy
            row.mood = body.mood
            row.notes = body.notes
            row.kcal_intake = body.kcal_intake
        session.commit()
        session.refresh(row)
        result_dict = _daily_metric_dict(row)
    try:
        _readiness_compute_and_store(str(uid), md)
    except Exception:
        _log.warning("readiness recompute failed after metric write (best-effort); caller unaffected", exc_info=True)
    return JSONResponse(result_dict)


@app.get("/api/daily-metrics/trend")
def get_daily_metrics_trend(
    days: int = Query(default=7, ge=1, le=90),
    user: User = Depends(resolve_user),
):
    from datetime import timedelta
    uid = user.id

    today = _today_bkk()
    window_start = today - timedelta(days=days - 1)

    with Session(engine) as session:
        rows = (
            session.query(DailyMetric)
            .filter(
                DailyMetric.user_id == uid,
                DailyMetric.metric_date >= window_start,
                DailyMetric.metric_date <= today,
            )
            .all()
        )
        by_date = {str(r.metric_date): r for r in rows}

        result = []
        for i in range(days):
            d = window_start + timedelta(days=i)
            d_str = str(d)
            r = by_date.get(d_str)
            result.append({
                "date": d_str,
                "sleep_hours": float(r.sleep_hours) if r and r.sleep_hours is not None else None,
                "energy": r.energy if r else None,
                "mood": r.mood if r else None,
            })

        return JSONResponse(result)


@app.delete("/api/daily-metrics/{uid}/{metric_date}", status_code=204)
def delete_daily_metric(uid: str, metric_date: str, user: User = Depends(resolve_user)):
    try:
        uid = _uuid.UUID(uid)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user_id")
    if uid != user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        md = _date.fromisoformat(metric_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid metric_date; use YYYY-MM-DD")
    with Session(engine) as session:
        row = (
            session.query(DailyMetric)
            .filter(DailyMetric.user_id == uid, DailyMetric.metric_date == md)
            .first()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Daily metric not found")
        session.delete(row)
        session.execute(
            text("DELETE FROM daily_readiness WHERE user_id = :uid AND date = :d"),
            {"uid": str(uid), "d": str(md)},
        )
        session.commit()
    return Response(status_code=204)


# ── Body measurements ─────────────────────────────────────────────────────────

class BodyMeasurementCreateIn(BaseModel):
    measure_date: str               # YYYY-MM-DD
    waist_cm: Optional[float] = None
    body_fat_pct: Optional[float] = None
    notes: Optional[str] = None


class BodyMeasurementPatchIn(BaseModel):
    waist_cm: Optional[float] = None
    body_fat_pct: Optional[float] = None
    notes: Optional[str] = None


def _bm_dict(m: BodyMeasurement) -> dict:
    return {
        "id": str(m.id),
        "user_id": str(m.user_id),
        "measure_date": str(m.measure_date),
        "waist_cm": float(m.waist_cm) if m.waist_cm is not None else None,
        "body_fat_pct": float(m.body_fat_pct) if m.body_fat_pct is not None else None,
        "source": m.source,
        "notes": m.notes,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _validate_bm_fields(waist_cm, body_fat_pct):
    if waist_cm is None and body_fat_pct is None:
        raise HTTPException(status_code=422, detail="At least one of waist_cm or body_fat_pct is required")
    if waist_cm is not None and not (40 <= waist_cm <= 200):
        raise HTTPException(status_code=422, detail="waist_cm must be between 40 and 200")
    if body_fat_pct is not None and not (3 <= body_fat_pct <= 60):
        raise HTTPException(status_code=422, detail="body_fat_pct must be between 3 and 60")


@app.post("/api/body-measurements")
def upsert_body_measurement(body: BodyMeasurementCreateIn, user: User = Depends(resolve_user)):
    uid = user.id
    _validate_bm_fields(body.waist_cm, body.body_fat_pct)

    try:
        measure_date = _date.fromisoformat(body.measure_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid measure_date; use YYYY-MM-DD")

    set_vals: dict = {}
    if body.waist_cm is not None:
        set_vals["waist_cm"] = body.waist_cm
    if body.body_fat_pct is not None:
        set_vals["body_fat_pct"] = body.body_fat_pct
    if body.notes is not None:
        set_vals["notes"] = body.notes

    with Session(engine) as session:
        stmt = (
            _pg_insert(BodyMeasurement)
            .values(
                user_id=uid,
                measure_date=measure_date,
                waist_cm=body.waist_cm,
                body_fat_pct=body.body_fat_pct,
                notes=body.notes,
                source="manual",
            )
            .on_conflict_do_update(
                index_elements=["user_id", "measure_date"],
                set_={**set_vals},
            )
            .returning(BodyMeasurement.__table__.c.id)
        )
        row_id = session.execute(stmt).scalar_one()
        session.commit()
        m = session.get(BodyMeasurement, row_id)
        return JSONResponse(_bm_dict(m))


@app.get("/api/body-measurements")
def list_body_measurements(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    uid = user.id
    today = _today_bkk()

    try:
        from_d = _date.fromisoformat(from_date) if from_date else today - _timedelta(days=89)
        to_d = _date.fromisoformat(to_date) if to_date else today
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date format; use YYYY-MM-DD")

    if from_d > to_d:
        raise HTTPException(status_code=422, detail="from must not be after to")

    with Session(engine) as session:
        rows = (
            session.query(BodyMeasurement)
            .filter(
                BodyMeasurement.user_id == uid,
                BodyMeasurement.measure_date >= from_d,
                BodyMeasurement.measure_date <= to_d,
            )
            .order_by(BodyMeasurement.measure_date.asc())
            .all()
        )
        measurements = [_bm_dict(r) for r in rows]

    return JSONResponse({"measurements": measurements, "count": len(measurements)})


@app.patch("/api/body-measurements/{measurement_id}")
def patch_body_measurement(measurement_id: str, body: BodyMeasurementPatchIn, user: User = Depends(resolve_user)):
    try:
        mid = _uuid.UUID(measurement_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid measurement_id")

    with Session(engine) as session:
        m = session.get(BodyMeasurement, mid)
        if m is None or m.user_id != user.id:
            raise HTTPException(status_code=404, detail="Measurement not found")

        new_waist = body.waist_cm if "waist_cm" in body.model_fields_set else m.waist_cm
        new_bf = body.body_fat_pct if "body_fat_pct" in body.model_fields_set else m.body_fat_pct
        _validate_bm_fields(
            float(new_waist) if new_waist is not None else None,
            float(new_bf) if new_bf is not None else None,
        )

        if "waist_cm" in body.model_fields_set:
            m.waist_cm = body.waist_cm
        if "body_fat_pct" in body.model_fields_set:
            m.body_fat_pct = body.body_fat_pct
        if "notes" in body.model_fields_set:
            m.notes = body.notes

        session.commit()
        session.refresh(m)
        return JSONResponse(_bm_dict(m))


@app.delete("/api/body-measurements/{measurement_id}")
def delete_body_measurement(measurement_id: str, user: User = Depends(resolve_user)):
    try:
        mid = _uuid.UUID(measurement_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid measurement_id")

    with Session(engine) as session:
        m = session.get(BodyMeasurement, mid)
        if m is None or m.user_id != user.id:
            raise HTTPException(status_code=404, detail="Measurement not found")
        session.delete(m)
        session.commit()
    return JSONResponse({"deleted": True})


# ── Exports ────────────────────────────────────────────────────────────────────

@app.get("/api/exports/daily-metrics")
def export_daily_metrics_csv(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    uid = user.id

    from_d: Optional[_date] = None
    to_d: Optional[_date] = None
    if from_date is not None:
        try:
            from_d = _date.fromisoformat(from_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'from' date")
    if to_date is not None:
        try:
            to_d = _date.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'to' date")
    if from_d is not None and to_d is not None and from_d > to_d:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")

    with Session(engine) as session:
        q = session.query(DailyMetric, WeightEntry).outerjoin(
            WeightEntry,
            (WeightEntry.user_id == DailyMetric.user_id)
            & (WeightEntry.entry_date == DailyMetric.metric_date),
        ).filter(DailyMetric.user_id == uid)
        if from_d is not None:
            q = q.filter(DailyMetric.metric_date >= from_d)
        if to_d is not None:
            q = q.filter(DailyMetric.metric_date <= to_d)
        rows = q.order_by(DailyMetric.metric_date.asc()).all()

    buf = _io.StringIO()
    writer = _csv.writer(buf, quoting=_csv.QUOTE_MINIMAL)
    writer.writerow(["metric_date", "rhr", "hrv", "sleep_hours", "energy", "mood", "weight_kg", "notes"])
    for m, w in rows:
        writer.writerow([
            str(m.metric_date),
            m.resting_hr if m.resting_hr is not None else "",
            m.hrv if m.hrv is not None else "",
            float(m.sleep_hours) if m.sleep_hours is not None else "",
            m.energy if m.energy is not None else "",
            m.mood if m.mood is not None else "",
            float(w.weight_kg) if w is not None and w.weight_kg is not None else "",
            m.notes if m.notes is not None else "",
        ])

    if from_d is not None and to_d is not None:
        filename = f"daily-metrics-{from_d}-to-{to_d}.csv"
    else:
        filename = "daily-metrics-all.csv"

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/exports/workouts")
def export_workouts_csv(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    types: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    uid = user.id

    from_d: Optional[_date] = None
    to_d: Optional[_date] = None
    if from_date is not None:
        try:
            from_d = _date.fromisoformat(from_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'from' date")
    if to_date is not None:
        try:
            to_d = _date.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'to' date")
    if from_d is not None and to_d is not None and from_d > to_d:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")

    type_filter = [t.strip() for t in types.split(",")] if types else None

    with Session(engine) as session:
        q = session.query(Workout).filter(Workout.user_id == uid)
        if from_d is not None:
            q = q.filter(Workout.workout_date >= from_d)
        if to_d is not None:
            q = q.filter(Workout.workout_date <= to_d)
        if type_filter:
            q = q.filter(Workout.workout_type.in_(type_filter))
        rows = q.order_by(Workout.workout_date.asc()).all()
        pr_dates = {
            pr.achieved_on
            for pr in session.query(PersonalRecord).filter(PersonalRecord.user_id == uid).all()
        }

    _desired_cols = ["workout_date", "workout_type", "name", "distance_km", "duration_seconds", "avg_hr", "tss", "source", "remarks"]
    _model_col_keys = {c.key for c in Workout.__table__.columns}
    headers = [c for c in _desired_cols if c in _model_col_keys] + ["is_pr"]

    buf = _io.StringIO()
    writer = _csv.writer(buf, quoting=_csv.QUOTE_MINIMAL)
    writer.writerow(headers)
    for w in rows:
        row = []
        for col in headers[:-1]:
            val = getattr(w, col)
            if val is None:
                row.append("")
            elif col == "workout_date":
                row.append(str(val))
            else:
                row.append(val)
        row.append("true" if w.workout_date in pr_dates else "false")
        writer.writerow(row)

    if from_d is not None and to_d is not None:
        filename = f"workouts-{from_d}-to-{to_d}.csv"
    else:
        filename = "workouts-all.csv"

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/exports/weight-entries")
def export_weight_entries_csv(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    uid = user.id

    from_d: Optional[_date] = None
    to_d: Optional[_date] = None
    if from_date is not None:
        try:
            from_d = _date.fromisoformat(from_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'from' date")
    if to_date is not None:
        try:
            to_d = _date.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'to' date")
    if from_d is not None and to_d is not None and from_d > to_d:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")

    from sqlalchemy import nullslast
    with Session(engine) as session:
        q = session.query(WeightEntry).filter(WeightEntry.user_id == uid)
        if from_d is not None:
            q = q.filter(WeightEntry.entry_date >= from_d)
        if to_d is not None:
            q = q.filter(WeightEntry.entry_date <= to_d)
        rows = q.order_by(
            WeightEntry.entry_date.asc(),
            nullslast(WeightEntry.entry_time.asc()),
        ).all()

    buf = _io.StringIO()
    writer = _csv.writer(buf, quoting=_csv.QUOTE_MINIMAL)
    writer.writerow(["entry_date", "entry_time", "weight_kg", "notes", "source"])
    for r in rows:
        writer.writerow([
            str(r.entry_date),
            str(r.entry_time) if r.entry_time is not None else "",
            float(r.weight_kg),
            r.notes if r.notes is not None else "",
            r.source if r.source is not None else "",
        ])

    if from_d is not None and to_d is not None:
        filename = f"weight-entries-{from_d}-to-{to_d}.csv"
    else:
        filename = "weight-entries-all.csv"

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/exports/weight-targets")
def export_weight_targets_csv(
    status: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    uid = user.id
    with Session(engine) as session:
        q = session.query(WeightTarget).filter(WeightTarget.user_id == uid)
        if status is not None:
            q = q.filter(WeightTarget.status == status)
        rows = q.order_by(WeightTarget.start_date.asc()).all()

    buf = _io.StringIO()
    writer = _csv.writer(buf, quoting=_csv.QUOTE_MINIMAL)
    writer.writerow([
        "start_date", "target_date", "ended_at", "status",
        "start_weight_kg", "target_weight_kg", "end_weight_kg",
        "achieved_pct", "duration_days", "notes",
    ])
    for t in rows:
        start_date = t.start_date if isinstance(t.start_date, _date) else _date.fromisoformat(str(t.start_date))
        end_weight = float(t.end_weight_kg) if t.end_weight_kg is not None else None
        total_kg = float(t.start_weight_kg) - float(t.target_weight_kg)
        if end_weight is not None and total_kg != 0:
            achieved_kg = float(t.start_weight_kg) - end_weight
            achieved_pct = round(min(achieved_kg / total_kg * 100, 100), 2)
        else:
            achieved_pct = None
        if t.ended_at:
            ended_date = t.ended_at.date() if hasattr(t.ended_at, "date") else t.ended_at
            duration_days = (ended_date - start_date).days
            ended_at_str = t.ended_at.isoformat()
        else:
            duration_days = None
            ended_at_str = ""
        writer.writerow([
            str(t.start_date),
            str(t.target_date),
            ended_at_str,
            t.status,
            float(t.start_weight_kg),
            float(t.target_weight_kg),
            end_weight if end_weight is not None else "",
            achieved_pct if achieved_pct is not None else "",
            duration_days if duration_days is not None else "",
            t.notes if t.notes is not None else "",
        ])

    filename = f"weight-targets-{status}.csv" if status else "weight-targets-all.csv"

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# Stability contract: column names and order are frozen for downstream consumers
# (viral-radar, asset-studio). Do not rename, remove, or reorder without a
# versioned migration plan.
_RACES_EXPORT_COLUMNS = [
    "race_date",
    "name",
    "race_type",
    "priority",
    "status",
    "distance_km",
    "goal_time_seconds",
    "finish_time_seconds",
    "goal_vs_finish_delta_seconds",
    "ctl",
    "atl",
    "tsb",
]


@app.get("/api/exports/races")
def export_races_csv(user: User = Depends(resolve_user)):
    uid = user.id
    with Session(engine) as session:
        races = (
            session.query(Race)
            .filter(Race.user_id == uid)
            .order_by(Race.race_date.asc())
            .all()
        )
        race_dates = {r.race_date for r in races}
        snap_by_date: dict = {}
        if race_dates:
            snaps = (
                session.query(TrainingLoadSnapshot)
                .filter(
                    TrainingLoadSnapshot.user_id == uid,
                    TrainingLoadSnapshot.snapshot_date.in_(race_dates),
                )
                .all()
            )
            snap_by_date = {s.snapshot_date: s for s in snaps}

    buf = _io.StringIO()
    writer = _csv.writer(buf, quoting=_csv.QUOTE_MINIMAL)
    writer.writerow(_RACES_EXPORT_COLUMNS)
    for r in races:
        snap = snap_by_date.get(r.race_date)
        delta = None
        if r.actual_time_seconds is not None and r.goal_time_seconds is not None:
            delta = r.actual_time_seconds - r.goal_time_seconds
        writer.writerow([
            str(r.race_date),
            r.name,
            r.race_type,
            r.priority,
            r.status,
            float(r.distance_km) if r.distance_km is not None else "",
            r.goal_time_seconds if r.goal_time_seconds is not None else "",
            r.actual_time_seconds if r.actual_time_seconds is not None else "",
            delta if delta is not None else "",
            snap.ctl if snap is not None else "",
            snap.atl if snap is not None else "",
            snap.tsb if snap is not None else "",
        ])

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="races.csv"'},
    )


@app.get("/api/exports/body-measurements")
def export_body_measurements_csv(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    uid = user.id

    from_d: Optional[_date] = None
    to_d: Optional[_date] = None
    if from_date is not None:
        try:
            from_d = _date.fromisoformat(from_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'from' date")
    if to_date is not None:
        try:
            to_d = _date.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'to' date")
    if from_d is not None and to_d is not None and from_d > to_d:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")

    with Session(engine) as session:
        q = session.query(BodyMeasurement).filter(BodyMeasurement.user_id == uid)
        if from_d is not None:
            q = q.filter(BodyMeasurement.measure_date >= from_d)
        if to_d is not None:
            q = q.filter(BodyMeasurement.measure_date <= to_d)
        rows = q.order_by(BodyMeasurement.measure_date.asc()).all()

    buf = _io.StringIO()
    writer = _csv.writer(buf, quoting=_csv.QUOTE_MINIMAL)
    writer.writerow(["measure_date", "waist_cm", "body_fat_pct", "source", "notes"])
    for r in rows:
        writer.writerow([
            str(r.measure_date),
            float(r.waist_cm) if r.waist_cm is not None else "",
            float(r.body_fat_pct) if r.body_fat_pct is not None else "",
            r.source if r.source is not None else "",
            r.notes if r.notes is not None else "",
        ])

    if from_d is not None and to_d is not None:
        filename = f"body-measurements-{from_d}-to-{to_d}.csv"
    else:
        filename = "body-measurements-all.csv"

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── Readiness compute endpoint ────────────────────────────────────────────────

@app.post("/api/readiness/compute", status_code=200)
def compute_readiness_score(
    date: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    """
    Trigger readiness computation for a user on a given date (defaults to today).
    Idempotent: existing rows are upserted with freshly computed values.
    """
    uid = user.id
    target_date = _today_bkk()
    if date is not None:
        try:
            target_date = _date.fromisoformat(date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date; use YYYY-MM-DD")

    from services.readiness.job import compute_and_store
    row = compute_and_store(str(uid), target_date)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail="No daily_metrics row found for this user on this date",
        )
    return JSONResponse(row)


# ── Readiness GET endpoints ───────────────────────────────────────────────────

@app.get("/api/readiness/today")
def get_readiness_today(user: User = Depends(resolve_user)):
    """
    Return today's readiness record for a user.

    Response shape:
      { date, score, missing_data: { hrv, rhr, sleep, energy },
        hrv_contribution, rhr_contribution, sleep_contribution, energy_contribution }

    Returns 404 when no readiness row exists for today.
    """
    uid = user.id

    today = _today_bkk()
    from sqlalchemy import text as _text
    with Session(engine) as session:
        row = session.execute(
            _text(
                "SELECT dr.date, dr.score, dr.components, "
                "       dm.hrv, dm.resting_hr, dm.sleep_quality, dm.energy "
                "FROM daily_readiness dr "
                "LEFT JOIN daily_metrics dm ON dm.id = dr.daily_metric_id "
                "WHERE dr.user_id = :uid AND dr.date = :d"
            ),
            {"uid": str(uid), "d": str(today)},
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="No readiness record for today")

    comp = row.components or {}
    return JSONResponse({
        "date": str(row.date),
        "score": float(row.score),
        "hrv_contribution": comp.get("hrv_contribution"),
        "rhr_contribution": comp.get("rhr_contribution"),
        "sleep_contribution": comp.get("sleep_contribution"),
        "energy_contribution": comp.get("energy_contribution"),
        "missing_data": {
            "hrv": row.hrv is None,
            "rhr": row.resting_hr is None,
            "sleep": row.sleep_quality is None,
            "energy": row.energy is None,
        },
    })


@app.get("/api/readiness")
def get_readiness(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    """
    Training-load readiness endpoint with backward-compatible wellness score range.

    Without params: returns CTL, ATL, TSB, readiness_label, series, and
    building_baseline for today's training state. Uses get_snapshot_series
    (training_load.py) to derive all metric values — the single source of
    truth also read by the weekly coach report and the fitness/fatigue/form
    chart; no raw query is present in this branch.

    With both 'from' and 'to' params: returns the legacy wellness readiness score
    range — a list of { date, score } objects (or null) per day in [from, to].
    """
    if from_date is not None or to_date is not None:
        # ── Legacy wellness score range ──────────────────────────────────────────
        if from_date is None:
            raise HTTPException(status_code=400, detail="'from' date is required when 'to' is provided")
        if to_date is None:
            raise HTTPException(status_code=400, detail="'to' date is required when 'from' is provided")

        try:
            d_from = _date.fromisoformat(from_date)
            d_to = _date.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date; use YYYY-MM-DD")

        if d_from > d_to:
            raise HTTPException(status_code=400, detail="from must be <= to")

        from sqlalchemy import text as _text
        with Session(engine) as session:
            rows = session.execute(
                _text(
                    "SELECT date, score FROM daily_readiness "
                    "WHERE user_id = :uid AND date >= :from_d AND date <= :to_d "
                    "ORDER BY date"
                ),
                {"uid": str(user.id), "from_d": str(d_from), "to_d": str(d_to)},
            ).fetchall()

        by_date = {str(r.date): float(r.score) for r in rows}
        result = []
        d = d_from
        from datetime import timedelta
        while d <= d_to:
            ds = str(d)
            if ds in by_date:
                result.append({"date": ds, "score": by_date[ds]})
            else:
                result.append(None)
            d += timedelta(days=1)
        return JSONResponse(result)

    # ── Training-load readiness (CTL / ATL / TSB / ACWR) ─────────────────────────
    # Single source of truth: get_snapshot_series() (training_load.py) — the
    # SAME snapshot-backed path the weekly coach report and the fitness/
    # fatigue/form chart read, so this card can never disagree with them for
    # the same date. See docs/calculations/training-load.md.
    today = _today_bkk()
    series_start = today - _timedelta(days=89)
    series = get_snapshot_series(str(user.id), series_start, today)

    window_start = today - _timedelta(days=BASELINE_WINDOW_DAYS)
    workout_days_in_window = sum(
        1 for row in series
        if row["tss"] and row["tss"] > 0 and row["date"] >= window_start
    )
    building_baseline = workout_days_in_window < BASELINE_MIN_WORKOUT_DAYS

    if building_baseline:
        return JSONResponse({
            "building_baseline": True,
            "ctl": None,
            "atl": None,
            "tsb": None,
            "form_label": None,
            "readiness_label": None,   # deprecated alias — kept for one release
            "series": [],
        })

    last = series[-1]
    ctl = round(last["ctl"], 1)
    atl = round(last["atl"], 1)
    tsb = round(last["tsb"], 1)

    chart_series = [
        {
            "date": str(row["date"]),
            "ctl": row["ctl"],
            "atl": row["atl"],
            "tsb": row["tsb"],
            "acwr": row["acwr"],
        }
        for row in series
    ]

    _form_label = training_readiness_label(tsb)
    return JSONResponse({
        "building_baseline": False,
        "ctl": ctl,
        "atl": atl,
        "tsb": tsb,
        "form_label": _form_label,
        "readiness_label": _form_label,   # deprecated alias — kept for one release
        "series": chart_series,
    })


@app.get("/api/readiness/current")
def get_readiness_current(user: User = Depends(resolve_user)):
    """Return current fitness state (CTL, ATL, TSB) and building_baseline flag.

    Used by the Readiness widget on the Training > Log sub-tab.

    Response when building_baseline=False:
      { building_baseline: false, ctl, atl, tsb, recovery_hint }
    Response when building_baseline=True:
      { building_baseline: true }
    """
    today = _today_bkk()
    warmup_start = today - _timedelta(days=180)
    tss_series = daily_tss_series(str(user.id), warmup_start, today)
    _ctl_days, _atl_days = resolve_user_ewma_days(str(user.id))
    load_curves = compute_load_curves(tss_series, ctl_days=_ctl_days, atl_days=_atl_days)

    # Require at least 7 workout days with non-zero TSS in the last 42 days.
    history_window_start = today - _timedelta(days=42)
    workout_days_in_window = sum(
        1 for d, tss in tss_series
        if tss > 0 and d >= history_window_start
    )
    building_baseline = workout_days_in_window < 7

    if building_baseline:
        return JSONResponse({"building_baseline": True})

    if not load_curves:
        return JSONResponse({"building_baseline": True})

    last_row = load_curves[-1]
    ctl = round(last_row["ctl"], 1)
    atl = round(last_row["atl"], 1)
    tsb = round(last_row["tsb"], 1)

    return JSONResponse({
        "building_baseline": False,
        "ctl": ctl,
        "atl": atl,
        "tsb": tsb,
        "recovery_hint": _load_interpretation(ctl, atl, tsb),
    })


# ── Performance chart endpoint ────────────────────────────────────────────────

@app.get("/api/performance/chart")
def get_performance_chart(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    """Return aligned CTL/ATL/TSB/endurance/speed time series for a performance chart.

    Accepts athlete_id, start_date (YYYY-MM-DD), and end_date (YYYY-MM-DD) as
    query parameters.  All error cases return HTTP 200 with empty series arrays
    and a machine-readable reason field instead of raising HTTP errors.

    Empty-payload reasons:
        athlete_not_found   — athlete_id missing or does not match any user
        invalid_date_range  — dates missing, unparseable, or start > end
        no_data_in_range    — athlete exists but no load data falls in range

    Response (normal):
        {
          "dates": ["2026-01-01", ...],
          "ctl": [12.5, ...],
          "atl": [10.0, ...],
          "tsb": [2.5, ...],
          "endurance_score": [null, 45.5, ...],
          "speed_score": [null, 60.0, ...],
          "building_baseline": false,
          "reason": ""
        }
    """
    from backend.services.performance_chart import compute_performance_chart
    from backend.services.daily_load import daily_load_series as _perf_daily_load_series
    from backend.services.lap_classify import classify_laps as _classify_laps
    from backend.services.zone_constants import make_zone_constants as _make_zone_constants
    from backend.services.fitness_model import CTL_TIME_CONSTANT as _CTL_TC

    def _empty_response(reason: str):
        return JSONResponse({
            "dates": [], "ctl": [], "atl": [], "tsb": [],
            "endurance_score": [], "speed_score": [],
            "building_baseline": False,
            "reason": reason,
        })

    # Athlete is the authenticated session user.
    # AC7: both dates are required; missing → invalid_date_range
    if not start_date or not end_date:
        return _empty_response("invalid_date_range")

    # AC7: parse and validate dates
    try:
        d_start = _date.fromisoformat(start_date)
        d_end = _date.fromisoformat(end_date)
    except ValueError:
        return _empty_response("invalid_date_range")

    if d_start > d_end:
        return _empty_response("invalid_date_range")

    # Athlete (user) is the authenticated session user.
    uid = current_user.id

    with Session(engine) as session:
        user_row = session.get(User, uid)
        if user_row is None:
            return _empty_response("athlete_not_found")

        # Fetch workouts with a warmup window so the EWMA can converge
        warmup_start = d_start - _timedelta(days=_CTL_TC * 2)
        workouts = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= warmup_start,
                Workout.workout_date <= d_end,
            )
            .order_by(Workout.workout_date)
            .all()
        )

        # Build the daily load series for fitness model input
        workout_dicts = [
            {
                "id": str(w.id),
                "date": str(w.workout_date),
                "tss": float(w.tss) if w.tss is not None else None,
            }
            for w in workouts
        ]
        load_series = _perf_daily_load_series(workout_dicts, str(warmup_start), str(d_end))
        if isinstance(load_series, dict):
            # Validation failure from daily_load_series
            return _empty_response("no_data_in_range")

        # Build classified run data for endurance/speed score computation
        run_workouts = [w for w in workouts if w.workout_type.lower() == "run"]

        prefs_row = (
            session.query(UserPreferences)
            .filter(UserPreferences.user_id == uid)
            .first()
        )
        prefs_dict: dict = {}
        if prefs_row is not None:
            prefs_dict = {
                "ftp_w": prefs_row.ftp_w,
                "threshold_hr": prefs_row.threshold_hr,
                "threshold_pace_seconds_per_km": prefs_row.threshold_pace_seconds_per_km,
            }

        zc = _make_zone_constants(preferences=prefs_dict)

        runs: list[dict] = []
        _run_ids = [w.id for w in run_workouts]
        _splits_by_wk = _splits_by_workout_map(session, _run_ids)
        for w in run_workouts:
            splits = _splits_by_wk.get(w.id, [])
            if not splits:
                continue

            classifications = _classify_laps(splits, prefs_dict)
            laps = []
            for split, clf in zip(splits, classifications):
                laps.append({
                    "band": clf.get("band"),
                    "avg_hr": float(split.avg_hr) if split.avg_hr is not None else None,
                    "avg_power": float(split.avg_power) if split.avg_power is not None else None,
                    "distance_km": float(split.distance_km) if split.distance_km is not None else None,
                    "duration_seconds": float(split.duration_seconds) if split.duration_seconds is not None else None,
                })

            runs.append({
                "run_id": str(w.id),
                "run_date": str(w.workout_date),
                "laps": laps,
                "decoupling_pct": None,
            })

    # Derive body modifier for this user so scores reflect power-to-weight state.
    from backend.services.body_modifier import get_body_modifier_for_user as _get_body_modifier
    _body_modifier = _get_body_modifier(uid)

    # Single source of truth for CTL/ATL/TSB: get_snapshot_series() — the
    # same snapshot-backed path the readiness card and the weekly coach
    # report read, so this chart can never disagree with them for the same
    # date. daily_load_series is still built above for the endurance/speed
    # score plumbing, which is unrelated to this bug.
    snapshot_series = get_snapshot_series(str(uid), d_start, d_end)

    # Delegate to the pure computation function
    result = compute_performance_chart(
        daily_load_series=load_series,
        runs=runs,
        preferences=prefs_dict if prefs_dict else {},
        zone_constants=zc,
        start_date=start_date,
        end_date=end_date,
        body_modifier=_body_modifier,
        snapshot_series=snapshot_series,
    )

    return JSONResponse(result)


@app.post("/api/performance/backfill")
def post_performance_backfill(user: User = Depends(resolve_user)):
    """Trigger the full performance backfill pipeline for the authenticated athlete.

    Delegated to the compute worker when WORKER_BASE_URL is configured.
    Returns 202 {"worker_delegated": true} when the worker accepts the job.
    Returns 503 when the worker is unreachable and ROUTE_BACKFILL_FALLBACK_TO_INPROCESS
    is not set to "1".

    When WORKER_BASE_URL is not set (local dev / no worker configured), falls back
    to the synchronous in-process pipeline and returns 200 with the summary dict.
    """
    uid = user.id
    if _worker_client.should_delegate():
        try:
            _worker_client.delegate_backfill(str(uid))
            return JSONResponse({"worker_delegated": True, "started": True}, status_code=202)
        except _worker_client.WorkerUnavailable as exc:
            if os.getenv("ROUTE_BACKFILL_FALLBACK_TO_INPROCESS", "0") != "1":
                raise HTTPException(
                    status_code=503,
                    detail=f"Compute worker unavailable — cannot run backfill: {exc}",
                )
            _logging.getLogger(__name__).warning(
                "Worker unavailable for backfill (user %s); falling back to in-process: %s",
                uid, exc,
            )
    with Session(engine) as session:
        result = _backfill_performance_for_athlete(uid, session)
    return JSONResponse(result)


def _trigger_performance_backfill_background(user_id) -> None:
    """Fire-and-forget: trigger the full performance backfill pipeline.

    Called after threshold saves so TSS and the duration curve are consistent
    with the new thresholds without blocking the HTTP response.  Errors are
    logged but do not propagate.

    When WORKER_BASE_URL is configured, delegates to the compute worker instead
    of spawning a daemon thread in the web process.  Falls back to a daemon
    thread only when the worker is not configured (WORKER_BASE_URL unset).
    """
    _backfill_log = _logging.getLogger(__name__)

    if _worker_client.should_delegate():
        try:
            _worker_client.delegate_backfill(str(user_id))
            return
        except _worker_client.WorkerUnavailable as _exc:
            _backfill_log.warning(
                "Worker unavailable for background backfill (user %s): %s — skipping (not falling back in-process)",
                user_id, _exc,
            )
            return

    def _run():
        try:
            from sqlalchemy.orm import Session as _Session
            with _Session(engine) as _db:
                _backfill_performance_for_athlete(user_id, _db)
        except Exception as _exc:
            _backfill_log.warning(
                "background performance backfill failed for user %s: %s",
                user_id, _exc, exc_info=True,
            )
        try:
            from sqlalchemy.orm import Session as _Session
            from backend.services.backfill_signals import backfill_signals_for_athlete as _backfill_signals
            with _Session(engine) as _db:
                _sig_result = _backfill_signals(user_id, _db)
            if _sig_result.get("reason") is not None:
                _backfill_log.error(
                    "background signal backfill commit failed for user %s: %s",
                    user_id, _sig_result["reason"],
                )
        except Exception as _exc:
            _backfill_log.error(
                "background signal backfill failed for user %s: %s",
                user_id, _exc, exc_info=True,
            )

    t = _threading.Thread(target=_run, daemon=True)
    t.start()


# ── Training Log endpoint ─────────────────────────────────────────────────────

def _week_key_and_bounds(date_obj):
    from datetime import timedelta
    dow = date_obj.weekday()  # 0=Mon
    mon = date_obj - timedelta(days=dow)
    sun = mon + timedelta(days=6)
    return str(mon), str(sun)


def _week_label(mon_key: str) -> str:
    from datetime import date as _d2, timedelta
    today = _today_bkk()
    this_mon = today - timedelta(days=today.weekday())
    mon = _d2.fromisoformat(mon_key)
    if mon == this_mon:
        return "This week"
    sun = mon + timedelta(days=6)
    return mon.strftime("%b %-d") + "–" + str(sun.day)


def _metric_has_data(m: DailyMetric) -> bool:
    return any(
        v is not None
        for v in (m.energy, m.mood, m.resting_hr, m.hrv, m.sleep_hours, m.sleep_quality, m.notes)
    )


def _pace(workout_type: str, duration_seconds, distance_km) -> float | None:
    """Return seconds-per-km pace for run/bike workouts; None otherwise.

    Accepts the editor's free-text type values ("Running", "Race") as well as
    the canonical sync values ("run", "bike").
    """
    t = (workout_type or "").lower().strip()
    if not (t in ("run", "running", "race") or t.startswith(("bike", "ride", "cycl"))):
        return None
    if duration_seconds is None or distance_km is None or float(distance_km) == 0:
        return None
    return round(duration_seconds / float(distance_km), 2)


def _workout_list_tss(w, splits, prefs) -> float | None:
    """Counted session TSS for training-log list/chart rollups (read path — no DB write)."""
    del splits  # counted TSS uses stored dual-method values, not live recompute
    val = _session_tss(w, prefs=prefs or None).get("tss")
    return float(val) if val is not None else None


@app.get("/api/training-log")
@_query_logged("/api/training-log")
def get_training_log(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    types: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    include_rest: bool = Query(default=False),
    include_load_context: bool = Query(default=False),
    include_plan: bool = Query(default=False),
    canonical_week_totals: bool = Query(default=False),
    include_skipped: bool = Query(default=False),
    user: User = Depends(resolve_user),
):
    from datetime import timedelta
    today = _today_bkk()

    uid = user.id
    snap_ctl = snap_atl = snap_tsb = None

    from_d = today - timedelta(days=29) if from_date is None else None
    if from_date is not None:
        try:
            from_d = _date.fromisoformat(from_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid from date; use YYYY-MM-DD")

    to_d = today if to_date is None else None
    if to_date is not None:
        try:
            to_d = _date.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid to date; use YYYY-MM-DD")

    with Session(engine) as session:
        q = session.query(Workout).filter(
            Workout.workout_date >= from_d,
            Workout.workout_date <= to_d,
            Workout.user_id == uid,
        )
        if types and types != "all":
            type_list = [t.strip().lower() for t in types.split(",") if t.strip()]
            q = q.filter(func.lower(Workout.workout_type).in_(type_list))
        if search:
            like = f"%{search}%"
            q = q.filter(or_(Workout.name.ilike(like), Workout.remarks.ilike(like)))
        workouts = q.order_by(Workout.workout_date.desc(), Workout.created_at.desc()).all()

        workout_dates = {str(w.workout_date) for w in workouts}

        rest_entries: list = []
        if include_rest and (not types or types == "all") and not search:
            mq = session.query(DailyMetric).filter(
                DailyMetric.metric_date >= from_d,
                DailyMetric.metric_date <= to_d,
                DailyMetric.user_id == uid,
            )
            metrics = mq.all()
            for m in metrics:
                if str(m.metric_date) not in workout_dates and _metric_has_data(m):
                    rest_entries.append({
                        "date": str(m.metric_date),
                        "type": "rest",
                        "sleep_hours": float(m.sleep_hours) if m.sleep_hours is not None else None,
                        "energy": m.energy,
                        "mood": m.mood,
                        "resting_hr": m.resting_hr,
                        "metrics": {
                            "energy": m.energy,
                            "mood": m.mood,
                            "sleep_quality": m.sleep_quality,
                            "sleep_hours": float(m.sleep_hours) if m.sleep_hours is not None else None,
                            "resting_hr": m.resting_hr,
                            "hrv": m.hrv,
                            "notes": m.notes,
                        },
                    })

        total_workout_days = 0
        today_snap = None
        if include_load_context:
            total_workout_days = (
                session.query(Workout.workout_date)
                .filter(Workout.user_id == uid)
                .distinct()
                .count()
            )
            if total_workout_days >= 7:
                today_snap = session.query(TrainingLoadSnapshot).filter(
                    TrainingLoadSnapshot.user_id == uid,
                    TrainingLoadSnapshot.snapshot_date == today,
                ).first()

        rollup_by_week: dict = {}
        splits_by_workout: dict = {}
        run_ids = [w.id for w in workouts if "run" in (w.workout_type or "").lower()]
        if run_ids:
            for sp in (
                session.query(WorkoutSplit)
                .filter(WorkoutSplit.workout_id.in_(run_ids))
                .order_by(WorkoutSplit.split_index)
            ):
                splits_by_workout.setdefault(sp.workout_id, []).append(sp)
        list_prefs = (
            session.query(UserPreferences).filter(UserPreferences.user_id == uid).first()
        )

        exercise_counts: dict = {}
        wids = [w.id for w in workouts]
        if wids:
            for row in (
                session.query(WorkoutExercise.workout_id, func.count(WorkoutExercise.id))
                .filter(WorkoutExercise.workout_id.in_(wids))
                .group_by(WorkoutExercise.workout_id)
            ):
                exercise_counts[row[0]] = int(row[1])

        # #2121: grouped sets summary for strength rows ("3×8 · 4×10").
        sets_summaries: dict = {}
        if exercise_counts:
            groups: dict = {}
            for ex in (
                session.query(WorkoutExercise)
                .filter(WorkoutExercise.workout_id.in_(list(exercise_counts)))
            ):
                if ex.sets and ex.reps:
                    g = groups.setdefault(ex.workout_id, {})
                    key = f"{int(ex.sets)}×{int(ex.reps)}"
                    g[key] = g.get(key, 0) + 1
            for wid_, g in groups.items():
                sets_summaries[wid_] = " · ".join(
                    k if n == 1 else f"{k} (×{n})" for k, n in g.items()
                )

        plan_matches = _plan_match_map(session, wids) if wids else {}

        if today_snap is not None:
            snap_ctl = round(today_snap.ctl, 1)
            snap_atl = round(today_snap.atl, 1)
            snap_tsb = round(today_snap.tsb, 1)

        workout_entries = [
            {
                "date": str(w.workout_date),
                "type": w.workout_type,
                "run_subtype": w.run_subtype,
                "id": str(w.id),
                "title": w.name,
                "duration_seconds": w.duration_seconds,
                "duration_minutes": round(w.duration_seconds / 60, 2) if w.duration_seconds is not None else None,
                "distance_km": float(w.distance_km) if w.distance_km is not None else None,
                "avg_hr": w.avg_hr,
                "elevation_m": w.elevation_m,
                "average_pace_seconds_per_km": _pace(w.workout_type, w.duration_seconds, w.distance_km),
                "tss": _workout_list_tss(
                    w, splits_by_workout.get(w.id, []), list_prefs
                ),
                "source": w.source or w.tss_source or "manual",
                "strava_activity_url": w.strava_activity_url,  # issue #530: list/detail source parity
                "is_stryd_synced": w.stryd_activity_pk is not None,
                "has_strava": "strava" in (w.source or "") or w.strava_activity_pk is not None,
                "has_stryd": "stryd" in (w.source or "") or w.stryd_activity_pk is not None,
                "notes": w.remarks or "",
                "feeling": w.feeling,
                "session_effort": w.session_effort if isinstance(getattr(w, "session_effort", None), int) else None,
                "weight_context": w.remarks,
                "plan_match": plan_matches.get(str(w.id)),
                "speed_signal": w.speed_signal,
                "speed_signal_basis": w.speed_signal_basis,
                "exercise_count": exercise_counts.get(w.id, 0),
                "sets_summary": sets_summaries.get(w.id),
                "start_time": w.start_time.isoformat() if w.start_time else None,
                "avg_power": w.avg_power,
            }
            for w in workouts
        ]

        if include_plan:
            missed_rows = (
                session.query(PlannedSession)
                .filter(
                    PlannedSession.status != "draft",
                    PlannedSession.user_id == uid,
                    PlannedSession.planned_date >= from_d,
                    PlannedSession.planned_date <= to_d,
                    PlannedSession.matched_workout_id.is_(None),
                )
                .all()
            )
            for p in missed_rows:
                _is_skipped = (p.status or "") == "skipped"
                if not _is_skipped and not _is_missed_planned(p, today):
                    continue
                if search:
                    term = search.lower()
                    hay = ((p.name or "") + " " + (p.notes or "")).lower()
                    if term not in hay:
                        continue
                planned_tss = None if _is_skipped else _planned_tss_estimate(session, p)
                planned_duration = None
                try:
                    from backend.services.training_load import _planned_duration_minutes as _pdm
                    mins = _pdm(p.session_type, p.structure)
                    if mins:
                        planned_duration = int(round(float(mins) * 60))
                except Exception:
                    planned_duration = None
                workout_entries.append(
                    {
                        "date": str(p.planned_date),
                        "type": p.session_type,
                        "run_subtype": None,
                        "id": f"plan:{p.id}",
                        "title": p.name or p.session_type.title(),
                        "duration_seconds": planned_duration,
                        "duration_minutes": round(planned_duration / 60, 2) if planned_duration else None,
                        "distance_km": None,
                        "avg_hr": None,
                        "elevation_m": None,
                        "average_pace_seconds_per_km": None,
                        "tss": planned_tss,
                        "source": _planned_source(p.session_type),
                        "strava_activity_url": None,
                        "is_stryd_synced": False,
                        "has_strava": False,
                        "has_stryd": False,
                        "notes": p.notes or "",
                        "feeling": None,
                        "weight_context": None,
                        # #2081: a skipped session never carries a Matched chip.
                        "plan_match": None if _is_skipped else {
                            "planned_id": str(p.id),
                            "planned_name": p.name,
                            "planned_tss": planned_tss,
                            "source": _planned_source(p.session_type),
                        },
                        "planned_id": str(p.id),
                        "speed_signal": None,
                        "speed_signal_basis": None,
                        "exercise_count": 0,
                        "start_time": None,
                        "avg_power": None,
                        "row_kind": "skipped_plan" if _is_skipped else "missed_plan",
                        "skip_reason": p.skip_reason if _is_skipped else None,
                        "skip_label": _skip_label(p.skip_reason) if _is_skipped else None,
                        "planned_status": _planned_item_status(p, today),
                        "planned_structure": p.structure,
                    }
                )

        if canonical_week_totals:
            from backend.services.weekly_rollup import bangkok_week_start
            from backend.services.week_view import week_views as _week_views
            from backend.services.week_view import week_views as _week_views

            for r in _week_views(
                str(uid),
                bangkok_week_start(from_d),
                bangkok_week_start(to_d),
                session=session,
                today=today,
            ):
                rollup_by_week[r["week_start"]] = r

    all_entries = workout_entries + rest_entries
    all_entries.sort(key=lambda e: e["date"], reverse=True)

    weeks_map: dict = {}
    week_order: list = []

    for entry in all_entries:
        d_obj = _date.fromisoformat(entry["date"])
        mon_key, sun_key = _week_key_and_bounds(d_obj)
        if mon_key not in weeks_map:
            weeks_map[mon_key] = {
                "week_start": mon_key,
                "week_end": sun_key,
                "label": _week_label(mon_key),
                "entries": [],
                "workouts": [],
                "skipped": [],
            }
            week_order.append(mon_key)
        if entry.get("row_kind") == "skipped_plan":
            # #2081: hidden from entries by default; listed apart for the
            # "N skipped" header link (or merged back with include_skipped).
            weeks_map[mon_key]["skipped"].append(entry)
            if not include_skipped:
                continue
        weeks_map[mon_key]["entries"].append(entry)
        if entry["type"] != "rest":
            weeks_map[mon_key]["workouts"].append(entry)

    week_order.sort(reverse=True)

    weeks = []
    for key in week_order:
        wk = weeks_map[key]
        ws = wk["workouts"]
        week_row = {
            "week_start": wk["week_start"],
            "week_end": wk["week_end"],
            "label": wk["label"],
            "entries": wk["entries"],
            "workouts": ws,
            "skipped": wk["skipped"],
            "skipped_count": len(wk["skipped"]),
            "summary": {
                "workout_count": len(ws),
                "total_distance_km": sum((w.get("distance_km") or 0) for w in ws),
                "total_tss": sum((w.get("tss") or 0) for w in ws),
                "total_time_minutes": sum((w.get("duration_minutes") or 0) for w in ws),
            },
        }
        if canonical_week_totals:
            rollup = rollup_by_week.get(key)
            if rollup is None:
                rollup = {}
            week_row["rollup"] = rollup
            week_row["summary"] = {
                "workout_count": rollup.get("session_count", len(ws)),
                "total_distance_km": rollup.get("distance_km", 0),
                "total_tss": rollup.get("tss_total", 0),
                "total_time_minutes": round((rollup.get("hours") or 0) * 60, 1),
                "planned_tss": rollup.get("planned_tss"),
                "target_tss": rollup.get("target_tss"),
            }
        weeks.append(week_row)

    response: dict = {"weeks": weeks}
    if include_load_context:
        load_context = None
        if total_workout_days >= 7:
            if snap_ctl is not None:
                lc_ctl = snap_ctl
                lc_atl = snap_atl
                lc_tsb = snap_tsb
            else:
                _load = current_load(str(uid), as_of=today)
                lc_ctl = round(_load["ctl"], 1)
                lc_atl = round(_load["atl"], 1)
                lc_tsb = round(_load["tsb"], 1)
            load_context = {
                "ctl": lc_ctl,
                "atl": lc_atl,
                "tsb": lc_tsb,
                "interpretation": _load_interpretation(lc_ctl, lc_atl, lc_tsb),
                "as_of": today.isoformat(),
            }
        response["load_context"] = load_context

    return JSONResponse(response)


# ── Personal records endpoints ────────────────────────────────────────────────

VALID_TRACK_TYPES = {"time", "weight"}

CANONICAL_TRACKS = [
    {"track_key": "half_marathon", "track_name": "Half Marathon", "track_type": "time", "category": "running"},
    {"track_key": "10k", "track_name": "10K", "track_type": "time", "category": "running"},
    {"track_key": "5k", "track_name": "5K", "track_type": "time", "category": "running"},
    {"track_key": "marathon", "track_name": "Marathon", "track_type": "time", "category": "running"},
    {"track_key": "squat_1rm", "track_name": "Squat 1RM", "track_type": "weight", "category": "strength"},
    {"track_key": "deadlift_1rm", "track_name": "Deadlift 1RM", "track_type": "weight", "category": "strength"},
    {"track_key": "bench_1rm", "track_name": "Bench Press 1RM", "track_type": "weight", "category": "strength"},
    {"track_key": "ohp_1rm", "track_name": "Overhead Press 1RM", "track_type": "weight", "category": "strength"},
]
_CANONICAL_TRACK_MAP = {t["track_key"]: t for t in CANONICAL_TRACKS}


def _format_time_seconds(seconds: float) -> str:
    total = int(abs(seconds))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _improvement_time(current_seconds: float, prev_seconds: float) -> dict:
    delta = current_seconds - prev_seconds  # positive = slower, negative = faster
    sign = "+" if delta >= 0 else "−"
    return {"seconds": delta, "formatted": f"{sign}{_format_time_seconds(delta)}"}


def _improvement_weight(current_kg: float, prev_kg: float) -> dict:
    delta = current_kg - prev_kg
    sign = "+" if delta >= 0 else "−"
    abs_delta = abs(delta)
    formatted_val = int(abs_delta) if abs_delta == int(abs_delta) else abs_delta
    return {"kg": delta, "formatted": f"{sign}{formatted_val} kg"}


def _format_value(value: float, track_type: str) -> str:
    if track_type == "time":
        return _format_time_seconds(value)
    abs_v = abs(value)
    formatted_val = int(abs_v) if abs_v == int(abs_v) else abs_v
    return f"{formatted_val} kg"


class PersonalRecordIn(BaseModel):
    user_id: str
    track_key: str
    track_name: str
    track_type: str
    value_numeric: float
    achieved_on: str  # YYYY-MM-DD
    source: Optional[str] = None


class PersonalRecordPatch(BaseModel):
    track_key: Optional[str] = None
    track_name: Optional[str] = None
    track_type: Optional[str] = None
    value_numeric: Optional[float] = None
    achieved_on: Optional[str] = None
    source: Optional[str] = None


def _pr_dict(pr: PersonalRecord) -> dict:
    return {
        "id": str(pr.id),
        "user_id": str(pr.user_id),
        "track_key": pr.track_key,
        "track_name": pr.track_name,
        "track_type": pr.track_type,
        "value_numeric": float(pr.value_numeric),
        "achieved_on": str(pr.achieved_on),
        "source": pr.source,
        "created_at": pr.created_at.isoformat() if pr.created_at else None,
        "updated_at": pr.updated_at.isoformat() if pr.updated_at else None,
    }


@app.get("/api/personal-records")
def list_personal_records(user: User = Depends(resolve_user)):
    with Session(engine) as session:
        rows = (
            session.query(PersonalRecord)
            .filter(PersonalRecord.user_id == user.id)
            .order_by(PersonalRecord.achieved_on.desc())
            .all()
        )
        return JSONResponse([_pr_dict(r) for r in rows])


@app.post("/api/personal-records", status_code=201)
def create_personal_record(body: PersonalRecordIn, current_user: User = Depends(resolve_user)):
    uid = current_user.id
    if body.track_type not in VALID_TRACK_TYPES:
        raise HTTPException(status_code=422, detail="track_type must be 'time' or 'weight'")
    if body.value_numeric <= 0:
        raise HTTPException(status_code=422, detail="value_numeric must be > 0")
    try:
        achieved = _date.fromisoformat(body.achieved_on)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid achieved_on; use YYYY-MM-DD")
    if achieved > _today_bkk():
        raise HTTPException(status_code=422, detail="achieved_on cannot be in the future")
    with Session(engine) as session:
        user = session.get(User, uid)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        pr = PersonalRecord(
            user_id=uid,
            track_key=body.track_key.strip(),
            track_name=body.track_name.strip(),
            track_type=body.track_type,
            value_numeric=body.value_numeric,
            achieved_on=achieved,
            source=body.source,
        )
        session.add(pr)
        session.commit()
        session.refresh(pr)
        return JSONResponse(status_code=201, content=_pr_dict(pr))


@app.patch("/api/personal-records/{record_id}")
def patch_personal_record(record_id: str, body: PersonalRecordPatch, current_user: User = Depends(resolve_user)):
    try:
        rid = _uuid.UUID(record_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid record_id")
    with Session(engine) as session:
        pr = session.get(PersonalRecord, rid)
        if pr is None or pr.user_id != current_user.id:
            raise HTTPException(status_code=404, detail="Personal record not found")
        if body.track_type is not None:
            if body.track_type not in VALID_TRACK_TYPES:
                raise HTTPException(status_code=422, detail="track_type must be 'time' or 'weight'")
            pr.track_type = body.track_type
        if body.value_numeric is not None:
            if body.value_numeric <= 0:
                raise HTTPException(status_code=422, detail="value_numeric must be > 0")
            pr.value_numeric = body.value_numeric
        if body.achieved_on is not None:
            try:
                achieved = _date.fromisoformat(body.achieved_on)
            except ValueError:
                raise HTTPException(status_code=422, detail="Invalid achieved_on; use YYYY-MM-DD")
            if achieved > _today_bkk():
                raise HTTPException(status_code=422, detail="achieved_on cannot be in the future")
            pr.achieved_on = achieved
        if body.track_key is not None:
            pr.track_key = body.track_key.strip()
        if body.track_name is not None:
            pr.track_name = body.track_name.strip()
        if "source" in body.model_fields_set:
            pr.source = body.source
        pr.updated_at = func.now()
        session.commit()
        session.refresh(pr)
        return JSONResponse(_pr_dict(pr))


@app.delete("/api/personal-records/{record_id}", status_code=204)
def delete_personal_record(record_id: str, current_user: User = Depends(resolve_user)):
    try:
        rid = _uuid.UUID(record_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid record_id")
    with Session(engine) as session:
        pr = session.get(PersonalRecord, rid)
        if pr is None or pr.user_id != current_user.id:
            raise HTTPException(status_code=404, detail="Personal record not found")
        session.delete(pr)
        session.commit()
    return Response(status_code=204)


# ── Personal Records — Tracks / History / Bulk (issue #359) ──────────────────

@app.get("/api/personal-records/tracks")
def list_personal_record_tracks(current_user: User = Depends(resolve_user)):
    return JSONResponse({"tracks": CANONICAL_TRACKS})


class _BulkRecordItem(BaseModel):
    track_key: str
    value_numeric: float
    achieved_on: str  # YYYY-MM-DD
    source: Optional[str] = None


class _BulkInsertIn(BaseModel):
    user_id: str
    records: list[_BulkRecordItem]


@app.get("/api/personal-records/history")
def personal_record_history(track_key: str, current_user: User = Depends(resolve_user)):
    uid = current_user.id
    with Session(engine) as session:
        rows = (
            session.query(PersonalRecord)
            .filter(
                PersonalRecord.user_id == uid,
                PersonalRecord.track_key == track_key,
            )
            .order_by(PersonalRecord.achieved_on.desc())
            .all()
        )
        if not rows:
            return JSONResponse({"track_key": track_key, "history": []})

        track_type = rows[0].track_type

        history = []
        for i, pr in enumerate(rows):
            if i == 0:
                improvement = None
            else:
                prev = rows[i - 1]  # newer record (DESC order)
                cur_val = float(pr.value_numeric)
                prev_val = float(prev.value_numeric)
                if track_type == "time":
                    improvement = _improvement_time(cur_val, prev_val)
                else:
                    improvement = _improvement_weight(cur_val, prev_val)

            history.append({
                "id": str(pr.id),
                "value_numeric": float(pr.value_numeric),
                "value_formatted": _format_value(float(pr.value_numeric), track_type),
                "achieved_on": str(pr.achieved_on),
                "source": pr.source,
                "improvement_from_prev": improvement,
            })

        return JSONResponse({"track_key": track_key, "history": history})


@app.post("/api/personal-records/bulk", status_code=201)
def bulk_create_personal_records(body: _BulkInsertIn, current_user: User = Depends(resolve_user)):
    uid = current_user.id
    if not body.records:
        raise HTTPException(status_code=422, detail="records must contain at least 1 item")

    errors = []
    validated = []
    for idx, item in enumerate(body.records):
        rec_errors = []
        if item.value_numeric <= 0:
            rec_errors.append("value_numeric must be > 0")
        try:
            achieved = _date.fromisoformat(item.achieved_on)
        except ValueError:
            rec_errors.append("Invalid achieved_on; use YYYY-MM-DD")
            achieved = None
        if achieved and achieved > _today_bkk():
            rec_errors.append("achieved_on cannot be in the future")
        if not item.track_key or not item.track_key.strip():
            rec_errors.append("track_key is required")
        if rec_errors:
            errors.append({"index": idx, "track_key": item.track_key, "errors": rec_errors})
        else:
            track_info = _CANONICAL_TRACK_MAP.get(item.track_key.strip())
            track_type = track_info["track_type"] if track_info else "weight"
            track_name = track_info["track_name"] if track_info else item.track_key.strip()
            validated.append((item, achieved, track_type, track_name))

    if errors:
        raise HTTPException(status_code=422, detail={"message": "Validation failed", "errors": errors})

    with Session(engine) as session:
        user = session.get(User, uid)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        created_ids = []
        for item, achieved, track_type, track_name in validated:
            pr = PersonalRecord(
                user_id=uid,
                track_key=item.track_key.strip(),
                track_name=track_name,
                track_type=track_type,
                value_numeric=item.value_numeric,
                achieved_on=achieved,
                source=item.source,
            )
            session.add(pr)
            session.flush()
            created_ids.append(str(pr.id))
        session.commit()

    return JSONResponse(status_code=201, content={"created": len(created_ids), "ids": created_ids})


# ── Strava OAuth ──────────────────────────────────────────────────────────────

_VALID_STRAVA_SCOPES = {"read", "activity:read", "activity:read_all"}
_STRAVA_AUTH_URL = "https://www.strava.com/oauth/authorize"
_STATE_TOKEN_MAX_AGE = 600  # 10 minutes


def _make_strava_state_token(user_id: str, secret: str) -> str:
    """Return a signed state token encoding {user_id, ts, nonce}."""
    payload = {"user_id": user_id, "ts": int(time.time()), "nonce": _secrets.token_hex(8)}
    payload_b64 = _base64.urlsafe_b64encode(_json.dumps(payload).encode()).rstrip(b"=").decode()
    sig = _hmac.new(secret.encode(), payload_b64.encode(), _hashlib.sha256).digest()
    sig_b64 = _base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{payload_b64}.{sig_b64}"


def _verify_strava_state_token(token: str, secret: str, max_age: int = _STATE_TOKEN_MAX_AGE) -> dict:
    """Decode and verify a state token. Raises ValueError on bad signature or expiry."""
    parts = token.split(".", 1)
    if len(parts) != 2:
        raise ValueError("Invalid token format")
    payload_b64, sig_b64 = parts
    expected_sig = _hmac.new(secret.encode(), payload_b64.encode(), _hashlib.sha256).digest()
    expected_b64 = _base64.urlsafe_b64encode(expected_sig).rstrip(b"=").decode()
    if not _hmac.compare_digest(sig_b64, expected_b64):
        raise ValueError("Invalid signature")
    pad = (4 - len(payload_b64) % 4) % 4
    payload = _json.loads(_base64.urlsafe_b64decode(payload_b64 + "=" * pad))
    if time.time() - payload["ts"] > max_age:
        raise ValueError("Token expired")
    return payload


@app.get("/api/strava/connect")
def strava_connect(scope: str = Query(default="activity:read_all"), user: User = Depends(resolve_user)):
    """Initiate Strava OAuth flow for the authenticated user."""
    if scope not in _VALID_STRAVA_SCOPES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid scope '{scope}'. Must be one of: read, activity:read, activity:read_all",
        )

    client_id = os.getenv("STRAVA_CLIENT_ID")
    if not client_id:
        raise HTTPException(status_code=500, detail="STRAVA_CLIENT_ID is not configured")

    if not os.getenv("STRAVA_CLIENT_SECRET"):
        raise HTTPException(status_code=500, detail="STRAVA_CLIENT_SECRET is not configured")

    state_secret = os.getenv("STRAVA_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="STRAVA_STATE_SECRET is not configured")

    redirect_uri = os.getenv("STRAVA_REDIRECT_URI", "http://localhost:9001/api/strava/callback")

    user_id = str(user.id)

    state = _make_strava_state_token(user_id, state_secret)
    authorize_url = _STRAVA_AUTH_URL + "?" + _urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "approval_prompt": "auto",
        "scope": scope,
        "state": state,
    })
    return JSONResponse({"authorize_url": authorize_url})


def _exchange_strava_code(code: str, client_id: str, client_secret: str) -> dict:
    """POST to Strava token endpoint and return parsed JSON. Raises HTTP 502 on Strava 4xx."""
    data = _urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
    }).encode()
    req = _urllib_request.Request("https://www.strava.com/oauth/token", data=data, method="POST")
    try:
        with _urllib_request.urlopen(req) as resp:
            return _json.loads(resp.read())
    except _urllib_error.HTTPError as exc:
        if 400 <= exc.code < 500:
            raise HTTPException(status_code=502, detail="Strava token exchange failed, please try again")
        raise


def _upsert_strava_token(
    user_id: str,
    athlete_id: int,
    access_token: str,
    refresh_token: str,
    expires_at: _datetime,
    scope: Optional[str],
    athlete_data: dict,
) -> None:
    from backend.services.crypto import encrypt_oauth_token as _enc_oauth  # noqa: E402
    now = _datetime.now(tz=_timezone.utc)
    enc_at = _enc_oauth(access_token)
    enc_rt = _enc_oauth(refresh_token)
    with Session(engine) as session:
        stmt = (
            _pg_insert(StravaToken)
            .values(
                user_id=user_id,
                athlete_id=athlete_id,
                access_token_encrypted=enc_at,
                refresh_token_encrypted=enc_rt,
                expires_at=expires_at,
                scope=scope,
                athlete_data=athlete_data,
            )
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "athlete_id": athlete_id,
                    "access_token_encrypted": enc_at,
                    "refresh_token_encrypted": enc_rt,
                    "expires_at": expires_at,
                    "scope": scope,
                    "athlete_data": athlete_data,
                    "updated_at": now,
                },
            )
        )
        session.execute(stmt)
        session.commit()


_STRAVA_CALLBACK_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Strava connected</title></head>
<body>
<script>
window.location.replace('/settings?strava=connected#integrations');
</script>
<p>Strava connected — <a href="/settings?strava=connected#integrations">return to Settings</a>.</p>
</body>
</html>"""

_STRAVA_CALLBACK_ERROR_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Strava connection failed</title></head>
<body>
<script>
window.location.replace('/settings?strava=error#integrations');
</script>
<p>Connection failed — <a href="/settings?strava=error#integrations">return to Settings</a>.</p>
</body>
</html>"""


@app.get("/api/strava/callback")
def strava_callback(
    code: str = Query(...),
    scope: str = Query(default=""),
    state: str = Query(...),
):
    state_secret = os.getenv("STRAVA_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="STRAVA_STATE_SECRET is not configured")

    try:
        payload = _verify_strava_state_token(state, state_secret)
    except ValueError:
        return Response(content=_STRAVA_CALLBACK_ERROR_HTML, media_type="text/html", status_code=400)

    user_id = payload["user_id"]
    client_id = os.getenv("STRAVA_CLIENT_ID")
    client_secret = os.getenv("STRAVA_CLIENT_SECRET")

    token_resp = _exchange_strava_code(code, client_id, client_secret)

    access_token = token_resp["access_token"]
    refresh_token = token_resp["refresh_token"]
    expires_at = _datetime.fromtimestamp(token_resp["expires_at"], tz=_timezone.utc)
    athlete = token_resp.get("athlete", {})
    athlete_id = athlete.get("id", 0)

    _upsert_strava_token(
        user_id=user_id,
        athlete_id=athlete_id,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        scope=scope or None,
        athlete_data=athlete,
    )

    return Response(content=_STRAVA_CALLBACK_HTML, media_type="text/html")


# ── Stryd ──────────────────────────────────────────────────────────────────────

from backend.services.stryd import (  # noqa: E402
    StrydAuthError,
    StrydUnavailable,
    _call_stryd_signin as _stryd_signin,
    _expiry_from_signin,
    mark_stryd_auth_failed,
    refresh_stryd_session_if_needed,
)
from backend.services.crypto import encrypt_value as _encrypt_value, decrypt_oauth_token as _decrypt_oauth_token  # noqa: E402
from backend.services.strava import refresh_token_if_needed  # noqa: E402


class _StrydConnectIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1)


def _upsert_stryd_credentials(
    user_id: str,
    stryd_email: str,
    password_encrypted: str,
    session_token: str,
    session_token_expires_at: _datetime,
    athlete_id: str | None,
) -> None:
    now = _datetime.now(tz=_timezone.utc)
    with Session(engine) as db_session:
        stmt = (
            _pg_insert(StrydCredentials)
            .values(
                user_id=user_id,
                stryd_email=stryd_email,
                stryd_password_encrypted=password_encrypted,
                session_token=session_token,
                session_token_expires_at=session_token_expires_at,
                athlete_id=athlete_id,
                auth_failed_at=None,
            )
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={
                    "stryd_email": stryd_email,
                    "stryd_password_encrypted": password_encrypted,
                    "session_token": session_token,
                    "session_token_expires_at": session_token_expires_at,
                    "athlete_id": athlete_id,
                    "auth_failed_at": None,
                    "updated_at": now,
                },
            )
        )
        db_session.execute(stmt)
        db_session.commit()


@app.post("/api/stryd/connect")
def stryd_connect(body: _StrydConnectIn, user: User = Depends(resolve_user)):
    """Authenticate against Stryd, encrypt and store credentials, return connection status."""
    try:
        resp = _stryd_signin(body.email, body.password)
    except StrydAuthError as exc:
        raise HTTPException(status_code=401, detail=exc.detail)
    except StrydUnavailable as exc:
        raise HTTPException(status_code=502, detail=exc.detail)

    password_encrypted = _encrypt_value(body.password)
    now = _datetime.now(tz=_timezone.utc)
    session_token = str(resp.get("token") or resp.get("session_token") or "")
    session_token_expires_at = _expiry_from_signin(resp, session_token, now)
    # Stryd athlete id is a UUID string (not numeric) — store as-is, no int cast.
    athlete_id = resp.get("id") or resp.get("athlete_id") or None
    athlete_id = str(athlete_id) if athlete_id is not None else None
    user_id = str(user.id)

    _upsert_stryd_credentials(
        user_id=user_id,
        stryd_email=body.email,
        password_encrypted=password_encrypted,
        session_token=session_token,
        session_token_expires_at=session_token_expires_at,
        athlete_id=athlete_id,
    )

    return JSONResponse({
        "connected": True,
        "athlete_id": athlete_id,
        "stryd_user_email": body.email,
    })


# ── Strava / Stryd status and disconnect endpoints ────────────────────────────

def _get_default_user_id() -> str:
    """Return user_id for the default (first by name) user, or raise 500 if none."""
    with Session(engine) as session:
        user = session.query(User).order_by(User.name).first()
        if user is None:
            raise HTTPException(status_code=500, detail="No users found in database")
        return str(user.id)


@app.get("/api/strava/status")
def strava_status(user: User = Depends(resolve_user)):
    """Return Strava connection status; refresh token if near expiry."""
    _null_response = {
        "connected": False,
        "athlete_name": None,
        "athlete_id": None,
        "profile": None,
        "scope": None,
        "expires_at": None,
    }
    user_id = str(user.id)

    with Session(engine) as session:
        token_row = session.query(StravaToken).filter(StravaToken.user_id == user_id).first()
        if token_row is None:
            return JSONResponse(_null_response)
        scope = token_row.scope
        expires_at = token_row.expires_at
        athlete_data = token_row.athlete_data or {}
        athlete_id = token_row.athlete_id

    athlete_name = None
    first = athlete_data.get("firstname") or ""
    last = athlete_data.get("lastname") or ""
    full = (first + " " + last).strip()
    if full:
        athlete_name = full
    # Strava athlete profile avatar (medium); used for the debug/identity row.
    profile = athlete_data.get("profile_medium") or athlete_data.get("profile") or None

    try:
        refresh_token_if_needed(user_id)
    except Exception:
        return JSONResponse(_null_response)

    with Session(engine) as session:
        token_row = session.query(StravaToken).filter(StravaToken.user_id == user_id).first()
        if token_row is None:
            return JSONResponse(_null_response)
        expires_at = token_row.expires_at

    return JSONResponse({
        "connected": True,
        "athlete_name": athlete_name,
        "athlete_id": athlete_id,
        "profile": profile,
        "scope": scope,
        "expires_at": expires_at.isoformat() if expires_at else None,
    })


@app.delete("/api/strava/disconnect")
def strava_disconnect(user: User = Depends(resolve_user)):
    """Delete Strava token row and optionally deauthorize with Strava API."""
    user_id = str(user.id)

    with Session(engine) as session:
        token_row = session.query(StravaToken).filter(StravaToken.user_id == user_id).first()
        if token_row is not None:
            access_token = _decrypt_oauth_token(token_row.access_token_encrypted)
            session.delete(token_row)
            session.commit()

            try:
                deauth_data = _urlencode({"access_token": access_token}).encode()
                deauth_req = _urllib_request.Request(
                    "https://www.strava.com/oauth/deauthorize",
                    data=deauth_data,
                    method="POST",
                )
                _urllib_request.urlopen(deauth_req)
            except Exception:
                pass

    return JSONResponse({"disconnected": True})


@app.get("/api/stryd/status")
def stryd_status(user: User = Depends(resolve_user)):
    """Return Stryd connection status; refresh session if near expiry (never deletes credentials)."""
    _null_response = {
        "connected": False,
        "status": None,
        "sync_state": "failed",
        "status_reason": "Not connected",
        "athlete_id": None,
        "stryd_email": None,
        "session_expires_at": None,
        "auth_failed_at": None,
    }
    user_id = str(user.id)

    with Session(engine) as session:
        cred = session.query(StrydCredentials).filter(StrydCredentials.user_id == user_id).first()
        if cred is None:
            return JSONResponse(_null_response)
        athlete_id = cred.athlete_id
        stryd_email = cred.stryd_email
        session_expires_at = cred.session_token_expires_at
        auth_failed_at = cred.auth_failed_at

    from backend.services.stryd_sync import probe_cached_token
    from backend.services.sync_provider_status import stryd_state

    unreachable = False
    reauth = False
    if auth_failed_at is not None:
        # Try the cached token once before saying reauth_required; success clears the flag.
        try:
            probe_cached_token(user_id)
        except StrydAuthError:
            # No usable cached token: attempt a full sign-in with the stored password.
            try:
                refresh_stryd_session_if_needed(user_id, force=True)
            except StrydAuthError:
                mark_stryd_auth_failed(user_id)
                reauth = True
            except Exception:
                unreachable = True
        except Exception:
            unreachable = True
    else:
        try:
            refresh_stryd_session_if_needed(user_id)
        except StrydAuthError:
            mark_stryd_auth_failed(user_id)
            reauth = True
        except Exception:
            unreachable = True

    with Session(engine) as session:
        cred = session.query(StrydCredentials).filter(StrydCredentials.user_id == user_id).first()
        if cred is not None:
            auth_failed_at = cred.auth_failed_at
            session_expires_at = cred.session_token_expires_at
            athlete_id = cred.athlete_id

    state = stryd_state(
        connected=True,
        auth_failed=reauth,
        token_usable=False,
        unreachable=unreachable,
        last_success_at=_datetime.now(_timezone.utc).isoformat(),
    )
    status = {"reauth": "reauth_required", "unreachable": "unreachable"}.get(state, "ok")

    sync_state = {"reauth": "needs_signin", "unreachable": "failed"}.get(state, "ok")
    return JSONResponse({
        "connected": True,
        "status": status,
        "sync_state": sync_state,
        "status_reason": (
            "Sign in again" if sync_state == "needs_signin"
            else "Stryd is unreachable" if sync_state == "failed" else None
        ),
        "athlete_id": athlete_id,
        "stryd_email": stryd_email,
        "session_expires_at": session_expires_at.isoformat() if session_expires_at else None,
        "auth_failed_at": auth_failed_at.isoformat() if auth_failed_at else None,
    })


@app.delete("/api/stryd/disconnect")
def stryd_disconnect(user: User = Depends(resolve_user)):
    """Delete Stryd credentials row."""
    user_id = str(user.id)

    with Session(engine) as session:
        cred = session.query(StrydCredentials).filter(StrydCredentials.user_id == user_id).first()
        if cred is not None:
            session.delete(cred)
            session.commit()

    return JSONResponse({"disconnected": True})


@app.get("/api/strava/configured")
def strava_configured():
    """Return whether Strava OAuth env vars are all present."""
    configured = bool(
        os.getenv("STRAVA_CLIENT_ID")
        and os.getenv("STRAVA_CLIENT_SECRET")
        and os.getenv("STRAVA_STATE_SECRET")
    )
    return JSONResponse({"configured": configured})


@app.get("/api/stryd/configured")
def stryd_configured():
    """Return whether Stryd encryption env var is present."""
    return JSONResponse({"configured": bool(os.getenv("STRYD_FERNET_KEY"))})


@app.get("/api/garmin/status")
def garmin_status(user: User = Depends(resolve_user)):
    """Garmin scaffold (Phase 3): reports the flag state. `connected` is always
    False until the integration is built — see backend/services/garmin.py."""
    from backend.services import garmin
    return JSONResponse({
        "source": "garmin",
        "enabled": garmin.is_enabled(),
        "connected": False,
    })


# Caps concurrent background syncs — prevents a burst of requests from spawning
# unlimited threads and exhausting memory.
_sync_pool = _ThreadPoolExecutor(max_workers=1, thread_name_prefix="sync")


class _InMemoryRecorder:
    """Adapter satisfying sync_runner.SyncRecorder by delegating to the
    module-level functions in backend.services.sync_jobs."""

    set_phase = staticmethod(_sync_jobs.set_phase)
    increment = staticmethod(_sync_jobs.increment)
    mark_success = staticmethod(_sync_jobs.mark_success)
    mark_error = staticmethod(_sync_jobs.mark_error)


_sync_recorder = _InMemoryRecorder()


def _default_strava_since_date(user_id: _uuid.UUID) -> str:
    """Return YYYY-MM-DD lower bound for incremental Strava pulls."""
    return _sync_runner.default_strava_since_date(user_id)


def _run_plan_matcher(uid) -> None:
    """Post-sync pass: match planned_sessions against the freshly reconciled
    workouts. Runs after reconcile_workouts, before mark_success. Failures never
    fail the sync — the on-demand /api/planned-sessions/reconcile is the backstop.
    """
    _sync_runner.run_plan_matcher(uid)


def _strava_sync_worker(user_id: str, since_date: Optional[str] = None, *, full: bool = False) -> None:
    """Background daemon thread: pull Strava activities (optionally since since_date) and upsert."""
    _sync_runner.run_strava_sync(user_id, since_date, full=full, recorder=_sync_recorder)


class _StravaSyncBody(BaseModel):
    since_date: Optional[str] = None
    full: bool = False


def _web_incremental_sync_enabled() -> bool:
    """Whether light incremental syncs run in-process on the web tier (default on).
    Set WEB_INCREMENTAL_SYNC_ENABLED=0 to route incremental syncs to the worker
    too (fully offload sync from the web dyno). Full/stream-heavy syncs always go
    to the worker regardless."""
    return os.getenv("WEB_INCREMENTAL_SYNC_ENABLED", "1").strip().lower() not in (
        "0", "false", "no", "off", "",
    )


def _maybe_delegate_incremental(uid, source: str):
    """Phase 3 routing: when web incremental is disabled, hand the incremental
    sync to the worker (queue). Returns a JSONResponse to return, or None to
    fall through to the in-process path when the web flag is on.

    When the flag is off and the worker is unavailable, fail closed with 503 —
    never silently run in-process on the thin web dyno (Phase C).
    """
    if _web_incremental_sync_enabled():
        return None
    try:
        res = _worker_client.delegate_sync(str(uid), sources=[source], full=False)
        return JSONResponse({"started": True, "worker_delegated": True, **res}, status_code=202)
    except _worker_client.WorkerUnavailable as exc:
        return JSONResponse(
            {
                "detail": (
                    f"Compute worker unavailable — cannot run incremental sync: {exc}"
                ),
            },
            status_code=503,
        )

@app.post("/api/strava/sync")
def strava_sync(body: _StravaSyncBody = Body(default=None), user: User = Depends(resolve_user)):
    """Start an async Strava pull; returns 202 immediately.

    Default (incremental): since last synced activity minus 1 day, or 90-day
    lookback on first sync. Pass full=true to fetch entire Strava history.
    Optional since_date (YYYY-MM-DD) overrides the incremental window.

    full=true: delegated to the compute worker (/internal/sync/run).
    Returns 503 if the worker is unreachable and ROUTE_FULL_SYNC_FALLBACK_TO_INPROCESS
    is not set to "1".
    """
    uid = user.id
    since = None
    full = False
    if body is not None:
        since = body.since_date
        full = body.full

    if full:
        try:
            result = _worker_client.delegate_sync(str(uid), sources=["strava"], full=True)
            return JSONResponse({"started": True, "worker_delegated": True, **result}, status_code=202)
        except _worker_client.WorkerUnavailable as exc:
            if os.getenv("ROUTE_FULL_SYNC_FALLBACK_TO_INPROCESS", "0") != "1":
                raise HTTPException(
                    status_code=503,
                    detail=f"Compute worker unavailable — cannot run full sync: {exc}",
                )
            _logging.getLogger(__name__).warning(
                "Worker unavailable for full Strava sync (user %s); falling back to in-process: %s",
                uid, exc,
            )

    _delegated = _maybe_delegate_incremental(uid, "strava")
    if _delegated is not None:
        return _delegated

    try:
        _sync_jobs.start(uid, "strava")
    except _sync_jobs.SyncInProgress:
        raise HTTPException(status_code=409, detail="Sync already in progress")

    _sync_pool.submit(_strava_sync_worker, str(uid), since, full=full)
    return JSONResponse({"started": True}, status_code=202)


def _scheduled_sync_health_for(user_id):
    from sqlalchemy import select as _sel
    from backend.models import WorkerJobRun as _W
    from backend.services.sync_provider_status import scheduled_sync_health as _h

    with Session(engine) as session:
        run = session.execute(
            _sel(_W)
            .where(_W.user_id == user_id, _W.job_type == "strava_sync", _W.triggered_by == "schedule")
            .order_by(_W.started_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        return _h(run)


@app.get("/api/sync/scheduled-health")
def sync_scheduled_health(user: User = Depends(resolve_user)):
    """Last scheduled (worker) Strava run for the session user — Settings health line + Home alert."""
    payload = _scheduled_sync_health_for(user.id)
    # #2122: same single Stryd status value the pill, gear and Training read.
    from backend.services.sync_provider_status import (
        build_providers as _bp,
        annotate_provider as _ann,
    )

    try:
        with Session(engine) as session:
            stryd = _ann(_bp(session, user.id)["stryd"])
        payload["stryd"] = {
            "sync_state": stryd["sync_state"],
            "status_reason": stryd["status_reason"],
        }
    except Exception:
        payload["stryd"] = None
    return JSONResponse(payload)


@app.post("/api/strava/sync-if-stale")
def strava_sync_if_stale(user: User = Depends(resolve_user)):
    """On-open catch-up (#2055): start a sync only if the last one is >6h old.

    Never errors the page: a missing connection, a fresh sync, a reauth state
    or an already-running job all return 200 with started=false.
    """
    from backend.services.sync_provider_status import (
        build_providers as _bp,
        strava_catchup_needed as _needed,
    )

    with Session(engine) as session:
        p = _bp(session, user.id)["strava"]
    if not p["connected"] or p["needs_reauth"] or p["running"]:
        return JSONResponse({"started": False, "reason": "not_eligible"})
    last = None
    if p["last_success_at"]:
        last = _datetime.fromisoformat(p["last_success_at"])
    if not _needed(last):
        return JSONResponse({"started": False, "reason": "fresh"})
    try:
        res = strava_sync(None, user)
    except HTTPException:
        return JSONResponse({"started": False, "reason": "busy"})
    return JSONResponse({"started": res.status_code == 202, "reason": "stale"})


def _stryd_sync_worker(user_id: str, since_date: Optional[str] = None, *, full: bool = False) -> None:
    """Background daemon thread: pull Stryd activities, upsert, then reconcile."""
    _sync_runner.run_stryd_sync(user_id, since_date, full=full, recorder=_sync_recorder)


class _StrydSyncBody(BaseModel):
    since_date: Optional[str] = None
    full: bool = False


@app.post("/api/stryd/sync")
def stryd_sync(body: _StrydSyncBody = Body(default=None), user: User = Depends(resolve_user)):
    """Start an async Stryd pull; returns 202 immediately.

    Default (incremental): since last completed sync minus 1 day, or 90-day
    lookback on first sync. Pass full=true for a multi-year history pull.
    Optional since_date (YYYY-MM-DD) overrides the incremental window.

    full=true: delegated to the compute worker (/internal/sync/run).
    Returns 503 if the worker is unreachable and ROUTE_FULL_SYNC_FALLBACK_TO_INPROCESS
    is not set to "1".
    """
    uid = user.id
    with Session(engine) as session:
        cred = session.query(StrydCredentials).filter(StrydCredentials.user_id == uid).one_or_none()
    if cred is None:
        raise HTTPException(status_code=422, detail="Connect Stryd first")
    since = None
    full = False
    if body is not None:
        since = body.since_date
        full = body.full

    if full:
        try:
            result = _worker_client.delegate_sync(str(uid), sources=["stryd"], full=True)
            return JSONResponse({"started": True, "worker_delegated": True, **result}, status_code=202)
        except _worker_client.WorkerUnavailable as exc:
            if os.getenv("ROUTE_FULL_SYNC_FALLBACK_TO_INPROCESS", "0") != "1":
                raise HTTPException(
                    status_code=503,
                    detail=f"Compute worker unavailable — cannot run full sync: {exc}",
                )
            _logging.getLogger(__name__).warning(
                "Worker unavailable for full Stryd sync (user %s); falling back to in-process: %s",
                uid, exc,
            )

    _delegated = _maybe_delegate_incremental(uid, "stryd")
    if _delegated is not None:
        return _delegated

    try:
        _sync_jobs.start(uid, "stryd")
    except _sync_jobs.SyncInProgress:
        raise HTTPException(status_code=409, detail="Sync already in progress")
    _sync_pool.submit(_stryd_sync_worker, str(uid), since, full=full)
    return JSONResponse({"started": True}, status_code=202)


class _SyncStravaTriggerBody(BaseModel):
    since_date: Optional[str] = None
    force_full: bool = False


@app.post("/api/sync/strava")
async def post_sync_strava(
    background_tasks: BackgroundTasks,
    body: _SyncStravaTriggerBody = Body(default=None),
    user: User = Depends(resolve_user),
):
    """Legacy Strava sync endpoint (BackgroundTasks path).

    Disabled by default (returns 410 Gone). Enable by setting
    LEGACY_SYNC_STRAVA_ENABLED=1. Use POST /api/strava/sync instead.
    """
    if os.getenv("LEGACY_SYNC_STRAVA_ENABLED", "0") != "1":
        raise HTTPException(
            status_code=410,
            detail="This endpoint is disabled. Use POST /api/strava/sync instead.",
        )

    from backend.services.strava_sync import sync_strava_activities as _strava_bg_sync
    from sqlalchemy import select

    uid = user.id

    with Session(engine) as session:
        token = session.execute(
            select(StravaToken).where(StravaToken.user_id == uid)
        ).scalar_one_or_none()
    if token is None:
        raise HTTPException(status_code=422, detail="Connect Strava first")

    with Session(engine) as session:
        active_job = session.execute(
            select(SyncJob)
            .where(SyncJob.user_id == uid)
            .where(SyncJob.source == "strava")
            .where(SyncJob.status.in_(["pending", "running"]))
            .order_by(SyncJob.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
    if active_job is not None:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "A sync is already in progress; wait for it to complete",
                "job_id": str(active_job.id),
            },
        )

    parsed_since: Optional[_date] = None
    if body is not None and body.since_date is not None:
        try:
            parsed_since = _date.fromisoformat(body.since_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="since_date must be ISO format YYYY-MM-DD")
        cutoff = _today_bkk() - _timedelta(days=365)
        if parsed_since < cutoff:
            raise HTTPException(status_code=422, detail="since_date cannot be more than 1 year in the past")

    with Session(engine) as session:
        has_activities = session.execute(
            select(StravaActivity.id).where(StravaActivity.user_id == uid).limit(1)
        ).scalar_one_or_none()
    job_type = "initial_backfill" if has_activities is None else "manual_trigger"

    with Session(engine) as session:
        job = SyncJob(
            user_id=uid,
            source="strava",
            job_type=job_type,
            status="pending",
            since_date=parsed_since,
        )
        session.add(job)
        session.commit()
        session.refresh(job)
        job_id = str(job.id)

    background_tasks.add_task(_strava_bg_sync, user_id=str(uid), since_date=parsed_since, job_id=job_id)

    return JSONResponse(
        status_code=202,
        content={
            "job_id": job_id,
            "status": "running",
            "polling_url": f"/api/sync/strava/status?job_id={job_id}",
        },
    )


@app.post("/api/sync/strava/reconcile")
def strava_reconcile(current_user: User = Depends(resolve_user)):
    """Reconcile unlinked strava_activities into workouts. Returns counts."""
    result = _workout_reconcile.reconcile_strava_to_workouts(current_user.id)
    return JSONResponse(result)


@app.get("/api/sync/strava/dry-run")
def strava_sync_dry_run(
    since_date: Optional[str] = Query(None),
    limit: int = Query(20),
    current_user: User = Depends(resolve_user),
):
    """Read-only preview of what a Strava reconcile would produce. No DB writes."""
    user_id = current_user.id
    if limit > 50:
        raise HTTPException(status_code=400, detail="limit cannot exceed 50")
    if limit < 1:
        raise HTTPException(status_code=400, detail="limit must be at least 1")
    parsed_since: Optional[_date] = None
    if since_date is not None:
        try:
            parsed_since = _date.fromisoformat(since_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="since_date must be ISO format YYYY-MM-DD")
    result = _workout_reconcile.strava_activities_dry_run(
        user_id=user_id,
        since_date=parsed_since,
        limit=limit,
    )
    return JSONResponse(result)


@app.get("/api/sync/strava/status")
def get_strava_sync_status(
    job_id: _uuid.UUID = Query(...),
    user: User = Depends(resolve_user),
):
    """Return full SyncJob row for the given job_id."""
    with Session(engine) as session:
        job = session.get(SyncJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    return JSONResponse({
        "id": str(job.id),
        "user_id": str(job.user_id),
        "source": job.source,
        "job_type": job.job_type,
        "status": job.status,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "activities_fetched": job.activities_fetched,
        "activities_created": job.activities_created,
        "activities_updated": job.activities_updated,
        "activities_skipped": job.activities_skipped,
        "error_message": job.error_message,
        "since_date": job.since_date.isoformat() if job.since_date else None,
    })


@app.get("/api/sync/strava/latest")
def strava_sync_latest(
    user: User = Depends(resolve_user),
    user_id: Optional[_uuid.UUID] = Query(None),
):
    """Return info about the most recent Strava sync.

    With user_id query param: returns full SyncJob dict (any status) for that user; 404 if none.
    Without user_id: returns legacy summary dict for session user (backwards-compatible).
    """
    if user_id is not None:
        if user_id != user.id and not bool(user.is_admin):
            raise HTTPException(status_code=403, detail="Forbidden")
        # New path: full SyncJob dict, any status
        with Session(engine) as session:
            job = session.execute(
                select(SyncJob)
                .where(SyncJob.user_id == user_id)
                .where(SyncJob.source == "strava")
                .order_by(SyncJob.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
        if job is None:
            raise HTTPException(status_code=404, detail="No sync jobs found for this user")
        return JSONResponse({
            "id": str(job.id),
            "user_id": str(job.user_id),
            "source": job.source,
            "job_type": job.job_type,
            "status": job.status,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "activities_fetched": job.activities_fetched,
            "activities_created": job.activities_created,
            "activities_updated": job.activities_updated,
            "activities_skipped": job.activities_skipped,
            "error_message": job.error_message,
            "since_date": job.since_date.isoformat() if job.since_date else None,
        })

    # Legacy path: session user, completed-only summary
    uid = user.id
    with Session(engine) as session:
        # Prefer SyncJob table (written by strava_sync service)
        job = session.execute(
            select(SyncJob)
            .where(SyncJob.user_id == uid)
            .where(SyncJob.source == "strava")
            .where(SyncJob.status == "completed")
            .order_by(SyncJob.completed_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if job is not None:
            return JSONResponse({
                "synced_at": job.completed_at.isoformat() if job.completed_at else None,
                "activities_synced": (job.activities_created or 0) + (job.activities_updated or 0),
                "new_workouts": job.activities_created or 0,
            })
        # Fall back to strava_activities table (written by old sync worker)
        latest_synced = session.execute(
            select(func.max(StravaActivity.synced_at))
            .where(StravaActivity.user_id == uid)
        ).scalar()
        if latest_synced is None:
            return JSONResponse({"synced_at": None, "activities_synced": 0, "new_workouts": 0})
        # Count activities synced in that batch (within 1 minute of max synced_at)
        window = latest_synced - _timedelta(minutes=1)
        batch_count = session.execute(
            select(func.count(StravaActivity.id))
            .where(StravaActivity.user_id == uid)
            .where(StravaActivity.synced_at >= window)
        ).scalar() or 0
        # Count strava-sourced workouts as a proxy for new_workouts
        new_workouts = session.execute(
            select(func.count(Workout.id))
            .where(Workout.user_id == uid)
            .where(Workout.source.in_(["strava", "both", "strava,stryd", "stryd,strava"]))
        ).scalar() or 0
        return JSONResponse({
            "synced_at": latest_synced.isoformat(),
            "activities_synced": batch_count,
            "new_workouts": new_workouts,
        })


@app.get("/api/sync/strava/data-quality")
def strava_data_quality(current_user: User = Depends(resolve_user)):
    """Return data quality counts for a user's Strava/workout sync state."""
    uid = current_user.id
    with Session(engine) as session:
        from sqlalchemy import text as _text
        strava_count = session.execute(
            select(func.count(StravaActivity.id)).where(StravaActivity.user_id == uid)
        ).scalar() or 0

        w_strava_count = session.execute(
            select(func.count(Workout.id))
            .where(Workout.user_id == uid)
            .where(Workout.source.in_(["strava", "both", "strava,stryd", "stryd,strava"]))
        ).scalar() or 0

        w_no_source_count = session.execute(
            select(func.count(Workout.id))
            .where(Workout.user_id == uid)
            .where((Workout.source.is_(None)) | (Workout.source == ""))
        ).scalar() or 0

        stryd_synced_count = session.execute(
            select(func.count(Workout.id))
            .where(Workout.user_id == uid)
            .where(Workout.stryd_activity_pk.isnot(None))
        ).scalar() or 0

        # Count workouts whose start_time is within 5 minutes of another workout for the same user
        dupe_sql = _text("""
            SELECT COUNT(DISTINCT w1.id)
            FROM workouts w1
            JOIN workouts w2 ON w2.user_id = w1.user_id
              AND w2.id <> w1.id
              AND w1.start_time IS NOT NULL
              AND w2.start_time IS NOT NULL
              AND ABS(EXTRACT(EPOCH FROM (w1.start_time - w2.start_time))) < 300
            WHERE w1.user_id = :uid
        """)
        potential_dupes = session.execute(dupe_sql, {"uid": str(uid)}).scalar() or 0

    return JSONResponse({
        "strava_activities_count": int(strava_count),
        "workouts_with_strava_source_count": int(w_strava_count),
        "workouts_without_source_count": int(w_no_source_count),
        "is_stryd_synced_count": int(stryd_synced_count),
        "potential_dupes_count": int(potential_dupes),
    })


@app.get("/api/sync/stryd/latest")
def stryd_sync_latest(
    user: User = Depends(resolve_user),
    user_id: Optional[_uuid.UUID] = Query(None),
):
    """Most recent Stryd sync. With user_id: full latest SyncJob (any status);
    without: completed-only summary for the session user."""
    from sqlalchemy import select
    if user_id is not None and user_id != user.id and not bool(user.is_admin):
        raise HTTPException(status_code=403, detail="Forbidden")
    target = user_id if user_id is not None else user.id
    with Session(engine) as session:
        if user_id is not None:
            job = session.execute(
                select(SyncJob).where(SyncJob.user_id == target)
                .where(SyncJob.source == "stryd")
                .order_by(SyncJob.created_at.desc()).limit(1)
            ).scalar_one_or_none()
            if job is None:
                raise HTTPException(status_code=404, detail="No sync jobs found for this user")
            return JSONResponse({
                "id": str(job.id), "status": job.status, "job_type": job.job_type,
                "started_at": job.started_at.isoformat() if job.started_at else None,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                "activities_fetched": job.activities_fetched,
                "activities_created": job.activities_created,
                "activities_updated": job.activities_updated,
                "error_message": job.error_message,
            })
        job = session.execute(
            select(SyncJob).where(SyncJob.user_id == target)
            .where(SyncJob.source == "stryd").where(SyncJob.status == "completed")
            .order_by(SyncJob.completed_at.desc()).limit(1)
        ).scalar_one_or_none()
    if job is None:
        return JSONResponse({"synced_at": None, "activities_synced": 0, "new_workouts": 0})
    return JSONResponse({
        "synced_at": job.completed_at.isoformat() if job.completed_at else None,
        "activities_synced": (job.activities_created or 0) + (job.activities_updated or 0),
        "new_workouts": job.activities_created or 0,
    })


@app.get("/api/sync/stryd/data-quality")
def stryd_data_quality(current_user: User = Depends(resolve_user)):
    """Data-quality counts for a user's Stryd/workout sync state."""
    uid = current_user.id
    with Session(engine) as session:
        stryd_count = session.execute(
            select(func.count(StrydActivity.id)).where(StrydActivity.user_id == uid)
        ).scalar() or 0
        w_stryd_count = session.execute(
            select(func.count(Workout.id)).where(Workout.user_id == uid)
            .where(Workout.stryd_activity_pk.isnot(None))
        ).scalar() or 0
        w_strava_synced = session.execute(
            select(func.count(Workout.id)).where(Workout.user_id == uid)
            .where(Workout.strava_activity_pk.isnot(None))
        ).scalar() or 0
        w_both = session.execute(
            select(func.count(Workout.id)).where(Workout.user_id == uid)
            .where(Workout.stryd_activity_pk.isnot(None))
            .where(Workout.strava_activity_pk.isnot(None))
        ).scalar() or 0
        w_tss = session.execute(
            select(func.count(Workout.id)).where(Workout.user_id == uid)
            .where(Workout.tss.isnot(None))
        ).scalar() or 0
    return JSONResponse({
        "stryd_activities_count": int(stryd_count),
        "workouts_with_stryd_source_count": int(w_stryd_count),
        "workouts_with_strava_source_count": int(w_strava_synced),
        "workouts_with_both_count": int(w_both),
        "workouts_with_tss_count": int(w_tss),
    })


# ── App config (persistent key-value settings) ────────────────────────────────
# Moved to backend/services/app_config.py so the admin router (shared between
# this app and backend/worker_app.py) can use it without importing this module.

from backend.services.app_config import (  # noqa: E402
    APP_CONFIG_GOOGLE_LOGIN as _APP_CONFIG_GOOGLE_LOGIN,
    get_app_config as _get_app_config,
    set_app_config as _set_app_config,
    google_credentials_present as _google_credentials_present,
)


def _google_login_active() -> bool:
    """True when env flag is set, DB toggle is not disabled, and credentials are present."""
    if os.getenv("GOOGLE_LOGIN_ENABLED", "").lower() != "true":
        return False
    if _get_app_config(_APP_CONFIG_GOOGLE_LOGIN, "true").lower() == "false":
        return False
    return _google_credentials_present()


# ── Google OAuth ───────────────────────────────────────────────────────────────

_GOOGLE_SCOPE_DEFAULT = "openid email profile"
_GOOGLE_SCOPE_FITNESS = "openid email profile https://www.googleapis.com/auth/fitness.activity.read"
_VALID_GOOGLE_SCOPES = {_GOOGLE_SCOPE_DEFAULT, _GOOGLE_SCOPE_FITNESS}
_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"


def _make_google_state_token(user_id: str, secret: str) -> str:
    """Return a signed state token encoding {user_id, ts, nonce}."""
    payload = {"user_id": user_id, "ts": int(time.time()), "nonce": _secrets.token_hex(8)}
    payload_b64 = _base64.urlsafe_b64encode(_json.dumps(payload).encode()).rstrip(b"=").decode()
    sig = _hmac.new(secret.encode(), payload_b64.encode(), _hashlib.sha256).digest()
    sig_b64 = _base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
    return f"{payload_b64}.{sig_b64}"


def _verify_google_state_token(token: str, secret: str, max_age: int = _STATE_TOKEN_MAX_AGE) -> dict:
    """Decode and verify a state token. Raises ValueError on bad signature or expiry."""
    parts = token.split(".", 1)
    if len(parts) != 2:
        raise ValueError("Invalid token format")
    payload_b64, sig_b64 = parts
    expected_sig = _hmac.new(secret.encode(), payload_b64.encode(), _hashlib.sha256).digest()
    expected_b64 = _base64.urlsafe_b64encode(expected_sig).rstrip(b"=").decode()
    if not _hmac.compare_digest(sig_b64, expected_b64):
        raise ValueError("Invalid signature")
    pad = (4 - len(payload_b64) % 4) % 4
    payload = _json.loads(_base64.urlsafe_b64decode(payload_b64 + "=" * pad))
    if time.time() - payload["ts"] > max_age:
        raise ValueError("Token expired")
    return payload


_GOOGLE_SIGNIN_ERROR_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Sign-in failed</title></head>
<body>
<p>Google sign-in failed: {reason}. <a href="/login">Return to login</a>.</p>
</body>
</html>"""


@app.get("/auth/google")
def google_signin_initiate():
    if not _google_login_active():
        raise HTTPException(status_code=404, detail="Not Found")
    state_secret = os.getenv("GOOGLE_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="GOOGLE_STATE_SECRET is not configured")
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    redirect_uri = os.getenv("GOOGLE_SIGNIN_REDIRECT_URI", "http://localhost:9001/auth/google/callback")
    state = _make_google_state_token("signin", state_secret)
    authorize_url = _GOOGLE_AUTH_URL + "?" + _urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": _GOOGLE_SCOPE_DEFAULT,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    })
    return RedirectResponse(url=authorize_url, status_code=302)


@app.get("/auth/google/callback")
def google_signin_callback(
    code: str = Query(...),
    state: str = Query(...),
):
    if not _google_login_active():
        raise HTTPException(status_code=404, detail="Not Found")
    state_secret = os.getenv("GOOGLE_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="GOOGLE_STATE_SECRET is not configured")
    try:
        state_payload = _verify_google_state_token(state, state_secret)
    except ValueError:
        return Response(
            content=_GOOGLE_SIGNIN_ERROR_HTML.format(reason="state expired or invalid"),
            media_type="text/html",
            status_code=400,
        )
    if state_payload.get("user_id") != "signin":
        return Response(
            content=_GOOGLE_SIGNIN_ERROR_HTML.format(reason="invalid state"),
            media_type="text/html",
            status_code=400,
        )
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = os.getenv("GOOGLE_SIGNIN_REDIRECT_URI", "http://localhost:9001/auth/google/callback")
    token_resp = _exchange_google_code(code, client_id, client_secret, redirect_uri)
    id_token = token_resp.get("id_token", "")
    id_token_payload = _decode_id_token_payload(id_token)
    google_sub = id_token_payload.get("sub", "")
    if not google_sub:
        return Response(
            content=_GOOGLE_SIGNIN_ERROR_HTML.format(reason="could not read Google account"),
            media_type="text/html",
            status_code=502,
        )
    with Session(engine) as session:
        creds = session.query(GoogleOAuthCredentials).filter(
            GoogleOAuthCredentials.google_sub == google_sub
        ).first()
        if creds is None:
            return Response(
                content=_GOOGLE_SIGNIN_ERROR_HTML.format(reason="no account linked to this Google identity"),
                media_type="text/html",
                status_code=403,
            )
        user = session.get(User, creds.user_id)
        if user is None or not getattr(user, "is_active", True):
            return Response(
                content=_GOOGLE_SIGNIN_ERROR_HTML.format(reason="account not found or disabled"),
                media_type="text/html",
                status_code=403,
            )
        user_id = str(user.id)
    resp = RedirectResponse(url="/home", status_code=302)
    set_session(resp, user_id)
    return resp


@app.get("/api/auth/google-status")
def google_status():
    env_enabled = os.getenv("GOOGLE_LOGIN_ENABLED", "").lower() == "true"
    creds_ok = _google_credentials_present()
    toggle_enabled = _get_app_config(_APP_CONFIG_GOOGLE_LOGIN, "true").lower() != "false"
    return JSONResponse({
        "enabled": env_enabled and creds_ok and toggle_enabled,
    })


@app.get("/api/google/connect")
def google_connect(scope: str = Query(default=_GOOGLE_SCOPE_DEFAULT), user: User = Depends(resolve_user)):
    """Initiate Google OAuth flow for the authenticated user.

    Returns authorize_url as JSON; does not redirect.
    Valid scopes: 'openid email profile' (default) or the same plus the fitness
    activity read scope.
    """
    if scope not in _VALID_GOOGLE_SCOPES:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid scope '{scope}'. Must be one of: "
                f"'{_GOOGLE_SCOPE_DEFAULT}' or '{_GOOGLE_SCOPE_FITNESS}'"
            ),
        )

    client_id = os.getenv("GOOGLE_CLIENT_ID")
    if not client_id:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID is not configured")

    if not os.getenv("GOOGLE_CLIENT_SECRET"):
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_SECRET is not configured")

    state_secret = os.getenv("GOOGLE_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="GOOGLE_STATE_SECRET is not configured")

    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:9001/api/google/callback")

    user_id = str(user.id)

    state = _make_google_state_token(user_id, state_secret)
    authorize_url = _GOOGLE_AUTH_URL + "?" + _urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": scope,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    })
    return JSONResponse({"authorize_url": authorize_url})


_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

_GOOGLE_CALLBACK_HTML = """<!DOCTYPE html>
<html>
<body>
<script>
if (window.opener) {
  window.opener.postMessage({type: 'google_connected'}, '*');
}
window.close();
</script>
</body>
</html>"""


def _exchange_google_code(code: str, client_id: str, client_secret: str, redirect_uri: str) -> dict:
    """POST auth code to Google token endpoint and return parsed response."""
    data = _urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode()
    req = _urllib_request.Request(_GOOGLE_TOKEN_URL, data=data, method="POST")
    try:
        with _urllib_request.urlopen(req) as resp:
            return _json.loads(resp.read())
    except _urllib_error.HTTPError as exc:
        if 400 <= exc.code < 500:
            raise HTTPException(
                status_code=502,
                detail="Google token exchange failed, please try again",
            )
        raise


def _decode_id_token_payload(id_token: str) -> dict:
    """Base64-decode the payload segment of a JWT without signature verification."""
    parts = id_token.split(".")
    if len(parts) < 2:
        return {}
    payload_b64 = parts[1]
    # Add padding
    padding = 4 - len(payload_b64) % 4
    if padding != 4:
        payload_b64 += "=" * padding
    try:
        return _json.loads(_base64.urlsafe_b64decode(payload_b64))
    except Exception:
        return {}


def _upsert_google_credentials(
    *,
    user_id: str,
    google_sub: str,
    email: str,
    email_verified: bool,
    access_token: str,
    refresh_token: Optional[str],
    expires_at: _datetime,
    id_token_payload: dict,
) -> None:
    from backend.services.crypto import encrypt_oauth_token as _enc_oauth  # noqa: E402
    now = _datetime.now(tz=_timezone.utc)
    enc_at = _enc_oauth(access_token)
    enc_rt = _enc_oauth(refresh_token) if refresh_token is not None else None
    with Session(engine) as session:
        set_values: dict = {
            "google_sub": google_sub,
            "email": email,
            "email_verified": email_verified,
            "access_token_encrypted": enc_at,
            "expires_at": expires_at,
            "id_token_payload": id_token_payload,
            "updated_at": now,
        }
        if enc_rt is not None:
            set_values["refresh_token_encrypted"] = enc_rt

        insert_values = {
            "user_id": user_id,
            "google_sub": google_sub,
            "email": email,
            "email_verified": email_verified,
            "access_token_encrypted": enc_at,
            "refresh_token_encrypted": enc_rt,
            "expires_at": expires_at,
            "id_token_payload": id_token_payload,
        }

        stmt = (
            _pg_insert(GoogleOAuthCredentials)
            .values(**insert_values)
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_=set_values,
            )
        )
        session.execute(stmt)
        session.commit()


@app.get("/api/google/callback")
def google_callback(
    code: str = Query(...),
    state: str = Query(...),
    scope: str = Query(default=""),
):
    state_secret = os.getenv("GOOGLE_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="GOOGLE_STATE_SECRET is not configured")

    try:
        state_payload = _verify_google_state_token(state, state_secret)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Authorization state expired or invalid, please reconnect",
        )

    user_id = state_payload["user_id"]
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:9001/api/google/callback")

    # Check before upsert so we know whether this is the very first connect.
    is_first_connect = _get_google_creds_for_user(user_id) is None

    token_resp = _exchange_google_code(code, client_id, client_secret, redirect_uri)

    access_token = token_resp["access_token"]
    refresh_token = token_resp.get("refresh_token")
    expires_in = token_resp.get("expires_in", 3600)
    expires_at = _datetime.now(tz=_timezone.utc) + _timedelta(seconds=expires_in)

    id_token = token_resp.get("id_token", "")
    id_token_payload = _decode_id_token_payload(id_token)

    google_sub = id_token_payload.get("sub", "")
    email = id_token_payload.get("email", "")
    email_verified = bool(id_token_payload.get("email_verified", False))

    _upsert_google_credentials(
        user_id=user_id,
        google_sub=google_sub,
        email=email,
        email_verified=email_verified,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        id_token_payload=id_token_payload,
    )

    if is_first_connect:
        _trigger_drive_sleep_backfill_background(user_id)

    return Response(content=_GOOGLE_CALLBACK_HTML, media_type="text/html")


def _get_google_creds_for_user(user_id) -> Optional[GoogleOAuthCredentials]:
    """Return the GoogleOAuthCredentials row for user_id, or None if not connected."""
    with Session(engine) as session:
        return (
            session.query(GoogleOAuthCredentials)
            .filter(GoogleOAuthCredentials.user_id == user_id)
            .one_or_none()
        )


def _trigger_drive_sleep_backfill_background(user_id: str) -> None:
    """Fire-and-forget: run the Drive sleep backfill in a daemon thread.

    Called once after first Google connect so all pre-existing sleep files
    are imported without blocking the callback response.  Errors are logged.
    """
    _bg_log = _logging.getLogger(__name__)

    def _run():
        try:
            from backend.services import drive_sleep_sync as _dss
            _dss.backfill_drive_sleep_for_user(user_id)
        except Exception as _exc:
            _bg_log.warning(
                "drive_sleep_sync backfill failed for user %s: %s",
                user_id, _exc, exc_info=True,
            )

    t = _threading.Thread(target=_run, daemon=True)
    t.start()


# ── Drive sleep sync ──────────────────────────────────────────────────────────

@app.post("/api/integrations/drive-sleep/sync")
def post_drive_sleep_sync(user: User = Depends(resolve_user)):
    """Trigger an immediate Drive/Health Sync sleep file import for the authenticated user.

    Returns 200 JSON with flat keys: files_seen, rows_imported, rows_updated, rows_skipped.
    Returns 422 if the user has no connected Google Drive / Health Sync integration.
    """
    from backend.services import drive_sleep_sync as _dss

    creds = _get_google_creds_for_user(user.id)
    if creds is None:
        raise HTTPException(
            status_code=422,
            detail="No Google Drive / Health Sync integration connected. Connect Google first.",
        )

    result = _dss.sync_drive_sleep_for_user(str(user.id))
    return JSONResponse({
        "files_seen": result["files_seen"],
        "rows_imported": result["rows_imported"],
        "rows_updated": result["rows_updated"],
        "rows_skipped": result["rows_skipped"],
    })


# ── Google Drive Sleep Connection ─────────────────────────────────────────────

_DRIVE_SLEEP_SCOPE = "https://www.googleapis.com/auth/drive.readonly"

_DRIVE_SLEEP_CALLBACK_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Google Drive connected</title></head>
<body>
<script>
window.location.replace('/settings?drive_sleep=connected#integrations');
</script>
<p>Google Drive connected — <a href="/settings?drive_sleep=connected#integrations">return to Settings</a>.</p>
</body>
</html>"""

_DRIVE_SLEEP_CALLBACK_ERROR_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Google Drive connection failed</title></head>
<body>
<script>
window.location.replace('/settings?drive_sleep=error#integrations');
</script>
<p>Connection failed — <a href="/settings?drive_sleep=error#integrations">return to Settings</a>.</p>
</body>
</html>"""


def _upsert_drive_sleep_connection(
    *,
    user_id: str,
    refresh_token_encrypted: Optional[str] = None,
    status: str,
    folder_id: Optional[str] = None,
) -> None:
    now = _datetime.now(tz=_timezone.utc)
    with Session(engine) as session:
        row = session.query(DriveSleepConnection).filter(
            DriveSleepConnection.user_id == user_id
        ).first()
        if row is None:
            row = DriveSleepConnection(
                user_id=user_id,
                status=status,
                refresh_token_encrypted=refresh_token_encrypted,
                folder_id=folder_id,
                updated_at=now,
            )
            session.add(row)
        else:
            row.status = status
            row.updated_at = now
            if refresh_token_encrypted is not None:
                row.refresh_token_encrypted = refresh_token_encrypted
            if folder_id is not None:
                row.folder_id = folder_id
        session.commit()


@app.get("/api/drive-sleep/connect")
def drive_sleep_connect(user: User = Depends(resolve_user)):
    """Initiate Google OAuth for read-only Drive access (sleep CSV folder)."""
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    if not client_id:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID is not configured")

    if not os.getenv("GOOGLE_CLIENT_SECRET"):
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_SECRET is not configured")

    state_secret = os.getenv("GOOGLE_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="GOOGLE_STATE_SECRET is not configured")

    redirect_uri = os.getenv(
        "GOOGLE_DRIVE_REDIRECT_URI",
        "http://localhost:9001/api/drive-sleep/callback",
    )
    user_id = str(user.id)
    state = _make_google_state_token(user_id, state_secret)
    authorize_url = _GOOGLE_AUTH_URL + "?" + _urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": _DRIVE_SLEEP_SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    })
    return JSONResponse({"authorize_url": authorize_url})


@app.get("/api/drive-sleep/callback")
def drive_sleep_callback(
    state: str = Query(...),
    code: str = Query(default=""),
    error: str = Query(default=""),
):
    """Handle Google OAuth callback for Drive sleep connection."""
    state_secret = os.getenv("GOOGLE_STATE_SECRET")
    if not state_secret:
        raise HTTPException(status_code=500, detail="GOOGLE_STATE_SECRET is not configured")

    try:
        state_payload = _verify_google_state_token(state, state_secret)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Authorization state expired or invalid, please reconnect",
        )

    user_id = state_payload["user_id"]

    if error:
        _logging.getLogger(__name__).error(
            "Drive sleep OAuth error for user %s: %s", user_id, error
        )
        _upsert_drive_sleep_connection(user_id=user_id, status="error")
        return Response(content=_DRIVE_SLEEP_CALLBACK_ERROR_HTML, media_type="text/html")

    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = os.getenv(
        "GOOGLE_DRIVE_REDIRECT_URI",
        "http://localhost:9001/api/drive-sleep/callback",
    )

    token_resp = _exchange_google_code(code, client_id, client_secret, redirect_uri)
    refresh_token = token_resp.get("refresh_token")

    if not refresh_token:
        _logging.getLogger(__name__).error(
            "Drive sleep OAuth: no refresh_token returned for user %s", user_id
        )
        _upsert_drive_sleep_connection(user_id=user_id, status="error")
        return Response(content=_DRIVE_SLEEP_CALLBACK_ERROR_HTML, media_type="text/html")

    refresh_token_encrypted = _encrypt_value(refresh_token)
    _upsert_drive_sleep_connection(
        user_id=user_id,
        refresh_token_encrypted=refresh_token_encrypted,
        status="connected",
    )
    return Response(content=_DRIVE_SLEEP_CALLBACK_HTML, media_type="text/html")


@app.get("/api/drive-sleep/status")
def drive_sleep_status(user: User = Depends(resolve_user)):
    """Return Drive sleep connection status — never exposes the refresh token."""
    _null = {"status": "not_connected", "folder_id": None, "last_sync_at": None}
    user_id = str(user.id)
    with Session(engine) as session:
        row = session.query(DriveSleepConnection).filter(
            DriveSleepConnection.user_id == user_id
        ).first()
        if row is None:
            return JSONResponse(_null)
        return JSONResponse({
            "status": row.status,
            "folder_id": row.folder_id,
            "last_sync_at": row.last_sync_at.isoformat() if row.last_sync_at else None,
        })


class _DriveSleepFolderBody(BaseModel):
    folder_id: str


@app.post("/api/drive-sleep/folder")
def drive_sleep_set_folder(
    body: _DriveSleepFolderBody,
    user: User = Depends(resolve_user),
):
    """Persist the folder ID for the Drive sleep connection."""
    user_id = str(user.id)
    now = _datetime.now(tz=_timezone.utc)
    with Session(engine) as session:
        row = session.query(DriveSleepConnection).filter(
            DriveSleepConnection.user_id == user_id
        ).first()
        if row is None or row.status == "not_connected":
            raise HTTPException(
                status_code=400,
                detail="Not connected to Google Drive — connect first",
            )
        row.folder_id = body.folder_id
        row.updated_at = now
        session.commit()
        return JSONResponse({"status": row.status, "folder_id": row.folder_id})


@app.delete("/api/drive-sleep/disconnect")
def drive_sleep_disconnect(user: User = Depends(resolve_user)):
    """Clear the Drive sleep connection: wipe encrypted token, set status to not_connected."""
    user_id = str(user.id)
    now = _datetime.now(tz=_timezone.utc)
    with Session(engine) as session:
        row = session.query(DriveSleepConnection).filter(
            DriveSleepConnection.user_id == user_id
        ).first()
        if row is not None:
            row.refresh_token_encrypted = None
            row.status = "not_connected"
            row.updated_at = now
            session.commit()
    return JSONResponse({"disconnected": True})


# ── Imports ───────────────────────────────────────────────────────────────────

class _SleepImportBody(BaseModel):
    import_date: str
    source: str
    data: dict


@app.post("/api/imports/sleep")
def post_sleep_import(body: _SleepImportBody, current_user: User = Depends(resolve_user)):
    try:
        parsed_date = _date.fromisoformat(body.import_date)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail={"field": "import_date", "error": "import_date must be a valid YYYY-MM-DD date"},
        )

    if body.source != "manual_json":
        raise HTTPException(
            status_code=422,
            detail={"field": "source", "error": "source must be 'manual_json'"},
        )

    if not body.data:
        raise HTTPException(
            status_code=422,
            detail={"field": "data", "error": "data must contain at least one key"},
        )

    for field in ("sleep_duration_minutes", "deep_sleep_minutes", "rem_sleep_minutes", "light_sleep_minutes", "awake_minutes"):
        val = body.data.get(field)
        if val is not None and not (0 <= val <= 1440):
            raise HTTPException(
                status_code=422,
                detail={"field": field, "error": f"{field} must be between 0 and 1440"},
            )

    sleep_score = body.data.get("sleep_score")
    if sleep_score is not None and not (0 <= sleep_score <= 100):
        raise HTTPException(
            status_code=422,
            detail={"field": "sleep_score", "error": "sleep_score must be between 0 and 100"},
        )

    raw_start = body.data.get("sleep_start_time")
    raw_end = body.data.get("sleep_end_time")
    raw_duration = body.data.get("sleep_duration_minutes")

    parsed_start = None
    parsed_end = None

    if raw_start is not None:
        try:
            parsed_start = _datetime.fromisoformat(f"2000-01-01T{raw_start}").time()
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=422,
                detail={"field": "sleep_start_time", "error": "sleep_start_time must be HH:MM or HH:MM:SS"},
            )

    if raw_end is not None:
        try:
            parsed_end = _datetime.fromisoformat(f"2000-01-01T{raw_end}").time()
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=422,
                detail={"field": "sleep_end_time", "error": "sleep_end_time must be HH:MM or HH:MM:SS"},
            )

    if parsed_start is not None and parsed_end is not None:
        if parsed_end <= parsed_start:
            raise HTTPException(
                status_code=422,
                detail={"field": "sleep_end_time", "error": "sleep_end_time must be after sleep_start_time"},
            )
        if raw_duration is not None:
            start_dt = _datetime.combine(_date(2000, 1, 1), parsed_start)
            end_dt = _datetime.combine(_date(2000, 1, 1), parsed_end)
            computed = (end_dt - start_dt).total_seconds() / 60
            if abs(raw_duration - computed) > 5:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "field": "sleep_duration_minutes",
                        "error": (
                            f"sleep_duration_minutes ({raw_duration}) differs from computed"
                            f" end-start ({computed:.0f} min) by more than 5 minutes"
                        ),
                    },
                )

    parsed_user_id = current_user.id

    with Session(engine) as session:
        user = session.query(User).filter(User.id == parsed_user_id).first()
        if user is None:
            raise HTTPException(status_code=404, detail="user not found")

        source_identifier = _hashlib.sha256(
            _json.dumps(body.data, sort_keys=True).encode()
        ).hexdigest()

        record = SleepImport(
            user_id=parsed_user_id,
            source=body.source,
            source_identifier=source_identifier,
            import_date=parsed_date,
            raw_data=body.model_dump(),
            parsed_data=body.model_dump(),
            import_status="parsed",
        )
        session.add(record)
        try:
            session.commit()
        except sa_exc.IntegrityError:
            session.rollback()
            existing = (
                session.query(SleepImport)
                .filter(
                    SleepImport.user_id == parsed_user_id,
                    SleepImport.source == body.source,
                    SleepImport.source_identifier == source_identifier,
                )
                .first()
            )
            if existing:
                return JSONResponse(
                    status_code=409,
                    content={
                        "error_code": "duplicate",
                        "message": "This data has already been imported",
                        "existing_id": str(existing.id),
                    },
                )
            raise

        return JSONResponse(
            status_code=201,
            content={
                "id": str(record.id),
                "import_date": body.import_date,
                "source": "manual_json",
                "status": "parsed",
            },
        )


@app.get("/api/imports/sleep")
def get_sleep_imports(
    from_: Optional[str] = Query(None, alias="from"),
    to: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    current_user: User = Depends(resolve_user),
):
    parsed_user_id = current_user.id

    from_date = None
    to_date = None
    if from_ is not None:
        try:
            from_date = _date.fromisoformat(from_)
        except ValueError:
            raise HTTPException(status_code=422, detail={"field": "from", "error": "from must be a valid YYYY-MM-DD date"})
    if to is not None:
        try:
            to_date = _date.fromisoformat(to)
        except ValueError:
            raise HTTPException(status_code=422, detail={"field": "to", "error": "to must be a valid YYYY-MM-DD date"})

    valid_statuses = {"pending", "parsed", "merged", "rejected", "failed"}
    if status is not None and status not in valid_statuses:
        raise HTTPException(status_code=422, detail={"field": "status", "error": f"status must be one of {sorted(valid_statuses)}"})

    with Session(engine) as session:
        user = session.query(User).filter(User.id == parsed_user_id).first()
        if user is None:
            raise HTTPException(status_code=404, detail="user not found")

        q = session.query(SleepImport).filter(SleepImport.user_id == parsed_user_id)
        if from_date is not None:
            q = q.filter(SleepImport.import_date >= from_date)
        if to_date is not None:
            q = q.filter(SleepImport.import_date <= to_date)
        if status is not None:
            q = q.filter(SleepImport.import_status == status)
        rows = q.order_by(SleepImport.created_at.desc()).all()

        by_status: dict = {}
        earliest = None
        latest = None
        for r in rows:
            s = r.import_status
            by_status[s] = by_status.get(s, 0) + 1
            d = r.import_date.isoformat() if r.import_date else None
            if d is not None:
                if earliest is None or d < earliest:
                    earliest = d
                if latest is None or d > latest:
                    latest = d

        imports = [
            {
                "id": str(r.id),
                "source": r.source,
                "source_identifier": r.source_identifier,
                "import_date": r.import_date.isoformat() if r.import_date else None,
                "import_status": r.import_status,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ]

        return JSONResponse(
            status_code=200,
            content={
                "imports": imports,
                "count": len(imports),
                "summary": {
                    "total": len(imports),
                    "by_status": by_status,
                    "date_range": {"earliest": earliest, "latest": latest},
                },
            },
        )


# ── Feel entries ──────────────────────────────────────────────────────────────

class _FeelBody(BaseModel):
    user_id: Optional[str] = None
    feel_date: str
    workout_id: Optional[str] = None
    rpe_1_to_10: Optional[int] = None
    notes: Optional[str] = None


class _FeelPatchBody(BaseModel):
    workout_id: Optional[str] = None
    rpe_1_to_10: Optional[int] = None
    notes: Optional[str] = None
    feel_date: Optional[str] = None
    user_id: Optional[str] = None


def _feel_dict(row) -> dict:
    return {
        "id": str(row.id),
        "user_id": str(row.user_id),
        "feel_date": row.feel_date.isoformat(),
        "workout_id": str(row.workout_id) if row.workout_id else None,
        "rpe_1_to_10": row.rpe_1_to_10,
        "notes": row.notes,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@app.get("/api/feel")
def get_feel(
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    workout_id: Optional[str] = None,
    has_rpe: Optional[bool] = None,
    user: User = Depends(resolve_user),
):
    parsed_from = None
    if from_date is not None:
        try:
            parsed_from = _date.fromisoformat(from_date)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail={"field": "from", "error": "from must be a valid YYYY-MM-DD date"})

    parsed_to = None
    if to_date is not None:
        try:
            parsed_to = _date.fromisoformat(to_date)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail={"field": "to", "error": "to must be a valid YYYY-MM-DD date"})

    parsed_workout_id = None
    if workout_id is not None:
        try:
            parsed_workout_id = _uuid.UUID(workout_id)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="invalid workout_id format")

    with Session(engine) as session:
        q = session.query(WorkoutFeel).filter(WorkoutFeel.user_id == user.id)
        if parsed_from is not None:
            q = q.filter(WorkoutFeel.feel_date >= parsed_from)
        if parsed_to is not None:
            q = q.filter(WorkoutFeel.feel_date <= parsed_to)
        if parsed_workout_id is not None:
            q = q.filter(WorkoutFeel.workout_id == parsed_workout_id)
        if has_rpe is True:
            q = q.filter(WorkoutFeel.rpe_1_to_10.isnot(None))

        rows = q.order_by(WorkoutFeel.feel_date.desc(), WorkoutFeel.created_at.desc()).all()
        return JSONResponse({"entries": [_feel_dict(r) for r in rows], "count": len(rows)})


@app.patch("/api/feel/{feel_id}")
def patch_feel(feel_id: str, body: _FeelPatchBody, user: User = Depends(resolve_user)):
    if body.feel_date is not None or body.user_id is not None:
        raise HTTPException(
            status_code=422,
            detail={"field": "feel_date" if body.feel_date is not None else "user_id", "error": "field is immutable"},
        )

    try:
        fid = _uuid.UUID(feel_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feel_id")

    if body.rpe_1_to_10 is not None and not (1 <= body.rpe_1_to_10 <= 10):
        raise HTTPException(
            status_code=422,
            detail={"field": "rpe_1_to_10", "error": "rpe_1_to_10 must be an integer between 1 and 10"},
        )

    if body.notes is not None and len(body.notes) > 10_000:
        raise HTTPException(
            status_code=422,
            detail={"field": "notes", "error": "notes must not exceed 10,000 characters"},
        )

    parsed_workout_id = None
    _update_workout_id = False
    if body.workout_id is not None:
        _update_workout_id = True
        try:
            parsed_workout_id = _uuid.UUID(body.workout_id)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="invalid workout_id format")

    with Session(engine) as session:
        row = session.get(WorkoutFeel, fid)
        if row is None:
            raise HTTPException(status_code=404, detail="feel entry not found")
        if row.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")

        if _update_workout_id:
            workout = session.query(Workout).filter(Workout.id == parsed_workout_id).first()
            if workout is None or workout.user_id != row.user_id:
                raise HTTPException(status_code=404, detail="workout not found")
            row.workout_id = parsed_workout_id
        if body.rpe_1_to_10 is not None:
            row.rpe_1_to_10 = body.rpe_1_to_10
        if body.notes is not None:
            row.notes = body.notes

        from datetime import datetime, timezone as _tz
        row.updated_at = datetime.now(_tz.utc)
        session.commit()
        session.refresh(row)
        return JSONResponse(_feel_dict(row))


@app.delete("/api/feel/{feel_id}", status_code=204)
def delete_feel(feel_id: str, user: User = Depends(resolve_user)):
    try:
        fid = _uuid.UUID(feel_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid feel_id")
    with Session(engine) as session:
        row = session.get(WorkoutFeel, fid)
        if row is None:
            raise HTTPException(status_code=404, detail="feel entry not found")
        if row.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        session.delete(row)
        session.commit()
    return Response(status_code=204)


@app.post("/api/feel", status_code=201)
def post_feel(body: _FeelBody, user: User = Depends(resolve_user)):
    try:
        feel_date = _date.fromisoformat(body.feel_date)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=422,
            detail={"field": "feel_date", "error": "feel_date must be a valid YYYY-MM-DD date"},
        )

    today = _today_bkk()
    tomorrow = today + _timedelta(days=1)
    if feel_date > tomorrow:
        raise HTTPException(
            status_code=422,
            detail={"field": "feel_date", "error": "feel_date cannot be in the future"},
        )

    if body.rpe_1_to_10 is not None and not (1 <= body.rpe_1_to_10 <= 10):
        raise HTTPException(
            status_code=422,
            detail={"field": "rpe_1_to_10", "error": "rpe_1_to_10 must be an integer between 1 and 10"},
        )

    if body.rpe_1_to_10 is None and not body.notes:
        raise HTTPException(
            status_code=422,
            detail={"field": "rpe_1_to_10", "error": "At least one of rpe_1_to_10 or notes is required"},
        )

    if body.notes is not None and len(body.notes) > 10_000:
        raise HTTPException(
            status_code=422,
            detail={"field": "notes", "error": "notes must not exceed 10,000 characters"},
        )

    parsed_workout_id = None
    if body.workout_id is not None:
        try:
            parsed_workout_id = _uuid.UUID(body.workout_id)
        except (ValueError, AttributeError):
            raise HTTPException(status_code=400, detail="invalid workout_id format")

    with Session(engine) as session:
        if parsed_workout_id is not None:
            workout = session.query(Workout).filter(Workout.id == parsed_workout_id).first()
            if workout is None or workout.user_id != user.id:
                raise HTTPException(status_code=404, detail="workout not found")

        row = WorkoutFeel(
            user_id=user.id,
            feel_date=feel_date,
            workout_id=parsed_workout_id,
            rpe_1_to_10=body.rpe_1_to_10,
            notes=body.notes,
        )
        session.add(row)
        session.commit()
        session.refresh(row)

        if parsed_workout_id is None:
            try:
                auto_link_feel_entries(user.id, feel_date)
                session.refresh(row)
            except Exception as exc:
                _logging.getLogger(__name__).warning("auto_link_feel_entries failed: %s", exc)

        return JSONResponse(status_code=201, content=_feel_dict(row))


@app.post("/api/feel/auto-link")
def post_feel_auto_link(feel_date: str, user: User = Depends(resolve_user)):
    try:
        parsed_date = _date.fromisoformat(feel_date)
    except (ValueError, TypeError):
        raise HTTPException(status_code=422, detail={"field": "feel_date", "error": "feel_date must be YYYY-MM-DD"})
    linked = auto_link_feel_entries(user.id, parsed_date)
    return JSONResponse({"linked": linked})


@app.get("/api/feel/summary")
def get_feel_summary(
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    user: User = Depends(resolve_user),
):

    parsed_from = None
    if from_date is not None:
        try:
            parsed_from = _date.fromisoformat(from_date)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail={"field": "from", "error": "from must be a valid YYYY-MM-DD date"})

    parsed_to = None
    if to_date is not None:
        try:
            parsed_to = _date.fromisoformat(to_date)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail={"field": "to", "error": "to must be a valid YYYY-MM-DD date"})

    with Session(engine) as session:
        q = session.query(WorkoutFeel).filter(WorkoutFeel.user_id == user.id)
        if parsed_from is not None:
            q = q.filter(WorkoutFeel.feel_date >= parsed_from)
        if parsed_to is not None:
            q = q.filter(WorkoutFeel.feel_date <= parsed_to)

        rows = q.all()
        total = len(rows)

        if total == 0:
            return JSONResponse({
                "total_entries": 0,
                "linked_to_workouts": 0,
                "standalone": 0,
                "avg_rpe": None,
                "min_rpe": None,
                "max_rpe": None,
                "rpe_distribution": {},
                "entries_with_notes": 0,
                "avg_notes_length_chars": None,
                "date_range": {"first": None, "last": None},
            })

        linked = sum(1 for r in rows if r.workout_id is not None)
        standalone = total - linked
        rpe_rows = [r.rpe_1_to_10 for r in rows if r.rpe_1_to_10 is not None]
        avg_rpe = round(sum(rpe_rows) / len(rpe_rows), 2) if rpe_rows else None
        min_rpe = min(rpe_rows) if rpe_rows else None
        max_rpe = max(rpe_rows) if rpe_rows else None
        rpe_dist: dict = {}
        for v in rpe_rows:
            rpe_dist[str(v)] = rpe_dist.get(str(v), 0) + 1

        notes_rows = [r.notes for r in rows if r.notes]
        entries_with_notes = len(notes_rows)
        avg_notes_len = round(sum(len(n) for n in notes_rows) / len(notes_rows), 2) if notes_rows else None

        dates = [r.feel_date for r in rows]
        first_date = min(dates).isoformat()
        last_date = max(dates).isoformat()

        return JSONResponse({
            "total_entries": total,
            "linked_to_workouts": linked,
            "standalone": standalone,
            "avg_rpe": avg_rpe,
            "min_rpe": min_rpe,
            "max_rpe": max_rpe,
            "rpe_distribution": rpe_dist,
            "entries_with_notes": entries_with_notes,
            "avg_notes_length_chars": avg_notes_len,
            "date_range": {"first": first_date, "last": last_date},
        })


def _make_preview(notes: str, query: str, window: int = 80) -> str:
    lower = notes.lower()
    idx = lower.find(query.lower())
    if idx == -1:
        return notes[:window * 2]
    start = max(0, idx - window // 2)
    end = min(len(notes), idx + len(query) + window // 2)
    snippet = notes[start:end]
    # replace match within snippet (case-preserving)
    rel = idx - start
    matched_text = snippet[rel: rel + len(query)]
    preview = snippet[:rel] + f"**{matched_text}**" + snippet[rel + len(query):]
    if start > 0:
        preview = "..." + preview
    if end < len(notes):
        preview = preview + "..."
    return preview


@app.get("/api/feel/search")
def get_feel_search(
    q: str,
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    user: User = Depends(resolve_user),
):
    if len(q) < 2:
        raise HTTPException(status_code=422, detail={"field": "q", "error": "q must be at least 2 characters"})

    parsed_from = None
    if from_date is not None:
        try:
            parsed_from = _date.fromisoformat(from_date)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail={"field": "from", "error": "from must be a valid YYYY-MM-DD date"})

    parsed_to = None
    if to_date is not None:
        try:
            parsed_to = _date.fromisoformat(to_date)
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail={"field": "to", "error": "to must be a valid YYYY-MM-DD date"})

    with Session(engine) as session:
        query_obj = session.query(WorkoutFeel).filter(
            WorkoutFeel.user_id == user.id,
            WorkoutFeel.notes.ilike(f"%{q}%"),
        )
        if parsed_from is not None:
            query_obj = query_obj.filter(WorkoutFeel.feel_date >= parsed_from)
        if parsed_to is not None:
            query_obj = query_obj.filter(WorkoutFeel.feel_date <= parsed_to)

        rows = (
            query_obj
            .order_by(WorkoutFeel.feel_date.desc(), WorkoutFeel.created_at.desc())
            .limit(50)
            .all()
        )

        results = []
        for r in rows:
            entry = _feel_dict(r)
            entry["preview"] = _make_preview(r.notes, q) if r.notes else ""
            results.append(entry)

        return JSONResponse({"results": results, "count": len(results)})


# ── Training Load (CTL / ATL / TSB) ──────────────────────────────────────────


def _load_interpretation(ctl: float, atl: float, tsb: float) -> str:
    # inclusive thresholds per #259 TSB interpretation spec
    if tsb >= 5:
        label = "Fresh"
    elif tsb >= -5:
        label = "Neutral"
    elif tsb >= -15:
        label = "Productive (high load)"
    else:
        label = "Overreached (high risk)"

    if ctl > 60:
        return f"{label}, well-trained"
    elif ctl < 30:
        return f"{label}, undertrained"
    return label


@app.get("/api/training-load/current")
def get_training_load_current(
    as_of: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    try:
        as_of_date = _date.fromisoformat(as_of) if as_of else _today_bkk()
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid as_of date; use YYYY-MM-DD")

    with Session(engine) as session:
        if session.query(User).filter(User.id == uid).first() is None:
            raise HTTPException(status_code=404, detail="User not found")

    load = current_load(str(uid), as_of=as_of_date)
    ctl = round(load["ctl"], 1)
    atl = round(load["atl"], 1)
    tsb = round(load["tsb"], 1)

    return JSONResponse({
        "date": load["date"].isoformat(),
        "ctl": ctl,
        "atl": atl,
        "tsb": tsb,
        "interpretation": _load_interpretation(ctl, atl, tsb),
    })


@app.get("/api/training-load")
def get_training_load(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    today = _today_bkk()
    try:
        from_d = _date.fromisoformat(from_date) if from_date else today - _timedelta(days=90)
        to_d = _date.fromisoformat(to_date) if to_date else today
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date format; use YYYY-MM-DD")

    if from_d > to_d:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")

    if (to_d - from_d).days > 365:
        raise HTTPException(status_code=422, detail="Date range must not exceed 365 days")

    with Session(engine) as session:
        if session.query(User).filter(User.id == uid).first() is None:
            raise HTTPException(status_code=404, detail="User not found")

    # Single source of truth: get_snapshot_series() (training_load.py) — no
    # more inline hardcoded-42/7, cold-starts-at-0 recompute for missing
    # dates; every day gets a real, calibration-aware, snapshot-cached value.
    to_d_capped = min(to_d, today)
    series = get_snapshot_series(str(uid), from_d, to_d_capped) if from_d <= to_d_capped else []
    curves_out = [
        {
            "date": row["date"].isoformat(),
            "tss": row["tss"],
            "ctl": round(row["ctl"], 1),
            "atl": round(row["atl"], 1),
            "tsb": round(row["tsb"], 1),
        }
        for row in series
    ]

    return JSONResponse({
        "curves": curves_out,
        "current": curves_out[-1] if curves_out else None,
        "as_of": to_d.isoformat(),
    })


@app.get("/api/training-load/weekly")
def get_training_load_weekly(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    current_user: User = Depends(resolve_user),
):
    """Return weekly TSS/distance aggregates for the volume chart.

    Each week bucket contains only run_tss, strength_tss, total_tss, and
    total_distance_km — no per-workout serialization.  Week boundaries are
    Monday-to-Sunday (Bangkok semantics via weekly_rollup).
    """
    from backend.services.weekly_rollup import bangkok_week_start
    from backend.services.week_view import week_views

    uid = current_user.id
    today = _today_bkk()

    try:
        from_d = _date.fromisoformat(from_date) if from_date else today - _timedelta(days=90)
        to_d = _date.fromisoformat(to_date) if to_date else today
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date format; use YYYY-MM-DD")

    if from_d > to_d:
        raise HTTPException(status_code=422, detail="'from' must not be after 'to'")

    if (to_d - from_d).days > 365:
        raise HTTPException(status_code=422, detail="Date range cannot exceed 365 days")

    rollups = week_views(str(uid), bangkok_week_start(from_d), bangkok_week_start(to_d), today=today)
    weeks = []
    for row in rollups:
        strength_tss = round(row["tss_strength"] + row["tss_support_other"], 2)
        weeks.append({
            "week_start": row["week_start"],
            "run_tss": row["tss_run"],
            "strength_tss": strength_tss,
            "total_tss": row["tss_total"],
            "total_distance_km": row["distance_km"],
        })

    return JSONResponse({"weeks": weeks})


@app.get("/api/weekly-rollup")
@_query_logged("/api/weekly-rollup")
def get_weekly_rollup_endpoint(
    request: Request,
    week_start: Optional[str] = Query(default=None),
    from_week: Optional[str] = Query(default=None, alias="from"),
    to_week: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    """Canonical week totals for plan/log headers (revamp P0-4)."""
    from backend.services.log_etag import etag_headers, not_modified, not_modified_response, range_etag
    from backend.services.weekly_rollup import (
        next_race_brief,
        upcoming_races_brief,
        normalize_week_start,
    )
    from backend.services.week_view import week_view, week_views

    today = _today_bkk()
    if week_start is not None:
        try:
            ws = normalize_week_start(_date.fromisoformat(week_start))
        except ValueError:
            raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
        we = ws + _timedelta(days=6)
        params = f"week_start={ws.isoformat()}"
        with Session(engine) as session:
            etag = range_etag(session, user.id, ws, we, today, params)
            if not_modified(request, etag):
                return not_modified_response(etag)
            body = week_view(session, user.id, ws, today=today)
        return JSONResponse(body, headers=etag_headers(etag))

    if from_week is not None and to_week is not None:
        try:
            fw = normalize_week_start(_date.fromisoformat(from_week))
            tw = normalize_week_start(_date.fromisoformat(to_week))
        except ValueError:
            raise HTTPException(status_code=422, detail="from/to must be YYYY-MM-DD")
        we = tw + _timedelta(days=6)
        params = f"from={fw.isoformat()}&to={tw.isoformat()}"
        with Session(engine) as session:
            etag = range_etag(session, user.id, fw, we, today, params)
            if not_modified(request, etag):
                return not_modified_response(etag)
            from backend.services.revamp_plan_settings import plan_context

            block_start = None
            try:
                ctx = plan_context(session, user.id, today=today)
                bs = ctx.get("block_start") if ctx else None
                if bs is not None:
                    block_start = bs.isoformat() if hasattr(bs, "isoformat") else str(bs)
            except Exception:
                block_start = None
            body = {
                "weeks": [
                    w
                    for w in week_views(str(user.id), fw, tw, session=session, today=today)
                ],
                "next_race": next_race_brief(session, user.id, today),
                "upcoming_races": upcoming_races_brief(session, user.id, today),
                "block_start": block_start,
            }
        return JSONResponse(body, headers=etag_headers(etag))

    ws = normalize_week_start(today)
    we = ws + _timedelta(days=6)
    params = "default"
    with Session(engine) as session:
        etag = range_etag(session, user.id, ws, we, today, params)
        if not_modified(request, etag):
            return not_modified_response(etag)
        body = week_view(session, user.id, ws, today=today)
    return JSONResponse(body, headers=etag_headers(etag))


@app.get("/api/training/month")
@_query_logged("/api/training/month")
def get_training_month(
    request: Request,
    month: str = Query(..., description="YYYY-MM"),
    include_skipped: bool = Query(default=False),
    user: User = Depends(resolve_user),
):
    """Month board grid (revamp P1-3): full Mon–Sun weeks overlapping the month."""
    from backend.services.log_etag import etag_headers, not_modified, not_modified_response, range_etag
    from backend.services.training_month import grid_range

    try:
        parts = month.strip().split("-")
        if len(parts) != 2:
            raise ValueError
        y, m = int(parts[0]), int(parts[1])
        anchor = _date(y, m, 1)
    except (ValueError, TypeError):
        raise HTTPException(status_code=422, detail="month must be YYYY-MM")
    today = _today_bkk()
    grid_start, grid_end = grid_range(anchor)
    params = f"month={month.strip()}&include_skipped={int(include_skipped)}"
    with Session(engine) as session:
        etag = range_etag(session, user.id, grid_start, grid_end, today, params)
        if not_modified(request, etag):
            return not_modified_response(etag)
        payload = _training_month(session, user.id, anchor, today=today, include_skipped=include_skipped)
    return JSONResponse(payload, headers=etag_headers(etag))


@app.post("/api/training-load/recompute")
def recompute_training_load(
    from_date: str = Query(alias="from"),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    try:
        from_d = _date.fromisoformat(from_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid from date; use YYYY-MM-DD")

    today = _today_bkk()
    if from_d > today:
        raise HTTPException(status_code=422, detail="'from' must not be in the future")

    with Session(engine) as session:
        if session.query(User).filter(User.id == uid).first() is None:
            raise HTTPException(status_code=404, detail="User not found")

    # Single source of truth: get_snapshot_series() — was a hand-rolled
    # duplicate of daily_update()'s math (hardcoded 42/7, no calibration, no
    # ACWR, seeded from only the PRIOR day's snapshot instead of a full
    # 180-day warmup) that could silently write a bad row into the same
    # cache current_load() trusts. See docs/calculations/training-load.md.
    rows = get_snapshot_series(str(uid), from_d, today)

    return JSONResponse({
        "recomputed": len(rows),
        "from": from_d.isoformat(),
        "to": today.isoformat(),
    })


@app.post("/api/training-load/refresh")
def refresh_training_load(
    target_date: Optional[str] = Query(default=None, alias="date"),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    today = _today_bkk()
    try:
        target = _date.fromisoformat(target_date) if target_date else today
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date; use YYYY-MM-DD")

    if target > today:
        raise HTTPException(status_code=422, detail="date cannot be in the future")

    with Session(engine) as session:
        if session.query(User).filter(User.id == uid).first() is None:
            raise HTTPException(status_code=404, detail="User not found")

    result = daily_update(str(uid), target)
    return JSONResponse({
        "date": result["date"].isoformat(),
        "tss": result["tss"],
        "ctl": result["ctl"],
        "atl": result["atl"],
        "tsb": result["tsb"],
        "acwr": result["acwr"],
    })


@app.post("/api/training-load/backfill")
def backfill_training_load(
    from_date: str = Query(alias="from"),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    try:
        from_d = _date.fromisoformat(from_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid from date; use YYYY-MM-DD")

    today = _today_bkk()
    if from_d > today:
        raise HTTPException(status_code=422, detail="'from' must not be in the future")

    with Session(engine) as session:
        if session.query(User).filter(User.id == uid).first() is None:
            raise HTTPException(status_code=404, detail="User not found")

    # Single source of truth: get_snapshot_series() — was a byte-for-byte
    # duplicate of recompute_training_load's own hand-rolled math (see that
    # endpoint's comment); consolidated into the same canonical path.
    rows = get_snapshot_series(str(uid), from_d, today)

    return JSONResponse({
        "backfilled": len(rows),
        "from": from_d.isoformat(),
        "to": today.isoformat(),
    })


# ── Daily load series ─────────────────────────────────────────────────────────

@app.get("/api/training/daily-load")
def get_training_daily_load(
    start: Optional[str] = Query(default=None),
    end: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    uid = current_user.id

    if start is None or end is None:
        missing = []
        if start is None:
            missing.append("start")
        if end is None:
            missing.append("end")
        reason = f"Missing required query parameter(s): {', '.join(missing)}"
        return JSONResponse(status_code=400, content={"results": [], "reason": reason})

    try:
        start_d = _date.fromisoformat(start)
    except ValueError:
        return JSONResponse(status_code=400, content={"results": [], "reason": f"start is not a valid ISO-8601 date: {start!r}"})

    try:
        end_d = _date.fromisoformat(end)
    except ValueError:
        return JSONResponse(status_code=400, content={"results": [], "reason": f"end is not a valid ISO-8601 date: {end!r}"})

    if start_d > end_d:
        reason = f"start ({start}) must not be after end ({end})"
        return JSONResponse(status_code=400, content={"results": [], "reason": reason})

    with Session(engine) as session:
        rows = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= start_d,
                Workout.workout_date <= end_d,
            )
            .order_by(Workout.workout_date)
            .all()
        )
        workouts = [
            {
                "id": str(r.id),
                "date": r.workout_date.isoformat(),
                "tss": float(r.tss) if r.tss is not None else None,
            }
            for r in rows
        ]

    result = _daily_load_series(workouts, start, end)
    return JSONResponse(result)


@app.get("/api/training/verdict-history")
def get_verdict_history(
    from_: Optional[str] = Query(default=None, alias="from"),
    to: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    """Return the persisted daily verdict + inputs series for the session user.

    Query params: from (ISO date, inclusive) and to (ISO date, inclusive).
    Returns a list of verdict_history rows ordered by date ascending.
    """
    if from_ is None or to is None:
        missing = []
        if from_ is None:
            missing.append("from")
        if to is None:
            missing.append("to")
        raise HTTPException(
            status_code=400,
            detail=f"Missing required query parameter(s): {', '.join(missing)}",
        )
    try:
        from_date = _date.fromisoformat(from_)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"'from' is not a valid ISO-8601 date: {from_!r}")
    try:
        to_date = _date.fromisoformat(to)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"'to' is not a valid ISO-8601 date: {to!r}")

    with Session(engine) as db:
        rows = (
            db.query(VerdictHistory)
            .filter(
                VerdictHistory.user_id == current_user.id,
                VerdictHistory.verdict_date >= from_date,
                VerdictHistory.verdict_date <= to_date,
            )
            .order_by(VerdictHistory.verdict_date)
            .all()
        )
    return JSONResponse([
        {
            "verdict_date": row.verdict_date.isoformat(),
            "verdict": row.verdict,
            "modifiers": row.modifiers,
            "readiness": row.readiness,
            "ctl": row.ctl,
            "atl": row.atl,
            "tsb": row.tsb,
            "acwr": row.acwr,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ])


@app.get("/api/athletes/{athlete_id}/daily-load")
def get_athlete_daily_load(
    athlete_id: str,
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    current_user: User = Depends(resolve_user),
):
    """Return per-day training load aggregates for an athlete.

    Validates date params first (400 on failure), then checks athlete
    exists (404 if not), then delegates computation to daily_load_series.
    """
    try:
        if _uuid.UUID(athlete_id) != current_user.id:
            raise HTTPException(status_code=404, detail="Athlete not found")
    except ValueError:
        raise HTTPException(status_code=404, detail="Athlete not found")
    if start_date is None or end_date is None:
        missing = []
        if start_date is None:
            missing.append("start_date")
        if end_date is None:
            missing.append("end_date")
        raise HTTPException(
            status_code=400,
            detail=f"Missing required query parameter(s): {', '.join(missing)}",
        )

    try:
        start_d = _date.fromisoformat(start_date)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"start_date is not a valid ISO-8601 date: {start_date!r}",
        )

    try:
        end_d = _date.fromisoformat(end_date)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"end_date is not a valid ISO-8601 date: {end_date!r}",
        )

    if start_d > end_d:
        raise HTTPException(
            status_code=400,
            detail=f"start_date ({start_date}) must not be after end_date ({end_date})",
        )

    uid = current_user.id

    with Session(engine) as session:
        athlete = session.get(User, uid)
        if athlete is None:
            raise HTTPException(status_code=404, detail="Athlete not found")

        rows = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= start_d,
                Workout.workout_date <= end_d,
            )
            .order_by(Workout.workout_date)
            .all()
        )
        workouts = [
            {
                "id": str(r.id),
                "date": r.workout_date.isoformat(),
                "tss": float(r.tss) if r.tss is not None else None,
            }
            for r in rows
        ]

    result = _daily_load_series(workouts, start_date, end_date)
    return JSONResponse(result)


# ── Today's training recommendation ──────────────────────────────────────────

@app.get("/api/training/today-recommendation")
def get_today_recommendation(user: User = Depends(resolve_user)):
    """Deterministic keep / downgrade / rest / no_plan recommendation for today.

    Combines today's planned session, today's canonical readiness score, and
    the current training-load verdict to answer the morning question:
    "should I still do today's workout?" Returns a display-only recommendation
    with a one-line reason and an optional apply_patch for one-tap downgrade.

    Inputs returned alongside the recommendation (for transparency):
      readiness   — today's DailyReadiness score (null when not yet logged)
      verdict     — back_off | hold | build (from training_load)
      active_injuries — the user's active injury_log entries ({kind, severity});
                        an active injury makes the engine recommend rest
    """
    from backend.services.today_recommendation import compute_today_recommendation
    from backend.utils.time import today_bangkok

    today = today_bangkok()
    uid = user.id

    with Session(engine) as db:
        # Today's planned session (first non-rest, else first, else None)
        planned_rows = (
            db.query(PlannedSession)
            .filter(
                PlannedSession.status != "draft",
                PlannedSession.user_id == uid,
                PlannedSession.planned_date == today,
                PlannedSession.status.in_(["planned", "needs_review"]),
            )
            .order_by(PlannedSession.created_at)
            .all()
        )
        non_rest = [p for p in planned_rows if p.session_type != "rest"]
        planned = non_rest[0] if non_rest else (planned_rows[0] if planned_rows else None)

        # Today's readiness score from DailyReadiness (canonical, pre-computed)
        readiness_row = (
            db.query(DailyReadiness)
            .filter(DailyReadiness.user_id == uid, DailyReadiness.date == today)
            .first()
        )
        readiness_score = float(readiness_row.score) if readiness_row else None
        # Real active injuries — same source the verdict computation uses.
        # (Was hardcoded [] while the sibling verdict path already consumed
        # this data, so an active injury never triggered the engine's own
        # "rest" rule.)
        active_injuries = _fetch_active_injuries_for_verdict(uid, db)

    verdict_result = _resolve_current_verdict(uid, today)
    verdict = verdict_result["verdict"]

    rec = compute_today_recommendation(
        session_type=planned.session_type if planned else None,
        session_name=planned.name if planned else None,
        session_structure=planned.structure if planned else None,
        readiness_score=readiness_score,
        verdict=verdict,
        active_injuries=active_injuries,
    )

    planned_dict = None
    if planned is not None:
        planned_dict = {
            "id": str(planned.id),
            "planned_date": str(planned.planned_date),
            "session_type": planned.session_type,
            "name": planned.name,
            "structure": planned.structure,
            "status": planned.status,
        }

    return JSONResponse({
        "recommendation": rec["recommendation"],
        "reason": rec["reason"],
        "apply_patch": rec["apply_patch"],
        "planned_session": planned_dict,
        "inputs": {
            "readiness": readiness_score,
            "verdict": verdict,
            "active_injuries": active_injuries,
        },
    })


# ── Run Form Metrics ─────────────────────────────────────────────────────────

_FORM_METRICS_ROLLING_DAYS = 28


def _rolling_mean(values: list, window: int = _FORM_METRICS_ROLLING_DAYS) -> list:
    """Return a date-based trailing-window simple mean for each position in values.

    values is a list of (run_date, float|None) tuples sorted ascending.
    run_date may be a datetime.date or an ISO-format string.
    For each row, includes only entries whose date is within (window - 1) calendar
    days of that row's date (i.e. the inclusive [date - 27d, date] window for a
    28-day window). Returns a list of float|None — None when no non-null values
    exist in window.
    """
    def _as_date(d):
        if isinstance(d, _date):
            return d
        return _date.fromisoformat(d)

    out = []
    cutoff_delta = _timedelta(days=window - 1)
    for i, (rd, _) in enumerate(values):
        current_date = _as_date(rd)
        earliest = current_date - cutoff_delta
        window_vals = [
            v2
            for rd2, v2 in values[: i + 1]
            if v2 is not None and _as_date(rd2) >= earliest
        ]
        out.append(round(sum(window_vals) / len(window_vals), 4) if window_vals else None)
    return out


@app.get("/api/training/form-metrics")
def get_run_form_metrics(
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    user: User = Depends(resolve_user),
):
    """Per-run Stryd running-dynamics series with 28-calendar-day rolling means.

    Query params (both optional):
        from  YYYY-MM-DD  start of range (default: 90 days ago)
        to    YYYY-MM-DD  end of range   (default: today)

    Response:
        runs           list of per-run objects sorted by run_date asc
        rolling_means  28-calendar-day trailing means for each metric at each date
                       position (only entries within the preceding 27 days are included)
    """
    today = _today_bkk()
    if from_date is None and to_date is None:
        from_d = today - _timedelta(days=89)
        to_d = today
    else:
        try:
            from_d = _date.fromisoformat(from_date) if from_date else today - _timedelta(days=89)
            to_d = _date.fromisoformat(to_date) if to_date else today
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid date format; use YYYY-MM-DD")

    if from_d > to_d:
        raise HTTPException(status_code=422, detail="from must not be after to")
    if (to_d - from_d).days > 365:
        raise HTTPException(status_code=422, detail="Date range cannot exceed 365 days")

    uid = user.id
    with Session(engine) as session:
        rows = (
            session.query(RunFormMetrics)
            .filter(
                RunFormMetrics.user_id == uid,
                RunFormMetrics.run_date >= from_d,
                RunFormMetrics.run_date <= to_d,
            )
            .order_by(RunFormMetrics.run_date.asc())
            .all()
        )

    def _f(v):
        return float(v) if v is not None else None

    runs = [
        {
            "run_date": row.run_date.isoformat(),
            "stryd_activity_pk": str(row.stryd_activity_pk),
            "workout_id": str(row.workout_id) if row.workout_id else None,
            "gct_ms": _f(row.gct_ms),
            "lss_kn_m": _f(row.lss_kn_m),
            "vertical_oscillation_cm": _f(row.vertical_oscillation_cm),
            "cadence_spm": _f(row.cadence_spm),
            "power_w": _f(row.power_w),
        }
        for row in rows
    ]

    metrics = ["gct_ms", "lss_kn_m", "vertical_oscillation_cm", "cadence_spm", "power_w"]
    rolling_means: dict[str, list] = {}
    for m in metrics:
        series = [(r["run_date"], r[m]) for r in runs]
        rolling_means[m] = _rolling_mean(series)

    return JSONResponse({
        "from": from_d.isoformat(),
        "to": to_d.isoformat(),
        "runs": runs,
        "rolling_means": rolling_means,
    })


# ── Structural dose endpoint (issue #1369) ────────────────────────────────────

@app.get("/api/training/structural-dose")
def get_structural_dose(
    weeks: int = Query(default=8, ge=1, le=52),
    user: User = Depends(resolve_user),
):
    """Per-week plyo and strength dose stats for the session user.

    Query params:
      weeks (int, default 8, 1–52): number of ISO weeks to include (most-recent week first).

    Response shape:
    {
      "weeks": int,
      "window_start": "YYYY-MM-DD",   # Monday of the oldest week
      "window_end": "YYYY-MM-DD",     # today (inclusive)
      "weekly": [
        {
          "week_start": "YYYY-MM-DD",          # Monday of this ISO week (oldest→newest)
          "plyo_sessions": int,                # count of plyo_sessions rows
          "foot_contacts": int,                # sum of foot_contacts
          "dominant_plyo_phase": str | null,   # "intro" | "build" | "maintain" | null
          "strength_days": int                 # unique dates with ≥1 strength record
        },
        ...
      ],
      "last_plyo_days_ago": int | null,        # days since last plyo session; null = never
      "last_strength_days_ago": int | null,    # days since last strength day; null = never
      "foot_contact_trend": "rising" | "flat" | "falling"
                                               # 4-week FC trend, FC_TREND_THRESHOLD absolute delta
    }

    Strength de-dup rule: A date counts as 1 strength_day regardless of whether
    it has rows in strength_sessions, workouts (workout_type='strength'), or both.
    """
    from backend.services.structural_dose import compute_structural_dose
    from backend.utils.time import today_bangkok

    today = today_bangkok()
    with Session(engine) as db:
        result = compute_structural_dose(db, user.id, today, weeks=weeks)
    return JSONResponse(result)


@app.get("/api/training/muscle-load")
def get_muscle_load(
    weeks: int = Query(default=8, ge=1, le=52),
    current_user: User = Depends(resolve_user),
):
    """Per-muscle-group acute/chronic load, ACWR, and classification (issue #1380).

    Query params:
        weeks  Number of weeks for the charting series (1–52, default 8)

    Response:
        as_of          ISO date (today in Bangkok TZ)
        groups         per-group stats: acute_7d, chronic_28d, acwr, classification,
                       injured, source_breakdown
        weekly_series  list of {week_start, week_end, groups} — length = weeks
        unclassified   exercise names used in the window with no catalog entry
    """
    from backend.services.muscle_load_acwr import (
        compute as _compute_muscle_load,
        sort_groups_worst_first as _sort_groups,
    )

    today = _today_bkk()
    payload = _compute_muscle_load(current_user.id, today, weeks=weeks)
    payload["sorted_groups"] = _sort_groups(payload["groups"])
    return JSONResponse(payload)


# ── Plan-guard check (issue #1383) ────────────────────────────────────────────

class PlanCheckIn(BaseModel):
    session_type: str
    structure: Optional[dict] = None


@app.post("/api/training/plan-check")
def post_plan_check(body: PlanCheckIn, current_user: User = Depends(resolve_user)):
    """Muscle-aware planning guard: check a planned session draft against the
    user's current muscle-group classifications.

    Request body:
        session_type  — run | plyo | strength | rest | stretch
        structure     — optional planned-session structure dict (exercises/blocks)

    Response:
        warnings     — [{muscle_group, classification, message}]
                       Fired when a dominant group (share >= threshold) is
                       overused or injured.
        suggestions  — [{muscle_group, reason}]
                       Untrained priority groups the session could target
                       (strength) or empty for run/plyo.

    Always 200 — warnings are informational, never blocking.
    """
    from backend.services.muscle_load_acwr import compute as _compute_muscle_load
    from backend.services.plan_guard import (
        check_session as _check,
        estimate_session_footprint as _footprint,
        extract_strength_exercise_names as _ex_names,
        fetch_catalog_for_exercises as _fetch_catalog,
    )

    stype = (body.session_type or "").strip().lower()
    if stype not in _PLANNED_SESSION_TYPES:
        raise HTTPException(
            status_code=422,
            detail={"field": "session_type", "error": "must be one of: " + ", ".join(sorted(_PLANNED_SESSION_TYPES))},
        )

    today = _today_bkk()

    # Fetch current muscle classifications (one DB call covers all groups)
    muscle_payload = _compute_muscle_load(current_user.id, today)
    group_stats = muscle_payload.get("groups", {})

    # Build catalog only for strength sessions with named exercises
    catalog = None
    if stype == "strength":
        names = _ex_names(body.structure)
        if names:
            catalog = _fetch_catalog(names)

    fp = _footprint(stype, body.structure, catalog=catalog)
    result = _check(stype, fp, group_stats)
    return JSONResponse(result)


# ── Admin surface (/admin*, /api/admin/*) ──────────────────────────────────────
# Moved to backend/routers/admin.py (mounted below via app.include_router) so
# both this app and backend/worker_app.py can serve the admin surface.


# ── Sync status endpoint ───────────────────────────────────────────────────────


def _sync_status_with_providers(user: User, payload: dict) -> dict:
    """Attach revamp per-provider sync fields without breaking legacy readers."""
    out = dict(payload)
    try:
        with Session(engine) as session:
            out["providers"] = _sync_build_providers(session, user.id, job_snapshot=out)
        _decorate_sync_status(out)
    except Exception as exc:
        _logging.getLogger(__name__).warning("sync_status providers failed: %s", exc)
    return out


@app.get("/api/sync/status")
async def get_sync_status(user: User = Depends(resolve_user)):
    from backend.services.sync_provider_status import snapshot_is_live_sync as _snapshot_is_live_sync

    job = _sync_jobs.snapshot(user.id)
    if job is not None:
        serialized = {
            **job,
            "started_at": job["started_at"].isoformat() if job["started_at"] else None,
            "finished_at": job["finished_at"].isoformat() if job["finished_at"] else None,
        }
        if job.get("status") != "running" or _snapshot_is_live_sync(serialized):
            return JSONResponse(_sync_status_with_providers(user, serialized))

    # No in-process job — check worker_job_runs for a delegated job.
    from backend.models import WorkerJobRun as _WorkerJobRun
    from sqlalchemy import select as _sel, or_ as _or
    from datetime import datetime, timezone as _tz, timedelta as _td
    _recent = datetime.now(_tz.utc) - _td(minutes=10)
    _running_max = datetime.now(_tz.utc) - _td(hours=2)
    try:
        with Session(engine) as _db:
            wjr = _db.execute(
                _sel(_WorkerJobRun)
                .where(_WorkerJobRun.user_id == user.id)
                .where(
                    _or(
                        # A crashed worker can leave status=running forever.
                        (_WorkerJobRun.status == "running") & (_WorkerJobRun.started_at >= _running_max),
                        _WorkerJobRun.started_at >= _recent,
                    )
                )
                .order_by(_WorkerJobRun.started_at.desc())
                .limit(1)
            ).scalar_one_or_none()
        if wjr is not None:
            wjr_payload = {
                "status": wjr.status,
                "phase": wjr.phase,
                "source": "worker",
                "job_type": wjr.job_type,
                "items_synced": wjr.items_synced,
                "error": wjr.error,
                "started_at": wjr.started_at.isoformat() if wjr.started_at else None,
                "finished_at": wjr.finished_at.isoformat() if wjr.finished_at else None,
            }
            live = (wjr.status or "").lower() in ("running", "pending")
            if not live or _snapshot_is_live_sync(wjr_payload):
                return JSONResponse(_sync_status_with_providers(user, wjr_payload))
    except Exception as _wjr_exc:
        _logging.getLogger(__name__).warning(
            "sync_status: worker_job_runs query failed: %s", _wjr_exc
        )

    # Phase 3: a queued/running job in the pull queue (e.g. a full sync waiting
    # for the worker to claim it) surfaces as "pending" so the nav bar reflects
    # work that hasn't started executing yet. A running worker_job_run above
    # already returned; this catches the pre-claim window.
    try:
        from backend.services import job_queue as _jq
        pending = _jq.pending_for_user(user.id)
        if pending is not None:
            q_payload = {
                "status": "pending" if pending["status"] == "queued" else "running",
                "source": "queue",
                "job_type": pending["job_type"],
                "enqueued_at": pending["created_at"].isoformat() if pending["created_at"] else None,
            }
            if _snapshot_is_live_sync(q_payload):
                return JSONResponse(_sync_status_with_providers(user, q_payload))
    except Exception:
        pass

    return JSONResponse(_sync_status_with_providers(user, {"status": "idle"}))


@app.get("/api/queue")
def get_queue(limit: int = 25, user: User = Depends(resolve_user)):
    """The signed-in user's recent pull-queue jobs (Settings → Queue tab).

    User-isolated by payload user_id — never another user's rows, and batch jobs
    (no user_id) are excluded. Read-only."""
    limit = max(1, min(int(limit or 25), 100))
    try:
        from backend.services import job_queue as _jq
        rows = _jq.list_for_user(user.id, limit=limit)
    except Exception:
        _logging.getLogger(__name__).warning("queue list failed for %s", user.id, exc_info=True)
        rows = []

    def _dt(v):
        return v.isoformat() if v is not None else None

    jobs = [
        {
            "id": str(r["id"]),
            "job_type": r["job_type"],
            "status": r["status"],
            "attempts": r["attempts"],
            "max_attempts": r["max_attempts"],
            "enqueued_by": r["enqueued_by"],
            "created_at": _dt(r["created_at"]),
            "started_at": _dt(r["started_at"]),
            "finished_at": _dt(r["finished_at"]),
            "error": r["error"],
        }
        for r in rows
    ]
    return JSONResponse({"jobs": jobs})


@app.get("/api/sync/history")
def get_sync_history(
    user: User = Depends(resolve_user),
    user_id: Optional[_uuid.UUID] = Query(None),
    source: Optional[str] = Query(None),
    limit: int = Query(20),
):
    """Return paginated SyncJob history. Requires auth; 403 if requesting another user without admin."""
    from sqlalchemy import select as _sel

    if limit > 100:
        raise HTTPException(status_code=400, detail="limit cannot exceed 100")

    target_uid = user_id if user_id is not None else user.id
    if target_uid != user.id and not bool(user.is_admin):
        raise HTTPException(status_code=403, detail="Forbidden")

    with Session(engine) as session:
        q = _sel(SyncJob).where(SyncJob.user_id == target_uid)
        if source is not None:
            q = q.where(SyncJob.source == source)
        q = q.order_by(SyncJob.started_at.desc()).limit(limit)
        rows = session.execute(q).scalars().all()

    def _job_dict(job: SyncJob) -> dict:
        finished = job.completed_at
        started = job.started_at
        duration = (
            (finished - started).total_seconds()
            if finished is not None and started is not None
            else None
        )
        return {
            "id": str(job.id),
            "user_id": str(job.user_id),
            "source": job.source,
            "job_type": job.job_type,
            "status": job.status,
            "started_at": started.isoformat() if started else None,
            "finished_at": finished.isoformat() if finished else None,
            "completed_at": finished.isoformat() if finished else None,
            "duration_seconds": duration,
            "activities_fetched": job.activities_fetched,
            "activities_created": job.activities_created,
            "activities_updated": job.activities_updated,
            "activities_skipped": job.activities_skipped,
            "error_message": job.error_message,
            "since_date": job.since_date.isoformat() if job.since_date else None,
        }

    return JSONResponse([_job_dict(r) for r in rows])


# ── User Preferences endpoints ─────────────────────────────────────────────────

_PREFS_DEFAULTS = {
    "ftp_w": 280,
    "threshold_hr": 170,
    "threshold_pace_seconds_per_km": 270,
    "max_hr": 190,
    "zone2_hr_min": 130,
    "zone2_hr_max": 155,
    "weekly_zone2_target_min": 150,
    "tss_method_default": "power",
}

_PREFS_EDITABLE = {"ftp_w", "threshold_hr", "threshold_pace_seconds_per_km", "display_name", "week_start_day", "timezone"}
_PREFS_NON_EDITABLE = {"preferred_units", "date_format"}


def _prefs_row_dict(prefs: UserPreferences) -> dict:
    def _isoformat(dt):
        return dt.isoformat() if dt is not None else None

    return {
        "user_id": str(prefs.user_id),
        "ftp_w": prefs.ftp_w,
        "ftp_w_updated_at": _isoformat(getattr(prefs, "ftp_w_updated_at", None)),
        "ftp_w_source": getattr(prefs, "ftp_w_source", None),
        "threshold_hr": prefs.threshold_hr,
        "threshold_hr_updated_at": _isoformat(getattr(prefs, "threshold_hr_updated_at", None)),
        "threshold_pace_seconds_per_km": prefs.threshold_pace_seconds_per_km,
        "threshold_pace_seconds_per_km_updated_at": _isoformat(
            getattr(prefs, "threshold_pace_seconds_per_km_updated_at", None)
        ),
        "max_hr": prefs.max_hr,
        "zone2_hr_min": prefs.zone2_hr_min,
        "zone2_hr_min_updated_at": _isoformat(getattr(prefs, "zone2_hr_min_updated_at", None)),
        "zone2_hr_max": prefs.zone2_hr_max,
        "zone2_hr_max_updated_at": _isoformat(getattr(prefs, "zone2_hr_max_updated_at", None)),
        "weekly_zone2_target_min": prefs.weekly_zone2_target_min,
        "display_name": prefs.display_name,
        "week_start_day": prefs.week_start_day,
        "timezone": prefs.timezone,
        "ctl_days": prefs.ctl_days,
        "atl_days": prefs.atl_days,
        "tss_method_default": getattr(prefs, "tss_method_default", None) or "power",
    }


# Athlete identity fields — stored on `users`, edited from Settings → Profile,
# and read by backend/services/coach_export.py. `athlete_context` is the ONLY
# free-text identity field; keep it distinct from plan-prefs `notes`, which are
# scheduling instructions rather than who the athlete is.
_ATHLETE_CONTEXT_MAX_CHARS = 200


def _athlete_identity_dict(db_user: User) -> dict:
    birth_date = getattr(db_user, "birth_date", None)
    height_cm = getattr(db_user, "height_cm", None)
    return {
        "birth_date": birth_date.isoformat() if birth_date is not None else None,
        "height_cm": float(height_cm) if height_cm is not None else None,
        "athlete_context": getattr(db_user, "athlete_context", None),
    }


@app.get("/api/user-preferences")
def get_user_preferences(user: User = Depends(resolve_user)):
    uid = user.id
    with Session(engine) as session:
        db_user = session.get(User, uid)
        if db_user is None:
            raise HTTPException(status_code=404, detail="User not found")
        prefs = session.query(UserPreferences).filter(UserPreferences.user_id == uid).first()
        if prefs is None:
            prefs = UserPreferences(user_id=uid)
            session.add(prefs)
            session.commit()
            session.refresh(prefs)
        row = _prefs_row_dict(prefs)
        row["user_name"] = db_user.name
        row["user_email"] = db_user.email
        row["user_id"] = str(db_user.id)
        # Athlete identity lives on `users`, not `user_preferences` — the coach
        # export reads these three for athlete.age / height_cm / context.
        row.update(_athlete_identity_dict(db_user))
        return JSONResponse({
            "row": row,
            "defaults": _PREFS_DEFAULTS,
        })


_PREFS_SENTINEL = object()


@app.patch("/api/user-preferences")
async def patch_user_preferences(request: Request, user: User = Depends(resolve_user)):
    import zoneinfo as _zoneinfo

    uid = user.id

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid JSON body")

    # Reject non-editable fields
    non_editable_sent = _PREFS_NON_EDITABLE & set(body.keys())
    if non_editable_sent:
        field = next(iter(non_editable_sent))
        raise HTTPException(status_code=422, detail=f"Field '{field}' is not editable")

    # Validate fields
    ftp_w = body.get("ftp_w", _PREFS_SENTINEL)
    threshold_hr = body.get("threshold_hr", _PREFS_SENTINEL)
    threshold_pace = body.get("threshold_pace_seconds_per_km", _PREFS_SENTINEL)
    max_hr = body.get("max_hr", _PREFS_SENTINEL)
    zone2_hr_min = body.get("zone2_hr_min", _PREFS_SENTINEL)
    zone2_hr_max = body.get("zone2_hr_max", _PREFS_SENTINEL)
    weekly_zone2_target = body.get("weekly_zone2_target_min", _PREFS_SENTINEL)
    display_name = body.get("display_name", _PREFS_SENTINEL)
    week_start_day = body.get("week_start_day", _PREFS_SENTINEL)
    timezone = body.get("timezone", _PREFS_SENTINEL)
    birth_date = body.get("birth_date", _PREFS_SENTINEL)
    height_cm = body.get("height_cm", _PREFS_SENTINEL)
    athlete_context = body.get("athlete_context", _PREFS_SENTINEL)
    tss_method_default = body.get("tss_method_default", _PREFS_SENTINEL)

    errors = []
    if ftp_w is not _PREFS_SENTINEL and ftp_w is not None:
        if not isinstance(ftp_w, int) or not (50 <= ftp_w <= 600):
            errors.append({"field": "ftp_w", "msg": "ftp_w must be between 50 and 600"})
    if threshold_hr is not _PREFS_SENTINEL and threshold_hr is not None:
        if not isinstance(threshold_hr, int) or not (100 <= threshold_hr <= 220):
            errors.append({"field": "threshold_hr", "msg": "threshold_hr must be between 100 and 220"})
    if threshold_pace is not _PREFS_SENTINEL and threshold_pace is not None:
        if not isinstance(threshold_pace, int) or not (180 <= threshold_pace <= 540):
            errors.append({"field": "threshold_pace_seconds_per_km", "msg": "threshold_pace_seconds_per_km must be between 180 and 540"})
    if max_hr is not _PREFS_SENTINEL and max_hr is not None:
        if not isinstance(max_hr, int) or not (120 <= max_hr <= 230):
            errors.append({"field": "max_hr", "msg": "max_hr must be between 120 and 230"})
    if zone2_hr_min is not _PREFS_SENTINEL and zone2_hr_min is not None:
        if not isinstance(zone2_hr_min, int) or not (80 <= zone2_hr_min <= 200):
            errors.append({"field": "zone2_hr_min", "msg": "zone2_hr_min must be between 80 and 200"})
    if zone2_hr_max is not _PREFS_SENTINEL and zone2_hr_max is not None:
        if not isinstance(zone2_hr_max, int) or not (80 <= zone2_hr_max <= 210):
            errors.append({"field": "zone2_hr_max", "msg": "zone2_hr_max must be between 80 and 210"})
    if weekly_zone2_target is not _PREFS_SENTINEL and weekly_zone2_target is not None:
        if not isinstance(weekly_zone2_target, int) or not (0 <= weekly_zone2_target <= 2000):
            errors.append({"field": "weekly_zone2_target_min", "msg": "weekly_zone2_target_min must be between 0 and 2000"})
    if display_name is not _PREFS_SENTINEL and display_name is not None:
        if not isinstance(display_name, str) or len(display_name) > 100:
            errors.append({"field": "display_name", "msg": "display_name must be ≤ 100 characters"})
    if week_start_day is not _PREFS_SENTINEL and week_start_day is not None:
        if not isinstance(week_start_day, int) or not (1 <= week_start_day <= 7):
            errors.append({"field": "week_start_day", "msg": "week_start_day must be between 1 and 7"})
    if timezone is not _PREFS_SENTINEL and timezone is not None:
        try:
            _zoneinfo.ZoneInfo(timezone)
        except (KeyError, _zoneinfo.ZoneInfoNotFoundError):
            errors.append({"field": "timezone", "msg": f"Unknown IANA timezone: {timezone}"})
    _parsed_birth_date = None
    if birth_date is not _PREFS_SENTINEL and birth_date is not None:
        try:
            _parsed_birth_date = _date.fromisoformat(str(birth_date))
        except (ValueError, TypeError):
            errors.append({"field": "birth_date", "msg": "birth_date must be YYYY-MM-DD"})
        else:
            if _parsed_birth_date > _today_bkk():
                errors.append({"field": "birth_date", "msg": "birth_date cannot be in the future"})
            elif _parsed_birth_date.year < 1900:
                errors.append({"field": "birth_date", "msg": "birth_date must be after 1900"})
    if height_cm is not _PREFS_SENTINEL and height_cm is not None:
        if not isinstance(height_cm, (int, float)) or isinstance(height_cm, bool) or not (
            80 <= float(height_cm) <= 250
        ):
            errors.append({"field": "height_cm", "msg": "height_cm must be between 80 and 250"})
    if athlete_context is not _PREFS_SENTINEL and athlete_context is not None:
        if not isinstance(athlete_context, str):
            errors.append({"field": "athlete_context", "msg": "athlete_context must be text"})
        elif len(athlete_context) > _ATHLETE_CONTEXT_MAX_CHARS:
            errors.append({
                "field": "athlete_context",
                "msg": f"athlete_context must be ≤ {_ATHLETE_CONTEXT_MAX_CHARS} characters",
            })
    if tss_method_default is not _PREFS_SENTINEL and tss_method_default is not None:
        if tss_method_default not in ("power", "stryd"):
            errors.append({
                "field": "tss_method_default",
                "msg": "tss_method_default must be 'power' or 'stryd'",
            })

    if errors:
        raise HTTPException(status_code=422, detail=errors)

    with Session(engine) as session:
        prefs = session.query(UserPreferences).filter(UserPreferences.user_id == uid).first()
        if prefs is None:
            prefs = UserPreferences(user_id=uid)
            session.add(prefs)

        _now = _datetime.now(_timezone.utc)
        if ftp_w is not _PREFS_SENTINEL:
            if ftp_w is not None and ftp_w != prefs.ftp_w:
                from backend.services.cp_staleness import record_cp_history

                record_cp_history(session, uid, ftp_w, prefs.ftp_w, "manual", _today_bkk())
                prefs.ftp_w_source = "manual"
            prefs.ftp_w = ftp_w
            prefs.ftp_w_updated_at = _now
        if threshold_hr is not _PREFS_SENTINEL:
            prefs.threshold_hr = threshold_hr
            prefs.threshold_hr_updated_at = _now
        if threshold_pace is not _PREFS_SENTINEL:
            prefs.threshold_pace_seconds_per_km = threshold_pace
            prefs.threshold_pace_seconds_per_km_updated_at = _now
        if max_hr is not _PREFS_SENTINEL:
            prefs.max_hr = max_hr
        if zone2_hr_min is not _PREFS_SENTINEL:
            prefs.zone2_hr_min = zone2_hr_min
            prefs.zone2_hr_min_updated_at = _now
        if zone2_hr_max is not _PREFS_SENTINEL:
            prefs.zone2_hr_max = zone2_hr_max
            prefs.zone2_hr_max_updated_at = _now
        if weekly_zone2_target is not _PREFS_SENTINEL:
            prefs.weekly_zone2_target_min = weekly_zone2_target
        if display_name is not _PREFS_SENTINEL:
            prefs.display_name = display_name
        if week_start_day is not _PREFS_SENTINEL:
            prefs.week_start_day = week_start_day
        if timezone is not _PREFS_SENTINEL:
            prefs.timezone = timezone
        _prior_tss_method_default = getattr(prefs, "tss_method_default", None) or "power"
        if tss_method_default is not _PREFS_SENTINEL:
            prefs.tss_method_default = tss_method_default or "power"

        _identity_sent = any(
            f is not _PREFS_SENTINEL for f in (birth_date, height_cm, athlete_context)
        )
        db_user = session.get(User, uid) if _identity_sent else None
        if db_user is not None:
            if birth_date is not _PREFS_SENTINEL:
                db_user.birth_date = _parsed_birth_date
            if height_cm is not _PREFS_SENTINEL:
                db_user.height_cm = height_cm
            if athlete_context is not _PREFS_SENTINEL:
                # Empty string clears the field rather than storing "" — the
                # export reports a missing context as null, not as blank text.
                db_user.athlete_context = (
                    athlete_context.strip() or None
                    if isinstance(athlete_context, str)
                    else None
                )

        prefs.updated_at = _datetime.now(_timezone.utc)
        if weekly_zone2_target is not _PREFS_SENTINEL:
            from backend.services.data_version import bump_data_version

            bump_data_version(session, uid)
        _threshold_fields_changed = any(
            f is not _PREFS_SENTINEL for f in (ftp_w, threshold_hr, threshold_pace)
        )
        _tss_method_default_changed = (
            tss_method_default is not _PREFS_SENTINEL
            and (tss_method_default or "power") != _prior_tss_method_default
        )
        session.commit()
        session.refresh(prefs)
        if _tss_method_default_changed:
            from backend.services.session_tss import recompute_counted_tss_for_user

            try:
                recompute_counted_tss_for_user(session, uid)
                session.commit()
            except Exception as _tss_exc:
                _logging.getLogger(__name__).warning(
                    "recompute_counted_tss_for_user failed for user %s: %s",
                    uid,
                    _tss_exc,
                    exc_info=True,
                )
            _trigger_performance_backfill_background(uid)
        if _threshold_fields_changed:
            try:
                _recompute_user_running_tss(uid, session)
                session.commit()
            except Exception as _tss_exc:
                _logging.getLogger(__name__).warning(
                    "recompute_user_running_tss failed for user %s: %s", uid, _tss_exc, exc_info=True
                )
            # Run the full performance backfill (TSS + duration curve) in the
            # background so scores and the fitness chart reflect new thresholds
            # without blocking the HTTP response.  Idempotent; safe to re-run.
            _trigger_performance_backfill_background(uid)
        saved = _prefs_row_dict(prefs)
        identity_user = db_user if db_user is not None else session.get(User, uid)
        if identity_user is not None:
            saved.update(_athlete_identity_dict(identity_user))
        return JSONResponse(saved)


# ── Races ─────────────────────────────────────────────────────────────────────

class _RaceCreateBody(BaseModel):
    # ``date`` is the canonical field name (issue #708); ``race_date`` is kept
    # for backward-compatibility with clients that were built against issue #605.
    date: Optional[str] = None
    race_date: Optional[str] = None
    distance_km: float
    goal_time_seconds: Optional[int] = None
    name: Optional[str] = None
    priority: Optional[Literal["A", "B", "C"]] = None
    status: Optional[Literal["planned", "done", "abandoned"]] = None
    race_type: Optional[str] = None
    role: Optional[Literal["a_race", "pb", "long_run", "fun"]] = None
    power_cap_w: Optional[int] = None
    addon_distance_km: Optional[float] = None
    goal_band_low_seconds: Optional[int] = None
    goal_band_high_seconds: Optional[int] = None
    addon_workout_id: Optional[str] = None
    long_run_need_seconds: Optional[int] = None
    long_run_manual_target_seconds: Optional[int] = None
    notes: Optional[str] = None
    toilet_plan_done: Optional[bool] = None
    planned_rpe: Optional[int] = None


class _RaceUpdateBody(BaseModel):
    # Same dual-field convention as _RaceCreateBody.
    date: Optional[str] = None
    race_date: Optional[str] = None
    distance_km: Optional[float] = None
    goal_time_seconds: Optional[int] = None
    name: Optional[str] = None
    priority: Optional[Literal["A", "B", "C"]] = None
    status: Optional[Literal["planned", "done", "abandoned"]] = None
    race_type: Optional[str] = None
    role: Optional[Literal["a_race", "pb", "long_run", "fun"]] = None
    power_cap_w: Optional[int] = None
    addon_distance_km: Optional[float] = None
    goal_band_low_seconds: Optional[int] = None
    goal_band_high_seconds: Optional[int] = None
    addon_workout_id: Optional[str] = None
    long_run_need_seconds: Optional[int] = None
    long_run_manual_target_seconds: Optional[int] = None
    notes: Optional[str] = None
    toilet_plan_done: Optional[bool] = None
    planned_rpe: Optional[int] = None


def _race_met_status(race: Race) -> str:
    """Derive met_status from race date and status for display in the Plan tab."""
    if race.status == "done":
        return "met"
    today = _today_bkk()
    if race.race_date < today:
        return "missed"
    return "upcoming"


def _validate_race_role(role: Optional[str]) -> None:
    if role is not None and role not in _RACE_ROLES:
        raise HTTPException(
            status_code=422,
            detail={"field": "role", "error": f"role must be one of {', '.join(_RACE_ROLES)}"},
        )


def _apply_race_role_fields(race: Race, body: _RaceUpdateBody, fields_set: set) -> None:
    _validate_race_role(body.role)
    if body.role is not None:
        race.role = body.role
    if "power_cap_w" in fields_set:
        race.power_cap_w = body.power_cap_w
    if "addon_distance_km" in fields_set:
        race.addon_distance_km = body.addon_distance_km
    if "goal_band_low_seconds" in fields_set:
        race.goal_band_low_seconds = body.goal_band_low_seconds
    if "goal_band_high_seconds" in fields_set:
        race.goal_band_high_seconds = body.goal_band_high_seconds
    if "addon_workout_id" in fields_set:
        if body.addon_workout_id is None:
            race.addon_workout_id = None
        else:
            try:
                race.addon_workout_id = _uuid.UUID(body.addon_workout_id)
            except (ValueError, AttributeError):
                raise HTTPException(status_code=400, detail="invalid addon_workout_id")
    if "long_run_need_seconds" in fields_set:
        race.long_run_need_seconds = body.long_run_need_seconds
    if "long_run_manual_target_seconds" in fields_set:
        race.long_run_manual_target_seconds = body.long_run_manual_target_seconds


def _race_day_workouts(session: Session, user_id, race_date: _date) -> list:
    return (
        session.query(Workout)
        .filter(Workout.user_id == user_id, Workout.workout_date == race_date)
        .all()
    )


def _race_main_workout(session: Session, race: Race, runs: list) -> Optional[Workout]:
    if not race.distance_km:
        return None
    match = _race_list_svc.match_run(race.race_date, float(race.distance_km), runs)
    if match is None or match.get("workout_id") is None:
        return None
    try:
        wid = _uuid.UUID(match["workout_id"])
    except (ValueError, AttributeError):
        return None
    return session.get(Workout, wid)


def _maybe_autolink_addon(session: Session, user_id, race: Race) -> None:
    if race.addon_workout_id is not None or _race_role(race) != "long_run":
        return
    runs = _race_day_workouts(session, user_id, race.race_date)
    main_w = _race_main_workout(session, race, runs)
    addon = _try_auto_link_addon(race, main_w, runs)
    if addon is not None:
        race.addon_workout_id = addon.id
        session.commit()


def _race_dict(
    race: Race,
    *,
    pb_limit_warning: Optional[str] = None,
    role_result: Optional[dict] = None,
) -> dict:
    return {
        "id": str(race.id),
        "user_id": str(race.user_id),
        "name": race.name,
        "race_date": str(race.race_date),
        "distance_km": float(race.distance_km),
        "goal_time_seconds": race.goal_time_seconds,
        "goal_pace_seconds_per_km": race.goal_pace_seconds_per_km,
        "actual_time_seconds": race.actual_time_seconds,
        "half_marathon_equivalent_seconds": _riegel_half_equivalent(
            race.actual_time_seconds, float(race.distance_km)
        ),
        "priority": race.priority,
        "status": race.status,
        "race_type": race.race_type if race.race_type else "race",
        "role": _race_role(race),
        "power_cap_w": race.power_cap_w,
        "addon_distance_km": float(race.addon_distance_km) if race.addon_distance_km is not None else None,
        "goal_band_low_seconds": race.goal_band_low_seconds,
        "goal_band_high_seconds": race.goal_band_high_seconds,
        "addon_workout_id": str(race.addon_workout_id) if race.addon_workout_id else None,
        "long_run_need_seconds": race.long_run_need_seconds,
        "long_run_manual_target_seconds": race.long_run_manual_target_seconds,
        "pb_limit_warning": pb_limit_warning,
        "role_result": role_result,
        "met_status": _race_met_status(race),
        "created_at": race.created_at.isoformat() if race.created_at else None,
        "notes": getattr(race, "notes", None),
        "toilet_plan_done": bool(getattr(race, "toilet_plan_done", False)),
        "planned_rpe": getattr(race, "planned_rpe", None),
        "updated_at": race.updated_at.isoformat() if race.updated_at else None,
    }


def _race_dict_enriched(session: Session, user: User, race: Race, *, autolink: bool = True) -> dict:
    if autolink:
        _maybe_autolink_addon(session, user.id, race)
    all_races = session.query(Race).filter(Race.user_id == user.id).all()
    runs = _race_day_workouts(session, user.id, race.race_date)
    main_w = _race_main_workout(session, race, runs)
    addon_w = session.get(Workout, race.addon_workout_id) if race.addon_workout_id else None
    return _race_dict(
        race,
        pb_limit_warning=_pb_limit_warning(all_races, race),
        role_result=_compute_role_result(race, main_w, addon_w),
    )


def _validate_race_date(race_date_str: str) -> _date:
    """Validate race date string; raises 422 (legacy behaviour for race_date field)."""
    try:
        return _date.fromisoformat(race_date_str)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=422,
            detail={"field": "race_date", "error": "race_date must be a valid YYYY-MM-DD date"},
        )


def _validate_race_date_400(date_str: str) -> _date:
    """Validate race date string; raises 400 (canonical behaviour for date field, issue #708)."""
    try:
        return _date.fromisoformat(date_str)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail={"field": "date", "error": "date must be a valid YYYY-MM-DD calendar date"},
        )


def _validate_distance_km(distance_km: float, status_code: int = 422) -> None:
    if distance_km <= 0:
        raise HTTPException(
            status_code=status_code,
            detail={"field": "distance_km", "error": "distance_km must be a positive number (> 0)"},
        )


@app.post("/api/races", status_code=201)
def create_race(body: _RaceCreateBody, user: User = Depends(resolve_user)):
    # Phase D: flat /api/races* family is FE-orphan (reachability baseline).
    # Live UI uses plan-scoped /api/plans/{id}/races. Keep these HTTP wrappers
    # for integration tests until Phase E migrates them; do not add new FE
    # callers here.
    # ``date`` takes precedence; fall back to legacy ``race_date``.
    if body.date is not None:
        race_date = _validate_race_date_400(body.date)
        _validate_distance_km(body.distance_km, status_code=400)
    elif body.race_date is not None:
        race_date = _validate_race_date(body.race_date)
        _validate_distance_km(body.distance_km)
    else:
        raise HTTPException(status_code=400, detail={"field": "date", "error": "date is required"})

    pace = _derive_goal_pace(body.goal_time_seconds, body.distance_km)

    with Session(engine) as session:
        race_type_val = body.race_type if body.race_type in _RACE_TYPE_VALUES else "race"
        race_kwargs: dict = dict(
            user_id=user.id,
            name=body.name if body.name is not None else "",
            race_date=race_date,
            distance_km=body.distance_km,
            goal_time_seconds=body.goal_time_seconds,
            race_type=race_type_val,
        )
        if body.priority is not None:
            race_kwargs["priority"] = body.priority
        if body.status is not None:
            race_kwargs["status"] = body.status
        if body.role is not None:
            _validate_race_role(body.role)
            race_kwargs["role"] = body.role
        if body.power_cap_w is not None:
            race_kwargs["power_cap_w"] = body.power_cap_w
        if body.addon_distance_km is not None:
            race_kwargs["addon_distance_km"] = body.addon_distance_km
        if body.goal_band_low_seconds is not None:
            race_kwargs["goal_band_low_seconds"] = body.goal_band_low_seconds
        if body.goal_band_high_seconds is not None:
            race_kwargs["goal_band_high_seconds"] = body.goal_band_high_seconds
        if body.long_run_need_seconds is not None:
            race_kwargs["long_run_need_seconds"] = body.long_run_need_seconds
        if body.long_run_manual_target_seconds is not None:
            race_kwargs["long_run_manual_target_seconds"] = body.long_run_manual_target_seconds
        if body.planned_rpe is not None:
            if body.planned_rpe < 1 or body.planned_rpe > 10:
                raise HTTPException(status_code=422, detail={"field": "planned_rpe", "error": "1-10"})
            race_kwargs["planned_rpe"] = body.planned_rpe
        race = Race(**race_kwargs)
        race.goal_pace_seconds_per_km = pace
        session.add(race)
        session.commit()
        session.refresh(race)
        from backend.services.race_calibration import after_race_write as _after_race_write

        _after_race_write(session, user.id)
        return JSONResponse(status_code=201, content=_race_dict_enriched(session, user, race, autolink=False))


@app.get("/api/races")
def list_races(user: User = Depends(resolve_user)):
    with Session(engine) as session:
        rows = (
            session.query(Race)
            .filter(Race.user_id == user.id)
            .order_by(Race.race_date)
            .all()
        )
        return JSONResponse([_race_dict_enriched(session, user, r) for r in rows])


@app.get("/api/athletes/{athlete_id}/races")
def list_athlete_races(athlete_id: str, user: User = Depends(resolve_user)):
    try:
        aid = _uuid.UUID(athlete_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid athlete_id")
    if aid != user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    with Session(engine) as session:
        rows = (
            session.query(Race)
            .filter(Race.user_id == aid)
            .order_by(Race.race_date)
            .all()
        )
        return JSONResponse([_race_dict_enriched(session, user, r) for r in rows])


@app.get("/api/races/roles")
def list_race_roles(_user: User = Depends(resolve_user)):
    """Catalog of race roles plus which ones recalibrate the projection."""
    return JSONResponse({
        "roles": [
            {
                "id": role,
                "label": _RACE_ROLE_LABELS[role],
                "recalibrates": role in _RECALIBRATING_ROLES,
            }
            for role in _RACE_ROLES
        ]
    })


_RACE_CHANGES_RETENTION_DAYS = 30
_RACE_CHANGES_POLL_INTERVAL_SECONDS = 300


@app.get("/api/races/changes")
def get_race_changes(
    since: str = Query(..., description="ISO 8601 cursor timestamp; return changes after this point"),
    user: User = Depends(resolve_user),
):
    """Polled changes feed for race results and personal records (issue #1762).

    Cursor semantics: pass the ``cursor_next`` from the previous response as
    ``since`` on the next poll.  On first poll, pass the earliest timestamp you
    care about (e.g. 30 days ago).  The feed retains changes for
    ``retention_days`` days — polling more than that far back returns partial
    results.  Recommended poll frequency: every ``poll_interval_seconds`` seconds
    (5 minutes).  ``cursor_next`` is the server's UTC time at query execution;
    store it and use it on the next call.
    """
    try:
        since_dt = _datetime.fromisoformat(since)
        if since_dt.tzinfo is None:
            since_dt = since_dt.replace(tzinfo=_timezone.utc)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="since must be a valid ISO 8601 timestamp")

    now = _datetime.now(_timezone.utc)
    floor = now - _timedelta(days=_RACE_CHANGES_RETENTION_DAYS)
    effective_since = max(since_dt, floor)

    with Session(engine) as session:
        races = (
            session.query(Race)
            .filter(
                Race.user_id == user.id,
                Race.updated_at > effective_since,
            )
            .order_by(Race.updated_at.asc())
            .all()
        )

        prs = (
            session.query(PersonalRecord)
            .filter(
                PersonalRecord.user_id == user.id,
                PersonalRecord.created_at > effective_since,
            )
            .order_by(PersonalRecord.created_at.asc())
            .all()
        )

    def _change_type(r: Race) -> str:
        if r.status == "done" and r.actual_time_seconds is not None:
            return "result"
        return "status"

    return JSONResponse({
        "version": "1",
        "cursor_next": now.isoformat(),
        "retention_days": _RACE_CHANGES_RETENTION_DAYS,
        "poll_interval_seconds": _RACE_CHANGES_POLL_INTERVAL_SECONDS,
        "races": [
            {
                "id": str(r.id),
                "name": r.name,
                "race_date": str(r.race_date),
                "distance_km": float(r.distance_km) if r.distance_km is not None else None,
                "priority": r.priority,
                "status": r.status,
                "goal_time_seconds": r.goal_time_seconds,
                "actual_time_seconds": r.actual_time_seconds,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                "change_type": _change_type(r),
            }
            for r in races
        ],
        "personal_records": [
            {
                "id": str(pr.id),
                "track_key": pr.track_key,
                "track_name": pr.track_name,
                "value_numeric": float(pr.value_numeric),
                "achieved_on": str(pr.achieved_on),
                "created_at": pr.created_at.isoformat() if pr.created_at else None,
            }
            for pr in prs
        ],
    })


@app.get("/api/races/{race_id}")
def get_race(race_id: str, user: User = Depends(resolve_user)):
    try:
        rid = _uuid.UUID(race_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")
    with Session(engine) as session:
        race = session.get(Race, rid)
        if race is None or race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")
        return JSONResponse(_race_dict_enriched(session, user, race))


@app.put("/api/races/{race_id}")
def update_race(race_id: str, body: _RaceUpdateBody, user: User = Depends(resolve_user)):
    try:
        rid = _uuid.UUID(race_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")

    if body.race_date is not None:
        _validate_race_date(body.race_date)
    if body.distance_km is not None:
        _validate_distance_km(body.distance_km)

    with Session(engine) as session:
        race = session.get(Race, rid)
        if race is None or race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")

        if body.race_date is not None:
            race.race_date = _date.fromisoformat(body.race_date)
        if body.distance_km is not None:
            race.distance_km = body.distance_km
        if "goal_time_seconds" in body.model_fields_set:
            race.goal_time_seconds = body.goal_time_seconds
        if body.name is not None:
            race.name = body.name
        if body.priority is not None:
            race.priority = body.priority
        if body.status is not None:
            race.status = body.status
        if body.race_type is not None and body.race_type in _RACE_TYPE_VALUES:
            race.race_type = body.race_type
        _apply_race_role_fields(race, body, body.model_fields_set)

        race.goal_pace_seconds_per_km = _derive_goal_pace(
            race.goal_time_seconds,
            float(race.distance_km) if race.distance_km is not None else None,
        )
        race.updated_at = _datetime.now(_timezone.utc)

        session.commit()
        session.refresh(race)
        from backend.services.race_calibration import after_race_write as _after_race_write

        _after_race_write(session, user.id)
        return JSONResponse(_race_dict_enriched(session, user, race, autolink=False))


@app.patch("/api/races/{race_id}")
def patch_race(race_id: str, body: _RaceUpdateBody, user: User = Depends(resolve_user)):
    """PATCH /api/races/:id — update any subset of mutable race fields (issue #708)."""
    try:
        rid = _uuid.UUID(race_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")

    # Resolve and validate the date field (``date`` preferred over ``race_date``)
    raw_date = body.date if body.date is not None else body.race_date
    if raw_date is not None:
        if body.date is not None:
            _validate_race_date_400(body.date)
        else:
            _validate_race_date(body.race_date)
    if body.distance_km is not None:
        _validate_distance_km(body.distance_km, status_code=400)

    with Session(engine) as session:
        race = session.get(Race, rid)
        if race is None or race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")

        if raw_date is not None:
            race.race_date = _date.fromisoformat(raw_date)
        if body.distance_km is not None:
            race.distance_km = body.distance_km
        if "goal_time_seconds" in body.model_fields_set:
            race.goal_time_seconds = body.goal_time_seconds
        if body.name is not None:
            race.name = body.name
        if body.priority is not None:
            race.priority = body.priority
        if body.status is not None:
            race.status = body.status
        if body.race_type is not None and body.race_type in _RACE_TYPE_VALUES:
            race.race_type = body.race_type
        _apply_race_role_fields(race, body, body.model_fields_set)
        if "notes" in body.model_fields_set:
            race.notes = body.notes
        if "toilet_plan_done" in body.model_fields_set:
            race.toilet_plan_done = bool(body.toilet_plan_done)
        if "planned_rpe" in body.model_fields_set:
            if body.planned_rpe is not None and (body.planned_rpe < 1 or body.planned_rpe > 10):
                raise HTTPException(status_code=422, detail={"field": "planned_rpe", "error": "1-10"})
            race.planned_rpe = body.planned_rpe

        race.goal_pace_seconds_per_km = _derive_goal_pace(
            race.goal_time_seconds,
            float(race.distance_km) if race.distance_km is not None else None,
        )
        race.updated_at = _datetime.now(_timezone.utc)

        session.commit()
        session.refresh(race)
        from backend.services.race_calibration import after_race_write as _after_race_write

        _after_race_write(session, user.id)
        return JSONResponse(_race_dict_enriched(session, user, race, autolink=False))


@app.delete("/api/races/{race_id}", status_code=204)
def delete_race(race_id: str, user: User = Depends(resolve_user)):
    try:
        rid = _uuid.UUID(race_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")
    with Session(engine) as session:
        race = session.get(Race, rid)
        if race is not None and race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")
        if race is not None:
            session.delete(race)
            session.commit()
        # Always bump derived caches. A 204 on a missing id is the
        # idempotent DELETE; without the bump the Performance list can
        # keep serving the row from ``derived:race_list``.
        from backend.services.race_calibration import after_race_write as _after_race_write

        _after_race_write(session, user.id)


# ── Race calibration ───────────────────────────────────────────────────────────

_CALIBRATION_TRAINING_BLOCK_WEEKS = 16


def _population_constants_dict() -> dict:
    return {
        "ctl_days": CTL_DAYS,
        "atl_days": ATL_DAYS,
        "timing_tolerance_weeks": TIMING_TOLERANCE_WEEKS,
        "ctl_adjustment_days_per_week": CTL_ADJUSTMENT_DAYS_PER_WEEK,
        "min_ctl_days": MIN_CTL_DAYS,
        "max_ctl_days": MAX_CTL_DAYS,
    }


def _derive_peak_weeks(session, user_id, race_date) -> tuple[int, int]:
    """Compute predicted and actual peak weeks from training-load snapshots.

    Both values are expressed as week numbers within the training block
    (0 = first week, CALIBRATION_TRAINING_BLOCK_WEEKS = race week).

    Predicted peak week = the week in the training block where TSB was
    highest assuming the model was run forward correctly (approximated as
    the race week itself, since a proper taper is designed to peak on race
    day; deviations show up in the actual_peak_week comparison).

    Actual peak week = the week in the training block where TSB was
    highest according to training_load_snapshots.
    """
    block_start = race_date - _timedelta(weeks=_CALIBRATION_TRAINING_BLOCK_WEEKS)

    from sqlalchemy import text as _text_cal
    rows = session.execute(
        _text_cal(
            """
            SELECT snapshot_date, tsb
            FROM training_load_snapshots
            WHERE user_id = :uid
              AND snapshot_date BETWEEN :start AND :end
            ORDER BY snapshot_date
            """
        ),
        {"uid": str(user_id), "start": block_start, "end": race_date},
    ).fetchall()

    if not rows:
        return _CALIBRATION_TRAINING_BLOCK_WEEKS, _CALIBRATION_TRAINING_BLOCK_WEEKS

    # Find the snapshot date with the highest TSB = actual peak
    best_row = max(rows, key=lambda r: r[1])
    best_date = best_row[0]
    if hasattr(best_date, "date"):
        best_date = best_date.date()

    days_from_start = (best_date - block_start).days
    actual_peak_week = days_from_start // 7

    # Predicted peak = race week (the model targets peak on race day)
    predicted_peak_week = _CALIBRATION_TRAINING_BLOCK_WEEKS

    return predicted_peak_week, actual_peak_week


class _CalibrateRaceBody(BaseModel):
    actual_time_seconds: int


class _AcceptCalibrationBody(BaseModel):
    ctl_days: Optional[int] = None
    atl_days: Optional[int] = None


@app.post("/api/races/{race_id}/calibrate")
def calibrate_race(
    race_id: str,
    body: _CalibrateRaceBody,
    user: User = Depends(resolve_user),
):
    """Log actual race result and return fitness-constant calibration suggestions.

    Thin caller for compute_calibration_suggestions.  Writes ``status='done'``
    and ``actual_time_seconds`` to the race row, then calls the pure function
    with peak-timing data derived from training_load_snapshots.  Never writes
    suggested constants to the user record.
    """
    try:
        rid = _uuid.UUID(race_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")

    with Session(engine) as session:
        race = session.get(Race, rid)
        if race is None or race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")

        if race.goal_time_seconds is None:
            raise HTTPException(
                status_code=422,
                detail={"field": "goal_time_seconds", "error": "race has no goal time; cannot calibrate"},
            )

        # Write actual result and mark race as done
        race.actual_time_seconds = body.actual_time_seconds
        race.status = "done"
        race.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(race)
        from backend.services.race_calibration import (
            after_race_write as _after_race_write,
            ensure_calibrations as _ensure_cals,
        )

        try:
            _ensure_cals(str(user.id), session)
        except Exception:
            _log.warning("ensure_calibrations failed after calibrate_race", exc_info=True)
        _after_race_write(session, user.id, force_from=race.race_date)

        # Load user preferences for current personal constants
        prefs = session.query(UserPreferences).filter(UserPreferences.user_id == user.id).first()
        user_ctl = prefs.ctl_days if prefs else None
        user_atl = prefs.atl_days if prefs else None

        # Derive peak timing from training-load snapshots
        predicted_peak_week, actual_peak_week = _derive_peak_weeks(session, user.id, race.race_date)

        user_constants = {
            "ctl_days": user_ctl,
            "atl_days": user_atl,
            "predicted_peak_week": predicted_peak_week,
            "actual_peak_week": actual_peak_week,
            "goal_time_seconds": race.goal_time_seconds,
        }

        suggestions = compute_calibration_suggestions(
            str(race.id),
            body.actual_time_seconds,
            user_constants,
            _population_constants_dict(),
        )

    return JSONResponse({
        "race": _race_dict(race),
        "suggestions": suggestions,
    })


@app.post("/api/races/{race_id}/calibrate/accept")
def accept_calibration(
    race_id: str,
    body: _AcceptCalibrationBody,
    user: User = Depends(resolve_user),
):
    """Accept calibration suggestions, write new constants, and refresh snapshots.

    Constants are only written when the user explicitly calls this endpoint —
    no automatic overwrite ever occurs.  After saving, all training-load
    snapshots for this user are recomputed so the CTL/ATL history reflects
    the new time constants immediately.
    """
    try:
        rid = _uuid.UUID(race_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")

    with Session(engine) as session:
        race = session.get(Race, rid)
        if race is None or race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")

        prefs = session.query(UserPreferences).filter(UserPreferences.user_id == user.id).first()
        if prefs is None:
            prefs = UserPreferences(user_id=user.id)
            session.add(prefs)

        if body.ctl_days is not None:
            prefs.ctl_days = body.ctl_days
        if body.atl_days is not None:
            prefs.atl_days = body.atl_days
        prefs.updated_at = _datetime.now(_timezone.utc)

        session.commit()
        session.refresh(prefs)
        from backend.services.race_calibration import after_race_write as _after_race_write

        _after_race_write(session, user.id)

        ctl_days = prefs.ctl_days
        atl_days = prefs.atl_days

    # Recompute is best-effort: prefs are already committed, and stale snapshots
    # self-heal on next read via the ctl_days/atl_days mismatch guard.
    try:
        snapshots_recomputed = recompute_user_snapshots(str(user.id))
    except Exception:
        snapshots_recomputed = 0

    return JSONResponse({
        "ctl_days": ctl_days,
        "atl_days": atl_days,
        "snapshots_recomputed": snapshots_recomputed,
        "message": "Fitness constants accepted and saved to your profile.",
    })


# ── Calibration status ────────────────────────────────────────────────────────

# Thresholds derived from the CTL model time constant so they scale with the
# underlying model rather than being bare magic numbers.
_CALIB_WINDOW_90: int = CTL_DAYS * 2 + 6   # 90-day sufficiency window
_CALIB_WINDOW_42: int = CTL_DAYS            # one CTL period = confidence window
_CALIB_SUFFICIENCY_HIGH: int = CTL_DAYS * 2  # ≥84 snapshots in 90 days → Sufficient
_CALIB_SUFFICIENCY_LOW: int = CTL_DAYS       # ≥42 → Low
_CALIB_BAND_HIGH: int = int(CTL_DAYS * 5 / 6)  # ≥35 snapshots in 42 days → High
_CALIB_BAND_MEDIUM: int = CTL_DAYS // 2         # ≥21 → Medium


def _compute_calibration_status(
    last_calibrated_race,
    snapshot_count_90: int,
    snapshot_count_42: int,
    race_count_90: int = 0,
) -> dict:
    """Derive calibration status from pre-fetched DB values.

    Pure function — no DB access. The calling endpoint fetches the necessary
    values and passes them in so this function is independently testable.

    Parameters
    ----------
    last_calibrated_race:
        The most recent Race with status='done' and actual_time_seconds set,
        or None if the user has never calibrated.
    snapshot_count_90:
        Number of TrainingLoadSnapshot rows for this user in the past 90 days.
    snapshot_count_42:
        Number of TrainingLoadSnapshot rows for this user in the past 42 days
        (one CTL period).

    Returns
    -------
    dict with keys:
        last_calibration_date — ISO date string or None
        data_sufficiency      — 'Sufficient', 'Low', or 'Insufficient'
        band_confidence       — 'High', 'Medium', or 'Low'
        calibrated            — bool
    """
    last_calibration_date = None
    if last_calibrated_race is not None:
        ts = getattr(last_calibrated_race, "updated_at", None)
        if ts is not None:
            last_calibration_date = ts.date().isoformat()
        else:
            # Older done races may have no updated_at; fall back to the race date.
            rd = getattr(last_calibrated_race, "race_date", None)
            if rd is not None:
                last_calibration_date = rd.isoformat()

    # Snapshot density gives the baseline; recent finished races (a real result
    # within the 90-day window) are strong calibration evidence and raise the
    # sufficiency/confidence floor: ≥2 races → Sufficient/High, 1 → Low/Medium.
    if snapshot_count_90 >= _CALIB_SUFFICIENCY_HIGH:
        data_sufficiency = "Sufficient"
    elif snapshot_count_90 >= _CALIB_SUFFICIENCY_LOW:
        data_sufficiency = "Low"
    else:
        data_sufficiency = "Insufficient"

    if snapshot_count_42 >= _CALIB_BAND_HIGH:
        band_confidence = "High"
    elif snapshot_count_42 >= _CALIB_BAND_MEDIUM:
        band_confidence = "Medium"
    else:
        band_confidence = "Low"

    _rank = {"Insufficient": 0, "Low": 1, "Sufficient": 2}
    _band_rank = {"Low": 0, "Medium": 1, "High": 2}
    if race_count_90 >= 2:
        race_suff, race_band = "Sufficient", "High"
    elif race_count_90 == 1:
        race_suff, race_band = "Low", "Medium"
    else:
        race_suff, race_band = "Insufficient", "Low"
    if _rank[race_suff] > _rank[data_sufficiency]:
        data_sufficiency = race_suff
    if _band_rank[race_band] > _band_rank[band_confidence]:
        band_confidence = race_band

    return {
        "last_calibration_date": last_calibration_date,
        "data_sufficiency": data_sufficiency,
        "band_confidence": band_confidence,
        "calibrated": last_calibration_date is not None,
    }


@app.get("/api/calibration/status")
def get_calibration_status(user: User = Depends(resolve_user)):
    """Return calibration status for the current user (issue #1165).

    Surfaces three model-level indicators so users can assess the trustworthiness
    of model outputs and know when a recalibration may be needed:

    - last_calibration_date: date of the most recent race marked as done with
      an actual result (i.e. the last time calibrate_race was called).
    - data_sufficiency: quality label based on training snapshot density in the
      past 90 days ('Sufficient', 'Low', or 'Insufficient').
    - band_confidence: confidence label based on training snapshot density in
      the past 42 days (one CTL period) — 'High', 'Medium', or 'Low'.
    - calibrated: boolean, false when the user has never calibrated.

    All values are derived from model constants (CTL_DAYS) and live DB state —
    nothing is hardcoded.
    """
    from backend.services.race_calibration import (
        combined_correction as _combined_correction,
        ensure_calibrations as _ensure_calibrations,
        load_calibrations as _load_calibrations,
    )

    today = _today_bkk()
    window_90 = today - _timedelta(days=_CALIB_WINDOW_90)
    window_42 = today - _timedelta(days=_CALIB_WINDOW_42)

    with Session(engine) as db:
        # Self-heal first so the card reports REAL calibration rows (created
        # from predicted-vs-actual on finished races), not just race dates.
        try:
            _ensure_calibrations(str(user.id), db)
        except Exception:
            _log.warning("ensure_calibrations failed in calibration status", exc_info=True)

        cal_rows = _load_calibrations(str(user.id), db)

        count_90 = (
            db.query(TrainingLoadSnapshot)
            .filter(
                TrainingLoadSnapshot.user_id == user.id,
                TrainingLoadSnapshot.snapshot_date >= window_90,
            )
            .count()
        )

        count_42 = (
            db.query(TrainingLoadSnapshot)
            .filter(
                TrainingLoadSnapshot.user_id == user.id,
                TrainingLoadSnapshot.snapshot_date >= window_42,
            )
            .count()
        )

        # Real calibration rows within the 90-day window (issue #1226 counted
        # done races; these are strictly a subset that actually calibrated).
        race_count_90 = sum(1 for c in cal_rows if c["race_date"] >= window_90)

    status = _compute_calibration_status(None, count_90, count_42, race_count_90)
    # "Last recalibrated" now means a REAL predicted-vs-actual calibration row
    # (the previous version echoed the last done race's updated_at while the
    # recalibrate function was an unimplemented stub).
    latest = cal_rows[0] if cal_rows else None
    status["last_calibration_date"] = latest["race_date"].isoformat() if latest else None
    status["calibrated"] = latest is not None
    blend = _combined_correction(cal_rows, None, today=today)
    status["correction"] = blend["correction"]
    status["correction_pct"] = round((blend["correction"] - 1.0) * 100.0, 1)
    status["n_calibrations"] = blend["n"]
    return JSONResponse(status)


# ── Race Checkpoints ──────────────────────────────────────────────────────────


def _run_race_autocomplete(workout: Workout) -> None:
    """Mark planned races done when a synced run matches race date + distance."""
    from backend.services.race_auto_complete import apply_race_autocomplete_for_workout

    with Session(engine) as session:
        w = session.get(Workout, workout.id)
        if w is None:
            return
        if apply_race_autocomplete_for_workout(session, w):
            session.commit()


def _run_checkpoint_autodetection(workout: Workout) -> None:
    """Evaluate and update unmet/non-overridden checkpoints after a run is ingested.

    This is the thin caller that loads checkpoints from the DB and delegates
    the pure evaluation logic to ``evaluate_checkpoint`` from
    ``backend.services.checkpoint_detector``.
    """
    if not _is_run_workout(workout.workout_type or ""):
        return

    run_distance = float(workout.distance_km) if workout.distance_km is not None else None
    run_duration = workout.duration_seconds

    with Session(engine) as session:
        checkpoints = (
            session.query(RaceCheckpoint)
            .filter(
                RaceCheckpoint.user_id == workout.user_id,
                RaceCheckpoint.met == False,  # noqa: E712
                RaceCheckpoint.met_override == False,  # noqa: E712
            )
            .all()
        )
        updated = False
        for cp in checkpoints:
            if _evaluate_checkpoint(cp, run_distance, run_duration):
                cp.met = True
                cp.met_workout_id = workout.id
                cp.updated_at = _datetime.now(_timezone.utc)
                updated = True
        if updated:
            session.commit()


class _CheckpointCreateBody(BaseModel):
    name: Optional[str] = None
    target_distance_km: Optional[float] = None
    target_pace_seconds_per_km: Optional[int] = None
    target_duration_seconds: Optional[int] = None


class _CheckpointUpdateBody(BaseModel):
    name: Optional[str] = None
    target_distance_km: Optional[float] = None
    target_pace_seconds_per_km: Optional[int] = None
    target_duration_seconds: Optional[int] = None
    met: Optional[bool] = None


def _checkpoint_dict(cp: RaceCheckpoint) -> dict:
    return {
        "id": str(cp.id),
        "race_id": str(cp.race_id),
        "user_id": str(cp.user_id),
        "name": cp.label,
        "target_distance_km": float(cp.target_distance_km) if cp.target_distance_km is not None else None,
        "target_pace_seconds_per_km": cp.target_pace_seconds_per_km,
        "target_duration_seconds": cp.target_duration_seconds,
        "half_marathon_equivalent_seconds": _riegel_half_equivalent(
            cp.target_duration_seconds,
            float(cp.target_distance_km) if cp.target_distance_km is not None else None,
        ),
        "met": cp.met,
        "met_override": cp.met_override,
        "met_workout_id": str(cp.met_workout_id) if cp.met_workout_id is not None else None,
        "created_at": cp.created_at.isoformat() if cp.created_at else None,
        "updated_at": cp.updated_at.isoformat() if cp.updated_at else None,
    }


def _resolve_race_for_user(race_id_str: str, user: "User", session: "Session") -> Race:
    """Load a race by id, raising 404 if not found or not owned by user."""
    try:
        rid = _uuid.UUID(race_id_str)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")
    race = session.get(Race, rid)
    if race is None or race.user_id != user.id:
        raise HTTPException(status_code=404, detail="race not found")
    return race


@app.post("/api/races/{race_id}/checkpoints", status_code=201)
def create_checkpoint(
    race_id: str, body: _CheckpointCreateBody, user: User = Depends(resolve_user)
):
    """Create a checkpoint for a race (issue #708)."""
    if not body.name or not body.name.strip():
        raise HTTPException(
            status_code=400,
            detail={"field": "name", "error": "name is required"},
        )
    has_target = (
        body.target_distance_km is not None
        or body.target_pace_seconds_per_km is not None
        or body.target_duration_seconds is not None
    )
    if not has_target:
        raise HTTPException(
            status_code=400,
            detail={
                "error": (
                    "At least one of target_distance_km, target_pace_seconds_per_km, "
                    "or target_duration_seconds is required"
                )
            },
        )

    with Session(engine) as session:
        race = _resolve_race_for_user(race_id, user, session)
        cp = RaceCheckpoint(
            race_id=race.id,
            user_id=user.id,
            label=body.name.strip(),
            target_date=race.race_date,
            target_distance_km=body.target_distance_km,
            target_pace_seconds_per_km=body.target_pace_seconds_per_km,
            target_duration_seconds=body.target_duration_seconds,
        )
        session.add(cp)
        session.commit()
        session.refresh(cp)
        return JSONResponse(status_code=201, content=_checkpoint_dict(cp))


@app.get("/api/races/{race_id}/checkpoints")
def list_checkpoints(race_id: str, user: User = Depends(resolve_user)):
    """List all checkpoints for a race (issue #708)."""
    with Session(engine) as session:
        _resolve_race_for_user(race_id, user, session)
        rows = (
            session.query(RaceCheckpoint)
            .filter(RaceCheckpoint.race_id == _uuid.UUID(race_id))
            .order_by(RaceCheckpoint.created_at)
            .all()
        )
        return JSONResponse([_checkpoint_dict(cp) for cp in rows])


@app.get("/api/races/{race_id}/checkpoints/{checkpoint_id}")
def get_checkpoint(race_id: str, checkpoint_id: str, user: User = Depends(resolve_user)):
    """Return a single checkpoint (issue #708)."""
    try:
        cp_id = _uuid.UUID(checkpoint_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid checkpoint_id")

    with Session(engine) as session:
        _resolve_race_for_user(race_id, user, session)
        cp = session.get(RaceCheckpoint, cp_id)
        if cp is None or str(cp.race_id) != race_id:
            raise HTTPException(status_code=404, detail="checkpoint not found")
        return JSONResponse(_checkpoint_dict(cp))


@app.patch("/api/races/{race_id}/checkpoints/{checkpoint_id}")
def patch_checkpoint(
    race_id: str,
    checkpoint_id: str,
    body: _CheckpointUpdateBody,
    user: User = Depends(resolve_user),
):
    """Update mutable fields on a checkpoint (issue #708).

    Setting ``met`` to any value sets ``met_override = True`` so subsequent
    auto-detection will not overwrite the manually chosen state.
    """
    try:
        cp_id = _uuid.UUID(checkpoint_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid checkpoint_id")

    with Session(engine) as session:
        _resolve_race_for_user(race_id, user, session)
        cp = session.get(RaceCheckpoint, cp_id)
        if cp is None or str(cp.race_id) != race_id:
            raise HTTPException(status_code=404, detail="checkpoint not found")

        if body.name is not None:
            cp.label = body.name.strip()
        if body.target_distance_km is not None:
            cp.target_distance_km = body.target_distance_km
        if body.target_pace_seconds_per_km is not None:
            cp.target_pace_seconds_per_km = body.target_pace_seconds_per_km
        if body.target_duration_seconds is not None:
            cp.target_duration_seconds = body.target_duration_seconds
        if "met" in body.model_fields_set and body.met is not None:
            cp.met = body.met
            cp.met_override = True

        cp.updated_at = _datetime.now(_timezone.utc)
        session.commit()
        session.refresh(cp)
        return JSONResponse(_checkpoint_dict(cp))


@app.delete("/api/races/{race_id}/checkpoints/{checkpoint_id}", status_code=204)
def delete_checkpoint(race_id: str, checkpoint_id: str, user: User = Depends(resolve_user)):
    """Delete a checkpoint (issue #708)."""
    try:
        cp_id = _uuid.UUID(checkpoint_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid checkpoint_id")

    with Session(engine) as session:
        _resolve_race_for_user(race_id, user, session)
        cp = session.get(RaceCheckpoint, cp_id)
        if cp is None or str(cp.race_id) != race_id:
            raise HTTPException(status_code=404, detail="checkpoint not found")
        session.delete(cp)
        session.commit()


# ── Race readiness config keys ────────────────────────────────────────────────
# These AppConfig keys control the thresholds used by GET /api/races/{id}/readiness.
# Absent keys fall back to the named constants from training_load.
_RDNS_CFG_BURIED_CEILING = "readiness.form_buried_ceiling"
_RDNS_CFG_FRESH_FLOOR = "readiness.form_fresh_floor"
_RDNS_CFG_MIN_HISTORY_WEEKS = "readiness.min_history_weeks"
_RDNS_CFG_PEAK_TOLERANCE = "readiness.peak_tracking_tolerance"

# How many distinct workout days per minimum-history week are required on average
# before a projection is considered meaningful.  At 1.0, the athlete must have
# logged at least one workout for every week in the minimum-history window.
_RDNS_MIN_WORKOUT_DAYS_PER_WEEK = 1


def _rdns_cfg_float(key: str, default: float) -> float:
    """Read a float from AppConfig; return default if absent or unparseable."""
    val = _get_app_config(key, "")
    if not val:
        return default
    try:
        return float(val)
    except ValueError:
        return default


def _rdns_cfg_int(key: str, default: int) -> int:
    """Read an int from AppConfig; return default if absent or unparseable."""
    val = _get_app_config(key, "")
    if not val:
        return default
    try:
        return int(val)
    except ValueError:
        return default


def _rdns_classify_zone(tsb: float, buried_ceiling: float, fresh_floor: float) -> str:
    """Classify a TSB value into a zone using configurable thresholds.

    Uses the canonical zone vocabulary defined in backend/services/training_load.py
    (_classify_zone / performance_curve): buried / neutral / fresh.

    Zones:
        buried  — TSB is below buried_ceiling (athlete is over-reached)
        fresh   — TSB is at or above fresh_floor (athlete is well-rested)
        neutral — TSB is between the two thresholds
    """
    if tsb < buried_ceiling:
        return "buried"
    if tsb >= fresh_floor:
        return "fresh"
    return "neutral"


_RACE_READINESS_UNSET = object()


@app.get("/api/races/{race_id}/readiness")
def get_race_readiness(race_id: str, user: User = Depends(resolve_user)):
    """Return combined race-readiness data for the given race.

    Aggregates form_curve, projected_form, taper_recommendation, on_track, and
    specificity_progress in a single response.  All thresholds are read from
    AppConfig; no numeric constant is hardcoded in this function body.

    Returns:
        200 with readiness dict on success.
        403 when the race belongs to a different user.
        404 when the race_id does not exist or is invalid.
    """
    return _race_readiness_impl(race_id, user)


def _race_readiness_impl(
    race_id: str,
    user: User,
    _shared_load_curves=None,
    _shared_threshold_pace=_RACE_READINESS_UNSET,
):
    """Core of get_race_readiness(), extracted so callers computing readiness
    for multiple races of the same user in one request (e.g. the Plan bundle)
    can pass in the shared 180-day TSS/EWMA series and threshold_pace instead
    of each race re-querying/recomputing identical per-user data."""
    # ── 1. Parse and resolve race ─────────────────────────────────────────────
    try:
        rid = _uuid.UUID(race_id)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"invalid race id format: {race_id!r}")

    with Session(engine) as db:
        race = db.get(Race, rid)

    if race is None:
        raise HTTPException(status_code=404, detail="race not found")
    if race.user_id != user.id:
        raise HTTPException(status_code=404, detail="race not found")

    # ── 2. Read all thresholds from configuration ─────────────────────────────
    buried_ceiling = _rdns_cfg_float(_RDNS_CFG_BURIED_CEILING, FORM_BURIED_CEILING)
    fresh_floor = _rdns_cfg_float(_RDNS_CFG_FRESH_FLOOR, FORM_FRESH_FLOOR)
    min_history_weeks = _rdns_cfg_int(_RDNS_CFG_MIN_HISTORY_WEEKS, 8)
    peak_tolerance = _rdns_cfg_float(_RDNS_CFG_PEAK_TOLERANCE, PEAK_TRACKING_TOLERANCE)

    today = _today_bkk()

    # ── 3. Load historical TSS series for form_curve (6-month warmup window) ──
    warmup_start = today - _timedelta(days=180)
    if _shared_load_curves is not None:
        tss_series, load_curves = _shared_load_curves
    else:
        tss_series = daily_tss_series(str(user.id), warmup_start, today)
        _ctl_days, _atl_days = resolve_user_ewma_days(str(user.id))
        load_curves = compute_load_curves(tss_series, ctl_days=_ctl_days, atl_days=_atl_days)

    # ── 4. Build form_curve with configurable zone labels ─────────────────────
    form_curve = [
        {
            "date": row["date"].isoformat(),
            "form": row["tsb"],
            "zone": _rdns_classify_zone(row["tsb"], buried_ceiling, fresh_floor),
        }
        for row in load_curves
    ]

    # ── 5. Determine building_baseline ───────────────────────────────────────
    # Count distinct days with non-zero TSS within the minimum-history window.
    # If fewer than (min_history_weeks * _RDNS_MIN_WORKOUT_DAYS_PER_WEEK) days
    # have workouts, there is not enough history to project meaningfully.
    history_window_start = today - _timedelta(days=min_history_weeks * 7)
    workout_days_in_window = sum(
        1 for d, tss in tss_series
        if tss > 0 and d >= history_window_start
    )
    required_workout_days = min_history_weeks * _RDNS_MIN_WORKOUT_DAYS_PER_WEEK
    building_baseline = workout_days_in_window < required_workout_days

    # ── 6. Today's fitness state (CTL, ATL, TSB) from end of load curves ─────
    last_row = load_curves[-1]
    fitness_state = {
        "ctl": last_row["ctl"],
        "atl": last_row["atl"],
        "date": last_row["date"],
        # Race priority selects the taper length: A-race gets the full
        # A_RACE_TAPER_DAYS, a B/C tune-up gets the shorter B_RACE_TAPER_DAYS.
        # Without this every race was tapered like a goal race (issue #1605).
        # Anything that isn't "B" falls through to the A-race default, so a
        # null or unexpected priority stays conservative.
        "priority": getattr(race, "priority", None) or "A",
    }
    current_tsb = last_row["tsb"]

    # ── 7. projected_form and taper_recommendation (only when sufficient history) ──
    projected_form: Optional[dict] = None
    taper_rec: Optional[dict] = None

    if not building_baseline:
        race_date = race.race_date
        proj = project_form(fitness_state, 0.0, race_date)
        if not proj["reason"]:
            projected_form = {
                day["date"].isoformat(): day["form"]
                for day in proj["days"]
            }

        taper_raw = taper_recommendation(fitness_state, race_date, TARGET_FORM_LOWER)
        if not taper_raw["reason"]:
            taper_rec = {
                "taper_start_date": taper_raw["taper_start_date"].isoformat()
                if taper_raw["taper_start_date"] else None,
                "message": taper_raw["message"],
                "achievable": taper_raw["achievable"],
            }

    # ── 8. on_track via peak_tracking ────────────────────────────────────────
    # Derive the projected form for today from the taper plan.
    # The plan: taper started DEFAULT_TAPER_DAYS before race_date at whatever
    # fitness state the athlete had on that date.
    # If we are within the taper window (today >= taper_start) and history is
    # sufficient, compute the planned form for today by projecting from the
    # fitness state at taper_start with zero load.
    on_track_result = peak_tracking(None, None)  # default: insufficient data
    taper_start = race.race_date - _timedelta(days=DEFAULT_TAPER_DAYS)

    if not building_baseline and today >= taper_start:
        # Compute fitness state at taper_start by running load curves up to that date
        taper_start_series = daily_tss_series(str(user.id), warmup_start, taper_start)
        _ctl_days, _atl_days = resolve_user_ewma_days(str(user.id))
        taper_start_curves = compute_load_curves(taper_start_series, ctl_days=_ctl_days, atl_days=_atl_days)
        taper_start_state = {
            "ctl": taper_start_curves[-1]["ctl"],
            "atl": taper_start_curves[-1]["atl"],
            "date": taper_start_curves[-1]["date"],
        }
        # Project forward from taper_start to today with zero load (taper assumption)
        plan_proj = project_form(taper_start_state, 0.0, today)
        if not plan_proj["reason"] and plan_proj["days"]:
            projected_today = plan_proj["days"][-1]["form"]
            on_track_result = peak_tracking(current_tsb, projected_today, tolerance=peak_tolerance)

    on_track_status = on_track_result.get("status")
    on_track_bool = on_track_status in ("on track", "ahead") if on_track_status else None

    # ── 9. specificity_progress, timeline_markers, and user thresholds ──────────
    # Fetch recent runs (last 90 days), B/C-race + checkpoint markers, and user
    # preferences (for threshold_pace) in one DB session so the route handler
    # owns all data access.
    run_window_start = today - _timedelta(days=90)
    with Session(engine) as db:
        from sqlalchemy import text as _text
        recent_runs_rows = db.execute(
            _text(
                """
                SELECT distance_km, duration_seconds
                FROM workouts
                WHERE user_id = :uid
                  AND workout_date >= :since
                  AND workout_type IN ('run', 'running', 'race')
                  AND distance_km IS NOT NULL
                  AND duration_seconds IS NOT NULL
                ORDER BY workout_date DESC
                """
            ),
            {"uid": str(user.id), "since": run_window_start},
        ).fetchall()

        marker_rows = db.execute(
            _text(
                """
                SELECT race_date, race_type, priority, name
                FROM races
                WHERE user_id = :uid
                  AND id != :race_id
                  AND race_date > :today
                  AND race_date < :race_date
                  AND (
                    (race_type = 'race' AND priority IN ('B', 'C'))
                    OR race_type = 'checkpoint'
                  )
                ORDER BY race_date ASC
                """
            ),
            {
                "uid": str(user.id),
                "race_id": str(race.id),
                "today": today,
                "race_date": race.race_date,
            },
        ).fetchall()

        if _shared_threshold_pace is not _RACE_READINESS_UNSET:
            threshold_pace = _shared_threshold_pace
        else:
            user_prefs_row = db.query(UserPreferences).filter(
                UserPreferences.user_id == user.id
            ).first()
            threshold_pace = (
                user_prefs_row.threshold_pace_seconds_per_km
                if user_prefs_row else None
            )

        # Fetch per-user stimulus history for the economy ceiling bonus.
        _snap_rows = (
            db.query(EconomyCeilingSnapshot)
            .filter(EconomyCeilingSnapshot.user_id == user.id)
            .order_by(EconomyCeilingSnapshot.snapshot_date.asc())
            .all()
        )
        _stimulus_history = [
            (row.snapshot_date, row.economy_stimulus) for row in _snap_rows
        ]

    import types as _types

    recent_runs = [
        _types.SimpleNamespace(
            distance_km=float(r[0]),
            duration_seconds=int(r[1]),
        )
        for r in recent_runs_rows
        if r[0] and r[1]
    ]

    spec_result = _specificity_progress(race, recent_runs)

    timeline_markers = []
    for row in marker_rows:
        r_date, r_type, r_priority, r_name = row[0], row[1], row[2], row[3]
        marker_type = "checkpoint" if r_type == "checkpoint" else f"{r_priority}-race"
        timeline_markers.append({
            "date": r_date.isoformat(),
            "type": marker_type,
            "label": r_name,
        })

    # ── 10. Compute time_curve (historical + projected estimated finish times) ───
    # The time curve maps TSB-derived expressible scores to estimated race finish
    # times, giving a view of how the projected race performance evolves over time.
    # Confidence bands (from projection.py) are included for projected entries.
    _tc_thresholds = {"threshold_pace_seconds_per_km": threshold_pace}
    _tc_distance = float(race.distance_km) if race.distance_km else None

    # Anchor the estimate on DEMONSTRATED fitness: invert the best finished race
    # within 90 days into an endurance ceiling and use it as the estimate
    # baseline, instead of the CTL-derived score which discards race results
    # (issue #1226). Falls back to the CTL ceiling when no recent race exists.
    _anchor_cut = today - _timedelta(days=90)
    _done_races = (
        db.query(Race)
        .filter(
            Race.user_id == user.id,
            Race.status == "done",
            Race.actual_time_seconds.isnot(None),
            Race.distance_km.isnot(None),
            Race.race_date >= _anchor_cut,
        )
        .all()
    )
    _race_anchor_ceiling = None
    if threshold_pace and float(threshold_pace) > 0:
        from backend.services.score_ceiling import (
            ceiling_from_b_race_result as _ceiling_from_race,
        )
        for _dr in _done_races:
            _c = _ceiling_from_race(
                _dr.actual_time_seconds, float(_dr.distance_km), float(threshold_pace)
            )
            _ec = _c.get("endurance_ceiling")
            if _ec is not None and (
                _race_anchor_ceiling is None or _ec > _race_anchor_ceiling
            ):
                _race_anchor_ceiling = _ec

    # Riegel floor: the model must never predict SLOWER than the Riegel
    # equivalent of a race the athlete actually finished in the last 90 days
    # (T2 = T1 × (D2/D1)^1.06 — backend/services/riegel.py). The expressible-
    # score chain punishes current fatigue (score × (1 + tsb/20)); mid-build
    # that suppressed the estimate BELOW a demonstrated result (reported live:
    # projected half 2:38 while the athlete ran 2:19 ten weeks earlier with
    # LOWER scores). A demonstrated result is a fact; a TSB-suppressed
    # heuristic is not — the fact wins. History samples are only capped from
    # the demonstrated race's own date forward.
    from backend.services.riegel import riegel_project as _riegel_project

    _riegel_caps: list[tuple] = []  # (race_date, equivalent_seconds at THIS race's distance)
    if _tc_distance:
        for _dr in _done_races:
            _eq = _riegel_project(_dr.actual_time_seconds, float(_dr.distance_km), _tc_distance)
            if _eq is not None:
                _riegel_caps.append((_dr.race_date, int(_eq)))

    def _riegel_cap_for(sample_date):
        caps = [eq for rd, eq in _riegel_caps if rd <= sample_date]
        return min(caps) if caps else None

    # Calibration correction — the weighted blend of stored predicted-vs-
    # actual race corrections (recency + distance-similarity, clamped ±10%;
    # backend/services/race_calibration.py). Applied to every raw estimate
    # BEFORE the Riegel floor cap: the correction fixes systematic model
    # bias, the floor stays the hard demonstrated-result bound. Unlike the
    # 90-day anchor/floor this never expires.
    from backend.services.race_calibration import (
        combined_correction as _combined_correction,
        load_calibrations as _load_calibrations,
    )

    _cal_rows = _load_calibrations(str(user.id), db)
    _cal_blend = _combined_correction(_cal_rows, _tc_distance, today=today)
    _correction = _cal_blend["correction"]

    def _corrected(seconds: int, sample_date) -> int:
        seconds = int(round(seconds * _correction))
        cap = _riegel_cap_for(sample_date)
        if cap is not None and seconds > cap:
            seconds = cap
        return seconds

    # Base score for the estimate chain — the athlete's DISPLAYED End/Spd
    # scores, blended by log-distance weight (10 K leans on Speed, marathon
    # on Endurance; see race_finish_estimator.blended_scores_estimate). This
    # is what makes the estimate reconcile with the score cards: higher
    # scores → faster estimate, always. Falls back to the old race-anchor /
    # CTL ceiling only when the athlete has no endurance score yet. The
    # per-day TSB factor, calibration correction, and Riegel floor still
    # apply on top.
    from backend.services.race_finish_estimator import (
        blended_scores_estimate as _blended_scores_estimate,
        speed_weight_for_distance as _speed_weight_for_distance,
    )

    _cur_scores = _athlete_scores_as_of(db, user.id, today)
    _cur_end = _cur_scores.get("endurance")
    _cur_spd = _cur_scores.get("speed")
    _score_anchored = _cur_end is not None and _tc_distance
    _blend_base: Optional[float] = None
    if _score_anchored:
        _w_s = _speed_weight_for_distance(_tc_distance) if _cur_spd is not None else 0.0
        _blend_base = _w_s * (_cur_spd or 0.0) + (1.0 - _w_s) * _cur_end

    def _base_ceiling(ctl_value):
        if _blend_base is not None:
            return _blend_base
        if _race_anchor_ceiling is not None:
            return _race_anchor_ceiling
        return _projected_ctl_to_score_ceiling(
            ctl_value,
            stimulus_history=_stimulus_history,
            reference_date=today,
        )["endurance_ceiling"]

    def _fmt_finish(seconds: int) -> str:
        return f"{seconds // 3600}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"

    # History: last 90 days of load_curves → expressible score → estimated finish time
    _tc_history_cutoff = today - _timedelta(days=90)
    time_curve_history = []
    for _row in load_curves:
        if _row["date"] < _tc_history_cutoff:
            continue
        _base = _base_ceiling(_row["ctl"])
        _expr = _base * _capped_form_factor(_row["tsb"], _TIME_CURVE_CEILING_TSB)
        _est = _score_to_estimated_finish_time(_expr, _tc_thresholds, _tc_distance)
        if _est["estimated_finish_seconds"] is not None:
            _sec = _corrected(_est["estimated_finish_seconds"], _row["date"])
            time_curve_history.append({
                "date": _row["date"].isoformat(),
                "estimated_finish_seconds": _sec,
                "estimated_finish_time": _fmt_finish(_sec),
            })

    # Projection: from today to race_date with zero load (taper assumption) + confidence band
    time_curve_projection = []
    if not building_baseline:
        _days_to_race = (race.race_date - today).days
        if _days_to_race > 0:
            _planned = [0.0] * _days_to_race
            _proj_series = _project_fitness(
                planned_load=_planned,
                start_ctl=last_row["ctl"],
                start_atl=last_row["atl"],
                start_date=today,
            )
            for _day, _day_data in sorted(_proj_series.items()):
                _base = _base_ceiling(_day_data["ctl"])
                _expr = _base * _capped_form_factor(_day_data["tsb"], _TIME_CURVE_CEILING_TSB)
                _est = _score_to_estimated_finish_time(_expr, _tc_thresholds, _tc_distance)
                if _est["estimated_finish_seconds"] is None:
                    continue
                _sec = _corrected(_est["estimated_finish_seconds"], _day)
                # Treat confidence_band_days as a percentage of estimated finish time.
                # band(7) ≈ 1.3%, band(90) ≈ 4.7% — a realistic uncertainty envelope.
                _cb_pct = _day_data["confidence_band"]
                _band_sec = int(_sec * _cb_pct / 100.0)
                time_curve_projection.append({
                    "date": _day.isoformat(),
                    "estimated_finish_seconds": _sec,
                    "estimated_finish_time": _fmt_finish(_sec),
                    "confidence_band_seconds": _band_sec,
                    "upper_seconds": _sec + _band_sec,
                    "lower_seconds": max(0, _sec - _band_sec),
                })

    # Goal finish time
    _goal_secs = race.goal_time_seconds if race.goal_time_seconds else None
    _goal_str: Optional[str] = None
    if _goal_secs:
        _gh = _goal_secs // 3600
        _gm = (_goal_secs % 3600) // 60
        _gs = _goal_secs % 60
        _goal_str = f"{_gh}:{_gm:02d}:{_gs:02d}"

    # ── 11. Assemble response ─────────────────────────────────────────────────
    response: dict = {
        "race_id": str(race.id),
        "building_baseline": building_baseline,
        "form_curve": form_curve,
        "on_track": {
            "on_track": on_track_bool,
            "status_summary": on_track_status or on_track_result.get("reason") or "insufficient data",
            "gap": on_track_result.get("gap"),
        },
        "specificity_progress": spec_result,
        "timeline_markers": timeline_markers,
        "time_curve": {
            "history": time_curve_history,
            "projection": time_curve_projection,
            "goal_finish_seconds": _goal_secs,
            "goal_finish_time": _goal_str,
            # Riegel equivalent of the best demonstrated race in the last 90
            # days at THIS race's distance — the cap already applied to every
            # sample above; surfaced so the UI can say why an estimate is
            # anchored. None when no recent finished race exists.
            "riegel_floor_seconds": _riegel_cap_for(today),
            # Applied calibration correction (weighted blend of predicted-vs-
            # actual from finished races; 1.0 = no data / perfectly calibrated).
            "calibration_correction": round(_correction, 4),
            "calibration_n_races": _cal_blend["n"],
            # Interpretable decomposition of the estimate: per-anchor paces
            # from the athlete's own End/Spd scores and the blend weight —
            # "with this Endurance you hold X /km here; with this Speed, Y;
            # blended → Z". None when the estimate isn't score-anchored.
            "estimate_basis": (
                _blended_scores_estimate(_cur_end, _cur_spd, _tc_distance, _tc_thresholds).get("basis")
                if _score_anchored else None
            ),
        },
    }

    if not building_baseline:
        if projected_form is not None:
            response["projected_form"] = projected_form
        if taper_rec is not None:
            response["taper_recommendation"] = taper_rec  # kept for backward compatibility
            response["taper"] = taper_rec  # canonical key per issue #713

    return JSONResponse(response)


# ── Threshold suggestions ──────────────────────────────────────────────────────

_SUGGESTION_KEYS = ("ftp_w", "threshold_hr", "threshold_pace_seconds_per_km")

# Standard power durations (seconds) used when building the user's power curve.
_POWER_DURATION_LADDER = [300, 600, 1200, 1800, 3600]


def _build_user_power_curve(session, user_id) -> dict:
    """Return a {duration_seconds: best_avg_power_watts} dict for the user.

    For each duration D the value is the highest workout-level avg_power found
    across all workouts whose total duration is at least D seconds.  Splits with
    a shorter individual duration than the full workout can also contribute
    (same ≥ D rule applied to split.duration_seconds).
    """

    curve: dict = {}
    for d in _POWER_DURATION_LADDER:
        # Workout-level aggregate power
        w_best = (
            session.query(func.max(Workout.avg_power))
            .filter(
                Workout.user_id == user_id,
                Workout.duration_seconds >= d,
                Workout.avg_power.isnot(None),
            )
            .scalar()
        )
        # Split-level power (can be higher than workout average)
        s_best = (
            session.query(func.max(WorkoutSplit.avg_power))
            .join(Workout, WorkoutSplit.workout_id == Workout.id)
            .filter(
                Workout.user_id == user_id,
                WorkoutSplit.duration_seconds >= d,
                WorkoutSplit.avg_power.isnot(None),
            )
            .scalar()
        )
        candidates = [v for v in (w_best, s_best) if v is not None]
        if candidates:
            curve[d] = float(max(candidates))
    return curve


def _build_user_recent_runs(session, user_id, limit: int = 30) -> list:
    """Return a list of run dicts for the user's most recent runs.

    Each dict has ``duration_seconds``, ``avg_pace_seconds_per_km``, and
    ``avg_hr_bpm``.  Only runs with both distance and duration set are included.
    """
    workouts = (
        session.query(Workout)
        .filter(
            Workout.user_id == user_id,
            Workout.workout_type == "run",
            Workout.duration_seconds.isnot(None),
            Workout.distance_km.isnot(None),
        )
        .order_by(Workout.workout_date.desc())
        .limit(limit)
        .all()
    )
    runs = []
    for w in workouts:
        if w.distance_km and float(w.distance_km) > 0:
            runs.append({
                "duration_seconds": w.duration_seconds,
                "avg_pace_seconds_per_km": w.duration_seconds / float(w.distance_km),
                "avg_hr_bpm": w.avg_hr,
            })
    return runs


def _pending_suggestions(session, user_id) -> dict:
    """Compute suggestions and filter out already-accepted ones.

    Returns a dict of ``{key: {"value": ..., "high_confidence": ..., "formula": ...}}``
    for threshold keys that are not yet marked ``source = "user_accepted"`` in
    ``user_preferences``.  The ``formula`` key carries a human-readable description
    of how the suggestion was derived (e.g. "best 20-minute power multiplied by 0.95").
    """
    from backend.services.threshold_suggestions import suggest_thresholds

    duration_curve = _build_user_power_curve(session, user_id)
    recent_runs = _build_user_recent_runs(session, user_id)
    result = suggest_thresholds(duration_curve, recent_runs)

    # Insufficient-data sentinel: the service returns {"suggestions": {}, "reason": ...}
    if "suggestions" in result:
        return {}

    debug = result.get("debug", {})

    prefs = (
        session.query(UserPreferences)
        .filter(UserPreferences.user_id == user_id)
        .first()
    )

    pending = {}
    for key in _SUGGESTION_KEYS:
        if key not in result:
            continue
        source_attr = f"{key}_source"
        existing_source = getattr(prefs, source_attr, None) if prefs else None
        if existing_source != "user_accepted":
            entry = dict(result[key])
            entry["formula"] = (debug.get(key) or {}).get("formula", "")
            pending[key] = entry
    return pending


# ── Race note endpoint (issue #1761) ──────────────────────────────────────────


@app.get("/api/races/{race_id}/note")
def get_race_note(race_id: str, user: User = Depends(resolve_user)):
    """Return structured race facts for content generation (issue #1761).

    Versioned JSON contract — no narrative prose.  Includes goal vs finish
    delta, PR context, training-load snapshot at race day, and checkpoint splits.
    """
    try:
        rid = _uuid.UUID(race_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail="invalid race_id")

    with Session(engine) as session:
        race = session.get(Race, rid)
        if race is None or race.user_id != user.id:
            raise HTTPException(status_code=404, detail="race not found")

        snap = (
            session.query(TrainingLoadSnapshot)
            .filter(
                TrainingLoadSnapshot.user_id == user.id,
                TrainingLoadSnapshot.snapshot_date == race.race_date,
            )
            .first()
        )

        prs_on_date = (
            session.query(PersonalRecord)
            .filter(
                PersonalRecord.user_id == user.id,
                PersonalRecord.achieved_on == race.race_date,
            )
            .all()
        )

        pr_context = None
        if prs_on_date:
            pr = prs_on_date[0]
            prev_prs = (
                session.query(PersonalRecord)
                .filter(
                    PersonalRecord.user_id == user.id,
                    PersonalRecord.track_key == pr.track_key,
                    PersonalRecord.achieved_on < race.race_date,
                )
                .order_by(PersonalRecord.achieved_on.desc())
                .all()
            )
            margin_seconds = None
            if prev_prs:
                margin_seconds = float(pr.value_numeric) - float(prev_prs[0].value_numeric)
            pr_context = {
                "set_pr": True,
                "track_key": pr.track_key,
                "track_name": pr.track_name,
                "value_seconds": float(pr.value_numeric),
                "margin_seconds": margin_seconds,
            }

        checkpoints = (
            session.query(RaceCheckpoint)
            .filter(RaceCheckpoint.race_id == race.id)
            .order_by(RaceCheckpoint.target_distance_km)
            .all()
        )

        goal = race.goal_time_seconds
        finish = race.actual_time_seconds
        delta = (finish - goal) if (goal is not None and finish is not None) else None

        return JSONResponse({
            "version": "1",
            "race": {
                "id": str(race.id),
                "name": race.name,
                "race_date": str(race.race_date),
                "distance_km": float(race.distance_km) if race.distance_km is not None else None,
                "priority": race.priority,
                "status": race.status,
                "goal_time_seconds": goal,
                "finish_time_seconds": finish,
                "goal_vs_finish_delta_seconds": delta,
            },
            "personal_record": pr_context,
            "fitness": {
                "ctl": snap.ctl,
                "atl": snap.atl,
                "tsb": snap.tsb,
            } if snap is not None else None,
            "checkpoints": [
                {
                    "label": cp.label,
                    "target_distance_km": float(cp.target_distance_km) if cp.target_distance_km is not None else None,
                    "target_pace_seconds_per_km": cp.target_pace_seconds_per_km,
                    "target_duration_seconds": cp.target_duration_seconds,
                    "met": cp.met,
                }
                for cp in checkpoints
            ],
        })


@app.get("/api/thresholds/suggestions")
def get_threshold_suggestions(user: User = Depends(resolve_user)):
    """Return pending threshold suggestions for the authenticated user.

    A suggestion is pending when ``suggest_thresholds`` returns a value for
    that key and the user has not yet accepted it (``source != "user_accepted"``
    in ``user_preferences``).  Returns HTTP 200 with an empty list when no
    suggestions exist — never 404 or 500 for the no-suggestions state.
    """
    with Session(engine) as session:
        pending = _pending_suggestions(session, user.id)
        return JSONResponse({"pending": pending})


@app.post("/api/thresholds/suggestions/accept")
async def accept_threshold_suggestions(
    request: Request,
    user: User = Depends(resolve_user),
):
    """Accept a subset of suggested threshold values and persist them.

    Payload: ``{"keys": ["ftp_w", "threshold_hr", ...]}``

    Only the keys listed in ``keys`` are written to ``user_preferences``.
    Threshold values that exist in ``user_preferences`` with any source are
    not overwritten unless the caller explicitly includes that key in the
    payload.  Each written record gets ``source = "user_accepted"``.

    Returns ``{"written": {key: value, ...}, "skipped": [key, ...]}`` — a
    structured confirmation of which keys were persisted and their new values.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid JSON body")

    keys_to_accept = body.get("keys", [])
    if not isinstance(keys_to_accept, list):
        raise HTTPException(status_code=422, detail="'keys' must be a list")

    # Validate requested keys are recognised threshold keys
    unknown = [k for k in keys_to_accept if k not in _SUGGESTION_KEYS]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown threshold keys: {unknown}. Valid keys: {list(_SUGGESTION_KEYS)}",
        )

    with Session(engine) as session:
        # Use _pending_suggestions to get only keys not yet accepted.
        pending = _pending_suggestions(session, user.id)

        # AC7: every requested key must have a pending suggestion; error otherwise.
        if keys_to_accept:
            missing = [k for k in keys_to_accept if k not in pending]
            if missing:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"No pending suggestion for key(s): {missing}. "
                        f"Pending suggestions available for: {list(pending.keys())}"
                    ),
                )

        if not keys_to_accept:
            return JSONResponse({"written": {}, "skipped": []})

        # Get or create user preferences row
        prefs = (
            session.query(UserPreferences)
            .filter(UserPreferences.user_id == user.id)
            .first()
        )
        if prefs is None:
            prefs = UserPreferences(user_id=user.id)
            session.add(prefs)

        _now = _datetime.now(_timezone.utc)
        written: dict = {}
        for key in keys_to_accept:
            value = pending[key]["value"]
            setattr(prefs, key, value)
            setattr(prefs, f"{key}_source", "user_accepted")
            _ts_attr = f"{key}_updated_at"
            if hasattr(prefs, _ts_attr):
                setattr(prefs, _ts_attr, _now)
            written[key] = value

        prefs.updated_at = _now
        session.commit()
        # Run the full performance backfill in background so scores and the
        # fitness chart reflect the newly accepted thresholds without blocking
        # the HTTP response.  Idempotent; safe to re-run.
        _trigger_performance_backfill_background(user.id)
        return JSONResponse({"written": written, "skipped": []})


@app.get("/api/thresholds/device-zones")
def get_device_zones(user: User = Depends(resolve_user)):
    """Return device-sourced power zones for the authenticated user (read-only).

    Pulls the most recent Stryd activity that contains ``power_zones`` data and
    returns the zone breakdown and critical power value from the device.  The
    response intentionally carries no edit surface — these values come from the
    device and can only change via a Stryd sync.

    Returns ``{"source": "stryd", "critical_power_w": <int|null>,
    "zones": {...}}`` when data is available, or ``{"source": null, "zones": {}}``
    when the user has no Stryd activity with power zone data.
    """
    with Session(engine) as session:
        from sqlalchemy import desc as _sa_desc

        latest = (
            session.query(StrydActivity)
            .filter(
                StrydActivity.user_id == user.id,
                StrydActivity.power_zones.isnot(None),
            )
            .order_by(_sa_desc(StrydActivity.start_time))
            .first()
        )

        if latest is None or not latest.power_zones:
            return JSONResponse({"source": None, "critical_power_w": None, "zones": {}})

        pz = latest.power_zones or {}
        critical_power = pz.get("critical_power_w")

        # Extract per-zone values (keys starting with "z")
        zones = {k: v for k, v in pz.items() if str(k).startswith("z")}

        return JSONResponse({
            "source": "stryd",
            "critical_power_w": critical_power,
            "zones": zones,
            "activity_date": latest.start_time.date().isoformat() if latest.start_time else None,
        })


# ── Critical Power staleness + confirmed update (#1877) ──────────────────────

@app.get("/api/cp/staleness")
def get_cp_staleness(user: User = Depends(resolve_user)):
    """CP staleness verdict, suggested CP (if any) and Stryd CP for the session user."""
    from backend.services.cp_staleness import get_cp_status

    with Session(engine) as session:
        return JSONResponse(get_cp_status(session, user.id, _today_bkk()))


@app.get("/api/cp/history")
def get_cp_history(user: User = Depends(resolve_user)):
    from backend.services.cp_staleness import list_cp_history

    with Session(engine) as session:
        return JSONResponse({"history": list_cp_history(session, user.id)})


@app.post("/api/cp/update")
async def post_cp_update(request: Request, user: User = Depends(resolve_user)):
    """Athlete-confirmed CP update. Body: ``{"cp_w": int, "source": "suggested"|"stryd"|"manual"}``.

    CP is never changed automatically; this is the only write path for the
    suggestion flow. Writes ftp_w/ftp_w_source/ftp_w_updated_at and a cp_history row.
    """
    from backend.services.cp_staleness import VALID_SOURCES, apply_cp_update, validate_cp

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid JSON body")
    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail="Invalid JSON body")
    cp_w = body.get("cp_w")
    source = body.get("source", "manual")
    errors = []
    msg = validate_cp(cp_w)
    if msg:
        errors.append({"field": "cp_w", "msg": msg})
    if source not in VALID_SOURCES:
        errors.append({"field": "source", "msg": f"source must be one of {', '.join(VALID_SOURCES)}"})
    if errors:
        raise HTTPException(status_code=422, detail=errors)

    with Session(engine) as session:
        result = apply_cp_update(session, user.id, cp_w, source, _today_bkk())
        session.commit()
        try:
            _recompute_user_running_tss(user.id, session)
            session.commit()
        except Exception as _exc:
            _logging.getLogger(__name__).warning(
                "recompute_user_running_tss failed for user %s: %s", user.id, _exc, exc_info=True
            )
        _trigger_performance_backfill_background(user.id)
        result["status"] = "fresh"
        return JSONResponse(result)


# ── Athlete duration curve ────────────────────────────────────────────────────

@app.get("/api/athletes/{athlete_id}/duration-curve")
def get_athlete_duration_curve(athlete_id: str, current_user: User = Depends(resolve_user)):
    """Return the per-athlete best-effort duration curve across all run workouts.

    Returns 200 with an empty curve and a ``reason`` field when the athlete exists
    but has no runs on record. The athlete is always the authenticated session user.

    Each curve entry includes duration, best_value, source_workout_id, source_date,
    and a debug object identifying the source workout.
    """
    try:
        if _uuid.UUID(athlete_id) != current_user.id:
            raise HTTPException(status_code=404, detail="Athlete not found")
    except ValueError:
        raise HTTPException(status_code=404, detail="Athlete not found")
    uid = current_user.id

    with Session(engine) as session:
        athlete = session.get(User, uid)
        if athlete is None:
            raise HTTPException(status_code=404, detail="Athlete not found")

        curve_data = _get_athlete_duration_curve(uid, session)

        if not curve_data:
            return JSONResponse({
                "athleteId": str(uid),
                "curve": [],
                "debug": [],
                "reason": "No runs found for athlete",
            })

        # Batch-load workout names for debug labels
        workout_ids = set()
        for entry in curve_data.values():
            wid = entry.get("workout_id")
            if wid:
                try:
                    workout_ids.add(_uuid.UUID(wid))
                except (ValueError, AttributeError):
                    pass

        workout_names: dict = {}
        if workout_ids:
            rows = (
                session.query(Workout.id, Workout.name)
                .filter(Workout.id.in_(workout_ids))
                .all()
            )
            workout_names = {str(r.id): r.name for r in rows}

    curve_entries = sorted(
        [
            {
                "duration": int(dur),
                "best_value": entry["best_value"],
                "source_workout_id": entry["workout_id"],
                "source_date": entry.get("date"),
                "debug": {
                    "workout_label": workout_names.get(entry["workout_id"])
                    or entry["workout_id"],
                    "confidence": entry.get("confidence"),
                },
            }
            for dur, entry in curve_data.items()
        ],
        key=lambda e: e["duration"],
    )

    return JSONResponse({
        "athleteId": str(uid),
        "curve": curve_entries,
        "debug": [e["debug"] for e in curve_entries],
    })


# ── Athlete detected personal records ─────────────────────────────────────────

@app.get("/api/athletes/{athlete_id}/detected-prs")
def get_athlete_detected_prs(athlete_id: str, user: User = Depends(resolve_user)):
    """Return automatically detected personal records for the authenticated athlete.

    Computes speed, power, and volume records on the fly from run history and
    the stored best-effort duration curve.  No manual PR entry is required.

    Speed records: fastest estimated time at each standard distance (1 km, 1 mile,
    5 km, 10 km, half marathon, marathon).
    Power records: highest mean power at standard durations (1 min, 5 min, 20 min).
    Volume records: longest run by distance, longest by duration, best weekly totals.

    Returns 200 with ``speedRecords``, ``powerRecords``, and ``volumeRecords`` keys.
    """
    try:
        if _uuid.UUID(athlete_id) != user.id:
            raise HTTPException(status_code=404, detail="Athlete not found")
    except ValueError:
        raise HTTPException(status_code=404, detail="Athlete not found")
    from backend.services.pr_detection import fetch_and_detect_records

    uid = user.id

    with Session(engine) as session:
        athlete = session.get(User, uid)
        if athlete is None:
            raise HTTPException(status_code=404, detail="Athlete not found")

        records = fetch_and_detect_records(uid, session)

    return JSONResponse(records)


# ── Athlete performance scores ────────────────────────────────────────────────

_performance_log = _logging.getLogger(__name__)


def _latest_race_perf(session, user_id, as_of=None) -> dict | None:
    """Race VDOT-band perf point for the score re-anchor (proposal §4.3).

    Latest finished race (status='done' AND actual_time_seconds NOT NULL) by
    **race_date** — §4.3 anchors on the most recently *run* race, not the most
    recently edited row (ordering by updated_at let a back-filled older race
    steal the anchor from a newer one entered seconds earlier). updated_at is
    the tie-breaker for same-day races. Returns ``{"perf": float, "date":
    "YYYY-MM-DD"}`` on the universal VDOT band, or None when there is no usable
    race. When ``as_of`` is given, only races on/before that date are considered
    (for the as-of helper).
    """
    from backend.services.vdot import vdot_from_pace_duration, rescale_to_score

    q = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.status == "done",
            Race.actual_time_seconds.isnot(None),
            Race.distance_km.isnot(None),
        )
    )
    if as_of is not None:
        q = q.filter(Race.race_date <= as_of)
    race = q.order_by(Race.race_date.desc().nulls_last(), Race.updated_at.desc()).first()
    if race is None:
        return None
    try:
        dist_km = float(race.distance_km)
        secs = int(race.actual_time_seconds)
    except (TypeError, ValueError):
        return None
    if dist_km <= 0 or secs <= 0:
        return None
    velocity_m_per_min = (dist_km * 1000.0) / (secs / 60.0)
    duration_min = secs / 60.0
    perf = rescale_to_score(vdot_from_pace_duration(velocity_m_per_min, duration_min))
    return {"perf": perf, "date": race.race_date.isoformat() if race.race_date else None}


def _check_needs_thresholds(preferences) -> bool:
    """Return True when none of the three threshold values are set in preferences.

    Checks ftp_w, threshold_hr, and threshold_pace_seconds_per_km. Returns True
    when preferences is None or all three keys are absent or None.
    """
    if preferences is None:
        return True
    return not any(
        preferences.get(k) is not None
        for k in ("ftp_w", "threshold_hr", "threshold_pace_seconds_per_km")
    )


def _determine_performance_top_level_state(endurance_result, speed_result) -> str:
    """Return the top-level state string from both score results (issue #1020).

    Returns 'building_baseline' if either score signals it; returns 'scored'
    when both carry a numeric score field.  Caller is responsible for the
    'needs_thresholds' early-return and the 'error' try/except wrapping.
    """
    endurance_state = endurance_result.get("state") if isinstance(endurance_result, dict) else None
    speed_state = speed_result.get("state") if isinstance(speed_result, dict) else None

    if endurance_state == "building_baseline" or speed_state == "building_baseline":
        return "building_baseline"

    endurance_score = endurance_result.get("score") if isinstance(endurance_result, dict) else None
    speed_score = speed_result.get("score") if isinstance(speed_result, dict) else None
    if isinstance(endurance_score, (int, float)) and isinstance(speed_score, (int, float)):
        return "scored"

    # Unexpected shape (e.g. score: None from missing input) — treat as building_baseline
    return "building_baseline"


def _compute_perf_block_delta(today_score: float, block_start_score: float) -> float:
    """Return today_score − block_start_score (absolute scale, same formula version)."""
    return today_score - block_start_score


def _fetch_perf_block_delta(
    session,
    user_id,
    today,
    window_days: int,
    current_score: float,
    current_formula_version: str,
    score_type: str,
):
    """Query performance_score_history for the row at block_start_date.

    Returns the block delta (float) when a matching-version row exists at
    today - window_days, or None when history doesn't reach back that far or
    the formula version differs (version-mixing guard).

    score_type: 'endurance' | 'speed' — which column to read from the row.
    """
    from backend.models import PerformanceScoreHistory
    block_start = today - _timedelta(days=window_days)
    row = (
        session.query(PerformanceScoreHistory)
        .filter(
            PerformanceScoreHistory.user_id == user_id,
            PerformanceScoreHistory.score_date <= block_start,
            PerformanceScoreHistory.formula_version == current_formula_version,
        )
        .order_by(
            PerformanceScoreHistory.score_date.desc(),
            PerformanceScoreHistory.created_at.desc(),
        )
        .first()
    )
    if row is None:
        return None
    # Version-mixing guard: reject rows produced by a different formula version
    # even if they somehow passed the query filter (e.g. in tests with mock sessions).
    if getattr(row, "formula_version", None) != current_formula_version:
        return None
    block_start_score = getattr(row, score_type, None)
    if block_start_score is None:
        return None
    return _compute_perf_block_delta(current_score, block_start_score)


def _upsert_perf_score_history(
    session,
    user_id,
    score_date,
    endurance,
    speed,
    formula_version: str,
) -> None:
    """Upsert today's endurance/speed scores into performance_score_history.

    Idempotent: recomputing scores on the same day updates the row rather
    than inserting a duplicate (unique constraint on user_id+score_date+formula_version).
    Only called for the 'scored' state so null-score rows are never persisted.
    """
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from backend.models import PerformanceScoreHistory
    try:
        stmt = pg_insert(PerformanceScoreHistory).values(
            user_id=user_id,
            score_date=score_date,
            endurance=float(endurance) if endurance is not None else None,
            speed=float(speed) if speed is not None else None,
            formula_version=formula_version,
        )
        stmt = stmt.on_conflict_do_update(
            constraint="uq_performance_score_history_user_date_version",
            set_={"endurance": stmt.excluded.endurance, "speed": stmt.excluded.speed},
        )
        session.execute(stmt)
        session.commit()
    except Exception:
        _performance_log.warning(
            "Failed to upsert performance_score_history for user %s on %s",
            user_id,
            score_date,
            exc_info=True,
        )
        session.rollback()


def _get_perf_history_sparkline(session, user_id, today, window_days: int, formula_version: str):
    """Return (dates, endurance_values, speed_values) from performance_score_history.

    Reads rows for [today - window_days, today] with the current formula_version,
    ordered oldest-first. Returns ([], [], []) when no rows exist (caller falls back
    to in-request trend computation).
    """
    from backend.models import PerformanceScoreHistory
    cutoff = today - _timedelta(days=window_days)
    rows = (
        session.query(PerformanceScoreHistory)
        .filter(
            PerformanceScoreHistory.user_id == user_id,
            PerformanceScoreHistory.score_date >= cutoff,
            PerformanceScoreHistory.score_date <= today,
            PerformanceScoreHistory.formula_version == formula_version,
        )
        .order_by(PerformanceScoreHistory.score_date.asc())
        .all()
    )
    dates = [r.score_date.isoformat() for r in rows]
    endurance_vals = [r.endurance for r in rows]
    speed_vals = [r.speed for r in rows]
    return dates, endurance_vals, speed_vals


def _build_performance_response(
    state: str,
    endurance,
    speed,
    generated_at: str,
    reason: str | None = None,
) -> dict:
    """Assemble the canonical top-level performance response dict (issue #1020).

    Always includes state, endurance, speed, and generated_at.  The optional
    reason field is only included for state='error'.
    """
    body: dict = {
        "state": state,
        "endurance": endurance,
        "speed": speed,
        "generated_at": generated_at,
    }
    if reason is not None:
        body["reason"] = reason
    return body


def _build_performance_log_entry(
    preferences,
    runs,
    endurance,
    speed,
):
    """Assemble a structured log dict for the performance endpoint.

    All field access is guarded — this function must never raise even when
    preferences is None, runs is empty, or score dicts are missing keys.
    """
    user_preferences_found = preferences is not None

    if preferences is not None:
        ftp_w_present = bool(preferences.get("ftp_w") is not None)
        threshold_hr_present = bool(preferences.get("threshold_hr") is not None)
        threshold_pace_present = bool(preferences.get("threshold_pace_seconds_per_km") is not None)
    else:
        ftp_w_present = None
        threshold_hr_present = None
        threshold_pace_present = None

    runs_assembled_count = len(runs) if runs else 0
    laps_with_band_count = 0
    total_laps_count = 0
    for run in (runs or []):
        laps = run.get("laps") or [] if isinstance(run, dict) else []
        total_laps_count += len(laps)
        laps_with_band_count += sum(1 for lap in laps if lap.get("band") is not None)

    def _score_shape(result):
        if not isinstance(result, dict):
            return "null"
        if result.get("state") == "needs_thresholds":
            return "needs_thresholds"
        if result.get("state") == "building_baseline":
            return "building_baseline"
        score = result.get("score")
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            return "numeric"
        reason = result.get("reason") or ""
        if isinstance(reason, str) and reason.startswith("missing:"):
            return "missing-input"
        return "null"

    return {
        "event": "performance_score_computed",
        "user_preferences_found": user_preferences_found,
        "ftp_w_present": ftp_w_present,
        "threshold_hr_present": threshold_hr_present,
        "threshold_pace_seconds_per_km_present": threshold_pace_present,
        "runs_assembled_count": runs_assembled_count,
        "laps_with_band_count": laps_with_band_count,
        "total_laps_count": total_laps_count,
        "endurance_result_shape": _score_shape(endurance),
        "speed_result_shape": _score_shape(speed),
    }


def _build_performance_diagnostic(preferences, runs):
    """Return the 8 flat diagnostic keys required by issue #1018.

    Unconditionally safe — never raises even when preferences is None or runs is empty.
    Called at INFO level on every request to GET /api/athletes/{id}/performance so
    the values are always visible in UAT logs without requiring DEBUG log level.
    """
    _runs = runs or []

    runs_considered = len(_runs)
    runs_with_laps = sum(1 for r in _runs if r.get("laps"))
    laps_total = sum(len(r.get("laps") or []) for r in _runs)
    laps_with_band = sum(
        1 for r in _runs
        for lap in (r.get("laps") or [])
        if lap.get("band") is not None
    )

    if preferences is not None:
        thresholds_present = any(
            preferences.get(k) is not None
            for k in ("ftp_w", "threshold_hr", "threshold_pace_seconds_per_km")
        )
        ftp_present = preferences.get("ftp_w") is not None
        threshold_hr_present = preferences.get("threshold_hr") is not None
        threshold_pace_present = preferences.get("threshold_pace_seconds_per_km") is not None
    else:
        thresholds_present = False
        ftp_present = False
        threshold_hr_present = False
        threshold_pace_present = False

    return {
        "runs_considered": runs_considered,
        "runs_with_laps": runs_with_laps,
        "laps_total": laps_total,
        "laps_with_band": laps_with_band,
        "thresholds_present": thresholds_present,
        "ftp_present": ftp_present,
        "threshold_hr_present": threshold_hr_present,
        "threshold_pace_present": threshold_pace_present,
    }


@app.get("/api/performance/score-history")
def get_performance_score_history(
    user: User = Depends(resolve_user),
    from_date: Optional[str] = Query(default=None, alias="from"),
    to_date: Optional[str] = Query(default=None, alias="to"),
    axis: Optional[str] = Query(default=None),
):
    """Return the persisted performance score series for the session user (issue #1365).

    Query params:
        from: optional ISO date (YYYY-MM-DD) — start of range (inclusive).
        to:   optional ISO date (YYYY-MM-DD) — end of range (inclusive).

    Defaults to the last 90 days when neither param is provided.
    Returns a list of {date, endurance, speed, formula_version} dicts, oldest first.
    Only rows matching the current _PERF_FORMULA_VERSION are returned so the
    caller never receives a mixed-version series.
    """
    from backend.models import PerformanceScoreHistory
    today = _datetime.now(_timezone.utc).date()
    try:
        _from = _date.fromisoformat(from_date) if from_date else today - _timedelta(days=90)
        _to = _date.fromisoformat(to_date) if to_date else today
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid date: {exc}")

    with Session(engine) as session:
        if axis:
            from backend.services.axis_breakdown import ALL_AXES, score_history_for_axis

            if axis not in ALL_AXES:
                raise HTTPException(status_code=422, detail="axis must be a radar axis")
            result = score_history_for_axis(session, user.id, axis, _from, _to)
            return JSONResponse({"axis": axis, "history": result})
        rows = (
            session.query(PerformanceScoreHistory)
            .filter(
                PerformanceScoreHistory.user_id == user.id,
                PerformanceScoreHistory.score_date >= _from,
                PerformanceScoreHistory.score_date <= _to,
                PerformanceScoreHistory.formula_version == _PERF_FORMULA_VERSION,
            )
            .order_by(PerformanceScoreHistory.score_date.asc())
            .all()
        )
        result = [
            {
                "date": r.score_date.isoformat(),
                "endurance": r.endurance,
                "speed": r.speed,
                "formula_version": r.formula_version,
            }
            for r in rows
        ]
    return JSONResponse({"history": result, "formula_version": _PERF_FORMULA_VERSION})


@app.get("/api/performance/score-breakdown")
def get_score_breakdown(
    metric: Optional[str] = None,
    axis: Optional[str] = None,
    window: str = "28d",
    user: User = Depends(resolve_user),
):
    """Decomposition of the score change over the window: score_then + decay
    + efforts + consistency = score_now (asserted — a breakdown that doesn't
    sum raises rather than renders), plus the anchor / non-anchor rows.

    Same canonical scoring compute as /api/athletes/{id}/performance (cached
    together) — this endpoint just extracts the `breakdown` block, so the
    score here can never disagree with the Performance card or Home widget.
    Note: window is currently fixed at running_performance.
    BREAKDOWN_WINDOW_DAYS; a mismatched request is rejected rather than
    silently served with a different window.
    """
    from backend.services.axis_breakdown import ALL_AXES, build_axis_breakdown
    from backend.services.running_performance import BREAKDOWN_WINDOW_DAYS
    from backend.utils.time import today_bangkok

    name = axis or metric or "endurance"
    expected = f"{BREAKDOWN_WINDOW_DAYS}d"
    if window != expected:
        raise HTTPException(status_code=422, detail=f"window must be {expected!r}")
    if axis:
        if axis not in ALL_AXES:
            raise HTTPException(status_code=422, detail="axis must be a radar axis")
    elif metric not in ("endurance", "speed"):
        raise HTTPException(status_code=422, detail="metric must be 'endurance' or 'speed'")

    if name in ("endurance", "speed"):
        from backend.services.performance_scores import get_performance_payload

        perf = get_performance_payload(user.id)
        if perf.get("state") != "scored":
            raise HTTPException(status_code=409, detail=f"scores not available: {perf.get('state')}")
        block = (perf.get(name) or {}).get("breakdown")
        if block is None:
            raise HTTPException(status_code=500, detail="breakdown unavailable")
        if block.get("error") == "residual":
            raise HTTPException(
                status_code=500,
                detail=f"breakdown residual {block.get('residual')} exceeds tolerance",
            )
        return JSONResponse({"metric": name, "axis": name, **block})

    with Session(engine) as session:
        try:
            payload = build_axis_breakdown(session, user.id, name, today_bangkok())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return JSONResponse(payload)


@app.get("/api/athletes/{athlete_id}/performance")
def get_athlete_performance(athlete_id: str, user: User = Depends(resolve_user)):
    """Return endurance and speed performance scores for an athlete (issue #1020).

    Every response includes exactly these top-level keys: state, endurance, speed,
    generated_at.  The state field is always one of: scored, needs_thresholds,
    building_baseline, error.

    HTTP 200 for scored, needs_thresholds, and building_baseline.
    HTTP 500 for unexpected server-side failures (state='error').
    HTTP 404 when the athlete ID does not exist — body uses _build_performance_response
    so the canonical shape (including state key) is always present (issue #1027).
    """
    generated_at = _datetime.now(_timezone.utc).isoformat()

    try:
        if _uuid.UUID(athlete_id) != user.id:
            return JSONResponse(
                status_code=404,
                content=_build_performance_response(
                    state="error",
                    endurance=None,
                    speed=None,
                    generated_at=generated_at,
                    reason="athlete not found",
                ),
            )
    except ValueError:
        return JSONResponse(
            status_code=404,
            content=_build_performance_response(
                state="error",
                endurance=None,
                speed=None,
                generated_at=generated_at,
                reason="athlete not found",
            ),
        )
    from backend.services.running_performance import compute_endurance_score, compute_speed_score
    from backend.services.zone_constants import make_zone_constants
    from backend.services.lap_classify import classify_laps

    try:
        from backend.services.aerobic_decoupling import compute_decoupling
    except ImportError:
        compute_decoupling = None

    uid = user.id

    try:
        with Session(engine) as session:
            athlete = session.get(User, uid)
            if athlete is None:
                return JSONResponse(
                    status_code=404,
                    content=_build_performance_response(
                        state="error",
                        endurance=None,
                        speed=None,
                        generated_at=generated_at,
                        reason="athlete not found",
                    ),
                )

            # Load user preferences; None means preferences row absent
            prefs_row = (
                session.query(UserPreferences)
                .filter(UserPreferences.user_id == uid)
                .first()
            )
            if prefs_row is not None:
                preferences = {
                    "ftp_w": prefs_row.ftp_w,
                    "threshold_hr": prefs_row.threshold_hr,
                    "threshold_pace_seconds_per_km": prefs_row.threshold_pace_seconds_per_km,
                    # aerobic_decoupling_threshold added by migration d915ffcb4c0c
                    "aerobic_decoupling_threshold": getattr(prefs_row, "aerobic_decoupling_threshold", None),
                    "duration_curve_bests": None,
                }
            else:
                preferences = None

            # Load duration-curve bests so speed score can reference them
            curve_data = _get_athlete_duration_curve(uid, session)
            if preferences is not None:
                preferences["duration_curve_bests"] = curve_data or {}

            # Performance-score cache (issue: cacheable scores, same model as the
            # weekly/monthly summaries). Recompute only when a new workout is
            # synced (signature changes) or a threshold/preference input the
            # score depends on changes — not on every page load.
            _perf_sig = _performance_signature(session, uid, prefs_row)
            _perf_cached = _summary_cache_get(uid, "performance", _perf_sig)
            if _perf_cached is not None:
                _performance_log.info("performance cache hit for %s", uid)
                return JSONResponse(_perf_cached)
            _perf_stale = _summary_cache_get_latest(uid, "performance")
            if _perf_stale is not None:
                _performance_log.info("performance cache stale hit for %s", uid)
                return JSONResponse(_perf_stale)

            # Load run workouts within the scoring window (issue #1578: cap
            # history to bound in-request memory on cache miss).
            _history_cutoff = _datetime.now(_timezone.utc).date() - _timedelta(days=_RUN_HISTORY_CAP_DAYS)
            run_workouts = (
                session.query(Workout)
                .filter(
                    Workout.user_id == uid,
                    Workout.workout_type == "run",
                    Workout.workout_date >= _history_cutoff,
                )
                .order_by(Workout.workout_date.asc(), Workout.start_time.asc().nulls_last())
                .all()
            )

            prefs_dict = preferences or {}
            _ml_map_perf = _classified_manual_laps_map(session, run_workouts, prefs_dict)

            # Batch-load all splits for the qualifying runs in one query
            # (issue #1578: replaces N sequential per-workout queries → 1 query).
            _run_ids = [w.id for w in run_workouts]
            _pdc_map_perf = _planned_duration_map(session, _run_ids)
            _splits_by_workout = _splits_by_workout_map(session, _run_ids)

            runs = []
            for workout in run_workouts:
                splits = _splits_by_workout.get(workout.id, [])

                # Classify lap intensity bands using user thresholds
                classifications = classify_laps(splits, prefs_dict)

                # Build lap dicts with classification bands
                laps = []
                for split, cls in zip(splits, classifications):
                    laps.append({
                        "band": cls.get("band"),
                        "avg_power": split.avg_power,
                        "avg_hr": split.avg_hr,
                        "distance_km": float(split.distance_km) if split.distance_km is not None else None,
                        "duration_seconds": split.duration_seconds,
                    })

                # Compute aerobic decoupling for this run (back-half vs front-half
                # efficiency) using plain dicts so compute_decoupling stays pure
                decoupling_pct = None
                if compute_decoupling is not None:
                    split_dicts = [
                        {
                            "split_index": s.split_index,
                            "duration_seconds": s.duration_seconds,
                            "avg_hr": s.avg_hr,
                            "avg_power": s.avg_power,
                            "distance_km": float(s.distance_km) if s.distance_km is not None else None,
                        }
                        for s in splits
                    ]
                    decoupling_result, _ = compute_decoupling(
                        {"workout_type": workout.workout_type},
                        split_dicts,
                        prefs_dict.get("aerobic_decoupling_threshold"),
                    )
                    decoupling_pct = (
                        decoupling_result.get("decoupling_pct")
                        if decoupling_result
                        else None
                    )

                runs.append({
                    "run_id": str(workout.id),
                    "workout_date": workout.workout_date.isoformat() if workout.workout_date else "",
                    "laps": laps,
                    "decoupling_pct": decoupling_pct,
                    "avg_power": workout.avg_power,
                    "avg_hr": workout.avg_hr,
                    "distance_km": float(workout.distance_km) if workout.distance_km is not None else None,
                    "duration_seconds": workout.duration_seconds,
                    # Pre-computed speed signal (issue #1048): the best hard-effort
                    # intensity ratio + its basis/window, used by compute_speed_score
                    # to derive the effort pace when the reps aren't in the splits.
                    "speed_signal": workout.speed_signal,
                    "speed_signal_basis": workout.speed_signal_basis,
                    "speed_signal_window_seconds": workout.speed_signal_window_seconds,
                    # Stryd lap-button reps — precedence 0 in the speed-effort
                    # extraction (short reps are invisible in 1 km auto-splits).
                    "manual_laps": _ml_map_perf.get(workout.id, []),
                    "ftp_w": (prefs_dict or {}).get("ftp_w"),
                    "planned_duration_seconds": _pdc_map_perf.get(workout.id),
                })

        # All DB access is finished above.  The pure functions below perform no I/O.

        # AC #1018: unconditional INFO-level diagnostic log — fires on every request so
        # UAT logs always contain the 8 flat keys needed to diagnose scoring failures.
        _performance_log.info(
            "performance diagnostic",
            extra=_build_performance_diagnostic(preferences=preferences, runs=runs),
        )

        # AC #912 / #1020: check for missing thresholds; return top-level state field.
        if _check_needs_thresholds(preferences):
            _needs_thresholds_obj = {
                "state": "needs_thresholds",
                "reason": _NEEDS_THRESHOLDS_REASON,
            }
            if _performance_log.isEnabledFor(_logging.INFO):
                log_entry = _build_performance_log_entry(
                    preferences=preferences,
                    runs=runs,
                    endurance=_needs_thresholds_obj,
                    speed=_needs_thresholds_obj,
                )
                _performance_log.info("performance score request", extra=log_entry)
            return JSONResponse(
                _build_performance_response(
                    state="needs_thresholds",
                    endurance=None,
                    speed=None,
                    generated_at=generated_at,
                )
            )

        zone_constants = make_zone_constants()
        # Race VDOT-band perf point (pool point + decayed floor) — score re-anchor.
        with Session(engine) as _race_session:
            _race_perf = _latest_race_perf(_race_session, uid)
        from backend.services.body_modifier import get_body_modifier_for_user as _get_bm
        _bm = _get_bm(uid)
        endurance = compute_endurance_score(runs, preferences, zone_constants, race_perf=_race_perf, body_modifier=_bm)
        speed = compute_speed_score(runs, preferences, zone_constants, race_perf=_race_perf, body_modifier=_bm)

        if _performance_log.isEnabledFor(_logging.INFO):
            log_entry = _build_performance_log_entry(
                preferences=preferences,
                runs=runs,
                endurance=endurance,
                speed=speed,
            )
            _performance_log.info("performance score request", extra=log_entry)

        # Endurance requires threshold_hr (HR extrapolation); surface its
        # needs_thresholds sub-state as the top-level state.
        if isinstance(endurance, dict) and endurance.get("state") == "needs_thresholds":
            return JSONResponse(
                _build_performance_response(
                    state="needs_thresholds",
                    endurance=None,
                    speed=None,
                    generated_at=generated_at,
                )
            )

        top_state = _determine_performance_top_level_state(endurance, speed)

        if top_state == "building_baseline":
            return JSONResponse(
                _build_performance_response(
                    state="building_baseline",
                    endurance=None,
                    speed=None,
                    generated_at=generated_at,
                )
            )

        # ── Persist scores + compute history-based block delta (issue #1365) ──
        today_date = _datetime.now(_timezone.utc).date()
        end_score = endurance.get("score") if isinstance(endurance, dict) else None
        spd_score = speed.get("score") if isinstance(speed, dict) else None
        from backend.services.running_performance import BREAKDOWN_WINDOW_DAYS as _BW_DAYS
        with Session(engine) as _hist_session:
            # Write-through: upsert today's scores so history grows each compute.
            if end_score is not None or spd_score is not None:
                _upsert_perf_score_history(
                    session=_hist_session,
                    user_id=uid,
                    score_date=today_date,
                    endurance=end_score,
                    speed=spd_score,
                    formula_version=_PERF_FORMULA_VERSION,
                )
            # Block delta: today − score at block_start (same formula_version only).
            end_block_delta = None
            spd_block_delta = None
            if end_score is not None:
                end_block_delta = _fetch_perf_block_delta(
                    session=_hist_session,
                    user_id=uid,
                    today=today_date,
                    window_days=_BW_DAYS,
                    current_score=end_score,
                    current_formula_version=_PERF_FORMULA_VERSION,
                    score_type="endurance",
                )
            if spd_score is not None:
                spd_block_delta = _fetch_perf_block_delta(
                    session=_hist_session,
                    user_id=uid,
                    today=today_date,
                    window_days=_BW_DAYS,
                    current_score=spd_score,
                    current_formula_version=_PERF_FORMULA_VERSION,
                    score_type="speed",
                )
            # History sparkline: persisted series for the last BREAKDOWN_WINDOW_DAYS.
            hist_dates, hist_end, hist_spd = _get_perf_history_sparkline(
                session=_hist_session,
                user_id=uid,
                today=today_date,
                window_days=_BW_DAYS,
                formula_version=_PERF_FORMULA_VERSION,
            )

        # Inject block_delta and history_trend into the score dicts (copies).
        if isinstance(endurance, dict):
            endurance = dict(endurance)
            endurance["block_delta"] = round(end_block_delta, 2) if end_block_delta is not None else None
            if hist_dates:
                endurance["history_trend"] = hist_end
                endurance["history_trend_dates"] = hist_dates
        if isinstance(speed, dict):
            speed = dict(speed)
            speed["block_delta"] = round(spd_block_delta, 2) if spd_block_delta is not None else None
            if hist_dates:
                speed["history_trend"] = hist_spd
                speed["history_trend_dates"] = hist_dates

        _scored_payload = _build_performance_response(
            state="scored",
            endurance=endurance,
            speed=speed,
            generated_at=generated_at,
        )
        # Cache the computed scored payload; the signature invalidates it when a
        # sync inserts/updates workouts or a relevant threshold changes.
        _summary_cache_put(uid, "performance", _perf_sig, _scored_payload)
        _performance_log.info("performance cache miss (computed) for %s", uid)
        return JSONResponse(_scored_payload)

    except HTTPException:
        raise
    except Exception:
        _performance_log.exception("unexpected error in performance endpoint")
        return JSONResponse(
            status_code=500,
            content=_build_performance_response(
                state="error",
                endurance=None,
                speed=None,
                generated_at=generated_at,
                reason="unexpected server error",
            ),
        )


# ── Athlete weekly summary (issue #1055) ─────────────────────────────────────────


def _generate_weekly_note(
    session_count: int,
    distance_km,
    total_tss,
    form_tsb_change,
    workout_types: list,
) -> str:
    """Generate a short human-readable summary string for the week."""
    if session_count == 0:
        return ""

    parts = []

    type_counts: dict = {}
    for wt in workout_types:
        key = (wt or "").lower()
        type_counts[key] = type_counts.get(key, 0) + 1

    if type_counts.get("run", 0) > 0:
        run_count = type_counts["run"]
        parts.append(f"{run_count} run{'s' if run_count > 1 else ''}")

    if type_counts.get("strength", 0) > 0 or type_counts.get("lift", 0) > 0:
        parts.append("strength work")

    if distance_km and distance_km > 0:
        parts.append(f"{distance_km:.1f} km covered")

    if total_tss and total_tss > 0:
        parts.append(f"{total_tss:.0f} TSS")

    if isinstance(form_tsb_change, (int, float)):
        if form_tsb_change > 1:
            parts.append("form improving")
        elif form_tsb_change < -1:
            parts.append("building load")

    return ", ".join(parts) if parts else f"{session_count} session{'s' if session_count > 1 else ''} logged"


# Durable summary_cache helpers live in summary_cache_store (shared with the
# worker). Re-exported here so existing tests that patch backend.main._summary_*
# keep working.
from backend.services.summary_cache_store import (  # noqa: E402
    _SUMMARY_CACHE,
    l1_cacheable as _l1_cacheable,
    summary_cache_get as _summary_cache_get,
    summary_cache_get_latest as _summary_cache_get_latest,
    summary_cache_put as _summary_cache_put,
    summary_signature as _summary_signature,
)


# Bump whenever the score FORMULA changes so BOTH caches bust on deploy: the
# durable Neon summary_cache for /performance AND the plan bundle (race
# estimates read the scores, so a score-model change must invalidate the
# bundle too — learned the hard way when vdot-v11 shipped invisibly to the
# race cards).
# v2 = VDOT re-anchor; v3 = recreational band recalibration + HR exponent;
# v4 = one-score-everywhere + feed contributions; v5 = races in signature;
# v6 = run_contributions + model + consistency bonus + improve hint;
# v7 = power-fallback guards; v8 = implausible-lap filter; v9 = breakdown
# block; v10 = race_floor_now + floor_binding; v11 = manual-lap reps;
# v12 = aborted-session guard (MIN_ENDURANCE_QUALIFYING_SESSION_SECONDS);
# v13 = endurance calibration: exponent 1.5→2.5, durability /50→/100 (#1331).
_PERF_FORMULA_VERSION = "vdot-v13"

# History window cap for the cold-cache run load (issue #1578).
# trailing_window_days=90: only runs within 90d of the most-recent run affect
# scores. Adding a 310d buffer handles users who last ran up to 400 days ago;
# beyond that all runs are outside the scoring window and the endpoint returns
# building_baseline regardless.  Peak memory on a 512 MB dyno with this cap:
# ≤ ~400 runs × ~2 KB/run dict ≈ 0.8 MB for the runs list, well under the OOM
# threshold observed in the 2026-07-22 incident (PR #1576 follow-up #1578).
_RUN_HISTORY_CAP_DAYS = 400


def _performance_signature(session, user_id, prefs_row) -> str:
    """Cache signature for the Endurance/Speed performance scores.

    Combines the workout-set signature (MAX(created_at) + count for the athlete —
    a sync that inserts/updates any workout bumps created_at) with the race-set
    signature (MAX(updated_at) + count — the race anchor/floor feeds the scores,
    so adding or editing a race must recompute them) and the threshold/preference
    inputs the score compute depends on (FTP, threshold HR, threshold pace,
    aerobic-decoupling threshold). Any of these changing recomputes the scores;
    otherwise repeat loads reuse the cached payload.
    """
    # Formula-version token: _PERF_FORMULA_VERSION (module level, shared with
    # the plan-bundle signature).
    base = _summary_signature(session, user_id)
    race_row = (
        session.query(func.max(Race.updated_at), func.count(Race.id))
        .filter(Race.user_id == user_id)
        .one()
    )
    races_part = "%s|%s" % (race_row[0], race_row[1])
    if prefs_row is not None:
        prefs_part = "%s|%s|%s|%s" % (
            getattr(prefs_row, "ftp_w", None),
            getattr(prefs_row, "threshold_hr", None),
            getattr(prefs_row, "threshold_pace_seconds_per_km", None),
            getattr(prefs_row, "aerobic_decoupling_threshold", None),
        )
    else:
        prefs_part = "no-prefs"
    return base + "|" + races_part + "|" + prefs_part + "|" + _PERF_FORMULA_VERSION


@app.get("/api/athletes/{athlete_id}/summary/weekly")
def get_athlete_weekly_summary(
    athlete_id: str,
    user: User = Depends(resolve_user),
    week: Optional[str] = Query(default=None),
):
    """Return a flat weekly summary for an ISO week.

    Aggregates volume (distance_km, total_tss, session_count, duration_seconds)
    plus each one's week-over-week delta vs. the prior Monday-Sunday week
    (distance_change_km, total_tss_change, session_count_change,
    duration_seconds_change), fitness signal changes (endurance_score_change,
    speed_score_change), load form (form_tsb_change — a WITHIN-week TSB trend,
    not a volume delta — plus readiness_next_week), and weight trend
    (weight_change_kg) into a single response keyed to a Monday–Sunday ISO week.

    Query params:
        week: optional YYYY-MM-DD date inside the target week (normalized to
              that week's Monday). Defaults to the current ISO week.

    Returns 200 for any valid authenticated athlete.  Returns zeros for
    numeric fields and null for weight when no data exists.  Returns 404
    when the session user does not exist in the database.
    """
    try:
        if _uuid.UUID(athlete_id) != user.id:
            raise HTTPException(status_code=404, detail="Athlete not found")
    except ValueError:
        raise HTTPException(status_code=404, detail="Athlete not found")

    from backend.services.running_performance import compute_endurance_score, compute_speed_score
    from backend.services.zone_constants import make_zone_constants
    from backend.services.lap_classify import classify_laps

    uid = user.id

    with Session(engine) as session:
        athlete = session.get(User, uid)
        if athlete is None:
            raise HTTPException(status_code=404, detail="Athlete not found")

        _bkk = ZoneInfo("Asia/Bangkok")
        today = _datetime.now(_bkk).date()
        if week is not None:
            try:
                ref = _date.fromisoformat(week)
            except ValueError:
                raise HTTPException(
                    status_code=422,
                    detail=f"week must be in YYYY-MM-DD format, got {week!r}",
                )
            ws = ref - _timedelta(days=ref.weekday())   # Monday of that ISO week
        else:
            ws = today - _timedelta(days=today.weekday())   # Monday
        we = ws + _timedelta(days=6)                     # Sunday
        # Cap the load series end at today — daily_tss_series rejects future dates.
        load_end = min(we, today)

        # "|v2" busts any cached row from before *_change fields (distance/
        # tss/session/duration week-over-week deltas) were added to the
        # payload — same signature otherwise means same underlying data, but
        # the OLD cached shape is missing these keys entirely.
        _sig = _summary_signature(session, uid) + "|" + ws.isoformat() + "|v2"
        _cached = _summary_cache_get(uid, "weekly", _sig)
        if _cached is not None:
            return JSONResponse(_cached)
        # Signature mismatch after a sync: serve the last stored week rather
        # than recomputing endurance/speed inline. Worker precompute refreshes.
        _stale = _summary_cache_get_latest(uid, "weekly:" + ws.isoformat())
        if _stale is None:
            _stale = _summary_cache_get_latest(uid, "weekly")
        if _stale is not None and _stale.get("week_start") == ws.isoformat():
            return JSONResponse(_stale)

        # ── Weekly volume (AC8) ───────────────────────────────────────────────
        _volume = _get_weekly_volume(str(uid), ws, we)
        session_count = _volume["session_count"]
        distance_km = _volume["distance_km"]
        total_tss = _volume["total_tss"]
        workout_types = _volume["workout_types"]

        # ── Week-over-week deltas — the prior comparable (Monday-Sunday) week,
        # so every summary tile (Distance/Load/Sessions/Duration) gets a real
        # comparable number instead of only form_tsb_change (a WITHIN-week TSB
        # trend, not a volume delta) being available for just one of them.
        _prior_ws = ws - _timedelta(days=7)
        _prior_we = _prior_ws + _timedelta(days=6)
        _prior_volume = _get_weekly_volume(str(uid), _prior_ws, _prior_we)
        distance_change_km = round(distance_km - _prior_volume["distance_km"], 2)
        total_tss_change = round(total_tss - _prior_volume["total_tss"], 1)
        session_count_change = session_count - _prior_volume["session_count"]
        duration_seconds_change = _volume["duration_seconds"] - _prior_volume["duration_seconds"]

        # ── TSB / load (AC5, AC9) ─────────────────────────────────────────────
        # Single source of truth: get_snapshot_series() — the same
        # snapshot-backed path the readiness card and the fitness/fatigue/
        # form chart read, so this "Summary" digest card can never disagree
        # with them for the same date.
        warmup_start = ws - _timedelta(days=180)
        load_series = get_snapshot_series(str(uid), warmup_start, load_end)

        def _tsb_at(target_date):
            for row in reversed(load_series):
                if row["date"] <= target_date:
                    return row["tsb"]
            return 0.0

        tsb_start = _tsb_at(ws)
        tsb_end = _tsb_at(load_end)
        form_tsb_change = round(tsb_end - tsb_start, 2)
        readiness_next_week = training_readiness_label(tsb_end) if load_series else None

        # ── Endurance / speed score change (AC4) ──────────────────────────────
        prefs_row = (
            session.query(UserPreferences)
            .filter(UserPreferences.user_id == uid)
            .first()
        )
        if prefs_row is not None:
            preferences = {
                "ftp_w": prefs_row.ftp_w,
                "threshold_hr": prefs_row.threshold_hr,
                "threshold_pace_seconds_per_km": prefs_row.threshold_pace_seconds_per_km,
                "aerobic_decoupling_threshold": getattr(prefs_row, "aerobic_decoupling_threshold", None),
                "duration_curve_bests": None,
            }
        else:
            preferences = None

        run_workouts = (
            session.query(Workout)
            .filter(Workout.user_id == uid, Workout.workout_type == "run")
            .order_by(Workout.workout_date.asc(), Workout.start_time.asc().nulls_last())
            .all()
        )

        prefs_dict = preferences or {}
        zone_constants = make_zone_constants()
        _ml_map_weekly = _classified_manual_laps_map(session, run_workouts, prefs_dict)
        _pdc_map_weekly = _planned_duration_map(session, [w.id for w in run_workouts])

        try:
            compute_decoupling = _compute_decoupling
        except Exception:
            compute_decoupling = None

        def _build_run_list(max_date):
            runs = []
            for workout in run_workouts:
                if workout.workout_date > max_date:
                    continue
                splits = (
                    session.query(WorkoutSplit)
                    .filter(WorkoutSplit.workout_id == workout.id)
                    .order_by(WorkoutSplit.split_index)
                    .all()
                )
                classifications = classify_laps(splits, prefs_dict)
                laps = []
                for split, cls in zip(splits, classifications):
                    laps.append({
                        "band": cls.get("band"),
                        "avg_power": split.avg_power,
                        "avg_hr": split.avg_hr,
                        "distance_km": float(split.distance_km) if split.distance_km is not None else None,
                        "duration_seconds": split.duration_seconds,
                    })

                decoupling_pct = None
                if compute_decoupling is not None:
                    split_dicts = [
                        {
                            "split_index": s.split_index,
                            "duration_seconds": s.duration_seconds,
                            "avg_hr": s.avg_hr,
                            "avg_power": s.avg_power,
                            "distance_km": float(s.distance_km) if s.distance_km is not None else None,
                        }
                        for s in splits
                    ]
                    try:
                        decoupling_result, _ = compute_decoupling(
                            {"workout_type": workout.workout_type},
                            split_dicts,
                            prefs_dict.get("aerobic_decoupling_threshold"),
                        )
                        decoupling_pct = (
                            decoupling_result.get("decoupling_pct")
                            if decoupling_result
                            else None
                        )
                    except Exception:
                        decoupling_pct = None

                runs.append({
                    "run_id": str(workout.id),
                    "workout_date": workout.workout_date.isoformat() if workout.workout_date else "",
                    "laps": laps,
                    "decoupling_pct": decoupling_pct,
                    "avg_power": workout.avg_power,
                    "avg_hr": workout.avg_hr,
                    "distance_km": float(workout.distance_km) if workout.distance_km is not None else None,
                    "duration_seconds": workout.duration_seconds,
                    "speed_signal": workout.speed_signal,
                    "manual_laps": _ml_map_weekly.get(workout.id, []),
                    "planned_duration_seconds": _pdc_map_weekly.get(workout.id),
                })
            return runs

        def _extract_score(result):
            if not isinstance(result, dict):
                return None
            score = result.get("score")
            if isinstance(score, (int, float)) and not isinstance(score, bool):
                return score
            return None

        from backend.services.body_modifier import get_body_modifier_for_user as _get_bm_weekly
        _bm_weekly = _get_bm_weekly(uid)

        runs_at_start = _build_run_list(ws)
        endurance_start = _extract_score(compute_endurance_score(runs_at_start, preferences, zone_constants, body_modifier=_bm_weekly))
        speed_start = _extract_score(compute_speed_score(runs_at_start, preferences, zone_constants, body_modifier=_bm_weekly))

        runs_at_end = _build_run_list(load_end)
        endurance_end = _extract_score(compute_endurance_score(runs_at_end, preferences, zone_constants, body_modifier=_bm_weekly))
        speed_end = _extract_score(compute_speed_score(runs_at_end, preferences, zone_constants, body_modifier=_bm_weekly))

        if endurance_start is not None and endurance_end is not None:
            endurance_score_change = round(endurance_end - endurance_start, 2)
        else:
            endurance_score_change = 0.0

        if speed_start is not None and speed_end is not None:
            speed_score_change = round(speed_end - speed_start, 2)
        else:
            speed_score_change = 0.0

        # ── Weight change (AC6) ────────────────────────────────────────────────
        weight_entries = (
            session.query(WeightEntry)
            .filter(
                WeightEntry.user_id == uid,
                WeightEntry.entry_date >= ws,
                WeightEntry.entry_date <= we,
            )
            .order_by(WeightEntry.entry_date.asc())
            .all()
        )

        if len(weight_entries) >= 2:
            earliest_kg = float(weight_entries[0].weight_kg)
            latest_kg = float(weight_entries[-1].weight_kg)
            weight_change_kg = round(latest_kg - earliest_kg, 2)
        else:
            weight_change_kg = None

    note = _generate_weekly_note(
        session_count=session_count,
        distance_km=distance_km,
        total_tss=total_tss,
        form_tsb_change=form_tsb_change,
        workout_types=workout_types,
    )

    guardrail = get_guardrail_result(uid)

    _payload = {
        "week_start": ws.isoformat(),
        "week_end": we.isoformat(),
        "distance_km": distance_km,
        "total_tss": total_tss,
        "session_count": session_count,
        "duration_seconds": _volume["duration_seconds"],
        "distance_change_km": distance_change_km,
        "total_tss_change": total_tss_change,
        "session_count_change": session_count_change,
        "duration_seconds_change": duration_seconds_change,
        "endurance_score_change": endurance_score_change,
        "speed_score_change": speed_score_change,
        "weight_change_kg": weight_change_kg,
        "form_tsb_change": form_tsb_change,
        "note": note,
        "readiness_next_week": readiness_next_week,
        "guardrail_state": guardrail["guardrail_state"],
        "guardrail_message": guardrail["guardrail_message"],
    }
    _summary_cache_put(uid, "weekly", _sig, _payload)
    return JSONResponse(_payload)


# ── Athlete run personal records ───────────────────────────────────────────────

_run_pr_log = _logging.getLogger(__name__)


_SPEED_DISTANCE_LABELS = ("1km", "1mile", "5km", "10km", "half_marathon", "marathon")
_POWER_DURATION_LABELS = ("best1Min", "best5Min", "best20Min")
_VOLUME_LABELS = ("longestByDistance", "longestByDuration", "weeklyDistanceRecord", "weeklyLoadRecord")

_VOLUME_MISSING_REASONS = {
    "longestByDistance":    "insufficient data: no GPS distance measurements found in run history",
    "longestByDuration":    "insufficient data: no run duration measurements found in run history",
    "weeklyDistanceRecord": "insufficient data: no GPS distance measurements found in run history",
    "weeklyLoadRecord":     "insufficient data: no training load (TSS) values found in run history",
}


def _enrich_run_pr_reasons(raw: dict) -> None:
    """Add explicit per-slot reason strings for uncomputable record categories.

    Mutates ``raw`` in-place.  When pr_detection returns a top-level reason-only
    dict for speedRecords or powerRecords the individual expected slots are absent;
    this function populates each missing slot with a reason string that identifies
    the specific missing data type (power measurements vs. GPS pace data).  For
    volumeRecords, sub-category keys that are simply absent from the output dict
    receive per-key reasons distinguishing distance data from TSS data.

    Computed slots (those that already carry ``value``, ``date``, and
    ``sourceWorkout``) are never modified.
    """
    speed = raw.get("speedRecords")
    if isinstance(speed, dict):
        top_level_failure = "reason" in speed and not any(k in speed for k in _SPEED_DISTANCE_LABELS)
        if top_level_failure:
            for label in _SPEED_DISTANCE_LABELS:
                if label not in speed:
                    speed[label] = {"reason": "insufficient data: no GPS pace data available for this athlete"}

    power = raw.get("powerRecords")
    if isinstance(power, dict):
        top_level_failure = "reason" in power and not any(k in power for k in _POWER_DURATION_LABELS)
        if top_level_failure:
            for label in _POWER_DURATION_LABELS:
                if label not in power:
                    power[label] = {"reason": "insufficient data: no power measurements found for this athlete"}

    volume = raw.get("volumeRecords")
    if isinstance(volume, dict):
        top_level_failure = "reason" in volume and not any(k in volume for k in _VOLUME_LABELS)
        if top_level_failure:
            for label in _VOLUME_LABELS:
                if label not in volume:
                    volume[label] = {"reason": "insufficient data: no completed runs found"}
        else:
            for label, reason in _VOLUME_MISSING_REASONS.items():
                if label not in volume:
                    volume[label] = {"reason": reason}


def _build_run_pr_log_entry(meta, records):
    """Assemble a structured log dict for the run personal records endpoint.

    All field access is guarded — never raises even when meta or records is None
    or malformed.
    """
    duration_curve_populated = bool((meta or {}).get("duration_curve_populated", False))
    runs_considered = int((meta or {}).get("runs_considered", 0))

    def _count_detected(result_dict):
        if not isinstance(result_dict, dict):
            return 0
        if "reason" in result_dict and len(result_dict) == 1:
            return 0
        return sum(
            1
            for k, v in result_dict.items()
            if k not in ("debug", "reason")
            and isinstance(v, dict)
            and "value" in v
        )

    rec = records or {}
    speed_count = _count_detected(rec.get("speedRecords", {}))
    power_count = _count_detected(rec.get("powerRecords", {}))
    volume_count = _count_detected(rec.get("volumeRecords", {}))

    return {
        "event": "run_pr_detected",
        "duration_curve_populated": duration_curve_populated,
        "runs_considered": runs_considered,
        "records_returned": speed_count + power_count + volume_count,
        "speed_records_count": speed_count,
        "power_records_count": power_count,
        "volume_records_count": volume_count,
    }


def _build_run_pr_pre_detection_log_entry(duration_curve_populated, runs_considered):
    """Assemble the pre-detection structured log dict for the run personal records endpoint.

    Called before fetch_and_detect_records so the inputs are observable even when
    detection raises.  All field access is guarded — never raises.
    """
    return {
        "event": "pr_detection_input",
        "duration_curve_populated": bool(duration_curve_populated) if duration_curve_populated is not None else False,
        "runs_considered": int(runs_considered) if runs_considered is not None else 0,
    }


@app.get("/api/athletes/{athlete_id}/run-personal-records")
def get_athlete_run_personal_records(athlete_id: str, user: User = Depends(resolve_user)):
    """Return auto-detected personal records from the athlete's run history.

    Reads completed run workouts and the stored best-effort duration curve,
    then delegates detection to the three pure functions in
    ``backend.services.pr_detection``.  Each record dict contains ``value``,
    ``date``, and ``sourceWorkout``; missing records carry a ``reason`` string
    so the client can display an honest message rather than a blank.

    Returns 200 with keys ``speedRecords``, ``powerRecords``, ``volumeRecords``.
    """
    try:
        if _uuid.UUID(athlete_id) != user.id:
            raise HTTPException(status_code=404, detail="Athlete not found")
    except ValueError:
        raise HTTPException(status_code=404, detail="Athlete not found")
    from backend.services.pr_detection import fetch_and_detect_records
    from backend.models import AthleteDurationCurve as _AthleteDurationCurve

    uid = user.id

    with Session(engine) as session:
        run_count = (
            session.query(Workout)
            .filter(Workout.user_id == uid, Workout.workout_type.ilike("%run%"))
            .count()
        )
        curve_row = session.get(_AthleteDurationCurve, uid)
        curve_populated = bool(curve_row and curve_row.curve_data)

        # An empty curve is retried when the athlete has run history — but via
        # the worker backfill queue, never inline: the rebuild loads every
        # run's ActivityStream and OOM'd the 512MB web dyno when run per
        # request (PRD incident 2026-07-22). runs_considered guards the
        # no-power-data athlete whose rebuild legitimately yields an empty
        # curve: without it, every page view re-enqueued a full rebuild.
        if not curve_populated and run_count > 0:
            _last_considered = getattr(curve_row, "runs_considered", None) if curve_row else None
            if _last_considered is None or int(_last_considered) != int(run_count):
                _trigger_performance_backfill_background(uid)

        _run_pr_log.info(
            "pr_detection_input",
            extra=_build_run_pr_pre_detection_log_entry(curve_populated, run_count),
        )

        raw = fetch_and_detect_records(uid, session)

    raw.pop("_meta", {})
    _enrich_run_pr_reasons(raw)
    _run_pr_log.info(
        "pr_detection_output",
        extra={"event": "pr_detection_output", "raw_output": raw},
    )

    return JSONResponse(raw)


# ── Plan computed cache (collapses ~10 Plan-tab calls into 1) ─────────────────

def _plan_signature(session, user_id, plan) -> str:
    """Cheap fingerprint of everything the Plan bundle depends on.

    Hash of: MAX(workouts.updated_at), MAX(workouts.created_at)+COUNT,
    MAX(races.updated_at), MAX(race_checkpoints.updated_at),
    user_preferences.threshold_pace_seconds_per_km_updated_at (falls back to the
    prefs row's own updated_at), and the plan's updated_at. New training sync
    bumps workouts (created_at+count); editing an existing workout's fields
    bumps workouts.updated_at; target/race edits bump races; checkpoint edits
    bump race_checkpoints; ramp/taper edits bump the plan — so any of those
    changes the signature and forces a recompute.
    """

    # MAX(created_at)+COUNT catches new synced rows; MAX(updated_at) catches
    # in-place edits to an existing workout (e.g. PATCH /api/workouts/{id}),
    # which created_at+count alone would miss. Single SELECT with scalar
    # subqueries instead of round trips per signal.
    row = session.query(
        session.query(func.max(Workout.created_at))
        .filter(Workout.user_id == user_id)
        .scalar_subquery()
        .label("max_wo"),
        session.query(func.count(Workout.id))
        .filter(Workout.user_id == user_id)
        .scalar_subquery()
        .label("wo_count"),
        session.query(func.max(Workout.updated_at))
        .filter(Workout.user_id == user_id)
        .scalar_subquery()
        .label("max_wo_updated"),
        session.query(func.max(Race.updated_at))
        .filter(Race.user_id == user_id)
        .scalar_subquery()
        .label("max_race"),
        session.query(func.max(Race.created_at))
        .filter(Race.user_id == user_id)
        .scalar_subquery()
        .label("max_race_created"),
        session.query(func.max(RaceCheckpoint.updated_at))
        .filter(RaceCheckpoint.user_id == user_id)
        .scalar_subquery()
        .label("max_checkpoint_updated"),
        session.query(UserPreferences.threshold_pace_seconds_per_km_updated_at)
        .filter(UserPreferences.user_id == user_id)
        .scalar_subquery()
        .label("prefs_pace_stamp"),
        session.query(UserPreferences.updated_at)
        .filter(UserPreferences.user_id == user_id)
        .scalar_subquery()
        .label("prefs_updated_at"),
    ).one()
    (
        max_wo, wo_count, max_wo_updated,
        max_race, max_race_created, max_checkpoint_updated,
        prefs_pace_stamp, prefs_updated_at,
    ) = row
    prefs_stamp = prefs_pace_stamp or prefs_updated_at
    # Bundle-shape version: bump when the cached bundle gains/changes a key OR
    # the estimate formula changes, so existing computed_cache rows invalidate
    # on deploy instead of being served stale. bundle-v2 = folded in the
    # primary race's `readiness`. bundle-v3 = score-anchored blended estimate
    # + race-day sample + Riegel floor + calibration correction + estimate
    # basis (reported live: all of those shipped invisibly because the cached
    # bundle's signature only tracked DATA changes, never code).
    # bundle-v4 = taper form-factor capped at TAPER_MAX_FORM_FACTOR for
    # finish estimates.
    _BUNDLE_VERSION = "bundle-v4"
    parts = [
        _BUNDLE_VERSION,
        # Race estimates are anchored on the End/Spd scores — a score-model
        # change must rebuild the bundle too.
        _PERF_FORMULA_VERSION,
        str(max_wo), str(wo_count), str(max_wo_updated),
        str(max_race), str(max_race_created), str(max_checkpoint_updated),
        str(prefs_stamp),
        str(getattr(plan, "updated_at", None)),
    ]
    return _hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


# NOTE: required-/demonstrated-score distance weighting below is a FIRST-PASS
# tunable heuristic (reference 21.1 km; required-gap split slope 0.18). The
# demonstrated (completed) score is the athlete-scale score AS OF the race date
# (matches the log) — no pace inversion. Operator may recalibrate later.
def _plan_race_scores(session, user_id, race, race_dict, readiness, current_scores, tp):
    """Per-race End/Spd for the bundle.

    Completed race → demonstrated athlete score as of the race date.
    Upcoming race  → required End/Spd for its goal + delta from current, using
                     the readiness estimate. None when inputs are missing.
    """
    status = race_dict.get("status")
    dist = race_dict.get("distance")
    if status == "done" and race_dict.get("actual_time_seconds") is not None:
        s = _athlete_scores_as_of(session, user_id, race.race_date)
        if s.get("endurance") is None and s.get("speed") is None:
            return None
        return {
            "kind": "demonstrated",
            "end": round(s["endurance"]) if s.get("endurance") is not None else None,
            "spd": round(s["speed"]) if s.get("speed") is not None else None,
        }

    # Upcoming: required scores need goal, distance, estimate, current, tp.
    goal = race_dict.get("goal_time_seconds")
    cE = current_scores.get("endurance")
    cS = current_scores.get("speed")
    if (
        not goal or not dist or dist <= 0 or not tp or tp <= 0
        or not isinstance(cE, (int, float)) or not isinstance(cS, (int, float))
    ):
        return None
    est = None
    if readiness and readiness.get("time_curve"):
        proj = readiness["time_curve"].get("projection") or []
        hist = readiness["time_curve"].get("history") or []
        if proj:
            # RACE-DAY sample (the projection series ends at this race's
            # date), not proj[0] (~tomorrow) — using day one froze the
            # estimate at today's mid-build fatigue and ignored the entire
            # build+taper between now and the start line.
            est = proj[-1].get("estimated_finish_seconds")
        elif hist:
            est = hist[-1].get("estimated_finish_seconds")
    if est is None:
        return None

    goal_pace = goal / dist
    est_pace = est / dist
    gap = (est_pace - goal_pace) / tp * 100.0
    # Same log-distance weighting the estimate itself uses — one formula,
    # two consumers (race_finish_estimator.speed_weight_for_distance).
    from backend.services.race_finish_estimator import speed_weight_for_distance as _swfd
    speed_weight = _swfd(dist)
    end_weight = 1 - speed_weight
    d_end = round(gap * end_weight)
    d_spd = round(gap * speed_weight)
    req_end = max(0, min(100, round(cE + d_end)))
    req_spd = max(0, min(100, round(cS + d_spd)))
    return {
        "kind": "required",
        "end": req_end, "spd": req_spd,
        "d_end": d_end, "d_spd": d_spd,
    }


def _compute_plan_bundle(user) -> dict:
    """Compute the full Plan-tab bundle by calling the existing endpoints
    in-process (no HTTP) and decoding their JSON, then attaching per-race
    computed scores/estimates. Reused by GET /api/plan/computed and
    POST /api/plan/recompute."""
    from backend.services.projection_service import race_to_dict as _race_to_dict

    def _decode(resp):
        try:
            return _json.loads(resp.body)
        except Exception:
            return None

    # Current athlete scores.
    try:
        perf = _decode(get_athlete_performance(str(user.id), user=user)) or {}
    except HTTPException:
        perf = {}
    p_state = perf.get("state")
    cur_end = (perf.get("endurance") or {}).get("score") if p_state == "scored" else None
    cur_spd = (perf.get("speed") or {}).get("score") if p_state == "scored" else None
    current_scores = {
        "endurance": cur_end,
        "speed": cur_spd,
        "endurance_dir": (perf.get("endurance") or {}).get("direction"),
        "speed_dir": (perf.get("speed") or {}).get("direction"),
        "state": p_state,
    }

    # Calibration.
    try:
        calibration = _decode(get_calibration_status(user=user)) or {}
    except HTTPException:
        calibration = {}

    # Projection (form curve, markers, projected-now for the primary race).
    try:
        projection = _decode(get_projection(user=user)) or {}
    except HTTPException:
        projection = {}

    # Prefs + PRs for Perf boot (Phase B) — avoid separate fan-out.
    try:
        prefs_payload = _decode(get_user_preferences(user=user)) or {}
    except HTTPException:
        prefs_payload = {}
    prefs_row_dict = (prefs_payload.get("row") or {}) if isinstance(prefs_payload, dict) else {}
    try:
        prs = _decode(get_athlete_run_personal_records(str(user.id), user=user)) or {}
    except HTTPException:
        prs = {}

    with Session(engine) as session:
        prefs_row = (
            session.query(UserPreferences)
            .filter(UserPreferences.user_id == user.id)
            .first()
        )
        tp = prefs_row.threshold_pace_seconds_per_km if prefs_row else None

        # Slim workout meta for Endurance/Speed breakdown rows (replaces a
        # separate 120d /api/training-log fetch on Perf boot).
        _meta_from = _today_bkk() - _timedelta(days=120)
        _meta_rows = (
            session.query(Workout)
            .options(load_only(
                Workout.id, Workout.name, Workout.distance_km,
                Workout.duration_seconds, Workout.avg_hr, Workout.workout_date,
            ))
            .filter(
                Workout.user_id == user.id,
                Workout.workout_date >= _meta_from,
                Workout.workout_type == "run",
            )
            .all()
        )
        workout_meta = {}
        for w in _meta_rows:
            pace = None
            if w.distance_km and w.duration_seconds and float(w.distance_km) > 0:
                pace = round(float(w.duration_seconds) / float(w.distance_km), 1)
            workout_meta[str(w.id)] = {
                "title": w.name,
                "distance_km": float(w.distance_km) if w.distance_km is not None else None,
                "pace_seconds_per_km": pace,
                "avg_hr": w.avg_hr,
            }

        # Self-heal planned races that already have a matching run (e.g. after
        # Strava sync while the worker/Mac was off — this runs on the webapp).
        try:
            from backend.services.race_auto_complete import backfill_planned_races as _backfill_races

            if _backfill_races(session, user.id):
                session.commit()
        except Exception:
            _log.warning("race backfill failed", exc_info=True)

        races = (
            session.query(Race)
            .filter(Race.user_id == user.id)
            .order_by(Race.race_date)
            .all()
        )
        today = _today_bkk()

        # Self-healing calibration: create the predicted-vs-actual row for any
        # finished race that lacks one. The bundle is the single choke point
        # every race-mutation path funnels through (its cache signature
        # includes race updated_at), so no per-endpoint done-transition hooks
        # are needed — marking a race done from ANY endpoint calibrates on the
        # next bundle compute. Best-effort: a backcast failure never blocks
        # the bundle.
        from backend.services.race_calibration import (
            ensure_calibrations as _ensure_calibrations,
            record_prediction as _record_prediction,
        )
        try:
            _ensure_calibrations(str(user.id), session)
        except Exception:
            _log.warning("ensure_calibrations failed", exc_info=True)

        # Shared per-user 180-day TSS/EWMA series: every upcoming race's
        # get_race_readiness() call would otherwise recompute this identically.
        _warmup_start = today - _timedelta(days=180)
        _shared_tss_series = daily_tss_series(str(user.id), _warmup_start, today)
        _shared_ctl_days, _shared_atl_days = resolve_user_ewma_days(str(user.id))
        _shared_load_curves = compute_load_curves(
            _shared_tss_series, ctl_days=_shared_ctl_days, atl_days=_shared_atl_days
        )
        # Primary A race drives the time-curve chart; capture its readiness
        # time_curve for the frontend "Projected now" readout + chart.
        primary_race = next(
            (r for r in races if r.race_type == "race" and r.priority == "A"),
            next((r for r in races if r.race_type == "race"), None),
        )
        primary_time_curve = None
        # Full readiness of the primary race, captured from the same
        # _race_readiness_impl call the estimate loop already makes (reused, not
        # recomputed) and folded into the bundle under "readiness" so the
        # Projection tab renders time/form curves + on-track + specificity from
        # ONE cached call instead of a separate ~1.5s /api/races/{id}/readiness.
        primary_readiness = None
        primary_race_id = str(primary_race.id) if primary_race else None
        race_out = []
        for race in races:
            rd = _race_to_dict(race)
            is_done = rd.get("status") == "done" and rd.get("actual_time_seconds") is not None
            readiness = None
            estimate = None
            if not is_done and str(race.race_date) >= str(today):
                try:
                    readiness = _decode(
                        _race_readiness_impl(
                            str(race.id),
                            user,
                            _shared_load_curves=(_shared_tss_series, _shared_load_curves),
                            _shared_threshold_pace=tp,
                        )
                    )
                except HTTPException:
                    readiness = None
                if (
                    primary_race is not None
                    and race.id == primary_race.id
                    and readiness
                ):
                    primary_time_curve = readiness.get("time_curve")
                    primary_readiness = readiness
                if readiness and readiness.get("time_curve"):
                    proj = readiness["time_curve"].get("projection") or []
                    hist = readiness["time_curve"].get("history") or []
                    e = None
                    band = None
                    if proj:
                        # RACE-DAY sample — the per-race projection series
                        # ends at this race's own date. proj[0] (~tomorrow)
                        # froze the estimate at today's mid-build fatigue,
                        # ignoring the build+taper before the start line.
                        e = proj[-1].get("estimated_finish_seconds")
                        band = proj[-1].get("confidence_band_seconds")
                    elif hist:
                        e = hist[-1].get("estimated_finish_seconds")
                    if e is not None:
                        estimate = {"est": e, "band": band}
                        # Persist what is being SHOWN — the residual history
                        # a learned confidence band needs (predictions were
                        # previously computed and discarded). Best-effort.
                        _record_prediction(user.id, race.id, e, band, session)
            scores = _plan_race_scores(
                session, user.id, race, rd, readiness, current_scores, tp
            )
            if not is_done and str(race.race_date) < str(today):
                try:
                    from backend.services.race_auto_complete import (
                        suggest_actual_time_for_race as _suggest_actual,
                    )

                    suggested = _suggest_actual(session, race)
                    if suggested is not None:
                        rd["suggested_actual_time_seconds"] = suggested
                except Exception:
                    _log.warning("race suggest actual failed", exc_info=True)
            rd["computed"] = {"estimate": estimate, "scores": scores}
            race_out.append(rd)

        # Keep projection pipeline scores in sync with the Perf tab cards
        # (same get_athlete_performance source as current_scores above).
        if (
            primary_time_curve
            and cur_end is not None
            and cur_spd is not None
            and primary_race
            and primary_race.distance
        ):
            from backend.services.race_finish_estimator import (
                blended_scores_estimate as _bundle_blend,
            )

            _dist = float(primary_race.distance)
            if _dist > 0:
                _new_basis = _bundle_blend(cur_end, cur_spd, _dist, tp).get("basis")
                if _new_basis:
                    primary_time_curve["estimate_basis"] = _new_basis

    return {
        "generated_at": _datetime.now(_timezone.utc).isoformat(),
        "current_scores": current_scores,
        "performance": perf,
        "prs": prs,
        "workout_meta": workout_meta,
        "prefs": {
            "threshold_pace": tp,
            "timezone": prefs_row_dict.get("timezone") or "UTC",
        },
        "calibration": {
            "last_calibration_date": calibration.get("last_calibration_date"),
            "data_sufficiency": calibration.get("data_sufficiency"),
            "band_confidence": calibration.get("band_confidence"),
            "calibrated": calibration.get("calibrated"),
            "correction": calibration.get("correction"),
            "correction_pct": calibration.get("correction_pct"),
            "n_calibrations": calibration.get("n_calibrations"),
        },
        "projection": {
            "form_curve": projection.get("form_curve"),
            "projected_form": projection.get("projected_form"),
            "race_markers": projection.get("race_markers"),
            "b_race_recalibration_date": projection.get("b_race_recalibration_date"),
            "building_baseline": projection.get("building_baseline"),
            "primary_race_id": primary_race_id,
            "time_curve": primary_time_curve,
        },
        # Full primary-race readiness (time_curve, form_curve, on_track,
        # specificity_progress, building_baseline, projected_form) so the
        # Projection tab renders everything from this one cached bundle. Null
        # when there is no upcoming primary race.
        "readiness": primary_readiness,
        "races": race_out,
    }


def _resolve_or_create_plan(session, user_id):
    """Return the user's TrainingPlan, creating a default one if none exists."""
    plan = (
        session.query(TrainingPlan)
        .filter(TrainingPlan.user_id == user_id)
        .order_by(TrainingPlan.created_at.asc())
        .first()
    )
    if plan is None:
        plan = TrainingPlan(user_id=user_id, name="Training Plan")
        session.add(plan)
        session.commit()
        session.refresh(plan)
    return plan


# ── Session Load Plan (Plan-tab revamp, Part 1) ─────────────────────────────
# See docs/calculations/load-plan.md — backend/services/load_plan.py is the
# single source of truth for the ramp/hold/taper math; this section only
# resolves the A race + reads baseline/trailing-average TSS and calls it.

def _resolve_load_plan_a_race(db, user_id, today):
    """Next upcoming, planned, A-priority race.

    Deliberately the SAME convention plan_suggestions.assemble_facts already
    uses (future + status=planned + priority=A) — a race that already
    happened or isn't confirmed can't be ramped/taper toward. This is
    narrower than _compute_plan_bundle's "primary race" (any status/date);
    see docs/calculations/load-plan.md "Known weaknesses" for why the two
    conventions coexist.
    """
    return (
        db.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.race_date > today,
            Race.status == "planned",
            Race.priority == "A",
        )
        .order_by(Race.race_date)
        .first()
    )


def _upsert_verdict_history(user_id, verdict_date, verdict_result, readiness_score=None):
    """Persist a verdict snapshot to verdict_history for the given date.

    Only called when verdict_date == date.today() — historical dates are
    never touched. Uses ON CONFLICT DO UPDATE so repeated computation of
    the same day replaces the previous row (latest wins).
    """
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    row = {
        "user_id": user_id,
        "verdict_date": verdict_date,
        "verdict": verdict_result["verdict"],
        "modifiers": verdict_result.get("modifiers") or None,
        "readiness": float(readiness_score) if readiness_score is not None else None,
        "ctl": verdict_result.get("ctl"),
        "atl": verdict_result.get("atl"),
        "tsb": verdict_result.get("tsb"),
        "acwr": verdict_result.get("acwr"),
    }
    try:
        with Session(engine) as db:
            stmt = (
                pg_insert(VerdictHistory)
                .values(**row)
                .on_conflict_do_update(
                    constraint="uq_verdict_history_user_date",
                    set_={
                        "verdict": row["verdict"],
                        "modifiers": row["modifiers"],
                        "readiness": row["readiness"],
                        "ctl": row["ctl"],
                        "atl": row["atl"],
                        "tsb": row["tsb"],
                        "acwr": row["acwr"],
                    },
                )
            )
            db.execute(stmt)
            db.commit()
    except Exception:
        _log.warning("verdict_history write failed (best-effort); caller unaffected", exc_info=True)


def _fetch_readiness_for_verdict(user_id, today, session):
    """Return (readiness_today, readiness_7d_mean) from daily_readiness rows.

    Both are None when no readiness rows exist for the user in the window.
    """
    from backend.models import DailyReadiness
    from datetime import timedelta as _td2

    window_start = today - _td2(days=6)
    rows = (
        session.query(DailyReadiness.date, DailyReadiness.score)
        .filter(
            DailyReadiness.user_id == user_id,
            DailyReadiness.date >= window_start,
            DailyReadiness.date <= today,
        )
        .all()
    )
    if not rows:
        return None, None
    scores = [float(r.score) for r in rows]
    today_row = next((float(r.score) for r in rows if r.date == today), None)
    mean_7d = round(sum(scores) / len(scores), 2) if scores else None
    return today_row, mean_7d


def _fetch_active_injuries_for_verdict(user_id, session):
    """Return list of active injury_log dicts for the user (ended_on IS NULL).

    Returns empty list when the injury_log table doesn't exist yet (i.e.
    when issue #1350's migration hasn't been applied to this environment).
    """
    try:
        from backend.models import InjuryLog
    except ImportError:
        return []
    try:
        rows = (
            session.query(InjuryLog.kind, InjuryLog.severity)
            .filter(
                InjuryLog.user_id == user_id,
                InjuryLog.ended_on.is_(None),
            )
            .all()
        )
        return [{"kind": r.kind, "severity": r.severity} for r in rows]
    except Exception:
        return []


def _resolve_current_verdict(user_id, today, trailing_28d_avg=None):
    """Deterministic back_off/hold/build verdict as of `today` — shared by
    every Plan-tab endpoint (and GET /api/weekly-summary has its own
    week-scoped version) so they can never disagree about whether the
    athlete should be building right now. Computed from the SAME Part-A
    snapshot (training_load.current_load) every other consumer reads; never
    an LLM decision. See backend/services/training_verdict.py.

    Also wires in today's readiness score, 7-day readiness mean, and active
    injury_log entries as deterministic downgrade inputs. When today matches
    the real calendar date, the result is persisted to verdict_history
    (upsert — latest computation wins).
    """
    from backend.services.training_load import current_load as _current_load, daily_tss_series as _dts
    from backend.services.training_verdict import compute_verdict as _compute_verdict

    snap = _current_load(str(user_id), as_of=today)
    if trailing_28d_avg is None:
        start_28 = today - _timedelta(days=27)
        series_28 = _dts(str(user_id), start_28, today)
        trailing_28d_avg = round(sum(v for _, v in series_28) / 4.0, 1)

    with Session(engine) as _sess:
        readiness_today, readiness_7d_mean = _fetch_readiness_for_verdict(user_id, today, _sess)
        active_injuries = _fetch_active_injuries_for_verdict(user_id, _sess)

    result = _compute_verdict(
        snap,
        chronic_weekly=trailing_28d_avg,
        today=today,
        readiness_today=readiness_today,
        readiness_7d_mean=readiness_7d_mean,
        injury_log=active_injuries,
    )
    # Persist history only for the real current day; this helper is also called
    # with historical dates when backfilling, and those must not overwrite it.
    if today == _today_bkk():
        _upsert_verdict_history(user_id, today, result, readiness_score=readiness_today)
    return result


class PlanRulesIn(BaseModel):
    ramp_rate: Optional[float] = None
    hold_weeks: Optional[int] = None
    taper_weeks: Optional[int] = None
    deload_enabled: Optional[bool] = None
    deload_start_week: Optional[int] = None


def _validate_plan_rules(body: "PlanRulesIn") -> None:
    if body.ramp_rate is not None and not (0 <= body.ramp_rate <= 0.10):
        raise HTTPException(
            status_code=422, detail="ramp_rate must be between 0 and 0.10 (0-10%/week)"
        )
    if body.hold_weeks is not None and body.hold_weeks < 0:
        raise HTTPException(status_code=422, detail="hold_weeks must be >= 0")
    if body.taper_weeks is not None and body.taper_weeks < 0:
        raise HTTPException(status_code=422, detail="taper_weeks must be >= 0")
    if body.deload_start_week is not None and not (1 <= body.deload_start_week <= 4):
        raise HTTPException(
            status_code=422, detail="deload_start_week must be between 1 and 4"
        )


def _plan_rules_dict(plan: TrainingPlan) -> dict:
    return {
        "ramp_rate": float(plan.ramp_rate) if plan.ramp_rate is not None else 0.05,
        "hold_weeks": int(plan.hold_weeks) if plan.hold_weeks is not None else 4,
        "taper_weeks": float(plan.taper_length) if plan.taper_length is not None else 3.0,
        "deload_enabled": bool(plan.deload_enabled) if plan.deload_enabled is not None else False,
        "deload_start_week": int(plan.deload_start_week) if plan.deload_start_week is not None else 4,
    }


@app.put("/api/plan/rules")
def put_plan_rules(body: PlanRulesIn, user: User = Depends(resolve_user)):
    """Update ramp_rate / hold_weeks / taper_weeks on the athlete's existing
    TrainingPlan row. Plan and Performance tabs edit the SAME row — this
    must never create a second one (_resolve_or_create_plan enforces that)."""
    _validate_plan_rules(body)
    with Session(engine) as session:
        plan = _resolve_or_create_plan(session, user.id)
        if body.ramp_rate is not None:
            plan.ramp_rate = body.ramp_rate
        if body.hold_weeks is not None:
            plan.hold_weeks = body.hold_weeks
        if body.taper_weeks is not None:
            plan.taper_length = body.taper_weeks
        if body.deload_enabled is not None:
            plan.deload_enabled = body.deload_enabled
        if body.deload_start_week is not None:
            plan.deload_start_week = body.deload_start_week
        session.commit()
        session.refresh(plan)
        return JSONResponse(_plan_rules_dict(plan))


@app.get("/api/plan/load-plan")
def get_plan_load_plan(user: User = Depends(resolve_user)):
    """Race-anchored weekly TSS target series for the Session Load Plan card.

    Returns the resolved A race, the rules, the full week-by-week target
    series (this week through race week), and the prior 4 weeks of actual
    TSS. 204 with no body when there's no A race — the chart is meaningless
    without a race date.
    """
    from backend.utils.time import today_bangkok

    today = today_bangkok()
    with Session(engine) as db:
        race = _resolve_load_plan_a_race(db, user.id, today)
        if race is None:
            return Response(status_code=204)

        plan = _resolve_or_create_plan(db, user.id)
        rules = _plan_rules_dict(plan)

        this_week_start = today - _timedelta(days=today.weekday())
        race_week_start = race.race_date - _timedelta(days=race.race_date.weekday())
        weeks_to_race = ((race_week_start - this_week_start).days // 7) + 1

        # Skip a just-finished deload-cycle week so the ramp seeds from the
        # last real build week (see load_plan.resolve_baseline_weeks_ago).
        baseline_weeks_ago = resolve_baseline_weeks_ago(
            deload_enabled=rules["deload_enabled"],
            deload_start_week=rules["deload_start_week"],
        )
        baseline_week_start = this_week_start - _timedelta(weeks=baseline_weeks_ago)
        baseline_week_end = baseline_week_start + _timedelta(days=6)
        baseline_volume = _get_weekly_volume(str(user.id), baseline_week_start, baseline_week_end)
        baseline_logged = baseline_volume["total_tss"]
        from backend.services.training_load import estimate_historical_pace_and_tss as _est_baseline
        estimate_baseline = _est_baseline(str(user.id), db)
        baseline_planned = _week_planned_tss(
            db, user.id, baseline_week_start, baseline_week_end, estimate_baseline, today,
            require_still_achievable=False,
            include_all=True,
        )
        baseline = resolve_baseline_seed(baseline_logged, baseline_planned)

        start_28 = today - _timedelta(days=27)
        series_28 = daily_tss_series(str(user.id), start_28, today)
        total_28d = float(sum(v for _, v in series_28))
        trailing_28d_avg = round(total_28d / 4.0, 1)

        verdict = _resolve_current_verdict(user.id, today, trailing_28d_avg=trailing_28d_avg)

        result = compute_load_plan(
            baseline=baseline,
            ramp_rate=rules["ramp_rate"],
            hold_weeks=rules["hold_weeks"],
            taper_weeks=int(round(rules["taper_weeks"])),
            weeks_to_race=weeks_to_race,
            trailing_28d_avg=trailing_28d_avg,
            deload_enabled=rules["deload_enabled"],
            deload_start_week=rules["deload_start_week"],
            verdict=verdict["verdict"],
            consolidation_weeks=verdict["weeks_to_converge"],
        )

        weeks_out = []
        for w in result["weeks"]:
            week_start = this_week_start + _timedelta(weeks=w["week_index"] - 1)
            weeks_out.append({**w, "week_start": week_start.isoformat()})

        prior_weeks = []
        for i in range(4, 0, -1):
            ws = this_week_start - _timedelta(weeks=i)
            we = ws + _timedelta(days=6)
            vol = _get_weekly_volume(str(user.id), ws, we)
            # Project the same 4-week deload cycle onto prior bars (week_index
            # 0 = last week, −1 = two weeks ago, …) so past deloads get the
            # dashed outline + ▼ like future target deloads.
            week_index = 1 - i
            prior_weeks.append({
                "week_start": ws.isoformat(),
                "actual_tss": vol["total_tss"],
                "deload": is_deload_cycle_week(
                    week_index,
                    deload_enabled=rules["deload_enabled"],
                    deload_start_week=rules["deload_start_week"],
                ),
            })

        return JSONResponse({
            "race": {
                "id": str(race.id),
                "name": race.name,
                "date": race.race_date.isoformat(),
            },
            "ramp_rate": rules["ramp_rate"],
            "hold_weeks": rules["hold_weeks"],
            "taper_weeks": result["taper_weeks"],
            "deload_enabled": rules["deload_enabled"],
            "deload_start_week": rules["deload_start_week"],
            "weeks_to_race": weeks_to_race,
            "ramp_weeks": result["ramp_weeks"],
            "peak": result["peak"],
            "baseline_tss": baseline,
            "baseline_logged_tss": baseline_logged,
            "baseline_planned_tss": baseline_planned,
            # The ramp/peak math above already used the CAPPED baseline
            # internally when the seed exceeded the ACWR band vs chronic —
            # these three surface that plainly (never silently). See
            # docs/calculations/load-plan.md "Baseline cap".
            "capped_baseline_tss": result["baseline"],
            "chronic_weekly_tss": result["chronic_weekly"],
            "baseline_capped": result["baseline_capped"],
            "trailing_28d_avg": trailing_28d_avg,
            "prior_weeks": prior_weeks,
            "weeks": weeks_out,
            "warning": result["warning"],
            # Deterministic verdict (never an LLM decision) — see
            # backend/services/training_verdict.py. "hold"/"back_off"
            # already reshaped the weeks above into a flat consolidation
            # block; this is what the card's verdict pill reads.
            "verdict": verdict["verdict"],
            "verdict_reason": verdict["reason"],
            "weeks_to_converge": verdict["weeks_to_converge"],
            "converge_date": verdict["converge_date"],
            # Other races/checkpoints inside the chart window so the season
            # chart can mark them (the A race already gets the RACE DAY flag).
            "markers": [
                {
                    "date": m.race_date.isoformat(),
                    "name": m.name,
                    "priority": m.priority,
                    "race_type": m.race_type,
                }
                for m in db.query(Race)
                .filter(
                    Race.user_id == user.id,
                    Race.id != race.id,
                    Race.status == "planned",
                    Race.race_date >= this_week_start,
                    Race.race_date <= race.race_date,
                )
                .order_by(Race.race_date)
                .all()
            ],
        })


class RevampPlanSettingsIn(BaseModel):
    a_race_id: Optional[str] = None
    block_start: Optional[str] = None
    ramp_pct: Optional[float] = None
    build_weeks: Optional[int] = None
    peak_hold_weeks: Optional[int] = None
    peak_tss: Optional[float] = None
    taper_factors: Optional[list[float]] = None
    race_week_factor: Optional[float] = None
    recover_weeks: Optional[int] = None
    rebuild_weeks: Optional[int] = None
    rest_days: Optional[list[int]] = None
    max_consecutive_days: Optional[int] = None
    race_date: Optional[str] = None
    distance_km: Optional[float] = None
    shape: Optional[str] = None
    taper_weeks: Optional[int] = None
    weeks_available: Optional[int] = None


class RevampFitPhasesIn(BaseModel):
    weeks_available: int
    shape: str = "standard"
    taper_weeks: int = 2
    build_weeks: Optional[int] = None
    peak_hold_weeks: Optional[int] = None


class RevampWeekCheckIn(BaseModel):
    rest_days: list[int] = []
    max_consecutive_days: int = 3


def _revamp_settings_body_dict(body: RevampPlanSettingsIn) -> dict:
    raw = body.model_dump(exclude_unset=True)
    return {k: v for k, v in raw.items() if v is not None or k in ("peak_tss", "block_start", "a_race_id", "max_consecutive_days")}


@app.get("/api/plan/revamp-settings")
def get_plan_revamp_settings(user: User = Depends(resolve_user)):
    """Current revamp load settings + A-race picks (P3-12)."""
    from backend.services.revamp_plan_settings import settings_payload

    with Session(engine) as db:
        return JSONResponse(settings_payload(db, user.id))


@app.get("/api/plan/template-overrides")
def get_plan_template_overrides(user: User = Depends(resolve_user)):
    from backend.services.session_template_overrides import list_overrides

    with Session(engine) as db:
        rows = list_overrides(db, user.id)
        return JSONResponse({
            "overrides": [
                {
                    "id": str(r.id),
                    "template_key": r.template_key,
                    "exercise_key": r.exercise_key,
                    "override": r.override,
                }
                for r in rows
            ]
        })


@app.delete("/api/plan/template-overrides/{override_id}")
def delete_plan_template_override(override_id: str, user: User = Depends(resolve_user)):
    from backend.services.session_template_overrides import delete_override

    with Session(engine) as db:
        ok = delete_override(db, user.id, override_id)
        if not ok:
            raise HTTPException(status_code=404, detail="override not found")
        db.commit()
    return JSONResponse({"ok": True})


@app.post("/api/plan/revamp-settings/preview")
def post_plan_revamp_settings_preview(body: RevampPlanSettingsIn, user: User = Depends(resolve_user)):
    from backend.services.revamp_plan_settings import preview_settings_change

    draft = _revamp_settings_body_dict(body)
    with Session(engine) as db:
        try:
            return JSONResponse(preview_settings_change(db, user.id, draft))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))


@app.post("/api/plan/revamp-settings/fit")
def post_plan_revamp_settings_fit(body: RevampFitPhasesIn, user: User = Depends(resolve_user)):
    from backend.services.revamp_load_plan import LoadPlanLayoutError
    from backend.services.revamp_plan_settings import fit_phases

    overrides = {}
    if body.build_weeks is not None:
        overrides["build_weeks"] = body.build_weeks
    if body.peak_hold_weeks is not None:
        overrides["peak_hold_weeks"] = body.peak_hold_weeks
    if body.taper_weeks is not None:
        overrides["taper_weeks"] = body.taper_weeks
    try:
        return JSONResponse(
            fit_phases(
                body.weeks_available,
                body.shape,
                taper_weeks=body.taper_weeks,
                overrides=overrides or None,
            )
        )
    except LoadPlanLayoutError as exc:
        raise HTTPException(status_code=422, detail={"code": "layout_mismatch", "message": str(exc)})


@app.post("/api/plan/revamp-settings/week-check")
def post_plan_revamp_week_check(body: RevampWeekCheckIn, user: User = Depends(resolve_user)):
    from backend.services.plan_rules_engine import typical_week_check

    return JSONResponse(typical_week_check(body.rest_days, body.max_consecutive_days))


@app.put("/api/plan/revamp-settings")
def put_plan_revamp_settings(body: RevampPlanSettingsIn, user: User = Depends(resolve_user)):
    from backend.services.revamp_load_plan import LoadPlanLayoutError
    from backend.services.revamp_plan_settings import apply_settings

    draft = _revamp_settings_body_dict(body)
    with Session(engine) as db:
        try:
            out = apply_settings(db, user.id, draft)
            db.commit()
            return JSONResponse(out)
        except LoadPlanLayoutError as exc:
            db.rollback()
            raise HTTPException(status_code=422, detail={"code": "layout_mismatch", "message": str(exc)})
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status_code=422, detail=str(exc))


@app.get("/api/plan/revamp-road-chart")
@_query_logged("/api/plan/revamp-road-chart")
def get_plan_revamp_road_chart(user: User = Depends(resolve_user)):
    """Revamp Road-to chart: weekly target vs actual through the A race (P3-3)."""
    from backend.services.revamp_load_plan import road_to_chart

    with Session(engine) as db:
        from backend.services.revamp_load_plan import generic_road_chart

        payload = road_to_chart(user.id, session=db)
        if payload is None:
            payload = generic_road_chart(user.id, session=db, today=_today_bkk())
    return JSONResponse(payload)


class PlanWarningApplyIn(BaseModel):
    warning_id: str


@app.post("/api/plan/revamp-warnings/apply")
def post_plan_revamp_warning_apply(
    body: PlanWarningApplyIn,
    return_mode: Optional[str] = Query(default=None, alias="return"),
    user: User = Depends(resolve_user),
):
    """One-click reschedule for a post-race clash warning."""
    from backend.services.plan_warnings import apply_clash_suggestion, revamp_warnings_payload

    with Session(engine) as db:
        try:
            applied = apply_clash_suggestion(db, user.id, body.warning_id.strip())
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        db.commit()
        payload = revamp_warnings_payload(db, user.id)
        payload["applied"] = applied
        raw = (applied or {}).get("planned_date")
        try:
            d = _date.fromisoformat(str(raw)[:10])
        except (TypeError, ValueError):
            d = _today_bkk()
        ws = d - _timedelta(days=d.weekday())
        payload = _attach_mutation_sections(
            payload, db, user.id, ws, today=_today_bkk(), return_mode=return_mode
        )
        return JSONResponse(payload)


class CoachWeekImportParseIn(BaseModel):
    week_start: str
    text: str


class CoachWeekImportCommitIn(BaseModel):
    week_start: str
    rows: list[dict]


@app.get("/api/plan/coach-week-import/photo-capabilities")
def get_plan_coach_week_import_photo_capabilities(user: User = Depends(resolve_user)):
    from backend.services.coach_week_photo import photo_import_capabilities

    return JSONResponse(photo_import_capabilities())


@app.post("/api/plan/coach-week-import/parse-photo")
async def post_plan_coach_week_import_parse_photo(
    week_start: str = Query(...),
    file: UploadFile = File(...),
    user: User = Depends(resolve_user),
):
    from backend.services.coach_week_photo import parse_coach_week_photo

    today = _today_bkk()
    try:
        ws = _date.fromisoformat(week_start.strip())
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
    ws = ws - _timedelta(days=ws.weekday())
    mime = (file.content_type or "").lower()
    data = await file.read()
    with Session(engine) as db:
        try:
            out = parse_coach_week_photo(
                db, user.id, week_start=ws, image_bytes=data, mime=mime, today=today
            )
            if not out.get("vision_enabled"):
                db.rollback()
                return JSONResponse(status_code=503, content=out)
            db.commit()
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status_code=422, detail=str(exc))
    return JSONResponse(out)


@app.post("/api/plan/coach-week-import/parse")
def post_plan_coach_week_import_parse(body: CoachWeekImportParseIn, user: User = Depends(resolve_user)):
    from backend.services.coach_week_import import parse_coach_week_text

    today = _today_bkk()
    try:
        ws = _date.fromisoformat(body.week_start.strip())
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
    ws = ws - _timedelta(days=ws.weekday())
    with Session(engine) as db:
        return JSONResponse(
            parse_coach_week_text(db, user.id, week_start=ws, text=body.text, today=today)
        )


@app.post("/api/plan/coach-week-import/commit")
def post_plan_coach_week_import_commit(
    body: CoachWeekImportCommitIn,
    return_mode: Optional[str] = Query(default=None, alias="return"),
    user: User = Depends(resolve_user),
):
    from backend.services.coach_week_import import apply_coach_week_import, row_from_commit_payload

    today = _today_bkk()
    try:
        ws = _date.fromisoformat(body.week_start.strip())
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
    ws = ws - _timedelta(days=ws.weekday())
    rows = [row_from_commit_payload(r) for r in (body.rows or [])]
    with Session(engine) as db:
        try:
            out = apply_coach_week_import(db, user.id, week_start=ws, rows=rows, today=today)
            db.commit()
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status_code=422, detail=str(exc))
        out = _attach_mutation_sections(
            out, db, user.id, ws, today=today, return_mode=return_mode
        )
    return JSONResponse(out)


class RevampSuggestApplyIn(BaseModel):
    proposed: list[dict]


@app.post("/api/plan/revamp-suggest/preview")
def post_plan_revamp_suggest_preview(
    week_start: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    from backend.services.revamp_suggest_sessions import suggest_week_fill

    today = _today_bkk()
    ws = today - _timedelta(days=today.weekday())
    if week_start:
        try:
            ws = _date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
        ws = ws - _timedelta(days=ws.weekday())
    with Session(engine) as db:
        return JSONResponse(suggest_week_fill(db, user.id, week_start=ws, today=today))


@app.post("/api/plan/revamp-suggest/apply")
def post_plan_revamp_suggest_apply(
    body: RevampSuggestApplyIn,
    return_mode: Optional[str] = Query(default=None, alias="return"),
    user: User = Depends(resolve_user),
):
    from backend.services.revamp_suggest_sessions import apply_week_suggestions

    today = _today_bkk()
    ws = today - _timedelta(days=today.weekday())
    proposed = body.proposed or []
    if proposed:
        try:
            d = _date.fromisoformat(str(proposed[0].get("planned_date") or "")[:10])
            ws = d - _timedelta(days=d.weekday())
        except (TypeError, ValueError):
            pass
    with Session(engine) as db:
        out = apply_week_suggestions(db, user.id, proposed)
        db.commit()
        out = _attach_mutation_sections(
            out, db, user.id, ws, today=today, return_mode=return_mode
        )
    return JSONResponse(out)


@app.get("/api/home/revamp")
def get_home_revamp(request: Request, v: Optional[int] = Query(default=None), user: User = Depends(resolve_user)):
    """Revamp Home: today hero, race-week panel, alerts (P5-1). ``?v=4`` -> #2137 sectioned payload."""
    from backend.services import home_cache
    from backend.services.revamp_home import build_home_v4, home_payload

    today = _today_bkk()
    if v == 4:
        import hashlib

        from fastapi.encoders import jsonable_encoder

        def _compute_v4():
            with Session(engine) as db:
                return jsonable_encoder(build_home_v4(db, user.id, today))

        data = home_cache.get_or_snapshot(user.id, today.isoformat(), _compute_v4, key=home_cache.SNAPSHOT_KEY)
        body = _json.dumps(data, separators=(",", ":"), default=str).encode()
        etag = '"' + hashlib.sha1(body).hexdigest() + '"'
        hdrs = {"ETag": etag, "Cache-Control": "private, no-cache"}
        if etag in [t.strip() for t in (request.headers.get("if-none-match") or "").split(",")]:
            return Response(status_code=304, headers=hdrs)
        return Response(content=body, media_type="application/json", headers=hdrs)

    def _compute():
        with Session(engine) as db:
            return home_payload(db, user.id, today=today)

    return JSONResponse(home_cache.get_or_snapshot(user.id, today.isoformat(), _compute, key=home_cache.LEGACY_SNAPSHOT_KEY))


@app.middleware("http")
async def _home_cache_invalidation(request: Request, call_next):
    """#2086: any plan/sync/body-log write drops the cached Home payload."""
    response = await call_next(request)
    from backend.services import home_cache

    if home_cache.should_invalidate(request.method, request.url.path):
        from starlette.concurrency import run_in_threadpool

        home_cache.invalidate()
        await run_in_threadpool(home_cache.snapshot_drop)
    return response


@app.get("/api/training/trends/revamp")
def get_training_trends_revamp(
    range: Optional[str] = Query(default="3m", description="4w | 3m | 6m | 12m"),
    user: User = Depends(resolve_user),
):
    """Revamp Training Trends: fitness chart + weekly load (P5-3)."""
    from backend.services.revamp_trends import RANGE_KEYS, normalize_range_key, trends_payload

    rk = normalize_range_key(range)
    if (range or "").strip().lower() not in RANGE_KEYS and (range or "").strip():
        raise HTTPException(status_code=422, detail="range must be one of: 4w, 3m, 6m, 12m")
    today = _today_bkk()
    with Session(engine) as db:
        return JSONResponse(trends_payload(db, user.id, range_key=rk, today=today))


@app.get("/api/plan/revamp-week")
@_query_logged("/api/plan/revamp-week")
def get_plan_revamp_week(
    request: Request,
    week_start: Optional[str] = Query(default=None),
    sections: Optional[str] = Query(default=None),
    include_skipped: bool = Query(default=False),
    user: User = Depends(resolve_user),
):
    """One Plan-tab boot: selected sections share one session and plan context (#1927)."""
    from backend.services.log_etag import etag_headers, not_modified, not_modified_response, revamp_week_etag
    from backend.services.revamp_week import UnknownSectionError, build_revamp_week, parse_sections

    today = _today_bkk()
    ws = today - _timedelta(days=today.weekday())
    if week_start:
        try:
            ws = _date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
        ws = ws - _timedelta(days=ws.weekday())
    try:
        wanted = parse_sections(sections)
    except UnknownSectionError as exc:
        raise HTTPException(
            status_code=422,
            detail={"unknown": exc.unknown, "allowed": exc.allowed},
        )
    with Session(engine) as db:
        etag = revamp_week_etag(db, user.id, today, ws, list(wanted) + (["+skipped"] if include_skipped else []))
        if not_modified(request, etag):
            return not_modified_response(etag)
        body = build_revamp_week(
            db, user.id, week_start=ws, sections=wanted, today=today, include_skipped=include_skipped,
        )
        return JSONResponse(body, headers=etag_headers(etag))


# ── Plan drafts (A-1) ─────────────────────────────────────────────────────

class PlanDraftAcceptIn(BaseModel):
    planned_date: Optional[str] = None


def _plan_week_start_or_422(week_start: str) -> _date:
    try:
        d = _date.fromisoformat(week_start)
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
    return d - _timedelta(days=d.weekday())


@app.post("/api/plan/drafts/{ps_id}/accept")
def accept_plan_draft(
    ps_id: str,
    body: Optional[PlanDraftAcceptIn] = None,
    user: User = Depends(resolve_user),
):
    from backend.services.week_draft import accept_draft_row

    new_date = None
    if body is not None and body.planned_date:
        new_date = _validate_planned_date(body.planned_date)
    with Session(engine) as session:
        row = _get_planned_session_or_404(session, ps_id, user)
        if (row.plan_source or "") != "draft":
            raise HTTPException(status_code=409, detail="Session is not a draft")
        accept_draft_row(row, new_date)
        session.commit()
        return JSONResponse(_planned_session_dict(row))


@app.post("/api/plan/weeks/{week_start}/accept-drafts")
def accept_plan_week_drafts(week_start: str, user: User = Depends(resolve_user)):
    from backend.services.week_draft import accept_week_drafts

    ws = _plan_week_start_or_422(week_start)
    with Session(engine) as session:
        ids: list = []
        n = accept_week_drafts(session, user.id, ws, ids_out=ids)
        session.commit()
    return JSONResponse({"week_start": ws.isoformat(), "accepted": n, "ids": ids})


class _RevertDraftsIn(BaseModel):
    ids: list[str] = []


@app.post("/api/plan/weeks/{week_start}/revert-drafts")
def revert_plan_week_drafts(week_start: str, body: _RevertDraftsIn, user: User = Depends(resolve_user)):
    """#2134: Undo for Keep all drafts."""
    from backend.services.week_draft import revert_week_drafts

    ws = _plan_week_start_or_422(week_start)
    with Session(engine) as session:
        n = revert_week_drafts(session, user.id, body.ids)
        session.commit()
    return JSONResponse({"week_start": ws.isoformat(), "reverted": n})


@app.delete("/api/plan/weeks/{week_start}/drafts")
def discard_plan_week_drafts(week_start: str, user: User = Depends(resolve_user)):
    from backend.services.week_draft import discard_week_drafts

    ws = _plan_week_start_or_422(week_start)
    with Session(engine) as session:
        n = discard_week_drafts(session, user.id, ws)
        session.commit()
    return JSONResponse({"week_start": ws.isoformat(), "discarded": n})


@app.get("/api/plan/revamp-planned-editor/context")
def get_plan_revamp_planned_editor_context(
    planned_date: str = Query(...),
    week_start: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    from backend.services.revamp_planned_editor import planned_editor_context

    try:
        pdate = _validate_planned_date(planned_date)
    except HTTPException:
        raise
    ws = None
    if week_start:
        try:
            raw = _date.fromisoformat(week_start.strip())
            ws = raw - _timedelta(days=raw.weekday())
        except ValueError:
            raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
    sid = None
    if session_id:
        try:
            sid = _uuid.UUID(session_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session id")
    with Session(engine) as db:
        return JSONResponse(
            planned_editor_context(db, user.id, planned_date=pdate, session_id=sid, week_start=ws)
        )


@app.post("/api/plan/rule-evaluate")
def post_plan_rule_evaluate(body: PlanRuleEvaluateIn, user: User = Depends(resolve_user)):
    """Evaluate planning rule hits for a pending move or edit (P3-9)."""
    from backend.services.plan_rules_engine import evaluate, summarize

    try:
        planned = _validate_planned_date(body.planned_date)
    except HTTPException:
        raise
    change = body.model_dump()
    change["planned_date"] = planned.isoformat()
    if body.session_type:
        change["session_type"] = _validate_planned_type(body.session_type)
    with Session(engine) as db:
        results = evaluate(user.id, change, db)
    return JSONResponse({"level": summarize(results), "results": results})


# ── Session load · this week (Plan-tab revamp, Part 2) ──────────────────────
# See docs/calculations/load-plan.md. target_tss is read from the SAME
# compute_load_plan series get_plan_load_plan builds — never recomputed here.

def _week_planned_tss(
    db,
    user_id,
    week_start,
    week_end,
    estimate_baseline,
    today,
    require_still_achievable=True,
    *,
    include_all: bool = False,
):
    """Sum estimated_tss across planned sessions in a week.

    Default (include_all=False): only sessions that never became a real
    logged workout (matched is None, not missed) — the remaining "planned"
    component of projected_tss. require_still_achievable=True additionally
    excludes sessions whose date has already passed.

    include_all=True: every planned session in the week (matched and missed
    included) — the retrospective full planned week used for
    ``resolve_baseline_seed(logged, planned)`` so a miss does not reset the
    ramp. require_still_achievable is ignored in this mode.
    """
    from backend.services.training_load import estimate_planned_session_metrics as _est

    q = (
        db.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= week_start,
            PlannedSession.planned_date <= week_end,
        )
    )
    if not include_all:
        q = q.filter(
            PlannedSession.matched_workout_id.is_(None),
            PlannedSession.status.notin_(("missed", "skipped")),
            PlannedSession.session_type != "mobility",
        )
    rows = q.all()
    total = 0.0
    for p in rows:
        if (not include_all) and require_still_achievable and p.planned_date < today:
            continue
        est = _est(estimate_baseline, p.session_type, p.structure)
        if est.get("estimated_tss"):
            total += est["estimated_tss"]
    return round(total, 1)


@app.get("/api/plan/week-load")
def get_plan_week_load(
    week_start: Optional[str] = Query(default=None),
    user: User = Depends(resolve_user),
):
    """Weekly target-vs-actual for the Session load · this week card.

    week_start (optional, YYYY-MM-DD, normalized to that week's Monday)
    defaults to the current ISO week — lets the frontend keep this card in
    sync with whichever week is selected in the Week plan card's nav.
    204 with no body when there's no A race (same as GET /api/plan/load-plan
    — the target is meaningless without one).
    """
    from backend.utils.time import today_bangkok
    from backend.services.training_load import estimate_historical_pace_and_tss as _est_baseline
    from backend.services.acwr import compute_acwr

    today = today_bangkok()
    with Session(engine) as db:
        race = _resolve_load_plan_a_race(db, user.id, today)
        if race is None:
            return Response(status_code=204)

        plan = _resolve_or_create_plan(db, user.id)
        rules = _plan_rules_dict(plan)

        this_week_start = today - _timedelta(days=today.weekday())
        if week_start is not None:
            try:
                parsed = _date.fromisoformat(week_start)
            except ValueError:
                raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
            query_week_start = parsed - _timedelta(days=parsed.weekday())
        else:
            query_week_start = this_week_start
        query_week_end = query_week_start + _timedelta(days=6)

        race_week_start = race.race_date - _timedelta(days=race.race_date.weekday())
        weeks_to_race = ((race_week_start - this_week_start).days // 7) + 1

        baseline_weeks_ago = resolve_baseline_weeks_ago(
            deload_enabled=rules["deload_enabled"],
            deload_start_week=rules["deload_start_week"],
        )
        baseline_week_start = this_week_start - _timedelta(weeks=baseline_weeks_ago)
        baseline_week_end = baseline_week_start + _timedelta(days=6)
        baseline_logged_tss = _get_weekly_volume(str(user.id), baseline_week_start, baseline_week_end)["total_tss"]

        start_28 = today - _timedelta(days=27)
        series_28 = daily_tss_series(str(user.id), start_28, today)
        daily_values = [v for _, v in series_28]
        total_28d = float(sum(daily_values))
        trailing_28d_avg = round(total_28d / 4.0, 1)
        acwr_ratio = compute_acwr(daily_values).get("ratio")
        # Fallback only for a queried week outside the computed series (before
        # week 1 or past the race) — normally acwr_ceiling comes straight off
        # target_week below, the SAME moving ceiling the season chart uses;
        # see load_plan.py's "Moving ceiling" — a week-specific ceiling, not a
        # single static number frozen at today's trailing average.
        _static_acwr_ceiling = round(ACWR_CEILING_MULT * trailing_28d_avg, 1) if trailing_28d_avg else None

        verdict = _resolve_current_verdict(user.id, today, trailing_28d_avg=trailing_28d_avg)

        estimate_baseline = _est_baseline(str(user.id), db)

        # Full planned week (matched + missed) for seed floor + UI compare.
        baseline_planned_tss = _week_planned_tss(
            db, user.id, baseline_week_start, baseline_week_end, estimate_baseline, today,
            require_still_achievable=False,
            include_all=True,
        )
        baseline_tss = resolve_baseline_seed(baseline_logged_tss, baseline_planned_tss)

        result = compute_load_plan(
            baseline=baseline_tss,
            ramp_rate=rules["ramp_rate"],
            hold_weeks=rules["hold_weeks"],
            taper_weeks=int(round(rules["taper_weeks"])),
            weeks_to_race=weeks_to_race,
            trailing_28d_avg=trailing_28d_avg,
            deload_enabled=rules["deload_enabled"],
            deload_start_week=rules["deload_start_week"],
            verdict=verdict["verdict"],
            consolidation_weeks=verdict["weeks_to_converge"],
        )

        week_index = ((query_week_start - this_week_start).days // 7) + 1
        target_week = next((w for w in result["weeks"] if w["week_index"] == week_index), None)
        target_tss = target_week["target_tss"] if target_week else None
        clamped = target_week["clamped"] if target_week else False
        acwr_ceiling = target_week["ceiling"] if target_week else _static_acwr_ceiling

        from backend.services.week_view import week_view as _week_view

        logged_tss = _week_view(None, str(user.id), query_week_start, today=today)["tss_total"]
        planned_tss = _week_planned_tss(
            db, user.id, query_week_start, query_week_end, estimate_baseline, today
        )
        projected_tss = round(logged_tss + planned_tss, 1)

        state = None
        if target_tss:
            lower, upper = target_tss * 0.95, target_tss * 1.05
            if projected_tss < lower:
                state = "under"
            elif projected_tss > upper:
                state = "over"
            else:
                state = "on_track"

        prior_weeks = []
        for i in range(4, 0, -1):
            ws = this_week_start - _timedelta(weeks=i)
            we = ws + _timedelta(days=6)
            vol = _get_weekly_volume(str(user.id), ws, we)
            prior_weeks.append({
                "week_start": ws.isoformat(),
                "actual_tss": vol["total_tss"],
                "deload": is_deload_cycle_week(
                    1 - i,
                    deload_enabled=rules["deload_enabled"],
                    deload_start_week=rules["deload_start_week"],
                ),
            })

        return JSONResponse({
            "week_start": query_week_start.isoformat(),
            "target_tss": target_tss,
            "baseline_tss": baseline_tss,
            "baseline_logged_tss": baseline_logged_tss,
            # See docs/calculations/load-plan.md "Baseline cap" — target_tss
            # above already reflects the capped baseline when the seed
            # exceeded the ACWR band; these surface that on the
            # Baseline×Ramp=Target chain instead of leaving it silent.
            "capped_baseline_tss": result["baseline"],
            "baseline_capped": result["baseline_capped"],
            "baseline_planned_tss": baseline_planned_tss,
            "prior_4_weeks_actual": prior_weeks,
            "ramp_rate": rules["ramp_rate"],
            # Deload week: the ramp formula gets a further cut BEFORE the
            # ceiling clamp — the Baseline×Ramp=Target chain must show it or
            # the target looks broken next to a plain "5%/wk" ramp cell.
            "deload": bool(target_week["deload"]) if target_week else False,
            "deload_cut": DELOAD_CUT_FRACTION,
            "acwr_ceiling": acwr_ceiling,
            "acwr": acwr_ratio,
            "trailing_28d_avg": trailing_28d_avg,
            "logged_tss": logged_tss,
            "planned_tss": planned_tss,
            "projected_tss": projected_tss,
            "clamped": clamped,
            "state": state,
            # Deterministic verdict — see backend/services/training_verdict.py.
            "verdict": verdict["verdict"],
            "verdict_reason": verdict["reason"],
            "weeks_to_converge": verdict["weeks_to_converge"],
            "converge_date": verdict["converge_date"],
            "week_phase": target_week.get("phase") if target_week else None,
            "week_deload": bool(target_week.get("deload")) if target_week else False,
        })


def _resp_json_or_none(resp):
    """Decode a FastAPI JSONResponse body; 204 / empty → None.

    Dict/list passthrough supports unit tests that stub handlers with plain
    payloads (and any future in-process callers that skip JSONResponse).
    """
    if resp is None:
        return None
    if isinstance(resp, (dict, list)):
        return resp
    if getattr(resp, "status_code", 200) == 204:
        return None
    try:
        return _json.loads(resp.body)
    except Exception:
        return None


@app.get("/api/plan/week-bundle")
@_query_logged("/api/plan/week-bundle")
def get_plan_week_bundle(
    week_start: Optional[str] = Query(default=None),
    include_load_plan: bool = Query(default=False),
    user: User = Depends(resolve_user),
):
    """One Plan-tab week boot: sessions + next-up + week-load (+ optional load-plan).

    Reuses the existing handlers in-process (same shapes) so the Plan FE can
    collapse four round-trips into one without rewriting renderers.
    """
    from backend.utils.time import today_bangkok

    today = today_bangkok()
    if week_start is not None:
        try:
            parsed = _date.fromisoformat(week_start)
        except ValueError:
            raise HTTPException(status_code=422, detail="week_start must be YYYY-MM-DD")
        ws = parsed - _timedelta(days=parsed.weekday())
    else:
        ws = today - _timedelta(days=today.weekday())
    we = ws + _timedelta(days=6)
    next_to = today + _timedelta(days=20)

    sessions = _resp_json_or_none(
        get_planned_sessions(from_date=ws.isoformat(), to_date=we.isoformat(), user=user)
    ) or {"from": ws.isoformat(), "to": we.isoformat(), "days": []}
    next_up = _resp_json_or_none(
        get_planned_sessions(from_date=today.isoformat(), to_date=next_to.isoformat(), user=user)
    ) or {"from": today.isoformat(), "to": next_to.isoformat(), "days": []}
    week_load = _resp_json_or_none(get_plan_week_load(week_start=ws.isoformat(), user=user))
    load_plan = None
    if include_load_plan:
        load_plan = _resp_json_or_none(get_plan_load_plan(user=user))

    return JSONResponse({
        "week_start": ws.isoformat(),
        "sessions": sessions,
        "next_up": next_up,
        "week_load": week_load,
        "load_plan": load_plan,
    })


@app.get("/api/plan/computed")
def get_plan_computed(user: User = Depends(resolve_user)):
    """Single Plan-tab data call, backed by a plan-level cache.

    Returns the stored bundle whenever one exists (``cached: true`` when the
    signature still matches, ``cached: false`` when it is stale). A post-sync
    signature bump does **not** recompute on GET — the worker precompute job
    and POST /api/plan/recompute are the write path.
    """
    with Session(engine) as session:
        plan = _resolve_or_create_plan(session, user.id)
        sig = _plan_signature(session, user.id, plan)
        if plan.computed_cache:
            bundle = dict(plan.computed_cache)
            bundle["cached"] = plan.computed_signature == sig
            return JSONResponse(bundle)

    bundle = _compute_plan_bundle(user)
    with Session(engine) as session:
        plan = _resolve_or_create_plan(session, user.id)
        plan.computed_cache = bundle
        plan.computed_signature = _plan_signature(session, user.id, plan)
        session.commit()
    out = dict(bundle)
    out["cached"] = False
    return JSONResponse(out)


@app.post("/api/plan/recompute")
def post_plan_recompute(user: User = Depends(resolve_user)):
    """Force a fresh Plan-tab bundle compute, store it, and return it."""
    bundle = _compute_plan_bundle(user)
    with Session(engine) as session:
        plan = _resolve_or_create_plan(session, user.id)
        plan.computed_cache = bundle
        plan.computed_signature = _plan_signature(session, user.id, plan)
        session.commit()
    out = dict(bundle)
    out["cached"] = False
    return JSONResponse(out)


# ── Projection screen endpoint ────────────────────────────────────────────────

@app.get("/api/projection")
def get_projection(user: User = Depends(resolve_user)):
    """Return aggregated projection data for the projection screen (issue #1114).

    Combines:
    - Form curve (historical TSB) and projected form toward the A-race
    - Race markers for A, B, and C priority races, with recalibrates_here
      flag on the earliest upcoming B-race
    - Endurance and Speed scores from the running performance module

    Returns:
        200 with projection dict.
        401 for unauthenticated requests (via resolve_user).
    """
    from backend.services.running_performance import compute_endurance_score, compute_speed_score
    from backend.services.zone_constants import make_zone_constants
    from backend.services.lap_classify import classify_laps

    today = _today_bkk()
    warmup_start = today - _timedelta(days=180)

    with Session(engine) as db:
        # Load all user races, sorted by date
        races = (
            db.query(Race)
            .filter(Race.user_id == user.id, Race.race_type == "race")
            .order_by(Race.race_date)
            .all()
        )

        # Build race markers for A, B, C priority races
        race_markers = []
        a_race = None
        b_race_recalibration_date = None

        for race in races:
            marker = {
                "id": str(race.id),
                "date": str(race.race_date),
                "priority": race.priority,
                "name": race.name,
                "distance_km": float(race.distance_km),
                "recalibrates_here": False,
            }
            race_markers.append(marker)

            if race.priority == "A" and a_race is None:
                a_race = race
            # The earliest upcoming B-race is the recalibration anchor
            if (race.priority == "B" and b_race_recalibration_date is None
                    and race.race_date >= today):
                b_race_recalibration_date = str(race.race_date)
                marker["recalibrates_here"] = True

        # Compute form curve from training load history
        tss_series = daily_tss_series(str(user.id), warmup_start, today)
        _ctl_days, _atl_days = resolve_user_ewma_days(str(user.id))
        load_curves = compute_load_curves(tss_series, ctl_days=_ctl_days, atl_days=_atl_days)

        buried_ceiling = _rdns_cfg_float(_RDNS_CFG_BURIED_CEILING, FORM_BURIED_CEILING)
        fresh_floor = _rdns_cfg_float(_RDNS_CFG_FRESH_FLOOR, FORM_FRESH_FLOOR)
        min_history_weeks = _rdns_cfg_int(_RDNS_CFG_MIN_HISTORY_WEEKS, 8)

        form_curve = [
            {
                "date": row["date"].isoformat(),
                "form": row["tsb"],
                "zone": _rdns_classify_zone(row["tsb"], buried_ceiling, fresh_floor),
            }
            for row in load_curves
        ]

        # Determine building_baseline
        history_window_start = today - _timedelta(days=min_history_weeks * 7)
        workout_days_in_window = sum(
            1 for d, tss in tss_series
            if tss > 0 and d >= history_window_start
        )
        required_workout_days = min_history_weeks * _RDNS_MIN_WORKOUT_DAYS_PER_WEEK
        building_baseline = workout_days_in_window < required_workout_days

        # Projected form toward A-race
        projected_form = None
        if not building_baseline and a_race is not None:
            last_row = load_curves[-1]
            fitness_state = {
                "ctl": last_row["ctl"],
                "atl": last_row["atl"],
                "date": last_row["date"],
            }
            proj = project_form(fitness_state, 0.0, a_race.race_date)
            if not proj["reason"]:
                projected_form = {
                    day["date"].isoformat(): day["form"]
                    for day in proj["days"]
                }

        # Load endurance and speed scores
        endurance_score = None
        speed_score = None
        score_state = "building_baseline"

        try:
            prefs_row = (
                db.query(UserPreferences)
                .filter(UserPreferences.user_id == user.id)
                .first()
            )
            if prefs_row is None:
                score_state = "needs_thresholds"
            else:
                preferences = {
                    "ftp_w": prefs_row.ftp_w,
                    "threshold_hr": prefs_row.threshold_hr,
                    "threshold_pace_seconds_per_km": prefs_row.threshold_pace_seconds_per_km,
                    "aerobic_decoupling_threshold": getattr(prefs_row, "aerobic_decoupling_threshold", None),
                    "duration_curve_bests": None,
                }
                if _check_needs_thresholds(preferences):
                    score_state = "needs_thresholds"
                else:
                    curve_data = _get_athlete_duration_curve(user.id, db)
                    preferences["duration_curve_bests"] = curve_data or {}

                    zone_constants = make_zone_constants(preferences)

                    # Same #1578 bound as get_athlete_performance — uncapped
                    # run+N+1-splits here OOMs the 512MB web dyno on plan-bundle
                    # cold miss (get_projection is called from _compute_plan_bundle).
                    _history_cutoff = _datetime.now(_timezone.utc).date() - _timedelta(
                        days=_RUN_HISTORY_CAP_DAYS
                    )
                    run_workouts = (
                        db.query(Workout)
                        .filter(
                            Workout.user_id == user.id,
                            Workout.workout_type == "run",
                            Workout.workout_date >= _history_cutoff,
                        )
                        .order_by(Workout.workout_date.asc(), Workout.start_time.asc().nulls_last())
                        .all()
                    )
                    _proj_run_ids = [w.id for w in run_workouts]
                    _pdc_map_proj = _planned_duration_map(db, _proj_run_ids)
                    _splits_by_wk = _splits_by_workout_map(db, _proj_run_ids)

                    runs = []
                    for workout in run_workouts:
                        splits = _splits_by_wk.get(workout.id, [])
                        classifications = classify_laps(splits, preferences)
                        laps = []
                        for split, cls in zip(splits, classifications):
                            laps.append({
                                "band": cls.get("band"),
                                "avg_power": split.avg_power,
                                "avg_hr": split.avg_hr,
                                "duration_seconds": split.duration_seconds,
                                "distance_km": split.distance_km,
                                "avg_pace_seconds_per_km": split.avg_pace_seconds_per_km,
                            })
                        runs.append({
                            "workout_date": str(workout.workout_date),
                            "distance_km": float(workout.distance_km) if workout.distance_km else None,
                            "duration_seconds": workout.duration_seconds,
                            "avg_hr": workout.avg_hr,
                            "laps": laps,
                            "planned_duration_seconds": _pdc_map_proj.get(workout.id),
                        })

                    from backend.services.body_modifier import get_body_modifier_for_user as _get_bm_proj
                    _bm_proj = _get_bm_proj(user.id)
                    endurance_result = compute_endurance_score(runs, preferences, zone_constants, body_modifier=_bm_proj)
                    speed_result = compute_speed_score(runs, preferences, zone_constants, body_modifier=_bm_proj)

                    if isinstance(endurance_result, dict):
                        endurance_score = endurance_result.get("score")
                    if isinstance(speed_result, dict):
                        speed_score = speed_result.get("score")

                    score_state = _determine_performance_top_level_state(
                        endurance_result, speed_result
                    )
        except Exception:
            score_state = "error"

        # ── Economy contribution (issue #1150) ────────────────────────────────
        # Query strength and plyo sessions within the lag window and compute the
        # lagged economy ceiling bonus so we can surface it in the UI.
        economy_contribution = 0.0
        try:
            lag_start = today - _timedelta(days=_LAG_WINDOW_DAYS)
            strength_rows = (
                db.query(StrengthSession)
                .filter(
                    StrengthSession.user_id == user.id,
                    StrengthSession.session_date >= lag_start,
                    StrengthSession.session_date <= today,
                )
                .all()
            )
            plyo_rows = (
                db.query(PlyoSession)
                .filter(
                    PlyoSession.user_id == user.id,
                    PlyoSession.session_date >= lag_start,
                    PlyoSession.session_date <= today,
                )
                .all()
            )

            # Aggregate load and contacts per day
            from collections import defaultdict as _defaultdict
            day_strength: dict = _defaultdict(float)
            day_plyo: dict = _defaultdict(float)

            for s in strength_rows:
                sets = s.sets or 0
                reps = s.reps or 0
                load = float(s.load or 0)
                load_unit = s.load_unit or "kg"
                load_kg = load * 0.453592 if load_unit == "lbs" else load
                if sets > 0 and reps > 0 and load_kg > 0:
                    day_strength[s.session_date] += sets * reps * load_kg
                elif (s.session_rpe or 0) > 0 and (s.duration_minutes or 0) > 0:
                    # RPE-based fallback: scale to same order as volume-load
                    day_strength[s.session_date] += (s.session_rpe or 0) * (s.duration_minutes or 0) * 10.0

            for p in plyo_rows:
                day_plyo[p.session_date] += float(p.foot_contacts)

            # Current CTL as fitness proxy; default 50 if no history yet
            current_ctl = load_curves[-1]["ctl"] if load_curves else 50.0
            default_speed_kmh = 10.0  # representative easy-run speed for weighting

            all_session_dates = set(day_strength.keys()) | set(day_plyo.keys())
            stimulus_history = []
            for d in sorted(all_session_dates):
                sl = day_strength.get(d, 0.0)
                pc = day_plyo.get(d, 0.0)
                stim = _compute_economy_stimulus(sl, pc, default_speed_kmh, current_ctl)
                if stim > 0.0:
                    stimulus_history.append((d, stim))

            economy_contribution = round(_compute_ceiling_bonus(stimulus_history, today), 2)
        except Exception:
            economy_contribution = 0.0

    from backend.services.formula_versions import PROJECTION_VERSION
    return JSONResponse({
        "building_baseline": building_baseline,
        "form_curve": form_curve,
        "projected_form": projected_form,
        "race_markers": race_markers,
        "b_race_recalibration_date": b_race_recalibration_date,
        "endurance_score": endurance_score,
        "speed_score": speed_score,
        "score_state": score_state,
        "economy_contribution": economy_contribution,
        "lag_peak_days": _LAG_PEAK_DAYS,
        "lag_window_days": _LAG_WINDOW_DAYS,
        "formula_version": PROJECTION_VERSION,
    })


# ── Monthly summary with supercompensation detection (issue #1056) ────────────

_MONTHLY_SUMMARY_SAFE_LEAN_DOWN_KEY = "monthly_summary.safe_lean_down_pct_per_week"
_MONTHLY_SUMMARY_FORM_RECOVERY_THRESHOLD = 0.0
_MONTHLY_SUMMARY_SCORE_DELTA_THRESHOLD = 0.05


def _monthly_score_delta(workouts: list) -> tuple:
    """Compute endurance and speed score changes from per-workout signals.

    Compares the average signal from the first half of the workout list
    against the second half.  Returns (endurance_change, speed_change) as
    floats, or (None, None) when insufficient data.
    """
    signals_with_data = [
        (w.endurance_signal, w.speed_signal)
        for w in workouts
        if w.endurance_signal is not None or w.speed_signal is not None
    ]
    if len(signals_with_data) < 2:
        return None, None

    mid = len(signals_with_data) // 2
    first_half = signals_with_data[:mid]
    second_half = signals_with_data[mid:]

    def _avg(items, idx):
        vals = [x[idx] for x in items if x[idx] is not None]
        return sum(vals) / len(vals) if vals else None

    e_start = _avg(first_half, 0)
    e_end = _avg(second_half, 0)
    s_start = _avg(first_half, 1)
    s_end = _avg(second_half, 1)

    e_delta = round(e_end - e_start, 3) if (e_start is not None and e_end is not None) else None
    s_delta = round(s_end - s_start, 3) if (s_start is not None and s_end is not None) else None
    return e_delta, s_delta


def _compute_supercompensation_state(
    endurance_delta,
    speed_delta,
    form_recovered: bool,
    threshold: float = _MONTHLY_SUMMARY_SCORE_DELTA_THRESHOLD,
) -> str:
    """Classify the athlete's adaptive state for the month.

    Logic:
    - "working"  — at least one score rose (> threshold) AND form recovered
    - "digging"  — scores flat or down AND form NOT recovered
    - "flat"     — everything else (scores flat with form recovered, or mixed)
    """
    scores_rose = (
        (endurance_delta is not None and endurance_delta > threshold)
        or (speed_delta is not None and speed_delta > threshold)
    )
    if scores_rose and form_recovered:
        return "working"
    if not form_recovered:
        return "digging"
    return "flat"


def _compute_call_to_action(
    supercompensation_state: str,
    weight_rate_pct_per_week,
    safe_lean_down_rate: float,
) -> str:
    """Return a single short imperative call-to-action string."""
    if (
        weight_rate_pct_per_week is not None
        and abs(weight_rate_pct_per_week) > safe_lean_down_rate
        and weight_rate_pct_per_week < 0
    ):
        return "Ease the deficit and hold load"

    if supercompensation_state == "working":
        return "Advance plyo to single-leg phase"
    if supercompensation_state == "digging":
        return "Reduce volume and prioritize sleep"
    return "Maintain load and monitor recovery"


@app.get("/api/athletes/{athlete_id}/summary/monthly")
def get_athlete_monthly_summary(
    athlete_id: str,
    current_user: User = Depends(resolve_user),
    month: Optional[str] = Query(default=None),
):
    """Return a monthly training summary with supercompensation detection (issue #1056).

    Query params:
        month: YYYY-MM string selecting the target month (default: current month).

    Returns a flat JSON object with exactly 14 keys.
    Returns HTTP 424 when no training sessions found for the requested month.
    """
    import calendar as _calendar

    try:
        uid = _uuid.UUID(athlete_id)
    except (ValueError, AttributeError):
        raise HTTPException(status_code=400, detail=f"invalid athlete_id: {athlete_id!r}")

    if uid != current_user.id:
        raise HTTPException(status_code=403, detail="Forbidden")

    # ── Resolve month boundaries ───────────────────────────────────────────────
    if month is not None:
        try:
            parsed = _date.fromisoformat(f"{month}-01")
        except ValueError:
            raise HTTPException(
                status_code=422,
                detail=f"month must be in YYYY-MM format, got {month!r}",
            )
        month_start = parsed
    else:
        _bkk = ZoneInfo("Asia/Bangkok")
        today_bkk = _datetime.now(_bkk).date()
        month_start = today_bkk.replace(day=1)

    last_day = _calendar.monthrange(month_start.year, month_start.month)[1]
    month_end = month_start.replace(day=last_day)

    # ── Fetch workouts, weight entries, and races ──────────────────────────────
    with Session(engine) as session:
        athlete = session.get(User, uid)
        if athlete is None:
            raise HTTPException(status_code=404, detail="Athlete not found")

        _mkey = "monthly:" + month_start.isoformat()
        _msig = _summary_signature(session, uid)
        _mcached = _summary_cache_get(uid, _mkey, _msig)
        if _mcached is not None:
            return JSONResponse(_mcached)
        _mstale = _summary_cache_get_latest(uid, _mkey)
        if _mstale is not None:
            return JSONResponse(_mstale)

        workouts = (
            session.query(Workout)
            .filter(
                Workout.user_id == uid,
                Workout.workout_date >= month_start,
                Workout.workout_date <= month_end,
            )
            .order_by(Workout.workout_date)
            .all()
        )

        weight_entries = (
            session.query(WeightEntry)
            .filter(
                WeightEntry.user_id == uid,
                WeightEntry.entry_date >= month_start,
                WeightEntry.entry_date <= month_end,
            )
            .order_by(WeightEntry.entry_date)
            .all()
        )

        # Only retrieve checkpoint-type races for next_checkpoint
        races = (
            session.query(Race)
            .filter(
                Race.user_id == uid,
                Race.race_type == "checkpoint",
                Race.race_date > _today_bkk(),
            )
            .order_by(Race.race_date)
            .all()
        )

    # ── Guard — 424 when no training sessions for this month ──────────────────
    if not workouts:
        raise HTTPException(
            status_code=424,
            detail=f"No training sessions found for {month_start.strftime('%B %Y')}.",
        )

    # ── Training aggregate fields ─────────────────────────────────────────────
    session_count = len(workouts)

    def _safe_sum(items, attr):
        vals = []
        for item in items:
            v = getattr(item, attr, None)
            if v is not None:
                try:
                    vals.append(float(v))
                except (TypeError, ValueError):
                    pass
        return round(sum(vals), 3) if vals else 0.0

    distance_km = _safe_sum(workouts, "distance_km")
    total_tss = _safe_sum(workouts, "tss")
    duration_seconds = _safe_sum(workouts, "duration_seconds")

    # ── Score change (endurance / speed signals) ───────────────────────────────
    endurance_score_change, speed_score_change = _monthly_score_delta(workouts)

    # ── Weight metrics ─────────────────────────────────────────────────────────
    weight_change_kg = None
    weight_rate_percent_per_week = None

    if len(weight_entries) >= 2:
        first_w = float(weight_entries[0].weight_kg)
        last_w = float(weight_entries[-1].weight_kg)
        weight_change_kg = round(last_w - first_w, 3)

        span_days = (weight_entries[-1].entry_date - weight_entries[0].entry_date).days
        if span_days > 0 and first_w > 0:
            weeks = span_days / 7.0
            rate_pct = (weight_change_kg / first_w) * 100.0 / weeks
            weight_rate_percent_per_week = round(rate_pct, 3)

    # ── Fitness / form metrics (CTL/ATL/TSB) ──────────────────────────────────
    # Single source of truth: get_snapshot_series() (training_load.py) —
    # same snapshot-backed path every other CTL/ATL/TSB consumer reads.
    month_entries = get_snapshot_series(str(uid), month_start, month_end)

    if month_entries:
        ctl_at_start = month_entries[0]["ctl"]
        ctl_at_end = month_entries[-1]["ctl"]
        tsb_at_end = month_entries[-1]["tsb"]
    else:
        ctl_at_start = 0.0
        ctl_at_end = 0.0
        tsb_at_end = 0.0

    fitness_ctl_change = round(ctl_at_end - ctl_at_start, 2)
    form_recovered = tsb_at_end >= _MONTHLY_SUMMARY_FORM_RECOVERY_THRESHOLD

    # ── Supercompensation state ────────────────────────────────────────────────
    supercompensation_state = _compute_supercompensation_state(
        endurance_score_change, speed_score_change, form_recovered
    )

    # ── Call to action ─────────────────────────────────────────────────────────
    raw_safe_rate = _get_app_config(_MONTHLY_SUMMARY_SAFE_LEAN_DOWN_KEY, "1.0")
    try:
        safe_lean_down_rate = float(raw_safe_rate)
    except (TypeError, ValueError):
        safe_lean_down_rate = 1.0

    call_to_action = _compute_call_to_action(
        supercompensation_state, weight_rate_percent_per_week, safe_lean_down_rate
    )

    # ── Next checkpoint ────────────────────────────────────────────────────────
    next_checkpoint = None
    today = _today_bkk()
    upcoming = [r for r in races if r.race_date > today and r.race_type == "checkpoint"]
    if upcoming:
        nearest = min(upcoming, key=lambda r: r.race_date)
        next_checkpoint = {
            "name": nearest.name,
            "date": nearest.race_date.isoformat(),
        }

    guardrail = get_guardrail_result(uid)

    _mpayload = {
        "month_start": month_start.isoformat(),
        "month_end": month_end.isoformat(),
        "distance_km": distance_km,
        "total_tss": total_tss,
        "session_count": session_count,
        "duration_seconds": duration_seconds,
        "endurance_score_change": endurance_score_change,
        "speed_score_change": speed_score_change,
        "weight_change_kg": weight_change_kg,
        "weight_rate_percent_per_week": weight_rate_percent_per_week,
        "fitness_ctl_change": fitness_ctl_change,
        "form_recovered": form_recovered,
        "supercompensation_state": supercompensation_state,
        "call_to_action": call_to_action,
        "next_checkpoint": next_checkpoint,
        "guardrail_state": guardrail["guardrail_state"],
        "guardrail_message": guardrail["guardrail_message"],
    }
    _summary_cache_put(uid, _mkey, _msig, _mpayload)
    return JSONResponse(_mpayload)


# ── Session exercise JSON (revamp P2-1) ───────────────────────────────────────


class ValidateExercisesBody(BaseModel):
    text: Optional[str] = None
    exercises: Optional[list] = None


@app.post("/api/sessions/validate-exercises")
def post_validate_exercises(body: ValidateExercisesBody, user: User = Depends(resolve_user)):
    from backend.services.session_exercises import validate_session_exercises

    with Session(engine) as session:
        payload = validate_session_exercises(
            session,
            text=body.text,
            exercises=body.exercises,
        )
    return JSONResponse(payload)


class ValidateSessionBody(BaseModel):
    session: Optional[dict] = None
    text: Optional[str] = None


@app.post("/api/sessions/validate")
def post_validate_session(body: ValidateSessionBody, user: User = Depends(resolve_user)):
    """Validate a schema_version 2 session; derive duration and TSS."""
    import json as _json
    from backend.services.session_schema import validate_and_derive
    from backend.services.tss import get_user_thresholds

    payload = body.session
    if payload is None and body.text is not None:
        try:
            payload = _json.loads(body.text)
        except ValueError as e:
            return JSONResponse({"ok": False, "errors": [
                {"path": "", "line": getattr(e, "lineno", 1), "message": f"invalid JSON: {e.msg}"}]})
    if payload is None:
        raise HTTPException(status_code=422, detail="session or text is required")
    with Session(engine) as session:
        ftp, _hr, tpace = get_user_thresholds(user.id, session)
    return JSONResponse(validate_and_derive(
        payload, threshold_pace_s_per_km=tpace, ftp_w=ftp))


class SessionDryRunBody(BaseModel):
    workout_id: Optional[str] = None
    workout_date: Optional[str] = None
    duration_seconds: Optional[int] = None
    session_effort: Optional[int] = None
    strength_tss_method: Optional[str] = None
    text: Optional[str] = None
    exercises: Optional[list] = None


@app.post("/api/sessions/dry-run")
def post_session_dry_run(body: SessionDryRunBody, user: User = Depends(resolve_user)):
    from backend.services.session_strength_save import dry_run_strength_session
    from datetime import date as _date

    wid = None
    if body.workout_id:
        try:
            wid = _uuid.UUID(body.workout_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid workout_id")
    wdate = _today_bangkok()
    if body.workout_date:
        try:
            wdate = _date.fromisoformat(body.workout_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="workout_date must be YYYY-MM-DD")
    with Session(engine) as session:
        if wid:
            w = session.get(Workout, wid)
            if w is None or w.user_id != user.id:
                raise HTTPException(status_code=404, detail="Workout not found")
            wdate = w.workout_date
        payload = dry_run_strength_session(
            session,
            user.id,
            workout_id=wid,
            workout_date=wdate,
            duration_seconds=body.duration_seconds,
            session_effort=body.session_effort,
            strength_tss_method=body.strength_tss_method,
            exercises=body.exercises or [],
            source_text=body.text,
        )
    if not payload.get("valid"):
        raise HTTPException(status_code=422, detail=payload)
    return JSONResponse(payload)


@app.get("/api/exercises/library")
def get_exercises_library(request: Request, user: User = Depends(resolve_user)):
    """Full light pool listing (new endpoint; library-search stays for typeahead). ETag + memory cache."""
    _ = user
    from backend.services.revamp_planned_editor import exercise_library

    with Session(engine) as session:
        rows, etag = exercise_library(session)
    hdr = {"ETag": etag, "Cache-Control": "private, max-age=0, must-revalidate"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=hdr)
    return JSONResponse(rows, headers=hdr)


@app.get("/api/exercises/library-search")
def get_exercises_library_search(q: str = "", user: User = Depends(resolve_user)):
    _ = user
    term = (q or "").strip().lower()
    with Session(engine) as session:
        qry = session.query(PlanExercise).filter(PlanExercise.active.is_(True))
        if term:
            qry = qry.filter(PlanExercise.name.ilike(f"%{term}%"))
        rows = qry.order_by(PlanExercise.name).limit(25).all()
    return JSONResponse(
        [
            {
                "id": str(r.id),
                "name": r.name,
                "tss_weight": float(r.tss_weight),
                "default_block": r.default_block,
            }
            for r in rows
        ]
    )


@app.get("/api/workouts/{workout_id}/session-versions")
def get_workout_session_versions(workout_id: str, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(workout_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid workout_id")
    from backend.services.session_versions import list_versions

    with Session(engine) as session:
        w = session.get(Workout, wid)
        if w is None or w.user_id != user.id:
            raise HTTPException(status_code=404, detail="Workout not found")
        versions = list_versions(session, wid)
    return JSONResponse({"versions": versions})


@app.get("/api/admin/pending-exercises")
def get_admin_pending_exercises(user: User = Depends(require_user_admin)):
    from backend.services.pending_exercises import list_pending

    with Session(engine) as session:
        rows = list_pending(session)
    return JSONResponse({"pending": rows})


class PendingRemapBody(BaseModel):
    library_id: str


@app.post("/api/admin/pending-exercises/{pending_id}/remap")
def post_pending_remap(pending_id: str, body: PendingRemapBody, user: User = Depends(require_user_admin)):
    _ = user
    from backend.services.pending_exercises import remap_custom

    try:
        pid = _uuid.UUID(pending_id)
        lib_id = _uuid.UUID(body.library_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid id")
    with Session(engine) as session:
        row = session.get(PendingExercise, pid)
        if row is None:
            raise HTTPException(status_code=404, detail="Pending exercise not found")
        try:
            stats = remap_custom(session, name=row.display_name, library_id=lib_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        session.commit()
    return JSONResponse(stats)


# ── Session consult prompt (race debrief clipboard) ───────────────────────────


@app.get("/api/sessions/{session_id}/consult-prompt")
def get_session_consult_prompt(session_id: str, user: User = Depends(resolve_user)):
    try:
        wid = _uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid session_id")
    from backend.services.session_consult import build_session_consult

    with Session(engine) as session:
        w = session.get(Workout, wid)
        if w is None or w.user_id != user.id:
            raise HTTPException(status_code=404, detail="Session not found")
        result = build_session_consult(wid, user_id=user.id, db=session)
    return JSONResponse(
        {
            "kind": result.kind,
            "prompt": result.prompt,
            "chars": result.chars,
            "missing": result.missing,
            "notes": result.notes,
        }
    )


# ── Intensity Distribution ───────────────────────────────────────────────────

_LOW_BANDS = {"easy", "steady"}
_MODERATE_BANDS = {"tempo"}
_HIGH_BANDS = {"threshold", "hard"}


@app.get("/api/sessions/{session_id}/intensity-distribution")
def get_session_intensity_distribution(session_id: str, user: User = Depends(resolve_user)):
    """Return per-session intensity distribution and polarized-training verdict.

    Path parameter:
        session_id: UUID of the workout/session.

    Response fields:
        session_id           str       — echoed back
        low                  float|null — % of classified session time in low intensity (easy + steady)
        moderate             float|null — % of classified session time in moderate intensity (tempo)
        high                 float|null — % of classified session time in high intensity (threshold + hard)
        polarized_check      str       — "pass" | "borderline" | "fail" | "insufficient_data"
        lap_count            int       — total number of laps/splits
        classified_lap_count int       — laps with a resolved intensity band
    """
    try:
        wid = _uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid session_id")

    with Session(engine) as db:
        workout = db.get(Workout, wid)
        if workout is None or workout.user_id != user.id:
            raise HTTPException(status_code=404, detail="Session not found")

        splits = (
            db.query(WorkoutSplit)
            .filter(WorkoutSplit.workout_id == wid)
            .order_by(WorkoutSplit.split_index)
            .all()
        )
        prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user.id).first()
        prefs_dict = {
            "ftp_w": prefs.ftp_w if prefs is not None else None,
            "threshold_hr": prefs.threshold_hr if prefs is not None else None,
            "threshold_pace_seconds_per_km": (
                prefs.threshold_pace_seconds_per_km if prefs is not None else None
            ),
        }

        zones = _agg_zones(splits, prefs_dict)
        low_pct = zones["low_pct"]
        moderate_pct = zones["moderate_pct"]
        high_pct = zones["high_pct"]
        polarized_check = _compute_polarized_check(low_pct, moderate_pct, high_pct)
        classified_count = sum(1 for s in splits if s.intensity_band is not None)

        return JSONResponse({
            "session_id": session_id,
            "low": low_pct,
            "moderate": moderate_pct,
            "high": high_pct,
            "polarized_check": polarized_check,
            "lap_count": len(splits),
            "classified_lap_count": classified_count,
        })


@app.get("/api/intensity-distribution/rolling")
def get_rolling_intensity_distribution(
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    user: User = Depends(resolve_user),
):
    """Return intensity distribution aggregated across workouts in a date window.

    Query parameters:
        from  str|null — window start date YYYY-MM-DD (default: 28 days ago)
        to    str|null — window end date YYYY-MM-DD (default: today)

    Response fields:
        from            str       — actual start date used
        to              str       — actual end date used
        low             float|null — aggregate % of classified time in low intensity
        moderate        float|null — aggregate % of classified time in moderate intensity
        high            float|null — aggregate % of classified time in high intensity
        polarized_check str       — "pass" | "borderline" | "fail" | "insufficient_data"
        session_count   int       — number of workouts in the date range
    """
    from datetime import date as _date_cls, timedelta as _timedelta_cls
    today = _today_bkk()

    if from_date is None:
        start = today - _timedelta_cls(days=27)
    else:
        try:
            start = _date_cls.fromisoformat(from_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'from' date; use YYYY-MM-DD")

    if to_date is None:
        end = today
    else:
        try:
            end = _date_cls.fromisoformat(to_date)
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid 'to' date; use YYYY-MM-DD")

    if start > end:
        raise HTTPException(status_code=422, detail="'from' date must not be after 'to' date")

    with Session(engine) as db:
        workouts = (
            db.query(Workout)
            .filter(Workout.user_id == user.id)
            .filter(Workout.workout_date >= start)
            .filter(Workout.workout_date <= end)
            .all()
        )
        prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user.id).first()
        prefs_dict = {
            "ftp_w": prefs.ftp_w if prefs is not None else None,
            "threshold_hr": prefs.threshold_hr if prefs is not None else None,
            "threshold_pace_seconds_per_km": (
                prefs.threshold_pace_seconds_per_km if prefs is not None else None
            ),
        }

        total_low_s = 0.0
        total_mod_s = 0.0
        total_high_s = 0.0

        for workout in workouts:
            splits = (
                db.query(WorkoutSplit)
                .filter(WorkoutSplit.workout_id == workout.id)
                .all()
            )
            classifications = _classify_laps(splits, prefs_dict)
            for lap, cls in zip(splits, classifications):
                band = cls.get("band")
                if band is None:
                    continue
                dur = lap.duration_seconds or 0
                if band in _LOW_BANDS:
                    total_low_s += dur
                elif band in _MODERATE_BANDS:
                    total_mod_s += dur
                elif band in _HIGH_BANDS:
                    total_high_s += dur

        total_s = total_low_s + total_mod_s + total_high_s
        if total_s > 0:
            agg_low = round(total_low_s / total_s * 100, 2)
            agg_moderate = round(total_mod_s / total_s * 100, 2)
            agg_high = round(total_high_s / total_s * 100, 2)
        else:
            agg_low = agg_moderate = agg_high = None

        polarized_check = _compute_polarized_check(agg_low, agg_moderate, agg_high)

        return JSONResponse({
            "from": start.isoformat(),
            "to": end.isoformat(),
            "low": agg_low,
            "moderate": agg_moderate,
            "high": agg_high,
            "polarized_check": polarized_check,
            "session_count": len(workouts),
        })


# ── Sleep sync scheduler ──────────────────────────────────────────────────────

def _sleep_sync_scheduler_loop() -> None:
    """Background daemon thread: run Drive sleep sync for all users every hour."""
    import logging as _sched_log
    from backend.services import drive_sleep_sync as _dss

    _log = _sched_log.getLogger("backend.sleep_sync_scheduler")
    _log.info("Sleep sync scheduler started (interval=%ds)", _dss.SLEEP_SYNC_INTERVAL_SECONDS)

    while True:
        time.sleep(_dss.SLEEP_SYNC_INTERVAL_SECONDS)
        try:
            _dss.run_scheduled_sleep_sync()
        except Exception as exc:
            _log.error("Sleep sync scheduler: unhandled error: %s", exc, exc_info=True)


_sleep_sync_thread = _threading.Thread(
    target=_sleep_sync_scheduler_loop,
    daemon=True,
    name="sleep-sync-scheduler",
)
_sleep_sync_thread.start()


# ── Banister refit scheduler ─────────────────────────────────────────────────

_BANISTER_REFIT_INTERVAL_SECONDS: int = 7 * 24 * 3600  # weekly


def _banister_refit_scheduler_loop() -> None:
    """Background daemon: weekly Banister parameter refit for all users."""
    import logging as _br_log
    from sqlalchemy.orm import Session as _OrmSession
    from backend.db import engine as _br_engine
    from backend.models import User as _User
    from backend.services.banister_pipeline import run_banister_refit_pipeline

    _log = _br_log.getLogger("backend.banister_refit_scheduler")
    _log.info(
        "Banister refit scheduler started (interval=%ds)",
        _BANISTER_REFIT_INTERVAL_SECONDS,
    )

    while True:
        time.sleep(_BANISTER_REFIT_INTERVAL_SECONDS)
        try:
            with _OrmSession(_br_engine) as _sess:
                _user_ids = [
                    str(r.id)
                    for r in _sess.query(_User.id)
                    .filter(_User.is_active.is_(True))
                    .all()
                ]
            _log.info(
                "banister_refit_scheduler: starting batch for %d user(s)",
                len(_user_ids)
            )
            results = run_banister_refit_pipeline(_user_ids)
            ok_count = sum(1 for v in results.values() if v == "ok")
            skip_count = len(results) - ok_count
            _log.info(
                "banister_refit_scheduler: batch complete — %d ok, %d skipped",
                ok_count,
                skip_count,
            )
        except Exception as exc:
            _log.error(
                "banister_refit_scheduler: unhandled error: %s",
                exc, exc_info=True
            )


if os.environ.get("BANISTER_REFIT_ENABLED", "1") != "0":
    _banister_refit_thread = _threading.Thread(
        target=_banister_refit_scheduler_loop,
        daemon=True,
        name="banister-refit-scheduler",
    )
    _banister_refit_thread.start()
else:
    _logging.getLogger(__name__).info(
        "Banister refit scheduler disabled (BANISTER_REFIT_ENABLED=0)"
    )


# ── Daily brief (issue #1498 / #1499) ────────────────────────────────────────

@app.get("/api/brief/today")
def get_brief_today(user: User = Depends(resolve_user)):
    """Return the current coaching brief for the session user.

    Calls build_brief() directly — no worker process required.
    for_date is today in Asia/Bangkok timezone.
    schema_version is set by build_brief() via daily_brief.SCHEMA_VERSION.
    """
    today = _today_bkk()
    brief = build_brief(user.id, today)
    brief["schema_version"] = _daily_brief_svc.SCHEMA_VERSION
    # Normalize week_plan to the canonical API shape {"days": [...]}.
    # build_brief returns week_plan as a list; the external API contract is a dict.
    _wp = brief.get("week_plan")
    if isinstance(_wp, list):
        brief["week_plan"] = {"days": _wp}
    elif not isinstance(_wp, dict):
        brief["week_plan"] = {"days": []}
    return JSONResponse(brief)
