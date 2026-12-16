"""#2208: only old final rows are pruned; queued/running untouched; batches respected."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.job_retention import prune_finished_jobs

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)
OLD = NOW - timedelta(days=45)
NEW = NOW - timedelta(days=2)


@pytest.fixture
def session():
    eng = create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE job_queue (id INTEGER PRIMARY KEY, status TEXT, created_at TEXT, finished_at TEXT)"))
        c.execute(text("CREATE TABLE worker_job_runs (id INTEGER PRIMARY KEY, status TEXT, started_at TEXT, finished_at TEXT)"))
    with Session(eng) as s:
        yield s


def _ins(s, table, col, status, ts, finished=True):
    s.execute(text(f"INSERT INTO {table} (status, {col}, finished_at) VALUES (:s, :t, :f)"),
              {"s": status, "t": ts.isoformat(sep=" "), "f": ts.isoformat(sep=" ") if finished else None})
    s.commit()


def _statuses(s, table):
    return sorted(r[0] + ("" ) for r in s.execute(text(f"SELECT status FROM {table}")))


def test_only_old_final_rows_removed(session):
    for st in ("done", "failed", "cancelled", "queued", "running"):
        for ts in (OLD, NEW):
            _ins(session, "job_queue", "created_at", st, ts, finished=st not in ("queued", "running"))
    for st in ("success", "error", "running"):
        for ts in (OLD, NEW):
            _ins(session, "worker_job_runs", "started_at", st, ts, finished=st != "running")
    # old queued/running rows must survive
    counts = prune_finished_jobs(session, days=30, now=NOW)
    assert counts == {"job_queue": 3, "worker_job_runs": 2}
    assert _statuses(session, "job_queue") == sorted(
        ["done", "failed", "cancelled", "queued", "queued", "running", "running"])
    assert _statuses(session, "worker_job_runs") == ["error", "running", "running", "success"]


def test_batches_respected(session):
    for _ in range(25):
        _ins(session, "job_queue", "created_at", "done", OLD)
    commits = []
    from sqlalchemy import event
    event.listen(session, "after_commit", lambda s: commits.append(1))
    counts = prune_finished_jobs(session, days=30, batch_size=10, now=NOW)
    assert counts["job_queue"] == 25
    assert len(commits) >= 3
    assert session.execute(text("SELECT count(*) FROM job_queue")).scalar() == 0
