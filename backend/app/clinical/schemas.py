
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PatientCreate(BaseModel):
    hospital_id: uuid.UUID
    patient_code: str = Field(min_length=2, max_length=60)
    age_years: int | None = Field(default=None, ge=0, le=120)
    sex: str | None = Field(default=None, max_length=30)


class PatientResponse(BaseModel):
    id: uuid.UUID
    hospital_id: uuid.UUID
    patient_code: str
    age_years: int | None
    sex: str | None
    created_by: uuid.UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ClinicalCaseCreate(BaseModel):
    patient_id: uuid.UUID
    originating_hospital_id: uuid.UUID
    incident_at: datetime | None = None
    injury_mechanism: str | None = Field(default=None, max_length=120)
    clinical_summary: str | None = Field(default=None, max_length=5000)


class ClinicalCaseResponse(BaseModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    originating_hospital_id: uuid.UUID
    created_by: uuid.UUID
    incident_at: datetime | None
    case_status: str
    injury_mechanism: str | None
    clinical_summary: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ObservationCreate(BaseModel):
    observation_type: str = Field(min_length=2, max_length=80)
    value: str = Field(min_length=1, max_length=5000)
    unit: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=3000)
    recorded_at: datetime

    @field_validator("recorded_at")
    @classmethod
    def require_timezone(cls, value: datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must include a timezone")
        return value


class ObservationResponse(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    recorded_by: uuid.UUID
    observation_type: str
    value: str
    unit: str | None
    notes: str | None
    recorded_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
