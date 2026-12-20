"""merge_heads

Revision ID: f2e4076138b5
Revises: 3539a66ac640, 6b4849d0aebd
Create Date: 2026-12-20 20:49:39.830553

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f2e4076138b5'
down_revision: Union[str, Sequence[str], None] = ('3539a66ac640', '6b4849d0aebd')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
