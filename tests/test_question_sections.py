"""Tests for section-wise categorization and dynamic conditional gate assignment."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.question_sections import classify_question, enrich_question_pack_with_sections


def test_classify_question_sections_and_gates() -> None:
    cat, gate = classify_question("Which payment gateway should handle refunds?")
    assert cat == "payments"
    assert gate == "payments"

    cat2, gate2 = classify_question("Should users log in with OTP or passwords?")
    assert cat2 == "auth"
    assert gate2 == "accounts"

    cat3, gate3 = classify_question("Send WhatsApp alerts using a third-party service?")
    assert cat3 == "services"
    assert gate3 == "integrations"

    cat4, gate4 = classify_question("Need a modern minimal UI design with brand logo?")
    assert cat4 == "frontend"
    assert gate4 is None

    cat5, gate5 = classify_question("Do you need live delivery tracking and courier zones?")
    assert cat5 == "operations"
    assert gate5 == "delivery"


def test_enrich_question_pack_returns_sections_and_active_gates() -> None:
    rows = [
        {"id": "1", "question": "When should customers pay online?", "why_it_matters": "Checkout"},
        {"id": "2", "question": "Can users create accounts to log in?", "why_it_matters": "Auth"},
        {"id": "3", "question": "Modern brand logo and colors?", "why_it_matters": "UI"},
    ]
    enriched, sections, gates = enrich_question_pack_with_sections(rows)
    assert len(enriched) == 3
    assert {s["key"] for s in sections} == {"payments", "auth", "frontend"}
    assert {g["key"] for g in gates} == {"payments", "accounts"}


def test_question_pack_api_includes_sections_and_gates(client: TestClient) -> None:
    req_id = client.get("/api/v1/requests").json()[0]["id"]
    resp = client.get(f"/api/v1/requests/{req_id}/alignment/question-pack")
    assert resp.status_code == 200
    body = resp.json()
    assert "sections" in body
    assert "gates" in body
    assert len(body["sections"]) >= 1
    for q in body["questions"]:
        assert "category" in q
        assert "category_label" in q
        assert "gate_key" in q
