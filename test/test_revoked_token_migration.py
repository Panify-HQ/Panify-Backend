import importlib.util
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect

import app.models
from app.infrastructure.database.base import Base


def load_migration(filename: str):
    migration_path = Path(__file__).parents[1] / "migrations" / "versions" / filename
    spec = importlib.util.spec_from_file_location(filename, migration_path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_latest_migrations_match_models_and_downgrade():
    initial = load_migration("89567ed79b5e_crear_esquema_inicial_completo.py")
    revoked_tokens = load_migration("4f6c2a8d91b3_create_revoked_tokens.py")
    receipt_migration = load_migration(
        "1c8b7f4a2d90_update_order_states_and_receipts.py"
    )
    product_image_migration = load_migration(
        "2d3f8a71c4b9_add_imagen_url_to_productos.py"
    )
    engine = create_engine("sqlite:///:memory:")

    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            initial.upgrade()
            revoked_tokens.upgrade()
            receipt_migration.upgrade()
            product_image_migration.upgrade()

        differences = compare_metadata(
            MigrationContext.configure(
                connection,
                opts={"compare_type": True, "compare_server_default": True},
            ),
            Base.metadata,
        )
        assert differences == []
        assert "revoked_tokens" in inspect(connection).get_table_names()

        with Operations.context(MigrationContext.configure(connection)):
            product_image_migration.downgrade()
            receipt_migration.downgrade()
            revoked_tokens.downgrade()
            initial.downgrade()

        assert inspect(connection).get_table_names() == []
