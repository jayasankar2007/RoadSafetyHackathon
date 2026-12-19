from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.sync.models import SyncOperation


class SyncConflict(Exception):
    pass


class SyncValidationError(Exception):
    pass


ALLOWED_OPERATIONS = {
    "create_patient",
    "create_case",
    "add_observation",
}


def process_sync_batch(db: Session, operations: list, user):
    results = []

    for operation in operations:
        existing = db.scalar(
            select(SyncOperation).where(
                SyncOperation.user_id == user.id,
                SyncOperation.idempotency_key
                == operation.idempotency_key,
            )
        )

        if existing:
            if (
                existing.operation_type != operation.operation_type
                or existing.payload != operation.payload
            ):
                raise SyncConflict(
                    "Idempotency key was already used with different data."
                )

            results.append(existing)
            continue

        if operation.operation_type not in ALLOWED_OPERATIONS:
            raise SyncValidationError("Unsupported offline operation.")

        record = SyncOperation(
            user_id=user.id,
            idempotency_key=operation.idempotency_key,
            operation_type=operation.operation_type,
            payload=operation.payload,
            status="queued_for_processing",
            result={
                "message": (
                    "Operation received. It has not yet changed "
                    "the clinical record."
                )
            },
        )

        db.add(record)

        try:
            db.commit()
            db.refresh(record)
        except IntegrityError:
            db.rollback()

            existing = db.scalar(
                select(SyncOperation).where(
                    SyncOperation.user_id == user.id,
                    SyncOperation.idempotency_key
                    == operation.idempotency_key,
                )
            )

            if existing is None:
                raise

            if (
                existing.operation_type != operation.operation_type
                or existing.payload != operation.payload
            ):
                raise SyncConflict(
                    "Idempotency key was already used with different data."
                )

            record = existing

        results.append(record)

    return results


def list_sync_operations(db: Session, user):
    return db.scalars(
        select(SyncOperation)
        .where(SyncOperation.user_id == user.id)
        .order_by(SyncOperation.created_at.desc())
    ).all()