"""End-to-end specialist workflow against a real PostgreSQL database.

These tests DELETE ALL DATA in the database they use, so they only run when
DB_NAME contains "test" and that database is reachable and migrated:

    createdb refer_or_retain_test
    DB_NAME=refer_or_retain_test alembic upgrade head
    DB_NAME=refer_or_retain_test python -m pytest

Otherwise they are skipped. All data is synthetic.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text

from app.audit.models import AuditLog
from app.clinical.models import ClinicalCase, Patient
from app.consultations.models import Consultation, OnCallRoster
from app.consultations.ranking import rank_specialists
from app.consultations.workflow import (
    WorkflowConflict,
    WorkflowForbidden,
    decide,
    process_overdue,
    request_specialist,
)
from app.core.config import settings
from app.notifications.models import Notification
from app.organizations.models import District, Hospital, HospitalMembership
from app.referrals.models import Referral
from app.users.models import Role, User, UserRole

TABLES = ("audit_logs, notifications, referrals, retained_watches, consultations, "
          "on_call_roster, "
          "decision_evaluations, clinical_observations, clinical_cases, "
          "patients, hospital_memberships, district_memberships, hospitals, "
          "districts, user_roles, users")


def _db_available() -> bool:
    if "test" not in settings.DB_NAME.lower():
        return False  # never wipe a real or demo database
    try:
        from app.database.connection import SessionLocal
        with SessionLocal() as db:
            db.execute(text("SELECT 1 FROM on_call_roster LIMIT 1"))
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _db_available(), reason="Needs a migrated PostgreSQL database whose name contains 'test'")

NOW = datetime.now(timezone.utc).replace(microsecond=0)


@pytest.fixture
def db():
    from app.database.connection import SessionLocal
    session = SessionLocal()
    session.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    session.commit()
    yield session
    session.rollback()
    session.execute(text(f"TRUNCATE {TABLES} CASCADE"))
    session.commit()
    session.close()


def _role(db, name):
    role = db.scalar(select(Role).where(Role.name == name))
    if role is None:
        role = Role(name=name)
        db.add(role)
        db.flush()
    return role


def _user(db, name, role):
    user = User(full_name=name, email=f"{uuid.uuid4().hex[:8]}@demo.test",
                password_hash="x")
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=_role(db, role).id))
    db.flush()
    return user


@pytest.fixture
def world(db):
    """A small synthetic district: one peripheral hospital, two hubs."""
    district = District(name="Demo District", code=f"D{uuid.uuid4().hex[:5]}",
                        state="Tamil Nadu")
    db.add(district)
    db.flush()

    def hospital(name, lat, lon, hub, **cap):
        h = Hospital(district_id=district.id, name=name,
                     code=uuid.uuid4().hex[:8], address="Synthetic address",
                     has_neurosurgeon=hub, latitude=lat, longitude=lon, **cap)
        db.add(h)
        db.flush()
        return h

    peripheral = hospital("Demo Taluk Hospital", 12.83, 79.70, False)
    near_hub = hospital("Demo Near Hub", 12.69, 79.98, True,
                        ct_available=True, ot_available=True,
                        icu_beds_available=2)
    far_hub = hospital("Demo Far Hub", 13.08, 80.27, True,
                       ct_available=True, ot_available=True,
                       icu_beds_available=3)

    doctor = _user(db, "Dr Duty", "duty_doctor")
    db.add(HospitalMembership(user_id=doctor.id, hospital_id=peripheral.id))
    receiver = _user(db, "Near Hub Desk", "receiving_hospital")
    db.add(HospitalMembership(user_id=receiver.id, hospital_id=near_hub.id))

    surgeons = []
    for name, hosp in (("Dr Near", near_hub), ("Dr Far", far_hub),
                       ("Dr Far Two", far_hub)):
        s = _user(db, name, "neurosurgeon")
        db.add(OnCallRoster(user_id=s.id, hospital_id=hosp.id,
                            starts_at=NOW - timedelta(days=3),
                            ends_at=NOW + timedelta(days=3)))
        surgeons.append(s)

    patient = Patient(hospital_id=peripheral.id, patient_code="SYN-001",
                      age_years=34, created_by=doctor.id)
    db.add(patient)
    db.flush()
    case = ClinicalCase(patient_id=patient.id,
                        originating_hospital_id=peripheral.id,
                        created_by=doctor.id, case_status="open",
                        injury_mechanism="Two-wheeler collision")
    db.add(case)
    db.commit()
    return dict(peripheral=peripheral, near_hub=near_hub, far_hub=far_hub,
                doctor=doctor, receiver=receiver, surgeons=surgeons, case=case)


def _audit_actions(db, entity_id=None):
    q = select(AuditLog.action).order_by(AuditLog.created_at)
    return list(db.scalars(q).all())


def test_ranking_prefers_the_closer_surgeon(db, world):
    ranked = rank_specialists(db, world["peripheral"], now=NOW)
    assert [r.full_name for r in ranked][0] == "Dr Near"
    assert ranked[0].travel_minutes < ranked[1].travel_minutes
    assert set(ranked[0].breakdown) == {"travel", "capacity", "workload",
                                        "response"}


def test_ranking_skips_unavailable_and_off_shift(db, world):
    shift = db.scalar(select(OnCallRoster).where(
        OnCallRoster.user_id == world["surgeons"][0].id))
    shift.is_available = False
    db.commit()
    names = [r.full_name for r in rank_specialists(db, world["peripheral"],
                                                   now=NOW)]
    assert "Dr Near" not in names
    later = NOW + timedelta(days=4)
    assert rank_specialists(db, world["peripheral"], now=later) == []


def test_urgent_request_alerts_one_surgeon_then_transfer_creates_referral(
        db, world):
    created = request_specialist(db, world["case"].id, world["doctor"],
                                 "GCS 11, small bleed on CT. Retain or transfer?",
                                 "urgent", now=NOW)
    assert len(created) == 1
    c = created[0]
    assert c.assigned_to == world["surgeons"][0].id
    assert c.deadline_at == NOW + timedelta(minutes=settings.ESCALATION_MINUTES)
    db.refresh(world["case"])
    assert world["case"].case_status == "consultation_pending"

    result = decide(db, c.id, world["surgeons"][0], "transfer",
                    "Keep head up 30 degrees. Send CT films.",
                    world["near_hub"].id, now=NOW + timedelta(minutes=4))
    assert result.decision == "transfer" and result.status == "responded"

    referral = db.scalar(select(Referral).where(
        Referral.case_id == world["case"].id))
    assert referral.receiving_hospital_id == world["near_hub"].id
    assert referral.status == "pending"
    db.refresh(world["case"])
    assert world["case"].case_status == "referral_in_progress"

    # The receiving hospital desk and the duty doctor were both alerted.
    types = {(n.user_id, n.notification_type)
             for n in db.scalars(select(Notification)).all()}
    assert (world["receiver"].id, "incoming_transfer") in types
    assert (world["doctor"].id, "consultation_decision") in types

    actions = _audit_actions(db)
    assert actions.index("SPECIALIST_ALERTED") < actions.index(
        "SPECIALIST_DECISION")
    assert "REFERRAL_CREATED" in actions


def test_retain_decision_needs_no_referral(db, world):
    c = request_specialist(db, world["case"].id, world["doctor"],
                           "GCS 14, CT negative. Retain?", now=NOW)[0]
    decide(db, c.id, world["surgeons"][0], "retain",
           "Observe GCS every 30 min for 6 h.", now=NOW + timedelta(minutes=3))
    assert db.scalar(select(Referral)) is None
    db.refresh(world["case"])
    assert world["case"].case_status == "open"


def test_transfer_without_destination_is_rejected(db, world):
    c = request_specialist(db, world["case"].id, world["doctor"],
                           "Needs review please", now=NOW)[0]
    with pytest.raises(WorkflowConflict):
        decide(db, c.id, world["surgeons"][0], "transfer", now=NOW)


def test_only_assigned_surgeon_can_decide(db, world):
    c = request_specialist(db, world["case"].id, world["doctor"],
                           "Needs review please", now=NOW)[0]
    with pytest.raises(WorkflowForbidden):
        decide(db, c.id, world["surgeons"][1], "retain", now=NOW)


def test_critical_request_broadcasts_and_first_reply_wins(db, world):
    created = request_specialist(db, world["case"].id, world["doctor"],
                                 "GCS 7, unequal pupils", "critical", now=NOW)
    assert len(created) == 3
    assert len({c.group_id for c in created}) == 1
    assert all(c.mode == "broadcast" for c in created)

    first, second = created[1], created[0]
    surgeon = {s.id: s for s in world["surgeons"]}
    decide(db, first.id, surgeon[first.assigned_to], "transfer",
           destination_hospital_id=world["far_hub"].id,
           now=NOW + timedelta(minutes=2))
    with pytest.raises(WorkflowConflict):
        decide(db, second.id, surgeon[second.assigned_to], "retain",
               now=NOW + timedelta(minutes=3))
    statuses = sorted(db.scalars(select(Consultation.status)).all())
    assert statuses == ["responded", "superseded", "superseded"]


def test_no_reply_escalates_to_next_surgeon_then_falls_back_to_hub(db, world):
    first = request_specialist(db, world["case"].id, world["doctor"],
                               "GCS 12. Please advise.", now=NOW)[0]
    assert first.assigned_to == world["surgeons"][0].id

    # Before the deadline nothing happens.
    early = process_overdue(db, now=NOW + timedelta(minutes=5))
    assert early == {"timed_out": 0, "escalated": 0, "fallbacks": 0}

    # Round 1: deadline passes -> next-ranked surgeon is alerted.
    t1 = NOW + timedelta(minutes=settings.ESCALATION_MINUTES + 0.5)
    assert process_overdue(db, now=t1)["escalated"] == 1
    second = db.scalar(select(Consultation).where(
        Consultation.status == "pending"))
    assert second.escalation_level == 1
    assert second.assigned_to != first.assigned_to

    # Keep not answering until the maximum level, then fall back to the hub.
    t = t1
    for _ in range(settings.ESCALATION_MAX_LEVEL + 2):
        t = t + timedelta(minutes=settings.ESCALATION_MINUTES + 0.5)
        process_overdue(db, now=t)
    assert db.scalar(select(Consultation).where(
        Consultation.status == "pending")) is None

    referral = db.scalar(select(Referral))
    assert referral is not None
    assert referral.receiving_hospital_id == world["near_hub"].id
    assert "Automatic fallback" in referral.referral_reason
    assert "SPECIALIST_FALLBACK" in _audit_actions(db)
    assert "SPECIALIST_TIMEOUT" in _audit_actions(db)


def test_nobody_on_call_falls_back_immediately(db, world):
    for shift in db.scalars(select(OnCallRoster)).all():
        shift.is_available = False
    db.commit()
    assert request_specialist(db, world["case"].id, world["doctor"],
                              "GCS 9", "urgent", now=NOW) == []
    referral = db.scalar(select(Referral))
    assert referral.receiving_hospital_id == world["near_hub"].id


def test_second_request_while_one_is_waiting_is_rejected(db, world):
    request_specialist(db, world["case"].id, world["doctor"],
                       "First request", now=NOW)
    with pytest.raises(WorkflowConflict):
        request_specialist(db, world["case"].id, world["doctor"],
                           "Second request", now=NOW)


# ---------------------------------------------------------------------------
# Safety net for retained patients
# ---------------------------------------------------------------------------

from app.consultations.models import RetainedWatch  # noqa: E402
from app.consultations.watch import process_overdue_watches  # noqa: E402
from app.decision_support.service import evaluate_case  # noqa: E402

CALM = dict(age_years=30, gcs_eye=4, gcs_verbal=5, gcs_motor=6,
            pupils="both_reactive", hours_since_injury=1.0, vomiting_episodes=0,
            dangerous_mechanism=False, suspected_open_or_depressed_fracture=False,
            basal_skull_fracture_signs=False, amnesia_before_impact_30min=False,
            on_anticoagulants=False, post_injury_seizure=False)


def _assess(db, world, **changes):
    return evaluate_case(db, world["case"].id, world["doctor"], False, False,
                         None, head_injury={**CALM, **changes})


def _watch(db):
    return db.scalar(select(RetainedWatch).order_by(
        RetainedWatch.created_at.desc()))


def test_rules_retain_starts_safety_net(db, world):
    _assess(db, world)
    watch = _watch(db)
    assert watch.status == "active" and watch.reason == "rules_retain"
    assert watch.last_gcs == 15
    gap = (watch.next_due_at - watch.last_check_at).total_seconds() / 60
    assert gap == settings.WATCH_INTERVAL_MINUTES


def test_stable_recheck_keeps_watching(db, world):
    _assess(db, world)
    _assess(db, world, gcs_verbal=4, hours_since_injury=1.5)   # 15 -> 14
    watch = _watch(db)
    assert watch.status == "active" and watch.checks_done == 1
    assert watch.last_gcs == 14


def test_deterioration_reopens_case_and_alerts_surgeons(db, world):
    _assess(db, world)
    # GCS 15 -> 12: the engine gets previous GCS from the watch by itself.
    evaluation = _assess(db, world, gcs_eye=3, gcs_verbal=4, gcs_motor=5)
    assert evaluation.input_data["head_injury"]["previous_gcs_total"] == 15
    assert "GCS_DETERIORATION" in evaluation.matched_rule_codes

    watch = _watch(db)
    assert watch.status == "escalated"
    alerted = db.scalars(select(Consultation)).all()
    assert len(alerted) == 3                       # critical -> broadcast
    assert all(c.urgency == "critical" for c in alerted)
    assert "SAFETY NET" in alerted[0].question
    assert "WATCH_ESCALATED" in _audit_actions(db)


def test_specialist_retain_starts_watch_and_transfer_closes_it(db, world):
    _assess(db, world, gcs_eye=3, gcs_verbal=4, gcs_motor=5)  # moderate: no watch
    assert _watch(db) is None
    c = request_specialist(db, world["case"].id, world["doctor"],
                           "GCS 12, please advise", now=NOW)[0]
    decide(db, c.id, world["surgeons"][0], "retain", "Observe closely", now=NOW)
    watch = _watch(db)
    assert watch.status == "active" and watch.reason == "specialist_retain"
    assert watch.last_gcs == 12

    # Later the patient worsens and is transferred: the watch closes.
    _assess(db, world, gcs_eye=2, gcs_verbal=2, gcs_motor=4)
    pending = db.scalars(select(Consultation).where(
        Consultation.status == "pending")).all()
    surgeon = {s.id: s for s in world["surgeons"]}
    decide(db, pending[0].id, surgeon[pending[0].assigned_to], "transfer",
           destination_hospital_id=world["near_hub"].id)
    statuses = sorted(w.status for w in db.scalars(select(RetainedWatch)).all())
    assert statuses == ["escalated"]


def test_missed_recheck_alerts_doctor_then_coordinator(db, world):
    coordinator = _user(db, "District Coordinator", "district_coordinator")
    db.commit()
    _assess(db, world)
    watch = _watch(db)
    due = watch.next_due_at

    assert process_overdue_watches(db, now=due)["overdue"] == 0  # within grace
    t1 = due + timedelta(minutes=settings.WATCH_GRACE_MINUTES + 1)
    assert process_overdue_watches(db, now=t1) == {"overdue": 1,
                                                    "coordinator_alerts": 0}
    t2 = t1 + timedelta(minutes=settings.WATCH_GRACE_MINUTES + 1)
    assert process_overdue_watches(db, now=t2)["coordinator_alerts"] == 1
    kinds = {(n.user_id, n.notification_type)
             for n in db.scalars(select(Notification)).all()}
    assert (world["doctor"].id, "watch_overdue") in kinds
    assert (coordinator.id, "watch_overdue") in kinds

    # Recording a check resets the reminders.
    _assess(db, world)
    db.refresh(watch)
    assert watch.missed_alerts == 0 and watch.status == "active"


# ---------------------------------------------------------------------------
# Revising a decision
# ---------------------------------------------------------------------------

from app.consultations.workflow import revise_decision  # noqa: E402


def _decided(db, world, decision="transfer", dest="near_hub"):
    c = request_specialist(db, world["case"].id, world["doctor"],
                           "GCS 12, please advise", now=NOW)[0]
    kwargs = {"destination_hospital_id": world[dest].id} if decision == "transfer" else {}
    return decide(db, c.id, world["surgeons"][0], decision, "first call", **kwargs)


def _referrals(db):
    return {r.receiving_hospital_id: r.status
            for r in db.scalars(select(Referral)).all()}


def test_revise_transfer_to_retain_cancels_and_starts_safety_net(db, world):
    c = _decided(db, world)
    revise_decision(db, c.id, world["surgeons"][0], "retain",
                    "CT reviewed again: no surgical lesion", "Observe here")
    assert _referrals(db) == {world["near_hub"].id: "cancelled"}
    assert _watch(db).status == "active"
    db.refresh(world["case"])
    assert world["case"].case_status == "open"
    kinds = {(n.user_id, n.notification_type)
             for n in db.scalars(select(Notification)).all()}
    assert (world["receiver"].id, "transfer_cancelled") in kinds
    assert (world["doctor"].id, "consultation_revised") in kinds
    assert "DECISION_REVISED" in _audit_actions(db)


def test_revise_destination_cancels_old_and_creates_new_referral(db, world):
    c = _decided(db, world)
    revise_decision(db, c.id, world["surgeons"][0], "transfer",
                    "Near hub theatre now busy",
                    destination_hospital_id=world["far_hub"].id)
    assert _referrals(db) == {world["near_hub"].id: "cancelled",
                              world["far_hub"].id: "pending"}


def test_revise_instructions_only_keeps_same_referral(db, world):
    c = _decided(db, world)
    revise_decision(db, c.id, world["surgeons"][0], "transfer",
                    "Adding airway advice", "Intubate before moving",
                    destination_hospital_id=world["near_hub"].id)
    assert _referrals(db) == {world["near_hub"].id: "pending"}
    db.refresh(c)
    assert c.instructions == "Intubate before moving"


def test_revise_retain_to_transfer_closes_safety_net(db, world):
    c = _decided(db, world, decision="retain")
    assert _watch(db).status == "active"
    revise_decision(db, c.id, world["surgeons"][0], "transfer",
                    "Patient now drowsy", destination_hospital_id=world["near_hub"].id)
    assert _watch(db).status == "closed"
    assert _referrals(db) == {world["near_hub"].id: "pending"}


def test_revise_blocked_once_ambulance_has_left(db, world):
    c = _decided(db, world)
    referral = db.scalar(select(Referral))
    referral.status = "dispatched"
    db.commit()
    with pytest.raises(WorkflowConflict, match="already on the way"):
        revise_decision(db, c.id, world["surgeons"][0], "retain",
                        "Changed my mind")


def test_revise_needs_reason_and_the_deciding_surgeon(db, world):
    c = _decided(db, world)
    with pytest.raises(WorkflowConflict):
        revise_decision(db, c.id, world["surgeons"][0], "retain", "no")
    with pytest.raises(WorkflowForbidden):
        revise_decision(db, c.id, world["surgeons"][1], "retain",
                        "I disagree with my colleague")


def test_cancelled_transfer_cannot_be_accepted(db, world):
    from app.referrals.service import ReferralConflict, accept_referral

    c = _decided(db, world)
    revise_decision(db, c.id, world["surgeons"][0], "retain",
                    "No longer needed")
    referral = db.scalar(select(Referral))
    with pytest.raises(ReferralConflict, match="Only pending"):
        accept_referral(db, referral.id, "ok", world["receiver"])


# ---------------------------------------------------------------------------
# Case status follows the transfer to the end, and the doctor is told
# ---------------------------------------------------------------------------

def test_case_status_and_doctor_alerts_follow_the_transfer(db, world):
    from app.referrals.service import (
        accept_referral, complete_referral, confirm_arrival, dispatch_referral)

    _decided(db, world)
    referral = db.scalar(select(Referral))

    def status():
        db.refresh(world["case"])
        return world["case"].case_status

    assert status() == "referral_in_progress"
    accept_referral(db, referral.id, "Theatre ready", world["receiver"])
    assert status() == "referral_in_progress"
    dispatch_referral(db, referral.id, "108 left", world["doctor"])
    assert status() == "referral_in_progress"
    confirm_arrival(db, referral.id, world["receiver"])
    assert status() == "transferred"
    complete_referral(db, referral.id, world["receiver"])
    assert status() == "transferred"

    doctor_alerts = {n.notification_type for n in db.scalars(
        select(Notification).where(Notification.user_id == world["doctor"].id))}
    assert {"referral_accepted", "referral_arrived",
            "referral_completed"} <= doctor_alerts
    accepted = db.scalar(select(Notification).where(
        Notification.notification_type == "referral_accepted"))
    assert "Theatre ready" in accepted.message


def test_declined_transfer_reopens_case_for_the_doctor(db, world):
    from app.referrals.service import decline_referral

    _decided(db, world)
    referral = db.scalar(select(Referral))
    decline_referral(db, referral.id, "No ICU bed", world["receiver"])
    db.refresh(world["case"])
    assert world["case"].case_status == "open"
    declined = db.scalar(select(Notification).where(
        Notification.notification_type == "referral_declined"))
    assert declined.user_id == world["doctor"].id
    assert "No ICU bed" in declined.message
