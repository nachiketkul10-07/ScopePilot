"""End-to-end tests for the ScopePilot React frontend API adapter."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import event


def test_workspace_refresh_query_budget_and_scope_history(client, db_engine) -> None:
    project_id = client.get("/api/v1/requests").json()[0]["id"]
    path = f"/api/v1/requests/{project_id}"
    before = client.get(f"{path}/decisions").json()
    approved = client.post(f"{path}/baselines", json={"confirm": True}).json()
    comparisons = client.post(f"/api/v1/baselines/{approved['id']}/compare", json={"message": "Please also add home delivery."})
    assert comparisons.status_code == 200
    changes = comparisons.json()
    assert changes
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(db_engine, "before_cursor_execute", record)
    try:
        response = client.get("/api/v1/requests")
        assert response.status_code == 200
        counts = response.json()[0]["counts"]
        assert counts["scope_changes"] == len(changes)
        assert counts["pending_changes"] == sum(c["verdict"] == "proposed" and c["kind"] != "unchanged" for c in changes)
        assert len(statements) <= 15
        statements.clear()
        response = client.get(f"{path}/decisions")
        assert response.status_code == 200
        assert response.json()["decisions"] == before["decisions"]
        assert len(statements) <= 12
    finally:
        event.remove(db_engine, "before_cursor_execute", record)


def test_generated_criteria_use_ai_and_cache_only_current_scope(client, test_settings, monkeypatch) -> None:
    from app.ai.runner import StructuredLLMRunner
    from app.services.acceptance_criteria import CriterionSuggestion, CriterionSuggestions
    from app.services.brief_summary import BriefSummary

    project_id = client.get("/api/v1/requests").json()[0]["id"]
    path = f"/api/v1/requests/{project_id}"
    finding = next(f for f in client.get(f"{path}/findings").json() if f["status"] == "confirmed")
    client.patch(f"/api/v1/findings/{finding['id']}", json={"action": "confirm", "row_version": finding["row_version"]})
    calls = []

    def fake_generate(self, db, **kwargs):
        if kwargs["stage"] == "brief_summary":
            return BriefSummary(objective="Develop an online cake ordering site.", constraints=["Support online payments"], assumptions=["To confirm: delivery options"])
        calls.append(kwargs["user_content"])
        return CriterionSuggestions(criteria=[
            CriterionSuggestion(source_id=finding["id"], given_text="The catalogue is open",
                                when_text="The customer selects a cake", then_text="The cake can be ordered"),
            CriterionSuggestion(source_id="unknown", given_text="Invented", when_text="Invented", then_text="Invented"),
        ])

    monkeypatch.setattr(StructuredLLMRunner, "run_structured", fake_generate)
    test_settings.gemini_api_key = "mock-only"
    for _ in range(2):
        brief = client.get(f"{path}/brief").json()
        assert brief["objective"] == "Develop an online cake ordering site."
        assert brief["scope_constraints"] == ["Support online payments"]
        assert brief["assumptions"] == ["To confirm: delivery options"]
        criteria = brief["acceptance_criteria"]
        row = next(row for row in criteria if row["finding_id"] == finding["id"])
        assert row["then_text"] == "The cake can be ordered"
        assert not any(row["given_text"] == "Invented" for row in criteria)
    assert len(calls) == 1
    assert finding["statement"] in calls[0]
    approved = client.post(f"{path}/baselines", json={
        "confirm": True, "objective": "Edited objective", "scope_constraints": ["Edited constraint"],
        "assumptions": ["Edited assumption"], "acceptance_criteria": criteria,
    })
    assert approved.status_code == 201
    edited = client.get(f"{path}/brief").json()
    assert edited["objective"] == "Edited objective"
    assert edited["scope_constraints"] == ["Edited constraint"]
    assert edited["assumptions"] == ["Edited assumption"]
    assert approved.json()["items"]["constraints"] == ["Edited constraint"]
    assert approved.json()["items"]["assumptions"] == ["Edited assumption"]


def test_brief_generates_criteria_from_reviewed_findings_and_saved_answers(client: TestClient) -> None:
    project_id = client.get("/api/v1/requests").json()[0]["id"]
    path = f"/api/v1/requests/{project_id}"
    finding = next(f for f in client.get(f"{path}/findings").json() if f["status"] == "confirmed")
    assert client.patch(
        f"/api/v1/findings/{finding['id']}",
        json={"action": "confirm", "row_version": finding["row_version"]},
    ).status_code == 200
    workspace = client.get(f"{path}/decisions").json()
    decision = next(d for d in workspace["decisions"] if d["options"] and d["review_state"] == "open")
    answer = decision["options"][0]
    response = client.patch(
        f"/api/v1/decisions/{decision['id']}",
        json={"action": "answer", "answer": answer["key"], "row_version": decision["row_version"]},
    )
    assert response.status_code == 200
    criteria = client.get(f"{path}/brief").json()["acceptance_criteria"]
    finding_row = next(row for row in criteria if row["finding_id"] == finding["id"])
    answer_row = next(row for row in criteria if row["decision_id"] == decision["id"])
    assert finding["statement"] in finding_row["then_text"]
    assert answer["label"] in answer_row["then_text"]
    assert all(row["status"] == "confirmed" for row in criteria)
    answered = {d["id"] for d in response.json()["decisions"] if d["review_state"] == "answered"}
    assert {row["decision_id"] for row in criteria if row["decision_id"]} == answered
    finding_row["then_text"] = "Reviewer can verify the agreed behavior."
    approved = client.post(f"{path}/baselines", json={"confirm": True, "acceptance_criteria": criteria})
    assert approved.status_code == 201
    saved_criteria = client.get(f"{path}/brief").json()["acceptance_criteria"]
    assert next(row for row in saved_criteria if row["finding_id"] == finding["id"])["then_text"] == finding_row["then_text"]
    saved = next(d for d in response.json()["decisions"] if d["id"] == decision["id"])
    assert client.patch(
        f"/api/v1/decisions/{decision['id']}",
        json={"action": "reopen", "row_version": saved["row_version"]},
    ).status_code == 200
    updated = client.get(f"{path}/brief").json()["acceptance_criteria"]
    assert not any(row.get("decision_id") == decision["id"] for row in updated)
    assert next(row for row in updated if row["finding_id"] == finding["id"])["then_text"] == finding_row["then_text"]


def test_answered_ai_question_is_ready_for_now_and_can_be_reopened(client: TestClient) -> None:
    project_id = client.get("/api/v1/requests").json()[0]["id"]
    path = f"/api/v1/requests/{project_id}"
    before = client.get(f"{path}/decisions").json()
    decision = next(d for d in before["decisions"] if d["basis"] == "ai")
    affected_name = decision["affected_deliverables"][0]
    assert affected_name in {work["name"] for work in before["conditional"]}
    answer = decision["options"][0]

    changed = client.patch(
        f"/api/v1/decisions/{decision['id']}",
        json={"action": "answer", "answer": answer["key"], "row_version": decision["row_version"]},
    )
    assert changed.status_code == 200
    workspace = changed.json()
    ready = next(work for work in workspace["safe_core"] if work["name"] == affected_name)
    assert ready["active_workflow_note"] == f"Working answer: {answer['label']}"
    assert workspace["on_hold"] == before["on_hold"]
    assert any(
        link["decision_id"] == decision["id"] and link["basis"] == "ai"
        for link in workspace["dependencies"]
    )
    assert client.get(f"{path}/versions").json() == []

    saved = next(d for d in workspace["decisions"] if d["id"] == decision["id"])
    reopened = client.patch(
        f"/api/v1/decisions/{decision['id']}",
        json={"action": "reopen", "row_version": saved["row_version"]},
    )
    assert reopened.status_code == 200
    assert affected_name in {work["name"] for work in reopened.json()["conditional"]}
    assert affected_name not in {work["name"] for work in reopened.json()["safe_core"]}


def test_full_frontend_demo_and_lifecycle(client: TestClient) -> None:
    # 1. Demo session & health
    auth = client.post("/api/v1/auth/demo")
    assert auth.status_code == 200
    assert auth.json()["access_token"]
    assert auth.json()["user"]["email"]

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["database"] == "ok"

    # 2. First load auto-seeds Hearth & Crumb Bakery demo project
    reqs = client.get("/api/v1/requests")
    assert reqs.status_code == 200
    items = reqs.json()
    assert len(items) == 1
    demo = items[0]
    assert demo["is_demo"] is True
    assert demo["counts"]["findings_total"] >= 4
    assert demo["counts"]["blocked_deliverables"] >= 1
    req_id = demo["id"]
    original_text = demo["original_text"]

    # 3. Findings have exact verbatim offsets
    findings_resp = client.get(f"/api/v1/requests/{req_id}/findings")
    assert findings_resp.status_code == 200
    findings = findings_resp.json()
    for f in findings:
        if f["status"] == "missing":
            assert f["spans"] == []
        for sp in f["spans"]:
            assert sp["is_valid"] is True
            assert original_text[sp["start_pos"] : sp["end_pos"]] == sp["quote"]

    # 4. Finding review + optimistic lock conflict
    target = findings[0]
    confirmed = client.patch(
        f"/api/v1/findings/{target['id']}",
        json={"action": "confirm", "row_version": target["row_version"]},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["review_state"] == "confirmed"
    assert confirmed.json()["row_version"] == target["row_version"] + 1

    stale = client.patch(
        f"/api/v1/findings/{target['id']}",
        json={"action": "reject", "row_version": target["row_version"]},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "version_conflict"

    # 5. Manual finding addition
    manual = client.post(
        f"/api/v1/requests/{req_id}/findings",
        json={
            "type": "constraint",
            "status": "confirmed",
            "statement": "Design must remain clean and easy to use",
            "quote": "Keep it simple",
        },
    )
    assert manual.status_code == 201
    assert manual.json()["spans"][0]["quote"] == "Keep it simple"

    # 6. Decision workspace: resolving blocking decision unlocks deliverables
    dec_ws = client.get(f"/api/v1/requests/{req_id}/decisions")
    assert dec_ws.status_code == 200
    ws_data = dec_ws.json()
    assert ws_data["pack_supported"] is True
    assert len(ws_data["on_hold"]) >= 2
    assert len(ws_data["safe_core"]) >= 2
    assert len(ws_data["conditional"]) >= 1

    d_pay = next(d for d in ws_data["decisions"] if d["code"] == "D-01")
    opt_key = d_pay["options"][0]["key"]
    resolved = client.patch(
        f"/api/v1/decisions/{d_pay['id']}",
        json={"action": "answer", "answer": opt_key, "row_version": d_pay["row_version"]},
    )
    assert resolved.status_code == 200
    resolved_ws = resolved.json()
    assert len(resolved_ws["on_hold"]) == 0
    assert len(resolved_ws["safe_core"]) >= 4

    # Reopen puts deliverables back on hold
    d_pay_after = next(d for d in resolved_ws["decisions"] if d["id"] == d_pay["id"])
    reopened = client.patch(
        f"/api/v1/decisions/{d_pay['id']}",
        json={"action": "reopen", "row_version": d_pay_after["row_version"]},
    )
    assert reopened.status_code == 200
    assert len(reopened.json()["on_hold"]) >= 2

    # 7. Brief & approve Baseline v1
    brief = client.get(f"/api/v1/requests/{req_id}/brief")
    assert brief.status_code == 200
    brief_data = brief.json()
    assert len(brief_data["unresolved_questions"]) <= 3
    assert brief_data["client_question_cap"] == 3

    v1_resp = client.post(
        f"/api/v1/requests/{req_id}/baselines",
        json={
            "title": "Scope Baseline v1",
            "objective": "Festival cake ordering site",
            "assumptions": ["Client supplies cake photos"],
            "acceptance_criteria": [
                {
                    "finding_code": "E-01",
                    "given_text": "Customer visits catalogue",
                    "when_text": "Customer orders a cake",
                    "then_text": "Order is recorded",
                }
            ],
            "confirm": True,
        },
    )
    assert v1_resp.status_code == 201
    v1 = v1_resp.json()
    assert v1["number"] == 1
    assert v1["status"] == "approved"

    # 8. Compare follow-up message & apply changes into Baseline v2
    followup_msg = "Please also add home delivery and cash on delivery payment."
    compared = client.post(
        f"/api/v1/baselines/{v1['id']}/compare",
        json={"message": followup_msg},
    )
    assert compared.status_code == 200
    changes = compared.json()
    assert len(changes) >= 2
    for ch in changes:
        assert ch["evidence"]["is_valid"] is True
        start = ch["evidence"]["start_pos"]
        end = ch["evidence"]["end_pos"]
        assert followup_msg[start:end] == ch["evidence"]["quote"]

    first_ch = changes[0]
    accepted = client.patch(
        f"/api/v1/changes/{first_ch['id']}",
        json={
            "verdict": "accepted",
            "rationale": "Confirmed by client on call",
            "timeline_note": "+2 days pending zone rules",
            "budget_note": "Quote TBD",
            "row_version": first_ch["row_version"],
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["verdict"] == "accepted"
    assert accepted.json()["evidence"]["timeline_note"] == "+2 days pending zone rules"

    v2_resp = client.post(
        "/api/v1/changes/apply",
        json={"request_id": req_id, "change_ids": [first_ch["id"]]},
    )
    assert v2_resp.status_code == 200
    v2 = v2_resp.json()
    assert v2["number"] == 2
    assert v2["status"] == "approved"

    # 9. Versions preserve v1 as superseded and v2 as approved
    versions = client.get(f"/api/v1/requests/{req_id}/versions")
    assert versions.status_code == 200
    vers = versions.json()
    assert [v["number"] for v in vers] == [2, 1]
    assert [v["status"] for v in vers] == ["approved", "superseded"]

    # 10. Audit events returned cleanly
    audit = client.get(f"/api/v1/audit?request_id={req_id}")
    assert audit.status_code == 200
    assert len(audit.json()) >= 4

    # 11. Reset demo restores clean state
    reset = client.post("/api/v1/demo/reset")
    assert reset.status_code == 200
    assert reset.json()["latest_version_number"] is None


def test_create_analyse_and_delete_custom_request(client: TestClient) -> None:
    created = client.post(
        "/api/v1/requests",
        json={
            "title": "Yoga Studio Booking",
            "client_name": "Calm Flow Studio",
            "profile": "general",
            "text": "I want a simple site so members can book classes online and see class times.",
        },
    )
    assert created.status_code == 201
    new_id = created.json()["id"]
    assert created.json()["profile"] == "general"

    job = client.post(f"/api/v1/requests/{new_id}/analyse")
    assert job.status_code == 200
    assert job.json()["status"] == "succeeded"

    findings = client.get(f"/api/v1/requests/{new_id}/findings")
    assert findings.status_code == 200
    assert len(findings.json()) >= 1

    deleted = client.delete(f"/api/v1/requests/{new_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/requests/{new_id}").status_code == 404


def test_adapter_uses_real_gemini_pipeline_and_no_silent_fallback(
    client: TestClient,
    test_settings,
    monkeypatch,
) -> None:
    import json

    from app.ai.base import LLMTransientError
    from app.api.v1 import frontend_adapter as adapter_module

    from tests.fakes.fake_llm import FakeLLMProvider

    test_settings.gemini_api_key = "fake-key-for-test"
    monkeypatch.setattr(adapter_module, "get_settings", lambda: test_settings)

    raw_text = "I want customers to order custom cakes online and pick them up."
    created = client.post(
        "/api/v1/requests",
        json={
            "title": "LLM Bakery",
            "client_name": "Bakery",
            "profile": "ecommerce",
            "text": raw_text,
        },
    )
    assert created.status_code == 201
    req_id = created.json()["id"]

    extract_out = json.dumps(
        {
            "items": [
                {
                    "kind": "feature",
                    "certainty": "confirmed",
                    "statement": "Customers can order custom cakes online.",
                    "quote": "order custom cakes online",
                }
            ]
        }
    )
    analyze_out = json.dumps(
        {
            "items": [
                {
                    "kind": "missing_info",
                    "certainty": "missing",
                    "statement": "Delivery or pickup time window is missing.",
                    "quotes": [],
                }
            ]
        }
    )
    cdd_propose_out = json.dumps(
        {
            "candidates": [
                {
                    "decision": "Should customers pick a pickup time slot?",
                    "triggers": ["pick them up"],
                    "options": ["Hourly slots", "Fixed afternoon window"],
                    "why_it_matters": "Changes checkout scheduling UI.",
                    "affects": ["Pickup Scheduling"],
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
                    "decision": "Should customers pick a pickup time slot?",
                    "triggers": ["pick them up"],
                    "options": ["Hourly slots", "Fixed afternoon window"],
                    "why_it_matters": "Changes checkout scheduling UI.",
                    "affects": ["Pickup Scheduling"],
                    "blocking": False,
                    "merged_from_indices": [],
                }
            ],
            "removed": [],
        }
    )

    fake = FakeLLMProvider([extract_out, analyze_out, cdd_propose_out, cdd_critic_out])
    monkeypatch.setattr(adapter_module, "GeminiProvider", lambda api_key: fake)

    res = client.post(f"/api/v1/requests/{req_id}/analyse")
    assert res.status_code == 200
    assert res.json()["status"] == "succeeded"
    assert len(fake.calls) == 4  # extract + analyze + cdd_propose + cdd_critic

    summary = client.get(f"/api/v1/requests/{req_id}").json()
    assert "Gemini" in summary["engine_label"]
    assert summary["counts"]["findings_total"] == 2
    assert summary["counts"]["decisions_total"] >= 1

    # Deliverables/dependencies are materialized for the Decision Workspace.
    dec_ws = client.get(f"/api/v1/requests/{req_id}/decisions").json()
    assert len(dec_ws["deliverables"]) >= 1

    # Approve v1 then run real Gemini compare path.
    v1 = client.post(
        f"/api/v1/requests/{req_id}/baselines",
        json={"title": "v1", "confirm": True},
    ).json()
    followup = "Please also add gift cards for birthdays."
    change_out = json.dumps(
        {
            "items": [
                {
                    "change_type": "added",
                    "baseline_ref": "Scope",
                    "summary": "Add birthday gift cards.",
                    "quote": "add gift cards for birthdays",
                    "reopens_decision_text": None,
                }
            ]
        }
    )
    change_cdd_empty = json.dumps({"candidates": []})
    fake_cmp = FakeLLMProvider([change_out, change_cdd_empty])
    monkeypatch.setattr(adapter_module, "GeminiProvider", lambda api_key: fake_cmp)

    cmp_res = client.post(f"/api/v1/baselines/{v1['id']}/compare", json={"message": followup})
    assert cmp_res.status_code == 200
    assert len(fake_cmp.calls) == 2  # change_compare + follow-up CDD propose
    assert cmp_res.json()[0]["description"] == "Add birthday gift cards."
    assert cmp_res.json()[0]["evidence"]["is_valid"] is True

    # Verify NO silent fallback when Gemini errors on /analyse.
    created_fail = client.post(
        "/api/v1/requests",
        json={
            "title": "Fail Case",
            "client_name": "Test",
            "profile": "ecommerce",
            "text": raw_text,
        },
    ).json()

    class FailingProvider:
        provider_name = "gemini"

        def __init__(self, api_key: str) -> None:
            pass

        def generate_structured(self, request):
            raise LLMTransientError("Simulated Gemini outage")

    monkeypatch.setattr(adapter_module, "GeminiProvider", FailingProvider)
    fail_res = client.post(f"/api/v1/requests/{created_fail['id']}/analyse")
    assert fail_res.status_code == 502
    assert fail_res.json()["code"] == "llm_error"
    assert "Simulated Gemini outage" in fail_res.json()["message"]

    # Verify NO silent fallback when Gemini errors on /compare.
    fail_cmp = client.post(
        f"/api/v1/baselines/{v1['id']}/compare",
        json={"message": "Add delivery"},
    )
    assert fail_cmp.status_code == 502
    assert fail_cmp.json()["code"] == "llm_error"


def test_baseline_requires_explicit_approval_and_review(client: TestClient) -> None:
    client.post("/api/v1/auth/demo")
    req_id = client.get("/api/v1/requests").json()[0]["id"]
    path = f"/api/v1/requests/{req_id}"
    findings = client.get(f"{path}/findings").json()
    suggested = [f for f in findings if f["status"] == "confirmed" and f["review_state"] == "suggested"]
    assert suggested
    missing = next(f for f in findings if f["status"] == "missing")
    for target in (suggested[0], missing):
        assert client.patch(
            f"/api/v1/findings/{target['id']}",
            json={"action": "confirm", "row_version": target["row_version"]},
        ).status_code == 200

    for payload in ({}, {"confirm": False}, {"confirm": "true"}, {"confirm": 1}):
        assert client.post(f"{path}/baselines", json=payload).status_code == 422
    assert client.get(f"{path}/versions").json() == []

    approved = client.post(f"{path}/baselines", json={"confirm": True})
    assert approved.status_code == 201
    ids = {row["id"] for row in approved.json()["items"]["confirmed_requirements"]}
    assert suggested[0]["id"] in ids
    assert missing["id"] not in ids
    assert not ids.intersection(f["id"] for f in suggested[1:])
    brief = client.get(f"{path}/brief").json()
    questions = brief["unresolved_questions"] + brief["deferred_open_questions"]
    workspace = client.get(f"{path}/decisions").json()
    linked_questions = {d["id"] for d in workspace["decisions"] if missing["id"] in d["clarification_finding_ids"]}
    assert linked_questions & {question["id"] for question in questions}


def test_apply_requires_accepted_current_changes_and_preserves_v1(client: TestClient) -> None:
    client.post("/api/v1/auth/demo")
    req_id = client.get("/api/v1/requests").json()[0]["id"]
    path = f"/api/v1/requests/{req_id}"
    findings = [
        f for f in client.get(f"{path}/findings").json() if f["status"] == "confirmed"
    ][:2]
    assert len(findings) == 2
    for finding in findings:
        assert client.patch(
            f"/api/v1/findings/{finding['id']}",
            json={"action": "confirm", "row_version": finding["row_version"]},
        ).status_code == 200
    v1 = client.post(f"{path}/baselines", json={"confirm": True}).json()
    first, second = findings
    message = f"Change {first['code']} to Accept orders online and remove {second['code']}"
    comparison = client.post(f"/api/v1/baselines/{v1['id']}/compare", json={"message": message})
    assert comparison.status_code == 200
    changes = comparison.json()
    assert len(changes) == 2
    payload = {"request_id": req_id, "change_ids": [ch["id"] for ch in changes]}
    assert client.post("/api/v1/changes/apply", json=payload).status_code == 409
    for change in changes:
        response = client.patch(
            f"/api/v1/changes/{change['id']}",
            json={"verdict": "accepted", "row_version": change["row_version"]},
        )
        assert response.status_code == 200

    applied = client.post("/api/v1/changes/apply", json=payload)
    assert applied.status_code == 200, applied.text
    assert applied.json()["number"] == 2
    latest = {row["id"]: row for row in applied.json()["items"]["confirmed_requirements"]}
    assert latest[first["id"]]["statement"] == "Accept orders online"
    assert second["id"] not in latest
    assert client.post("/api/v1/changes/apply", json=payload).status_code == 409
    versions = client.get(f"{path}/versions").json()
    assert len(versions) == 2
    assert versions[1]["items"] == v1["items"]

