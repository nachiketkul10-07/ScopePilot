"""Tests for Expectation Match thin slice (sealed answers, deterministic diff, dual approval)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.expectation_match import (
    compare_question_answers,
    is_expired,
)


def test_deterministic_comparison_rules() -> None:
    # Pending when either side is missing.
    assert (
        compare_question_answers(freelancer_ans=None, client_ans=None, resolution=None)[0]
        == "pending"
    )
    assert (
        compare_question_answers(
            freelancer_ans={"choice_key": "on_submit"},
            client_ans=None,
            resolution=None,
        )[0]
        == "pending"
    )

    # Identical structured choice -> match (with disclaimer).
    state, msg = compare_question_answers(
        freelancer_ans={"choice_key": "on_submit"},
        client_ans={"choice_key": "on_submit"},
        resolution=None,
    )
    assert state == "match"
    assert "not proof" in msg.lower()

    # Different choices -> conflict.
    assert (
        compare_question_answers(
            freelancer_ans={"choice_key": "on_submit"},
            client_ans={"choice_key": "after_approval"},
            resolution=None,
        )[0]
        == "conflict"
    )

    # Something else / free text -> needs_review (never semantically auto-matched).
    assert (
        compare_question_answers(
            freelancer_ans={"choice_key": "something_else", "free_text": "Pay half now"},
            client_ans={"choice_key": "something_else", "free_text": "50% deposit"},
            resolution=None,
        )[0]
        == "needs_review"
    )

    # Dual approval requires exact matching text.
    assert (
        compare_question_answers(
            freelancer_ans={"choice_key": "on_submit"},
            client_ans={"choice_key": "after_approval"},
            resolution={"freelancer_text": "Pay 50% upfront", "client_text": "Pay upfront"},
        )[0]
        == "conflict"
    )
    assert (
        compare_question_answers(
            freelancer_ans={"choice_key": "on_submit"},
            client_ans={"choice_key": "after_approval"},
            resolution={"freelancer_text": "Pay 50% upfront", "client_text": "Pay 50% upfront"},
        )[0]
        == "agreed_by_both"
    )


def test_is_expired_handles_invalid_timestamp() -> None:
    assert is_expired("not-a-timestamp") is True


def test_full_expectation_match_sealed_and_dual_approval_flow(
    client: TestClient,
    db_session,
) -> None:
    from sqlalchemy import select

    from app.models.entities import AuditEvent

    req_id = client.get("/api/v1/requests").json()[0]["id"]

    # 1. Create expiring session with 2 custom questions (capped at 3).
    created = client.post(
        f"/api/v1/requests/{req_id}/alignment",
        json={
            "expires_in_hours": 48,
            "questions": [
                {
                    "code": "Q-01",
                    "question": "When should customers pay?",
                    "options": [
                        {"key": "on_submit", "label": "On submit"},
                        {"key": "after_approval", "label": "After approval"},
                    ],
                },
                {
                    "code": "Q-02",
                    "question": "How will orders be fulfilled?",
                    "options": [
                        {"key": "pickup", "label": "Pickup only"},
                        {"key": "delivery", "label": "Pickup and delivery"},
                    ],
                },
            ],
        },
    )
    assert created.status_code == 201
    session = created.json()["session"]
    assert session["status"] == "sealed"
    assert session["share_link_active"] is True
    assert "not identity-verified consent" in session["provenance_notice"].lower()
    token = session["share_path"].split("/")[-1]
    q1_id = session["questions"][0]["id"]
    q2_id = session["questions"][1]["id"]

    # Subsequent GET must NEVER re-expose raw share_path (hashed-token-only persistence).
    fetched = client.get(f"/api/v1/requests/{req_id}/alignment")
    assert fetched.status_code == 200
    assert fetched.json()["session"]["share_path"] is None
    assert fetched.json()["session"]["share_link_active"] is True

    # Persisted AuditEvent must store token_hash only and never raw_token.
    events = (
        db_session.execute(
            select(AuditEvent).where(AuditEvent.entity_type == "expectation_match_session")
        )
        .scalars()
        .all()
    )
    assert len(events) >= 1
    for ev in events:
        meta = ev.metadata_json or {}
        assert "raw_token" not in meta
        assert token not in str(meta)
        assert isinstance(meta.get("token_hash"), str) and len(meta["token_hash"]) == 64

    # Regression: invalid/foreign request_id returns 404 (not 500).
    assert client.get("/api/v1/requests/00000000-0000-0000-0000-000000000000/alignment").status_code == 404
    assert client.get("/api/v1/requests/00000000-0000-0000-0000-000000000000/alignment/question-pack").status_code == 404

    # Invalid client token must return 404.
    anon_check = TestClient(client.app)
    assert anon_check.get("/api/v1/align/not-a-real-token").status_code == 404

    # 2. Freelancer submits sealed answers. Client MUST NOT see them yet.
    f_sub = client.post(
        f"/api/v1/requests/{req_id}/alignment/freelancer-answers",
        json={
            "answers": [
                {"question_id": q1_id, "choice_key": "on_submit"},
                {"question_id": q2_id, "choice_key": "pickup"},
            ]
        },
    )
    assert f_sub.status_code == 200
    assert f_sub.json()["session"]["freelancer_submitted"] is True

    anon_client = TestClient(client.app)
    c_view = anon_client.get(f"/api/v1/align/{token}")
    assert c_view.status_code == 200
    c_data = c_view.json()["session"]
    assert c_data["both_submitted"] is False
    for q in c_data["questions"]:
        assert q["freelancer_answer"] is None
        assert q["state"] == "pending"

    # 3. Client submits answers: Q-01 conflicts, Q-02 matches.
    c_sub = anon_client.post(
        f"/api/v1/align/{token}/answers",
        json={
            "answers": [
                {"question_id": q1_id, "choice_key": "after_approval"},
                {"question_id": q2_id, "choice_key": "pickup"},
            ]
        },
    )
    assert c_sub.status_code == 200
    revealed = c_sub.json()["session"]
    assert revealed["both_submitted"] is True
    assert revealed["counts"]["conflict"] == 1
    assert revealed["counts"]["match"] == 1

    # 4. Freelancer proposes resolution wording; not agreed until client approves exact text.
    exact_text = "Take a 50% deposit after bakery approval."
    res_f = client.post(
        f"/api/v1/requests/{req_id}/alignment/resolve",
        json={"question_id": q1_id, "resolution_text": exact_text},
    )
    assert res_f.status_code == 200
    q1_after_f = next(q for q in res_f.json()["session"]["questions"] if q["id"] == q1_id)
    assert q1_after_f["state"] == "conflict"

    # Different wording from client must NOT agree.
    res_c_wrong = anon_client.post(
        f"/api/v1/align/{token}/approve",
        json={"question_id": q1_id, "resolution_text": "Deposit after approval"},
    )
    assert res_c_wrong.status_code == 200
    q1_wrong = next(q for q in res_c_wrong.json()["session"]["questions"] if q["id"] == q1_id)
    assert q1_wrong["state"] == "conflict"

    # Exact wording from client -> agreed_by_both!
    res_c_ok = anon_client.post(
        f"/api/v1/align/{token}/approve",
        json={"question_id": q1_id, "resolution_text": exact_text},
    )
    assert res_c_ok.status_code == 200
    q1_ok = next(q for q in res_c_ok.json()["session"]["questions"] if q["id"] == q1_id)
    assert q1_ok["state"] == "agreed_by_both"

    # Regression: idempotent retry of identical client answers succeeds (200).
    retry_ok = anon_client.post(
        f"/api/v1/align/{token}/answers",
        json={
            "answers": [
                {"question_id": q1_id, "choice_key": "after_approval"},
                {"question_id": q2_id, "choice_key": "pickup"},
            ]
        },
    )
    assert retry_ok.status_code == 200

    # Regression: overwriting submitted client answers is blocked (409 answers_locked).
    overwrite_blocked = anon_client.post(
        f"/api/v1/align/{token}/answers",
        json={
            "answers": [
                {"question_id": q1_id, "choice_key": "on_submit"},
                {"question_id": q2_id, "choice_key": "pickup"},
            ]
        },
    )
    assert overwrite_blocked.status_code == 409

    # Regression: invalid question_id and invalid choice_key return 400.
    bad_q = anon_client.post(
        f"/api/v1/align/{token}/approve",
        json={"question_id": "nonexistent-q", "resolution_text": exact_text},
    )
    assert bad_q.status_code == 400
    bad_opt = anon_client.post(
        f"/api/v1/align/{token}/answers",
        json={"answers": [{"question_id": q1_id, "choice_key": "bogus_option"}]},
    )
    assert bad_opt.status_code == 400

    # Regression: freelancer overwriting submitted answers is blocked (409 answers_locked).
    f_overwrite = client.post(
        f"/api/v1/requests/{req_id}/alignment/freelancer-answers",
        json={
            "answers": [
                {"question_id": q1_id, "choice_key": "after_approval"},
                {"question_id": q2_id, "choice_key": "pickup"},
            ]
        },
    )
    assert f_overwrite.status_code == 409


def test_question_pack_groups_and_waves(client: TestClient) -> None:
    req_id = client.get("/api/v1/requests").json()[0]["id"]
    pack_resp = client.get(f"/api/v1/requests/{req_id}/alignment/question-pack")
    assert pack_resp.status_code == 200
    data = pack_resp.json()
    assert data["wave_size"] == 3
    assert data["counts"]["total"] == len(data["questions"])
    assert data["counts"]["total"] >= 1
    for idx, row in enumerate(data["questions"]):
        assert row["group"] in {"must_answer", "conflict", "can_confirm_later"}
        assert row["wave"] == (idx // 3) + 1

