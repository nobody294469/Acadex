import pytest
from fastapi.testclient import TestClient

from app.core import test_constants


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201, f"Registration failed: {res.text}"
    return res.json()["access_token"]


@pytest.fixture
def student_a_headers(client: TestClient):
    token = get_token_for(client, "student_a@college.edu", "Student A")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_b_headers(client: TestClient):
    token = get_token_for(client, "student_b@college.edu", "Student B")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def multi_unit_subject(client: TestClient, student_a_headers: dict):
    """Creates a subject with 4 ordered units."""
    sub_res = client.post(
        "/api/subjects",
        json={"name": "Computer Networks", "description": "CS501"},
        headers=student_a_headers
    )
    assert sub_res.status_code == 201
    subject_id = sub_res.json()["id"]

    unit_ids = []
    for i in range(1, 5):
        u_res = client.post(
            f"/api/subjects/{subject_id}/units",
            json={"title": f"Unit {i}: Network Layer {i}", "order": i},
            headers=student_a_headers
        )
        assert u_res.status_code == 201
        unit_ids.append(u_res.json()["id"])

    return {"subject_id": subject_id, "unit_ids": unit_ids}


# ---------------------------------------------------------------------------
# Scope & Unit Selection Tests
# ---------------------------------------------------------------------------

def test_entire_syllabus_scope(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 8, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    data = res.json()
    assert data["scope"] == "entire_syllabus"
    assert data["total_questions"] == 8
    assert data["total_marks"] == 8
    assert len(data["distribution_plan"]["eligible_unit_ids"]) == 4


def test_select_units_scope(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    selected = multi_unit_subject["unit_ids"][:2]  # First 2 units
    payload = {
        "scope": "select_units",
        "selected_unit_ids": selected,
        "difficulty": "hard",
        "time_limit_mins": 45,
        "question_types": [
            {"question_type": "short_answer", "question_count": 6, "marks_per_question": 2}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    data = res.json()
    assert data["scope"] == "select_units"
    assert data["distribution_plan"]["eligible_unit_ids"] == selected
    assert len(data["distribution_plan"]["by_unit"]) == 2


def test_select_units_empty_selection_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "select_units",
        "selected_unit_ids": [],
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 5, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 400
    assert "At least one unit must be selected" in res.json()["detail"]


def test_select_units_invalid_unit_ids(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "select_units",
        "selected_unit_ids": [99999, 88888],
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 5, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 400
    assert "Invalid unit ID" in res.json()["detail"]


def test_entire_syllabus_subject_with_no_units_rejected(client: TestClient, student_a_headers: dict):
    sub_res = client.post(
        "/api/subjects",
        json={"name": "Empty Subject", "description": "No units"},
        headers=student_a_headers
    )
    subject_id = sub_res.json()["id"]

    payload = {
        "scope": "entire_syllabus",
        "difficulty": "easy",
        "time_limit_mins": 30,
        "question_types": [
            {"question_type": "mcq", "question_count": 5, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 400
    assert "no confirmed units" in res.json()["detail"]


# ---------------------------------------------------------------------------
# Difficulty Validation Tests
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("diff", ["easy", "medium", "hard"])
def test_valid_difficulties(client: TestClient, student_a_headers: dict, multi_unit_subject: dict, diff: str):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "select_units",
        "selected_unit_ids": multi_unit_subject["unit_ids"][:1],
        "difficulty": diff,
        "time_limit_mins": 30,
        "question_types": [
            {"question_type": "mcq", "question_count": 2, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    assert res.json()["difficulty"] == diff


def test_invalid_difficulty_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "mixed",  # Explicitly forbidden
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 422  # Pydantic enum validation failure


# ---------------------------------------------------------------------------
# Question Types, Totals & Validation Boundaries
# ---------------------------------------------------------------------------

def test_single_question_type_derived_totals(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "long_answer", "question_count": 8, "marks_per_question": 5}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    data = res.json()
    assert data["total_questions"] == 8
    assert data["total_marks"] == 40  # 8 * 5


def test_multiple_question_types_derived_totals(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    # 4 units in multi_unit_subject
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 90,
        "question_types": [
            {"question_type": "mcq", "question_count": 8, "marks_per_question": 1},          # 8 marks
            {"question_type": "short_answer", "question_count": 4, "marks_per_question": 2}, # 8 marks
            {"question_type": "long_answer", "question_count": 4, "marks_per_question": 5},  # 20 marks
            {"question_type": "numerical", "question_count": 4, "marks_per_question": 4},    # 16 marks
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    data = res.json()
    assert data["total_questions"] == 20  # 8 + 4 + 4 + 4
    assert data["total_marks"] == 52      # 8 + 8 + 20 + 16


def test_no_question_types_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": []
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code in [400, 422]


def test_duplicate_question_types_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 1},
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 2},
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 400
    assert "Duplicate question type" in res.json()["detail"]


def test_zero_or_negative_question_count_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 0, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 422  # gt=0 validation


def test_zero_or_negative_marks_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 0}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 422  # gt=0 validation


def test_invalid_time_limit_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    subject_id = multi_unit_subject["subject_id"]
    # Zero minutes
    payload_zero = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 0,
        "question_types": [{"question_type": "mcq", "question_count": 4, "marks_per_question": 1}]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload_zero, headers=student_a_headers)
    assert res.status_code == 422

    # Exceeding maximum limit
    payload_excess = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": test_constants.MAX_TIME_LIMIT_MINS + 1,
        "question_types": [{"question_type": "mcq", "question_count": 4, "marks_per_question": 1}]
    }
    res2 = client.post(f"/api/subjects/{subject_id}/tests", json=payload_excess, headers=student_a_headers)
    assert res2.status_code == 400
    assert "Time limit must be between" in res2.json()["detail"]


def test_questions_less_than_units_rejected(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    """Section 11 edge case: for multi-unit test, question count cannot be less than number of selected units."""
    subject_id = multi_unit_subject["subject_id"]
    # 4 units in subject, only 3 MCQs
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "easy",
        "time_limit_mins": 30,
        "question_types": [
            {"question_type": "mcq", "question_count": 3, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 400
    assert "cannot be less than the number of selected units (4)" in res.json()["detail"]


# ---------------------------------------------------------------------------
# Deterministic Uniform Distribution Algorithm Tests
# ---------------------------------------------------------------------------

def test_uniform_distribution_exact_division(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    """3 units / 12 questions -> 4 / 4 / 4"""
    subject_id = multi_unit_subject["subject_id"]
    three_units = multi_unit_subject["unit_ids"][:3]

    payload = {
        "scope": "select_units",
        "selected_unit_ids": three_units,
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 12, "marks_per_question": 1}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    plan = res.json()["distribution_plan"]

    counts = [u["total_questions"] for u in plan["by_unit"]]
    assert counts == [4, 4, 4], f"Expected [4, 4, 4], got {counts}"

    marks = [u["total_marks"] for u in plan["by_unit"]]
    assert marks == [4, 4, 4]


def test_uniform_distribution_with_remainder_3_units_10_questions(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    """3 units / 10 questions -> 4 / 3 / 3 (5 marks each -> 20 / 15 / 15)"""
    subject_id = multi_unit_subject["subject_id"]
    three_units = multi_unit_subject["unit_ids"][:3]

    payload = {
        "scope": "select_units",
        "selected_unit_ids": three_units,
        "difficulty": "hard",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "long_answer", "question_count": 10, "marks_per_question": 5}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    plan = res.json()["distribution_plan"]

    counts = [u["total_questions"] for u in plan["by_unit"]]
    assert counts == [4, 3, 3], f"Expected [4, 3, 3], got {counts}"

    marks = [u["total_marks"] for u in plan["by_unit"]]
    assert marks == [20, 15, 15], f"Expected [20, 15, 15], got {marks}"

    # Verify max difference <= 1
    assert max(counts) - min(counts) <= 1


def test_uniform_distribution_with_remainder_4_units_10_questions(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    """4 units / 10 questions -> 3 / 3 / 2 / 2"""
    subject_id = multi_unit_subject["subject_id"]

    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 10, "marks_per_question": 2}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    plan = res.json()["distribution_plan"]

    counts = [u["total_questions"] for u in plan["by_unit"]]
    assert counts == [3, 3, 2, 2], f"Expected [3, 3, 2, 2], got {counts}"

    # Difference between units must never exceed 1
    assert max(counts) - min(counts) <= 1


def test_uniform_distribution_independent_per_question_type(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    """
    3 units:
    MCQ: 9 questions × 1 mark -> 3, 3, 3
    Long Answer: 6 questions × 5 marks -> 2, 2, 2
    """
    subject_id = multi_unit_subject["subject_id"]
    three_units = multi_unit_subject["unit_ids"][:3]

    payload = {
        "scope": "select_units",
        "selected_unit_ids": three_units,
        "difficulty": "hard",
        "time_limit_mins": 75,
        "question_types": [
            {"question_type": "mcq", "question_count": 9, "marks_per_question": 1},
            {"question_type": "long_answer", "question_count": 6, "marks_per_question": 5},
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    plan = res.json()["distribution_plan"]

    # Check question type view
    mcq_dist = next(d for d in plan["by_question_type"] if d["question_type"] == "mcq")
    mcq_allocs = [a["question_count"] for a in mcq_dist["unit_allocations"]]
    assert mcq_allocs == [3, 3, 3]

    long_dist = next(d for d in plan["by_question_type"] if d["question_type"] == "long_answer")
    long_allocs = [a["question_count"] for a in long_dist["unit_allocations"]]
    assert long_allocs == [2, 2, 2]

    # Check unit view: each unit has 3 MCQ (3 marks) + 2 Long Answer (10 marks) = 5 questions, 13 marks
    for unit_summary in plan["by_unit"]:
        assert unit_summary["total_questions"] == 5
        assert unit_summary["total_marks"] == 13
        assert len(unit_summary["type_breakdown"]) == 2


def test_distribution_plan_determinism(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    """Calling preview multiple times with identical inputs must produce the EXACT identical distribution."""
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 11, "marks_per_question": 1},
            {"question_type": "short_answer", "question_count": 7, "marks_per_question": 3}
        ]
    }

    res1 = client.post(f"/api/subjects/{subject_id}/tests/preview", json=payload, headers=student_a_headers)
    res2 = client.post(f"/api/subjects/{subject_id}/tests/preview", json=payload, headers=student_a_headers)

    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res1.json() == res2.json()


def test_preview_matches_created_test(client: TestClient, student_a_headers: dict, multi_unit_subject: dict):
    """The preview endpoint output must match the created test distribution plan exactly."""
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "hard",
        "time_limit_mins": 90,
        "question_types": [
            {"question_type": "mcq", "question_count": 10, "marks_per_question": 1},
            {"question_type": "numerical", "question_count": 6, "marks_per_question": 4}
        ]
    }

    preview_res = client.post(f"/api/subjects/{subject_id}/tests/preview", json=payload, headers=student_a_headers)
    assert preview_res.status_code == 200
    preview_plan = preview_res.json()

    create_res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert create_res.status_code == 201
    created_plan = create_res.json()["distribution_plan"]

    assert preview_plan == created_plan


# ---------------------------------------------------------------------------
# Student Ownership & Access Isolation Tests
# ---------------------------------------------------------------------------

def test_student_cannot_configure_test_for_other_student_subject(
    client: TestClient,
    student_a_headers: dict,
    student_b_headers: dict,
    multi_unit_subject: dict
):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 1}
        ]
    }
    # Student B attempts to configure test for Student A's subject
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_b_headers)
    assert res.status_code == 403
    assert "Access denied" in res.json()["detail"]


def test_student_cannot_access_or_delete_other_student_test(
    client: TestClient,
    student_a_headers: dict,
    student_b_headers: dict,
    multi_unit_subject: dict
):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 60,
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 1}
        ]
    }
    # Student A creates test
    create_res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert create_res.status_code == 201
    test_id = create_res.json()["id"]

    # Student B attempts to retrieve it
    get_res = client.get(f"/api/tests/{test_id}", headers=student_b_headers)
    assert get_res.status_code == 403

    # Student B attempts to delete it
    del_res = client.delete(f"/api/tests/{test_id}", headers=student_b_headers)
    assert del_res.status_code == 403

    # Student A can retrieve it
    get_res_a = client.get(f"/api/tests/{test_id}", headers=student_a_headers)
    assert get_res_a.status_code == 200

    # Student A can delete it
    del_res_a = client.delete(f"/api/tests/{test_id}", headers=student_a_headers)
    assert del_res_a.status_code == 200

    # Once deleted, returns 404
    assert client.get(f"/api/tests/{test_id}", headers=student_a_headers).status_code == 404


def test_list_subject_tests_isolated(
    client: TestClient,
    student_a_headers: dict,
    student_b_headers: dict,
    multi_unit_subject: dict
):
    subject_id = multi_unit_subject["subject_id"]
    payload = {
        "title": "Practice Test 1",
        "scope": "entire_syllabus",
        "difficulty": "easy",
        "time_limit_mins": 30,
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 1}
        ]
    }
    client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)

    # Student A sees the test in the list
    list_a = client.get(f"/api/subjects/{subject_id}/tests", headers=student_a_headers)
    assert list_a.status_code == 200
    assert len(list_a.json()) == 1
    assert list_a.json()[0]["title"] == "Practice Test 1"

    # Student B cannot list tests for Student A's subject
    list_b = client.get(f"/api/subjects/{subject_id}/tests", headers=student_b_headers)
    assert list_b.status_code == 403
