"""Progress and Activity Tracking Service for Phase 7.3.

Records deduplicated student activity events and maintains explicit
topic-level learning statuses separately from assessment proficiency.
Zero AI/LLM calls.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, Optional
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.progress import StudentActivity, TopicProgress, TopicLearningStatus
from app.models.subject import Subject, Unit, Topic


class ProgressService:
    @staticmethod
    def record_activity(
        session: Session,
        student_id: int,
        activity_type: str,
        title: str,
        description: Optional[str] = None,
        subject_id: Optional[int] = None,
        unit_id: Optional[int] = None,
        topic_id: Optional[int] = None,
        entity_type: Optional[str] = None,
        entity_id: Optional[int] = None,
        dedupe_key: Optional[str] = None,
        dedupe_window_seconds: int = 300,
        metadata_json: Optional[str] = None,
    ) -> StudentActivity:
        now = datetime.now(timezone.utc)
        if dedupe_key:
            cutoff = now - timedelta(seconds=dedupe_window_seconds)
            existing = session.exec(
                select(StudentActivity)
                .where(
                    StudentActivity.student_id == student_id,
                    StudentActivity.dedupe_key == dedupe_key,
                    StudentActivity.created_at >= cutoff,
                )
                .order_by(StudentActivity.created_at.desc())
            ).first()
            if existing:
                return existing

        activity = StudentActivity(
            student_id=student_id,
            subject_id=subject_id,
            unit_id=unit_id,
            topic_id=topic_id,
            activity_type=activity_type,
            entity_type=entity_type,
            entity_id=entity_id,
            title=title,
            description=description,
            source_origin="recorded",
            dedupe_key=dedupe_key,
            metadata_json=metadata_json,
            created_at=now,
        )
        session.add(activity)
        session.commit()
        session.refresh(activity)
        return activity

    @staticmethod
    def _resolve_topic_hierarchy(session: Session, topic_id: int, student_id: int) -> tuple[Topic, Unit, Subject]:
        topic = session.get(Topic, topic_id)
        if not topic:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
        unit = session.get(Unit, topic.unit_id)
        if not unit:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found.")
        subject = session.get(Subject, unit.subject_id)
        if not subject or subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this topic.")
        return topic, unit, subject

    @staticmethod
    def get_or_create_topic_progress(
        session: Session,
        student_id: int,
        topic_id: int,
        subject_id: Optional[int] = None,
        unit_id: Optional[int] = None,
    ) -> TopicProgress:
        progress = session.exec(
            select(TopicProgress).where(
                TopicProgress.student_id == student_id,
                TopicProgress.topic_id == topic_id,
            )
        ).first()
        if progress:
            return progress

        if subject_id is None or unit_id is None:
            _, unit, subject = ProgressService._resolve_topic_hierarchy(session, topic_id, student_id)
            subject_id = subject.id
            unit_id = unit.id

        now = datetime.now(timezone.utc)
        progress = TopicProgress(
            student_id=student_id,
            subject_id=subject_id,
            unit_id=unit_id,
            topic_id=topic_id,
            learning_status=TopicLearningStatus.NOT_STARTED,
            updated_at=now,
        )
        session.add(progress)
        session.commit()
        session.refresh(progress)
        return progress

    @staticmethod
    def mark_topic_studied(
        session: Session,
        student_id: int,
        topic_id: int,
        studied: bool = True,
    ) -> TopicProgress:
        topic, unit, subject = ProgressService._resolve_topic_hierarchy(session, topic_id, student_id)
        progress = ProgressService.get_or_create_topic_progress(
            session, student_id, topic_id, subject_id=subject.id, unit_id=unit.id
        )
        now = datetime.now(timezone.utc)
        progress.is_marked_studied = studied
        progress.marked_studied_at = now if studied else None
        progress.last_activity_at = now
        progress.updated_at = now

        if studied:
            if progress.learning_status in (
                TopicLearningStatus.NOT_STARTED,
                TopicLearningStatus.IN_PROGRESS,
            ):
                progress.learning_status = TopicLearningStatus.EXPLICITLY_STUDIED
        else:
            if progress.learning_status == TopicLearningStatus.EXPLICITLY_STUDIED:
                progress.learning_status = (
                    TopicLearningStatus.IN_PROGRESS
                    if (progress.has_learning_session or progress.has_notes)
                    else TopicLearningStatus.NOT_STARTED
                )

        session.add(progress)
        session.commit()
        session.refresh(progress)

        action_label = "Marked topic as studied" if studied else "Unmarked topic as studied"
        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="topic_marked_studied",
            title=f"{action_label}: {topic.title}",
            description=f"{subject.name} • {unit.title}",
            subject_id=subject.id,
            unit_id=unit.id,
            topic_id=topic.id,
            entity_type="topic",
            entity_id=topic.id,
            dedupe_key=f"mark_studied:{student_id}:{topic.id}:{studied}",
            dedupe_window_seconds=60,
        )
        return progress

    @staticmethod
    def on_learning_session_created(
        session: Session,
        student_id: int,
        subject_id: int,
        unit_id: int,
        topic_id: int,
        session_id: int,
        topic_title: str,
        mode: str,
    ) -> None:
        progress = ProgressService.get_or_create_topic_progress(
            session, student_id, topic_id, subject_id=subject_id, unit_id=unit_id
        )
        now = datetime.now(timezone.utc)
        progress.has_learning_session = True
        progress.last_activity_at = now
        progress.updated_at = now
        if progress.learning_status == TopicLearningStatus.NOT_STARTED:
            progress.learning_status = TopicLearningStatus.IN_PROGRESS
        session.add(progress)
        session.commit()

        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="topic_learned",
            title=f"Studied ({mode}): {topic_title}",
            subject_id=subject_id,
            unit_id=unit_id,
            topic_id=topic_id,
            entity_type="learning_session",
            entity_id=session_id,
            dedupe_key=f"learn:{student_id}:{topic_id}:{session_id}",
            dedupe_window_seconds=300,
        )

    @staticmethod
    def on_understanding_check_answered(
        session: Session,
        student_id: int,
        subject_id: int,
        unit_id: int,
        topic_id: int,
        check_id: int,
        is_correct: bool,
        topic_title: str,
    ) -> None:
        progress = ProgressService.get_or_create_topic_progress(
            session, student_id, topic_id, subject_id=subject_id, unit_id=unit_id
        )
        now = datetime.now(timezone.utc)
        progress.has_learning_session = True
        progress.last_activity_at = now
        progress.updated_at = now
        if progress.learning_status in (
            TopicLearningStatus.NOT_STARTED,
            TopicLearningStatus.IN_PROGRESS,
        ):
            progress.learning_status = TopicLearningStatus.PRACTICED if is_correct else TopicLearningStatus.IN_PROGRESS
        session.add(progress)
        session.commit()

        outcome_txt = "Correct" if is_correct else "Needs review"
        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="understanding_check_answered",
            title=f"Understanding Check ({outcome_txt}): {topic_title}",
            subject_id=subject_id,
            unit_id=unit_id,
            topic_id=topic_id,
            entity_type="understanding_check",
            entity_id=check_id,
            dedupe_key=f"check:{student_id}:{check_id}",
            dedupe_window_seconds=3600,
        )

    @staticmethod
    def on_note_event(
        session: Session,
        student_id: int,
        subject_id: int,
        unit_id: int,
        topic_id: Optional[int],
        note_id: int,
        note_title: str,
        activity_type: str = "topic_notes_generated",
    ) -> None:
        if topic_id:
            progress = ProgressService.get_or_create_topic_progress(
                session, student_id, topic_id, subject_id=subject_id, unit_id=unit_id
            )
            now = datetime.now(timezone.utc)
            progress.has_notes = True
            progress.last_activity_at = now
            progress.updated_at = now
            if progress.learning_status == TopicLearningStatus.NOT_STARTED:
                progress.learning_status = TopicLearningStatus.IN_PROGRESS
            session.add(progress)
            session.commit()

        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type=activity_type,
            title=f"{'Generated' if activity_type == 'topic_notes_generated' else 'Opened'} Notes: {note_title}",
            subject_id=subject_id,
            unit_id=unit_id,
            topic_id=topic_id,
            entity_type="note",
            entity_id=note_id,
            dedupe_key=f"{activity_type}:{student_id}:{note_id}",
            dedupe_window_seconds=300,
        )

    @staticmethod
    def on_test_started(
        session: Session,
        student_id: int,
        subject_id: int,
        test_id: int,
        attempt_id: int,
        test_title: str,
    ) -> None:
        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="test_started",
            title=f"Started Exam: {test_title}",
            subject_id=subject_id,
            entity_type="attempt",
            entity_id=attempt_id,
            dedupe_key=f"test_started:{student_id}:{attempt_id}",
            dedupe_window_seconds=3600,
        )

    @staticmethod
    def on_test_evaluated(
        session: Session,
        student_id: int,
        subject_id: int,
        test_id: int,
        attempt_id: int,
        test_title: str,
        percentage: float,
        topic_stats: Dict[int, Dict[str, float]],
    ) -> None:
        now = datetime.now(timezone.utc)
        for topic_id, stats in topic_stats.items():
            topic = session.get(Topic, topic_id)
            if not topic:
                continue
            progress = ProgressService.get_or_create_topic_progress(
                session, student_id, topic_id, subject_id=subject_id, unit_id=topic.unit_id
            )
            progress.last_activity_at = now
            progress.updated_at = now
            score_pct = stats.get("score_percentage", 0.0)
            q_count = stats.get("evaluated_count", 0)
            if q_count >= 2 and score_pct < 60.0:
                progress.learning_status = TopicLearningStatus.NEEDS_REVISION
            elif q_count >= 3 and score_pct >= 70.0:
                progress.learning_status = TopicLearningStatus.DEMONSTRATED_PROFICIENCY
            elif progress.learning_status in (
                TopicLearningStatus.NOT_STARTED,
                TopicLearningStatus.IN_PROGRESS,
                TopicLearningStatus.EXPLICITLY_STUDIED,
                TopicLearningStatus.NEEDS_REVISION,
            ):
                progress.learning_status = TopicLearningStatus.PRACTICED
            session.add(progress)
        session.commit()

        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="test_evaluated",
            title=f"Completed Exam: {test_title} ({round(percentage, 1)}%)",
            subject_id=subject_id,
            entity_type="attempt",
            entity_id=attempt_id,
            dedupe_key=f"test_evaluated:{student_id}:{attempt_id}",
            dedupe_window_seconds=3600,
        )

    @staticmethod
    def on_revision_event(
        session: Session,
        student_id: int,
        subject_id: int,
        unit_id: int,
        topic_id: int,
        revision_id: int,
        topic_title: str,
        completed: bool = False,
    ) -> None:
        progress = ProgressService.get_or_create_topic_progress(
            session, student_id, topic_id, subject_id=subject_id, unit_id=unit_id
        )
        now = datetime.now(timezone.utc)
        progress.has_revision = True
        progress.last_activity_at = now
        progress.updated_at = now
        if completed:
            progress.last_revised_at = now
            # Note: Revision completion does NOT auto-clear weakness; only subsequent
            # evaluation performance can promote NEEDS_REVISION -> PRACTICED/DEMONSTRATED_PROFICIENCY.
        elif progress.learning_status == TopicLearningStatus.NOT_STARTED:
            progress.learning_status = TopicLearningStatus.IN_PROGRESS
        session.add(progress)
        session.commit()

        act_type = "revision_completed" if completed else "revision_started"
        verb = "Completed Revision" if completed else "Started Revision"
        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type=act_type,
            title=f"{verb}: {topic_title}",
            subject_id=subject_id,
            unit_id=unit_id,
            topic_id=topic_id,
            entity_type="revision_session",
            entity_id=revision_id,
            dedupe_key=f"{act_type}:{student_id}:{revision_id}",
            dedupe_window_seconds=300,
        )
