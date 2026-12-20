"""races recovery_days

Revision ID: 6b4849d0aebd
Revises: 20061097fa86
Create Date: 2026-12-20 16:36:40.319434

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '6b4849d0aebd'
down_revision: Union[str, Sequence[str], None] = '20061097fa86'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("races", "recovery_days"):
        op.add_column("races", sa.Column("recovery_days", sa.Integer(), nullable=True))


def downgrade() -> None:
    if column_exists("races", "recovery_days"):
        op.drop_column("races", "recovery_days")
