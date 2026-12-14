from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api import deps
from app.core.config import settings
from app.core.exceptions import AccessDenied
from app.core.security import create_access_token
from app.main import app
from app.models.user import User
from app.repositories.item import ItemRepository
from app.routers.items import get_item_service
from app.schemas.item import ItemCreate, ItemUpdate
from app.schemas.reservation import ReservationCreate
from app.services.item import ItemService
from app.services.reservation import ReservationService


class FakeItemRepository:
    def __init__(self, item=None):
        self.item = item
        self.added = None
        self.deleted = None

    def get(self, item_id: int):
        if self.item is not None and self.item.id == item_id:
            return self.item
        return None

    def add(self, item):
        item.id = 12
        self.added = item
        self.item = item
        item.owner = User(
            id=item.owner_id,
            email="alice@example.com",
            password_hash="unused",
            display_name="Alice",
        )
        return item

    def delete(self, item):
        self.deleted = item


class FakeReservationRepository:
    def __init__(self, reservation):
        self.reservation = reservation

    def get(self, reservation_id: int):
        if self.reservation.id == reservation_id:
            return self.reservation
        return None


def _assert_unauthorized(error: HTTPException) -> None:
    assert error.status_code == 401
    assert error.detail == "Identifiants invalides ou expirés"
    assert error.headers == {"WWW-Authenticate": "Bearer"}


@pytest.mark.parametrize("token", [None, "not-a-jwt"])
def test_current_user_rejects_missing_or_malformed_token(token):
    with pytest.raises(HTTPException) as error:
        deps.get_current_user(token, object())

    _assert_unauthorized(error.value)


def test_current_user_rejects_expired_token():
    token = jwt.encode(
        {
            "sub": "42",
            "iat": datetime.now(timezone.utc) - timedelta(minutes=2),
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        settings.jwt_secret,
        algorithm="HS256",
    )

    with pytest.raises(HTTPException) as error:
        deps.get_current_user(token, object())

    _assert_unauthorized(error.value)


def test_current_user_rejects_deleted_account(monkeypatch):
    monkeypatch.setattr(
        deps.UserRepository,
        "get",
        lambda _self, _user_id: None,
    )

    with pytest.raises(HTTPException) as error:
        deps.get_current_user(create_access_token(42), object())

    _assert_unauthorized(error.value)


def test_current_user_loads_account_from_repository(monkeypatch):
    expected_user = User(id=42, email="alice@example.com", display_name="Alice")
    monkeypatch.setattr(
        deps.UserRepository,
        "get",
        lambda _self, user_id: expected_user if user_id == 42 else None,
    )

    assert deps.get_current_user(create_access_token(42), object()) is expected_user


def test_item_creation_uses_authenticated_user_not_request_owner_id():
    alice = User(
        id=1,
        email="alice@example.com",
        password_hash="unused",
        display_name="Alice",
    )
    repository = FakeItemRepository()
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[deps.get_current_user] = lambda: alice
    app.dependency_overrides[get_item_service] = lambda: ItemService(repository)
    try:
        response = TestClient(app).post(
            "/items",
            json={
                "owner_id": 2,
                "titre": "Vélo",
                "tarif_jour": 8.5,
            },
        )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 201
    assert repository.added.owner_id == alice.id
    assert response.json()["owner_id"] == alice.id


@pytest.mark.parametrize("path", ["/auth/me", "/reservations"])
def test_protected_route_returns_bearer_401_without_credentials(path):
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[deps.get_db] = lambda: None
    try:
        response = TestClient(app).get(path)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("POST", "/items", {"titre": "Vélo", "tarif_jour": 8.5}),
        ("PUT", "/items/1", {"titre": "Vélo", "tarif_jour": 8.5}),
        ("PATCH", "/items/1", {"titre": "Nouveau vélo"}),
        ("DELETE", "/items/1", None),
        (
            "POST",
            "/reservations",
            {
                "item_id": 1,
                "date_debut": "2026-12-20",
                "date_fin": "2026-12-21",
            },
        ),
        ("GET", "/reservations", None),
        ("GET", "/reservations/1", None),
        ("PATCH", "/reservations/1", {"statut": "annulee"}),
    ],
)
def test_every_protected_item_and_reservation_route_rejects_anonymous_requests(
    method, path, payload
):
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[deps.get_db] = lambda: None
    try:
        response = TestClient(app).request(method, path, json=payload)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_item_reads_are_public():
    item = SimpleNamespace(
        id=1,
        owner_id=2,
        titre="Vélo",
        description=None,
        tarif_jour=Decimal("8.50"),
        disponible=True,
        owner=SimpleNamespace(id=2, display_name="Bob"),
    )
    service = SimpleNamespace(
        list=lambda **_kwargs: [],
        get=lambda _item_id: item,
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[deps.get_db] = lambda: None
    app.dependency_overrides[get_item_service] = lambda: service
    try:
        client = TestClient(app)
        list_response = client.get("/items")
        detail_response = client.get("/items/1")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert list_response.status_code == 200
    assert list_response.json() == []
    assert detail_response.status_code == 200
    assert detail_response.json()["owner_id"] == 2


@pytest.mark.parametrize(
    ("method", "payload"),
    [
        ("PUT", {"titre": "Vélo modifié", "tarif_jour": 10}),
        ("PATCH", {"titre": "Vélo modifié"}),
        ("DELETE", None),
    ],
)
def test_item_mutation_routes_return_403_for_another_user(method, payload):
    item = SimpleNamespace(id=7, owner_id=1)
    bob = User(
        id=2,
        email="bob@example.com",
        password_hash="unused",
        display_name="Bob",
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[deps.get_current_user] = lambda: bob
    app.dependency_overrides[get_item_service] = lambda: ItemService(
        FakeItemRepository(item)
    )
    try:
        response = TestClient(app).request(method, "/items/7", json=payload)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 403


def test_item_mutations_reject_non_owner():
    item = SimpleNamespace(id=7, owner_id=1)
    service = ItemService(FakeItemRepository(item))

    with pytest.raises(AccessDenied):
        service.delete(7, user_id=2)


def test_item_mutation_returns_403_for_non_owner():
    item = SimpleNamespace(id=7, owner_id=1)
    bob = User(
        id=2,
        email="bob@example.com",
        password_hash="unused",
        display_name="Bob",
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[deps.get_current_user] = lambda: bob
    app.dependency_overrides[get_item_service] = lambda: ItemService(
        FakeItemRepository(item)
    )
    try:
        response = TestClient(app).delete("/items/7")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 403


def test_item_mutations_allow_owner():
    item = SimpleNamespace(id=7, owner_id=1)
    repository = FakeItemRepository(item)

    ItemService(repository).delete(7, user_id=1)

    assert repository.deleted is item


@pytest.mark.parametrize(
    ("operation", "payload"),
    [
        ("replace", ItemCreate(titre="Vélo neuf", tarif_jour=10)),
        ("update", ItemUpdate(titre="Vélo neuf")),
    ],
)
def test_item_updates_reject_non_owner(operation, payload):
    item = SimpleNamespace(id=7, owner_id=1)
    service = ItemService(FakeItemRepository(item))

    with pytest.raises(AccessDenied):
        getattr(service, operation)(7, payload, user_id=2)


def test_reservation_creation_uses_authenticated_borrower():
    repository = SimpleNamespace(
        has_active_overlap=lambda **_kwargs: False,
        add=lambda reservation: reservation,
    )
    item_repository = SimpleNamespace(
        get=lambda item_id: SimpleNamespace(id=item_id, disponible=True)
    )
    payload = ReservationCreate(
        item_id=7,
        date_debut=date(2026, 12, 20),
        date_fin=date(2026, 12, 22),
    )

    reservation = ReservationService(repository, item_repository).create(
        payload,
        borrower_id=42,
    )

    assert reservation.borrower_id == 42


@pytest.mark.parametrize("user_id", [2, 1])
def test_reservation_cancellation_allows_borrower_or_item_owner(user_id):
    reservation = SimpleNamespace(
        id=9,
        borrower_id=2,
        item=SimpleNamespace(owner_id=1),
        statut="active",
    )
    service = ReservationService(
        FakeReservationRepository(reservation),
        ItemRepository(object()),
    )

    assert service.cancel(9, user_id=user_id).statut == "annulee"


def test_reservation_cancellation_rejects_other_user():
    reservation = SimpleNamespace(
        id=9,
        borrower_id=2,
        item=SimpleNamespace(owner_id=1),
        statut="active",
    )
    service = ReservationService(
        FakeReservationRepository(reservation),
        ItemRepository(object()),
    )

    with pytest.raises(AccessDenied):
        service.cancel(9, user_id=3)
