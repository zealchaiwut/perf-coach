"""week_draft_options_session_priority

Revision ID: fbb8a1949a74
Revises: 353821d48f2e
Create Date: 2026-12-23 13:33:16.569014

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import table_exists


# revision identifiers, used by Alembic.
revision: str = 'fbb8a1949a74'
down_revision: Union[str, Sequence[str], None] = '353821d48f2e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """#2334: stored guided-draft options per week, and the per-user session priority."""
    if not table_exists("week_draft_options"):
        op.create_table(
            "week_draft_options",
            sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("week_start", sa.Date(), primary_key=True),
            sa.Column("options", postgresql.JSONB(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        )
    if not table_exists("session_priority"):
        op.create_table(
            "session_priority",
            sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("slot", sa.String(20), nullable=False),
            sa.Column("step", sa.String(8), nullable=False),
            sa.Column("target_week", sa.Date(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        )


def downgrade() -> None:
    """Downgrade schema."""
    for t in ("session_priority", "week_draft_options"):
        if table_exists(t):
            op.drop_table(t)
