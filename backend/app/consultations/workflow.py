"""Specialist workflow: request, three-way decision, escalation, fallback.

request_specialist  - pick the best on-call neurosurgeon (or the top few at
                      once for critical cases) and alert them.
decide              - the neurosurgeon taps Retain, Transfer or Send resource.
                      In a broadcast group the first reply wins; the others are
                      told it is taken.
process_overdue     - run every ESCALATION_CHECK_SECONDS. A request with no
                      reply by its deadline alerts the next-ranked surgeon.
                      After ESCALATION_MAX_LEVEL rounds with no reply, the case
                      falls back to transfer to the nearest neurosurgical hub.

Every step is written to the audit log with a timestamp.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.clinical.models import ClinicalCase
from app.clinical.service import get_case
from app.consultations.models import Consultation, OnCallRoster
from app.consultations.ranking import (
    RankedSpecialist,
    estimate_travel_minutes,
    rank_specialists,
)
from app.core.config import settings
from app.notifications.alerts import alert_user
from app.organizations.models import Hospital, HospitalMembership
from app.referrals.models import Referral

DECISIONS = ("retain", "transfer", "send_resource")
URGENCIES = ("critical", "urgent", "routine")


class WorkflowError(Exception):
    pass


class WorkflowNotFound(WorkflowError):
    pass


class WorkflowForbidden(WorkflowError):
    pass


class WorkflowConflict(WorkflowError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _case_token(case: ClinicalCase) -> str:
    return f"RR-{str(case.id)[:8].upper()}"


def _deadline(now: datetime) -> datetime:
    return now + timedelta(minutes=settings.ESCALATION_MINUTES)


def _alert_specialist(db: Session, consultation: Consultation,
                      case: ClinicalCase, origin: Hospital,
                      broadcast: bool) -> None:
    token = _case_token(case)
    lead = "CRITICAL" if consultation.urgency == "critical" else "Head injury"
    extra = (" Sent to several surgeons: first to reply takes the case."
             if broadcast else "")
    alert_user(
        db, consultation.assigned_to, "consultation_request",
        f"{lead}: case {token} from {origin.name}",
        f"{consultation.question}\n\nReply within "
        f"{settings.ESCALATION_MINUTES:g} min: Retain / Transfer / Send resource."
        f"{extra}\nOpen: {settings.APP_PUBLIC_URL}/specialist/{consultation.id}",
        consultation.id,
    )


def _create_consultations(
    db: Session, case: ClinicalCase, origin: Hospital, requested_by: UUID,
    question: str, urgency: str, targets: list[RankedSpecialist],
    group_id: UUID, level: int, now: datetime,
) -> list[Consultation]:
    mode = "broadcast" if len(targets) > 1 else "sequential"
    created = []
    for target in targets:
        c = Consultation(
            case_id=case.id, requested_by=requested_by,
            assigned_to=target.user_id, question=question, status="pending",
            urgency=urgency, mode=mode, group_id=group_id,
            escalation_level=level, deadline_at=_deadline(now),
            rank_score=target.score,
        )
        db.add(c)
        db.flush()
        roster = db.get(OnCallRoster, target.roster_id)
        if roster is not None:
            roster.last_alerted_at = now
        _alert_specialist(db, c, case, origin, broadcast=len(targets) > 1)
        record_audit(
            db, requested_by, "SPECIALIST_ALERTED", "consultation", c.id,
            {"case_id": str(case.id), "neurosurgeon_id": str(target.user_id),
             "hospital": target.hospital_name, "score": round(target.score, 3),
             "breakdown": {k: round(v, 3) for k, v in target.breakdown.items()},
             "escalation_level": level, "mode": mode,
             "deadline_at": c.deadline_at.isoformat()},
        )
        created.append(c)
    return created


def _tried_user_ids(db: Session, group_id: UUID) -> set[UUID]:
    return set(db.scalars(
        select(Consultation.assigned_to).where(
            Consultation.group_id == group_id)
    ).all())


def request_specialist(
    db: Session, case_id: UUID, user, question: str,
    urgency: str = "urgent", now: datetime | None = None,
) -> list[Consultation]:
    """Alert the best on-call neurosurgeon(s) for this case."""
    if urgency not in URGENCIES:
        raise WorkflowConflict(f"Urgency must be one of {URGENCIES}.")
    now = now or _now()
    case = get_case(db, user.id, case_id)
    origin = db.get(Hospital, case.originating_hospital_id)

    open_request = db.scalar(select(Consultation).where(
        Consultation.case_id == case.id, Consultation.status == "pending"))
    if open_request is not None:
        raise WorkflowConflict(
            "A specialist request is already waiting for this case.")

    ranked = rank_specialists(db, origin, now=now)
    group_id = uuid.uuid4()
    if not ranked:
        _fallback_to_hub(db, case, origin, user.id, group_id,
                         "No neurosurgeon is on call and available.", now)
        db.commit()
        return []

    size = settings.BROADCAST_SIZE if urgency == "critical" else 1
    created = _create_consultations(
        db, case, origin, user.id, question, urgency, ranked[:size],
        group_id, 0, now)
    case.case_status = "consultation_pending"
    db.commit()
    for c in created:
        db.refresh(c)
    return created


def decide(
    db: Session, consultation_id: UUID, user, decision: str,
    instructions: str | None = None,
    destination_hospital_id: UUID | None = None,
    resource_type: str | None = None, now: datetime | None = None,
) -> Consultation:
    """Record the neurosurgeon's Retain / Transfer / Send resource decision."""
    now = now or _now()
    if decision not in DECISIONS:
        raise WorkflowConflict(f"Decision must be one of {DECISIONS}.")

    consultation = db.scalar(
        select(Consultation).where(Consultation.id == consultation_id)
        .with_for_update())
    if consultation is None:
        raise WorkflowNotFound("Consultation not found.")
    if consultation.assigned_to != user.id:
        raise WorkflowForbidden("You are not assigned to this consultation.")
    if consultation.status != "pending":
        raise WorkflowConflict(
            f"This request is already {consultation.status.replace('_', ' ')}.")

    # Lock the whole broadcast group so only the first reply wins.
    if consultation.group_id is not None:
        group = db.scalars(
            select(Consultation).where(
                Consultation.group_id == consultation.group_id)
            .with_for_update()).all()
        if any(c.status == "responded" for c in group):
            raise WorkflowConflict("Another neurosurgeon already took this case.")
    else:
        group = [consultation]

    case = db.get(ClinicalCase, consultation.case_id)
    origin = db.get(Hospital, case.originating_hospital_id)

    if decision == "transfer":
        if destination_hospital_id is None:
            raise WorkflowConflict("Choose a destination hospital for transfer.")
        destination = db.get(Hospital, destination_hospital_id)
        if destination is None or not destination.is_active:
            raise WorkflowNotFound("Destination hospital not found or inactive.")
        if destination.id == origin.id:
            raise WorkflowConflict("Destination must differ from the referring "
                                   "hospital; choose Retain instead.")
    if decision == "send_resource" and not resource_type:
        raise WorkflowConflict("Say which resource to send "
                               "(e.g. blood units, remote guidance).")

    consultation.decision = decision
    consultation.instructions = instructions
    consultation.destination_hospital_id = (
        destination_hospital_id if decision == "transfer" else None)
    consultation.resource_type = (
        resource_type if decision == "send_resource" else None)
    consultation.response = instructions or decision
    consultation.status = "responded"
    consultation.responded_at = now

    for other in group:
        if other.id != consultation.id and other.status == "pending":
            other.status = "superseded"
            alert_user(db, other.assigned_to, "consultation_taken",
                       f"Case {_case_token(case)} taken",
                       "Another neurosurgeon has replied. No action needed.",
                       other.id)

    token = _case_token(case)
    labels = {"retain": "RETAIN here", "transfer": "TRANSFER",
              "send_resource": "SEND RESOURCE"}
    summary = labels[decision]
    referral = None
    if decision == "transfer":
        summary += f" to {destination.name}"
        referral = _create_referral(
            db, case, origin, destination, consultation.requested_by,
            f"Neurosurgeon decision ({user.full_name}): transfer. "
            f"{instructions or ''}".strip(), now)
        case.case_status = "referral_in_progress"
    elif decision == "send_resource":
        summary += f": {resource_type}"
        case.case_status = "open"
    else:
        case.case_status = "open"
        from app.consultations.watch import start_watch
        from app.decision_support.models import DecisionEvaluation

        last = db.scalar(select(DecisionEvaluation).where(
            DecisionEvaluation.case_id == case.id)
            .order_by(DecisionEvaluation.created_at.desc()))
        hi = (last.input_data or {}).get("head_injury") if last else None
        last_gcs = (hi["gcs_eye"] + hi["gcs_verbal"] + hi["gcs_motor"]
                    if hi else None)
        start_watch(db, case.id, consultation.requested_by,
                    "specialist_retain", last_gcs, now)

    alert_user(db, consultation.requested_by, "consultation_decision",
               f"Case {token}: {summary}",
               f"Decision by {user.full_name}."
               + (f"\nInstructions: {instructions}" if instructions else ""),
               consultation.id)

    record_audit(
        db, user.id, "SPECIALIST_DECISION", "consultation", consultation.id,
        {"case_id": str(case.id), "decision": decision,
         "destination_hospital_id": (str(destination_hospital_id)
                                     if decision == "transfer" else None),
         "resource_type": consultation.resource_type,
         "referral_id": str(referral.id) if referral else None,
         "minutes_to_decision": round(
             (now - consultation.created_at).total_seconds() / 60, 1)
         if consultation.created_at else None},
    )
    db.commit()
    db.refresh(consultation)
    return consultation


def _create_referral(db: Session, case: ClinicalCase, origin: Hospital,
                     destination: Hospital, created_by: UUID, reason: str,
                     now: datetime) -> Referral:
    referral = Referral(
        case_id=case.id, referring_hospital_id=origin.id,
        receiving_hospital_id=destination.id, created_by=created_by,
        referral_reason=reason[:2000], status="pending",
    )
    db.add(referral)
    db.flush()
    from app.consultations.watch import close_watch
    close_watch(db, case.id, created_by,
                f"Transfer to {destination.name} requested", now)
    minutes = estimate_travel_minutes(origin, destination)
    staff = db.scalars(select(HospitalMembership.user_id).where(
        HospitalMembership.hospital_id == destination.id,
        HospitalMembership.is_active.is_(True))).all()
    for user_id in staff:
        alert_user(db, user_id, "incoming_transfer",
                   f"Incoming head injury: case {_case_token(case)}",
                   f"From {origin.name}, estimated {minutes:.0f} min away.\n"
                   f"{reason}\nAccept or decline: "
                   f"{settings.APP_PUBLIC_URL}/hospital/referrals/{referral.id}",
                   referral.id)
    record_audit(db, created_by, "REFERRAL_CREATED", "referral", referral.id,
                 {"status": "pending", "receiving_hospital_id":
                  str(destination.id), "source": "specialist_workflow",
                  "estimated_travel_minutes": round(minutes, 1)})
    return referral


def nearest_hub(db: Session, origin: Hospital) -> Hospital | None:
    hubs = db.scalars(select(Hospital).where(
        Hospital.has_neurosurgeon.is_(True), Hospital.is_active.is_(True),
        Hospital.id != origin.id)).all()
    if not hubs:
        return None
    return min(hubs, key=lambda h: estimate_travel_minutes(origin, h))


def _fallback_to_hub(db: Session, case: ClinicalCase, origin: Hospital,
                     requested_by: UUID, group_id: UUID, why: str,
                     now: datetime) -> Referral | None:
    hub = nearest_hub(db, origin)
    token = _case_token(case)
    referral = None
    if hub is not None:
        referral = _create_referral(
            db, case, origin, hub, requested_by,
            f"Automatic fallback: {why} Default transfer to nearest "
            f"neurosurgical hub.", now)
        case.case_status = "referral_in_progress"
        message = (f"{why} Default: transfer to {hub.name}. "
                   "The hub has been alerted. Stabilise and move the patient.")
    else:
        message = (f"{why} No neurosurgical hub is configured. "
                   "Use the district emergency protocol.")
    alert_user(db, requested_by, "specialist_fallback",
               f"Case {token}: no specialist reply", message,
               referral.id if referral else case.id)
    record_audit(db, requested_by, "SPECIALIST_FALLBACK", "case", case.id,
                 {"reason": why, "group_id": str(group_id),
                  "hub_id": str(hub.id) if hub else None,
                  "referral_id": str(referral.id) if referral else None})
    return referral


def process_overdue(db: Session, now: datetime | None = None) -> dict:
    """Escalate every request whose deadline has passed. Safe to re-run."""
    now = now or _now()
    overdue = db.scalars(
        select(Consultation).where(
            Consultation.status == "pending",
            Consultation.deadline_at.is_not(None),
            Consultation.deadline_at <= now,
        ).with_for_update(skip_locked=True)).all()

    escalated, fallbacks = 0, 0
    for c in overdue:
        c.status = "timed_out"
        record_audit(db, c.requested_by, "SPECIALIST_TIMEOUT", "consultation",
                     c.id, {"case_id": str(c.case_id),
                            "neurosurgeon_id": str(c.assigned_to),
                            "escalation_level": c.escalation_level})
    db.flush()

    groups = {c.group_id for c in overdue if c.group_id is not None}
    for group_id in groups:
        members = db.scalars(select(Consultation).where(
            Consultation.group_id == group_id)).all()
        if any(m.status in ("pending", "responded") for m in members):
            continue  # someone replied or is still within their deadline
        latest = max(members, key=lambda m: m.escalation_level)
        case = db.get(ClinicalCase, latest.case_id)
        origin = db.get(Hospital, case.originating_hospital_id)
        next_level = latest.escalation_level + 1

        ranked = rank_specialists(
            db, origin, exclude_user_ids=_tried_user_ids(db, group_id), now=now)
        if next_level > settings.ESCALATION_MAX_LEVEL or not ranked:
            why = (f"No neurosurgeon replied after {next_level} round(s)."
                   if ranked else "No further neurosurgeon is available.")
            _fallback_to_hub(db, case, origin, latest.requested_by, group_id,
                             why, now)
            fallbacks += 1
            continue

        size = settings.BROADCAST_SIZE if latest.urgency == "critical" else 1
        _create_consultations(
            db, case, origin, latest.requested_by,
            latest.question, latest.urgency, ranked[:size], group_id,
            next_level, now)
        escalated += 1

    db.commit()
    return {"timed_out": len(overdue), "escalated": escalated,
            "fallbacks": fallbacks}


# --------------------------------------------------------------------------
# Revising a decision
# --------------------------------------------------------------------------

REVISABLE_REFERRAL = ("pending", "accepted")
LOCKED_REFERRAL = ("dispatched", "arrived", "completed")


def _cancel_referral(db: Session, referral: Referral, by: UUID, why: str,
                     case: ClinicalCase) -> None:
    referral.status = "cancelled"
    referral.receiving_hospital_response = (
        f"Cancelled by neurosurgeon: {why}"[:2000])
    staff = db.scalars(select(HospitalMembership.user_id).where(
        HospitalMembership.hospital_id == referral.receiving_hospital_id,
        HospitalMembership.is_active.is_(True))).all()
    for user_id in staff:
        alert_user(db, user_id, "transfer_cancelled",
                   f"Case {_case_token(case)}: transfer cancelled",
                   f"The neurosurgeon changed the decision. {why} "
                   "Stand down for this patient.", referral.id)
    record_audit(db, by, "REFERRAL_CANCELLED", "referral", referral.id,
                 {"reason": why})


def revise_decision(
    db: Session, consultation_id: UUID, user, decision: str, reason: str,
    instructions: str | None = None,
    destination_hospital_id: UUID | None = None,
    resource_type: str | None = None, now: datetime | None = None,
) -> Consultation:
    """Change a decision already made, keeping the original in the record.

    Allowed for the neurosurgeon who decided, until the ambulance leaves.
    A transfer that is no longer wanted is cancelled and the receiving
    hospital is told to stand down; a new transfer creates a new referral.
    """
    from app.consultations.watch import close_watch, start_watch

    now = now or _now()
    if decision not in DECISIONS:
        raise WorkflowConflict(f"Decision must be one of {DECISIONS}.")
    if not reason or len(reason.strip()) < 5:
        raise WorkflowConflict("Give a short reason for changing the decision.")

    c = db.scalar(select(Consultation).where(Consultation.id == consultation_id)
                  .with_for_update())
    if c is None:
        raise WorkflowNotFound("Consultation not found.")
    if c.assigned_to != user.id:
        raise WorkflowForbidden("Only the neurosurgeon who decided can revise it.")
    if c.status != "responded":
        raise WorkflowConflict("There is no decision to revise yet.")

    case = db.get(ClinicalCase, c.case_id)
    origin = db.get(Hospital, case.originating_hospital_id)
    referrals = db.scalars(select(Referral).where(
        Referral.case_id == case.id, Referral.status != "cancelled")
        .with_for_update()).all()
    if any(r.status in LOCKED_REFERRAL for r in referrals):
        raise WorkflowConflict(
            "The patient is already on the way. Call the receiving hospital "
            "directly; the decision can no longer be changed here.")

    destination = None
    if decision == "transfer":
        if destination_hospital_id is None:
            raise WorkflowConflict("Choose a destination hospital for transfer.")
        destination = db.get(Hospital, destination_hospital_id)
        if destination is None or not destination.is_active:
            raise WorkflowNotFound("Destination hospital not found or inactive.")
        if destination.id == origin.id:
            raise WorkflowConflict("Destination must differ from the referring "
                                   "hospital; choose Retain instead.")
    if decision == "send_resource" and not resource_type:
        raise WorkflowConflict("Say which resource to send.")

    before = {"decision": c.decision, "instructions": c.instructions,
              "destination_hospital_id": (str(c.destination_hospital_id)
                                          if c.destination_hospital_id else None),
              "resource_type": c.resource_type,
              "responded_at": c.responded_at.isoformat() if c.responded_at else None}

    # Undo the old transfer unless it goes to the same place.
    same_transfer = (decision == "transfer" and c.decision == "transfer"
                     and c.destination_hospital_id == destination.id)
    if not same_transfer:
        for r in referrals:
            if r.status in REVISABLE_REFERRAL:
                _cancel_referral(db, r, user.id, reason.strip(), case)

    c.decision = decision
    c.instructions = instructions
    c.destination_hospital_id = destination.id if destination else None
    c.resource_type = resource_type if decision == "send_resource" else None
    c.response = instructions or decision
    c.responded_at = now

    token = _case_token(case)
    summary = {"retain": "RETAIN here", "transfer": "TRANSFER",
               "send_resource": "SEND RESOURCE"}[decision]
    referral = None
    if decision == "transfer":
        summary += f" to {destination.name}"
        if not same_transfer:
            referral = _create_referral(
                db, case, origin, destination, c.requested_by,
                f"Revised neurosurgeon decision ({user.full_name}): transfer. "
                f"Reason: {reason.strip()} {instructions or ''}".strip(), now)
        case.case_status = "referral_in_progress"
    else:
        case.case_status = "open"
        if decision == "retain":
            from app.decision_support.models import DecisionEvaluation
            ev = db.scalar(select(DecisionEvaluation).where(
                DecisionEvaluation.case_id == case.id)
                .order_by(DecisionEvaluation.created_at.desc()))
            hi = (ev.input_data or {}).get("head_injury") if ev else None
            gcs = (hi["gcs_eye"] + hi["gcs_verbal"] + hi["gcs_motor"]
                   if hi else None)
            start_watch(db, case.id, c.requested_by, "specialist_retain", gcs, now)
        else:
            close_watch(db, case.id, user.id,
                        "Decision revised to send resource", now)

    alert_user(db, c.requested_by, "consultation_revised",
               f"Case {token}: decision CHANGED to {summary}",
               f"{user.full_name} revised the decision. Reason: {reason.strip()}"
               + (f"\nInstructions: {instructions}" if instructions else ""),
               c.id)
    record_audit(db, user.id, "DECISION_REVISED", "consultation", c.id,
                 {"case_id": str(case.id), "before": before,
                  "after": {"decision": decision,
                            "destination_hospital_id": (str(destination.id)
                                                        if destination else None),
                            "resource_type": c.resource_type},
                  "reason": reason.strip(),
                  "new_referral_id": str(referral.id) if referral else None})
    db.commit()
    db.refresh(c)
    return c
