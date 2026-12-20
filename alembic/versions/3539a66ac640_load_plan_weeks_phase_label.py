"""load_plan_weeks_phase_label

Revision ID: 3539a66ac640
Revises: 20061097fa86
Create Date: 2026-12-20 16:52:27.722828

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '3539a66ac640'
down_revision: Union[str, Sequence[str], None] = '20061097fa86'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("load_plan_weeks", "phase_label"):
        op.add_column("load_plan_weeks", sa.Column("phase_label", sa.String(120), nullable=True))


def downgrade() -> None:
    if column_exists("load_plan_weeks", "phase_label"):
        op.drop_column("load_plan_weeks", "phase_label")
