from fastapi import APIRouter, Body, Depends, HTTPException, Path, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.openapi_examples import build_openapi_examples
from app.infrastructure.database.session import get_db
from app.models.notificacion import Notificacion
from app.models.usuarios import Usuario
from app.schemas.notification import (
    NotificationResponse,
    NotificationSyncRequest,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _visibles(db: Session, user_id: int) -> list[Notificacion]:
    return list(
        db.scalars(
            select(Notificacion)
            .where(
                Notificacion.usuario_idUsuario == user_id,
                Notificacion.activa.is_(True),
                Notificacion.eliminada.is_(False),
            )
            .order_by(Notificacion.creadaEn.desc(), Notificacion.idNotificacion.desc())
        )
    )


def _a_respuesta(notificacion: Notificacion) -> NotificationResponse:
    return NotificationResponse(
        id=notificacion.clave,
        tipo=notificacion.tipo,
        texto=notificacion.texto,
        hora=notificacion.hora,
        sinLeer=notificacion.sinLeer,
    )


@router.get(
    "",
    response_model=list[NotificationResponse],
    summary="RF-008.1 - Consultar notificaciones",
    description="Devuelve las notificaciones activas del usuario autenticado.",
    operation_id="rf_008_1_listar_notificaciones",
)
def listar_notificaciones(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    return [_a_respuesta(item) for item in _visibles(db, current_user.idUsuario)]


@router.post(
    "/sync",
    response_model=list[NotificationResponse],
    summary="RF-008.2 - Sincronizar notificaciones",
    description="Crea o actualiza las notificaciones activas del usuario autenticado y desactiva las que no se incluyan en la lista enviada.",
    operation_id="rf_008_2_sincronizar_notificaciones",
)
def sincronizar_notificaciones(
    data: NotificationSyncRequest = Body(
        openapi_examples=build_openapi_examples(
            NotificationSyncRequest,
            {
                "alertas_stock": "Sincronizar notificaciones de inventario",
                "actualizaciones_pedido": "Sincronizar notificaciones de pedidos",
            },
        )
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    user_id = current_user.idUsuario
    items_por_clave = {item.id: item for item in data.notificaciones}
    guardadas = list(
        db.scalars(
            select(Notificacion).where(Notificacion.usuario_idUsuario == user_id)
        )
    )
    guardadas_por_clave = {item.clave: item for item in guardadas}

    for existente in guardadas:
        existente.activa = existente.clave in items_por_clave

    for clave, item in items_por_clave.items():
        existente = guardadas_por_clave.get(clave)
        if existente is None:
            existente = Notificacion(
                usuario_idUsuario=user_id,
                clave=clave,
                tipo=item.tipo,
                texto=item.texto,
                hora=item.hora,
                sinLeer=item.sinLeer,
            )
            db.add(existente)
        else:
            existente.tipo = item.tipo
            existente.texto = item.texto
            existente.hora = item.hora
            existente.activa = True

    db.commit()
    return [_a_respuesta(item) for item in _visibles(db, user_id)]


@router.patch(
    "/{clave}/read",
    response_model=NotificationResponse,
    summary="RF-008.3 - Marcar notificación como leída",
    description="Marca como leída una notificación activa del usuario autenticado.",
    operation_id="rf_008_3_marcar_notificacion_leida",
)
def marcar_notificacion_leida(
    clave: str = Path(
        min_length=1,
        max_length=191,
        openapi_examples={
            "notificacion_pedido": {
                "summary": "Clave de notificación de pedido",
                "value": "pedido-101",
            }
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    notificacion = db.scalar(
        select(Notificacion).where(
            Notificacion.usuario_idUsuario == current_user.idUsuario,
            Notificacion.clave == clave,
            Notificacion.activa.is_(True),
            Notificacion.eliminada.is_(False),
        )
    )
    if notificacion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notificación no encontrada.",
        )

    notificacion.sinLeer = False
    db.commit()
    db.refresh(notificacion)
    return _a_respuesta(notificacion)


@router.patch(
    "/read-all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="RF-008.4 - Marcar todas las notificaciones como leídas",
    description="Marca como leídas todas las notificaciones no eliminadas del usuario autenticado.",
    operation_id="rf_008_4_marcar_todas_leidas",
)
def marcar_todas_leidas(
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    db.execute(
        update(Notificacion)
        .where(
            Notificacion.usuario_idUsuario == current_user.idUsuario,
            Notificacion.eliminada.is_(False),
        )
        .values(sinLeer=False)
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{clave}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="RF-008.5 - Eliminar notificación",
    description="Elimina una notificación del usuario autenticado. Si la operación es exitosa, no devuelve contenido.",
    operation_id="rf_008_5_eliminar_notificacion",
)
def eliminar_notificacion(
    clave: str = Path(
        min_length=1,
        max_length=191,
        openapi_examples={
            "notificacion_pedido": {
                "summary": "Clave de notificación de pedido",
                "value": "pedido-101",
            }
        },
    ),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(get_current_user),
):
    notificacion = db.scalar(
        select(Notificacion).where(
            Notificacion.usuario_idUsuario == current_user.idUsuario,
            Notificacion.clave == clave,
            Notificacion.eliminada.is_(False),
        )
    )
    if notificacion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notificación no encontrada.",
        )

    notificacion.eliminada = True
    notificacion.activa = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
