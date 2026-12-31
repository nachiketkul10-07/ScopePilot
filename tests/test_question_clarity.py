from fastapi.testclient import TestClient

from app.services.question_clarity import example_answer, needs_text_answer


def test_specific_details_use_text_and_choices_use_options():
    assert needs_text_answer("What is the website launch date?", ["Set a date later"])
    assert needs_text_answer("Which services can customers book?", ["One", "Many"])
    assert not needs_text_answer("How should customers pay?", ["Cash", "Online"])


def test_example_keeps_question_identity_options_and_links(client: TestClient):
    project = client.get("/api/v1/requests").json()[0]
    path = f"/api/v1/requests/{project['id']}"
    before = client.get(f"{path}/decisions").json()
    payment = next(d for d in before["decisions"] if "payment collected" in d["question"])
    assert payment["example_answer"].startswith("“Full online payment”")
    after = client.get(f"{path}/decisions").json()
    revised = next(d for d in after["decisions"] if d["id"] == payment["id"])
    assert revised["question"] == payment["question"]
    assert revised["options"] == payment["options"]
    assert revised["review_state"] == "open"
    assert revised["answer"] is None
    assert after["dependencies"] == before["dependencies"]
    assert {d["id"] for d in after["on_hold"]} == {d["id"] for d in before["on_hold"]}
    assert "15 February" in example_answer("What is the website launch date?", [])
