import hashlib
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.api.v1.uploads import router
from app.core.config import settings


def _client_for_user(user):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_gestor_can_request_signature_for_product_folder(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "gwqq7h39")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "public-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "private-secret")
    monkeypatch.setattr(
        settings, "CLOUDINARY_UPLOAD_PRESET", "panify-productos"
    )
    usuario = SimpleNamespace(rol=SimpleNamespace(nombre="Administrador"))

    with _client_for_user(usuario) as client:
        response = client.post("/api/v1/uploads/cloudinary-signature")

    assert response.status_code == 200
    data = response.json()
    params = {
        "folder": "panify/productos",
        "timestamp": data["timestamp"],
        "upload_preset": "panify-productos",
    }
    signed_params = "&".join(
        f"{key}={value}" for key, value in sorted(params.items())
    )
    expected_signature = hashlib.sha1(
        f"{signed_params}private-secret".encode("utf-8")
    ).hexdigest()

    assert data["cloudName"] == "gwqq7h39"
    assert data["apiKey"] == "public-key"
    assert data["folder"] == "panify/productos"
    assert data["uploadPreset"] == "panify-productos"
    assert data["signature"] == expected_signature
    assert "apiSecret" not in data


def test_client_cannot_request_cloudinary_signature(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "gwqq7h39")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "public-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "private-secret")
    monkeypatch.setattr(
        settings, "CLOUDINARY_UPLOAD_PRESET", "panify-productos"
    )
    usuario = SimpleNamespace(rol=SimpleNamespace(nombre="Cliente"))

    with _client_for_user(usuario) as client:
        response = client.post("/api/v1/uploads/cloudinary-signature")

    assert response.status_code == 403


def test_authenticated_user_can_request_signature_for_own_profile_folder(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "gwqq7h39")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "public-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "private-secret")
    monkeypatch.setattr(settings, "CLOUDINARY_UPLOAD_PRESET", None)
    usuario = SimpleNamespace(
        idUsuario=42,
        rol=SimpleNamespace(nombre="Cliente"),
    )

    with _client_for_user(usuario) as client:
        response = client.post(
            "/api/v1/uploads/cloudinary-signature/profile"
        )

    assert response.status_code == 200
    data = response.json()
    params = {
        "folder": "panify/perfiles/42",
        "timestamp": data["timestamp"],
    }
    signed_params = "&".join(
        f"{key}={value}" for key, value in sorted(params.items())
    )
    expected_signature = hashlib.sha1(
        f"{signed_params}private-secret".encode("utf-8")
    ).hexdigest()

    assert data["folder"] == "panify/perfiles/42"
    assert data["signature"] == expected_signature
    assert data["uploadPreset"] is None
    assert "apiSecret" not in data


def test_profile_signature_requires_authentication():
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/uploads/cloudinary-signature/profile"
        )

    assert response.status_code == 401


def test_signature_endpoint_reports_missing_cloudinary_configuration(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "gwqq7h39")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "public-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", None)
    monkeypatch.setattr(
        settings, "CLOUDINARY_UPLOAD_PRESET", "panify-productos"
    )
    usuario = SimpleNamespace(rol=SimpleNamespace(nombre="Panadero"))

    with _client_for_user(usuario) as client:
        response = client.post("/api/v1/uploads/cloudinary-signature")

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "La carga de imágenes no está configurada en el servidor."
    )
