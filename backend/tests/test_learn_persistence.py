import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.learning import LearningSession
from app.services.llm_client import get_llm_client, MockLLMClient


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.fixture
def auth_headers(client: TestClient):
    token = get_token_for(client, "student_persistence@college.edu", "Persistence Student")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_topic(client: TestClient, auth_headers: dict):
    create_subject_res = client.post(
        "/api/subjects",
        json={"name": "Computer Architecture", "description": "CS401"},
        headers=auth_headers
    )
    assert create_subject_res.status_code == 201
    subject_id = create_subject_res.json()["id"]

    create_unit_res = client.post(
        f"/api/subjects/{subject_id}/units",
        json={"title": "Unit 1: Instruction Sets", "order": 1},
        headers=auth_headers
    )
    assert create_unit_res.status_code == 201
    unit_id = create_unit_res.json()["id"]

    create_topic_res = client.post(
        f"/api/units/{unit_id}/topics",
        json={"title": "CISC vs RISC Architecture", "order": 1},
        headers=auth_headers
    )
    assert create_topic_res.status_code == 201
    topic_id = create_topic_res.json()["id"]

    return {
        "subject_id": subject_id,
        "unit_id": unit_id,
        "topic_id": topic_id,
    }


def test_learn_mode_persistence_and_retrieval(client: TestClient, auth_headers: dict, test_topic: dict, session: Session):
    topic_id = test_topic["topic_id"]
    llm = get_llm_client()

    # Wrap generate_structured with a spy to track calls
    original_gen = llm.generate_structured
    call_count = 0

    async def spy_generate_structured(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return await original_gen(*args, **kwargs)

    with patch.object(llm, "generate_structured", side_effect=spy_generate_structured):
        # 1. First Simple generation creates/persists content
        assert call_count == 0
        res_simple_1 = client.post(
            f"/api/topics/{topic_id}/learn/explain",
            json={"mode": "simple", "differently": False},
            headers=auth_headers
        )
        assert res_simple_1.status_code == 200
        simple_data_1 = res_simple_1.json()
        assert simple_data_1["mode"] == "simple"
        assert simple_data_1["explanation"] is not None
        simple_explanation_title = simple_data_1["explanation"]["title"]
        assert call_count == 1, "First Simple generation must call LLM"

        # 2. Re-requesting Simple explanation retrieves the same persisted content WITHOUT calling LLM
        res_simple_again = client.post(
            f"/api/topics/{topic_id}/learn/explain",
            json={"mode": "simple", "differently": False},
            headers=auth_headers
        )
        assert res_simple_again.status_code == 200
        simple_data_again = res_simple_again.json()
        assert simple_data_again["mode"] == "simple"
        assert simple_data_again["explanation"]["title"] == simple_explanation_title
        assert call_count == 1, "Second request for existing Simple mode must NOT call LLM again"

        # Also verify GET /topics/{id}/learn?mode=simple retrieves it without LLM call
        res_get_simple = client.get(
            f"/api/topics/{topic_id}/learn?mode=simple",
            headers=auth_headers
        )
        assert res_get_simple.status_code == 200
        assert res_get_simple.json()["mode"] == "simple"
        assert res_get_simple.json()["explanation"]["title"] == simple_explanation_title
        assert call_count == 1, "GET with mode=simple must not call LLM"

        # 3. Switching to Detailed creates/persists Detailed content independently
        res_detailed_1 = client.post(
            f"/api/topics/{topic_id}/learn/explain",
            json={"mode": "detailed", "differently": False},
            headers=auth_headers
        )
        assert res_detailed_1.status_code == 200
        detailed_data_1 = res_detailed_1.json()
        assert detailed_data_1["mode"] == "detailed"
        assert detailed_data_1["explanation"] is not None
        assert call_count == 2, "Detailed mode generation must call LLM for new mode"

        # 4. Switching back to Simple retrieves the previously generated Simple content
        # Proves switching modes does not overwrite another mode
        res_simple_switch_back = client.post(
            f"/api/topics/{topic_id}/learn/explain",
            json={"mode": "simple", "differently": False},
            headers=auth_headers
        )
        assert res_simple_switch_back.status_code == 200
        assert res_simple_switch_back.json()["mode"] == "simple"
        assert res_simple_switch_back.json()["explanation"]["title"] == simple_explanation_title
        assert call_count == 2, "Switching back to Simple must retrieve existing generation without LLM call"

        # 5. Switching back to Detailed also retrieves the Detailed content without LLM call
        res_detailed_switch_back = client.post(
            f"/api/topics/{topic_id}/learn/explain",
            json={"mode": "detailed", "differently": False},
            headers=auth_headers
        )
        assert res_detailed_switch_back.status_code == 200
        assert res_detailed_switch_back.json()["mode"] == "detailed"
        assert call_count == 2, "Switching back to Detailed must retrieve existing generation without LLM call"

        # 6. Explicit 'differently=True' DOES invoke LLM as intended
        res_diff = client.post(
            f"/api/topics/{topic_id}/learn/explain",
            json={"mode": "simple", "differently": True},
            headers=auth_headers
        )
        assert res_diff.status_code == 200
        assert call_count == 3, "Explicit differently=True must regenerate via LLM"
