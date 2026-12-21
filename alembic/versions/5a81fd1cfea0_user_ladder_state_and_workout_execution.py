"""user_ladder_state and workout execution

Revision ID: 5a81fd1cfea0
Revises: 592e11821915
Create Date: 2026-12-21 14:37:38.583451

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import column_exists, table_exists


# revision identifiers, used by Alembic.
revision: str = '5a81fd1cfea0'
down_revision: Union[str, Sequence[str], None] = '592e11821915'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("workouts", "execution"):
        op.add_column("workouts", sa.Column("execution", postgresql.JSONB(), nullable=True))
    if not table_exists("user_ladder_state"):
        op.create_table(
            "user_ladder_state",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                      server_default=sa.text("gen_random_uuid()")),
            sa.Column("user_id", postgresql.UUID(as_uuid=True),
                      sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("slot", sa.String(20), nullable=False),
            sa.Column("step", sa.String(8), nullable=False),
            sa.Column("source", sa.String(12), nullable=False, server_default=sa.text("'suggested'")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                      server_default=sa.text("now()")),
            sa.UniqueConstraint("user_id", "slot", name="uq_user_ladder_state_user_slot"),
            sa.CheckConstraint("source IN ('suggested', 'confirmed', 'auto')",
                               name="ck_user_ladder_state_source"),
        )
        op.create_index("ix_user_ladder_state_user_id", "user_ladder_state", ["user_id"])


def downgrade() -> None:
    if table_exists("user_ladder_state"):
        op.drop_table("user_ladder_state")
    if column_exists("workouts", "execution"):
        op.drop_column("workouts", "execution")
