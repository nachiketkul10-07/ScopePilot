"""Progressive analysis must preserve reviewed evidence and the legacy API."""
import json
from threading import Event

from fastapi import BackgroundTasks
from sqlalchemy import event

from app.ai.base import LLMRateLimitError
from app.api.v1 import frontend_adapter as adapter
from tests.fakes.fake_llm import FakeLLMProvider


def _start(client, test_settings, monkeypatch, fake):
    test_settings.gemini_api_key = "test-only"
    monkeypatch.setattr(adapter, "GeminiProvider", lambda api_key: fake)
    queued = []
    monkeypatch.setattr(BackgroundTasks, "add_task", lambda self, fn, *args: queued.append((fn, args)))
    pid = client.post("/api/v1/requests", json={
        "profile": "general", "text": "Let customers book car washes on the website.",
    }).json()["id"]
    path = f"/api/v1/requests/{pid}"
    response = client.post(path + "/analyse?progressive=true")
    assert response.status_code == 200
    data = response.json()
    assert data["findings"] == client.get(path + "/findings").json()
    assert data["project"] == client.get(path).json()
    assert data["project"]["counts"]["confirmed"] == 0
    assert len(data["findings"]) == 2
    assert len(queued) == 1
    assert client.get(path + "/decisions").status_code == 409
    assert client.get(path + "/brief").status_code == 409
    assert client.post(path + "/baselines", json={"confirm": True}).status_code == 409
    assert client.post(path + "/analyse?progressive=true").status_code == 409
    assert client.post(path + "/decisions/retry").status_code == 409
    return path, data, queued


def _run(queued):
    fn, args = queued.pop()
    fn(*args)


def _outputs(req):
    feature = dict(kind="feature", certainty="confirmed", statement="Schedule a wash",
                   quote="book car washes")
    return json.dumps({
        "ExtractionOutputDTO": {"items": [feature, feature]},
        "AnalysisOutputDTO": {"items": [dict(kind="missing_info", certainty="missing",
                                           statement="Payment information is missing.", quotes=[])]},
        "CDDProposeOutputDTO": {"candidates": []},
    }[req.response_schema.__name__])


def test_progressive_review_does_not_wait_for_search(client, test_settings, monkeypatch):
    release = Event()
    started = Event()

    class ConcurrentFake(FakeLLMProvider):
        supports_concurrent_calls = True

        def research_website_patterns(self, category, model, timeout):
            assert timeout <= 3
            started.set()
            release.wait(10)
            return "", [], 0, 0

    fake = ConcurrentFake([_outputs] * 3)
    try:
        path, data, queued = _start(client, test_settings, monkeypatch, fake)
        assert started.wait(1)
        assert not queued[0][1][-1].done()
        assert len(fake.calls) == 2
        assert all(call.timeout_seconds <= 12 for call in fake.calls)
        row = data["findings"][0]
        assert client.patch("/api/v1/findings/" + row["id"], json={
            "action": "confirm", "row_version": row["row_version"],
        }).status_code == 200
    finally:
        release.set()
    _run(queued)
    assert "decision_job_id" not in client.get(path).json()
    assert client.get(path + "/decisions").status_code == 200
    assert len(fake.calls) == 3


def test_reviews_during_critic_discard_stale_decisions(client, test_settings, monkeypatch):
    candidate = dict(decision="Which wash types are available?", triggers=["book car washes"],
                     options=["Basic wash", "Premium wash"], why_it_matters="Changes the service list.",
                     affects=["Old service list"], blocking=False)

    def review_during_critic(req):
        for row in data["findings"]:
            action = {"action": "reject"} if row["status"] == "missing" else {
                "action": "edit", "statement": "Schedule a mobile wash",
            }
            assert client.patch("/api/v1/findings/" + row["id"], json={
                **action, "row_version": row["row_version"],
            }).status_code == 200
        return json.dumps({"kept": [dict(**candidate, candidate_index=0, merged_from_indices=[])],
                           "removed": []})

    fake = FakeLLMProvider([_outputs, _outputs, json.dumps({"candidates": [candidate]}),
                            review_during_critic, _outputs])
    path, data, queued = _start(client, test_settings, monkeypatch, fake)
    _run(queued)
    assert len(fake.calls) == 5
    assert "Schedule a mobile wash" in fake.calls[-1].user_content
    assert "Payment information is missing" not in fake.calls[-1].user_content
    result = client.get(path + "/decisions")
    assert result.status_code == 200
    assert "Old service list" not in result.text


def test_retry_questions_without_repeating_extraction(client, test_settings, monkeypatch):
    fake = FakeLLMProvider([_outputs, _outputs, LLMRateLimitError(), _outputs])
    path, data, queued = _start(client, test_settings, monkeypatch, fake)
    _run(queued)
    assert len(fake.calls) == 3
    job_url = "/api/v1/projects/{id}/jobs/{decision_job_id}".format(**data["project"])
    assert client.get(job_url).json()["status"] == "failed"
    assert client.get(path + "/findings").json() == data["findings"]
    assert client.post(path + "/decisions/retry").status_code == 200
    _run(queued)
    assert client.get(job_url).json()["status"] == "succeeded"
    assert client.get(path + "/decisions").status_code == 200
    assert len(fake.calls) == 4


def test_project_list_uses_batched_queries(client, db_engine):
    ids = [client.post("/api/v1/requests", json={
        "text": f"Create a simple website for store {i}.",
    }).json()["id"] for i in range(10)]
    for pid in ids[:2]:
        assert client.post(f"/api/v1/requests/{pid}/analyse?progressive=true").status_code == 200
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(db_engine, "before_cursor_execute", record)
    try:
        summaries = client.get("/api/v1/requests").json()
        assert len(summaries) == 10
        assert len(statements) <= 14
    finally:
        event.remove(db_engine, "before_cursor_execute", record)
    for summary in summaries:
        assert summary == client.get("/api/v1/requests/" + summary["id"]).json()
