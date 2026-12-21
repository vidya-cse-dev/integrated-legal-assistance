import os
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from azure.core.exceptions import ResourceNotFoundError
from azure.core.credentials import AzureSasCredential
from azure.storage.blob import BlobServiceClient, ContentSettings, ContainerClient

PHOTO_DIR = Path(__file__).resolve().parents[3] / "private_storage" / "lawyer_photos"
ACCOUNT_URL_ENV = "LAWYER_PHOTO_STORAGE_ACCOUNT_URL"
CONTAINER_ENV = "LAWYER_PHOTO_STORAGE_CONTAINER"
SAS_TOKEN_ENV = "LAWYER_PHOTO_STORAGE_SAS_TOKEN"


@lru_cache(maxsize=1)
def _get_container_client() -> ContainerClient | None:
    account_url = os.getenv(ACCOUNT_URL_ENV)
    container_name = os.getenv(CONTAINER_ENV)
    sas_token = os.getenv(SAS_TOKEN_ENV)
    if not account_url and not container_name and not sas_token:
        return None
    if not account_url or not container_name or not sas_token:
        raise RuntimeError(
            f"{ACCOUNT_URL_ENV}, {CONTAINER_ENV}, and {SAS_TOKEN_ENV} "
            "must all be configured."
        )

    service = BlobServiceClient(
        account_url=account_url,
        credential=AzureSasCredential(sas_token),
    )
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
