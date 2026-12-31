from app.rules.change_application import find_removal_match
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database import get_db
from app.models import (
    AcceptanceCriterion,
    AuditEvent,
    Decision,
    DecisionTrigger,
    Deliverable,
    Dependency,
    EvidenceSpan,
    Finding,
    Job,
    RequestRecord,
    ScopeChange,
    ScopeVersion,
    User,
)
from app.rules.decision_engine import (
    PACK_VERSION,
    WORKFLOW_CAP,
    evaluate_deliverable_readiness,
    is_pack_supported,
)
from app.rules.scope_diff import compare_message_to_baseline
from app.rules.span_validator import (
    compute_finding_fingerprint,
    compute_text_hash,
    locate_exact_span,
)
from app.schemas import (
    ApplyChangesRequest,
    AuditEventOut,
    BaselineApproveRequest,
    BriefOut,
    ChangeVerdictPatch,
    CompareRequest,
    DecisionOut,
    DecisionPatch,
    DecisionsWorkspaceOut,
    DeliverableOut,
    DependencyOut,
    FindingCreateManual,
    FindingOut,
    FindingPatch,
    JobOut,
    LoginRequest,
    RegisterRequest,
    RequestCreate,
    RequestCreatedOut,
    RequestSummaryOut,
    ScopeChangeOut,
    ScopeVersionOut,
    TokenResponse,
    UserOut,
)
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.services.analysis_service import log_audit, run_analysis_pipeline
from app.services.brief_service import build_brief_payload
from app.services.seed_service import ensure_demo_project, ensure_demo_user

router = APIRouter()


def _err(code: str, message: str, status_code: int, details: dict | None = None):
    raise HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message, "details": details or {}},
    )


def _get_owned_request(db: Session, request_id: str, user_id: str) -> RequestRecord:
    req = db.scalar(
        select(RequestRecord).where(
            RequestRecord.id == request_id,
            RequestRecord.owner_id == user_id,
        )
    )
    if not req:
        _err("not_found", "Project request not found.", status.HTTP_404_NOT_FOUND)
    return req


def _serialize_request_summary(db: Session, req: RequestRecord) -> RequestSummaryOut:
    findings = db.scalars(select(Finding).where(Finding.request_id == req.id)).all()
    decisions = db.scalars(select(Decision).where(Decision.request_id == req.id)).all()
    deliverables = db.scalars(select(Deliverable).where(Deliverable.request_id == req.id)).all()
    changes = db.scalars(select(ScopeChange).where(ScopeChange.request_id == req.id)).all()
    latest_ver = db.scalar(
        select(ScopeVersion)
        .where(ScopeVersion.request_id == req.id)
        .order_by(ScopeVersion.number.desc())
    )

    confirmed = sum(
        1 for f in findings
        if f.review_state not in {"dismissed", "rejected"}
        and (f.status == "confirmed" or f.review_state == "confirmed")
    )
    unclear = sum(
        1 for f in findings
        if f.review_state not in {"dismissed", "rejected", "confirmed"} and f.status == "unclear"
    )
    missing = sum(
        1 for f in findings
        if f.review_state not in {"dismissed", "rejected", "confirmed"} and f.status == "missing"
    )
    open_decisions = sum(1 for d in decisions if d.review_state in {"open", "candidate"})
    safe_deliverables = sum(1 for dl in deliverables if dl.readiness == "safe")
    blocked_deliverables = sum(1 for dl in deliverables if dl.readiness == "on_hold")
    conditional_deliverables = sum(1 for dl in deliverables if dl.readiness == "conditional")
    pending_changes = sum(1 for c in changes if c.verdict == "proposed" and c.kind != "unchanged")

    return RequestSummaryOut(
        id=req.id,
        title=req.title,
        client_name=req.client_name,
        original_text=req.original_text,
        text_hash=req.text_hash,
        profile=req.profile,
        status=req.status,
        engine_label=req.engine_label,
        is_demo=req.is_demo,
        created_at=req.created_at,
        latest_version_number=latest_ver.number if latest_ver else None,
        counts={
            "findings_total": len(findings),
            "confirmed": confirmed,
            "unclear": unclear,
            "missing": missing,
            "open_decisions": open_decisions,
            "decisions_total": len(decisions),
            "safe_deliverables": safe_deliverables,
            "blocked_deliverables": blocked_deliverables,
            "conditional_deliverables": conditional_deliverables,
            "scope_changes": len([c for c in changes if c.kind != "unchanged"]),
            "pending_changes": pending_changes,
        },
    )


# ---------- Health ----------
@router.get("/health")
def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "database": "postgresql" if settings.is_postgres else "sqlite",
        "llm_configured": bool(settings.llm_api_key and settings.llm_provider.lower() not in {"none", ""}),
    }


# ---------- Auth ----------
@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        _err("email_exists", "An account with this email already exists.", status.HTTP_409_CONFLICT)

    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        _err("invalid_credentials", "Invalid email or password.", status.HTTP_401_UNAUTHORIZED)
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/auth/demo", response_model=TokenResponse)
def demo_session(db: Session = Depends(get_db)):
    """Issues a real JWT for the seeded demo user so judges can explore in two clicks."""
    user = ensure_demo_user(db)
    ensure_demo_project(db, force_reset=False)
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/demo/reset", response_model=RequestSummaryOut)
def reset_demo_project(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    demo_req = ensure_demo_project(db, force_reset=True)
    return _serialize_request_summary(db, demo_req)


# ---------- Requests ----------
@router.get("/requests", response_model=List[RequestSummaryOut])
def list_requests(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reqs = db.scalars(
        select(RequestRecord)
        .where(RequestRecord.owner_id == user.id)
        .order_by(RequestRecord.is_demo.desc(), RequestRecord.created_at.desc())
    ).all()
    return [_serialize_request_summary(db, r) for r in reqs]


@router.post("/requests", response_model=RequestCreatedOut, status_code=status.HTTP_201_CREATED)
def create_request(
    payload: RequestCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw_text = payload.text
    if len(raw_text) > settings.max_request_chars:
        _err("text_too_long", f"Request exceeds {settings.max_request_chars} characters.", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    if not raw_text.strip():
        _err("empty_text", "Client message cannot be empty.", status.HTTP_422_UNPROCESSABLE_ENTITY)

    title = (payload.title or "").strip()
    if not title:
        preview = raw_text.strip().splitlines()[0][:58]
        title = f"Scope Analysis — {preview}" + ("..." if len(raw_text.strip()) > 58 else "")

    req = RequestRecord(
        owner_id=user.id,
        title=title,
        client_name=(payload.client_name or "Client").strip(),
        original_text=raw_text,  # FR-01: preserved verbatim, never updated
        text_hash=compute_text_hash(raw_text),
        profile=payload.profile or "ecommerce",
        status="saved",
        engine_label="deterministic-rules-v1",
        is_demo=False,
    )
    db.add(req)
    db.flush()

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=req.id,
        entity="request",
        entity_id=req.id,
        action="request_saved",
        summary=f"Saved client request '{req.title}' (SHA-256 verified).",
        after={"text_hash": req.text_hash, "profile": req.profile},
    )
    db.commit()
    db.refresh(req)
    return RequestCreatedOut(
        id=req.id,
        title=req.title,
        text_hash=req.text_hash,
        profile=req.profile,
        status=req.status,
    )


@router.get("/requests/{request_id}", response_model=RequestSummaryOut)
def get_request(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    return _serialize_request_summary(db, req)


@router.delete("/requests/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_request(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    db.delete(req)
    db.commit()
    return None


@router.post("/requests/{request_id}/analyse", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def analyse_request(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    job = run_analysis_pipeline(db, req, user.id)
    return JobOut.model_validate(job)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)
    if not job:
        _err("not_found", "Analysis job not found.", status.HTTP_404_NOT_FOUND)
    _get_owned_request(db, job.request_id, user.id)
    return JobOut.model_validate(job)


# ---------- Findings / Evidence ----------
@router.get("/requests/{request_id}/findings", response_model=List[FindingOut])
def list_findings(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    findings = db.scalars(
        select(Finding)
        .options(selectinload(Finding.spans))
        .where(Finding.request_id == req.id)
        .order_by(Finding.code)
    ).all()
    return [FindingOut.model_validate(f) for f in findings]


@router.post("/requests/{request_id}/findings", response_model=FindingOut, status_code=status.HTTP_201_CREATED)
def add_manual_finding(
    request_id: str,
    payload: FindingCreateManual,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    existing_count = len(db.scalars(select(Finding).where(Finding.request_id == req.id)).all())

    span_loc = None
    if payload.status != "missing" and payload.quote:
        span_loc = locate_exact_span(req.original_text, payload.quote.strip())
        if not span_loc:
            _err(
                "invalid_span",
                "Quoted passage does not match the original client message verbatim.",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

    fp = compute_finding_fingerprint(payload.type, payload.statement, span_loc[2] if span_loc else None)
    existing_fp = db.scalar(
        select(Finding).where(Finding.request_id == req.id, Finding.fingerprint == fp)
    )
    if existing_fp:
        _err("duplicate_finding", "A finding with this statement and quote already exists.", status.HTTP_409_CONFLICT)

    finding = Finding(
        request_id=req.id,
        code=f"E-{existing_count + 1:02d}",
        type=payload.type,
        status=payload.status,
        statement=payload.statement.strip(),
        explanation=(payload.explanation or "").strip() or None,
        basis="human",
        review_state="confirmed" if payload.status == "confirmed" else "suggested",
        contradiction=False,
        fingerprint=fp,
        row_version=1,
    )
    db.add(finding)
    db.flush()

    if span_loc:
        db.add(
            EvidenceSpan(
                finding_id=finding.id,
                start_pos=span_loc[0],
                end_pos=span_loc[1],
                quote=span_loc[2],
                is_valid=True,
            )
        )

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=req.id,
        entity="finding",
        entity_id=finding.id,
        action="finding_added_manual",
        summary=f"Manually added {finding.code}: {finding.statement}",
    )
    db.commit()
    reloaded = db.scalar(select(Finding).options(selectinload(Finding.spans)).where(Finding.id == finding.id))
    return FindingOut.model_validate(reloaded)


@router.patch("/findings/{finding_id}", response_model=FindingOut)
def review_finding(
    finding_id: str,
    payload: FindingPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finding = db.scalar(
        select(Finding).options(selectinload(Finding.spans)).where(Finding.id == finding_id)
    )
    if not finding:
        _err("not_found", "Finding not found.", status.HTTP_404_NOT_FOUND)
    _get_owned_request(db, finding.request_id, user.id)

    if finding.row_version != payload.row_version:
        _err(
            "stale_version",
            "This finding was updated elsewhere. Reload and try again.",
            status.HTTP_409_CONFLICT,
            {"expected": finding.row_version, "received": payload.row_version},
        )

    before = {
        "review_state": finding.review_state,
        "status": finding.status,
        "statement": finding.statement,
    }

    action_map = {
        "confirm": "confirmed",
        "edit": "edited",
        "dismiss": "dismissed",
        "reject": "rejected",
        "reopen": "suggested",
    }
    finding.review_state = action_map[payload.action]
    if payload.action == "confirm":
        finding.status = payload.status or "confirmed"
    elif payload.action == "edit":
        if payload.statement:
            finding.statement = payload.statement.strip()
        if payload.explanation is not None:
            finding.explanation = payload.explanation.strip() or None
        if payload.status:
            finding.status = payload.status
        if payload.type:
            finding.type = payload.type
    finding.row_version += 1

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=finding.request_id,
        entity="finding",
        entity_id=finding.id,
        action="finding_reviewed",
        summary=f"{finding.code} marked '{finding.review_state}'.",
        before=before,
        after={
            "review_state": finding.review_state,
            "status": finding.status,
            "statement": finding.statement,
        },
    )
    db.commit()
    db.refresh(finding)
    return FindingOut.model_validate(finding)


# ---------- Decisions & Dependencies ----------
def _build_decisions_workspace(db: Session, req: RequestRecord) -> DecisionsWorkspaceOut:
    decisions = db.scalars(
        select(Decision)
        .options(selectinload(Decision.triggers), selectinload(Decision.dependencies))
        .where(Decision.request_id == req.id)
        .order_by(Decision.priority, Decision.code)
    ).all()
    deliverables = db.scalars(
        select(Deliverable)
        .where(Deliverable.request_id == req.id)
        .order_by(Deliverable.code)
    ).all()
    all_deps = db.scalars(
        select(Dependency).where(
            Dependency.deliverable_id.in_([dl.id for dl in deliverables]) if deliverables else False
        )
    ).all()
    findings_map = {
        f.id: f.code
        for f in db.scalars(select(Finding).where(Finding.request_id == req.id)).all()
    }
    dec_map = {d.id: d for d in decisions}
    del_map = {dl.id: dl for dl in deliverables}

    valid_wf_count, updates = evaluate_deliverable_readiness(decisions, deliverables, all_deps)
    blocking_by_del: dict[str, list[str]] = {}
    for upd in updates:
        dl = upd["deliverable"]
        dl.readiness = upd["readiness"]
        dl.blocked_reason = upd["blocked_reason"]
        dl.active_workflow_note = upd["active_workflow_note"]
        blocking_by_del[dl.id] = upd["blocking_decisions"]

    db.flush()

    del_outs = [
        DeliverableOut(
            id=dl.id,
            request_id=dl.request_id,
            code=dl.code,
            name=dl.name,
            description=dl.description,
            readiness=dl.readiness,
            blocked_reason=dl.blocked_reason,
            active_workflow_note=dl.active_workflow_note,
            blocking_decisions=blocking_by_del.get(dl.id, []),
        )
        for dl in deliverables
    ]

    dec_outs = [
        DecisionOut(
            id=d.id,
            request_id=d.request_id,
            code=d.code,
            question=d.question,
            why_it_matters=d.why_it_matters,
            options=d.options or [],
            basis=d.basis,
            priority=d.priority,
            review_state=d.review_state,
            answer=d.answer,
            row_version=d.row_version,
            trigger_finding_ids=[t.finding_id for t in d.triggers],
            trigger_finding_codes=[findings_map[t.finding_id] for t in d.triggers if t.finding_id in findings_map],
            affected_deliverables=[
                del_map[dep.deliverable_id].name
                for dep in d.dependencies
                if dep.deliverable_id in del_map
            ],
        )
        for d in decisions
    ]

    dep_outs = [
        DependencyOut(
            id=dep.id,
            decision_id=dep.decision_id,
            decision_code=dec_map[dep.decision_id].code if dep.decision_id in dec_map else "",
            deliverable_id=dep.deliverable_id,
            deliverable_name=del_map[dep.deliverable_id].name if dep.deliverable_id in del_map else "",
            basis=dep.basis,
            rule_version=dep.rule_version,
            blocks_when_open=dep.blocks_when_open,
            effect_summary=dep.effect_summary,
            effect_by_option=dep.effect_by_option or {},
        )
        for dep in all_deps
    ]

    return DecisionsWorkspaceOut(
        request_id=req.id,
        profile=req.profile,
        pack_version=PACK_VERSION if is_pack_supported(req.profile) else "generic_v1",
        pack_supported=is_pack_supported(req.profile),
        valid_workflow_count=valid_wf_count,
        workflow_cap=WORKFLOW_CAP,
        decisions=dec_outs,
        deliverables=del_outs,
        dependencies=dep_outs,
        safe_core=[dl for dl in del_outs if dl.readiness == "safe"],
        on_hold=[dl for dl in del_outs if dl.readiness == "on_hold"],
        conditional=[dl for dl in del_outs if dl.readiness == "conditional"],
    )


@router.get("/requests/{request_id}/decisions", response_model=DecisionsWorkspaceOut)
def get_decisions_workspace(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    out = _build_decisions_workspace(db, req)
    db.commit()
    return out


@router.patch("/decisions/{decision_id}", response_model=DecisionsWorkspaceOut)
def update_decision(
    decision_id: str,
    payload: DecisionPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dec = db.get(Decision, decision_id)
    if not dec:
        _err("not_found", "Decision not found.", status.HTTP_404_NOT_FOUND)
    req = _get_owned_request(db, dec.request_id, user.id)

    if dec.row_version != payload.row_version:
        _err(
            "stale_version",
            "Decision was updated elsewhere. Reload and try again.",
            status.HTTP_409_CONFLICT,
            {"expected": dec.row_version, "received": payload.row_version},
        )

    before = {"review_state": dec.review_state, "answer": dec.answer}

    if payload.action == "answer":
        valid_keys = {o.get("key") for o in (dec.options or [])}
        if not payload.answer or payload.answer not in valid_keys:
            _err("invalid_option", "Selected option does not belong to this decision.", status.HTTP_422_UNPROCESSABLE_ENTITY)
        dec.answer = payload.answer
        dec.review_state = "answered"
        opt_label = next((o["label"] for o in (dec.options or []) if o.get("key") == payload.answer), payload.answer)
        summary = f"Resolved {dec.code} ({dec.question}) -> {opt_label}"
    elif payload.action == "dismiss":
        dec.review_state = "dismissed"
        dec.answer = None
        summary = f"Dismissed {dec.code} ({dec.question})"
    else:
        dec.review_state = "open"
        dec.answer = None
        summary = f"Reopened {dec.code} ({dec.question})"

    dec.row_version += 1
    db.flush()

    workspace = _build_decisions_workspace(db, req)

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=req.id,
        entity="decision",
        entity_id=dec.id,
        action="question_answered" if payload.action == "answer" else f"decision_{payload.action}",
        summary=summary,
        before=before,
        after={
            "review_state": dec.review_state,
            "answer": dec.answer,
            "safe_count": len(workspace.safe_core),
            "on_hold_count": len(workspace.on_hold),
        },
    )
    db.commit()
    return workspace


# ---------- Brief & Baselines ----------
@router.get("/requests/{request_id}/brief", response_model=BriefOut)
def get_brief(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    return BriefOut(**build_brief_payload(db, req))


@router.post("/requests/{request_id}/baselines", response_model=ScopeVersionOut, status_code=status.HTTP_201_CREATED)
def approve_baseline(
    request_id: str,
    payload: BaselineApproveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.confirm:
        _err("confirmation_required", "Explicit human confirmation is required to approve a baseline.", status.HTTP_409_CONFLICT)

    req = _get_owned_request(db, request_id, user.id)
    brief = build_brief_payload(db, req)

    if payload.objective is not None and payload.objective.strip():
        brief["objective"] = payload.objective.strip()
    if payload.assumptions is not None:
        brief["assumptions"] = [a.strip() for a in payload.assumptions if a.strip()]
    if payload.non_functional_requirements is not None:
        brief["non_functional_requirements"] = [
            {"label": "Requirement", "value": v.strip()}
            for v in payload.non_functional_requirements
            if v.strip()
        ]
    if payload.acceptance_criteria is not None:
        normalized_ac = []
        for ac in payload.acceptance_criteria:
            g = (ac.given_text or "").strip() or "To be confirmed"
            w = (ac.when_text or "").strip() or "To be confirmed"
            t = (ac.then_text or "").strip() or "To be confirmed"
            has_tbc = any("to be confirmed" in part.lower() for part in (g, w, t))
            normalized_ac.append(
                {
                    "finding_id": ac.finding_id,
                    "finding_code": ac.finding_code,
                    "given_text": g,
                    "when_text": w,
                    "then_text": t,
                    "status": "to_be_confirmed" if has_tbc else (ac.status or "confirmed"),
                }
            )
        brief["acceptance_criteria"] = normalized_ac

    # Mark any previous approved versions as superseded (never deleted or overwritten!)
    prev_versions = db.scalars(
        select(ScopeVersion)
        .where(ScopeVersion.request_id == req.id)
        .order_by(ScopeVersion.number.desc())
    ).all()
    next_num = (prev_versions[0].number + 1) if prev_versions else 1
    for pv in prev_versions:
        if pv.status == "approved":
            pv.status = "superseded"

    version = ScopeVersion(
        request_id=req.id,
        number=next_num,
        title=(payload.title or f"Scope Baseline v{next_num}").strip(),
        summary=f"Approved by {user.name} with {len(brief['confirmed_requirements'])} confirmed requirements and {brief['open_item_count']} items marked To be confirmed.",
        status="approved",
        items=brief,
        approved_by=user.id,
        approver_name=user.name,
        approved_at=datetime.now(timezone.utc),
    )
    db.add(version)
    db.flush()

    for ac in brief["acceptance_criteria"]:
        db.add(
            AcceptanceCriterion(
                scope_version_id=version.id,
                finding_id=ac.get("finding_id"),
                given_text=ac["given_text"],
                when_text=ac["when_text"],
                then_text=ac["then_text"],
                status=ac["status"],
            )
        )

    req.status = "approved"
    log_audit(
        db=db,
        actor_id=user.id,
        request_id=req.id,
        entity="scope_version",
        entity_id=version.id,
        action="baseline_approved",
        summary=f"Approved immutable baseline v{version.number} ({version.title}).",
        after={"version": version.number, "approver": user.name},
    )
    db.commit()
    reloaded = db.scalar(
        select(ScopeVersion)
        .options(selectinload(ScopeVersion.acceptance_criteria))
        .where(ScopeVersion.id == version.id)
    )
    return ScopeVersionOut.model_validate(reloaded)


@router.get("/requests/{request_id}/versions", response_model=List[ScopeVersionOut])
def list_versions(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    versions = db.scalars(
        select(ScopeVersion)
        .options(selectinload(ScopeVersion.acceptance_criteria))
        .where(ScopeVersion.request_id == req.id)
        .order_by(ScopeVersion.number.desc())
    ).all()
    return [ScopeVersionOut.model_validate(v) for v in versions]


# ---------- Scope Comparison & Changes ----------
@router.get("/requests/{request_id}/changes", response_model=List[ScopeChangeOut])
def list_changes(
    request_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, request_id, user.id)
    changes = db.scalars(
        select(ScopeChange)
        .where(ScopeChange.request_id == req.id)
        .order_by(ScopeChange.created_at.desc())
    ).all()
    return [ScopeChangeOut.model_validate(c) for c in changes]


@router.post("/baselines/{baseline_id}/compare", response_model=List[ScopeChangeOut], status_code=status.HTTP_201_CREATED)
def compare_followup(
    baseline_id: str,
    payload: CompareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = db.get(ScopeVersion, baseline_id)
    if not base:
        _err("not_found", "Approved baseline version not found.", status.HTTP_404_NOT_FOUND)
    req = _get_owned_request(db, base.request_id, user.id)

    deliverables = db.scalars(
        select(Deliverable).where(Deliverable.request_id == req.id).order_by(Deliverable.code)
    ).all()
    decisions = db.scalars(
        select(Decision).where(Decision.request_id == req.id)
    ).all()
    dec_code_by_id = {d.id: d.code for d in decisions}
    del_ids = [dl.id for dl in deliverables]
    dependencies = (
        db.scalars(select(Dependency).where(Dependency.deliverable_id.in_(del_ids))).all()
        if del_ids
        else []
    )
    diffs = compare_message_to_baseline(
        payload.message,
        base.items or {},
        deliverables=deliverables,
        dependencies=dependencies,
        dec_code_by_id=dec_code_by_id,
    )
    created: list[ScopeChange] = []
    for d in diffs:
        ch = ScopeChange(
            request_id=req.id,
            base_version_id=base.id,
            message=payload.message,
            kind=d["kind"],
            title=d["title"],
            description=d["description"],
            before_text=d.get("before_text"),
            after_text=d.get("after_text"),
            evidence=d.get("evidence", {}),
            verdict="proposed",
            rationale=None,
            row_version=1,
        )
        db.add(ch)
        db.flush()
        created.append(ch)

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=req.id,
        entity="scope_change",
        entity_id=base.id,
        action="scope_compared",
        summary=f"Compared follow-up message against baseline v{base.number} ({len(created)} items found).",
        after={"base_version": base.number, "count": len(created)},
    )
    db.commit()
    return [ScopeChangeOut.model_validate(c) for c in created]


@router.patch("/changes/{change_id}", response_model=ScopeChangeOut)
def review_change(
    change_id: str,
    payload: ChangeVerdictPatch,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ch = db.get(ScopeChange, change_id)
    if not ch:
        _err("not_found", "Scope change not found.", status.HTTP_404_NOT_FOUND)
    _get_owned_request(db, ch.request_id, user.id)

    if ch.row_version != payload.row_version:
        _err("stale_version", "This scope change was modified elsewhere. Reload and try again.", status.HTTP_409_CONFLICT)

    before = {"verdict": ch.verdict, "rationale": ch.rationale}
    ch.verdict = payload.verdict
    ch.rationale = payload.rationale.strip() if payload.rationale else None
    if payload.timeline_note is not None or payload.budget_note is not None:
        updated_evidence = dict(ch.evidence or {})
        if payload.timeline_note is not None:
            updated_evidence["timeline_note"] = payload.timeline_note.strip()
        if payload.budget_note is not None:
            updated_evidence["budget_note"] = payload.budget_note.strip()
        ch.evidence = updated_evidence
    ch.row_version += 1

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=ch.request_id,
        entity="scope_change",
        entity_id=ch.id,
        action="change_reviewed",
        summary=f"Scope change '{ch.title}' marked '{ch.verdict}'.",
        before=before,
        after={"verdict": ch.verdict, "rationale": ch.rationale},
    )
    db.commit()
    db.refresh(ch)
    return ScopeChangeOut.model_validate(ch)


@router.post("/changes/apply", response_model=ScopeVersionOut, status_code=status.HTTP_201_CREATED)
def apply_accepted_changes(
    payload: ApplyChangesRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = _get_owned_request(db, payload.request_id, user.id)
    changes = db.scalars(
        select(ScopeChange).where(
            ScopeChange.request_id == req.id,
            ScopeChange.id.in_(payload.change_ids),
        )
    ).all()
    accepted = [c for c in changes if c.verdict == "accepted" and c.kind != "unchanged"]
    if not accepted:
        _err("no_accepted_changes", "Select at least one accepted change to create a new version.", status.HTTP_409_CONFLICT)

    prev_versions = db.scalars(
        select(ScopeVersion)
        .where(ScopeVersion.request_id == req.id)
        .order_by(ScopeVersion.number.desc())
    ).all()
    if not prev_versions:
        _err("no_baseline", "Approve an initial baseline before applying scope changes.", status.HTTP_409_CONFLICT)

    latest = prev_versions[0]
    next_num = latest.number + 1

    # Deep copy snapshot items
    import copy
    new_items = copy.deepcopy(latest.items or {})
    applied_titles: list[str] = []

    confirmed_list = list(new_items.get("confirmed_requirements", []))
    functional_list = list(new_items.get("functional_requirements", []))

    for ch in accepted:
        applied_titles.append(f"[{ch.kind.upper()}] {ch.title}")
        entry = {
            "id": ch.id,
            "code": f"CHG-v{next_num}",
            "type": "feature",
            "status": "confirmed",
            "review_state": "confirmed",
            "statement": f"{ch.title}: {ch.description}",
            "raw_statement": ch.title,
            "quote": (ch.evidence or {}).get("quote"),
        }
        if ch.kind == "addition":
            confirmed_list.append(entry)
            functional_list.append(entry)
        elif ch.kind == "modification":
            confirmed_list.append(entry)
            functional_list.append(entry)
        elif ch.kind == "removal":
            target = ch.before_text or ""
            prefix = "Included in baseline: "
            if target.startswith(prefix):
                target = target[len(prefix):]
            else:
                target = ch.title.removeprefix("Remove:").strip()

            try:
                matched = find_removal_match(confirmed_list, target)
            except ValueError as exc:
                _err("invalid_removal", str(exc), status.HTTP_409_CONFLICT)

            matched_id = matched.get("id")
            confirmed_list = [x for x in confirmed_list if x is not matched]
            functional_list = [
                x for x in functional_list
                if x is not matched
                and (not matched_id or x.get("id") != matched_id)
                and x != matched
            ]
        ch.applied_in_version = next_num

    new_items["confirmed_requirements"] = confirmed_list
    new_items["functional_requirements"] = functional_list
    new_items["applied_changes"] = applied_titles

    # Mark older version superseded (never mutated or deleted)
    latest.status = "superseded"

    new_version = ScopeVersion(
        request_id=req.id,
        number=next_num,
        title=f"Scope Baseline v{next_num}",
        summary=payload.summary or f"Applied {len(accepted)} accepted change(s): {', '.join(c.title for c in accepted)}",
        status="approved",
        items=new_items,
        approved_by=user.id,
        approver_name=user.name,
        approved_at=datetime.now(timezone.utc),
    )
    db.add(new_version)
    db.flush()

    log_audit(
        db=db,
        actor_id=user.id,
        request_id=req.id,
        entity="scope_version",
        entity_id=new_version.id,
        action="baseline_version_created",
        summary=f"Created baseline v{next_num} from {len(accepted)} accepted scope change(s).",
        after={"version": next_num, "changes": applied_titles},
    )
    db.commit()
    reloaded = db.scalar(
        select(ScopeVersion)
        .options(selectinload(ScopeVersion.acceptance_criteria))
        .where(ScopeVersion.id == new_version.id)
    )
    return ScopeVersionOut.model_validate(reloaded)


# ---------- Audit History ----------
@router.get("/audit", response_model=List[AuditEventOut])
def list_audit_events(
    request_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(AuditEvent).where(AuditEvent.actor_id == user.id)
    if request_id:
        _get_owned_request(db, request_id, user.id)
        stmt = stmt.where(AuditEvent.request_id == request_id)
    events = db.scalars(stmt.order_by(AuditEvent.created_at.desc()).limit(100)).all()
    return [AuditEventOut.model_validate(e) for e in events]
