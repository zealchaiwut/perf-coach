"""week_draft_discards

Revision ID: 353821d48f2e
Revises: 2a5dac0fac8e
Create Date: 2026-12-23 11:31:53.664724

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import table_exists


# revision identifiers, used by Alembic.
revision: str = '353821d48f2e'
down_revision: Union[str, Sequence[str], None] = '2a5dac0fac8e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """#2331: one row per (user, week) the athlete discarded; auto-draft skips these weeks."""
    if table_exists("week_draft_discards"):
        return
    op.create_table(
        "week_draft_discards",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("week_start", sa.Date(), primary_key=True),
        sa.Column("discarded_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    if table_exists("week_draft_discards"):
        op.drop_table("week_draft_discards")
