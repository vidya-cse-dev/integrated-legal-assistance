import os
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from azure.core.exceptions import ResourceNotFoundError
from azure.core.credentials import AzureSasCredential
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContentSettings, ContainerClient

PHOTO_DIR = Path(__file__).resolve().parents[3] / "private_storage" / "lawyer_photos"
ACCOUNT_URL_ENV = "LAWYER_PHOTO_STORAGE_ACCOUNT_URL"
CONTAINER_ENV = "LAWYER_PHOTO_STORAGE_CONTAINER"
SAS_TOKEN_ENV = "LAWYER_PHOTO_STORAGE_SAS_TOKEN"
AUTH_MODE_ENV = "LAWYER_PHOTO_STORAGE_AUTH"


@lru_cache(maxsize=1)
def _get_container_client() -> ContainerClient | None:
    account_url = os.getenv(ACCOUNT_URL_ENV)
    container_name = os.getenv(CONTAINER_ENV)
    sas_token = os.getenv(SAS_TOKEN_ENV)
    auth_mode = os.getenv(AUTH_MODE_ENV, "sas").strip().casefold()
    if (
        not account_url
        and not container_name
        and not sas_token
        and not os.getenv(AUTH_MODE_ENV)
    ):
        return None
    if not account_url or not container_name:
        raise RuntimeError(
            f"{ACCOUNT_URL_ENV} and {CONTAINER_ENV} must both be configured."
        )

    if auth_mode == "managed_identity":
        if sas_token:
            raise RuntimeError(
                f"Do not set {SAS_TOKEN_ENV} when {AUTH_MODE_ENV} is "
                "'managed_identity'."
            )
        credential = DefaultAzureCredential()
    elif auth_mode == "sas":
        if not sas_token:
            raise RuntimeError(
                f"{SAS_TOKEN_ENV} must be configured when {AUTH_MODE_ENV} "
                "is 'sas'."
            )
        credential = AzureSasCredential(sas_token)
    else:
        raise RuntimeError(
            f"{AUTH_MODE_ENV} must be 'managed_identity' or 'sas'."
        )

    service = BlobServiceClient(account_url=account_url, credential=credential)
    return service.get_container_client(container_name)


def save_photo(filename: str, image: bytes, content_type: str) -> None:
    container = _get_container_client()
    if container is None:
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        (PHOTO_DIR / filename).write_bytes(image)
        return

    container.get_blob_client(filename).upload_blob(
        image,
        overwrite=False,
        content_settings=ContentSettings(content_type=content_type),
    )


def get_photo_stream(filename: str) -> Path | Iterator[bytes] | None:
    container = _get_container_client()
    if container is None:
        path = PHOTO_DIR / filename
        return path if path.is_file() else None

    try:
        return container.get_blob_client(filename).download_blob().chunks()
    except ResourceNotFoundError:
        return None


def delete_photo(filename: str) -> None:
    container = _get_container_client()
    if container is None:
        (PHOTO_DIR / filename).unlink(missing_ok=True)
        return

    try:
        container.delete_blob(filename)
    except ResourceNotFoundError:
        pass
