
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.auth import routes as auth_routes
from app.core.permissions import get_current_user
from app.database.session import get_db
from app.users.models import User
from app.users.schemas import UserResponse


client = TestClient(app)


def create_test_user():
    return User(
        id=uuid4(),
        full_name="Test Doctor",
        email="doctor@example.com",
        password_hash="test-hash",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )


def test_successful_login(monkeypatch):
    user = create_test_user()

    monkeypatch.setattr(
        auth_routes,
        "authenticate_user",
        lambda db, email, password: (user, ["duty_doctor"]),
    )

    monkeypatch.setattr(
        auth_routes,
        "build_user_response",
        lambda db, user: UserResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            is_active=True,
            roles=["duty_doctor"],
            created_at=user.created_at,
        ),
    )

    app.dependency_overrides[get_db] = lambda: object()

    try:
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "doctor@example.com",
                "password": "correct-password",
            },
        )

        assert response.status_code == 200

        data = response.json()

        assert data["access_token"]
        assert data["token_type"] == "bearer"
        assert data["user"]["email"] == "doctor@example.com"
        assert "duty_doctor" in data["user"]["roles"]

    finally:
        app.dependency_overrides.clear()


def test_incorrect_password(monkeypatch):
    monkeypatch.setattr(
        auth_routes,
        "authenticate_user",
        lambda db, email, password: None,
    )

    app.dependency_overrides[get_db] = lambda: object()

    try:
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "doctor@example.com",
                "password": "wrong-password",
            },
        )

        assert response.status_code == 401
        assert response.json()["detail"] == "Incorrect email or password"

    finally:
        app.dependency_overrides.clear()


def test_profile_with_authenticated_user(monkeypatch):
    user = create_test_user()

    monkeypatch.setattr(
        auth_routes,
        "build_user_response",
        lambda db, user: UserResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            is_active=True,
            roles=["duty_doctor"],
            created_at=user.created_at,
        ),
    )

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: object()

    try:
        response = client.get("/api/v1/auth/me")

        assert response.status_code == 200
        assert response.json()["email"] == "doctor@example.com"
        assert "duty_doctor" in response.json()["roles"]

    finally:
        app.dependency_overrides.clear()


def test_profile_without_token():
    app.dependency_overrides[get_db] = lambda: object()

    try:
        response = client.get("/api/v1/auth/me")

        assert response.status_code == 401

    finally:
        app.dependency_overrides.clear()


def test_profile_with_invalid_token():
    app.dependency_overrides[get_db] = lambda: object()

    try:
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid-token"},
        )

        assert response.status_code == 401

    finally:
        app.dependency_overrides.clear()
