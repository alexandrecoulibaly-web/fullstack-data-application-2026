from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import deps
from app.main import app
from app.models import Base, Favorite, Item, User
from app.repositories.favorite import FavoriteRepository
from app.routers.favorites import get_favorite_service
from app.services.favorite import (
    FAVORITE_UNIQUE_CONSTRAINT,
    FavoriteService,
)


class FakeFavoriteRepository:
    def __init__(self, items=None, favorites=None, add_error=None):
        self.items = items or {}
        self.favorites = favorites or []
        self.add_error = add_error
        self.added = None

    def get_item(self, item_id: int):
        return self.items.get(item_id)

    def exists(self, user_id: int, item_id: int) -> bool:
        return any(
            favorite.user_id == user_id and favorite.item_id == item_id
            for favorite in self.favorites
        )

    def add(self, favorite):
        if self.add_error is not None:
            raise self.add_error
        favorite.id = max(
            (row.id for row in self.favorites), default=0
        ) + 1
        favorite.created_at = datetime(2026, 12, 19, tzinfo=timezone.utc)
        self.favorites.append(favorite)
        self.added = favorite
        return favorite

    def list_for_user(self, user_id: int):
        favorites = sorted(
            (row for row in self.favorites if row.user_id == user_id),
            key=lambda row: (row.created_at, row.id),
            reverse=True,
        )
        return [self.items[row.item_id] for row in favorites]

    def delete_for_user(self, user_id: int, item_id: int) -> bool:
        for favorite in self.favorites:
            if favorite.user_id == user_id and favorite.item_id == item_id:
                self.favorites.remove(favorite)
                return True
        return False


def _item(item_id=7, owner_id=2, title="Vélo"):
    return SimpleNamespace(
        id=item_id,
        owner_id=owner_id,
        titre=title,
        description=None,
        tarif_jour=Decimal("8.50"),
        disponible=True,
        owner=SimpleNamespace(id=owner_id, display_name=f"Owner {owner_id}"),
    )


def _user(user_id=1):
    return User(
        id=user_id,
        email=f"user{user_id}@example.com",
        password_hash="unused",
        display_name=f"User {user_id}",
    )


def _client(service, user=None):
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_favorite_service] = lambda: service
    app.dependency_overrides[deps.get_db] = lambda: None
    if user is not None:
        app.dependency_overrides[deps.get_current_user] = lambda: user
    return TestClient(app), previous_overrides


def _restore_overrides(previous_overrides):
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous_overrides)


def _favorite(user_id, item_id, favorite_id=1, created_at=None):
    return SimpleNamespace(
        id=favorite_id,
        user_id=user_id,
        item_id=item_id,
        created_at=created_at or datetime(2026, 12, 19, tzinfo=timezone.utc),
    )


def test_ac_01_1_authenticated_user_can_favorite_existing_item():
    repository = FakeFavoriteRepository(items={7: _item()})
    client, previous_overrides = _client(FavoriteService(repository), _user())
    try:
        response = client.post("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 201
    assert response.json() == {
        "id": 7,
        "owner_id": 2,
        "titre": "Vélo",
        "description": None,
        "tarif_jour": "8.50",
        "disponible": True,
        "owner": {"id": 2, "display_name": "Owner 2"},
    }
    assert repository.added.user_id == 1
    assert repository.added.item_id == 7


def test_ac_01_2_duplicate_favorite_returns_conflict_and_keeps_one_row():
    repository = FakeFavoriteRepository(
        items={7: _item()},
        favorites=[_favorite(user_id=1, item_id=7)],
    )
    client, previous_overrides = _client(FavoriteService(repository), _user())
    try:
        response = client.post("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 409
    assert len(repository.favorites) == 1


def test_ac_01_3_favorite_rejects_missing_item_and_anonymous_user():
    repository = FakeFavoriteRepository()
    service = FavoriteService(repository)
    client, previous_overrides = _client(service, _user())
    try:
        missing_response = client.post("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert missing_response.status_code == 404
    assert repository.favorites == []

    client, previous_overrides = _client(service)
    try:
        anonymous_response = client.post("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert anonymous_response.status_code == 401
    assert anonymous_response.headers["www-authenticate"] == "Bearer"
    assert repository.favorites == []


def test_ac_01_4_favorite_uses_authenticated_user_not_client_identity():
    repository = FakeFavoriteRepository(items={7: _item()})
    client, previous_overrides = _client(FavoriteService(repository), _user(1))
    try:
        response = client.post("/favorites/7?user_id=2", json={"user_id": 2})
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 201
    assert repository.added.user_id == 1


def test_favorite_concurrent_unique_violation_returns_conflict():
    original_error = SimpleNamespace(
        diag=SimpleNamespace(constraint_name=FAVORITE_UNIQUE_CONSTRAINT)
    )
    repository = FakeFavoriteRepository(
        items={7: _item()},
        add_error=IntegrityError("INSERT favorites", {}, original_error),
    )
    client, previous_overrides = _client(FavoriteService(repository), _user())
    try:
        response = client.post("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 409


def test_favorite_service_does_not_translate_other_integrity_errors():
    error = IntegrityError(
        "INSERT favorites",
        {},
        SimpleNamespace(diag=SimpleNamespace(constraint_name="some_other_constraint")),
    )
    service = FavoriteService(
        FakeFavoriteRepository(items={7: _item()}, add_error=error)
    )

    with pytest.raises(IntegrityError) as raised:
        service.add(item_id=7, user_id=1)

    assert raised.value is error


def test_ac_02_1_favorites_list_contains_only_current_users_items_in_stable_order():
    same_time = datetime(2026, 12, 19, tzinfo=timezone.utc)
    repository = FakeFavoriteRepository(
        items={7: _item(7), 8: _item(8), 9: _item(9)},
        favorites=[
            _favorite(user_id=1, item_id=7, favorite_id=1, created_at=same_time),
            _favorite(user_id=1, item_id=8, favorite_id=3, created_at=same_time),
            _favorite(user_id=1, item_id=9, favorite_id=2, created_at=same_time),
            _favorite(
                user_id=2,
                item_id=9,
                favorite_id=4,
                created_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
            ),
        ],
    )
    client, previous_overrides = _client(FavoriteService(repository), _user())
    try:
        response = client.get("/favorites")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [8, 9, 7]


def test_ac_02_2_empty_favorites_list_returns_empty_array():
    client, previous_overrides = _client(
        FavoriteService(FakeFavoriteRepository()), _user()
    )
    try:
        response = client.get("/favorites")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 200
    assert response.json() == []


def test_ac_02_3_favorites_list_requires_authentication():
    client, previous_overrides = _client(FavoriteService(FakeFavoriteRepository()))
    try:
        response = client.get("/favorites")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_ac_03_1_user_can_remove_own_favorite_without_changing_item():
    item = _item()
    repository = FakeFavoriteRepository(
        items={7: item},
        favorites=[_favorite(user_id=1, item_id=7)],
    )
    client, previous_overrides = _client(FavoriteService(repository), _user())
    try:
        response = client.delete("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 204
    assert repository.favorites == []
    assert repository.items[7] is item


def test_ac_03_2_remove_missing_or_other_users_favorite_returns_not_found():
    other_users_favorite = _favorite(user_id=2, item_id=7)
    repository = FakeFavoriteRepository(
        items={7: _item()},
        favorites=[other_users_favorite],
    )
    client, previous_overrides = _client(FavoriteService(repository), _user(1))
    try:
        missing_response = client.delete("/favorites/99")
        other_user_response = client.delete("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert missing_response.status_code == 404
    assert other_user_response.status_code == 404
    assert repository.favorites == [other_users_favorite]


def test_ac_03_3_remove_favorite_requires_authentication():
    repository = FakeFavoriteRepository(
        items={7: _item()},
        favorites=[_favorite(user_id=1, item_id=7)],
    )
    client, previous_overrides = _client(FavoriteService(repository))
    try:
        response = client.delete("/favorites/7")
    finally:
        _restore_overrides(previous_overrides)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert len(repository.favorites) == 1


@pytest.fixture
def sqlite_session():
    engine = sa.create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _add_user(session, user_id, display_name):
    user = User(
        id=user_id,
        email=f"user{user_id}@example.com",
        password_hash="unused",
        display_name=display_name,
    )
    session.add(user)
    return user


def _add_item(session, item_id, owner_id):
    item = Item(
        id=item_id,
        owner_id=owner_id,
        titre=f"Item {item_id}",
        tarif_jour=Decimal("8.50"),
        disponible=True,
    )
    session.add(item)
    return item


def test_favorite_repository_orders_by_time_then_id_and_scopes_user(sqlite_session):
    _add_user(sqlite_session, 1, "Alice")
    _add_user(sqlite_session, 2, "Bob")
    _add_item(sqlite_session, 7, 2)
    _add_item(sqlite_session, 8, 2)
    _add_item(sqlite_session, 9, 2)
    same_time = datetime(2026, 12, 19, tzinfo=timezone.utc)
    sqlite_session.add_all(
        [
            Favorite(id=1, user_id=1, item_id=7, created_at=same_time),
            Favorite(id=3, user_id=1, item_id=8, created_at=same_time),
            Favorite(id=2, user_id=1, item_id=9, created_at=same_time),
            Favorite(
                id=4,
                user_id=2,
                item_id=9,
                created_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
            ),
        ]
    )
    sqlite_session.flush()

    items = FavoriteRepository(sqlite_session).list_for_user(1)

    assert [item.id for item in items] == [8, 9, 7]
    assert {item.owner.display_name for item in items} == {"Bob"}


def test_favorite_repository_delete_is_scoped_to_user(sqlite_session):
    _add_user(sqlite_session, 1, "Alice")
    _add_user(sqlite_session, 2, "Bob")
    _add_item(sqlite_session, 7, 2)
    sqlite_session.add_all(
        [
            Favorite(id=1, user_id=1, item_id=7),
            Favorite(id=2, user_id=2, item_id=7),
        ]
    )
    sqlite_session.flush()
    repository = FavoriteRepository(sqlite_session)

    assert repository.delete_for_user(user_id=1, item_id=7)
    assert not repository.delete_for_user(user_id=1, item_id=7)
    assert repository.exists(user_id=2, item_id=7)
