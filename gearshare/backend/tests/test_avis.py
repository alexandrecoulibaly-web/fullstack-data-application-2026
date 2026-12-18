from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.main import app
from app.models.user import User
from app.routers.avis import get_avis_service
from app.services.avis import AvisService


class FakeAvisRepository:
    def __init__(self, reservation, item, existing=None):
        self.reservation = reservation
        self.item = item
        self.existing = existing
        self.added = None
        self.lock_events = []
        self.public_reviews = []
        self.item_lookups = []
        self.public_review_reads = 0

    def get_item(self, item_id: int):
        self.item_lookups.append(item_id)
        if self.item is not None and self.item.id == item_id:
            return self.item
        return None

    def list_for_item(self, item_id: int):
        self.public_review_reads += 1
        return self.public_reviews

    def get_reservation_for_update(self, reservation_id: int):
        self.lock_events.append("reservation")
        if self.reservation is not None and self.reservation.id == reservation_id:
            return self.reservation
        return None

    def exists_for_reservation(self, reservation_id: int) -> bool:
        self.lock_events.append("review-check")
        return (
            self.existing is not None
            and self.existing.reservation_id == reservation_id
        )

    def get_item_for_update(self, item_id: int):
        self.lock_events.append("item")
        if self.item is not None and self.item.id == item_id:
            return self.item
        return None

    def add(self, avis):
        self.lock_events.append("add")
        avis.id = 31
        avis.created_at = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.added = avis
        self.existing = avis
        return avis


def _reservation(*, status="terminee", borrower_id=2):
    return SimpleNamespace(
        id=9,
        item_id=7,
        borrower_id=borrower_id,
        statut=status,
        date_debut=date(2026, 12, 20),
        date_fin=date(2026, 12, 22),
    )


def _item(*, count=0, total=0, average=None):
    return SimpleNamespace(
        id=7,
        avis_count=count,
        avis_total_notes=total,
        avis_average=average,
    )


def _borrower(user_id=2):
    return User(
        id=user_id,
        email="borrower@example.com",
        password_hash="unused",
        display_name="Borrower",
    )


def _client(service, user=None):
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_avis_service] = lambda: service
    app.dependency_overrides[deps.get_db] = lambda: None
    if user is not None:
        app.dependency_overrides[deps.get_current_user] = lambda: user
    return TestClient(app), previous_overrides


def _restore_overrides(previous_overrides):
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)


def test_ac_02_1_borrower_submits_one_immutable_review_for_completed_reservation():
    repository = FakeAvisRepository(_reservation(), _item())
    service = AvisService(repository)
    client, previous_overrides = _client(service, _borrower())
    try:
        response = client.post(
            "/reservations/9/reviews",
            json={"note": 5, "commentaire": "Très bon matériel"},
        )
        update_response = client.patch(
            "/reservations/9/reviews",
            json={"note": 1, "commentaire": "modification"},
        )
        delete_response = client.delete("/reservations/9/reviews")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 201
    assert response.json()["reservation_id"] == 9
    assert response.json()["note"] == 5
    assert response.json()["commentaire"] == "Très bon matériel"
    assert response.json()["created_at"] == "2026-12-17T00:00:00Z"
    assert update_response.status_code == 405
    assert delete_response.status_code == 405
    assert repository.added.note == 5
    assert repository.lock_events == ["reservation", "review-check", "item", "add"]


@pytest.mark.parametrize("commentaire", [None, "Très bon matériel"])
def test_ac_02_1_accepts_an_optional_comment(commentaire):
    repository = FakeAvisRepository(_reservation(), _item())
    client, previous_overrides = _client(AvisService(repository), _borrower())
    try:
        response = client.post(
            "/reservations/9/reviews",
            json={"note": 4, "commentaire": commentaire},
        )
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 201
    assert repository.added.commentaire == commentaire


@pytest.mark.parametrize("status", ["active", "annulee"])
def test_ac_02_2_rejects_review_for_active_or_cancelled_reservation(status):
    repository = FakeAvisRepository(_reservation(status=status), _item())
    client, previous_overrides = _client(AvisService(repository), _borrower())
    try:
        response = client.post("/reservations/9/reviews", json={"note": 4})
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 409
    assert repository.added is None
    assert repository.item.avis_count == 0


def test_ac_02_3_rejects_review_from_non_borrower():
    repository = FakeAvisRepository(_reservation(), _item())
    client, previous_overrides = _client(AvisService(repository), _borrower(3))
    try:
        response = client.post("/reservations/9/reviews", json={"note": 4})
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 403
    assert repository.added is None
    assert repository.item.avis_count == 0


def test_ac_02_4_rejects_duplicate_review_without_changing_original():
    original = SimpleNamespace(reservation_id=9, note=5, commentaire="Original")
    repository = FakeAvisRepository(_reservation(), _item(), existing=original)
    client, previous_overrides = _client(AvisService(repository), _borrower())
    try:
        response = client.post(
            "/reservations/9/reviews",
            json={"note": 1, "commentaire": "Remplacement"},
        )
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 409
    assert repository.existing is original
    assert original.note == 5
    assert original.commentaire == "Original"
    assert repository.item.avis_count == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"note": 3.5},
        {"note": True},
        {"note": 0},
        {"note": 6},
        {"note": 4, "commentaire": "x" * 501},
    ],
)
def test_ac_02_5_rejects_non_integer_or_out_of_range_rating(payload):
    repository = FakeAvisRepository(_reservation(), _item())
    client, previous_overrides = _client(AvisService(repository), _borrower())
    try:
        response = client.post("/reservations/9/reviews", json=payload)
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 422
    assert repository.lock_events == []
    assert repository.added is None


def test_ac_02_6_rejects_missing_reservation_or_anonymous_review():
    repository = FakeAvisRepository(None, _item())
    client, previous_overrides = _client(AvisService(repository), _borrower())
    try:
        missing_response = client.post("/reservations/9/reviews", json={"note": 4})
    finally:
        _restore_overrides(previous_overrides)

    assert missing_response.status_code == 404
    assert repository.added is None

    client, previous_overrides = _client(AvisService(repository))
    try:
        anonymous_response = client.post(
            "/reservations/9/reviews", json={"note": 4}
        )
    finally:
        _restore_overrides(previous_overrides)

    assert anonymous_response.status_code == 401
    assert anonymous_response.headers["www-authenticate"] == "Bearer"


def test_review_updates_locked_item_aggregates_with_half_up_rounding():
    item = _item(count=3, total=6, average=Decimal("2.0"))
    repository = FakeAvisRepository(_reservation(), item)
    client, previous_overrides = _client(AvisService(repository), _borrower())
    try:
        response = client.post("/reservations/9/reviews", json={"note": 3})
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 201
    assert item.avis_count == 4
    assert item.avis_total_notes == 9
    assert item.avis_average == Decimal("2.3")


def test_ac_03_1_public_item_reviews_include_average_count_and_individual_reviews():
    repository = FakeAvisRepository(
        None, _item(count=2, total=9, average=Decimal("4.5"))
    )
    repository.public_reviews = [
        (
            SimpleNamespace(
                reservation_id=12,
                note=5,
                commentaire="Très bon matériel",
                created_at=datetime(2026, 12, 17, tzinfo=timezone.utc),
                borrower_id=2,
            ),
            "Borrower",
        ),
        (
            SimpleNamespace(
                reservation_id=11,
                note=4,
                commentaire=None,
                created_at=datetime(2026, 12, 16, tzinfo=timezone.utc),
                borrower_id=3,
            ),
            "Another borrower",
        ),
    ]
    client, previous_overrides = _client(AvisService(repository))
    try:
        response = client.get("/items/7/reviews")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json() == {
        "avis_count": 2,
        "avis_average": 4.5,
        "avis": [
            {
                "reservation_id": 12,
                "note": 5,
                "commentaire": "Très bon matériel",
                "created_at": "2026-12-17T00:00:00Z",
                "display_name": "Borrower",
            },
            {
                "reservation_id": 11,
                "note": 4,
                "commentaire": None,
                "created_at": "2026-12-16T00:00:00Z",
                "display_name": "Another borrower",
            },
        ],
    }
    assert repository.item_lookups == [7]
    assert repository.public_review_reads == 1


def test_ac_03_2_item_without_reviews_has_empty_list_and_null_average():
    repository = FakeAvisRepository(None, _item())
    client, previous_overrides = _client(AvisService(repository))
    try:
        response = client.get("/items/7/reviews")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json() == {
        "avis_count": 0,
        "avis_average": None,
        "avis": [],
    }
    assert repository.public_review_reads == 1


def test_ac_03_3_reviews_for_missing_item_return_not_found():
    repository = FakeAvisRepository(None, None)
    client, previous_overrides = _client(AvisService(repository))
    try:
        response = client.get("/items/7/reviews")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 404
    assert repository.public_review_reads == 0
