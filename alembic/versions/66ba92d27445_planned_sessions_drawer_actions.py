"""planned_sessions_drawer_actions

Revision ID: 66ba92d27445
Revises: fb6ada8ab128
Create Date: 2026-12-11 13:58:54.565014

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '66ba92d27445'
down_revision: Union[str, Sequence[str], None] = 'fb6ada8ab128'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("planned_sessions", "short_reason"):
        op.add_column("planned_sessions", sa.Column("short_reason", sa.String(20), nullable=True))
    if not column_exists("planned_sessions", "count_as_done"):
        op.add_column("planned_sessions", sa.Column("count_as_done", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    if not column_exists("planned_sessions", "excluded_workout_ids"):
        op.add_column("planned_sessions", sa.Column("excluded_workout_ids", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    for c in ("excluded_workout_ids", "count_as_done", "short_reason"):
        if column_exists("planned_sessions", c):
            op.drop_column("planned_sessions", c)
