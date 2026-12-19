from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DecisionEvaluationCreate(BaseModel):
    specialist_review_requested: bool = False
    emergency_escalation_activated: bool = False
    clinician_note: str | None = Field(default=None, max_length=2000)


class DecisionEvaluationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    evaluated_by: UUID
    input_data: dict
    matched_rule_codes: list
    actions: list
    rule_set_version: str
    clinician_note: str | None
    created_at: datetime