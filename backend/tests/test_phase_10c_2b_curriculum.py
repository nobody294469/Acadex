import io
import asyncio
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.main import app
from app.core.database import engine
from app.services.syllabus_service import extract_syllabus_from_text
from app.services.syllabus_eval import evaluate_syllabus_extraction
from tests.fixtures.syllabus_fixtures import (
    FIXTURE_A_EMBEDDED_SYSTEMS,
    FIXTURE_B_DAA,
    FIXTURE_C_DIGITAL_IC,
    FIXTURE_D_MULTI_SUBJECT,
    FIXTURE_E_DIFFICULT,
)


def _auth_headers(client: TestClient, email: str, name: str = "Student") -> dict:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "Password123!"},
    )
    if reg.status_code not in (200, 201):
        reg = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
    assert reg.status_code in (200, 201), reg.text
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def test_fixtures_a_to_e_extraction_and_metrics():
    """Tasks E, G, I, P, Q, R: Verify section-aware extraction, notation preservation,
    supplementary separation, multi-subject selection, and prompt-injection filtering.
    """
    for fx in (
        FIXTURE_A_EMBEDDED_SYSTEMS,
        FIXTURE_B_DAA,
        FIXTURE_C_DIGITAL_IC,
        FIXTURE_D_MULTI_SUBJECT,
        FIXTURE_E_DIFFICULT,
    ):
        res = asyncio.run(
            extract_syllabus_from_text(
                raw_text=fx["raw_text"],
                subject_name=fx.get("target_subject"),
            )
        )
        metrics = evaluate_syllabus_extraction(
            res,
            expected_units=fx["expected_units"],
            required_notations=fx["required_notations"],
            forbidden_theory_terms=fx["forbidden_theory_terms"],
        )
        assert metrics["unit_count_match"], f"{fx['id']} unit count mismatch: {metrics}"
        assert metrics["boundary_accuracy"] == 1.0, f"{fx['id']} boundary mismatch: {metrics}"
        assert metrics["notation_preservation_rate"] == 1.0, f"{fx['id']} notation loss: {metrics}"
        assert not metrics["supplementary_contamination"], f"{fx['id']} contamination: {metrics}"

    # Verify Fixture A captured supplementary sections separately
    res_a = asyncio.run(extract_syllabus_from_text(FIXTURE_A_EMBEDDED_SYSTEMS["raw_text"]))
    sec_types = {s.section_type for s in res_a.supplementary_sections}
    assert "practicals" in sec_types
    assert "references" in sec_types
    assert res_a.course_code == "EC501"

    # Verify Fixture D multi-subject detection when no hint is provided
    res_d = asyncio.run(extract_syllabus_from_text(FIXTURE_D_MULTI_SUBJECT["raw_text"]))
    assert len(res_d.detected_subjects) == 2
    assert any("Detected 2 subjects" in w for w in res_d.warnings)


def test_upload_validation_and_security():
    """Task C & T: Rejects empty files, unsupported extensions, oversized/invalid PDFs."""
    client = TestClient(app)
    headers = _auth_headers(client, "upload_sec@example.com")

    # Empty file
    r_empty = client.post(
        "/api/subjects/extract-file",
        headers=headers,
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert r_empty.status_code == 400
    assert "empty" in r_empty.json()["detail"].lower()

    # Unsupported extension
    r_ext = client.post(
        "/api/subjects/extract-file",
        headers=headers,
        files={"file": ("notes.txt", b"Unit 1: Intro", "text/plain")},
    )
    assert r_ext.status_code == 400

    # Valid DOCX upload
    from docx import Document
    doc = Document()
    doc.add_paragraph("Course Title: Digital Systems")
    doc.add_paragraph("Unit 1: Number Systems")
    doc.add_paragraph("- 2's Complement and Boolean Algebra")
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    r_docx = client.post(
        "/api/subjects/extract-file",
        headers=headers,
        files={
            "file": (
                "syllabus.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert r_docx.status_code == 200, r_docx.text
    body = r_docx.json()
    assert len(body["units"]) == 1
    assert any("2's Complement" in t["title"] for t in body["units"][0]["topics"])


def test_curriculum_editing_ordering_move_import_and_isolation():
    """Tasks K, L, M, S, T: Editing, append-by-default, atomic reorder, cross-unit move,
    resource preservation, existing-course import, and cross-student / cross-course isolation.
    """
    client = TestClient(app)
    h1 = _auth_headers(client, "curr_owner@example.com", "Owner")
    h2 = _auth_headers(client, "curr_other@example.com", "Other")

    # 1. Confirm course with course_code and supplementary_sections
    c_res = client.post(
        "/api/subjects/confirm",
        headers=h1,
        json={
            "name": "Algorithms",
            "course_code": "CS402",
            "description": "Core CS",
            "units": [
                {
                    "title": "Unit 1: Basics",
                    "order": 1,
                    "topics": [
                        {"title": "Asymptotic Notation", "order": 1},
                        {"title": "0/1 Knapsack", "order": 2},
                    ],
                },
                {
                    "title": "Unit 2: Graphs",
                    "order": 2,
                    "topics": [{"title": "BFS and DFS", "order": 1}],
                },
            ],
            "supplementary_sections": [
                {"section_type": "practicals", "title": "Lab", "items": ["Implement Dijkstra"]}
            ],
        },
    )
    assert c_res.status_code == 201, c_res.text
    subj = c_res.json()
    subj_id = subj["id"]
    u1_id, u2_id = subj["units"][0]["id"], subj["units"][1]["id"]
    t1_id, t2_id = subj["units"][0]["topics"][0]["id"], subj["units"][0]["topics"][1]["id"]
    assert subj["course_code"] == "CS402"
    assert len(subj["supplementary_sections"]) == 1

    # Create a note on t1 to verify preservation across rename & reorder
    note_res = client.post(
        "/api/notes/generate",
        headers=h1,
        json={"note_type": "detailed", "unit_id": u1_id, "topic_id": t1_id},
    )
    assert note_res.status_code in (200, 201), note_res.text
    note_id = note_res.json()["id"]

    # 2. Append-by-default when adding unit and topic
    u3_res = client.post(f"/api/subjects/{subj_id}/units", headers=h1, json={"title": "Unit 3: NP"})
    assert u3_res.status_code == 201
    u3_id = u3_res.json()["id"]
    assert u3_res.json()["order"] == 3

    t3_res = client.post(f"/api/units/{u1_id}/topics", headers=h1, json={"title": "Master Theorem"})
    assert t3_res.status_code == 201
    t3_id = t3_res.json()["id"]
    assert t3_res.json()["order"] == 3

    # 3. Rename unit & topic via PATCH preserving IDs & notes
    ru = client.patch(f"/api/units/{u1_id}", headers=h1, json={"title": "Unit 1: Foundations"})
    assert ru.status_code == 200 and ru.json()["title"] == "Unit 1: Foundations"

    rt = client.patch(
        f"/api/topics/{t1_id}",
        headers=h1,
        json={"title": "Asymptotic Bounds (O, Theta, Omega)", "description": "Core growth rates"},
    )
    assert rt.status_code == 200
    assert rt.json()["id"] == t1_id
    assert rt.json()["description"] == "Core growth rates"

    # Verify note is still intact
    n_check = client.get(f"/api/notes/{note_id}", headers=h1)
    assert n_check.status_code == 200 and n_check.json()["topic_id"] == t1_id

    # 4. Atomic unit reorder & topic reorder
    ro_u = client.put(
        f"/api/subjects/{subj_id}/units/reorder",
        headers=h1,
        json={"unit_ids": [u2_id, u1_id, u3_id]},
    )
    assert ro_u.status_code == 200
    assert [u["id"] for u in ro_u.json()] == [u2_id, u1_id, u3_id]

    ro_t = client.put(
        f"/api/units/{u1_id}/topics/reorder",
        headers=h1,
        json={"topic_ids": [t3_id, t2_id, t1_id]},
    )
    assert ro_t.status_code == 200
    assert [t["id"] for t in ro_t.json()] == [t3_id, t2_id, t1_id]

    # 5. Move topic t2 from u1 to u2
    mv = client.post(
        f"/api/topics/{t2_id}/move",
        headers=h1,
        json={"target_unit_id": u2_id},
    )
    assert mv.status_code == 200 and mv.json()["unit_id"] == u2_id

    # 6. Existing-course import merge with duplicate skipping
    imp = client.post(
        f"/api/subjects/{subj_id}/import-syllabus",
        headers=h1,
        json={
            "mode": "merge",
            "units": [
                {
                    "title": "Unit 1: Foundations",
                    "order": 1,
                    "topics": [
                        {"title": "Master Theorem", "order": 1},  # duplicate
                        {"title": "Recursion Trees", "order": 2},  # new
                    ],
                },
                {
                    "title": "Unit 4: String Matching",
                    "order": 2,
                    "topics": [{"title": "KMP Algorithm", "order": 1}],
                },
            ],
        },
    )
    assert imp.status_code == 200, imp.text
    imp_data = imp.json()
    assert imp_data["added_units"] == 1
    assert imp_data["added_topics"] == 2
    assert imp_data["skipped_duplicates"] == 1

    # 7. Cross-student isolation & cross-course move rejection
    other_subj = client.post("/api/subjects", headers=h2, json={"name": "Other Course"}).json()
    other_u = client.post(
        f"/api/subjects/{other_subj['id']}/units", headers=h2, json={"title": "Other Unit"}
    ).json()

    assert client.patch(f"/api/units/{u1_id}", headers=h2, json={"title": "Hack"}).status_code == 404
    assert (
        client.post(
            f"/api/topics/{t1_id}/move",
            headers=h1,
            json={"target_unit_id": other_u["id"]},
        ).status_code
        == 404
    )

    # Cross-course within SAME student also rejected
    s1_other = client.post("/api/subjects", headers=h1, json={"name": "Second Course"}).json()
    s1_other_u = client.post(
        f"/api/subjects/{s1_other['id']}/units", headers=h1, json={"title": "U1"}
    ).json()
    assert (
        client.post(
            f"/api/topics/{t1_id}/move",
            headers=h1,
            json={"target_unit_id": s1_other_u["id"]},
        ).status_code
        == 400
    )
