import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.pipeline import ClientRequest
from app.models.scope import DecisionWorkItemLink, WorkItem
from app.repositories.cdd import create_decision_with_triggers
def test_equivalent_work_cards_keep_both_answers_and_raise_size_conflict(
    client: TestClient, db_session: Session
) -> None:
    created = client.post(
        "/api/v1/requests",
        json={"title": "Bakery", "profile": "ecommerce", "text": "Show cake sizes."},
    )
    assert created.status_code == 201
    project_id = uuid.UUID(created.json()["id"])
    path = f"/api/v1/requests/{project_id}"
    req = db_session.scalars(select(ClientRequest).where(ClientRequest.project_id == project_id)).one()

    ids = []
    options = [
        "Provide selectable size, weight, and dietary options on product pages",
        "Separate product listings for each size",
    ]
    for title, answer in zip(("Product Catalog", "Product catalogue"), options, strict=True):
        work = WorkItem(owner_id=req.owner_id, project_id=project_id, title=title, is_user_added=False)
        db_session.add(work)
        decision = create_decision_with_triggers(
            db_session, owner_id=req.owner_id, project_id=project_id,
            request_id=req.id, job_id=None, decision_text=f"How should {title} show sizes?",
            options=[answer, "One standard size"], why_it_matters="Changes how customers see sizes.",
            affects=[title], blocking=False, basis="ai_suggested", domain_rule_id=None,
            priority="clarify_now", validation_status="accepted", rejection_reason=None,
            dedup_key=str(uuid.uuid4()), triggers=[],
        )
        decision.status = "resolved"
        decision.review_status = "accepted"
        decision.selected_answer = answer
        db_session.add(DecisionWorkItemLink(
            owner_id=req.owner_id, project_id=project_id, decision_id=decision.id,
            work_item_id=work.id, link_basis="ai_suggested", review_status="unverified",
        ))
        ids.append(str(decision.id))
    db_session.commit()

    workspace = client.get(f"{path}/decisions").json()
    assert len(workspace["deliverables"]) == 1
    catalogue = workspace["conditional"][0]
    assert "build_guide" not in catalogue
    assert "different ways to sell sizes" in catalogue["blocked_reason"]
    assert {entry["answer"] for entry in catalogue["answers_to_review"]} == set(options)
    assert {link["decision_id"] for link in workspace["dependencies"]} == set(ids)
    assert {link["deliverable_id"] for link in workspace["dependencies"]} == {catalogue["id"]}
