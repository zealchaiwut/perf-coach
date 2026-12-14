"""add_races_workout_id

Revision ID: 7f0bd31f08e0
Revises: e55f74ea6de7
Create Date: 2026-12-14 15:45:39.849619

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '7f0bd31f08e0'
down_revision: Union[str, Sequence[str], None] = 'e55f74ea6de7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Saved race -> race-day workout link (#2185). Idempotent."""
    if not column_exists("races", "workout_id"):
        op.add_column(
            "races",
            sa.Column(
                "workout_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("workouts.id", ondelete="SET NULL", name="fk_races_workout_id"),
                nullable=True,
            ),
        )


def downgrade() -> None:
    """Downgrade schema."""
    if column_exists("races", "workout_id"):
        op.drop_column("races", "workout_id")
