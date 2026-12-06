import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors

DEFAULT_GEMINI_MODEL = "gemini-flash-latest"
DEFAULT_MAX_ATTEMPTS = 3

_ENV_PATH = Path(__file__).resolve().parent / ".env"
_ENV_LOADED = False
_API_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]{20,}")


class GeminiError(RuntimeError):
    """Base error for Gemini configuration, quota, model, and service failures."""

    status_code: int = 502

    def __init__(self, user_message: str, status_code: int | None = None):
        if status_code is not None:
            self.status_code = status_code
        self.user_message = user_message
        super().__init__(user_message)


class GeminiConfigError(GeminiError):
    """Raised when GEMINI_API_KEY is missing or rejected."""

    status_code = 503


class GeminiQuotaError(GeminiError):
    """Raised when Gemini quota is exhausted (must not be retried)."""

    status_code = 429


class GeminiRateLimitError(GeminiError):
    """Raised when Gemini temporarily rate-limits requests."""

    status_code = 429


class GeminiModelError(GeminiError):
    """Raised when the configured Gemini model is unavailable or unsupported."""

    status_code = 502


class GeminiServiceError(GeminiError):
    """Raised on temporary upstream service, network, or unhandled API errors."""

    status_code = 503


def _load_backend_env() -> None:
    """Load backend/.env once without overriding already-set process env vars."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    if _ENV_PATH.exists():
        load_dotenv(_ENV_PATH, override=False)
    else:
        load_dotenv(override=False)
    _ENV_LOADED = True


def sanitize_error_text(text: Any) -> str:
    """Redact any API key patterns or configured secret from error text."""
    raw = str(text or "")
    secret = os.getenv("GEMINI_API_KEY", "").strip()
    if secret:
        raw = raw.replace(secret, "[REDACTED]")
    raw = _API_KEY_PATTERN.sub("[REDACTED]", raw)
    return raw


def get_model_name(env_var: str | None = None, default: str | None = None) -> str:
    """Return the configured Gemini model name without requiring an API key."""
    _load_backend_env()
    if env_var:
        override = os.getenv(env_var, "").strip()
        if override:
            return override
    global_model = os.getenv("GEMINI_MODEL", "").strip()
    if global_model:
        return global_model
    return (default or DEFAULT_GEMINI_MODEL).strip()


def get_gemini_client() -> genai.Client:
    """Create a Gemini client lazily only when an AI feature is invoked."""
    _load_backend_env()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiConfigError(
            "GEMINI_API_KEY is not configured. Add it to backend/.env to use AI features."
        )
    return genai.Client(api_key=api_key)


def _extract_error_fields(exc: Exception) -> tuple[int | None, str, str, Any]:
    """Extract (code, status, message, details) from google-genai or generic errors."""
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    message = str(getattr(exc, "message", "") or "")
    details = getattr(exc, "details", None)

    if not message:
        message = str(exc)

    return code, status, sanitize_error_text(message), details


def _serialized_details(details: Any) -> str:
    if details is None:
        return ""
    try:
        return sanitize_error_text(str(details)).lower()
    except Exception:
        return ""


def _is_quota_exhausted(message: str, details_text: str) -> bool:
    combined = f"{message.lower()} {details_text}"
    quota_markers = (
        "quotafailure",
        "quota exceeded",
        "exceeded your current quota",
        "insufficient quota",
        "quota_metric",
        "check your plan and billing",
        "free_tier",
        "per_day",
        "daily limit",
        "limit: 0",
    )
    if any(marker in combined for marker in quota_markers):
        return True
    # Treat generic "quota" mentions without explicit rate-limit phrasing as quota exhaustion.
    if "quota" in combined and "rate limit" not in combined and "per minute" not in combined:
        return True
    return False


def _is_temporary_rate_limit(message: str, details_text: str) -> bool:
    combined = f"{message.lower()} {details_text}"
    if _is_quota_exhausted(message, details_text):
        return False
    rate_markers = (
        "rate limit",
        "rate_limit",
        "too many requests",
        "requests per minute",
        "tokens per minute",
        "rpm",
        "tpm",
    )
    return any(marker in combined for marker in rate_markers)


def _is_model_not_found(message: str, details_text: str, model_name: str) -> bool:
    combined = f"{message.lower()} {details_text}"
    model_lower = (model_name or "").lower()
    if model_lower and model_lower in combined:
        return True
    model_markers = (
        "models/",
        "is not found for api version",
        "not supported for generatecontent",
        "unsupported model",
        "model not found",
        "unknown model",
    )
    return any(marker in combined for marker in model_markers)


def classify_gemini_error(
    exc: Exception,
    model_name: str = DEFAULT_GEMINI_MODEL,
) -> GeminiError:
    """Map SDK and network exceptions to clear, safe GeminiError subclasses."""
    if isinstance(exc, GeminiError):
        return exc

    code, status, message, details = _extract_error_fields(exc)
    details_text = _serialized_details(details)
    lower_msg = message.lower()

    # 1. Authentication / API key failures.
    if (
        code in (401, 403)
        or status in ("UNAUTHENTICATED", "PERMISSION_DENIED")
        or "api key" in lower_msg
        or "api_key" in lower_msg
    ):
        return GeminiConfigError(
            "Gemini authentication failed. Check that GEMINI_API_KEY in backend/.env is valid and has access."
        )

    # 2. 429 / RESOURCE_EXHAUSTED: distinguish quota exhaustion from temporary rate limits.
    if code == 429 or status == "RESOURCE_EXHAUSTED":
        if _is_temporary_rate_limit(message, details_text):
            return GeminiRateLimitError(
                "Gemini rate limit reached temporarily. Please wait a few seconds and try again."
            )
        return GeminiQuotaError(
            "Gemini API quota exhausted. Wait for your free-tier quota to reset or check Google AI Studio limits."
        )

    # 3. 404 / NOT_FOUND: inspect SDK details before blaming the model.
    if code == 404 or status == "NOT_FOUND":
        if _is_model_not_found(message, details_text, model_name):
            return GeminiModelError(
                f"Configured Gemini model '{model_name}' is unavailable or unsupported. "
                "Update GEMINI_MODEL in backend/.env or run check_models.py to inspect available models."
            )
        return GeminiServiceError(
            f"Gemini returned a not-found error (404): {message}",
            status_code=502,
        )

    # 4. 400 / INVALID_ARGUMENT.
    if code == 400 or status == "INVALID_ARGUMENT":
        if _is_model_not_found(message, details_text, model_name):
            return GeminiModelError(
                f"Configured Gemini model '{model_name}' is invalid or unsupported: {message}"
            )
        return GeminiError(
            f"Gemini rejected the request (400): {message}",
            status_code=400,
        )

    # 5. Temporary server / network failures.
    exc_name = type(exc).__name__.lower()
    if (
        isinstance(exc, errors.ServerError)
        or code in (500, 502, 503, 504)
        or status == "UNAVAILABLE"
        or any(
            term in exc_name
            for term in ("connecterror", "timeout", "connectionerror")
        )
    ):
        return GeminiServiceError(
            "Gemini service is temporarily unavailable or unreachable. Please try again shortly."
        )

    return GeminiServiceError(
        f"Gemini request failed ({type(exc).__name__}): {message}",
        status_code=502,
    )


def generate_content_with_retry(
    contents: Any,
    *,
    model_name: str | None = None,
    config: Any = None,
    client: genai.Client | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> Any:
    """
    Call Gemini generate_content with bounded retries for transient errors only.

    Quota exhaustion (429), model errors, and auth errors fail immediately without
    consuming extra attempts.
    """
    resolved_model = model_name or get_model_name()
    active_client = client if client is not None else get_gemini_client()
    attempts = max(1, min(int(max_attempts), DEFAULT_MAX_ATTEMPTS))
    rate_limit_retried = False

    for attempt in range(1, attempts + 1):
        try:
            kwargs: dict[str, Any] = {
                "model": resolved_model,
                "contents": contents,
            }
            if config is not None:
                kwargs["config"] = config
            return active_client.models.generate_content(**kwargs)

        except Exception as exc:
            classified = classify_gemini_error(exc, model_name=resolved_model)

            # Never retry quota exhaustion, auth/config, model, or 400 errors.
            if isinstance(
                classified,
                (GeminiQuotaError, GeminiConfigError, GeminiModelError),
            ) or classified.status_code == 400:
                raise classified from exc

            # Allow at most one short bounded retry for explicit temporary rate limiting.
            if isinstance(classified, GeminiRateLimitError):
                if rate_limit_retried or attempt >= attempts:
                    raise classified from exc
                rate_limit_retried = True
                time.sleep(1.5)
                continue

            # Retry only temporary upstream/network errors up to bounded attempts.
            is_retryable_service = (
                isinstance(classified, GeminiServiceError)
                and classified.status_code == 503
            )
            if not is_retryable_service or attempt >= attempts:
                raise classified from exc

            time.sleep(2 ** (attempt - 1))

    raise GeminiServiceError("Gemini request failed after retries.")
