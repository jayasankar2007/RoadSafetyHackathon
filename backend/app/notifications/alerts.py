"""One place to alert a person: in-app notification plus optional Telegram."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.notifications.service import create_notification
from app.notifications.telegram import send_telegram
from app.users.models import User


def alert_user(
    db: Session,
    user_id: UUID,
    notification_type: str,
    title: str,
    message: str,
    related_entity_id: UUID | None = None,
) -> dict:
    create_notification(
        db=db, user_id=user_id, notification_type=notification_type,
        title=title, message=message, related_entity_id=related_entity_id,
    )
    user = db.get(User, user_id)
    sent = False
    if user is not None and user.telegram_chat_id:
        sent = send_telegram(user.telegram_chat_id, f"{title}\n\n{message}")
    return {"in_app": True, "telegram": sent}
