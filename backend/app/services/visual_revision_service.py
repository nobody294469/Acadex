"""Phase 8 Visual Revision Service.

Handles scoped generation via AIRouter/LLMClient, deterministic validation,
CRUD persistence, editing without AI calls, safe PNG/PDF export via
LocalStorageBackend, and Phase 7.3 activity tracking (without fabricating mastery).
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.config import settings
from app.models.learning import LearningSession
from app.models.mistake import Mistake
from app.models.note import Note
from app.models.revision import RevisionSession
from app.models.subject import Subject, Topic, Unit
from app.models.visual_revision import VisualRevision
from app.schemas.compact_ai import CompactVisualRevisionAI
from app.schemas.visual_revision import (
    VisualFormat,
    VisualFormatRecommendRequest,
    VisualFormatRecommendResponse,
    VisualRevisionContent,
    VisualRevisionGenerateRequest,
    VisualRevisionRead,
    VisualRevisionSummary,
    VisualRevisionUpdateRequest,
)
from app.services.ai.types import EducationalTaskCategory
from app.services.compact_assembly import assemble_visual_revision
from app.services.generation_planner_service import sanitize_custom_instruction
from app.services.llm_client import get_llm_client
from app.services.progress_service import ProgressService
from app.services.storage import get_storage
from app.services.visual_revision_prompts import (
    build_compact_visual_revision_system_prompt,
    build_visual_revision_system_prompt,
    build_visual_revision_user_prompt,
)
from app.services.visual_revision_renderer import (
    export_html_with_playwright,
    render_visual_revision_html,
    sanitize_filename,
)
from app.services.visual_revision_validator import validate_visual_revision_content
from app.services.weak_area_service import WeakAreaService

logger = logging.getLogger("studiy.visual_revision")


MAX_SUBJECT_PACK_UNITS = 10

_FORMAT_BASE_OUTPUT_BUDGETS: dict[str, int] = {
    "quick_infographic": 3600,
    "handwritten_sheet": 3600,
    "mind_map": 3800,
    "flowchart": 3800,
    "formula_sheet": 4200,
    "comparison_sheet": 4200,
    "solved_example": 4400,
    "exam_ready_sheet": 4400,
}


def compute_visual_output_budget(
    visual_format: str,
    detail_level: str = "standard",
    topic_count: int = 1,
) -> int:
    """Deterministic format- and scope-aware output token budget for Visual Revision."""
    base = max(2400, _FORMAT_BASE_OUTPUT_BUDGETS.get(visual_format, 3800) - 1600)
    if detail_level == "concise":
        base -= 300
    elif detail_level == "detailed":
        base += 400
    if topic_count > 1:
        base += min(2400, (topic_count - 1) * 400)
    return max(2200, min(5200, base))


def recommend_visual_format_deterministic(
    subject_name: str,
    scope_type: str,
    topic_titles: List[str],
    study_purpose: Optional[str] = None,
) -> Tuple[VisualFormat, str]:
    """Deterministic, zero-AI visual format recommendation based on academic metadata."""
    if study_purpose == "exam_prep":
        return (
            "exam_ready_sheet",
            "Exam-oriented preparation prioritizes high-yield concepts, formulas, and common pitfalls.",
        )

    blob = f"{subject_name} {' '.join(topic_titles)}".lower()

    if study_purpose == "problem_solving" or any(
        kw in blob for kw in ("knapsack", "dp", "dynamic programming", "example", "numerical", "trace", "dijkstra", "bellman")
    ):
        return (
            "solved_example",
            "Algorithmic traces and numerical problems are clearest with a step-by-step Solved Example.",
        )
    if any(
        kw in blob for kw in ("vs", "compare", "comparison", "difference", "families", "logic family", "ttl", "ecl", "cmos")
    ):
        return (
            "comparison_sheet",
            "Related technologies and trade-offs are easiest to scan in a side-by-side Comparison Sheet.",
        )
    if any(
        kw in blob for kw in ("lpc2148", "memory map", "gpio", "uart", "spi", "i2c", "peripheral", "raspberry pi", "microcontroller")
    ):
        return (
            "quick_infographic",
            "Hardware architecture and peripheral-heavy topics are clearest as a structured Visual Summary with architecture, register, and protocol blocks.",
        )
    if any(
        kw in blob for kw in ("formula", "theorem", "equation", "asymptotic", "big-o", "master theorem", "delay", "power", "timing", "adc", "baud", "recurrence")
    ):
        return (
            "formula_sheet",
            "Formula- and relation-heavy topics benefit from a dedicated Formula Sheet.",
        )
    if any(
        kw in blob for kw in ("algorithm", "sort", "flowchart", "interrupt", "pipeline", "fsm", "protocol", "handling", "scheduling")
    ):
        return (
            "flowchart",
            "Step-by-step processes and control flows map naturally to a Flowchart.",
        )
    if any(
        kw in blob for kw in ("architecture", "bus", "hierarchy", "taxonomy", "np-completeness", "overview", "peripheral", "mind map")
    ):
        return (
            "mind_map",
            "Architectural and conceptual relationships are easiest to scan as a Mind Map.",
        )
    if scope_type in ("unit", "subject") or study_purpose == "quick_revision":
        return (
            "quick_infographic",
            "Broad unit or quick revision is clearest as a structured summary Infographic.",
        )
    return (
        "quick_infographic",
        "Balanced visual summary suited for general topic and unit revision.",
    )


class VisualRevisionService:
    @staticmethod
    def _resolve_scope(
        session: Session,
        student_id: int,
        req: Any,
    ) -> Tuple[Subject, Optional[Unit], List[Topic], List[Unit]]:
        subject = session.get(Subject, req.subject_id)
        if not subject:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
        if subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this subject.")

        all_units = session.exec(select(Unit).where(Unit.subject_id == subject.id).order_by(Unit.order)).all()
        theory_units = [u for u in all_units if getattr(u, "section_type", "theory") != "supplementary"]
        units = theory_units if theory_units else all_units
        unit_map = {u.id: u for u in all_units}
        unit_ids = [u.id for u in all_units]
        all_topics = (
            session.exec(select(Topic).where(Topic.unit_id.in_(unit_ids)).order_by(Topic.order)).all()
            if unit_ids
            else []
        )
        topic_map = {t.id: t for t in all_topics}
        theory_unit_ids = {u.id for u in units}

        selected_unit: Optional[Unit] = None
        selected_topics: List[Topic] = []
        units_in_scope: List[Unit] = []

        if req.scope_type == "topic":
            if len(req.topic_ids) != 1:
                raise HTTPException(status_code=400, detail="Topic scope requires exactly one topic_id.")
            tid = req.topic_ids[0]
            if tid not in topic_map:
                raise HTTPException(status_code=403, detail="Selected topic does not belong to this subject/student.")
            selected_topics = [topic_map[tid]]
            selected_unit = unit_map.get(selected_topics[0].unit_id)
            if selected_unit:
                units_in_scope = [selected_unit]

        elif req.scope_type == "unit":
            if not req.unit_id or req.unit_id not in unit_map:
                raise HTTPException(status_code=403, detail="Selected unit does not belong to this subject/student.")
            selected_unit = unit_map[req.unit_id]
            selected_topics = [t for t in all_topics if t.unit_id == selected_unit.id]
            if not selected_topics:
                raise HTTPException(status_code=400, detail="Selected unit has no topics.")
            units_in_scope = [selected_unit]

        elif req.scope_type == "multi_topic":
            dedup_ids = list(dict.fromkeys(req.topic_ids))
            if not dedup_ids or len(dedup_ids) > 10:
                raise HTTPException(status_code=400, detail="Select 1 to 10 topics for multi-topic visual revision.")
            for tid in dedup_ids:
                if tid not in topic_map:
                    raise HTTPException(status_code=403, detail=f"Topic {tid} does not belong to this subject/student.")
            dedup_set = set(dedup_ids)
            # Preserve confirmed syllabus order (Unit.order, Topic.order)
            for u in all_units:
                u_topics = [t for t in all_topics if t.unit_id == u.id and t.id in dedup_set]
                if u_topics:
                    selected_topics.extend(u_topics)
                    units_in_scope.append(u)

        elif req.scope_type == "subject":
            for u in units:
                u_topics = [t for t in all_topics if t.unit_id == u.id and u.id in theory_unit_ids]
                if u_topics:
                    selected_topics.extend(u_topics)
                    units_in_scope.append(u)
            if not selected_topics:
                raise HTTPException(status_code=400, detail="Subject has no theory topics to generate visual revision.")
            if len(units_in_scope) > MAX_SUBJECT_PACK_UNITS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Subject has {len(units_in_scope)} units; select a unit or up to 10 topics for a readable sheet.",
                )

        return subject, selected_unit, selected_topics, units_in_scope

    @classmethod
    def recommend_format_for_scope(
        cls,
        session: Session,
        student_id: int,
        req: VisualFormatRecommendRequest,
    ) -> VisualFormatRecommendResponse:
        subject, selected_unit, selected_topics, units_in_scope = cls._resolve_scope(session, student_id, req)
        rec_fmt, reason = recommend_visual_format_deterministic(
            subject_name=subject.name,
            scope_type=req.scope_type,
            topic_titles=[t.title for t in selected_topics],
            study_purpose=req.study_purpose,
        )
        if req.scope_type == "subject":
            scope_summary = f"Entire Course ({len(units_in_scope)} unit(s), {len(selected_topics)} topics)"
        elif req.scope_type == "unit" and selected_unit:
            scope_summary = f"{selected_unit.title} ({len(selected_topics)} topics)"
        elif req.scope_type == "multi_topic":
            scope_summary = f"{len(selected_topics)} selected topic(s)"
        else:
            scope_summary = selected_topics[0].title if selected_topics else subject.name
        return VisualFormatRecommendResponse(
            recommended_format=rec_fmt,
            reason=reason,
            scope_summary=scope_summary,
        )

    @staticmethod
    def _build_context_bundle(
        session: Session,
        student_id: int,
        subject: Subject,
        topics: List[Topic],
        include_context: List[str],
    ) -> str:
        parts: List[str] = []
        topic_ids = [t.id for t in topics]

        if "syllabus" in include_context:
            parts.append("CONFIRMED SYLLABUS TOPICS: " + ", ".join(t.title for t in topics))

        if "learn" in include_context and topic_ids:
            ls_rows = session.exec(
                select(LearningSession).where(
                    LearningSession.student_id == student_id,
                    LearningSession.topic_id.in_(topic_ids),
                    LearningSession.explanation != None,
                )
            ).all()
            for ls in ls_rows[:4]:
                parts.append(f"EXPLANATION (topic {ls.topic_id}): {(ls.explanation or '')[:450]}")

        if "notes" in include_context and topic_ids:
            notes = session.exec(
                select(Note).where(
                    Note.student_id == student_id,
                    Note.subject_id == subject.id,
                    Note.topic_id.in_(topic_ids),
                )
            ).all()
            for n in notes[:4]:
                parts.append(f"SAVED NOTE ({n.title}): {n.content_json[:450]}")

        if "mistakes" in include_context and topic_ids:
            mistakes = session.exec(
                select(Mistake).where(
                    Mistake.student_id == student_id,
                    Mistake.subject_id == subject.id,
                    Mistake.primary_topic_id.in_(topic_ids),
                )
            ).all()
            for m in mistakes[:5]:
                parts.append(f"MISTAKE ({m.outcome}): {m.feedback_snapshot or m.explanation_snapshot or ''}"[:250])

        if "weak_areas" in include_context:
            try:
                wa = WeakAreaService.get_subject_weak_areas(session, subject.id, student_id)
                weak_names = [t.topic_title for t in wa.topics if t.is_weak_area and t.topic_id in topic_ids]
                if weak_names:
                    parts.append("WEAK TOPICS TO EMPHASIZE: " + ", ".join(weak_names))
            except Exception:
                pass

        if "revision" in include_context and topic_ids:
            revs = session.exec(
                select(RevisionSession).where(
                    RevisionSession.student_id == student_id,
                    RevisionSession.topic_id.in_(topic_ids),
                    RevisionSession.topic_summary != None,
                )
            ).all()
            for r in revs[:3]:
                parts.append(f"PREVIOUS REVISION SUMMARY: {(r.topic_summary or '')[:300]}")

        return "\n".join(parts) if parts else f"Subject: {subject.name}"

    @staticmethod
    def _to_summary(vr: VisualRevision, session: Optional[Session] = None) -> VisualRevisionSummary:
        from app.services.grounding_service import enrich_citations_with_live_status, parse_json_list
        try:
            t_ids = json.loads(vr.selected_topic_ids_json)
        except Exception:
            t_ids = []
        cits = (
            enrich_citations_with_live_status(session, getattr(vr, "citations_json", None))
            if session is not None
            else parse_json_list(getattr(vr, "citations_json", None))
        )
        return VisualRevisionSummary(
            id=vr.id,
            subject_id=vr.subject_id,
            unit_id=vr.unit_id,
            scope_type=vr.scope_type,
            selected_topic_ids=t_ids,
            title=vr.title,
            visual_format=vr.visual_format,
            detail_level=vr.detail_level,
            theme=vr.theme,
            page_size=vr.page_size,
            schema_version=vr.schema_version,
            validation_status=vr.validation_status,
            is_edited=vr.is_edited,
            provenance=vr.provenance,
            provider=vr.provider,
            model=vr.model,
            grounding_mode=getattr(vr, "grounding_mode", "syllabus_only"),
            selected_material_ids=parse_json_list(getattr(vr, "selected_material_ids_json", None)),
            citations=cits,
            grounding_warnings=parse_json_list(getattr(vr, "grounding_warnings_json", None)),
            study_purpose=vr.study_purpose,
            custom_instruction=vr.custom_instruction,
            recommendation_reason=vr.recommendation_reason,
            pack_id=vr.pack_id,
            created_at=vr.created_at,
            updated_at=vr.updated_at,
        )

    @staticmethod
    def _to_read(
        vr: VisualRevision,
        pack_sheet_ids: Optional[List[int]] = None,
        warnings: Optional[List[str]] = None,
    ) -> VisualRevisionRead:
        summary = VisualRevisionService._to_summary(vr)
        content = VisualRevisionContent.model_validate_json(vr.content_json)
        orig = (
            VisualRevisionContent.model_validate_json(vr.original_content_json)
            if vr.original_content_json
            else None
        )
        try:
            report = json.loads(vr.validation_report_json)
        except Exception:
            report = {}
        return VisualRevisionRead(
            **summary.model_dump(),
            content=content,
            original_content=orig,
            validation_report=report,
            pack_sheet_ids=pack_sheet_ids or [],
            warnings=warnings or [],
        )

    @classmethod
    async def _generate_single_sheet(
        cls,
        session: Session,
        student_id: int,
        subject: Subject,
        selected_unit: Optional[Unit],
        selected_topics: List[Topic],
        scope_type: str,
        visual_format: VisualFormat,
        detail_level: str,
        theme: str,
        page_size: str,
        study_purpose: Optional[str],
        cleaned_instruction: Optional[str],
        recommendation_reason: Optional[str],
        pack_id: Optional[str],
        include_context: List[str],
        grounding_mode: str = "syllabus_only",
        selected_material_ids: Optional[List[int]] = None,
        max_tokens: Optional[int] = None,
        max_total_tokens: Optional[int] = None,
        max_retries: Optional[int] = None,
    ) -> VisualRevision:
        from app.services.grounding_service import (
            build_grounding_prompt_block,
            normalize_grounding_mode,
            retrieve_grounding_package,
            validate_and_snapshot_citations,
        )
        eff_g_mode = normalize_grounding_mode(grounding_mode, selected_material_ids)
        topic_titles = [t.title for t in selected_topics]
        from app.services.curated_knowledge_service import (
            render_curated_visual_revision,
            try_direct_curated_lookup,
        )
        curated_lookup, insuff_note = try_direct_curated_lookup(
            session=session,
            student_id=student_id,
            topic_title=topic_titles[0] if len(topic_titles) == 1 else (selected_unit.title if selected_unit else subject.name),
            subject_name=subject.name,
            grounding_mode=grounding_mode,
            custom_instruction=cleaned_instruction,
        )
        if curated_lookup and curated_lookup.status == "matched" and curated_lookup.card:
            curated_vr = render_curated_visual_revision(
                curated_lookup.card,
                subject_name=subject.name,
                visual_format=visual_format,
                detail_level=detail_level,
                schema_version=curated_lookup.schema_version,
                insufficiency_note=insuff_note,
            )
            now = datetime.now(timezone.utc)
            serialized = curated_vr.model_dump_json()
            vr_row = VisualRevision(
                student_id=student_id,
                subject_id=subject.id,
                unit_id=selected_unit.id if selected_unit else None,
                topic_id=selected_topics[0].id if len(selected_topics) == 1 else None,
                scope_type=scope_type,
                scope_topic_ids_json=json.dumps([t.id for t in selected_topics]),
                title=curated_vr.title,
                visual_format=visual_format,
                detail_level=detail_level,
                study_purpose=study_purpose,
                recommendation_reason=recommendation_reason,
                pack_id=pack_id,
                custom_instruction=cleaned_instruction,
                content_json=serialized,
                rendered_html=render_visual_revision_html(curated_vr),
                validation_status="passed",
                provenance="curated_baseline",
                provider="acadex_curated",
                model=f"curated-v{curated_lookup.schema_version}:{curated_lookup.card['concept_id']}",
                grounding_mode="curated_baseline",
                citations_json=json.dumps([
                    {"citation_id": f"K-{curated_lookup.card['concept_id']}", "sources": curated_lookup.card.get("sources", [])}
                ]),
                grounding_warnings_json=json.dumps([insuff_note] if insuff_note else []),
                created_at=now,
                updated_at=now,
            )
            session.add(vr_row)
            session.commit()
            session.refresh(vr_row)
            return vr_row
        if grounding_mode == "curated_only":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=curated_lookup.reason if curated_lookup else "No curated baseline card matched this topic.",
            )
        pkg = retrieve_grounding_package(
            session=session,
            subject_id=subject.id,
            student_id=student_id,
            query=f"{selected_unit.title if selected_unit else ''} {' '.join(topic_titles)}".strip(),
            grounding_mode=eff_g_mode,
            selected_material_ids=selected_material_ids,
            unit_id=selected_unit.id if selected_unit else None,
            topic_id=selected_topics[0].id if len(selected_topics) == 1 else None,
            limit=6,
            max_context_tokens=2800,
        )
        if eff_g_mode == "selected_sources" and not pkg.get("sufficient_evidence", False):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=pkg.get("insufficiency_reason") or "Insufficient source evidence in selected study materials for visual revision.",
            )
        grounding_block, valid_cit_map, grounding_warnings = build_grounding_prompt_block(pkg)

        context_bundle = cls._build_context_bundle(
            session=session,
            student_id=student_id,
            subject=subject,
            topics=selected_topics,
            include_context=include_context,
        )
        sys_prompt = build_compact_visual_revision_system_prompt(visual_format, detail_level)
        user_prompt = build_visual_revision_user_prompt(
            subject_name=subject.name,
            scope_type=scope_type,
            topic_titles=topic_titles,
            visual_format=visual_format,
            detail_level=detail_level,
            context_bundle=context_bundle,
            study_purpose=study_purpose,
            custom_instruction=cleaned_instruction,
        )
        if grounding_block:
            user_prompt = f"{user_prompt}\n{grounding_block}"

        llm = get_llm_client()
        effective_max_tokens = (
            max_tokens
            if max_tokens is not None
            else compute_visual_output_budget(visual_format, detail_level, len(selected_topics))
        )
        llm_kwargs: dict = {"max_tokens": effective_max_tokens}
        if max_total_tokens is not None:
            llm_kwargs["max_total_tokens"] = max_total_tokens
        if max_retries is not None:
            llm_kwargs["max_retries"] = max_retries

        compact_content, meta = await llm.generate_structured_with_meta(
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            response_schema=CompactVisualRevisionAI,
            task=EducationalTaskCategory.VISUAL_REVISION_GENERATION,
            student_id=student_id,
            subject_id=subject.id,
            subject_name=subject.name,
            unit_title=selected_unit.title if selected_unit else None,
            topic_title=topic_titles[0] if len(topic_titles) == 1 else None,
            session=session,
            **llm_kwargs,
        )
        sheet_title = topic_titles[0] if len(topic_titles) == 1 else (selected_unit.title if selected_unit else subject.name)
        sheet_subtitle = f"{subject.name} — {visual_format.replace('_', ' ').title()}"
        if cleaned_instruction:
            sheet_subtitle = f"{sheet_subtitle} | {cleaned_instruction[:80]}"
        content = assemble_visual_revision(
            compact_content,
            title=sheet_title,
            subtitle=sheet_subtitle,
            visual_format=visual_format,
            detail_level=detail_level,
        )

        scope_text = f"{subject.name} {selected_unit.title if selected_unit else ''} {' '.join(topic_titles)}"
        val_status, val_report = validate_visual_revision_content(content, expected_scope_text=scope_text)
        if val_status == "invalid":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"message": "Generated visual revision failed safety/structural validation.", "report": val_report},
            )

        now = datetime.now(timezone.utc)
        prov = "mock" if getattr(meta, "provider", "") == "mock" else "ai_live"
        serialized = content.model_dump_json()
        cit_snaps, cit_warns = validate_and_snapshot_citations([serialized], valid_cit_map)
        all_g_warns = list(dict.fromkeys([*grounding_warnings, *cit_warns]))

        vr = VisualRevision(
            student_id=student_id,
            subject_id=subject.id,
            unit_id=selected_unit.id if selected_unit else None,
            scope_type=scope_type,
            selected_topic_ids_json=json.dumps([t.id for t in selected_topics]),
            title=content.title,
            visual_format=visual_format,
            detail_level=detail_level,
            theme=theme,
            page_size=page_size,
            schema_version=content.schema_version,
            content_json=serialized,
            original_content_json=serialized,
            validation_status=val_status,
            validation_report_json=json.dumps(val_report),
            is_edited=False,
            provenance=prov,
            provider=getattr(meta, "provider", None),
            model=getattr(meta, "model", None),
            grounding_mode=eff_g_mode,
            selected_material_ids_json=json.dumps(selected_material_ids) if selected_material_ids is not None else None,
            citations_json=json.dumps(cit_snaps) if cit_snaps else None,
            grounding_warnings_json=json.dumps(all_g_warns) if all_g_warns else None,
            study_purpose=study_purpose,
            custom_instruction=cleaned_instruction,
            recommendation_reason=recommendation_reason,
            pack_id=pack_id,
            created_at=now,
            updated_at=now,
        )
        session.add(vr)
        session.commit()
        session.refresh(vr)

        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="visual_revision_generated",
            title=f"Created Visual Sheet: {vr.title}",
            description=f"{subject.name} • {visual_format.replace('_', ' ')}",
            subject_id=subject.id,
            unit_id=vr.unit_id,
            topic_id=selected_topics[0].id if len(selected_topics) == 1 else None,
            entity_type="visual_revision",
            entity_id=vr.id,
            dedupe_key=f"vis_rev_gen:{student_id}:{vr.id}",
        )
        return vr

    @classmethod
    async def generate_visual_revision(
        cls,
        session: Session,
        student_id: int,
        req: VisualRevisionGenerateRequest,
        max_tokens: Optional[int] = None,
        max_total_tokens: Optional[int] = None,
        max_retries: Optional[int] = None,
    ) -> VisualRevisionRead:
        subject, selected_unit, selected_topics, units_in_scope = cls._resolve_scope(session, student_id, req)
        cleaned_instr, warnings = sanitize_custom_instruction(req.custom_instruction)

        rec_reason: Optional[str] = None
        resolved_format: VisualFormat
        if req.visual_format == "auto":
            resolved_format, rec_reason = recommend_visual_format_deterministic(
                subject_name=subject.name,
                scope_type=req.scope_type,
                topic_titles=[t.title for t in selected_topics],
                study_purpose=req.study_purpose,
            )
        else:
            resolved_format = req.visual_format

        if (
            (settings.AI_MODE or "mock").strip().lower() == "restricted_dev_live"
            and req.scope_type == "subject"
            and len(units_in_scope) > 1
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Entire-course visual revision packs are disabled in restricted_dev_live mode to protect your daily AI budget. Please generate one unit or topic at a time.",
            )

        if req.scope_type == "subject" and len(units_in_scope) > 1 and len(selected_topics) > 8:
            pack_id = f"pack_{uuid.uuid4().hex[:12]}"
            created_sheets: List[VisualRevision] = []
            for unit in units_in_scope:
                unit_topics = [t for t in selected_topics if t.unit_id == unit.id]
                if not unit_topics:
                    continue
                unit_fmt = resolved_format
                unit_reason = rec_reason
                if req.visual_format == "auto":
                    unit_fmt, unit_reason = recommend_visual_format_deterministic(
                        subject_name=subject.name,
                        scope_type="unit",
                        topic_titles=[t.title for t in unit_topics],
                        study_purpose=req.study_purpose,
                    )
                try:
                    sheet = await cls._generate_single_sheet(
                        session=session,
                        student_id=student_id,
                        subject=subject,
                        selected_unit=unit,
                        selected_topics=unit_topics,
                        scope_type="unit",
                        visual_format=unit_fmt,
                        detail_level=req.detail_level,
                        theme=req.theme,
                        page_size=req.page_size,
                        study_purpose=req.study_purpose,
                        cleaned_instruction=cleaned_instr,
                        recommendation_reason=unit_reason,
                        pack_id=pack_id,
                        include_context=req.include_context,
                        grounding_mode=req.grounding_mode,
                        selected_material_ids=req.selected_material_ids,
                        max_tokens=max_tokens,
                        max_total_tokens=max_total_tokens,
                        max_retries=max_retries,
                    )
                    created_sheets.append(sheet)
                except HTTPException as exc:
                    if exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS and created_sheets:
                        warnings.append(
                            f"Subject revision pack paused after {len(created_sheets)}/{len(units_in_scope)} units due to quota limits; completed sheets were saved."
                        )
                        break
                    raise
            if not created_sheets:
                raise HTTPException(status_code=400, detail="No visual sheets were generated for this subject.")
            return cls._to_read(
                created_sheets[0],
                pack_sheet_ids=[s.id for s in created_sheets if s.id is not None],
                warnings=warnings,
            )

        vr = await cls._generate_single_sheet(
            session=session,
            student_id=student_id,
            subject=subject,
            selected_unit=selected_unit,
            selected_topics=selected_topics,
            scope_type=req.scope_type,
            visual_format=resolved_format,
            detail_level=req.detail_level,
            theme=req.theme,
            page_size=req.page_size,
            study_purpose=req.study_purpose,
            cleaned_instruction=cleaned_instr,
            recommendation_reason=rec_reason,
            pack_id=None,
            include_context=req.include_context,
            grounding_mode=req.grounding_mode,
            selected_material_ids=req.selected_material_ids,
            max_tokens=max_tokens,
            max_total_tokens=max_total_tokens,
            max_retries=max_retries,
        )
        return cls._to_read(vr, warnings=warnings)

    @classmethod
    def list_for_subject(cls, session: Session, subject_id: int, student_id: int) -> List[VisualRevisionSummary]:
        subject = session.get(Subject, subject_id)
        if not subject:
            raise HTTPException(status_code=404, detail="Subject not found.")
        if subject.student_id != student_id:
            raise HTTPException(status_code=403, detail="Access denied to this subject.")
        rows = session.exec(
            select(VisualRevision)
            .where(VisualRevision.subject_id == subject_id, VisualRevision.student_id == student_id)
            .order_by(VisualRevision.updated_at.desc())
        ).all()
        return [cls._to_summary(r) for r in rows]

    @classmethod
    def _get_owned(cls, session: Session, revision_id: int, student_id: int) -> VisualRevision:
        vr = session.get(VisualRevision, revision_id)
        if not vr:
            raise HTTPException(status_code=404, detail="Visual revision not found.")
        if vr.student_id != student_id:
            raise HTTPException(status_code=403, detail="Access denied to this visual revision.")
        return vr

    @classmethod
    def get_by_id(cls, session: Session, revision_id: int, student_id: int) -> VisualRevisionRead:
        vr = cls._get_owned(session, revision_id, student_id)
        return cls._to_read(vr)

    @classmethod
    def update_revision(
        cls,
        session: Session,
        revision_id: int,
        student_id: int,
        req: VisualRevisionUpdateRequest,
    ) -> VisualRevisionRead:
        vr = cls._get_owned(session, revision_id, student_id)
        now = datetime.now(timezone.utc)

        if req.theme is not None:
            vr.theme = req.theme
        if req.page_size is not None:
            vr.page_size = req.page_size
        if req.content is not None:
            val_status, val_report = validate_visual_revision_content(req.content)
            if val_status == "invalid":
                raise HTTPException(
                    status_code=422,
                    detail={"message": "Edited visual revision failed validation.", "report": val_report},
                )
            vr.content_json = req.content.model_dump_json()
            vr.title = req.title or req.content.title
            vr.validation_status = val_status
            vr.validation_report_json = json.dumps(val_report)
            vr.is_edited = True
        elif req.title is not None:
            vr.title = req.title
            content = VisualRevisionContent.model_validate_json(vr.content_json)
            content.title = req.title
            vr.content_json = content.model_dump_json()
            vr.is_edited = True

        vr.updated_at = now
        session.add(vr)
        session.commit()
        session.refresh(vr)

        if req.content is not None or req.title is not None:
            ProgressService.record_activity(
                session=session,
                student_id=student_id,
                activity_type="visual_revision_edited",
                title=f"Edited Visual Sheet: {vr.title}",
                subject_id=vr.subject_id,
                unit_id=vr.unit_id,
                entity_type="visual_revision",
                entity_id=vr.id,
                dedupe_key=f"vis_rev_edit:{student_id}:{vr.id}",
                dedupe_window_seconds=120,
            )

        return cls._to_read(vr)

    @classmethod
    def duplicate_revision(cls, session: Session, revision_id: int, student_id: int) -> VisualRevisionRead:
        src = cls._get_owned(session, revision_id, student_id)
        now = datetime.now(timezone.utc)
        dup = VisualRevision(
            student_id=student_id,
            subject_id=src.subject_id,
            unit_id=src.unit_id,
            scope_type=src.scope_type,
            selected_topic_ids_json=src.selected_topic_ids_json,
            title=f"{src.title} (Copy)",
            visual_format=src.visual_format,
            detail_level=src.detail_level,
            theme=src.theme,
            page_size=src.page_size,
            schema_version=src.schema_version,
            content_json=src.content_json,
            original_content_json=src.original_content_json,
            validation_status=src.validation_status,
            validation_report_json=src.validation_report_json,
            is_edited=src.is_edited,
            provenance=src.provenance,
            provider=src.provider,
            model=src.model,
            created_at=now,
            updated_at=now,
        )
        session.add(dup)
        session.commit()
        session.refresh(dup)
        return cls._to_read(dup)

    @classmethod
    def delete_revision(cls, session: Session, revision_id: int, student_id: int) -> dict:
        vr = cls._get_owned(session, revision_id, student_id)
        storage = get_storage()
        if vr.last_export_png_path:
            storage.delete_file(vr.last_export_png_path)
        if vr.last_export_pdf_path:
            storage.delete_file(vr.last_export_pdf_path)
        session.delete(vr)
        session.commit()
        return {"ok": True}

    @classmethod
    async def export_revision(
        cls,
        session: Session,
        revision_id: int,
        student_id: int,
        fmt: str,
    ) -> Tuple[bytes, str, str]:
        if fmt not in ("png", "pdf"):
            raise HTTPException(status_code=400, detail="Export format must be 'png' or 'pdf'.")
        vr = cls._get_owned(session, revision_id, student_id)
        content = VisualRevisionContent.model_validate_json(vr.content_json)
        val_status, val_report = validate_visual_revision_content(content)
        if val_status == "invalid":
            raise HTTPException(status_code=422, detail={"message": "Cannot export invalid content.", "report": val_report})

        html_doc = render_visual_revision_html(content=content, theme=vr.theme, page_size=vr.page_size)
        try:
            raw_bytes = await asyncio.to_thread(export_html_with_playwright, html_doc, fmt, vr.page_size)
        except Exception as exc:
            logger.error("Playwright export failed for visual_revision %s: %s", vr.id, exc)
            raise HTTPException(status_code=500, detail=f"Export failed safely without modifying saved sheet: {exc}")

        safe_name = sanitize_filename(vr.title)
        filename = f"{safe_name}_v{vr.id}.{fmt}"
        storage = get_storage()
        saved_path = storage.save_file(student_id=student_id, subject_id=vr.subject_id, filename=filename, content=raw_bytes)
        if fmt == "png":
            vr.last_export_png_path = saved_path
        else:
            vr.last_export_pdf_path = saved_path
        session.add(vr)
        session.commit()

        media_type = "image/png" if fmt == "png" else "application/pdf"
        return raw_bytes, filename, media_type
