"""weight_guard_2294

Revision ID: 9a3610bfb5f3
Revises: 895ba77976ec
Create Date: 2026-12-22 12:15:39.762224

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '9a3610bfb5f3'
down_revision: Union[str, Sequence[str], None] = '895ba77976ec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    t = "user_preferences"
    if not column_exists(t, "weight_guard_enabled"):
        op.add_column(t, sa.Column("weight_guard_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    if not column_exists(t, "weight_guard_sleep"):
        op.add_column(t, sa.Column("weight_guard_sleep", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    if not column_exists(t, "weight_guard_bands"):
        op.add_column(t, sa.Column("weight_guard_bands", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    for c in ("weight_guard_bands", "weight_guard_sleep", "weight_guard_enabled"):
        if column_exists("user_preferences", c):
            op.drop_column("user_preferences", c)
