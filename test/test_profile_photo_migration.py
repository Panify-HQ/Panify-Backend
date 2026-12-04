import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect


def test_profile_photo_migration_adds_and_removes_nullable_column():
    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "a4b8c2d6e910_add_profile_photo_url_to_users.py"
    )
    spec = importlib.util.spec_from_file_location(
        "profile_photo_migration", migration_path
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite:///:memory:")

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE usuarios (idUsuario INTEGER PRIMARY KEY)"
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        column = next(
            column
            for column in inspect(connection).get_columns("usuarios")
            if column["name"] == "fotoPerfilUrl"
        )
        assert column["nullable"] is True
        assert column["type"].length == 2048

        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()

        assert "fotoPerfilUrl" not in {
            column["name"] for column in inspect(connection).get_columns("usuarios")
        }

    engine.dispose()
