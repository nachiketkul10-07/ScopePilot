"""Tests for Phase 3 finding review and Contextual Decision Discovery (CDD)."""

from __future__ import annotations

import json

from app.ai.runner import StructuredLLMRunner
from app.config import Settings
from app.services import cdd as cdd_service
from app.worker.main import run_worker_tick
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.fakes.fake_llm import FakeLLMProvider


def _setup_project_with_request(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    *,
    raw_text: str,
    profile_key: str | None = None,
    extract_items: list[dict[str, object]],
) -> tuple[str, str, list[dict[str, object]]]:
    proj = client.post(
        "/api/v1/projects",
        json={"title": "CDD Test Project", "profile_key": profile_key},
    )
    assert proj.status_code == 201
    project_id = str(proj.json()["id"])

    sub = client.post(
        f"/api/v1/projects/{project_id}/requests",
        json={"raw_text": raw_text},
    )
    assert sub.status_code == 201
    req_id = str(sub.json()["request"]["id"])

    assert db_session.bind is not None
    factory = sessionmaker(bind=db_session.bind, autoflush=False, expire_on_commit=False)
    fake = FakeLLMProvider([json.dumps({"items": extract_items}), json.dumps({"items": []})])
    runner = StructuredLLMRunner(fake, test_settings, sleep_fn=lambda _: None)
    assert run_worker_tick(factory, worker_id="w1", runner=runner, settings=test_settings)

    findings = client.get(f"/api/v1/projects/{project_id}/findings").json()["items"]
    return project_id, req_id, findings


def test_finding_review_keeps_original_statement_and_quote(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    raw = "Customers order custom cakes online and pick them up on Fridays."
    project_id, req_id, findings = _setup_project_with_request(
        client,
        db_session,
        test_settings,
        raw_text=raw,
        extract_items=[
            {
                "kind": "feature",
                "certainty": "confirmed",
                "statement": "Allow cake ordering online.",
                "quote": "order custom cakes online",
            }
        ],
    )
    fid = findings[0]["id"]

    edited = client.patch(
        f"/api/v1/projects/{project_id}/findings/{fid}",
        json={
            "action": "edit",
            "statement": "Customers can place custom cake orders online for Friday pickup.",
            "version": 1,
        },
    )
    assert edited.status_code == 200
    body = edited.json()
    assert body["is_user_edited"] is True
    assert body["review_status"] == "edited"
    assert body["original_statement"] == "Allow cake ordering online."
    assert body["quotes"][0]["quote_text"] == "order custom cakes online"
    assert body["version"] == 2

    stale = client.patch(
        f"/api/v1/projects/{project_id}/findings/{fid}",
        json={"action": "confirm", "version": 1},
    )
    assert stale.status_code == 409

    bad_manual = client.post(
        f"/api/v1/projects/{project_id}/findings",
        json={
            "request_id": req_id,
            "kind": "feature",
            "certainty": "confirmed",
            "statement": "Fake requirement.",
            "quote": "totally invented text",
        },
    )
    assert bad_manual.status_code == 422

    ok_manual = client.post(
        f"/api/v1/projects/{project_id}/findings",
        json={
            "request_id": req_id,
            "kind": "constraint",
            "certainty": "confirmed",
            "statement": "Friday pickup day.",
            "quote": "pick them up on Fridays",
        },
    )
    assert ok_manual.status_code == 201
    assert ok_manual.json()["is_user_added"] is True


def test_cdd_validation_critic_and_domain_rules_end_to_end(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    raw = "Customers order custom cakes online and pick them up at our shop."
    project_id, req_id, findings = _setup_project_with_request(
        client,
        db_session,
        test_settings,
        raw_text=raw,
        profile_key="ecommerce",
        extract_items=[
            {
                "kind": "feature",
                "certainty": "confirmed",
                "statement": "Online cake ordering.",
                "quote": "order custom cakes online",
            },
            {
                "kind": "feature",
                "certainty": "confirmed",
                "statement": "Unwanted feature to reject.",
                "quote": "pick them up",
            },
        ],
    )
    blocked = client.post(
        f"/api/v1/projects/{project_id}/cdd/run",
        json={"request_id": req_id},
    )
    assert blocked.status_code == 422

    f0 = next(f for f in findings if "Online cake" in f["statement"])
    f1 = next(f for f in findings if "Unwanted" in f["statement"])
    client.patch(
        f"/api/v1/projects/{project_id}/findings/{f0['id']}",
        json={"action": "confirm", "version": 1},
    )
    client.patch(
        f"/api/v1/projects/{project_id}/findings/{f1['id']}",
        json={"action": "reject", "version": 1},
    )

    cdd_job = client.post(
        f"/api/v1/projects/{project_id}/cdd/run",
        json={"request_id": req_id},
    )
    assert cdd_job.status_code == 202

    propose_json = json.dumps(
        {
            "candidates": [
                {
                    "decision": "Should customers pick time slots for cake pickup?",
                    "triggers": ["pick them up", "order custom cakes online"],
                    "options": ["Scheduled pickup slots", "First-come window"],
                    "why_it_matters": "Controls kitchen scheduling and order calendar.",
                    "affects": ["Checkout", "Kitchen schedule", "Notifications"],
                    "blocking": True,
                },
                {
                    "decision": "Should the shop offer wholesale B2B pricing?",
                    "triggers": ["our shop"],
                    "options": ["Yes, add B2B portal", "Retail only"],
                    "why_it_matters": "Adds account tiers.",
                    "affects": ["Catalog"],
                    "blocking": False,
                },
                {
                    "decision": "Should cakes show allergen warnings?",
                    "triggers": ["custom cakes"],
                    "options": ["Mandatory checklist", "Free-text disclaimer"],
                    "why_it_matters": "Affects product page fields.",
                    "affects": ["Product page"],
                    "blocking": False,
                },
                {
                    "decision": "Pick a color scheme for the header.",
                    "triggers": ["our shop"],
                    "options": ["Light", "Dark"],
                    "why_it_matters": "UI only.",
                    "affects": ["Theme"],
                    "blocking": False,
                },
            ]
        }
    )
    critic_json = json.dumps(
        {
            "kept": [
                {
                    "candidate_index": 0,
                    "decision": "Should customers pick time slots for cake pickup?",
                    "triggers": ["pick them up", "order custom cakes online"],
                    "options": ["Scheduled pickup slots", "First-come window"],
                    "why_it_matters": "Controls kitchen scheduling and order calendar.",
                    "affects": ["Checkout", "Kitchen schedule", "Notifications"],
                    "blocking": True,
                    "merged_from_indices": [],
                },
                {
                    "candidate_index": 2,
                    "decision": "Should cakes show allergen warnings?",
                    "triggers": ["our shop"],
                    "options": ["Mandatory checklist", "Free-text disclaimer"],
                    "why_it_matters": "Affects product page fields.",
                    "affects": ["Product page"],
                    "blocking": False,
                    "merged_from_indices": [],
                },
            ],
            "removed": [
                {
                    "candidate_index": 1,
                    "reason": "Invented B2B feature not supported by client request.",
                }
            ],
        }
    )
    fake = FakeLLMProvider([propose_json, critic_json])
    runner = StructuredLLMRunner(fake, test_settings, sleep_fn=lambda _: None)
    assert db_session.bind is not None
    factory = sessionmaker(bind=db_session.bind, autoflush=False, expire_on_commit=False)
    assert run_worker_tick(factory, worker_id="cdd-w", runner=runner, settings=test_settings)

    assert "Unwanted feature to reject" not in fake.calls[0].user_content

    accepted = client.get(f"/api/v1/projects/{project_id}/decisions").json()["items"]
    bases = {d["basis"] for d in accepted}
    assert "ai_suggested" in bases
    assert "domain_rule" in bases
    for d in accepted:
        assert d["validation_status"] == "accepted"
        for t in d["triggers"]:
            assert raw[t["start_offset"] : t["end_offset"]] == t["quote_text"]

    all_decs = client.get(f"/api/v1/projects/{project_id}/decisions?include_removed=true").json()[
        "items"
    ]
    reasons = {d["rejection_reason"] for d in all_decs if d["validation_status"] != "accepted"}
    assert "decision_not_phrased_as_question" in reasons
    assert "critic_introduced_new_trigger" in reasons
    assert any("Invented B2B" in (r or "") for r in reasons)

    ai_dec = next(d for d in accepted if d["basis"] == "ai_suggested")
    bad_dismiss = client.patch(
        f"/api/v1/projects/{project_id}/decisions/{ai_dec['id']}",
        json={"action": "dismiss", "dismiss_reason": "   ", "version": 1},
    )
    assert bad_dismiss.status_code == 422

    acc = client.patch(
        f"/api/v1/projects/{project_id}/decisions/{ai_dec['id']}",
        json={"action": "accept", "version": 1},
    )
    assert acc.status_code == 200
    assert acc.json()["review_status"] == "accepted"

    man = client.post(
        f"/api/v1/projects/{project_id}/decisions",
        json={
            "request_id": req_id,
            "decision_text": "Should we include gift notes at checkout?",
            "options": ["Yes, optional field", "No gift notes"],
            "why_it_matters": "Adds checkout field and packing slip print.",
            "affects": ["Checkout", "Packing slip"],
            "blocking": False,
        },
    )
    assert man.status_code == 201
    after = client.get(f"/api/v1/projects/{project_id}/decisions").json()["items"]
    assert any(d["basis"] == "user_added" for d in after)


def test_empty_cdd_result_skips_critic_for_simple_portfolio(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    raw = "A simple one-page portfolio website showing my photography gallery and contact email."
    project_id, req_id, findings = _setup_project_with_request(
        client,
        db_session,
        test_settings,
        raw_text=raw,
        profile_key=None,
        extract_items=[
            {
                "kind": "deliverable",
                "certainty": "confirmed",
                "statement": "One-page photography portfolio.",
                "quote": "one-page portfolio website",
            }
        ],
    )
    client.patch(
        f"/api/v1/projects/{project_id}/findings/{findings[0]['id']}",
        json={"action": "confirm", "version": 1},
    )
    job = client.post(
        f"/api/v1/projects/{project_id}/cdd/run",
        json={"request_id": req_id},
    )
    assert job.status_code == 202

    fake = FakeLLMProvider([json.dumps({"candidates": []})])
    runner = StructuredLLMRunner(fake, test_settings, sleep_fn=lambda _: None)
    assert db_session.bind is not None
    factory = sessionmaker(bind=db_session.bind, autoflush=False, expire_on_commit=False)
    assert run_worker_tick(factory, worker_id="photo-w", runner=runner, settings=test_settings)
    assert len(fake.calls) == 1
    assert client.get(f"/api/v1/projects/{project_id}/decisions").json()["items"] == []


def test_rank_decisions_blocking_first_then_affected_count() -> None:
    items = [
        (False, 5, "Non-blocking big"),
        (True, 1, "Blocking small"),
        (True, 3, "Blocking big"),
        (True, 2, "Blocking mid"),
        (False, 4, "Non-blocking mid"),
        (False, 3, "Non-blocking small"),
        (False, 1, "Non-blocking tiny"),
    ]
    priorities = cdd_service.rank_decisions(items)
    assert priorities.count("clarify_now") == 5
    assert priorities.count("decide_later") == 2
    assert priorities[1] == "clarify_now"
    assert priorities[5] == "decide_later"
    assert priorities[6] == "decide_later"
