from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Decision, Deliverable, Finding, RequestRecord, ScopeVersion

CLIENT_QUESTION_CAP = 3


def _default_assumptions_for_profile(profile: str | None) -> List[str]:
    key = (profile or "general").lower()
    if key in {"ecommerce", "cake_ecommerce"}:
        return [
            "Client supplies verified product pricing, descriptions, allergen/spec details, and final photography unless added to scope.",
            "English-language storefront in MVP; multi-language support is out of scope unless requested via change review.",
        ]
    if key == "booking":
        return [
            "Client supplies service catalog details, operating hours, availability rules, and cancellation policy text.",
            "English-language booking flow in MVP; external calendar/CRM sync is out of scope unless approved.",
        ]
    return [
        "Client supplies verified brand copy, pricing details, and final media assets unless explicitly added to scope.",
        "English-language MVP scope; third-party integrations and multi-language support require explicit approval.",
    ]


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
        {"label": "Reliability & security", "value": "HTTPS, validated inputs, and explicit error recovery states"},
        {"label": "Performance & maintainability", "value": "To be confirmed (target page load & traffic SLA)"},
    ]

    assumptions = _default_assumptions_for_profile(req.profile)

    # Prioritize consequential decisions first, then unclear/missing findings.
    # Doc Sec 06: initial client clarification set is capped at 3 questions.
    all_open_questions: List[Dict[str, Any]] = []
    for d in decisions:
        if d.review_state != "answered" and d.review_state not in {"dismissed", "not_applicable"}:
            all_open_questions.append(
                {
                    "id": d.id,
                    "code": d.code,
                    "kind": "decision",
                    "question": d.question,
                    "why_it_matters": d.why_it_matters,
                    "status": "To be confirmed",
                }
            )
    for f in unclear_or_missing:
        all_open_questions.append(
            {
                "id": f.id,
                "code": f.code,
                "kind": "finding",
                "question": f"Clarify: {f.statement}",
                "why_it_matters": f.explanation or "Unresolved requirement extracted from client message.",
                "status": "To be confirmed",
            }
        )

    client_clarification_top3 = all_open_questions[:CLIENT_QUESTION_CAP]
    deferred_open_questions = all_open_questions[CLIENT_QUESTION_CAP:]

    # Acceptance criteria strictly grounded in reviewed findings (Doc Sec 08).
    # Unclear/missing/incomplete criteria remain explicitly marked "To be confirmed".
    acceptance_criteria: List[Dict[str, Any]] = []
    for f in active_findings:
        if f.type in {"objective", "feature", "deliverable"}:
            lower_stmt = f.statement.lower()
            if f.status == "confirmed" or f.review_state == "confirmed":
                if "order" in lower_stmt:
                    given = "A customer is browsing the application"
                    when_t = "They select items and proceed to submit an order"
                    then_t = "The order details are recorded according to the approved workflow"
                elif "pay" in lower_stmt:
                    pay_dec = next((d for d in decisions if d.code == "D-01"), None)
                    if pay_dec and pay_dec.answer == "on_submit":
                        then_t = "Payment is captured immediately upon order submission and a confirmation receipt is shown"
                    elif pay_dec and pay_dec.answer == "after_approval":
                        then_t = "The order is marked Pending Approval and a payment link is issued once approved"
                    else:
                        then_t = "To be confirmed (depends on Decision D-01: payment timing)"
                    given = "A customer reaches checkout with a valid request"
                    when_t = "They initiate online payment"
                elif "book" in lower_stmt or "schedule" in lower_stmt or "appointment" in lower_stmt:
                    given = "A visitor selects an available slot"
                    when_t = "They submit a booking request"
                    then_t = "To be confirmed (confirm instant confirmation vs manual approval)"
                else:
                    given = "An authenticated or guest user accesses the relevant flow"
                    when_t = f"They interact with: {f.statement}"
                    then_t = "The system behaves per the approved specification"
                status = "confirmed" if "to be confirmed" not in then_t.lower() else "to_be_confirmed"
            else:
                given = "A user accesses the relevant flow"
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
        "unresolved_questions": client_clarification_top3,
        "deferred_open_questions": deferred_open_questions,
        "client_question_cap": CLIENT_QUESTION_CAP,
        "decisions": decision_rows,
        "deliverables": deliverable_rows,
        "acceptance_criteria": acceptance_criteria,
        "open_item_count": len(all_open_questions),
        "latest_version_number": latest.number if latest else None,
        "latest_version_id": latest.id if latest else None,
        "latest_version_status": latest.status if latest else None,
    }
