
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.clinical.routes import router as clinical_router
from app.core.permissions import get_current_user
from app.database.session import get_db
import app.core.permissions as permissions


def create_test_app():
    test_app = FastAPI()
    test_app.include_router(clinical_router, prefix="/api/v1")
    return test_app


def test_clinical_routes_require_authentication():
    test_app = create_test_app()

    response = TestClient(test_app).get(
        "/api/v1/clinical/cases"
    )

    assert response.status_code == 401


def test_clinical_routes_reject_unauthorized_role():
    test_app = create_test_app()

    class FakeUser:
        id = uuid4()
        is_active = True

    test_app.dependency_overrides[get_current_user] = lambda: FakeUser()
    test_app.dependency_overrides[get_db] = lambda: object()

    original_get_user_roles = permissions.get_user_roles
    permissions.get_user_roles = lambda db, user_id: ["receiving_hospital"]

    try:
        response = TestClient(test_app).get(
            "/api/v1/clinical/cases",
            params={"hospital_id": str(uuid4())},
        )

        assert response.status_code == 403

    finally:
        permissions.get_user_roles = original_get_user_roles
        test_app.dependency_overrides.clear()
