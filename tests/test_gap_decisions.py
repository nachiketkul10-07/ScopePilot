from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.entities import Project
from app.models.scope import WorkItem
from app.services.website_patterns import website_category
import uuid


def test_booking_questions_cover_missing_and_unclear_findings(client: TestClient):
    project = client.post("/api/v1/requests", json={
        "title": "Car wash", "text": "I need a website where people can schedule their car washes",
        "profile": "general",
    }).json()
    path = f"/api/v1/requests/{project['id']}"
    items = [
        ("feature", "confirmed", "Schedule car washes", "schedule their car washes"),
        ("constraint", "unclear", "Which time slots or preferred dates does schedule mean?", "schedule"),
        ("responsibility", "missing", "User accounts or authentication are unspecified", None),
        ("responsibility", "missing", "Payment processing and pricing are unspecified", None),
        ("responsibility", "missing", "Car wash service packages are unspecified", None),
    ]
    for kind, status, statement, quote in items:
        result = client.post(f"{path}/findings", json={
            "type": kind, "status": status, "statement": statement, "quote": quote,
        })
        assert result.status_code == 201
    before = client.get(f"{path}/decisions").json()
    assert len(before["decisions"]) == 4
    assert all(decision["from_gap"] for decision in before["decisions"])
    assert {"Booking form design", "Appointment scheduling", "Service selection"} <= {
        item["name"] for item in before["deliverables"]
    }
    assert all(decision["trigger_finding_codes"] for decision in before["decisions"])
    assert client.get(f"{path}/decisions").json() == before
    missing = next(f for f in client.get(f"{path}/findings").json() if "authentication" in f["statement"])
    assert missing["spans"] == []
    rejected = client.patch(f"/api/v1/findings/{missing['id']}", json={
        "action": "reject", "row_version": missing["row_version"],
    })
    assert rejected.status_code == 200
    after = client.get(f"{path}/decisions").json()
    assert len(after["decisions"]) == 3
    assert not any(missing["code"] in d["trigger_finding_codes"] for d in after["decisions"])


def test_library_gap_questions_have_work_connections(client: TestClient, db_session: Session):
    project = client.post("/api/v1/requests", json={
        "title": "Library", "text": "I need a website where customers can issue or buy books from my library",
        "profile": "general",
    }).json()
    path = f"/api/v1/requests/{project['id']}"
    db_project = db_session.get(Project, uuid.UUID(project["id"]))
    db_session.add(WorkItem(owner_id=db_project.owner_id, project_id=db_project.id,
                           title="Unconnected work", is_user_added=True))
    db_session.commit()
    for status, statement, quote in [
        ("unclear", "Issue or buy books is ambiguous: borrowed or sold?", "issue or buy books"),
        ("missing", "No information about product catalogue structure or inventory tracking.", None),
        ("missing", "No information about the preferred language.", None),
    ]:
        response = client.post(f"{path}/findings", json={
            "type": "constraint", "status": status, "statement": statement, "quote": quote,
        })
        assert response.status_code == 201
    ws = client.get(f"{path}/decisions").json()
    assert len(ws["decisions"]) == 3
    assert {link["decision_id"] for link in ws["dependencies"]} == {
        decision["id"] for decision in ws["decisions"]
    }
    assert "Booking form design" not in {work["name"] for work in ws["deliverables"]}
    assert {"Product catalogue", "Inventory management", "Book borrowing and purchase flow"} <= {
        work["name"] for work in ws["deliverables"]
    }
    assert {work["id"] for work in ws["deliverables"]} == {
        link["deliverable_id"] for link in ws["dependencies"]
    }
    assert "Unconnected work" not in {work["name"] for work in ws["deliverables"]}
    assert db_session.scalar(select(WorkItem).where(WorkItem.title == "Unconnected work")) is not None


def test_website_category_does_not_include_client_details():
    assert website_category("Private client Alice needs car washes; 123 Main Street", "general") == "car wash appointment booking"
    assert website_category("I need a website where customers can issue or buy books from my library", None) == "library book lending and sales"


def test_booking_plans_time_and_service_questions_even_when_extractor_misses_gaps(client: TestClient):
    project = client.post("/api/v1/requests", json={
        "title": "Wash scheduler", "text": "Customers can schedule car washes.", "profile": "general"
    }).json()
    path = f"/api/v1/requests/{project['id']}"
    result = client.post(f"{path}/findings", json={
        "type": "feature", "status": "confirmed", "statement": "Schedule car washes",
        "quote": "schedule car washes",
    })
    assert result.status_code == 201
    workspace = client.get(f"{path}/decisions").json()
    assert {d["question"] for d in workspace["decisions"]} == {
        "How should customers choose an appointment time?",
        "What services or packages should customers be able to book?",
    }
    assert {"Appointment scheduling", "Service selection", "Booking form design"} == {
        item["name"] for item in workspace["deliverables"]
    }
    assert all(d["trigger_finding_codes"] for d in workspace["decisions"])
