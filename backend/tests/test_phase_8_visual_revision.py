import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.progress import StudentActivity
from app.models.subject import Subject, Topic, Unit
from app.models.visual_revision import VisualRevision
from app.schemas.visual_revision import (
    ComparisonTableBlock,
    DiagramEdge,
    DiagramNode,
    FlowchartBlock,
    FormulaBlock,
    VisualRevisionContent,
    VisualRevisionPage,
)
from app.services.llm_client import LLMClient, set_llm_client, reset_llm_client
from app.services.visual_revision_fixtures import build_fixture_for_format
from app.services.visual_revision_renderer import sanitize_filename
from app.services.visual_revision_validator import validate_visual_revision_content


def _register_and_auth(client: TestClient, email: str, full_name: str = "Phase8 Student") -> tuple[dict, int]:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": full_name, "password": "Password123!"},
    )
    assert reg.status_code in (200, 201), reg.text
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}, reg.json()["student"]["id"]


def test_validator_rejects_malicious_script_invalid_diagram_table_and_latex():
    # 1. Malicious script
    bad_script = VisualRevisionContent(
        title="Test <script>alert(1)</script>",
        visual_format="quick_infographic",
        learning_objective="Test safety",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="P1",
                blocks=[FormulaBlock(id="b1", title="F", expression=r"\frac{a}{b}")],
            )
        ],
    )
    st, rep = validate_visual_revision_content(bad_script)
    assert st == "invalid"
    assert rep["checks"]["security_safe"] is False

    # 2. Invalid diagram edge
    bad_diag = VisualRevisionContent(
        title="Bad Diagram",
        visual_format="flowchart",
        learning_objective="Test diagram check",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="P1",
                blocks=[
                    FlowchartBlock(
                        id="fc1",
                        title="Flow",
                        nodes=[DiagramNode(id="n1", label="A"), DiagramNode(id="n2", label="B")],
                        edges=[DiagramEdge(source="n1", target="missing_node")],
                    )
                ],
            )
        ],
    )
    st2, rep2 = validate_visual_revision_content(bad_diag)
    assert st2 == "invalid"
    assert rep2["checks"]["diagrams_valid"] is False

    # 3. Mismatched table columns
    bad_tbl = VisualRevisionContent(
        title="Bad Table",
        visual_format="comparison_sheet",
        learning_objective="Test table check",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="P1",
                blocks=[
                    ComparisonTableBlock(
                        id="t1",
                        title="Cmp",
                        headers=["Col1", "Col2"],
                        rows=[["OnlyOneCell"]],
                    )
                ],
            )
        ],
    )
    st3, rep3 = validate_visual_revision_content(bad_tbl)
    assert st3 == "invalid"
    assert rep3["checks"]["tables_valid"] is False

    # 4. Unbalanced LaTeX braces
    bad_math = VisualRevisionContent(
        title="Bad Math",
        visual_format="formula_sheet",
        learning_objective="Test math check",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="P1",
                blocks=[FormulaBlock(id="f1", title="Broken", expression=r"\frac{a}{b")],
            )
        ],
    )
    st4, rep4 = validate_visual_revision_content(bad_math)
    assert st4 == "invalid"
    assert rep4["checks"]["math_syntax_valid"] is False


def test_all_8_offline_fixtures_validate_cleanly():
    formats = [
        "quick_infographic",
        "handwritten_sheet",
        "mind_map",
        "flowchart",
        "formula_sheet",
        "comparison_sheet",
        "solved_example",
        "exam_ready_sheet",
    ]
    for fmt in formats:
        content = build_fixture_for_format(fmt, "standard", "DAA Test")
        st, rep = validate_visual_revision_content(content)
        assert st in ("valid", "valid_with_warnings"), f"{fmt} failed: {rep}"


def test_safe_filename_generation():
    assert sanitize_filename("../../../etc/passwd!!") == "etc_passwd"
    assert sanitize_filename("Master Theorem: O(n log n)") == "Master_Theorem_O_n_log_n"


def test_export_failure_recovery_preserves_saved_resource(client: TestClient, session: Session, monkeypatch):
    headers, student_id = _register_and_auth(client, "expfail@test.edu")
    subj = client.post("/api/subjects", json={"name": "DAA"}, headers=headers).json()
    unit = client.post(f"/api/subjects/{subj['id']}/units", json={"title": "U1"}, headers=headers).json()
    topic = client.post(f"/api/units/{unit['id']}/topics", json={"title": "Knapsack"}, headers=headers).json()

    gen = client.post(
        "/api/visual-revisions/generate",
        json={"subject_id": subj["id"], "scope_type": "topic", "topic_ids": [topic["id"]], "visual_format": "formula_sheet"},
        headers=headers,
    )
    assert gen.status_code == 200
    vr_id = gen.json()["id"]

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated headless browser crash")

    monkeypatch.setattr("app.services.visual_revision_service.export_html_with_playwright", _boom)
    exp = client.get(f"/api/visual-revisions/{vr_id}/export?format=pdf", headers=headers)
    assert exp.status_code == 500
    assert "without modifying saved sheet" in exp.json()["detail"]

    # Saved resource must still be intact
    still_there = client.get(f"/api/visual-revisions/{vr_id}", headers=headers)
    assert still_there.status_code == 200
    assert still_there.json()["id"] == vr_id


def test_task_x_20_step_e2e_visual_revision_journey(client: TestClient, session: Session):
    """Task X 20-step offline E2E visual revision journey including PNG/PDF export & offline AI-disabled test."""
    # 1-2. Student A & Student B
    headers_a, id_a = _register_and_auth(client, "vis_a@test.edu", "Visual Student A")
    headers_b, _ = _register_and_auth(client, "vis_b@test.edu", "Visual Student B")

    subj = client.post("/api/subjects", json={"name": "Design and Analysis of Algorithms"}, headers=headers_a).json()
    unit = client.post(f"/api/subjects/{subj['id']}/units", json={"title": "Dynamic Programming"}, headers=headers_a).json()
    topic = client.post(f"/api/units/{unit['id']}/topics", json={"title": "0/1 Knapsack"}, headers=headers_a).json()

    # 3-5. Generate & validate structured visual revision
    gen = client.post(
        "/api/visual-revisions/generate",
        json={
            "subject_id": subj["id"],
            "scope_type": "topic",
            "topic_ids": [topic["id"]],
            "visual_format": "solved_example",
            "detail_level": "standard",
            "theme": "academic_infographic",
            "page_size": "a4_portrait",
        },
        headers=headers_a,
    )
    assert gen.status_code == 200, gen.text
    vr = gen.json()
    vr_id = vr["id"]
    assert vr["validation_status"] in ("valid", "valid_with_warnings")
    assert vr["is_edited"] is False

    # 6-8. Switch theme without AI calls
    class _ForbiddenLLM(LLMClient):
        async def generate_text(self, *args, **kwargs):
            raise AssertionError("LLM must NOT be called during theme switch, edit, or export!")
        async def generate_structured(self, *args, **kwargs):
            raise AssertionError("LLM must NOT be called during theme switch, edit, or export!")

    set_llm_client(_ForbiddenLLM())
    try:
        themed = client.put(
            f"/api/visual-revisions/{vr_id}",
            json={"theme": "notebook_handwritten"},
            headers=headers_a,
        )
        assert themed.status_code == 200
        assert themed.json()["theme"] == "notebook_handwritten"

        # 9-10. Edit title & content and save
        edited_content = themed.json()["content"]
        edited_content["title"] = "Edited 0/1 Knapsack Sheet"
        saved = client.put(
            f"/api/visual-revisions/{vr_id}",
            json={"title": "Edited 0/1 Knapsack Sheet", "content": edited_content},
            headers=headers_a,
        )
        assert saved.status_code == 200
        assert saved.json()["is_edited"] is True
        assert saved.json()["original_content"]["title"] != "Edited 0/1 Knapsack Sheet"

        # 11-12. Reopen saved sheet
        reopened = client.get(f"/api/visual-revisions/{vr_id}", headers=headers_a)
        assert reopened.status_code == 200
        assert reopened.json()["title"] == "Edited 0/1 Knapsack Sheet"

        # 13-15. Export PNG and PDF and verify magic bytes
        png_res = client.get(f"/api/visual-revisions/{vr_id}/export?format=png", headers=headers_a)
        assert png_res.status_code == 200
        assert png_res.content[:4] == b"\x89PNG"
        assert len(png_res.content) > 5000

        pdf_res = client.get(f"/api/visual-revisions/{vr_id}/export?format=pdf", headers=headers_a)
        assert pdf_res.status_code == 200
        assert pdf_res.content[:4] == b"%PDF"
        assert len(pdf_res.content) > 5000

        # 16-17. Verify dashboard activity recorded & mastery NOT fabricated
        dash = client.get("/api/dashboard/overview", headers=headers_a).json()
        assert dash["has_any_assessments"] is False
        assert dash["overall_assessment_percentage"] is None
        assert any(a["activity_type"] == "visual_revision_generated" for a in dash["recent_activity"])

        # 18. Cross-student access rejected
        assert client.get(f"/api/visual-revisions/{vr_id}", headers=headers_b).status_code == 403
        assert client.get(f"/api/visual-revisions/{vr_id}/export?format=pdf", headers=headers_b).status_code == 403

        # 19-20. Duplicate & delete cascade check
        dup = client.post(f"/api/visual-revisions/{vr_id}/duplicate", headers=headers_a)
        assert dup.status_code == 201 or dup.status_code == 200
        del_subj = client.delete(f"/api/subjects/{subj['id']}", headers=headers_a)
        assert del_subj.status_code == 200
        remaining = session.exec(select(VisualRevision).where(VisualRevision.student_id == id_a)).all()
        assert len(remaining) == 0
    finally:
        reset_llm_client()
