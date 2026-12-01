import hashlib
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.models.usuario import Usuario


router = APIRouter(prefix="/uploads", tags=["uploads"])
PRODUCT_IMAGE_FOLDER = "panify/productos"
IMAGE_UPLOAD_PRESET = "panify-productos"
ROLES_GESTION = ("Administrador", "Panadero", "Superadmin")


class CloudinarySignatureOut(BaseModel):
    cloudName: str
    apiKey: str
    timestamp: int
    signature: str
    folder: str
    uploadPreset: str


@router.post(
    "/cloudinary-signature",
    response_model=CloudinarySignatureOut,
    summary="RF-003.8 - Firmar carga de imagen de producto",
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

    cloud_name = settings.CLOUDINARY_CLOUD_NAME
    api_key = settings.CLOUDINARY_API_KEY
    api_secret = settings.CLOUDINARY_API_SECRET
    upload_preset = settings.CLOUDINARY_UPLOAD_PRESET
    if not all((cloud_name, api_key, api_secret, upload_preset)):
        raise HTTPException(
            status_code=503,
            detail="La carga de imágenes no está configurada en el servidor.",
        )
    if upload_preset != IMAGE_UPLOAD_PRESET:
        raise HTTPException(
            status_code=503,
            detail=f"El preset de carga debe llamarse {IMAGE_UPLOAD_PRESET}.",
        )

    timestamp = int(time.time())
    params = {
        "folder": PRODUCT_IMAGE_FOLDER,
        "timestamp": timestamp,
        "upload_preset": upload_preset,
    }
    signed_params = "&".join(
        f"{key}={value}" for key, value in sorted(params.items())
    )
    signature = hashlib.sha1(
        f"{signed_params}{api_secret}".encode("utf-8")
    ).hexdigest()

    return CloudinarySignatureOut(
        cloudName=cloud_name,
        apiKey=api_key,
        timestamp=timestamp,
        signature=signature,
        folder=PRODUCT_IMAGE_FOLDER,
        uploadPreset=upload_preset,
    )
