import hashlib
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

from app.core.config import settings


class CloudinaryError(Exception):
    pass


class ProfilePhotoCleanupError(CloudinaryError):
    pass


def _profile_public_id(photo_url: str, user_id: int) -> str | None:
    parsed_url = urlsplit(photo_url)
    if parsed_url.scheme != "https" or parsed_url.hostname != "res.cloudinary.com":
        return None

    cloud_name = settings.CLOUDINARY_CLOUD_NAME
    path_parts = [unquote(part) for part in parsed_url.path.split("/") if part]
    if (
        len(path_parts) < 7
        or path_parts[1:3] != ["image", "upload"]
        or (cloud_name is not None and path_parts[0] != cloud_name)
    ):
        return None

    profile_folder = ["panify", "perfiles", str(user_id)]
    folder_start = next(
        (
            index
            for index in range(3, len(path_parts) - len(profile_folder) + 1)
            if path_parts[index : index + len(profile_folder)] == profile_folder
        ),
        None,
    )
    if folder_start is None:
        return None

    public_id_parts = path_parts[folder_start:]
    if len(public_id_parts) <= len(profile_folder):
        return None

    filename = public_id_parts[-1]
    extension = filename.rpartition(".")[2].lower()
    if extension in {"jpg", "jpeg", "png", "webp"}:
        public_id_parts[-1] = filename[: -(len(extension) + 1)]

    public_id = "/".join(public_id_parts)
    return public_id or None


def delete_profile_photo_asset(photo_url: str, user_id: int) -> None:
    public_id = _profile_public_id(photo_url, user_id)
    if public_id is None:
        return

    cloud_name = settings.CLOUDINARY_CLOUD_NAME
    api_key = settings.CLOUDINARY_API_KEY
    api_secret = settings.CLOUDINARY_API_SECRET
    if not all((cloud_name, api_key, api_secret)):
        raise CloudinaryError(
            "La eliminación de fotos no está configurada en el servidor."
        )

    timestamp = int(time.time())
    params = {"public_id": public_id, "timestamp": timestamp}
    signed_params = "&".join(
        f"{key}={value}" for key, value in sorted(params.items())
    )
    signature = hashlib.sha1(
        f"{signed_params}{api_secret}".encode("utf-8")
    ).hexdigest()
    request_data = urlencode(
        {
            **params,
            "api_key": api_key,
            "signature": signature,
        }
    ).encode("utf-8")
    request = Request(
        f"https://api.cloudinary.com/v1_1/{cloud_name}/image/destroy",
        data=request_data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, OSError, json.JSONDecodeError) as error:
        raise CloudinaryError(
            "Cloudinary no pudo eliminar la foto de perfil anterior."
        ) from error

    if not isinstance(result, dict) or result.get("result") not in ("ok", "not found"):
        raise CloudinaryError(
            "Cloudinary no pudo eliminar la foto de perfil anterior."
        )
