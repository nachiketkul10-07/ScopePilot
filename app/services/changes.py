"""Scope change comparison against immutable baselines + new/reopened CDD decisions."""

from __future__ import annotations

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.prompts import fence_untrusted_text, load_prompt
from app.ai.runner import StructuredLLMRunner
from app.config import Settings
from app.errors import ConflictError, NotFoundError, ValidationAppError
from app.models.cdd import Decision
from app.models.changes import ChangeAnalysis, ChangeItem
from app.models.entities import Project
from app.models.pipeline import ClientRequest, Job
from app.models.scope import ScopeBaseline
from app.repositories import pipeline as pipeline_repo
from app.schemas.cdd import CDDCriticOutputDTO, CDDProposeOutputDTO
from app.schemas.changes import ChangeComparisonOutputDTO
from app.services import audit as audit_service
from app.services import baselines as baselines_service
from app.services import cdd as cdd_service
from app.services import jobs as jobs_service
from app.services import profiles as profiles_service
from app.services import projects as projects_service
from app.services.quote_validator import locate_verbatim_quote


def submit_change_message(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    raw_text: str,
    settings: Settings,
    baseline_id: uuid.UUID | None = None,
) -> tuple[ClientRequest, Job, ScopeBaseline]:
    """Store a follow-up client message verbatim and enqueue analyze_change against a baseline."""
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)

    if baseline_id is not None:
        baseline = baselines_service.get_baseline(
            db, owner_id=owner_id, project_id=project_id, baseline_id=baseline_id
        )
    else:
        latest = baselines_service.get_latest_baseline(db, owner_id=owner_id, project_id=project_id)
        if latest is None:
            raise ValidationAppError(
                "Approve a scope baseline before analysing follow-up change messages."
            )
        baseline = latest

    if not raw_text or not raw_text.strip():
        raise ValidationAppError("Follow-up message cannot be empty.")
    if len(raw_text) > settings.max_request_chars:
        raise ValidationAppError(
            f"Message exceeds maximum length of {settings.max_request_chars} characters."
        )

    digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    seq = pipeline_repo.next_sequence_no(db, project_id=project_id)
    req = pipeline_repo.create_client_request(
        db,
        owner_id=owner_id,
        project_id=project_id,
        sequence_no=seq,
        raw_text=raw_text,
        sha256=digest,
    )
    job = jobs_service.enqueue_job(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=req.id,
        job_type="analyze_change",
        idempotency_key=f"analyze_change:{req.id}:{baseline.id}",
        max_attempts=settings.job_max_attempts,
        payload={"baseline_id": str(baseline.id)},
        commit=False,
    )
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="change_message",
        entity_id=req.id,
        action="submitted",
        metadata={"baseline_number": baseline.baseline_number, "sequence_no": seq},
    )
    db.commit()
    db.refresh(req)
    db.refresh(job)
    return req, job, baseline


def validate_change_quote(
    *,
    raw_text: str,
    change_type: str,
    quote: str | None,
) -> tuple[str, str | None, str | None, int | None, int | None]:
    """Enforce verbatim quotes for changes so omissions NEVER remove baseline items."""
    cleaned = (quote or "").strip()
    if change_type == "no_change":
        if not cleaned:
            return "accepted", None, None, None, None
        matched = locate_verbatim_quote(raw_text, cleaned, role="primary")
        if matched is None:
            return "rejected", "quote_not_found_in_message", None, None, None
        return "accepted", None, matched.quote_text, matched.start_offset, matched.end_offset

    # added, changed, removed, contradicting MUST quote text verbatim from the follow-up message.
    if not cleaned:
        return "rejected", "quote_required_for_change", None, None, None
    matched = locate_verbatim_quote(raw_text, cleaned, role="primary")
    if matched is None:
        return "rejected", "quote_not_found_in_message", None, None, None
    return "accepted", None, matched.quote_text, matched.start_offset, matched.end_offset


def execute_analyze_change_job(
    db: Session,
    *,
    job: Job,
    runner: StructuredLLMRunner,
    critic_model: str | None = None,
) -> tuple[int, int]:
    """Compare follow-up message vs baseline, reopen matched decisions, surface new decisions."""
    if job.request_id is None:
        msg = "Change job missing request_id."
        raise ValueError(msg)
    req = pipeline_repo.get_request_for_owner(
        db,
        owner_id=job.owner_id,
        project_id=job.project_id,
        request_id=job.request_id,
    )
    if req is None:
        msg = "Follow-up client message not found."
        raise ValueError(msg)

    raw_baseline_id = job.payload_json.get("baseline_id")
    if not raw_baseline_id:
        msg = "Change job missing baseline_id."
        raise ValueError(msg)
    baseline = baselines_service.get_baseline(
        db,
        owner_id=job.owner_id,
        project_id=job.project_id,
        baseline_id=uuid.UUID(str(raw_baseline_id)),
    )

    existing_decisions = list(
        db.execute(
            select(Decision).where(
                Decision.owner_id == job.owner_id,
                Decision.project_id == job.project_id,
                Decision.request_id != req.id,
                Decision.validation_status == "accepted",
            )
        )
        .scalars()
        .all()
    )
    decisions_by_norm = {" ".join(d.decision_text.lower().split()): d for d in existing_decisions}

    # Idempotency: reuse ChangeAnalysis row if retrying the same job.
    analysis = db.execute(
        select(ChangeAnalysis)
        .options(selectinload(ChangeAnalysis.items))
        .where(
            ChangeAnalysis.owner_id == job.owner_id,
            ChangeAnalysis.project_id == job.project_id,
            ChangeAnalysis.request_id == req.id,
            ChangeAnalysis.baseline_id == baseline.id,
        )
    ).scalar_one_or_none()
    if analysis is None:
        analysis = ChangeAnalysis(
            owner_id=job.owner_id,
            project_id=job.project_id,
            baseline_id=baseline.id,
            request_id=req.id,
            job_id=job.id,
        )
        db.add(analysis)
        db.flush()

    jobs_service.set_job_stage(db, job, "comparing_baseline")
    compare_prompt = load_prompt("change_compare", "v1")
    decisions_summary = "\n".join(
        f"- [{d.status}] {d.decision_text} (agreed: {d.selected_answer or 'none'})"
        for d in existing_decisions
    )
    requirements = (baseline.snapshot_json or {}).get("confirmed_requirements", [])
    references = [
        {key: item.get(key) for key in ("id", "code", "statement")} for item in requirements
    ]
    baseline_text = baseline.markdown + "\n\nRequirement references:\n" + json.dumps(
        references, ensure_ascii=False
    )
    compare_user = compare_prompt.user_template.format(
        fenced_baseline=fence_untrusted_text("approved_baseline", baseline_text),
        fenced_decisions=fence_untrusted_text(
            "existing_decisions", decisions_summary or "No prior decisions."
        ),
        fenced_message=fence_untrusted_text("follow_up_message", req.raw_text),
    )
    comparison: ChangeComparisonOutputDTO = runner.run_structured(
        db,
        job_id=job.id,
        project_id=job.project_id,
        owner_id=job.owner_id,
        stage="change_compare",
        prompt=compare_prompt,
        user_content=compare_user,
        response_schema=ChangeComparisonOutputDTO,
    )

    reopened_ids: set[str] = set(analysis.reopened_decision_ids_json)
    accepted_count = 0
    rejected_count = 0

    existing_item_sigs = {
        (it.change_type, it.summary.lower(), it.quote_text or "") for it in analysis.items
    }
    for cand in comparison.items:
        v_status, reason, matched_q, start_off, end_off = validate_change_quote(
            raw_text=req.raw_text,
            change_type=cand.change_type,
            quote=cand.quote,
        )
        reopened_uuid: uuid.UUID | None = None
        if v_status == "accepted" and cand.reopens_decision_text:
            key = " ".join(cand.reopens_decision_text.lower().split())
            prior = decisions_by_norm.get(key)
            if prior is not None:
                reopened_uuid = prior.id
                if prior.status == "resolved":
                    prior.status = "reopened"
                    prior.version += 1
                reopened_ids.add(str(prior.id))

        sig = (cand.change_type, cand.summary.strip().lower(), matched_q or "")
        if sig not in existing_item_sigs:
            existing_item_sigs.add(sig)
            db.add(
                ChangeItem(
                    change_analysis_id=analysis.id,
                    owner_id=job.owner_id,
                    change_type=cand.change_type,
                    baseline_ref=(cand.baseline_ref or "").strip() or None,
                    summary=cand.summary.strip(),
                    quote_text=matched_q,
                    start_offset=start_off,
                    end_offset=end_off,
                    validation_status=v_status,
                    rejection_reason=reason,
                    review_status="pending",
                    reopened_decision_id=reopened_uuid,
                )
            )
        if v_status == "accepted":
            accepted_count += 1
        else:
            rejected_count += 1

    # Re-run CDD on the follow-up message and surface ONLY brand-new or reopened decisions.
    jobs_service.set_job_stage(db, job, "cdd_proposing")
    project = db.get(Project, job.project_id)
    profile = profiles_service.get_profile(project.profile_key if project else None)
    propose_prompt = load_prompt("cdd_propose", "v1")
    propose_user = propose_prompt.user_template.format(
        profile_context=profiles_service.format_profile_context(profile),
        fenced_findings=fence_untrusted_text(
            "reviewed_findings",
            "Evaluate this follow-up change message against the approved baseline.",
        ),
        fenced_request=fence_untrusted_text("client_request", req.raw_text),
    )
    proposed: CDDProposeOutputDTO = runner.run_structured(
        db,
        job_id=job.id,
        project_id=job.project_id,
        owner_id=job.owner_id,
        stage="change_cdd_propose",
        prompt=propose_prompt,
        user_content=propose_user,
        response_schema=CDDProposeOutputDTO,
    )

    valid_cands = []
    for idx, c in enumerate(proposed.candidates):
        vc, _reason = cdd_service.validate_cdd_candidate(
            raw_text=req.raw_text,
            decision=c.decision,
            triggers=c.triggers,
            options=c.options,
            why_it_matters=c.why_it_matters,
            affects=c.affects,
            blocking=c.blocking,
            index=idx,
        )
        if vc is not None:
            valid_cands.append(vc)

    surviving = []
    if valid_cands:
        jobs_service.set_job_stage(db, job, "cdd_critiquing")

        critic_prompt = load_prompt("cdd_critic", "v1")
        payload_list = [
            {
                "candidate_index": vc.index,
                "decision": vc.decision,
                "triggers": [t.quote_text for t in vc.triggers],
                "options": vc.options,
                "why_it_matters": vc.why_it_matters,
                "affects": vc.affects,
                "blocking": vc.blocking,
            }
            for vc in valid_cands
        ]
        critic_user = critic_prompt.user_template.format(
            fenced_request=fence_untrusted_text("client_request", req.raw_text),
            fenced_candidates=fence_untrusted_text("candidates", json.dumps(payload_list)),
        )
        critic_out: CDDCriticOutputDTO = runner.run_structured(
            db,
            job_id=job.id,
            project_id=job.project_id,
            owner_id=job.owner_id,
            stage="change_cdd_critic",
            prompt=critic_prompt,
            user_content=critic_user,
            response_schema=CDDCriticOutputDTO,
            model=critic_model,
        )
        by_idx = {vc.index: vc for vc in valid_cands}
        for kept in critic_out.kept:
            orig = by_idx.get(kept.candidate_index)
            if orig is None:
                continue
            allowed = {t.quote_text.strip().lower() for t in orig.triggers}
            reval, _r = cdd_service.validate_cdd_candidate(
                raw_text=req.raw_text,
                decision=kept.decision,
                triggers=kept.triggers,
                options=kept.options,
                why_it_matters=kept.why_it_matters,
                affects=kept.affects,
                blocking=kept.blocking,
                index=kept.candidate_index,
                allowed_trigger_texts=allowed,
            )
            if reval is not None:
                surviving.append(reval)

    new_ids: set[str] = set(analysis.new_decision_ids_json)
    priorities = cdd_service.rank_decisions(
        [(v.blocking, len(v.affects), v.decision) for v in surviving]
    )
    for idx, vc in enumerate(surviving):
        norm_text = " ".join(vc.decision.lower().split())
        existing_match = decisions_by_norm.get(norm_text)
        if existing_match is not None:
            if existing_match.status == "resolved":
                existing_match.status = "reopened"
                existing_match.version += 1
            reopened_ids.add(str(existing_match.id))
            continue

        saved = cdd_service._persist_decision(
            db,
            req=req,
            job_id=job.id,
            decision_text=vc.decision,
            options=vc.options,
            why_it_matters=vc.why_it_matters,
            affects=vc.affects,
            blocking=vc.blocking,
            basis="ai_suggested",
            domain_rule_id=None,
            priority=priorities[idx],
            validation_status="accepted",
            rejection_reason=None,
            triggers=vc.triggers,
        )
        new_ids.add(str(saved.id))

    analysis.new_decision_ids_json = sorted(new_ids)
    analysis.reopened_decision_ids_json = sorted(reopened_ids)
    db.commit()
    return accepted_count, rejected_count


def list_change_analyses(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
) -> list[ChangeAnalysis]:
    projects_service.get_project(db, owner_id=owner_id, project_id=project_id)
    return list(
        db.execute(
            select(ChangeAnalysis)
            .options(selectinload(ChangeAnalysis.items))
            .where(ChangeAnalysis.owner_id == owner_id, ChangeAnalysis.project_id == project_id)
            .order_by(ChangeAnalysis.created_at.desc())
        )
        .scalars()
        .all()
    )


def get_change_analysis(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    analysis_id: uuid.UUID,
) -> ChangeAnalysis:
    analysis = db.execute(
        select(ChangeAnalysis)
        .options(selectinload(ChangeAnalysis.items))
        .where(
            ChangeAnalysis.id == analysis_id,
            ChangeAnalysis.project_id == project_id,
            ChangeAnalysis.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if analysis is None:
        raise NotFoundError("Change analysis")
    return analysis


def review_change_item(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    analysis_id: uuid.UUID,
    item_id: uuid.UUID,
    review_status: str,
    expected_version: int,
) -> ChangeItem:
    """Record human review of a change item. Never mutates an approved baseline."""
    get_change_analysis(db, owner_id=owner_id, project_id=project_id, analysis_id=analysis_id)
    item = db.execute(
        select(ChangeItem).where(
            ChangeItem.id == item_id,
            ChangeItem.change_analysis_id == analysis_id,
            ChangeItem.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Change item")
    if item.version != expected_version:
        raise ConflictError(
            "This change item was modified elsewhere. Refresh and try again.",
            code="version_conflict",
        )
    if review_status not in {"accepted", "dismissed"}:
        raise ValidationAppError("Review status must be 'accepted' or 'dismissed'.")
    if item.validation_status == "rejected" and review_status == "accepted":
        raise ValidationAppError("Validation-rejected change items cannot be accepted.")

    item.review_status = review_status
    item.version += 1
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="change_item",
        entity_id=item.id,
        action=f"reviewed_{review_status}",
        metadata={"change_type": item.change_type, "version": item.version},
    )
    db.commit()
    db.refresh(item)
    return item
