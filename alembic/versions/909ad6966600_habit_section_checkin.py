"""habit_section_checkin

#2355: the daily check-in checklist reuses Habit/HabitLog in its own ``checkin`` section so old habits
stay hidden. Adds 'checkin' to ck_habits_section_values, and per-user weight-plan speed and checklist
items to user_preferences. Idempotent.

Revision ID: 909ad6966600
Revises: 7af7c31604b2
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import column_exists

revision: str = "909ad6966600"
down_revision: Union[str, Sequence[str], None] = "7af7c31604b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE habits DROP CONSTRAINT IF EXISTS ck_habits_section_values")
    op.execute("ALTER TABLE habits ADD CONSTRAINT ck_habits_section_values "
               "CHECK (section IN ('training', 'general', 'checkin'))")
    if not column_exists("user_preferences", "weight_plan_speed_kg_wk"):
        op.add_column("user_preferences", sa.Column("weight_plan_speed_kg_wk", sa.Float(), nullable=True))
    if not column_exists("user_preferences", "checkin_items"):
        op.add_column("user_preferences", sa.Column("checkin_items", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.execute("UPDATE habits SET section = 'general' WHERE section = 'checkin'")
    op.execute("ALTER TABLE habits DROP CONSTRAINT IF EXISTS ck_habits_section_values")
    op.execute("ALTER TABLE habits ADD CONSTRAINT ck_habits_section_values CHECK (section IN ('training', 'general'))")
    if column_exists("user_preferences", "checkin_items"):
        op.drop_column("user_preferences", "checkin_items")
    if column_exists("user_preferences", "weight_plan_speed_kg_wk"):
        op.drop_column("user_preferences", "weight_plan_speed_kg_wk")
