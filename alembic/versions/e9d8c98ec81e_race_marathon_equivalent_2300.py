"""race marathon equivalent 2300

Revision ID: e9d8c98ec81e
Revises: c2299a1d7e4b
Create Date: 2026-12-22 15:00:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'e9d8c98ec81e'
down_revision: Union[str, Sequence[str], None] = 'c2299a1d7e4b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if "marathon_equiv_seconds" not in {c["name"] for c in sa.inspect(bind).get_columns("races")}:
        op.add_column("races", sa.Column("marathon_equiv_seconds", sa.Integer(), nullable=True))
    # Backfill through the equivalence owner (never a copied formula).
    from backend.services.riegel import riegel_project

    rows = bind.execute(sa.text(
        "SELECT id, actual_time_seconds, distance_km FROM races "
        "WHERE actual_time_seconds IS NOT NULL AND distance_km IS NOT NULL AND marathon_equiv_seconds IS NULL")).fetchall()
    for rid, secs, km in rows:
        eq = riegel_project(secs, float(km), 42.195)
        if eq:
            bind.execute(sa.text("UPDATE races SET marathon_equiv_seconds = :e WHERE id = :i"), {"e": eq, "i": rid})


def downgrade() -> None:
    if "marathon_equiv_seconds" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("races")}:
        op.drop_column("races", "marathon_equiv_seconds")
