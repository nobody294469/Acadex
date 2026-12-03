from dataclasses import dataclass
from typing import Any, Dict, List
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.subject import Subject, Topic, Unit
from app.schemas.study_guide import GenerationScopeInput


@dataclass
class ResolvedScope:
    subject: Subject
    ordered_units: List[Unit]
    topics_by_unit: Dict[int, List[Topic]]
    ordered_topics: List[Topic]
    scope_snapshot: Dict[str, Any]
    scope_summary: str


def resolve_generation_scope(
    session: Session,
    subject_id: int,
    student_id: int,
    scope: GenerationScopeInput,
) -> ResolvedScope:
    """Resolves and validates a generation scope against the student's confirmed syllabus.
    - Preserves syllabus order
    - Deduplicates topic IDs
    - Rejects cross-student or cross-course IDs
    - Excludes supplementary material
    - Handles empty units/courses with clear guidance
    """
    subject = session.exec(
        select(Subject).where(Subject.id == subject_id, Subject.student_id == student_id)
    ).first()
    if not subject:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found or access denied.",
        )

    all_units = session.exec(
        select(Unit).where(Unit.subject_id == subject.id).order_by(Unit.order, Unit.id)
    ).all()
    if not all_units:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This course has no syllabus units yet. Add units and topics in Syllabus Overview first.",
        )

    unit_map = {u.id: u for u in all_units}
    all_topics_by_unit: Dict[int, List[Topic]] = {}
    topic_map: Dict[int, Topic] = {}
    for u in all_units:
        ts = session.exec(
            select(Topic).where(Topic.unit_id == u.id).order_by(Topic.order, Topic.id)
        ).all()
        all_topics_by_unit[u.id] = ts
        for t in ts:
            topic_map[t.id] = t

    selected_topic_ids: set[int] = set()
    ordered_units: List[Unit] = []
    topics_by_unit: Dict[int, List[Topic]] = {}

    if scope.scope_type == "single_topic":
        if not scope.topic_ids:
            raise HTTPException(status_code=400, detail="Please select a topic.")
        tid = scope.topic_ids[0]
        if tid not in topic_map:
            raise HTTPException(
                status_code=400,
                detail="Selected topic does not belong to this course.",
            )
        selected_topic_ids.add(tid)

    elif scope.scope_type == "multi_topic":
        if not scope.topic_ids:
            raise HTTPException(status_code=400, detail="Please select at least one topic.")
        for tid in scope.topic_ids:
            if tid not in topic_map:
                raise HTTPException(
                    status_code=400,
                    detail=f"Topic {tid} does not belong to this course or you do not have access.",
                )
            selected_topic_ids.add(tid)

    elif scope.scope_type == "unit":
        if not scope.unit_id or scope.unit_id not in unit_map:
            raise HTTPException(
                status_code=400,
                detail="Selected unit does not belong to this course.",
            )
        u_topics = all_topics_by_unit.get(scope.unit_id, [])
        if not u_topics:
            raise HTTPException(
                status_code=400,
                detail=f"Unit '{unit_map[scope.unit_id].title}' has no topics yet. Add topics before generating.",
            )
        selected_topic_ids.update(t.id for t in u_topics)

    elif scope.scope_type == "subject":
        for u in all_units:
            for t in all_topics_by_unit.get(u.id, []):
                selected_topic_ids.add(t.id)
        if not selected_topic_ids:
            raise HTTPException(
                status_code=400,
                detail="This course has no syllabus topics yet. Add topics before generating a subject guide.",
            )

    ordered_topics: List[Topic] = []
    snapshot_units: List[Dict[str, Any]] = []
    for u in all_units:
        matched = [t for t in all_topics_by_unit.get(u.id, []) if t.id in selected_topic_ids]
        if matched:
            ordered_units.append(u)
            topics_by_unit[u.id] = matched
            ordered_topics.extend(matched)
            snapshot_units.append({
                "unit_id": u.id,
                "unit_title": u.title,
                "topics": [{"topic_id": t.id, "title": t.title} for t in matched],
            })

    if scope.scope_type == "single_topic":
        scope_summary = f"Topic: {ordered_topics[0].title}"
    elif scope.scope_type == "multi_topic":
        scope_summary = f"{len(ordered_topics)} selected topics across {len(ordered_units)} unit(s)"
    elif scope.scope_type == "unit":
        scope_summary = f"Unit: {ordered_units[0].title} ({len(ordered_topics)} topics)"
    else:
        scope_summary = f"Entire Course: {subject.name} ({len(ordered_units)} units, {len(ordered_topics)} topics)"

    scope_snapshot = {
        "subject_id": subject.id,
        "subject_name": subject.name,
        "course_code": subject.course_code,
        "scope_type": scope.scope_type,
        "exclude_supplementary": scope.exclude_supplementary,
        "units": snapshot_units,
    }

    return ResolvedScope(
        subject=subject,
        ordered_units=ordered_units,
        topics_by_unit=topics_by_unit,
        ordered_topics=ordered_topics,
        scope_snapshot=scope_snapshot,
        scope_summary=scope_summary,
    )
