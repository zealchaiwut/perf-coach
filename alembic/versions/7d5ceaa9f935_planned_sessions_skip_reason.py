"""planned_sessions skip_reason

Revision ID: 7d5ceaa9f935
Revises: 7d08505ad7d4
Create Date: 2026-12-06 18:38:57.052968

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7d5ceaa9f935'
down_revision: Union[str, Sequence[str], None] = '7d08505ad7d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from helpers import column_exists
    if not column_exists("planned_sessions", "skip_reason"):
        op.add_column("planned_sessions", sa.Column("skip_reason", sa.String(20), nullable=True))


def downgrade() -> None:
    from helpers import column_exists
    if column_exists("planned_sessions", "skip_reason"):
        op.drop_column("planned_sessions", "skip_reason")
