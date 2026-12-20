from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConsultationCreate(BaseModel):
    case_id: UUID
    neurosurgeon_id: UUID
    question: str = Field(min_length=5, max_length=3000)


class ConsultationResponseSubmit(BaseModel):
    response: str = Field(min_length=2, max_length=5000)


class ConsultationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    requested_by: UUID
    assigned_to: UUID
    question: str
    status: str
    response: str | None
    responded_at: datetime | None
    created_at: datetime
    decision: str | None = None
    instructions: str | None = None
    destination_hospital_id: UUID | None = None
    resource_type: str | None = None
    urgency: str = "urgent"
    mode: str = "sequential"
    group_id: UUID | None = None
    escalation_level: int = 0
    deadline_at: datetime | None = None
    rank_score: float | None = None

from typing import Literal


class SpecialistRequest(BaseModel):
    case_id: UUID
    question: str = Field(min_length=5, max_length=3000)
    urgency: Literal["critical", "urgent", "routine"] = "urgent"


class SpecialistDecision(BaseModel):
    decision: Literal["retain", "transfer", "send_resource"]
    instructions: str | None = Field(default=None, max_length=3000)
    destination_hospital_id: UUID | None = None
    resource_type: str | None = Field(default=None, max_length=60)


class RosterCreate(BaseModel):
    user_id: UUID
    hospital_id: UUID
    starts_at: datetime
    ends_at: datetime
    max_active_cases: int = Field(default=3, ge=1, le=20)


class RosterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    hospital_id: UUID
    starts_at: datetime
    ends_at: datetime
    is_available: bool
    max_active_cases: int
    last_alerted_at: datetime | None


class AvailabilityUpdate(BaseModel):
    is_available: bool


class SpecialistRevision(SpecialistDecision):
    reason: str = Field(min_length=5, max_length=500)
