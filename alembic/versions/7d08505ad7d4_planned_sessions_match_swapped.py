"""planned_sessions match_swapped

Revision ID: 7d08505ad7d4
Revises: c480d333e3a2
Create Date: 2026-12-06 11:14:29.150838

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7d08505ad7d4'
down_revision: Union[str, Sequence[str], None] = 'c480d333e3a2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from helpers import column_exists
    if not column_exists("planned_sessions", "match_swapped"):
        op.add_column(
            "planned_sessions",
            sa.Column("match_swapped", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        )


def downgrade() -> None:
    from helpers import column_exists
    if column_exists("planned_sessions", "match_swapped"):
        op.drop_column("planned_sessions", "match_swapped")
