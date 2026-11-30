from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from app.models.cliente import Cliente
from app.models.detalle_pedido import DetallePedido
from app.models.pedidos import Pedido
from app.models.usuario import Usuario
from app.schemas.order import OrderState
from app.schemas.user import UserRole
from app.services.order_service import OrderService
from app.models.domiciliario import Domiciliario


class DeliveryServiceError(Exception):
    pass


class DeliveryNotFoundError(DeliveryServiceError):
    pass


class DeliveryForbiddenError(DeliveryServiceError):
    pass


class DeliveryInvalidError(DeliveryServiceError):
    pass


class DeliveryConflictError(DeliveryServiceError):
    pass


class DeliveryService:
    @staticmethod
    def _now() -> datetime:
        return datetime.now()

    @staticmethod
    def _full_name(user: Usuario | None) -> str | None:
        if user is None:
            return None
        return f"{user.nombre} {user.apellido}"

    @staticmethod
    def get_priority_queue(
        db: Session,
        estado: OrderState | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        active_states = [
            OrderState.PENDIENTE.value,
            OrderState.EN_PREPARACION.value,
            OrderState.LISTO.value,
            OrderState.EN_CAMINO.value,
        ]
        query = select(Pedido)
        if estado is not None:
            query = query.where(Pedido.estadoPedido == estado.value)

        if estado is not None and estado.value in (
            OrderState.ENTREGADO.value,
            OrderState.CANCELADO.value,
        ):
            ordering = (Pedido.fechaHoraCreacion.desc(), Pedido.idPedido.desc())
        else:
            ordering = (
                case((Pedido.estadoPedido.in_(active_states), 0), else_=1),
                Pedido.fechaHoraCreacion.asc(),
                Pedido.idPedido.asc(),
            )

        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        counts = {
            getattr(state, "value", state): amount
            for state, amount in db.execute(
                select(Pedido.estadoPedido, func.count()).group_by(Pedido.estadoPedido)
            ).all()
        }
        orders = db.scalars(
            query.options(
                selectinload(Pedido.cliente).selectinload(Cliente.usuarios),
                selectinload(Pedido.domiciliario).selectinload(Domiciliario.usuarios),
                selectinload(Pedido.detalles_pedido),
            )
            .order_by(*ordering)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        items = []
        for order in orders:
            customer_user = (
                order.cliente.usuarios[0] if order.cliente.usuarios else None
            )
            courier_user = (
                order.domiciliario.usuarios[0]
                if order.domiciliario and order.domiciliario.usuarios
                else None
            )
            total_order = sum(
                (line.precioFijo * line.cantidad for line in order.detalles_pedido),
                Decimal("0.00"),
            )
            items.append(
                {
                    "idPedido": order.idPedido,
                    "fechaHoraCreacion": order.fechaHoraCreacion,
                    "nombreCliente": DeliveryService._full_name(customer_user),
                    "telefonoCelular": (
                        customer_user.telefono if customer_user else None
                    ),
                    "nombreDomiciliario": DeliveryService._full_name(courier_user),
                    "totalPedido": total_order,
                    "estadoPedido": order.estadoPedido,
                }
            )

        return {
            "total": total,
            "pagina": page,
            "tamanoPagina": page_size,
            "conteoPorEstado": {
                state.value: counts.get(state.value, 0) for state in OrderState
            },
            "items": items,
        }

    @staticmethod
    def get_couriers(db: Session) -> dict:
        couriers = db.scalars(
            select(Domiciliario)
            .options(selectinload(Domiciliario.usuarios))
            .order_by(Domiciliario.idDomiciliario.asc())
        ).all()

        counts = {
            (courier_id, getattr(state, "value", state)): amount
            for courier_id, state, amount in db.execute(
                select(
                    Pedido.domiciliario_idDomiciliario,
                    Pedido.estadoPedido,
                    func.count(),
                )
                .where(
                    Pedido.domiciliario_idDomiciliario.is_not(None),
                    Pedido.estadoPedido.in_(
                        [OrderState.EN_CAMINO.value, OrderState.ENTREGADO.value]
                    ),
                )
                .group_by(Pedido.domiciliario_idDomiciliario, Pedido.estadoPedido)
            ).all()
        }

        items = []
        for courier in couriers:
            courier_user = courier.usuarios[0] if courier.usuarios else None
            if courier_user is None:
                continue
            items.append(
                {
                    "idDomiciliario": courier.idDomiciliario,
                    "nombreDomiciliario": DeliveryService._full_name(courier_user),
                    "telefonoCelular": courier_user.telefono,
                    "estadoDisponibilidad": courier.estadoDisponibilidad,
                    "entregasAsignadas": counts.get(
                        (courier.idDomiciliario, OrderState.EN_CAMINO.value), 0
                    ),
                    "entregasCompletadas": counts.get(
                        (courier.idDomiciliario, OrderState.ENTREGADO.value), 0
                    ),
                }
            )

        return {"total": len(items), "items": items}

    @staticmethod
    def get_customer_info(db: Session, order_id: int, current_user: Usuario) -> dict:
        order = db.scalar(
            select(Pedido)
            .where(Pedido.idPedido == order_id)
            .options(
                selectinload(Pedido.cliente).selectinload(Cliente.usuarios),
                selectinload(Pedido.detalles_pedido).selectinload(
                    DetallePedido.producto
                ),
            )
        )
        if order is None:
            raise DeliveryNotFoundError()

        if current_user.rol.nombre == UserRole.DOMICILIARIO.value:
            own_id = current_user.domiciliario_idDomiciliario
            assigned_id = order.domiciliario_idDomiciliario
            if own_id is None or (assigned_id is not None and assigned_id != own_id):
                raise DeliveryForbiddenError()

        customer = order.cliente
        customer_user = customer.usuarios[0] if customer and customer.usuarios else None
        if customer_user is None:
            raise DeliveryNotFoundError()

        products = [
            {
                "nombreProducto": line.producto.nombre or "",
                "cantidad": line.cantidad,
                "precioFijo": line.precioFijo,
                "subtotal": line.precioFijo * line.cantidad,
            }
            for line in order.detalles_pedido
        ]
        total = sum((item["subtotal"] for item in products), Decimal("0.00"))

        return {
            "idPedido": order.idPedido,
            "nombreCliente": f"{customer_user.nombre} {customer_user.apellido}",
            "telefonoCelular": customer_user.telefono,
            "direccion": customer.direccion,
            "productos": products,
            "totalPedido": total,
        }

    @staticmethod
    def filter_history(
        db: Session,
        fecha_inicio: date,
        fecha_fin: date | None,
        page: int,
        page_size: int,
        estado: OrderState | None = None,
    ) -> dict:
        today = DeliveryService._now().date()
        fecha_fin = fecha_fin or fecha_inicio

        if fecha_inicio > fecha_fin:
            raise DeliveryInvalidError()
        if fecha_inicio > today or fecha_fin > today:
            raise DeliveryInvalidError()

        start = datetime.combine(fecha_inicio, time.min)
        end = datetime.combine(fecha_fin + timedelta(days=1), time.min)
        query = select(Pedido).where(
            Pedido.fechaHoraCreacion >= start,
            Pedido.fechaHoraCreacion < end,
        )
        if estado is not None:
            query = query.where(Pedido.estadoPedido == estado.value)

        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        orders = db.scalars(
            query.options(
                selectinload(Pedido.cliente).selectinload(Cliente.usuarios),
                selectinload(Pedido.domiciliario).selectinload(Domiciliario.usuarios),
                selectinload(Pedido.detalles_pedido),
            )
            .order_by(Pedido.fechaHoraCreacion.desc(), Pedido.idPedido.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        items = []
        for order in orders:
            customer_user = (
                order.cliente.usuarios[0]
                if order.cliente and order.cliente.usuarios
                else None
            )
            courier_user = (
                order.domiciliario.usuarios[0]
                if order.domiciliario and order.domiciliario.usuarios
                else None
            )
            total_order = sum(
                (line.precioFijo * line.cantidad for line in order.detalles_pedido),
                Decimal("0.00"),
            )
            items.append(
                {
                    "idPedido": order.idPedido,
                    "estadoPedido": order.estadoPedido,
                    "fechaHoraCreacion": order.fechaHoraCreacion,
                    "direccion": order.cliente.direccion,
                    "nombreCliente": DeliveryService._full_name(customer_user),
                    "telefonoCelular": (
                        customer_user.telefono if customer_user else None
                    ),
                    "nombreDomiciliario": DeliveryService._full_name(courier_user),
                    "totalPedido": total_order,
                }
            )

        return {
            "total": total,
            "pagina": page,
            "tamanoPagina": page_size,
            "items": items,
        }

    @staticmethod
    def update_order_status(
        db: Session,
        order_id: int,
        new_state: OrderState,
        current_user: Usuario,
    ) -> dict:
        next_state = {
            OrderState.PENDIENTE.value: OrderState.EN_PREPARACION.value,
            OrderState.EN_PREPARACION.value: OrderState.LISTO.value,
            OrderState.LISTO.value: OrderState.EN_CAMINO.value,
            OrderState.EN_CAMINO.value: OrderState.ENTREGADO.value,
        }

        try:
            order = db.scalar(
                select(Pedido)
                .where(Pedido.idPedido == order_id)
                .options(selectinload(Pedido.detalles_pedido))
                .with_for_update()
            )
            if order is None:
                raise DeliveryNotFoundError()

            is_courier = current_user.rol.nombre == UserRole.DOMICILIARIO.value
            own_id = current_user.domiciliario_idDomiciliario
            assigned_id = order.domiciliario_idDomiciliario

            if is_courier and (
                own_id is None or (assigned_id is not None and assigned_id != own_id)
            ):
                raise DeliveryForbiddenError()

            current_state = order.estadoPedido
            if new_state.value == OrderState.CANCELADO.value:
                if current_state in (
                    OrderState.ENTREGADO.value,
                    OrderState.CANCELADO.value,
                ):
                    raise DeliveryConflictError()
                OrderService._restore_stock(db, order)
            elif next_state.get(current_state) != new_state.value:
                raise DeliveryConflictError()

            if (
                new_state.value == OrderState.EN_CAMINO.value
                and is_courier
                and assigned_id is None
            ):
                order.domiciliario_idDomiciliario = own_id

            order.estadoPedido = new_state.value
            db.commit()
            return {"idPedido": order.idPedido, "estadoPedido": order.estadoPedido}
        except Exception:
            db.rollback()
            raise