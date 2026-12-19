from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.database.session import get_db

from app.consultations.schemas import (
    ConsultationCreate,
    ConsultationResponseSubmit,
    ConsultationResponse,
)

from app.consultations.service import (
    create_consultation,
    list_case_consultations,
    list_assigned_consultations,
    submit_consultation_response,
    ConsultationNotFound,
    ConsultationForbidden,
    ConsultationConflict,
)

from app.clinical.service import ClinicalNotFound, ClinicalForbidden, get_case
from app.consultations.models import OnCallRoster
from app.consultations.ranking import rank_specialists
from app.consultations.schemas import (
    AvailabilityUpdate,
    RosterCreate,
    RosterResponse,
    SpecialistDecision,
    SpecialistRequest,
)
from app.consultations.workflow import (
    WorkflowConflict,
    WorkflowForbidden,
    WorkflowNotFound,
    decide,
    process_overdue,
    request_specialist,
)
from app.organizations.models import Hospital
from app.users.models import User
from sqlalchemy import select


router = APIRouter(
    prefix="/consultations",
    tags=["Neurosurgeon Consultations"],
)


def handle_error(exc):
    if isinstance(exc, (ConsultationNotFound, ClinicalNotFound,
                        WorkflowNotFound)):
        raise HTTPException(status_code=404, detail=str(exc))

    if isinstance(exc, (ConsultationForbidden, ClinicalForbidden,
                        WorkflowForbidden)):
        raise HTTPException(status_code=403, detail=str(exc))

    if isinstance(exc, (ConsultationConflict, WorkflowConflict)):
        raise HTTPException(status_code=409, detail=str(exc))

    raise exc


@router.post(
    "",
    response_model=ConsultationResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_consultation(
    payload: ConsultationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return create_consultation(
            db=db,
            case_id=payload.case_id,
            neurosurgeon_id=payload.neurosurgeon_id,
            question=payload.question,
            user=current_user,
        )
    except (
        ConsultationNotFound,
        ConsultationForbidden,
        ClinicalNotFound,
        ClinicalForbidden,
    ) as exc:
        handle_error(exc)


@router.get(
    "/my-assignments",
    response_model=list[ConsultationResponse],
)
def get_my_consultations(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon")),
):
    return list_assigned_consultations(db, current_user)


@router.get(
    "/cases/{case_id}",
    response_model=list[ConsultationResponse],
)
def get_case_consultations(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    try:
        return list_case_consultations(db, case_id, current_user)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)


@router.post(
    "/{consultation_id}/respond",
    response_model=ConsultationResponse,
)
def respond_to_consultation(
    consultation_id: UUID,
    payload: ConsultationResponseSubmit,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon")),
):
    try:
        return submit_consultation_response(
            db=db,
            consultation_id=consultation_id,
            response=payload.response,
            user=current_user,
        )
    except (
        ConsultationNotFound,
        ConsultationForbidden,
        ConsultationConflict,
    ) as exc:
        handle_error(exc)


# --------------------------------------------------------------------------
# Specialist workflow: automatic selection, three-way decision, escalation
# --------------------------------------------------------------------------

WORKFLOW_ERRORS = (WorkflowNotFound, WorkflowForbidden, WorkflowConflict,
                   ClinicalNotFound, ClinicalForbidden)


@router.get("/ranking/{case_id}")
def preview_specialist_ranking(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor", "district_coordinator")),
):
    """Show which on-call neurosurgeons would be alerted, in order, and why."""
    try:
        case = get_case(db, current_user.id, case_id)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)
    origin = db.get(Hospital, case.originating_hospital_id)
    return [r.as_dict() for r in rank_specialists(db, origin)]


@router.post(
    "/request",
    response_model=list[ConsultationResponse],
    status_code=status.HTTP_201_CREATED,
)
def request_specialist_decision(
    payload: SpecialistRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    """Alert the best on-call neurosurgeon (top few at once if critical).

    Returns an empty list when nobody is available: the case has then been
    sent straight to the nearest neurosurgical hub as a fallback referral.
    """
    try:
        return request_specialist(db, payload.case_id, current_user,
                                  payload.question, payload.urgency)
    except WORKFLOW_ERRORS as exc:
        handle_error(exc)


@router.post(
    "/{consultation_id}/decision",
    response_model=ConsultationResponse,
)
def submit_specialist_decision(
    consultation_id: UUID,
    payload: SpecialistDecision,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon")),
):
    """Retain, Transfer (to a named hospital) or Send resource."""
    try:
        return decide(db, consultation_id, current_user, payload.decision,
                      payload.instructions, payload.destination_hospital_id,
                      payload.resource_type)
    except WORKFLOW_ERRORS as exc:
        handle_error(exc)


@router.post("/escalations/run")
def run_escalations_now(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("admin", "district_coordinator")),
):
    """Run the escalation check immediately (the timer also runs it)."""
    return process_overdue(db)


@router.get("/roster", response_model=list[RosterResponse])
def list_roster(
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("admin", "district_coordinator",
                                       "duty_doctor")),
):
    return db.scalars(
        select(OnCallRoster).order_by(OnCallRoster.starts_at.desc())
    ).all()


@router.post("/roster", response_model=RosterResponse,
             status_code=status.HTTP_201_CREATED)
def add_roster_shift(
    payload: RosterCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("admin", "district_coordinator")),
):
    if payload.ends_at <= payload.starts_at:
        raise HTTPException(status_code=422,
                            detail="Shift must end after it starts.")
    if db.get(User, payload.user_id) is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if db.get(Hospital, payload.hospital_id) is None:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    shift = OnCallRoster(**payload.model_dump())
    db.add(shift)
    db.commit()
    db.refresh(shift)
    return shift


@router.patch("/roster/me/availability")
def set_my_availability(
    payload: AvailabilityUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon")),
):
    """A neurosurgeon marks themself available or busy (e.g. in theatre)."""
    shifts = db.scalars(select(OnCallRoster).where(
        OnCallRoster.user_id == current_user.id)).all()
    for shift in shifts:
        shift.is_available = payload.is_available
    db.commit()
    return {"updated_shifts": len(shifts),
            "is_available": payload.is_available}
