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