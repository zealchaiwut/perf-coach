"""weekly_check_in_open_step

Revision ID: 922afd233a31
Revises: 9b98a30b8dcd
Create Date: 2026-12-26 06:29:24.265726

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '922afd233a31'
down_revision: Union[str, Sequence[str], None] = '9b98a30b8dcd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """#2391: the step the athlete was on, so the check-in resumes there. Idempotent."""
    if not column_exists("weekly_check_ins", "open_step"):
        op.add_column("weekly_check_ins", sa.Column("open_step", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    if column_exists("weekly_check_ins", "open_step"):
        op.drop_column("weekly_check_ins", "open_step")
