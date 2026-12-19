
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class DecisionRule(Base):
    __tablename__ = "decision_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    rule_code: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        index=True,
        nullable=False,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    trigger_field: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    action_code: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DecisionEvaluation(Base):
    __tablename__ = "decision_evaluations"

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

    evaluated_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    input_data: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
    )

    matched_rule_codes: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
    )

    actions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON,
        nullable=False,
    )

    rule_set_version: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    clinician_note: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
