import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "a1b2c3d4e5f6_avis_prets_termines.py"
)
SPEC = importlib.util.spec_from_file_location("avis_prets_termines", MIGRATION_PATH)
assert SPEC is not None and SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def test_avis_migration_creates_table_with_unique_reservation_and_note_check():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE items (id BIGINT PRIMARY KEY)")
        connection.exec_driver_sql(
            "CREATE TABLE reservations (id BIGINT PRIMARY KEY, statut TEXT NOT NULL)"
        )
        connection.exec_driver_sql("INSERT INTO items (id) VALUES (10)")
        connection.exec_driver_sql(
            "INSERT INTO reservations (id, statut) VALUES (10, 'annulee')"
        )
        operations = Operations(MigrationContext.configure(connection))
        with Operations.context(operations.migration_context):
            MIGRATION.upgrade()

        inspector = sa.inspect(connection)
        assert "avis" in inspector.get_table_names()
        assert inspector.get_unique_constraints("avis") == [
            {"name": "uq_avis_reservation_id", "column_names": ["reservation_id"]}
        ]
        assert inspector.get_check_constraints("avis") == [
            {
                "sqltext": "note BETWEEN 1 AND 5",
                "name": "ck_avis_note_1_5",
            }
        ]
        assert {
            "avis_count",
            "avis_total_notes",
            "avis_average",
        } <= {column["name"] for column in inspector.get_columns("items")}
        assert "closed_at" in {
            column["name"] for column in inspector.get_columns("reservations")
        }
        assert connection.exec_driver_sql(
            "SELECT avis_count, avis_total_notes, avis_average FROM items WHERE id = 10"
        ).one() == (0, 0, None)
        assert connection.exec_driver_sql(
            "SELECT statut, closed_at FROM reservations WHERE id = 10"
        ).one() == ("annulee", None)

        connection.exec_driver_sql(
            "INSERT INTO reservations (id, statut) VALUES (1, 'active'), (2, 'active')"
        )
        connection.exec_driver_sql(
            "INSERT INTO avis (id, reservation_id, note, created_at) "
            "VALUES (1, 1, 5, '2026-12-17 10:00:00')"
        )
        with pytest.raises(IntegrityError), connection.begin_nested():
            connection.exec_driver_sql(
                "INSERT INTO avis (id, reservation_id, note, created_at) "
                "VALUES (2, 1, 4, '2026-12-17 10:00:00')"
            )
        with pytest.raises(IntegrityError), connection.begin_nested():
            connection.exec_driver_sql(
                "INSERT INTO avis (id, reservation_id, note, created_at) "
                "VALUES (3, 2, 6, '2026-12-17 10:00:00')"
            )

        with Operations.context(operations.migration_context):
            MIGRATION.downgrade()

        inspector = sa.inspect(connection)
        assert "avis" not in inspector.get_table_names()
        assert "closed_at" not in {
            column["name"] for column in inspector.get_columns("reservations")
        }
        assert not {
            "avis_count",
            "avis_total_notes",
            "avis_average",
        } & {column["name"] for column in inspector.get_columns("items")}
