import re
from datetime import timedelta

from sqlalchemy import select

from app.db.base import utcnow
from app.models.entities import EmailChallenge, User

ROOT = "/api/v1/auth/"
EMAIL = "review@example.com"
ACCOUNT = {"name": "Reviewer", "email": EMAIL, "password": "a-long-test-password"}


def issue(client, test_settings, tmp_path, purpose="register"):
    test_settings.email_mode = "local"
    test_settings.email_preview_dir = str(tmp_path)
    result = client.post(ROOT + "email-code", json={"purpose": purpose, "email": EMAIL})
    assert result.status_code == 204
    text = next(tmp_path.glob(purpose + "-*.txt")).read_text()
    return re.search(r"\b[0-9]{6}\b", text).group()


def test_signup_and_recovery(client, tmp_path, test_settings, db_session):
    code = issue(client, test_settings, tmp_path)
    assert client.post(ROOT + "register", json=ACCOUNT).status_code == 400
    assert db_session.scalar(select(User).where(User.email == EMAIL)) is None
    assert client.post(ROOT + "email-code", json={"purpose":"register", "email":EMAIL}).status_code == 429
    assert client.post(ROOT + "reset-password", json={**ACCOUNT, "code":code}).status_code == 400
    payload = {**ACCOUNT, "code":code}
    created = client.post(ROOT + "register", json=payload)
    assert created.status_code == 201
    assert client.post(ROOT + "register", json=payload).status_code == 400
    reset = issue(client, test_settings, tmp_path, "reset")
    new = {"email":EMAIL, "password":"updated-long-password", "code":reset}
    assert client.post(ROOT + "reset-password", json=new).status_code == 204
    assert client.post(ROOT + "reset-password", json=new).status_code == 400
    headers = {"Authorization": "Bearer " + created.json()["access_token"]}
    assert client.get("/api/v1/requests", headers=headers).status_code == 401
    assert client.post(ROOT + "login", json=ACCOUNT).status_code == 401
    assert client.post(ROOT + "login", json=new).status_code == 200


def test_attempt_cap(client, test_settings, tmp_path):
    code = issue(client, test_settings, tmp_path)
    for _ in range(5):
        assert client.post(ROOT + "register", json={**ACCOUNT, "code":"wrong"}).status_code == 400
    assert client.post(ROOT + "register", json={**ACCOUNT, "code":code}).status_code == 400


def test_expired_code(client, test_settings, tmp_path, db_session):
    code = issue(client, test_settings, tmp_path)
    row = db_session.scalar(select(EmailChallenge))
    row.sent_at = utcnow() - timedelta(minutes=11)
    db_session.commit()
    assert client.post(ROOT + "register", json={**ACCOUNT, "code":code}).status_code == 400


def test_production_rejects_local_inbox(client, test_settings, tmp_path):
    test_settings.email_mode = "local"
    test_settings.email_preview_dir = str(tmp_path)
    test_settings.app_env = "production"
    result = client.post(ROOT + "email-code", json={"email": EMAIL, "purpose": "register"})
    assert result.status_code == 503
    assert not list(tmp_path.glob("*.txt"))


def test_resend_transport_mock(client, test_settings, monkeypatch):
    from contextlib import nullcontext
    import json

    recipient = "scopepilot-test@gmail.com"
    test_settings.email_mode = "resend"
    test_settings.resend_api_key = "test-placeholder"
    test_settings.mail_from = "ScopePilot <mail@example.com>"
    sent = []

    def fake_send(request, timeout):
        assert request.full_url == "https://api.resend.com/emails"
        assert timeout == 8
        sent.append(json.loads(request.data))
        return nullcontext()

    monkeypatch.setattr("app.services.email_codes.urlopen", fake_send)
    payload = {"email": recipient, "purpose": "register"}
    result = client.post(ROOT + "email-code", json=payload)
    assert result.status_code == 204 and not result.content
    assert sent[0]["to"] == [recipient]
    assert sent[0]["from"] == test_settings.mail_from
    code = re.search(r"\b[0-9]{6}\b", sent[0]["text"]).group()
    assert client.post(ROOT + "register", json={**ACCOUNT, "email": recipient, "code": code}).status_code == 201
