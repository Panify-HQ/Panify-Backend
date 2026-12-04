from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import settings
from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.api.v1 import inventory as inventario
from app.services.inventory import InventarioError


OPENAPI_TAGS = [
    {"name": "Health", "description": "Estado y disponibilidad de la API."},
    {
        "name": "Auth",
        "description": "Inicio y cierre de sesión, perfiles y recuperación de contraseña.",
    },
    {"name": "Users", "description": "Gestión de cuentas de usuario y roles."},
    {
        "name": "Orders",
        "description": "Creación, seguimiento y gestión de pedidos.",
    },
    {"name": "Receipts", "description": "Consulta y descarga de recibos en PDF."},
    {
        "name": "Inventory",
        "description": "Catálogo de productos y gestión del inventario.",
    },
    {
        "name": "Deliveries",
        "description": "Asignación de domiciliarios, rutas e historial de entregas.",
    },
    {
        "name": "Uploads",
        "description": "Firmas seguras para cargar archivos en Cloudinary.",
    },
    {
        "name": "Notifications",
        "description": "Sincronización y gestión de notificaciones de usuario.",
    },
]

OPENAPI_SCHEMA_TITLES = {
    "DeliveryAssignResponse": "RespuestaAsignacionDomiciliario",
    "DeliveryCourierItem": "ElementoDomiciliario",
    "DeliveryCourierResponse": "RespuestaDomiciliarios",
    "DeliveryCustomerResponse": "InformacionClientePedido",
    "DeliveryHistoryItem": "ElementoHistorialEntregas",
    "DeliveryHistoryResponse": "RespuestaHistorialEntregas",
    "DeliveryProductItem": "ProductoEntrega",
    "DeliveryQueueItem": "ElementoColaEntregas",
    "DeliveryQueueResponse": "RespuestaColaEntregas",
    "DeliveryRouteItem": "ElementoRutaEntrega",
    "DeliveryRouteProduct": "ProductoRutaEntrega",
    "DeliveryRouteResponse": "RespuestaRutaEntrega",
    "DeliveryStatusResponse": "RespuestaEstadoEntrega",
    "HTTPValidationError": "ErrorValidacionHTTP",
    "NotificationResponse": "RespuestaNotificacion",
    "OrderClientInfo": "InformacionClientePedido",
    "OrderCourierInfo": "InformacionDomiciliarioPedido",
    "OrderCreate": "CrearPedido",
    "OrderCreateResponse": "RespuestaCreacionPedido",
    "OrderDetailResponse": "DetallePedido",
    "OrderListItem": "ElementoListaPedidos",
    "OrderListResponse": "RespuestaListaPedidos",
    "OrderProductCreate": "CrearProductoPedido",
    "OrderProductLine": "LineaProductoPedido",
    "OrderReceiptInfo": "InformacionReciboPedido",
    "OrderRouteInfo": "InformacionRutaPedido",
    "OrderState": "EstadoPedido",
    "OrderStatusResponse": "RespuestaEstadoPedido",
    "OrderStatusUpdate": "ActualizarEstadoPedido",
    "ReceiptClient": "ClienteRecibo",
    "ReceiptCreationResponse": "RespuestaCreacionRecibo",
    "ReceiptDetail": "DetalleRecibo",
    "ReceiptListItem": "ElementoListaRecibos",
    "ReceiptListResponse": "RespuestaListaRecibos",
    "ReceiptOrderDetail": "DetallePedidoRecibo",
    "ReceiptOrderSummary": "ResumenPedidoRecibo",
    "ReceiptProductLine": "LineaProductoRecibo",
    "UserRole": "RolUsuario",
    "ValidationError": "ErrorValidacion",
}


def create_application() -> FastAPI:
    application = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        debug=settings.DEBUG,
        description=(
            "API REST de Panify: gestión de pedidos, inventario, recibos "
            "y entregas de Distribuciones Oro Pan."
        ),
        openapi_tags=OPENAPI_TAGS,
    )

    # Permite que el frontend (React + Vite) consuma la API desde orígenes autorizados
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    application.include_router(health_router)
    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    openapi_original = application.openapi

    def openapi_en_espanol() -> dict:
        openapi_schema = openapi_original()
        for schema_name, spanish_title in OPENAPI_SCHEMA_TITLES.items():
            schema = (
                openapi_schema.get("components", {}).get("schemas", {}).get(schema_name)
            )
            if schema is not None:
                schema["title"] = spanish_title

        for path_item in openapi_schema.get("paths", {}).values():
            for operation in path_item.values():
                for response in operation.get("responses", {}).values():
                    if response.get("description") == "Successful Response":
                        response["description"] = "Respuesta exitosa."
                    elif response.get("description") == "Validation Error":
                        response["description"] = "Error de validación."
        return openapi_schema

    application.openapi = openapi_en_espanol

    return application


app = create_application()
