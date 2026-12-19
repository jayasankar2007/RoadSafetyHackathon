
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.notifications.models import Notification


class NotificationNotFound(Exception):
    pass


def create_notification(
    db: Session,
    user_id: UUID,
    notification_type: str,
    title: str,
    message: str,
    related_entity_id: UUID | None = None,
):
    notification = Notification(
        user_id=user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        related_entity_id=related_entity_id,
    )

    db.add(notification)
    db.flush()

    return notification


def list_notifications(
    db: Session,
    user,
    unread_only: bool = False,
):
    query = select(Notification).where(
        Notification.user_id == user.id
    )

    if unread_only:
        query = query.where(
            Notification.is_read.is_(False)
        )

    return db.scalars(
        query.order_by(Notification.created_at.desc())
    ).all()


def mark_notification_read(
    db: Session,
    notification_id: UUID,
    user,
):
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
        )
    )

    if notification is None:
        raise NotificationNotFound(
            "Notification not found."
        )

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(notification)

    return notification
