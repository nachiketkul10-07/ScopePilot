"""Tests for Phase 5: scope change comparison, omission rule, reopened & new decisions."""

from __future__ import annotations

import json

from app.ai.runner import StructuredLLMRunner
from app.config import Settings
from app.worker.main import run_worker_tick
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.fakes.fake_llm import FakeLLMProvider


def _seed_baseline_project(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> tuple[str, dict[str, object], dict[str, object]]:
    proj = client.post(
        "/api/v1/projects",
        json={"title": "Bakery V1", "profile_key": "ecommerce"},
    )
    project_id = str(proj.json()["id"])

    sub = client.post(
        f"/api/v1/projects/{project_id}/requests",
        json={"raw_text": "Customers order custom cakes online and pick them up."},
    )
    req_id = str(sub.json()["request"]["id"])

    assert db_session.bind is not None
    factory = sessionmaker(bind=db_session.bind, autoflush=False, expire_on_commit=False)
    extract_runner = StructuredLLMRunner(
        FakeLLMProvider(
            [
                json.dumps(
                    {
                        "items": [
                            {
                                "kind": "deliverable",
                                "certainty": "confirmed",
                                "statement": "Online custom cake ordering.",
                                "quote": "order custom cakes online",
                            }
                        ]
                    }
                ),
                json.dumps({"items": []}),
            ]
        ),
        test_settings,
        sleep_fn=lambda _: None,
    )
    assert run_worker_tick(factory, worker_id="w1", runner=extract_runner, settings=test_settings)

    findings = client.get(f"/api/v1/projects/{project_id}/findings").json()["items"]
    client.patch(
        f"/api/v1/projects/{project_id}/findings/{findings[0]['id']}",
        json={"action": "confirm", "version": 1},
    )

    dec = client.post(
        f"/api/v1/projects/{project_id}/decisions",
        json={
            "request_id": req_id,
            "decision_text": "Is payment taken online or on pickup?",
            "options": ["Full online", "Pay on pickup"],
            "why_it_matters": "Changes checkout.",
            "affects": ["Checkout"],
            "blocking": True,
        },
    ).json()
    dec = client.patch(
        f"/api/v1/projects/{project_id}/decisions/{dec['id']}",
        json={"action": "answer", "selected_answer": "Pay on pickup", "version": 1},
    ).json()

    client.post(f"/api/v1/projects/{project_id}/brief/generate")
    baseline = client.post(
        f"/api/v1/projects/{project_id}/baselines/approve",
        json={"change_summary": "Initial scope"},
    ).json()
    return project_id, baseline, dec


def test_change_requires_approved_baseline(client: TestClient) -> None:
    proj = client.post("/api/v1/projects", json={"title": "Unapproved Project"}).json()
    resp = client.post(
        f"/api/v1/projects/{proj['id']}/changes",
        json={"raw_text": "Add gift cards."},
    )
    assert resp.status_code == 422


def test_scope_change_comparison_omission_guard_and_reopened_decision(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    project_id, baseline, prior_dec = _seed_baseline_project(client, db_session, test_settings)
    baseline_md_before = str(baseline["markdown"])

    follow_up = (
        "Actually we want customers to pay online with cards too, "
        "and please add digital gift cards. Drop nothing else."
    )
    submitted = client.post(
        f"/api/v1/projects/{project_id}/changes",
        json={"raw_text": follow_up},
    )
    assert submitted.status_code == 201

    compare_out = json.dumps(
        {
            "items": [
                {
                    "change_type": "added",
                    "baseline_ref": None,
                    "summary": "Add digital gift cards.",
                    "quote": "add digital gift cards",
                    "reopens_decision_text": None,
                },
                {
                    "change_type": "contradicting",
                    "baseline_ref": "Agreed: Pay on pickup",
                    "summary": "Now requests online card payments.",
                    "quote": "pay online with cards too",
                    "reopens_decision_text": "Is payment taken online or on pickup?",
                },
                {
                    "change_type": "removed",
                    "baseline_ref": "Online custom cake ordering.",
                    "summary": "Removed because not mentioned.",
                    "quote": "",
                    "reopens_decision_text": None,
                },
                {
                    "change_type": "changed",
                    "baseline_ref": "Checkout",
                    "summary": "Switch to wholesale invoicing.",
                    "quote": "enterprise purchase orders",
                    "reopens_decision_text": None,
                },
            ]
        }
    )
    cdd_propose_out = json.dumps(
        {
            "candidates": [
                {
                    "decision": "Can digital gift cards be partially redeemed?",
                    "triggers": ["digital gift cards"],
                    "options": ["Allow partial balance", "Single full redemption"],
                    "why_it_matters": "Changes ledger and checkout math.",
                    "affects": ["Gift cards", "Checkout"],
                    "blocking": False,
                }
            ]
        }
    )
    cdd_critic_out = json.dumps(
        {
            "kept": [
                {
                    "candidate_index": 0,
                    "decision": "Can digital gift cards be partially redeemed?",
                    "triggers": ["digital gift cards"],
                    "options": ["Allow partial balance", "Single full redemption"],
                    "why_it_matters": "Changes ledger and checkout math.",
                    "affects": ["Gift cards", "Checkout"],
                    "blocking": False,
                    "merged_from_indices": [],
                }
            ],
            "removed": [],
        }
    )
    assert db_session.bind is not None
    factory = sessionmaker(bind=db_session.bind, autoflush=False, expire_on_commit=False)
    runner = StructuredLLMRunner(
        FakeLLMProvider([compare_out, cdd_propose_out, cdd_critic_out]),
        test_settings,
        sleep_fn=lambda _: None,
    )
    assert run_worker_tick(factory, worker_id="chg-w", runner=runner, settings=test_settings)

    analyses = client.get(f"/api/v1/projects/{project_id}/changes").json()
    assert len(analyses) == 1
    ca = analyses[0]
    assert str(prior_dec["id"]) in ca["reopened_decision_ids_json"]
    assert len(ca["new_decision_ids_json"]) == 1

    by_type = {item["change_type"]: item for item in ca["items"]}
    assert by_type["added"]["validation_status"] == "accepted"
    assert (
        follow_up[by_type["added"]["start_offset"] : by_type["added"]["end_offset"]]
        == "add digital gift cards"
    )
    assert by_type["removed"]["validation_status"] == "rejected"
    assert by_type["removed"]["rejection_reason"] == "quote_required_for_change"
    assert by_type["changed"]["validation_status"] == "rejected"
    assert by_type["changed"]["rejection_reason"] == "quote_not_found_in_message"

    decisions = client.get(f"/api/v1/projects/{project_id}/decisions").json()["items"]
    reopened = next(d for d in decisions if d["id"] == prior_dec["id"])
    assert reopened["status"] == "reopened"

    accepted_item = client.patch(
        f"/api/v1/projects/{project_id}/changes/{ca['id']}/items/{by_type['added']['id']}",
        json={"review_status": "accepted", "version": 1},
    )
    assert accepted_item.status_code == 200

    bad_accept = client.patch(
        f"/api/v1/projects/{project_id}/changes/{ca['id']}/items/{by_type['removed']['id']}",
        json={"review_status": "accepted", "version": 1},
    )
    assert bad_accept.status_code == 422

    baseline_after = client.get(f"/api/v1/projects/{project_id}/baselines/{baseline['id']}").json()
    assert baseline_after["markdown"] == baseline_md_before

    history = client.get(f"/api/v1/projects/{project_id}/changes").json()
    assert len(history) == 1
    assert any("Add digital gift cards." in i["summary"] for i in history[0]["items"])
