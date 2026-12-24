"""race_readiness_records

BB-4 (#2357): expected weather and a user-filled result temperature on races, and the
race_readiness_records table (one record per race: the five checks and their inputs on the day before,
plus the result after). Idempotent.

Revision ID: 9b98a30b8dcd
Revises: 909ad6966600
Create Date: 2026-12-24 11:45:59.155720

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import column_exists, table_exists

revision: str = '9b98a30b8dcd'
down_revision: Union[str, Sequence[str], None] = '909ad6966600'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("races", "expected_weather"):
        op.add_column("races", sa.Column("expected_weather", sa.String(10), nullable=True))
    if not column_exists("races", "result_temperature_c"):
        op.add_column("races", sa.Column("result_temperature_c", sa.Float(), nullable=True))
    if not table_exists("race_readiness_records"):
        op.create_table(
            "race_readiness_records",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("race_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("races.id", ondelete="CASCADE"), nullable=False),
            sa.Column("source", sa.String(20), nullable=False, server_default=sa.text("'live'")),
            sa.Column("as_of", sa.Date(), nullable=False),
            sa.Column("checks", postgresql.JSONB(), nullable=False),
            sa.Column("metrics", postgresql.JSONB(), nullable=False),
            sa.Column("result", postgresql.JSONB(), nullable=True),
            sa.Column("saved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.UniqueConstraint("race_id", name="uq_race_readiness_records_race"),
            sa.CheckConstraint("source IN ('live', 'calculated_later')", name="ck_race_readiness_records_source"),
        )
        op.create_index("ix_race_readiness_records_user", "race_readiness_records", ["user_id"])


def downgrade() -> None:
    if table_exists("race_readiness_records"):
        op.drop_table("race_readiness_records")
    for c in ("result_temperature_c", "expected_weather"):
        if column_exists("races", c):
            op.drop_column("races", c)
