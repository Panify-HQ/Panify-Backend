from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.orm import Session

from app.api.openapi_examples import build_openapi_examples
from app.infrastructure.database.session import get_db

from app.services.password_reset_service import (
    solicitar_codigo,
    verificar_codigo_restablecimiento,
    restablecer_contrasena,
)


router = APIRouter()


# Solicitud del código
class SolicitarCodigoRequest(BaseModel):
    model_config = ConfigDict(
        title="SolicitudRecuperacionContrasena",
        json_schema_extra={"examples": [{"correo": "ana.cliente@example.com"}]},
    )

    correo: EmailStr


# Verificación y cambio de contraseña
class VerificarCodigoRequest(BaseModel):
    model_config = ConfigDict(
        title="VerificarCodigoRecuperacion",
        json_schema_extra={
            "examples": [
                {
                    "correo": "ana.cliente@example.com",
                    "codigo": "654321",
                }
            ]
        },
    )

    correo: EmailStr
    codigo: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class RestablecerContrasenaRequest(BaseModel):
    model_config = ConfigDict(
        title="RestablecerContrasena",
        json_schema_extra={
            "examples": [
                {
                    "correo": "ana.cliente@example.com",
                    "codigo": "654321",
                    "nueva_contrasena": "NuevaClave2026!",
                }
            ]
        },
    )

    correo: EmailStr

    codigo: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

    nueva_contrasena: str = Field(min_length=8, max_length=128)


class MensajeRespuesta(BaseModel):
    model_config = ConfigDict(title="RespuestaMensaje")

    mensaje: str


@router.post(
    "/forgot-password",
    response_model=MensajeRespuesta,
    status_code=status.HTTP_202_ACCEPTED,
    summary="RF-001.3 - Solicitar recuperación de contraseña",
    description="Envía un código de verificación al correo electrónico de la cuenta.",
    operation_id="rf_001_3_solicitar_recuperacion_contrasena",
)
def forgot_password(
    datos: SolicitarCodigoRequest = Body(
        openapi_examples=build_openapi_examples(
            SolicitarCodigoRequest,
            {"solicitar_codigo": "Solicitar un código de recuperación de contraseña"},
        )
    ),
    db: Session = Depends(get_db),
):

    resultado = solicitar_codigo(db=db, correo=str(datos.correo))

    if resultado == "no_registrado":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El correo no está registrado en Panify.",
        )

    if resultado == "espera":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Ya solicitaste un código. Espera 60 segundos.",
        )

    if resultado == "error_envio":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No fue posible enviar el correo. Inténtalo nuevamente.",
        )

    return {"mensaje": "Código de recuperación enviado correctamente."}


@router.post(
    "/verify-reset-code",
    response_model=MensajeRespuesta,
    summary="RF-001.5 - Verificar código de recuperación",
    description="Valida el código de verificación enviado al correo electrónico de la cuenta.",
    operation_id="rf_001_5_verificar_codigo_recuperacion",
)
def verify_reset_code(
    datos: VerificarCodigoRequest = Body(
        openapi_examples=build_openapi_examples(
            VerificarCodigoRequest,
            {"verificar_codigo": "Verificar el código de recuperación"},
        )
    ),
    db: Session = Depends(get_db),
):
    try:
        verificar_codigo_restablecimiento(
            db=db,
            correo=str(datos.correo),
            codigo=datos.codigo,
        )
        return {"mensaje": "El código de verificación es válido."}
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error


@router.post(
    "/reset-password",
    response_model=MensajeRespuesta,
    summary="RF-001.4 - Restablecer contraseña",
    description="Establece una nueva contraseña después de validar el correo electrónico y el código de recuperación.",
    operation_id="rf_001_4_restablecer_contrasena",
)
def reset_password(
    datos: RestablecerContrasenaRequest = Body(
        openapi_examples=build_openapi_examples(
            RestablecerContrasenaRequest,
            {"restablecer_contrasena": "Establecer una nueva contraseña"},
        )
    ),
    db: Session = Depends(get_db),
):

    try:
        restablecer_contrasena(
            db=db,
            correo=str(datos.correo),
            codigo=datos.codigo,
            nueva_contrasena=datos.nueva_contrasena,
        )

        return {"mensaje": "Tu contraseña se ha actualizado correctamente."}

    except ValueError as error:

        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))
