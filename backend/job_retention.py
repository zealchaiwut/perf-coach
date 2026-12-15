"""Retention for finished job_queue / worker_job_runs rows (#2208).

Deletes rows in a final state older than JOB_RETENTION_DAYS (default 30), in
batches with one commit per batch. Queued/running rows are never touched.
Portable SQL (no Postgres-only syntax) so it runs on sqlite in tests.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import bindparam, text

logger = logging.getLogger(__name__)

DEFAULT_RETENTION_DAYS = 30
BATCH_SIZE = 1000

# (table, final statuses, fallback timestamp column when finished_at is NULL)
_TARGETS = (
    ("job_queue", ("done", "failed", "cancelled"), "created_at"),
    ("worker_job_runs", ("success", "error", "done", "failed", "cancelled"), "started_at"),
)


def retention_days() -> int:
    try:
        return max(1, int(os.environ.get("JOB_RETENTION_DAYS", DEFAULT_RETENTION_DAYS)))
    except ValueError:
        return DEFAULT_RETENTION_DAYS


def _prune_table(session, table, statuses, fallback_col, cutoff, batch_size) -> int:
    select_sql = text(
        f"SELECT id FROM {table} WHERE status IN :statuses "
        f"AND COALESCE(finished_at, {fallback_col}) < :cutoff LIMIT :n"
    ).bindparams(bindparam("statuses", expanding=True))
    delete_sql = text(
        f"DELETE FROM {table} WHERE id IN :ids AND status IN :statuses"
    ).bindparams(bindparam("ids", expanding=True), bindparam("statuses", expanding=True))
    total = 0
    while True:
        ids = [r[0] for r in session.execute(
            select_sql, {"statuses": list(statuses), "cutoff": cutoff, "n": batch_size}
        )]
        if not ids:
            break
        session.execute(delete_sql, {"ids": ids, "statuses": list(statuses)})
        session.commit()
        total += len(ids)
        if len(ids) < batch_size:
            break
    return total


def prune_finished_jobs(session, days: int | None = None, batch_size: int = BATCH_SIZE,
                        now: datetime | None = None) -> dict[str, int]:
    days = retention_days() if days is None else days
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    counts: dict[str, int] = {}
    for table, statuses, fallback in _TARGETS:
        counts[table] = _prune_table(session, table, statuses, fallback, cutoff, batch_size)
    logger.info("job retention: pruned %s older than %d days", counts, days)
    return counts
