from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.order import OrderState


class DeliveryQueueItem(BaseModel):
    idPedido: int
    fechaHoraCreacion: datetime
    nombreCliente: str | None
    telefonoCelular: str | None
    nombreDomiciliario: str | None
    totalPedido: Decimal
    estadoPedido: OrderState


class DeliveryQueueResponse(BaseModel):
    total: int
    pagina: int
    tamanoPagina: int
    conteoPorEstado: dict[str, int]
    items: list[DeliveryQueueItem]


class DeliveryCourierItem(BaseModel):
    idDomiciliario: int
    nombreDomiciliario: str
    telefonoCelular: str
    estadoDisponibilidad: Literal["Libre", "Ocupado", "Inactivo"]
    entregasAsignadas: int
    entregasCompletadas: int


class DeliveryCourierResponse(BaseModel):
    total: int
    items: list[DeliveryCourierItem]


class DeliveryProductItem(BaseModel):
    nombreProducto: str
    cantidad: int
    precioFijo: Decimal
    subtotal: Decimal


class DeliveryCustomerResponse(BaseModel):
    idPedido: int
    nombreCliente: str
    telefonoCelular: str
    direccion: str
    productos: list[DeliveryProductItem]
    totalPedido: Decimal


class DeliveryHistoryItem(BaseModel):
    idPedido: int
    estadoPedido: OrderState
    fechaHoraCreacion: datetime
    direccion: str
    nombreCliente: str | None
    telefonoCelular: str | None
    nombreDomiciliario: str | None
    totalPedido: Decimal


class DeliveryHistoryResponse(BaseModel):
    total: int
    pagina: int
    tamanoPagina: int
    items: list[DeliveryHistoryItem]


class DeliveryStatusUpdate(BaseModel):
    model_config = ConfigDict(
        title="ActualizarEstadoEntrega",
        json_schema_extra={
            "examples": [
                {"estadoPedido": "En preparación"},
                {"estadoPedido": "Listo"},
                {"estadoPedido": "En camino"},
                {"estadoPedido": "Entregado"},
            ]
        },
    )

    estadoPedido: OrderState


class DeliveryStatusResponse(BaseModel):
    idPedido: int
    estadoPedido: OrderState


class DeliveryAssignRequest(BaseModel):
    model_config = ConfigDict(
        title="SolicitudAsignarDomiciliario",
        json_schema_extra={
            "examples": [
                {"domiciliario_idDomiciliario": 3},
                {"domiciliario_idDomiciliario": 7},
            ]
        },
    )

    domiciliario_idDomiciliario: int = Field(gt=0)


class DeliveryAssignResponse(BaseModel):
    idPedido: int
    estadoPedido: OrderState
    domiciliario_idDomiciliario: int
    urlRutaGoogle: str


class DeliveryRouteProduct(BaseModel):
    nombreProducto: str | None
    cantidad: int
    precioFijo: Decimal
    subtotal: Decimal


class DeliveryRouteItem(BaseModel):
    idRutaEntrega: int
    idPedido: int
    fechaHoraCreacion: datetime
    nombreCliente: str | None
    telefonoCelular: str | None
    direccion: str
    urlRutaGoogle: str
    productos: list[DeliveryRouteProduct]
    totalPedido: Decimal


class DeliveryRouteResponse(BaseModel):
    total: int
    items: list[DeliveryRouteItem]
