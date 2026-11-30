from datetime import date
from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.infrastructure.database.session import get_db
from app.models.usuario import Usuario
from app.schemas.delivery import (
    DeliveryCourierResponse,
    DeliveryCustomerResponse,
    DeliveryHistoryResponse,
    DeliveryQueueResponse,
    DeliveryStatusResponse,
    DeliveryStatusUpdate,
)
from app.schemas.order import OrderState
from app.schemas.user import UserRole
from app.services.delivery_service import (
    DeliveryConflictError,
    DeliveryForbiddenError,
    DeliveryInvalidError,
    DeliveryNotFoundError,
    DeliveryService,
    DeliveryServiceError,
)

router = APIRouter(prefix="/deliveries", tags=["Entregas"])


def require_roles(*allowed_roles: UserRole):
    """Dependencia reutilizable: permite el acceso solo a los roles indicados."""
    allowed = {role.value for role in allowed_roles}

    def checker(current_user: Usuario = Depends(get_current_user)) -> Usuario:
        if current_user.rol.nombre not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)
        return current_user

    return checker


def _raise_delivery_error(error: DeliveryServiceError) -> NoReturn:
    if isinstance(error, DeliveryNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND) from error
    if isinstance(error, DeliveryForbiddenError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN) from error
    if isinstance(error, DeliveryInvalidError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST) from error
    if isinstance(error, DeliveryConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT) from error

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
    ) from error


@router.get("/queue", response_model=DeliveryQueueResponse)
def get_delivery_queue(
    estadoPedido: OrderState | None = Query(default=None),
    page: int = Query(
        default=1,
        ge=1,
        openapi_examples={
            "primera_pagina": {"summary": "Primera página", "value": 1},
            "segunda_pagina": {"summary": "Segunda página", "value": 2},
        },
    ),
    page_size: int = Query(
        default=20,
        ge=1,
        le=100,
        openapi_examples={
            "veinte": {"summary": "Listar 20 pedidos", "value": 20},
            "cincuenta": {"summary": "Listar 50 pedidos", "value": 50},
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.DOMICILIARIO,
            UserRole.PANADERO,
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """RF-005.1: cola de despacho priorizada por antigüedad."""
    try:
        return DeliveryService.get_priority_queue(
            db, estadoPedido, page, page_size
        )
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.get("/couriers", response_model=DeliveryCourierResponse)
def get_delivery_couriers(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """Domiciliarios con sus entregas asignadas y completadas."""
    try:
        return DeliveryService.get_couriers(db)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.get("/history", response_model=DeliveryHistoryResponse)
def filter_delivery_history(
    fechaInicio: date,
    fechaFin: date | None = Query(default=None),
    estadoPedido: OrderState | None = Query(default=None),
    page: int = Query(default=1, gt=0),
    limiteRegistros: int = Query(default=50, gt=0, le=100),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """RF-005.3: filtrar pedidos por fecha única o rango de fechas."""
    try:
        return DeliveryService.filter_history(
            db,
            fecha_inicio=fechaInicio,
            fecha_fin=fechaFin,
            page=page,
            page_size=limiteRegistros,
            estado=estadoPedido,
        )
    except DeliveryServiceError as error:
        _raise_delivery_error(error)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.get("/{idPedido}/details", response_model=DeliveryCustomerResponse)
def get_order_details(
    idPedido: int = Path(gt=0),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.DOMICILIARIO,
            UserRole.PANADERO,
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """RF-005.4: datos de contacto del cliente y productos del pedido."""
    try:
        return DeliveryService.get_customer_info(db, idPedido, current_user)
    except DeliveryServiceError as error:
        _raise_delivery_error(error)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.patch("/{idPedido}/status", response_model=DeliveryStatusResponse)
def update_order_status(
    data: DeliveryStatusUpdate,
    idPedido: int = Path(gt=0),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.DOMICILIARIO,
            UserRole.PANADERO,
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """RF-005.2: actualizar el estado del pedido."""
    try:
        return DeliveryService.update_order_status(
            db, idPedido, data.estadoPedido, current_user
        )
    except DeliveryServiceError as error:
        _raise_delivery_error(error)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error