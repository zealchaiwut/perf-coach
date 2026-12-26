"""allow the check-in checklist sources on habits.auto_fill_source

The daily checklist (#2355) stores its items as habits with the source
checkin.<item>. The database rule from sprint 135 did not list them, so every
insert was refused and the Home check-in card could not load.

Revision ID: a3c1d97e5b20
Revises: 922afd233a31
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op

revision: str = "a3c1d97e5b20"
down_revision: Union[str, Sequence[str], None] = "922afd233a31"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD = (
    "'workout.zone2_minutes','workout.run_count','workout.lift_count',"
    "'workout.total_duration_minutes','workout.distance_km',"
    "'coach.stretch_daily','weight.logged','long_run.fuelled','sleep.hours_min'"
)
_CHECKIN = (
    "'checkin.exercise','checkin.calories','checkin.protein',"
    "'checkin.sleep','checkin.no_soda','checkin.vegetables'"
)


def _set_rule(values: str) -> None:
    op.execute("ALTER TABLE habits DROP CONSTRAINT IF EXISTS ck_habits_auto_fill_source")
    op.execute(
        "ALTER TABLE habits ADD CONSTRAINT ck_habits_auto_fill_source "
        f"CHECK (auto_fill_source IS NULL OR auto_fill_source IN ({values}))"
    )


def upgrade() -> None:
    # Fail fast instead of queueing behind an open transaction.
    op.execute("SET LOCAL lock_timeout = '4s'")
    _set_rule(f"{_OLD},{_CHECKIN}")


def downgrade() -> None:
    op.execute(f"UPDATE habits SET auto_fill_source = NULL WHERE auto_fill_source IN ({_CHECKIN})")
    _set_rule(_OLD)
