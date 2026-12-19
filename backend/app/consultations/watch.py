"""Safety net for patients kept at the first hospital.

Most referral tools stop once a decision is made. This one keeps watching the
patients it decided to keep:

- A watch starts when the rules say "retain and observe" or a neurosurgeon
  decides "retain". Re-checks are due every WATCH_INTERVAL_MINUTES.
- Each new assessment of the case counts as a re-check. The previous GCS is
  passed to the rules automatically, so a fall of 2 or more, or a pupil
  change, gives "Transfer now".
- If a re-check shows deterioration, the case reopens by itself: the watch is
  escalated and the top on-call neurosurgeons are alerted at once.
- A re-check that is overdue alerts the duty doctor; after
  WATCH_MISSED_BEFORE_COORDINATOR missed alerts, district coordinators too.
- The watch closes when the patient is transferred, or the doctor stops it.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.clinical.models import ClinicalCase
from app.consultations.models import Consultation, RetainedWatch
from app.core.config import settings
from app.notifications.alerts import alert_user
from app.users.models import Role, User, UserRole


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _token(case_id: UUID) -> str:
    return f"RR-{str(case_id)[:8].upper()}"


def active_watch(db: Session, case_id: UUID) -> RetainedWatch | None:
    return db.scalar(select(RetainedWatch).where(
        RetainedWatch.case_id == case_id, RetainedWatch.status == "active"))


def start_watch(db: Session, case_id: UUID, user_id: UUID, reason: str,
                last_gcs: int | None, now: datetime | None = None
                ) -> RetainedWatch:
    """Start (or refresh) the re-check schedule for a retained patient."""
    now = now or _now()
    interval = settings.WATCH_INTERVAL_MINUTES
    watch = active_watch(db, case_id)
    if watch is None:
        watch = RetainedWatch(case_id=case_id, started_by=user_id, reason=reason,
                              interval_minutes=interval, last_gcs=last_gcs,
                              last_check_at=now,
                              next_due_at=now + timedelta(minutes=interval))
        db.add(watch)
        db.flush()
        record_audit(db, user_id, "WATCH_STARTED", "case", case_id,
                     {"reason": reason, "interval_minutes": interval,
                      "gcs": last_gcs})
        alert_user(db, user_id, "watch_started",
                   f"Case {_token(case_id)}: safety net on",
                   f"Re-check GCS and pupils every {interval} min. "
                   "The case reopens automatically if the patient worsens.",
                   case_id)
    else:
        if last_gcs is not None:
            watch.last_gcs = last_gcs
    return watch


def close_watch(db: Session, case_id: UUID, user_id: UUID, reason: str,
                now: datetime | None = None) -> RetainedWatch | None:
    watch = active_watch(db, case_id)
    if watch is None:
        return None
    watch.status = "closed"
    watch.closed_reason = reason[:200]
    watch.closed_at = now or _now()
    record_audit(db, user_id, "WATCH_CLOSED", "case", case_id,
                 {"reason": reason, "checks_done": watch.checks_done})
    return watch


def previous_gcs(db: Session, case_id: UUID) -> int | None:
    watch = active_watch(db, case_id)
    return watch.last_gcs if watch else None


def on_assessment(db: Session, case: ClinicalCase, result: dict, user,
                  now: datetime | None = None) -> dict:
    """Called after every saved assessment. Returns what the safety net did."""
    # Imported here to avoid a circular import with the workflow module.
    from app.consultations.workflow import request_specialist

    now = now or _now()
    watch = active_watch(db, case.id)
    pathway = result["pathway"]
    gcs = result["gcs_total"]
    action = "none"

    if watch is not None:
        watch.checks_done += 1
        watch.last_check_at = now
        watch.next_due_at = now + timedelta(minutes=watch.interval_minutes)
        watch.missed_alerts = 0
        record_audit(db, user.id, "WATCH_CHECK", "case", case.id,
                     {"gcs": gcs, "previous_gcs": watch.last_gcs,
                      "pathway": pathway, "check": watch.checks_done})
        before = watch.last_gcs
        watch.last_gcs = gcs

        if pathway in ("IMMEDIATE_TRANSFER", "SPECIALIST_REVIEW"):
            watch.status = "escalated"
            watch.closed_at = now
            label = ("transfer now" if pathway == "IMMEDIATE_TRANSFER"
                     else "specialist review")
            change = (f"GCS {before} → {gcs}" if before is not None
                      else f"GCS {gcs}")
            watch.closed_reason = f"Re-check {watch.checks_done}: {change}, {label}."
            urgency = "critical" if pathway == "IMMEDIATE_TRANSFER" else "urgent"
            reasons = "; ".join(r["text"] for r in result["reasons"])
            record_audit(db, user.id, "WATCH_ESCALATED", "case", case.id,
                         {"pathway": pathway, "gcs": gcs, "urgency": urgency})
            db.commit()
            waiting = db.scalar(select(Consultation).where(
                Consultation.case_id == case.id,
                Consultation.status == "pending"))
            if waiting is None:
                request_specialist(
                    db, case.id, user,
                    f"SAFETY NET: retained patient worsened on re-check. "
                    f"{reasons} Please decide now.", urgency, now=now)
            action = "escalated"
        else:
            action = "rechecked"
    elif pathway == "RETAIN_OBSERVE" and case.case_status == "open":
        start_watch(db, case.id, user.id, "rules_retain", gcs, now)
        action = "started"

    db.commit()
    return {"action": action}


def _coordinators(db: Session) -> list[UUID]:
    return list(db.scalars(
        select(User.id).join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.name == "district_coordinator", User.is_active.is_(True))
    ).all())


def process_overdue_watches(db: Session, now: datetime | None = None) -> dict:
    """Alert when a re-check is overdue. Safe to re-run."""
    now = now or _now()
    grace = timedelta(minutes=settings.WATCH_GRACE_MINUTES)
    overdue = db.scalars(select(RetainedWatch).where(
        RetainedWatch.status == "active",
        RetainedWatch.next_due_at + grace <= now,
    ).with_for_update(skip_locked=True)).all()

    to_coordinator = 0
    for watch in overdue:
        watch.missed_alerts += 1
        due = (watch.last_check_at or watch.created_at) + timedelta(
            minutes=watch.interval_minutes)
        late = max(0, int((now - due).total_seconds() // 60))
        token = _token(watch.case_id)
        alert_user(db, watch.started_by, "watch_overdue",
                   f"Case {token}: re-check overdue by {late} min",
                   "Check GCS and pupils now and record them. A retained "
                   "patient can deteriorate without warning.", watch.case_id)
        if watch.missed_alerts >= settings.WATCH_MISSED_BEFORE_COORDINATOR:
            for coordinator in _coordinators(db):
                alert_user(db, coordinator, "watch_overdue",
                           f"Case {token}: re-checks missed",
                           f"{watch.missed_alerts} reminders unanswered for a "
                           "retained head-injury patient. Please follow up.",
                           watch.case_id)
            to_coordinator += 1
        record_audit(db, watch.started_by, "WATCH_OVERDUE", "case",
                     watch.case_id, {"minutes_late": late,
                                     "missed_alerts": watch.missed_alerts})
        # Remind again one grace period later, not on every timer tick.
        watch.next_due_at = now
    db.commit()
    return {"overdue": len(overdue), "coordinator_alerts": to_coordinator}
