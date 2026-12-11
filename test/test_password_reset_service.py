from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services.password_reset_service import (
    generar_hash_codigo,
    obtener_fecha_actual,
    restablecer_contrasena,
    verificar_codigo_restablecimiento,
)


def make_reset_data(code="123456", attempts=0):
    user = SimpleNamespace(idUsuario=12, contrasena="old-password-hash")
    reset_code = SimpleNamespace(
        codigo_hash=generar_hash_codigo(user.idUsuario, code),
        intentos=attempts,
        usado=False,
        vence_en=obtener_fecha_actual() + timedelta(minutes=5),
        idCodigo=3,
    )
    db = Mock()
    db.scalar.side_effect = [user, reset_code]
    return db, reset_code, user


def test_verificar_codigo_valido_no_consume_el_codigo():
    db, reset_code, user = make_reset_data()

    verificar_codigo_restablecimiento(db, "ana@example.com", "123456")

    assert reset_code.usado is False
    assert reset_code.intentos == 0
    db.commit.assert_not_called()

    db.scalar.side_effect = [user, reset_code]
    restablecer_contrasena(db, "ana@example.com", "123456", "NuevaClave123!")

    assert reset_code.usado is True
    assert user.contrasena != "old-password-hash"
    db.commit.assert_called_once()


@pytest.mark.parametrize(
    ("attempts", "expected_used"),
    [(0, False), (1, False), (2, True)],
)
def test_codigo_incorrecto_incrementa_intentos_y_aplica_limite(
    attempts, expected_used
):
    db, reset_code, _ = make_reset_data(attempts=attempts)

    with pytest.raises(ValueError, match="incorrecto"):
        verificar_codigo_restablecimiento(db, "ana@example.com", "654321")

    assert reset_code.intentos == attempts + 1
    assert reset_code.usado is expected_used
    db.commit.assert_called_once()
