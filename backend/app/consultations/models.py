import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Consultation(Base):
    __tablename__ = "consultations"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("clinical_cases.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    requested_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    assigned_to: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    question: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending",
    )

    response: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # --- Specialist workflow (three-way decision, broadcast, escalation) ---
    decision: Mapped[str | None] = mapped_column(String(20))
    instructions: Mapped[str | None] = mapped_column(Text)
    destination_hospital_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT")
    )
    resource_type: Mapped[str | None] = mapped_column(String(60))
    urgency: Mapped[str] = mapped_column(
        String(20), default="urgent", server_default="urgent", nullable=False
    )
    mode: Mapped[str] = mapped_column(
        String(20), default="sequential", server_default="sequential",
        nullable=False,
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), index=True
    )
    escalation_level: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    rank_score: Mapped[float | None] = mapped_column(Float)


Index(
    "ix_consultations_status_deadline",
    Consultation.status,
    Consultation.deadline_at,
)


class OnCallRoster(Base):
    """A neurosurgeon's on-call shift at a hospital."""

    __tablename__ = "on_call_roster"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    hospital_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    is_available: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )
    max_active_cases: Mapped[int] = mapped_column(
        Integer, default=3, server_default="3", nullable=False
    )
    last_alerted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )



class RetainedWatch(Base):
    """Safety net: a patient kept at the first hospital is re-checked on a
    schedule, and the case reopens automatically if they deteriorate."""

    __tablename__ = "retained_watches"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'escalated', 'closed')",
                        name="ck_watch_status"),
        Index("ix_watch_status_due", "status", "next_due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("clinical_cases.id", ondelete="RESTRICT"),
        nullable=False, index=True)
    started_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False)
    reason: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", nullable=False)
    interval_minutes: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30", nullable=False)
    last_gcs: Mapped[int | None] = mapped_column(Integer)
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False)
    checks_done: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False)
    missed_alerts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False)
    closed_reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
