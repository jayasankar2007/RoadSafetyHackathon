"""Add safety net: scheduled re-checks for retained patients

Revision ID: b7e4d1a9c2f0
Revises: 9a1c2e7b5d30
Create Date: 2026-12-19 23:15:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7e4d1a9c2f0"
down_revision: Union[str, Sequence[str], None] = "9a1c2e7b5d30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "retained_watches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("case_id", sa.Uuid(),
                  sa.ForeignKey("clinical_cases.id", ondelete="RESTRICT"),
                  nullable=False, index=True),
        sa.Column("started_by", sa.Uuid(),
                  sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False,
                  server_default="active"),
        sa.Column("interval_minutes", sa.Integer(), nullable=False,
                  server_default="30"),
        sa.Column("last_gcs", sa.Integer(), nullable=True),
        sa.Column("last_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("checks_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missed_alerts", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("closed_reason", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active', 'escalated', 'closed')",
                           name="ck_watch_status"),
    )
    op.create_index("ix_watch_status_due", "retained_watches",
                    ["status", "next_due_at"])


def downgrade() -> None:
    op.drop_index("ix_watch_status_due", table_name="retained_watches")
    op.drop_table("retained_watches")
