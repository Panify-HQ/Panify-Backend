
import hashlib
import hmac
import logging
import secrets
from html import escape

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password

from app.models.usuarios import Usuario
from app.models.codigo_restablecimiento import CodigoRestablecimiento

from app.services.email_service import enviar_correo


logger = logging.getLogger(__name__)

TIEMPO_VIGENCIA_MINUTOS = 5
MAX_INTENTOS = 3
ESPERA_ENTRE_SOLICITUDES_SEGUNDOS = 60


def obtener_fecha_actual():
    """
    Devuelve la fecha UTC sin zona horaria.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generar_hash_codigo(usuario_id: int, codigo: str) -> str:
    """
    Protege el código utilizando HMAC-SHA256.
    """
    secreto = settings.JWT_SECRET_KEY.encode("utf-8")

    contenido = f"panify-reset:{usuario_id}:{codigo}".encode("utf-8")

    return hmac.new(
        secreto,
        contenido,
        hashlib.sha256
    ).hexdigest()


def solicitar_codigo(db: Session, correo: str) -> str:
    """
    Busca al usuario, genera un código y lo envía por Gmail.
    """

    correo = str(correo).strip().lower()

    usuario = db.scalar(
        select(Usuario).where(
            func.lower(Usuario.correo) == correo
        )
    )

    if usuario is None:
        return "no_registrado"

    ahora = obtener_fecha_actual()

    ultimo_codigo = db.scalar(
        select(CodigoRestablecimiento)
        .where(
            CodigoRestablecimiento.usuario_idUsuario == usuario.idUsuario
        )
        .order_by(CodigoRestablecimiento.creado_en.desc())
        .limit(1)
    )

    if (
        ultimo_codigo is not None
        and ultimo_codigo.creado_en >
        ahora - timedelta(seconds=ESPERA_ENTRE_SOLICITUDES_SEGUNDOS)
    ):
        return "espera"

    # Invalidar códigos anteriores
    db.execute(
        update(CodigoRestablecimiento)
        .where(
            CodigoRestablecimiento.usuario_idUsuario == usuario.idUsuario,
            CodigoRestablecimiento.usado.is_(False)
        )
        .values(usado=True)
    )

    # Generar código de seis dígitos
    codigo = f"{secrets.randbelow(1_000_000):06d}"

    registro = CodigoRestablecimiento(
        usuario_idUsuario=usuario.idUsuario,
        codigo_hash=generar_hash_codigo(
            usuario.idUsuario,
            codigo
        ),
        creado_en=ahora,
        vence_en=ahora + timedelta(
            minutes=TIEMPO_VIGENCIA_MINUTOS
        ),
        intentos=0,
        usado=False
    )

    db.add(registro)
    db.commit()
    db.refresh(registro)

    # Preparar información segura para HTML
    nombre = escape(str(usuario.nombre))
    codigo_html = escape(codigo)

    # Versión de texto plano
    mensaje_texto = f"""
Hola {usuario.nombre}.

Recibimos una solicitud para restablecer tu contraseña de Panify.

Tu código de verificación es:

{codigo}

Este código tiene una vigencia de 5 minutos.

Dispones de 3 intentos para introducirlo correctamente.

Si no solicitaste este cambio, puedes ignorar este mensaje.

Equipo Panify.
"""

    # Plantilla HTML de Panify
    mensaje_html = f"""
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Restablecimiento de contraseña - Panify</title>
</head>

<body style="
    margin: 0;
    padding: 0;
    background-color: #f3f0eb;
    font-family: Arial, Helvetica, sans-serif;
">

<table width="100%" cellpadding="0" cellspacing="0"
       border="0" style="background-color: #f3f0eb; padding: 35px 10px;">

    <tr>
        <td align="center">

            <table width="100%" cellpadding="0" cellspacing="0"
                   border="0" style="
                       max-width: 550px;
                       background-color: #ffffff;
                       border-radius: 12px;
                       overflow: hidden;
                   ">

                <!-- ENCABEZADO -->
                <tr>
                    <td align="center" style="
                        background-color: #2b1e13;
                        padding: 30px 20px;
                    ">

                        <h1 style="
                            color: #ffffff;
                            font-size: 30px;
                            letter-spacing: 3px;
                            margin: 0;
                        ">
                            PANIFY
                        </h1>

                        <p style="
                            color: #d4af37;
                            font-size: 11px;
                            letter-spacing: 2px;
                            margin: 8px 0 0;
                        ">
                            DISTRIBUCIONES ORO PAN
                        </p>

                    </td>
                </tr>

                <!-- CONTENIDO -->
                <tr>
                    <td style="padding: 35px 30px;">

                        <h2 style="
                            color: #2b1e13;
                            font-size: 23px;
                            margin: 0 0 20px;
                        ">
                            Restablecimiento de contraseña
                        </h2>

                        <p style="
                            color: #444444;
                            font-size: 15px;
                            line-height: 1.7;
                        ">
                            Hola <strong>{nombre}</strong>,
                        </p>

                        <p style="
                            color: #555555;
                            font-size: 14px;
                            line-height: 1.7;
                        ">
                            Recibimos una solicitud para restablecer
                            la contraseña de tu cuenta Panify.
                        </p>

                        <p style="
                            color: #8b5a2b;
                            font-size: 12px;
                            font-weight: bold;
                            text-align: center;
                            letter-spacing: 1px;
                            margin-top: 30px;
                        ">
                            TU CÓDIGO DE VERIFICACIÓN
                        </p>

                        <!-- CÓDIGO -->
                        <table width="100%" cellpadding="0" cellspacing="0"
                               border="0">

                            <tr>
                                <td align="center" style="
                                    background-color: #f8f3eb;
                                    border: 1px solid #d4af37;
                                    border-radius: 10px;
                                    padding: 22px;
                                ">

                                    <h1 style="
                                        color: #8b5a2b;
                                        font-size: 36px;
                                        letter-spacing: 10px;
                                        margin: 0;
                                    ">
                                        {codigo_html}
                                    </h1>

                                    <p style="
                                        color: #777777;
                                        font-size: 12px;
                                        margin: 12px 0 0;
                                    ">
                                        Código de seguridad de 6 dígitos
                                    </p>

                                </td>
                            </tr>

                        </table>

                        <!-- INFORMACIÓN -->
                        <p style="
                            color: #555555;
                            font-size: 14px;
                            line-height: 1.8;
                            margin-top: 25px;
                        ">
                            <strong style="color: #8b5a2b;">
                                Vigencia:
                            </strong>
                            Este código vence en 5 minutos.
                        </p>

                        <p style="
                            color: #555555;
                            font-size: 14px;
                            line-height: 1.8;
                        ">
                            Dispones de <strong>3 intentos</strong>
                            para introducirlo correctamente.
                        </p>

                        <hr style="
                            border: none;
                            border-top: 1px solid #eeeeee;
                            margin: 25px 0;
                        ">

                        <p style="
                            color: #777777;
                            font-size: 13px;
                            line-height: 1.7;
                        ">
                            Si no solicitaste este cambio,
                            puedes ignorar este mensaje.
                            Tu contraseña actual seguirá siendo la misma.
                        </p>

                        <p style="
                            color: #8b5a2b;
                            font-size: 14px;
                            font-weight: bold;
                            margin-top: 25px;
                        ">
                            Equipo Panify
                        </p>

                    </td>
                </tr>

                <!-- PIE DE PÁGINA -->
                <tr>
                    <td align="center" style="
                        background-color: #f5f1eb;
                        padding: 22px;
                    ">

                        <p style="
                            color: #8b5a2b;
                            font-size: 13px;
                            font-weight: bold;
                            margin: 0 0 8px;
                        ">
                            PANIFY - DISTRIBUCIONES ORO PAN
                        </p>

                        <p style="
                            color: #888888;
                            font-size: 11px;
                            margin: 0;
                            line-height: 1.6;
                        ">
                            Mensaje automático de seguridad.<br>
                            Por favor, no respondas a este correo.
                        </p>

                        <p style="
                            color: #aaaaaa;
                            font-size: 10px;
                            margin-top: 15px;
                        ">
                            © 2026 Panify. Todos los derechos reservados.
                        </p>

                    </td>
                </tr>

            </table>

        </td>
    </tr>

</table>

</body>
</html>
"""

    # Enviar correo
    try:
        enviar_correo(
            destinatario=usuario.correo,
            asunto="Restablece tu contraseña | Panify",
            mensaje_texto=mensaje_texto,
            mensaje_html=mensaje_html
        )

    except Exception:
        logger.exception(
            "No fue posible enviar el código de recuperación."
        )

        registro.usado = True
        db.commit()

        return "error_envio"

    return "enviado"


def _validar_codigo_restablecimiento(
    db: Session, correo: str, codigo: str
) -> tuple[Usuario, CodigoRestablecimiento]:
    correo = str(correo).strip().lower()

    usuario = db.scalar(
        select(Usuario).where(
            func.lower(Usuario.correo) == correo
        )
    )

    if usuario is None:
        raise ValueError(
            "El código es incorrecto o ha vencido."
        )

    registro = db.scalar(
        select(CodigoRestablecimiento)
        .where(
            CodigoRestablecimiento.usuario_idUsuario == usuario.idUsuario,
            CodigoRestablecimiento.usado.is_(False)
        )
        .order_by(CodigoRestablecimiento.creado_en.desc())
        .limit(1)
        .with_for_update()
    )

    if registro is None:
        raise ValueError(
            "El código es incorrecto o ha vencido."
        )

    ahora = obtener_fecha_actual()

    if ahora >= registro.vence_en:
        registro.usado = True
        db.commit()

        raise ValueError(
            "El código ha vencido. Solicita uno nuevo."
        )

    if registro.intentos >= MAX_INTENTOS:
        registro.usado = True
        db.commit()

        raise ValueError(
            "Has superado el límite de intentos."
        )

    hash_recibido = generar_hash_codigo(
        usuario.idUsuario,
        codigo
    )

    if not hmac.compare_digest(
        hash_recibido,
        registro.codigo_hash
    ):

        registro.intentos += 1

        if registro.intentos >= MAX_INTENTOS:
            registro.usado = True

        db.commit()

        raise ValueError(
            "El código es incorrecto o ha vencido."
        )

    return usuario, registro


def verificar_codigo_restablecimiento(
    db: Session,
    correo: str,
    codigo: str,
) -> None:
    """Valida un código sin consumirlo para permitir el paso de cambio de clave."""
    _validar_codigo_restablecimiento(db, correo, codigo)


def restablecer_contrasena(
    db: Session,
    correo: str,
    codigo: str,
    nueva_contrasena: str
) -> None:
    """Valida el código y cambia la contraseña del usuario."""
    usuario, registro = _validar_codigo_restablecimiento(db, correo, codigo)

    # Actualizar contraseña
    usuario.contrasena = hash_password(nueva_contrasena)

    registro.usado = True

    db.execute(
        update(CodigoRestablecimiento)
        .where(
            CodigoRestablecimiento.usuario_idUsuario == usuario.idUsuario,
            CodigoRestablecimiento.idCodigo != registro.idCodigo,
            CodigoRestablecimiento.usado.is_(False)
        )
        .values(usado=True)
    )

    db.commit()
