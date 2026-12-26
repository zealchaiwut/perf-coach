"""source_registry_garmin_links

#2396 (HH-1): garmin_credentials, garmin_activities, workout_source_links
(back-filled from the strava/stryd pk columns) and a wider
ck_workouts_source_values. Idempotent; the old pk columns stay.

Revision ID: e759c19ab939
Revises: 922afd233a31
Create Date: 2026-12-26

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import table_exists

revision: str = 'e759c19ab939'
down_revision: Union[str, Sequence[str], None] = '922afd233a31'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_OLD_SOURCES = "source IS NULL OR source IN ('manual', 'strava', 'stryd', 'strava,stryd', 'stryd,strava', 'both')"
_NEW_VALUES = [
    "manual", "strava", "stryd", "garmin", "file", "both",
    "strava,stryd", "stryd,strava", "strava,garmin", "garmin,strava",
    "stryd,garmin", "garmin,stryd",
]
_NEW_SOURCES = "source IS NULL OR source IN (" + ", ".join(f"'{v}'" for v in sorted(_NEW_VALUES)) + ")"


def _uuid_pk():
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                     server_default=sa.text("gen_random_uuid()"))


def _user_fk(table):
    return sa.Column("user_id", postgresql.UUID(as_uuid=True),
                     sa.ForeignKey("users.id", ondelete="CASCADE", name=f"fk_{table}_user_id"),
                     nullable=False)


def upgrade() -> None:
    if not table_exists("garmin_credentials"):
        op.create_table(
            "garmin_credentials",
            _uuid_pk(), _user_fk("garmin_credentials"),
            sa.Column("api_key_encrypted", sa.Text(), nullable=True),
            sa.Column("token_encrypted", sa.Text(), nullable=True),
            sa.Column("api_key_expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("state", sa.String(20), nullable=False, server_default=sa.text("'not_connected'")),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
            sa.UniqueConstraint("user_id", name="uq_garmin_credentials_user_id"),
        )

    if not table_exists("garmin_activities"):
        op.create_table(
            "garmin_activities",
            _uuid_pk(), _user_fk("garmin_activities"),
            sa.Column("garmin_activity_id", sa.String(64), nullable=False),
            sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
            sa.Column("activity_type", sa.String(50), nullable=True),
            sa.Column("name", sa.String(255), nullable=True),
            sa.Column("distance_km", sa.Numeric(10, 3), nullable=True),
            sa.Column("duration_seconds", sa.Integer(), nullable=True),
            sa.Column("elapsed_time_seconds", sa.Integer(), nullable=True),
            sa.Column("avg_hr", sa.Integer(), nullable=True),
            sa.Column("max_hr", sa.Integer(), nullable=True),
            sa.Column("avg_power_w", sa.Integer(), nullable=True),
            sa.Column("max_power_w", sa.Integer(), nullable=True),
            sa.Column("avg_cadence", sa.Numeric(6, 2), nullable=True),
            sa.Column("elevation_m", sa.Integer(), nullable=True),
            sa.Column("device_name", sa.String(255), nullable=True),
            sa.Column("laps", postgresql.JSONB(), nullable=True),
            sa.Column("raw_payload", postgresql.JSONB(), nullable=False),
            sa.Column("streams_payload", postgresql.JSONB(), nullable=True),
            sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.UniqueConstraint("user_id", "garmin_activity_id", name="uq_garmin_activities_user_garmin_id"),
        )
        op.create_index("ix_garmin_activities_user_start_time", "garmin_activities", ["user_id", "start_time"])

    if not table_exists("workout_source_links"):
        op.create_table(
            "workout_source_links",
            _uuid_pk(),
            sa.Column("workout_id", postgresql.UUID(as_uuid=True),
                      sa.ForeignKey("workouts.id", ondelete="CASCADE", name="fk_workout_source_links_workout_id"),
                      nullable=False),
            sa.Column("source", sa.String(20), nullable=False),
            sa.Column("source_row_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.Column("joined_by", sa.String(10), nullable=False, server_default=sa.text("'rule'")),
            sa.UniqueConstraint("workout_id", "source", name="uq_workout_source_links_workout_source"),
            sa.UniqueConstraint("source", "source_row_id", name="uq_workout_source_links_source_row"),
            sa.CheckConstraint("joined_by IN ('rule', 'user')", name="ck_workout_source_links_joined_by"),
        )
        op.create_index("ix_workout_source_links_workout", "workout_source_links", ["workout_id"])

    # Back-fill from the legacy pk columns (idempotent).
    for src, col in (("strava", "strava_activity_pk"), ("stryd", "stryd_activity_pk")):
        op.execute(sa.text(
            f"INSERT INTO workout_source_links (workout_id, source, source_row_id) "
            f"SELECT id, '{src}', {col} FROM workouts WHERE {col} IS NOT NULL "
            f"ON CONFLICT DO NOTHING"
        ))

    op.execute("ALTER TABLE workouts DROP CONSTRAINT IF EXISTS ck_workouts_source_values")
    op.execute(f"ALTER TABLE workouts ADD CONSTRAINT ck_workouts_source_values CHECK ({_NEW_SOURCES})")


def downgrade() -> None:
    # Rows that name a new source fall back to manual so the old check holds.
    op.execute(
        "UPDATE workouts SET source = 'manual' WHERE source IS NOT NULL AND source NOT IN "
        "('manual', 'strava', 'stryd', 'strava,stryd', 'stryd,strava', 'both')"
    )
    op.execute("ALTER TABLE workouts DROP CONSTRAINT IF EXISTS ck_workouts_source_values")
    op.execute(f"ALTER TABLE workouts ADD CONSTRAINT ck_workouts_source_values CHECK ({_OLD_SOURCES})")
    op.execute("DROP TABLE IF EXISTS workout_source_links")
    op.execute("DROP TABLE IF EXISTS garmin_activities")
    op.execute("DROP TABLE IF EXISTS garmin_credentials")
