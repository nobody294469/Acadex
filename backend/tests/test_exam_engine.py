import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.clock import ControllableClock, set_clock, reset_clock
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt, AttemptAnswer
from app.schemas.attempt import AttemptStatus


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.fixture
def student_a_headers(client: TestClient):
    token = get_token_for(client, "exam_student_a@college.edu", "Exam Student A")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_b_headers(client: TestClient):
    token = get_token_for(client, "exam_student_b@college.edu", "Exam Student B")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def controllable_clock():
    """Sets a deterministic controllable clock starting at fixed UTC timestamp."""
    start_time = datetime(2026, 9, 24, 12, 0, 0, tzinfo=timezone.utc)
    clock = ControllableClock(start_time)
    set_clock(clock)
    yield clock
    reset_clock()


@pytest.fixture
def fully_generated_test(client: TestClient, student_a_headers: dict):
    """
    Creates a subject with 2 units, configures a test with 6 questions (4 MCQ, 2 Short Answer),
    runs generation via mock LLM, and verifies test is generation_status == 'completed'.
    """
    sub_res = client.post(
        "/api/subjects",
        json={"name": "Computer Architecture", "description": "CS301"},
        headers=student_a_headers
    )
    assert sub_res.status_code == 201
    subject_id = sub_res.json()["id"]

    for u_idx in range(1, 3):
        u_res = client.post(
            f"/api/subjects/{subject_id}/units",
            json={"title": f"Unit {u_idx}: Processing Core {u_idx}", "order": u_idx},
            headers=student_a_headers
        )
        assert u_res.status_code == 201
        u_id = u_res.json()["id"]

        for t_idx in range(1, 4):
            t_res = client.post(
                f"/api/units/{u_id}/topics",
                json={"title": f"Topic {u_idx}.{t_idx}: Register File {t_idx}", "order": t_idx},
                headers=student_a_headers
            )
            assert t_res.status_code == 201

    payload = {
        "title": "Midterm Examination",
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 30,  # 30 mins = 1800 seconds
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 1},
            {"question_type": "short_answer", "question_count": 2, "marks_per_question": 2}
        ]
    }
    test_res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert test_res.status_code == 201
    test_data = test_res.json()
    test_id = test_data["id"]

    # Generate questions
    gen_res = client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)
    assert gen_res.status_code == 200
    assert gen_res.json()["generation_status"] == "completed"

    return test_data


# ---------------------------------------------------------------------------
# 1. Test Readiness & Start Exam
# ---------------------------------------------------------------------------

def test_start_exam_success(client: TestClient, student_a_headers: dict, fully_generated_test: dict, controllable_clock):
    test_id = fully_generated_test["id"]

    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res.status_code == 200
    data = res.json()

    assert data["test_id"] == test_id
    assert data["status"] == "in_progress"
    assert data["total_questions"] == 6
    assert data["answered_count"] == 0
    assert len(data["questions"]) == 6
    assert data["timing"]["time_limit_seconds"] == 1800
    assert data["timing"]["remaining_seconds"] == 1800
    assert data["timing"]["accumulated_paused_seconds"] == 0
    assert data["timing"]["paused_at"] is None
    assert data["timing"]["submitted_at"] is None


def test_cannot_start_ungenerated_test(session: Session, client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    test = session.get(Test, test_id)
    test.generation_status = "not_started"
    session.add(test)
    session.commit()

    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res.status_code == 400
    assert "not_started" in res.json()["detail"]


def test_cannot_start_failed_generation_test(session: Session, client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    test = session.get(Test, test_id)
    test.generation_status = "failed"
    session.add(test)
    session.commit()

    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res.status_code == 400
    assert "failed" in res.json()["detail"]


def test_cannot_start_other_student_test(client: TestClient, student_b_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_b_headers)
    assert res.status_code == 403


def test_active_attempt_is_reused(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]

    res1 = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res1.status_code == 200
    attempt_id_1 = res1.json()["id"]

    res2 = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res2.status_code == 200
    attempt_id_2 = res2.json()["id"]

    # Must return the same active attempt
    assert attempt_id_1 == attempt_id_2


# ---------------------------------------------------------------------------
# 2. Server-Authoritative Timer & Clock Advancement
# ---------------------------------------------------------------------------

def test_remaining_time_advances_with_server_clock(client: TestClient, student_a_headers: dict, fully_generated_test: dict, controllable_clock):
    test_id = fully_generated_test["id"]
    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = res.json()["id"]
    assert res.json()["timing"]["remaining_seconds"] == 1800

    # Advance clock by 300 seconds (5 minutes)
    controllable_clock.advance(300)

    check_res = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers)
    assert check_res.status_code == 200
    timing = check_res.json()["timing"]
    assert timing["remaining_seconds"] == 1500
    assert timing["status"] == "in_progress"


# ---------------------------------------------------------------------------
# 3. Pause & Resume Flow
# ---------------------------------------------------------------------------

def test_pause_freezes_timer(client: TestClient, student_a_headers: dict, fully_generated_test: dict, controllable_clock):
    test_id = fully_generated_test["id"]
    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = res.json()["id"]

    # 100 seconds elapse
    controllable_clock.advance(100)

    # Pause attempt
    pause_res = client.post(f"/api/attempts/{attempt_id}/pause", headers=student_a_headers)
    assert pause_res.status_code == 200
    assert pause_res.json()["status"] == "paused"
    assert pause_res.json()["timing"]["remaining_seconds"] == 1700

    # While paused, advance clock by 500 seconds
    controllable_clock.advance(500)

    # Check that remaining seconds has NOT decreased
    check_res = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers)
    assert check_res.status_code == 200
    assert check_res.json()["status"] == "paused"
    assert check_res.json()["timing"]["remaining_seconds"] == 1700


def test_resume_preserves_timer_and_records_pause_duration(client: TestClient, student_a_headers: dict, fully_generated_test: dict, controllable_clock):
    test_id = fully_generated_test["id"]
    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = res.json()["id"]

    # 100 seconds elapse -> remaining = 1700
    controllable_clock.advance(100)
    client.post(f"/api/attempts/{attempt_id}/pause", headers=student_a_headers)

    # Paused for 400 seconds
    controllable_clock.advance(400)

    # Resume
    resume_res = client.post(f"/api/attempts/{attempt_id}/resume", headers=student_a_headers)
    assert resume_res.status_code == 200
    data = resume_res.json()
    assert data["status"] == "in_progress"
    assert data["timing"]["accumulated_paused_seconds"] == 400
    assert data["timing"]["remaining_seconds"] == 1700

    # 50 more seconds elapse in active exam
    controllable_clock.advance(50)
    check_res = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers)
    assert check_res.json()["timing"]["remaining_seconds"] == 1650


# ---------------------------------------------------------------------------
# 4. Answer Persistence & Types
# ---------------------------------------------------------------------------

def test_save_and_update_answer(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    q1 = start_res.json()["questions"][0]
    q1_id = q1["id"]

    # Save MCQ answer
    save_res = client.put(
        f"/api/attempts/{attempt_id}/answers/{q1_id}",
        json={"answer_text": "Deterministic execution model"},
        headers=student_a_headers
    )
    assert save_res.status_code == 200
    assert save_res.json()["question_id"] == q1_id
    assert save_res.json()["answer_text"] == "Deterministic execution model"

    # Verify attempt reflects answered_count == 1
    detail_res = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers)
    assert detail_res.json()["answered_count"] == 1
    assert detail_res.json()["answers"][str(q1_id)] == "Deterministic execution model"

    # Update answer (student changes choice)
    update_res = client.put(
        f"/api/attempts/{attempt_id}/answers/{q1_id}",
        json={"answer_text": "Updated choice B"},
        headers=student_a_headers
    )
    assert update_res.status_code == 200
    assert update_res.json()["answer_text"] == "Updated choice B"

    # Verify answer count remains 1 and text is updated
    detail_res2 = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers)
    assert detail_res2.json()["answered_count"] == 1
    assert detail_res2.json()["answers"][str(q1_id)] == "Updated choice B"


def test_cannot_answer_other_test_question(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]

    res = client.put(
        f"/api/attempts/{attempt_id}/answers/999999",
        json={"answer_text": "Invalid question"},
        headers=student_a_headers
    )
    assert res.status_code == 400
    assert "does not belong" in res.json()["detail"]


def test_cannot_save_answer_while_paused(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    q1_id = start_res.json()["questions"][0]["id"]

    client.post(f"/api/attempts/{attempt_id}/pause", headers=student_a_headers)

    res = client.put(
        f"/api/attempts/{attempt_id}/answers/{q1_id}",
        json={"answer_text": "Option A"},
        headers=student_a_headers
    )
    assert res.status_code == 400
    assert "paused" in res.json()["detail"]


# ---------------------------------------------------------------------------
# 5. Timer Expiry & Auto-Submission
# ---------------------------------------------------------------------------

def test_timer_expiry_triggers_auto_submission(client: TestClient, student_a_headers: dict, fully_generated_test: dict, controllable_clock):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]

    # Advance clock past the 1800s time limit (e.g. 1850s)
    controllable_clock.advance(1850)

    # Next access should reconcile and auto-submit
    check_res = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers)
    assert check_res.status_code == 200
    data = check_res.json()
    assert data["status"] == "auto_submitted"
    assert data["timing"]["remaining_seconds"] == 0
    assert data["timing"]["submitted_at"] is not None


def test_cannot_save_answers_after_timer_expiry(client: TestClient, student_a_headers: dict, fully_generated_test: dict, controllable_clock):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    q1_id = start_res.json()["questions"][0]["id"]

    # Advance clock past time limit
    controllable_clock.advance(2000)

    # Attempt to save answer
    res = client.put(
        f"/api/attempts/{attempt_id}/answers/{q1_id}",
        json={"answer_text": "Late answer"},
        headers=student_a_headers
    )
    assert res.status_code == 400
    assert "expired" in res.json()["detail"].lower()


# ---------------------------------------------------------------------------
# 6. Manual Submission
# ---------------------------------------------------------------------------

def test_manual_submission_flow(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    questions = start_res.json()["questions"]

    # Answer 2 out of 6 questions
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[0]['id']}",
        json={"answer_text": "Answer 1"},
        headers=student_a_headers
    )
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[1]['id']}",
        json={"answer_text": "Answer 2"},
        headers=student_a_headers
    )

    # Submit manually
    sub_res = client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)
    assert sub_res.status_code == 200
    sub_data = sub_res.json()
    assert sub_data["status"] == "submitted"
    assert sub_data["total_questions"] == 6
    assert sub_data["answered_questions"] == 2
    assert sub_data["submitted_at"] is not None

    # Verify cannot save answers after submission
    res_after = client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[2]['id']}",
        json={"answer_text": "Post-submit answer"},
        headers=student_a_headers
    )
    assert res_after.status_code == 400

    # Verify cannot resume a submitted test
    resume_after = client.post(f"/api/attempts/{attempt_id}/resume", headers=student_a_headers)
    assert resume_after.status_code == 400

    # Verify cannot start another attempt for submitted test
    restart_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert restart_res.status_code == 400
    assert "already been submitted" in restart_res.json()["detail"]


# ---------------------------------------------------------------------------
# 7. Refresh / Reconnect & Stable Question Order
# ---------------------------------------------------------------------------

def test_refresh_reconnect_reconstructs_identical_state(client: TestClient, student_a_headers: dict, fully_generated_test: dict, controllable_clock):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    original_q_order = [q["id"] for q in start_res.json()["questions"]]

    # Save answer to question #2
    q2_id = original_q_order[1]
    client.put(
        f"/api/attempts/{attempt_id}/answers/{q2_id}",
        json={"answer_text": "Saved Response Q2"},
        headers=student_a_headers
    )

    controllable_clock.advance(120)

    # Simulate browser refresh / page reload
    refresh_res = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers)
    assert refresh_res.status_code == 200
    refreshed_data = refresh_res.json()

    # Stable question ordering must be strictly preserved
    refreshed_q_order = [q["id"] for q in refreshed_data["questions"]]
    assert refreshed_q_order == original_q_order

    # Slot index sequential 1..N
    assert [q["slot_index"] for q in refreshed_data["questions"]] == [1, 2, 3, 4, 5, 6]

    # Saved answers preserved
    assert refreshed_data["answers"][str(q2_id)] == "Saved Response Q2"
    assert refreshed_data["answered_count"] == 1
    assert refreshed_data["timing"]["remaining_seconds"] == 1800 - 120


# ---------------------------------------------------------------------------
# 8. Student Isolation & Ownership Security
# ---------------------------------------------------------------------------

def test_student_b_cannot_access_or_modify_student_a_attempt(client: TestClient, student_a_headers: dict, student_b_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    q1_id = start_res.json()["questions"][0]["id"]

    # Student B cannot get attempt
    assert client.get(f"/api/attempts/{attempt_id}", headers=student_b_headers).status_code == 403

    # Student B cannot pause attempt
    assert client.post(f"/api/attempts/{attempt_id}/pause", headers=student_b_headers).status_code == 403

    # Student B cannot resume attempt
    assert client.post(f"/api/attempts/{attempt_id}/resume", headers=student_b_headers).status_code == 403

    # Student B cannot save answer
    assert client.put(
        f"/api/attempts/{attempt_id}/answers/{q1_id}",
        json={"answer_text": "Hacked"},
        headers=student_b_headers
    ).status_code == 403

    # Student B cannot submit attempt
    assert client.post(f"/api/attempts/{attempt_id}/submit", headers=student_b_headers).status_code == 403


# ---------------------------------------------------------------------------
# 9. CRITICAL SECURITY TEST: No Correct Answers in Exam Payload
# ---------------------------------------------------------------------------

def test_exam_payload_contains_no_sensitive_answer_data(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    """
    CRITICAL SECURITY INVARIANT:
    The response sent to the active exam frontend MUST NOT leak correct_answer,
    reference_answer, explanation, solution_steps, or rubric.
    """
    test_id = fully_generated_test["id"]
    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res.status_code == 200
    data = res.json()

    forbidden_fields = {
        "correct_answer",
        "reference_answer",
        "explanation",
        "solution_steps",
        "solution_steps_json",
        "rubric",
        "rubric_json",
        "numerical_data_json",
        "validation_status",
        "generation_attempt"
    }

    for question in data["questions"]:
        for field in forbidden_fields:
            assert field not in question, f"Security violation: '{field}' leaked in exam payload!"
            assert field not in str(question.keys()), f"Field '{field}' key present in question dict!"

        # MCQ options must exist as list of strings, but no correct flag
        if question["question_type"] == "mcq":
            assert isinstance(question["options"], list)
            assert len(question["options"]) == 4


# ---------------------------------------------------------------------------
# 10. Database Cascade & Orphan Safety
# ---------------------------------------------------------------------------

def test_attempted_test_deletion_archives_and_preserves_history(session: Session, client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    q1_id = start_res.json()["questions"][0]["id"]

    # Save an answer
    client.put(
        f"/api/attempts/{attempt_id}/answers/{q1_id}",
        json={"answer_text": "Sample answer"},
        headers=student_a_headers
    )

    # Delete test with historical attempt
    del_res = client.delete(f"/api/tests/{test_id}", headers=student_a_headers)
    assert del_res.status_code == 200
    assert del_res.json()["archived"] is True

    # Verify test is archived, and attempts and answers are NOT destroyed
    archived_test = session.get(Test, test_id)
    assert archived_test is not None
    assert archived_test.is_archived is True

    preserved_attempt = session.get(ExamAttempt, attempt_id)
    assert preserved_attempt is not None

    preserved_answers = session.exec(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt_id)).all()
    assert len(preserved_answers) == 1


# ---------------------------------------------------------------------------
# 11. Answer Types & Additional Edge Cases
# ---------------------------------------------------------------------------

def test_short_and_long_and_numerical_answers_persistence(session: Session, client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    questions = start_res.json()["questions"]

    # Locate a short answer question (slots 5 or 6)
    short_q = next(q for q in questions if q["question_type"] == "short_answer")
    short_text = "Pipelining increases instruction throughput by overlapping execution stages."
    res_short = client.put(
        f"/api/attempts/{attempt_id}/answers/{short_q['id']}",
        json={"answer_text": short_text},
        headers=student_a_headers
    )
    assert res_short.status_code == 200
    assert res_short.json()["answer_text"] == short_text

    # Verify reflected in detail
    detail = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers).json()
    assert detail["answers"][str(short_q["id"])] == short_text


def test_empty_or_whitespace_answer_handling(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    q1_id = start_res.json()["questions"][0]["id"]

    # Save whitespace only
    client.put(
        f"/api/attempts/{attempt_id}/answers/{q1_id}",
        json={"answer_text": "   "},
        headers=student_a_headers
    )

    detail = client.get(f"/api/attempts/{attempt_id}", headers=student_a_headers).json()
    # Whitespace does not count towards answered_count
    assert detail["answered_count"] == 0


def test_pause_and_resume_idempotency(client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]

    # Pause
    p1 = client.post(f"/api/attempts/{attempt_id}/pause", headers=student_a_headers)
    assert p1.status_code == 200
    assert p1.json()["status"] == "paused"

    # Pause again (idempotent)
    p2 = client.post(f"/api/attempts/{attempt_id}/pause", headers=student_a_headers)
    assert p2.status_code == 200
    assert p2.json()["status"] == "paused"

    # Resume
    r1 = client.post(f"/api/attempts/{attempt_id}/resume", headers=student_a_headers)
    assert r1.status_code == 200
    assert r1.json()["status"] == "in_progress"

    # Resume again (idempotent)
    r2 = client.post(f"/api/attempts/{attempt_id}/resume", headers=student_a_headers)
    assert r2.status_code == 200
    assert r2.json()["status"] == "in_progress"


def test_duplicate_answer_puts_update_same_record(session: Session, client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    q1_id = start_res.json()["questions"][0]["id"]

    # Send 3 puts for the same question
    for i in range(1, 4):
        client.put(
            f"/api/attempts/{attempt_id}/answers/{q1_id}",
            json={"answer_text": f"Choice {i}"},
            headers=student_a_headers
        )

    # Check database rows for this attempt + question
    answers = session.exec(
        select(AttemptAnswer).where(
            AttemptAnswer.attempt_id == attempt_id,
            AttemptAnswer.question_id == q1_id
        )
    ).all()
    assert len(answers) == 1
    assert answers[0].answer_text == "Choice 3"


def test_start_attempt_readiness_tampered_marks_rejected(session: Session, client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    # Tamper with a question marks
    q = session.exec(select(Question).where(Question.test_id == test_id)).first()
    q.marks += 5
    session.add(q)
    session.commit()

    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res.status_code == 400
    assert "marks" in res.json()["detail"].lower()


def test_start_attempt_readiness_tampered_count_rejected(session: Session, client: TestClient, student_a_headers: dict, fully_generated_test: dict):
    test_id = fully_generated_test["id"]
    # Delete one question
    q = session.exec(select(Question).where(Question.test_id == test_id)).first()
    session.delete(q)
    session.commit()

    res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert res.status_code == 400
    assert "requires" in res.json()["detail"].lower()

