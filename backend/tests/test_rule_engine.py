"""Behaviour tests for the head-injury rule engine.

Every case is synthetic. Expected pathways follow the GCS severity bands and
the Canadian CT Head Rule as implemented in app/decision_support/engine.py.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.core.permissions as permissions
from app.core.permissions import get_current_user
from app.database.session import get_db
from app.decision_support.engine import (
    CTStatus,
    HeadInjuryInput,
    InvalidAssessment,
    Pathway,
    PupilStatus,
    Urgency,
    assess,
)
from app.decision_support.routes import router as decision_router


def case(**overrides) -> HeadInjuryInput:
    """A calm, low-risk adult with GCS 15 unless overridden."""
    base = dict(
        age_years=30, gcs_eye=4, gcs_verbal=5, gcs_motor=6,
        pupils=PupilStatus.BOTH_REACTIVE, hours_since_injury=1.0,
        suspected_open_or_depressed_fracture=False,
        basal_skull_fracture_signs=False, vomiting_episodes=0,
        amnesia_before_impact_30min=False, dangerous_mechanism=False,
        on_anticoagulants=False, post_injury_seizure=False,
    )
    base.update(overrides)
    return HeadInjuryInput(**base)


def codes(result) -> set[str]:
    return set(result.rule_codes)


# ---------- severe and critical ----------

def test_severe_gcs_transfers_immediately_without_waiting():
    r = assess(case(gcs_eye=1, gcs_verbal=2, gcs_motor=4))  # GCS 7
    assert r.pathway == Pathway.IMMEDIATE_TRANSFER
    assert r.urgency == Urgency.CRITICAL
    assert r.gcs_total == 7 and r.severity == "severe"
    assert r.wait_for_specialist is False and r.notify_specialist is True
    assert "SEVERE_TBI" in codes(r)


def test_one_unreactive_pupil_is_critical_even_with_gcs_15():
    r = assess(case(pupils=PupilStatus.ONE_UNREACTIVE))
    assert r.pathway == Pathway.IMMEDIATE_TRANSFER
    assert "PUPIL_UNILATERAL_UNREACTIVE" in codes(r)


def test_gcs_drop_of_two_is_deterioration():
    r = assess(case(gcs_verbal=3, previous_gcs_total=15))  # 15 -> 13
    assert r.pathway == Pathway.IMMEDIATE_TRANSFER
    assert "GCS_DETERIORATION" in codes(r)


def test_gcs_drop_of_one_is_not_critical():
    r = assess(case(gcs_verbal=4, previous_gcs_total=15, hours_since_injury=3))
    assert r.pathway != Pathway.IMMEDIATE_TRANSFER


def test_ct_midline_shift_is_critical():
    r = assess(case(ct_status=CTStatus.DONE, ct_midline_shift=True,
                    ct_intracranial_bleed=True))
    assert r.pathway == Pathway.IMMEDIATE_TRANSFER
    assert "CT_MIDLINE_SHIFT" in codes(r)


# ---------- moderate and positive CT ----------

def test_moderate_gcs_goes_to_specialist_urgently():
    r = assess(case(gcs_eye=3, gcs_verbal=3, gcs_motor=5))  # GCS 11
    assert r.pathway == Pathway.SPECIALIST_REVIEW
    assert r.urgency == Urgency.URGENT
    assert r.severity == "moderate"


def test_ct_bleed_without_shift_goes_to_specialist():
    r = assess(case(ct_status=CTStatus.DONE, ct_intracranial_bleed=True,
                    ct_midline_shift=False))
    assert r.pathway == Pathway.SPECIALIST_REVIEW
    assert "CT_POSITIVE" in codes(r)


# ---------- mild: Canadian CT Head Rule ----------

def test_low_risk_mild_injury_is_retained():
    r = assess(case())
    assert r.pathway == Pathway.RETAIN_OBSERVE
    assert r.notify_specialist is False
    assert "CCHR_LOW_RISK" in codes(r)
    assert "30 minutes" in r.next_action


@pytest.mark.parametrize("override,code", [
    ({"age_years": 70}, "CCHR_AGE_65_PLUS"),
    ({"vomiting_episodes": 2}, "CCHR_VOMITING"),
    ({"basal_skull_fracture_signs": True}, "CCHR_BASAL_SKULL_FRACTURE"),
    ({"suspected_open_or_depressed_fracture": True},
     "CCHR_OPEN_DEPRESSED_FRACTURE"),
    ({"gcs_verbal": 4, "hours_since_injury": 2.5}, "CCHR_GCS_BELOW_15"),
])
def test_high_risk_factor_requires_urgent_ct(override, code):
    r = assess(case(**override))
    assert r.pathway == Pathway.CT_REQUIRED
    assert r.urgency == Urgency.URGENT
    assert code in codes(r)


def test_single_vomit_is_not_high_risk():
    r = assess(case(vomiting_episodes=1))
    assert r.pathway == Pathway.RETAIN_OBSERVE


def test_gcs_14_within_two_hours_is_not_yet_high_risk():
    r = assess(case(gcs_verbal=4, hours_since_injury=1.0))
    assert "CCHR_GCS_BELOW_15" not in codes(r)


def test_gcs_14_with_unknown_time_is_treated_as_high_risk():
    r = assess(case(gcs_verbal=4, hours_since_injury=None))
    assert "CCHR_GCS_BELOW_15" in codes(r)


def test_dangerous_mechanism_is_medium_risk_routine_ct():
    r = assess(case(dangerous_mechanism=True))
    assert r.pathway == Pathway.CT_REQUIRED
    assert r.urgency == Urgency.ROUTINE
    assert "CCHR_DANGEROUS_MECHANISM" in codes(r)


def test_ct_indicated_but_unavailable_goes_to_specialist():
    r = assess(case(age_years=70, ct_status=CTStatus.UNAVAILABLE))
    assert r.pathway == Pathway.SPECIALIST_REVIEW
    assert "CT_UNAVAILABLE" in codes(r)


def test_ct_indicated_and_negative_is_retained():
    r = assess(case(age_years=70, ct_status=CTStatus.DONE,
                    ct_intracranial_bleed=False, ct_midline_shift=False,
                    ct_depressed_fracture=False))
    assert r.pathway == Pathway.RETAIN_OBSERVE
    assert "CT_NEGATIVE" in codes(r)


@pytest.mark.parametrize("override,code", [
    ({"age_years": 12}, "CCHR_EXCLUDED_CHILD"),
    ({"on_anticoagulants": True}, "CCHR_EXCLUDED_ANTICOAGULANT"),
    ({"post_injury_seizure": True}, "CCHR_EXCLUDED_SEIZURE"),
])
def test_rule_exclusions_are_never_simply_retained(override, code):
    r = assess(case(**override))
    assert r.pathway == Pathway.CT_REQUIRED
    assert code in codes(r)


# ---------- physiology alerts and data quality ----------

def test_hypotension_raises_urgency_but_keeps_pathway():
    r = assess(case(systolic_bp=82))
    assert r.pathway == Pathway.RETAIN_OBSERVE
    assert r.urgency == Urgency.URGENT
    assert "HYPOTENSION" in codes(r)


def test_hypoxia_alert():
    r = assess(case(spo2=88))
    assert "HYPOXIA" in codes(r)


def test_unrecorded_risk_factors_are_listed():
    r = assess(HeadInjuryInput(age_years=30, gcs_eye=4, gcs_verbal=5,
                               gcs_motor=6, pupils=PupilStatus.BOTH_REACTIVE))
    assert "vomiting_episodes" in r.not_recorded
    assert "dangerous_mechanism" in r.not_recorded


@pytest.mark.parametrize("override", [
    {"gcs_eye": 5}, {"gcs_verbal": 0}, {"gcs_motor": 7}, {"age_years": -1},
])
def test_invalid_inputs_are_rejected(override):
    with pytest.raises(InvalidAssessment):
        assess(case(**override))


def test_every_result_carries_version_and_disclaimer():
    r = assess(case())
    assert r.rule_set_version == "RoR-HI-demo-1"
    assert "not clinically validated" in r.disclaimer


# ---------- API ----------

def _app():
    test_app = FastAPI()
    test_app.include_router(decision_router, prefix="/api/v1")

    class FakeUser:
        id = "00000000-0000-0000-0000-000000000001"
        is_active = True

    test_app.dependency_overrides[get_current_user] = lambda: FakeUser()
    test_app.dependency_overrides[get_db] = lambda: object()
    return test_app


def test_assess_endpoint_returns_pathway(monkeypatch):
    monkeypatch.setattr(permissions, "get_user_roles",
                        lambda db, user_id: ["duty_doctor"])
    response = TestClient(_app()).post(
        "/api/v1/decision-support/assess",
        json={"age_years": 45, "gcs_eye": 2, "gcs_verbal": 2, "gcs_motor": 4,
              "pupils": "both_reactive"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["pathway"] == "IMMEDIATE_TRANSFER"
    assert body["gcs_total"] == 8


def test_assess_endpoint_validates_gcs(monkeypatch):
    monkeypatch.setattr(permissions, "get_user_roles",
                        lambda db, user_id: ["duty_doctor"])
    response = TestClient(_app()).post(
        "/api/v1/decision-support/assess",
        json={"age_years": 45, "gcs_eye": 9, "gcs_verbal": 2, "gcs_motor": 4,
              "pupils": "both_reactive"},
    )
    assert response.status_code == 422


def test_assess_endpoint_blocks_receiving_hospital(monkeypatch):
    monkeypatch.setattr(permissions, "get_user_roles",
                        lambda db, user_id: ["receiving_hospital"])
    response = TestClient(_app()).post(
        "/api/v1/decision-support/assess",
        json={"age_years": 45, "gcs_eye": 4, "gcs_verbal": 5, "gcs_motor": 6,
              "pupils": "both_reactive"},
    )
    assert response.status_code == 403
