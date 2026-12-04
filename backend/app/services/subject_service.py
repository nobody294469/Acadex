import json
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.subject import Subject, Unit, Topic
from app.schemas.subject import (
    SubjectCreate,
    SubjectUpdate,
    SubjectRead,
    SubjectDetailRead,
    UnitCreate,
    UnitUpdate,
    TopicCreate,
    TopicUpdate,
    SyllabusConfirmInput,
    SubjectImportSyllabusInput,
    SubjectImportSyllabusResponse,
)
from app.services.storage import get_storage


def _parse_supplementary(raw_json: Optional[str]) -> List[dict]:
    if not raw_json:
        return []
    try:
        data = json.loads(raw_json)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def build_subject_detail_read(subject: Subject) -> SubjectDetailRead:
    detail = SubjectDetailRead.model_validate(subject)
    detail.supplementary_sections = _parse_supplementary(subject.supplementary_json)
    return detail


def _norm_title(title: str) -> str:
    return re.sub(r"\s+", " ", title.strip().lower())


def get_subjects_for_student(session: Session, student_id: int) -> List[SubjectRead]:
    statement = (
        select(Subject)
        .where(Subject.student_id == student_id)
        .order_by(Subject.updated_at.desc())
    )
    subjects = session.exec(statement).all()

    result = []
    for s in subjects:
        unit_count = len(s.units)
        topic_count = sum(len(u.topics) for u in s.units)
        s_read = SubjectRead(
            id=s.id,
            student_id=s.student_id,
            name=s.name,
            course_code=s.course_code,
            description=s.description,
            created_at=s.created_at,
            updated_at=s.updated_at,
            unit_count=unit_count,
            topic_count=topic_count,
        )
        result.append(s_read)
    return result


def get_subject_by_id_for_student(
    session: Session,
    subject_id: int,
    student_id: int,
) -> Subject:
    statement = select(Subject).where(Subject.id == subject_id, Subject.student_id == student_id)
    subject = session.exec(statement).first()
    if not subject:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subject not found or does not belong to you.",
        )
    return subject


def create_subject(
    session: Session,
    student_id: int,
    subject_in: SubjectCreate,
) -> Subject:
    subject = Subject(
        student_id=student_id,
        name=subject_in.name.strip(),
        course_code=subject_in.course_code.strip() if subject_in.course_code else None,
        description=subject_in.description.strip() if subject_in.description else None,
    )
    session.add(subject)
    session.commit()
    session.refresh(subject)
    return subject


def create_subject_with_syllabus(
    session: Session,
    student_id: int,
    data: SyllabusConfirmInput,
) -> Subject:
    """Atomically creates a Subject, its Units, and its Topics from a confirmed syllabus tree."""
    supp_json = (
        json.dumps(data.supplementary_sections, ensure_ascii=False)
        if data.supplementary_sections
        else None
    )
    subject = Subject(
        student_id=student_id,
        name=data.name.strip(),
        course_code=data.course_code.strip() if data.course_code else None,
        description=data.description.strip() if data.description else None,
        supplementary_json=supp_json,
    )
    session.add(subject)
    session.flush()

    for unit_idx, unit_data in enumerate(data.units):
        unit = Unit(
            subject_id=subject.id,
            title=unit_data.title.strip(),
            order=unit_data.order if unit_data.order and unit_data.order > 0 else unit_idx + 1,
        )
        session.add(unit)
        session.flush()

        for topic_idx, topic_data in enumerate(unit_data.topics):
            topic = Topic(
                unit_id=unit.id,
                title=topic_data.title.strip(),
                description=topic_data.description.strip() if topic_data.description else None,
                order=topic_data.order if topic_data.order and topic_data.order > 0 else topic_idx + 1,
            )
            session.add(topic)

    session.commit()
    session.refresh(subject)
    return subject


def update_subject(
    session: Session,
    subject_id: int,
    student_id: int,
    subject_in: SubjectUpdate,
) -> Subject:
    subject = get_subject_by_id_for_student(session, subject_id, student_id)
    if subject_in.name is not None:
        cleaned = subject_in.name.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Course name cannot be empty.")
        subject.name = cleaned
    if subject_in.course_code is not None:
        subject.course_code = subject_in.course_code.strip() or None
    if subject_in.description is not None:
        subject.description = subject_in.description.strip() or None
    subject.updated_at = datetime.now(timezone.utc)
    session.add(subject)
    session.commit()
    session.refresh(subject)
    return subject


def delete_subject(
    session: Session,
    subject_id: int,
    student_id: int,
) -> bool:
    from app.models.ai_usage import AIOperation
    from app.models.attempt import AttemptAnswer, ExamAttempt
    from app.models.evaluation import EvaluationResult, QuestionEvaluation
    from app.models.learning import LearningMessage, LearningSession, UnderstandingCheck
    from app.models.mistake import Mistake
    from app.models.note import Note
    from app.models.progress import StudentActivity, TopicProgress
    from app.models.pyq import PYQPaper, PYQChoiceGroup, PYQQuestion, PYQTopicMapping, PYQReviewRecord
    from app.models.question import Question
    from app.models.revision import (
        RevisionPracticeAnswer,
        RevisionPracticeAttempt,
        RevisionPracticeQuestion,
        RevisionSection,
        RevisionSession,
        RevisionUnderstandingCheck,
    )
    from app.models.study_guide import StudyGuide, GenerationJob, StudyGuideMessage, StudyGuideSection
    from app.models.test import Test
    from app.models.visual_revision import VisualRevision

    subject = get_subject_by_id_for_student(session, subject_id, student_id)

    try:
        # 1. Preserve AI quota history while detaching subject FK
        for op in session.exec(select(AIOperation).where(AIOperation.subject_id == subject_id)).all():
            op.subject_id = None
            session.add(op)

        # 2. Study Guides & Generation Jobs (messages -> sections -> jobs -> guides)
        for gj in session.exec(select(GenerationJob).where(GenerationJob.subject_id == subject_id)).all():
            session.delete(gj)
        for sg in session.exec(select(StudyGuide).where(StudyGuide.subject_id == subject_id)).all():
            for msg in session.exec(select(StudyGuideMessage).where(StudyGuideMessage.guide_id == sg.id)).all():
                session.delete(msg)
            for sec in session.exec(select(StudyGuideSection).where(StudyGuideSection.guide_id == sg.id)).all():
                session.delete(sec)
            session.delete(sg)

        # 3. Revision sessions (depends on mistakes, topics, units, subject)
        for rs in session.exec(select(RevisionSession).where(RevisionSession.subject_id == subject_id)).all():
            for ruc in session.exec(select(RevisionUnderstandingCheck).where(RevisionUnderstandingCheck.revision_session_id == rs.id)).all():
                session.delete(ruc)
            for rsec in session.exec(select(RevisionSection).where(RevisionSection.revision_session_id == rs.id)).all():
                session.delete(rsec)
            for rpa in session.exec(select(RevisionPracticeAttempt).where(RevisionPracticeAttempt.revision_session_id == rs.id)).all():
                for ans in session.exec(select(RevisionPracticeAnswer).where(RevisionPracticeAnswer.practice_attempt_id == rpa.id)).all():
                    session.delete(ans)
                for rpq in session.exec(select(RevisionPracticeQuestion).where(RevisionPracticeQuestion.practice_attempt_id == rpa.id)).all():
                    session.delete(rpq)
                session.delete(rpa)
            session.delete(rs)

        # 4. Mistakes & Practice Tests (mistakes -> question_evaluations -> evaluation_results -> attempt_answers -> attempts -> questions -> tests)
        for m in session.exec(select(Mistake).where(Mistake.subject_id == subject_id)).all():
            session.delete(m)
        for t in session.exec(select(Test).where(Test.subject_id == subject_id)).all():
            for er in session.exec(select(EvaluationResult).where(EvaluationResult.test_id == t.id)).all():
                for qe in session.exec(select(QuestionEvaluation).where(QuestionEvaluation.evaluation_result_id == er.id)).all():
                    session.delete(qe)
                session.delete(er)
            for att in session.exec(select(ExamAttempt).where(ExamAttempt.test_id == t.id)).all():
                for aa in session.exec(select(AttemptAnswer).where(AttemptAnswer.attempt_id == att.id)).all():
                    session.delete(aa)
                session.delete(att)
            for q in session.exec(select(Question).where(Question.test_id == t.id)).all():
                session.delete(q)
            session.delete(t)

        # 5. PYQ Exam Resources
        for pq in session.exec(select(PYQQuestion).where(PYQQuestion.subject_id == subject_id)).all():
            for tm in session.exec(select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id == pq.id)).all():
                session.delete(tm)
            session.delete(pq)
        for pp in session.exec(select(PYQPaper).where(PYQPaper.subject_id == subject_id)).all():
            for cg in session.exec(select(PYQChoiceGroup).where(PYQChoiceGroup.paper_id == pp.id)).all():
                session.delete(cg)
            for rr in session.exec(select(PYQReviewRecord).where(PYQReviewRecord.paper_id == pp.id)).all():
                session.delete(rr)
            session.delete(pp)

        # 5b. Study Materials (FTS5 index -> passages -> files -> materials)
        from app.services.study_material_service import StudyMaterialService
        StudyMaterialService.delete_subject_materials(session, subject_id, student_id)

        # 5c. Academic Assistant Conversations & Messages
        from app.services.assistant_service import AssistantService
        AssistantService.delete_subject_conversations(session, subject_id, student_id)

        # 6. Visual revisions, progress, activities, notes
        for vr in session.exec(select(VisualRevision).where(VisualRevision.subject_id == subject_id)).all():
            session.delete(vr)
        for tp in session.exec(select(TopicProgress).where(TopicProgress.subject_id == subject_id)).all():
            session.delete(tp)
        for act in session.exec(select(StudentActivity).where(StudentActivity.subject_id == subject_id)).all():
            session.delete(act)
        for note in session.exec(select(Note).where(Note.subject_id == subject_id)).all():
            session.delete(note)

        # 7. Learning sessions (understanding_checks -> learning_messages -> learning_sessions)
        for unit in subject.units:
            for topic in unit.topics:
                for ls in session.exec(select(LearningSession).where(LearningSession.topic_id == topic.id)).all():
                    for uc in session.exec(select(UnderstandingCheck).where(UnderstandingCheck.session_id == ls.id)).all():
                        session.delete(uc)
                    for lm in session.exec(select(LearningMessage).where(LearningMessage.session_id == ls.id)).all():
                        session.delete(lm)
                    session.delete(ls)

        session.flush()
        session.delete(subject)
        session.commit()
    except Exception as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete course and its dependent records: {exc}",
        ) from exc

    storage = get_storage()
    storage.delete_subject_directory(student_id=student_id, subject_id=subject_id)
    return True


# --- Unit management ---
def add_unit(
    session: Session,
    subject_id: int,
    student_id: int,
    unit_in: UnitCreate,
) -> Unit:
    subject = get_subject_by_id_for_student(session, subject_id, student_id)
    cleaned_title = unit_in.title.strip()
    if not cleaned_title:
        raise HTTPException(status_code=400, detail="Unit title cannot be empty.")

    existing_units = session.exec(select(Unit).where(Unit.subject_id == subject.id)).all()
    max_order = max((u.order for u in existing_units), default=0)
    next_order = unit_in.order if (unit_in.order is not None and unit_in.order > 0) else max_order + 1

    unit = Unit(
        subject_id=subject.id,
        title=cleaned_title,
        order=next_order,
    )
    session.add(unit)
    subject.updated_at = datetime.now(timezone.utc)
    session.add(subject)
    session.commit()
    session.refresh(unit)
    return unit


def update_unit(
    session: Session,
    unit_id: int,
    student_id: int,
    unit_in: UnitUpdate,
) -> Unit:
    unit = session.get(Unit, unit_id)
    if not unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found.")
    subject = get_subject_by_id_for_student(session, unit.subject_id, student_id)

    if unit_in.title is not None:
        cleaned = unit_in.title.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Unit title cannot be empty.")
        unit.title = cleaned
    if unit_in.order is not None:
        unit.order = unit_in.order
    subject.updated_at = datetime.now(timezone.utc)
    session.add(unit)
    session.add(subject)
    session.commit()
    session.refresh(unit)
    return unit


def delete_unit(
    session: Session,
    unit_id: int,
    student_id: int,
) -> bool:
    unit = session.get(Unit, unit_id)
    if not unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found.")
    get_subject_by_id_for_student(session, unit.subject_id, student_id)

    from app.models.progress import StudentActivity, TopicProgress
    from app.models.visual_revision import VisualRevision
    from app.models.pyq import PYQTopicMapping
    for tm in session.exec(select(PYQTopicMapping).where(PYQTopicMapping.unit_id == unit_id)).all():
        tm.unit_id = None
        session.add(tm)
    for vr in session.exec(select(VisualRevision).where(VisualRevision.unit_id == unit_id)).all():
        vr.unit_id = None
        session.add(vr)
    for tp in session.exec(select(TopicProgress).where(TopicProgress.unit_id == unit_id)).all():
        session.delete(tp)
    for act in session.exec(select(StudentActivity).where(StudentActivity.unit_id == unit_id)).all():
        session.delete(act)

    session.delete(unit)
    session.commit()
    return True


# --- Topic management ---
def add_topic(
    session: Session,
    unit_id: int,
    student_id: int,
    topic_in: TopicCreate,
) -> Topic:
    unit = session.get(Unit, unit_id)
    if not unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found.")
    subject = get_subject_by_id_for_student(session, unit.subject_id, student_id)

    cleaned_title = topic_in.title.strip()
    if not cleaned_title:
        raise HTTPException(status_code=400, detail="Topic title cannot be empty.")

    existing_topics = session.exec(select(Topic).where(Topic.unit_id == unit.id)).all()
    max_order = max((t.order for t in existing_topics), default=0)
    next_order = topic_in.order if (topic_in.order is not None and topic_in.order > 0) else max_order + 1

    topic = Topic(
        unit_id=unit.id,
        title=cleaned_title,
        description=topic_in.description.strip() if topic_in.description else None,
        order=next_order,
    )
    session.add(topic)
    subject.updated_at = datetime.now(timezone.utc)
    session.add(subject)
    session.commit()
    session.refresh(topic)
    return topic


def update_topic(
    session: Session,
    topic_id: int,
    student_id: int,
    topic_in: TopicUpdate,
) -> Topic:
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    unit = session.get(Unit, topic.unit_id)
    if not unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found.")
    subject = get_subject_by_id_for_student(session, unit.subject_id, student_id)

    if topic_in.title is not None:
        cleaned = topic_in.title.strip()
        if not cleaned:
            raise HTTPException(status_code=400, detail="Topic title cannot be empty.")
        topic.title = cleaned
    if topic_in.description is not None:
        topic.description = topic_in.description.strip() or None
    if topic_in.order is not None:
        topic.order = topic_in.order

    subject.updated_at = datetime.now(timezone.utc)
    session.add(topic)
    session.add(subject)
    session.commit()
    session.refresh(topic)
    return topic


def delete_topic(
    session: Session,
    topic_id: int,
    student_id: int,
) -> bool:
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    unit = session.get(Unit, topic.unit_id)
    if not unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found.")
    get_subject_by_id_for_student(session, unit.subject_id, student_id)

    from app.models.progress import StudentActivity, TopicProgress
    from app.models.pyq import PYQTopicMapping
    from app.models.note import Note
    from app.models.learning import LearningSession
    from app.models.question import Question

    for n in session.exec(select(Note).where(Note.topic_id == topic_id)).all():
        session.delete(n)
    for ls in session.exec(select(LearningSession).where(LearningSession.topic_id == topic_id)).all():
        session.delete(ls)
    for q in session.exec(select(Question).where(Question.primary_topic_id == topic_id)).all():
        q.primary_topic_id = None
        session.add(q)
    for tm in session.exec(select(PYQTopicMapping).where(PYQTopicMapping.topic_id == topic_id)).all():
        tm.topic_id = None
        tm.mapping_status = "unmapped"
        session.add(tm)
    for tp in session.exec(select(TopicProgress).where(TopicProgress.topic_id == topic_id)).all():
        session.delete(tp)
    for act in session.exec(select(StudentActivity).where(StudentActivity.topic_id == topic_id)).all():
        session.delete(act)

    session.delete(topic)
    session.commit()
    return True


# --- Atomic Ordering & Cross-Unit Topic Move ---
def reorder_units(
    session: Session,
    subject_id: int,
    student_id: int,
    unit_ids: List[int],
) -> List[Unit]:
    subject = get_subject_by_id_for_student(session, subject_id, student_id)
    existing = session.exec(select(Unit).where(Unit.subject_id == subject.id)).all()
    existing_map = {u.id: u for u in existing}

    if len(unit_ids) != len(set(unit_ids)) or set(unit_ids) != set(existing_map.keys()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unit reorder list must include every unit belonging to this course exactly once.",
        )

    for idx, uid in enumerate(unit_ids):
        u = existing_map[uid]
        u.order = idx + 1
        session.add(u)

    subject.updated_at = datetime.now(timezone.utc)
    session.add(subject)
    session.commit()
    return [existing_map[uid] for uid in unit_ids]


def reorder_topics(
    session: Session,
    unit_id: int,
    student_id: int,
    topic_ids: List[int],
) -> List[Topic]:
    unit = session.get(Unit, unit_id)
    if not unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found.")
    subject = get_subject_by_id_for_student(session, unit.subject_id, student_id)

    existing = session.exec(select(Topic).where(Topic.unit_id == unit.id)).all()
    existing_map = {t.id: t for t in existing}

    if len(topic_ids) != len(set(topic_ids)) or set(topic_ids) != set(existing_map.keys()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topic reorder list must include every topic belonging to this unit exactly once.",
        )

    for idx, tid in enumerate(topic_ids):
        t = existing_map[tid]
        t.order = idx + 1
        session.add(t)

    subject.updated_at = datetime.now(timezone.utc)
    session.add(subject)
    session.commit()
    return [existing_map[tid] for tid in topic_ids]


def move_topic(
    session: Session,
    topic_id: int,
    student_id: int,
    target_unit_id: int,
    target_order: Optional[int] = None,
) -> Topic:
    topic = session.get(Topic, topic_id)
    if not topic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    source_unit = session.get(Unit, topic.unit_id)
    if not source_unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source unit not found.")

    subject = get_subject_by_id_for_student(session, source_unit.subject_id, student_id)

    target_unit = session.get(Unit, target_unit_id)
    if not target_unit:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target unit not found.")
    # Enforce same-course and same-student boundary
    get_subject_by_id_for_student(session, target_unit.subject_id, student_id)
    if target_unit.subject_id != source_unit.subject_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topics cannot be moved across different courses.",
        )

    if source_unit.id == target_unit.id:
        return topic

    # Re-index source unit without the moved topic
    source_topics = [
        t for t in session.exec(select(Topic).where(Topic.unit_id == source_unit.id).order_by(Topic.order)).all()
        if t.id != topic.id
    ]
    for idx, st in enumerate(source_topics):
        st.order = idx + 1
        session.add(st)

    # Insert into target unit at target_order (or append at end)
    target_topics = session.exec(
        select(Topic).where(Topic.unit_id == target_unit.id).order_by(Topic.order)
    ).all()
    insert_idx = (
        max(0, min(len(target_topics), target_order - 1))
        if target_order is not None and target_order > 0
        else len(target_topics)
    )
    topic.unit_id = target_unit.id
    target_topics.insert(insert_idx, topic)
    for idx, tt in enumerate(target_topics):
        tt.order = idx + 1
        session.add(tt)

    subject.updated_at = datetime.now(timezone.utc)
    session.add(subject)
    session.commit()
    session.refresh(topic)
    return topic


# --- Existing-Course Syllabus Import (Safe Merge & Explicit Replace) ---
def import_syllabus_into_subject(
    session: Session,
    subject_id: int,
    student_id: int,
    payload: SubjectImportSyllabusInput,
) -> SubjectImportSyllabusResponse:
    subject = get_subject_by_id_for_student(session, subject_id, student_id)

    added_units = 0
    added_topics = 0
    skipped_duplicates = 0

    if payload.mode == "replace":
        # Explicit full replacement: delete existing units cleanly
        for existing_unit in list(subject.units):
            delete_unit(session, existing_unit.id, student_id)
        session.refresh(subject)

    existing_units = session.exec(
        select(Unit).where(Unit.subject_id == subject.id).order_by(Unit.order)
    ).all()
    unit_by_norm: Dict[str, Unit] = {_norm_title(u.title): u for u in existing_units}
    next_unit_order = max((u.order for u in existing_units), default=0) + 1

    # Track all existing topic titles in matched units to detect duplicates
    for u_idx, unit_in in enumerate(payload.units):
        norm_u = _norm_title(unit_in.title)
        target_unit = unit_by_norm.get(norm_u)

        if target_unit is None:
            target_unit = Unit(
                subject_id=subject.id,
                title=unit_in.title.strip(),
                order=next_unit_order,
            )
            session.add(target_unit)
            session.flush()
            unit_by_norm[norm_u] = target_unit
            next_unit_order += 1
            added_units += 1
            existing_topic_norms: set[str] = set()
            next_topic_order = 1
        else:
            unit_topics = session.exec(select(Topic).where(Topic.unit_id == target_unit.id)).all()
            existing_topic_norms = {_norm_title(t.title) for t in unit_topics}
            next_topic_order = max((t.order for t in unit_topics), default=0) + 1

        for t_in in unit_in.topics:
            cleaned_t = t_in.title.strip()
            norm_t = _norm_title(cleaned_t)
            if not norm_t:
                continue
            if norm_t in existing_topic_norms:
                skipped_duplicates += 1
                continue
            new_topic = Topic(
                unit_id=target_unit.id,
                title=cleaned_t,
                description=t_in.description.strip() if t_in.description else None,
                order=next_topic_order,
            )
            session.add(new_topic)
            existing_topic_norms.add(norm_t)
            next_topic_order += 1
            added_topics += 1

    if payload.supplementary_sections is not None:
        existing_supp = _parse_supplementary(subject.supplementary_json)
        merged_supp = payload.supplementary_sections if payload.mode == "replace" else (existing_supp + payload.supplementary_sections)
        subject.supplementary_json = json.dumps(merged_supp, ensure_ascii=False)

    subject.updated_at = datetime.now(timezone.utc)
    session.add(subject)
    session.commit()
    session.refresh(subject)

    return SubjectImportSyllabusResponse(
        subject=build_subject_detail_read(subject),
        added_units=added_units,
        added_topics=added_topics,
        skipped_duplicates=skipped_duplicates,
    )
