import hashlib
import secrets
import pytest
import jwt
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.security import (
    ALGORITHM,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_hash_password_produces_different_hashes_for_same_password():
    password = "SuperSecretPassword123!"
    hash1 = hash_password(password)
    hash2 = hash_password(password)

    assert hash1 != hash2
    assert verify_password(password, hash1) is True
    assert verify_password(password, hash2) is True


def test_verify_password_accepts_valid_and_rejects_invalid():
    password = "CorrectHorseBatteryStaple"
    hashed = hash_password(password)

    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("", hashed) is False


@pytest.mark.parametrize(
    "malformed_hash",
    [
        "x",
        "",
        "only$two$parts",
        "pbkdf2_sha256$not_an_int$aabb$ccdd",
        "pbkdf2_sha256$600000$not_valid_hex$ccdd",
        "pbkdf2_sha256$600000$aabb$not_valid_hex",
    ],
)
def test_verify_password_rejects_malformed_hash_without_raising(malformed_hash: str):
    assert verify_password("any_password", malformed_hash) is False


def test_verify_password_rejects_unknown_algorithm():
    stored = f"md5$600000${'aa' * 16}${'bb' * 32}"
    assert verify_password("any_password", stored) is False


def test_verify_password_supports_different_iteration_counts():
    password = "LegacyPassword42"
    custom_iterations = 10_000  # Faster for test and simulates an older/newer setting
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, custom_iterations)
    stored_custom = f"{ALGORITHM}${custom_iterations}${salt.hex()}${dk.hex()}"

    assert verify_password(password, stored_custom) is True
    assert verify_password("WrongPassword", stored_custom) is False


def test_access_token_contains_only_required_claims_and_decodes_user_id():
    token = create_access_token(42)

    payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])

    assert set(payload) == {"sub", "iat", "exp"}
    assert payload["sub"] == "42"
    assert isinstance(payload["iat"], int)
    assert isinstance(payload["exp"], int)
    assert decode_access_token(token) == 42


@pytest.mark.parametrize(
    "secret",
    [
        "secret",
        "x" * 31,
        "replace-with-a-random-secret-at-least-32-bytes-long",
    ],
)
def test_settings_reject_jwt_secrets_shorter_than_32_bytes(secret: str):
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite://", jwt_secret=secret)


def test_settings_accept_a_jwt_secret_of_32_bytes():
    configured = Settings(database_url="sqlite://", jwt_secret="x" * 32)

    assert configured.jwt_secret == "x" * 32