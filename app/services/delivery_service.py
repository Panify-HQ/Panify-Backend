from datetime import date, datetime, time, timedelta
from decimal import Decimal
from urllib.parse import quote

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.clientes import Cliente
from app.models.detalle_pedidos import DetallePedido
from app.models.pedidos import Pedido
from app.models.usuarios import Usuario
from app.schemas.order import OrderState
from app.schemas.user import UserRole
from app.services.order_service import OrderService
from app.models.domiciliario import Domiciliario
from app.models.rutasEntrega import RutaEntrega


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
        buscar: str | None = None,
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

        texto = (buscar or "").strip()
        if texto:
            patron = f"%{texto}%"
            condiciones = [
                Pedido.cliente.has(
                    Cliente.usuarios.any(
                        or_(
                            Usuario.nombre.ilike(patron),
                            Usuario.apellido.ilike(patron),
                            Usuario.telefono.ilike(patron),
                        )
                    )
                )
            ]
            # Acepta el código de la app (ORD-012) o el número de pedido (12).
            numero = texto.upper().removeprefix("ORD-").lstrip("0")
            if numero.isdigit():
                condiciones.append(Pedido.idPedido == int(numero))
            query = query.where(or_(*condiciones))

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
    def get_couriers(db: Session, domiciliario_id: int | None = None) -> dict:
        query = select(Domiciliario).options(selectinload(Domiciliario.usuarios))
        if domiciliario_id is not None:
            query = query.where(Domiciliario.idDomiciliario == domiciliario_id)
        couriers = db.scalars(query.order_by(Domiciliario.idDomiciliario.asc())).all()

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
        domiciliario_id: int | None = None,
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
        if domiciliario_id is not None:
            query = query.where(Pedido.domiciliario_idDomiciliario == domiciliario_id)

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
                raise DeliveryInvalidError()
            elif next_state.get(current_state) != new_state.value:
                raise DeliveryConflictError()

            # En camino solo se llega con asignación (POST /deliveries/{id}/asignar),
            # que también crea la fila de ruta del domiciliario.
            if new_state.value == OrderState.EN_CAMINO.value and assigned_id is None:
                raise DeliveryInvalidError()

            order.estadoPedido = new_state.value
            db.commit()
            return {"idPedido": order.idPedido, "estadoPedido": order.estadoPedido}
        except Exception:
            db.rollback()
            raise

    @staticmethod
    def _maps_url(address: str) -> str:
        return f"https://www.google.com/maps/search/?api=1&query={quote(address)}"

    @staticmethod
    def assign_courier(db: Session, order_id: int, courier_id: int) -> dict:
        try:
            order = db.scalar(
                select(Pedido)
                .where(Pedido.idPedido == order_id)
                .options(selectinload(Pedido.cliente))
                .with_for_update()
            )
            if order is None:
                raise DeliveryNotFoundError()
            if order.estadoPedido != OrderState.LISTO.value:
                raise DeliveryConflictError()

            courier = db.get(Domiciliario, courier_id)
            if courier is None:
                raise DeliveryNotFoundError()
            if courier.estadoDisponibilidad != "Libre":
                raise DeliveryConflictError()

            url = DeliveryService._maps_url(order.cliente.direccion)
            order.domiciliario_idDomiciliario = courier.idDomiciliario
            order.estadoPedido = OrderState.EN_CAMINO.value

            route = db.scalar(
                select(RutaEntrega).where(RutaEntrega.pedido_idPedido == order.idPedido)
            )
            if route is None:
                db.add(
                    RutaEntrega(
                        pedido_idPedido=order.idPedido,
                        domiciliarios_idDomiciliario=courier.idDomiciliario,
                        urlRutaGoogle=url,
                    )
                )
            else:
                route.domiciliarios_idDomiciliario = courier.idDomiciliario
                route.urlRutaGoogle = url

            db.commit()
            return {
                "idPedido": order.idPedido,
                "estadoPedido": order.estadoPedido,
                "domiciliario_idDomiciliario": courier.idDomiciliario,
                "urlRutaGoogle": url,
            }
        except Exception:
            db.rollback()
            raise

    @staticmethod
    def get_my_route(db: Session, current_user: Usuario) -> dict:
        own_id = current_user.domiciliario_idDomiciliario
        if own_id is None:
            raise DeliveryForbiddenError()

        routes = db.scalars(
            select(RutaEntrega)
            .join(RutaEntrega.pedido)
            .where(
                RutaEntrega.domiciliarios_idDomiciliario == own_id,
                Pedido.estadoPedido == OrderState.EN_CAMINO.value,
            )
            .options(
                selectinload(RutaEntrega.pedido)
                .selectinload(Pedido.cliente)
                .selectinload(Cliente.usuarios),
                selectinload(RutaEntrega.pedido)
                .selectinload(Pedido.detalles_pedido)
                .selectinload(DetallePedido.producto),
            )
            .order_by(Pedido.fechaHoraCreacion.asc(), Pedido.idPedido.asc())
        ).all()

        items = []
        for route in routes:
            order = route.pedido
            customer_user = (
                order.cliente.usuarios[0]
                if order.cliente and order.cliente.usuarios
                else None
            )
            productos = [
                {
                    "nombreProducto": line.producto.nombre if line.producto else None,
                    "cantidad": line.cantidad,
                    "precioFijo": line.precioFijo,
                    "subtotal": Decimal(line.cantidad) * line.precioFijo,
                }
                for line in order.detalles_pedido
            ]
            items.append(
                {
                    "idRutaEntrega": route.idRutasEntrega,
                    "idPedido": order.idPedido,
                    "fechaHoraCreacion": order.fechaHoraCreacion,
                    "nombreCliente": DeliveryService._full_name(customer_user),
                    "telefonoCelular": customer_user.telefono if customer_user else None,
                    "direccion": order.cliente.direccion,
                    "urlRutaGoogle": route.urlRutaGoogle,
                    "productos": productos,
                    "totalPedido": sum(
                        (p["subtotal"] for p in productos), Decimal("0.00")
                    ),
                }
            )
        return {"total": len(items), "items": items}