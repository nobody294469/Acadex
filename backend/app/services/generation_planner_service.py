import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from sqlmodel import Session, select

from app.core.config import settings
from app.models.learning import LearningSession
from app.models.note import Note
from app.schemas.study_guide import (
    GenerationPreviewResponse,
    PlannedSectionInfo,
    StudyGuideCreateRequest,
)
from app.services.generation_scope_service import ResolvedScope
from app.services.syllabus_preprocessor import is_prompt_injection_line


_INCOMPATIBLE_INSTRUCTION_PATTERNS = [
    (r"(?i)\bignore\s+(?:the\s+)?syllabus\b", "Custom instructions cannot override the selected syllabus scope; staying anchored to selected topics."),
    (r"(?i)\bother\s+(?:subject|course)s?\b", "Custom instructions cannot pull content from unrelated courses; staying within this course."),
    (r"(?i)\bguarantee(?:d)?\s+(?:pass|marks|questions|paper)\b", "Study guides cannot guarantee exam outcomes or predict future question papers."),
]


def sanitize_custom_instruction(raw: Optional[str]) -> Tuple[Optional[str], List[str]]:
    if not raw or not raw.strip():
        return None, []
    warnings: List[str] = []
    safe_lines: List[str] = []
    for ln in raw.splitlines():
        s = ln.strip()
        if not s:
            continue
        if is_prompt_injection_line(s):
            warnings.append("Filtered unsafe instruction text while preserving valid study preferences.")
            continue
        for pat, msg in _INCOMPATIBLE_INSTRUCTION_PATTERNS:
            if re.search(pat, s) and msg not in warnings:
                warnings.append(msg)
        safe_lines.append(s)
    cleaned = " ".join(safe_lines).strip()
    return (cleaned[:800] if cleaned else None), warnings


def compute_time_adaptation(
    study_time_minutes: Optional[int],
    topics_count: int,
    detail_level: str,
) -> Tuple[str, str, int]:
    """Returns `(effective_detail_level, adaptation_note, batch_size)`."""
    if study_time_minutes is None:
        batch = 3 if detail_level == "concise" else 2
        return detail_level, "Standard syllabus depth with balanced explanations and examples.", batch

    mins_per_topic = study_time_minutes / max(1, topics_count)
    if study_time_minutes <= 20 or mins_per_topic < 4:
        note = (
            f"Compressed overview adapted for {study_time_minutes} min across {topics_count} topic(s): "
            "prioritizing definitions, key formulas, and common mistakes. "
            "Topics requiring deeper worked derivations are flagged for follow-up."
        )
        return "concise", note, 3
    if study_time_minutes <= 45:
        note = f"Focused {study_time_minutes}-minute session: emphasizing core concepts, key formulas, and exam-relevant distinctions."
        return ("concise" if detail_level == "concise" else "standard"), note, 2
    note = f"Extended {study_time_minutes}-minute study session: deeper explanations, worked examples, and conceptual nuances."
    return ("comprehensive" if detail_level != "concise" else "standard"), note, 2


def _find_compatible_saved_resource(
    session: Session,
    student_id: int,
    topic_id: int,
    material_type: str,
    study_purpose: str,
    format_or_mode: str,
    expected_provenance: str,
    has_custom_instruction: bool,
) -> Optional[Tuple[str, int]]:
    """Checks for an existing compatible Note or LearningSession without mixing mock/live provenance."""
    if has_custom_instruction:
        return None

    if material_type == "notes_guide":
        notes = session.exec(
            select(Note)
            .where(
                Note.student_id == student_id,
                Note.topic_id == topic_id,
                Note.provenance == expected_provenance,
            )
            .order_by(Note.updated_at.desc())
        ).all()
        for n in notes:
            if study_purpose == "quick_revision" and n.note_type != "quick_revision":
                continue
            if n.note_type == format_or_mode or format_or_mode in ("detailed", "standard"):
                return "note", n.id
    else:
        sessions = session.exec(
            select(LearningSession)
            .where(
                LearningSession.student_id == student_id,
                LearningSession.topic_id == topic_id,
                LearningSession.provenance == expected_provenance,
            )
            .order_by(LearningSession.updated_at.desc())
        ).all()
        for ls in sessions:
            if study_purpose == "exam_prep" and ls.mode == "simple":
                continue
            if ls.explanation and (ls.mode == format_or_mode or format_or_mode in ("simple", "detailed")):
                return "learning_session", ls.id
    return None


@dataclass
class PlannedGuide:
    preview: GenerationPreviewResponse
    cleaned_instruction: Optional[str]
    effective_detail_level: str
    call_budget: int
    token_budget: int


def build_generation_plan(
    session: Session,
    student_id: int,
    resolved: ResolvedScope,
    request: StudyGuideCreateRequest,
) -> PlannedGuide:
    """Deterministically plans bounded sections, reuse opportunities, and conservative budgets."""
    cleaned_instr, warnings = sanitize_custom_instruction(request.custom_instruction)
    topics_count = len(resolved.ordered_topics)

    effective_detail, time_note, batch_size = compute_time_adaptation(
        request.study_time_minutes,
        topics_count,
        request.detail_level,
    )
    if request.study_time_minutes is not None and request.study_time_minutes <= 20 and topics_count >= 5:
        warnings.append(
            f"{request.study_time_minutes} minutes is tight for {topics_count} topics; generating a compressed overview rather than omitting syllabus topics."
        )

    is_mock_mode = settings.AI_MODE.lower() == "mock"
    expected_prov = "mock" if is_mock_mode else "ai_live"

    planned_sections: List[PlannedSectionInfo] = []
    section_order = 1
    reusable_count = 0
    new_gen_count = 0

    for unit in resolved.ordered_units:
        unit_topics = resolved.topics_by_unit[unit.id]
        # Chunk unit topics into bounded batches
        for i in range(0, len(unit_topics), batch_size):
            batch = unit_topics[i : i + batch_size]
            reused_src: Optional[Tuple[str, int]] = None

            if (
                request.reuse_strategy == "reuse_compatible"
                and len(batch) == 1
            ):
                reused_src = _find_compatible_saved_resource(
                    session=session,
                    student_id=student_id,
                    topic_id=batch[0].id,
                    material_type=request.material_type,
                    study_purpose=request.study_purpose,
                    format_or_mode=request.format_or_mode,
                    expected_provenance=expected_prov,
                    has_custom_instruction=bool(cleaned_instr),
                )

            action = "reuse" if reused_src else "generate"
            if action == "reuse":
                reusable_count += 1
            else:
                new_gen_count += 1

            sec_title = (
                f"{unit.title}: {batch[0].title}"
                if len(batch) == 1
                else f"{unit.title} — Part {(i // batch_size) + 1} ({len(batch)} topics)"
            )
            planned_sections.append(
                PlannedSectionInfo(
                    section_order=section_order,
                    unit_id=unit.id,
                    unit_title=unit.title,
                    title=sec_title[:255],
                    topic_ids=[t.id for t in batch],
                    topic_titles=[t.title for t in batch],
                    action=action,
                    compatible_source_type=reused_src[0] if reused_src else None,
                    compatible_source_id=reused_src[1] if reused_src else None,
                )
            )
            section_order += 1

    # Conservative call & token estimates
    estimated_calls = new_gen_count
    tokens_per_section = 950 if effective_detail == "concise" else (1400 if effective_detail == "standard" else 1900)
    estimated_tokens = estimated_calls * tokens_per_section

    call_budget = max(1, estimated_calls + 2)
    token_budget = max(2000, estimated_tokens + 2000)

    may_pause = False
    if is_mock_mode:
        allowance_summary = "Demo Mode (mock academic engine; no external quota consumed)."
    else:
        from app.services.ai.quota_manager import AIQuotaManager

        snap = AIQuotaManager.get_student_quota_snapshot(session, student_id)
        allowance_summary = (
            f"Remaining local allowance: {snap['hourly_remaining']}/{snap['hourly_limit']} ops/hr · "
            f"{snap['daily_ops_remaining']}/{snap['daily_ops_limit']} ops/day · "
            f"{snap['daily_tokens_remaining']:,} tokens/day."
        )
        if (
            estimated_calls > snap["hourly_remaining"]
            or estimated_calls > snap["daily_ops_remaining"]
            or estimated_tokens > snap["daily_tokens_remaining"]
        ):
            may_pause = True
            next_txt = snap.get("next_available_text") or "when rolling quota resets"
            warnings.append(
                f"Planned job (~{estimated_calls} requests, ~{estimated_tokens:,} tokens) exceeds remaining local allowance "
                f"and may pause partway (completed sections save automatically; resume {next_txt}, or choose a smaller topic scope)."
            )
        if (settings.AI_MODE or "mock").strip().lower() == "restricted_dev_live" and request.scope.scope_type == "subject":
            warnings.append(
                "Entire-course live generation is disabled in restricted_dev_live mode. Select a single unit or specific topics."
            )

    preview = GenerationPreviewResponse(
        subject_id=resolved.subject.id,
        subject_name=resolved.subject.name,
        scope_type=request.scope.scope_type,
        scope_summary=resolved.scope_summary,
        units_count=len(resolved.ordered_units),
        topics_count=topics_count,
        material_type=request.material_type,
        study_purpose=request.study_purpose,
        format_or_mode=request.format_or_mode,
        detail_level=effective_detail,
        time_adaptation_note=time_note,
        reusable_sections_count=reusable_count,
        new_generation_sections_count=new_gen_count,
        planned_sections=planned_sections,
        estimated_calls=estimated_calls,
        estimated_tokens=estimated_tokens,
        may_pause_for_quota=may_pause,
        usage_allowance_summary=allowance_summary,
        warnings=warnings,
    )

    return PlannedGuide(
        preview=preview,
        cleaned_instruction=cleaned_instr,
        effective_detail_level=effective_detail,
        call_budget=call_budget,
        token_budget=token_budget,
    )
