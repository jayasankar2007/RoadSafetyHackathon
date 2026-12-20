
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.clinical.service import get_case
from app.organizations.models import Hospital, HospitalMembership
from app.referrals.models import Referral
from app.notifications.service import create_notification


# Case status and doctor alert for each referral step.
CASE_STATUS_FOR_REFERRAL = {
    "accepted": "referral_in_progress",
    "declined": "open",
    "dispatched": "referral_in_progress",
    "arrived": "transferred",
    "completed": "transferred",
}

DOCTOR_ALERT = {
    "accepted": ("Transfer accepted", "The receiving hospital accepted. "
                 "Dispatch the ambulance when the patient is ready."),
    "declined": ("Transfer declined", "The receiving hospital declined. "
                 "Ask the neurosurgeon or coordinator for another destination."),
    "arrived": ("Patient arrived", "The patient has reached the receiving "
                "hospital."),
    "completed": ("Handover complete", "The receiving hospital has completed "
                  "the handover."),
}


def _sync_case(db: Session, referral: Referral, new_status: str) -> None:
    """Keep the case status in step with its referral and tell the doctor."""
    from app.clinical.models import ClinicalCase

    case = db.get(ClinicalCase, referral.case_id)
    if case is not None and new_status in CASE_STATUS_FOR_REFERRAL:
        case.case_status = CASE_STATUS_FOR_REFERRAL[new_status]
    if new_status in DOCTOR_ALERT:
        hospital = db.get(Hospital, referral.receiving_hospital_id)
        title, message = DOCTOR_ALERT[new_status]
        token = f"RR-{str(referral.case_id)[:8].upper()}"
        create_notification(
            db=db, user_id=referral.created_by,
            notification_type=f"referral_{new_status}",
            title=f"Case {token}: {title.lower()} by {hospital.name}"
            if new_status in ("accepted", "declined")
            else f"Case {token}: {title.lower()}",
            message=message + (f"\nHospital: {referral.receiving_hospital_response}"
                               if referral.receiving_hospital_response else ""),
            related_entity_id=referral.id,
        )

class ReferralNotFound(Exception):
    pass


class ReferralForbidden(Exception):
    pass


class ReferralConflict(Exception):
    pass


def verify_hospital_membership(
    db: Session,
    user_id: UUID,
    hospital_id: UUID,
):
    membership = db.scalar(
        select(HospitalMembership).where(
            HospitalMembership.user_id == user_id,
            HospitalMembership.hospital_id == hospital_id,
            HospitalMembership.is_active.is_(True),
        )
    )

    if membership is None:
        raise ReferralForbidden(
            "You do not have active membership at this hospital."
        )

    hospital = db.scalar(
        select(Hospital).where(
            Hospital.id == hospital_id,
            Hospital.is_active.is_(True),
        )
    )

    if hospital is None:
        raise ReferralNotFound("Hospital not found or inactive.")

    return hospital


def get_referral(
    db: Session,
    referral_id: UUID,
):
    referral = db.scalar(
        select(Referral).where(Referral.id == referral_id)
    )

    if referral is None:
        raise ReferralNotFound("Referral not found.")

    return referral


def verify_hospital_membership_for_target(
    db: Session,
    hospital_id: UUID,
):
    hospital = db.scalar(
        select(Hospital).where(
            Hospital.id == hospital_id,
            Hospital.is_active.is_(True),
        )
    )

    if hospital is None:
        raise ReferralNotFound(
            "Selected receiving hospital does not exist or is inactive."
        )

    return hospital


def create_referral(
    db: Session,
    case_id: UUID,
    receiving_hospital_id: UUID,
    referral_reason: str,
    user,
):
    case = get_case(db, user.id, case_id)

    referring_hospital_id = case.originating_hospital_id

    verify_hospital_membership(
        db,
        user.id,
        referring_hospital_id,
    )

    receiving_hospital = verify_hospital_membership_for_target(
        db,
        receiving_hospital_id,
    )

    if receiving_hospital.id == referring_hospital_id:
        raise ReferralConflict(
            "Receiving hospital must differ from referring hospital."
        )

    referral = Referral(
        case_id=case_id,
        referring_hospital_id=referring_hospital_id,
        receiving_hospital_id=receiving_hospital_id,
        created_by=user.id,
        referral_reason=referral_reason,
        status="pending",
    )

    db.add(referral)
    db.flush()

    record_audit(
        db=db,
        actor_id=user.id,
        action="REFERRAL_CREATED",
        entity_type="referral",
        entity_id=referral.id,
        details={
            "status": "pending",
            "receiving_hospital_id": str(receiving_hospital_id),
        },
    )

    db.commit()
    db.refresh(referral)

    return referral


def list_incoming_referrals(
    db: Session,
    user,
):
    memberships = db.scalars(
        select(HospitalMembership).where(
            HospitalMembership.user_id == user.id,
            HospitalMembership.is_active.is_(True),
        )
    ).all()

    hospital_ids = [
        membership.hospital_id for membership in memberships
    ]

    if not hospital_ids:
        return []

    return db.scalars(
        select(Referral)
        .where(Referral.receiving_hospital_id.in_(hospital_ids))
        .order_by(Referral.created_at.desc())
    ).all()


def list_outgoing_referrals(
    db: Session,
    user,
):
    memberships = db.scalars(
        select(HospitalMembership).where(
            HospitalMembership.user_id == user.id,
            HospitalMembership.is_active.is_(True),
        )
    ).all()

    hospital_ids = [
        membership.hospital_id for membership in memberships
    ]

    if not hospital_ids:
        return []

    return db.scalars(
        select(Referral)
        .where(Referral.referring_hospital_id.in_(hospital_ids))
        .order_by(Referral.created_at.desc())
    ).all()


def accept_referral(
    db: Session,
    referral_id: UUID,
    response: str,
    user,
):
    referral = get_referral(db, referral_id)

    verify_hospital_membership(
        db,
        user.id,
        referral.receiving_hospital_id,
    )

    if referral.status != "pending":
        raise ReferralConflict(
            "Only pending referrals can be accepted."
        )

    referral.status = "accepted"
    referral.receiving_hospital_response = response
    _sync_case(db, referral, "accepted")
    referral.reviewed_by = user.id
    referral.reviewed_at = datetime.now(timezone.utc)

    record_audit(
        db=db,
        actor_id=user.id,
        action="REFERRAL_ACCEPTED",
        entity_type="referral",
        entity_id=referral.id,
        details={"status": "accepted"},
    )

    db.commit()
    db.refresh(referral)

    return referral


def decline_referral(
    db: Session,
    referral_id: UUID,
    response: str,
    user,
):
    referral = get_referral(db, referral_id)

    verify_hospital_membership(
        db,
        user.id,
        referral.receiving_hospital_id,
    )

    if referral.status != "pending":
        raise ReferralConflict(
            "Only pending referrals can be declined."
        )

    referral.status = "declined"
    referral.receiving_hospital_response = response
    _sync_case(db, referral, "declined")
    referral.reviewed_by = user.id
    referral.reviewed_at = datetime.now(timezone.utc)

    record_audit(
        db=db,
        actor_id=user.id,
        action="REFERRAL_DECLINED",
        entity_type="referral",
        entity_id=referral.id,
        details={"status": "declined"},
    )

    db.commit()
    db.refresh(referral)

    return referral


def dispatch_referral(
    db: Session,
    referral_id: UUID,
    dispatch_notes: str | None,
    user,
):
    referral = get_referral(db, referral_id)

    verify_hospital_membership(
        db,
        user.id,
        referral.referring_hospital_id,
    )

    if referral.status != "accepted":
        raise ReferralConflict(
            "Only accepted referrals can be dispatched."
        )

    referral.status = "dispatched"
    _sync_case(db, referral, "dispatched")
    referral.dispatched_at = datetime.now(timezone.utc)
    referral.dispatch_notes = dispatch_notes

    record_audit(
        db=db,
        actor_id=user.id,
        action="REFERRAL_DISPATCHED",
        entity_type="referral",
        entity_id=referral.id,
        details={"status": "dispatched"},
    )

    db.commit()
    db.refresh(referral)

    return referral


def confirm_arrival(
    db: Session,
    referral_id: UUID,
    user,
):
    referral = get_referral(db, referral_id)

    verify_hospital_membership(
        db,
        user.id,
        referral.receiving_hospital_id,
    )

    if referral.status != "dispatched":
        raise ReferralConflict(
            "Only dispatched referrals can have arrival confirmed."
        )

    referral.status = "arrived"
    _sync_case(db, referral, "arrived")
    referral.arrived_at = datetime.now(timezone.utc)

    record_audit(
        db=db,
        actor_id=user.id,
        action="REFERRAL_ARRIVED",
        entity_type="referral",
        entity_id=referral.id,
        details={"status": "arrived"},
    )

    db.commit()
    db.refresh(referral)

    return referral


def complete_referral(
    db: Session,
    referral_id: UUID,
    user,
):
    referral = get_referral(db, referral_id)

    verify_hospital_membership(
        db,
        user.id,
        referral.receiving_hospital_id,
    )

    if referral.status != "arrived":
        raise ReferralConflict(
            "Only referrals with confirmed arrival can be completed."
        )

    referral.status = "completed"
    _sync_case(db, referral, "completed")
    referral.completed_at = datetime.now(timezone.utc)

    record_audit(
        db=db,
        actor_id=user.id,
        action="REFERRAL_COMPLETED",
        entity_type="referral",
        entity_id=referral.id,
        details={"status": "completed"},
    )

    db.commit()
    db.refresh(referral)

    return referral
