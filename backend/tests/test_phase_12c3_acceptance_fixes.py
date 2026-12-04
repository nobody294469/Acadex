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
        execution_mode="mock",
        status="in_progress",
    )
    session.add(op)
    session.commit()

    res = AIQuotaManager.reserve_quota(
        session=session,
        student_id=student.id,
        provider_id="mock",
        model_id="mock-academic-engine",
        task_category="visual_revision_generation",
        estimated_tokens=2000,
        exclude_operation_id="conc-op-1",
    )
    assert res is not None
    snap = AIQuotaManager.get_student_quota_snapshot(session, student.id)
    assert snap["active_concurrent"] == 1

    # An unlinked second reservation must count as a second distinct concurrent slot (2, not 1)
    res2 = AIQuotaReservation(
        reservation_id="conc-res-unlinked",
        student_id=student.id,
        provider_id="mock",
        model_id="mock-academic-engine",
        task_category="visual_revision_generation",
        reserved_tokens=1000,
        status="active",
        expires_at=datetime.now(timezone.utc) + __import__("datetime").timedelta(minutes=5),
    )
    session.add(res2)
    session.commit()
    snap2 = AIQuotaManager.get_student_quota_snapshot(session, student.id)
    assert snap2["active_concurrent"] == 2


def test_cortex_m_diagram_code_rendering_and_accuracy_validation():
    from app.services.visual_revision_primitives import render_verified_primitive_svg
    from app.services.visual_revision_renderer import render_visual_revision_html
    from app.schemas.visual_revision import VisualRevisionContent
    from app.services.visual_revision_validator import validate_visual_revision_content

    svg = render_verified_primitive_svg("cortex_m_interrupt_flow")
    assert "ARM CORTEX-M EXCEPTION" in svg
    assert "Auto-Stacking" in svg
    assert "T(n)" not in svg

    accurate_sheet = VisualRevisionContent.model_validate({
        "schema_version": "1.0",
        "title": "ARM Cortex-M4 Architecture",
        "subtitle": "NVIC and STM32F4 GPIO",
        "visual_format": "quick_infographic",
        "detail_level": "standard",
        "learning_objective": "Cortex-M4 NVIC and STM32F4 GPIO",
        "pages": [{
            "page_number": 1,
            "page_title": "Interrupts & GPIO",
            "layout_mode": "infographic_grid",
            "blocks": [
                {
                    "block_type": "verified_diagram",
                    "id": "d1",
                    "primitive_id": "cortex_m_interrupt_flow",
                    "title": "Interrupt Flow",
                },
                {
                    "block_type": "worked_example",
                    "id": "w1",
                    "title": "STM32F4 GPIO PA5 Init",
                    "problem_statement": "Configure PA5 as push-pull output with no pull-up/pull-down.",
                    "given": ["STM32F4 GPIOA"],
                    "required": "C code",
                    "method": "MODER, OTYPER, PUPDR",
                    "steps": [
                        {"description": "Set output mode", "expression": "GPIOA->MODER |= (1UL << 10);", "intermediate_result": "Output"},
                        {"description": "No pull-up/pull-down", "expression": "GPIOA->PUPDR &= ~(3UL << 10);", "intermediate_result": "Floating"},
                    ],
                    "final_answer": "PA5 configured",
                },
            ],
        }],
    })
    st, rep = validate_visual_revision_content(accurate_sheet, expected_scope_text="ARM Cortex-M4 GPIO")
    assert st in ("valid", "valid_with_warnings")
    html_out = render_visual_revision_html(accurate_sheet)
    assert 'class="code-block"' in html_out
    assert "GPIOA-&gt;MODER" in html_out

    bad_timing = accurate_sheet.model_copy(deep=True)
    bad_timing.pages[0].blocks[1].final_answer = "Tail-chaining takes zero cycles with zero latency."
    st_bad, rep_bad = validate_visual_revision_content(bad_timing)
    assert st_bad == "invalid"
    assert any("zero cycles" in e.lower() for e in rep_bad["errors"])


def test_question_bank_q2_maps_to_techno_commercial_metrics_and_structured_error_no_cooldown():
    from app.services.pyq_mapping_service import align_question_to_syllabus
    from app.services.ai.errors import InvalidStructuredOutputError
    from app.services.ai.health_tracker import AIHealthTracker

    u1 = Unit(id=1, subject_id=1, title="Unit 1: Introduction to Embedded Systems", order=1)
    u2 = Unit(id=2, subject_id=1, title="Unit 2: Embedded Memory", order=2)
    t1 = Topic(id=10, unit_id=1, title="Techno-commercial design metrics", order=1)
    t2 = Topic(id=20, unit_id=2, title="Embedded Memory", order=1)
    status_m, mappings = align_question_to_syllabus(
        "Analysis of the trade-offs among cost, performance, power consumption, reliability, and time-to-market for different embedded applications.",
        [u1, u2],
        [t1, t2],
        unit_hint="UNIT 1: Introduction to ES",
    )
    assert status_m != "unmapped"
    assert mappings[0]["topic_id"] == 10

    AIHealthTracker.record_success("gemini")
    AIHealthTracker.record_failure("gemini", InvalidStructuredOutputError("max_output_tokens"))
    assert AIHealthTracker.is_healthy("gemini") is True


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
