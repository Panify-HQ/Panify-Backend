from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.base import Base


class Notificacion(Base):
    __tablename__ = "notificaciones"
    __table_args__ = (
        UniqueConstraint(
            "usuario_idUsuario", "clave", name="uq_notificaciones_usuario_clave"
        ),
        Index(
            "ix_notificaciones_usuario_visible",
            "usuario_idUsuario",
            "activa",
            "eliminada",
        ),
    )

    idNotificacion: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_idUsuario: Mapped[int] = mapped_column(
        ForeignKey("usuarios.idUsuario", ondelete="CASCADE"), nullable=False
    )
    clave: Mapped[str] = mapped_column(String(191), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    hora: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    sinLeer: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    eliminada: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    activa: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creadaEn: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
