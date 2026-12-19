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


# --------------------------------------------------------------------------
# Read models for the screens: case card and timeline
# --------------------------------------------------------------------------

def _latest_assessment(db: Session, case_id: UUID) -> dict | None:
    from app.decision_support.models import DecisionEvaluation

    evaluation = db.scalar(
        select(DecisionEvaluation)
        .where(DecisionEvaluation.case_id == case_id)
        .order_by(DecisionEvaluation.created_at.desc()))
    if evaluation is None:
        return None
    result = next((a.get("assessment") for a in evaluation.actions
                   if isinstance(a, dict) and a.get("assessment")), None)
    return {"input": evaluation.input_data.get("head_injury"),
            "result": result, "note": evaluation.clinician_note,
            "created_at": evaluation.created_at}


def _hospital_brief(h: Hospital | None) -> dict | None:
    if h is None:
        return None
    return {"id": h.id, "name": h.name, "has_neurosurgeon": h.has_neurosurgeon,
            "ct_available": h.ct_available, "ot_available": h.ot_available,
            "icu_beds_available": h.icu_beds_available,
            "latitude": h.latitude, "longitude": h.longitude}


@router.get("/{consultation_id}/details")
def get_consultation_details(
    consultation_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon", "duty_doctor")),
):
    """Everything the neurosurgeon's case card needs, in one call."""
    from app.clinical.models import ClinicalCase, Patient
    from app.consultations.models import Consultation
    from app.consultations.ranking import estimate_travel_minutes

    c = db.get(Consultation, consultation_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Consultation not found.")
    if current_user.id not in (c.assigned_to, c.requested_by):
        raise HTTPException(status_code=403,
                            detail="You are not part of this consultation.")
    case = db.get(ClinicalCase, c.case_id)
    patient = db.get(Patient, case.patient_id)
    origin = db.get(Hospital, case.originating_hospital_id)
    requester = db.get(User, c.requested_by)
    hubs = db.scalars(select(Hospital).where(
        Hospital.is_active.is_(True), Hospital.id != origin.id)).all()
    destinations = sorted(
        ({**_hospital_brief(h),
          "travel_minutes": round(estimate_travel_minutes(origin, h))}
         for h in hubs),
        key=lambda d: (not d["has_neurosurgeon"], d["travel_minutes"]))
    return {
        "consultation": ConsultationResponse.model_validate(c),
        "case": {"id": case.id, "status": case.case_status,
                 "injury_mechanism": case.injury_mechanism,
                 "clinical_summary": case.clinical_summary,
                 "incident_at": case.incident_at, "created_at": case.created_at},
        "patient": {"code": patient.patient_code, "age_years": patient.age_years,
                    "sex": patient.sex},
        "origin_hospital": _hospital_brief(origin),
        "requested_by": {"id": requester.id, "full_name": requester.full_name},
        "assessment": _latest_assessment(db, case.id),
        "destinations": destinations,
    }


@router.get("/cases/{case_id}/timeline")
def get_case_timeline(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    """Time-stamped record of every step for one case (the legal record)."""
    from app.audit.models import AuditLog
    from app.consultations.models import Consultation
    from app.referrals.models import Referral

    try:
        get_case(db, current_user.id, case_id)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)
    ids = {case_id}
    ids |= set(db.scalars(select(Consultation.id).where(
        Consultation.case_id == case_id)).all())
    ids |= set(db.scalars(select(Referral.id).where(
        Referral.case_id == case_id)).all())
    # Steps in one transaction share a timestamp; keep them in workflow order.
    step_order = {"SPECIALIST_ALERTED": 0, "SPECIALIST_TIMEOUT": 1,
                  "SPECIALIST_DECISION": 2, "SPECIALIST_FALLBACK": 3,
                  "REFERRAL_CREATED": 4, "REFERRAL_ACCEPTED": 5,
                  "REFERRAL_DECLINED": 5, "REFERRAL_DISPATCHED": 6,
                  "REFERRAL_ARRIVED": 7, "REFERRAL_COMPLETED": 8}
    entries = sorted(
        db.scalars(select(AuditLog).where(AuditLog.entity_id.in_(ids))).all(),
        key=lambda e: (e.created_at, step_order.get(e.action, 9)))
    names = {u.id: u.full_name for u in db.scalars(select(User).where(
        User.id.in_({e.actor_id for e in entries}))).all()} if entries else {}
    return [{"at": e.created_at, "action": e.action,
             "entity_type": e.entity_type, "entity_id": e.entity_id,
             "actor": names.get(e.actor_id), "details": e.details}
            for e in entries]
