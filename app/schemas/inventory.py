from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.productos import Productos  # ajusta
from app.services.inventory import calcular_estado_stock, inventario_de, stock_de


class ProductoCrear(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "nombre": "Pan campesino",
                    "precio": 4500,
                    "stockInicial": 20,
                    "categoria": "Panadería",
                    "descripcion": "Pan artesanal recién horneado",
                },
                {
                    "nombre": "Croissant de chocolate",
                    "precio": 3800,
                    "stockInicial": 15,
                    "categoria": "Pastelería",
                    "descripcion": "Croissant relleno de chocolate",
                },
                {
                    "nombre": "Galletas de avena",
                    "precio": 2500,
                    "stockInicial": 30,
                    "categoria": "Galletería",
                }
            ]
        }
    )

    nombre: str = Field(min_length=1, max_length=250)
    precio: float = Field(gt=0)
    stockInicial: int = Field(ge=0)
    categoria: str = Field(default="General", min_length=1, max_length=250)
    descripcion: str | None = Field(default=None, max_length=250)
    imagenUrl: str | None = Field(default=None, max_length=2048)


class ProductoActualizar(BaseModel):
    nombre: Optional[str] = Field(default=None, min_length=1, max_length=250)
    categoria: Optional[str] = Field(default=None, max_length=250)
    precio: Optional[float] = Field(default=None, gt=0)
    stock: Optional[int] = Field(default=None, ge=0)
    stockMinimo: Optional[int] = Field(default=None, ge=0)
    imagenUrl: Optional[str] = Field(default=None, max_length=2048)


class ProductoOut(BaseModel):
    id: int
    nombre: Optional[str]
    precio: Optional[float]
    categoria: str
    descripcion: str | None
    stock: int
    stockMinimo: int
    estadoStock: str
    estado: Optional[str]
    imagenUrl: str | None

    model_config = {"from_attributes": True}


class ItemDescuento(BaseModel):
    id: int
    cantidad: int = Field(gt=0)


class DescuentoIn(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "idPedido": 101,
                    "productos": [{"id": 1, "cantidad": 2}],
                },
                {
                    "idPedido": 102,
                    "productos": [
                        {"id": 2, "cantidad": 3},
                        {"id": 5, "cantidad": 1},
                    ],
                },
            ]
        }
    )

    idPedido: int
    productos: list[ItemDescuento] = Field(min_length=1)


def a_producto_out(p: Productos) -> ProductoOut:
    inv = inventario_de(p)
    stock = stock_de(p)
    minimo = inv.stockMinimo if inv else 0
    return ProductoOut(
        id=p.idProducto,
        nombre=p.nombre,
        precio=p.precio,
        categoria=p.categoria or "General",
        descripcion=p.descripcion,
        stock=stock,
        stockMinimo=minimo,
        estadoStock=calcular_estado_stock(stock, minimo),
        estado=p.estado,
        imagenUrl=p.imagenUrl,
    )