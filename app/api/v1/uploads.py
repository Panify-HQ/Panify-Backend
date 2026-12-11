import hashlib
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.models.usuarios import Usuario


router = APIRouter(prefix="/uploads", tags=["Uploads"])
PRODUCT_IMAGE_FOLDER = "panify/productos"
PROFILE_IMAGE_FOLDER = "panify/perfiles"
IMAGE_UPLOAD_PRESET = "panify-productos"
ROLES_GESTION = ("Administrador", "Panadero", "Superadmin")


class CloudinarySignatureOut(BaseModel):
    model_config = {"title": "FirmaCargaCloudinary"}

    cloudName: str
    apiKey: str
    timestamp: int
    signature: str
    folder: str
    uploadPreset: str | None = None


def _crear_firma_carga(
    folder: str,
    *,
    include_upload_preset: bool = True,
) -> CloudinarySignatureOut:
    cloud_name = settings.CLOUDINARY_CLOUD_NAME
    api_key = settings.CLOUDINARY_API_KEY
    api_secret = settings.CLOUDINARY_API_SECRET
    if not all((cloud_name, api_key, api_secret)):
        raise HTTPException(
            status_code=503,
            detail="La carga de imágenes no está configurada en el servidor.",
        )

    timestamp = int(time.time())
    params = {
        "folder": folder,
        "timestamp": timestamp,
    }
    upload_preset = None
    if include_upload_preset:
        upload_preset = settings.CLOUDINARY_UPLOAD_PRESET
        if not upload_preset:
            raise HTTPException(
                status_code=503,
                detail="La carga de imágenes no está configurada en el servidor.",
            )
        if upload_preset != IMAGE_UPLOAD_PRESET:
            raise HTTPException(
                status_code=503,
                detail=f"El preset de carga debe llamarse {IMAGE_UPLOAD_PRESET}.",
            )
        params["upload_preset"] = upload_preset

    signed_params = "&".join(f"{key}={value}" for key, value in sorted(params.items()))
    signature = hashlib.sha1(f"{signed_params}{api_secret}".encode("utf-8")).hexdigest()

    return CloudinarySignatureOut(
        cloudName=cloud_name,
        apiKey=api_key,
        timestamp=timestamp,
        signature=signature,
        folder=folder,
        uploadPreset=upload_preset,
    )


@router.post(
    "/cloudinary-signature",
    response_model=CloudinarySignatureOut,
    summary="RF-003.8 - Firmar carga de imagen de producto",
    description="Devuelve una firma temporal de Cloudinary para que el personal autorizado cargue la imagen de un producto.",
    operation_id="rf_003_8_firmar_carga_imagen_producto",
)
def firmar_carga_cloudinary(
    usuario: Usuario = Depends(get_current_user),
) -> CloudinarySignatureOut:
    if usuario.rol is None or usuario.rol.nombre not in ROLES_GESTION:
        raise HTTPException(
            status_code=403,
            detail="No tienes permiso para cargar imágenes de productos.",
        )

    return _crear_firma_carga(PRODUCT_IMAGE_FOLDER)


@router.post(
    "/cloudinary-signature/profile",
    response_model=CloudinarySignatureOut,
    summary="RF-002.6 - Firmar carga de foto de perfil",
    description="Devuelve una firma temporal de Cloudinary vinculada a la carpeta de fotos de perfil del usuario autenticado.",
    operation_id="rf_002_6_firmar_carga_foto_perfil",
)
def firmar_carga_foto_perfil(
    usuario: Usuario = Depends(get_current_user),
) -> CloudinarySignatureOut:
    return _crear_firma_carga(
        f"{PROFILE_IMAGE_FOLDER}/{usuario.idUsuario}",
        include_upload_preset=False,
    )
