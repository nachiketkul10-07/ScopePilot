"""Tests for login-free workspace, optimistic locking, and single-port SPA serving."""

from __future__ import annotations

from pathlib import Path

import app.main as main_module
from fastapi.testclient import TestClient


def test_project_optimistic_locking(client: TestClient) -> None:
    created = client.post(
        "/api/v1/projects",
        json={"title": "Clinic Booking"},
    )
    assert created.status_code == 201
    project = created.json()
    project_id = project["id"]
    assert project["version"] == 1

    updated = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"title": "Clinic Booking v2", "profile_key": "booking", "version": 1},
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2
    assert updated.json()["profile_key"] == "booking"

    stale = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"title": "Stale Edit", "version": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "version_conflict"


def test_single_port_spa_serving_and_api_404(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text(
        "<!doctype html><html><body><div id='root'>ScopePilot SPA</div></body></html>",
        encoding="utf-8",
    )
    (dist_dir / "robots.txt").write_text("User-agent: *", encoding="utf-8")
    monkeypatch.setattr(main_module, "FRONTEND_DIST_DIR", dist_dir)

    root = client.get("/")
    assert root.status_code == 200
    assert "ScopePilot SPA" in root.text

    route = client.get("/app/evidence")
    assert route.status_code == 200
    assert "ScopePilot SPA" in route.text

    static_file = client.get("/robots.txt")
    assert static_file.status_code == 200
    assert "User-agent:" in static_file.text

    missing_api = client.get("/api/v1/does-not-exist")
    assert missing_api.status_code == 404
    assert missing_api.json()["error"]["code"] == "not_found"

    # Path traversal outside dist must fall back safely and never leak files.
    traversal = client.get("/..%2F..%2Fpyproject.toml")
    assert traversal.status_code == 200
    assert "ScopePilot SPA" in traversal.text
