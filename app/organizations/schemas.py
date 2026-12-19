
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DistrictCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=30)
    state: str = Field(default="Tamil Nadu", max_length=100)


class DistrictResponse(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    state: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class HospitalCreate(BaseModel):
    district_id: uuid.UUID
    name: str = Field(min_length=2, max_length=180)
    code: str = Field(min_length=2, max_length=40)
    address: str = Field(min_length=5, max_length=500)
    phone: str | None = Field(default=None, max_length=20)
    email: EmailStr | None = None
    hospital_type: str = Field(default="general", max_length=50)
    has_neurosurgeon: bool = False


class HospitalResponse(BaseModel):
    id: uuid.UUID
    district_id: uuid.UUID
    name: str
    code: str
    address: str
    phone: str | None
    email: str | None
    hospital_type: str
    has_neurosurgeon: bool
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class HospitalMembershipCreate(BaseModel):
    user_id: uuid.UUID
    hospital_id: uuid.UUID
    is_primary: bool = False


class DistrictMembershipCreate(BaseModel):
    user_id: uuid.UUID
    district_id: uuid.UUID
