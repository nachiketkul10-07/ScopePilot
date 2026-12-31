"""Hardening tests: audit log, service edge branches, eval datasets."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai.runner import StructuredLLMRunner
from app.config import Settings
from app.db.base import utcnow
from app.errors import ConflictError, ValidationAppError
from app.models.entities import Project
from app.models.pipeline import Job
from app.services import brief as brief_service
from app.services import cdd as cdd_service
from app.services import findings as findings_service
from app.services import jobs as jobs_service
from app.worker.main import run_worker_tick
from tests.fakes.fake_llm import FakeLLMProvider


def test_eval_datasets_integrity() -> None:
    req_dir = Path(__file__).parent.parent / "eval" / "requests"
    expected_ids = {"bakery", "clinic", "tuition_centre", "photographer_portfolio"}
    found: dict[str, dict[str, object]] = {}
    for path in req_dir.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        found[str(data["id"])] = data
    assert set(found.keys()) == expected_ids
    photo = found["photographer_portfolio"]
    assert photo["profile_key"] is None
    assert "payment" in photo["forbidden_inventions"]  # type: ignore[operator]
    assert "user account" in photo["forbidden_inventions"]  # type: ignore[operator]


def test_cdd_validator_edge_cases() -> None:
    raw = "Customers book slots at three branches."
    assert (
        cdd_service.validate_cdd_candidate(
            raw_text=raw,
            decision="Use one calendar.",
            triggers=["three branches"],
            options=["Shared", "Per branch"],
            why_it_matters="Schema impact.",
            affects=["Calendar"],
            blocking=True,
            index=0,
        )[1]
        == "decision_not_phrased_as_question"
    )
    assert (
        cdd_service.validate_cdd_candidate(
            raw_text=raw,
            decision="Shared calendar?",
            triggers=["three branches"],
            options=["Shared", "shared"],
            why_it_matters="Schema impact.",
            affects=["Calendar"],
            blocking=True,
            index=0,
        )[1]
        == "requires_at_least_two_distinct_options"
    )
    assert (
        cdd_service.validate_cdd_candidate(
            raw_text=raw,
            decision="Shared calendar?",
            triggers=["three branches"],
            options=["Shared", "Per branch"],
            why_it_matters="Schema impact.",
            affects=["   "],
            blocking=True,
            index=0,
        )[1]
        == "requires_at_least_one_affected_deliverable"
    )
    assert (
        cdd_service.validate_cdd_candidate(
            raw_text=raw,
            decision="Shared calendar?",
            triggers=["   "],
            options=["Shared", "Per branch"],
            why_it_matters="Schema impact.",
            affects=["Calendar"],
            blocking=True,
            index=0,
        )[1]
        == "missing_trigger_quote"
    )
    assert (
        cdd_service.validate_cdd_candidate(
            raw_text=raw,
            decision="Shared calendar?",
            triggers=["nonexistent trigger quote"],
            options=["Shared", "Per branch"],
            why_it_matters="Schema impact.",
            affects=["Calendar"],
            blocking=True,
            index=0,
        )[1]
        == "trigger_quote_not_found_in_request"
    )


def test_audit_endpoint_no_raw_text_leak(client: TestClient) -> None:
    proj_id = str(
        client.post(
            "/api/v1/projects",
            json={"title": "Audit Project", "profile_key": "booking"},
        ).json()["id"]
    )
    secret_phrase = "CONFIDENTIAL-CLIENT-MARKER-98765"
    client.post(
        f"/api/v1/projects/{proj_id}/requests",
        json={"raw_text": f"Need booking for {secret_phrase}."},
    )

    audit_resp = client.get(f"/api/v1/projects/{proj_id}/audit")
    assert audit_resp.status_code == 200
    body = audit_resp.json()
    assert body["page"]["total"] >= 2
    assert secret_phrase not in json.dumps(body)


def test_services_edge_branches_for_coverage(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    proj = client.post(
        "/api/v1/projects",
        json={"title": "Clinic Edge", "profile_key": "booking"},
    ).json()
    pid = proj["id"]
    sub = client.post(
        f"/api/v1/projects/{pid}/requests",
        json={"raw_text": "Patients book appointments at three branches online."},
    ).json()
    req_id = sub["request"]["id"]
    job_id = sub["job"]["id"]
    project = db_session.get(Project, uuid.UUID(pid))
    assert project is not None
    owner_id = project.owner_id

    assert db_session.bind is not None
    factory = sessionmaker(bind=db_session.bind, autoflush=False, expire_on_commit=False)
    runner = StructuredLLMRunner(
        FakeLLMProvider(
            [
                json.dumps(
                    {
                        "items": [
                            {
                                "kind": "deliverable",
                                "certainty": "confirmed",
                                "statement": "Online appointment booking.",
                                "quote": "book appointments",
                            },
                            {
                                "kind": "acceptance_criteria",
                                "certainty": "confirmed",
                                "statement": "Supports three branches.",
                                "quote": "three branches",
                            },
                        ]
                    }
                ),
                json.dumps(
                    {
                        "items": [
                            {
                                "kind": "missing_info",
                                "certainty": "missing",
                                "statement": "Cancellation policy missing.",
                                "quotes": [],
                            }
                        ]
                    }
                ),
            ]
        ),
        test_settings,
        sleep_fn=lambda _: None,
    )
    assert run_worker_tick(factory, worker_id="ew1", runner=runner, settings=test_settings)

    all_findings = client.get(f"/api/v1/projects/{pid}/findings").json()["items"]
    with_quote = next(f for f in all_findings if f["quotes"])
    no_quote = next(f for f in all_findings if not f["quotes"])

    with pytest.raises(ValidationAppError):
        findings_service.review_finding(
            db_session,
            owner_id=owner_id,
            project_id=uuid.UUID(pid),
            finding_id=uuid.UUID(with_quote["id"]),
            action="reclassify",
            expected_version=1,
            certainty="missing",
        )
    with pytest.raises(ValidationAppError):
        findings_service.review_finding(
            db_session,
            owner_id=owner_id,
            project_id=uuid.UUID(pid),
            finding_id=uuid.UUID(no_quote["id"]),
            action="reclassify",
            expected_version=1,
            certainty="confirmed",
        )
    reclassified = findings_service.review_finding(
        db_session,
        owner_id=owner_id,
        project_id=uuid.UUID(pid),
        finding_id=uuid.UUID(with_quote["id"]),
        action="reclassify",
        expected_version=1,
        kind="feature",
    )
    assert reclassified.review_status == "reclassified"

    draft1 = brief_service.generate_brief_draft(
        db_session, owner_id=owner_id, project_id=uuid.UUID(pid)
    )
    draft2 = brief_service.add_manual_brief_item(
        db_session,
        owner_id=owner_id,
        project_id=uuid.UUID(pid),
        target="section",
        section_heading="Confirmed scope",
        text="Custom SLA note.",
        expected_version=draft1.version,
    )
    draft3 = brief_service.add_manual_brief_item(
        db_session,
        owner_id=owner_id,
        project_id=uuid.UUID(pid),
        target="acceptance_criteria",
        text="Works on mobile Safari.",
        expected_version=draft2.version,
    )
    draft4 = brief_service.add_manual_brief_item(
        db_session,
        owner_id=owner_id,
        project_id=uuid.UUID(pid),
        target="deliverable",
        text="Printable schedule.",
        expected_version=draft3.version,
    )
    v4 = draft4.version
    regen = brief_service.generate_brief_draft(
        db_session, owner_id=owner_id, project_id=uuid.UUID(pid)
    )
    assert regen.version == v4 + 1
    assert "Custom SLA note." in regen.markdown_cache
    assert "Works on mobile Safari." in regen.markdown_cache
    assert "Printable schedule." in regen.markdown_cache

    dec = cdd_service.create_manual_decision(
        db_session,
        owner_id=owner_id,
        project_id=uuid.UUID(pid),
        request_id=uuid.UUID(req_id),
        decision_text="Should reminders use SMS?",
        options=["SMS", "Email"],
        why_it_matters="Cost.",
        affects=["Notifications"],
    )
    edited = cdd_service.review_decision(
        db_session,
        owner_id=owner_id,
        project_id=uuid.UUID(pid),
        decision_id=dec.id,
        action="edit",
        expected_version=dec.version,
        decision_text="Should reminders use SMS or WhatsApp?",
        options=["SMS", "WhatsApp", "Email"],
        why_it_matters="Messaging provider cost.",
        affects=["Notifications", "Settings"],
        blocking=True,
    )
    assert edited.is_user_edited is True
    with pytest.raises(ConflictError):
        cdd_service.review_decision(
            db_session,
            owner_id=owner_id,
            project_id=uuid.UUID(pid),
            decision_id=dec.id,
            action="not_applicable",
            expected_version=1,
        )
    na = cdd_service.review_decision(
        db_session,
        owner_id=owner_id,
        project_id=uuid.UUID(pid),
        decision_id=dec.id,
        action="not_applicable",
        expected_version=edited.version,
    )
    assert na.review_status == "not_applicable"

    job = db_session.get(Job, uuid.UUID(job_id))
    assert job is not None
    job.status = "running"
    job.attempt_count = job.max_attempts
    job.locked_at = utcnow() - timedelta(seconds=600)
    db_session.commit()
    assert jobs_service.recover_stuck_jobs(db_session, lease_seconds=120) == 1
    db_session.refresh(job)
    assert job.status == "failed"
    assert job.error_code == "worker_lease_expired"

    jobs_service.release_job_lock(db_session, job)
    db_session.refresh(job)
    assert job.status == "queued"
