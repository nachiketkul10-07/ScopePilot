"""Analysis pipeline service: extract -> analyze -> deterministic validate -> idempotent save."""

from __future__ import annotations

import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.prompts import LoadedPrompt, fence_untrusted_text, load_prompt
from app.ai.runner import StructuredLLMRunner
from app.models.entities import Project
from app.models.pipeline import ClientRequest, Finding, Job
from app.repositories import pipeline as pipeline_repo
from app.schemas.pipeline import AnalysisOutputDTO, ExtractionOutputDTO
from app.services import jobs as jobs_service
from app.services import profiles as profiles_service
from app.services.quote_validator import validate_finding_quotes


def _compute_dedup_key(
    *,
    kind: str,
    certainty: str,
    statement: str,
    candidate_quotes: list[str],
) -> str:
    norm_statement = " ".join(statement.lower().split())
    norm_quotes = "|".join(" ".join(q.lower().split()) for q in candidate_quotes)
    raw = f"{kind}::{certainty}::{norm_statement}::{norm_quotes}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _persist_validated_candidate(
    db: Session,
    *,
    req: ClientRequest,
    job_id: uuid.UUID,
    kind: str,
    certainty: str,
    statement: str,
    candidate_quotes: list[str],
    by_key: dict[str, Finding],
) -> Finding:
    dedup_key = _compute_dedup_key(
        kind=kind,
        certainty=certainty,
        statement=statement,
        candidate_quotes=candidate_quotes,
    )
    existing = by_key.get(dedup_key)
    if existing is not None:
        return existing

    validation = validate_finding_quotes(
        raw_text=req.raw_text,
        kind=kind,
        certainty=certainty,
        candidate_quotes=candidate_quotes,
    )
    quote_rows = [
        (q.quote_text, q.start_offset, q.end_offset, q.role) for q in validation.matched_quotes
    ]
    finding = pipeline_repo.create_finding_with_quotes(
        db,
        owner_id=req.owner_id,
        project_id=req.project_id,
        request_id=req.id,
        job_id=job_id,
        kind=kind,
        certainty=certainty,
        statement=statement.strip(),
        dedup_key=dedup_key,
        validation_status=validation.validation_status,
        rejection_reason=validation.rejection_reason,
        quotes=quote_rows,
        flush=False,
    )
    by_key[dedup_key] = finding
    return finding


def build_extract_inputs(
    *,
    req: ClientRequest,
    profile_key: str | None,
) -> tuple[LoadedPrompt, str]:
    profile = profiles_service.get_profile(profile_key)
    prompt = load_prompt("extract", "v1")
    user_content = prompt.user_template.format(
        profile_context=profiles_service.format_profile_context(profile),
        fenced_request=fence_untrusted_text("client_request", req.raw_text),
    )
    return prompt, user_content


def build_analyze_inputs(
    *,
    req: ClientRequest,
    profile_key: str | None,
) -> tuple[LoadedPrompt, str]:
    profile = profiles_service.get_profile(profile_key)
    prompt = load_prompt("analyze", "v1")
    user_content = prompt.user_template.format(
        profile_context=profiles_service.format_profile_context(profile),
        fenced_request=fence_untrusted_text("client_request", req.raw_text),
    )
    return prompt, user_content


def run_extract_stage(
    db: Session,
    *,
    req: ClientRequest,
    profile_key: str | None,
    job_id: uuid.UUID,
    runner: StructuredLLMRunner,
) -> ExtractionOutputDTO:
    """Stage 1: Extract explicit requirements with verbatim quotes."""
    prompt, user_content = build_extract_inputs(req=req, profile_key=profile_key)
    return runner.run_structured(
        db,
        job_id=job_id,
        project_id=req.project_id,
        owner_id=req.owner_id,
        stage="extract",
        prompt=prompt,
        user_content=user_content,
        response_schema=ExtractionOutputDTO,
    )


def run_analyze_stage(
    db: Session,
    *,
    req: ClientRequest,
    profile_key: str | None,
    job_id: uuid.UUID,
    runner: StructuredLLMRunner,
) -> AnalysisOutputDTO:
    """Stage 2: Identify vague wording, missing info, contradictions, and duplicates."""
    prompt, user_content = build_analyze_inputs(req=req, profile_key=profile_key)
    return runner.run_structured(
        db,
        job_id=job_id,
        project_id=req.project_id,
        owner_id=req.owner_id,
        stage="analyze",
        prompt=prompt,
        user_content=user_content,
        response_schema=AnalysisOutputDTO,
    )


def persist_analysis_outputs(
    db: Session,
    *,
    req: ClientRequest,
    job_id: uuid.UUID,
    extracted: ExtractionOutputDTO,
    analyzed: AnalysisOutputDTO,
) -> tuple[int, int]:
    """Deterministically validate quotes and idempotently persist findings."""
    # Deduplicate against prior runs and within this batch without a SELECT per item.
    by_key = {f.dedup_key: f for f in db.scalars(select(Finding).where(
        Finding.request_id == req.id, Finding.owner_id == req.owner_id,
    ))}
    accepted = 0
    rejected = 0
    for ext_item in extracted.items:
        finding = _persist_validated_candidate(
            db,
            by_key=by_key,
            req=req,
            job_id=job_id,
            kind=ext_item.kind,
            certainty=ext_item.certainty,
            statement=ext_item.statement,
            candidate_quotes=[ext_item.quote],
        )
        if finding.validation_status == "accepted":
            accepted += 1
        else:
            rejected += 1

    for ana_item in analyzed.items:
        finding = _persist_validated_candidate(
            db,
            by_key=by_key,
            req=req,
            job_id=job_id,
            kind=ana_item.kind,
            certainty=ana_item.certainty,
            statement=ana_item.statement,
            candidate_quotes=ana_item.quotes,
        )
        if finding.validation_status == "accepted":
            accepted += 1
        else:
            rejected += 1

    db.commit()
    return accepted, rejected


def execute_analyze_request_job(
    db: Session,
    *,
    job: Job,
    runner: StructuredLLMRunner,
) -> tuple[int, int]:
    """Run extract -> analyze -> validate for one job. Returns (accepted_count, rejected_count)."""
    if job.request_id is None:
        msg = "Job is missing request_id."
        raise ValueError(msg)
    req = pipeline_repo.get_request_for_owner(
        db,
        owner_id=job.owner_id,
        project_id=job.project_id,
        request_id=job.request_id,
    )
    if req is None:
        msg = "Referenced client request no longer exists."
        raise ValueError(msg)
    project = db.get(Project, job.project_id)
    profile_key = project.profile_key if project is not None else None

    if runner.supports_concurrent_calls and runner.remaining_daily_calls(db, owner_id=job.owner_id) >= 2:
        jobs_service.set_job_stage(db, job, "analyzing")
        extract_prompt, extract_user = build_extract_inputs(req=req, profile_key=profile_key)
        analyze_prompt, analyze_user = build_analyze_inputs(req=req, profile_key=profile_key)
        extract_req = runner.build_request(
            prompt=extract_prompt,
            user_content=extract_user,
            response_schema=ExtractionOutputDTO,
        )
        analyze_req = runner.build_request(
            prompt=analyze_prompt,
            user_content=analyze_user,
            response_schema=AnalysisOutputDTO,
        )
        with ThreadPoolExecutor(max_workers=2) as executor:
            extract_future = executor.submit(
                runner.call_provider_with_retry_detached,
                request=extract_req,
                stage="extract",
            )
            analyze_future = executor.submit(
                runner.call_provider_with_retry_detached,
                request=analyze_req,
                stage="analyze",
            )
            ext_res = extract_future.result()
            ana_res = analyze_future.result()

        extracted = runner.finalize_detached_structured(
            db,
            request=extract_req,
            response=ext_res[0],
            failed_attempts=ext_res[1],
            error=ext_res[2],
            job_id=job.id,
            project_id=req.project_id,
            owner_id=req.owner_id,
            stage="extract",
            prompt=extract_prompt,
            response_schema=ExtractionOutputDTO,
        )
        analyzed = runner.finalize_detached_structured(
            db,
            request=analyze_req,
            response=ana_res[0],
            failed_attempts=ana_res[1],
            error=ana_res[2],
            job_id=job.id,
            project_id=req.project_id,
            owner_id=req.owner_id,
            stage="analyze",
            prompt=analyze_prompt,
            response_schema=AnalysisOutputDTO,
        )
    else:
        jobs_service.set_job_stage(db, job, "extracting")
        extracted = run_extract_stage(
            db,
            req=req,
            profile_key=profile_key,
            job_id=job.id,
            runner=runner,
        )

        jobs_service.set_job_stage(db, job, "analyzing")
        analyzed = run_analyze_stage(
            db,
            req=req,
            profile_key=profile_key,
            job_id=job.id,
            runner=runner,
        )

    jobs_service.set_job_stage(db, job, "validating")
    return persist_analysis_outputs(
        db,
        req=req,
        job_id=job.id,
        extracted=extracted,
        analyzed=analyzed,
    )
