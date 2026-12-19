
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.decision_support.routes import router as decision_router
from app.core.permissions import get_current_user
from app.database.session import get_db
import app.core.permissions as permissions


def create_test_app():
    test_app = FastAPI()
    test_app.include_router(decision_router, prefix="/api/v1")
    return test_app


def test_decision_support_requires_authentication():
    test_app = create_test_app()

    response = TestClient(test_app).post(
        "/api/v1/decision-support/cases/00000000-0000-0000-0000-000000000001/evaluate",
        json={
            "specialist_review_requested": True,
            "emergency_escalation_activated": False,
            "clinician_note": "Synthetic test",
        },
    )

    assert response.status_code == 401


def test_decision_support_rejects_unauthorized_role():
    test_app = create_test_app()

    class FakeUser:
        id = "00000000-0000-0000-0000-000000000001"
        is_active = True

    test_app.dependency_overrides[get_current_user] = lambda: FakeUser()
    test_app.dependency_overrides[get_db] = lambda: object()

    original_get_user_roles = permissions.get_user_roles
    permissions.get_user_roles = lambda db, user_id: ["receiving_hospital"]

    try:
        response = TestClient(test_app).post(
            "/api/v1/decision-support/cases/00000000-0000-0000-0000-000000000001/evaluate",
            json={
                "specialist_review_requested": True,
                "emergency_escalation_activated": False,
                "clinician_note": "Synthetic test",
            },
        )

        assert response.status_code == 403

    finally:
        permissions.get_user_roles = original_get_user_roles
        test_app.dependency_overrides.clear()
