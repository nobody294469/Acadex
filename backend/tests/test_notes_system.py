import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.note import Note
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
    token = get_token_for(client, "notes_student@college.edu", "Notes Student")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_hierarchy(client: TestClient, auth_headers: dict):
    # Subject -> Unit -> Topic
    sub_res = client.post(
        "/api/subjects",
        json={"name": "Database Management Systems", "description": "CS401"},
        headers=auth_headers
    )
    assert sub_res.status_code == 201
    subject_id = sub_res.json()["id"]

    unit_res = client.post(
        f"/api/subjects/{subject_id}/units",
        json={"title": "Unit 2: Relational Algebra & Normalization", "order": 1},
        headers=auth_headers
    )
    assert unit_res.status_code == 201
    unit_id = unit_res.json()["id"]

    topic_res = client.post(
        f"/api/units/{unit_id}/topics",
        json={"title": "Third Normal Form and BCNF", "order": 1},
        headers=auth_headers
    )
    assert topic_res.status_code == 201
    topic_id = topic_res.json()["id"]

    return {
        "subject_id": subject_id,
        "unit_id": unit_id,
        "topic_id": topic_id,
        "topic_title": "Third Normal Form and BCNF"
    }


def test_generate_all_note_types(client: TestClient, auth_headers: dict, test_hierarchy: dict):
    unit_id = test_hierarchy["unit_id"]
    topic_id = test_hierarchy["topic_id"]

    all_note_types = [
        "detailed",
        "short",
        "exam_oriented",
        "qa",
        "definitions",
        "formula_sheet",
        "last_minute",
        "custom"
    ]

    for ntype in all_note_types:
        custom_instr = "Focus on functional dependency anomalies" if ntype == "custom" else None
        res = client.post(
            "/api/notes/generate",
            json={
                "note_type": ntype,
                "unit_id": unit_id,
                "topic_id": topic_id,
                "custom_instruction": custom_instr,
                "force_regenerate": False
            },
            headers=auth_headers
        )
        assert res.status_code == 200, f"Failed for note_type {ntype}: {res.text}"
        data = res.json()
        assert data["note_type"] == ntype
        assert data["unit_id"] == unit_id
        assert data["topic_id"] == topic_id
        assert data["is_edited"] is False

        content = data["content"]
        assert len(content["title"]) > 0
        assert len(content["summary"]) > 0

        # Type-specific assertions
        if ntype in ("qa", "exam_oriented"):
            assert len(content["qa_pairs"]) > 0
            assert content["qa_pairs"][0]["marks_weight"] is not None
        elif ntype == "definitions":
            assert len(content["definitions"]) > 0
            assert content["definitions"][0]["term"] is not None
        elif ntype == "formula_sheet":
            assert len(content["formulas"]) > 0
            assert content["formulas"][0]["formula"] is not None
            assert len(content["formulas"][0]["variable_definitions"]) > 0
        elif ntype == "last_minute":
            assert len(content["key_takeaways"]) > 0


def test_notes_idempotence_and_force_regenerate(client: TestClient, auth_headers: dict, test_hierarchy: dict):
    unit_id = test_hierarchy["unit_id"]
    topic_id = test_hierarchy["topic_id"]

    # Initial generation
    res1 = client.post(
        "/api/notes/generate",
        json={"note_type": "short", "unit_id": unit_id, "topic_id": topic_id, "force_regenerate": False},
        headers=auth_headers
    )
    assert res1.status_code == 200
    note_id_1 = res1.json()["id"]

    # Second call without force_regenerate returns existing note
    res2 = client.post(
        "/api/notes/generate",
        json={"note_type": "short", "unit_id": unit_id, "topic_id": topic_id, "force_regenerate": False},
        headers=auth_headers
    )
    assert res2.status_code == 200
    assert res2.json()["id"] == note_id_1

    # Third call with force_regenerate updates/regenerates the note cleanly
    res3 = client.post(
        "/api/notes/generate",
        json={"note_type": "short", "unit_id": unit_id, "topic_id": topic_id, "force_regenerate": True},
        headers=auth_headers
    )
    assert res3.status_code == 200
    assert res3.json()["id"] == note_id_1  # Replaces existing note record


def test_edit_and_save_note(client: TestClient, auth_headers: dict, test_hierarchy: dict):
    unit_id = test_hierarchy["unit_id"]
    topic_id = test_hierarchy["topic_id"]

    gen_res = client.post(
        "/api/notes/generate",
        json={"note_type": "detailed", "unit_id": unit_id, "topic_id": topic_id},
        headers=auth_headers
    )
    assert gen_res.status_code == 200
    note = gen_res.json()
    note_id = note["id"]
    assert note["is_edited"] is False

    # Student modifies the content
    modified_content = note["content"]
    modified_content["title"] = "My Custom Edited Title on 3NF and BCNF"
    modified_content["sections"][0]["content"] += "\n[Student's personal study annotation added here]"

    update_res = client.put(
        f"/api/notes/{note_id}",
        json={"title": "My Custom Edited Title on 3NF and BCNF", "content": modified_content},
        headers=auth_headers
    )
    assert update_res.status_code == 200
    updated_data = update_res.json()
    assert updated_data["is_edited"] is True
    assert updated_data["title"] == "My Custom Edited Title on 3NF and BCNF"
    assert "[Student's personal study annotation added here]" in updated_data["content"]["sections"][0]["content"]

    # Verify retrieval preserves the edits
    get_res = client.get(f"/api/notes/{note_id}", headers=auth_headers)
    assert get_res.status_code == 200
    assert get_res.json()["is_edited"] is True
    assert get_res.json()["title"] == "My Custom Edited Title on 3NF and BCNF"


def test_list_and_filter_notes(client: TestClient, auth_headers: dict, test_hierarchy: dict):
    subject_id = test_hierarchy["subject_id"]
    unit_id = test_hierarchy["unit_id"]
    topic_id = test_hierarchy["topic_id"]

    # Generate 2 notes
    client.post(
        "/api/notes/generate",
        json={"note_type": "short", "unit_id": unit_id, "topic_id": topic_id},
        headers=auth_headers
    )
    client.post(
        "/api/notes/generate",
        json={"note_type": "formula_sheet", "unit_id": unit_id, "topic_id": topic_id},
        headers=auth_headers
    )

    # List all notes for subject
    list_res = client.get(f"/api/notes/subject/{subject_id}", headers=auth_headers)
    assert list_res.status_code == 200
    notes = list_res.json()
    assert len(notes) >= 2

    # Filter by note_type
    filter_res = client.get(f"/api/notes/subject/{subject_id}?note_type=formula_sheet", headers=auth_headers)
    assert filter_res.status_code == 200
    filtered = filter_res.json()
    assert all(n["note_type"] == "formula_sheet" for n in filtered)


def test_student_isolation_in_notes(client: TestClient, auth_headers: dict, test_hierarchy: dict):
    token2 = get_token_for(client, "intruder_student@college.edu", "Intruder Student")
    headers2 = {"Authorization": f"Bearer {token2}"}

    unit_id = test_hierarchy["unit_id"]
    topic_id = test_hierarchy["topic_id"]

    # Generate note as student 1
    gen_res = client.post(
        "/api/notes/generate",
        json={"note_type": "short", "unit_id": unit_id, "topic_id": topic_id},
        headers=auth_headers
    )
    note_id = gen_res.json()["id"]

    # Student 2 tries to access Student 1's note
    assert client.get(f"/api/notes/{note_id}", headers=headers2).status_code == 404
    assert client.put(f"/api/notes/{note_id}", json={"content": gen_res.json()["content"]}, headers=headers2).status_code == 404
    assert client.delete(f"/api/notes/{note_id}", headers=headers2).status_code == 404

    # Student 2 tries to generate note for Student 1's unit
    gen_intrude = client.post(
        "/api/notes/generate",
        json={"note_type": "short", "unit_id": unit_id, "topic_id": topic_id},
        headers=headers2
    )
    assert gen_intrude.status_code == 403


def test_cascade_delete_subject_removes_notes(client: TestClient, auth_headers: dict, test_hierarchy: dict):
    subject_id = test_hierarchy["subject_id"]
    unit_id = test_hierarchy["unit_id"]
    topic_id = test_hierarchy["topic_id"]

    gen_res = client.post(
        "/api/notes/generate",
        json={"note_type": "definitions", "unit_id": unit_id, "topic_id": topic_id},
        headers=auth_headers
    )
    note_id = gen_res.json()["id"]

    # Delete the subject
    del_sub = client.delete(f"/api/subjects/{subject_id}", headers=auth_headers)
    assert del_sub.status_code == 200

    # Note must no longer exist
    get_res = client.get(f"/api/notes/{note_id}", headers=auth_headers)
    assert get_res.status_code == 404


def test_simplified_notes_ux(client: TestClient, auth_headers: dict, test_hierarchy: dict):
    unit_id = test_hierarchy["unit_id"]
    topic_id = test_hierarchy["topic_id"]

    # 1. Detailed Notes (primary master note consolidation)
    res_det = client.post(
        "/api/notes/generate",
        json={
            "note_type": "detailed",
            "unit_id": unit_id,
            "topic_id": topic_id,
            "force_regenerate": True
        },
        headers=auth_headers
    )
    assert res_det.status_code == 200
    det_content = res_det.json()["content"]
    assert len(det_content["sections"]) > 0
    assert len(det_content["definitions"]) > 0
    assert len(det_content["formulas"]) > 0
    assert len(det_content["qa_pairs"]) > 0
    assert len(det_content["key_takeaways"]) > 0

    # 2. All 6 One-Click Custom Templates
    templates = [
        "Exam-Oriented: High-probability questions and proofs",
        "Q&A: Conceptual and numerical questions",
        "Important Definitions: Terminology and meanings",
        "Numericals & Formulas: Key equations with LaTeX notation",
        "Compare Concepts: Structural comparison",
        "Last-Minute Revision: High-yield recall sheet"
    ]

    for tmpl in templates:
        res_tmpl = client.post(
            "/api/notes/generate",
            json={
                "note_type": "custom",
                "unit_id": unit_id,
                "topic_id": topic_id,
                "custom_instruction": tmpl,
                "force_regenerate": False
            },
            headers=auth_headers
        )
        assert res_tmpl.status_code == 200, f"Failed for template {tmpl}: {res_tmpl.text}"
        data = res_tmpl.json()
        assert data["note_type"] == "custom"
        assert data["custom_instruction"] == tmpl

    # 3. Free-Text Custom Request
    custom_free = "Focus specifically on BCNF decomposition step-by-step algorithms"
    res_free = client.post(
        "/api/notes/generate",
        json={
            "note_type": "custom",
            "unit_id": unit_id,
            "topic_id": topic_id,
            "custom_instruction": custom_free,
            "force_regenerate": False
        },
        headers=auth_headers
    )
    assert res_free.status_code == 200
    free_data = res_free.json()
    assert free_data["custom_instruction"] == custom_free
    assert free_data["content"]["title"] is not None
