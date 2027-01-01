"""LLM execution runner: usage limits, retries with backoff+jitter, 1 repair, audit logging."""

from __future__ import annotations

import logging
import random
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.ai.base import (
    LLMCallRequest,
    LLMCallResponse,
    LLMConfigError,
    LLMError,
    LLMInvalidOutputError,
    LLMPermanentError,
    LLMProvider,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMTransientError,
)
from app.ai.prompts import LoadedPrompt, fence_untrusted_text, load_prompt
from app.config import Settings
from app.errors import RateLimitError
from app.models.entities import User
from app.models.pipeline import AICall, AIUsageDaily
from app.services import website_patterns

logger = logging.getLogger(__name__)
TModel = TypeVar("TModel", bound=BaseModel)

# Process-local cooldown and single-flight guard for optional website_research.
_RESEARCH_COOLDOWN_SECONDS = 900.0
_RESEARCH_COOLDOWN_LOCK = threading.Lock()
_RESEARCH_COOLDOWN_UNTIL: dict[tuple[str, str], float] = {}
_RESEARCH_IN_FLIGHT: set[tuple[str, str]] = set()


def _classify_research_error(exc: Exception) -> tuple[str, bool]:
    """Classify optional grounding errors into (safe_error_code, should_cooldown)."""
    status_code = getattr(exc, "code", None)
    status_text = str(getattr(exc, "status", "") or "").upper()
    msg = str(exc).upper()
    if status_code == 429 or "RESOURCE_EXHAUSTED" in status_text or "QUOTA" in msg:
        return "research_quota_exhausted", True
    if status_code in {400, 403, 404} or "NOT SUPPORTED" in msg or "INVALID_ARGUMENT" in status_text:
        return "research_unsupported", True
    return "research_unavailable", False


def _check_and_increment_daily_usage(
    db: Session,
    *,
    owner_id: uuid.UUID,
    default_limit: int,
    tokens_delta: int = 0,
    reserve_call: bool = False,
) -> None:
    today = datetime.now(UTC).date()
    user = db.get(User, owner_id)
    limit = user.daily_ai_limit if user is not None else default_limit
    usage = db.get(AIUsageDaily, (owner_id, today))
    if usage is None:
        usage = AIUsageDaily(user_id=owner_id, usage_date=today, call_count=0, tokens_used=0)
        db.add(usage)
        db.flush()

    if reserve_call:
        if usage.call_count >= limit:
            raise RateLimitError(
                f"Daily AI analysis limit reached ({limit} calls/day). Try again tomorrow."
            )
        usage.call_count += 1
    if tokens_delta > 0:
        usage.tokens_used += tokens_delta
    db.flush()


def _record_ai_call(
    db: Session,
    *,
    job_id: uuid.UUID | None,
    project_id: uuid.UUID,
    owner_id: uuid.UUID,
    stage: str,
    prompt_name: str,
    prompt_version: str,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    attempt_no: int,
    outcome: str,
    error_code: str | None = None,
) -> AICall:
    row = AICall(
        job_id=job_id,
        project_id=project_id,
        owner_id=owner_id,
        stage=stage,
        prompt_name=prompt_name,
        prompt_version=prompt_version,
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
        attempt_no=attempt_no,
        outcome=outcome,
        error_code=error_code,
    )
    db.add(row)
    db.flush()
    return row


class StructuredLLMRunner:
    """Executes structured LLM calls with retries, one repair attempt, and metadata logging."""

    def __init__(
        self,
        provider: LLMProvider,
        settings: Settings,
        *,
        max_transient_retries: int = 2,
        interactive: bool = False,
        base_backoff_seconds: float = 0.5,
        sleep_fn: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self._provider = provider
        self._settings = settings
        self._max_transient_retries = max_transient_retries
        self._interactive = interactive
        self._base_backoff_seconds = base_backoff_seconds
        self._sleep = sleep_fn
        self._rng = rng or random.Random()  # noqa: S311 - jitter only, not security

    @property
    def supports_concurrent_calls(self) -> bool:
        """True only when the underlying provider safely supports parallel HTTP calls."""
        return bool(getattr(self._provider, "supports_concurrent_calls", False))

    def remaining_daily_calls(self, db: Session, *, owner_id: uuid.UUID) -> int:
        today = datetime.now(UTC).date()
        user = db.get(User, owner_id)
        usage = db.get(AIUsageDaily, (owner_id, today))
        limit = user.daily_ai_limit if user is not None else self._settings.ai_daily_call_limit_per_user
        used = usage.call_count if usage is not None else 0
        return limit - used

    def get_cached_website_research(self, category: str) -> dict | None:
        return website_patterns.get_cached_research(
            category,
            self._settings.gemini_model,
            self._settings.website_research_cache_ttl_seconds,
        )

    def can_run_live_website_research(
        self,
        db: Session,
        *,
        owner_id: uuid.UUID,
        min_remaining_calls: int = 3,
    ) -> bool:
        if getattr(self._provider, "research_website_patterns", None) is None:
            return False
        cooldown_key = (self._provider.provider_name, self._settings.gemini_model)
        with _RESEARCH_COOLDOWN_LOCK:
            if time.monotonic() < _RESEARCH_COOLDOWN_UNTIL.get(cooldown_key, 0.0):
                return False
        # Search is optional. Reserve quota for the proposer and critic first.
        return self.remaining_daily_calls(db, owner_id=owner_id) >= min_remaining_calls

    def run_website_research_detached(self, category: str) -> tuple[str, list[str], int, int, int]:
        """Execute live website research without touching SQLAlchemy (thread-safe)."""
        research = getattr(self._provider, "research_website_patterns", None)
        if research is None:
            return "", [], 0, 0, 0
        cooldown_key = (self._provider.provider_name, self._settings.gemini_model)
        with _RESEARCH_COOLDOWN_LOCK:
            if (
                time.monotonic() < _RESEARCH_COOLDOWN_UNTIL.get(cooldown_key, 0.0)
                or cooldown_key in _RESEARCH_IN_FLIGHT
            ):
                return "", [], 0, 0, 0
            _RESEARCH_IN_FLIGHT.add(cooldown_key)
        started = time.perf_counter()
        input_tokens = output_tokens = 0
        try:
            summary, sources, input_tokens, output_tokens = research(
                category,
                self._settings.gemini_model,
                min(3.0, self._settings.website_research_timeout_seconds) if self._interactive
                else self._settings.website_research_timeout_seconds,
            )
        except Exception as exc:
            summary, sources = "", []
            error_code, should_cooldown = _classify_research_error(exc)
            if should_cooldown:
                with _RESEARCH_COOLDOWN_LOCK:
                    _RESEARCH_COOLDOWN_UNTIL[cooldown_key] = time.monotonic() + _RESEARCH_COOLDOWN_SECONDS
            logger.warning(
                "optional_website_research_failed",
                extra={
                    "provider": self._provider.provider_name,
                    "model": self._settings.gemini_model,
                    "error_code": error_code,
                    "cooldown_applied": should_cooldown,
                },
            )
        finally:
            with _RESEARCH_COOLDOWN_LOCK:
                _RESEARCH_IN_FLIGHT.discard(cooldown_key)
        latency_ms = int((time.perf_counter() - started) * 1000)
        return summary, sources, input_tokens, output_tokens, latency_ms

    def record_website_research_result(
        self,
        db: Session,
        *,
        job,
        category: str,
        summary: str,
        sources: list[str],
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
    ) -> dict:
        """Persist website research usage/audit metadata and update the TTL cache."""
        ok = bool(summary and sources)
        if ok:
            _check_and_increment_daily_usage(
                db,
                owner_id=job.owner_id,
                default_limit=self._settings.ai_daily_call_limit_per_user,
                tokens_delta=input_tokens + output_tokens,
                reserve_call=True,
            )
            if self._settings.website_research_cache_ttl_seconds > 0:
                website_patterns.set_cached_research(
                    category, self._settings.gemini_model, summary, sources
                )
        _record_ai_call(
            db,
            job_id=job.id,
            project_id=job.project_id,
            owner_id=job.owner_id,
            stage="website_research",
            prompt_name="website_research",
            prompt_version="v1",
            provider=self._provider.provider_name,
            model=self._settings.gemini_model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            attempt_no=1,
            outcome="succeeded" if ok else "error",
            error_code=None if ok else "research_unavailable",
        )
        db.commit()
        return {
            "status": "researched" if ok else "unavailable",
            "sources": list(sources),
            "summary": summary,
        }

    def research_website_patterns(self, db: Session, *, job, category: str) -> dict:
        cached = self.get_cached_website_research(category)
        if cached is not None:
            return cached
        if not self.can_run_live_website_research(db, owner_id=job.owner_id, min_remaining_calls=3):
            return {"status": "unavailable", "sources": [], "summary": ""}
        summary, sources, input_tokens, output_tokens, latency_ms = (
            self.run_website_research_detached(category)
        )
        return self.record_website_research_result(
            db,
            job=job,
            category=category,
            summary=summary,
            sources=sources,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
        )

    def build_request(
        self,
        *,
        prompt: LoadedPrompt,
        user_content: str,
        response_schema: type[TModel],
        model: str | None = None,
    ) -> LLMCallRequest:
        selected_model = model or self._settings.gemini_model
        return LLMCallRequest(
            system_instruction=prompt.system_instruction,
            user_content=user_content,
            response_schema=response_schema,
            model=selected_model,
            temperature=self._settings.gemini_temperature,
            max_output_tokens=self._settings.gemini_max_output_tokens,
            timeout_seconds=min(12.0, self._settings.gemini_timeout_seconds) if self._interactive
            else self._settings.gemini_timeout_seconds,
        )

    def call_provider_with_retry_detached(
        self,
        *,
        request: LLMCallRequest,
        stage: str,
    ) -> tuple[LLMCallResponse | None, list[tuple[int, str, str, int]], LLMError | None]:
        """Run provider call with transient retries without touching SQLAlchemy (thread-safe)."""
        failed_attempts: list[tuple[int, str, str, int]] = []
        last_exc: LLMError | None = None
        for retry_idx in range(self._max_transient_retries + 1):
            attempt_no = retry_idx + 1
            started = time.perf_counter()
            try:
                response = self._provider.generate_structured(request)
                return response, failed_attempts, None
            except LLMRateLimitError as exc:
                outcome, last_exc = "rate_limited", exc
            except LLMTimeoutError as exc:
                outcome, last_exc = "timeout", exc
            except LLMTransientError as exc:
                outcome, last_exc = "error", exc
            except (LLMConfigError, LLMPermanentError) as exc:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                failed_attempts.append((attempt_no, "error", exc.code, elapsed_ms))
                return None, failed_attempts, exc

            elapsed_ms = int((time.perf_counter() - started) * 1000)
            failed_attempts.append((attempt_no, outcome, last_exc.code, elapsed_ms))
            logger.warning(
                "llm_transient_failure",
                extra={
                    "stage": stage,
                    "provider": self._provider.provider_name,
                    "model": request.model,
                    "attempt_no": attempt_no,
                    "error_code": last_exc.code,
                },
            )
            if self._interactive and (elapsed_ms >= 3000 or isinstance(last_exc, LLMRateLimitError)):
                break
            if retry_idx < self._max_transient_retries:
                backoff = self._base_backoff_seconds * (2**retry_idx)
                jitter = self._rng.uniform(0.0, backoff * 0.25)
                self._sleep(backoff + jitter)

        assert last_exc is not None
        return None, failed_attempts, last_exc

    def finalize_detached_structured(
        self,
        db: Session,
        *,
        request: LLMCallRequest,
        response: LLMCallResponse | None,
        failed_attempts: list[tuple[int, str, str, int]],
        error: LLMError | None,
        job_id: uuid.UUID | None,
        project_id: uuid.UUID,
        owner_id: uuid.UUID,
        stage: str,
        prompt: LoadedPrompt,
        response_schema: type[TModel],
    ) -> TModel:
        """Record usage/audit rows, validate Pydantic, and run up to 1 repair on the main thread."""
        for attempt_no, outcome, error_code, elapsed_ms in failed_attempts:
            _check_and_increment_daily_usage(
                db,
                owner_id=owner_id,
                default_limit=self._settings.ai_daily_call_limit_per_user,
                reserve_call=True,
            )
            _record_ai_call(
                db,
                job_id=job_id,
                project_id=project_id,
                owner_id=owner_id,
                stage=stage,
                prompt_name=prompt.name,
                prompt_version=prompt.version,
                provider=self._provider.provider_name,
                model=request.model,
                input_tokens=0,
                output_tokens=0,
                latency_ms=elapsed_ms,
                attempt_no=attempt_no,
                outcome=outcome,
                error_code=error_code,
            )
        if failed_attempts:
            db.commit()
        if error is not None or response is None:
            assert error is not None
            raise error

        _check_and_increment_daily_usage(
            db,
            owner_id=owner_id,
            default_limit=self._settings.ai_daily_call_limit_per_user,
            tokens_delta=response.input_tokens + response.output_tokens,
            reserve_call=True,
        )
        return self._validate_or_repair(
            db,
            response=response,
            selected_model=request.model,
            job_id=job_id,
            project_id=project_id,
            owner_id=owner_id,
            stage=stage,
            prompt=prompt,
            response_schema=response_schema,
        )

    def _call_with_retry(
        self,
        db: Session,
        *,
        request: LLMCallRequest,
        job_id: uuid.UUID | None,
        project_id: uuid.UUID,
        owner_id: uuid.UUID,
        stage: str,
        prompt: LoadedPrompt,
        attempt_offset: int = 0,
    ) -> LLMCallResponse:
        last_exc: LLMError | None = None
        for retry_idx in range(self._max_transient_retries + 1):
            attempt_no = attempt_offset + retry_idx + 1
            _check_and_increment_daily_usage(
                db,
                owner_id=owner_id,
                default_limit=self._settings.ai_daily_call_limit_per_user,
                reserve_call=True,
            )
            if self._interactive:
                # Release the quota write lock before waiting for Gemini. Users can
                # edit findings in a separate request while the critic is running.
                db.commit()
            started = time.perf_counter()
            try:
                response = self._provider.generate_structured(request)
                _check_and_increment_daily_usage(
                    db,
                    owner_id=owner_id,
                    default_limit=self._settings.ai_daily_call_limit_per_user,
                    tokens_delta=response.input_tokens + response.output_tokens,
                )
                return response
            except LLMRateLimitError as exc:
                outcome, last_exc = "rate_limited", exc
            except LLMTimeoutError as exc:
                outcome, last_exc = "timeout", exc
            except LLMTransientError as exc:
                outcome, last_exc = "error", exc
            except (LLMConfigError, LLMPermanentError) as exc:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                _record_ai_call(
                    db,
                    job_id=job_id,
                    project_id=project_id,
                    owner_id=owner_id,
                    stage=stage,
                    prompt_name=prompt.name,
                    prompt_version=prompt.version,
                    provider=self._provider.provider_name,
                    model=request.model,
                    input_tokens=0,
                    output_tokens=0,
                    latency_ms=elapsed_ms,
                    attempt_no=attempt_no,
                    outcome="error",
                    error_code=exc.code,
                )
                db.commit()
                raise

            elapsed_ms = int((time.perf_counter() - started) * 1000)
            _record_ai_call(
                db,
                job_id=job_id,
                project_id=project_id,
                owner_id=owner_id,
                stage=stage,
                prompt_name=prompt.name,
                prompt_version=prompt.version,
                provider=self._provider.provider_name,
                model=request.model,
                input_tokens=0,
                output_tokens=0,
                latency_ms=elapsed_ms,
                attempt_no=attempt_no,
                outcome=outcome,
                error_code=last_exc.code,
            )
            db.commit()

            logger.warning(
                "llm_transient_failure",
                extra={
                    "stage": stage,
                    "provider": self._provider.provider_name,
                    "model": request.model,
                    "attempt_no": attempt_no,
                    "error_code": last_exc.code,
                },
            )
            if self._interactive and (elapsed_ms >= 3000 or isinstance(last_exc, LLMRateLimitError)):
                break
            if retry_idx < self._max_transient_retries:
                backoff = self._base_backoff_seconds * (2**retry_idx)
                jitter = self._rng.uniform(0.0, backoff * 0.25)
                self._sleep(backoff + jitter)

        assert last_exc is not None
        raise last_exc

    def run_structured(
        self,
        db: Session,
        *,
        job_id: uuid.UUID | None,
        project_id: uuid.UUID,
        owner_id: uuid.UUID,
        stage: str,
        prompt: LoadedPrompt,
        user_content: str,
        response_schema: type[TModel],
        model: str | None = None,
    ) -> TModel:
        """Call provider, validate with Pydantic, allow at most 1 repair attempt."""
        request = self.build_request(
            prompt=prompt,
            user_content=user_content,
            response_schema=response_schema,
            model=model,
        )
        response = self._call_with_retry(
            db,
            request=request,
            job_id=job_id,
            project_id=project_id,
            owner_id=owner_id,
            stage=stage,
            prompt=prompt,
        )
        return self._validate_or_repair(
            db,
            response=response,
            selected_model=request.model,
            job_id=job_id,
            project_id=project_id,
            owner_id=owner_id,
            stage=stage,
            prompt=prompt,
            response_schema=response_schema,
        )

    def _validate_or_repair(
        self,
        db: Session,
        *,
        response: LLMCallResponse,
        selected_model: str,
        job_id: uuid.UUID | None,
        project_id: uuid.UUID,
        owner_id: uuid.UUID,
        stage: str,
        prompt: LoadedPrompt,
        response_schema: type[TModel],
    ) -> TModel:
        try:
            parsed = response_schema.model_validate_json(response.raw_text)
        except ValidationError as exc:
            _record_ai_call(
                db,
                job_id=job_id,
                project_id=project_id,
                owner_id=owner_id,
                stage=stage,
                prompt_name=prompt.name,
                prompt_version=prompt.version,
                provider=response.provider,
                model=response.model,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                latency_ms=response.latency_ms,
                attempt_no=1,
                outcome="invalid_output",
                error_code="schema_validation_failed",
            )
            db.commit()
            validation_summary = "; ".join(
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()[:5]
            )
        else:
            _record_ai_call(
                db,
                job_id=job_id,
                project_id=project_id,
                owner_id=owner_id,
                stage=stage,
                prompt_name=prompt.name,
                prompt_version=prompt.version,
                provider=response.provider,
                model=response.model,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                latency_ms=response.latency_ms,
                attempt_no=1,
                outcome="succeeded",
            )
            db.commit()
            return parsed

        # Exactly one repair attempt for invalid structured output.
        repair_prompt = load_prompt("repair", "v1")
        repair_content = repair_prompt.user_template.format(
            validation_summary=validation_summary,
            fenced_invalid_output=fence_untrusted_text("invalid_output", response.raw_text[:8000]),
        )
        repair_request = LLMCallRequest(
            system_instruction=repair_prompt.system_instruction,
            user_content=repair_content,
            response_schema=response_schema,
            model=selected_model,
            temperature=0.0,
            max_output_tokens=self._settings.gemini_max_output_tokens,
            timeout_seconds=min(12.0, self._settings.gemini_timeout_seconds) if self._interactive
            else self._settings.gemini_timeout_seconds,
        )
        repair_response = self._call_with_retry(
            db,
            request=repair_request,
            job_id=job_id,
            project_id=project_id,
            owner_id=owner_id,
            stage=f"{stage}_repair",
            prompt=repair_prompt,
            attempt_offset=1,
        )
        try:
            repaired = response_schema.model_validate_json(repair_response.raw_text)
        except ValidationError as exc:
            _record_ai_call(
                db,
                job_id=job_id,
                project_id=project_id,
                owner_id=owner_id,
                stage=f"{stage}_repair",
                prompt_name=repair_prompt.name,
                prompt_version=repair_prompt.version,
                provider=repair_response.provider,
                model=repair_response.model,
                input_tokens=repair_response.input_tokens,
                output_tokens=repair_response.output_tokens,
                latency_ms=repair_response.latency_ms,
                attempt_no=2,
                outcome="invalid_output",
                error_code="repair_validation_failed",
            )
            db.commit()
            raise LLMInvalidOutputError(
                "AI output remained invalid after one repair attempt.",
                validation_summary=validation_summary,
            ) from exc

        _record_ai_call(
            db,
            job_id=job_id,
            project_id=project_id,
            owner_id=owner_id,
            stage=f"{stage}_repair",
            prompt_name=repair_prompt.name,
            prompt_version=repair_prompt.version,
            provider=repair_response.provider,
            model=repair_response.model,
            input_tokens=repair_response.input_tokens,
            output_tokens=repair_response.output_tokens,
            latency_ms=repair_response.latency_ms,
            attempt_no=2,
            outcome="repaired",
        )
        db.commit()
        return repaired
