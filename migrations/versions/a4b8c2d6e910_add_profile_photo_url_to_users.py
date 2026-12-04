"""Agregar URL de foto de perfil a usuarios."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a4b8c2d6e910"
down_revision: Union[str, Sequence[str], None] = (
    "f7c2f57ba365",
    "1c8b7f4a2d90",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "usuarios",
        sa.Column("fotoPerfilUrl", sa.String(length=2048), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("usuarios", "fotoPerfilUrl")
