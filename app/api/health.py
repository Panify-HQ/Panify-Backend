from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.infrastructure.database.session import get_db
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Verificar que la API está activa",
    description="Confirma que el proceso de la API está en ejecución.",
)
def health_check() -> HealthResponse:
    return HealthResponse(status="ok", service="panify-api")


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Verificar que la API puede comunicarse con MySQL",
    description="Comprueba que la API puede consultar correctamente la base de datos MySQL.",
)
def readiness_check(db: Session = Depends(get_db)) -> ReadinessResponse:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        # No exponer detalles internos de conexión al consumidor de la API.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Base de datos no disponible",
        ) from exc

    return ReadinessResponse(status="ready", database="connected")
