"""Provider-independent LLM interface, request/response types, and error hierarchy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

TModel = TypeVar("TModel", bound=BaseModel)


class LLMError(Exception):
    """Base error raised by LLM adapters and runner."""

    def __init__(self, message: str, *, code: str = "llm_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class LLMConfigError(LLMError):
    def __init__(self, message: str = "AI provider is not configured.") -> None:
        super().__init__(message, code="llm_not_configured")


class LLMTransientError(LLMError):
    """Retryable upstream error (e.g., 5xx or temporary network glitch)."""

    def __init__(self, message: str = "Temporary AI provider error.") -> None:
        super().__init__(message, code="llm_transient_error")


class LLMTimeoutError(LLMTransientError):
    def __init__(self, message: str = "AI provider request timed out.") -> None:
        super().__init__(message)
        self.code = "llm_timeout"


class LLMRateLimitError(LLMTransientError):
    def __init__(self, message: str = "AI provider rate limit exceeded.") -> None:
        super().__init__(message)
        self.code = "llm_rate_limited"


class LLMPermanentError(LLMError):
    def __init__(self, message: str = "AI provider rejected the request.") -> None:
        super().__init__(message, code="llm_permanent_error")


class LLMInvalidOutputError(LLMError):
    def __init__(
        self,
        message: str = "AI response did not match the required structure.",
        *,
        raw_text: str = "",
        validation_summary: str = "",
    ) -> None:
        super().__init__(message, code="llm_invalid_output")
        self.raw_text = raw_text
        self.validation_summary = validation_summary


@dataclass(frozen=True)
class LLMCallRequest:
    system_instruction: str
    user_content: str
    response_schema: type[BaseModel]
    model: str
    temperature: float
    max_output_tokens: int
    timeout_seconds: float


@dataclass(frozen=True)
class LLMCallResponse:
    raw_text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    provider: str
    model: str


class LLMProvider(Protocol):
    """Abstract interface implemented by real providers (Gemini) and test fakes."""

    provider_name: str

    def generate_structured(self, request: LLMCallRequest) -> LLMCallResponse:
        """Execute a structured-output call and return raw JSON text plus usage metrics."""
        ...
