import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.infrastructure.database.base import Base
from app.models.clientes import Cliente
from app.models.domiciliario import Domiciliario
from app.models.panaderos import Panadero
from app.models.roles import Rol
from app.models.usuarios import Usuario
from app.schemas.user import UserRole, UserResponse, UserUpdate, UsuarioCrear
from app.services.user_service import (
    UserNotFoundError,
    UserService,
    UserServiceError,
)


def create_database():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(
        engine,
        tables=[
            Cliente.__table__,
            Domiciliario.__table__,
            Panadero.__table__,
            Rol.__table__,
            Usuario.__table__,
        ],
    )
    return engine


def add_roles(db):
    db.add_all(
        [
            Rol(idRol=1, nombre="Superadmin"),
            Rol(idRol=2, nombre="Administrador"),
            Rol(idRol=3, nombre="Panadero"),
            Rol(idRol=4, nombre="Domiciliario"),
            Rol(idRol=5, nombre="Cliente"),
        ]
    )
    db.commit()


def customer_data(**overrides):
    data = {
        "nombre": "Ana",
        "apellido": "Lopez",
        "correo": "ana@example.com",
        "contrasena": "ClaveSegura12",
        "telefono": "3001234567",
        "direccion": "Calle 1",
        "rol": UserRole.CLIENTE,
    }
    data.update(overrides)
    return UsuarioCrear(**data)


def test_user_service_creates_and_lists_project_user():
    engine = create_database()

    with Session(engine) as db:
        add_roles(db)
        user = UserService.create_user(db, customer_data())

        assert user.nombre == "Ana"
        assert user.rol.nombre == "Cliente"
        cliente = db.get(Cliente, user.cliente_idCliente)
        assert cliente is not None
        assert cliente.direccion == "Calle 1"
        assert UserService.list_users(db, role=UserRole.CLIENTE) == [user]


def test_user_service_updates_model_fields_and_customer_address():
    engine = create_database()

    with Session(engine) as db:
        add_roles(db)
        user = UserService.create_user(db, customer_data())

        updated = UserService.update_user(
            db,
            user.idUsuario,
            UserUpdate(
                nombre=" Ana María ",
                correo="ana.nueva@example.com",
                direccion=" Carrera 2 ",
            ),
        )

        assert updated.nombre == "Ana María"
        assert updated.correo == "ana.nueva@example.com"
        cliente = db.get(Cliente, updated.cliente_idCliente)
        assert cliente is not None
        assert cliente.direccion == "Carrera 2"


def test_user_service_updates_and_clears_profile_photo_url():
    engine = create_database()

    with Session(engine) as db:
        add_roles(db)
        user = UserService.create_user(db, customer_data())
        image_url = "https://res.cloudinary.com/demo/image/upload/profile.jpg"

        updated = UserService.update_user(
            db,
            user.idUsuario,
            UserUpdate(fotoPerfilUrl=image_url),
        )
        assert updated.fotoPerfilUrl == image_url
        assert UserResponse.model_validate(updated).fotoPerfilUrl == image_url

        updated = UserService.update_user(
            db,
            user.idUsuario,
            UserUpdate(fotoPerfilUrl=None),
        )
        assert updated.fotoPerfilUrl is None


def test_user_service_deletes_previous_cloudinary_photo_when_photo_changes(
    monkeypatch,
):
    engine = create_database()
    deleted_photos = []
    monkeypatch.setattr(
        "app.services.user_service.delete_profile_photo_asset",
        lambda photo_url, user_id: deleted_photos.append((photo_url, user_id)),
    )

    with Session(engine) as db:
        add_roles(db)
        user = UserService.create_user(db, customer_data())
        old_url = (
            f"https://res.cloudinary.com/demo/image/upload/"
            f"panify/perfiles/{user.idUsuario}/old.jpg"
        )
        new_url = (
            f"https://res.cloudinary.com/demo/image/upload/"
            f"panify/perfiles/{user.idUsuario}/new.jpg"
        )
        user.fotoPerfilUrl = old_url
        db.commit()

        updated = UserService.update_user(
            db,
            user.idUsuario,
            UserUpdate(fotoPerfilUrl=new_url),
        )

        assert updated.fotoPerfilUrl == new_url
        assert deleted_photos == [(old_url, user.idUsuario)]

        updated = UserService.update_user(
            db,
            user.idUsuario,
            UserUpdate(fotoPerfilUrl=None),
        )

        assert updated.fotoPerfilUrl is None
        assert deleted_photos == [
            (old_url, user.idUsuario),
            (new_url, user.idUsuario),
        ]

    engine.dispose()


def test_user_service_changes_role_and_reuses_customer_profile():
    engine = create_database()

    with Session(engine) as db:
        add_roles(db)
        user = UserService.create_user(db, customer_data())
        user_id = user.idUsuario

        updated = UserService.update_user(
            db,
            user_id,
            UserUpdate(rol=UserRole.PANADERO),
        )

        assert updated.rol.nombre == "Panadero"
        assert updated.cliente_idCliente is None
        assert updated.panadero_idPanadero == user_id
        assert db.get(Cliente, user_id).direccion == "Calle 1"
        assert db.get(Panadero, user_id).estadoActividad == "Inactivo"

        updated = UserService.update_user(
            db,
            user_id,
            UserUpdate(rol=UserRole.CLIENTE, direccion="Carrera 5"),
        )

        assert updated.rol.nombre == "Cliente"
        assert updated.cliente_idCliente == user_id
        assert updated.panadero_idPanadero is None
        assert db.get(Cliente, user_id).direccion == "Carrera 5"


def test_superadmin_can_be_updated_and_deactivated():
    engine = create_database()

    with Session(engine) as db:
        add_roles(db)
        superadmin = Usuario(
            nombre="Super",
            apellido="Admin",
            correo="superadmin@example.com",
            contrasena="hash",
            telefono="3001234567",
            estado="Activo",
            Rol_idRol=1,
        )
        db.add(superadmin)
        db.commit()

        updated = UserService.update_user(
            db,
            superadmin.idUsuario,
            UserUpdate(nombre="Super Admin"),
        )
        inactive = UserService.change_status(
            db,
            superadmin.idUsuario,
            is_active=False,
            current_user_id=999,
        )

        assert updated.nombre == "Super Admin"
        assert inactive.estado == "Inactivo"


def test_user_service_rejects_missing_users_and_self_deactivation():
    engine = create_database()

    with Session(engine) as db:
        add_roles(db)
        user = UserService.create_user(db, customer_data())

        with pytest.raises(UserNotFoundError):
            UserService.get_user(db, 999)

        with pytest.raises(UserServiceError, match="desactivar tu propia cuenta"):
            UserService.change_status(
                db,
                user.idUsuario,
                is_active=False,
                current_user_id=user.idUsuario,
            )

        assert user.estado == "Activo"
