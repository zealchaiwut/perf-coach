"""session_schema_v2_columns

Revision ID: fb6ada8ab128
Revises: 7ac66185a18a
Create Date: 2026-12-10 20:31:17.987689

"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy.dialects import postgresql

from helpers import column_exists
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fb6ada8ab128'
down_revision: Union[str, Sequence[str], None] = '7ac66185a18a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TABLES = ("planned_sessions", "workout_templates", "workouts")


def upgrade() -> None:
    # schema_version 2 session JSON. Legacy columns (planned_sessions.structure,
    # workout_exercises, workout_templates.exercises) stay as-is and read-only
    # for one release; scripts/migrate_session_schema_v2.py backfills this column.
    for t in _TABLES:
        if not column_exists(t, "session_v2"):
            op.add_column(t, sa.Column("session_v2", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    for t in _TABLES:
        if column_exists(t, "session_v2"):
            op.drop_column(t, "session_v2")
