"""Agregar URL de imagen a productos."""

from alembic import op
import sqlalchemy as sa


revision = "2d3f8a71c4b9"
down_revision = "7b5a2c568d0d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "productos",
        sa.Column("imagenUrl", sa.String(length=2048), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("productos", "imagenUrl")
