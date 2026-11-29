from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.exceptions import EmailAlreadyUsed
from app.core.security import hash_password, verify_password
from app.main import app
from app.models.user import User
from app.routers.auth import get_auth_service
from app.schemas.user import UserCreate, UserRead
from app.services.auth import AuthService


class FakeUserRepository:
    def __init__(self, existing: User | None = None) -> None:
        self.existing = existing
        self.added: User | None = None

    def get_by_email(self, email: str) -> User | None:
        if self.existing is not None and self.existing.email == email:
            return self.existing
        return None

    def add(self, user: User) -> User:
        self.added = user
        user.id = 1
        user.created_at = datetime.now(timezone.utc)
        return user


def test_registration_hashes_password_and_returns_public_user() -> None:
    repository = FakeUserRepository()
    payload = UserCreate(
        email="person@example.com",
        password="a-strong-password",
        display_name="Person",
    )

    user = AuthService(repository).register(payload)

    assert repository.added is user
    assert user.password_hash != payload.password
    assert verify_password(payload.password, user.password_hash)
    public_user = UserRead.model_validate(user)
    assert "password_hash" not in public_user.model_dump()


def test_registration_rejects_an_existing_email() -> None:
    repository = FakeUserRepository(existing=User(email="person@example.com"))
    payload = UserCreate(
        email="person@example.com",
        password="a-strong-password",
        display_name="Person",
    )

    with pytest.raises(EmailAlreadyUsed):
        AuthService(repository).register(payload)

    assert repository.added is None


def test_authentication_returns_user_only_for_matching_credentials() -> None:
    password = "a-strong-password"
    user = User(
        email="person@example.com",
        password_hash=hash_password(password),
    )
    service = AuthService(FakeUserRepository(existing=user))

    assert service.authenticate("person@example.com", password) is user
    assert service.authenticate("person@example.com", "wrong-password") is None
    assert service.authenticate("missing@example.com", password) is None


def test_login_returns_bearer_token_for_form_credentials() -> None:
    password = "a-strong-password"
    user = User(
        id=42,
        email="person@example.com",
        password_hash=hash_password(password),
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        FakeUserRepository(existing=user)
    )
    try:
        response = TestClient(app).post(
            "/auth/login",
            data={"username": user.email, "password": password},
        )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["expires_in"] > 0


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("person@example.com", "wrong-password"),
        ("missing@example.com", "a-strong-password"),
    ],
)
def test_login_returns_same_bearer_401_for_invalid_credentials(
    username: str, password: str
) -> None:
    user = User(
        email="person@example.com",
        password_hash=hash_password("a-strong-password"),
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(
        FakeUserRepository(existing=user)
    )
    try:
        response = TestClient(app).post(
            "/auth/login",
            data={"username": username, "password": password},
        )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 401
    assert response.json() == {"detail": "Email ou mot de passe incorrect"}
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("password", ["too-short", "x" * 129])
def test_user_create_rejects_password_outside_length_bounds(password: str) -> None:
    with pytest.raises(ValidationError):
        UserCreate(
            email="person@example.com",
            password=password,
            display_name="Person",
        )


def test_user_create_rejects_invalid_email() -> None:
    with pytest.raises(ValidationError):
        UserCreate(
            email="not-an-email",
            password="a-strong-password",
            display_name="Person",
        )
