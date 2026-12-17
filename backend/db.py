import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as _FuturesTimeout
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv(override=True)

environment = os.getenv("ENVIRONMENT", "local").lower()

# Render sets DATABASE_URL per service; local dev uses DATABASE_URL_UAT / DATABASE_URL_PRD.
database_url = os.getenv("DATABASE_URL") or (
    os.getenv("DATABASE_URL_UAT") if environment == "uat" else os.getenv("DATABASE_URL_PRD")
)

def _pool_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


# #2176: recycle below the provider's idle timeout (Neon drops idle conns), so a
# burst never pays a dead-connection reconnect. Env-tunable.
POOL_RECYCLE_SECONDS = _pool_int("DB_POOL_RECYCLE", 240)
POOL_PRE_PING = _env_bool("DB_POOL_PRE_PING", True)
POOL_WARM_COUNT = _pool_int("DB_POOL_WARM", 3)
KEEPALIVE_INTERVAL_SECONDS = _pool_int("DB_KEEPALIVE_SECONDS", 60)
POOL_TRACE = _env_bool("DB_POOL_TRACE", False)

_log = logging.getLogger("perf_coach.db_pool")

engine = create_engine(
    database_url,
    pool_pre_ping=POOL_PRE_PING,
    pool_size=_pool_int("DB_POOL_SIZE", 10),
    max_overflow=_pool_int("DB_POOL_MAX_OVERFLOW", 10),
    pool_timeout=_pool_int("DB_POOL_TIMEOUT", 10),
    pool_recycle=POOL_RECYCLE_SECONDS,
)


def check_db() -> str:
    def _ping():
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return "ok"

    with ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(_ping)
        try:
            return fut.result(timeout=2)
        except _FuturesTimeout:
            return "error"


# --- #2176 pool instrumentation (DB_POOL_TRACE=1) -----------------------------
# Totals accumulate per process; revamp_home reads/diffs them for its total line.
_pool_stats = {"connect_ms": 0.0, "connects": 0, "checkouts": 0}
_pool_lock = threading.Lock()


def pool_stats() -> dict:
    with _pool_lock:
        return dict(_pool_stats)


def _install_pool_trace(eng) -> None:
    from sqlalchemy import event

    @event.listens_for(eng, "do_connect")
    def _do_connect(dialect, conn_rec, cargs, cparams):  # pragma: no cover - needs live DB
        t0 = time.perf_counter()
        conn = dialect.connect(*cargs, **cparams)
        ms = (time.perf_counter() - t0) * 1000
        with _pool_lock:
            _pool_stats["connect_ms"] += ms
            _pool_stats["connects"] += 1
        _log.info("db_pool connect ms=%.1f", ms)
        return conn

    @event.listens_for(eng, "checkout")
    def _checkout(dbapi_conn, conn_rec, conn_proxy):
        with _pool_lock:
            _pool_stats["checkouts"] += 1


if POOL_TRACE:
    _install_pool_trace(engine)


def warm_pool(count: int | None = None) -> int:
    """Open and ping ``count`` connections at once so the first burst finds them ready."""
    n = POOL_WARM_COUNT if count is None else count
    conns = []
    ok = 0
    try:
        for _ in range(max(0, n)):
            c = engine.connect()
            conns.append(c)
            c.execute(text("SELECT 1"))
            ok += 1
    except Exception as exc:
        _log.warning("db_pool warm failed after %d: %s", ok, exc)
    finally:
        for c in conns:
            c.close()
    return ok


class PoolKeepAlive:
    """Background thread that pings idle pooled connections every ``interval`` s."""

    def __init__(self, interval: float | None = None, count: int | None = None):
        self.interval = KEEPALIVE_INTERVAL_SECONDS if interval is None else interval
        self.count = POOL_WARM_COUNT if count is None else count
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="db-keepalive", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            warm_pool(self.count)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        t, self._thread = self._thread, None
        if t is not None:
            t.join(timeout)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
