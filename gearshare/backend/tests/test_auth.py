from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.core.exceptions import EmailAlreadyUsed
from app.core.security import verify_password
from app.models.user import User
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
