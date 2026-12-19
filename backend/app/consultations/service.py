from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clinical.service import get_case
from app.consultations.models import Consultation
from app.organizations.models import HospitalMembership
from app.users.models import User, UserRole, Role


class ConsultationNotFound(Exception):
    pass


class ConsultationForbidden(Exception):
    pass


class ConsultationConflict(Exception):
    pass


def verify_neurosurgeon(db: Session, user_id: UUID):
    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.is_active.is_(True),
        )
    )

    if user is None:
        raise ConsultationNotFound("Neurosurgeon account not found.")

    role_exists = db.scalar(
        select(UserRole)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            UserRole.user_id == user_id,
            Role.name == "neurosurgeon",
        )
    )

    if role_exists is None:
        raise ConsultationForbidden(
            "Selected user does not have the neurosurgeon role."
        )

    return user


def create_consultation(
    db: Session,
    case_id: UUID,
    neurosurgeon_id: UUID,
    question: str,
    user,
):
    # The requesting duty doctor must have access to the case.
    get_case(db, user.id, case_id)

    verify_neurosurgeon(db, neurosurgeon_id)

    consultation = Consultation(
        case_id=case_id,
        requested_by=user.id,
        assigned_to=neurosurgeon_id,
        question=question,
        status="pending",
    )

    db.add(consultation)
    db.commit()
    db.refresh(consultation)

    return consultation


def list_case_consultations(
    db: Session,
    case_id: UUID,
    user,
):
    get_case(db, user.id, case_id)

    return db.scalars(
        select(Consultation)
        .where(Consultation.case_id == case_id)
        .order_by(Consultation.created_at.desc())
    ).all()


def list_assigned_consultations(db: Session, user):
    return db.scalars(
        select(Consultation)
        .where(Consultation.assigned_to == user.id)
        .order_by(Consultation.created_at.desc())
    ).all()


def submit_consultation_response(
    db: Session,
    consultation_id: UUID,
    response: str,
    user,
):
    consultation = db.scalar(
        select(Consultation).where(
            Consultation.id == consultation_id
        )
    )

    if consultation is None:
        raise ConsultationNotFound("Consultation not found.")

    if consultation.assigned_to != user.id:
        raise ConsultationForbidden(
            "You are not assigned to this consultation."
        )

    if consultation.status != "pending":
        raise ConsultationConflict(
            "This consultation has already been answered."
        )

    consultation.response = response
    consultation.status = "responded"
    consultation.responded_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(consultation)

    return consultation