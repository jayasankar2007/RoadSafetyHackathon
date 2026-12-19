from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog


def record_audit(
    db: Session,
    actor_id: UUID,
    action: str,
    entity_type: str,
    entity_id: UUID,
    details: dict | None = None,
):
    """
    Add an audit record to the current transaction.
    The caller commits the transaction after the business action.
    """

    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )

    db.add(entry)
    db.flush()

    return entry


def list_audit_logs(
    db: Session,
    limit: int = 100,
    offset: int = 0,
    action: str | None = None,
    entity_type: str | None = None,
):
    query = select(AuditLog)

    if action:
        query = query.where(AuditLog.action == action)

    if entity_type:
        query = query.where(
            AuditLog.entity_type == entity_type
        )

    query = (
        query
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    )

    return db.scalars(query).all()