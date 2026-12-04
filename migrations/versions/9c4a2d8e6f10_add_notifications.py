"""Crear notificaciones persistentes por usuario."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9c4a2d8e6f10"
down_revision: Union[str, Sequence[str], None] = "d85a7e10c2f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notificaciones",
        sa.Column("idNotificacion", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("usuario_idUsuario", sa.Integer(), nullable=False),
        sa.Column("clave", sa.String(length=191), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("hora", sa.String(length=100), nullable=False),
        sa.Column("sinLeer", sa.Boolean(), nullable=False),
        sa.Column("eliminada", sa.Boolean(), nullable=False),
        sa.Column("activa", sa.Boolean(), nullable=False),
        sa.Column(
            "creadaEn",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["usuario_idUsuario"],
            ["usuarios.idUsuario"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("idNotificacion"),
        sa.UniqueConstraint(
            "usuario_idUsuario", "clave", name="uq_notificaciones_usuario_clave"
        ),
    )
    op.create_index(
        "ix_notificaciones_usuario_visible",
        "notificaciones",
        ["usuario_idUsuario", "activa", "eliminada"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notificaciones_usuario_visible",
        table_name="notificaciones",
    )
    op.drop_table("notificaciones")
