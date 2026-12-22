"""goal ladder 2299

Revision ID: c2299a1d7e4b
Revises: 00cbe2ef513a
Create Date: 2026-12-22 14:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = 'c2299a1d7e4b'
down_revision: Union[str, Sequence[str], None] = '00cbe2ef513a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "athlete_category" not in {c["name"] for c in insp.get_columns("users")}:
        op.add_column("users", sa.Column("athlete_category", sa.String(12), nullable=True))
    if "goal_ladders" not in insp.get_table_names():
        op.create_table(
            "goal_ladders",
            sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("goal_type", sa.String(10), nullable=False),
            sa.Column("distance_km", sa.Numeric(8, 3), nullable=True),
            sa.Column("target_seconds", sa.Integer(), nullable=True),
            sa.Column("target_year", sa.Integer(), nullable=True),
            sa.Column("cutoff_margin_sec", sa.Integer(), nullable=True),
            sa.Column("step_seconds", sa.Integer(), nullable=True),
            sa.Column("steps", JSONB(), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.CheckConstraint("goal_type IN ('marathon', 'custom', 'bq')", name="ck_goal_ladders_type"),
        )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "goal_ladders" in insp.get_table_names():
        op.drop_table("goal_ladders")
    if "athlete_category" in {c["name"] for c in insp.get_columns("users")}:
        op.drop_column("users", "athlete_category")
