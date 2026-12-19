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