"""races_season_start

Revision ID: 20061097fa86
Revises: 732a3d7c2ec2
Create Date: 2026-12-18 23:01:03.835877

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '20061097fa86'
down_revision: Union[str, Sequence[str], None] = '732a3d7c2ec2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("races", "season_start"):
        op.add_column("races", sa.Column("season_start", sa.Date(), nullable=True))


def downgrade() -> None:
    if column_exists("races", "season_start"):
        op.drop_column("races", "season_start")
