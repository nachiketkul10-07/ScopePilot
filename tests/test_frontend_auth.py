from fastapi.testclient import TestClient


def test_register_login_logout_and_demo_are_isolated(client: TestClient) -> None:
    client.headers.pop("Authorization")
    assert client.get("/api/v1/requests").status_code == 401

    email = "workflow-qa@example.com"
    password = "test-only-password-qa"
    payload = {"name": "Workflow QA", "email": email, "password": password}
    signup = client.post("/api/v1/auth/register", json=payload)
    assert signup.status_code == 201
    assert signup.json()["user"]["name"] == payload["name"]
    assert client.post("/api/v1/auth/register", json=payload).status_code == 409
    assert client.post(
        "/api/v1/auth/login", json={"email": email, "password": "wrong"}
    ).status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    assert login.json()["user"] == signup.json()["user"]
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    create = client.post(
        "/api/v1/requests",
        json={"title": "Private project", "text": "Build a cake catalogue."},
        headers=headers,
    )
    assert create.status_code == 201
    path = f"/api/v1/requests/{create.json()['id']}"
    assert client.get(path, headers=headers).status_code == 200

    demo = client.post("/api/v1/auth/demo")
    assert demo.status_code == 200
    demo_headers = {"Authorization": f"Bearer {demo.json()['access_token']}"}
    assert client.get(path, headers=demo_headers).status_code == 404
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/requests", headers=headers).status_code == 401
