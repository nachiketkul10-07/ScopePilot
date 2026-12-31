from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.adapter import extract_findings
from app.models import (
    AuditEvent,
    Decision,
    DecisionTrigger,
    Deliverable,
    Dependency,
    EvidenceSpan,
    Finding,
    Job,
    RequestRecord,
)
from app.rules.decision_engine import (
    build_default_cake_pack,
    evaluate_deliverable_readiness,
    is_pack_supported,
)
from app.rules.span_validator import compute_finding_fingerprint, validate_span


def log_audit(
    db: Session,
    actor_id: str,
    entity: str,
    entity_id: str,
    action: str,
    summary: str,
    request_id: Optional[str] = None,
    before: Optional[dict] = None,
    after: Optional[dict] = None,
) -> AuditEvent:
    ev = AuditEvent(
        actor_id=actor_id,
        request_id=request_id,
        entity=entity,
        entity_id=entity_id,
        action=action,
        summary=summary,
        before=before,
        after=after,
    )
    db.add(ev)
    return ev


def run_analysis_pipeline(db: Session, req: RequestRecord, actor_id: str) -> Job:
    """
    Runs the full ScopePilot analysis pipeline synchronously (reliable for demo & local dev)
    while recording a persisted Job row matching the TRD schema.
    """
    job = Job(request_id=req.id, status="running", step="Extracting requirements & validating source spans")
    db.add(job)
    db.flush()

    try:
        extracted, engine_label = extract_findings(req.original_text, req.profile)
        req.engine_label = engine_label

        # Preserve any already-reviewed findings via fingerprint so dismissals never reappear unchanged
        existing_fps = {
            f.fingerprint for f in db.scalars(select(Finding).where(Finding.request_id == req.id)).all()
        }
        next_index = len(existing_fps) + 1
        created_findings: list[Finding] = []

        for item in extracted:
            first_quote = item["spans"][0]["quote"] if item.get("spans") else None
            fp = compute_finding_fingerprint(item["type"], item["statement"], first_quote)
            if fp in existing_fps:
                continue

            finding = Finding(
                request_id=req.id,
                code=f"E-{next_index:02d}",
                type=item["type"],
                status=item["status"],
                statement=item["statement"],
                explanation=item.get("explanation"),
                basis=item.get("basis", "rule"),
                review_state="suggested",
                contradiction=bool(item.get("contradiction", False)),
                contradiction_note=item.get("contradiction_note"),
                fingerprint=fp,
                row_version=1,
            )
            db.add(finding)
            db.flush()

            # Strictly verify every evidence span before persisting as valid
            for sp in item.get("spans", []):
                valid = validate_span(req.original_text, sp["start_pos"], sp["end_pos"], sp["quote"])
                if valid:
                    db.add(
                        EvidenceSpan(
                            finding_id=finding.id,
                            start_pos=sp["start_pos"],
                            end_pos=sp["end_pos"],
                            quote=sp["quote"],
                            is_valid=True,
                        )
                    )

            existing_fps.add(fp)
            created_findings.append(finding)
            next_index += 1

        # Build decisions, deliverables & dependencies if not yet created for this request
        existing_decisions = db.scalars(select(Decision).where(Decision.request_id == req.id)).all()
        if not existing_decisions:
            _populate_decisions_and_deliverables(db, req)

        req.status = "ready_for_review"
        job.status = "done"
        job.step = "Analysis complete — ready for evidence review"

        log_audit(
            db=db,
            actor_id=actor_id,
            request_id=req.id,
            entity="request",
            entity_id=req.id,
            action="analysis_completed",
            summary=f"Extracted {len(created_findings)} new findings using {engine_label}.",
            after={"engine": engine_label, "new_findings": len(created_findings)},
        )
        db.commit()
        db.refresh(job)
        return job
    except Exception as exc:
        job.status = "failed"
        job.error = str(exc)
        job.step = "Analysis failed — manual review available"
        req.status = "analysis_failed"
        log_audit(
            db=db,
            actor_id=actor_id,
            request_id=req.id,
            entity="request",
            entity_id=req.id,
            action="analysis_failed",
            summary="Analysis failed; original request text preserved for retry or manual review.",
            after={"error": str(exc)[:240]},
        )
        db.commit()
        db.refresh(job)
        return job


def _populate_decisions_and_deliverables(db: Session, req: RequestRecord) -> None:
    all_findings = db.scalars(select(Finding).where(Finding.request_id == req.id)).all()

    if is_pack_supported(req.profile):
        dec_defs, del_defs, dep_defs = build_default_cake_pack()
    else:
        # Honest fallback for non-ecommerce profiles: generic safe deliverables, no false workflow claims
        dec_defs = [
            {
                "code": "D-01",
                "question": "What is the exact MVP launch milestone and acceptance owner?",
                "why_it_matters": "Defines what must ship in phase 1 and who signs off on completion.",
                "basis": "ai",
                "priority": 1,
                "options": [
                    {
                        "key": "phased_mvp",
                        "label": "Phased MVP release",
                        "description": "Ship core user flow first and schedule secondary features for phase 2.",
                        "impact_summary": "Reduces schedule risk while keeping the core launchable.",
                        "deliverable_effects": {"DEL-02": "Scoped to phase-1 core requirements only"},
                    },
                    {
                        "key": "full_release",
                        "label": "Full single launch",
                        "description": "Deliver all confirmed and clarified features together.",
                        "impact_summary": "Requires firm dates and complete assets before development begins.",
                        "deliverable_effects": {"DEL-02": "Full scope approved before build starts"},
                    },
                ],
                "trigger_keywords": [],
            }
        ]
        del_defs = [
            {
                "code": "DEL-01",
                "name": "Core information architecture & layout",
                "description": "Primary pages, navigation, and responsive UI structure.",
                "readiness": "safe",
            },
            {
                "code": "DEL-02",
                "name": "Feature implementation & launch checklist",
                "description": "Primary workflow implementation tied to confirmed requirements.",
                "readiness": "conditional",
            },
        ]
        dep_defs = [
            {
                "decision_code": "D-01",
                "deliverable_code": "DEL-02",
                "basis": "ai",
                "rule_version": "generic_v1",
                "blocks_when_open": False,
                "effect_summary": "Non-blocking suggestion outside ecommerce domain pack.",
                "effect_by_option": {
                    "phased_mvp": {"readiness": "safe", "note": "Ship phase-1 MVP features first."},
                    "full_release": {"readiness": "safe", "note": "Finalize full scope prior to build."},
                },
            }
        ]

    del_map: dict[str, Deliverable] = {}
    for ddef in del_defs:
        dl = Deliverable(
            request_id=req.id,
            code=ddef["code"],
            name=ddef["name"],
            description=ddef["description"],
            readiness=ddef["readiness"],
        )
        db.add(dl)
        db.flush()
        del_map[ddef["code"]] = dl

    dec_map: dict[str, Decision] = {}
    for decdef in dec_defs:
        dec = Decision(
            request_id=req.id,
            code=decdef["code"],
            question=decdef["question"],
            why_it_matters=decdef["why_it_matters"],
            options=decdef["options"],
            basis=decdef["basis"],
            priority=decdef["priority"],
            review_state="open",
            answer=None,
            row_version=1,
        )
        db.add(dec)
        db.flush()
        dec_map[decdef["code"]] = dec

        # Attach trigger findings by keyword match
        kws = decdef.get("trigger_keywords", [])
        for f in all_findings:
            haystack = f"{f.statement} {f.status}".lower()
            if not kws or any(k in haystack for k in kws):
                db.add(DecisionTrigger(decision_id=dec.id, finding_id=f.id))

    deps_created: list[Dependency] = []
    for depdef in dep_defs:
        dec = dec_map.get(depdef["decision_code"])
        dl = del_map.get(depdef["deliverable_code"])
        if not dec or not dl:
            continue
        dep = Dependency(
            decision_id=dec.id,
            deliverable_id=dl.id,
            basis=depdef["basis"],
            rule_version=depdef["rule_version"],
            blocks_when_open=depdef["blocks_when_open"],
            effect_summary=depdef["effect_summary"],
            effect_by_option=depdef["effect_by_option"],
        )
        db.add(dep)
        db.flush()
        deps_created.append(dep)

    _, updates = evaluate_deliverable_readiness(list(dec_map.values()), list(del_map.values()), deps_created)
    for upd in updates:
        dl = upd["deliverable"]
        dl.readiness = upd["readiness"]
        dl.blocked_reason = upd["blocked_reason"]
        dl.active_workflow_note = upd["active_workflow_note"]
