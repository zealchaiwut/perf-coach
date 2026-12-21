"""weekly_check_ins next week block

Revision ID: 8db232772922
Revises: 1683b7e33220
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import column_exists


revision: str = '8db232772922'
down_revision: Union[str, Sequence[str], None] = '1683b7e33220'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_T = "weekly_check_ins"


def upgrade() -> None:
    empty = sa.text("'[]'::jsonb")
    if not column_exists(_T, "next_blocked"):
        op.add_column(_T, sa.Column("next_blocked", postgresql.JSONB, nullable=False, server_default=empty))
    if not column_exists(_T, "next_hours"):
        op.add_column(_T, sa.Column("next_hours", sa.Numeric(4, 1), nullable=True))
    if not column_exists(_T, "soreness"):
        op.add_column(_T, sa.Column("soreness", postgresql.JSONB, nullable=False, server_default=empty))
    if not column_exists(_T, "focus"):
        op.add_column(_T, sa.Column("focus", sa.String(10), nullable=True))
    if not column_exists(_T, "drafted_at"):
        op.add_column(_T, sa.Column("drafted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for c in ("drafted_at", "focus", "soreness", "next_hours", "next_blocked"):
        if column_exists(_T, c):
            op.drop_column(_T, c)
