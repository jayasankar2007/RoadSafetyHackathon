from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class SyncOperationCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=100)

    operation_type: str = Field(
        pattern="^(create_patient|create_case|add_observation)$"
    )

    payload: dict


class SyncOperationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    idempotency_key: str
    operation_type: str
    status: str
    result: dict | None
    created_at: datetime
    processed_at: datetime | None


class SyncBatchCreate(BaseModel):
    operations: list[SyncOperationCreate] = Field(
        min_length=1,
        max_length=50,
    )


class SyncBatchResponse(BaseModel):
    results: list[SyncOperationResponse]