import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from fastapi import HTTPException
from google.auth.exceptions import DefaultCredentialsError
from google.genai import errors

from app.user import gemini_service


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.closed = False
        self.interactions = SimpleNamespace(
            create=Mock(side_effect=self.create_interaction),
        )
        self.models = SimpleNamespace(
            get=Mock(return_value=SimpleNamespace(name=gemini_service.GEMINI_MODEL)),
            generate_content=Mock(return_value=response),
        )

    def create_interaction(self, **_kwargs):
        if self.error:
            raise self.error
        return self.response

    def close(self):
        self.closed = True


class GeminiServiceTests(unittest.TestCase):
    def test_generate_content_uses_configured_model_and_closes_client(self):
        client = FakeClient(response=SimpleNamespace(output_text="Grounded answer."))
        create = client.interactions.create
        with (
            patch.object(gemini_service, "_client", return_value=client),
            patch.object(
                gemini_service,
                "GEMINI_API_PROVIDER",
                "developer",
            ),
        ):
            answer = asyncio.run(
                gemini_service.generate_gemini_text(
                    "System instructions.",
                    "User prompt with retrieved sources.",
                )
            )

        self.assertEqual(answer, "Grounded answer.")
        self.assertEqual(create.call_args.kwargs["model"], gemini_service.GEMINI_MODEL)
        self.assertEqual(create.call_args.kwargs["input"], "User prompt with retrieved sources.")
        self.assertEqual(
            create.call_args.kwargs["generation_config"]["thinking_level"],
            "minimal",
        )
        self.assertEqual(
            create.call_args.kwargs["generation_config"],
            {
                "thinking_level": "minimal",
                "max_output_tokens": 1024,
            },
        )
        self.assertFalse(create.call_args.kwargs["store"])
        self.assertEqual(
            create.call_args.kwargs["timeout"],
            gemini_service.GEMINI_REQUEST_TIMEOUT_SECONDS,
        )
        self.assertTrue(client.closed)

    def test_missing_api_key_returns_configuration_error(self):
        with (
            patch.object(gemini_service, "GEMINI_API_KEY", ""),
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "developer"),
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    gemini_service.generate_gemini_text("system", "prompt")
                )

        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("GEMINI_API_KEY", error.exception.detail)

    def test_empty_model_response_is_not_reported_as_success(self):
        client = FakeClient(response=SimpleNamespace(output_text=None))
        with (
            patch.object(gemini_service, "_client", return_value=client),
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "developer"),
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    gemini_service.generate_gemini_text("system", "prompt")
                )

        self.assertEqual(error.exception.status_code, 502)
        self.assertTrue(client.closed)

    def test_api_errors_are_mapped_to_user_safe_messages(self):
        cases = (
            (400, "API key not valid", 503, "rejected the API key"),
            (401, "secret provider detail", 503, "rejected the API key"),
            (404, "secret provider detail", 503, "model is unavailable"),
            (429, "secret provider detail", 429, "quota or rate limit"),
            (
                400,
                "User location is not supported for the API use.",
                503,
                "not available from this backend location",
            ),
            (400, "secret provider detail", 502, "could not process this request"),
        )
        for api_code, message, expected_status, expected_message in cases:
            with self.subTest(api_code=api_code):
                client = FakeClient(
                    error=errors.APIError(
                        api_code,
                        {"error": {"message": message}},
                    )
                )
                with (
                    patch.object(gemini_service, "_client", return_value=client),
                    patch.object(gemini_service, "GEMINI_API_PROVIDER", "developer"),
                ):
                    with self.assertRaises(HTTPException) as error:
                        asyncio.run(
                            gemini_service.generate_gemini_text("system", "prompt")
                        )

                self.assertEqual(error.exception.status_code, expected_status)
                self.assertIn(expected_message, error.exception.detail)
                self.assertNotIn("provider detail", error.exception.detail)
                self.assertTrue(client.closed)

    def test_network_and_timeout_errors_are_handled(self):
        cases = (
            (httpx.ConnectError("private connection detail"), 503),
            (httpx.ReadTimeout("private timeout detail"), 504),
            (TimeoutError("private deadline detail"), 504),
        )
        for exception, expected_status in cases:
            with self.subTest(expected_status=expected_status):
                client = FakeClient(error=exception)
                with (
                    patch.object(gemini_service, "_client", return_value=client),
                    patch.object(gemini_service, "GEMINI_API_PROVIDER", "developer"),
                ):
                    with self.assertRaises(HTTPException) as error:
                        asyncio.run(
                            gemini_service.generate_gemini_text("system", "prompt")
                        )

                self.assertEqual(error.exception.status_code, expected_status)
                self.assertNotIn(str(exception), error.exception.detail)
                self.assertTrue(client.closed)

    def test_interaction_timeout_is_enforced_by_the_async_service(self):
        async def unfinished_thread(_function, *_args):
            await asyncio.sleep(1)

        with (
            patch.object(gemini_service, "GEMINI_REQUEST_TIMEOUT_SECONDS", 0.01),
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "developer"),
            patch.object(
                gemini_service.asyncio,
                "to_thread",
                side_effect=unfinished_thread,
            ),
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    gemini_service.generate_gemini_text("system", "prompt")
                )

        self.assertEqual(error.exception.status_code, 504)

    def test_agent_platform_generate_content_uses_regional_sdk_request(self):
        client = FakeClient(response=SimpleNamespace(text="Agent Platform answer."))
        with (
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "agent_platform"),
            patch.object(gemini_service, "_client", return_value=client),
        ):
            answer = asyncio.run(
                gemini_service.generate_gemini_text(
                    "System instructions.",
                    "User prompt.",
                    max_output_tokens=350,
                )
            )

        self.assertEqual(answer, "Agent Platform answer.")
        request = client.models.generate_content.call_args.kwargs
        self.assertEqual(request["model"], gemini_service.GEMINI_MODEL)
        self.assertEqual(request["contents"], "User prompt.")
        config = request["config"].model_dump(exclude_none=True, by_alias=True)
        self.assertEqual(config["systemInstruction"], "System instructions.")
        self.assertEqual(config["maxOutputTokens"], 350)
        self.assertEqual(
            config["thinkingConfig"]["thinkingLevel"],
            "MINIMAL",
        )
        self.assertTrue(client.closed)

    def test_agent_platform_client_requires_project_and_location(self):
        cases = (
            ("", "asia-south1", "GOOGLE_CLOUD_PROJECT"),
            ("project-id", "", "GOOGLE_CLOUD_LOCATION"),
        )
        for project, location, setting in cases:
            with self.subTest(setting=setting):
                with (
                    patch.object(gemini_service, "GEMINI_API_KEY", "test-key"),
                    patch.object(
                        gemini_service,
                        "GEMINI_API_PROVIDER",
                        "agent_platform",
                    ),
                    patch.object(gemini_service, "GOOGLE_CLOUD_PROJECT", project),
                    patch.object(gemini_service, "GOOGLE_CLOUD_LOCATION", location),
                ):
                    with self.assertRaises(HTTPException) as error:
                        gemini_service._client()

                self.assertEqual(error.exception.status_code, 503)
                self.assertIn(setting, error.exception.detail)

    def test_agent_platform_client_uses_application_default_credentials(self):
        with (
            patch.object(gemini_service, "GEMINI_API_KEY", ""),
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "agent_platform"),
            patch.object(gemini_service, "GOOGLE_CLOUD_PROJECT", "project-id"),
            patch.object(gemini_service, "GOOGLE_CLOUD_LOCATION", "asia-south1"),
            patch.object(gemini_service.genai, "Client") as create_client,
        ):
            gemini_service._client()

        kwargs = create_client.call_args.kwargs
        self.assertTrue(kwargs["enterprise"])
        self.assertEqual(kwargs["project"], "project-id")
        self.assertEqual(kwargs["location"], "asia-south1")
        self.assertEqual(kwargs["http_options"].api_version, "v1")
        self.assertNotIn("api_key", kwargs)

    def test_health_checks_model_access_without_generating_content(self):
        client = FakeClient()
        with (
            patch.object(gemini_service, "GEMINI_API_KEY", "test-key"),
            patch.object(
                gemini_service,
                "_client",
                return_value=client,
            ) as create_client,
        ):
            health = asyncio.run(gemini_service.check_gemini_health())

        self.assertEqual(health["status"], "healthy")
        self.assertTrue(health["model_available"])
        create_client.assert_called_once_with(
            timeout_ms=gemini_service.GEMINI_HEALTH_TIMEOUT_MS
        )
        client.models.get.assert_called_once_with(model=gemini_service.GEMINI_MODEL)
        self.assertTrue(client.closed)

    def test_health_error_logs_redact_api_key(self):
        client = FakeClient(
            error=errors.APIError(
                400,
                {"error": {"message": "Provider rejected test-key"}},
            )
        )
        client.models.get.side_effect = client.error
        with (
            patch.object(gemini_service, "GEMINI_API_KEY", "test-key"),
            patch.object(gemini_service, "_client", return_value=client),
            self.assertLogs(gemini_service.logger, level="WARNING") as captured,
        ):
            with self.assertRaises(HTTPException):
                gemini_service._check_model_access()

        self.assertIn("Provider rejected [REDACTED]", "\n".join(captured.output))
        self.assertNotIn("test-key", "\n".join(captured.output))
        self.assertTrue(client.closed)

    def test_health_reports_timeouts_without_exposing_provider_details(self):
        with (
            patch.object(gemini_service, "GEMINI_API_KEY", "test-key"),
            patch.object(
                gemini_service,
                "_check_model_access",
                side_effect=TimeoutError("private timeout detail"),
            ),
        ):
            health = asyncio.run(gemini_service.check_gemini_health())

        self.assertEqual(health["status"], "unavailable")
        self.assertFalse(health["model_available"])
        self.assertIn("timed out", health["message"])
        self.assertNotIn("private timeout detail", health["message"])

    def test_health_rejects_missing_api_key(self):
        with (
            patch.object(gemini_service, "GEMINI_API_KEY", ""),
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "developer"),
        ):
            health = asyncio.run(gemini_service.check_gemini_health())

        self.assertEqual(health["status"], "unavailable")
        self.assertFalse(health["model_available"])
        self.assertIn("GEMINI_API_KEY", health["message"])

    def test_agent_platform_health_reports_missing_application_credentials(self):
        with (
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "agent_platform"),
            patch.object(gemini_service, "GEMINI_API_KEY", ""),
            patch.object(
                gemini_service,
                "_check_model_access",
                side_effect=DefaultCredentialsError("private credential detail"),
            ),
        ):
            health = asyncio.run(gemini_service.check_gemini_health())

        self.assertEqual(health["status"], "unavailable")
        self.assertFalse(health["model_available"])
        self.assertIn("Application Default Credentials", health["message"])
        self.assertNotIn("private credential detail", health["message"])

    def test_agent_platform_request_reports_missing_application_credentials(self):
        with (
            patch.object(gemini_service, "GEMINI_API_PROVIDER", "agent_platform"),
            patch.object(
                gemini_service,
                "_generate_content",
                side_effect=DefaultCredentialsError("private credential detail"),
            ),
        ):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(
                    gemini_service.generate_gemini_text("system", "prompt")
                )

        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("Application Default Credentials", error.exception.detail)
        self.assertNotIn("private credential detail", error.exception.detail)

    def test_agent_platform_auth_errors_do_not_refer_to_api_keys(self):
        with patch.object(gemini_service, "GEMINI_API_PROVIDER", "agent_platform"):
            error = gemini_service._api_error_to_http_exception(
                errors.APIError(403, {"error": {"message": "permission denied"}})
            )

        self.assertEqual(error.status_code, 503)
        self.assertIn("Application Default Credentials", error.detail)
        self.assertIn("IAM permissions", error.detail)


if __name__ == "__main__":
    unittest.main()
