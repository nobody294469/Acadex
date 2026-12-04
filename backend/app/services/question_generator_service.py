import json
import logging
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Tuple, Set, Optional
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.test import Test
from app.models.question import Question
from app.models.subject import Subject, Unit, Topic
from app.models.ai_usage import AIOperation
from app.schemas.test import (
    TestDistributionPlan,
    QuestionType,
    TestDifficulty,
)
from app.schemas.question import (
    BlueprintItem,
    GeneratedQuestionItem,
    QuestionBatchGenerationResponse,
    QuestionValidationResult,
    QuestionRead,
    TestGenerationResponse,
)
from app.services.llm_client import get_llm_client
from app.services.question_validator import QuestionValidator
from app.services.semantic_question_validator import SemanticQuestionValidator
from app.services.ai.types import EducationalTaskCategory, AIOperationContext
from app.services.ai.router import AIRouter, AIMode
from app.services.ai.errors import (
    AIError,
    AIRateLimitError,
    AIUnavailableError,
    InvalidStructuredOutputError,
    ProviderNotConfiguredError,
)
from app.prompts.generate_questions import (
    QUESTION_GENERATION_SYSTEM_PROMPT,
    QUESTION_VALIDATION_SYSTEM_PROMPT,
    build_batch_question_prompt,
    build_single_repair_prompt,
    build_question_validation_prompt,
)

logger = logging.getLogger("study.test_generator")

MAX_BATCH_SIZE: int = 5
MAX_REPAIR_ATTEMPTS_PER_SLOT: int = 3


class QuestionGeneratorService:
    @staticmethod
    def construct_blueprint(session: Session, test: Test) -> List[BlueprintItem]:
        """Constructs an exact, deterministic question-by-question blueprint from the Phase 5A distribution plan."""
        plan_dict = json.loads(test.distribution_plan_json)
        plan = TestDistributionPlan.model_validate(plan_dict)

        if plan.planned_slots:
            blueprint_items = [
                BlueprintItem(
                    slot_index=s.slot_index,
                    test_id=test.id,
                    unit_id=s.unit_id,
                    unit_title=s.unit_title,
                    target_topic_id=s.topic_id,
                    target_topic_title=s.topic_title,
                    question_type=s.question_type,
                    difficulty=s.difficulty,
                    marks=s.marks,
                )
                for s in plan.planned_slots
            ]
            if len(blueprint_items) != test.total_questions:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Blueprint mismatch: expected {test.total_questions} slots, generated {len(blueprint_items)}"
                )
            return blueprint_items

        selected_topic_set = set(plan.selected_topic_ids or [])
        blueprint_items = []
        global_slot_index = 1

        for unit_summary in plan.by_unit:
            unit_id = unit_summary.unit_id
            unit = session.get(Unit, unit_id)
            if not unit:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Unit {unit_id} referenced in distribution plan not found."
                )

            # Retrieve confirmed topics ordered deterministically (filtered by selected_topic_ids if provided)
            topics_stmt = (
                select(Topic)
                .where(Topic.unit_id == unit_id)
                .order_by(Topic.order, Topic.id)
            )
            unit_topics = session.exec(topics_stmt).all()
            if selected_topic_set:
                unit_topics = [t for t in unit_topics if t.id in selected_topic_set]
            if not unit_topics:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Unit '{unit.title}' has no eligible confirmed topics to anchor questions."
                )

            num_topics = len(unit_topics)
            topic_pointer = 0

            # Distribute question slots across types for this unit
            for type_alloc in unit_summary.type_breakdown:
                q_type = type_alloc.question_type
                count = type_alloc.question_count
                marks = type_alloc.marks_per_question

                for _ in range(count):
                    # Deterministic round-robin topic assignment across unit's confirmed topics
                    target_topic = unit_topics[topic_pointer % num_topics]
                    topic_pointer += 1

                    blueprint_items.append(
                        BlueprintItem(
                            slot_index=global_slot_index,
                            test_id=test.id,
                            unit_id=unit.id,
                            unit_title=unit.title,
                            target_topic_id=target_topic.id,
                            target_topic_title=target_topic.title,
                            question_type=q_type,
                            difficulty=TestDifficulty(test.difficulty),
                            marks=marks
                        )
                    )
                    global_slot_index += 1

        if len(blueprint_items) != test.total_questions:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Blueprint mismatch: expected {test.total_questions} slots, generated {len(blueprint_items)}"
            )

        return blueprint_items

    @staticmethod
    def _init_operation_context(
        session: Session,
        test: Test,
        student_id: int,
        subject_name: str,
        num_batches: int,
        num_questions: int,
        operation_context: Optional[AIOperationContext] = None,
        rehydrate_prior_ops: bool = True,
    ) -> AIOperationContext:
        """Creates or seeds a persistent cumulative operation budget across batches, validation, and repairs."""
        if operation_context is None:
            default_max_calls = max(
                5,
                num_batches * 2 + (num_questions * MAX_REPAIR_ATTEMPTS_PER_SLOT),
            )
            default_max_tokens = max(16000, default_max_calls * 3500)
            op_ctx = AIOperationContext(
                operation_id=f"exam-gen-{test.id}-{uuid.uuid4().hex[:8]}",
                student_id=student_id,
                subject_id=test.subject_id,
                task=EducationalTaskCategory.QUESTION_GENERATION,
                subject_name=subject_name,
                call_budget=default_max_calls,
                max_calls=default_max_calls,
                max_tokens=default_max_tokens,
                output_token_budget=4000,
            )
        else:
            op_ctx = operation_context

        # Rehydrate persisted consumption if this test or operation_id already recorded child calls in DB
        if rehydrate_prior_ops or operation_context is not None:
            op_prefix = f"exam-gen-{test.id}-" if operation_context is None else f"{op_ctx.operation_id}-"
            stmt = select(AIOperation).where(AIOperation.operation_id.like(f"{op_prefix}%"))
            if operation_context is None and getattr(test, "created_at", None) is not None:
                test_created = test.created_at
                if getattr(test_created, "tzinfo", None) is None:
                    test_created = test_created.replace(tzinfo=timezone.utc)
                stmt = stmt.where(AIOperation.created_at >= test_created)
            prior_ops = session.exec(stmt).all()
            if prior_ops:
                persisted_calls = len(prior_ops)
                persisted_tokens = sum((op.total_tokens or 0) for op in prior_ops)
                if persisted_calls > op_ctx.calls_made:
                    op_ctx.calls_made = persisted_calls
                if persisted_tokens > op_ctx.tokens_consumed:
                    op_ctx.tokens_consumed = persisted_tokens
                    if op_ctx.max_tokens is not None:
                        op_ctx.remaining_token_budget = max(0, op_ctx.max_tokens - op_ctx.tokens_consumed)
        return op_ctx

    @staticmethod
    def _make_child_context(
        parent: AIOperationContext,
        suffix: str,
        task: EducationalTaskCategory,
        subject_name: str,
        unit_title: str,
        topic_title: Optional[str] = None,
    ) -> AIOperationContext:
        return AIOperationContext(
            operation_id=f"{parent.operation_id}-{suffix}-{uuid.uuid4().hex[:4]}",
            student_id=parent.student_id,
            subject_id=parent.subject_id,
            task=task,
            academic_domain=AIRouter.infer_academic_domain(subject_name, unit_title, topic_title or ""),
            subject_name=subject_name,
            unit_title=unit_title,
            topic_title=topic_title,
            call_budget=parent.call_budget,
            calls_made=parent.calls_made,
            max_calls=parent.max_calls,
            max_tokens=parent.max_tokens,
            tokens_consumed=parent.tokens_consumed,
            max_retries=parent.max_retries,
            output_token_budget=parent.output_token_budget,
            remaining_token_budget=parent.remaining_token_budget,
            preferred_provider=parent.preferred_provider,
            preferred_model=parent.preferred_model,
            exclude_models=list(parent.exclude_models),
            deadline=parent.deadline,
        )

    @staticmethod
    def _sync_parent_context(parent: AIOperationContext, child: AIOperationContext) -> None:
        # Ensure at least +1 call is accounted for even if a test injects MockLLMClient directly,
        # while never double-counting when AIExecutionController already incremented child.calls_made.
        parent.calls_made = max(parent.calls_made + 1, child.calls_made)
        parent.tokens_consumed = max(parent.tokens_consumed, child.tokens_consumed)
        if parent.max_tokens is not None:
            parent.remaining_token_budget = max(0, parent.max_tokens - parent.tokens_consumed)
        elif child.remaining_token_budget is not None:
            parent.remaining_token_budget = child.remaining_token_budget

    @classmethod
    async def generate_test_questions(
        cls,
        session: Session,
        test_id: int,
        student_id: int,
        force_regenerate: bool = False,
        perform_semantic_ai_check: bool = True,
        operation_context: Optional[AIOperationContext] = None,
        allow_repairs: bool = True,
    ) -> TestGenerationResponse:
        """Executes the complete Phase 5B generation, validation, and targeted repair pipeline."""
        test = session.get(Test, test_id)
        if not test:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
        if test.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this test")

        # 1. Idempotency check: if already completed and not force_regenerate, return existing
        if test.generation_status == "completed" and not force_regenerate:
            existing_questions = session.exec(
                select(Question).where(Question.test_id == test.id).order_by(Question.slot_index)
            ).all()
            if existing_questions and len(existing_questions) == test.total_questions:
                logger.info(f"Test {test_id} already generated. Returning existing {len(existing_questions)} questions.")
                return cls._build_response(test, existing_questions, batches_count=0, repairs_count=0)

        # 2. Concurrency check
        if test.generation_status == "generating" and not force_regenerate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Question generation is currently in progress for this test."
            )

        # Mark generating status
        test.generation_status = "generating"
        test.generation_error = None
        session.add(test)
        session.commit()
        session.refresh(test)

        blueprint: List[BlueprintItem] = []
        approved_questions: Dict[int, GeneratedQuestionItem] = {}
        approved_texts: List[str] = []
        slot_provenance: Dict[int, Tuple[str, Optional[str], Optional[str]]] = {}
        repairs_count = 0

        try:
            subject = session.get(Subject, test.subject_id)
            subject_name = subject.name if subject else "Subject"

            # 3. Construct deterministic blueprint
            blueprint = cls.construct_blueprint(session, test)
            logger.info(f"Constructed blueprint of {len(blueprint)} questions for Test ID {test.id}")

            if force_regenerate:
                for old_q in session.exec(select(Question).where(Question.test_id == test.id)).all():
                    session.delete(old_q)
                session.commit()
            else:
                blueprint_by_slot = {b.slot_index: b for b in blueprint}
                for existing_q in session.exec(
                    select(Question)
                    .where(Question.test_id == test.id)
                    .where(Question.validation_status == "approved")
                    .order_by(Question.slot_index)
                ).all():
                    b_match = blueprint_by_slot.get(existing_q.slot_index)
                    if (
                        b_match
                        and existing_q.unit_id == b_match.unit_id
                        and existing_q.question_type == b_match.question_type.value
                        and existing_q.marks == b_match.marks
                    ):
                        approved_questions[b_match.slot_index] = cls._question_to_item(existing_q)
                        approved_texts.append(existing_q.question_text)
                        slot_provenance[b_match.slot_index] = (
                            existing_q.provenance or "ai_live",
                            existing_q.provider,
                            existing_q.model,
                        )

            # Pre-fetch unit topics lookup (respecting explicit topic selection when configured)
            plan_obj = TestDistributionPlan.model_validate(json.loads(test.distribution_plan_json))
            explicit_topic_ids = set(plan_obj.selected_topic_ids or [])
            unit_topics_cache: Dict[int, List[Tuple[int, str]]] = {}
            unit_topic_ids_cache: Dict[int, Set[int]] = {}

            for b in blueprint:
                if b.unit_id not in unit_topics_cache:
                    topics = session.exec(
                        select(Topic).where(Topic.unit_id == b.unit_id).order_by(Topic.order, Topic.id)
                    ).all()
                    if explicit_topic_ids:
                        topics = [t for t in topics if t.id in explicit_topic_ids]
                    unit_topics_cache[b.unit_id] = [(t.id, t.title) for t in topics]
                    unit_topic_ids_cache[b.unit_id] = {t.id for t in topics}

            # 4. Group pending blueprint items into sensible batches
            pending_blueprint = [b for b in blueprint if b.slot_index not in approved_questions]
            batches = cls._group_into_batches(pending_blueprint, MAX_BATCH_SIZE) if pending_blueprint else []
            logger.info(
                f"Grouped {len(pending_blueprint)}/{len(blueprint)} pending slots into {len(batches)} batches for Test ID {test.id}"
            )

            op_ctx = cls._init_operation_context(
                session=session,
                test=test,
                student_id=student_id,
                subject_name=subject_name,
                num_batches=max(1, len(batches)),
                num_questions=len(pending_blueprint) if pending_blueprint else len(blueprint),
                operation_context=operation_context,
                rehydrate_prior_ops=not force_regenerate,
            )
            if blueprint and op_ctx.academic_domain.value in ("unknown", "general"):
                combined_units = " ".join(dict.fromkeys(b.unit_title for b in blueprint if b.unit_title))
                op_ctx.academic_domain = AIRouter.infer_academic_domain(subject_name, combined_units, "")

            llm_client = get_llm_client()

            # 5. Execute batch generation
            for batch_idx, batch in enumerate(batches):
                can_ok, can_msg = op_ctx.can_call()
                if not can_ok:
                    raise ValueError(f"Cumulative exam operation budget exhausted before batch {batch_idx + 1}: {can_msg}")

                unit_id = batch[0].unit_id
                unit_title = batch[0].unit_title
                unit_topics = unit_topics_cache[unit_id]

                prompt = build_batch_question_prompt(
                    subject_name=subject_name,
                    unit_title=unit_title,
                    unit_topics=unit_topics,
                    blueprint_items=batch,
                    existing_questions=approved_texts,
                    test_title=test.title,
                    question_emphasis=getattr(test, "question_emphasis", "balanced") or "balanced",
                    custom_instruction=getattr(test, "custom_instruction", None),
                )

                from app.services.grounding_service import (
                    build_grounding_prompt_block,
                    normalize_grounding_mode,
                    parse_json_list,
                    retrieve_grounding_package,
                    validate_and_snapshot_citations,
                )
                t_g_mode = getattr(test, "grounding_mode", "syllabus_only") or "syllabus_only"
                raw_t_mids = getattr(test, "selected_material_ids_json", None)
                t_mids = parse_json_list(raw_t_mids) if raw_t_mids is not None else None
                eff_t_mode = normalize_grounding_mode(t_g_mode, t_mids)
                batch_query = f"{unit_title} {' '.join(b.target_topic_title for b in batch)}"
                pkg = retrieve_grounding_package(
                    session=session,
                    subject_id=test.subject_id,
                    student_id=student_id,
                    query=batch_query,
                    grounding_mode=eff_t_mode,
                    selected_material_ids=t_mids,
                    unit_id=unit_id,
                    limit=6,
                    max_context_tokens=2800,
                )
                if eff_t_mode == "selected_sources" and not pkg.get("sufficient_evidence", False):
                    raise ValueError(
                        pkg.get("insufficiency_reason")
                        or "Insufficient source evidence in selected study materials for this examination."
                    )
                grounding_block, valid_cit_map, grounding_warnings = build_grounding_prompt_block(pkg)
                if grounding_block:
                    prompt = f"{prompt}\n{grounding_block}"

                logger.info(
                    f"[BATCH {batch_idx + 1}/{len(batches)}] Generating {len(batch)} {batch[0].question_type.value} "
                    f"questions for Unit '{unit_title}'..."
                )

                batch_task = (
                    EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION
                    if batch[0].question_type == QuestionType.NUMERICAL
                    else EducationalTaskCategory.QUESTION_GENERATION
                )

                batch_prov = "ai_live"
                batch_pid = None
                batch_mid = None

                batch_ctx = cls._make_child_context(
                    op_ctx,
                    suffix=f"b{batch_idx}",
                    task=batch_task,
                    subject_name=subject_name,
                    unit_title=unit_title,
                    topic_title=batch[0].target_topic_title,
                )

                try:
                    res, meta = await llm_client.generate_structured_with_meta(
                        system_prompt=QUESTION_GENERATION_SYSTEM_PROMPT,
                        user_prompt=prompt,
                        response_schema=QuestionBatchGenerationResponse,
                        task=batch_task,
                        student_id=student_id,
                        subject_id=test.subject_id,
                        session=session,
                        context=batch_ctx,
                    )
                    generated_items = res.questions
                    batch_pid = getattr(meta, "provider_id", None) or getattr(meta, "provider", None)
                    batch_mid = getattr(meta, "model_id", None) or getattr(meta, "model", None)
                    batch_prov = "mock" if batch_pid == "mock" else "ai_live"
                    if eff_t_mode != "syllabus_only":
                        q_blobs = [f"{q.question_text} {q.reference_answer or ''} {q.explanation or ''}" for q in generated_items]
                        b_cits, b_warns = validate_and_snapshot_citations(q_blobs, valid_cit_map)
                        merged_cits = parse_json_list(getattr(test, "citations_json", None))
                        seen_cids = {c.get("citation_id") for c in merged_cits if isinstance(c, dict)}
                        for c in b_cits:
                            if c["citation_id"] not in seen_cids:
                                seen_cids.add(c["citation_id"])
                                merged_cits.append(c)
                        test.citations_json = json.dumps(merged_cits) if merged_cits else None
                        merged_warns = list(dict.fromkeys([*parse_json_list(getattr(test, "grounding_warnings_json", None)), *grounding_warnings, *b_warns]))
                        test.grounding_warnings_json = json.dumps(merged_warns) if merged_warns else None
                except AIError as ai_err:
                    if not isinstance(ai_err, InvalidStructuredOutputError):
                        raise
                    logger.warning(f"Batch generation structured output error: {ai_err}. Items will be handled via repair.")
                    generated_items = []
                except Exception as e:
                    logger.warning(f"Batch generation exception: {e}. Items will be handled via repair.")
                    generated_items = []
                finally:
                    cls._sync_parent_context(op_ctx, batch_ctx)

                # Match generated items to batch slots (prefer matching slot_index, fallback to position)
                by_slot_num = {getattr(item, "slot_index", None): item for item in generated_items}
                det_valid_items: List[Tuple[BlueprintItem, GeneratedQuestionItem]] = []
                det_errors: Dict[int, str] = {}

                for slot_idx_in_batch, b_item in enumerate(batch):
                    candidate: Optional[GeneratedQuestionItem] = by_slot_num.get(b_item.slot_index)
                    if candidate is None and slot_idx_in_batch < len(generated_items):
                        candidate = generated_items[slot_idx_in_batch]
                    if candidate is not None:
                        candidate.slot_index = b_item.slot_index

                    is_valid = False
                    val_err = "No question returned in batch"
                    if candidate:
                        is_valid, val_err = QuestionValidator.validate_candidate(
                            candidate=candidate,
                            blueprint=b_item,
                            unit_topic_ids=unit_topic_ids_cache[b_item.unit_id],
                            existing_texts=approved_texts,
                        )

                    if is_valid and candidate:
                        det_valid_items.append((b_item, candidate))
                    else:
                        det_errors[b_item.slot_index] = val_err

                sem_results: Dict[int, Any] = {}
                if (
                    det_valid_items
                    and perform_semantic_ai_check
                    and AIRouter.get_execution_mode() in (AIMode.LIVE, AIMode.RESTRICTED_DEV_LIVE)
                ):
                    sem_results = await SemanticQuestionValidator.validate_batch(
                        items=det_valid_items,
                        subject_name=subject_name,
                        unit_title=unit_title,
                        context=op_ctx,
                        session=session,
                        perform_semantic_ai_check=True,
                        generator_model_id=batch_mid,
                        question_emphasis=getattr(test, "question_emphasis", "balanced") or "balanced",
                        custom_instruction=getattr(test, "custom_instruction", None),
                        total_slots=len(blueprint),
                    )

                det_valid_map = {b.slot_index: cand for b, cand in det_valid_items}
                for b_item in batch:
                    candidate = det_valid_map.get(b_item.slot_index)
                    is_valid = candidate is not None
                    val_err = det_errors.get(b_item.slot_index, "No question returned in batch")

                    if is_valid and b_item.slot_index in sem_results:
                        sem_val = sem_results[b_item.slot_index]
                        if not sem_val.valid:
                            is_valid = False
                            val_err = "; ".join(sem_val.issues) or sem_val.suggested_repair or "Semantic validation rejected question"

                    if is_valid and candidate:
                        approved_questions[b_item.slot_index] = candidate
                        approved_texts.append(candidate.question_text)
                        slot_provenance[b_item.slot_index] = (batch_prov, batch_pid, batch_mid)
                    else:
                        if not allow_repairs:
                            raise ValueError(
                                f"Slot {b_item.slot_index} ({b_item.question_type.value}) failed validation "
                                f"with allow_repairs=False: {val_err}"
                            )
                        logger.info(
                            f"Slot {b_item.slot_index} ({b_item.question_type.value}) requires repair: {val_err}"
                        )

            # 6. Targeted Repair for unapproved slots
            for b_item in blueprint:
                if b_item.slot_index in approved_questions:
                    continue

                if not allow_repairs:
                    raise ValueError(
                        f"Slot {b_item.slot_index} ({b_item.question_type.value}) was not approved "
                        f"and automatic repairs are disabled (allow_repairs=False)."
                    )

                slot_approved = False
                last_error = "Initial generation failed"

                for attempt in range(1, MAX_REPAIR_ATTEMPTS_PER_SLOT + 1):
                    can_ok, can_msg = op_ctx.can_call()
                    if not can_ok:
                        last_error = f"Cumulative exam operation budget exhausted: {can_msg}"
                        break

                    repairs_count += 1
                    logger.info(
                        f"[REPAIR] Slot {b_item.slot_index} ({b_item.question_type.value}) attempt {attempt}/{MAX_REPAIR_ATTEMPTS_PER_SLOT}"
                    )

                    repair_prompt = build_single_repair_prompt(
                        subject_name=subject_name,
                        unit_title=b_item.unit_title,
                        unit_topics=unit_topics_cache[b_item.unit_id],
                        blueprint_item=b_item,
                        failure_reason=last_error,
                        existing_questions=approved_texts,
                        test_title=test.title,
                        question_emphasis=getattr(test, "question_emphasis", "balanced") or "balanced",
                        custom_instruction=getattr(test, "custom_instruction", None),
                    )

                    repair_task = (
                        EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION
                        if b_item.question_type == QuestionType.NUMERICAL
                        else EducationalTaskCategory.QUESTION_GENERATION
                    )

                    repair_ctx = cls._make_child_context(
                        op_ctx,
                        suffix=f"r{b_item.slot_index}-a{attempt}",
                        task=repair_task,
                        subject_name=subject_name,
                        unit_title=b_item.unit_title,
                        topic_title=b_item.target_topic_title,
                    )

                    try:
                        res, repair_meta = await llm_client.generate_structured_with_meta(
                            system_prompt=QUESTION_GENERATION_SYSTEM_PROMPT,
                            user_prompt=repair_prompt,
                            response_schema=QuestionBatchGenerationResponse,
                            task=repair_task,
                            student_id=student_id,
                            subject_id=test.subject_id,
                            session=session,
                            context=repair_ctx,
                        )
                        cls._sync_parent_context(op_ctx, repair_ctx)
                        repair_pid = getattr(repair_meta, "provider_id", None) or getattr(repair_meta, "provider", None)
                        repair_mid = getattr(repair_meta, "model_id", None) or getattr(repair_meta, "model", None)
                        if res.questions and len(res.questions) > 0:
                            cand = res.questions[0]
                            cand.slot_index = b_item.slot_index
                            ok, err = QuestionValidator.validate_candidate(
                                candidate=cand,
                                blueprint=b_item,
                                unit_topic_ids=unit_topic_ids_cache[b_item.unit_id],
                                existing_texts=approved_texts
                            )
                            if (
                                ok
                                and perform_semantic_ai_check
                                and AIRouter.get_execution_mode() in (AIMode.LIVE, AIMode.RESTRICTED_DEV_LIVE)
                            ):
                                sem_val = await SemanticQuestionValidator.validate_question(
                                    candidate=cand,
                                    blueprint=b_item,
                                    subject_name=subject_name,
                                    unit_title=b_item.unit_title,
                                    topic_title=b_item.target_topic_title,
                                    unit_topic_ids=unit_topic_ids_cache[b_item.unit_id],
                                    existing_texts=approved_texts,
                                    context=op_ctx,
                                    session=session,
                                    perform_semantic_ai_check=True,
                                    generator_model_id=repair_mid,
                                    question_emphasis=getattr(test, "question_emphasis", "balanced") or "balanced",
                                    custom_instruction=getattr(test, "custom_instruction", None),
                                    total_slots=len(blueprint),
                                )
                                if not sem_val.valid:
                                    ok = False
                                    err = "; ".join(sem_val.issues) or sem_val.suggested_repair or "Semantic validation rejected repaired question"

                            if ok:
                                approved_questions[b_item.slot_index] = cand
                                approved_texts.append(cand.question_text)
                                slot_provenance[b_item.slot_index] = (
                                    "mock" if repair_pid == "mock" else "ai_live",
                                    repair_pid,
                                    repair_mid,
                                )
                                slot_approved = True
                                logger.info(f"Slot {b_item.slot_index} successfully repaired on attempt {attempt}!")
                                break
                            else:
                                last_error = err
                        else:
                            last_error = "Empty repair response"
                    except AIError as ai_err:
                        cls._sync_parent_context(op_ctx, repair_ctx)
                        if not isinstance(ai_err, InvalidStructuredOutputError):
                            raise
                        last_error = str(ai_err)
                    except Exception as e:
                        cls._sync_parent_context(op_ctx, repair_ctx)
                        last_error = str(e)

                if not slot_approved:
                    raise ValueError(
                        f"Slot {b_item.slot_index} ({b_item.question_type.value}) failed to generate "
                        f"valid question after {MAX_REPAIR_ATTEMPTS_PER_SLOT} repair attempts: {last_error}"
                    )

            # 7. Final Count & Contract Guarantees + Persistence
            persisted_questions = cls._persist_approved_questions(
                session=session,
                test=test,
                blueprint=blueprint,
                approved_questions=approved_questions,
                slot_provenance=slot_provenance,
            )

            logger.info(
                f"Successfully completed generation for Test ID {test.id}: "
                f"{len(persisted_questions)} questions approved and persisted."
            )

            return cls._build_response(test, persisted_questions, len(batches), repairs_count)

        except Exception as e:
            session.rollback()
            err_msg = str(e)
            logger.error(f"Test generation failed for Test ID {test.id}: {err_msg}")
            if (
                blueprint
                and approved_questions
                and isinstance(e, (AIRateLimitError, AIUnavailableError, ProviderNotConfiguredError))
            ):
                cls._persist_partial_approved_questions(
                    session=session,
                    test=test,
                    blueprint=blueprint,
                    approved_questions=approved_questions,
                    slot_provenance=slot_provenance,
                )
            test.generation_status = "failed"
            test.generation_error = err_msg
            session.add(test)
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Question generation failed: {err_msg}"
            )

    @classmethod
    def get_test_questions(cls, session: Session, test_id: int, student_id: int) -> List[QuestionRead]:
        """Retrieves persisted approved questions for a test owned by the authenticated student."""
        test = session.get(Test, test_id)
        if not test:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
        if test.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this test")

        questions = session.exec(
            select(Question).where(Question.test_id == test_id).order_by(Question.slot_index)
        ).all()

        return [cls._to_read_question(q, session) for q in questions]

    @staticmethod
    def _question_to_item(q: Question) -> GeneratedQuestionItem:
        num_data = json.loads(q.numerical_data_json) if q.numerical_data_json else {}
        rubric_data = json.loads(q.rubric_json) if q.rubric_json else None
        q_type = QuestionType(q.question_type)
        return GeneratedQuestionItem(
            slot_index=q.slot_index,
            question_type=q_type,
            difficulty=TestDifficulty(q.difficulty),
            marks=q.marks,
            primary_topic_id=q.primary_topic_id or 0,
            secondary_topic_ids=json.loads(q.secondary_topic_ids_json) if q.secondary_topic_ids_json else [],
            question_text=q.question_text,
            options=json.loads(q.options_json) if q.options_json else None,
            correct_answer=q.correct_answer,
            final_answer=q.correct_answer if q_type == QuestionType.NUMERICAL else None,
            explanation=q.explanation,
            reference_answer=q.explanation if q_type in (QuestionType.SHORT_ANSWER, QuestionType.LONG_ANSWER) else None,
            solution_steps=json.loads(q.solution_steps_json) if q.solution_steps_json else None,
            rubric=rubric_data if isinstance(rubric_data, list) else None,
            key_points=rubric_data if isinstance(rubric_data, list) else None,
            given_data=num_data.get("given") if isinstance(num_data, dict) else None,
            units=num_data.get("units") if isinstance(num_data, dict) else None,
        )

    @staticmethod
    def _item_to_question(
        test_id: int,
        b_item: BlueprintItem,
        q_item: GeneratedQuestionItem,
        prov_info: Tuple[str, Optional[str], Optional[str]],
    ) -> Question:
        return Question(
            test_id=test_id,
            unit_id=b_item.unit_id,
            primary_topic_id=q_item.primary_topic_id,
            secondary_topic_ids_json=json.dumps(q_item.secondary_topic_ids),
            slot_index=b_item.slot_index,
            question_type=q_item.question_type.value,
            difficulty=q_item.difficulty.value,
            marks=q_item.marks,
            question_text=q_item.question_text,
            options_json=json.dumps(q_item.options) if q_item.options else None,
            correct_answer=q_item.correct_answer or (
                str(q_item.final_answer).strip() if q_item.question_type == QuestionType.NUMERICAL and q_item.final_answer else None
            ),
            explanation=q_item.explanation or (
                q_item.reference_answer if q_item.question_type in (QuestionType.SHORT_ANSWER, QuestionType.LONG_ANSWER) else None
            ),
            solution_steps_json=json.dumps(q_item.solution_steps) if q_item.solution_steps else None,
            rubric_json=json.dumps(q_item.rubric) if q_item.rubric else (
                json.dumps(q_item.key_points) if q_item.key_points else None
            ),
            numerical_data_json=json.dumps({"given": q_item.given_data, "units": q_item.units}) if (
                q_item.given_data or q_item.units
            ) else None,
            validation_status="approved",
            generation_attempt=1,
            provenance=prov_info[0],
            provider=prov_info[1],
            model=prov_info[2],
        )

    @classmethod
    def _persist_partial_approved_questions(
        cls,
        session: Session,
        test: Test,
        blueprint: List[BlueprintItem],
        approved_questions: Dict[int, GeneratedQuestionItem],
        slot_provenance: Dict[int, Tuple[str, Optional[str], Optional[str]]],
    ) -> None:
        """Preserves already-approved slots when a later batch or validation is blocked."""
        for old_q in session.exec(select(Question).where(Question.test_id == test.id)).all():
            session.delete(old_q)
        for b_item in blueprint:
            q_item = approved_questions.get(b_item.slot_index)
            if q_item is None:
                continue
            prov_info = slot_provenance.get(b_item.slot_index, ("ai_live", None, None))
            session.add(cls._item_to_question(test.id, b_item, q_item, prov_info))

    @classmethod
    def _persist_approved_questions(
        cls,
        session: Session,
        test: Test,
        blueprint: List[BlueprintItem],
        approved_questions: Dict[int, GeneratedQuestionItem],
        slot_provenance: Dict[int, Tuple[str, Optional[str], Optional[str]]],
    ) -> List[Question]:
        """Verifies final contract and persists approved questions atomically."""
        cls._verify_final_contract(blueprint, approved_questions, test)

        existing = session.exec(select(Question).where(Question.test_id == test.id)).all()
        for old_q in existing:
            session.delete(old_q)

        persisted_questions: List[Question] = []
        for b_item in blueprint:
            q_item = approved_questions[b_item.slot_index]
            prov_info = slot_provenance.get(b_item.slot_index, ("ai_live", None, None))
            db_question = cls._item_to_question(test.id, b_item, q_item, prov_info)
            session.add(db_question)
            persisted_questions.append(db_question)

        test.generation_status = "completed"
        test.generation_error = None
        session.add(test)
        session.commit()

        for q in persisted_questions:
            session.refresh(q)
        session.refresh(test)
        return persisted_questions

    @classmethod
    async def revalidate_and_persist_candidates(
        cls,
        session: Session,
        test_id: int,
        student_id: int,
        candidates: List[Tuple[GeneratedQuestionItem, Tuple[str, Optional[str], Optional[str]]]],
        operation_context: Optional[AIOperationContext] = None,
        perform_semantic_ai_check: bool = True,
    ) -> TestGenerationResponse:
        """Safely revalidates recovered candidates against structural, semantic, and final contracts without regenerating."""
        test = session.get(Test, test_id)
        if not test:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
        if test.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this test")
        if test.generation_status in ("generating", "completed"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot revalidate candidates for test in '{test.generation_status}' state.",
            )

        test.generation_status = "generating"
        test.generation_error = None
        session.add(test)
        session.commit()
        session.refresh(test)

        try:
            subject = session.get(Subject, test.subject_id)
            subject_name = subject.name if subject else "Subject"
            blueprint = cls.construct_blueprint(session, test)
            if len(candidates) != len(blueprint):
                raise ValueError(f"Candidate count ({len(candidates)}) does not match blueprint ({len(blueprint)}).")

            plan_obj = TestDistributionPlan.model_validate(json.loads(test.distribution_plan_json))
            explicit_topic_ids = set(plan_obj.selected_topic_ids or [])
            unit_topic_ids_cache: Dict[int, Set[int]] = {}
            for b in blueprint:
                if b.unit_id not in unit_topic_ids_cache:
                    topics = session.exec(select(Topic).where(Topic.unit_id == b.unit_id)).all()
                    if explicit_topic_ids:
                        topics = [t for t in topics if t.id in explicit_topic_ids]
                    unit_topic_ids_cache[b.unit_id] = {t.id for t in topics}

            op_ctx = cls._init_operation_context(
                session=session,
                test=test,
                student_id=student_id,
                subject_name=subject_name,
                num_batches=0,
                num_questions=len(blueprint),
                operation_context=operation_context,
            )

            cand_by_slot = {c.slot_index: (c, prov) for c, prov in candidates}
            approved_questions: Dict[int, GeneratedQuestionItem] = {}
            approved_texts: List[str] = []
            slot_provenance: Dict[int, Tuple[str, Optional[str], Optional[str]]] = {}

            for b_item in blueprint:
                if b_item.slot_index not in cand_by_slot:
                    raise ValueError(f"Missing recovered candidate for slot {b_item.slot_index}.")
                cand, prov = cand_by_slot[b_item.slot_index]
                ok, err = QuestionValidator.validate_candidate(
                    candidate=cand,
                    blueprint=b_item,
                    unit_topic_ids=unit_topic_ids_cache[b_item.unit_id],
                    existing_texts=approved_texts,
                )
                if not ok:
                    raise ValueError(f"Slot {b_item.slot_index} failed structural validation: {err}")

                if perform_semantic_ai_check and AIRouter.get_execution_mode() in (AIMode.LIVE, AIMode.RESTRICTED_DEV_LIVE):
                    sem_val = await SemanticQuestionValidator.validate_question(
                        candidate=cand,
                        blueprint=b_item,
                        subject_name=subject_name,
                        unit_title=b_item.unit_title,
                        topic_title=b_item.target_topic_title,
                        unit_topic_ids=unit_topic_ids_cache[b_item.unit_id],
                        existing_texts=approved_texts,
                        context=op_ctx,
                        session=session,
                        perform_semantic_ai_check=True,
                        generator_model_id=prov[2],
                        question_emphasis=getattr(test, "question_emphasis", "balanced") or "balanced",
                        custom_instruction=getattr(test, "custom_instruction", None),
                        total_slots=len(blueprint),
                    )
                    if not sem_val.valid:
                        err_msg = "; ".join(sem_val.issues) or sem_val.suggested_repair or "Semantic validation rejected candidate"
                        raise ValueError(f"Slot {b_item.slot_index} failed semantic validation: {err_msg}")

                approved_questions[b_item.slot_index] = cand
                approved_texts.append(cand.question_text)
                slot_provenance[b_item.slot_index] = prov

            persisted = cls._persist_approved_questions(
                session=session,
                test=test,
                blueprint=blueprint,
                approved_questions=approved_questions,
                slot_provenance=slot_provenance,
            )
            return cls._build_response(test, persisted, batches_count=0, repairs_count=0)

        except Exception as e:
            session.rollback()
            err_msg = str(e)
            logger.error(f"Candidate revalidation failed for Test ID {test.id}: {err_msg}")
            test.generation_status = "failed"
            test.generation_error = err_msg
            session.add(test)
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Candidate revalidation failed: {err_msg}",
            )

    @staticmethod
    def _group_into_batches(blueprint: List[BlueprintItem], max_size: int) -> List[List[BlueprintItem]]:
        """Groups blueprint items into bounded batches by (unit_id, is_numerical) with max size."""
        groups: Dict[Tuple[int, bool], List[BlueprintItem]] = {}
        for item in blueprint:
            key = (item.unit_id, item.question_type == QuestionType.NUMERICAL)
            if key not in groups:
                groups[key] = []
            groups[key].append(item)

        batches: List[List[BlueprintItem]] = []
        for group in groups.values():
            for i in range(0, len(group), max_size):
                batches.append(group[i:i + max_size])

        return batches

    @staticmethod
    def _verify_final_contract(
        blueprint: List[BlueprintItem],
        approved: Dict[int, GeneratedQuestionItem],
        test: Test
    ):
        """Strict verification guaranteeing exact counts, types, units, and marks."""
        if len(approved) != test.total_questions:
            raise ValueError(
                f"Approved question count ({len(approved)}) does not match test total ({test.total_questions})"
            )

        plan_obj = TestDistributionPlan.model_validate(json.loads(test.distribution_plan_json))
        explicit_topic_ids = set(plan_obj.selected_topic_ids or [])
        sum_marks = 0
        for b in blueprint:
            if b.slot_index not in approved:
                raise ValueError(f"Missing approved question for blueprint slot {b.slot_index}")
            cand = approved[b.slot_index]
            if cand.question_type != b.question_type:
                raise ValueError(f"Slot {b.slot_index} type mismatch")
            if cand.marks != b.marks:
                raise ValueError(f"Slot {b.slot_index} marks mismatch")
            if cand.difficulty != b.difficulty:
                raise ValueError(f"Slot {b.slot_index} difficulty mismatch")
            if explicit_topic_ids and cand.primary_topic_id != b.target_topic_id:
                raise ValueError(
                    f"Slot {b.slot_index} topic mismatch: expected {b.target_topic_id}, got {cand.primary_topic_id}"
                )
            sum_marks += cand.marks

        if sum_marks != test.total_marks:
            raise ValueError(f"Sum of question marks ({sum_marks}) does not match test max marks ({test.total_marks})")

    @classmethod
    def _build_response(
        cls,
        test: Test,
        questions: List[Question],
        batches_count: int,
        repairs_count: int
    ) -> TestGenerationResponse:
        return TestGenerationResponse(
            test_id=test.id,
            generation_status=test.generation_status,
            total_questions_generated=len(questions),
            total_marks=test.total_marks,
            questions=[cls._to_read_question(q) for q in questions],
            batches_count=batches_count,
            repair_attempts_count=repairs_count
        )

    @staticmethod
    def _to_read_question(q: Question, session: Optional[Session] = None) -> QuestionRead:
        unit_title = q.unit.title if q.unit else None
        topic_title = q.primary_topic.title if q.primary_topic else None

        if session and (not unit_title or not topic_title):
            unit = session.get(Unit, q.unit_id)
            unit_title = unit.title if unit else None
            topic = session.get(Topic, q.primary_topic_id)
            topic_title = topic.title if topic else None

        options = json.loads(q.options_json) if q.options_json else None
        solution_steps = json.loads(q.solution_steps_json) if q.solution_steps_json else None
        rubric = json.loads(q.rubric_json) if q.rubric_json else None
        sec_topics = json.loads(q.secondary_topic_ids_json) if q.secondary_topic_ids_json else []

        return QuestionRead(
            id=q.id,
            test_id=q.test_id,
            unit_id=q.unit_id,
            primary_topic_id=q.primary_topic_id,
            secondary_topic_ids=sec_topics,
            slot_index=q.slot_index,
            question_type=q.question_type,
            difficulty=q.difficulty,
            marks=q.marks,
            question_text=q.question_text,
            options=options,
            correct_answer=q.correct_answer,
            explanation=q.explanation,
            solution_steps=solution_steps,
            rubric=rubric,
            given_data=q.numerical_data_json,
            validation_status=q.validation_status,
            generation_attempt=q.generation_attempt,
            created_at=q.created_at,
            unit_title=unit_title,
            topic_title=topic_title
        )
