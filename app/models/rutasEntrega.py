from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database.base import Base


class RutaEntrega(Base):
    """Asignación vigente de un pedido a un domiciliario (una fila = un pedido)."""

    __tablename__ = "rutasentrega"

    idRutasEntrega: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    urlRutaGoogle: Mapped[str] = mapped_column(String(500), nullable=False)

    domiciliarios_idDomiciliario: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("domiciliarios.idDomiciliario",),
        nullable=False,
    )

    pedido_idPedido: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("pedidos.idPedido",),
        nullable=False,
        unique=True,
    )

    domiciliario: Mapped["Domiciliario"] = relationship(back_populates="rutas_entrega")
    pedido: Mapped["Pedido"] = relationship(back_populates="ruta_entrega")