from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import bearer_scheme, get_current_user
from app.api.openapi_examples import build_openapi_examples
from app.core.config import settings
from app.core.security import (
    create_access_token,
    verify_access_token,
    verify_password,
)
from app.infrastructure.database.session import get_db
from app.models.revoked_token import RevokedToken
from app.models.usuarios import Usuario
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserResponse, UserUpdate
from app.services.cloudinary_service import ProfilePhotoCleanupError
from app.services.user_service import (
    UserAlreadyExistsError,
    UserNotFoundError,
    UserService,
    UserServiceError,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


class AuthenticationError(Exception):
    pass


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> tuple[str, int]:
    user = db.scalar(select(Usuario).where(Usuario.correo == email.strip().lower()))

    if user is None or not verify_password(password, user.contrasena):
        raise AuthenticationError

    if user.estado != "Activo":
        raise AuthenticationError

    expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    access_token = create_access_token(
        {
            "sub": str(user.idUsuario),
            "jti": str(uuid4()),
        }
    )
    return access_token, expires_in


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="RF-001.2 - Iniciar sesión",
    description="Autentica al usuario y devuelve un token de acceso tipo bearer.",
    operation_id="rf_001_2_iniciar_sesion",
)
def login(
    data: LoginRequest = Body(
        openapi_examples=build_openapi_examples(
            LoginRequest,
            {"iniciar_sesion": "Credenciales válidas para iniciar sesión"},
        )
    ),
    db: Session = Depends(get_db),
):
    """Autentica al usuario y devuelve un JWT."""

    try:
        access_token, expires_in = authenticate_user(
            db=db,
            email=str(data.email),
            password=data.password,
        )
    except AuthenticationError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo electrónico o contraseña incorrectos.",
        ) from error

    return TokenResponse(access_token=access_token, expires_in=expires_in)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="RF-002.5 - Perfil personal autenticado",
    description="Devuelve el perfil del usuario autenticado.",
    operation_id="rf_002_5_perfil_personal",
)
def get_my_profile(
    current_user: Usuario = Depends(get_current_user),
) -> Usuario:
    """Devuelve el perfil del usuario autenticado."""

    return current_user


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="RF-002.5 - Actualizar perfil personal autenticado",
    description="Actualiza los datos del perfil del usuario autenticado. No permite cambiar el rol.",
    operation_id="rf_002_5_actualizar_perfil_personal",
)
def update_my_profile(
    data: UserUpdate = Body(
        openapi_examples=build_openapi_examples(
            UserUpdate,
            {
                "actualizar_nombre": "Actualizar el nombre personal",
                "actualizar_contacto": "Actualizar el correo y el teléfono personales",
                "actualizar_direccion": "Actualizar la dirección personal",
            },
        )
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
) -> Usuario:
    """Actualiza únicamente el perfil del usuario autenticado."""

    if data.rol is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes cambiar tu rol desde el perfil personal.",
        )

    try:
        return UserService.update_user(db, current_user.idUsuario, data)
    except UserNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except UserAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    except UserServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    except ProfilePhotoCleanupError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"message": str(error), "profileUpdated": True},
        ) from error


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cerrar sesión",
    description="Revoca el token bearer actual. No devuelve contenido.",
    operation_id="cerrar_sesion",
)
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Revoca el JWT actual para que no pueda volver a utilizarse."""

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No autorizado.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = verify_access_token(credentials.credentials)
    jti = payload["jti"]
    expires_at = datetime.fromtimestamp(
        payload["exp"],
        tz=timezone.utc,
    ).replace(tzinfo=None)

    db.add(RevokedToken(jti=jti, expires_at=expires_at))
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise

    return Response(status_code=status.HTTP_204_NO_CONTENT)
