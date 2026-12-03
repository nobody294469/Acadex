import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.learning import LearningSession, LearningMessage, UnderstandingCheck
from app.models.subject import Subject, Unit, Topic


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201, f"Registration failed: {res.text}"
    return res.json()["access_token"]


@pytest.fixture
def auth_headers(client: TestClient):
    token = get_token_for(client, "student_learn@college.edu", "Learn Student")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_topic(client: TestClient, auth_headers: dict):
    # Create Subject -> Unit -> Topic hierarchy for student 1
    create_subject_res = client.post(
        "/api/subjects",
        json={"name": "Operating Systems", "description": "CS301"},
        headers=auth_headers
    )
    assert create_subject_res.status_code == 201
    subject_id = create_subject_res.json()["id"]

    create_unit_res = client.post(
        f"/api/subjects/{subject_id}/units",
        json={"title": "Unit 1: Process Synchronization", "order": 1},
        headers=auth_headers
    )
    assert create_unit_res.status_code == 201
    unit_id = create_unit_res.json()["id"]

    create_topic_res = client.post(
        f"/api/units/{unit_id}/topics",
        json={"title": "Dining Philosophers Problem", "order": 1},
        headers=auth_headers
    )
    assert create_topic_res.status_code == 201
    topic_id = create_topic_res.json()["id"]

    return {
        "subject_id": subject_id,
        "unit_id": unit_id,
        "topic_id": topic_id,
        "topic_title": "Dining Philosophers Problem"
    }


def test_learn_session_get_initial(client: TestClient, auth_headers: dict, test_topic: dict):
    topic_id = test_topic["topic_id"]
    res = client.get(f"/api/topics/{topic_id}/learn", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["topic_id"] == topic_id
    assert data["topic_title"] == "Dining Philosophers Problem"
    assert data["subject_name"] == "Operating Systems"
    assert data["mode"] == "simple"
    assert data["explanation"] is None
    assert data["messages"] == []
    assert data["checks"] == []


def test_learn_explanation_modes(client: TestClient, auth_headers: dict, test_topic: dict):
    topic_id = test_topic["topic_id"]
    modes = ["simple", "detailed", "eli5", "analogy", "examples", "key_points"]

    for mode in modes:
        res = client.post(
            f"/api/topics/{topic_id}/learn/explain",
            json={"mode": mode, "differently": False},
            headers=auth_headers
        )
        assert res.status_code == 200
        data = res.json()
        assert data["mode"] == mode
        explanation = data["explanation"]
        assert explanation is not None
        assert explanation["mode"] == mode
        assert len(explanation["overview"]) > 10
        assert len(explanation["sections"]) > 0
        assert len(explanation["examples"]) > 0
        assert len(explanation["key_points"]) > 0
        # Verify both conceptual and worked examples are provided
        example_types = {ex["type"] for ex in explanation["examples"]}
        assert "conceptual" in example_types
        assert "worked" in example_types


def test_explain_differently(client: TestClient, auth_headers: dict, test_topic: dict):
    topic_id = test_topic["topic_id"]

    # First standard explanation
    res1 = client.post(
        f"/api/topics/{topic_id}/learn/explain",
        json={"mode": "simple", "differently": False},
        headers=auth_headers
    )
    assert res1.status_code == 200
    res1_data = res1.json()
    assert "Explain Differently" not in res1_data["explanation"]["approach_used"]

    # Now explain differently
    res2 = client.post(
        f"/api/topics/{topic_id}/learn/explain",
        json={"mode": "simple", "differently": True},
        headers=auth_headers
    )
    assert res2.status_code == 200
    res2_data = res2.json()
    assert "Explain Differently" in res2_data["explanation"]["approach_used"]
    assert "[Alternative Approach]" in res2_data["explanation"]["overview"]


def test_contextual_follow_up(client: TestClient, auth_headers: dict, test_topic: dict):
    topic_id = test_topic["topic_id"]

    # Must be able to ask a follow-up
    res = client.post(
        f"/api/topics/{topic_id}/learn/follow-up",
        json={"question": "How does asymmetric philosopher solution prevent deadlock?"},
        headers=auth_headers
    )
    assert res.status_code == 200
    msg = res.json()
    assert msg["role"] == "assistant"
    assert "Dining Philosophers Problem" in msg["content"]

    # Verify message history is persisted in session
    session_res = client.get(f"/api/topics/{topic_id}/learn", headers=auth_headers)
    assert session_res.status_code == 200
    session_data = session_res.json()
    assert len(session_data["messages"]) == 2  # 1 user question + 1 assistant reply
    assert session_data["messages"][0]["role"] == "user"
    assert "asymmetric" in session_data["messages"][0]["content"]
    assert session_data["messages"][1]["role"] == "assistant"


def test_understanding_check_flow(client: TestClient, auth_headers: dict, test_topic: dict):
    topic_id = test_topic["topic_id"]

    # Generate understanding checks
    gen_res = client.post(
        f"/api/topics/{topic_id}/learn/checks/generate",
        headers=auth_headers
    )
    assert gen_res.status_code == 200
    checks = gen_res.json()
    assert len(checks) >= 2
    check_item = checks[0]
    check_id = check_item["id"]
    assert check_item["answered"] is False
    assert check_item["student_answer"] is None
    assert check_item["is_correct"] is None
    # Correct answer and feedback hidden before answering
    assert check_item["correct_answer"] is None
    assert check_item["feedback"] is None
    assert len(check_item["options"]) == 4

    # Submit an answer to the check
    selected = check_item["options"][0]
    ans_res = client.post(
        f"/api/topics/{topic_id}/learn/checks/{check_id}/answer",
        json={"selected_answer": selected},
        headers=auth_headers
    )
    assert ans_res.status_code == 200
    ans_data = ans_res.json()
    assert ans_data["answered"] is True
    assert ans_data["student_answer"] == selected
    assert isinstance(ans_data["is_correct"], bool)
    assert ans_data["feedback"] is not None
    assert ans_data["correct_answer"] is not None


def test_student_isolation_in_learn_mode(client: TestClient, auth_headers: dict, test_topic: dict):
    token2 = get_token_for(client, "second_student@college.edu", "Second Student")
    student2_headers = {"Authorization": f"Bearer {token2}"}

    # Student 2 tries to access Student 1's topic
    topic_id = test_topic["topic_id"]

    get_res = client.get(f"/api/topics/{topic_id}/learn", headers=student2_headers)
    assert get_res.status_code == 403

    explain_res = client.post(
        f"/api/topics/{topic_id}/learn/explain",
        json={"mode": "simple"},
        headers=student2_headers
    )
    assert explain_res.status_code == 403

    followup_res = client.post(
        f"/api/topics/{topic_id}/learn/follow-up",
        json={"question": "Can I see this?"},
        headers=student2_headers
    )
    assert followup_res.status_code == 403


def test_invalid_topic_returns_404(client: TestClient, auth_headers: dict):
    res = client.get("/api/topics/99999/learn", headers=auth_headers)
    assert res.status_code == 404


def test_simplified_learn_ux_modes(client: TestClient, auth_headers: dict, test_topic: dict):
    topic_id = test_topic["topic_id"]

    # 1. Simple Mode - must include key points
    res_simple = client.post(
        f"/api/topics/{topic_id}/learn/explain",
        json={"mode": "simple", "differently": False},
        headers=auth_headers
    )
    assert res_simple.status_code == 200
    simple_data = res_simple.json()
    assert simple_data["mode"] == "simple"
    assert len(simple_data["explanation"]["key_points"]) > 0
    assert len(simple_data["explanation"]["sections"]) > 0

    # 2. Detailed Mode - must include key points and in-depth sections
    res_detailed = client.post(
        f"/api/topics/{topic_id}/learn/explain",
        json={"mode": "detailed", "differently": False},
        headers=auth_headers
    )
    assert res_detailed.status_code == 200
    detailed_data = res_detailed.json()
    assert detailed_data["mode"] == "detailed"
    assert len(detailed_data["explanation"]["key_points"]) > 0
    assert len(detailed_data["explanation"]["sections"]) > 0

    # 3. Custom Quick Action - e.g. "Give an Analogy"
    res_custom_action = client.post(
        f"/api/topics/{topic_id}/learn/explain",
        json={
            "mode": "custom",
            "differently": False,
            "custom_instruction": "Give an Analogy: Explain using an extended physical analogy"
        },
        headers=auth_headers
    )
    assert res_custom_action.status_code == 200
    custom_action_data = res_custom_action.json()
    assert custom_action_data["mode"] == "custom"
    assert len(custom_action_data["explanation"]["key_points"]) > 0
    assert "Custom" in custom_action_data["explanation"]["approach_used"]

    # 4. Custom Free-Text Request
    res_custom_free = client.post(
        f"/api/topics/{topic_id}/learn/explain",
        json={
            "mode": "custom",
            "differently": False,
            "custom_instruction": "Explain how starvation is avoided using priority inversion avoidance techniques"
        },
        headers=auth_headers
    )
    assert res_custom_free.status_code == 200
    custom_free_data = res_custom_free.json()
    assert custom_free_data["mode"] == "custom"
    assert len(custom_free_data["explanation"]["key_points"]) > 0
    assert "priority inversion" in custom_free_data["explanation"]["overview"].lower() or "custom" in custom_free_data["explanation"]["overview"].lower()
