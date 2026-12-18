from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.main import app
from app.models.user import User
from app.routers.reservations import get_reservation_service
from app.services.reservation import ReservationService


class FakeReservationRepository:
    def __init__(self, reservation):
        self.reservation = reservation

    def get(self, reservation_id: int):
        if self.reservation is not None and self.reservation.id == reservation_id:
            return self.reservation
        return None

    def get_for_update(self, reservation_id: int):
        return self.get(reservation_id)


def _reservation(*, status="active"):
    return SimpleNamespace(
        id=9,
        item_id=7,
        borrower_id=2,
        date_debut=date(2026, 12, 20),
        date_fin=date(2026, 12, 22),
        statut=status,
        closed_at=None,
        item=SimpleNamespace(id=7, titre="Vélo", owner_id=1),
    )


def _owner() -> User:
    return User(
        id=1,
        email="owner@example.com",
        password_hash="unused",
        display_name="Owner",
    )


def _client(service, user=None):
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_reservation_service] = lambda: service
    app.dependency_overrides[deps.get_db] = lambda: None
    if user is not None:
        app.dependency_overrides[deps.get_current_user] = lambda: user
    return TestClient(app), previous_overrides


def _restore_overrides(previous_overrides):
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)


def test_ac_01_1_closes_active_reservation_for_item_owner():
    reservation = _reservation()
    service = ReservationService(FakeReservationRepository(reservation), object())
    client, previous_overrides = _client(service, _owner())
    try:
        response = client.post("/reservations/9/complete")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json()["statut"] == "terminee"
    assert reservation.statut == "terminee"
    assert reservation.closed_at is not None


def test_ac_01_2_rejects_non_owner_without_changing_reservation():
    reservation = _reservation()
    non_owner = User(
        id=3,
        email="other@example.com",
        password_hash="unused",
        display_name="Other",
    )
    service = ReservationService(FakeReservationRepository(reservation), object())
    client, previous_overrides = _client(service, non_owner)
    try:
        response = client.post("/reservations/9/complete")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 403
    assert reservation.statut == "active"
    assert reservation.closed_at is None


@pytest.mark.parametrize(
    ("reservation", "expected_status"),
    [
        (None, 404),
        (_reservation(status="annulee"), 409),
        (_reservation(status="terminee"), 409),
    ],
)
def test_ac_01_3_rejects_missing_or_non_active_reservation(
    reservation, expected_status
):
    service = ReservationService(FakeReservationRepository(reservation), object())
    client, previous_overrides = _client(service, _owner())
    try:
        response = client.post("/reservations/9/complete")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == expected_status
    if reservation is not None:
        assert reservation.statut in {"annulee", "terminee"}
        assert reservation.closed_at is None


def test_ac_01_4_requires_authentication_to_complete_reservation():
    service = ReservationService(FakeReservationRepository(_reservation()), object())
    client, previous_overrides = _client(service)
    try:
        response = client.post("/reservations/9/complete")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
