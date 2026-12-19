
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.permissions import require_roles
from app.users.models import User


def create_user():
    return User(
        id=uuid4(),
        full_name="Test Doctor",
        email="doctor@example.com",
        password_hash="test-hash",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )


def create_test_app():
    test_app = FastAPI()

    @test_app.get("/doctor-only")
    def doctor_only(
        user=__import__("fastapi").Depends(
            require_roles("duty_doctor")
        ),
    ):
        return {"message": "Access granted"}

    return test_app


def test_allowed_role_can_access():
    test_app = create_test_app()
    user = create_user()

    from app.core.permissions import get_current_user
    from app.database.session import get_db
    from app.auth.service import get_user_roles

    test_app.dependency_overrides[get_current_user] = lambda: user
    test_app.dependency_overrides[get_db] = lambda: object()

    original_get_user_roles = get_user_roles

    import app.core.permissions as permissions

    permissions.get_user_roles = lambda db, user_id: ["duty_doctor"]

    try:
        response = TestClient(test_app).get("/doctor-only")
        assert response.status_code == 200
        assert response.json()["message"] == "Access granted"
    finally:
        permissions.get_user_roles = original_get_user_roles


def test_disallowed_role_is_forbidden():
    test_app = create_test_app()
    user = create_user()

    from app.core.permissions import get_current_user
    from app.database.session import get_db
    import app.core.permissions as permissions

    test_app.dependency_overrides[get_current_user] = lambda: user
    test_app.dependency_overrides[get_db] = lambda: object()

    original_get_user_roles = permissions.get_user_roles
    permissions.get_user_roles = lambda db, user_id: ["receiving_hospital"]

    try:
        response = TestClient(test_app).get("/doctor-only")
        assert response.status_code == 403
    finally:
        permissions.get_user_roles = original_get_user_roles
