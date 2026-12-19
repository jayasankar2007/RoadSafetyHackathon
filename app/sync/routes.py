from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db

from app.sync.schemas import (
    SyncBatchCreate,
    SyncBatchResponse,
    SyncOperationResponse,
)

from app.sync.service import (
    process_sync_batch,
    list_sync_operations,
    SyncConflict,
    SyncValidationError,
)


router = APIRouter(
    prefix="/sync",
    tags=["Offline Synchronization"],
)

ALL_ROLES = (
    "duty_doctor",
    "neurosurgeon",
    "receiving_hospital",
    "district_coordinator",
    "admin",
)


@router.post(
    "/push",
    response_model=SyncBatchResponse,
)
def push_offline_operations(
    payload: SyncBatchCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*ALL_ROLES)),
):
    try:
        return {
            "results": process_sync_batch(
                db,
                payload.operations,
                current_user,
            )
        }
    except SyncConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except SyncValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/status",
    response_model=list[SyncOperationResponse],
)
def get_sync_status(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*ALL_ROLES)),
):
    return list_sync_operations(db, current_user)