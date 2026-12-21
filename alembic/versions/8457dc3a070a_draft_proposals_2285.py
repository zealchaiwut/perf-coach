"""draft_proposals and draft_proposal_items (#2285 U-1)

Revision ID: 8457dc3a070a
Revises: 6d04eba71df5
Create Date: 2026-12-22 00:19:14.432850

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from helpers import table_exists

revision: str = '8457dc3a070a'
down_revision: Union[str, Sequence[str], None] = '6d04eba71df5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not table_exists("draft_proposals"):
        op.create_table(
            "draft_proposals",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("week_start", sa.Date(), nullable=False),
            sa.Column("base_hash", sa.String(64), nullable=False),
            sa.Column("input_hash", sa.String(64), nullable=False),
            sa.Column("status", sa.String(16), nullable=False, server_default=sa.text("'pending'")),
            sa.Column("model", sa.String(80), nullable=True),
            sa.Column("latency_ms", sa.Integer(), nullable=True),
            sa.Column("tokens_in", sa.Integer(), nullable=True),
            sa.Column("tokens_out", sa.Integer(), nullable=True),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_draft_proposals_user_week", "draft_proposals", ["user_id", "week_start"])
        op.create_index("ix_draft_proposals_user_input", "draft_proposals", ["user_id", "input_hash"])
    if not table_exists("draft_proposal_items"):
        op.create_table(
            "draft_proposal_items",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("proposal_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("draft_proposals.id", ondelete="CASCADE"), nullable=False),
            sa.Column("group_id", sa.String(40), nullable=True),
            sa.Column("kind", sa.String(20), nullable=False),
            sa.Column("session_refs", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
            sa.Column("before", postgresql.JSONB(), nullable=True),
            sa.Column("after", postgresql.JSONB(), nullable=True),
            sa.Column("reason", sa.String(60), nullable=True),
            sa.Column("valid", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("invalid_reason", sa.Text(), nullable=True),
            sa.Column("decision", sa.String(12), nullable=False, server_default=sa.text("'pending'")),
            sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_draft_proposal_items_proposal_id", "draft_proposal_items", ["proposal_id"])


def downgrade() -> None:
    if table_exists("draft_proposal_items"):
        op.drop_table("draft_proposal_items")
    if table_exists("draft_proposals"):
        op.drop_table("draft_proposals")
