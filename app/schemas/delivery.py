from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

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
    estadoPedido: OrderState


class DeliveryStatusResponse(BaseModel):
    idPedido: int
    estadoPedido: OrderState