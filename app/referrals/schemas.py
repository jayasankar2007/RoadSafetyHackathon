from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ReferralCreate(BaseModel):
    case_id: UUID
    receiving_hospital_id: UUID
    referral_reason: str = Field(min_length=5, max_length=3000)


class ReferralDecision(BaseModel):
    response: str = Field(min_length=2, max_length=3000)


class ReferralDispatch(BaseModel):
    dispatch_notes: str | None = Field(default=None, max_length=2000)


class ReferralResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    referring_hospital_id: UUID
    receiving_hospital_id: UUID
    created_by: UUID
    status: str
    referral_reason: str
    receiving_hospital_response: str | None
    reviewed_by: UUID | None
    reviewed_at: datetime | None
    dispatched_at: datetime | None
    dispatch_notes: str | None
    arrived_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime