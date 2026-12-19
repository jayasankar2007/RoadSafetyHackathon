from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db

from app.referrals.schemas import (
    ReferralCreate,
    ReferralDecision,
    ReferralDispatch,
    ReferralResponse,
)

from app.referrals.service import (
    create_referral,
    list_incoming_referrals,
    list_outgoing_referrals,
    accept_referral,
    decline_referral,
    dispatch_referral,
    confirm_arrival,
    complete_referral,
    ReferralNotFound,
    ReferralForbidden,
    ReferralConflict,
)

from app.clinical.service import ClinicalNotFound, ClinicalForbidden


router = APIRouter(
    prefix="/referrals",
    tags=["Referral Management"],
)


def handle_error(exc):
    if isinstance(exc, (ReferralNotFound, ClinicalNotFound)):
        raise HTTPException(status_code=404, detail=str(exc))

    if isinstance(exc, (ReferralForbidden, ClinicalForbidden)):
        raise HTTPException(status_code=403, detail=str(exc))

    if isinstance(exc, ReferralConflict):
        raise HTTPException(status_code=409, detail=str(exc))

    raise exc


@router.post(
    "",
    response_model=ReferralResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_new_referral(
    payload: ReferralCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return create_referral(
            db=db,
            case_id=payload.case_id,
            receiving_hospital_id=payload.receiving_hospital_id,
            referral_reason=payload.referral_reason,
            user=current_user,
        )
    except (
        ReferralNotFound,
        ReferralForbidden,
        ReferralConflict,
        ClinicalNotFound,
        ClinicalForbidden,
    ) as exc:
        handle_error(exc)


@router.get(
    "/incoming",
    response_model=list[ReferralResponse],
)
def get_incoming_referrals(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("receiving_hospital")),
):
    return list_incoming_referrals(db, current_user)


@router.get(
    "/outgoing",
    response_model=list[ReferralResponse],
)
def get_outgoing_referrals(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    return list_outgoing_referrals(db, current_user)


@router.post(
    "/{referral_id}/accept",
    response_model=ReferralResponse,
)
def accept_incoming_referral(
    referral_id: UUID,
    payload: ReferralDecision,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("receiving_hospital")),
):
    try:
        return accept_referral(
            db, referral_id, payload.response, current_user
        )
    except (
        ReferralNotFound,
        ReferralForbidden,
        ReferralConflict,
    ) as exc:
        handle_error(exc)


@router.post(
    "/{referral_id}/decline",
    response_model=ReferralResponse,
)
def decline_incoming_referral(
    referral_id: UUID,
    payload: ReferralDecision,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("receiving_hospital")),
):
    try:
        return decline_referral(
            db, referral_id, payload.response, current_user
        )
    except (
        ReferralNotFound,
        ReferralForbidden,
        ReferralConflict,
    ) as exc:
        handle_error(exc)


@router.post(
    "/{referral_id}/dispatch",
    response_model=ReferralResponse,
)
def dispatch_patient(
    referral_id: UUID,
    payload: ReferralDispatch,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return dispatch_referral(
            db, referral_id, payload.dispatch_notes, current_user
        )
    except (
        ReferralNotFound,
        ReferralForbidden,
        ReferralConflict,
    ) as exc:
        handle_error(exc)


@router.post(
    "/{referral_id}/arrival",
    response_model=ReferralResponse,
)
def record_patient_arrival(
    referral_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("receiving_hospital")),
):
    try:
        return confirm_arrival(db, referral_id, current_user)
    except (
        ReferralNotFound,
        ReferralForbidden,
        ReferralConflict,
    ) as exc:
        handle_error(exc)


@router.post(
    "/{referral_id}/complete",
    response_model=ReferralResponse,
)
def mark_referral_completed(
    referral_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("receiving_hospital")),
):
    try:
        return complete_referral(db, referral_id, current_user)
    except (
        ReferralNotFound,
        ReferralForbidden,
        ReferralConflict,
    ) as exc:
        handle_error(exc)

@router.get("/{referral_id}/summary")
def get_referral_summary(
    referral_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("receiving_hospital", "duty_doctor")),
):
    """Incoming-patient summary for the receiving hospital screen."""
    from sqlalchemy import select

    from app.clinical.models import ClinicalCase, Patient
    from app.consultations.models import Consultation
    from app.consultations.ranking import estimate_travel_minutes
    from app.consultations.routes import _latest_assessment
    from app.organizations.models import Hospital, HospitalMembership
    from app.referrals.models import Referral

    referral = db.get(Referral, referral_id)
    if referral is None:
        raise HTTPException(status_code=404, detail="Referral not found.")
    member_of = set(db.scalars(select(HospitalMembership.hospital_id).where(
        HospitalMembership.user_id == current_user.id,
        HospitalMembership.is_active.is_(True))).all())
    if not member_of & {referral.receiving_hospital_id,
                        referral.referring_hospital_id}:
        raise HTTPException(status_code=403,
                            detail="This referral is not for your hospital.")
    case = db.get(ClinicalCase, referral.case_id)
    patient = db.get(Patient, case.patient_id)
    origin = db.get(Hospital, referral.referring_hospital_id)
    destination = db.get(Hospital, referral.receiving_hospital_id)
    decision = db.scalar(select(Consultation).where(
        Consultation.case_id == case.id, Consultation.status == "responded")
        .order_by(Consultation.responded_at.desc()))
    return {
        "referral": ReferralResponse.model_validate(referral),
        "case_token": f"RR-{str(case.id)[:8].upper()}",
        "patient": {"code": patient.patient_code,
                    "age_years": patient.age_years, "sex": patient.sex},
        "injury_mechanism": case.injury_mechanism,
        "from_hospital": origin.name,
        "to_hospital": destination.name,
        "travel_minutes": round(estimate_travel_minutes(origin, destination)),
        "assessment": _latest_assessment(db, case.id),
        "specialist_instructions": decision.instructions if decision else None,
    }
