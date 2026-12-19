"""Add specialist workflow: on-call roster, hospital capacity, three-way decision

Revision ID: 9a1c2e7b5d30
Revises: 8185c87589cc
Create Date: 2026-12-19 22:40:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "9a1c2e7b5d30"
down_revision: Union[str, Sequence[str], None] = "8185c87589cc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Hospital location and manually updated capacity.
    op.add_column("hospitals", sa.Column("latitude", sa.Float(), nullable=True))
    op.add_column("hospitals", sa.Column("longitude", sa.Float(), nullable=True))
    op.add_column("hospitals", sa.Column(
        "ct_available", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("hospitals", sa.Column(
        "ot_available", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("hospitals", sa.Column(
        "icu_beds_available", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("hospitals", sa.Column(
        "capacity_updated_at", sa.DateTime(timezone=True), nullable=True))

    # Optional Telegram chat for real phone alerts.
    op.add_column("users", sa.Column(
        "telegram_chat_id", sa.String(length=64), nullable=True))

    op.create_table(
        "on_call_roster",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(),
                  sa.ForeignKey("users.id", ondelete="RESTRICT"),
                  nullable=False, index=True),
        sa.Column("hospital_id", sa.Uuid(),
                  sa.ForeignKey("hospitals.id", ondelete="RESTRICT"),
                  nullable=False, index=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False,
                  server_default=sa.true()),
        sa.Column("max_active_cases", sa.Integer(), nullable=False,
                  server_default="3"),
        sa.Column("last_alerted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("ends_at > starts_at", name="ck_roster_window"),
    )

    # Three-way specialist decision, broadcast groups and escalation.
    op.add_column("consultations", sa.Column(
        "decision", sa.String(length=20), nullable=True))
    op.add_column("consultations", sa.Column(
        "instructions", sa.Text(), nullable=True))
    op.add_column("consultations", sa.Column(
        "destination_hospital_id", sa.Uuid(),
        sa.ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=True))
    op.add_column("consultations", sa.Column(
        "resource_type", sa.String(length=60), nullable=True))
    op.add_column("consultations", sa.Column(
        "urgency", sa.String(length=20), nullable=False,
        server_default="urgent"))
    op.add_column("consultations", sa.Column(
        "mode", sa.String(length=20), nullable=False,
        server_default="sequential"))
    op.add_column("consultations", sa.Column(
        "group_id", sa.Uuid(), nullable=True, index=True))
    op.add_column("consultations", sa.Column(
        "escalation_level", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("consultations", sa.Column(
        "deadline_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("consultations", sa.Column(
        "rank_score", sa.Float(), nullable=True))
    op.create_check_constraint(
        "ck_consultation_decision", "consultations",
        "decision IS NULL OR decision IN ('retain', 'transfer', 'send_resource')",
    )
    op.create_index("ix_consultations_status_deadline", "consultations",
                    ["status", "deadline_at"])


def downgrade() -> None:
    op.drop_index("ix_consultations_status_deadline", table_name="consultations")
    op.drop_constraint("ck_consultation_decision", "consultations", type_="check")
    for column in ("rank_score", "deadline_at", "escalation_level", "group_id",
                   "mode", "urgency", "resource_type", "destination_hospital_id",
                   "instructions", "decision"):
        op.drop_column("consultations", column)
    op.drop_table("on_call_roster")
    op.drop_column("users", "telegram_chat_id")
    for column in ("capacity_updated_at", "icu_beds_available", "ot_available",
                   "ct_available", "longitude", "latitude"):
        op.drop_column("hospitals", column)
