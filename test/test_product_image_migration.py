import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect


def test_product_image_migration_adds_and_removes_nullable_column():
    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "2d3f8a71c4b9_add_imagen_url_to_productos.py"
    )
    spec = importlib.util.spec_from_file_location(
        "product_image_migration", migration_path
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite:///:memory:")

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE productos (idProducto INTEGER PRIMARY KEY)"
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        column = next(
            column
            for column in inspect(connection).get_columns("productos")
            if column["name"] == "imagenUrl"
        )
        assert column["nullable"] is True
        assert column["type"].length == 2048

        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()

        assert "imagenUrl" not in {
            column["name"] for column in inspect(connection).get_columns("productos")
        }

    engine.dispose()
