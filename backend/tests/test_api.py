import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated test SQLite database BEFORE importing app
TEST_DB = Path(__file__).parent / "test_scopepilot.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402
from app.rules.span_validator import compute_text_hash, locate_exact_span, validate_span  # noqa: E402
from app.services.seed_service import CAKE_DEMO_TEXT  # noqa: E402


@pytest.fixture(scope="module")
def client():
    if TEST_DB.exists():
        TEST_DB.unlink()
    with TestClient(app) as c:
        yield c
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except PermissionError:
            pass


def _auth_header(client: TestClient) -> dict:
    resp = client.post("/api/v1/auth/demo")
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_span_validator_exact_unicode_match():
    loc = locate_exact_span(CAKE_DEMO_TEXT, "pay online")
    assert loc is not None
    start, end, quote = loc
    assert validate_span(CAKE_DEMO_TEXT, start, end, quote) is True
    assert validate_span(CAKE_DEMO_TEXT, start, end, "Pay online") is False
    assert validate_span(CAKE_DEMO_TEXT, start, end, "fabricated quote") is False


def test_health_endpoint(client: TestClient):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_full_cake_demo_journey(client: TestClient):
    headers = _auth_header(client)

    # 1. Seeded demo project exists with exact immutable text & SHA-256 hash
    reqs = client.get("/api/v1/requests", headers=headers)
    assert reqs.status_code == 200
    demo = reqs.json()[0]
    assert demo["original_text"] == CAKE_DEMO_TEXT
    assert demo["text_hash"] == compute_text_hash(CAKE_DEMO_TEXT)
    req_id = demo["id"]

    # 2. Findings have exact validated source spans; missing items have NO fabricated quote
    findings = client.get(f"/api/v1/requests/{req_id}/findings", headers=headers).json()
    assert len(findings) >= 5
    for f in findings:
        if f["status"] == "missing":
            assert f["spans"] == []
        for sp in f["spans"]:
            assert CAKE_DEMO_TEXT[sp["start_pos"]:sp["end_pos"]] == sp["quote"]
            assert sp["is_valid"] is True

    # 3. Optimistic concurrency check on finding review (row_version -> 409)
    first = findings[0]
    ok_patch = client.patch(
        f"/api/v1/findings/{first['id']}",
        headers=headers,
        json={"action": "confirm", "row_version": first["row_version"]},
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["review_state"] == "confirmed"
    assert ok_patch.json()["row_version"] == first["row_version"] + 1

    stale = client.patch(
        f"/api/v1/findings/{first['id']}",
        headers=headers,
        json={"action": "reject", "row_version": first["row_version"]},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "stale_version"

    # 4. Decision Dependency Engine: D-01 blocks payment & confirmation; AI link D-02 never blocks
    ws = client.get(f"/api/v1/requests/{req_id}/decisions", headers=headers).json()
    assert ws["pack_supported"] is True
    safe_names = {d["name"] for d in ws["safe_core"]}
    hold_names = {d["name"] for d in ws["on_hold"]}
    cond_names = {d["name"] for d in ws["conditional"]}
    assert "Product catalogue" in safe_names
    assert "Cake detail pages" in safe_names
    assert "Payment processing" in hold_names
    assert "Order confirmation" in hold_names
    assert "Delivery & fulfillment options" in cond_names  # unverified AI link never blocks

    # Resolve D-01 -> payment processing & order confirmation move to Safe to Start!
    d01 = next(d for d in ws["decisions"] if d["code"] == "D-01")
    updated_ws = client.patch(
        f"/api/v1/decisions/{d01['id']}",
        headers=headers,
        json={"action": "answer", "answer": "after_approval", "row_version": d01["row_version"]},
    )
    assert updated_ws.status_code == 200
    ws_data = updated_ws.json()
    new_safe = {d["name"] for d in ws_data["safe_core"]}
    assert "Payment processing" in new_safe
    assert "Order confirmation" in new_safe
    assert len(ws_data["on_hold"]) == 0

    # 5. Approve immutable baseline v1
    brief = client.get(f"/api/v1/requests/{req_id}/brief", headers=headers)
    assert brief.status_code == 200
    assert brief.json()["open_item_count"] >= 1

    v1_resp = client.post(
        f"/api/v1/requests/{req_id}/baselines",
        headers=headers,
        json={"title": "Cake Order Baseline v1", "confirm": True},
    )
    assert v1_resp.status_code == 201
    v1 = v1_resp.json()
    assert v1["number"] == 1
    assert v1["status"] == "approved"

    # 6. Compare follow-up client message -> addition detected with exact quote
    cmp_resp = client.post(
        f"/api/v1/baselines/{v1['id']}/compare",
        headers=headers,
        json={"message": "Please also add home delivery."},
    )
    assert cmp_resp.status_code == 201
    changes = cmp_resp.json()
    add = next(c for c in changes if c["kind"] == "addition")
    assert "home delivery" in add["title"].lower()
    assert add["evidence"]["is_valid"] is True

    # Accept change & apply -> creates immutable v2, marks v1 superseded
    acc = client.patch(
        f"/api/v1/changes/{add['id']}",
        headers=headers,
        json={"verdict": "accepted", "rationale": "Confirmed by client", "row_version": add["row_version"]},
    )
    assert acc.status_code == 200

    v2_resp = client.post(
        "/api/v1/changes/apply",
        headers=headers,
        json={"request_id": req_id, "change_ids": [add["id"]]},
    )
    assert v2_resp.status_code == 201
    v2 = v2_resp.json()
    assert v2["number"] == 2

    versions = client.get(f"/api/v1/requests/{req_id}/versions", headers=headers).json()
    assert [v["number"] for v in versions] == [2, 1]
    assert versions[0]["status"] == "approved"
    assert versions[1]["status"] == "superseded"


def test_cross_user_isolation(client: TestClient):
    headers_demo = _auth_header(client)
    demo_id = client.get("/api/v1/requests", headers=headers_demo).json()[0]["id"]

    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "other@example.com", "password": "strongpassword", "name": "Other User"},
    )
    assert reg.status_code == 201
    other_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Other user cannot read demo user's project (returns 404)
    r = client.get(f"/api/v1/requests/{demo_id}", headers=other_headers)
    assert r.status_code == 404


def test_removal_creates_correct_new_baseline(client: TestClient):
    headers = _auth_header(client)
    req = client.get("/api/v1/requests", headers=headers).json()[0]
    req_id = req["id"]

    versions = client.get(
        f"/api/v1/requests/{req_id}/versions",
        headers=headers,
    ).json()

    if versions:
        baseline = versions[0]
    else:
        response = client.post(
            f"/api/v1/requests/{req_id}/baselines",
            headers=headers,
            json={"title": "Removal test baseline", "confirm": True},
        )
        assert response.status_code == 201, response.text
        baseline = response.json()

    original_items = baseline["items"]
    original_requirements = original_items["confirmed_requirements"]
    assert len(original_requirements) >= 2

    target = original_requirements[0]
    target_text = target["statement"]

    comparison = client.post(
        f"/api/v1/baselines/{baseline['id']}/compare",
        headers=headers,
        json={"message": f"Please remove {target_text}."},
    )
    assert comparison.status_code == 201, comparison.text

    removal = next(
        change for change in comparison.json()
        if change["kind"] == "removal"
    )

    accepted = client.patch(
        f"/api/v1/changes/{removal['id']}",
        headers=headers,
        json={
            "verdict": "accepted",
            "rationale": "Removal confirmed",
            "row_version": removal["row_version"],
        },
    )
    assert accepted.status_code == 200, accepted.text

    applied = client.post(
        "/api/v1/changes/apply",
        headers=headers,
        json={
            "request_id": req_id,
            "change_ids": [removal["id"]],
        },
    )
    assert applied.status_code == 201, applied.text

    new_version = applied.json()
    assert new_version["number"] == baseline["number"] + 1

    remaining = new_version["items"]["confirmed_requirements"]

    assert target not in remaining
    assert len(remaining) == len(original_requirements) - 1

    for requirement in original_requirements[1:]:
        assert requirement in remaining

    # Confirm the previous snapshot still contains its original items.
    old_response = client.get(
        f"/api/v1/requests/{req_id}/versions",
        headers=headers,
    )
    assert old_response.status_code == 200

    old_version = next(
        v for v in old_response.json()
        if v["id"] == baseline["id"]
    )
    assert old_version["items"] == original_items
