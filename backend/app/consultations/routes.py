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
    SpecialistRevision,
)
from app.consultations.workflow import (
    WorkflowConflict,
    WorkflowForbidden,
    WorkflowNotFound,
    decide,
    process_overdue,
    request_specialist,
    revise_decision,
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
    from app.referrals.models import Referral

    locked = db.scalar(select(Referral).where(
        Referral.case_id == case.id,
        Referral.status.in_(("dispatched", "arrived", "completed"))))
    return {
        "can_revise": (c.status == "responded" and locked is None
                       and current_user.id == c.assigned_to),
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
    step_order = {"WATCH_CHECK": -2, "WATCH_ESCALATED": -1,
                  "SPECIALIST_ALERTED": 0, "SPECIALIST_TIMEOUT": 1,
                  "SPECIALIST_DECISION": 2, "SPECIALIST_FALLBACK": 3,
                  "WATCH_STARTED": 3, "WATCH_CLOSED": 4,
                  "DECISION_REVISED": 2.5, "REFERRAL_CANCELLED": 3,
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


# --------------------------------------------------------------------------
# Safety net for retained patients
# --------------------------------------------------------------------------

def _watch_dict(w) -> dict | None:
    if w is None:
        return None
    return {"id": w.id, "status": w.status, "reason": w.reason,
            "interval_minutes": w.interval_minutes, "last_gcs": w.last_gcs,
            "last_check_at": w.last_check_at, "next_due_at": w.next_due_at,
            "checks_done": w.checks_done, "missed_alerts": w.missed_alerts,
            "closed_reason": w.closed_reason, "created_at": w.created_at}


@router.get("/cases/{case_id}/watch")
def get_case_watch(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    """The latest safety-net watch for this case (or null)."""
    from app.consultations.models import RetainedWatch

    try:
        get_case(db, current_user.id, case_id)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)
    return _watch_dict(db.scalar(
        select(RetainedWatch).where(RetainedWatch.case_id == case_id)
        .order_by(RetainedWatch.created_at.desc())))


@router.post("/cases/{case_id}/watch/close")
def stop_case_watch(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    """Stop re-check reminders, e.g. the patient was discharged."""
    from app.consultations.watch import close_watch

    try:
        get_case(db, current_user.id, case_id)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)
    watch = close_watch(db, case_id, current_user.id,
                        f"Patient discharged by {current_user.full_name}")
    if watch is None:
        raise HTTPException(status_code=404, detail="No active safety net.")
    case = get_case(db, current_user.id, case_id)
    case.case_status = "closed"
    db.commit()
    return _watch_dict(watch)


@router.get("/cases/{case_id}/referral-letter")
def download_referral_letter(
    case_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("duty_doctor")),
):
    """One-page PDF referral record for this case."""
    from datetime import datetime, timezone

    from fastapi.responses import Response

    from app.clinical.models import Patient
    from app.consultations.letter import build_letter
    from app.consultations.models import Consultation
    from app.referrals.models import Referral

    try:
        case = get_case(db, current_user.id, case_id)
    except (ClinicalNotFound, ClinicalForbidden) as exc:
        handle_error(exc)
    patient = db.get(Patient, case.patient_id)
    origin = db.get(Hospital, case.originating_hospital_id)
    decided = db.scalar(select(Consultation).where(
        Consultation.case_id == case_id, Consultation.status == "responded")
        .order_by(Consultation.responded_at.desc()))
    decision = None
    if decided:
        dest = (db.get(Hospital, decided.destination_hospital_id)
                if decided.destination_hospital_id else None)
        decision = {
            "surgeon": db.get(User, decided.assigned_to).full_name,
            "decision": {"retain": "Retain here", "transfer": "Transfer",
                         "send_resource": "Send resource"}[decided.decision],
            "responded_at": decided.responded_at,
            "destination": dest.name if dest else None,
            "resource_type": decided.resource_type,
            "instructions": decided.instructions,
        }
    referral = db.scalar(select(Referral).where(Referral.case_id == case_id)
                         .order_by(Referral.created_at.desc()))
    ref = None
    if referral:
        ref = {"to": db.get(Hospital, referral.receiving_hospital_id).name,
               "status": referral.status,
               "response": referral.receiving_hospital_response,
               "reason": referral.referral_reason}
    token = f"RR-{str(case.id)[:8].upper()}"
    pdf = build_letter({
        "case_token": token,
        "patient": {"code": patient.patient_code,
                    "age_years": patient.age_years, "sex": patient.sex},
        "origin": origin.name, "mechanism": case.injury_mechanism,
        "incident_at": case.incident_at,
        "assessment": _latest_assessment(db, case_id),
        "decision": decision, "referral": ref,
        "timeline": get_case_timeline(case_id, db, current_user),
        "doctor": current_user.full_name,
        "generated_at": datetime.now(timezone.utc),
    })
    return Response(content=pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="referral-{token}.pdf"'})



@router.post(
    "/{consultation_id}/revise",
    response_model=ConsultationResponse,
)
def revise_specialist_decision(
    consultation_id: UUID,
    payload: SpecialistRevision,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("neurosurgeon")),
):
    """Change a decision until the ambulance leaves. The original stays in
    the record; a cancelled transfer tells the hospital to stand down."""
    try:
        return revise_decision(db, consultation_id, current_user,
                               payload.decision, payload.reason,
                               payload.instructions,
                               payload.destination_hospital_id,
                               payload.resource_type)
    except WORKFLOW_ERRORS as exc:
        handle_error(exc)
