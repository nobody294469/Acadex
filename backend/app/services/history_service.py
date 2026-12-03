from typing import List
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.attempt import ExamAttempt
from app.models.revision import RevisionSession
from app.models.learning import LearningSession
from app.models.note import Note
from app.schemas.history import ActivityItem, SubjectActivityTimelineResponse


class HistoryService:
    @staticmethod
    def get_subject_activity_timeline(
        session: Session,
        subject_id: int,
        student_id: int
    ) -> SubjectActivityTimelineResponse:
        """Deterministically aggregates student activity timeline across all study modules."""
        subject = session.get(Subject, subject_id)
        if not subject:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")
        if subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this subject")

        activities: List[ActivityItem] = []

        # 1. Exam attempts completed
        attempts = session.exec(
            select(ExamAttempt, Test)
            .join(Test, ExamAttempt.test_id == Test.id)
            .where(
                Test.subject_id == subject_id,
                ExamAttempt.student_id == student_id,
                ExamAttempt.submitted_at != None
            )
        ).all()
        for attempt, test in attempts:
            activities.append(
                ActivityItem(
                    id=f"attempt_{attempt.id}",
                    activity_type="test_completed",
                    title=f"Completed {test.difficulty.title()} Mock Test: {test.title}",
                    description=f"Submitted exam attempt with {test.total_questions} questions ({test.total_marks} marks).",
                    timestamp=attempt.submitted_at or attempt.started_at,
                    badge="Test",
                    badge_color="blue"
                )
            )

        # 2. Revision sessions
        revisions = session.exec(
            select(RevisionSession, Topic, Unit)
            .join(Topic, RevisionSession.topic_id == Topic.id)
            .join(Unit, Topic.unit_id == Unit.id)
            .where(
                RevisionSession.subject_id == subject_id,
                RevisionSession.student_id == student_id
            )
        ).all()
        for rev, top, unit in revisions:
            status_desc = "Completed targeted revision" if rev.status == "completed" else "Practiced revision material"
            activities.append(
                ActivityItem(
                    id=f"rev_{rev.id}",
                    activity_type="revised_topic",
                    title=f"Revised: {top.title}",
                    description=f"{status_desc} in {unit.title}.",
                    topic_id=top.id,
                    topic_title=top.title,
                    unit_title=unit.title,
                    timestamp=rev.updated_at,
                    badge="Revision",
                    badge_color="purple"
                )
            )

        # 3. Learning sessions with explanations
        learn_sessions = session.exec(
            select(LearningSession, Topic, Unit)
            .join(Topic, LearningSession.topic_id == Topic.id)
            .join(Unit, Topic.unit_id == Unit.id)
            .where(
                Unit.subject_id == subject_id,
                LearningSession.student_id == student_id,
                LearningSession.explanation != None
            )
        ).all()
        for ls, top, unit in learn_sessions:
            activities.append(
                ActivityItem(
                    id=f"learn_{ls.id}",
                    activity_type="studied_topic",
                    title=f"Studied {ls.mode.title()}: {top.title}",
                    description=f"Studied conceptual explanation in {unit.title}.",
                    topic_id=top.id,
                    topic_title=top.title,
                    unit_title=unit.title,
                    timestamp=ls.updated_at,
                    badge="Learn",
                    badge_color="amber"
                )
            )

        # 4. Study Notes
        notes = session.exec(
            select(Note, Unit)
            .join(Unit, Note.unit_id == Unit.id)
            .where(
                Note.subject_id == subject_id,
                Note.student_id == student_id
            )
        ).all()
        for n, unit in notes:
            activities.append(
                ActivityItem(
                    id=f"note_{n.id}",
                    activity_type="generated_notes",
                    title=f"Generated Note: {n.title}",
                    description=f"{n.note_type.replace('_', ' ').title()} study note in {unit.title}.",
                    topic_id=n.topic_id,
                    unit_title=unit.title,
                    timestamp=n.updated_at,
                    badge="Notes",
                    badge_color="emerald"
                )
            )

        # Sort all activities by timestamp descending
        activities.sort(key=lambda a: a.timestamp, reverse=True)

        return SubjectActivityTimelineResponse(
            subject_id=subject.id,
            subject_name=subject.name,
            activities=activities
        )
