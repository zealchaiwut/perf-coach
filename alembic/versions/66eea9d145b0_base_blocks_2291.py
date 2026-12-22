"""base_blocks 2291

Revision ID: 66eea9d145b0
Revises: 8457dc3a070a
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import table_exists

revision: str = "66eea9d145b0"
down_revision: Union[str, Sequence[str], None] = "8457dc3a070a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if table_exists("base_blocks"):
        return
    op.create_table(
        "base_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("label", sa.String(20), nullable=False, server_default=sa.text("'Base'")),
        sa.Column("targets", postgresql.JSONB(), nullable=True),
        sa.Column("week_overrides", postgresql.JSONB(), nullable=True),
        sa.Column("after_race_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("races.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_base_blocks_user_start", "base_blocks", ["user_id", "start_date"])


def downgrade() -> None:
    if table_exists("base_blocks"):
        op.drop_index("ix_base_blocks_user_start", table_name="base_blocks")
        op.drop_table("base_blocks")
