import os
import unittest
from unittest.mock import patch

from azure.core.exceptions import ResourceNotFoundError

from app.lawyer import photo_storage


class LawyerPhotoStorageTests(unittest.TestCase):
    def setUp(self):
        photo_storage._get_container_client.cache_clear()

    def tearDown(self):
        photo_storage._get_container_client.cache_clear()

    def test_blob_photo_upload_download_and_delete(self):
        with (
            patch.dict(
                os.environ,
                {
                    photo_storage.ACCOUNT_URL_ENV: (
                        "https://photos.blob.core.windows.net"
                    ),
                    photo_storage.CONTAINER_ENV: "lawyer-photos",
                    photo_storage.AUTH_MODE_ENV: "sas",
                    photo_storage.SAS_TOKEN_ENV: "test-sas-token",
                },
            ),
            patch("app.lawyer.photo_storage.AzureSasCredential") as credential,
            patch(
                "app.lawyer.photo_storage.BlobServiceClient"
            ) as service,
        ):
            container_client = service.return_value.get_container_client.return_value
            blob_client = container_client.get_blob_client.return_value
            blob_client.download_blob.return_value.chunks.return_value = iter(
                [b"photo"]
            )

            photo_storage.save_photo("portrait.png", b"photo", "image/png")
            stream = photo_storage.get_photo_stream("portrait.png")
            self.assertEqual(list(stream), [b"photo"])
            photo_storage.delete_photo("portrait.png")

        service.assert_called_once_with(
            account_url="https://photos.blob.core.windows.net",
            credential=credential.return_value,
        )
        credential.assert_called_once_with("test-sas-token")
        container_client.get_blob_client.assert_called_with("portrait.png")
        blob_client.upload_blob.assert_called_once()
        upload = blob_client.upload_blob.call_args.kwargs
        self.assertEqual(upload["content_settings"].content_type, "image/png")
        self.assertFalse(upload["overwrite"])
        container_client.delete_blob.assert_called_once_with("portrait.png")

    def test_blob_photo_storage_requires_complete_configuration(self):
        with patch.dict(
            os.environ,
            {
                photo_storage.ACCOUNT_URL_ENV: "https://photos.blob.core.windows.net",
                photo_storage.CONTAINER_ENV: "",
                photo_storage.AUTH_MODE_ENV: "sas",
                photo_storage.SAS_TOKEN_ENV: "test-sas-token",
            },
        ):
            with self.assertRaisesRegex(RuntimeError, "must both be configured"):
                photo_storage.get_photo_stream("portrait.png")

    def test_managed_identity_blob_storage_uses_default_credential(self):
        with (
            patch.dict(
                os.environ,
                {
                    photo_storage.ACCOUNT_URL_ENV: (
                        "https://photos.blob.core.windows.net"
                    ),
                    photo_storage.CONTAINER_ENV: "lawyer-photos",
                    photo_storage.AUTH_MODE_ENV: "managed_identity",
                    photo_storage.SAS_TOKEN_ENV: "",
                },
            ),
            patch("app.lawyer.photo_storage.DefaultAzureCredential") as credential,
            patch("app.lawyer.photo_storage.BlobServiceClient") as service,
        ):
            photo_storage._get_container_client()

        credential.assert_called_once_with()
        service.assert_called_once_with(
            account_url="https://photos.blob.core.windows.net",
            credential=credential.return_value,
        )

    def test_managed_identity_rejects_a_configured_sas_token(self):
        with patch.dict(
            os.environ,
            {
                photo_storage.ACCOUNT_URL_ENV: (
                    "https://photos.blob.core.windows.net"
                ),
                photo_storage.CONTAINER_ENV: "lawyer-photos",
                photo_storage.AUTH_MODE_ENV: "managed_identity",
                photo_storage.SAS_TOKEN_ENV: "must-not-be-used",
            },
        ):
            with self.assertRaisesRegex(RuntimeError, "Do not set"):
                photo_storage.get_photo_stream("portrait.png")

    def test_missing_blob_photo_returns_none(self):
        with (
            patch.dict(
                os.environ,
                {
                    photo_storage.ACCOUNT_URL_ENV: (
                        "https://photos.blob.core.windows.net"
                    ),
                    photo_storage.CONTAINER_ENV: "lawyer-photos",
                    photo_storage.AUTH_MODE_ENV: "sas",
                    photo_storage.SAS_TOKEN_ENV: "test-sas-token",
                },
            ),
            patch("app.lawyer.photo_storage.AzureSasCredential"),
            patch(
                "app.lawyer.photo_storage.BlobServiceClient"
            ) as service,
        ):
            blob_client = (
                service.return_value.get_container_client.return_value
                .get_blob_client.return_value
            )
            blob_client.download_blob.side_effect = ResourceNotFoundError(
                "Photo does not exist."
            )
            self.assertIsNone(photo_storage.get_photo_stream("missing.png"))


if __name__ == "__main__":
    unittest.main()
