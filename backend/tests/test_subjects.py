from fastapi.testclient import TestClient
from sqlmodel import Session
from app.models.subject import Subject, Unit, Topic


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201, f"Registration failed: {res.text}"
    return res.json()["access_token"]


def test_subject_crud_and_units_topics(client: TestClient):
    token = get_token_for(client, "alice@college.edu", "Alice")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create a subject
    create_res = client.post(
        "/api/subjects",
        headers=headers,
        json={"name": "Operating Systems", "description": "Core CS Subject"}
    )
    assert create_res.status_code == 201
    subject_id = create_res.json()["id"]
    assert create_res.json()["name"] == "Operating Systems"

    # 2. Add Unit to Subject
    unit_res = client.post(
        f"/api/subjects/{subject_id}/units",
        headers=headers,
        json={"title": "Unit 1: Process Management", "order": 1}
    )
    assert unit_res.status_code == 201
    unit_id = unit_res.json()["id"]

    # 3. Add Topic to Unit
    topic_res = client.post(
        f"/api/units/{unit_id}/topics",
        headers=headers,
        json={"title": "CPU Scheduling", "order": 1}
    )
    assert topic_res.status_code == 201
    topic_id = topic_res.json()["id"]

    # 4. Get subject detail with units and topics
    detail_res = client.get(f"/api/subjects/{subject_id}", headers=headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["units"]) == 1
    assert detail["units"][0]["id"] == unit_id
    assert len(detail["units"][0]["topics"]) == 1
    assert detail["units"][0]["topics"][0]["title"] == "CPU Scheduling"

    # 5. Update Topic
    update_topic_res = client.put(
        f"/api/topics/{topic_id}",
        headers=headers,
        json={"title": "CPU Scheduling & Multithreading"}
    )
    assert update_topic_res.status_code == 200
    assert update_topic_res.json()["title"] == "CPU Scheduling & Multithreading"

    # 6. Update Unit
    update_unit_res = client.put(
        f"/api/units/{unit_id}",
        headers=headers,
        json={"title": "Unit 1: Concurrency & Processes"}
    )
    assert update_unit_res.status_code == 200
    assert update_unit_res.json()["title"] == "Unit 1: Concurrency & Processes"


def test_batch_syllabus_confirmation(client: TestClient):
    token = get_token_for(client, "syllabus_user@college.edu", "Syllabus User")
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "name": "Database Management Systems",
        "description": "DBMS Course",
        "units": [
            {
                "title": "Unit 1: Relational Model",
                "order": 1,
                "topics": [
                    {"title": "Relations & Keys", "order": 1},
                    {"title": "Relational Algebra", "order": 2}
                ]
            },
            {
                "title": "Unit 2: SQL & Normalization",
                "order": 2,
                "topics": [
                    {"title": "DDL and DML", "order": 1},
                    {"title": "1NF, 2NF, 3NF, BCNF", "order": 2}
                ]
            }
        ]
    }

    res = client.post("/api/subjects/confirm", headers=headers, json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "Database Management Systems"
    assert len(data["units"]) == 2
    assert len(data["units"][0]["topics"]) == 2
    assert len(data["units"][1]["topics"]) == 2


def test_cascade_delete(client: TestClient, session: Session):
    token = get_token_for(client, "cascade_user@college.edu", "Cascade User")
    headers = {"Authorization": f"Bearer {token}"}

    # Create subject with unit and topic
    payload = {
        "name": "Computer Networks",
        "units": [
            {
                "title": "Unit 1: Physical Layer",
                "topics": [{"title": "Transmission Media"}]
            }
        ]
    }
    create_res = client.post("/api/subjects/confirm", headers=headers, json=payload)
    subject_id = create_res.json()["id"]
    unit_id = create_res.json()["units"][0]["id"]
    topic_id = create_res.json()["units"][0]["topics"][0]["id"]

    # Verify rows exist
    assert session.get(Subject, subject_id) is not None
    assert session.get(Unit, unit_id) is not None
    assert session.get(Topic, topic_id) is not None

    # Delete the subject
    del_res = client.delete(f"/api/subjects/{subject_id}", headers=headers)
    assert del_res.status_code == 200

    # Verify Subject, Unit, Topic are all deleted
    assert session.get(Subject, subject_id) is None
    assert session.get(Unit, unit_id) is None
    assert session.get(Topic, topic_id) is None


def test_student_data_isolation(client: TestClient):
    alice_token = get_token_for(client, "alice_iso@college.edu", "Alice")
    bob_token = get_token_for(client, "bob_iso@college.edu", "Bob")

    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}

    # Alice creates a subject
    create_res = client.post(
        "/api/subjects",
        headers=alice_headers,
        json={"name": "Alice Private Notes"}
    )
    subject_id = create_res.json()["id"]

    # Bob tries to read Alice's subject -> 404
    bob_get = client.get(f"/api/subjects/{subject_id}", headers=bob_headers)
    assert bob_get.status_code == 404

    # Bob tries to update Alice's subject -> 404
    bob_put = client.put(
        f"/api/subjects/{subject_id}",
        headers=bob_headers,
        json={"name": "Hacked Name"}
    )
    assert bob_put.status_code == 404

    # Bob tries to delete Alice's subject -> 404
    bob_del = client.delete(f"/api/subjects/{subject_id}", headers=bob_headers)
    assert bob_del.status_code == 404

    # Bob lists subjects -> does not see Alice's subject
    bob_list = client.get("/api/subjects", headers=bob_headers)
    assert bob_list.status_code == 200
    assert len(bob_list.json()) == 0
