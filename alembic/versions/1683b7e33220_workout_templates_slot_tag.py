"""workout_templates slot_tag

Revision ID: 1683b7e33220
Revises: 5a81fd1cfea0
Create Date: 2026-12-21 16:55:41.425536

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from helpers import column_exists


# revision identifiers, used by Alembic.
revision: str = '1683b7e33220'
down_revision: Union[str, Sequence[str], None] = '5a81fd1cfea0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not column_exists("workout_templates", "slot_tag"):
        op.add_column("workout_templates", sa.Column("slot_tag", sa.String(20), nullable=True))


def downgrade() -> None:
    if column_exists("workout_templates", "slot_tag"):
        op.drop_column("workout_templates", "slot_tag")
