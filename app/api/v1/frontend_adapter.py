"""Compatibility API adapter serving the ScopePilot React frontend on top of real services.

All routes delegate directly to ScopePilot's real SQLAlchemy models, services, and
deterministic quote/dependency validators without modifying existing /api/v1/projects/*
routes or database schemas.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import defaultdict
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.ai.base import LLMError, LLMRateLimitError
from app.ai.prompts import fence_untrusted_text, load_prompt
from app.ai.providers.gemini import GeminiProvider
from app.ai.runner import StructuredLLMRunner
from app.api.deps import require_workspace
from app.config import Settings, get_settings
from app.db.base import utcnow
from app.db.session import get_db, has_override_engine
from app.errors import AppError, RateLimitError
from app.models.cdd import Decision, DecisionTrigger
from app.models.changes import ChangeAnalysis, ChangeItem
from app.models.entities import AuditEvent, Project
from app.models.pipeline import ClientRequest, Finding, FindingQuote, Job
from app.models.scope import BriefDraft, DecisionWorkItemLink, ScopeBaseline, WorkItem
from app.repositories import pipeline as pipeline_repo
from app.repositories.cdd import create_decision_with_triggers, decision_ids_using_rejected_evidence, rejected_trigger_ids
from app.services.gap_decisions import decision_topic, gap_question
from app.services.website_patterns import website_category
from app.services.question_clarity import example_answer, needs_text_answer
from app.services import audit as audit_service
from app.services import acceptance_criteria as criteria_service
from app.services import brief_summary as summary_service
from app.services import baselines as baselines_service
from app.services import brief as brief_service
from app.services.work_item_labels import conflicting_size_answers, work_item_key
from app.services import cdd as cdd_service
from app.services import changes as changes_service
from app.services import dependencies as deps_service
from app.services import findings as findings_service
from app.services import jobs as jobs_service
from app.services import pipeline as pipeline_service
from app.services import projects as projects_service
from app.services import requests as requests_service
from app.services.quote_validator import locate_verbatim_quote, validate_finding_quotes
from app.services.severity import assess_finding
from app.services.technical_specificity import evaluate_technical_specificity
from app.services.wde import WDEVariable, evaluate_workflow_divergence
from app.services.workspace import WorkspaceContext

router = APIRouter(tags=["frontend-adapter"])

DEMO_PROJECT_TITLE = "Hearth & Crumb Bakery — Festival Ordering Site"
DEMO_CLIENT_NAME = "Hearth & Crumb Bakery"
DEMO_REQUEST_TEXT = (
    "I need a website where customers can order cakes and pay online. "
    "Keep it simple, and I want it before the festival season."
)
PACK_VERSION = "ecommerce-cdd-v1.0"
WORKFLOW_CAP = 64
CLIENT_QUESTION_CAP = 3

# --- Request payloads ---


class FrontendCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    client_name: str = Field(default="Client", max_length=120)
    text: str = Field(min_length=1)
    profile: str | None = Field(default="ecommerce")


class FrontendManualFindingPayload(BaseModel):
    type: str = "feature"
    status: Literal["confirmed", "unclear", "missing"] = "confirmed"
    statement: str = Field(min_length=1, max_length=600)
    explanation: str | None = None
    quote: str | None = None


class FrontendReviewFindingPayload(BaseModel):
    action: Literal["confirm", "edit", "dismiss", "reject", "reopen"]
    row_version: int = Field(ge=1)
    statement: str | None = None
    explanation: str | None = None
    status: str | None = None
    type: str | None = None


class FrontendUpdateDecisionPayload(BaseModel):
    action: Literal["answer", "dismiss", "reopen"]
    answer: str | None = None
    row_version: int = Field(ge=1)


class SuggestedClarification(BaseModel):
    answer: str = Field(min_length=1, max_length=500)


class SuggestClarificationPayload(BaseModel):
    draft_answer: str = Field(default="", max_length=500)


class FrontendCriterionPayload(BaseModel):
    finding_id: str | None = None
    finding_code: str | None = None
    decision_id: str | None = None
    decision_code: str | None = None
    given_text: str = ""
    when_text: str = ""
    then_text: str = ""
    status: str | None = None


class FrontendApproveBaselinePayload(BaseModel):
    title: str | None = None
    objective: str | None = None
    assumptions: list[str] | None = None
    scope_constraints: list[str] | None = None
    non_functional_requirements: list[str] | None = None
    acceptance_criteria: list[FrontendCriterionPayload] | None = None
    confirm: StrictBool


class FrontendComparePayload(BaseModel):
    message: str = Field(min_length=1)


class FrontendReviewChangePayload(BaseModel):
    verdict: Literal["accepted", "rejected", "deferred", "proposed"]
    rationale: str | None = None
    timeline_note: str | None = None
    budget_note: str | None = None
    row_version: int = Field(ge=1)


class FrontendApplyChangesPayload(BaseModel):
    request_id: str
    change_ids: list[str] = Field(min_length=1)
    summary: str | None = None


# --- Helpers ---


def _api_error(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    det = details or {}
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "details": det,
            "error": {"code": code, "message": message, "details": det},
        },
    )


def _parse_uuid(raw: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def _normalize_profile_key(profile: str | None) -> str | None:
    if profile in {"ecommerce", "booking", "education_portal"}:
        return profile
    return None


def _kind_to_frontend_type(kind: str) -> str:
    mapping = {
        "goal": "objective",
        "feature": "feature",
        "deliverable": "deliverable",
        "constraint": "constraint",
        "date": "date",
        "responsibility": "responsibility",
        "dependency": "constraint",
        "acceptance_criteria": "feature",
        "vague_wording": "constraint",
        "missing_info": "responsibility",
        "contradiction": "constraint",
        "duplicate": "feature",
    }
    return mapping.get(kind, "feature")


def _frontend_type_to_kind(ftype: str) -> str:
    mapping = {
        "objective": "goal",
        "feature": "feature",
        "deliverable": "deliverable",
        "constraint": "constraint",
        "date": "date",
        "responsibility": "responsibility",
    }
    return mapping.get(ftype, "feature")


def _review_status_to_frontend(review_status: str) -> str:
    mapping = {
        "pending": "suggested",
        "confirmed": "confirmed",
        "edited": "edited",
        "reclassified": "edited",
        "rejected": "rejected",
    }
    return mapping.get(review_status, "suggested")


def _option_key(label: str, idx: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
    return slug[:40] if slug else f"option_{idx + 1}"


def _build_option_meta(label: str, idx: int, decision: Decision) -> dict[str, Any]:
    low = label.lower()
    if decision.domain_rule_id == "ecom_payment_timing":
        if "full" in low or ("online" in low and "later" not in low and "delivery" not in low):
            return {
                "key": _option_key(label, idx),
                "label": label,
                "description": (
                    "Customers pay the full amount when they order."
                ),
                "impact_summary": (
                    "The website needs online payment, receipts, and a way to handle refunds."
                ),
                "deliverable_effects": {"Payment & Checkout": "safe", "Order Confirmation": "safe"},
            }
        if "deposit" in low:
            return {
                "key": _option_key(label, idx),
                "label": label,
                "description": (
                    "Customers pay part online and the rest at pickup or delivery."
                ),
                "impact_summary": (
                    "The website needs to track how much each customer still owes."
                ),
                "deliverable_effects": {"Payment & Checkout": "safe", "Order Confirmation": "safe"},
            }
        return {
            "key": _option_key(label, idx),
            "label": label,
            "description": (
                "Confirm the order online first and collect payment when the cake is handed over."
            ),
            "impact_summary": (
                "Staff need a way to mark orders as paid after pickup or delivery."
            ),
            "deliverable_effects": {"Payment & Checkout": "safe", "Order Confirmation": "safe"},
        }
    return {
        "key": _option_key(label, idx),
        "label": label,
        "description": "",
        "impact_summary": "",
        "deliverable_effects": {},
    }


def _resolve_project(
    db: Session,
    owner_id: uuid.UUID,
    raw_id: str,
) -> Project | None:
    parsed = _parse_uuid(raw_id)
    if parsed is None:
        return None
    project = db.execute(
        select(Project).where(Project.id == parsed, Project.owner_id == owner_id)
    ).scalar_one_or_none()
    if project is not None:
        return project
    req = db.execute(
        select(ClientRequest).where(ClientRequest.id == parsed, ClientRequest.owner_id == owner_id)
    ).scalar_one_or_none()
    if req is not None:
        return db.execute(
            select(Project).where(Project.id == req.project_id, Project.owner_id == owner_id)
        ).scalar_one_or_none()
    return None


def _get_initial_request(
    db: Session, owner_id: uuid.UUID, project_id: uuid.UUID
) -> ClientRequest | None:
    return db.execute(
        select(ClientRequest)
        .where(ClientRequest.owner_id == owner_id, ClientRequest.project_id == project_id)
        .order_by(ClientRequest.sequence_no.asc())
        .limit(1)
    ).scalar_one_or_none()


def _latest_entity_metadata(
    db: Session,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    entity_type: str,
) -> dict[uuid.UUID, dict[str, Any]]:
    events = (
        db.execute(
            select(AuditEvent)
            .where(
                AuditEvent.owner_id == owner_id,
                AuditEvent.project_id == project_id,
                AuditEvent.entity_type == entity_type,
            )
            .order_by(AuditEvent.created_at.asc())
        )
        .scalars()
        .all()
    )
    merged: dict[uuid.UUID, dict[str, Any]] = {}
    for ev in events:
        if ev.entity_id is None:
            continue
        cur = merged.setdefault(ev.entity_id, {})
        cur.update(ev.metadata_json or {})
    return merged


def _project_meta(db: Session, owner_id: uuid.UUID, project_id: uuid.UUID) -> dict[str, Any]:
    events = (
        db.execute(
            select(AuditEvent)
            .where(
                AuditEvent.owner_id == owner_id,
                AuditEvent.project_id == project_id,
                AuditEvent.entity_type == "project_meta",
            )
            .order_by(AuditEvent.created_at.asc())
        )
        .scalars()
        .all()
    )
    meta: dict[str, Any] = {}
    for ev in events:
        meta.update(ev.metadata_json or {})
    return meta


def _serialize_finding(
    finding: Finding,
    idx: int,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    m = meta or {}
    spans = [
        {
            "id": str(q.id),
            "start_pos": q.start_offset,
            "end_pos": q.end_offset,
            "quote": q.quote_text,
            "is_valid": True,
        }
        for q in finding.quotes
    ]
    is_contradiction = finding.kind == "contradiction"
    explanation = m.get("explanation")
    if not explanation:
        if finding.kind == "vague_wording":
            explanation = "Phrase is subjective and needs measurable scope criteria."
        elif finding.kind == "missing_info":
            explanation = "This essential detail does not appear in the client's message."
        elif is_contradiction:
            explanation = "Two passages in the request conflict and need clarification."
        elif finding.rejection_reason:
            explanation = finding.rejection_reason
    assessment = assess_finding(
        certainty=finding.certainty,
        kind=m.get("frontend_type") or _kind_to_frontend_type(finding.kind),
        has_valid_quote=bool(spans),
        is_contradiction=is_contradiction,
        validation_status=finding.validation_status,
    )
    tech_spec = [
        {
            "term": item.term,
            "state": item.state,
            "missing_details": item.missing_details,
            "note": item.note,
        }
        for item in evaluate_technical_specificity(
            f"{finding.statement} {' '.join(s['quote'] for s in spans)}"
        )
    ]
    return {
        "id": str(finding.id),
        "request_id": str(finding.project_id),
        "code": m.get("code") or f"E-{idx:02d}",
        "type": m.get("frontend_type") or _kind_to_frontend_type(finding.kind),
        "status": finding.certainty,
        "statement": finding.statement,
        "explanation": explanation,
        "basis": "user_added" if finding.is_user_added else "source_quote",
        "review_state": m.get("review_state") or _review_status_to_frontend(finding.review_status),
        "contradiction": is_contradiction,
        "contradiction_note": explanation if is_contradiction else None,
        "severity": assessment.severity,
        "confidence": assessment.confidence,
        "severity_reason": assessment.severity_reason,
        "confidence_reason": assessment.confidence_reason,
        "low_priority_candidate": assessment.low_priority_candidate,
        "technical_specificity": tech_spec,
        "fingerprint": finding.dedup_key[:16],
        "row_version": finding.version,
        "created_at": finding.created_at.isoformat(),
        "spans": spans,
    }


def _list_project_findings(
    db: Session,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    prefetched_findings: list[Finding] | None = None,
) -> list[dict[str, Any]]:
    rows = prefetched_findings if prefetched_findings is not None else _load_project_findings(db, owner_id, project_id)
    meta_map = _latest_entity_metadata(db, owner_id, project_id, "finding_meta")
    accepted = [f for f in rows if f.validation_status == "accepted"]
    return [_serialize_finding(f, i + 1, meta_map.get(f.id)) for i, f in enumerate(accepted)]


def _load_project_findings(db: Session, owner_id: uuid.UUID, project_id: uuid.UUID) -> list[Finding]:
    return list(db.execute(select(Finding).options(joinedload(Finding.quotes)).where(
        Finding.owner_id == owner_id, Finding.project_id == project_id,
    ).order_by(Finding.created_at.asc())).unique().scalars().all())


def _load_graph_decisions(db: Session, owner_id: uuid.UUID, project_id: uuid.UUID) -> list[Decision]:
    return list(db.execute(select(Decision).options(joinedload(Decision.triggers)).where(
        Decision.owner_id == owner_id, Decision.project_id == project_id,
    ).order_by(Decision.blocking.desc(), Decision.created_at.asc()).execution_options(populate_existing=True)).unique().scalars().all())


def _ensure_work_items_for_decisions(
    db: Session,
    owner_id: uuid.UUID,
    project: Project,
    excluded_decision_ids: set[uuid.UUID] | None = None,
    prefetched_decisions: list[Decision] | None = None,
    prefetched_items: list[WorkItem] | None = None,
    commit: bool = True,
) -> bool:
    """Idempotently materialize WorkItem + DecisionWorkItemLink rows from real decisions."""
    if excluded_decision_ids is None:
        excluded_decision_ids = decision_ids_using_rejected_evidence(
            db, owner_id=owner_id, project_id=project.id
        )
    if prefetched_decisions is not None:
        dec_rows = [d for d in prefetched_decisions if d.id not in excluded_decision_ids]
    else:
        dec_rows = db.execute(
            select(Decision).where(
                Decision.owner_id == owner_id,
                Decision.project_id == project.id,
                Decision.validation_status == "accepted",
                Decision.id.not_in(excluded_decision_ids),
            )
        ).scalars().all()
    existing_wis = prefetched_items if prefetched_items is not None else deps_service.load_work_items(
        db, owner_id=owner_id, project_id=project.id)
    wi_by_title: dict[str, WorkItem] = {}
    work_ids_by_title: dict[str, set[uuid.UUID]] = {}
    for work in existing_wis:
        key = work.title.strip().casefold() if work.is_user_added else work_item_key(work.title)
        wi_by_title.setdefault(key, work)
        work_ids_by_title.setdefault(key, set()).add(work.id)

    existing_links = {
        (lnk.decision_id, lnk.work_item_id)
        for item in existing_wis for lnk in item.links
    }

    changed = False
    for dec in dec_rows:
        for raw_label in dec.affected_labels_json or []:
            label = " ".join(str(raw_label).split()).strip()
            if not label:
                continue
            key = work_item_key(label)
            wi = wi_by_title.get(key)
            if wi is None:
                wi = WorkItem(
                    id=uuid.uuid4(),
                    owner_id=owner_id,
                    project_id=project.id,
                    title=label[:200],
                    description=f"Affected by decision: {dec.decision_text}",
                    is_user_added=False,
                )
                db.add(wi)
                wi_by_title[key] = wi
                work_ids_by_title[key] = {wi.id}
                changed = True

            if not any((dec.id, work_id) in existing_links for work_id in work_ids_by_title[key]):
                is_verified_rule = dec.basis == "domain_rule" and dec.blocking
                db.add(
                    DecisionWorkItemLink(
                        owner_id=owner_id,
                        project_id=project.id,
                        decision_id=dec.id,
                        work_item_id=wi.id,
                        link_basis="domain_rule" if dec.basis == "domain_rule" else "ai_suggested",
                        review_status="verified" if is_verified_rule else "unverified",
                    )
                )
                existing_links.add((dec.id, wi.id))
                changed = True

    if changed and commit:
        db.commit()
    return changed


def _ensure_gap_questions_and_core_work(
    db: Session,
    owner_id: uuid.UUID,
    project: Project,
    *,
    excluded: set[uuid.UUID] | None = None,
    prefetched_req: ClientRequest | None = None,
    prefetched_decisions: list[Decision] | None = None,
    prefetched_findings: list[Finding] | None = None,
) -> tuple[bool, bool]:
    """Fill gaps left by CDD without repeating existing questions or inventing quotes."""
    req = prefetched_req if prefetched_req is not None else _get_initial_request(db, owner_id, project.id)
    if req is None:
        return False, False
    booking = bool(re.search(r"\b(?:booking|booked|schedul\w*|appointment\w*)\b|\bbook\s+(?:an?|their|your|a time)\b", req.raw_text, re.I))
    raw_findings = prefetched_findings if prefetched_findings is not None else _load_project_findings(db, owner_id, project.id)
    findings = [f for f in raw_findings if f.validation_status == "accepted" and f.review_status != "rejected"]
    decisions = (
        prefetched_decisions
        if prefetched_decisions is not None
        else db.scalars(select(Decision).where(
            Decision.owner_id == owner_id, Decision.project_id == project.id,
            Decision.validation_status == "accepted",
        )).all()
    )
    if excluded is None:
        excluded = decision_ids_using_rejected_evidence(db, owner_id=owner_id, project_id=project.id)
    covered = {decision_topic(d.decision_text) for d in decisions if d.id not in excluded}
    existing_by_key = {d.dedup_key: d for d in decisions}
    existing_questions = {d.decision_text.strip().casefold() for d in decisions if d.id not in excluded and d.affected_labels_json}
    changed = False
    for finding in findings:
        if finding.certainty not in {"missing", "unclear"}:
            continue
        key = f"gap:{finding.id}"
        topic, question, options, affects = gap_question(finding.statement, booking)
        existing = existing_by_key.get(key)
        # A previous generic answer may cover only part of a compound gap.
        # Keep that answer and ask the remaining concrete detail separately.
        # Preserve prior answers and ask the revised question if the finding needs more detail.
        if existing and existing.decision_text != question and existing.status == "resolved":
            details_key = key + ":details"
            existing = existing_by_key.get(details_key)
            key = details_key
            if existing and existing.status == "resolved" and existing.decision_text != question:
                key = f"gap:{finding.id}:q{hashlib.sha256(question.encode()).hexdigest()[:10]}"
                existing = existing_by_key.get(key)
        if existing is not None:
            if existing.status != "resolved" and existing.decision_text != question:
                existing.decision_text = question
                existing.original_text = question
                existing.options_json = options
                existing.affected_labels_json = affects
                existing.version += 1
                changed = True
                expected_labels = {work_item_key(label) for label in affects}
                links = db.execute(
                    select(DecisionWorkItemLink, WorkItem)
                    .join(WorkItem, WorkItem.id == DecisionWorkItemLink.work_item_id)
                    .where(DecisionWorkItemLink.decision_id == existing.id,
                           DecisionWorkItemLink.review_status == "unverified")
                ).all()
                for link, item in links:
                    if work_item_key(item.title) not in expected_labels:
                        db.delete(link)
            elif not existing.affected_labels_json:
                existing.affected_labels_json = affects
                if existing.status != "resolved":
                    existing.decision_text = question
                    existing.options_json = options
                existing.version += 1
                changed = True
            elif existing.status != "resolved" and existing.options_json != options:
                existing.options_json = options
                existing.decision_text = question
                existing.original_text = question
                existing.version += 1
                changed = True
            continue
        # Reuse only an equivalent question, not a broad shared topic.
        if topic == "fulfillment" and question.casefold() in existing_questions:
            continue
        create_decision_with_triggers(
            db, owner_id=owner_id, project_id=project.id, request_id=finding.request_id, job_id=None,
            decision_text=question, options=options, why_it_matters="This detail is still unclear or missing.",
            affects=affects, blocking=False, basis="ai_suggested", domain_rule_id=None,
            priority="clarify_now", validation_status="accepted", rejection_reason=None,
            dedup_key=key, triggers=[],
        )
        if topic:
            covered.add(topic)
        existing_questions.add(question.casefold())
        changed = True

    # A booking website needs an appointment flow even when the extractor
    # overlooks a particular gap. Use the actual scheduling requirement as
    # the supporting quote for these optional, non-blocking design questions.
    booking_finding = next((
        finding for finding in findings
        if finding.certainty == "confirmed" and finding.quotes
        and re.search(r"\b(?:booking|booked|schedul\w*|appointment\w*)\b", finding.statement, re.I)
    ), None)
    if booking and booking_finding is not None:
        booking_questions = [
            ("schedule", "How should customers choose an appointment time?",
             ["Choose an available time slot", "Request a preferred date for staff to confirm"],
             ["Appointment scheduling", "Booking form design"],
             r"\b(?:instant booking|fixed time slots?|staff confirm|manual approval|preferred date)\b"),
            ("packages", "What services or packages should customers be able to book?",
             ["One standard service", "Choose from multiple packages"],
             ["Service selection", "Booking form design"],
             r"\b(?:one standard service|multiple packages|service packages?|service options?)\b"),
        ]
        for topic, question, options, affects, already_answered in booking_questions:
            key = f"planning:{topic}:{booking_finding.id}"
            if topic in covered or key in existing_by_key or re.search(already_answered, req.raw_text, re.I):
                continue
            create_decision_with_triggers(
                db, owner_id=owner_id, project_id=project.id, request_id=req.id, job_id=None,
                decision_text=question, options=options,
                why_it_matters="The answer changes how the booking website will work.",
                affects=affects, blocking=False, basis="ai_suggested", domain_rule_id=None,
                priority="clarify_now", validation_status="accepted", rejection_reason=None,
                dedup_key=key,
                triggers=[(quote.quote_text, quote.start_offset, quote.end_offset)
                          for quote in booking_finding.quotes[:1]],
            )
            covered.add(topic)
            changed = True

    if changed:
        db.commit()
    return booking, changed


def _build_decisions_workspace(
    db: Session,
    owner_id: uuid.UUID,
    project: Project,
    all_findings: list[dict[str, Any]] | None = None,
    *,
    project_meta: dict[str, Any] | None = None,
    prefetched_req: ClientRequest | None = None,
) -> dict[str, Any]:
    project_id = project.id
    raw_findings = _load_project_findings(db, owner_id, project_id)
    rejected_findings = {f.id for f in raw_findings if f.review_status == "rejected"}
    source_findings = all_findings if all_findings is not None else _list_project_findings(
        db, owner_id, project_id, raw_findings)
    excluded_decisions = decision_ids_using_rejected_evidence(
        db, owner_id=owner_id, project_id=project_id, rejected_finding_ids=rejected_findings,
    )
    all_decisions = _load_graph_decisions(db, owner_id, project_id)
    booking, gaps_changed = _ensure_gap_questions_and_core_work(
        db,
        owner_id,
        project,
        excluded=excluded_decisions,
        prefetched_req=prefetched_req,
        prefetched_decisions=[d for d in all_decisions if d.validation_status == "accepted"],
        prefetched_findings=raw_findings,
    )
    if gaps_changed:
        all_decisions = _load_graph_decisions(db, owner_id, project_id)
    items = deps_service.load_work_items(db, owner_id=owner_id, project_id=project_id)
    links_changed = _ensure_work_items_for_decisions(
        db,
        owner_id,
        project,
        excluded_decisions,
        prefetched_decisions=[d for d in all_decisions if d.validation_status == "accepted"],
        prefetched_items=items,
    )
    if links_changed:
        items = deps_service.load_work_items(db, owner_id=owner_id, project_id=project_id)
        all_decisions = _load_graph_decisions(db, owner_id, project_id)
    findings = [
        f for f in source_findings
        if f["review_state"] not in {"rejected", "dismissed"}
    ]
    dec_rows = [d for d in all_decisions if d.validation_status == "accepted"]
    wi_views = deps_service.compute_work_item_views(
        items, {d.id: d for d in all_decisions}, excluded_decisions, rejected_findings,
        group_equivalent_titles=True,
    )

    dec_code_map: dict[uuid.UUID, str] = {}
    dec_by_id: dict[uuid.UUID, Decision] = {}
    decisions_out: list[dict[str, Any]] = []

    for idx, d in enumerate(dec_rows, start=1):
        if d.id in excluded_decisions:
            continue
        code = f"D-{idx:02d}"
        dec_code_map[d.id] = code
        dec_by_id[d.id] = d
        opts = [_build_option_meta(label, oi, d) for oi, label in enumerate(d.options_json)]
        answer_key: str | None = None
        if d.selected_answer:
            matched_opt = next(
                (
                    o
                    for o in opts
                    if o["key"] == d.selected_answer or o["label"] == d.selected_answer
                ),
                None,
            )
            answer_key = matched_opt["key"] if matched_opt else d.selected_answer

        trigger_ids: list[str] = []
        trigger_codes: list[str] = []
        if d.dedup_key.startswith("gap:"):
            source = next((f for f in findings if f["id"] == d.dedup_key.split(":")[1]), None)
            if source:
                trigger_ids.append(source["id"])
                trigger_codes.append(source["code"])
        # Equivalent clarification questions may cover more than one finding.
        # Attach the actual findings so the brief can track their resolution.
        gap_sources = []
        for f in findings:
            if f["status"] not in {"missing", "unclear"}:
                continue
            topic, gap_text, _, _ = gap_question(f["statement"], booking=booking)
            if topic == "fulfillment" and d.decision_text.casefold() == gap_text.casefold():
                gap_sources.append(f["id"])
                if f["id"] not in trigger_ids:
                    trigger_ids.append(f["id"])
                    trigger_codes.append(f["code"])
        if d.dedup_key.startswith("gap:"):
            source = next((f for f in findings if f["id"] == d.dedup_key.split(":")[1]), None)
            if source and source["status"] in {"missing", "unclear"}:
                gap_sources.append(source["id"])
        for tr in d.triggers:
            for f in findings:
                if (
                    any(sp["quote"] == tr.quote_text for sp in f["spans"])
                    and f["id"] not in trigger_ids
                ):
                    trigger_ids.append(f["id"])
                    trigger_codes.append(f["code"])

        if d.review_status == "dismissed":
            review_state = "dismissed"
        elif d.review_status == "not_applicable":
            review_state = "not_applicable"
        elif d.status == "resolved":
            review_state = "answered"
        else:
            review_state = "open"

        decisions_out.append(
            {
                "id": str(d.id),
                "request_id": str(project.id),
                "code": code,
                "question": d.decision_text,
                "why_it_matters": d.why_it_matters,
                "options": opts,
                "basis": "ai" if d.basis == "ai_suggested" else "domain_rule",
                "priority": 1 if d.blocking else 2,
                "review_state": review_state,
                "answer": answer_key,
                "row_version": d.version,
                "trigger_finding_ids": trigger_ids,
                "trigger_finding_codes": trigger_codes,
                "affected_deliverables": list(d.affected_labels_json),
                "from_gap": d.dedup_key.startswith("gap:"),
                "clarification_finding_ids": list(dict.fromkeys(gap_sources)),
                "clarification_details": [
                    {"id": f["id"], "code": f["code"], "statement": f["statement"], "explanation": f["explanation"]}
                    for f in findings if f["id"] in gap_sources
                ],
                "answer_mode": "text" if needs_text_answer(d.original_text, d.options_json) else "options",
                "example_answer": example_answer(d.decision_text, d.options_json),
            }
        )

    deliverables_out: list[dict[str, Any]] = []
    dependencies_out: list[dict[str, Any]] = []
    safe_core: list[dict[str, Any]] = []
    on_hold: list[dict[str, Any]] = []
    conditional: list[dict[str, Any]] = []

    for wi_idx, view in enumerate(wi_views, start=1):
        # The workspace is a decision graph. Keep independent requirements in
        # Evidence Review and the brief; display only work with an active question.
        active_links = [
            link for link in view.links
            if link.review_status != "rejected" and link.decision_id in dec_by_id
        ]
        if not active_links:
            continue
        # Map backend computed_status to frontend readiness:
        # on_hold -> blocked by verified link
        # not_yet_reviewed -> conditional (non-blocking until verified)
        # safe_to_start -> safe
        if view.computed_status == "on_hold":
            readiness = "on_hold"
        elif view.computed_status == "safe_to_start":
            readiness = "safe"
        else:
            readiness = "conditional"

        answered_ids = [
            lv.decision_id
            for lv in view.links
            if lv.review_status != "rejected"
            and lv.decision_id in dec_by_id
            and dec_by_id[lv.decision_id].status == "resolved"
        ]
        resolved_choices = list(dict.fromkeys(
            answer for decision_id in answered_ids
            if (answer := dec_by_id[decision_id].selected_answer)
        ))
        active_note = "Working answer: " + " · ".join(resolved_choices) if resolved_choices else None
        conflicting_answers = conflicting_size_answers(view.title, resolved_choices)
        if conflicting_answers and readiness == "safe":
            readiness = "conditional"
        readiness_reason = view.explanation if readiness != "safe" else None
        if conflicting_answers and readiness == "conditional":
            readiness_reason = (
                "Two answers give different ways to sell sizes. Ask the client whether to use "
                "separate listings or choose a size on one product page."
            )
        answers = [
            {
                "id": str(decision_id),
                "code": dec_code_map[decision_id],
                "answer": dec_by_id[decision_id].selected_answer,
            }
            for decision_id in answered_ids if dec_by_id[decision_id].selected_answer
        ]

        dl_payload = {
            "id": str(view.id),
            "request_id": str(project.id),
            "code": f"DL-{wi_idx:02d}",
            "name": view.title,
            "description": view.description,
            "readiness": readiness,
            "blocked_reason": readiness_reason,
            "active_workflow_note": active_note,
            "answers_to_review": [
                answer for answer in answers if answer["answer"] in conflicting_answers
            ] if readiness == "conditional" else [],
            "blocking_decisions": [
                dec_code_map.get(lv.decision_id, "D-?")
                for lv in view.links
                if lv.review_status == "verified"
                and lv.decision_id in dec_by_id
                and dec_by_id[lv.decision_id].status != "resolved"
            ],
        }
        deliverables_out.append(dl_payload)
        if readiness == "safe":
            safe_core.append(dl_payload)
        elif readiness == "on_hold":
            on_hold.append(dl_payload)
        else:
            conditional.append(dl_payload)

        for lv in active_links:
            dec = dec_by_id.get(lv.decision_id)
            basis_label = (
                "ai"
                if lv.link_basis == "ai_suggested" or lv.review_status == "unverified"
                else "domain_rule"
            )
            effect_summary = (
                f"Controls {view.title} readiness"
                if lv.review_status == "verified"
                else "Suggested link (non-blocking until verified)"
            )
            effect_by_option: dict[str, dict[str, str]] = {}
            if dec is not None:
                for opt_label in dec.options_json:
                    effect_by_option[_option_key(opt_label, 0)] = {
                        "readiness": "safe",
                        "note": f"Proceeds with {opt_label}",
                    }
            dependencies_out.append(
                {
                    "id": str(lv.id),
                    "decision_id": str(lv.decision_id),
                    "decision_code": dec_code_map.get(lv.decision_id, "D-?"),
                    "deliverable_id": str(view.id),
                    "deliverable_name": view.title,
                    "basis": basis_label,
                    "rule_version": PACK_VERSION
                    if basis_label == "domain_rule"
                    else "ai-suggested",
                    "blocks_when_open": lv.review_status == "verified",
                    "effect_summary": effect_summary,
                    "effect_by_option": effect_by_option,
                }
            )

    linked_decision_ids = {dependency["decision_id"] for dependency in dependencies_out}
    decisions_out = [decision for decision in decisions_out if decision["id"] in linked_decision_ids or decision["clarification_finding_ids"]]
    gaps = {f["id"] for f in findings if f["status"] in {"missing", "unclear"}}
    covered_gaps = {fid for decision in decisions_out for fid in decision["clarification_finding_ids"]}
    # Bounded dynamic Workflow Divergence Engine (Doc Sec 02 Stage 6 & Sec 11)
    wde_vars: list[WDEVariable] = []
    for d in decisions_out:
        if d["review_state"] in {"dismissed", "not_applicable"}:
            continue
        opt_keys = tuple(str(o.get("key") or "") for o in d.get("options") or [] if o.get("key"))
        if not opt_keys:
            continue
        affected = tuple(str(name) for name in d.get("affected_deliverables") or [])
        artifacts_map: dict[str, tuple[str, ...]] = {}
        for o in d.get("options") or []:
            k = str(o.get("key") or "")
            lbl = str(o.get("label") or "").strip()
            if not k:
                continue
            if affected and len(opt_keys) > 1 and lbl:
                # Each option produces its own option-specific artifact variant until resolved.
                artifacts_map[k] = tuple(f"{name}: {lbl}" for name in affected)
            elif affected:
                artifacts_map[k] = affected
        resolved_val = str(d["answer"]) if d["review_state"] == "answered" and d.get("answer") else None
        wde_vars.append(
            WDEVariable(
                key=str(d["code"]),
                options=opt_keys,
                resolved_value=resolved_val,
                artifacts_by_option=artifacts_map or None,
            )
        )
    wde_res = evaluate_workflow_divergence(
        wde_vars,
        base_artifacts=tuple(dl["name"] for dl in safe_core),
        cap=WORKFLOW_CAP,
    )
    wde_summary = {
        "abstained": wde_res.abstained,
        "abstain_reason": wde_res.abstain_reason,
        "total_combinations": wde_res.total_combinations,
        "cap": wde_res.cap,
        "safe_core": wde_res.safe_core,
        "conditional_artifacts": wde_res.conditional_artifacts,
    }
    valid_paths = wde_res.total_combinations if not wde_res.abstained else WORKFLOW_CAP

    return {
        "request_id": str(project.id),
        "profile": project.profile_key or "general",
        "pack_version": PACK_VERSION,
        "pack_supported": project.profile_key == "ecommerce",
        "valid_workflow_count": valid_paths,
        "workflow_cap": WORKFLOW_CAP,
        "wde_summary": wde_summary,
        "website_research": (
            project_meta if project_meta is not None else _project_meta(db, owner_id, project.id)
        ).get("website_research"),
        "decisions": decisions_out,
        "clarification_coverage": {"total": len(gaps), "covered": len(gaps & covered_gaps)},
        "deliverables": deliverables_out,
        "dependencies": dependencies_out,
        "safe_core": safe_core,
        "on_hold": on_hold,
        "conditional": conditional,
    }


def _list_project_changes(
    db: Session,
    owner_id: uuid.UUID,
    project: Project,
) -> list[dict[str, Any]]:
    analyses = changes_service.list_change_analyses(db, owner_id=owner_id, project_id=project.id)
    if not analyses:
        return []
    meta_map = _latest_entity_metadata(db, owner_id, project.id, "change_meta")
    ws = _build_decisions_workspace(db, owner_id, project)
    req_map = {
        r.id: r
        for r in db.execute(
            select(ClientRequest).where(
                ClientRequest.owner_id == owner_id,
                ClientRequest.project_id == project.id,
            )
        )
        .scalars()
        .all()
    }
    kind_map = {
        "added": "addition",
        "changed": "modification",
        "removed": "removal",
        "contradicting": "modification",
        "no_change": "unchanged",
    }
    verdict_map = {
        "pending": "proposed",
        "accepted": "accepted",
        "dismissed": "rejected",
    }
    out: list[dict[str, Any]] = []
    for analysis in analyses:
        req = req_map.get(analysis.request_id)
        msg = req.raw_text if req else ""
        for item in analysis.items:
            m = meta_map.get(item.id, {})
            aff_dels = m.get("affected_deliverables")
            if aff_dels is None and item.change_type != "no_change":
                # Match deliverables mentioned in item summary/quote
                hay = f"{item.summary} {item.quote_text or ''}".lower()
                matched = [
                    {
                        "id": dl["id"],
                        "code": dl["code"],
                        "name": dl["name"],
                        "readiness": dl["readiness"],
                        "blocked_reason": dl["blocked_reason"],
                    }
                    for dl in ws["deliverables"]
                    if any(
                        w in dl["name"].lower()
                        for w in ("delivery", "order", "payment", "checkout")
                        if w in hay
                    )
                ]
                aff_dels = matched
            aff_deps = m.get("affected_dependencies") or []
            evidence: dict[str, Any] = {
                "quote": item.quote_text,
                "start_pos": item.start_offset,
                "end_pos": item.end_offset,
                "is_valid": item.validation_status == "accepted" and item.quote_text is not None,
                "note": item.rejection_reason,
                "affected_deliverables": aff_dels or [],
                "affected_dependencies": aff_deps,
                "impact_prompt": (
                    "Review timeline and effort manually before approving this scope change."
                ),
                "timeline_note": m.get("timeline_note", ""),
                "budget_note": m.get("budget_note", ""),
            }
            out.append(
                {
                    "id": str(item.id),
                    "request_id": str(project.id),
                    "base_version_id": str(analysis.baseline_id),
                    "message": msg,
                    "kind": m.get("kind") or kind_map.get(item.change_type, "addition"),
                    "title": m.get("title") or item.summary[:80],
                    "description": item.summary,
                    "before_text": m.get("before_text") or item.baseline_ref,
                    "after_text": m.get("after_text") or item.summary,
                    "evidence": evidence,
                    "verdict": m.get("verdict") or verdict_map.get(item.review_status, "proposed"),
                    "rationale": m.get("rationale"),
                    "applied_in_version": m.get("applied_in_version"),
                    "row_version": item.version,
                    "created_at": item.created_at.isoformat(),
                }
            )
    return out


def _serialize_version(baseline: ScopeBaseline, is_latest: bool) -> dict[str, Any]:
    snap = baseline.snapshot_json or {}
    items = dict(snap)
    if "confirmed_requirements" not in items:
        items["confirmed_requirements"] = []
    return {
        "id": str(baseline.id),
        "request_id": str(baseline.project_id),
        "number": baseline.baseline_number,
        "title": items.get("title") or f"Scope Baseline v{baseline.baseline_number}",
        "summary": baseline.change_summary or f"Approved baseline v{baseline.baseline_number}.",
        "status": "approved" if is_latest else "superseded",
        "items": items,
        "approved_by": str(baseline.approved_by or baseline.owner_id),
        "approver_name": "ScopePilot Workspace",
        "approved_at": baseline.approved_at.isoformat(),
        "created_at": baseline.approved_at.isoformat(),
        "acceptance_criteria": items.get("acceptance_criteria_rows") or [],
    }


def _is_confirmed_requirement(finding: dict[str, Any]) -> bool:
    return (
        finding["status"] == "confirmed"
        and finding["review_state"] in {"confirmed", "edited"}
        and not finding.get("contradiction", False)
    )


def _resolve_baseline_requirement(
    requirements: list[dict[str, Any]], reference: str
) -> dict[str, Any] | None:
    ref = " ".join(reference.casefold().split()).rstrip(".")
    if not ref:
        return None
    matches = [
        item
        for item in requirements
        if ref in {
            " ".join(str(item.get(field) or "").casefold().split()).rstrip(".")
            for field in ("id", "code", "statement", "raw_statement")
        }
    ]
    return matches[0] if len(matches) == 1 else None


def _serialize_request_summary(
    db: Session,
    owner_id: uuid.UUID,
    project: Project,
) -> dict[str, Any]:
    return _request_summaries(db, owner_id, [project])[0]


def _request_summaries(
    db: Session, owner_id: uuid.UUID, projects: list[Project],
) -> list[dict[str, Any]]:
    """Load related data once per page, including the single-project refresh."""
    ids = [p.id for p in projects]
    if not ids:
        return []
    first = {}
    for req in db.scalars(select(ClientRequest).where(
        ClientRequest.owner_id == owner_id, ClientRequest.project_id.in_(ids),
        ClientRequest.sequence_no == 1,
    )):
        first.setdefault(req.project_id, req)

    metadata = defaultdict(dict)
    for event in db.execute(select(
        AuditEvent.project_id, AuditEvent.entity_type, AuditEvent.entity_id, AuditEvent.metadata_json,
    ).where(
        AuditEvent.owner_id == owner_id, AuditEvent.project_id.in_(ids),
        AuditEvent.entity_type.in_(["project_meta", "change_meta", "finding_meta"]),
    ).order_by(AuditEvent.created_at)):
        key = event.project_id if event.entity_type == "project_meta" else event.entity_id
        metadata[(event.entity_type, key)].update(event.metadata_json or {})

    findings = defaultdict(list)
    rejected = defaultdict(set)
    for row in db.execute(select(
        Finding.id, Finding.project_id, Finding.kind, Finding.certainty,
        Finding.validation_status, Finding.review_status,
    ).where(Finding.owner_id == owner_id, Finding.project_id.in_(ids))):
        if row.review_status == "rejected":
            rejected[row.project_id].add(row.id)
        if row.validation_status == "accepted":
            findings[row.project_id].append({
                "status": row.certainty, "contradiction": row.kind == "contradiction",
                "review_state": metadata[("finding_meta", row.id)].get("review_state")
                or _review_status_to_frontend(row.review_status),
            })
    excluded = rejected_trigger_ids(db, owner_id=owner_id, project_ids=list(rejected)) if rejected else set()
    changes = defaultdict(list)
    for change in db.execute(select(
        ChangeAnalysis.project_id, ChangeItem.id, ChangeItem.review_status, ChangeItem.change_type,
    ).join(ChangeAnalysis, ChangeAnalysis.id == ChangeItem.change_analysis_id).where(
        ChangeAnalysis.owner_id == owner_id, ChangeAnalysis.project_id.in_(ids),
    )):
        changes[change.project_id].append(change)
    versions = dict(db.execute(select(
        ScopeBaseline.project_id, func.max(ScopeBaseline.baseline_number),
    ).where(ScopeBaseline.owner_id == owner_id, ScopeBaseline.project_id.in_(ids))
        .group_by(ScopeBaseline.project_id)).all())
    decisions = defaultdict(list)
    for dec in db.scalars(select(Decision).where(
        Decision.owner_id == owner_id, Decision.project_id.in_(ids),
    )):
        decisions[dec.project_id].append(dec)
        if dec.dedup_key.startswith("gap:") and _parse_uuid(dec.dedup_key.split(":")[1]) in rejected[dec.project_id]:
            excluded.add(dec.id)
    work = defaultdict(list)
    for item in db.scalars(select(WorkItem).options(joinedload(WorkItem.links)).where(
        WorkItem.owner_id == owner_id, WorkItem.project_id.in_(ids),
    ).order_by(WorkItem.created_at).execution_options(populate_existing=True)).unique():
        work[item.project_id].append(item)
    return [
        _summary(p, first.get(p.id), metadata[("project_meta", p.id)], findings[p.id],
                 rejected[p.id], changes[p.id], metadata, versions.get(p.id),
                 excluded, decisions[p.id], work[p.id])
        for p in projects
    ]


def _summary(
    project: Project, req: ClientRequest | None, meta: dict, findings: list[dict],
    rejected_findings: set, change_items: list, metadata: dict, latest_version_number: int | None,
    excluded_decisions: set, all_decisions: list[Decision], items: list[WorkItem],
) -> dict[str, Any]:
    scope_changes_count = len(change_items)
    pending_changes_count = 0
    for item in change_items:
        item_meta = metadata.get(("change_meta", item.id), {})
        verdict = item_meta.get("verdict") or {"pending": "proposed", "accepted": "accepted", "dismissed": "rejected"}.get(item.review_status)
        kind = item_meta.get("kind") or ("unchanged" if item.change_type == "no_change" else item.change_type)
        if verdict == "proposed" and kind != "unchanged":
            pending_changes_count += 1
    dec_by_id = {row.id: row for row in all_decisions if row.validation_status == "accepted" and row.id not in excluded_decisions}
    wi_views = deps_service.compute_work_item_views(
        items, {d.id: d for d in all_decisions}, excluded_decisions, rejected_findings,
        group_equivalent_titles=True,
    )
    linked_decision_ids: set[uuid.UUID] = set()
    safe_count = 0
    on_hold_count = 0
    conditional_count = 0
    for view in wi_views:
        active_links = [
            lv
            for lv in view.links
            if lv.review_status != "rejected" and lv.decision_id in dec_by_id
        ]
        for lv in active_links:
            linked_decision_ids.add(lv.decision_id)
        if view.computed_status == "on_hold":
            readiness = "on_hold"
        elif view.computed_status == "safe_to_start":
            readiness = "safe"
        else:
            readiness = "conditional"
        if readiness == "safe":
            resolved_choices = list(
                dict.fromkeys(
                    ans
                    for lv in active_links
                    if dec_by_id[lv.decision_id].status == "resolved"
                    and (ans := dec_by_id[lv.decision_id].selected_answer)
                )
            )
            if conflicting_size_answers(view.title, resolved_choices):
                readiness = "conditional"
        if readiness == "safe":
            safe_count += 1
        elif readiness == "on_hold":
            on_hold_count += 1
        else:
            conditional_count += 1

    # Include linked decisions plus active gap-clarification decisions.
    visible_decs = [
        row
        for did, row in dec_by_id.items()
        if did in linked_decision_ids or str(row.dedup_key or "").startswith("gap:")
    ]
    open_decs = sum(1 for row in visible_decs if row.status not in {"resolved", "dismissed"})

    confirmed = sum(
        1 for f in findings if _is_confirmed_requirement(f)
    )
    unclear = sum(1 for f in findings if f["status"] == "unclear")
    missing = sum(1 for f in findings if f["status"] == "missing")

    return {
        "id": str(project.id),
        "title": project.title,
        "client_name": meta.get("client_name") or "Client",
        "original_text": req.raw_text if req else "",
        "text_hash": req.sha256 if req else "",
        "profile": project.profile_key or "general",
        "status": "approved" if latest_version_number is not None else ("analysed" if findings else "draft"),
        "engine_label": meta.get("engine_label") or "ScopePilot Verifier",
        "is_demo": bool(meta.get("is_demo", False)),
        **({"decision_job_id": meta["decision_job_id"]} if meta.get("decision_job_id") else {}),
        "created_at": project.created_at.isoformat(),
        "latest_version_number": latest_version_number,
        "counts": {
            "findings_total": len(findings),
            "reviewed": sum(f["review_state"] != "suggested" for f in findings),
            "confirmed": confirmed,
            "unclear": unclear,
            "missing": missing,
            "open_decisions": open_decs,
            "decisions_total": len(visible_decs),
            "safe_deliverables": safe_count,
            "blocked_deliverables": on_hold_count,
            "conditional_deliverables": conditional_count,
            "scope_changes": scope_changes_count,
            "pending_changes": pending_changes_count,
        },
    }


def _add_validated_finding(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project_id: uuid.UUID,
    req: ClientRequest,
    job_id: uuid.UUID | None,
    kind: str,
    certainty: str,
    statement: str,
    quote: str | None,
    code: str,
    frontend_type: str,
    explanation: str,
) -> Finding:
    cand_quotes = [quote] if (quote and certainty != "missing") else []
    val = validate_finding_quotes(
        raw_text=req.raw_text,
        kind=kind,
        certainty=certainty,
        candidate_quotes=cand_quotes,
    )
    dedup = hashlib.sha256(f"{kind}:{certainty}:{statement.lower()}".encode()).hexdigest()
    existing = pipeline_repo.get_finding_by_dedup_key(db, request_id=req.id, dedup_key=dedup)
    if existing is not None:
        return existing
    finding = Finding(
        owner_id=owner_id,
        project_id=project_id,
        request_id=req.id,
        job_id=job_id,
        kind=kind,
        certainty=certainty,
        statement=statement,
        original_statement=statement,
        dedup_key=dedup,
        validation_status=val.validation_status,
        rejection_reason=val.rejection_reason,
        review_status="pending",
    )
    db.add(finding)
    db.flush()
    for mq in val.matched_quotes:
        db.add(
            FindingQuote(
                finding_id=finding.id,
                request_id=req.id,
                quote_text=mq.quote_text,
                start_offset=mq.start_offset,
                end_offset=mq.end_offset,
                role=mq.role,
            )
        )
    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project_id,
        entity_type="finding_meta",
        entity_id=finding.id,
        action="extracted",
        metadata={"code": code, "frontend_type": frontend_type, "explanation": explanation},
    )
    return finding


def _run_deterministic_extraction(
    db: Session,
    *,
    owner_id: uuid.UUID,
    project: Project,
    req: ClientRequest,
    job_id: uuid.UUID | None,
) -> None:
    """Deterministic quote-validated extraction when GEMINI_API_KEY is unset or for demo."""
    raw = req.raw_text
    low = raw.lower()
    seq = 1

    def add(
        kind: str, certainty: str, statement: str, quote_hint: str | None, ftype: str, exp: str
    ) -> None:
        nonlocal seq
        q_text: str | None = None
        if quote_hint and certainty != "missing":
            m = locate_verbatim_quote(raw, quote_hint)
            if m is None:
                return
            q_text = m.quote_text
        _add_validated_finding(
            db,
            owner_id=owner_id,
            project_id=project.id,
            req=req,
            job_id=job_id,
            kind=kind,
            certainty=certainty,
            statement=statement,
            quote=q_text,
            code=f"E-{seq:02d}",
            frontend_type=ftype,
            explanation=exp,
        )
        seq += 1

    if "order cakes" in low:
        add(
            "feature",
            "confirmed",
            "Customers can browse and order cakes online",
            "order cakes",
            "feature",
            "Explicit core ordering capability stated verbatim in the request.",
        )
    if "pay online" in low:
        add(
            "feature",
            "confirmed",
            "Online payment capability requested for customer orders",
            "pay online",
            "feature",
            "Client requests online payment, but timing (full vs deposit vs COD) is unspecified.",
        )
    if "keep it simple" in low:
        add(
            "vague_wording",
            "unclear",
            "Subjective constraint: 'keep it simple' lacks measurable scope boundaries",
            "Keep it simple",
            "constraint",
            "Needs clarification on number of pages, design complexity, and optional features.",
        )
    if "before the festival season" in low:
        add(
            "date",
            "unclear",
            "Target launch window is tied to 'festival season' without an exact date",
            "before the festival season",
            "date",
            "Convert into a concrete target launch date and milestone schedule.",
        )

    # Generic fallback extraction if the message wasn't the exact cake sample
    if seq == 1:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", raw.strip()) if s.strip()]
        for sent in sentences[:4]:
            snippet = sent.rstrip(".!?")
            if len(snippet) >= 8:
                add(
                    "feature",
                    "confirmed",
                    snippet,
                    snippet,
                    "feature",
                    "Extracted directly from client statement with verbatim span verification.",
                )

    # Always flag missing essentials without fabricating quotes
    if not any(w in low for w in ("delivery", "pickup", "shipping", "collection")):
        add(
            "missing_info",
            "missing",
            "Fulfillment method (home delivery vs store pickup) is not specified",
            None,
            "deliverable",
            "No source quote exists — confirm whether orders are delivered, picked up, or both.",
        )
    if not any(w in low for w in ("budget", "cost", "$", "₹", "usd", "inr")):
        add(
            "missing_info",
            "missing",
            "Project budget and ongoing hosting/gateway fee owner are not stated",
            None,
            "responsibility",
            "No source quote exists — confirm who covers payment gateway and hosting costs.",
        )

    # Seed decisions & deliverables for ecommerce profile (or generic starter pack)
    existing_decs = (
        db.execute(
            select(Decision).where(Decision.owner_id == owner_id, Decision.project_id == project.id)
        )
        .scalars()
        .all()
    )
    if not existing_decs:

        def _create_decision(
            *,
            text_q: str,
            options: list[str],
            why: str,
            affects: list[str],
            blocking: bool,
            basis: str,
            rule_id: str | None,
            trigger_hint: str | None,
        ) -> Decision:
            dk = hashlib.sha256(f"{basis}:{rule_id}:{text_q}".encode()).hexdigest()
            dec = Decision(
                owner_id=owner_id,
                project_id=project.id,
                request_id=req.id,
                job_id=job_id,
                decision_text=text_q,
                original_text=text_q,
                options_json=options,
                why_it_matters=why,
                affected_labels_json=affects,
                blocking=blocking,
                basis=basis,
                domain_rule_id=rule_id,
                priority="clarify_now" if blocking else "decide_later",
                status="open",
                validation_status="accepted",
                review_status="pending",
                dedup_key=dk,
            )
            db.add(dec)
            db.flush()
            if trigger_hint:
                m = locate_verbatim_quote(raw, trigger_hint)
                if m is not None:
                    db.add(
                        DecisionTrigger(
                            decision_id=dec.id,
                            request_id=req.id,
                            quote_text=m.quote_text,
                            start_offset=m.start_offset,
                            end_offset=m.end_offset,
                        )
                    )
            return dec

        d_pay = _create_decision(
            text_q="Is payment collected in full online, as a deposit, or on pickup/delivery?",
            options=["Full online payment", "Deposit now, balance later", "Pay on pickup/delivery"],
            why="Determines checkout flow, payment gateway integration, refunds, and order states.",
            affects=["Payment & Checkout", "Order Confirmation"],
            blocking=True,
            basis="domain_rule" if project.profile_key == "ecommerce" else "ai_suggested",
            rule_id="ecom_payment_timing" if project.profile_key == "ecommerce" else None,
            trigger_hint="pay online" if "pay online" in low else None,
        )
        d_fulfill = _create_decision(
            text_q="Will customers collect orders in-store, receive home delivery, or both?",
            options=["Store pickup only", "Home delivery only", "Both pickup and delivery"],
            why=(
                "Controls address capture, delivery zones, scheduling, "
                "and fulfillment admin screens."
            ),
            affects=["Fulfillment & Zones"],
            blocking=False,
            basis="ai_suggested",
            rule_id=None,
            trigger_hint="order cakes" if "order cakes" in low else None,
        )

        # Create real WorkItem deliverables + DecisionWorkItemLink edges
        dl_catalog = WorkItem(
            owner_id=owner_id,
            project_id=project.id,
            title="Product Catalogue & Cake Pages",
            description="Showcase flavours, sizes, pricing, and clear product photos.",
            is_user_added=False,
        )
        dl_cart = WorkItem(
            owner_id=owner_id,
            project_id=project.id,
            title="Order Summary & Cart Screen",
            description="Allow customers to review selected items, quantities, and cake notes.",
            is_user_added=False,
        )
        dl_checkout = WorkItem(
            owner_id=owner_id,
            project_id=project.id,
            title="Payment & Checkout",
            description="Checkout flow and payment collection logic governed by payment timing.",
            is_user_added=False,
        )
        dl_confirm = WorkItem(
            owner_id=owner_id,
            project_id=project.id,
            title="Order Confirmation",
            description="Customer receipt/confirmation message and admin order queue state.",
            is_user_added=False,
        )
        dl_fulfill = WorkItem(
            owner_id=owner_id,
            project_id=project.id,
            title="Fulfillment & Zones",
            description="Delivery radius, pickup slot rules, and shipping fee configuration.",
            is_user_added=False,
        )
        # Ensure product catalogue & cart are explicitly safe_to_start via a resolved check rule
        d_core = _create_decision(
            text_q="Include core product listing and order summary before payment?",
            options=["Yes, standard browsing flow"],
            why="Common baseline step shared by every ordering workflow.",
            affects=["Product Catalogue & Cake Pages", "Order Summary & Cart Screen"],
            blocking=False,
            basis="domain_rule",
            rule_id="ecom_core_browse",
            trigger_hint="order cakes" if "order cakes" in low else None,
        )
        d_core.status = "resolved"
        d_core.review_status = "accepted"
        d_core.selected_answer = "Yes, standard browsing flow"
        d_core.answer_source = "user_confirmed"

        db.add_all([dl_catalog, dl_cart, dl_checkout, dl_confirm, dl_fulfill])
        db.flush()

        # Verified links for core safe work items
        db.add_all(
            [
                DecisionWorkItemLink(
                    owner_id=owner_id,
                    project_id=project.id,
                    decision_id=d_core.id,
                    work_item_id=dl_catalog.id,
                    link_basis="domain_rule",
                    review_status="verified",
                ),
                DecisionWorkItemLink(
                    owner_id=owner_id,
                    project_id=project.id,
                    decision_id=d_core.id,
                    work_item_id=dl_cart.id,
                    link_basis="domain_rule",
                    review_status="verified",
                ),
                # Verified blocking links -> Payment & Checkout and Order Confirmation start On Hold
                DecisionWorkItemLink(
                    owner_id=owner_id,
                    project_id=project.id,
                    decision_id=d_pay.id,
                    work_item_id=dl_checkout.id,
                    link_basis="domain_rule",
                    review_status="verified",
                ),
                DecisionWorkItemLink(
                    owner_id=owner_id,
                    project_id=project.id,
                    decision_id=d_pay.id,
                    work_item_id=dl_confirm.id,
                    link_basis="domain_rule",
                    review_status="verified",
                ),
                # Unverified AI link -> Conditional (non-blocking)
                DecisionWorkItemLink(
                    owner_id=owner_id,
                    project_id=project.id,
                    decision_id=d_fulfill.id,
                    work_item_id=dl_fulfill.id,
                    link_basis="ai_suggested",
                    review_status="unverified",
                ),
            ]
        )


def _seed_demo_project(db: Session, owner_id: uuid.UUID, settings: Settings) -> Project:
    # Delete any existing demo project for a clean deterministic reset
    existing = (
        db.execute(
            select(Project).where(
                Project.owner_id == owner_id,
                Project.title == DEMO_PROJECT_TITLE,
            )
        )
        .scalars()
        .all()
    )
    for p in existing:
        db.delete(p)
    db.flush()

    project = Project(
        owner_id=owner_id,
        title=DEMO_PROJECT_TITLE,
        profile_key="ecommerce",
    )
    db.add(project)
    db.flush()

    digest = hashlib.sha256(DEMO_REQUEST_TEXT.encode("utf-8")).hexdigest()
    req = pipeline_repo.create_client_request(
        db,
        owner_id=owner_id,
        project_id=project.id,
        sequence_no=1,
        raw_text=DEMO_REQUEST_TEXT,
        sha256=digest,
    )
    _run_deterministic_extraction(db, owner_id=owner_id, project=project, req=req, job_id=None)
    _ensure_gap_questions_and_core_work(db, owner_id, project, prefetched_req=req)
    _ensure_work_items_for_decisions(db, owner_id, project)

    audit_service.record_event(
        db,
        owner_id=owner_id,
        project_id=project.id,
        entity_type="project_meta",
        entity_id=project.id,
        action="demo_seeded",
        metadata={
            "client_name": DEMO_CLIENT_NAME,
            "is_demo": True,
            "engine_label": "ScopePilot Verifier (Demo)",
        },
    )
    db.commit()
    db.refresh(project)
    return project


# --- Endpoints ---


@router.post("/demo/reset")
def reset_demo(
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Reset the Hearth & Crumb Bakery demo project in the real database."""
    project = _seed_demo_project(db, ctx.user.id, settings)
    return _serialize_request_summary(db, ctx.user.id, project)


@router.get("/health")
def api_health(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "database": db_status,
        "llm_configured": bool(settings.gemini_api_key.strip()),
    }


@router.get("/requests")
def list_requests_adapter(
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[dict[str, Any]]:
    projects, _ = projects_service.list_projects(db, owner_id=ctx.user.id, limit=100, offset=0)
    if not projects and ctx.user.email.lower().endswith("@scopepilot.invalid"):
        demo = _seed_demo_project(db, ctx.user.id, settings)
        projects = [demo]
    return _request_summaries(db, ctx.user.id, list(projects))


@router.get("/requests/{request_id}")
def get_request_adapter(
    request_id: str,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    return JSONResponse(content=_serialize_request_summary(db, ctx.user.id, project))


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_request_adapter(
    payload: FrontendCreateRequest,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    profile_key = _normalize_profile_key(payload.profile)
    derived_title = (payload.title or "").strip() or (
        payload.text.strip().splitlines()[0][:60] if payload.text.strip() else "New Client Request"
    )
    try:
        project = projects_service.create_project(
            db,
            owner_id=ctx.user.id,
            title=derived_title,
            profile_key=profile_key,
        )
        req, _job = requests_service.submit_request(
            db,
            owner_id=ctx.user.id,
            project_id=project.id,
            raw_text=payload.text,
            settings=settings,
        )
        audit_service.record_event(
            db,
            owner_id=ctx.user.id,
            project_id=project.id,
            entity_type="project_meta",
            entity_id=project.id,
            action="created",
            metadata={
                "client_name": payload.client_name.strip() or "Client",
                "is_demo": False,
                "engine_label": (
                    "Gemini + Verifier"
                    if settings.gemini_api_key.strip()
                    else "Local Rules + Verifier"
                ),
            },
        )
        db.commit()
    except AppError as exc:
        return _api_error(exc.status_code, exc.code, exc.message, exc.details)

    return JSONResponse(
        status_code=201,
        content={
            "id": str(project.id),
            "title": project.title,
            "text_hash": req.sha256,
            "profile": project.profile_key or "general",
            "status": "draft",
        },
    )


@router.delete("/requests/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_request_adapter(
    request_id: str,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    projects_service.delete_project(db, owner_id=ctx.user.id, project_id=project.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _prefetch_patterns(runner, db, owner_id, category):
    """Overlap optional network research with extraction. No session crosses threads."""
    cached = runner.get_cached_website_research(category)
    if cached is not None or not runner.supports_concurrent_calls:
        return cached, None
    if not runner.can_run_live_website_research(db, owner_id=owner_id, min_remaining_calls=5):
        return {"status": "unavailable", "sources": [], "summary": ""}, None
    executor = ThreadPoolExecutor(max_workers=1)
    try:
        return None, executor.submit(runner.run_website_research_detached, category)
    finally:
        # The background decision task consumes this future, never Evidence Review.
        executor.shutdown(wait=False)


def _finish_decisions(db, project, job, runner, settings, category, cached, research, *, interactive):
    if research is not None:
        summary, sources, tokens_in, tokens_out, elapsed = research.result()
        if runner.remaining_daily_calls(db, owner_id=job.owner_id) >= 3:
            cached = runner.record_website_research_result(
                db, job=job, category=category, summary=summary, sources=sources,
                input_tokens=tokens_in, output_tokens=tokens_out, latency_ms=elapsed,
            )
        else:
            cached = {"status": "unavailable", "sources": [], "summary": ""}
    for attempt in range(2):
        try:
            cdd_service.execute_run_cdd_job(
                db, job=job, runner=runner, critic_model=settings.gemini_critic_model,
                prefetched_research=cached, check_evidence=interactive,
            )
            break
        except cdd_service.EvidenceChanged:
            db.rollback()
            if attempt:
                raise
            # Re-read corrected evidence once. Never publish a stale result.
            jobs_service.set_job_stage(db, job, "updating_evidence")

    _ensure_work_items_for_decisions(db, job.owner_id, project, commit=False)
    if interactive:
        audit_service.record_event(
            db, owner_id=job.owner_id, project_id=project.id, entity_type="project_meta",
            entity_id=project.id, action="decisions_ready",
            metadata={"decision_job_id": None, "engine_label": f"Gemini ({settings.gemini_model}) + CDD Critic"},
        )
    jobs_service.mark_job_succeeded(db, job)


def _background_decisions(engine, owner_id, project_id, job_id, settings, runner, category, cached, research):
    # Request dependencies can be closed before background tasks start.
    with Session(engine, autoflush=False, expire_on_commit=False) as db:
        job = pipeline_repo.get_job_for_owner(
            db, owner_id=owner_id, project_id=project_id, job_id=job_id,
        )
        if job is None or job.status != "running":
            return
        try:
            project = db.get(Project, project_id)
            if project is None:
                return
            db.commit()
            _finish_decisions(db, project, job, runner, settings, category, cached, research, interactive=True)
        except Exception as exc:
            db.rollback()
            job = db.get(Job, job_id)
            if job is not None:
                jobs_service.mark_job_failed(
                    db, job, error_code=type(exc).__name__,
                    error_message="Questions could not be completed. Your findings are saved.",
                    retryable=False,
                )


@router.post("/requests/{request_id}/decisions/retry")
def retry_questions(
    request_id: str, background_tasks: BackgroundTasks,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    job_id = _parse_uuid(_project_meta(db, ctx.user.id, project.id).get("decision_job_id") or "")
    if not job_id or not settings.gemini_api_key.strip():
        return _api_error(409, "not_pending", "No pending questions to retry.")
    now = utcnow()
    # Only reclaim a running task after its lease expires (e.g. a server restart).
    claimed = db.execute(update(Job).where(
        Job.id == job_id, Job.owner_id == ctx.user.id, Job.project_id == project.id,
        Job.job_type == "run_cdd",
        (Job.status == "failed") | ((Job.status == "running") &
            (Job.locked_at < now - timedelta(seconds=settings.job_lease_seconds))),
    ).values(status="running", stage="cdd_proposing", error_code=None, error_message=None,
             locked_at=now, locked_by="interactive", finished_at=None, updated_at=now,
             attempt_count=Job.attempt_count + 1))
    if claimed.rowcount != 1:
        return _api_error(409, "already_running", "Questions are already being prepared.")
    db.commit()
    runner = StructuredLLMRunner(provider=GeminiProvider(api_key=settings.gemini_api_key),
                                 settings=settings, interactive=True, max_transient_retries=1)
    background_tasks.add_task(_background_decisions, db.get_bind(), ctx.user.id, project.id,
                              job_id, settings, runner, None, None, None)
    return JSONResponse(content={"id": str(job_id), "status": "running"})


@router.post("/requests/{request_id}/analyse")
def analyse_request_adapter(
    request_id: str,
    background_tasks: BackgroundTasks,
    progressive: bool = False,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    req = _get_initial_request(db, ctx.user.id, project.id)
    if req is None:
        return _api_error(404, "not_found", "No client message found for this project.")

    job = jobs_service.enqueue_job(
        db,
        owner_id=ctx.user.id,
        project_id=project.id,
        request_id=req.id,
        job_type="analyze_request",
        idempotency_key=f"analyze_request:{req.id}:v1",
        max_attempts=settings.job_max_attempts,
    )

    decision_job_id = None
    used_engine = "Local Rules + Verifier (No GEMINI_API_KEY)"
    if settings.gemini_api_key.strip():
        provider = GeminiProvider(api_key=settings.gemini_api_key)
        progressive = progressive and not has_override_engine()
        runner = StructuredLLMRunner(
            provider=provider, settings=settings, interactive=progressive,
            max_transient_retries=1 if progressive else 2,
        )
        try:
            category = website_category(req.raw_text, project.profile_key)
            if progressive:
                claimed = db.execute(update(Job).where(
                    Job.id == job.id, Job.owner_id == ctx.user.id,
                    Job.status.in_(["queued", "failed"]),
                ).values(status="running", locked_by="interactive", locked_at=utcnow()))
                if claimed.rowcount != 1:
                    return _api_error(409, "already_started", "This analysis has already started.")
            cached, research = _prefetch_patterns(runner, db, ctx.user.id, category)
            pipeline_service.execute_analyze_request_job(db, job=job, runner=runner)
            jobs_service.mark_job_succeeded(db, job)
            cdd_job = jobs_service.enqueue_job(
                db, owner_id=ctx.user.id, project_id=project.id, request_id=req.id,
                job_type="run_cdd",
                idempotency_key=f"run_cdd:{req.id}:auto:{uuid.uuid4().hex[:8]}",
                max_attempts=settings.job_max_attempts, commit=False,
            )
            if progressive:
                cdd_job.status = "running"
                cdd_job.stage = "cdd_proposing"
                cdd_job.locked_at = utcnow()
                cdd_job.locked_by = "interactive"
                cdd_job.attempt_count = 1
                decision_job_id = str(cdd_job.id)
                used_engine = f"Gemini ({settings.gemini_model}) + Verifier"
                background_tasks.add_task(
                    _background_decisions, db.get_bind(), ctx.user.id, project.id, cdd_job.id,
                    settings, runner, category, cached, research,
                )
            else:
                db.commit()
                try:
                    _finish_decisions(db, project, cdd_job, runner, settings, category,
                                      cached, research, interactive=False)
                except Exception as cdd_exc:
                    db.rollback()
                    jobs_service.mark_job_failed(
                        db, cdd_job, error_code=type(cdd_exc).__name__,
                        error_message="Could not finish decision analysis.", retryable=False,
                    )
                    raise
                used_engine = f"Gemini ({settings.gemini_model}) + CDD Critic"
        except (RateLimitError, LLMRateLimitError) as exc:
            db.rollback()
            jobs_service.mark_job_failed(
                db,
                job,
                error_code="rate_limited",
                error_message=str(exc)[:400],
                retryable=True,
            )
            return _api_error(429, "rate_limited", str(exc))
        except LLMError as exc:
            db.rollback()
            jobs_service.mark_job_failed(
                db,
                job,
                error_code=getattr(exc, "error_code", "llm_error"),
                error_message=str(exc)[:400],
                retryable=False,
            )
            return _api_error(502, "llm_error", f"Gemini analysis failed: {exc}")
        except Exception as exc:
            db.rollback()
            jobs_service.mark_job_failed(
                db,
                job,
                error_code=type(exc).__name__,
                error_message=str(exc)[:400],
                retryable=False,
            )
            return _api_error(502, "analysis_failed", f"Analysis failed: {exc}")
    else:
        _run_deterministic_extraction(
            db, owner_id=ctx.user.id, project=project, req=req, job_id=job.id
        )
        job.status = "succeeded"
        job.stage = "completed"
        job.finished_at = utcnow()

    audit_service.record_event(
        db,
        owner_id=ctx.user.id,
        project_id=project.id,
        entity_type="project_meta",
        entity_id=project.id,
        action="analysed",
        metadata={"engine_label": used_engine, "decision_job_id": decision_job_id},
    )
    db.commit()
    extra = {}
    if progressive:
        # Send the verified rows with the response so opening Evidence Review needs
        # neither a workspace reload nor another round trip for the findings.
        findings = _list_project_findings(db, ctx.user.id, project.id)
        if decision_job_id:
            summary = _summary(project, req, _project_meta(db, ctx.user.id, project.id),
                               findings, set(), [], {}, None, set(), [], [])
        else:
            summary = _serialize_request_summary(db, ctx.user.id, project)
        extra = {"project": summary, "findings": findings}
        db.commit()  # Release the read connection before background AI work.

    return JSONResponse(
        content={
            **extra,
            "id": str(job.id),
            "request_id": str(project.id),
            "status": job.status,
            "step": job.stage,
            "error": job.error_message if job.status == "failed" else None,
            "created_at": job.created_at.isoformat(),
        }
    )


@router.get("/requests/{request_id}/findings")
def list_findings_adapter(
    request_id: str,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    return JSONResponse(content=_list_project_findings(db, ctx.user.id, project.id))


@router.post("/requests/{request_id}/findings", status_code=status.HTTP_201_CREATED)
def add_manual_finding_adapter(
    request_id: str,
    payload: FrontendManualFindingPayload,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    req = _get_initial_request(db, ctx.user.id, project.id)
    if req is None:
        return _api_error(404, "not_found", "No client message found for this project.")
    try:
        finding = findings_service.create_manual_finding(
            db,
            owner_id=ctx.user.id,
            project_id=project.id,
            request_id=req.id,
            kind=_frontend_type_to_kind(payload.type),
            certainty=payload.status,
            statement=payload.statement,
            quote=payload.quote,
        )
        existing_count = len(_list_project_findings(db, ctx.user.id, project.id))
        meta = {
            "code": f"E-{existing_count:02d}",
            "frontend_type": payload.type,
            "explanation": payload.explanation or "Added manually by reviewer.",
        }
        audit_service.record_event(
            db,
            owner_id=ctx.user.id,
            project_id=project.id,
            entity_type="finding_meta",
            entity_id=finding.id,
            action="manual_created",
            metadata=meta,
        )
        db.commit()
    except AppError as exc:
        return _api_error(exc.status_code, exc.code, exc.message, exc.details)

    loaded = findings_service.get_finding_for_owner(
        db, owner_id=ctx.user.id, project_id=project.id, finding_id=finding.id
    )
    return JSONResponse(status_code=201, content=_serialize_finding(loaded, existing_count, meta))


@router.patch("/findings/{finding_id}")
def review_finding_adapter(
    finding_id: str,
    payload: FrontendReviewFindingPayload,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    fid = _parse_uuid(finding_id)
    if fid is None:
        return _api_error(404, "not_found", "Finding not found.")
    finding = db.execute(
        select(Finding)
        .options(selectinload(Finding.quotes))
        .where(Finding.id == fid, Finding.owner_id == ctx.user.id)
    ).scalar_one_or_none()
    if finding is None:
        return _api_error(404, "not_found", "Finding not found.")
    if finding.version != payload.row_version:
        return _api_error(409, "version_conflict", "This finding was updated elsewhere.")

    before_state = _review_status_to_frontend(finding.review_status)
    meta_updates: dict[str, Any] = {}
    if payload.action == "confirm":
        finding.review_status = "confirmed"
        meta_updates["review_state"] = "confirmed"
    elif payload.action == "edit":
        if payload.statement and payload.statement.strip():
            finding.statement = payload.statement.strip()
            finding.is_user_edited = True
        finding.review_status = "edited"
        meta_updates["review_state"] = "edited"
        if payload.explanation is not None:
            meta_updates["explanation"] = payload.explanation.strip()
    elif payload.action == "dismiss":
        finding.review_status = "rejected"
        meta_updates["review_state"] = "dismissed"
    elif payload.action == "reject":
        finding.review_status = "rejected"
        meta_updates["review_state"] = "rejected"
    elif payload.action == "reopen":
        finding.review_status = "pending"
        meta_updates["review_state"] = "suggested"

    finding.version += 1
    audit_service.record_event(
        db,
        owner_id=ctx.user.id,
        project_id=finding.project_id,
        entity_type="finding_meta",
        entity_id=finding.id,
        action=f"reviewed_{payload.action}",
        metadata=meta_updates,
    )
    audit_service.record_event(
        db,
        owner_id=ctx.user.id,
        project_id=finding.project_id,
        entity_type="finding",
        entity_id=finding.id,
        action=f"finding.{payload.action}",
        metadata={
            "before": {"review_state": before_state},
            "after": {"review_state": meta_updates.get("review_state", before_state)},
        },
    )
    db.commit()
    db.refresh(finding)
    all_findings = _list_project_findings(db, ctx.user.id, finding.project_id)
    matched = next((f for f in all_findings if f["id"] == str(finding.id)), None)
    return JSONResponse(content=matched or _serialize_finding(finding, 1, meta_updates))


@router.get("/requests/{request_id}/decisions")
def get_decisions_adapter(
    request_id: str,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    if _project_meta(db, ctx.user.id, project.id).get("decision_job_id"):
        return _api_error(409, "decisions_pending", "Finish preparing the project questions first.")
    return JSONResponse(content=_build_decisions_workspace(db, ctx.user.id, project))


@router.post("/decisions/{decision_id}/suggest-answer")
def suggest_decision_answer(
    decision_id: str,
    payload: SuggestClarificationPayload | None = None,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    did = _parse_uuid(decision_id)
    dec = db.scalar(select(Decision).where(Decision.id == did, Decision.owner_id == ctx.user.id)) if did else None
    if dec is None:
        return _api_error(404, "not_found", "Decision not found.")
    project = projects_service.get_project(db, owner_id=ctx.user.id, project_id=dec.project_id)
    workspace = _build_decisions_workspace(db, ctx.user.id, project)
    question = next((d for d in workspace["decisions"] if d["id"] == decision_id), None)
    if not question or question["review_state"] != "open" or question["answer_mode"] != "text":
        return _api_error(409, "not_open_clarification", "Choose an open written-answer question.")
    if not settings.gemini_api_key.strip():
        return _api_error(503, "llm_not_configured", "AI autofill requires Gemini to be configured.")
    reviewed = _list_project_findings(db, ctx.user.id, project.id)
    context = {
        "question": question["question"],
        "current_answer_draft": payload.draft_answer.strip() if payload else "",
        "affected_deliverables": question["affected_deliverables"],
        "confirmed_requirements": [f["statement"] for f in reviewed if _is_confirmed_requirement(f)],
        "related_uncertainties": [
            {"statement": f["statement"], "explanation": f["explanation"]}
            for f in reviewed if f["id"] in question["trigger_finding_ids"] and f["status"] in {"missing", "unclear"}
        ],
        "saved_answers": [
            {"question": d["question"], "answer": next((o["label"] for o in d["options"] if o["key"] == d["answer"]), d["answer"])}
            for d in workspace["decisions"] if d["review_state"] == "answered" and d["answer"]
        ],
    }
    runner = StructuredLLMRunner(GeminiProvider(api_key=settings.gemini_api_key), settings)
    try:
        suggestion = runner.run_structured(
            db, job_id=None, project_id=project.id, owner_id=ctx.user.id,
            stage="suggest_clarification", prompt=load_prompt("suggest_clarification", "v1"),
            user_content=fence_untrusted_text("project_context", json.dumps(context, ensure_ascii=False)),
            response_schema=SuggestedClarification,
        )
    except (LLMRateLimitError, RateLimitError):
        db.rollback()
        return _api_error(429, "rate_limited", "AI is busy. Try again later or enter the answer manually.")
    except LLMError:
        db.rollback()
        return _api_error(502, "llm_error", "AI could not draft an answer. Try again or enter it manually.")
    answer = suggestion.answer.strip()
    if not answer:
        return _api_error(502, "empty_suggestion", "AI returned an empty suggestion. Please try again.")
    return JSONResponse(content={"answer": answer})


@router.patch("/decisions/{decision_id}")
def update_decision_adapter(
    decision_id: str,
    payload: FrontendUpdateDecisionPayload,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    did = _parse_uuid(decision_id)
    if did is None:
        return _api_error(404, "not_found", "Decision not found.")
    dec = db.execute(
        select(Decision).where(Decision.id == did, Decision.owner_id == ctx.user.id)
    ).scalar_one_or_none()
    if dec is None:
        return _api_error(404, "not_found", "Decision not found.")
    if dec.id in decision_ids_using_rejected_evidence(
        db, owner_id=ctx.user.id, project_id=dec.project_id
    ):
        return _api_error(
            409, "decision_evidence_rejected", "The evidence for this AI decision was rejected."
        )
    if dec.version != payload.row_version:
        return _api_error(409, "version_conflict", "This decision was updated elsewhere.")

    if payload.action == "answer":
        label = (payload.answer or "").strip()
        if not label or len(label) > 500:
            return _api_error(422, "invalid_answer", "Enter an answer of up to 500 characters.")
        for idx, opt_label in enumerate(dec.options_json):
            if _option_key(opt_label, idx) == payload.answer or opt_label == payload.answer:
                label = opt_label
                break
        dec.selected_answer = label
        dec.answer_source = "user_confirmed"
        dec.status = "resolved"
        dec.review_status = "accepted"
    elif payload.action == "dismiss":
        dec.review_status = "dismissed"
        dec.dismiss_reason = "Dismissed in Decision Workspace"
    elif payload.action == "reopen":
        dec.status = "reopened"
        dec.review_status = "pending"
        dec.selected_answer = None

    dec.version += 1
    audit_service.record_event(
        db,
        owner_id=ctx.user.id,
        project_id=dec.project_id,
        entity_type="decision",
        entity_id=dec.id,
        action=f"decision.{payload.action}",
        metadata={
            "status": dec.status,
            "review_status": dec.review_status,
            "selected_answer": dec.selected_answer,
        },
    )
    db.commit()

    project = projects_service.get_project(db, owner_id=ctx.user.id, project_id=dec.project_id)
    return JSONResponse(content=_build_decisions_workspace(db, ctx.user.id, project))


def _build_brief_data(
    db: Session,
    owner_id: uuid.UUID,
    project: Project,
    settings: Settings | None = None,
    decisions_ws: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta = _project_meta(db, owner_id, project.id)
    findings = _list_project_findings(db, owner_id, project.id)
    ws = (
        decisions_ws
        if decisions_ws is not None
        else _build_decisions_workspace(
            db,
            owner_id,
            project,
            all_findings=findings,
            project_meta=meta,
        )
    )
    latest_bl = baselines_service.get_latest_baseline(db, owner_id=owner_id, project_id=project.id)
    draft = db.execute(
        select(BriefDraft).where(
            BriefDraft.owner_id == owner_id, BriefDraft.project_id == project.id
        )
    ).scalar_one_or_none()

    confirmed_reqs = []
    functional_reqs = []
    constraints = []
    contradictions: list[dict[str, Any]] = []
    unresolved_pool: list[dict[str, Any]] = []
    criterion_sources: list[dict[str, Any]] = []
    clarification_ids = {
        finding_id
        for decision in ws["decisions"]
        if decision["review_state"] in {"open", "answered"}
        for finding_id in decision["clarification_finding_ids"]
    }

    for f in findings:
        if f["review_state"] in {"rejected", "dismissed"}:
            continue
        item = {
            "id": f["id"],
            "code": f["code"],
            "type": f["type"],
            "status": f["status"],
            "review_state": f["review_state"],
            "statement": f["statement"],
            "raw_statement": f["statement"],
            "quote": f["spans"][0]["quote"] if f["spans"] else None,
            "contradiction": bool(f.get("contradiction", False)),
        }
        if f.get("contradiction", False):
            contradictions.append(
                {
                    "id": f["id"],
                    "code": f["code"],
                    "statement": f["statement"],
                    "note": f.get("contradiction_note") or f.get("explanation") or "Conflicting client passages require resolution.",
                    "passages": [s["quote"] for s in f.get("spans", [])[:2] if s.get("quote")],
                }
            )
        if _is_confirmed_requirement(f):
            confirmed_reqs.append(item)
            criterion_sources.append({
                "id": f["id"], "code": f["code"], "kind": f["type"],
                "statement": f["statement"],
            })
            if f["type"] in {"feature", "objective", "deliverable"}:
                functional_reqs.append(item)
            elif f["type"] in {"constraint", "date"}:
                constraints.append(item)
        else:
            # Keep unconfirmed requested features visible (never marked confirmed)
            # so Functional Requirements isn't blank on ambiguous/conflicting briefs.
            if f["type"] in {"feature", "deliverable"} and f["status"] in {"confirmed", "unclear"}:
                functional_reqs.append(item)
            elif f["type"] in {"constraint", "date"} and not f.get("contradiction", False):
                constraints.append(item)
            if f["id"] not in clarification_ids:
                unresolved_pool.append(
                    {
                        "id": f["id"],
                        "code": f["code"],
                        "kind": "finding",
                        "question": f["statement"],
                        "why_it_matters": f["explanation"] or "Needs explicit client confirmation.",
                        "status": f["status"],
                    }
                )

    decisions_summary = []
    for d in ws["decisions"]:
        ans_label = "To be confirmed"
        if d["review_state"] == "answered" and d["answer"]:
            opt = next((o for o in d["options"] if o["key"] == d["answer"]), None)
            ans_label = opt["label"] if opt else d["answer"]
            criterion_sources.append({
                "id": d["id"], "code": d["code"], "kind": "decision",
                "statement": ans_label, "question": d["question"],
                "deliverables": d["affected_deliverables"],
                "finding_ids": d["trigger_finding_ids"],
            })
        elif d["review_state"] == "open":
            unresolved_pool.insert(
                0,
                {
                    "id": d["id"],
                    "code": d["code"],
                    "kind": "decision",
                    "question": d["question"],
                    "why_it_matters": d["why_it_matters"],
                    "status": "open",
                },
            )
        decisions_summary.append(
            {
                "id": d["id"],
                "code": d["code"],
                "question": d["question"],
                "review_state": d["review_state"],
                "answer": d["answer"],
                "answer_label": ans_label,
                "basis": d["basis"],
            }
        )

    summary_context = {
        "project_title": project.title,
        "reviewed_scope": criterion_sources,
        "open_items": unresolved_pool,
        "requested_scope": [
            f["statement"] for f in findings if f["review_state"] not in {"rejected", "dismissed"}
            and f["status"] == "confirmed" and not _is_confirmed_requirement(f)
            and f["type"] in {"objective", "feature", "deliverable"}
        ],
    }
    summary_hash = hashlib.sha256(json.dumps(summary_context, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cached_summary = meta.get("generated_brief_summary") or {}
    summary_manual = meta.get("brief_summary_manual", {})
    editable_fields = ("brief_objective", "brief_scope_constraints", "brief_assumptions")
    manual_fields = {field for field in editable_fields if field in meta and summary_manual.get(field, True)}
    # Old briefs sometimes persisted the former stock defaults on approval.
    # Replace those defaults in the new editable draft while retaining actual edits.
    if "brief_objective" not in summary_manual and meta.get("brief_objective") == (
        f"Deliver a clear, reliable scope for {project.title} backed by verified client evidence."
    ):
        manual_fields.discard("brief_objective")
    if "brief_assumptions" not in summary_manual and meta.get("brief_assumptions") == [
        "All unresolved decisions remain marked 'To be confirmed' until human approval.",
        "Visual assets, product pricing, and copy are supplied by the client unless noted.",
    ]:
        manual_fields.discard("brief_assumptions")
    if cached_summary.get("source_hash") == summary_hash:
        summary = summary_service.BriefSummary.model_validate(cached_summary["fields"])
    else:
        summary = summary_service.fallback_summary(summary_context)
        if settings and settings.gemini_api_key.strip() and len(manual_fields) < len(editable_fields):
            runner = StructuredLLMRunner(GeminiProvider(api_key=settings.gemini_api_key), settings)
            try:
                summary = summary_service.generate_summary(db, runner=runner, owner_id=owner_id,
                                                           project_id=project.id, context=summary_context)
            except (LLMError, RateLimitError):
                db.rollback()
            else:
                audit_service.record_event(
                    db, owner_id=owner_id, project_id=project.id, entity_type="project_meta", entity_id=project.id,
                    action="brief_summary_generated",
                    metadata={"generated_brief_summary": {"source_hash": summary_hash, "fields": summary.model_dump()}},
                )
                db.commit()
    objective = meta["brief_objective"] if "brief_objective" in manual_fields else summary.objective
    assumptions = meta["brief_assumptions"] if "brief_assumptions" in manual_fields else summary.assumptions
    scope_constraints = meta["brief_scope_constraints"] if "brief_scope_constraints" in manual_fields else summary.constraints
    source_versions = {
        source["id"]: hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
        for source in criterion_sources
    }
    source_hash = hashlib.sha256(
        json.dumps(criterion_sources, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    saved_versions = meta.get("brief_criteria_sources")
    if "brief_criteria" in meta and (saved_versions is None or saved_versions == source_versions):
        # Human-edited criteria are retained, including an intentionally empty list.
        criteria = meta["brief_criteria"]
    elif "brief_criteria" not in meta and draft and draft.acceptance_criteria_json and "given_text" in draft.acceptance_criteria_json[0]:
        criteria = draft.acceptance_criteria_json
    else:
        cached = meta.get("generated_criteria") or {}
        if cached.get("source_hash") == source_hash:
            criteria = cached["rows"]
        else:
            criteria = criteria_service.compose_criteria(criterion_sources)
            if criterion_sources and settings and settings.gemini_api_key.strip():
                runner = StructuredLLMRunner(GeminiProvider(api_key=settings.gemini_api_key), settings)
                try:
                    criteria = criteria_service.generate_criteria(
                        db, runner=runner, owner_id=owner_id, project_id=project.id,
                        sources=criterion_sources,
                    )
                except (LLMError, RateLimitError):
                    db.rollback()
                else:
                    audit_service.record_event(
                        db, owner_id=owner_id, project_id=project.id,
                        entity_type="project_meta", entity_id=project.id,
                        action="criteria_generated",
                        metadata={"generated_criteria": {"source_hash": source_hash, "rows": criteria}},
                    )
                    db.commit()
        if saved_versions is not None and "brief_criteria" in meta:
            # Keep edits to unchanged sources, including deliberate deletions. Only
            # add drafts for newly confirmed or changed sources.
            unchanged = {sid for sid, version in source_versions.items() if saved_versions.get(sid) == version}
            saved_rows = meta["brief_criteria"]
            criteria = [row for row in saved_rows if not (row.get("finding_id") or row.get("decision_id"))
                        or (row.get("finding_id") or row.get("decision_id")) in unchanged] + [
                row for row in criteria if (row.get("finding_id") or row.get("decision_id")) not in unchanged
            ]

    # Deduplicate near-identical clarification questions (Doc Sec 06: avoid duplicates)
    deduped_unresolved: list[dict[str, Any]] = []
    seen_norms: set[str] = set()
    seen_token_sets: list[set[str]] = []
    _stop = {
        "the", "and", "for", "that", "this", "with", "from", "will", "should",
        "would", "could", "can", "are", "was", "were", "what", "which", "how",
        "who", "does", "you", "your", "our", "their", "clarify", "confirm",
    }
    for entry in unresolved_pool:
        raw_q = str(entry.get("question") or "").strip().lower()
        norm_q = re.sub(r"[^a-z0-9\s]", "", raw_q)
        norm_q = " ".join(norm_q.split())
        if not norm_q or norm_q in seen_norms:
            continue
        tokens = {t for t in norm_q.split() if len(t) >= 3 and t not in _stop}
        is_dup = False
        if len(tokens) >= 3:
            for prev in seen_token_sets:
                union = tokens | prev
                if union and (len(tokens & prev) / len(union)) >= 0.72:
                    is_dup = True
                    break
        if is_dup:
            continue
        seen_norms.add(norm_q)
        if len(tokens) >= 3:
            seen_token_sets.append(tokens)
        deduped_unresolved.append(entry)
    unresolved_pool = deduped_unresolved

    return {
        "request_id": str(project.id),
        "project_title": project.title,
        "client_name": meta.get("client_name") or "Client",
        "objective": objective,
        "confirmed_requirements": confirmed_reqs,
        "functional_requirements": functional_reqs,
        "non_functional_requirements": [{"label": "Constraint", "value": value} for value in scope_constraints],
        "constraints": constraints,
        "contradictions": contradictions,
        "scope_constraints": scope_constraints,
        "generated_summary": summary.model_dump(),
        "assumptions": assumptions,
        "unresolved_questions": unresolved_pool[:CLIENT_QUESTION_CAP],
        "deferred_open_questions": unresolved_pool[CLIENT_QUESTION_CAP:],
        "client_question_cap": CLIENT_QUESTION_CAP,
        "decisions": decisions_summary,
        "deliverables": [
            {
                "id": dl["id"],
                "code": dl["code"],
                "name": dl["name"],
                "description": dl["description"],
                "readiness": dl["readiness"],
                "blocked_reason": dl["blocked_reason"],
                "active_workflow_note": dl["active_workflow_note"],
            }
            for dl in ws["deliverables"]
        ],
        "acceptance_criteria": criteria,
        "criteria_source_versions": source_versions,
        "open_item_count": len(unresolved_pool),
        "latest_version_number": latest_bl.baseline_number if latest_bl else None,
        "latest_version_id": str(latest_bl.id) if latest_bl else None,
        "latest_version_status": "approved" if latest_bl else None,
    }


@router.get("/requests/{request_id}/brief")
def get_brief_adapter(
    request_id: str,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    if _project_meta(db, ctx.user.id, project.id).get("decision_job_id"):
        return _api_error(409, "decisions_pending", "Finish preparing the project questions first.")
    return JSONResponse(content=_build_brief_data(db, ctx.user.id, project, settings))


@router.post("/requests/{request_id}/baselines", status_code=status.HTTP_201_CREATED)
def approve_baseline_adapter(
    request_id: str,
    payload: FrontendApproveBaselinePayload,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    if _project_meta(db, ctx.user.id, project.id).get("decision_job_id"):
        return _api_error(409, "decisions_pending", "Finish preparing the project questions first.")

    if not payload.confirm:
        return _api_error(422, "confirmation_required", "Confirm explicitly to approve the baseline.")

    # Save edited brief fields into project metadata
    meta_updates: dict[str, Any] = {}
    if payload.objective is not None:
        meta_updates["brief_objective"] = payload.objective
    if payload.assumptions is not None:
        meta_updates["brief_assumptions"] = payload.assumptions
    if payload.scope_constraints is not None:
        meta_updates["brief_scope_constraints"] = payload.scope_constraints
    elif payload.non_functional_requirements is not None:
        meta_updates["brief_scope_constraints"] = payload.non_functional_requirements
    summary_fields = {"brief_objective": "objective", "brief_scope_constraints": "constraints", "brief_assumptions": "assumptions"}
    if any(field in meta_updates for field in summary_fields) or payload.acceptance_criteria is not None:
        current = _build_brief_data(db, ctx.user.id, project)
    if any(field in meta_updates for field in summary_fields):
        manual = _project_meta(db, ctx.user.id, project.id).get("brief_summary_manual", {})
        meta_updates["brief_summary_manual"] = {
            **manual,
            **{field: meta_updates[field] != current["generated_summary"][key]
               for field, key in summary_fields.items() if field in meta_updates},
        }
    if payload.acceptance_criteria is not None:
        meta_updates["brief_criteria_sources"] = current["criteria_source_versions"]
        meta_updates["brief_criteria"] = [
            dict(row, status=criteria_service.criterion_status(row))
            for row in (c.model_dump() for c in payload.acceptance_criteria)
        ]
    if meta_updates:
        audit_service.record_event(
            db,
            owner_id=ctx.user.id,
            project_id=project.id,
            entity_type="project_meta",
            entity_id=project.id,
            action="brief_updated",
            metadata=meta_updates,
        )
        db.commit()

    # Ensure BriefDraft exists via the real service
    brief_data = _build_brief_data(db, ctx.user.id, project)
    draft = brief_service.generate_brief_draft(db, owner_id=ctx.user.id, project_id=project.id)
    baseline = baselines_service.approve_baseline(
        db,
        owner_id=ctx.user.id,
        project_id=project.id,
        change_summary=payload.title or "Human-approved baseline snapshot.",
        snapshot={
            "title": payload.title,
            "objective": brief_data["objective"],
            "constraints": brief_data["scope_constraints"],
            "assumptions": brief_data["assumptions"],
            "sections": draft.sections_json,
            "deliverables": draft.deliverables_json,
            "acceptance_criteria": draft.acceptance_criteria_json,
            "confirmed_requirements": brief_data["confirmed_requirements"],
            "acceptance_criteria_rows": brief_data["acceptance_criteria"],
            "source_draft_version": draft.version,
        },
    )

    return JSONResponse(status_code=201, content=_serialize_version(baseline, is_latest=True))


@router.get("/requests/{request_id}/versions")
def list_versions_adapter(
    request_id: str,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    baselines = baselines_service.list_baselines(db, owner_id=ctx.user.id, project_id=project.id)
    return JSONResponse(
        content=[_serialize_version(b, is_latest=(i == 0)) for i, b in enumerate(baselines)]
    )


@router.get("/requests/{request_id}/changes")
def list_changes_adapter(
    request_id: str,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")
    return JSONResponse(content=_list_project_changes(db, ctx.user.id, project))


_ACKNOWLEDGMENT = re.compile(
    r"(?:thanks(?: so much| a lot| for (?:the update|sending (?:it|this)(?: over)?))?"
    r"|thank you(?: so much| very much| for (?:the update|sending (?:it|this)(?: over)?))?"
    r"|(?:(?:everything|this|it) )?looks? (?:good|great|fine|perfect)(?: to me)?"
    r"|(?:all|sounds) (?:good|great)"
    r"|(?:okay|ok|got it|noted|agreed|perfect|great)"
    r"|no (?:scope )?changes?(?: (?:needed|required))?"
    r"|(?:keep|leave) (?:everything|the scope|it) as (?:is|it is)"
    r"|(?:scope|everything) (?:is |remains )?unchanged)"
)


def _is_acknowledgment(clause: str) -> bool:
    normalized = " ".join(clause.casefold().split()).strip(" .!?")
    return _ACKNOWLEDGMENT.fullmatch(normalized) is not None


def _scope_clauses(message: str) -> list[str]:
    """Drop standalone acknowledgments while preserving the exact change text."""
    clauses = re.split(r"\band\b|[,;\n]+|(?<=[.!?])\s+", message, flags=re.IGNORECASE)
    return [
        clause.strip()
        for clause in clauses
        if clause.strip() and not _is_acknowledgment(clause)
    ]


@router.post("/baselines/{baseline_id}/compare")
def compare_followup_adapter(
    baseline_id: str,
    payload: FrontendComparePayload,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    bid = _parse_uuid(baseline_id)
    if bid is None:
        return _api_error(404, "not_found", "Baseline not found.")
    baseline = db.execute(
        select(ScopeBaseline).where(ScopeBaseline.id == bid, ScopeBaseline.owner_id == ctx.user.id)
    ).scalar_one_or_none()
    if baseline is None:
        return _api_error(404, "not_found", "Baseline not found.")
    project = projects_service.get_project(db, owner_id=ctx.user.id, project_id=baseline.project_id)

    clauses = _scope_clauses(payload.message)
    if not clauses and payload.message.strip():
        return JSONResponse(content=[])

    req, job, _bl = changes_service.submit_change_message(
        db,
        owner_id=ctx.user.id,
        project_id=project.id,
        raw_text=payload.message,
        settings=settings,
        baseline_id=baseline.id,
    )

    if settings.gemini_api_key.strip():
        provider = GeminiProvider(api_key=settings.gemini_api_key)
        runner = StructuredLLMRunner(provider=provider, settings=settings)
        try:
            changes_service.execute_analyze_change_job(
                db,
                job=job,
                runner=runner,
                critic_model=settings.gemini_critic_model,
            )
            jobs_service.mark_job_succeeded(db, job)
        except (RateLimitError, LLMRateLimitError) as exc:
            db.rollback()
            jobs_service.mark_job_failed(
                db,
                job,
                error_code="rate_limited",
                error_message=str(exc)[:400],
                retryable=True,
            )
            return _api_error(429, "rate_limited", str(exc))
        except LLMError as exc:
            db.rollback()
            jobs_service.mark_job_failed(
                db,
                job,
                error_code=getattr(exc, "error_code", "llm_error"),
                error_message=str(exc)[:400],
                retryable=False,
            )
            return _api_error(502, "llm_error", f"Gemini scope comparison failed: {exc}")
        except Exception as exc:
            db.rollback()
            jobs_service.mark_job_failed(
                db,
                job,
                error_code=type(exc).__name__,
                error_message=str(exc)[:400],
                retryable=False,
            )
            return _api_error(502, "compare_failed", f"Scope comparison failed: {exc}")

        _ensure_work_items_for_decisions(db, ctx.user.id, project)
        ws = _build_decisions_workspace(db, ctx.user.id, project)
        created_items = db.execute(
            select(ChangeItem)
            .join(ChangeAnalysis, ChangeItem.change_analysis_id == ChangeAnalysis.id)
            .where(
                ChangeAnalysis.owner_id == ctx.user.id,
                ChangeAnalysis.request_id == req.id,
            )
        ).scalars().all()
        for item in created_items:
            low_s = f"{item.summary} {item.quote_text or ''}".lower()
            aff_dels = [
                {
                    "id": dl["id"],
                    "code": dl["code"],
                    "name": dl["name"],
                    "readiness": dl["readiness"],
                    "blocked_reason": dl["blocked_reason"],
                }
                for dl in ws["deliverables"]
                if any(
                    k in low_s
                    for k in ("deliver", "ship", "payment", "cod", "cash", "checkout", "order")
                    if k in dl["name"].lower()
                    or (k in {"deliver", "ship"} and "fulfill" in dl["name"].lower())
                    or (k in {"cod", "cash"} and "payment" in dl["name"].lower())
                )
            ]
            audit_service.record_event(
                db,
                owner_id=ctx.user.id,
                project_id=project.id,
                entity_type="change_meta",
                entity_id=item.id,
                action="compared",
                metadata={
                    "title": f"Proposed {item.change_type}: {item.summary[:55]}",
                    "before_text": item.baseline_ref
                    or f"Baseline v{baseline.baseline_number}",
                    "after_text": item.summary,
                    "affected_deliverables": aff_dels,
                },
            )
        db.commit()
        return JSONResponse(content=_list_project_changes(db, ctx.user.id, project))

    # Offline fallback only when GEMINI_API_KEY is not configured.
    analysis = ChangeAnalysis(
        owner_id=ctx.user.id,
        project_id=project.id,
        baseline_id=baseline.id,
        request_id=req.id,
        job_id=job.id,
    )
    db.add(analysis)
    db.flush()

    ws = _build_decisions_workspace(db, ctx.user.id, project)
    for clause in clauses[:6]:
        match = locate_verbatim_quote(payload.message, clause)
        change_type = "added"
        low_c = clause.lower()
        if any(w in low_c for w in ("remove", "drop", "skip", "without")):
            change_type = "removed"
        elif any(w in low_c for w in ("change", "instead", "replace", "update")):
            change_type = "changed"
        elif any(w in low_c for w in ("only", "actually", "conflict")):
            change_type = "contradicting"

        baseline_ref = None
        summary = clause
        if change_type == "removed":
            target = re.fullmatch(
                r"(?:please\s+)?(?:remove|drop|skip|without)\s+(.+)", clause, re.IGNORECASE
            )
        elif change_type == "changed":
            target = re.fullmatch(
                r"(?:please\s+)?(?:change|replace|update)\s+(.+?)\s+(?:to|with)\s+(.+)",
                clause, re.IGNORECASE,
            )
            if target:
                summary = target.group(2).strip()
        else:
            target = None
        if target:
            requirement = _resolve_baseline_requirement(
                (baseline.snapshot_json or {}).get("confirmed_requirements", []),
                target.group(1),
            )
            if requirement:
                baseline_ref = requirement["id"]

        item = ChangeItem(
            change_analysis_id=analysis.id,
            owner_id=ctx.user.id,
            change_type=change_type,
            baseline_ref=baseline_ref,
            summary=summary,
            quote_text=match.quote_text if match else None,
            start_offset=match.start_offset if match else None,
            end_offset=match.end_offset if match else None,
            validation_status="accepted" if match else "rejected",
            rejection_reason=None if match else "quote_not_found_in_message",
            review_status="pending",
        )
        db.add(item)
        db.flush()

        aff_dels = [
            {
                "id": dl["id"],
                "code": dl["code"],
                "name": dl["name"],
                "readiness": dl["readiness"],
                "blocked_reason": dl["blocked_reason"],
            }
            for dl in ws["deliverables"]
            if any(
                k in low_c
                for k in ("deliver", "ship", "payment", "cod", "cash", "checkout", "order")
                if k in dl["name"].lower()
                or (k in {"deliver", "ship"} and "fulfill" in dl["name"].lower())
                or (k in {"cod", "cash"} and "payment" in dl["name"].lower())
            )
        ]
        title = f"Proposed {change_type}: {clause[:55]}"
        audit_service.record_event(
            db,
            owner_id=ctx.user.id,
            project_id=project.id,
            entity_type="change_meta",
            entity_id=item.id,
            action="compared",
            metadata={
                "title": title,
                "before_text": f"Not specified in Baseline v{baseline.baseline_number}",
                "after_text": clause,
                "affected_deliverables": aff_dels,
            },
        )

    job.status = "succeeded"
    job.stage = "completed"
    job.finished_at = utcnow()
    db.commit()

    return JSONResponse(content=_list_project_changes(db, ctx.user.id, project))


@router.patch("/changes/{change_id}")
def review_change_adapter(
    change_id: str,
    payload: FrontendReviewChangePayload,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    cid = _parse_uuid(change_id)
    if cid is None:
        return _api_error(404, "not_found", "Change item not found.")
    item = db.execute(
        select(ChangeItem).where(ChangeItem.id == cid, ChangeItem.owner_id == ctx.user.id)
    ).scalar_one_or_none()
    if item is None:
        return _api_error(404, "not_found", "Change item not found.")
    if item.version != payload.row_version:
        return _api_error(409, "version_conflict", "Change item was updated elsewhere.")

    analysis = db.get(ChangeAnalysis, item.change_analysis_id)
    if analysis is None:
        return _api_error(404, "not_found", "Parent change analysis not found.")

    item.review_status = (
        "accepted"
        if payload.verdict == "accepted"
        else ("dismissed" if payload.verdict == "rejected" else "pending")
    )
    item.version += 1
    meta_updates: dict[str, Any] = {"verdict": payload.verdict}
    if payload.rationale is not None:
        meta_updates["rationale"] = payload.rationale
    if payload.timeline_note is not None:
        meta_updates["timeline_note"] = payload.timeline_note
    if payload.budget_note is not None:
        meta_updates["budget_note"] = payload.budget_note

    audit_service.record_event(
        db,
        owner_id=ctx.user.id,
        project_id=analysis.project_id,
        entity_type="change_meta",
        entity_id=item.id,
        action=f"verdict_{payload.verdict}",
        metadata=meta_updates,
    )
    db.commit()

    project = projects_service.get_project(db, owner_id=ctx.user.id, project_id=analysis.project_id)
    changes = _list_project_changes(db, ctx.user.id, project)
    matched = next((c for c in changes if c["id"] == str(item.id)), None)
    return JSONResponse(content=matched or {})


@router.post("/changes/apply")
def apply_changes_adapter(
    payload: FrontendApplyChangesPayload,
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> Response:
    project = _resolve_project(db, ctx.user.id, payload.request_id)
    if project is None:
        return _api_error(404, "not_found", "Project request not found.")

    # Serialize applies for a project on PostgreSQL. The unique baseline number
    # remains a second line of defense if two writers race.
    db.execute(select(Project.id).where(Project.id == project.id).with_for_update()).scalar_one()
    change_uuids = [_parse_uuid(raw) for raw in payload.change_ids]
    if None in change_uuids or len(set(change_uuids)) != len(change_uuids):
        return _api_error(400, "invalid_changes", "Provide unique valid change IDs.")
    by_id = {
        item.id: item
        for item in db.scalars(
            select(ChangeItem)
            .join(ChangeAnalysis)
            .where(
                ChangeItem.id.in_(change_uuids),
                ChangeItem.owner_id == ctx.user.id,
                ChangeAnalysis.owner_id == ctx.user.id,
                ChangeAnalysis.project_id == project.id,
            )
        )
    }
    if len(by_id) != len(change_uuids):
        return _api_error(404, "not_found", "One or more changes do not belong to this project.")
    items = [by_id[change_id] for change_id in change_uuids if change_id is not None]
    prev_bl = baselines_service.get_latest_baseline(db, owner_id=ctx.user.id, project_id=project.id)
    if prev_bl is None or any(ch.analysis.baseline_id != prev_bl.id for ch in items):
        return _api_error(409, "stale_baseline", "Compare against the latest baseline before applying changes.")
    if any(
        ch.review_status != "accepted" or ch.validation_status != "accepted"
        or ch.change_type not in {"added", "changed", "removed"}
        or not ch.quote_text or not ch.summary.strip()
        for ch in items
    ):
        return _api_error(409, "unapproved_changes", "Only accepted, validated scope changes can be applied.")

    snap = dict(prev_bl.snapshot_json or {})
    previous = snap.get("confirmed_requirements")
    if previous is None:
        return _api_error(409, "incompatible_baseline", "Approve a baseline with reviewable requirements first.")
    requirements = {item["id"]: dict(item) for item in previous}
    changed_ids: set[str] = set()
    added_ids: list[str] = []
    applied_summaries: list[str] = []
    for position, ch in enumerate(items, start=1):
        applied_summaries.append(ch.summary)
        if ch.change_type == "added":
            item_id = str(ch.id)
            added_ids.append(item_id)
            requirements[item_id] = {
                "id": item_id,
                "code": f"CHG-{prev_bl.baseline_number + 1}-{position:02d}",
                "type": "feature",
                "status": "confirmed",
                "review_state": "confirmed",
                "statement": ch.summary,
                "raw_statement": ch.summary,
                "quote": ch.quote_text,
            }
            continue
        target = _resolve_baseline_requirement(previous, ch.baseline_ref or "")
        if target is None or target["id"] in changed_ids:
            return _api_error(
                409, "unresolved_change_target",
                "Each modification or removal must identify a different requirement in the approved baseline.",
            )
        item_id = target["id"]
        changed_ids.add(item_id)
        if ch.change_type == "removed":
            del requirements[item_id]
        else:
            requirements[item_id].update(
                statement=ch.summary, raw_statement=ch.summary, quote=ch.quote_text
            )

    def revise_items(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        revised = []
        for entry in entries:
            item_id = entry.get("finding_id")
            if item_id not in changed_ids:
                revised.append(entry)
            elif item_id in requirements:
                revised.append({**entry, "text": requirements[item_id]["statement"]})
        return revised

    sections = [
        {**section, "items": revise_items(section.get("items", []))}
        for section in snap.get("sections", [])
    ]
    if added_ids:
        confirmed_section = next((sec for sec in sections if sec["heading"] == "Confirmed scope"), None)
        if confirmed_section is None:
            confirmed_section = {"heading": "Confirmed scope", "items": []}
            sections.append(confirmed_section)
        confirmed_section["items"].extend(
            {"finding_id": item_id, "text": requirements[item_id]["statement"], "source": "scope_change"}
            for item_id in added_ids
        )
    snap.update(
        title=f"Scope Baseline v{prev_bl.baseline_number + 1}",
        confirmed_requirements=list(requirements.values()),
        sections=sections,
        deliverables=revise_items(snap.get("deliverables", [])),
        applied_changes=applied_summaries,
    )
    changed_codes = {item.get("code") for item in previous if item["id"] in changed_ids}
    changed_codes.discard(None)
    for field in ("acceptance_criteria", "acceptance_criteria_rows"):
        snap[field] = [
            row for row in snap.get(field, [])
            if row.get("finding_id") not in changed_ids and row.get("finding_code") not in changed_codes
        ]
    summary_text = payload.summary or f"Applied {len(items)} accepted scope change(s)."
    new_bl = baselines_service.approve_baseline(
        db,
        owner_id=ctx.user.id,
        project_id=project.id,
        change_summary=summary_text,
        snapshot=snap,
        commit=False,
    )

    for ch in items:
        audit_service.record_event(
            db,
            owner_id=ctx.user.id,
            project_id=project.id,
            entity_type="change_meta",
            entity_id=ch.id,
            action="applied",
            metadata={"applied_in_version": new_bl.baseline_number},
        )
    db.commit()
    db.refresh(new_bl)
    return JSONResponse(content=_serialize_version(new_bl, is_latest=True))


@router.get("/audit")
def list_audit_adapter(
    request_id: str | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_workspace),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(AuditEvent).where(
        AuditEvent.owner_id == ctx.user.id,
        AuditEvent.entity_type.notin_(("finding_meta", "change_meta", "project_meta")),
    )
    if request_id:
        project = _resolve_project(db, ctx.user.id, request_id)
        if project is None:
            return []
        stmt = stmt.where(AuditEvent.project_id == project.id)
    events = db.execute(stmt.order_by(AuditEvent.created_at.desc()).limit(100)).scalars().all()
    return [
        {
            "id": str(ev.id),
            "actor_id": str(ev.owner_id),
            "request_id": str(ev.project_id) if ev.project_id else None,
            "entity": ev.entity_type,
            "entity_id": str(ev.entity_id) if ev.entity_id else "",
            "action": ev.action,
            "summary": (
                f"{ev.entity_type.replace('_', ' ').title()} · "
                f"{ev.action.replace('_', ' ')}"
            ),
            "before": (ev.metadata_json or {}).get("before"),
            "after": (ev.metadata_json or {}).get("after"),
            "created_at": ev.created_at.isoformat(),
        }
        for ev in events
    ]
