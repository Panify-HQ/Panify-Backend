from datetime import date
from typing import NoReturn

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.openapi_examples import build_openapi_examples
from app.infrastructure.database.session import get_db
from app.models.usuarios import Usuario
from app.schemas.delivery import (
    DeliveryCustomerResponse,
    DeliveryHistoryResponse,
    DeliveryQueueResponse,
    DeliveryStatusResponse,
    DeliveryStatusUpdate,
    DeliveryAssignRequest,
    DeliveryAssignResponse,
    DeliveryCourierResponse,
    DeliveryRouteResponse,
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

router = APIRouter(prefix="/deliveries", tags=["Deliveries"])


def require_roles(*allowed_roles: UserRole):
    """Dependencia reutilizable: permite el acceso solo a los roles indicados."""
    allowed = {role.value for role in allowed_roles}

    def checker(current_user: Usuario = Depends(get_current_user)) -> Usuario:
        if current_user.rol.nombre not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tu rol no tiene acceso a esta acción",
            )
        return current_user

    return checker


def _raise_delivery_error(error: DeliveryServiceError) -> NoReturn:
    if isinstance(error, DeliveryNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND) from error
    if isinstance(error, DeliveryForbiddenError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tu usuario no está vinculado a un domiciliario",
        ) from error
    if isinstance(error, DeliveryInvalidError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST) from error
    if isinstance(error, DeliveryConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT) from error
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR) from error


@router.get(
    "/queue",
    response_model=DeliveryQueueResponse,
    summary="RF-006.1 - Gestión de prioridad de entregas",
    description="Devuelve la cola priorizada de pedidos, con filtros opcionales por estado y texto, y paginación.",
    operation_id="rf_006_1_gestionar_prioridad_entregas",
)
def get_delivery_queue(
    estadoPedido: OrderState | None = Query(
        default=None,
        description="Filtra la cola por el estado del pedido.",
        openapi_examples={
            "pendiente": {"summary": "Pedidos pendientes", "value": "Pendiente"},
            "listo": {"summary": "Pedidos listos", "value": "Listo"},
        },
    ),
    buscar: str | None = Query(
        default=None,
        max_length=100,
        description="Busca por número de pedido o datos del cliente.",
        openapi_examples={
            "numero_pedido": {"summary": "Buscar por número de pedido", "value": "101"},
            "nombre_cliente": {
                "summary": "Buscar por nombre del cliente",
                "value": "Ana",
            },
        },
    ),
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
            db, estadoPedido, page, page_size, buscar
        )
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.get(
    "/couriers",
    response_model=DeliveryCourierResponse,
    summary="RF-006.5 - Consultar domiciliarios y sus entregas",
    description="Devuelve la disponibilidad de los domiciliarios y el conteo de entregas asignadas y completadas. Cada domiciliario solo puede consultar su propio registro.",
    operation_id="rf_006_5_consultar_domiciliarios_entregas",
)
def get_delivery_couriers(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.DOMICILIARIO,
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """Domiciliarios con sus entregas asignadas y completadas."""
    try:
        # El domiciliario solo recibe su propio registro.
        domiciliario_id = None
        if current_user.rol.nombre == UserRole.DOMICILIARIO.value:
            domiciliario_id = current_user.domiciliario_idDomiciliario
            if domiciliario_id is None:
                raise DeliveryForbiddenError()
        return DeliveryService.get_couriers(db, domiciliario_id)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.get(
    "/history",
    response_model=DeliveryHistoryResponse,
    summary="RF-006.3 - Filtrar pedidos por fecha",
    description="Devuelve el historial de entregas desde una fecha inicial obligatoria, con fecha final, estado y paginación opcionales.",
    operation_id="rf_006_3_filtrar_pedidos_fecha",
)
def filter_delivery_history(
    fechaInicio: date = Query(
        description="Primer día incluido en el rango de fechas solicitado.",
        openapi_examples={
            "fecha_inicio": {
                "summary": "Inicio del rango de fechas",
                "value": "2026-11-01",
            }
        },
    ),
    fechaFin: date | None = Query(
        default=None,
        description="Último día incluido en el rango de fechas solicitado.",
        openapi_examples={
            "fecha_fin": {
                "summary": "Fin del rango de fechas",
                "value": "2026-11-30",
            }
        },
    ),
    estadoPedido: OrderState | None = Query(
        default=None,
        description="Filtro opcional por estado del pedido.",
        openapi_examples={
            "en_preparacion": {
                "summary": "Pedidos en preparación",
                "value": "En preparación",
            },
            "entregado": {"summary": "Pedidos entregados", "value": "Entregado"},
        },
    ),
    page: int = Query(
        default=1,
        gt=0,
        openapi_examples={
            "primera_pagina": {"summary": "Primera página", "value": 1},
            "segunda_pagina": {"summary": "Segunda página", "value": 2},
        },
    ),
    limiteRegistros: int = Query(
        default=50,
        gt=0,
        le=100,
        openapi_examples={
            "veinte_registros": {"summary": "Devolver 20 registros", "value": 20},
            "cincuenta_registros": {"summary": "Devolver 50 registros", "value": 50},
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.DOMICILIARIO,
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """RF-005.3: filtrar pedidos por fecha única o rango de fechas."""
    try:
        # El domiciliario solo ve sus propios pedidos.
        domiciliario_id = None
        if current_user.rol.nombre == UserRole.DOMICILIARIO.value:
            domiciliario_id = current_user.domiciliario_idDomiciliario
            if domiciliario_id is None:
                raise DeliveryForbiddenError()
        return DeliveryService.filter_history(
            db,
            fecha_inicio=fechaInicio,
            fecha_fin=fechaFin,
            page=page,
            page_size=limiteRegistros,
            estado=estadoPedido,
            domiciliario_id=domiciliario_id,
        )
    except DeliveryServiceError as error:
        _raise_delivery_error(error)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.get(
    "/Routes",
    response_model=DeliveryRouteResponse,
    summary="RF-006.6 - Consultar rutas de entregas",
    description="Devuelve los pedidos activos y los detalles de la ruta asignada al domiciliario autenticado.",
    operation_id="rf_006_6_consultar_rutas_entregas",
)
def get_my_route(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_roles(UserRole.DOMICILIARIO)),
):
    """Pedidos en camino asignados al domiciliario de la sesión, por antigüedad."""
    try:
        return DeliveryService.get_my_route(db, current_user)
    except DeliveryServiceError as error:
        _raise_delivery_error(error)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.get(
    "/{idPedido}/details",
    response_model=DeliveryCustomerResponse,
    summary="RF-006.4 - Visualizar información del cliente en el pedido",
    description="Devuelve la información de contacto del cliente y los productos incluidos en un pedido.",
    operation_id="rf_006_4_visualizar_informacion_cliente_pedido",
)
def get_order_details(
    idPedido: int = Path(
        gt=0,
        openapi_examples={"pedido_101": {"summary": "Pedido 101", "value": 101}},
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


@router.post(
    "/{idPedido}/Assign",
    response_model=DeliveryAssignResponse,
    summary="RF-006.7 - Asignar pedido a domiciliario",
    description="Asigna un pedido listo a un domiciliario disponible y crea su ruta de entrega.",
    operation_id="rf_006_7_asignar_pedido_domiciliario",
)
def assign_delivery(
    data: DeliveryAssignRequest = Body(
        openapi_examples=build_openapi_examples(
            DeliveryAssignRequest,
            {
                "domiciliario_3": "Asignar domiciliario 3",
                "domiciliario_7": "Asignar domiciliario 7",
            },
        )
    ),
    idPedido: int = Path(
        gt=0,
        openapi_examples={"pedido_101": {"summary": "Pedido 101", "value": 101}},
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(
        require_roles(
            UserRole.ADMINISTRADOR,
            UserRole.SUPERADMIN,
        )
    ),
):
    """Asigna un pedido Listo a un domiciliario Libre y crea su ruta."""
    try:
        return DeliveryService.assign_courier(
            db, idPedido, data.domiciliario_idDomiciliario
        )
    except DeliveryServiceError as error:
        _raise_delivery_error(error)
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        ) from error


@router.patch(
    "/{idPedido}/status",
    response_model=DeliveryStatusResponse,
    summary="RF-006.2 - Confirmación de entrega",
    description="Actualiza el estado de entrega de un pedido según el rol del usuario autenticado.",
    operation_id="rf_006_2_confirmacion_entrega",
)
def update_order_status(
    data: DeliveryStatusUpdate = Body(
        openapi_examples=build_openapi_examples(
            DeliveryStatusUpdate,
            {
                "en_preparacion": "Cambiar el pedido a preparación",
                "listo": "Marcar el pedido como listo",
                "en_camino": "Marcar el pedido como en camino",
                "entregado": "Marcar el pedido como entregado",
            },
        )
    ),
    idPedido: int = Path(
        gt=0,
        openapi_examples={"pedido_101": {"summary": "Pedido 101", "value": 101}},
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
