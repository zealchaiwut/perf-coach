"""races pacing_plan 2297

Revision ID: 00cbe2ef513a
Revises: 9a3610bfb5f3
Create Date: 2026-12-22 12:56:03.975950

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


# revision identifiers, used by Alembic.
revision: str = '00cbe2ef513a'
down_revision: Union[str, Sequence[str], None] = '9a3610bfb5f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    insp = sa.inspect(op.get_bind())
    if "pacing_plan" not in {c["name"] for c in insp.get_columns("races")}:
        op.add_column("races", sa.Column("pacing_plan", JSONB(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    insp = sa.inspect(op.get_bind())
    if "pacing_plan" in {c["name"] for c in insp.get_columns("races")}:
        op.drop_column("races", "pacing_plan")
