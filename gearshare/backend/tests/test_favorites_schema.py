import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from app.models import Favorite, Item, User


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "d4e5f6a7b8c9_favorites.py"
)
SPEC = importlib.util.spec_from_file_location("favorites", MIGRATION_PATH)
assert SPEC is not None and SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


@pytest.fixture
def migrated_connection():
    engine = sa.create_engine("sqlite://")
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.commit()
        with connection.begin():
            connection.exec_driver_sql("CREATE TABLE users (id BIGINT PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE items (id BIGINT PRIMARY KEY)")
            operations = Operations(MigrationContext.configure(connection))
            with Operations.context(operations.migration_context):
                MIGRATION.upgrade()
            yield connection, operations
    engine.dispose()


def test_favorites_migration_creates_unique_user_item_pair_and_foreign_keys(
    migrated_connection,
):
    connection, _ = migrated_connection
    inspector = sa.inspect(connection)

    assert "favorites" in inspector.get_table_names()
    assert inspector.get_unique_constraints("favorites") == [
        {
            "name": "uq_favorites_user_id_item_id",
            "column_names": ["user_id", "item_id"],
        }
    ]
    assert {
        index["name"] for index in inspector.get_indexes("favorites")
    } == {"ix_favorites_item_id"}
    foreign_keys = {
        foreign_key["name"]: foreign_key
        for foreign_key in inspector.get_foreign_keys("favorites")
    }
    assert foreign_keys["fk_favorites_user_id_users"]["referred_table"] == "users"
    assert (
        foreign_keys["fk_favorites_user_id_users"]["options"]["ondelete"]
        == "CASCADE"
    )
    assert foreign_keys["fk_favorites_item_id_items"]["referred_table"] == "items"
    assert (
        foreign_keys["fk_favorites_item_id_items"]["options"]["ondelete"]
        == "CASCADE"
    )
    assert sa.inspect(User).relationships["favorites"].cascade.delete_orphan
    assert sa.inspect(Item).relationships["favorites"].cascade.delete_orphan
    assert Favorite.__table__.c.created_at.server_default is not None

    connection.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
    connection.exec_driver_sql("INSERT INTO items (id) VALUES (2)")
    connection.exec_driver_sql(
        "INSERT INTO favorites (id, user_id, item_id, created_at) "
        "VALUES (3, 1, 2, '2026-12-19 00:00:00')"
    )
    connection.exec_driver_sql("DELETE FROM users WHERE id = 1")
    assert (
        connection.exec_driver_sql("SELECT COUNT(*) FROM favorites").scalar_one() == 0
    )

    connection.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
    connection.exec_driver_sql(
        "INSERT INTO favorites (id, user_id, item_id, created_at) "
        "VALUES (4, 1, 2, '2026-12-19 00:00:00')"
    )
    connection.exec_driver_sql("DELETE FROM items WHERE id = 2")
    assert (
        connection.exec_driver_sql("SELECT COUNT(*) FROM favorites").scalar_one() == 0
    )


def test_favorites_migration_downgrade_removes_only_favorites_objects(
    migrated_connection,
):
    connection, operations = migrated_connection

    with Operations.context(operations.migration_context):
        MIGRATION.downgrade()

    inspector = sa.inspect(connection)
    assert "favorites" not in inspector.get_table_names()
    assert {"users", "items"} <= set(inspector.get_table_names())


def test_favorites_unique_constraint_rejects_duplicate_user_item_pair(
    migrated_connection,
):
    connection, _ = migrated_connection
    connection.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
    connection.exec_driver_sql("INSERT INTO items (id) VALUES (2)")
    connection.exec_driver_sql(
        "INSERT INTO favorites (id, user_id, item_id, created_at) "
        "VALUES (3, 1, 2, '2026-12-19 00:00:00')"
    )

    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.exec_driver_sql(
            "INSERT INTO favorites (id, user_id, item_id, created_at) "
            "VALUES (4, 1, 2, '2026-12-19 00:00:00')"
        )

    assert (
        connection.exec_driver_sql("SELECT COUNT(*) FROM favorites").scalar_one() == 1
    )
