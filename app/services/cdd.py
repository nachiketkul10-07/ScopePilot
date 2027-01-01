"""Contextual Decision Discovery (CDD) pipeline and human decision review service."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai.prompts import fence_untrusted_text, load_prompt
from app.ai.runner import StructuredLLMRunner
from app.config import Settings
from app.errors import ConflictError, NotFoundError, ValidationAppError
from app.models.cdd import Decision
from app.models.entities import Project
from app.models.pipeline import ClientRequest, Finding, Job
from app.repositories import cdd as cdd_repo
from app.repositories import pipeline as pipeline_repo
from app.schemas.cdd import CDDCriticOutputDTO, CDDProposeOutputDTO
from app.services import audit as audit_service
from app.services import findings as findings_service
from app.services import jobs as jobs_service
from app.services import profiles as profiles_service
from app.services import requests as requests_service
from app.services.quote_validator import MatchedQuote, locate_verbatim_quote
from app.services.website_patterns import reference_patterns, website_category


@dataclass(frozen=True)
class ValidatedCandidate:
    index: int
    decision: str
    triggers: list[MatchedQuote]
    options: list[str]
    why_it_matters: str
    affects: list[str]
    blocking: bool


def _clean_distinct_items(items: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in items:
        text = " ".join(item.split()).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


def _decision_dedup_key(*, basis: str, decision_text: str, domain_rule_id: str | None) -> str:
    norm = " ".join(decision_text.lower().split())
    raw = f"{basis}::{domain_rule_id or ''}::{norm}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate_cdd_candidate(
    *,
    raw_text: str,
    decision: str,
    triggers: list[str],
    options: list[str],
    why_it_matters: str,
    affects: list[str],
    blocking: bool,
    index: int,
    allowed_trigger_texts: set[str] | None = None,
) -> tuple[ValidatedCandidate | None, str | None]:
    """Enforce deterministic section 6 CDD validation rules.

    When `allowed_trigger_texts` is provided (post-critic re-validation), any trigger not
    already present in the Stage-3 validated trigger pool is rejected so the critic cannot
    introduce new triggers.
    """
    cleaned_decision = " ".join(decision.split()).strip()
    if not cleaned_decision.endswith("?"):
        return None, "decision_not_phrased_as_question"

    cleaned_options = _clean_distinct_items(options)
    if len(cleaned_options) < 2:
        return None, "requires_at_least_two_distinct_options"

    cleaned_affects = _clean_distinct_items(affects)
    if not cleaned_affects:
        return None, "requires_at_least_one_affected_deliverable"

    cleaned_why = " ".join(why_it_matters.split()).strip()
    if not cleaned_why:
        return None, "missing_why_it_matters"

    non_empty_triggers = _clean_distinct_items(triggers)
    if not non_empty_triggers:
        return None, "missing_trigger_quote"

    matched_triggers: list[MatchedQuote] = []
    seen_spans: set[tuple[int, int]] = set()
    for trig in non_empty_triggers:
        if allowed_trigger_texts is not None and trig.lower() not in allowed_trigger_texts:
            return None, "critic_introduced_new_trigger"
        match = locate_verbatim_quote(raw_text, trig, role="primary")
        if match is None:
            return None, "trigger_quote_not_found_in_request"
        span = (match.start_offset, match.end_offset)
        if span not in seen_spans:
            seen_spans.add(span)
            matched_triggers.append(match)

    if not matched_triggers:
        return None, "missing_trigger_quote"

    return (
        ValidatedCandidate(
            index=index,
            decision=cleaned_decision,
            triggers=matched_triggers,
            options=cleaned_options,
            why_it_matters=cleaned_why,
            affects=cleaned_affects,
            blocking=blocking,
        ),
        None,
    )


def rank_decisions(items: list[tuple[bool, int, str]]) -> list[str]:
    """Return priority ('clarify_now' for top 5, 'decide_later' for rest) for parallel items.

    Sort order: blocking first, then descending number of affected deliverables,
    then alphabetical tie-break on decision text.
    """
    order = sorted(
        range(len(items)),
        key=lambda i: (not items[i][0], -items[i][1], items[i][2].lower()),
    )
    priorities = ["decide_later"] * len(items)
    for rank_idx, orig_idx in enumerate(order):
        if rank_idx < 5:
            priorities[orig_idx] = "clarify_now"
    return priorities


def match_profile_domain_rules(
    *,
    raw_text: str,
    profile_key: str | None,
) -> list[tuple[str, str, list[str], str, list[str], bool, list[MatchedQuote]]]:
    """Match curated JSON profile domain rules strictly via word-boundary keywords in raw_text."""
    profile = profiles_service.get_profile(profile_key)
    if profile is None:
        return []

    matched_rules: list[tuple[str, str, list[str], str, list[str], bool, list[MatchedQuote]]] = []
    for rule in profile.domain_rules:
        found_triggers: list[MatchedQuote] = []
        seen_spans: set[tuple[int, int]] = set()
        for keyword in rule.trigger_keywords:
            regex_match = re.search(rf"\b{re.escape(keyword)}\b", raw_text, flags=re.IGNORECASE)
            if regex_match is not None:
                start, end = regex_match.start(), regex_match.end()
                if (start, end) not in seen_spans:
                    seen_spans.add((start, end))
                    found_triggers.append(
                        MatchedQuote(
                            quote_text=raw_text[start:end],
                            start_offset=start,
                            end_offset=end,
                            role="primary",
                        )
                    )
                break
        if found_triggers:
            matched_rules.append(
                (
                    rule.id,
                    rule.decision,
                    list(rule.options),
                    rule.why_it_matters,
                    list(rule.affects),
                    rule.blocking,
                    found_triggers,
                )
            )
    return matched_rules


def _format_reviewed_findings(findings: list[Finding]) -> str:
    lines: list[str] = []
    for idx, f in enumerate(findings, start=1):
        quote_part = " | ".join(f'"{q.quote_text}"' for q in f.quotes)
        if quote_part:
            lines.append(f"{idx}. [{f.kind} / {f.certainty} / {f.review_status}] {f.statement} (quotes: {quote_part})")
        else:
            lines.append(f"{idx}. [{f.kind} / {f.certainty} / {f.review_status}] {f.statement} (no quote)")
    return "\n".join(lines)


def _persist_decision(
    db: Session,
    *,
    req: ClientRequest,
    job_id: uuid.UUID,
    decision_text: str,
    options: list[str],
    why_it_matters: str,
    affects: list[str],
    blocking: bool,
    basis: str,
    domain_rule_id: str | None,
    priority: str,
    validation_status: str,
    rejection_reason: str | None,
    triggers: list[MatchedQuote],
    by_key: dict[str, Decision] | None = None,
) -> Decision:
    dedup_key = _decision_dedup_key(
        basis=basis,
        decision_text=decision_text,
        domain_rule_id=domain_rule_id,
    )
    existing = by_key.get(dedup_key) if by_key is not None else cdd_repo.get_decision_by_dedup_key(
        db,
        request_id=req.id,
        dedup_key=dedup_key,
    )
    if existing is not None:
        return existing

    decision = cdd_repo.create_decision_with_triggers(
        db,
        owner_id=req.owner_id,
        project_id=req.project_id,
        request_id=req.id,
        job_id=job_id,
        decision_text=decision_text,
        options=options,
        why_it_matters=why_it_matters,
        affects=affects,
        blocking=blocking,
        basis=basis,
        domain_rule_id=domain_rule_id,
        priority=priority,
        validation_status=validation_status,
        rejection_reason=rejection_reason,
        dedup_key=dedup_key,
        triggers=[(t.quote_text, t.start_offset, t.end_offset) for t in triggers],
        flush=by_key is None,
    )
    if by_key is not None:
        by_key[dedup_key] = decision
    return decision


def enqueue_cdd_job(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID | None,
    settings: Settings,
) -> Job:
    """Validate prerequisites (≥1 reviewed finding) and idempotently enqueue a CDD job."""
    if request_id is None:
        all_reqs = requests_service.list_requests(db, owner_id=owner_id, project_id=project_id)
        if not all_reqs:
            raise ValidationAppError("Submit and review a client request before running CDD.")
        req = all_reqs[-1]
    else:
        req = requests_service.get_request(
            db,
            owner_id=owner_id,
            project_id=project_id,
            request_id=request_id,
        )

    reviewed = findings_service.list_reviewed_findings_for_request(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=req.id,
    )
    if not reviewed:
        raise ValidationAppError(
            "Review at least one finding (confirm, edit, or reclassify) before running CDD."
        )

    # Include hash of reviewed state so re-running after new reviews creates a fresh job.
    state_sig = hashlib.sha256(
        "|".join(f"{f.id}:{f.version}" for f in reviewed).encode("utf-8")
    ).hexdigest()[:12]
    job = jobs_service.enqueue_job(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=req.id,
        job_type="run_cdd",
        idempotency_key=f"run_cdd:{req.id}:{state_sig}",
        max_attempts=settings.job_max_attempts,
    )
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="job",
        entity_id=job.id,
        action="cdd_enqueued",
        metadata={"request_id": str(req.id), "reviewed_findings_count": len(reviewed)},
    )
    db.commit()
    return job


class EvidenceChanged(Exception):
    """A review changed the input while decision suggestions were in flight."""


def _decision_inputs(rows):
    # Confirmation alone does not change the meaning of a finding.
    return {row.id: (row.statement, row.kind, row.certainty) for row in rows}


def execute_run_cdd_job(
    db: Session,
    *,
    job: Job,
    runner: StructuredLLMRunner,
    critic_model: str | None = None,
    prefetched_research: dict | None = None,
    check_evidence: bool = False,
) -> tuple[int, int]:
    """Run full CDD: input -> propose -> validate -> critic -> re-validate -> rules -> rank."""
    if job.request_id is None:
        msg = "CDD job missing request_id."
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

    # Plan from all valid findings, including pending explicit requirements and gaps.
    inputs = select(Finding).where(
        Finding.owner_id == job.owner_id, Finding.project_id == job.project_id,
        Finding.request_id == req.id, Finding.validation_status == "accepted",
        Finding.review_status != "rejected",
    )
    reviewed = list(db.scalars(inputs.options(selectinload(Finding.quotes))))
    snapshot = _decision_inputs(reviewed)

    # Stage 2: Propose (LLM, ≤10 candidates or empty list).
    jobs_service.set_job_stage(db, job, "cdd_proposing")
    propose_prompt = load_prompt("cdd_propose", "v1")
    profile = profiles_service.get_profile(profile_key)
    category = website_category(req.raw_text, profile_key)
    research = (
        prefetched_research
        if prefetched_research is not None
        else runner.research_website_patterns(db, job=job, category=category)
    )
    if research["status"] != "researched":
        research = reference_patterns(category) or research
    audit_service.record_event(
        db, owner_id=job.owner_id, project_id=job.project_id, entity_type="project_meta",
        entity_id=job.project_id, action="website_patterns_reviewed",
        metadata={"website_research": {
            "category": category, "status": research["status"], "sources": research["sources"],
        }},
    )
    db.commit()
    propose_user = propose_prompt.user_template.format(
        profile_context=profiles_service.format_profile_context(profile),
        fenced_findings=fence_untrusted_text(
            "reviewed_findings", _format_reviewed_findings(reviewed)
        ),
        fenced_request=fence_untrusted_text("client_request", req.raw_text),
    )
    if research["summary"]:
        propose_user += "\n\n" + fence_untrusted_text("website_research", research["summary"])
    proposed: CDDProposeOutputDTO = runner.run_structured(
        db,
        job_id=job.id,
        project_id=job.project_id,
        owner_id=job.owner_id,
        stage="cdd_propose",
        prompt=propose_prompt,
        user_content=propose_user,
        response_schema=CDDProposeOutputDTO,
    )

    # Stage 3: Deterministic code validation.
    job.stage = "cdd_validating"
    stage3_valid: list[ValidatedCandidate] = []
    rejected_count = 0
    rejected_rows = []
    for idx, cand in enumerate(proposed.candidates):
        valid_cand, reason = validate_cdd_candidate(
            raw_text=req.raw_text,
            decision=cand.decision,
            triggers=cand.triggers,
            options=cand.options,
            why_it_matters=cand.why_it_matters,
            affects=cand.affects,
            blocking=cand.blocking,
            index=idx,
        )
        if valid_cand is None:
            rejected_rows.append(dict(
                req=req,
                job_id=job.id,
                decision_text=cand.decision,
                options=_clean_distinct_items(cand.options),
                why_it_matters=cand.why_it_matters,
                affects=_clean_distinct_items(cand.affects),
                blocking=cand.blocking,
                basis="ai_suggested",
                domain_rule_id=None,
                priority="decide_later",
                validation_status="rejected",
                rejection_reason=reason,
                triggers=[],
            ))
            rejected_count += 1
        else:
            stage3_valid.append(valid_cand)

    # Stage 4: Critic (second LLM call) + code re-validation (no new triggers allowed).
    surviving_ai: list[ValidatedCandidate] = []
    if stage3_valid:
        jobs_service.set_job_stage(db, job, "cdd_critiquing")
        candidate_payload = [
            {
                "candidate_index": vc.index,
                "decision": vc.decision,
                "triggers": [t.quote_text for t in vc.triggers],
                "options": vc.options,
                "why_it_matters": vc.why_it_matters,
                "affects": vc.affects,
                "blocking": vc.blocking,
            }
            for vc in stage3_valid
        ]
        critic_prompt = load_prompt("cdd_critic", "v1")
        critic_user = critic_prompt.user_template.format(
            fenced_request=fence_untrusted_text("client_request", req.raw_text),
            fenced_candidates=fence_untrusted_text(
                "candidates", json.dumps(candidate_payload, separators=(",", ":"), ensure_ascii=False)
            ),
        )
        critic_user += "\n\n" + fence_untrusted_text("reviewed_findings", _format_reviewed_findings(reviewed))
        critic_out: CDDCriticOutputDTO = runner.run_structured(
            db,
            job_id=job.id,
            project_id=job.project_id,
            owner_id=job.owner_id,
            stage="cdd_critic",
            prompt=critic_prompt,
            user_content=critic_user,
            response_schema=CDDCriticOutputDTO,
            model=critic_model,
        )

        by_index = {vc.index: vc for vc in stage3_valid}
        for removed in critic_out.removed:
            orig = by_index.get(removed.candidate_index)
            if orig is not None:
                rejected_rows.append(dict(
                    req=req,
                    job_id=job.id,
                    decision_text=orig.decision,
                    options=orig.options,
                    why_it_matters=orig.why_it_matters,
                    affects=orig.affects,
                    blocking=orig.blocking,
                    basis="ai_suggested",
                    domain_rule_id=None,
                    priority="decide_later",
                    validation_status="critic_removed",
                    rejection_reason=removed.reason.strip(),
                    triggers=orig.triggers,
                ))
                rejected_count += 1

        # Re-validate every kept/merged candidate in code; critic may NOT introduce new triggers.
        for kept in critic_out.kept:
            orig = by_index.get(kept.candidate_index)
            if orig is None:
                rejected_count += 1
                continue
            allowed_triggers = {t.quote_text.strip().lower() for t in orig.triggers}
            for merged_idx in kept.merged_from_indices:
                merged_orig = by_index.get(merged_idx)
                if merged_orig is not None:
                    allowed_triggers.update(
                        t.quote_text.strip().lower() for t in merged_orig.triggers
                    )

            revalidated, reason = validate_cdd_candidate(
                raw_text=req.raw_text,
                decision=kept.decision,
                triggers=kept.triggers,
                options=kept.options,
                why_it_matters=kept.why_it_matters,
                affects=kept.affects,
                blocking=kept.blocking,
                index=kept.candidate_index,
                allowed_trigger_texts=allowed_triggers,
            )
            if revalidated is None:
                rejected_rows.append(dict(
                    req=req,
                    job_id=job.id,
                    decision_text=kept.decision,
                    options=_clean_distinct_items(kept.options),
                    why_it_matters=kept.why_it_matters,
                    affects=_clean_distinct_items(kept.affects),
                    blocking=kept.blocking,
                    basis="ai_suggested",
                    domain_rule_id=None,
                    priority="decide_later",
                    validation_status="rejected",
                    rejection_reason=reason,
                    triggers=[],
                ))
                rejected_count += 1
            else:
                surviving_ai.append(revalidated)

    # Curated domain rules from optional profile (basis='domain_rule' set by code).
    domain_matches = match_profile_domain_rules(raw_text=req.raw_text, profile_key=profile_key)

    # Stage 5: Rank combined accepted decisions (blocking first, then len(affects)).
    job.stage = "cdd_ranking"
    if check_evidence:
        current = db.scalars(inputs.with_for_update().execution_options(populate_existing=True))
        if snapshot != _decision_inputs(current):
            raise EvidenceChanged
    by_key = {row.dedup_key: row for row in db.scalars(select(Decision).where(
        Decision.owner_id == job.owner_id, Decision.request_id == req.id,
    ))}
    for rejected in rejected_rows:
        _persist_decision(db, by_key=by_key, **rejected)
    rank_inputs: list[tuple[bool, int, str]] = [
        (vc.blocking, len(vc.affects), vc.decision) for vc in surviving_ai
    ]
    for _rid, dtext, _opts, _why, affects, blocking, _trigs in domain_matches:
        rank_inputs.append((blocking, len(affects), dtext))
    priorities = rank_decisions(rank_inputs)

    accepted_count = 0
    for idx, vc in enumerate(surviving_ai):
        _persist_decision(
            db,
            by_key=by_key,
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
        accepted_count += 1

    offset = len(surviving_ai)
    for d_idx, (rule_id, dtext, opts, why, affects, blocking, trigs) in enumerate(domain_matches):
        _persist_decision(
            db,
            by_key=by_key,
            req=req,
            job_id=job.id,
            decision_text=dtext,
            options=opts,
            why_it_matters=why,
            affects=affects,
            blocking=blocking,
            basis="domain_rule",
            domain_rule_id=rule_id,
            priority=priorities[offset + d_idx],
            validation_status="accepted",
            rejection_reason=None,
            triggers=trigs,
        )
        accepted_count += 1

    if check_evidence:
        db.flush()  # Publish the decisions, work links and completion status together.
    else:
        db.commit()
    return accepted_count, rejected_count


def create_manual_decision(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    request_id: uuid.UUID,
    decision_text: str,
    options: list[str],
    why_it_matters: str,
    affects: list[str],
    blocking: bool = False,
    trigger_quote: str | None = None,
) -> Decision:
    """Allow users to add a decision manually (basis='user_added' set by code)."""
    req = requests_service.get_request(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
    )
    cleaned_decision = " ".join(decision_text.split()).strip()
    if not cleaned_decision.endswith("?"):
        raise ValidationAppError("A decision must be phrased as a question ending with '?'.")
    cleaned_options = _clean_distinct_items(options)
    if len(cleaned_options) < 2:
        raise ValidationAppError("Provide at least 2 distinct non-empty options.")
    cleaned_affects = _clean_distinct_items(affects)
    if not cleaned_affects:
        raise ValidationAppError("List at least 1 affected deliverable.")

    triggers: list[MatchedQuote] = []
    if trigger_quote and trigger_quote.strip():
        matched = locate_verbatim_quote(req.raw_text, trigger_quote, role="primary")
        if matched is None:
            raise ValidationAppError("Optional trigger quote was not found verbatim in request.")
        triggers.append(matched)

    dedup_raw = f"user_added::{cleaned_decision.lower()}::{uuid.uuid4().hex}"
    dedup_key = hashlib.sha256(dedup_raw.encode("utf-8")).hexdigest()
    decision = cdd_repo.create_decision_with_triggers(
        db,
        owner_id=owner_id,
        project_id=project_id,
        request_id=request_id,
        job_id=None,
        decision_text=cleaned_decision,
        options=cleaned_options,
        why_it_matters=why_it_matters.strip(),
        affects=cleaned_affects,
        blocking=blocking,
        basis="user_added",
        domain_rule_id=None,
        priority="clarify_now" if blocking else "decide_later",
        validation_status="accepted",
        rejection_reason=None,
        dedup_key=dedup_key,
        triggers=[(t.quote_text, t.start_offset, t.end_offset) for t in triggers],
        review_status="accepted",
    )
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="decision",
        entity_id=decision.id,
        action="created_manual",
        metadata={"basis": "user_added", "blocking": blocking},
    )
    db.commit()
    return (
        cdd_repo.get_decision_for_owner(
            db, owner_id=owner_id, project_id=project_id, decision_id=decision.id
        )
        or decision
    )


def review_decision(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    decision_id: uuid.UUID,
    action: str,
    expected_version: int,
    decision_text: str | None = None,
    options: list[str] | None = None,
    why_it_matters: str | None = None,
    affects: list[str] | None = None,
    blocking: bool | None = None,
    dismiss_reason: str | None = None,
    selected_answer: str | None = None,
    answer_note: str | None = None,
    answer_source: str | None = None,
) -> Decision:
    """Human review: accept, edit, dismiss (reason required), not_applicable, or record answer."""
    decision = cdd_repo.get_decision_for_owner(
        db,
        owner_id=owner_id,
        project_id=project_id,
        decision_id=decision_id,
    )
    if decision is None:
        raise NotFoundError("Decision")
    if decision.version != expected_version:
        raise ConflictError(
            "This decision was updated elsewhere. Refresh and try again.",
            code="version_conflict",
        )
    if decision.validation_status != "accepted":
        raise ValidationAppError("Rejected or critic-removed decisions cannot be accepted.")

    if action == "accept":
        decision.review_status = "accepted"
        decision.dismiss_reason = None
    elif action == "edit":
        if decision_text is not None:
            cleaned = " ".join(decision_text.split()).strip()
            if not cleaned.endswith("?"):
                raise ValidationAppError("Decision text must end with '?'.")
            decision.decision_text = cleaned
        if options is not None:
            cleaned_opts = _clean_distinct_items(options)
            if len(cleaned_opts) < 2:
                raise ValidationAppError("Provide at least 2 distinct non-empty options.")
            decision.options_json = cleaned_opts
        if why_it_matters is not None and why_it_matters.strip():
            decision.why_it_matters = why_it_matters.strip()
        if affects is not None:
            cleaned_affects = _clean_distinct_items(affects)
            if not cleaned_affects:
                raise ValidationAppError("Provide at least 1 affected deliverable.")
            decision.affected_labels_json = cleaned_affects
        if blocking is not None:
            decision.blocking = blocking
        decision.is_user_edited = True
        decision.review_status = "edited"
    elif action == "dismiss":
        cleaned_reason = (dismiss_reason or "").strip()
        if not cleaned_reason:
            raise ValidationAppError("A reason is required when dismissing a decision.")
        decision.review_status = "dismissed"
        decision.dismiss_reason = cleaned_reason
    elif action == "not_applicable":
        decision.review_status = "not_applicable"
        decision.dismiss_reason = (dismiss_reason or "").strip() or None
    elif action == "answer":
        cleaned_answer = (selected_answer or "").strip()
        if not cleaned_answer:
            raise ValidationAppError("Select or enter a confirmed answer.")
        decision.selected_answer = cleaned_answer
        decision.answer_note = (answer_note or "").strip() or None
        decision.answer_source = answer_source or "user_confirmed"
        decision.status = "resolved"
        if decision.review_status == "pending":
            decision.review_status = "accepted"
    else:
        raise ValidationAppError(f"Unsupported decision review action: {action}.")

    decision.version += 1
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="decision",
        entity_id=decision.id,
        action=f"reviewed_{action}",
        metadata={
            "review_status": decision.review_status,
            "status": decision.status,
            "version": decision.version,
        },
    )
    db.commit()
    db.refresh(decision)
    return decision
