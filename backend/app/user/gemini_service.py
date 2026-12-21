import asyncio
import logging
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException
from google import genai
from google.auth import identity_pool
from google.auth.exceptions import DefaultCredentialsError, RefreshError
from google.genai import errors, types

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_API_PROVIDER = os.getenv("GEMINI_API_PROVIDER", "developer").strip().casefold()
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT", "").strip()
GOOGLE_CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION", "").strip()
GOOGLE_WORKLOAD_IDENTITY_PROVIDER = os.getenv(
    "GOOGLE_WORKLOAD_IDENTITY_PROVIDER",
    "//iam.googleapis.com/projects/893919416599/locations/global/"
    "workloadIdentityPools/nyayamarga-azure-pool/providers/"
    "nyayamarga-azure-provider",
).strip()
AZURE_WIF_RESOURCE = os.getenv(
    "AZURE_WIF_RESOURCE",
    "api://fd2ca099-fb69-4da9-bed3-889b9f79974d",
).strip()
IDENTITY_ENDPOINT = os.getenv("IDENTITY_ENDPOINT", "").strip()
IDENTITY_HEADER = os.getenv("IDENTITY_HEADER", "").strip()
GEMINI_HTTP_TIMEOUT_MS = 120_000
GEMINI_REQUEST_TIMEOUT_SECONDS = 120
GEMINI_HEALTH_TIMEOUT_MS = 10_000


def _workload_identity_credentials() -> identity_pool.Credentials:
    azure_wif_client_id = os.getenv("AZURE_WIF_CLIENT_ID", "").strip()
    required_settings = {
        "GOOGLE_WORKLOAD_IDENTITY_PROVIDER": GOOGLE_WORKLOAD_IDENTITY_PROVIDER,
        "AZURE_WIF_RESOURCE": AZURE_WIF_RESOURCE,
        "IDENTITY_ENDPOINT": IDENTITY_ENDPOINT,
        "IDENTITY_HEADER": IDENTITY_HEADER,
        "AZURE_WIF_CLIENT_ID": azure_wif_client_id,
    }
    missing_settings = [
        setting for setting, value in required_settings.items() if not value
    ]
    if missing_settings:
        raise DefaultCredentialsError(
            "Missing workload identity settings: "
            + ", ".join(missing_settings)
        )

    endpoint = urlsplit(IDENTITY_ENDPOINT)
    if endpoint.scheme not in {"http", "https"} or not endpoint.netloc:
        raise DefaultCredentialsError(
            "IDENTITY_ENDPOINT must be an HTTP(S) URL supplied by Azure Container Apps."
        )

    query = [
        (key, value)
        for key, value in parse_qsl(endpoint.query, keep_blank_values=True)
        if key.casefold() not in {"api-version", "resource", "client_id"}
    ]
    query.extend(
        (
            ("api-version", "2019-08-01"),
            ("resource", AZURE_WIF_RESOURCE),
            ("client_id", azure_wif_client_id),
        )
    )
    identity_url = urlunsplit(
        (
            endpoint.scheme,
            endpoint.netloc,
            endpoint.path,
            urlencode(query),
            endpoint.fragment,
        )
    )
    credential_config = {
        "type": "external_account",
        "audience": GOOGLE_WORKLOAD_IDENTITY_PROVIDER,
        "subject_token_type": "urn:ietf:params:oauth:token-type:jwt",
        "token_url": "https://sts.googleapis.com/v1/token",
        "credential_source": {
            "url": identity_url,
            "headers": {"X-IDENTITY-HEADER": IDENTITY_HEADER},
            "format": {
                "type": "json",
                "subject_token_field_name": "access_token",
            },
        },
    }
    return identity_pool.Credentials.from_info(
        credential_config,
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )


def _client(*, timeout_ms: int = GEMINI_HTTP_TIMEOUT_MS) -> genai.Client:
    if not GEMINI_MODEL:
        raise HTTPException(
            status_code=503,
            detail="Gemini is not configured. Set GEMINI_MODEL in the backend environment.",
        )
    if GEMINI_API_PROVIDER not in {"developer", "agent_platform"}:
        raise HTTPException(
            status_code=503,
            detail=(
                "Gemini is not configured. Set GEMINI_API_PROVIDER to "
                "'developer' or 'agent_platform'."
            ),
        )
    if GEMINI_API_PROVIDER == "developer" and not GEMINI_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Gemini is not configured. Set GEMINI_API_KEY in the backend environment.",
        )
    if GEMINI_API_PROVIDER == "agent_platform":
        if not GOOGLE_CLOUD_PROJECT:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Gemini Agent Platform is not configured. "
                    "Set GOOGLE_CLOUD_PROJECT."
                ),
            )
        if not GOOGLE_CLOUD_LOCATION:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Gemini Agent Platform is not configured. "
                    "Set GOOGLE_CLOUD_LOCATION."
                ),
            )

    http_options = types.HttpOptions(
        api_version=(
            "v1" if GEMINI_API_PROVIDER == "agent_platform" else None
        ),
        timeout=timeout_ms,
        retry_options=types.HttpRetryOptions(
            attempts=1,
            initial_delay=0.5,
            max_delay=2.0,
        ),
    )
    if GEMINI_API_PROVIDER == "agent_platform":
        return genai.Client(
            enterprise=True,
            project=GOOGLE_CLOUD_PROJECT,
            location=GOOGLE_CLOUD_LOCATION,
            credentials=_workload_identity_credentials(),
            http_options=http_options,
        )
    return genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=http_options,
    )


def _api_error_to_http_exception(exc: errors.APIError) -> HTTPException:
    message = _sanitize_api_error_message(exc.message)
    logger.warning(
        "Gemini API request failed with HTTP status %s: %s",
        exc.code,
        message,
    )
    if (
        exc.code == 400
        and "user location is not supported" in (exc.message or "").casefold()
    ):
        return HTTPException(
            status_code=503,
            detail=(
                "Gemini API is not available from this backend location. "
                "Use a Google-supported location or an eligible "
                "Gemini Enterprise Agent Platform endpoint."
            ),
        )
    if (
        exc.code == 400
        and "api key" in (exc.message or "").casefold()
    ):
        return HTTPException(
            status_code=503,
            detail="Gemini rejected the API key. Check GEMINI_API_KEY and project access.",
        )
    if exc.code in (401, 403):
        if GEMINI_API_PROVIDER == "agent_platform":
            return HTTPException(
                status_code=503,
                detail=(
                    "Gemini Agent Platform rejected Google Cloud credentials "
                    "or project access. Check Application Default Credentials, "
                    "IAM permissions, and model access."
                ),
            )
        return HTTPException(
            status_code=503,
            detail="Gemini rejected the API key or the key lacks access. Check GEMINI_API_KEY and project access.",
        )
    if exc.code == 404:
        return HTTPException(
            status_code=503,
            detail="The configured Gemini model is unavailable to this API. Check GEMINI_MODEL and model access.",
        )
    if exc.code == 429:
        return HTTPException(
            status_code=429,
            detail="Gemini API quota or rate limit was reached. Please try again later.",
        )
    if exc.code in (408, 504):
        return HTTPException(
            status_code=504,
            detail="Gemini did not respond in time. Please try again.",
        )
    if exc.code >= 500:
        return HTTPException(
            status_code=503,
            detail="Gemini is temporarily unavailable. Please try again later.",
        )
    return HTTPException(
        status_code=502,
        detail="Gemini could not process this request. Please try again.",
    )


def _generate_content(
    system_instruction: str,
    prompt: str,
    max_output_tokens: int,
) -> str:
    client = _client()
    try:
        if GEMINI_API_PROVIDER == "agent_platform":
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    max_output_tokens=max_output_tokens,
                    thinking_config=types.ThinkingConfig(
                        thinking_level="minimal"
                    ),
                ),
            )
            answer = response.text
        else:
            interaction = client.interactions.create(
                model=GEMINI_MODEL,
                input=prompt,
                system_instruction=system_instruction,
                generation_config={
                    "thinking_level": "minimal",
                    "max_output_tokens": max_output_tokens,
                },
                store=False,
                timeout=GEMINI_REQUEST_TIMEOUT_SECONDS,
            )
            answer = interaction.output_text
        if not isinstance(answer, str) or not answer.strip():
            logger.warning("Gemini returned an empty or non-text response.")
            raise HTTPException(
                status_code=502,
                detail="Gemini returned an unreadable or empty response.",
            )
        return answer.strip()
    finally:
        client.close()


def _sanitize_api_error_message(
    message: str | None,
    *,
    sensitive_values: tuple[str, ...] = (),
) -> str:
    sanitized = (message or "No provider message").replace("\r", " ").replace("\n", " ")
    for secret in (GEMINI_API_KEY, IDENTITY_HEADER, *sensitive_values):
        if secret:
            sanitized = sanitized.replace(secret, "[REDACTED]")

    sanitized = re.sub(
        r"""(?i)(authorization(?:\s+header)?|x-identity-header)\s*["']?\s*[:=]\s*["']?(?:bearer|basic)\s+[^"'\s,;}]+""",
        r"\1: [REDACTED]",
        sanitized,
    )
    sanitized = re.sub(
        r"""(?i)(authorization(?:\s+header)?|x-identity-header)\s*["']?\s*[:=]\s*(?:"[^"]*"|'[^']*'|[^,;}]+)""",
        r"\1: [REDACTED]",
        sanitized,
    )
    sanitized = re.sub(
        r"""(?i)\b([a-z_-]*token)\b(["']?\s*[:=]\s*["']?)[^"'\s,;}]+""",
        r"\1\2[REDACTED]",
        sanitized,
    )
    sanitized = re.sub(
        r"""(?i)\b(credentials?|private[_ -]?key|client[_ -]?secret)\b(["']?\s*[:=]\s*["']?)[^"'\s,;}]+""",
        r"\1\2[REDACTED]",
        sanitized,
    )
    sanitized = re.sub(
        r"\b(?:eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|ya29\.[A-Za-z0-9._~-]+)\b",
        "[REDACTED]",
        sanitized,
    )
    return sanitized[:500]


async def generate_gemini_text(
    system_instruction: str,
    prompt: str,
    *,
    max_output_tokens: int = 1024,
) -> str:
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(
                _generate_content,
                system_instruction,
                prompt,
                max_output_tokens,
            ),
            timeout=GEMINI_REQUEST_TIMEOUT_SECONDS,
        )
    except HTTPException:
        raise
    except DefaultCredentialsError as exc:
        logger.warning(
            "Google Cloud Application Default Credentials are unavailable."
        )
        raise HTTPException(
            status_code=503,
            detail=(
                "Gemini Agent Platform credentials are unavailable. Configure "
                "Application Default Credentials for the backend."
            ),
        ) from exc
    except RefreshError as exc:
        logger.warning("Google Cloud workload identity credentials could not refresh.")
        raise HTTPException(
            status_code=503,
            detail=(
                "Gemini Agent Platform credentials could not be refreshed. Check "
                "Azure managed identity, Google Workload Identity Federation, "
                "and project IAM configuration."
            ),
        ) from exc
    except errors.APIError as exc:
        raise _api_error_to_http_exception(exc) from exc
    except httpx.TimeoutException as exc:
        logger.warning("Gemini request timed out.")
        raise HTTPException(
            status_code=504,
            detail="Gemini did not respond in time. Please try again.",
        ) from exc
    except (TimeoutError, errors.ContinuationInterruptedError) as exc:
        logger.warning("Gemini request exceeded its time budget.")
        raise HTTPException(
            status_code=504,
            detail="Gemini did not respond in time. Please try again.",
        ) from exc
    except httpx.RequestError as exc:
        logger.warning("Gemini could not be reached (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="Cannot connect to Gemini. Check the backend network connection and try again.",
        ) from exc
    except (TypeError, ValueError) as exc:
        logger.warning("Gemini returned an invalid response (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Gemini returned an unreadable response. Please try again.",
        ) from exc


async def check_gemini_health() -> dict[str, str | bool]:
    if GEMINI_API_PROVIDER == "developer" and not GEMINI_API_KEY:
        return {
            "status": "unavailable",
            "model": GEMINI_MODEL,
            "model_available": False,
            "message": "Gemini API key is not configured. Set GEMINI_API_KEY.",
        }
    if not GEMINI_MODEL:
        return {
            "status": "unavailable",
            "model": "",
            "model_available": False,
            "message": "Gemini model is not configured. Set GEMINI_MODEL.",
        }

    try:
        await asyncio.wait_for(
            asyncio.to_thread(_check_model_access),
            timeout=GEMINI_HEALTH_TIMEOUT_MS / 1000,
        )
    except HTTPException as exc:
        return {
            "status": "unavailable",
            "model": GEMINI_MODEL,
            "model_available": False,
            "message": str(exc.detail),
        }
    except DefaultCredentialsError:
        return {
            "status": "unavailable",
            "model": GEMINI_MODEL,
            "model_available": False,
            "message": (
                "Google Cloud Application Default Credentials are not "
                "configured for Gemini Agent Platform."
            ),
        }
    except RefreshError:
        return {
            "status": "unavailable",
            "model": GEMINI_MODEL,
            "model_available": False,
            "message": (
                "Google Cloud workload identity credentials could not be "
                "refreshed for Gemini Agent Platform."
            ),
        }
    except (TimeoutError, errors.ContinuationInterruptedError, httpx.TimeoutException):
        return {
            "status": "unavailable",
            "model": GEMINI_MODEL,
            "model_available": False,
            "message": "Gemini health check timed out. Please try again.",
        }

    return {
        "status": "healthy",
        "model": GEMINI_MODEL,
        "model_available": True,
        "message": "Gemini API is reachable and the configured model is available.",
    }


def _check_model_access() -> None:
    client = _client(timeout_ms=GEMINI_HEALTH_TIMEOUT_MS)
    try:
        client.models.get(model=GEMINI_MODEL)
    except errors.APIError as exc:
        message = _sanitize_api_error_message(exc.message)
        logger.warning(
            "Gemini model access check failed with HTTP status %s: %s",
            exc.code,
            message[:300],
        )
        raise _api_error_to_http_exception(exc) from exc
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail="Gemini did not respond in time during the health check.",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="Cannot connect to Gemini from the FastAPI host.",
        ) from exc
    finally:
        client.close()
