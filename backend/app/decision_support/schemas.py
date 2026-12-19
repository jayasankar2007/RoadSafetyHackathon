from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DecisionEvaluationCreate(BaseModel):
    head_injury: "HeadInjuryAssessmentIn | None" = None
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

# --- Structured head-injury assessment (rule engine input/output) ---

from typing import Literal


class HeadInjuryAssessmentIn(BaseModel):
    age_years: int = Field(ge=0, le=120)
    gcs_eye: int = Field(ge=1, le=4)
    gcs_verbal: int = Field(ge=1, le=5)
    gcs_motor: int = Field(ge=1, le=6)
    pupils: Literal["both_reactive", "one_unreactive", "both_unreactive"]

    systolic_bp: int | None = Field(default=None, ge=0, le=300)
    heart_rate: int | None = Field(default=None, ge=0, le=300)
    spo2: int | None = Field(default=None, ge=0, le=100)
    hours_since_injury: float | None = Field(default=None, ge=0)
    previous_gcs_total: int | None = Field(default=None, ge=3, le=15)

    ct_status: Literal["not_done", "done", "unavailable"] = "not_done"
    ct_intracranial_bleed: bool | None = None
    ct_midline_shift: bool | None = None
    ct_depressed_fracture: bool | None = None

    suspected_open_or_depressed_fracture: bool | None = None
    basal_skull_fracture_signs: bool | None = None
    vomiting_episodes: int | None = Field(default=None, ge=0)
    amnesia_before_impact_30min: bool | None = None
    dangerous_mechanism: bool | None = None
    loss_of_consciousness: bool | None = None
    on_anticoagulants: bool | None = None
    post_injury_seizure: bool | None = None


class ReasonOut(BaseModel):
    code: str
    text: str


class HeadInjuryAssessmentOut(BaseModel):
    pathway: Literal[
        "IMMEDIATE_TRANSFER", "SPECIALIST_REVIEW", "CT_REQUIRED", "RETAIN_OBSERVE"
    ]
    urgency: Literal["critical", "urgent", "routine"]
    gcs_total: int
    severity: str
    reasons: list[ReasonOut]
    alerts: list[ReasonOut]
    not_recorded: list[str]
    next_action: str
    notify_specialist: bool
    wait_for_specialist: bool
    rule_set_version: str
    disclaimer: str


DecisionEvaluationCreate.model_rebuild()
