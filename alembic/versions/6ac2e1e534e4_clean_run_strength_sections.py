"""clean_run_strength_sections

#2349: planned runs that hold a strength warm-up / cool-down keep their minutes and become the lean run kind.
Any other strength section is kept and listed in the printed report. Done workouts are not touched. Idempotent;
the downgrade is a no-op.

Revision ID: 6ac2e1e534e4
Revises: 53b2b1ee1dbd
Create Date: 2026-12-23 23:28:57.937725

"""
import json
from typing import Sequence, Union

from alembic import op
from sqlalchemy.orm import Session

from helpers import column_exists, table_exists


# revision identifiers, used by Alembic.
revision: str = '6ac2e1e534e4'
down_revision: Union[str, Sequence[str], None] = '53b2b1ee1dbd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not table_exists("planned_sessions") or not column_exists("planned_sessions", "session_v2"):
        return
    from backend.services.run_derive import clean_planned_runs

    print(json.dumps(clean_planned_runs(Session(bind=op.get_bind()))))


def downgrade() -> None:
    """Nothing to restore: the removed exercises were strength content that never belonged in a run."""
    pass
