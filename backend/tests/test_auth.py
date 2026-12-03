from fastapi.testclient import TestClient


def test_register_and_login_flow(client: TestClient):
    # 1. Register student
    reg_response = client.post(
        "/api/auth/register",
        json={
            "email": "student1@college.edu",
            "full_name": "Alice Smith",
            "password": "securepassword123"
        }
    )
    assert reg_response.status_code == 201
    reg_data = reg_response.json()
    assert "access_token" in reg_data
    assert reg_data["student"]["email"] == "student1@college.edu"
    assert reg_data["student"]["full_name"] == "Alice Smith"

    # 2. Duplicate registration should fail
    dup_response = client.post(
        "/api/auth/register",
        json={
            "email": "student1@college.edu",
            "full_name": "Alice Duplicate",
            "password": "anotherpassword"
        }
    )
    assert dup_response.status_code == 400

    # 3. Login with correct password
    login_response = client.post(
        "/api/auth/login",
        json={
            "email": "student1@college.edu",
            "password": "securepassword123"
        }
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    # 4. Access protected /api/auth/me
    me_response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "student1@college.edu"


def test_login_invalid_credentials(client: TestClient):
    # Try invalid password
    client.post(
        "/api/auth/register",
        json={
            "email": "bob@college.edu",
            "full_name": "Bob Jones",
            "password": "mypassword"
        }
    )
    bad_login = client.post(
        "/api/auth/login",
        json={
            "email": "bob@college.edu",
            "password": "wrongpassword"
        }
    )
    assert bad_login.status_code == 401


def test_protected_endpoint_without_token(client: TestClient):
    response = client.get("/api/auth/me")
    assert response.status_code == 401
