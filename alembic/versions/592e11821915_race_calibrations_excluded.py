"""race_calibrations excluded

Revision ID: 592e11821915
Revises: f2e4076138b5
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists, table_exists

revision: str = '592e11821915'
down_revision: Union[str, Sequence[str], None] = 'f2e4076138b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if table_exists("race_calibrations") and not column_exists("race_calibrations", "excluded"):
        op.add_column(
            "race_calibrations",
            sa.Column("excluded", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )


def downgrade() -> None:
    if table_exists("race_calibrations") and column_exists("race_calibrations", "excluded"):
        op.drop_column("race_calibrations", "excluded")
