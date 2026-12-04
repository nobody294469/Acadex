"""Phase 13C Interactive Source-Grounded Academic Assistant service."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.assistant import AssistantConversation, AssistantMessage
from app.models.student import Student
from app.models.study_material import StudyMaterial, StudyMaterialPassage
from app.models.subject import Subject, Topic, Unit
from app.prompts.assistant_tutor import ASSISTANT_SYSTEM_PROMPT, build_assistant_user_prompt
from app.schemas.assistant import (
    AssistantConversationCreate,
    AssistantConversationDetailRead,
    AssistantConversationRead,
    AssistantConversationUpdate,
    AssistantMessageRead,
    AssistantStructuredReply,
)
from app.services.ai.errors import AIError, AIRateLimitError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.router import AIMode, AIRouter
from app.services.ai.types import AIOperationContext, EducationalTaskCategory
from app.services.grounding_service import (
    build_grounding_prompt_block,
    enrich_citations_with_live_status,
    normalize_grounding_mode,
    parse_json_list,
    retrieve_grounding_package,
    validate_and_snapshot_citations,
)
from app.services.storage import get_storage
from app.services.study_material_extractor import extract_pdf_page_images

_LOCATOR_REF_RE = re.compile(r"\b(?:page|pg|slide)\s*#?\s*(\d+)\b", re.IGNORECASE)
_MAX_RECENT_MESSAGES = 6
_MAX_VISUAL_IMAGES = 2
_MAX_VISUAL_TOTAL_BYTES = 2 * 1024 * 1024


def _deterministic_title(message: str) -> str:
    clean = " ".join((message or "").strip().split())
    if not clean:
        return "Study Conversation"
    return (clean[:77] + "...") if len(clean) > 80 else clean


def _deterministic_follow_ups(topic_title: Optional[str], unit_title: Optional[str]) -> List[str]:
    focus = topic_title or unit_title or "this topic"
    return [
        f"Give me a 5-mark university exam answer on {focus}.",
        f"Walk through a complete worked example for {focus}.",
        f"Ask me a conceptual question about {focus} one step at a time.",
    ]


class AssistantService:
    @staticmethod
    def _verify_subject(session: Session, subject_id: int, student_id: int) -> Subject:
        subj = session.get(Subject, subject_id)
        if not subj or subj.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
        return subj

    @staticmethod
    def _verify_unit_topic(
        session: Session,
        subject_id: int,
        unit_id: Optional[int],
        topic_id: Optional[int],
    ) -> Tuple[Optional[int], Optional[int]]:
        resolved_unit = unit_id
        if topic_id is not None:
            topic = session.get(Topic, topic_id)
            if not topic:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
            unit = session.get(Unit, topic.unit_id)
            if not unit or unit.subject_id != subject_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Topic does not belong to this course.")
            if resolved_unit is not None and resolved_unit != unit.id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Topic does not belong to selected unit.")
            resolved_unit = unit.id
        elif resolved_unit is not None:
            unit = session.get(Unit, resolved_unit)
            if not unit or unit.subject_id != subject_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unit does not belong to this course.")
        return resolved_unit, topic_id

    @staticmethod
    def _to_conv_read(conv: AssistantConversation) -> AssistantConversationRead:
        return AssistantConversationRead(
            id=conv.id,
            subject_id=conv.subject_id,
            unit_id=conv.unit_id,
            topic_id=conv.topic_id,
            title=conv.title,
            grounding_mode=conv.grounding_mode,
            selected_material_ids=parse_json_list(conv.selected_material_ids_json),
            message_count=conv.message_count,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )

    @staticmethod
    def _to_msg_read(session: Session, msg: AssistantMessage) -> AssistantMessageRead:
        return AssistantMessageRead(
            id=msg.id,
            conversation_id=msg.conversation_id,
            role=msg.role,
            content=msg.content,
            grounding_mode=msg.grounding_mode,
            citations=enrich_citations_with_live_status(session, msg.citations_json),
            grounding_warnings=parse_json_list(msg.grounding_warnings_json),
            follow_up_suggestions=parse_json_list(msg.follow_up_suggestions_json),
            visual_analysis_used=msg.visual_analysis_used,
            visual_locator_label=msg.visual_locator_label,
            provenance=msg.provenance,
            provider=msg.provider,
            model=msg.model,
            status=msg.status,
            error_message=msg.error_message,
            created_at=msg.created_at,
        )

    @classmethod
    def create_conversation(
        cls,
        session: Session,
        subject_id: int,
        student: Student,
        req: AssistantConversationCreate,
    ) -> AssistantConversationRead:
        cls._verify_subject(session, subject_id, student.id)
        unit_id, topic_id = cls._verify_unit_topic(session, subject_id, req.unit_id, req.topic_id)
        eff_mode = normalize_grounding_mode(req.grounding_mode, req.selected_material_ids)
        now = datetime.now(timezone.utc)
        conv = AssistantConversation(
            student_id=student.id,
            subject_id=subject_id,
            unit_id=unit_id,
            topic_id=topic_id,
            title=(req.title or "").strip()[:200] or "New Study Conversation",
            grounding_mode=eff_mode,
            selected_material_ids_json=json.dumps(req.selected_material_ids) if req.selected_material_ids is not None else None,
            message_count=0,
            created_at=now,
            updated_at=now,
        )
        session.add(conv)
        session.commit()
        session.refresh(conv)
        return cls._to_conv_read(conv)

    @classmethod
    def list_conversations(
        cls,
        session: Session,
        subject_id: int,
        student_id: int,
    ) -> List[AssistantConversationRead]:
        cls._verify_subject(session, subject_id, student_id)
        rows = session.exec(
            select(AssistantConversation)
            .where(AssistantConversation.subject_id == subject_id)
            .where(AssistantConversation.student_id == student_id)
            .order_by(AssistantConversation.updated_at.desc(), AssistantConversation.id.desc())
        ).all()
        return [cls._to_conv_read(c) for c in rows]

    @classmethod
    def _build_compact_learning_profile_context(
        cls,
        session: Session,
        student_id: int,
        subject_id: int,
        unit_id: Optional[int],
        topic_id: Optional[int],
        message_text: str,
    ) -> Optional[str]:
        """Builds a compact, verified learning-profile snippet for this course only."""
        try:
            from app.services.dashboard_service import DashboardService
            summary = DashboardService.get_subject_progress(session, subject_id, student_id)
        except Exception:
            return None

        weak_items = []
        due_items = []
        unassessed_cnt = 0
        scoped_topic = None
        for u in summary.units:
            if unit_id is not None and u.unit_id != unit_id:
                continue
            for t in u.topics:
                if topic_id is not None and t.topic_id == topic_id:
                    scoped_topic = t
                if t.is_weak:
                    weak_items.append(f"{t.title} ({t.score_percentage if t.score_percentage is not None else 'low'}%, {t.mistake_count} mistakes)")
                elif t.revision_due:
                    due_items.append(t.title)
                if t.evidence_level == "unassessed":
                    unassessed_cnt += 1

        lines: List[str] = []
        if scoped_topic:
            lines.append(
                f"Scoped Topic Status: {scoped_topic.title} — {scoped_topic.learning_status}, evidence={scoped_topic.evidence_level}"
                + (f", score={scoped_topic.score_percentage}%, mistakes={scoped_topic.mistake_count}" if scoped_topic.has_assessments else "")
            )
        if weak_items:
            lines.append("Verified Weak Topics: " + "; ".join(weak_items[:4]))
        if due_items:
            lines.append("Topics Due for Revision: " + "; ".join(due_items[:3]))
        if unassessed_cnt > 0:
            lines.append(f"Unassessed Topics in Scope: {unassessed_cnt}")

        # Include up to 2 recent genuine mistake summaries if the student asks about mistakes/weaknesses/revision
        q_low = message_text.lower()
        if any(k in q_low for k in ("weak", "wrong", "mistake", "revise", "revision", "quiz", "improve", "score")):
            try:
                from app.models.mistake import Mistake
                from app.models.evaluation import EvaluationResult
                invalid_attempts = {
                    er.attempt_id for er in session.exec(
                        select(EvaluationResult).where(EvaluationResult.provenance.in_(["mock", "invalid"]))
                    ).all()
                }
                q = select(Mistake).where(Mistake.student_id == student_id, Mistake.subject_id == subject_id)
                if topic_id is not None:
                    q = q.where(Mistake.primary_topic_id == topic_id)
                elif unit_id is not None:
                    q = q.where(Mistake.unit_id == unit_id)
                mistakes = [
                    m for m in session.exec(q.order_by(Mistake.created_at.desc()).limit(6)).all()
                    if m.attempt_id not in invalid_attempts
                ][:2]
                from app.models.question import Question
                for m in mistakes:
                    q_obj = session.get(Question, m.question_id) if m.question_id else None
                    q_snip = (q_obj.question_text if q_obj else "").strip().replace("\n", " ")[:110]
                    if q_snip:
                        lines.append(f"Recent Mistake ({m.mistake_type}): {q_snip}")
            except Exception:
                pass

        return "\n".join(lines)[:550] if lines else None

    @classmethod
    def get_conversation_detail(
        cls,
        session: Session,
        conversation_id: int,
        student_id: int,
    ) -> AssistantConversationDetailRead:
        conv = session.get(AssistantConversation, conversation_id)
        if not conv or conv.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        msgs = session.exec(
            select(AssistantMessage)
            .where(AssistantMessage.conversation_id == conv.id)
            .order_by(AssistantMessage.created_at.asc(), AssistantMessage.id.asc())
        ).all()
        return AssistantConversationDetailRead(
            **cls._to_conv_read(conv).model_dump(),
            messages=[cls._to_msg_read(session, m) for m in msgs],
        )

    @classmethod
    def update_conversation(
        cls,
        session: Session,
        conversation_id: int,
        student_id: int,
        req: AssistantConversationUpdate,
    ) -> AssistantConversationRead:
        conv = session.get(AssistantConversation, conversation_id)
        if not conv or conv.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        if req.title is not None and req.title.strip():
            conv.title = req.title.strip()[:200]
        next_u = None if req.clear_unit else (req.unit_id if req.unit_id is not None else conv.unit_id)
        next_t = None if (req.clear_topic or req.clear_unit) else (req.topic_id if req.topic_id is not None else conv.topic_id)
        u_id, t_id = cls._verify_unit_topic(session, conv.subject_id, next_u, next_t)
        conv.unit_id = u_id
        conv.topic_id = t_id
        if req.grounding_mode is not None:
            conv.grounding_mode = req.grounding_mode
        if req.selected_material_ids is not None:
            conv.selected_material_ids_json = json.dumps(req.selected_material_ids)
        conv.updated_at = datetime.now(timezone.utc)
        session.add(conv)
        session.commit()
        session.refresh(conv)
        return cls._to_conv_read(conv)

    @classmethod
    def delete_conversation(cls, session: Session, conversation_id: int, student_id: int) -> None:
        conv = session.get(AssistantConversation, conversation_id)
        if not conv or conv.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        for m in session.exec(select(AssistantMessage).where(AssistantMessage.conversation_id == conv.id)).all():
            session.delete(m)
        session.flush()
        session.delete(conv)
        session.commit()

    @classmethod
    def delete_subject_conversations(cls, session: Session, subject_id: int, student_id: int) -> None:
        for m in session.exec(
            select(AssistantMessage)
            .where(AssistantMessage.subject_id == subject_id)
            .where(AssistantMessage.student_id == student_id)
        ).all():
            session.delete(m)
        session.flush()
        for c in session.exec(
            select(AssistantConversation)
            .where(AssistantConversation.subject_id == subject_id)
            .where(AssistantConversation.student_id == student_id)
        ).all():
            session.delete(c)

    @classmethod
    def _assemble_explicit_locator_passages(
        cls,
        session: Session,
        subject_id: int,
        student_id: int,
        selected_material_ids: Optional[List[int]],
        target_material_id: Optional[int],
        target_locator_number: Optional[int],
    ) -> List[Dict[str, Any]]:
        if target_locator_number is None:
            return []
        mat_stmt = (
            select(StudyMaterial)
            .where(StudyMaterial.subject_id == subject_id)
            .where(StudyMaterial.student_id == student_id)
            .where(StudyMaterial.processing_status.in_(["ready", "ready_with_warnings"]))
        )
        if target_material_id is not None:
            mat_stmt = mat_stmt.where(StudyMaterial.id == target_material_id)
        elif selected_material_ids is not None:
            if not selected_material_ids:
                return []
            mat_stmt = mat_stmt.where(StudyMaterial.id.in_(selected_material_ids))
        mats = {m.id: m for m in session.exec(mat_stmt).all() if m.id is not None}
        if not mats:
            return []

        passages = session.exec(
            select(StudyMaterialPassage)
            .where(StudyMaterialPassage.material_id.in_(list(mats.keys())))
            .where(StudyMaterialPassage.locator_number == target_locator_number)
            .order_by(StudyMaterialPassage.passage_index.asc())
        ).all()
        out: List[Dict[str, Any]] = []
        for p in passages[:3]:
            mat = mats[p.material_id]
            out.append(
                {
                    "citation_id": f"S{mat.id}-P{p.passage_index}",
                    "passage_id": p.id,
                    "material_id": mat.id,
                    "material_title": mat.title,
                    "original_filename": mat.original_filename,
                    "resource_type": mat.resource_type,
                    "unit_id": p.unit_id,
                    "topic_id": p.topic_id,
                    "passage_index": p.passage_index,
                    "locator_type": p.locator_type,
                    "locator_number": p.locator_number,
                    "locator_label": p.locator_label,
                    "heading": p.heading,
                    "content": p.content,
                    "speaker_notes": p.speaker_notes,
                    "has_non_text_content": p.has_non_text_content,
                    "non_text_note": p.non_text_note,
                    "related_visual_locators": [],
                    "estimated_tokens": p.estimated_tokens,
                    "score": 100.0,
                }
            )
        return out

    @classmethod
    async def ask_message(
        cls,
        session: Session,
        conversation_id: int,
        student: Student,
        message_text: str,
        grounding_mode: Optional[str] = None,
        selected_material_ids: Optional[List[int]] = None,
        unit_id: Optional[int] = None,
        topic_id: Optional[int] = None,
        target_material_id: Optional[int] = None,
        target_locator_number: Optional[int] = None,
        include_visual_analysis: bool = False,
    ) -> AssistantMessageRead:
        conv = session.get(AssistantConversation, conversation_id)
        if not conv or conv.student_id != student.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        subject = cls._verify_subject(session, conv.subject_id, student.id)

        eff_unit_id = unit_id if unit_id is not None else conv.unit_id
        eff_topic_id = topic_id if topic_id is not None else conv.topic_id
        eff_unit_id, eff_topic_id = cls._verify_unit_topic(session, subject.id, eff_unit_id, eff_topic_id)

        conv_mids = parse_json_list(conv.selected_material_ids_json) if conv.selected_material_ids_json is not None else None
        eff_mids = selected_material_ids if selected_material_ids is not None else conv_mids
        eff_mode = normalize_grounding_mode(grounding_mode or conv.grounding_mode, eff_mids)

        # Persist user message immediately so history is never lost if AI fails
        now = datetime.now(timezone.utc)
        user_msg = AssistantMessage(
            conversation_id=conv.id,
            student_id=student.id,
            subject_id=subject.id,
            role="user",
            content=message_text.strip(),
            grounding_mode=eff_mode,
            provenance="user",
            status="completed",
            created_at=now,
        )
        session.add(user_msg)
        if conv.message_count == 0 and conv.title == "New Study Conversation":
            conv.title = _deterministic_title(message_text)
        conv.grounding_mode = eff_mode
        if selected_material_ids is not None:
            conv.selected_material_ids_json = json.dumps(selected_material_ids)
        conv.unit_id = eff_unit_id
        conv.topic_id = eff_topic_id
        conv.message_count += 1
        conv.updated_at = now
        session.add(conv)
        session.commit()

        # Fetch bounded recent history (excluding the user message just added)
        prior_msgs = list(
            session.exec(
                select(AssistantMessage)
                .where(AssistantMessage.conversation_id == conv.id)
                .where(AssistantMessage.id != user_msg.id)
                .where(AssistantMessage.status == "completed")
                .order_by(AssistantMessage.created_at.asc(), AssistantMessage.id.asc())
            ).all()
        )
        recent_msgs = [
            {"role": m.role, "content": m.content}
            for m in prior_msgs[-_MAX_RECENT_MESSAGES:]
        ]
        if len(prior_msgs) > _MAX_RECENT_MESSAGES and not conv.context_summary:
            older_user_topics = [m.content[:90] for m in prior_msgs[:-_MAX_RECENT_MESSAGES] if m.role == "user"]
            if older_user_topics:
                conv.context_summary = "Earlier topics discussed: " + "; ".join(older_user_topics[-4:])
                session.add(conv)
                session.commit()

        unit_obj = session.get(Unit, eff_unit_id) if eff_unit_id else None
        topic_obj = session.get(Topic, eff_topic_id) if eff_topic_id else None
        unit_title = unit_obj.title if unit_obj else None
        topic_title = topic_obj.title if topic_obj else None

        # Detect explicit page/slide reference from message if not passed directly
        inferred_loc_num = target_locator_number
        if inferred_loc_num is None:
            m_loc = _LOCATOR_REF_RE.search(message_text)
            if m_loc:
                inferred_loc_num = int(m_loc.group(1))

        # Build context-aware retrieval query (incorporate previous user turn for short follow-ups)
        prev_user_ctx = next((m["content"][:120] for m in reversed(recent_msgs) if m["role"] == "user"), "")
        query_str = message_text.strip()
        if len(query_str.split()) <= 8 and prev_user_ctx:
            query_str = f"{query_str} {prev_user_ctx}"
        if topic_title:
            query_str = f"{topic_title} {query_str}"
        elif unit_title:
            query_str = f"{unit_title} {query_str}"

        pkg = retrieve_grounding_package(
            session=session,
            subject_id=subject.id,
            student_id=student.id,
            query=query_str,
            grounding_mode=eff_mode,
            selected_material_ids=eff_mids,
            unit_id=eff_unit_id,
            topic_id=eff_topic_id,
            limit=5,
            max_context_tokens=2600,
        )

        # Merge explicit locator passages if requested
        if eff_mode != "syllabus_only" and inferred_loc_num is not None:
            explicit_hits = cls._assemble_explicit_locator_passages(
                session, subject.id, student.id, eff_mids, target_material_id, inferred_loc_num
            )
            if explicit_hits:
                existing_cids = {p["citation_id"] for p in pkg.get("passages", [])}
                merged_passages = list(explicit_hits)
                for p in pkg.get("passages", []):
                    if p["citation_id"] not in {h["citation_id"] for h in merged_passages}:
                        merged_passages.append(p)
                pkg["passages"] = merged_passages[:6]
                pkg["sufficient_evidence"] = True

        # Strict insufficient-evidence handling for selected_sources mode
        if eff_mode == "selected_sources" and not pkg.get("sufficient_evidence", False):
            err_text = (
                pkg.get("insufficiency_reason")
                or "Insufficient source evidence in the selected study materials for this question."
            )
            asst_msg = AssistantMessage(
                conversation_id=conv.id,
                student_id=student.id,
                subject_id=subject.id,
                role="assistant",
                content=(
                    f"**Insufficient Source Evidence:** {err_text}\n\n"
                    "Try selecting additional course materials, referencing a specific page/slide, or switching to **Syllabus + Selected Sources**."
                ),
                grounding_mode=eff_mode,
                grounding_warnings_json=json.dumps([err_text]),
                follow_up_suggestions_json=json.dumps(_deterministic_follow_ups(topic_title, unit_title)),
                provenance="deterministic_guard",
                status="completed",
                created_at=datetime.now(timezone.utc),
            )
            session.add(asst_msg)
            conv.message_count += 1
            conv.updated_at = datetime.now(timezone.utc)
            session.add(conv)
            session.commit()
            session.refresh(asst_msg)
            return cls._to_msg_read(session, asst_msg)

        grounding_block, valid_cit_map, grounding_warnings = build_grounding_prompt_block(pkg)

        # Selective Multimodal Visual Attachment (bounded: <=2 images, <=2MB, only on explicit request)
        image_parts: List[Dict[str, Any]] = []
        visual_locator_label: Optional[str] = None
        visual_note: Optional[str] = None
        if include_visual_analysis and eff_mode != "syllabus_only":
            cand_mat_id = target_material_id
            cand_page_num = inferred_loc_num
            if cand_mat_id is None or cand_page_num is None:
                for p in pkg.get("passages", []):
                    if p.get("locator_type") == "page" and p.get("locator_number"):
                        if p.get("has_non_text_content"):
                            cand_mat_id = p["material_id"]
                            cand_page_num = p["locator_number"]
                            break
                        if p.get("related_visual_locators"):
                            cand_mat_id = p["material_id"]
                            cand_page_num = p["related_visual_locators"][0]["locator_number"]
                            break
            if cand_mat_id is not None and cand_page_num is not None:
                mat_obj = session.get(StudyMaterial, cand_mat_id)
                if mat_obj and mat_obj.student_id == student.id and mat_obj.file_ext == ".pdf":
                    raw_pdf = get_storage().get_file(mat_obj.storage_path)
                    if raw_pdf:
                        extracted_imgs = extract_pdf_page_images(raw_pdf, cand_page_num)
                        total_bytes = 0
                        for im in extracted_imgs[:_MAX_VISUAL_IMAGES]:
                            if total_bytes + len(im["data"]) <= _MAX_VISUAL_TOTAL_BYTES:
                                image_parts.append(im)
                                total_bytes += len(im["data"])
                        if image_parts:
                            visual_locator_label = f"{mat_obj.title} — Page {cand_page_num}"
                            visual_note = f"Attached {len(image_parts)} diagram image(s) from {visual_locator_label}."
                        else:
                            grounding_warnings.append(
                                f"No extractable diagram images found on {mat_obj.title} Page {cand_page_num}; answered from text context."
                            )
                else:
                    grounding_warnings.append(
                        "Selective image analysis currently supports embedded PDF page visuals; answered from extracted text/notes."
                    )
            else:
                grounding_warnings.append(
                    "No specific PDF page/diagram was targeted for visual analysis; answered from text context."
                )

        student_profile_context = cls._build_compact_learning_profile_context(
            session=session,
            student_id=student.id,
            subject_id=subject.id,
            unit_id=eff_unit_id,
            topic_id=eff_topic_id,
            message_text=message_text,
        )

        user_prompt = build_assistant_user_prompt(
            subject_name=subject.name,
            unit_title=unit_title,
            topic_title=topic_title,
            grounding_mode=eff_mode,
            context_summary=conv.context_summary,
            recent_messages=recent_msgs,
            current_question=message_text.strip(),
            grounding_block=grounding_block,
            visual_note=visual_note,
            student_profile_context=student_profile_context,
        )

        # In mock mode, do not require live vision capability if mock engine doesn't advertise it
        mode = AIRouter.get_execution_mode()
        use_vision_cap = bool(image_parts) and mode != AIMode.MOCK
        req_caps = ["structured_json", "vision"] if use_vision_cap else ["structured_json"]

        op_ctx = AIOperationContext(
            operation_id=f"asst-{conv.id}-{uuid.uuid4().hex[:8]}",
            student_id=student.id,
            subject_id=subject.id,
            unit_id=eff_unit_id,
            task=EducationalTaskCategory.FOLLOW_UP_LEARNING,
            academic_domain=AIRouter.infer_academic_domain(subject.name, unit_title or "", topic_title or ""),
            subject_name=subject.name,
            unit_title=unit_title,
            topic_title=topic_title,
            is_interactive=True,
            required_capabilities=req_caps,
            output_token_budget=2400,
            max_calls=1,
            max_tokens=6000,
        )

        try:
            exec_kwargs: Dict[str, Any] = {}
            if use_vision_cap:
                exec_kwargs["image_parts"] = image_parts
            reply, meta = await AIExecutionController.execute_structured(
                context=op_ctx,
                system_prompt=ASSISTANT_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=AssistantStructuredReply,
                session=session,
                **exec_kwargs,
            )
            full_answer = reply.answer_markdown.strip()
            if reply.supplementary_notes and reply.supplementary_notes.strip():
                full_answer += f"\n\n> **Note:** {reply.supplementary_notes.strip()}"

            cits, cit_warns = validate_and_snapshot_citations(
                [full_answer], valid_cit_map, claimed_ids=reply.citations_used
            )
            all_warns = list(dict.fromkeys([*grounding_warnings, *cit_warns]))
            follow_ups = [s.strip() for s in (reply.suggested_follow_ups or []) if s.strip()][:3]
            if not follow_ups:
                follow_ups = _deterministic_follow_ups(topic_title, unit_title)

            asst_msg = AssistantMessage(
                conversation_id=conv.id,
                student_id=student.id,
                subject_id=subject.id,
                role="assistant",
                content=full_answer,
                grounding_mode=eff_mode,
                citations_json=json.dumps(cits) if cits else None,
                grounding_warnings_json=json.dumps(all_warns) if all_warns else None,
                follow_up_suggestions_json=json.dumps(follow_ups),
                visual_analysis_used=bool(use_vision_cap),
                visual_locator_label=visual_locator_label if use_vision_cap else None,
                provenance=meta.provenance,
                provider=meta.provider_id,
                model=meta.model_id,
                status="completed",
                created_at=datetime.now(timezone.utc),
            )
            session.add(asst_msg)
            conv.message_count += 1
            conv.updated_at = datetime.now(timezone.utc)
            session.add(conv)
            session.commit()
            session.refresh(asst_msg)
            return cls._to_msg_read(session, asst_msg)
        except (AIRateLimitError, AIError) as exc:
            err_detail = str(exc)
            fail_msg = AssistantMessage(
                conversation_id=conv.id,
                student_id=student.id,
                subject_id=subject.id,
                role="assistant",
                content="Unable to generate a response right now due to AI provider limits or availability.",
                grounding_mode=eff_mode,
                provenance="failed",
                status="failed",
                error_message=err_detail,
                created_at=datetime.now(timezone.utc),
            )
            session.add(fail_msg)
            conv.message_count += 1
            conv.updated_at = datetime.now(timezone.utc)
            session.add(conv)
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS if isinstance(exc, AIRateLimitError) else status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=err_detail,
            )
