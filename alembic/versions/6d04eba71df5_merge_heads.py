"""merge_heads

Revision ID: 6d04eba71df5
Revises: 390cee0ec861, 8db232772922
Create Date: 2026-12-21 23:27:21.136760

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6d04eba71df5'
down_revision: Union[str, Sequence[str], None] = ('390cee0ec861', '8db232772922')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
