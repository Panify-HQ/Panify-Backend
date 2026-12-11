"""Reasignar a Cliente los usuarios con referencias de rol huérfanas."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d85a7e10c2f4"
down_revision: Union[str, Sequence[str], None] = "a4b8c2d6e910"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_context().as_sql:
        op.execute(
            """
            UPDATE usuarios
            SET Rol_idRol = (SELECT idRol FROM roles WHERE nombre = 'Cliente')
            WHERE cliente_idCliente IS NOT NULL
              AND panadero_idPanadero IS NULL
              AND domiciliario_idDomiciliario IS NULL
              AND EXISTS (
                  SELECT 1 FROM clientes
                  WHERE clientes.idCliente = usuarios.cliente_idCliente
              )
              AND NOT EXISTS (
                  SELECT 1 FROM roles
                  WHERE roles.idRol = usuarios.Rol_idRol
              )
            """
        )
        return

    connection = op.get_bind()
    roles = sa.table(
        "roles",
        sa.column("idRol", sa.Integer()),
        sa.column("nombre", sa.String(length=45)),
    )
    users = sa.table(
        "usuarios",
        sa.column("Rol_idRol", sa.Integer()),
        sa.column("cliente_idCliente", sa.Integer()),
        sa.column("panadero_idPanadero", sa.Integer()),
        sa.column("domiciliario_idDomiciliario", sa.Integer()),
    )
    customers = sa.table(
        "clientes",
        sa.column("idCliente", sa.Integer()),
    )

    client_role_id = connection.execute(
        sa.select(roles.c.idRol).where(roles.c.nombre == "Cliente")
    ).scalar_one_or_none()
    if client_role_id is None:
        raise RuntimeError("Cannot repair orphaned roles: the Cliente role is missing.")

    has_valid_role = sa.exists(
        sa.select(roles.c.idRol).where(roles.c.idRol == users.c.Rol_idRol)
    )
    has_customer_profile = sa.exists(
        sa.select(customers.c.idCliente).where(
            customers.c.idCliente == users.c.cliente_idCliente
        )
    )
    connection.execute(
        sa.update(users)
        .where(~has_valid_role)
        .where(users.c.cliente_idCliente.is_not(None))
        .where(users.c.panadero_idPanadero.is_(None))
        .where(users.c.domiciliario_idDomiciliario.is_(None))
        .where(has_customer_profile)
        .values(Rol_idRol=client_role_id)
    )


def downgrade() -> None:
    raise RuntimeError(
        "This data repair cannot be reversed safely without restoring invalid role IDs."
    )
