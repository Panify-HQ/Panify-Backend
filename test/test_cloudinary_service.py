import hashlib
import json
from urllib.parse import parse_qs

import pytest

from app.core.config import settings
from app.services import cloudinary_service
from app.services.cloudinary_service import CloudinaryError


def test_profile_public_id_is_limited_to_the_users_cloudinary_folder(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "demo")

    public_id = cloudinary_service._profile_public_id(
        "https://res.cloudinary.com/demo/image/upload/v123/panify/perfiles/42/avatar.jpg",
        42,
    )
    another_users_photo = cloudinary_service._profile_public_id(
        "https://res.cloudinary.com/demo/image/upload/v123/panify/perfiles/43/avatar.jpg",
        42,
    )

    assert public_id == "panify/perfiles/42/avatar"
    assert another_users_photo is None


def test_delete_profile_photo_asset_signs_cloudinary_destroy_request(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "demo")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "public-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "private-secret")
    monkeypatch.setattr(cloudinary_service.time, "time", lambda: 1700000000)

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return json.dumps({"result": "ok"}).encode("utf-8")

    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return Response()

    monkeypatch.setattr(cloudinary_service, "urlopen", fake_urlopen)

    cloudinary_service.delete_profile_photo_asset(
        "https://res.cloudinary.com/demo/image/upload/v123/panify/perfiles/42/avatar.png",
        42,
    )

    request, timeout = requests[0]
    fields = parse_qs(request.data.decode("utf-8"))
    signature = hashlib.sha1(
        b"public_id=panify/perfiles/42/avatar&timestamp=1700000000private-secret"
    ).hexdigest()
    assert request.full_url == (
        "https://api.cloudinary.com/v1_1/demo/image/destroy"
    )
    assert fields == {
        "public_id": ["panify/perfiles/42/avatar"],
        "timestamp": ["1700000000"],
        "api_key": ["public-key"],
        "signature": [signature],
    }
    assert timeout == 10


def test_delete_profile_photo_asset_surfaces_cloudinary_failures(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "demo")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", None)
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", None)

    with pytest.raises(CloudinaryError, match="no está configurada"):
        cloudinary_service.delete_profile_photo_asset(
            "https://res.cloudinary.com/demo/image/upload/panify/perfiles/42/avatar.jpg",
            42,
        )
