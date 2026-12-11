import importlib.util
from types import SimpleNamespace
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, MetaData, Table, create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_current_user
from app.api.v1.notifications import router
from app.infrastructure.database.base import Base
from app.infrastructure.database.session import get_db


def test_notifications_can_be_synced_read_deleted_and_are_user_scoped():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    current_user = SimpleNamespace(idUsuario=10)

    with Session(engine) as db:
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_current_user] = lambda: current_user

        with TestClient(app) as client:
            sync_response = client.post(
                "/api/v1/notifications/sync",
                json={
                    "notificaciones": [
                        {
                            "id": "pedido-1",
                            "tipo": "info",
                            "texto": "Nuevo pedido",
                            "hora": "10:00",
                            "sinLeer": True,
                        },
                        {
                            "id": "stock-2",
                            "tipo": "warning",
                            "texto": "Stock bajo",
                            "hora": "",
                            "sinLeer": True,
                        },
                    ]
                },
            )
            read_response = client.patch("/api/v1/notifications/pedido-1/read")
            mark_all_response = client.patch("/api/v1/notifications/read-all")
            delete_response = client.delete("/api/v1/notifications/stock-2")
            repeated_sync = client.post(
                "/api/v1/notifications/sync",
                json={
                    "notificaciones": [
                        {
                            "id": "pedido-1",
                            "tipo": "info",
                            "texto": "Nuevo pedido",
                            "hora": "10:00",
                            "sinLeer": True,
                        },
                        {
                            "id": "stock-2",
                            "tipo": "warning",
                            "texto": "Stock bajo",
                            "hora": "",
                            "sinLeer": True,
                        },
                    ]
                },
            )
            current_user.idUsuario = 11
            other_user_response = client.get("/api/v1/notifications")

    engine.dispose()

    assert sync_response.status_code == 200
    assert read_response.status_code == 200
    assert read_response.json()["sinLeer"] is False
    assert mark_all_response.status_code == 204
    assert delete_response.status_code == 204
    assert [item["id"] for item in repeated_sync.json()] == ["pedido-1"]
    assert repeated_sync.json()[0]["sinLeer"] is False
    assert other_user_response.status_code == 200
    assert other_user_response.json() == []


def test_notification_migration_creates_and_drops_its_table():
    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "9c4a2d8e6f10_add_notifications.py"
    )
    spec = importlib.util.spec_from_file_location(
        "notification_migration", migration_path
    )
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite:///:memory:")
    metadata = MetaData()
    Table(
        "usuarios",
        metadata,
        Column("idUsuario", Integer, primary_key=True),
    )

    with engine.begin() as connection:
        metadata.create_all(connection)
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        assert "notificaciones" in inspect(connection).get_table_names()

        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()

        assert "notificaciones" not in inspect(connection).get_table_names()

    engine.dispose()


def test_notification_routes_have_openapi_examples_and_operation_ids():
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    notifications = app.openapi()["paths"]

    for path, path_item in notifications.items():
        if not path.startswith("/api/v1/notifications"):
            continue
        for method, operation in path_item.items():
            if method not in {"get", "post", "patch", "delete"}:
                continue
            assert operation["summary"].startswith("RF-")
            assert operation["operationId"].startswith("rf_")
            assert all(
                parameter.get("examples")
                for parameter in operation.get("parameters", [])
                if parameter["in"] in {"path", "query"}
            )
