from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1 import users
from app.schemas.user import UserRole, UserUpdate, UsuarioEstadoActualizar


def test_user_routes_use_english_prefix():
    paths = {route.path for route in users.router.routes}

    assert {
        "/users/",
        "/users/{user_id}",
        "/users/{user_id}/status",
    }.issubset(paths)
    assert not any(path.startswith("/usuarios") for path in paths)


def test_user_management_requires_superadmin():
    superadmin = SimpleNamespace(rol=SimpleNamespace(nombre="Superadmin"))

    assert users.require_super_admin(superadmin) is superadmin

    with pytest.raises(HTTPException) as error:
        users.require_super_admin(
            SimpleNamespace(rol=SimpleNamespace(nombre="Cliente"))
        )

    assert error.value.status_code == 403


@pytest.mark.parametrize("role", ["Superadmin", "Administrador"])
def test_user_list_is_available_to_admin_and_superadmin(role):
    current_user = SimpleNamespace(rol=SimpleNamespace(nombre=role))

    assert users.require_user_list_access(current_user) is current_user


def test_user_list_remains_restricted_for_other_roles():
    with pytest.raises(HTTPException) as error:
        users.require_user_list_access(
            SimpleNamespace(rol=SimpleNamespace(nombre="Cliente"))
        )

    assert error.value.status_code == 403


@pytest.mark.parametrize(
    ("current_role", "current_id", "target_role", "target_id", "allowed"),
    [
        ("Administrador", 1, "Cliente", 2, True),
        ("Administrador", 1, "Panadero", 2, True),
        ("Administrador", 1, "Administrador", 1, True),
        ("Administrador", 1, "Administrador", 2, False),
        ("Administrador", 1, "Superadmin", 2, False),
        ("Superadmin", 1, "Administrador", 2, True),
        ("Cliente", 1, "Cliente", 2, False),
    ],
)
def test_user_update_permissions_respect_role_hierarchy(
    current_role, current_id, target_role, target_id, allowed
):
    current_user = SimpleNamespace(
        idUsuario=current_id,
        rol=SimpleNamespace(nombre=current_role),
    )
    target_user = SimpleNamespace(
        idUsuario=target_id,
        rol=SimpleNamespace(nombre=target_role),
    )

    assert users.puede_actualizar_usuario(current_user, target_user) is allowed


@pytest.mark.parametrize(
    ("current_role", "current_id", "target_role", "target_id", "new_role", "allowed"),
    [
        ("Administrador", 1, "Cliente", 2, UserRole.PANADERO, True),
        ("Administrador", 1, "Cliente", 2, UserRole.ADMINISTRADOR, False),
        ("Administrador", 1, "Administrador", 1, UserRole.ADMINISTRADOR, True),
        ("Superadmin", 1, "Cliente", 2, UserRole.ADMINISTRADOR, True),
        ("Superadmin", 1, "Cliente", 2, UserRole.SUPERADMIN, False),
    ],
)
def test_role_assignments_follow_administrator_hierarchy(
    current_role, current_id, target_role, target_id, new_role, allowed
):
    current_user = SimpleNamespace(
        idUsuario=current_id,
        rol=SimpleNamespace(nombre=current_role),
    )
    target_user = SimpleNamespace(
        idUsuario=target_id,
        rol=SimpleNamespace(nombre=target_role),
    )

    assert (
        users.puede_actualizar_usuario(current_user, target_user, new_role)
        is allowed
    )


def test_admin_can_update_operational_user_and_role(monkeypatch):
    db = Mock()
    current_admin = SimpleNamespace(
        idUsuario=1,
        rol=SimpleNamespace(nombre="Administrador"),
    )
    target_user = SimpleNamespace(
        idUsuario=2,
        rol=SimpleNamespace(nombre="Cliente"),
    )
    expected_user = object()
    monkeypatch.setattr(users.UserService, "get_user", Mock(return_value=target_user))
    update_user = Mock(return_value=expected_user)
    monkeypatch.setattr(users.UserService, "update_user", update_user)
    data = UserUpdate(rol=UserRole.PANADERO)

    response = users.update_user(
        user_id=2,
        data=data,
        db=db,
        current_user=current_admin,
    )

    assert response is expected_user
    update_user.assert_called_once_with(db, 2, data)


def test_admin_update_route_rejects_another_admin(monkeypatch):
    db = Mock()
    current_admin = SimpleNamespace(
        idUsuario=1,
        rol=SimpleNamespace(nombre="Administrador"),
    )
    target_admin = SimpleNamespace(
        idUsuario=2,
        rol=SimpleNamespace(nombre="Administrador"),
    )
    monkeypatch.setattr(users.UserService, "get_user", Mock(return_value=target_admin))
    update_user = Mock()
    monkeypatch.setattr(users.UserService, "update_user", update_user)

    with pytest.raises(HTTPException) as error:
        users.update_user(
            user_id=2,
            data=UserUpdate(nombre="Nombre editado"),
            db=db,
            current_user=current_admin,
        )

    assert error.value.status_code == 403
    update_user.assert_not_called()


@pytest.mark.parametrize(
    ("current_role", "current_id", "target_role", "target_id", "allowed"),
    [
        ("Administrador", 1, "Cliente", 2, True),
        ("Administrador", 1, "Panadero", 2, True),
        ("Administrador", 1, "Administrador", 2, False),
        ("Administrador", 1, "Superadmin", 2, False),
        ("Superadmin", 1, "Administrador", 2, True),
        ("Superadmin", 1, "Superadmin", 2, False),
        ("Superadmin", 1, "Cliente", 1, False),
        ("Cliente", 1, "Cliente", 2, False),
    ],
)
def test_user_status_permissions_respect_role_hierarchy(
    current_role, current_id, target_role, target_id, allowed
):
    current_user = SimpleNamespace(
        idUsuario=current_id,
        rol=SimpleNamespace(nombre=current_role),
    )
    target_user = SimpleNamespace(
        idUsuario=target_id,
        rol=SimpleNamespace(nombre=target_role),
    )

    assert (
        users.puede_cambiar_estado_usuario(current_user, target_user)
        is allowed
    )


@pytest.mark.parametrize(
    ("state", "is_active", "role"),
    [
        ("Activo", True, "Administrador"),
        ("Inactivo", False, "Administrador"),
        ("Activo", True, "Superadmin"),
        ("Inactivo", False, "Superadmin"),
    ],
)
def test_status_endpoint_maps_project_state_to_service_flag(
    monkeypatch, state, is_active, role
):
    db = Mock()
    current_user = SimpleNamespace(
        idUsuario=42,
        rol=SimpleNamespace(nombre=role),
    )
    target_user = SimpleNamespace(
        idUsuario=17,
        rol=SimpleNamespace(nombre="Cliente"),
    )
    expected_user = object()
    monkeypatch.setattr(users.UserService, "get_user", Mock(return_value=target_user))
    change_status = Mock(return_value=expected_user)
    monkeypatch.setattr(users.UserService, "change_status", change_status)

    response = users.change_user_status(
        user_id=17,
        data=UsuarioEstadoActualizar(estado=state),
        db=db,
        current_user=current_user,
    )

    assert response is expected_user
    users.UserService.get_user.assert_called_once_with(db, 17)
    change_status.assert_called_once_with(
        db=db,
        user_id=17,
        is_active=is_active,
        current_user_id=42,
    )


def test_admin_cannot_change_another_admin_status(monkeypatch):
    db = Mock()
    current_user = SimpleNamespace(
        idUsuario=42,
        rol=SimpleNamespace(nombre="Administrador"),
    )
    target_user = SimpleNamespace(
        idUsuario=17,
        rol=SimpleNamespace(nombre="Administrador"),
    )
    monkeypatch.setattr(users.UserService, "get_user", Mock(return_value=target_user))
    change_status = Mock()
    monkeypatch.setattr(users.UserService, "change_status", change_status)

    with pytest.raises(HTTPException) as error:
        users.change_user_status(
            user_id=17,
            data=UsuarioEstadoActualizar(estado="Inactivo"),
            db=db,
            current_user=current_user,
        )

    assert error.value.status_code == 403
    change_status.assert_not_called()


def test_status_schema_rejects_unknown_account_states():
    with pytest.raises(ValidationError):
        UsuarioEstadoActualizar(estado="Suspendido")
