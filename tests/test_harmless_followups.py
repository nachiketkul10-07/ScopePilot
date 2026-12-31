"""Regression coverage for acknowledgment-only scope follow-ups."""

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import frontend_adapter
from app.config import Settings


@pytest.fixture
def approved_baseline(client: TestClient):
    client.post("/api/v1/auth/demo")
    project_id = client.get("/api/v1/requests").json()[0]["id"]
    path = f"/api/v1/requests/{project_id}"
    approved = client.post(f"{path}/baselines", json={"confirm": True})
    assert approved.status_code == 201
    return path, approved.json()["id"]


@pytest.mark.parametrize(
    "message",
    ["Thanks, looks good", "THANK YOU! Everything looks great.", "No scope changes needed."],
)
def test_acknowledgment_creates_no_proposal(client, approved_baseline, message):
    path, baseline_id = approved_baseline
    result = client.post(f"/api/v1/baselines/{baseline_id}/compare", json={"message": message})
    assert result.status_code == 200
    assert result.json() == []
    assert client.get(f"{path}/changes").json() == []
    assert [row["id"] for row in client.get(f"{path}/versions").json()] == [baseline_id]


def test_acknowledgment_skips_configured_provider(
    client: TestClient, approved_baseline, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    def unexpected_provider(*_args, **_kwargs):
        pytest.fail("An acknowledgment-only message should not call Gemini")

    test_settings.gemini_api_key = "fake-test-key"
    monkeypatch.setattr(frontend_adapter, "GeminiProvider", unexpected_provider)
    _, baseline_id = approved_baseline
    result = client.post(
        f"/api/v1/baselines/{baseline_id}/compare", json={"message": "Thanks, looks good."}
    )
    assert result.status_code == 200
    assert result.json() == []


def test_acknowledgment_does_not_hide_an_addition(client, approved_baseline):
    path, baseline_id = approved_baseline
    message = "Thanks, looks good. Please also add home delivery."
    result = client.post(f"/api/v1/baselines/{baseline_id}/compare", json={"message": message})
    assert result.status_code == 200
    changes = result.json()
    assert len(changes) == 1
    addition = changes[0]
    assert addition["kind"] == "addition"
    evidence = addition["evidence"]
    assert evidence["quote"] == "Please also add home delivery."
    assert message[evidence["start_pos"]:evidence["end_pos"]] == evidence["quote"]

    # An acknowledgment neither creates a new proposal nor clears an earlier one.
    result = client.post(
        f"/api/v1/baselines/{baseline_id}/compare", json={"message": "Thanks"}
    )
    assert result.json() == []
    assert [row["id"] for row in client.get(f"{path}/changes").json()] == [addition["id"]]
