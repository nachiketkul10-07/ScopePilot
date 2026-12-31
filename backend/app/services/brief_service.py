from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Decision, Deliverable, Finding, RequestRecord, ScopeVersion


def build_brief_payload(db: Session, req: RequestRecord) -> Dict[str, Any]:
    findings = db.scalars(
        select(Finding).where(Finding.request_id == req.id).order_by(Finding.code)
    ).all()
    decisions = db.scalars(
        select(Decision).where(Decision.request_id == req.id).order_by(Decision.priority, Decision.code)
    ).all()
    deliverables = db.scalars(
        select(Deliverable).where(Deliverable.request_id == req.id).order_by(Deliverable.code)
    ).all()
    versions = db.scalars(
        select(ScopeVersion)
        .where(ScopeVersion.request_id == req.id)
        .order_by(ScopeVersion.number.desc())
    ).all()
    latest = versions[0] if versions else None

    active_findings = [f for f in findings if f.review_state not in {"dismissed", "rejected"}]
    confirmed = [f for f in active_findings if f.status == "confirmed" or f.review_state == "confirmed"]
    unclear_or_missing = [f for f in active_findings if f not in confirmed]

    objective_finding = next((f for f in confirmed if f.type == "objective"), None)
    if objective_finding:
        objective = objective_finding.statement
    elif active_findings:
        objective = f"Deliver the requested solution for {req.client_name} (refine objective before final sign-off)."
    else:
        objective = "To be confirmed"

    def serialize_finding(f: Finding) -> Dict[str, Any]:
        return {
            "id": f.id,
            "code": f.code,
            "type": f.type,
            "status": f.status,
            "review_state": f.review_state,
            "statement": f.statement if f.status == "confirmed" or f.review_state == "confirmed" else f"{f.statement} — To be confirmed",
            "raw_statement": f.statement,
            "quote": f.spans[0].quote if f.spans else None,
        }

    functional = [serialize_finding(f) for f in active_findings if f.type in {"feature", "deliverable", "objective"}]
    constraints = [serialize_finding(f) for f in active_findings if f.type in {"constraint", "date", "responsibility"}]

    non_functional = [
        {"label": "Responsive web support", "value": "Works smoothly on desktop and mobile viewports (360px+)"},
        {"label": "Reliability & security", "value": "HTTPS checkout, validated inputs, and error recovery states"},
        {"label": "Performance & maintainability", "value": "To be confirmed (target page load & traffic SLA)"},
    ]

    assumptions = [
        "Client supplies verified cake pricing, descriptions, and final photography unless added to scope.",
        "English-language storefront in MVP; multi-language support is out of scope unless requested via change order.",
    ]

    unresolved_questions: List[Dict[str, Any]] = []
    for d in decisions:
        if d.review_state != "answered" and d.review_state not in {"dismissed", "not_applicable"}:
            unresolved_questions.append(
                {
                    "id": d.id,
                    "code": d.code,
                    "question": d.question,
                    "why_it_matters": d.why_it_matters,
                    "status": "To be confirmed",
                }
            )
    for f in unclear_or_missing:
        unresolved_questions.append(
            {
                "id": f.id,
                "code": f.code,
                "question": f"Clarify: {f.statement}",
                "why_it_matters": f.explanation or "Unresolved requirement extracted from client message.",
                "status": "To be confirmed",
            }
        )

    # Acceptance criteria strictly grounded in findings (FR-12)
    acceptance_criteria: List[Dict[str, Any]] = []
    for f in active_findings:
        if f.type in {"objective", "feature", "deliverable"}:
            if f.status == "confirmed" or f.review_state == "confirmed":
                if "order" in f.statement.lower():
                    given = "A customer is browsing the bakery website"
                    when_t = "They select a cake and proceed to submit an order"
                    then_t = "The order details are captured accurately according to the approved workflow"
                elif "pay" in f.statement.lower():
                    pay_dec = next((d for d in decisions if d.code == "D-01"), None)
                    if pay_dec and pay_dec.answer == "on_submit":
                        then_t = "Payment is captured immediately upon order submission and a confirmation receipt is shown"
                    elif pay_dec and pay_dec.answer == "after_approval":
                        then_t = "The order is marked Pending Approval and a payment link is issued once the bakery approves"
                    else:
                        then_t = "To be confirmed (depends on Decision D-01: payment timing)"
                    given = "A customer reaches checkout with a valid cake order"
                    when_t = "They initiate online payment"
                else:
                    given = "A customer uses the relevant application feature"
                    when_t = f"They interact with: {f.statement}"
                    then_t = "The system responds accurately per the approved specification"
                status = "confirmed" if "To be confirmed" not in then_t else "to_be_confirmed"
            else:
                given = "A customer or bakery owner uses the site"
                when_t = f"Requirement {f.code} ({f.statement}) applies"
                then_t = "To be confirmed"
                status = "to_be_confirmed"

            acceptance_criteria.append(
                {
                    "finding_id": f.id,
                    "finding_code": f.code,
                    "given_text": given,
                    "when_text": when_t,
                    "then_text": then_t,
                    "status": status,
                }
            )

    decision_rows = []
    for d in decisions:
        selected_label = None
        if d.answer:
            opt = next((o for o in (d.options or []) if o.get("key") == d.answer), None)
            selected_label = opt["label"] if opt else d.answer
        decision_rows.append(
            {
                "id": d.id,
                "code": d.code,
                "question": d.question,
                "review_state": d.review_state,
                "answer": d.answer,
                "answer_label": selected_label or "To be confirmed",
                "basis": d.basis,
            }
        )

    deliverable_rows = [
        {
            "id": dl.id,
            "code": dl.code,
            "name": dl.name,
            "description": dl.description,
            "readiness": dl.readiness,
            "blocked_reason": dl.blocked_reason,
            "active_workflow_note": dl.active_workflow_note,
        }
        for dl in deliverables
    ]

    return {
        "request_id": req.id,
        "project_title": req.title,
        "client_name": req.client_name,
        "objective": objective,
        "confirmed_requirements": [serialize_finding(f) for f in confirmed],
        "functional_requirements": functional,
        "non_functional_requirements": non_functional,
        "constraints": constraints,
        "assumptions": assumptions,
        "unresolved_questions": unresolved_questions[:12],
        "decisions": decision_rows,
        "deliverables": deliverable_rows,
        "acceptance_criteria": acceptance_criteria,
        "open_item_count": len(unresolved_questions),
        "latest_version_number": latest.number if latest else None,
        "latest_version_id": latest.id if latest else None,
        "latest_version_status": latest.status if latest else None,
    }
