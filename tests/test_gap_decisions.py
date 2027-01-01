from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.entities import Project
from app.models.scope import WorkItem
from app.services.website_patterns import website_category
import uuid


def test_demo_and_all_compound_gaps_have_linked_questions(client: TestClient):
    demo = client.get("/api/v1/requests").json()[0]
    path = f"/api/v1/requests/{demo['id']}"
    findings = client.get(f"{path}/findings").json()
    gaps = {f["id"] for f in findings if f["status"] in {"missing", "unclear"}}
    ws = client.get(f"{path}/decisions").json()
    covered = {fid for question in ws["decisions"] for fid in question["clarification_finding_ids"]}
    assert gaps <= covered
    assert ws["clarification_coverage"] == {"total": len(gaps), "covered": len(gaps)}
    assert any("budget" in q["question"].lower() and "hosting" in q["question"].lower() for q in ws["decisions"])
    assert any("exact date" in q["question"].lower() for q in ws["decisions"])
    assert any("pages" in q["question"].lower() for q in ws["decisions"])

    additional = []
    for statement in ("Payment methods, account registration and refund policy are missing.",
                      "Payment methods, inventory tracking and pricing are unclear."):
        finding = client.post(f"{path}/findings", json={"type": "constraint", "status": "missing", "statement": statement}).json()
        additional.append((finding["id"], statement))
    ws = client.get(f"{path}/decisions").json()
    for finding_id, statement in additional:
        question = next(q for q in ws["decisions"] if finding_id in q["clarification_finding_ids"])
        assert question["answer_mode"] == "text"
        assert statement.rstrip(".") in question["question"]
        assert any(link["decision_id"] == question["id"] for link in ws["dependencies"])
    assert ws["clarification_coverage"] == {"total": len(gaps) + 2, "covered": len(gaps) + 2}


def test_ai_autofill_is_an_unsaved_contextual_draft(client, test_settings, monkeypatch):
    from app.ai.runner import StructuredLLMRunner
    from app.api.v1.frontend_adapter import SuggestedClarification

    project = client.post("/api/v1/requests", json={
        "title": "Cake shop", "text": "Chocolate cakes are available in 7 and 9 inch sizes.", "profile": "general",
    }).json()
    path = f"/api/v1/requests/{project['id']}"
    finding = client.post(f"{path}/findings", json={
        "type": "constraint", "status": "missing", "statement": "Payment methods and pricing are unspecified.",
    }).json()
    workspace = client.get(f"{path}/decisions").json()
    decision = next(d for d in workspace["decisions"] if finding["id"] in d["clarification_finding_ids"])
    captured = []

    def fake_generate(self, db, **kwargs):
        captured.append(kwargs["user_content"])
        assert "business owner" in kwargs["prompt"].system_instruction
        return SuggestedClarification(answer="We accept online payment and cash on delivery. Our standard cake costs Rs 650.")

    monkeypatch.setattr(StructuredLLMRunner, "run_structured", fake_generate)
    test_settings.gemini_api_key = "mock-only"
    response = client.post(f"/api/v1/decisions/{decision['id']}/suggest-answer", json={"draft_answer": "Our standard cake costs Rs 650."})
    assert response.status_code == 200
    assert "online payment" in response.json()["answer"]
    assert decision["question"] in captured[0]
    assert '"current_answer_draft": "Our standard cake costs Rs 650."' in captured[0]
    assert "Rs 650" in response.json()["answer"]
    after = next(d for d in client.get(f"{path}/decisions").json()["decisions"] if d["id"] == decision["id"])
    assert after["review_state"] == "open"
    assert after["answer"] is None
    assert after["row_version"] == decision["row_version"]


def test_compound_clarifications_are_answerable_and_leave_brief_when_resolved(client: TestClient):
    project = client.post("/api/v1/requests", json={
        "title": "Cake ordering", "text": "I sell chocolate cakes in 7 and 9 inch sizes, pineapple and cheese cake in the same sizes. Delivery in Nagpur.",
        "profile": "general",
    }).json()
    path = f"/api/v1/requests/{project['id']}"
    gaps = [
        ("unclear", "The size options for Pineapple and Cheese Cake are described vaguely as 'same', which is ambiguous.", "same sizes", "7 and 9 inches for both products"),
        ("missing", "Payment methods and pricing for the cakes are not specified.", None, "Prepaid or cash on delivery; each 7-inch cake is Rs 500 and each 9-inch cake Rs 750"),
        ("missing", "Delivery details such as delivery fees, scheduling, and specific delivery zones within Nagpur are missing.", None, "Deliver within Nagpur, 10 AM to 6 PM, Rs 50 fee"),
    ]
    sources = []
    for status, statement, quote, answer in gaps:
        response = client.post(f"{path}/findings", json={
            "type": "constraint", "status": status, "statement": statement, "quote": quote,
        })
        assert response.status_code == 201
        sources.append((response.json()["id"], answer))
    workspace = client.get(f"{path}/decisions").json()
    brief = client.get(f"{path}/brief").json()
    questions = brief["unresolved_questions"] + brief["deferred_open_questions"]
    assert len(brief["unresolved_questions"]) <= 3
    resolved_ids = set()
    for finding_id, answer in sources:
        decision = next(d for d in workspace["decisions"] if finding_id in d["clarification_finding_ids"])
        assert decision["answer_mode"] == "text"
        assert any(link["decision_id"] == decision["id"] for link in workspace["dependencies"])
        assert any(q["id"] == decision["id"] for q in questions)
        assert not any(q["id"] == finding_id for q in questions)
        response = client.patch(f"/api/v1/decisions/{decision['id']}", json={
            "action": "answer", "answer": answer, "row_version": decision["row_version"],
        })
        assert response.status_code == 200
        workspace = response.json()
        resolved_ids.add(decision["id"])
    refreshed = client.get(f"{path}/brief").json()
    remaining = refreshed["unresolved_questions"] + refreshed["deferred_open_questions"]
    assert not any(q["id"] in resolved_ids for q in remaining)
    assert resolved_ids <= {row.get("decision_id") for row in refreshed["acceptance_criteria"]}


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
