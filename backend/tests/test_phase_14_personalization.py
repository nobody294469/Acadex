"""Phase 14 offline regression tests: evidence-based learning profile,
invalid mock exclusion, spaced-revision & improvement tracking, per-subject
recommendations, targeted practice targets, personalized assistant context,
and real Pillow + pypdfium2 PDF visual extraction/rendering.
Zero live AI calls.
"""

from __future__ import annotations

import asyncio
import io
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from PIL import Image
from sqlmodel import Session, SQLModel, create_engine

from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.models.mistake import Mistake
from app.models.note import Note
from app.models.progress import TopicLearningStatus, TopicProgress
from app.models.question import Question
from app.models.revision import RevisionSession
from app.models.student import Student
from app.models.subject import Subject, Topic, Unit
from app.models.test import Test
from app.routers.tests import get_targeted_practice_options
from app.schemas.assistant import AssistantConversationCreate, AssistantStructuredReply
from app.services.ai.types import AIResponseMetadata, AIUsageMetadata
from app.services.assistant_service import AssistantService
from app.services.dashboard_service import DashboardService
from app.services.study_material_extractor import extract_pdf_page_images
from tests.test_phase_13a_study_materials import _build_minimal_pdf


def _make_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def test_learning_profile_unassessed_vs_assessed_and_mock_exclusion():
    engine = _make_engine()
    with Session(engine) as session:
        student = Student(
            email=f"p14_{uuid.uuid4().hex[:6]}@example.com",
            full_name="P14 Student",
            hashed_password="h",
        )
        session.add(student)
        session.flush()

        subj = Subject(student_id=student.id, name="Design and Analysis of Algorithms", code="CS301")
        other_subj = Subject(student_id=student.id, name="Unrelated Course", code="CS999")
        session.add_all([subj, other_subj])
        session.flush()

        u1 = Unit(subject_id=subj.id, title="Unit I: Divide and Conquer", order=1)
        u_other = Unit(subject_id=other_subj.id, title="Other Unit", order=1)
        session.add_all([u1, u_other])
        session.flush()

        t_unassessed = Topic(unit_id=u1.id, title="Merge Sort", order=1)
        t_weak = Topic(unit_id=u1.id, title="Prim's Algorithm", order=2)
        t_retest = Topic(unit_id=u1.id, title="Kruskal's Algorithm", order=3)
        t_other = Topic(unit_id=u_other.id, title="Other Topic", order=1)
        session.add_all([t_unassessed, t_weak, t_retest, t_other])
        session.flush()

        # Generated Notes + marked studied on t_unassessed MUST NOT mark it assessed
        session.add(Note(student_id=student.id, subject_id=subj.id, unit_id=u1.id, topic_id=t_unassessed.id, note_type="detailed_notes", title="Merge Sort Notes", content_json="{}"))
        session.add(
            TopicProgress(
                student_id=student.id,
                subject_id=subj.id,
                unit_id=u1.id,
                topic_id=t_unassessed.id,
                learning_status=TopicLearningStatus.EXPLICITLY_STUDIED,
                is_marked_studied=True,
                has_notes=True,
            )
        )

        # Genuine test + attempt + evaluation
        test = Test(
            student_id=student.id,
            subject_id=subj.id,
            title="DAA Unit 1 Practice",
            scope="select_topics",
            difficulty="medium",
            time_limit_mins=30,
            total_marks=10,
            total_questions=2,
            configuration_json="{}",
            distribution_plan_json="{}",
            status="completed",
        )
        session.add(test)
        session.flush()

        q_weak = Question(
            test_id=test.id,
            unit_id=u1.id,
            primary_topic_id=t_weak.id,
            slot_index=1,
            question_type="short_answer",
            difficulty="medium",
            question_text="Explain Prim's Algorithm cut property.",
            marks=5,
        )
        q_retest = Question(
            test_id=test.id,
            unit_id=u1.id,
            primary_topic_id=t_retest.id,
            slot_index=2,
            question_type="short_answer",
            difficulty="medium",
            question_text="Explain Kruskal's union-find.",
            marks=5,
        )
        q_unassessed_mock = Question(
            test_id=test.id,
            unit_id=u1.id,
            primary_topic_id=t_unassessed.id,
            slot_index=3,
            question_type="mcq",
            difficulty="medium",
            question_text="Mock invalid question",
            marks=5,
        )
        session.add_all([q_weak, q_retest, q_unassessed_mock])
        session.flush()

        now = datetime.now(timezone.utc)
        att_real = ExamAttempt(
            test_id=test.id,
            student_id=student.id,
            status="submitted",
            evaluation_status="completed",
            started_at=now - timedelta(days=2, minutes=20),
            submitted_at=now - timedelta(days=2),
            time_limit_seconds=1800,
        )
        att_mock = ExamAttempt(
            test_id=test.id,
            student_id=student.id,
            status="submitted",
            evaluation_status="completed",
            started_at=now - timedelta(days=3, minutes=20),
            submitted_at=now - timedelta(days=3),
            time_limit_seconds=1800,
        )
        session.add_all([att_real, att_mock])
        session.flush()

        er_real = EvaluationResult(
            attempt_id=att_real.id,
            test_id=test.id,
            student_id=student.id,
            total_marks=10,
            obtained_marks=3.0,
            percentage=30.0,
            total_questions=2,
            answered_questions=2,
            provenance="gemini",
            evaluated_at=now - timedelta(days=2),
        )
        er_mock = EvaluationResult(
            attempt_id=att_mock.id,
            test_id=test.id,
            student_id=student.id,
            total_marks=5,
            obtained_marks=0.0,
            percentage=0.0,
            total_questions=1,
            answered_questions=1,
            provenance="mock",
            evaluated_at=now - timedelta(days=3),
        )
        session.add_all([er_real, er_mock])
        session.flush()

        session.add(
            QuestionEvaluation(
                evaluation_result_id=er_real.id,
                attempt_id=att_real.id,
                question_id=q_weak.id,
                awarded_marks=1.0,
                max_marks=5,
                outcome="incorrect",
                evaluator_type="ai",
            )
        )
        session.add(
            QuestionEvaluation(
                evaluation_result_id=er_real.id,
                attempt_id=att_real.id,
                question_id=q_retest.id,
                awarded_marks=2.0,
                max_marks=5,
                outcome="partially_correct",
                evaluator_type="ai",
            )
        )
        # Invalid mock evaluation & mistake for t_unassessed must be excluded!
        session.add(
            QuestionEvaluation(
                evaluation_result_id=er_mock.id,
                attempt_id=att_mock.id,
                question_id=q_unassessed_mock.id,
                awarded_marks=0.0,
                max_marks=5,
                outcome="incorrect",
                evaluator_type="mock",
            )
        )
        session.add(
            Mistake(
                student_id=student.id,
                subject_id=subj.id,
                unit_id=u1.id,
                primary_topic_id=t_unassessed.id,
                test_id=test.id,
                attempt_id=att_mock.id,
                question_id=q_unassessed_mock.id,
                question_type="mcq",
                difficulty="medium",
                max_marks=5,
                awarded_marks=0.0,
                outcome="incorrect",
                mistake_type="incorrect",
                question_text_snapshot="Invalid mock question",
                marks_lost=5.0,
            )
        )
        session.add(
            Mistake(
                student_id=student.id,
                subject_id=subj.id,
                unit_id=u1.id,
                primary_topic_id=t_weak.id,
                test_id=test.id,
                attempt_id=att_real.id,
                question_id=q_weak.id,
                question_type="short_answer",
                difficulty="medium",
                max_marks=5,
                awarded_marks=1.0,
                outcome="incorrect",
                mistake_type="incorrect",
                question_text_snapshot="Explain Prim's Algorithm cut property.",
                marks_lost=4.0,
            )
        )
        session.add(
            Mistake(
                student_id=student.id,
                subject_id=subj.id,
                unit_id=u1.id,
                primary_topic_id=t_retest.id,
                test_id=test.id,
                attempt_id=att_real.id,
                question_id=q_retest.id,
                question_type="short_answer",
                difficulty="medium",
                max_marks=5,
                awarded_marks=2.0,
                outcome="partially_correct",
                mistake_type="partially_correct",
                question_text_snapshot="Explain Kruskal's union-find.",
                marks_lost=3.0,
            )
        )
        # Student completed revision for t_retest AFTER evaluation
        session.add(
            RevisionSession(
                student_id=student.id,
                subject_id=subj.id,
                unit_id=u1.id,
                topic_id=t_retest.id,
                status="completed",
                completed_at=now - timedelta(hours=4),
            )
        )
        session.commit()

        summary = DashboardService.get_subject_progress(session, subj.id, student.id)
        topics_by_id = {t.topic_id: t for u in summary.units for t in u.topics}

        # t_unassessed: studied + notes, mock eval excluded -> still unassessed, no fabricated score
        assert topics_by_id[t_unassessed.id].evidence_level == "unassessed"
        assert topics_by_id[t_unassessed.id].score_percentage is None
        assert topics_by_id[t_unassessed.id].mistake_count == 0
        assert topics_by_id[t_unassessed.id].is_weak is False

        # t_weak: assessed weak, revision due, needs_revision
        assert topics_by_id[t_weak.id].evidence_level == "assessed"
        assert topics_by_id[t_weak.id].is_weak is True
        assert topics_by_id[t_weak.id].revision_due is True
        assert topics_by_id[t_weak.id].improvement_status == "needs_revision"

        # t_retest: revised after weak eval -> needs_retest (not falsely marked mastered!)
        assert topics_by_id[t_retest.id].revised_since_weak_eval is True
        assert topics_by_id[t_retest.id].improvement_status == "needs_retest"
        assert summary.assessed_topics_count == 2
        assert summary.unassessed_topics_count == 1
        assert len(summary.recommendations) >= 1

        # Targeted practice targets endpoint
        targets = get_targeted_practice_options(subj.id, session=session, current_student=student)
        assert t_weak.id in targets["weak_topic_ids"]
        assert t_weak.id in targets["mistake_topic_ids"]
        assert t_unassessed.id in targets["unassessed_topic_ids"]
        assert t_weak.id in targets["revision_due_topic_ids"]
        assert t_other.id not in targets["unassessed_topic_ids"]


def test_personalized_assistant_context_isolation():
    engine = _make_engine()
    with Session(engine) as session:
        student = Student(
            email=f"p14_asst_{uuid.uuid4().hex[:6]}@example.com",
            full_name="P14 Asst",
            hashed_password="h",
        )
        session.add(student)
        session.flush()

        subj = Subject(student_id=student.id, name="DAA", code="CS301")
        other_subj = Subject(student_id=student.id, name="Embedded Systems", code="EC401")
        session.add_all([subj, other_subj])
        session.flush()

        u1 = Unit(subject_id=subj.id, title="Unit I", order=1)
        u_other = Unit(subject_id=other_subj.id, title="Other Unit", order=1)
        session.add_all([u1, u_other])
        session.flush()

        t_prim = Topic(unit_id=u1.id, title="Prim's Algorithm", order=1)
        t_secret = Topic(unit_id=u_other.id, title="Cortex-M4 NVIC", order=1)
        session.add_all([t_prim, t_secret])
        session.flush()

        test = Test(
            student_id=student.id,
            subject_id=subj.id,
            title="DAA Quiz",
            scope="select_topics",
            difficulty="medium",
            time_limit_mins=15,
            total_marks=5,
            total_questions=1,
            configuration_json="{}",
            distribution_plan_json="{}",
            status="completed",
        )
        session.add(test)
        session.flush()
        q1 = Question(
            test_id=test.id,
            unit_id=u1.id,
            primary_topic_id=t_prim.id,
            slot_index=1,
            question_type="short_answer",
            difficulty="medium",
            question_text="Why does Prim's Algorithm require a connected graph?",
            marks=5,
        )
        session.add(q1)
        session.flush()
        att = ExamAttempt(
            test_id=test.id,
            student_id=student.id,
            status="submitted",
            evaluation_status="completed",
            started_at=datetime.now(timezone.utc) - timedelta(minutes=10),
            submitted_at=datetime.now(timezone.utc),
            time_limit_seconds=900,
        )
        session.add(att)
        session.flush()
        er = EvaluationResult(
            attempt_id=att.id,
            test_id=test.id,
            student_id=student.id,
            total_marks=5,
            obtained_marks=1.0,
            percentage=20.0,
            total_questions=1,
            answered_questions=1,
            provenance="gemini",
        )
        session.add(er)
        session.flush()
        session.add(
            QuestionEvaluation(
                evaluation_result_id=er.id,
                attempt_id=att.id,
                question_id=q1.id,
                awarded_marks=1.0,
                max_marks=5,
                outcome="incorrect",
                evaluator_type="ai",
            )
        )
        session.add(
            Mistake(
                student_id=student.id,
                subject_id=subj.id,
                unit_id=u1.id,
                primary_topic_id=t_prim.id,
                test_id=test.id,
                attempt_id=att.id,
                question_id=q1.id,
                question_type="short_answer",
                difficulty="medium",
                max_marks=5,
                awarded_marks=1.0,
                outcome="incorrect",
                mistake_type="incorrect",
                question_text_snapshot="Why does Prim's Algorithm require a connected graph?",
                marks_lost=4.0,
            )
        )
        session.commit()

        conv = AssistantService.create_conversation(
            session,
            subj.id,
            student,
            AssistantConversationCreate(unit_id=u1.id, topic_id=t_prim.id, grounding_mode="syllabus_only"),
        )
        captured = {}

        async def _fake_exec(**kwargs):
            captured["user_prompt"] = kwargs.get("user_prompt", "")
            return (
                AssistantStructuredReply(
                    answer_markdown="Here is why Prim's Algorithm needs a connected graph.",
                    citations_used=[],
                    suggested_follow_ups=["Quiz me on cut property"],
                ),
                AIResponseMetadata(
                    provider="mock",
                    model="mock-assistant",
                    usage=AIUsageMetadata(input_tokens=100, output_tokens=50, total_tokens=150),
                ),
            )

        with patch("app.services.assistant_service.AIExecutionController.execute_structured", side_effect=_fake_exec):
            asyncio.run(
                AssistantService.ask_message(
                    session=session,
                    conversation_id=conv.id,
                    student=student,
                    message_text="Teach me the topics I am weak in and explain why I got that question wrong.",
                )
            )
        prompt_text = captured["user_prompt"]
        assert "Verified Student Learning Context" in prompt_text
        assert "Prim's Algorithm" in prompt_text
        assert "Why does Prim's Algorithm require a connected graph?" in prompt_text
        assert "Cortex-M4 NVIC" not in prompt_text


def test_pdf_visual_extraction_pillow_and_pypdfium2_vector_fallback():
    # 1. Text-only vector PDF -> pypdfium2 renders single page PNG fallback cleanly
    vector_pdf = _build_minimal_pdf(["Prim's Algorithm Vector Diagram\nEdges: (A,B)=2, (B,C)=3"])
    rendered_imgs = extract_pdf_page_images(vector_pdf, page_number=1, allow_page_render=True)
    assert len(rendered_imgs) == 1
    assert rendered_imgs[0]["mime_type"] == "image/png"
    assert rendered_imgs[0]["source_kind"] == "rendered_page"
    assert len(rendered_imgs[0]["data"]) > 500

    # Verify Pillow can open the rendered PNG
    with Image.open(io.BytesIO(rendered_imgs[0]["data"])) as im:
        assert im.width > 100 and im.height > 100
