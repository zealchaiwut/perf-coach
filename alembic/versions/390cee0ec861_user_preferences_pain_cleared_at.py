"""user_preferences pain_cleared_at

Revision ID: 390cee0ec861
Revises: 1683b7e33220
Create Date: 2026-12-21 22:10:20.590479

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '390cee0ec861'
down_revision: Union[str, Sequence[str], None] = '1683b7e33220'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("user_preferences", "pain_cleared_at"):
        op.add_column("user_preferences", sa.Column("pain_cleared_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    if column_exists("user_preferences", "pain_cleared_at"):
        op.drop_column("user_preferences", "pain_cleared_at")
