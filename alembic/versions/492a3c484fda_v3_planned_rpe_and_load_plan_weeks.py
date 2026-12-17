"""v3 planned_rpe and load_plan_weeks

Revision ID: 492a3c484fda
Revises: d95d4d98684a
Create Date: 2026-11-29 21:30:49.351498

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from helpers import column_exists, table_exists

revision: str = "492a3c484fda"
down_revision: Union[str, Sequence[str], None] = "d95d4d98684a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("races", "planned_rpe"):
        op.add_column("races", sa.Column("planned_rpe", sa.Integer(), nullable=True))
        op.create_check_constraint(
            "ck_races_planned_rpe_1_10",
            "races",
            "planned_rpe IS NULL OR (planned_rpe >= 1 AND planned_rpe <= 10)",
        )
    if not table_exists("load_plan_weeks"):
        op.create_table(
            "load_plan_weeks",
            sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("week_start", sa.Date(), nullable=False),
            sa.Column("phase", sa.String(32), nullable=False),
            sa.Column("training_tss", sa.Float(), nullable=False),
            sa.Column("race_tss", sa.Float(), nullable=False, server_default=sa.text("0")),
            sa.Column("target_tss", sa.Float(), nullable=False),
            sa.Column("planned_km", sa.Float(), nullable=True),
            sa.Column("ctl_end", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.UniqueConstraint("user_id", "week_start", name="uq_load_plan_weeks_user_week"),
        )
        op.create_index("ix_load_plan_weeks_user_id", "load_plan_weeks", ["user_id"])


def downgrade() -> None:
    if table_exists("load_plan_weeks"):
        op.drop_table("load_plan_weeks")
    if column_exists("races", "planned_rpe"):
        op.drop_constraint("ck_races_planned_rpe_1_10", "races", type_="check")
        op.drop_column("races", "planned_rpe")
