"""Regression coverage for decisions that depend on a rejected source span."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.pipeline import ClientRequest
from app.repositories.cdd import create_decision_with_triggers


def test_rejecting_date_updates_graph_and_keeps_independent_rules(
    client: TestClient, db_session: Session
) -> None:
    date_text = "before 4 january 2027"
    deadline_sentence = f"I need a website for cake delivery {date_text}"
    payment_text = "payment can be cash on delivery or prepaid"
    original = f"{deadline_sentence} and the {payment_text}."
    created = client.post(
        "/api/v1/requests", json={"title": "Bakery", "profile": "ecommerce", "text": original}
    )
    assert created.status_code == 201
    project_id = uuid.UUID(created.json()["id"])
    path = f"/api/v1/requests/{project_id}"
    finding_response = client.post(
        f"{path}/findings",
        json={
            "type": "date", "status": "confirmed", "quote": date_text,
            "statement": "Deliver orders before 4 January 2027",
        },
    )
    assert finding_response.status_code == 201
    finding = finding_response.json()
    req = db_session.scalars(
        select(ClientRequest).where(ClientRequest.project_id == project_id)
    ).one()

    def add_decision(text, quote, affects, basis):
        start = original.index(quote)
        return create_decision_with_triggers(
            db_session, owner_id=req.owner_id, project_id=project_id,
            request_id=req.id, job_id=None, decision_text=text,
            options=["Option A", "Option B"], why_it_matters="Changes the order flow.",
            affects=affects, blocking=basis == "domain_rule", basis=basis,
            domain_rule_id=None, priority="clarify_now", validation_status="accepted",
            rejection_reason=None, dedup_key=str(uuid.uuid4()),
            triggers=[(quote, start, start + len(quote))],
        )

    stale_text = "Which slots ensure cake delivery before 4 January 2027?"
    stale = add_decision(
        stale_text, deadline_sentence, ["Delivery Scheduler", "Checkout"], "ai_suggested"
    )
    payment = add_decision(
        "How are payments collected?", payment_text, ["Checkout"], "domain_rule"
    )
    independent = add_decision(
        "How should prepaid orders be identified?", payment_text, ["Receipts"], "ai_suggested"
    )
    db_session.commit()
    before = client.get(f"{path}/decisions").json()
    before_codes = {d["id"]: d["code"] for d in before["decisions"]}
    assert before_codes.keys() == {str(stale.id), str(payment.id), str(independent.id)}
    assert {item["name"] for item in before["deliverables"]} == {
        "Delivery Scheduler", "Checkout", "Receipts"
    }

    assert client.patch(
        f"/api/v1/findings/{finding['id']}",
        json={"action": "reject", "row_version": finding["row_version"]},
    ).status_code == 200
    after = client.get(f"{path}/decisions").json()
    assert {d["id"]: d["code"] for d in after["decisions"]} == {
        str(d.id): before_codes[str(d.id)] for d in (payment, independent)
    }
    assert {link["decision_id"] for link in after["dependencies"]} == {
        str(payment.id), str(independent.id)
    }
    assert {item["name"] for item in after["deliverables"]} == {"Checkout", "Receipts"}
    assert [item["name"] for item in after["on_hold"]] == ["Checkout"]
    assert stale_text not in str(after)
    assert stale_text not in str(client.get(f"{path}/brief").json())
    response = client.patch(
        f"/api/v1/decisions/{stale.id}",
        json={"action": "answer", "answer": "Option A", "row_version": stale.version},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "decision_evidence_rejected"
