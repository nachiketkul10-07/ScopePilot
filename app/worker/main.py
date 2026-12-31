"""PostgreSQL SKIP LOCKED background worker with stuck-job recovery and graceful shutdown."""

from __future__ import annotations

import logging
import os
import signal
import socket
import time
from types import FrameType

from sqlalchemy.orm import Session, sessionmaker

from app.ai.base import LLMConfigError, LLMError, LLMInvalidOutputError, LLMTransientError
from app.ai.providers.gemini import GeminiProvider
from app.ai.runner import StructuredLLMRunner
from app.config import Settings, get_settings
from app.db.session import get_sessionmaker
from app.errors import RateLimitError
from app.logging import configure_logging
from app.models.pipeline import Job
from app.services import cdd as cdd_service
from app.services import changes as changes_service
from app.services import jobs as jobs_service
from app.services import pipeline as pipeline_service

logger = logging.getLogger(__name__)


def process_one_job(
    db: Session,
    *,
    job: Job,
    runner: StructuredLLMRunner,
    critic_model: str | None = None,
) -> None:
    """Execute one claimed job and record success or safe failure reason."""
    try:
        if job.job_type == "analyze_request":
            accepted, rejected = pipeline_service.execute_analyze_request_job(
                db,
                job=job,
                runner=runner,
            )
            logger.info(
                "job_succeeded",
                extra={
                    "job_id": str(job.id),
                    "job_type": job.job_type,
                    "accepted_findings": accepted,
                    "rejected_findings": rejected,
                },
            )
            jobs_service.mark_job_succeeded(db, job)
        elif job.job_type == "run_cdd":
            accepted, rejected = cdd_service.execute_run_cdd_job(
                db,
                job=job,
                runner=runner,
                critic_model=critic_model,
            )
            logger.info(
                "job_succeeded",
                extra={
                    "job_id": str(job.id),
                    "job_type": job.job_type,
                    "accepted_decisions": accepted,
                    "rejected_decisions": rejected,
                },
            )
            jobs_service.mark_job_succeeded(db, job)
        elif job.job_type == "analyze_change":
            accepted, rejected = changes_service.execute_analyze_change_job(
                db,
                job=job,
                runner=runner,
                critic_model=critic_model,
            )
            logger.info(
                "job_succeeded",
                extra={
                    "job_id": str(job.id),
                    "job_type": job.job_type,
                    "accepted_changes": accepted,
                    "rejected_changes": rejected,
                },
            )
            jobs_service.mark_job_succeeded(db, job)
        else:
            jobs_service.mark_job_failed(
                db,
                job,
                error_code="unsupported_job_type",
                error_message="This job type is not yet supported by the worker.",
                retryable=False,
            )
    except LLMTransientError as exc:
        db.rollback()
        jobs_service.mark_job_failed(
            db,
            job,
            error_code=exc.code,
            error_message="The AI service was temporarily unavailable. Please retry shortly.",
            retryable=True,
        )
    except LLMInvalidOutputError as exc:
        db.rollback()
        jobs_service.mark_job_failed(
            db,
            job,
            error_code=exc.code,
            error_message="The AI returned output that could not be validated. Please retry.",
            retryable=False,
        )
    except LLMConfigError as exc:
        db.rollback()
        jobs_service.mark_job_failed(
            db,
            job,
            error_code=exc.code,
            error_message="The AI provider is not configured on this server.",
            retryable=False,
        )
    except RateLimitError as exc:
        db.rollback()
        jobs_service.mark_job_failed(
            db,
            job,
            error_code=exc.code,
            error_message=exc.message,
            retryable=False,
        )
    except LLMError as exc:
        db.rollback()
        jobs_service.mark_job_failed(
            db,
            job,
            error_code=exc.code,
            error_message="The AI analysis request could not be completed.",
            retryable=False,
        )
    except Exception:
        db.rollback()
        logger.exception("job_unexpected_failure", extra={"job_id": str(job.id)})
        jobs_service.mark_job_failed(
            db,
            job,
            error_code="unexpected_error",
            error_message="Analysis failed due to an unexpected internal error.",
            retryable=False,
        )


def run_worker_tick(
    session_factory: sessionmaker[Session],
    *,
    worker_id: str,
    runner: StructuredLLMRunner,
    settings: Settings,
) -> bool:
    """Recover stuck jobs and process at most one ready job. Returns True if a job ran."""
    with session_factory() as db:
        jobs_service.recover_stuck_jobs(db, lease_seconds=settings.job_lease_seconds)
        job = jobs_service.claim_next_job(db, worker_id=worker_id)
        if job is None:
            return False
        process_one_job(
            db,
            job=job,
            runner=runner,
            critic_model=settings.gemini_critic_model,
        )
        return True


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    provider = GeminiProvider(api_key=settings.gemini_api_key)
    runner = StructuredLLMRunner(provider=provider, settings=settings)
    session_factory = get_sessionmaker()

    stopping = False

    def _handle_stop(_signum: int, _frame: FrameType | None) -> None:
        nonlocal stopping
        stopping = True
        logger.info("worker_shutdown_requested", extra={"worker_id": worker_id})

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)

    logger.info("worker_started", extra={"worker_id": worker_id, "model": settings.gemini_model})
    while not stopping:
        worked = run_worker_tick(
            session_factory,
            worker_id=worker_id,
            runner=runner,
            settings=settings,
        )
        if not worked:
            time.sleep(settings.job_poll_interval_seconds)

    logger.info("worker_stopped", extra={"worker_id": worker_id})


if __name__ == "__main__":
    main()
