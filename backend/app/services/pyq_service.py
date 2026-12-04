"""Core PYQ Service (Phase 9): Library, Ingestion, Extraction, Review, Bank, Answers & Practice."""

import json
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.pyq import (
    PYQChoiceGroup,
    PYQPaper,
    PYQQuestion,
    PYQReviewRecord,
    PYQTopicMapping,
)
from app.models.question import Question
from app.models.subject import Subject, Topic, Unit
from app.models.test import Test
from app.schemas.pyq import (
    AIExtractedChunkOutput,
    PYQAnswerRequest,
    PYQAnswerUpdateRequest,
    PYQBulkAnswerExecuteResponse,
    PYQBulkAnswerPlanResponse,
    PYQBulkAnswerRequest,
    PYQChoiceGroupRead,
    PYQMappingUpdate,
    PYQPaperCreateText,
    PYQPaperDetail,
    PYQPaperSummary,
    PYQPaperUpdateMeta,
    PYQPracticeGenerateRequest,
    PYQQuestionBankResponse,
    PYQQuestionCreate,
    PYQQuestionRead,
    PYQQuestionUpdate,
    PYQSplitRequest,
    PYQSuggestedAnswerOutput,
    PYQTopicMappingRead,
)
from app.services.ai.errors import AIRateLimitError
from app.services.ai.types import EducationalTaskCategory
from app.services.generation_planner_service import sanitize_custom_instruction
from app.services.llm_client import get_llm_client
from app.services.progress_service import ProgressService
from app.services.pyq_choice_parser import (
    compute_group_attainable_marks,
    parse_deterministic_questions_from_pages,
)
from app.services.pyq_ingestion import (
    chunk_pages_bounded,
    compute_file_hash,
    extract_pages_from_document,
    fingerprint_question_text,
    normalize_question_text,
    sanitize_pyq_filename,
    validate_pyq_upload,
)
from app.services.pyq_mapping_service import (
    align_question_to_syllabus,
    build_pyq_answer_prompts,
    build_pyq_extraction_prompts,
)
from app.services.pyq_reconciliation import (
    deduplicate_and_merge_candidates,
    normalize_choice_rule_type,
    reconcile_extracted_persistence,
    serialize_reconciliation_gaps,
)
from app.services.storage import get_storage

logger = logging.getLogger("studiy.pyq")


class PYQService:
    @staticmethod
    def _verify_subject(session: Session, subject_id: int, student_id: int) -> Subject:
        subj = session.get(Subject, subject_id)
        if not subj:
            raise HTTPException(status_code=404, detail="Subject not found.")
        if subj.student_id != student_id:
            raise HTTPException(status_code=403, detail="Access denied to this subject.")
        return subj

    @staticmethod
    def _get_owned_paper(session: Session, paper_id: int, student_id: int) -> PYQPaper:
        p = session.get(PYQPaper, paper_id)
        if not p:
            raise HTTPException(status_code=404, detail="PYQ paper not found.")
        if p.student_id != student_id:
            raise HTTPException(status_code=403, detail="Access denied to this PYQ paper.")
        return p

    @staticmethod
    def _get_owned_question(session: Session, question_id: int, student_id: int) -> PYQQuestion:
        q = session.get(PYQQuestion, question_id)
        if not q:
            raise HTTPException(status_code=404, detail="PYQ question not found.")
        if q.student_id != student_id:
            raise HTTPException(status_code=403, detail="Access denied to this PYQ question.")
        return q

    @staticmethod
    def _recompute_paper_marks(session: Session, paper: PYQPaper) -> None:
        groups = session.exec(select(PYQChoiceGroup).where(PYQChoiceGroup.paper_id == paper.id)).all()
        questions = session.exec(select(PYQQuestion).where(PYQQuestion.paper_id == paper.id)).all()

        q_by_group: Dict[Optional[int], List[PYQQuestion]] = {}
        for q in questions:
            q_by_group.setdefault(q.choice_group_id, []).append(q)

        offered = sum(float(q.marks) for q in questions if q.marks is not None)
        paper.total_offered_marks = round(offered, 1) if any(q.marks is not None for q in questions) else None

        if groups:
            att_total = 0.0
            comp_total = 0.0
            opt_total = 0.0
            all_known = True
            for g in groups:
                gq = q_by_group.get(g.id, [])
                att, comp, opt = compute_group_attainable_marks(
                    g.rule_type, g.required_count, [q.marks for q in gq], g.marks_per_question
                )
                g.attainable_marks = att
                session.add(g)
                if att is None:
                    all_known = False
                else:
                    att_total += att
                    comp_total += comp
                    opt_total += opt
            # Add ungrouped compulsory questions
            for q in q_by_group.get(None, []):
                if q.marks is not None and q.is_compulsory:
                    att_total += float(q.marks)
                    comp_total += float(q.marks)
            paper.max_attainable_marks = round(att_total, 1) if all_known else paper.max_attainable_marks
            paper.compulsory_marks = round(comp_total, 1)
            paper.optional_marks = round(opt_total, 1)
        else:
            known_comp = sum(float(q.marks) for q in questions if q.marks is not None and q.is_compulsory)
            paper.compulsory_marks = round(known_comp, 1)
            paper.optional_marks = 0.0
            if questions and all(q.marks is not None for q in questions):
                paper.max_attainable_marks = round(known_comp, 1)

        session.add(paper)

    @staticmethod
    def _build_question_reads(
        session: Session,
        questions: List[PYQQuestion],
        paper_map: Optional[Dict[int, PYQPaper]] = None,
    ) -> List[PYQQuestionRead]:
        if not questions:
            return []
        q_ids = [q.id for q in questions]
        mappings = session.exec(select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id.in_(q_ids))).all()
        unit_ids = list({m.unit_id for m in mappings if m.unit_id})
        topic_ids = list({m.topic_id for m in mappings if m.topic_id})
        u_map = {u.id: u for u in session.exec(select(Unit).where(Unit.id.in_(unit_ids))).all()} if unit_ids else {}
        t_map = {t.id: t for t in session.exec(select(Topic).where(Topic.id.in_(topic_ids))).all()} if topic_ids else {}

        maps_by_q: Dict[int, List[PYQTopicMappingRead]] = {}
        for m in mappings:
            maps_by_q.setdefault(m.pyq_question_id, []).append(
                PYQTopicMappingRead(
                    id=m.id,
                    pyq_question_id=m.pyq_question_id,
                    unit_id=m.unit_id,
                    unit_title=u_map[m.unit_id].title if m.unit_id in u_map else None,
                    topic_id=m.topic_id,
                    topic_title=t_map[m.topic_id].title if m.topic_id in t_map else None,
                    is_primary=m.is_primary,
                    mapping_status=m.mapping_status,
                    evidence_reason=m.evidence_reason,
                    source=m.source,
                )
            )

        # Compute duplicate counts per fingerprint for this student/subject
        fps = list({q.text_fingerprint for q in questions})
        subj_id = questions[0].subject_id
        stud_id = questions[0].student_id
        all_fp_rows = session.exec(
            select(PYQQuestion.text_fingerprint).where(
                PYQQuestion.student_id == stud_id,
                PYQQuestion.subject_id == subj_id,
                PYQQuestion.text_fingerprint.in_(fps),
            )
        ).all()
        fp_counts: Dict[str, int] = {}
        for fp in all_fp_rows:
            fp_counts[fp] = fp_counts.get(fp, 0) + 1

        out: List[PYQQuestionRead] = []
        for q in questions:
            p_obj = paper_map.get(q.paper_id) if paper_map else None
            ans_obj = None
            if q.suggested_answer_json:
                try:
                    ans_obj = PYQSuggestedAnswerOutput.model_validate_json(q.suggested_answer_json)
                except Exception:
                    ans_obj = None
            out.append(
                PYQQuestionRead(
                    id=q.id,
                    paper_id=q.paper_id,
                    paper_title=p_obj.title if p_obj else None,
                    resource_type=getattr(p_obj, "resource_type", "previous_year_paper") if p_obj else "previous_year_paper",
                    teacher_or_source=getattr(p_obj, "teacher_or_source", None) if p_obj else None,
                    exam_year=p_obj.exam_year if p_obj else None,
                    exam_session=p_obj.exam_session if p_obj else None,
                    subject_id=q.subject_id,
                    choice_group_id=q.choice_group_id,
                    question_number=q.question_number,
                    parent_question_number=q.parent_question_number,
                    original_text=q.original_text,
                    marks=q.marks,
                    source_page=q.source_page,
                    source_excerpt=q.source_excerpt,
                    question_type=q.question_type,
                    is_compulsory=q.is_compulsory,
                    has_diagram_dependency=q.has_diagram_dependency,
                    missing_context_reason=getattr(q, "missing_context_reason", None),
                    is_out_of_syllabus=q.is_out_of_syllabus,
                    extraction_confidence=q.extraction_confidence,
                    mapping_status=q.mapping_status,
                    student_confirmed=q.student_confirmed,
                    mappings=maps_by_q.get(q.id, []),
                    has_saved_answer=ans_obj is not None,
                    suggested_answer=ans_obj,
                    answer_provenance=q.answer_provenance,
                    answer_provider=q.answer_provider,
                    answer_model=q.answer_model,
                    answer_is_edited=getattr(q, "answer_is_edited", False),
                    answer_source_type=getattr(q, "answer_source_type", None),
                    practice_attempts_count=getattr(q, "practice_attempts_count", 0),
                    duplicate_count=fp_counts.get(q.text_fingerprint, 1),
                )
            )
        return out

    @classmethod
    def _persist_extracted_items(
        cls,
        session: Session,
        paper: PYQPaper,
        choice_groups_data: List[dict],
        questions_data: List[dict],
        provenance: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        dedup_diagnostics: Optional[List[str]] = None,
        dedup_conflicts: Optional[List[dict]] = None,
        extra_gaps: Optional[List[str]] = None,
    ) -> dict:
        units = session.exec(select(Unit).where(Unit.subject_id == paper.subject_id).order_by(Unit.order)).all()
        u_ids = [u.id for u in units]
        topics = session.exec(select(Topic).where(Topic.unit_id.in_(u_ids)).order_by(Topic.order)).all() if u_ids else []

        group_map: Dict[str, PYQChoiceGroup] = {}
        persisted_groups: List[PYQChoiceGroup] = []
        for cg_d in choice_groups_data:
            norm_rule, req_cnt, off_cnt, is_ambig = normalize_choice_rule_type(
                cg_d.get("rule_type"),
                cg_d.get("instruction_text"),
                cg_d.get("required_count"),
                cg_d.get("offered_count"),
            )
            cg = PYQChoiceGroup(
                paper_id=paper.id,
                group_label=cg_d["group_label"],
                instruction_text=cg_d.get("instruction_text"),
                rule_type=norm_rule,
                required_count=req_cnt,
                offered_count=off_cnt,
                marks_per_question=cg_d.get("marks_per_question"),
                is_ambiguous=bool(cg_d.get("is_ambiguous", is_ambig)),
            )
            session.add(cg)
            session.commit()
            session.refresh(cg)
            group_map[cg.group_label] = cg
            persisted_groups.append(cg)

        now = datetime.now(timezone.utc)
        persisted_questions: List[PYQQuestion] = []
        for qd in questions_data:
            orig_txt = (qd.get("original_text") or "").strip()
            if not orig_txt:
                continue
            norm = normalize_question_text(orig_txt)
            fp = fingerprint_question_text(orig_txt)
            cg_obj = group_map.get(qd.get("choice_group_label") or "")

            m_status, m_items = align_question_to_syllabus(
                orig_txt,
                units,
                topics,
                unit_hint=qd.get("choice_group_label"),
            )
            pq = PYQQuestion(
                paper_id=paper.id,
                student_id=paper.student_id,
                subject_id=paper.subject_id,
                choice_group_id=cg_obj.id if cg_obj else None,
                question_number=qd["question_number"],
                parent_question_number=qd.get("parent_question_number"),
                original_text=orig_txt,
                normalized_text=norm,
                text_fingerprint=fp,
                marks=qd.get("marks"),
                source_page=qd.get("source_page"),
                source_excerpt=qd.get("source_excerpt"),
                question_type=qd.get("question_type", "short_answer"),
                is_compulsory=bool(qd.get("is_compulsory", True)),
                has_diagram_dependency=bool(qd.get("has_diagram_dependency", False)),
                is_out_of_syllabus=(m_status == "out_of_syllabus"),
                extraction_confidence=qd.get("extraction_confidence", "medium"),
                mapping_status=m_status,
                student_confirmed=False,
                created_at=now,
                updated_at=now,
            )
            session.add(pq)
            session.commit()
            session.refresh(pq)
            persisted_questions.append(pq)

            for mi in m_items:
                session.add(
                    PYQTopicMapping(
                        pyq_question_id=pq.id,
                        unit_id=mi["unit_id"],
                        topic_id=mi["topic_id"],
                        is_primary=mi["is_primary"],
                        mapping_status=mi["mapping_status"],
                        evidence_reason=mi["evidence_reason"],
                        source=mi["source"],
                    )
                )

        reconciliation = reconcile_extracted_persistence(
            merged_candidates=questions_data,
            persisted_questions=persisted_questions,
            choice_groups=persisted_groups,
            diagnostics=dedup_diagnostics or [],
            conflicts=dedup_conflicts or [],
        )
        if reconciliation["status"] == "reconciliation_failed":
            paper.extraction_status = "failed"
            paper.extraction_completeness = "reconciliation_failed"
            paper.review_status = "needs_review"
        elif reconciliation["status"] == "reconciliation_conflict":
            paper.extraction_status = "extracted"
            paper.extraction_completeness = "reconciliation_conflict"
            paper.review_status = "needs_review"
        else:
            if not persisted_questions:
                paper.extraction_status = "failed"
                paper.extraction_completeness = "no_questions_extracted"
                paper.review_status = "needs_review"
            else:
                paper.extraction_status = "extracted"
                if extra_gaps:
                    paper.extraction_completeness = "partial_chunk_failed"
                else:
                    paper.extraction_completeness = "complete"

        gaps_json = serialize_reconciliation_gaps(extra_gaps or [], reconciliation)
        if gaps_json:
            paper.extraction_gaps_json = gaps_json

        paper.provenance = provenance
        paper.provider = provider
        paper.model = model
        paper.updated_at = now
        cls._recompute_paper_marks(session, paper)
        session.commit()
        return reconciliation

    @classmethod
    async def upload_paper_file(
        cls,
        session: Session,
        student_id: int,
        subject_id: int,
        title: str,
        filename: str,
        content: bytes,
        meta: Dict[str, object],
        use_ai: bool = False,
        force_ai: bool = False,
    ) -> PYQPaperDetail:
        subj = cls._verify_subject(session, subject_id, student_id)
        ext = validate_pyq_upload(filename, content)
        file_hash = compute_file_hash(content)

        dup = session.exec(
            select(PYQPaper).where(
                PYQPaper.student_id == student_id,
                PYQPaper.subject_id == subject_id,
                PYQPaper.file_hash == file_hash,
            )
        ).first()
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate paper detected (already uploaded as '{dup.title}', ID {dup.id}).",
            )

        pages, requires_transcription = extract_pages_from_document(ext, content)
        safe_name = sanitize_pyq_filename(filename)
        stored_path = get_storage().save_file(student_id, subject_id, f"pyq_{file_hash[:10]}_{safe_name}", content)

        now = datetime.now(timezone.utc)
        joined_excerpt = "\n".join(t for _, t in pages if t)[:2000]
        inferred_rt = str(meta.get("resource_type") or "previous_year_paper")
        name_blob = f"{safe_name} {title}".lower()
        if inferred_rt == "previous_year_paper" and ("question bank" in name_blob or "question_bank" in name_blob):
            inferred_rt = "teacher_question_bank"

        paper = PYQPaper(
            student_id=student_id,
            subject_id=subject_id,
            title=title.strip() or safe_name,
            resource_type=inferred_rt,
            source_description=meta.get("source_description"),
            teacher_or_source=meta.get("teacher_or_source"),
            original_filename=safe_name,
            file_path=stored_path,
            file_hash=file_hash,
            source_type=ext.lstrip("."),
            page_count=len(pages),
            exam_year=meta.get("exam_year"),
            semester=meta.get("semester"),
            exam_session=meta.get("exam_session"),
            institution=meta.get("institution"),
            course_branch=meta.get("course_branch"),
            subject_code=meta.get("subject_code"),
            syllabus_version=meta.get("syllabus_version"),
            exam_type=meta.get("exam_type"),
            duration_mins=meta.get("duration_mins"),
            extraction_status="requires_transcription" if requires_transcription else "pending",
            extraction_completeness="scanned_no_text" if requires_transcription else "pending",
            review_status="unreviewed",
            raw_text_excerpt=joined_excerpt,
            created_at=now,
            updated_at=now,
        )
        session.add(paper)
        session.commit()
        session.refresh(paper)

        if not requires_transcription:
            await cls._run_extraction_for_pages(session, paper, subj, pages, use_ai=use_ai, force_ai=force_ai)

        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="exam_resource_imported",
            title=f"Imported {paper.resource_type.replace('_', ' ').title()}: {paper.title}",
            description=f"{subj.name} ({paper.source_type})",
            subject_id=subj.id,
            entity_type="pyq_paper",
            entity_id=paper.id,
            dedupe_key=f"exam_res_imp:{student_id}:{paper.id}",
        )
        session.commit()
        return cls.get_paper_detail(session, paper.id, student_id)

    @classmethod
    async def create_paper_from_text(
        cls,
        session: Session,
        student_id: int,
        req: PYQPaperCreateText,
        use_ai: bool = False,
        force_ai: bool = False,
    ) -> PYQPaperDetail:
        subj = cls._verify_subject(session, req.subject_id, student_id)
        raw_bytes = req.raw_text.strip().encode("utf-8")
        file_hash = compute_file_hash(raw_bytes)

        dup = session.exec(
            select(PYQPaper).where(
                PYQPaper.student_id == student_id,
                PYQPaper.subject_id == req.subject_id,
                PYQPaper.file_hash == file_hash,
            )
        ).first()
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate paper text detected (already uploaded as '{dup.title}', ID {dup.id}).",
            )

        # Support explicit [Page N] markers or treat as page 1
        pages = [(1, req.raw_text.strip())]
        now = datetime.now(timezone.utc)
        paper = PYQPaper(
            student_id=student_id,
            subject_id=req.subject_id,
            title=req.title.strip(),
            resource_type=req.resource_type,
            source_description=req.source_description,
            teacher_or_source=req.teacher_or_source,
            file_hash=file_hash,
            source_type="pasted_text",
            page_count=1,
            exam_year=req.exam_year,
            semester=req.semester,
            exam_session=req.exam_session,
            institution=req.institution,
            course_branch=req.course_branch,
            subject_code=req.subject_code,
            syllabus_version=req.syllabus_version,
            exam_type=req.exam_type,
            duration_mins=req.duration_mins,
            extraction_status="pending",
            extraction_completeness="pending",
            review_status="unreviewed",
            raw_text_excerpt=req.raw_text.strip()[:2000],
            created_at=now,
            updated_at=now,
        )
        session.add(paper)
        session.commit()
        session.refresh(paper)

        await cls._run_extraction_for_pages(session, paper, subj, pages, use_ai=use_ai, force_ai=force_ai)
        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="exam_resource_imported",
            title=f"Imported {paper.resource_type.replace('_', ' ').title()}: {paper.title}",
            description=f"{subj.name} (pasted_text)",
            subject_id=subj.id,
            entity_type="pyq_paper",
            entity_id=paper.id,
            dedupe_key=f"exam_res_imp:{student_id}:{paper.id}",
        )
        session.commit()
        return cls.get_paper_detail(session, paper.id, student_id)

    @classmethod
    async def _run_extraction_for_pages(
        cls,
        session: Session,
        paper: PYQPaper,
        subj: Subject,
        pages: List[Tuple[int, str]],
        use_ai: bool = False,
        force_ai: bool = False,
    ) -> None:
        cg_data, q_data = ([], []) if (use_ai and force_ai) else parse_deterministic_questions_from_pages(pages)
        if getattr(paper, "resource_type", "previous_year_paper") not in ("previous_year_paper", "model_paper"):
            # Question banks, important-question lists, and assignments are not forced into exam choice rules
            cg_data = []
        prov = "deterministic"
        provider_id = None
        model_id = None
        gaps: List[str] = []

        dedup_diags: List[str] = []
        dedup_conflicts: List[dict] = []
        if use_ai and (force_ai or not q_data):
            from app.models.ai_usage import AIOperation
            from app.services.ai.types import AIOperationContext
            import uuid as _uuid

            chunks = chunk_pages_bounded(pages, max_chars_per_chunk=2800)
            llm = get_llm_client()
            extract_op_ctx = AIOperationContext(
                operation_id=f"pyq-extract-{paper.id}",
                student_id=paper.student_id,
                subject_id=subj.id,
                task=EducationalTaskCategory.PYQ_EXTRACTION,
                subject_name=subj.name,
                call_budget=max(1, len(chunks)),
                max_calls=max(1, len(chunks)),
                output_token_budget=2200,
            )
            prior_ops = session.exec(
                select(AIOperation).where(AIOperation.operation_id.like(f"pyq-extract-{paper.id}-%"))
            ).all()
            if prior_ops:
                extract_op_ctx.calls_made = len(prior_ops)
                extract_op_ctx.tokens_consumed = sum((op.total_tokens or 0) for op in prior_ops)

            raw_q_data: List[dict] = []
            for idx, ch in enumerate(chunks):
                can_ok, can_msg = extract_op_ctx.can_call()
                if not can_ok:
                    gaps.append(f"Chunk {idx + 1} skipped ({can_msg}); earlier questions were preserved.")
                    break
                block_txt = "\n".join(f"[Page {pn}]\n{pt}" for pn, pt in ch)
                sys_p, usr_p = build_pyq_extraction_prompts(
                    subj.name,
                    block_txt,
                    resource_type=getattr(paper, "resource_type", "previous_year_paper"),
                )
                est_output_cap = max(1200, min(2200, len(block_txt) // 2 + 450))
                chunk_ctx = AIOperationContext(
                    operation_id=f"pyq-extract-{paper.id}-c{idx}-{_uuid.uuid4().hex[:4]}",
                    student_id=paper.student_id,
                    subject_id=subj.id,
                    task=EducationalTaskCategory.PYQ_EXTRACTION,
                    subject_name=subj.name,
                    call_budget=extract_op_ctx.call_budget,
                    calls_made=extract_op_ctx.calls_made,
                    max_calls=extract_op_ctx.max_calls,
                    tokens_consumed=extract_op_ctx.tokens_consumed,
                    output_token_budget=est_output_cap,
                )
                try:
                    out, meta = await llm.generate_structured_with_meta(
                        system_prompt=sys_p,
                        user_prompt=usr_p,
                        response_schema=AIExtractedChunkOutput,
                        task=EducationalTaskCategory.PYQ_EXTRACTION,
                        student_id=paper.student_id,
                        subject_id=subj.id,
                        subject_name=subj.name,
                        max_tokens=est_output_cap,
                        session=session,
                        context=chunk_ctx,
                    )
                    extract_op_ctx.calls_made = max(extract_op_ctx.calls_made + 1, chunk_ctx.calls_made)
                    extract_op_ctx.tokens_consumed = max(extract_op_ctx.tokens_consumed, chunk_ctx.tokens_consumed)
                except Exception as exc:
                    fr = str(getattr(exc, "finish_reason", "") or "")
                    if raw_q_data:
                        gaps.append(f"Chunk {idx + 1} failed ({fr or 'error'}); earlier questions were preserved.")
                        break
                    paper.extraction_status = "failed"
                    paper.extraction_completeness = "partial_truncated" if "MAX_TOKENS" in fr.upper() else "failed"
                    session.add(paper)
                    session.commit()
                    if "MAX_TOKENS" in fr.upper() or "truncated" in str(exc).lower():
                        raise HTTPException(
                            status_code=502,
                            detail="AI extraction output was truncated before completing all questions. Please paste a shorter section or fewer pages at a time.",
                        )
                    raise
                prov = "mock" if getattr(meta, "provider", "") == "mock" else "ai_live"
                provider_id = getattr(meta, "provider", None)
                model_id = getattr(meta, "model", None)
                if getattr(paper, "resource_type", "previous_year_paper") in ("previous_year_paper", "model_paper"):
                    for cg in out.choice_groups:
                        cg_data.append(cg.model_dump())
                for q in out.questions:
                    raw_q_data.append(q.model_dump())
            q_data, dedup_diags, dedup_conflicts = deduplicate_and_merge_candidates(raw_q_data)
        else:
            q_data, dedup_diags, dedup_conflicts = deduplicate_and_merge_candidates(q_data)

        cls._persist_extracted_items(
            session,
            paper,
            cg_data,
            q_data,
            prov,
            provider_id,
            model_id,
            dedup_diagnostics=dedup_diags,
            dedup_conflicts=dedup_conflicts,
            extra_gaps=gaps,
        )

    @classmethod
    def list_papers(cls, session: Session, subject_id: int, student_id: int) -> List[PYQPaperSummary]:
        cls._verify_subject(session, subject_id, student_id)
        papers = session.exec(
            select(PYQPaper)
            .where(PYQPaper.subject_id == subject_id, PYQPaper.student_id == student_id)
            .order_by(PYQPaper.created_at.desc())
        ).all()
        p_ids = [p.id for p in papers]
        q_rows = session.exec(select(PYQQuestion).where(PYQQuestion.paper_id.in_(p_ids))).all() if p_ids else []
        q_cnt: Dict[int, int] = {}
        conf_cnt: Dict[int, int] = {}
        for q in q_rows:
            q_cnt[q.paper_id] = q_cnt.get(q.paper_id, 0) + 1
            if q.student_confirmed:
                conf_cnt[q.paper_id] = conf_cnt.get(q.paper_id, 0) + 1

        return [
            PYQPaperSummary(
                **p.model_dump(),
                extraction_gaps=json.loads(p.extraction_gaps_json) if p.extraction_gaps_json else [],
                question_count=q_cnt.get(p.id, 0),
                confirmed_question_count=conf_cnt.get(p.id, 0),
            )
            for p in papers
        ]

    @classmethod
    def get_paper_detail(cls, session: Session, paper_id: int, student_id: int) -> PYQPaperDetail:
        p = cls._get_owned_paper(session, paper_id, student_id)
        groups = session.exec(select(PYQChoiceGroup).where(PYQChoiceGroup.paper_id == p.id)).all()
        questions = session.exec(select(PYQQuestion).where(PYQQuestion.paper_id == p.id).order_by(PYQQuestion.id)).all()
        q_reads = cls._build_question_reads(session, questions, {p.id: p})
        return PYQPaperDetail(
            **p.model_dump(),
            extraction_gaps=json.loads(p.extraction_gaps_json) if p.extraction_gaps_json else [],
            question_count=len(questions),
            confirmed_question_count=sum(1 for q in questions if q.student_confirmed),
            choice_groups=[PYQChoiceGroupRead(**g.model_dump()) for g in groups],
            questions=q_reads,
        )

    @classmethod
    def update_paper_meta(cls, session: Session, paper_id: int, student_id: int, req: PYQPaperUpdateMeta) -> PYQPaperDetail:
        p = cls._get_owned_paper(session, paper_id, student_id)
        for field, val in req.model_dump(exclude_unset=True).items():
            setattr(p, field, val)
        p.updated_at = datetime.now(timezone.utc)
        session.add(p)
        session.commit()
        return cls.get_paper_detail(session, p.id, student_id)

    @classmethod
    def delete_paper(cls, session: Session, paper_id: int, student_id: int) -> dict:
        p = cls._get_owned_paper(session, paper_id, student_id)
        if p.file_path:
            get_storage().delete_file(p.file_path)
        for q in session.exec(select(PYQQuestion).where(PYQQuestion.paper_id == p.id)).all():
            for m in session.exec(select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id == q.id)).all():
                session.delete(m)
            session.flush()
            session.delete(q)
        session.flush()
        for cg in session.exec(select(PYQChoiceGroup).where(PYQChoiceGroup.paper_id == p.id)).all():
            session.delete(cg)
        for rr in session.exec(select(PYQReviewRecord).where(PYQReviewRecord.paper_id == p.id)).all():
            session.delete(rr)
        session.flush()
        session.delete(p)
        session.commit()
        return {"ok": True}

    @classmethod
    def update_question(cls, session: Session, question_id: int, student_id: int, req: PYQQuestionUpdate) -> PYQQuestionRead:
        q = cls._get_owned_question(session, question_id, student_id)
        for field, val in req.model_dump(exclude_unset=True).items():
            setattr(q, field, val)
        if req.original_text is not None:
            q.normalized_text = normalize_question_text(req.original_text)
            q.text_fingerprint = fingerprint_question_text(req.original_text)
        if req.is_out_of_syllabus is True:
            q.mapping_status = "out_of_syllabus"
        q.updated_at = datetime.now(timezone.utc)
        session.add(q)
        session.add(PYQReviewRecord(paper_id=q.paper_id, student_id=student_id, action="edited_question", details_json=json.dumps({"question_id": q.id})))
        paper = session.get(PYQPaper, q.paper_id)
        if paper:
            cls._recompute_paper_marks(session, paper)
        session.commit()
        return cls._build_question_reads(session, [q], {paper.id: paper} if paper else None)[0]

    @classmethod
    def split_question(cls, session: Session, question_id: int, student_id: int, req: PYQSplitRequest) -> List[PYQQuestionRead]:
        q = cls._get_owned_question(session, question_id, student_id)
        if req.split_index >= len(q.original_text) - 3:
            raise HTTPException(status_code=400, detail="Invalid split_index for question text.")
        part1 = q.original_text[:req.split_index].strip()
        part2 = q.original_text[req.split_index:].strip()
        q.original_text = part1
        q.normalized_text = normalize_question_text(part1)
        q.text_fingerprint = fingerprint_question_text(part1)
        if req.first_marks is not None:
            q.marks = req.first_marks
        q.updated_at = datetime.now(timezone.utc)
        session.add(q)

        q2 = PYQQuestion(
            paper_id=q.paper_id,
            student_id=q.student_id,
            subject_id=q.subject_id,
            choice_group_id=q.choice_group_id,
            question_number=req.second_question_number,
            parent_question_number=q.parent_question_number,
            original_text=part2,
            normalized_text=normalize_question_text(part2),
            text_fingerprint=fingerprint_question_text(part2),
            marks=req.second_marks,
            source_page=q.source_page,
            question_type=q.question_type,
            is_compulsory=q.is_compulsory,
        )
        session.add(q2)
        session.add(PYQReviewRecord(paper_id=q.paper_id, student_id=student_id, action="split", details_json=json.dumps({"source_id": q.id})))
        session.commit()
        session.refresh(q2)
        return cls._build_question_reads(session, [q, q2])

    @classmethod
    def merge_questions(cls, session: Session, question_id: int, student_id: int, target_question_id: int) -> PYQQuestionRead:
        q1 = cls._get_owned_question(session, question_id, student_id)
        q2 = cls._get_owned_question(session, target_question_id, student_id)
        if q1.paper_id != q2.paper_id or q1.id == q2.id:
            raise HTTPException(status_code=400, detail="Questions must belong to the same paper and be distinct.")
        merged = f"{q1.original_text.strip()} {q2.original_text.strip()}"
        q1.original_text = merged
        q1.normalized_text = normalize_question_text(merged)
        q1.text_fingerprint = fingerprint_question_text(merged)
        if q1.marks is not None and q2.marks is not None:
            q1.marks = q1.marks + q2.marks
        for m in session.exec(select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id == q2.id)).all():
            session.delete(m)
        session.delete(q2)
        session.add(q1)
        session.add(PYQReviewRecord(paper_id=q1.paper_id, student_id=student_id, action="merged", details_json=json.dumps({"kept": q1.id, "removed": q2.id})))
        session.commit()
        return cls._build_question_reads(session, [q1])[0]

    @classmethod
    def update_question_mappings(cls, session: Session, question_id: int, student_id: int, req: PYQMappingUpdate) -> PYQQuestionRead:
        q = cls._get_owned_question(session, question_id, student_id)
        for existing in session.exec(select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id == q.id)).all():
            session.delete(existing)

        if req.is_out_of_syllabus:
            q.is_out_of_syllabus = True
            q.mapping_status = "out_of_syllabus"
        else:
            q.is_out_of_syllabus = False
            q.mapping_status = req.mappings[0].mapping_status if req.mappings else "unmapped"
            for mi in req.mappings:
                if mi.topic_id:
                    top = session.get(Topic, mi.topic_id)
                    unit = session.get(Unit, top.unit_id) if top else None
                    if not top or not unit or unit.subject_id != q.subject_id:
                        raise HTTPException(status_code=403, detail="Topic does not belong to this subject.")
                session.add(
                    PYQTopicMapping(
                        pyq_question_id=q.id,
                        unit_id=mi.unit_id,
                        topic_id=mi.topic_id,
                        is_primary=mi.is_primary,
                        mapping_status=mi.mapping_status,
                        evidence_reason=mi.evidence_reason or "Student confirmed mapping",
                        source="manual",
                    )
                )
        q.updated_at = datetime.now(timezone.utc)
        session.add(q)
        session.add(PYQReviewRecord(paper_id=q.paper_id, student_id=student_id, action="edited_mapping", details_json=json.dumps({"question_id": q.id})))
        session.commit()
        return cls._build_question_reads(session, [q])[0]

    @classmethod
    def confirm_paper(cls, session: Session, paper_id: int, student_id: int) -> PYQPaperDetail:
        p = cls._get_owned_paper(session, paper_id, student_id)
        if p.extraction_completeness in ("reconciliation_failed", "reconciliation_conflict", "partial_truncated", "failed"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot confirm paper while extraction completeness is '{p.extraction_completeness}'. Resolve extraction/reconciliation issues first.",
            )
        questions = session.exec(select(PYQQuestion).where(PYQQuestion.paper_id == p.id)).all()
        if len(questions) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot confirm an exam resource with 0 extracted questions. Add questions manually or re-run extraction first.",
            )
        now = datetime.now(timezone.utc)
        for q in questions:
            q.student_confirmed = True
            q.updated_at = now
            session.add(q)
        p.review_status = "confirmed"
        p.updated_at = now
        cls._recompute_paper_marks(session, p)
        session.add(PYQReviewRecord(paper_id=p.id, student_id=student_id, action="confirmed_paper"))
        session.commit()

        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="pyq_paper_confirmed",
            title=f"Confirmed {p.resource_type.replace('_', ' ').title()}: {p.title}",
            description=f"{len(questions)} questions confirmed",
            subject_id=p.subject_id,
            entity_type="pyq_paper",
            entity_id=p.id,
            dedupe_key=f"pyq_confirm:{student_id}:{p.id}",
        )
        return cls.get_paper_detail(session, p.id, student_id)

    @classmethod
    def add_question(
        cls,
        session: Session,
        paper_id: int,
        student_id: int,
        req: PYQQuestionCreate,
    ) -> PYQQuestionRead:
        p = cls._get_owned_paper(session, paper_id, student_id)
        subj = session.get(Subject, p.subject_id)
        units = session.exec(select(Unit).where(Unit.subject_id == p.subject_id).order_by(Unit.order)).all()
        unit_ids = [u.id for u in units]
        topics = session.exec(select(Topic).where(Topic.unit_id.in_(unit_ids)).order_by(Topic.order)).all() if unit_ids else []
        norm = normalize_question_text(req.original_text)
        fp = fingerprint_question_text(req.original_text)
        m_status, map_items = align_question_to_syllabus(req.original_text, units, topics)
        now = datetime.now(timezone.utc)
        pq = PYQQuestion(
            paper_id=p.id,
            student_id=student_id,
            subject_id=p.subject_id,
            question_number=req.question_number.strip(),
            original_text=req.original_text.strip(),
            normalized_text=norm,
            text_fingerprint=fp,
            marks=req.marks,
            source_page=1,
            source_excerpt=req.original_text.strip()[:240],
            question_type=req.question_type,
            is_compulsory=True,
            has_diagram_dependency=req.has_diagram_dependency,
            missing_context_reason=req.missing_context_reason,
            is_out_of_syllabus=(m_status == "out_of_syllabus"),
            extraction_confidence="high",
            mapping_status=m_status,
            student_confirmed=(p.review_status == "confirmed"),
            created_at=now,
            updated_at=now,
        )
        session.add(pq)
        session.flush()
        for mp in map_items:
            session.add(PYQTopicMapping(pyq_question_id=pq.id, **mp))
        cls._recompute_paper_marks(session, p)
        session.commit()
        session.refresh(pq)
        return cls._build_question_reads(session, [pq], {p.id: p})[0]

    @classmethod
    def get_question_bank(
        cls,
        session: Session,
        subject_id: int,
        student_id: int,
        resource_type: Optional[str] = None,
        paper_id: Optional[int] = None,
        unit_id: Optional[int] = None,
        topic_id: Optional[int] = None,
        exam_year: Optional[int] = None,
        marks: Optional[float] = None,
        question_type: Optional[str] = None,
        mapping_status: Optional[str] = None,
        repeated_only: bool = False,
        is_compulsory: Optional[bool] = None,
        has_answer: Optional[bool] = None,
        missing_context: Optional[bool] = None,
        search: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> PYQQuestionBankResponse:
        cls._verify_subject(session, subject_id, student_id)
        papers = session.exec(
            select(PYQPaper).where(
                PYQPaper.subject_id == subject_id,
                PYQPaper.student_id == student_id,
                PYQPaper.review_status == "confirmed",
            )
        ).all()
        paper_map = {p.id: p for p in papers}
        if not paper_map:
            return PYQQuestionBankResponse(items=[], total=0, limit=limit, offset=offset, has_more=False)

        questions = session.exec(
            select(PYQQuestion).where(
                PYQQuestion.paper_id.in_(list(paper_map.keys())),
                PYQQuestion.student_confirmed == True,
            ).order_by(PYQQuestion.id.desc())
        ).all()
        reads = cls._build_question_reads(session, questions, paper_map)

        filtered: List[PYQQuestionRead] = []
        s_lower = (search or "").strip().lower()
        for r in reads:
            if resource_type and r.resource_type != resource_type:
                continue
            if paper_id is not None and r.paper_id != paper_id:
                continue
            if exam_year is not None and r.exam_year != exam_year:
                continue
            if marks is not None and r.marks != marks:
                continue
            if question_type and r.question_type != question_type:
                continue
            if mapping_status and r.mapping_status != mapping_status:
                continue
            if repeated_only and r.duplicate_count <= 1:
                continue
            if is_compulsory is not None and r.is_compulsory != is_compulsory:
                continue
            if has_answer is not None and r.has_saved_answer != has_answer:
                continue
            if missing_context is not None and (r.has_diagram_dependency or bool(r.missing_context_reason)) != missing_context:
                continue
            if unit_id is not None and not any(m.unit_id == unit_id for m in r.mappings):
                continue
            if topic_id is not None and not any(m.topic_id == topic_id for m in r.mappings):
                continue
            if s_lower and s_lower not in r.original_text.lower():
                continue
            filtered.append(r)

        total = len(filtered)
        sliced = filtered[offset: offset + limit]
        return PYQQuestionBankResponse(items=sliced, total=total, limit=limit, offset=offset, has_more=(offset + limit) < total)

    @classmethod
    async def generate_suggested_answer(
        cls,
        session: Session,
        question_id: int,
        student_id: int,
        req: PYQAnswerRequest,
        max_tokens: Optional[int] = None,
        context: Optional[object] = None,
    ) -> PYQQuestionRead:
        q = cls._get_owned_question(session, question_id, student_id)
        paper = session.get(PYQPaper, q.paper_id)
        if q.suggested_answer_json and not req.regenerate:
            return cls._build_question_reads(session, [q], {paper.id: paper} if paper else None)[0]

        if q.has_diagram_dependency or getattr(q, "missing_context_reason", None):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot generate a suggested answer when required diagram, table, or numerical context is missing. Transcribe or edit the question first.",
            )

        subj = session.get(Subject, q.subject_id)
        primary_map = session.exec(
            select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id == q.id, PYQTopicMapping.is_primary == True)
        ).first()
        topic = session.get(Topic, primary_map.topic_id) if (primary_map and primary_map.topic_id) else None
        cleaned_instr, _ = sanitize_custom_instruction(req.custom_instruction)

        sys_p, usr_p = build_pyq_answer_prompts(
            subject_name=subj.name if subj else "Subject",
            topic_title=topic.title if topic else None,
            question_text=q.original_text,
            marks=q.marks,
            question_type=q.question_type,
            answer_style=req.answer_style,
            has_diagram_dependency=q.has_diagram_dependency,
            custom_instruction=cleaned_instr,
        )
        llm = get_llm_client()
        ans_kwargs = {}
        if max_tokens is not None:
            ans_kwargs["max_tokens"] = max_tokens
        if context is not None:
            ans_kwargs["context"] = context
        out, meta = await llm.generate_structured_with_meta(
            system_prompt=sys_p,
            user_prompt=usr_p,
            response_schema=PYQSuggestedAnswerOutput,
            task=EducationalTaskCategory.PYQ_ANSWER_GENERATION,
            student_id=student_id,
            subject_id=q.subject_id,
            subject_name=subj.name if subj else None,
            topic_title=topic.title if topic else None,
            session=session,
            **ans_kwargs,
        )

        ans_pid = getattr(meta, "provider_id", None) or getattr(meta, "provider", None)
        ans_mid = getattr(meta, "model_id", None) or getattr(meta, "model", None)
        q.suggested_answer_json = out.model_dump_json()
        q.answer_provenance = "mock" if ans_pid == "mock" else "ai_live"
        q.answer_provider = ans_pid
        q.answer_model = ans_mid
        q.answer_is_edited = False
        q.answer_source_type = "ai_suggested"
        q.updated_at = datetime.now(timezone.utc)
        session.add(q)
        session.commit()

        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="pyq_answer_generated",
            title=f"Generated Suggested Answer ({q.question_number})",
            description=f"{paper.title if paper else 'Exam Resource'}",
            subject_id=q.subject_id,
            entity_type="pyq_question",
            entity_id=q.id,
            dedupe_key=f"pyq_ans:{student_id}:{q.id}",
        )
        session.commit()
        return cls._build_question_reads(session, [q], {paper.id: paper} if paper else None)[0]

    @classmethod
    def update_suggested_answer(
        cls,
        session: Session,
        question_id: int,
        student_id: int,
        req: PYQAnswerUpdateRequest,
    ) -> PYQQuestionRead:
        q = cls._get_owned_question(session, question_id, student_id)
        paper = session.get(PYQPaper, q.paper_id)
        out = PYQSuggestedAnswerOutput(
            answer_style="student_edited",
            summary=req.summary.strip(),
            key_points=req.key_points,
            full_answer=req.full_answer.strip(),
            formulas_used=req.formulas_used,
            insufficient_data=False,
        )
        q.suggested_answer_json = out.model_dump_json()
        q.answer_is_edited = True
        q.answer_source_type = "student_edited"
        q.answer_provenance = "manual"
        q.updated_at = datetime.now(timezone.utc)
        session.add(q)
        session.commit()
        return cls._build_question_reads(session, [q], {paper.id: paper} if paper else None)[0]

    @classmethod
    def plan_bulk_answers(
        cls,
        session: Session,
        student_id: int,
        req: PYQBulkAnswerRequest,
    ) -> PYQBulkAnswerPlanResponse:
        cls._verify_subject(session, req.subject_id, student_id)
        dedup_ids = list(dict.fromkeys(req.question_ids))
        q_rows = session.exec(
            select(PYQQuestion).where(
                PYQQuestion.id.in_(dedup_ids),
                PYQQuestion.student_id == student_id,
                PYQQuestion.subject_id == req.subject_id,
            )
        ).all()
        q_map = {q.id: q for q in q_rows}
        reused_cnt = 0
        skip_missing = 0
        skip_edited = 0
        new_gen = 0
        warnings: List[str] = []
        _, instr_warnings = sanitize_custom_instruction(req.custom_instruction)
        warnings.extend(instr_warnings)

        for qid in dedup_ids:
            q = q_map.get(qid)
            if not q:
                continue
            if q.has_diagram_dependency or getattr(q, "missing_context_reason", None):
                skip_missing += 1
                continue
            if getattr(q, "answer_is_edited", False) and not req.regenerate:
                skip_edited += 1
                continue
            if q.suggested_answer_json and not req.regenerate:
                reused_cnt += 1
                continue
            new_gen += 1

        if skip_missing:
            warnings.append(f"{skip_missing} question(s) skipped due to missing diagram/context.")
        return PYQBulkAnswerPlanResponse(
            total_selected=len(dedup_ids),
            eligible_count=reused_cnt + new_gen,
            reused_saved_count=reused_cnt,
            skipped_missing_context_count=skip_missing,
            skipped_edited_count=skip_edited,
            new_generation_count=new_gen,
            estimated_calls=new_gen,
            estimated_tokens=new_gen * 650,
            warnings=warnings,
        )

    @classmethod
    async def execute_bulk_answers(
        cls,
        session: Session,
        student_id: int,
        req: PYQBulkAnswerRequest,
    ) -> PYQBulkAnswerExecuteResponse:
        cls._verify_subject(session, req.subject_id, student_id)
        dedup_ids = list(dict.fromkeys(req.question_ids))
        q_rows = session.exec(
            select(PYQQuestion).where(
                PYQQuestion.id.in_(dedup_ids),
                PYQQuestion.student_id == student_id,
                PYQQuestion.subject_id == req.subject_id,
            )
        ).all()
        q_map = {q.id: q for q in q_rows}
        completed = 0
        reused = 0
        skipped = 0
        failed = 0
        remaining: List[int] = []
        warnings: List[str] = []
        dispatched = 0
        paused = False

        from app.services.ai.types import AIOperationContext
        import uuid as _uuid
        bulk_op_id = f"pyq-bulk-{req.subject_id}-{_uuid.uuid4().hex[:6]}"
        bulk_ctx = AIOperationContext(
            operation_id=bulk_op_id,
            student_id=student_id,
            subject_id=req.subject_id,
            task=EducationalTaskCategory.PYQ_ANSWER_GENERATION,
            call_budget=max(1, len(dedup_ids)),
            max_calls=max(1, len(dedup_ids)),
            output_token_budget=2000,
        )

        for idx, qid in enumerate(dedup_ids):
            if paused:
                remaining.append(qid)
                continue
            q = q_map.get(qid)
            if not q:
                skipped += 1
                continue
            if q.has_diagram_dependency or getattr(q, "missing_context_reason", None):
                skipped += 1
                continue
            if getattr(q, "answer_is_edited", False) and not req.regenerate:
                skipped += 1
                continue
            if q.suggested_answer_json and not req.regenerate:
                reused += 1
                continue
            can_ok, _ = bulk_ctx.can_call()
            if not can_ok or (req.simulate_quota_after is not None and dispatched >= req.simulate_quota_after):
                paused = True
                remaining.append(qid)
                warnings.append("Bulk answer generation paused due to quota budget; completed answers were saved.")
                continue

            try:
                child_ctx = AIOperationContext(
                    operation_id=f"{bulk_op_id}-q{qid}-{_uuid.uuid4().hex[:4]}",
                    student_id=student_id,
                    subject_id=req.subject_id,
                    task=EducationalTaskCategory.PYQ_ANSWER_GENERATION,
                    call_budget=bulk_ctx.call_budget,
                    calls_made=bulk_ctx.calls_made,
                    max_calls=bulk_ctx.max_calls,
                    tokens_consumed=bulk_ctx.tokens_consumed,
                    output_token_budget=2000,
                )
                await cls.generate_suggested_answer(
                    session=session,
                    question_id=qid,
                    student_id=student_id,
                    req=PYQAnswerRequest(
                        answer_style=req.answer_style,
                        regenerate=req.regenerate,
                        custom_instruction=req.custom_instruction,
                    ),
                    context=child_ctx,
                )
                bulk_ctx.calls_made = max(bulk_ctx.calls_made + 1, child_ctx.calls_made)
                bulk_ctx.tokens_consumed = max(bulk_ctx.tokens_consumed, child_ctx.tokens_consumed)
                dispatched += 1
                completed += 1
            except AIRateLimitError:
                paused = True
                remaining.append(qid)
                warnings.append("Bulk answer generation paused due to quota limits; completed answers were saved.")
            except Exception as exc:
                failed += 1
                warnings.append(f"Question {q.question_number}: {str(exc)}")

        status_val = "paused_quota" if paused else ("partially_completed" if failed > 0 else "completed")
        return PYQBulkAnswerExecuteResponse(
            status=status_val,
            total_selected=len(dedup_ids),
            completed_count=completed,
            reused_count=reused,
            skipped_count=skipped,
            failed_count=failed,
            remaining_question_ids=remaining,
            warnings=warnings,
        )

    @classmethod
    def create_pyq_practice_test(
        cls,
        session: Session,
        student_id: int,
        req: PYQPracticeGenerateRequest,
    ) -> dict:
        subj = cls._verify_subject(session, req.subject_id, student_id)
        units = session.exec(select(Unit).where(Unit.subject_id == subj.id).order_by(Unit.order)).all()
        if not units:
            raise HTTPException(status_code=400, detail="Subject must have at least one unit and topic for PYQ practice.")
        default_unit = units[0]
        default_topic = session.exec(select(Topic).where(Topic.unit_id == default_unit.id).order_by(Topic.order)).first()
        if not default_topic:
            raise HTTPException(status_code=400, detail="Subject must have at least one topic for PYQ practice.")

        pyq_rows = session.exec(
            select(PYQQuestion).where(
                PYQQuestion.id.in_(req.question_ids),
                PYQQuestion.student_id == student_id,
                PYQQuestion.subject_id == subj.id,
                PYQQuestion.student_confirmed == True,
            )
        ).all()
        # Exclude incomplete / missing-diagram questions from practice tests (Task H & Q)
        usable_rows = [
            q
            for q in pyq_rows
            if not q.has_diagram_dependency and not getattr(q, "missing_context_reason", None)
        ]
        if not usable_rows:
            raise HTTPException(
                status_code=400,
                detail="No complete confirmed questions found for practice (questions with missing diagrams or incomplete data are excluded).",
            )

        paper_ids = list({q.paper_id for q in usable_rows})
        papers = session.exec(select(PYQPaper).where(PYQPaper.id.in_(paper_ids))).all()
        paper_map = {p.id: p for p in papers}

        total_marks = sum(int(round(q.marks)) if q.marks else req.default_marks_per_question for q in usable_rows)
        test = Test(
            student_id=student_id,
            subject_id=subj.id,
            title=req.title or f"Exam Resource Practice: {subj.name}",
            status="not_started",
            scope="pyq_practice",
            difficulty="medium",
            time_limit_mins=req.time_limit_mins,
            total_questions=len(usable_rows),
            total_marks=total_marks,
            configuration_json=json.dumps({
                "source": "pyq_historical",
                "practice_mode": req.practice_mode,
                "pyq_question_ids": [q.id for q in usable_rows],
            }),
            distribution_plan_json=json.dumps({"pyq_count": len(usable_rows)}),
            generation_status="completed",
        )
        session.add(test)
        session.commit()
        session.refresh(test)

        for idx, pq in enumerate(usable_rows):
            pmap = session.exec(
                select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id == pq.id, PYQTopicMapping.is_primary == True)
            ).first()
            u_id = pmap.unit_id if (pmap and pmap.unit_id) else default_unit.id
            t_id = pmap.topic_id if (pmap and pmap.topic_id) else default_topic.id
            q_marks = int(round(pq.marks)) if pq.marks else req.default_marks_per_question
            q_type = pq.question_type if pq.question_type in ("mcq", "short_answer", "long_answer", "numerical") else "short_answer"
            src_paper = paper_map.get(pq.paper_id)
            src_label = (
                "Historical PYQ"
                if (not src_paper or getattr(src_paper, "resource_type", "previous_year_paper") == "previous_year_paper")
                else src_paper.resource_type.replace("_", " ").title()
            )
            prefix = "[AI-Guided Practice]" if req.practice_mode == "ai_generated_guided" else f"[{src_label} #{pq.question_number}]"
            pq.practice_attempts_count = getattr(pq, "practice_attempts_count", 0) + 1
            session.add(pq)
            session.add(
                Question(
                    test_id=test.id,
                    unit_id=u_id,
                    primary_topic_id=t_id,
                    question_type=q_type,
                    difficulty="medium",
                    marks=q_marks,
                    slot_index=idx,
                    question_text=f"{prefix} {pq.original_text}",
                    correct_answer="A" if q_type == "mcq" else None,
                    reference_answer="Provisional AI-assisted grading rubric (no official university marking scheme supplied)." if q_type in ("short_answer", "long_answer") else None,
                    explanation=f"Source: {src_label} ({src_paper.title if src_paper else 'Resource'}) #{pq.question_number}",
                )
            )
        ProgressService.record_activity(
            session=session,
            student_id=student_id,
            activity_type="pyq_practice_created",
            title=f"Created Practice Test from Exam Resources ({len(usable_rows)} Qs)",
            description=subj.name,
            subject_id=subj.id,
            entity_type="test",
            entity_id=test.id,
            dedupe_key=f"pyq_prac:{student_id}:{test.id}",
        )
        session.commit()
        return {"test_id": test.id, "title": test.title, "total_questions": test.total_questions, "total_marks": test.total_marks}
