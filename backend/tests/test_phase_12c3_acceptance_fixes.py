import asyncio
from datetime import datetime, timezone
import json
import pytest
from fastapi import HTTPException
from sqlmodel import Session, select

from app.models.ai_usage import AIOperation, AIQuotaReservation
from app.models.pyq import PYQPaper
from app.models.student import Student
from app.models.study_guide import StudyGuide, StudyGuideSection
from app.models.subject import Subject, Topic, Unit
from app.schemas.study_guide import StudyGuideSectionContent
from app.schemas.syllabus import SyllabusExtractionResult
from app.services.ai.quota_manager import AIQuotaManager
from app.services.pyq_choice_parser import parse_deterministic_questions_from_pages
from app.services.pyq_service import PYQService
from app.services.study_guide_service import _validate_section_content
from app.services.subject_service import delete_subject
from app.services.syllabus_service import normalize_extraction_subtopics
from app.services.visual_revision_service import compute_visual_output_budget


def test_delete_subject_cascades_study_guide_sections_and_preserves_other_courses(session: Session):
    student = Student(full_name="Delete Tester", email="deltest@example.com", hashed_password="x")
    session.add(student)
    session.commit()
    session.refresh(student)

    s_del = Subject(student_id=student.id, name="Disposable DAA")
    s_keep = Subject(student_id=student.id, name="Preserved ESD")
    session.add(s_del)
    session.add(s_keep)
    session.commit()
    session.refresh(s_del)
    session.refresh(s_keep)

    u_del = Unit(subject_id=s_del.id, title="Unit 1", order=1)
    u_keep = Unit(subject_id=s_keep.id, title="Unit 1", order=1)
    session.add(u_del)
    session.add(u_keep)
    session.commit()
    session.refresh(u_del)
    session.refresh(u_keep)

    sg = StudyGuide(
        student_id=student.id,
        subject_id=s_del.id,
        material_type="learn_guide",
        scope_type="unit",
        title="Guide",
        status="completed",
        total_sections=1,
        completed_sections=1,
    )
    session.add(sg)
    session.commit()
    session.refresh(sg)

    sec = StudyGuideSection(
        guide_id=sg.id,
        unit_id=u_del.id,
        unit_title="Unit 1",
        section_order=1,
        title="Sec 1",
        topic_ids_json="[]",
        status="completed",
    )
    session.add(sec)
    op = AIOperation(
        operation_id="op-del-test",
        student_id=student.id,
        subject_id=s_del.id,
        task_category="detailed_explanation",
        execution_mode="mock",
        status="completed",
    )
    session.add(op)
    session.commit()

    assert delete_subject(session, s_del.id, student.id) is True
    assert session.get(Subject, s_del.id) is None
    assert session.get(StudyGuide, sg.id) is None
    assert session.get(StudyGuideSection, sec.id) is None
    # Unrelated course untouched
    assert session.get(Subject, s_keep.id) is not None
    # AIOperation preserved with subject_id detached
    persisted_op = session.exec(select(AIOperation).where(AIOperation.operation_id == "op-del-test")).first()
    assert persisted_op is not None
    assert persisted_op.subject_id is None


def test_syllabus_normalization_deduplicates_paradigm_headers_and_splits_paired_problems():
    raw = SyllabusExtractionResult.model_validate({
        "units": [
            {
                "title": "Unit II: Divide-and-Conquer",
                "order": 1,
                "topics": [
                    {"title": "Brute Force", "order": 1, "subtopics": ["String Matching", "Closest-Pair and Convex-Hull Problems"]},
                ],
            },
            {
                "title": "Unit III: GREEDY Technique",
                "order": 2,
                "topics": [
                    {"title": "Greedy Method", "order": 1, "subtopics": []},
                    {"title": "General strategy", "order": 2, "subtopics": []},
                    {"title": "Knapsack problem", "order": 3, "subtopics": []},
                ],
            },
            {
                "title": "Unit V: Backtracking",
                "order": 3,
                "topics": [
                    {"title": "Backtracking Strategy", "order": 1, "subtopics": ["Backtracking general strategy", "8 Queen problem"]},
                ],
            },
        ]
    })
    norm = normalize_extraction_subtopics(raw)
    u2_titles = [t.title for t in norm.units[0].topics]
    assert "Closest-Pair Problem" in u2_titles
    assert "Convex-Hull Problem" in u2_titles

    u3_titles = [t.title for t in norm.units[1].topics]
    assert "Greedy Method" not in u3_titles
    assert "Greedy Method: General strategy" in u3_titles

    u5_titles = [t.title for t in norm.units[2].topics]
    assert "Backtracking Strategy" not in u5_titles
    assert "Backtracking general strategy" in u5_titles


def test_learn_validator_allows_legitimate_greedy_vs_dp_comparison():
    valid_comparison = StudyGuideSectionContent.model_validate({
        "section_title": "Unit III: GREEDY Technique",
        "overview": "Greedy Knapsack",
        "topic_blocks": [{
            "topic_id": 1,
            "topic_title": "Knapsack problem",
            "explanation": (
                "Under the Greedy paradigm, we solve Fractional Knapsack by sorting items by profit-to-weight ratio p_i / w_i. "
                "Note that 0/1 Knapsack cannot be solved greedily and requires Dynamic Programming (O(nW))."
            ),
            "definitions": ["Fractional Knapsack: Allows taking fractions of items."],
            "formulas": ["r_i = p_i / w_i"],
            "examples": ["Items (w=10, p=60), (w=20, p=100), W=20 -> take item 1 and half of item 2."],
            "common_mistakes": ["Applying greedy ratio sorting to 0/1 Knapsack."],
            "key_points": ["Sort descending by p_i / w_i"],
        }],
    })
    res = _validate_section_content(valid_comparison, [1], ["Knapsack problem"], unit_title="Unit III: GREEDY Technique", is_mock=False)
    assert len(res.topic_blocks) == 1


def test_single_inflight_op_plus_reservation_counts_as_one_concurrent(session: Session):
    student = Student(full_name="Conc Tester", email="conctest@example.com", hashed_password="x")
    session.add(student)
    session.commit()
    session.refresh(student)

    op = AIOperation(
        operation_id="conc-op-1",
        student_id=student.id,
        task_category="visual_revision_generation",
        execution_mode="restricted_dev_live",
        status="in_progress",
    )
    res = AIQuotaReservation(
        reservation_id="conc-res-1",
        student_id=student.id,
        provider_id="gemini",
        model_id="gemini-3.5-flash-lite",
        task_category="visual_revision_generation",
        reserved_tokens=2000,
        status="active",
        expires_at=datetime.now(timezone.utc),
    )
    session.add(op)
    session.add(res)
    session.commit()

    snap = AIQuotaManager.get_student_quota_snapshot(session, student.id)
    assert snap["active_concurrent"] == 1


def test_visual_revision_budget_prevents_low_truncation():
    assert compute_visual_output_budget("formula_sheet", "standard", 5) >= 4200


def test_question_bank_unit_grouped_extraction_and_confirm_guard(session: Session):
    pages = [(1, "UNIT 1: Introduction to ES\nTechno-commercial design metrics and their importance.\nCompare Harvard and Von Neumann architectures.\nUNIT 2: ARM\nDraw and explain the data flow model of an ARM processor.")]
    cg, qs = parse_deterministic_questions_from_pages(pages)
    assert len(qs) == 3
    assert qs[0]["choice_group_label"] == "UNIT 1: Introduction to ES"

    student = Student(full_name="QB Guard", email="qbguard@example.com", hashed_password="x")
    session.add(student)
    session.commit()
    session.refresh(student)
    subj = Subject(student_id=student.id, name="ESD")
    session.add(subj)
    session.commit()
    session.refresh(subj)
    paper = PYQPaper(
        student_id=student.id,
        subject_id=subj.id,
        title="Empty Bank",
        original_filename="empty.docx",
        file_path="empty.docx",
        file_hash="abc",
        source_type="docx",
        extraction_status="failed",
        extraction_completeness="no_questions_extracted",
        review_status="needs_review",
    )
    session.add(paper)
    session.commit()
    session.refresh(paper)

    with pytest.raises(HTTPException) as exc:
        PYQService.confirm_paper(session, paper.id, student.id)
    assert exc.value.status_code == 409
