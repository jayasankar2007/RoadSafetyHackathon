from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db

from app.notifications.schemas import NotificationResponse
from app.notifications.service import (
    list_notifications,
    mark_notification_read,
    NotificationNotFound,
)


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)

ALL_ROLES = (
    "duty_doctor",
    "neurosurgeon",
    "receiving_hospital",
    "district_coordinator",
    "admin",
)


@router.get(
    "",
    response_model=list[NotificationResponse],
)
def get_notifications(
    unread_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*ALL_ROLES)),
):
    return list_notifications(db, current_user, unread_only)


@router.post(
    "/{notification_id}/read",
    response_model=NotificationResponse,
)
def read_notification(
    notification_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*ALL_ROLES)),
):
    try:
        return mark_notification_read(
            db,
            notification_id,
            current_user,
        )
    except NotificationNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))