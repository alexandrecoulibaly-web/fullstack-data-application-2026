import importlib.util
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import Barrier, Lock
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import deps
from app.core.exceptions import AccessDenied, BusinessConflict, ResourceNotFound
from app.main import app
from app.models import Base
from app.models.item import Item
from app.models.reservation import Reservation
from app.models.user import User
from app.repositories.reservation import ReservationRepository
from app.routers.reservations import get_reservation_service
from app.schemas.reservation import ReservationCreate
from app.services.reservation import ReservationService


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "f2a3b4c5d6e7_demandes_reservation.py"
)
SPEC = importlib.util.spec_from_file_location("demandes_reservation", MIGRATION_PATH)
assert SPEC is not None and SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


class FakeReservationRepository:
    def __init__(self, reservations=None, active_overlap=False, borrower=None):
        self.reservations = {
            reservation.id: reservation for reservation in reservations or []
        }
        self.active_overlap = active_overlap
        self.borrower = borrower
        self.added = []
        self.calls = []

    def get(self, reservation_id):
        self.calls.append("get_reservation")
        return self.reservations.get(reservation_id)

    def get_for_update(self, reservation_id):
        self.calls.append("lock_reservation")
        return self.reservations.get(reservation_id)

    def has_active_overlap(self, **_kwargs):
        self.calls.append("check_overlap")
        return self.active_overlap or any(
            reservation.statut == "active"
            for reservation in self.reservations.values()
        )

    def list(self, *, user_id, item_id=None, skip=0, limit=20):
        visible = [
            reservation
            for reservation in self.reservations.values()
            if (
                reservation.borrower_id == user_id
                or reservation.item.owner_id == user_id
            )
            and (item_id is None or reservation.item_id == item_id)
        ]
        return visible[skip : skip + limit]

    def add(self, reservation):
        reservation.id = len(self.added) + 9
        reservation.item = Item(
            id=reservation.item_id,
            owner_id=1,
            titre="Item",
            tarif_jour=1,
            disponible=True,
        )
        reservation.borrower = self.borrower or User(
            id=reservation.borrower_id,
            email="borrower@example.com",
            password_hash="private",
            display_name="Borrower",
        )
        self.added.append(reservation)
        return reservation


class BarrierReservationRepository(FakeReservationRepository):
    def __init__(self, reservations, initial_read_barrier):
        super().__init__(reservations)
        self.initial_read_barrier = initial_read_barrier

    def get(self, reservation_id):
        reservation = super().get(reservation_id)
        self.initial_read_barrier.wait()
        return reservation


class FakeItemRepository:
    def __init__(self, item=None, calls=None):
        self.item = item
        self.calls = calls if calls is not None else []

    def get(self, item_id):
        return self.item

    def get_for_update(self, item_id):
        self.calls.append("lock_item")
        return self.item


class LockedFakeItemRepository(FakeItemRepository):
    def __init__(self, item):
        super().__init__(item)
        self.lock = Lock()

    def get_for_update(self, item_id):
        self.lock.acquire()
        return super().get_for_update(item_id)

    def release(self):
        self.lock.release()


def _item(owner_id=1):
    return SimpleNamespace(
        id=7,
        owner_id=owner_id,
        titre="Item",
        disponible=True,
    )


def _reservation(*, reservation_id=9, status="en_attente", item=None):
    return SimpleNamespace(
        id=reservation_id,
        item_id=7,
        borrower_id=2,
        date_debut=date(2026, 12, 20),
        date_fin=date(2026, 12, 22),
        statut=status,
        item=item or _item(),
        borrower=SimpleNamespace(
            id=2,
            email="borrower@example.com",
            password_hash="private",
            display_name="Borrower",
        ),
    )


def _owner():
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


def _payload(item_id=7):
    return ReservationCreate(
        item_id=item_id,
        date_debut=date(2026, 12, 20),
        date_fin=date(2026, 12, 22),
    )


def test_reservation_migration_adds_states_and_downgrade_preserves_rows():
    engine = sa.create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE reservations ("
                "id INTEGER PRIMARY KEY, statut VARCHAR(20) NOT NULL, "
                "CONSTRAINT statut_valide "
                "CHECK (statut IN ('active', 'annulee', 'terminee')))"
            )
            connection.exec_driver_sql(
                "INSERT INTO reservations (id, statut) "
                "VALUES (1, 'active'), (2, 'annulee'), (3, 'terminee')"
            )
            operations = Operations(MigrationContext.configure(connection))
            with Operations.context(operations.migration_context):
                MIGRATION.upgrade()

            connection.exec_driver_sql(
                "INSERT INTO reservations (id, statut) "
                "VALUES (4, 'en_attente'), (5, 'refusee')"
            )
            assert connection.exec_driver_sql(
                "SELECT statut FROM reservations ORDER BY id"
            ).scalars().all() == [
                "active",
                "annulee",
                "terminee",
                "en_attente",
                "refusee",
            ]

            with Operations.context(operations.migration_context):
                MIGRATION.downgrade()

            assert connection.exec_driver_sql(
                "SELECT statut FROM reservations ORDER BY id"
            ).scalars().all() == [
                "active",
                "annulee",
                "terminee",
                "annulee",
                "annulee",
            ]
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.exec_driver_sql(
                    "INSERT INTO reservations (id, statut) VALUES (6, 'en_attente')"
                )
    finally:
        engine.dispose()


def test_reservation_repository_filters_lists_to_owner_and_borrower():
    engine = sa.create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            db.add_all(
                [
                    User(
                        id=user_id,
                        email=f"user{user_id}@example.com",
                        password_hash="unused",
                        display_name=f"User {user_id}",
                    )
                    for user_id in (1, 2, 3, 4, 5)
                ]
            )
            db.add_all(
                [
                    Item(
                        id=7,
                        owner_id=1,
                        titre="Item owner 1",
                        tarif_jour=Decimal("10.00"),
                        disponible=True,
                    ),
                    Item(
                        id=8,
                        owner_id=4,
                        titre="Item owner 4",
                        tarif_jour=Decimal("10.00"),
                        disponible=True,
                    ),
                ]
            )
            db.add_all(
                [
                    Reservation(
                        id=10,
                        item_id=7,
                        borrower_id=2,
                        date_debut=date(2026, 12, 20),
                        date_fin=date(2026, 12, 22),
                        statut="en_attente",
                    ),
                    Reservation(
                        id=11,
                        item_id=7,
                        borrower_id=3,
                        date_debut=date(2026, 12, 20),
                        date_fin=date(2026, 12, 22),
                        statut="en_attente",
                    ),
                    Reservation(
                        id=12,
                        item_id=8,
                        borrower_id=2,
                        date_debut=date(2026, 12, 20),
                        date_fin=date(2026, 12, 22),
                        statut="en_attente",
                    ),
                    Reservation(
                        id=13,
                        item_id=8,
                        borrower_id=5,
                        date_debut=date(2026, 12, 20),
                        date_fin=date(2026, 12, 22),
                        statut="en_attente",
                    ),
                ]
            )
            db.flush()
            repository = ReservationRepository(db)

            assert [
                reservation.id
                for reservation in repository.list(user_id=1, item_id=7)
            ] == [10, 11]
            assert [
                reservation.id for reservation in repository.list(user_id=2)
            ] == [10, 12]
            assert repository.list(user_id=3, item_id=8) == []
            assert repository.get(10).borrower.display_name == "User 2"
    finally:
        engine.dispose()


def test_ac_01_1_creates_pending_reservation_for_authenticated_borrower():
    borrower = User(
        id=42,
        email="borrower@example.com",
        password_hash="unused",
        display_name="Borrower",
    )
    repository = FakeReservationRepository(borrower=borrower)
    service = ReservationService(repository, FakeItemRepository(_item()))
    client, previous_overrides = _client(service, borrower)
    try:
        response = client.post(
            "/reservations",
            json={
                "item_id": 7,
                "date_debut": "2026-12-20",
                "date_fin": "2026-12-22",
            },
        )
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 201
    assert response.json()["statut"] == "en_attente"
    assert response.json()["borrower_id"] == 42
    assert repository.added[0].borrower_id == 42


def test_ac_01_2_rejects_anonymous_invalid_or_missing_item_request():
    service = ReservationService(
        FakeReservationRepository(), FakeItemRepository(_item())
    )
    client, previous_overrides = _client(service)
    try:
        anonymous_response = client.post(
            "/reservations",
            json={
                "item_id": 7,
                "date_debut": "2026-12-20",
                "date_fin": "2026-12-22",
            },
        )
    finally:
        _restore_overrides(previous_overrides)

    borrower = User(
        id=42,
        email="borrower@example.com",
        password_hash="unused",
        display_name="Borrower",
    )
    service = ReservationService(FakeReservationRepository(), FakeItemRepository())
    client, previous_overrides = _client(service, borrower)
    try:
        invalid_response = client.post(
            "/reservations",
            json={
                "item_id": 7,
                "date_debut": "2026-12-22",
                "date_fin": "2026-12-20",
            },
        )
        missing_item_response = client.post(
            "/reservations",
            json={
                "item_id": 7,
                "date_debut": "2026-12-20",
                "date_fin": "2026-12-22",
            },
        )
    finally:
        _restore_overrides(previous_overrides)

    assert anonymous_response.status_code == 401
    assert invalid_response.status_code == 422
    assert missing_item_response.status_code == 404
    assert not service.reservations.added


def test_ac_01_3_rejects_request_overlapping_confirmed_reservation():
    repository = FakeReservationRepository(active_overlap=True)
    service = ReservationService(repository, FakeItemRepository(_item()))

    with pytest.raises(BusinessConflict):
        service.create(_payload(), borrower_id=42)

    assert repository.added == []


def test_ac_01_4_allows_overlapping_pending_requests():
    repository = FakeReservationRepository()
    service = ReservationService(repository, FakeItemRepository(_item()))

    first = service.create(_payload(), borrower_id=42)
    second = service.create(_payload(), borrower_id=43)

    assert first.statut == second.statut == "en_attente"
    assert [reservation.borrower_id for reservation in repository.added] == [42, 43]


def test_ac_02_1_owner_accepts_pending_reservation_without_overlap():
    calls = []
    reservation = _reservation()
    repository = FakeReservationRepository([reservation])
    repository.calls = calls
    service = ReservationService(repository, FakeItemRepository(_item(), calls))

    accepted = service.accept(9, user_id=1)

    assert accepted.statut == "active"
    assert calls.index("lock_item") < calls.index("check_overlap")
    assert calls.index("lock_item") < calls.index("lock_reservation")


def test_ac_02_2_rejects_acceptance_when_confirmed_reservation_overlaps():
    reservation = _reservation()
    repository = FakeReservationRepository([reservation], active_overlap=True)
    service = ReservationService(repository, FakeItemRepository(_item()))

    with pytest.raises(BusinessConflict):
        service.accept(9, user_id=1)

    assert reservation.statut == "en_attente"


def test_ac_02_4_owner_rejects_pending_reservation():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )

    rejected = service.reject(9, user_id=1)

    assert rejected.statut == "refusee"


def test_ac_02_5_non_owner_cannot_decide_reservation():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )

    with pytest.raises(AccessDenied):
        service.accept(9, user_id=3)
    with pytest.raises(AccessDenied):
        service.reject(9, user_id=3)

    assert reservation.statut == "en_attente"


@pytest.mark.parametrize(
    ("reservation", "decision", "expected_error"),
    [
        (None, "accept", ResourceNotFound),
        (None, "reject", ResourceNotFound),
        (_reservation(status="active"), "accept", BusinessConflict),
        (_reservation(status="refusee"), "reject", BusinessConflict),
    ],
)
def test_ac_02_6_rejects_missing_or_already_decided_reservation(
    reservation, decision, expected_error
):
    service = ReservationService(
        FakeReservationRepository([reservation] if reservation else []),
        FakeItemRepository(_item()),
    )

    with pytest.raises(expected_error):
        getattr(service, decision)(9, user_id=1)


def test_ac_02_3_concurrent_overlapping_acceptances_confirm_at_most_one():
    reservations = [_reservation(reservation_id=9), _reservation(reservation_id=10)]
    repository = BarrierReservationRepository(reservations, Barrier(2))
    item_repository = LockedFakeItemRepository(_item())
    service = ReservationService(repository, item_repository)

    def decide(reservation_id):
        try:
            return service.accept(reservation_id, user_id=1).statut
        except BusinessConflict:
            return "conflict"
        finally:
            item_repository.release()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(decide, (9, 10)))

    assert results.count("active") == 1
    assert results.count("conflict") == 1
    assert sum(reservation.statut == "active" for reservation in reservations) == 1


def test_ac_02_1_owner_accepts_pending_reservation_via_api():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )
    client, previous_overrides = _client(service, _owner())
    try:
        response = client.post("/reservations/9/accept")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json()["statut"] == "active"
    assert reservation.statut == "active"


def test_ac_02_4_owner_rejects_pending_reservation_via_api():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )
    client, previous_overrides = _client(service, _owner())
    try:
        response = client.post("/reservations/9/reject")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json()["statut"] == "refusee"
    assert reservation.statut == "refusee"


def test_ac_02_5_non_owner_and_anonymous_decisions_are_rejected():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )
    non_owner = User(
        id=3,
        email="other@example.com",
        password_hash="unused",
        display_name="Other",
    )
    client, previous_overrides = _client(service, non_owner)
    try:
        non_owner_accept = client.post("/reservations/9/accept")
        non_owner_reject = client.post("/reservations/9/reject")
    finally:
        _restore_overrides(previous_overrides)

    client, previous_overrides = _client(service)
    try:
        anonymous_accept = client.post("/reservations/9/accept")
        anonymous_reject = client.post("/reservations/9/reject")
    finally:
        _restore_overrides(previous_overrides)

    assert non_owner_accept.status_code == 403
    assert non_owner_reject.status_code == 403
    assert anonymous_accept.status_code == 401
    assert anonymous_reject.status_code == 401
    assert reservation.statut == "en_attente"


@pytest.mark.parametrize(
    ("path", "reservation", "expected_status"),
    [
        ("/reservations/9/accept", None, 404),
        ("/reservations/9/reject", None, 404),
        ("/reservations/9/accept", _reservation(status="active"), 409),
        ("/reservations/9/reject", _reservation(status="refusee"), 409),
    ],
)
def test_ac_02_6_missing_and_non_pending_decisions_return_explicit_errors(
    path, reservation, expected_status
):
    service = ReservationService(
        FakeReservationRepository([reservation] if reservation else []),
        FakeItemRepository(_item()),
    )
    client, previous_overrides = _client(service, _owner())
    try:
        response = client.post(path)
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == expected_status


def test_ac_03_2_owner_and_borrower_can_read_reservation_identity():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )
    borrower = User(
        id=2,
        email="borrower@example.com",
        password_hash="unused",
        display_name="Borrower",
    )

    for user in (_owner(), borrower):
        client, previous_overrides = _client(service, user)
        try:
            response = client.get("/reservations/9")
        finally:
            _restore_overrides(previous_overrides)

        assert response.status_code == 200
        assert response.json()["borrower"] == {"display_name": "Borrower"}


def test_ac_03_3_unrelated_user_cannot_read_reservation_or_borrower_identity():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )
    unrelated = User(
        id=3,
        email="other@example.com",
        password_hash="unused",
        display_name="Other",
    )
    client, previous_overrides = _client(service, unrelated)
    try:
        response = client.get("/reservations/9")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 403
    assert "Borrower" not in response.text
    assert "borrower@example.com" not in response.text


def test_reservation_response_never_exposes_borrower_email():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository(_item())
    )
    client, previous_overrides = _client(service, _owner())
    try:
        response = client.get("/reservations/9")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json()["borrower"] == {"display_name": "Borrower"}
    assert "email" not in response.json()["borrower"]
    assert "borrower@example.com" not in response.text


def test_reservation_list_is_limited_to_owner_and_borrower():
    reservations = [
        _reservation(reservation_id=9, item=_item(owner_id=1)),
        _reservation(
            reservation_id=10,
            item=_item(owner_id=1),
        ),
        _reservation(
            reservation_id=11,
            item=_item(owner_id=4),
        ),
    ]
    reservations[1].borrower_id = 3
    reservations[2].borrower_id = 5
    service = ReservationService(
        FakeReservationRepository(reservations), FakeItemRepository()
    )

    for user, expected_ids in ((_owner(), {9, 10}), (User(
        id=2,
        email="borrower@example.com",
        password_hash="unused",
        display_name="Borrower",
    ), {9})):
        client, previous_overrides = _client(service, user)
        try:
            response = client.get("/reservations?item_id=7")
        finally:
            _restore_overrides(previous_overrides)

        assert response.status_code == 200
        assert {reservation["id"] for reservation in response.json()} == expected_ids


def test_unrelated_user_gets_empty_reservation_list():
    reservation = _reservation()
    service = ReservationService(
        FakeReservationRepository([reservation]), FakeItemRepository()
    )
    unrelated = User(
        id=3,
        email="other@example.com",
        password_hash="unused",
        display_name="Other",
    )
    client, previous_overrides = _client(service, unrelated)
    try:
        response = client.get("/reservations?item_id=7")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json() == []
