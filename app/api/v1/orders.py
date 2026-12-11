from datetime import date
from typing import NoReturn

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.openapi_examples import build_openapi_examples
from app.infrastructure.database.session import get_db
from app.models.usuarios import Usuario
from app.schemas.order import (
    OrderCreate,
    OrderCreateResponse,
    OrderDetailResponse,
    OrderListItem,
    OrderListResponse,
    OrderState,
    OrderStatusResponse,
    OrderStatusUpdate,
)
from app.schemas.receipt import ReceiptCreationResponse
from app.schemas.user import UserRole
from app.services.order_service import (
    OrderConflictError,
    OrderForbiddenError,
    OrderInvalidError,
    OrderNotFoundError,
    OrderService,
    OrderServiceError,
)
from app.services.receipt_service import (
    OrderNotFoundError as ReceiptOrderNotFoundError,
    ReceiptConflictError,
    ReceiptService,
)

router = APIRouter(prefix="/orders", tags=["Orders"])
ROLES_GESTION = ("Administrador", "Panadero", "Superadmin")


def _require_roles(current_user: Usuario, allowed_roles: tuple[str, ...]) -> None:
    if current_user.rol.nombre not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permisos para realizar esta acción.",
        )


def _raise_order_error(error: OrderServiceError) -> NoReturn:
    if isinstance(error, OrderNotFoundError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    if isinstance(error, OrderForbiddenError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        ) from error
    if isinstance(error, OrderInvalidError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    if isinstance(error, OrderConflictError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Error interno al procesar el pedido.",
    ) from error


def _raise_database_error(db: Session, error: SQLAlchemyError) -> NoReturn:
    db.rollback()
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Error interno de base de datos al procesar el pedido.",
    ) from error


@router.post(
    "",
    response_model=OrderCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="RF-004.1 - Crear y registrar pedido",
    description="Registra un pedido para el cliente autenticado o, con el rol correspondiente, para un cliente especificado.",
    operation_id="rf_004_1_crear_pedido",
)
def create_order(
    data: OrderCreate = Body(
        openapi_examples=build_openapi_examples(
            OrderCreate,
            {
                "pedido_cliente": "Pedido del cliente autenticado",
                "pedido_para_cliente": "Pedido para un cliente especificado",
            },
        )
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    _require_roles(
        current_user,
        (
            UserRole.CLIENTE.value,
            UserRole.ADMINISTRADOR.value,
            UserRole.SUPERADMIN.value,
        ),
    )
    try:
        return OrderService.create_order(db, data, current_user)
    except OrderServiceError as error:
        _raise_order_error(error)
    except SQLAlchemyError as error:
        _raise_database_error(db, error)


@router.get(
    "",
    response_model=OrderListResponse,
    summary="RF-004.2 - Consultar historial de pedidos",
    description="Devuelve el historial de pedidos del usuario autenticado o los pedidos permitidos por su rol, con filtros y paginación opcionales.",
    operation_id="rf_004_2_listar_pedidos",
)
def list_orders(
    estadoPedido: OrderState | None = Query(
        default=None,
        openapi_examples={
            "pendiente": {"summary": "Pedidos pendientes", "value": "Pendiente"},
            "en_preparacion": {
                "summary": "Pedidos en preparación",
                "value": "En preparación",
            },
            "en_camino": {"summary": "Pedidos en camino", "value": "En camino"},
        },
    ),
    filtroTexto: str | None = Query(
        default=None,
        max_length=100,
        openapi_examples={
            "cliente": {"summary": "Buscar por nombre del cliente", "value": "Ana"},
            "producto": {"summary": "Buscar por producto", "value": "campesino"},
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
    page_size: int = Query(
        default=20,
        gt=0,
        le=100,
        openapi_examples={
            "veinte": {"summary": "Listar 20 pedidos", "value": 20},
            "cincuenta": {"summary": "Listar 50 pedidos", "value": 50},
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    try:
        return OrderService.list_orders(
            db,
            current_user,
            estado=estadoPedido,
            text_filter=filtroTexto,
            page=page,
            page_size=page_size,
        )
    except OrderServiceError as error:
        _raise_order_error(error)
    except SQLAlchemyError as error:
        _raise_database_error(db, error)


@router.get(
    "/dispatch-queue",
    response_model=list[OrderListItem],
    summary="RF-006.1 - Consultar prioridad de entregas",
    description="Devuelve los pedidos priorizados para su preparación y entrega.",
    operation_id="rf_006_1_cola_prioridad_pedidos",
)
def get_dispatch_queue(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    _require_roles(
        current_user,
        (
            UserRole.PANADERO.value,
            UserRole.DOMICILIARIO.value,
            UserRole.ADMINISTRADOR.value,
            UserRole.SUPERADMIN.value,
        ),
    )
    try:
        return OrderService.dispatch_queue(db)
    except SQLAlchemyError as error:
        _raise_database_error(db, error)


@router.get(
    "/history/filter",
    response_model=OrderListResponse,
    summary="RF-004.2 - Filtrar historial de pedidos",
    description="Devuelve los pedidos del usuario autenticado creados dentro del rango de fechas solicitado.",
    operation_id="rf_004_2_filtrar_historial_pedidos",
)
def filter_order_history(
    fechaInicio: date = Query(
        ...,
        openapi_examples={
            "fecha_inicio": {
                "summary": "Inicio del rango de fechas",
                "value": "2026-11-01",
            }
        },
    ),
    fechaFin: date = Query(
        ...,
        openapi_examples={
            "fecha_fin": {
                "summary": "Fin del rango de fechas",
                "value": "2026-11-27",
            }
        },
    ),
    page: int = Query(
        default=1,
        gt=0,
        openapi_examples={"primera_pagina": {"summary": "Primera página", "value": 1}},
    ),
    page_size: int = Query(
        default=20,
        gt=0,
        le=100,
        openapi_examples={"veinte": {"summary": "Listar 20 pedidos", "value": 20}},
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    try:
        return OrderService.history_filter(
            db,
            current_user,
            fecha_inicio=fechaInicio,
            fecha_fin=fechaFin,
            page=page,
            page_size=page_size,
        )
    except OrderServiceError as error:
        _raise_order_error(error)
    except SQLAlchemyError as error:
        _raise_database_error(db, error)


@router.get(
    "/{idPedido}",
    response_model=OrderDetailResponse,
    summary="RF-004.3 - Consultar detalle de pedido",
    description="Devuelve los detalles completos de un pedido visible para el usuario autenticado.",
    operation_id="rf_004_3_detalle_pedido",
)
def get_order_detail(
    idPedido: int = Path(
        gt=0,
        openapi_examples={
            "pedido_101": {"summary": "Consultar pedido 101", "value": 101}
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    try:
        return OrderService.get_order_detail(db, idPedido, current_user)
    except OrderServiceError as error:
        _raise_order_error(error)
    except SQLAlchemyError as error:
        _raise_database_error(db, error)


@router.patch(
    "/{idPedido}/cancel",
    response_model=OrderStatusResponse,
    summary="RF-004.4 - Cancelar pedido",
    description="Cancela un pedido cuando el rol del usuario autenticado y el estado actual del pedido lo permiten.",
    operation_id="rf_004_4_cancelar_pedido",
)
def cancel_order(
    idPedido: int = Path(
        gt=0,
        openapi_examples={
            "pedido_101": {"summary": "Cancelar pedido 101", "value": 101}
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    _require_roles(
        current_user,
        (
            UserRole.CLIENTE.value,
            UserRole.ADMINISTRADOR.value,
            UserRole.SUPERADMIN.value,
        ),
    )
    try:
        return OrderService.cancel_order(db, idPedido, current_user)
    except OrderServiceError as error:
        _raise_order_error(error)
    except SQLAlchemyError as error:
        _raise_database_error(db, error)


@router.patch(
    "/{idPedido}/status",
    response_model=OrderStatusResponse,
    summary="RF-004.5 - Actualizar estado del pedido",
    description="Cambia el estado de un pedido y, opcionalmente, le asigna un domiciliario.",
    operation_id="rf_004_5_actualizar_estado_pedido",
)
def update_order_status(
    data: OrderStatusUpdate = Body(
        openapi_examples=build_openapi_examples(
            OrderStatusUpdate,
            {
                "en_preparacion": "Cambiar el pedido a preparación",
                "listo": "Marcar el pedido como listo",
                "en_camino": "Asignar un domiciliario y marcar en camino",
                "entregado": "Marcar el pedido como entregado",
                "cancelado": "Cancelar el pedido",
            },
        )
    ),
    idPedido: int = Path(
        gt=0,
        openapi_examples={
            "pedido_101": {"summary": "Actualizar pedido 101", "value": 101}
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    _require_roles(
        current_user,
        (
            UserRole.PANADERO.value,
            UserRole.DOMICILIARIO.value,
            UserRole.ADMINISTRADOR.value,
            UserRole.SUPERADMIN.value,
        ),
    )
    try:
        return OrderService.update_status(db, idPedido, data, current_user)
    except OrderServiceError as error:
        _raise_order_error(error)
    except SQLAlchemyError as error:
        _raise_database_error(db, error)


@router.post(
    "/{order_id}/confirm",
    response_model=ReceiptCreationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="RF-005.1 - Generar recibo del pedido",
    description="Confirma un pedido y genera su recibo.",
    operation_id="rf_005_1_generar_recibo",
)
def confirm_order(
    order_id: int = Path(
        gt=0,
        openapi_examples={
            "pedido_101": {"summary": "Generar recibo del pedido 101", "value": 101}
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    if current_user.rol.nombre not in (
        UserRole.ADMINISTRADOR.value,
        UserRole.SUPERADMIN.value,
        UserRole.PANADERO.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permisos para confirmar pedidos.",
        )

    try:
        receipt = ReceiptService.confirm_order(db, order_id)
        return {
            "idPedido": receipt.pedido_idPedido,
            "estadoPedido": "En preparación",
            "reciboGenerado": True,
        }
    except ReceiptOrderNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error
    except ReceiptConflictError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
