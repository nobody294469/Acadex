import html
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.config import settings
from app.models.learning import LearningSession
from app.models.note import Note
from app.models.progress import StudentActivity
from app.models.student import Student
from app.models.study_guide import (
    GenerationJob,
    StudyGuide,
    StudyGuideMessage,
    StudyGuideSection,
)
from app.prompts.explain_topic import FOLLOW_UP_SYSTEM_PROMPT
from app.prompts.study_guide_generation import (
    SECTION_RESPONSE_SCHEMA,
    STUDY_GUIDE_SYSTEM_PROMPT,
    build_study_guide_section_prompt,
)
from app.schemas.learn import FollowUpResponse
from app.schemas.study_guide import (
    GenerationJobRead,
    GenerationPreviewResponse,
    StudyGuideCreateRequest,
    StudyGuideDetailRead,
    StudyGuideFollowUpRequest,
    StudyGuideMessageRead,
    StudyGuideSectionContent,
    StudyGuideSectionRead,
    StudyGuideSectionUpdateRequest,
    StudyGuideSummaryRead,
    TopicContentBlock,
)
from app.services.ai.errors import AIError, AIRateLimitError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.types import AIOperationContext, EducationalTaskCategory
from app.services.generation_planner_service import build_generation_plan
from app.services.generation_scope_service import resolve_generation_scope


def _safe_json_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _record_guide_activity(
    session: Session,
    student_id: int,
    subject_id: int,
    activity_type: str,
    title: str,
    description: str,
    guide_id: int,
) -> None:
    """Records StudentActivity without inflating TopicProgress mastery or studied counts."""
    act = StudentActivity(
        student_id=student_id,
        subject_id=subject_id,
        activity_type=activity_type,
        title=title[:255],
        description=description[:500],
        entity_type="study_guide",
        entity_id=guide_id,
        source_origin="manual",
        created_at=datetime.now(timezone.utc),
    )
    session.add(act)


def _convert_saved_resource_to_section_content(
    session: Session,
    section: StudyGuideSection,
    source_type: str,
    source_id: int,
) -> Optional[Tuple[StudyGuideSectionContent, str, Optional[str], Optional[str]]]:
    topic_ids = _safe_json_loads(section.topic_ids_json, [])
    topic_titles = _safe_json_loads(section.topic_titles_json, [])
    tid = topic_ids[0] if topic_ids else 0
    ttitle = topic_titles[0] if topic_titles else section.title

    if source_type == "note":
        note = session.get(Note, source_id)
        if not note:
            return None
        parsed = _safe_json_loads(note.content_json, {})
        summary = parsed.get("summary") or f"Saved study notes for {ttitle}."
        sec_texts = [
            f"{s.get('heading', '')}: {s.get('content', '')}".strip()
            for s in parsed.get("sections", [])
        ]
        defs = [
            f"{d.get('term', '')}: {d.get('definition', '')}".strip()
            for d in parsed.get("definitions", [])
        ]
        forms = [
            f"{f.get('name', '')}: {f.get('formula', '')}".strip()
            for f in parsed.get("formulas", [])
        ]
        takeaways = parsed.get("key_takeaways", [])
        block = TopicContentBlock(
            topic_id=tid,
            topic_title=ttitle,
            explanation="\n\n".join(sec_texts) or summary,
            definitions=defs,
            formulas=forms,
            key_points=takeaways,
        )
        content = StudyGuideSectionContent(
            section_title=section.title,
            overview=summary,
            topic_blocks=[block],
        )
        return content, note.provenance, note.provider, note.model

    if source_type == "learning_session":
        ls = session.get(LearningSession, source_id)
        if not ls or not ls.explanation:
            return None
        parsed = _safe_json_loads(ls.explanation, {})
        overview = parsed.get("overview") or f"Saved explanation for {ttitle}."
        sec_texts = [
            f"{s.get('heading', '')}: {s.get('content', '')}".strip()
            for s in parsed.get("sections", [])
        ]
        examples = [
            f"{e.get('title', '')}: {e.get('description', '')}".strip()
            for e in parsed.get("examples", [])
        ]
        block = TopicContentBlock(
            topic_id=tid,
            topic_title=ttitle,
            explanation="\n\n".join(sec_texts) or overview,
            examples=examples,
            key_points=parsed.get("key_points", []),
        )
        content = StudyGuideSectionContent(
            section_title=section.title,
            overview=overview,
            topic_blocks=[block],
        )
        return content, ls.provenance, ls.provider, ls.model

    return None


def _validate_section_content(
    content: StudyGuideSectionContent,
    expected_topic_ids: List[int],
    expected_topic_titles: List[str],
    unit_title: str = "",
    is_mock: bool = False,
) -> StudyGuideSectionContent:
    """Validates structural completeness, topic order, and prevents silent omissions/duplicates,
    placeholder filler in live mode, and cross-method contamination.
    """
    if not content.topic_blocks:
        raise ValueError("Generated section contained zero topic blocks.")

    by_id: Dict[int, TopicContentBlock] = {}
    for blk in content.topic_blocks:
        if blk.topic_id in expected_topic_ids and blk.topic_id not in by_id:
            by_id[blk.topic_id] = blk

    ordered_blocks: List[TopicContentBlock] = []
    for idx, tid in enumerate(expected_topic_ids):
        if tid in by_id:
            ordered_blocks.append(by_id[tid])
        elif idx < len(content.topic_blocks):
            # Re-anchor positional block if model drifted ID slightly
            b = content.topic_blocks[idx]
            ordered_blocks.append(
                TopicContentBlock(
                    topic_id=tid,
                    topic_title=expected_topic_titles[idx],
                    explanation=b.explanation,
                    definitions=b.definitions,
                    formulas=b.formulas,
                    examples=b.examples,
                    common_mistakes=b.common_mistakes,
                    key_points=b.key_points,
                )
            )
        else:
            raise ValueError(f"Generated section omitted required topic ID {tid}.")

    unit_low = unit_title.lower()
    is_greedy_unit = "greedy" in unit_low and not any(k in unit_low for k in ("dynamic", "dp", "0/1", "branch"))
    for blk in ordered_blocks:
        blk_text = " ".join([
            blk.explanation or "",
            *blk.definitions,
            *blk.formulas,
            *blk.examples,
            *blk.common_mistakes,
            *blk.key_points,
        ]).lower()
        primary_text = " ".join([
            blk.explanation or "",
            *blk.formulas,
            *blk.examples,
        ]).lower()
        if not is_mock and "[mock placeholder]" in blk_text:
            raise ValueError(f"Generated live content for '{blk.topic_title}' contained placeholder text.")
        has_dp_signature = "dp[i][w]" in primary_text or "o(nw)" in primary_text
        has_greedy_knapsack = any(k in primary_text for k in ("fractional", "profit-to-weight", "value-to-weight", "p_i / w_i", "p_i/w_i", "greedy"))
        if is_greedy_unit and "0/1" not in blk.topic_title.lower() and has_dp_signature and not has_greedy_knapsack:
            raise ValueError(
                f"Cross-method contamination detected in '{blk.topic_title}': Dynamic Programming 0/1 Knapsack recurrence found inside a Greedy unit."
            )

    content.topic_blocks = ordered_blocks
    return content


def _to_section_read(sec: StudyGuideSection) -> StudyGuideSectionRead:
    content_raw = _safe_json_loads(sec.content_json, None)
    content_obj = StudyGuideSectionContent.model_validate(content_raw) if content_raw else None
    return StudyGuideSectionRead(
        id=sec.id,
        guide_id=sec.guide_id,
        unit_id=sec.unit_id,
        unit_title=sec.unit_title,
        section_order=sec.section_order,
        title=sec.title,
        topic_ids=_safe_json_loads(sec.topic_ids_json, []),
        topic_titles=_safe_json_loads(sec.topic_titles_json, []),
        status=sec.status,
        content=content_obj,
        source_note_id=sec.source_note_id,
        source_learning_session_id=sec.source_learning_session_id,
        is_edited=sec.is_edited,
        provenance=sec.provenance,
        provider=sec.provider,
        model=sec.model,
        error_message=sec.error_message,
        created_at=sec.created_at,
        updated_at=sec.updated_at,
    )


def _extract_scope_ids(scope_snapshot_json: Optional[str]) -> Tuple[List[int], List[int]]:
    snap = _safe_json_loads(scope_snapshot_json, {})
    unit_ids: List[int] = []
    topic_ids: List[int] = []
    for u in (snap.get("units") or []):
        uid = u.get("unit_id")
        if isinstance(uid, int) and uid not in unit_ids:
            unit_ids.append(uid)
        for t in (u.get("topics") or []):
            tid = t.get("topic_id")
            if isinstance(tid, int) and tid not in topic_ids:
                topic_ids.append(tid)
    return unit_ids, topic_ids


def _to_guide_detail_read(session: Session, guide: StudyGuide) -> StudyGuideDetailRead:
    sections = session.exec(
        select(StudyGuideSection)
        .where(StudyGuideSection.guide_id == guide.id)
        .order_by(StudyGuideSection.section_order)
    ).all()
    latest_job = session.exec(
        select(GenerationJob)
        .where(GenerationJob.guide_id == guide.id)
        .order_by(GenerationJob.created_at.desc())
    ).first()
    from app.services.grounding_service import enrich_citations_with_live_status, parse_json_list
    unit_ids, topic_ids = _extract_scope_ids(guide.scope_snapshot_json)
    return StudyGuideDetailRead(
        id=guide.id,
        subject_id=guide.subject_id,
        material_type=guide.material_type,
        title=guide.title,
        scope_type=guide.scope_type,
        study_purpose=guide.study_purpose,
        format_or_mode=guide.format_or_mode,
        detail_level=guide.detail_level,
        study_time_minutes=guide.study_time_minutes,
        status=guide.status,
        total_sections=guide.total_sections,
        completed_sections=guide.completed_sections,
        is_edited=guide.is_edited,
        provenance=guide.provenance,
        provider=guide.provider,
        model=guide.model,
        grounding_mode=getattr(guide, "grounding_mode", "syllabus_only"),
        selected_material_ids=parse_json_list(getattr(guide, "selected_material_ids_json", None)),
        citations=enrich_citations_with_live_status(session, getattr(guide, "citations_json", None)),
        grounding_warnings=parse_json_list(getattr(guide, "grounding_warnings_json", None)),
        unit_ids=unit_ids,
        topic_ids=topic_ids,
        created_at=guide.created_at,
        updated_at=guide.updated_at,
        scope_snapshot=_safe_json_loads(guide.scope_snapshot_json, {}),
        custom_instruction=guide.custom_instruction,
        sections=[_to_section_read(s) for s in sections],
        latest_job=GenerationJobRead.model_validate(latest_job) if latest_job else None,
    )


class StudyGuideService:
    @staticmethod
    def preview_plan(
        session: Session,
        student: Student,
        request: StudyGuideCreateRequest,
    ) -> GenerationPreviewResponse:
        resolved = resolve_generation_scope(
            session=session,
            subject_id=request.subject_id,
            student_id=student.id,
            scope=request.scope,
        )
        planned = build_generation_plan(
            session=session,
            student_id=student.id,
            resolved=resolved,
            request=request,
        )
        return planned.preview

    @classmethod
    async def create_and_generate(
        cls,
        session: Session,
        student: Student,
        request: StudyGuideCreateRequest,
    ) -> StudyGuideDetailRead:
        if (
            (settings.AI_MODE or "mock").strip().lower() == "restricted_dev_live"
            and request.scope.scope_type == "subject"
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Entire-course live generation is disabled in restricted_dev_live mode to protect your daily AI budget. Please generate one unit at a time.",
            )
        resolved = resolve_generation_scope(
            session=session,
            subject_id=request.subject_id,
            student_id=student.id,
            scope=request.scope,
        )
        planned = build_generation_plan(
            session=session,
            student_id=student.id,
            resolved=resolved,
            request=request,
        )
        preview = planned.preview

        default_title = (
            f"{resolved.subject.name} — {preview.scope_summary}"
            if len(preview.scope_summary) < 80
            else f"{resolved.subject.name} Study Guide"
        )
        guide = StudyGuide(
            student_id=student.id,
            subject_id=resolved.subject.id,
            material_type=request.material_type,
            title=(request.title.strip() if request.title else default_title)[:255],
            scope_type=request.scope.scope_type,
            scope_snapshot_json=json.dumps(resolved.scope_snapshot, ensure_ascii=False),
            study_purpose=request.study_purpose,
            format_or_mode=request.format_or_mode,
            detail_level=planned.effective_detail_level,
            study_time_minutes=request.study_time_minutes,
            custom_instruction=planned.cleaned_instruction,
            status="running",
            total_sections=len(preview.planned_sections),
            completed_sections=0,
            provenance="pending",
            grounding_mode=getattr(request, "grounding_mode", "syllabus_only") or "syllabus_only",
            selected_material_ids_json=json.dumps(request.selected_material_ids) if getattr(request, "selected_material_ids", None) is not None else None,
        )
        session.add(guide)
        session.flush()

        for ps in preview.planned_sections:
            sec = StudyGuideSection(
                guide_id=guide.id,
                unit_id=ps.unit_id,
                unit_title=ps.unit_title,
                section_order=ps.section_order,
                title=ps.title,
                topic_ids_json=json.dumps(ps.topic_ids),
                topic_titles_json=json.dumps(ps.topic_titles, ensure_ascii=False),
                status="pending",
                source_note_id=ps.compatible_source_id if ps.compatible_source_type == "note" else None,
                source_learning_session_id=(
                    ps.compatible_source_id if ps.compatible_source_type == "learning_session" else None
                ),
            )
            session.add(sec)

        job = GenerationJob(
            student_id=student.id,
            subject_id=resolved.subject.id,
            guide_id=guide.id,
            status="running",
            plan_json=preview.model_dump_json(),
            call_budget=planned.call_budget,
            calls_used=0,
            token_budget=planned.token_budget,
            tokens_used=0,
            total_sections=len(preview.planned_sections),
        )
        session.add(job)
        session.commit()
        session.refresh(guide)
        session.refresh(job)

        await cls._execute_pending_sections(
            session=session,
            student=student,
            guide=guide,
            job=job,
            subject_name=resolved.subject.name,
            simulate_quota_after_sections=request.simulate_quota_after_sections,
            simulate_fail_section_order=request.simulate_fail_section_order,
        )

        act_type = "unit_notes_generated" if guide.material_type == "notes_guide" else "study_guide_created"
        _record_guide_activity(
            session=session,
            student_id=student.id,
            subject_id=resolved.subject.id,
            activity_type=act_type,
            title=f"Generated {guide.title}",
            description=f"{guide.completed_sections}/{guide.total_sections} sections ready ({guide.status}).",
            guide_id=guide.id,
        )
        session.commit()
        session.refresh(guide)
        return _to_guide_detail_read(session, guide)

    @classmethod
    async def _execute_pending_sections(
        cls,
        session: Session,
        student: Student,
        guide: StudyGuide,
        job: GenerationJob,
        subject_name: str,
        simulate_quota_after_sections: Optional[int] = None,
        simulate_fail_section_order: Optional[int] = None,
    ) -> None:
        is_mock = settings.AI_MODE.lower() == "mock"
        sections = session.exec(
            select(StudyGuideSection)
            .where(StudyGuideSection.guide_id == guide.id)
            .order_by(StudyGuideSection.section_order)
        ).all()

        generated_in_this_run = 0
        task_cat = (
            EducationalTaskCategory.NOTES_GENERATION
            if guide.material_type == "notes_guide"
            else EducationalTaskCategory.DETAILED_EXPLANATION
        )

        for sec in sections:
            if sec.status in ("completed", "reused"):
                continue

            session.refresh(job)
            if job.cancel_requested or job.status == "cancelled":
                sec.status = "cancelled"
                session.add(sec)
                continue

            # 1. Reuse compatible saved resource if planned
            if sec.source_note_id or sec.source_learning_session_id:
                src_type = "note" if sec.source_note_id else "learning_session"
                src_id = sec.source_note_id or sec.source_learning_session_id
                reused = _convert_saved_resource_to_section_content(session, sec, src_type, src_id)
                if reused:
                    content_obj, prov, provider, model = reused
                    sec.content_json = content_obj.model_dump_json()
                    sec.status = "reused"
                    sec.provenance = prov
                    sec.provider = provider
                    sec.model = model
                    sec.updated_at = datetime.now(timezone.utc)
                    job.reused_sections += 1
                    job.completed_sections += 1
                    guide.completed_sections += 1
                    session.add(sec)
                    session.add(job)
                    session.add(guide)
                    session.commit()
                    continue

            # 2. Check cumulative operation budgets & simulated quota pause
            if (
                job.calls_used >= job.call_budget
                or job.tokens_used >= job.token_budget
                or (
                    is_mock
                    and simulate_quota_after_sections is not None
                    and generated_in_this_run >= simulate_quota_after_sections
                )
            ):
                job.status = "paused_quota"
                job.error_message = (
                    "Generation paused due to quota or operation budget limits. "
                    "Completed sections are saved and ready to study; resume anytime."
                )
                guide.status = "paused_quota"
                session.add(job)
                session.add(guide)
                session.commit()
                return

            # 3. Simulated failure check (mock mode only)
            if is_mock and simulate_fail_section_order is not None and sec.section_order == simulate_fail_section_order:
                sec.status = "failed"
                sec.error_message = "Simulated provider failure on this section."
                sec.updated_at = datetime.now(timezone.utc)
                job.status = "partially_completed" if guide.completed_sections > 0 else "failed"
                job.error_message = sec.error_message
                guide.status = job.status
                session.add(sec)
                session.add(job)
                session.add(guide)
                session.commit()
                return

            # 4. Execute through centralized AIExecutionController
            topic_ids = _safe_json_loads(sec.topic_ids_json, [])
            topic_titles = _safe_json_loads(sec.topic_titles_json, [])
            topics_payload = [
                {"id": tid, "title": topic_titles[i] if i < len(topic_titles) else f"Topic {tid}"}
                for i, tid in enumerate(topic_ids)
            ]
            prompt = build_study_guide_section_prompt(
                subject_name=subject_name,
                unit_title=sec.unit_title,
                topics=topics_payload,
                material_type=guide.material_type,
                study_purpose=guide.study_purpose,
                format_or_mode=guide.format_or_mode,
                detail_level=guide.detail_level,
                study_time_minutes=guide.study_time_minutes,
                custom_instruction=guide.custom_instruction,
            )

            from app.services.grounding_service import (
                build_grounding_prompt_block,
                normalize_grounding_mode,
                parse_json_list,
                retrieve_grounding_package,
                validate_and_snapshot_citations,
            )
            g_mode = getattr(guide, "grounding_mode", "syllabus_only") or "syllabus_only"
            raw_mids = getattr(guide, "selected_material_ids_json", None)
            g_mids = parse_json_list(raw_mids) if raw_mids is not None else None
            eff_g_mode = normalize_grounding_mode(g_mode, g_mids)
            pkg = retrieve_grounding_package(
                session=session,
                subject_id=guide.subject_id,
                student_id=student.id,
                query=f"{sec.unit_title} {' '.join(topic_titles)}",
                grounding_mode=eff_g_mode,
                selected_material_ids=g_mids,
                unit_id=sec.unit_id,
                topic_id=topic_ids[0] if len(topic_ids) == 1 else None,
                limit=6,
                max_context_tokens=2800,
            )
            if eff_g_mode == "selected_sources" and not pkg.get("sufficient_evidence", False):
                sec.status = "failed"
                sec.error_message = pkg.get("insufficiency_reason") or "Insufficient source evidence in selected study materials."
                sec.updated_at = datetime.now(timezone.utc)
                job.status = "partially_completed" if guide.completed_sections > 0 else "failed"
                job.error_message = sec.error_message
                guide.status = job.status
                existing_warns = parse_json_list(getattr(guide, "grounding_warnings_json", None))
                existing_warns.append(sec.error_message)
                guide.grounding_warnings_json = json.dumps(list(dict.fromkeys(existing_warns)))
                session.add(sec)
                session.add(job)
                session.add(guide)
                session.commit()
                return
            grounding_block, valid_cit_map, grounding_warnings = build_grounding_prompt_block(pkg)
            if grounding_block:
                prompt = f"{prompt}\n{grounding_block}"

            ctx = AIOperationContext(
                operation_id=str(uuid.uuid4()),
                student_id=student.id,
                subject_id=guide.subject_id,
                unit_id=sec.unit_id,
                task=task_cat,
                is_interactive=True,
                estimated_input_tokens=max(150, len(prompt.split())),
                estimated_output_tokens=800,
                max_output_tokens=2000,
            )

            try:
                content_obj, meta = await AIExecutionController.execute_structured(
                    context=ctx,
                    system_prompt=STUDY_GUIDE_SYSTEM_PROMPT,
                    user_prompt=prompt,
                    response_schema=SECTION_RESPONSE_SCHEMA,
                    session=session,
                )
                validated = _validate_section_content(
                    content_obj,
                    topic_ids,
                    topic_titles,
                    unit_title=sec.unit_title,
                    is_mock=is_mock,
                )
                sec.content_json = validated.model_dump_json()
                sec.status = "completed"
                sec.provenance = meta.provenance
                sec.provider = meta.provider_id
                sec.model = meta.model_id
                sec.error_message = None
                sec.updated_at = datetime.now(timezone.utc)

                if eff_g_mode != "syllabus_only":
                    sec_blobs = [validated.overview or ""] + [
                        f"{tb.explanation} {' '.join(tb.examples)} {' '.join(tb.definitions)}"
                        for tb in validated.topic_blocks
                    ]
                    sec_cits, sec_cit_warns = validate_and_snapshot_citations(sec_blobs, valid_cit_map)
                    merged_cits = parse_json_list(getattr(guide, "citations_json", None))
                    seen_cids = {c.get("citation_id") for c in merged_cits if isinstance(c, dict)}
                    for c in sec_cits:
                        if c["citation_id"] not in seen_cids:
                            seen_cids.add(c["citation_id"])
                            merged_cits.append(c)
                    guide.citations_json = json.dumps(merged_cits) if merged_cits else None
                    merged_warns = parse_json_list(getattr(guide, "grounding_warnings_json", None))
                    merged_warns.extend([*grounding_warnings, *sec_cit_warns])
                    merged_warns = list(dict.fromkeys(w for w in merged_warns if w))
                    guide.grounding_warnings_json = json.dumps(merged_warns) if merged_warns else None

                tokens_delta = (meta.usage.total_tokens if meta.usage and meta.usage.total_tokens else 500)
                job.calls_used += 1
                job.tokens_used += tokens_delta
                job.completed_sections += 1
                guide.completed_sections += 1
                guide.provider = meta.provider_id
                guide.model = meta.model_id
                completed_provs = {
                    s.provenance
                    for s in sections
                    if s.status == "completed" and s.provenance and s.provenance != "unknown"
                }
                completed_provs.add(meta.provenance)
                if len(completed_provs) > 1:
                    guide.provenance = "mixed"
                else:
                    guide.provenance = meta.provenance
                generated_in_this_run += 1

                session.add(sec)
                session.add(job)
                session.add(guide)
                session.commit()

            except AIRateLimitError as exc:
                if getattr(ctx, "calls_made", 0) > 0:
                    job.calls_used += 1
                job.status = "paused_quota"
                job.error_message = f"Paused due to rate/quota limit: {str(exc)}"
                guide.status = "paused_quota"
                session.add(job)
                session.add(guide)
                session.commit()
                return
            except (AIError, ValueError, Exception) as exc:
                raw_msg = str(exc)
                low_msg = raw_msg.lower()
                if "503" in low_msg or "unavailable" in low_msg or "high demand" in low_msg:
                    friendly_msg = (
                        "Temporary AI provider unavailability (503 / high demand). "
                        "Completed sections are saved — use Resume to retry remaining section(s) without regenerating finished parts."
                    )
                else:
                    friendly_msg = raw_msg
                sec.status = "failed"
                sec.error_message = friendly_msg
                sec.updated_at = datetime.now(timezone.utc)
                job.calls_used += 1
                job.status = "partially_completed" if guide.completed_sections > 0 else "failed"
                job.error_message = friendly_msg
                guide.status = job.status
                session.add(sec)
                session.add(job)
                session.add(guide)
                session.commit()
                return

        # Recompute final status
        final_sections = session.exec(
            select(StudyGuideSection).where(StudyGuideSection.guide_id == guide.id)
        ).all()
        done_count = sum(1 for s in final_sections if s.status in ("completed", "reused"))
        guide.completed_sections = done_count
        job.completed_sections = done_count

        if job.cancel_requested:
            final_status = "cancelled" if done_count == 0 else "partially_completed"
        elif done_count == len(final_sections) and len(final_sections) > 0:
            final_status = "completed"
        elif done_count > 0:
            final_status = "partially_completed"
        else:
            final_status = "failed"

        guide.status = final_status
        guide.updated_at = datetime.now(timezone.utc)
        job.status = final_status
        job.updated_at = datetime.now(timezone.utc)
        session.add(guide)
        session.add(job)
        session.commit()

    @classmethod
    def list_guides(
        cls,
        session: Session,
        subject_id: int,
        student_id: int,
        material_type: Optional[str] = None,
    ) -> List[StudyGuideSummaryRead]:
        stmt = select(StudyGuide).where(
            StudyGuide.subject_id == subject_id,
            StudyGuide.student_id == student_id,
        )
        if material_type:
            stmt = stmt.where(StudyGuide.material_type == material_type)
        guides = session.exec(stmt.order_by(StudyGuide.updated_at.desc())).all()
        out: List[StudyGuideSummaryRead] = []
        for g in guides:
            summary = StudyGuideSummaryRead.model_validate(g)
            unit_ids, topic_ids = _extract_scope_ids(g.scope_snapshot_json)
            summary.unit_ids = unit_ids
            summary.topic_ids = topic_ids
            out.append(summary)
        return out

    @classmethod
    def get_guide(
        cls,
        session: Session,
        guide_id: int,
        student_id: int,
    ) -> StudyGuideDetailRead:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")
        return _to_guide_detail_read(session, guide)

    @classmethod
    async def resume_guide(
        cls,
        session: Session,
        guide_id: int,
        student: Student,
    ) -> StudyGuideDetailRead:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")

        job = session.exec(
            select(GenerationJob)
            .where(GenerationJob.guide_id == guide.id)
            .order_by(GenerationJob.created_at.desc())
        ).first()
        if not job:
            raise HTTPException(status_code=400, detail="No generation job found for this guide.")

        if job.status == "running":
            job_updated = job.updated_at.replace(tzinfo=timezone.utc) if job.updated_at.tzinfo is None else job.updated_at
            if (datetime.now(timezone.utc) - job_updated).total_seconds() < 120:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Generation job is already running. Please wait for the active batch to finish.",
                )

        if job.calls_used >= job.call_budget or job.tokens_used >= job.token_budget:
            job.status = "paused_quota"
            guide.status = "paused_quota"
            job.error_message = "Guide generation call or token budget reached."
            session.add(job)
            session.add(guide)
            session.commit()
            return _to_guide_detail_read(session, guide)

        # Reset failed/cancelled/orphaned-generating sections back to pending, never touching completed/reused sections
        sections = session.exec(
            select(StudyGuideSection).where(StudyGuideSection.guide_id == guide.id)
        ).all()
        for sec in sections:
            if sec.status in ("failed", "cancelled", "generating"):
                sec.status = "pending"
                sec.error_message = None
                session.add(sec)

        job.status = "running"
        job.cancel_requested = False
        job.error_message = None
        guide.status = "running"
        session.add(job)
        session.add(guide)
        session.commit()

        snapshot = _safe_json_loads(guide.scope_snapshot_json, {})
        subj_name = snapshot.get("subject_name", "Course")

        await cls._execute_pending_sections(
            session=session,
            student=student,
            guide=guide,
            job=job,
            subject_name=subj_name,
        )

        _record_guide_activity(
            session=session,
            student_id=student.id,
            subject_id=guide.subject_id,
            activity_type="study_material_resumed",
            title=f"Resumed {guide.title}",
            description=f"{guide.completed_sections}/{guide.total_sections} sections completed.",
            guide_id=guide.id,
        )
        session.commit()
        session.refresh(guide)
        return _to_guide_detail_read(session, guide)

    @classmethod
    def cancel_guide(
        cls,
        session: Session,
        guide_id: int,
        student_id: int,
    ) -> StudyGuideDetailRead:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")

        job = session.exec(
            select(GenerationJob)
            .where(GenerationJob.guide_id == guide.id)
            .order_by(GenerationJob.created_at.desc())
        ).first()
        if job:
            job.cancel_requested = True
            job.status = "cancelled" if guide.completed_sections == 0 else "partially_completed"
            job.error_message = "Cancelled by student; completed sections were preserved."
            session.add(job)

        for sec in session.exec(
            select(StudyGuideSection).where(StudyGuideSection.guide_id == guide.id)
        ).all():
            if sec.status == "pending":
                sec.status = "cancelled"
                session.add(sec)

        guide.status = "cancelled" if guide.completed_sections == 0 else "partially_completed"
        guide.updated_at = datetime.now(timezone.utc)
        session.add(guide)
        session.commit()
        session.refresh(guide)
        return _to_guide_detail_read(session, guide)

    @classmethod
    def update_section(
        cls,
        session: Session,
        guide_id: int,
        section_id: int,
        student_id: int,
        payload: StudyGuideSectionUpdateRequest,
    ) -> StudyGuideSectionRead:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")
        sec = session.get(StudyGuideSection, section_id)
        if not sec or sec.guide_id != guide.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found.")

        job = session.exec(
            select(GenerationJob)
            .where(GenerationJob.guide_id == guide.id)
            .order_by(GenerationJob.created_at.desc())
        ).first()
        if job and (job.calls_used >= job.call_budget or job.tokens_used >= job.token_budget):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Guide generation call or token budget reached.",
            )

        if payload.title:
            sec.title = payload.title.strip()
        sec.content_json = payload.content.model_dump_json()
        sec.is_edited = True
        sec.status = "completed"
        sec.updated_at = datetime.now(timezone.utc)

        guide.is_edited = True
        guide.updated_at = datetime.now(timezone.utc)
        session.add(sec)
        session.add(guide)
        session.commit()
        session.refresh(sec)
        return _to_section_read(sec)

    @classmethod
    async def regenerate_section(
        cls,
        session: Session,
        guide_id: int,
        section_id: int,
        student: Student,
    ) -> StudyGuideSectionRead:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")
        sec = session.get(StudyGuideSection, section_id)
        if not sec or sec.guide_id != guide.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found.")

        job = session.exec(
            select(GenerationJob)
            .where(GenerationJob.guide_id == guide.id)
            .order_by(GenerationJob.created_at.desc())
        ).first()
        if job and (job.calls_used >= job.call_budget or job.tokens_used >= job.token_budget):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Guide generation call or token budget reached.",
            )

        snapshot = _safe_json_loads(guide.scope_snapshot_json, {})
        subj_name = snapshot.get("subject_name", "Course")
        topic_ids = _safe_json_loads(sec.topic_ids_json, [])
        topic_titles = _safe_json_loads(sec.topic_titles_json, [])
        topics_payload = [
            {"id": tid, "title": topic_titles[i] if i < len(topic_titles) else f"Topic {tid}"}
            for i, tid in enumerate(topic_ids)
        ]

        prompt = build_study_guide_section_prompt(
            subject_name=subj_name,
            unit_title=sec.unit_title,
            topics=topics_payload,
            material_type=guide.material_type,
            study_purpose=guide.study_purpose,
            format_or_mode=guide.format_or_mode,
            detail_level=guide.detail_level,
            study_time_minutes=guide.study_time_minutes,
            custom_instruction=guide.custom_instruction,
        )
        task_cat = (
            EducationalTaskCategory.NOTES_GENERATION
            if guide.material_type == "notes_guide"
            else EducationalTaskCategory.DETAILED_EXPLANATION
        )
        ctx = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=student.id,
            subject_id=guide.subject_id,
            unit_id=sec.unit_id,
            task=task_cat,
            is_interactive=True,
            estimated_input_tokens=max(150, len(prompt.split())),
            estimated_output_tokens=800,
            max_output_tokens=2000,
        )
        content_obj, meta = await AIExecutionController.execute_structured(
            context=ctx,
            system_prompt=STUDY_GUIDE_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_schema=SECTION_RESPONSE_SCHEMA,
            session=session,
        )
        validated = _validate_section_content(content_obj, topic_ids, topic_titles)
        sec.content_json = validated.model_dump_json()
        sec.status = "completed"
        sec.is_edited = False
        sec.provenance = meta.provenance
        sec.provider = meta.provider_id
        sec.model = meta.model_id
        sec.updated_at = datetime.now(timezone.utc)

        if job:
            tokens_delta = meta.usage.total_tokens if meta.usage and meta.usage.total_tokens else 500
            job.calls_used += 1
            job.tokens_used += tokens_delta
            job.updated_at = datetime.now(timezone.utc)
            session.add(job)

        guide.updated_at = datetime.now(timezone.utc)
        session.add(sec)
        session.add(guide)
        session.commit()
        session.refresh(sec)
        return _to_section_read(sec)

    @classmethod
    def delete_guide(cls, session: Session, guide_id: int, student_id: int) -> None:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")
        for gj in session.exec(select(GenerationJob).where(GenerationJob.guide_id == guide.id)).all():
            session.delete(gj)
        for msg in session.exec(select(StudyGuideMessage).where(StudyGuideMessage.guide_id == guide.id)).all():
            session.delete(msg)
        session.delete(guide)
        session.commit()

    @classmethod
    def list_messages(cls, session: Session, guide_id: int, student_id: int) -> List[StudyGuideMessageRead]:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")
        msgs = session.exec(
            select(StudyGuideMessage)
            .where(StudyGuideMessage.guide_id == guide.id)
            .order_by(StudyGuideMessage.created_at)
        ).all()
        return [StudyGuideMessageRead.model_validate(m) for m in msgs]

    @classmethod
    async def ask_follow_up(
        cls,
        session: Session,
        guide_id: int,
        student: Student,
        payload: StudyGuideFollowUpRequest,
    ) -> StudyGuideMessageRead:
        guide = session.get(StudyGuide, guide_id)
        if not guide or guide.student_id != student.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study guide not found.")

        section_title = guide.title
        unit_title = "Selected Scope"
        topic_title = guide.title
        if payload.section_id:
            sec = session.get(StudyGuideSection, payload.section_id)
            if not sec or sec.guide_id != guide.id:
                raise HTTPException(status_code=404, detail="Section not found in this guide.")
            section_title = sec.title
            unit_title = sec.unit_title
            titles = _safe_json_loads(sec.topic_titles_json, [])
            topic_title = titles[0] if titles else sec.title

        user_msg = StudyGuideMessage(
            guide_id=guide.id,
            section_id=payload.section_id,
            topic_id=payload.topic_id,
            role="user",
            action_type=payload.action_type,
            content=payload.question.strip(),
            provenance="manual",
        )
        session.add(user_msg)
        session.commit()

        snapshot = _safe_json_loads(guide.scope_snapshot_json, {})
        subj_name = snapshot.get("subject_name", "Course")
        prompt = (
            f"Subject: {subj_name}\n"
            f"Unit: {unit_title}\n"
            f"Section/Topic Context: {section_title} / {topic_title}\n"
            f"Action Type: {payload.action_type}\n"
            f"Student Question: {payload.question.strip()}"
        )
        ctx = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=student.id,
            subject_id=guide.subject_id,
            topic_id=payload.topic_id,
            task=EducationalTaskCategory.FOLLOW_UP_LEARNING,
            is_interactive=True,
            estimated_input_tokens=120,
            estimated_output_tokens=300,
            max_output_tokens=800,
        )
        ai_res, meta = await AIExecutionController.execute_structured(
            context=ctx,
            system_prompt=FOLLOW_UP_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_schema=FollowUpResponse,
            session=session,
        )

        asst_msg = StudyGuideMessage(
            guide_id=guide.id,
            section_id=payload.section_id,
            topic_id=payload.topic_id,
            role="assistant",
            action_type=payload.action_type,
            content=ai_res.answer,
            provenance=meta.provenance,
            provider=meta.provider_id,
            model=meta.model_id,
        )
        session.add(asst_msg)
        session.commit()
        session.refresh(asst_msg)
        return StudyGuideMessageRead.model_validate(asst_msg)

    @classmethod
    def render_print_html(cls, session: Session, guide_id: int, student_id: int) -> str:
        detail = cls.get_guide(session, guide_id, student_id)
        is_partial = detail.status != "completed"
        toc_items = "".join(
            f"<li><a href='#sec-{s.id}'>{html.escape(s.title)}</a> ({html.escape(s.status)})</li>"
            for s in detail.sections
        )
        sections_html = []
        for s in detail.sections:
            if not s.content:
                sections_html.append(
                    f"<section id='sec-{s.id}' class='section'><h2>{html.escape(s.title)}</h2>"
                    f"<p class='muted'>Section status: {html.escape(s.status)} (not yet generated).</p></section>"
                )
                continue
            blocks_html = []
            for b in s.content.topic_blocks:
                defs = "".join(f"<li>{html.escape(d)}</li>" for d in b.definitions)
                forms = "".join(f"<li><code>{html.escape(f)}</code></li>" for f in b.formulas)
                exs = "".join(f"<li>{html.escape(e)}</li>" for e in b.examples)
                kps = "".join(f"<li>{html.escape(k)}</li>" for k in b.key_points)
                blocks_html.append(
                    f"<div class='topic'><h3>{html.escape(b.topic_title)}</h3>"
                    f"<p>{html.escape(b.explanation)}</p>"
                    + (f"<h4>Definitions</h4><ul>{defs}</ul>" if defs else "")
                    + (f"<h4>Formulas</h4><ul>{forms}</ul>" if forms else "")
                    + (f"<h4>Examples</h4><ul>{exs}</ul>" if exs else "")
                    + (f"<h4>Key Points</h4><ul>{kps}</ul>" if kps else "")
                    + "</div>"
                )
            comp_html = ""
            ct = getattr(s.content, "comparison_table", None)
            if ct and ct.headers:
                ths = "".join(f"<th>{html.escape(h)}</th>" for h in ct.headers)
                trs = "".join(
                    "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
                    for r in (ct.rows or [])
                )
                comp_html = f"<table border='1' cellpadding='6' cellspacing='0' style='border-collapse:collapse;width:100%;margin-top:12px;'><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>"
            sections_html.append(
                f"<section id='sec-{s.id}' class='section'><h2>{html.escape(s.title)}</h2>"
                f"<p class='overview'>{html.escape(s.content.overview)}</p>"
                f"{''.join(blocks_html)}{comp_html}</section>"
            )

        partial_banner = (
            "<div class='partial'><strong>Partial Document:</strong> "
            f"{detail.completed_sections} of {detail.total_sections} sections completed.</div>"
            if is_partial
            else ""
        )
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(detail.title)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #111827; max-width: 820px; margin: 32px auto; padding: 0 20px; line-height: 1.6; }}
  h1 {{ font-size: 24px; margin-bottom: 4px; }}
  .meta {{ color: #4b5563; font-size: 13px; margin-bottom: 20px; }}
  .partial {{ background: #fef3c7; border: 1px solid #f59e0b; padding: 10px 14px; border-radius: 6px; margin-bottom: 18px; font-size: 13px; }}
  .toc {{ background: #f9fafb; border: 1px solid #e5e7eb; padding: 14px 18px; border-radius: 8px; margin-bottom: 24px; }}
  .section {{ border-top: 1px solid #e5e7eb; padding-top: 18px; margin-top: 22px; page-break-inside: avoid; }}
  .topic {{ margin-top: 14px; }}
  code {{ background: #f3f4f6; padding: 2px 5px; border-radius: 4px; font-size: 13px; }}
  @media print {{ body {{ margin: 0; }} .no-print {{ display: none; }} }}
</style>
</head>
<body>
  <div class="no-print" style="margin-bottom:16px;"><button onclick="window.print()">Print / Save as PDF</button></div>
  <h1>{html.escape(detail.title)}</h1>
  <div class="meta">Scope: {html.escape(detail.scope_type)} · Purpose: {html.escape(detail.study_purpose)} · Provenance: {html.escape(detail.provenance)}</div>
  {partial_banner}
  <div class="toc"><strong>Table of Contents</strong><ol>{toc_items}</ol></div>
  {"".join(sections_html)}
</body>
</html>"""
