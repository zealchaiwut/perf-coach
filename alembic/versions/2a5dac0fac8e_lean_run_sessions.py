"""lean_run_sessions

#2322: rewrites planned and draft run sessions to the lean shape (name, kind, zone, minutes or km,
reps fields). Pace, power and distance are derived when the session is read, so the duplicated
``params.pace_target`` / ``power_target`` / ``distance_km`` and the ``target`` blocks are dropped.
Done workouts are not touched (only ``planned_sessions`` is read). Idempotent. The downgrade is a
no-op: the dropped numbers were derived and are recomputed on read.

Revision ID: 2a5dac0fac8e
Revises: e9d8c98ec81e
Create Date: 2026-12-22 22:30:58.913249

"""
import json
from typing import Sequence, Union

from alembic import op
from sqlalchemy.orm import Session

from helpers import column_exists, table_exists

# revision identifiers, used by Alembic.
revision: str = '2a5dac0fac8e'
down_revision: Union[str, Sequence[str], None] = 'e9d8c98ec81e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not table_exists("planned_sessions") or not column_exists("planned_sessions", "session_v2"):
        return
    from backend.services.run_derive import rewrite_planned_runs

    report = rewrite_planned_runs(Session(bind=op.get_bind()))
    print(json.dumps(report))


def downgrade() -> None:
    """Nothing to restore: the removed values were derived (recomputed on read)."""
    pass
