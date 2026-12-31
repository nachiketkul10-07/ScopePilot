"""LLM execution runner: usage limits, retries with backoff+jitter, 1 repair, audit logging."""

from __future__ import annotations

import logging
import random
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

logger = logging.getLogger(__name__)
TModel = TypeVar("TModel", bound=BaseModel)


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
        base_backoff_seconds: float = 0.5,
        sleep_fn: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self._provider = provider
        self._settings = settings
        self._max_transient_retries = max_transient_retries
        self._base_backoff_seconds = base_backoff_seconds
        self._sleep = sleep_fn
        self._rng = rng or random.Random()  # noqa: S311 - jitter only, not security

    def research_website_patterns(self, db: Session, *, job, category: str) -> dict:
        research = getattr(self._provider, "research_website_patterns", None)
        if research is None:
            return {"status": "unavailable", "sources": [], "summary": ""}
        # Search is optional. Reserve quota for the proposer and critic first.
        today = datetime.now(UTC).date()
        user = db.get(User, job.owner_id)
        usage = db.get(AIUsageDaily, (job.owner_id, today))
        limit = user.daily_ai_limit if user is not None else self._settings.ai_daily_call_limit_per_user
        if limit - (usage.call_count if usage else 0) < 3:
            return {"status": "unavailable", "sources": [], "summary": ""}
        _check_and_increment_daily_usage(db, owner_id=job.owner_id,
                                        default_limit=self._settings.ai_daily_call_limit_per_user, reserve_call=True)
        started = time.perf_counter()
        input_tokens = output_tokens = 0
        try:
            summary, sources, input_tokens, output_tokens = research(
                category, self._settings.gemini_model, self._settings.gemini_timeout_seconds
            )
        except Exception:
            summary, sources = "", []
        _check_and_increment_daily_usage(db, owner_id=job.owner_id,
                                        default_limit=self._settings.ai_daily_call_limit_per_user,
                                        tokens_delta=input_tokens + output_tokens)
        _record_ai_call(
            db, job_id=job.id, project_id=job.project_id, owner_id=job.owner_id,
            stage="website_research", prompt_name="website_research", prompt_version="v1",
            provider=self._provider.provider_name, model=self._settings.gemini_model,
            input_tokens=input_tokens, output_tokens=output_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000), attempt_no=1,
            outcome="succeeded" if summary and sources else "error",
            error_code=None if summary and sources else "research_unavailable",
        )
        db.commit()
        return {"status": "researched" if summary and sources else "unavailable",
                "sources": sources, "summary": summary}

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
        selected_model = model or self._settings.gemini_model
        request = LLMCallRequest(
            system_instruction=prompt.system_instruction,
            user_content=user_content,
            response_schema=response_schema,
            model=selected_model,
            temperature=self._settings.gemini_temperature,
            max_output_tokens=self._settings.gemini_max_output_tokens,
            timeout_seconds=self._settings.gemini_timeout_seconds,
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
            timeout_seconds=self._settings.gemini_timeout_seconds,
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
