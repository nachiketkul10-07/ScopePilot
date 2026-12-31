"""Tests for Phase 4: dependencies, questions, deterministic brief, and immutable baselines."""

from __future__ import annotations

import json

from app.ai.runner import StructuredLLMRunner
from app.config import Settings
from app.worker.main import run_worker_tick
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from tests.fakes.fake_llm import FakeLLMProvider


def _seed_reviewed_project(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> tuple[str, str, list[dict[str, object]], list[dict[str, object]]]:
    proj = client.post(
        "/api/v1/projects",
        json={"title": "Bakery Ordering Platform", "profile_key": "ecommerce"},
    )
    assert proj.status_code == 201
    project_id = str(proj.json()["id"])

    raw = (
        "Customers order custom cakes online and pick them up at the bakery. "
        "Launch soon if possible."
    )
    sub = client.post(
        f"/api/v1/projects/{project_id}/requests",
        json={"raw_text": raw},
    )
    req_id = str(sub.json()["request"]["id"])

    extract_items = [
        {
            "kind": "deliverable",
            "certainty": "confirmed",
            "statement": "Online custom cake ordering storefront.",
            "quote": "order custom cakes online",
        },
        {
            "kind": "date",
            "certainty": "unclear",
            "statement": "Launch timeline is vague.",
            "quote": "Launch soon if possible",
        },
    ]
    analyze_items = [
        {
            "kind": "missing_info",
            "certainty": "missing",
            "statement": "Minimum notice period for custom cakes is unspecified.",
            "quotes": [],
        }
    ]
    assert db_session.bind is not None
    factory = sessionmaker(bind=db_session.bind, autoflush=False, expire_on_commit=False)
    runner = StructuredLLMRunner(
        FakeLLMProvider(
            [json.dumps({"items": extract_items}), json.dumps({"items": analyze_items})]
        ),
        test_settings,
        sleep_fn=lambda _: None,
    )
    assert run_worker_tick(factory, worker_id="w1", runner=runner, settings=test_settings)

    findings = client.get(f"/api/v1/projects/{project_id}/findings").json()["items"]
    for f in findings:
        client.patch(
            f"/api/v1/projects/{project_id}/findings/{f['id']}",
            json={"action": "confirm", "version": 1},
        )

    client.post(f"/api/v1/projects/{project_id}/cdd/run", json={"request_id": req_id})
    cdd_runner = StructuredLLMRunner(
        FakeLLMProvider(
            [
                json.dumps(
                    {
                        "candidates": [
                            {
                                "decision": "Do customers pick exact pickup time slots?",
                                "triggers": ["pick them up"],
                                "options": ["Hourly slots", "All-day pickup"],
                                "why_it_matters": "Changes order calendar.",
                                "affects": ["Checkout"],
                                "blocking": True,
                            },
                            {
                                "decision": "Should gift messages be supported?",
                                "triggers": ["custom cakes"],
                                "options": ["Optional note", "No gift notes"],
                                "why_it_matters": "Adds checkout field.",
                                "affects": ["Checkout"],
                                "blocking": False,
                            },
                        ]
                    }
                ),
                json.dumps(
                    {
                        "kept": [
                            {
                                "candidate_index": 0,
                                "decision": "Do customers pick exact pickup time slots?",
                                "triggers": ["pick them up"],
                                "options": ["Hourly slots", "All-day pickup"],
                                "why_it_matters": "Changes order calendar.",
                                "affects": ["Checkout"],
                                "blocking": True,
                                "merged_from_indices": [],
                            },
                            {
                                "candidate_index": 1,
                                "decision": "Should gift messages be supported?",
                                "triggers": ["custom cakes"],
                                "options": ["Optional note", "No gift notes"],
                                "why_it_matters": "Adds checkout field.",
                                "affects": ["Checkout"],
                                "blocking": False,
                                "merged_from_indices": [],
                            },
                        ],
                        "removed": [],
                    }
                ),
            ]
        ),
        test_settings,
        sleep_fn=lambda _: None,
    )
    assert run_worker_tick(factory, worker_id="w2", runner=cdd_runner, settings=test_settings)

    decisions = client.get(f"/api/v1/projects/{project_id}/decisions").json()["items"]
    for d in decisions:
        client.patch(
            f"/api/v1/projects/{project_id}/decisions/{d['id']}",
            json={"action": "accept", "version": 1},
        )
    return project_id, req_id, findings, decisions


def test_work_item_dependency_status_logic(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    project_id, _req_id, _findings, decisions = _seed_reviewed_project(
        client, db_session, test_settings
    )
    wi = client.post(
        f"/api/v1/projects/{project_id}/work-items",
        json={"title": "Checkout flow"},
    ).json()
    assert wi["computed_status"] == "not_yet_reviewed"

    dec = decisions[0]
    link = client.post(
        f"/api/v1/projects/{project_id}/links",
        json={"decision_id": dec["id"], "work_item_id": wi["id"], "link_basis": "ai_suggested"},
    ).json()
    assert link["review_status"] == "unverified"
    assert client.get(f"/api/v1/projects/{project_id}/work-items").json()[0]["computed_status"] == (
        "not_yet_reviewed"
    )

    client.patch(
        f"/api/v1/projects/{project_id}/links/{link['id']}",
        json={"review_status": "verified", "version": 1},
    )
    on_hold = client.get(f"/api/v1/projects/{project_id}/work-items").json()[0]
    assert on_hold["computed_status"] == "on_hold"
    assert dec["decision_text"] in on_hold["explanation"]

    client.patch(
        f"/api/v1/projects/{project_id}/decisions/{dec['id']}",
        json={"action": "answer", "selected_answer": "Hourly slots", "version": 2},
    )
    safe = client.get(f"/api/v1/projects/{project_id}/work-items").json()[0]
    assert safe["computed_status"] == "safe_to_start"


def test_questions_brief_and_immutable_baselines_end_to_end(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    project_id, _req_id, _findings, decisions = _seed_reviewed_project(
        client, db_session, test_settings
    )
    qs = client.post(f"/api/v1/projects/{project_id}/questions/generate").json()
    assert len(qs) >= 3
    assert sum(1 for q in qs if q["is_top_three"]) == 3
    for q in qs:
        assert "Not sure" in q["options_json"]
        assert "Something else" in q["options_json"]

    q_md = client.get(f"/api/v1/projects/{project_id}/questions.md")
    assert q_md.status_code == 200
    assert "Suggested first" in q_md.text

    dec_q = next(q for q in qs if q["decision_id"] == decisions[0]["id"])
    ans = client.patch(
        f"/api/v1/projects/{project_id}/questions/{dec_q['id']}",
        json={"selected_answer": "Hourly slots", "confirmed_by_human": True, "version": 1},
    )
    assert ans.status_code == 200

    draft = client.post(f"/api/v1/projects/{project_id}/brief/generate").json()
    md1 = draft["markdown_cache"]
    assert "Online custom cake ordering storefront." in md1
    assert "Agreed: Hourly slots" in md1
    assert "To be confirmed — Launch timeline is vague." in md1
    assert "To be confirmed — Minimum notice period" in md1

    b1 = client.post(
        f"/api/v1/projects/{project_id}/baselines/approve",
        json={"change_summary": "Initial approved scope"},
    ).json()
    assert b1["baseline_number"] == 1
    b1_md_original = b1["markdown"]

    updated_draft = client.patch(
        f"/api/v1/projects/{project_id}/brief",
        json={
            "target": "deliverable",
            "text": "Printed cake box label PDF generator.",
            "version": draft["version"],
        },
    ).json()
    assert "[user-added]" in updated_draft["markdown_cache"]

    assert (
        client.patch(
            f"/api/v1/projects/{project_id}/brief",
            json={"target": "deliverable", "text": "Stale", "version": draft["version"]},
        ).status_code
        == 409
    )

    b2 = client.post(
        f"/api/v1/projects/{project_id}/baselines/approve",
        json={"change_summary": "Added label generator"},
    ).json()
    assert b2["baseline_number"] == 2

    b1_check = client.get(f"/api/v1/projects/{project_id}/baselines/{b1['id']}").json()
    assert b1_check["markdown"] == b1_md_original
    assert "Printed cake box label PDF generator." not in b1_check["markdown"]

    diff = client.get(f"/api/v1/projects/{project_id}/baselines/{b1['id']}/diff/{b2['id']}").json()
    assert diff["from_baseline"] == 1
    assert diff["to_baseline"] == 2
    assert any("Printed cake box label PDF generator." in line for line in diff["added"])

    brief_md = client.get(f"/api/v1/projects/{project_id}/brief.md")
    assert brief_md.status_code == 200
    assert "attachment" in brief_md.headers.get("content-disposition", "")
