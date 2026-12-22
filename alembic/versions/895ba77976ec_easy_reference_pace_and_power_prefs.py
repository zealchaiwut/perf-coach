"""easy reference pace and power prefs

Revision ID: 895ba77976ec
Revises: 66eea9d145b0
Create Date: 2026-12-22 10:05:37.784376

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '895ba77976ec'
down_revision: Union[str, Sequence[str], None] = '66eea9d145b0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    from helpers import column_exists
    for name in ("easy_reference_pace_s_per_km", "easy_reference_power_w"):
        if not column_exists("user_preferences", name):
            op.add_column("user_preferences", sa.Column(name, sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("user_preferences", "easy_reference_power_w")
    op.drop_column("user_preferences", "easy_reference_pace_s_per_km")
