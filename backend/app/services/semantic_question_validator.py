"""Independent Semantic Question Validator.

Performs secondary educational validation of candidate exam questions using
deterministic rules and specialized AI semantic audit prompts (Task Category: QUESTION_VALIDATION).
Enforces syllabus bounding, ambiguity detection, independent answer reconciliation, and numerical soundness.
"""

import logging
import uuid
from typing import Dict, Optional, List, Tuple
from sqlmodel import Session

from app.schemas.question import (
    BatchQuestionValidationResult,
    GeneratedQuestionItem,
    BlueprintItem,
    QuestionValidationResult,
)
from app.services.question_validator import QuestionValidator
from app.services.ai.errors import AIRateLimitError, AIUnavailableError, ProviderNotConfiguredError
from app.services.ai.types import (
    AIOperationContext,
    EducationalTaskCategory,
)
from app.services.ai.execution_controller import AIExecutionController
from app.prompts.generate_questions import (
    QUESTION_VALIDATION_SYSTEM_PROMPT,
    build_batch_question_validation_prompt,
    build_question_validation_prompt,
)

logger = logging.getLogger("studiy.ai.semantic_validator")


class SemanticQuestionValidator:
    """Orchestrates multi-layer semantic and deterministic validation for examination questions."""

    @classmethod
    async def validate_question(
        cls,
        candidate: GeneratedQuestionItem,
        blueprint: BlueprintItem,
        subject_name: str,
        unit_title: str,
        topic_title: str,
        unit_topic_ids: Optional[List[int]] = None,
        existing_texts: Optional[List[str]] = None,
        context: Optional[AIOperationContext] = None,
        session: Optional[Session] = None,
        perform_semantic_ai_check: bool = True,
        generator_model_id: Optional[str] = None,
        question_emphasis: str = "balanced",
        custom_instruction: Optional[str] = None,
        total_slots: Optional[int] = None,
    ) -> QuestionValidationResult:
        """Runs deterministic checks first; if valid and enabled, performs secondary AI semantic review."""
        # Layer 1: Deterministic structural & blueprint validation
        if unit_topic_ids is not None:
            is_valid, err_msg = QuestionValidator.validate_candidate(
                candidate=candidate,
                blueprint=blueprint,
                unit_topic_ids=unit_topic_ids,
                existing_texts=existing_texts or []
            )
            if not is_valid:
                return QuestionValidationResult(
                    valid=False,
                    issues=[err_msg],
                    severity="critical",
                    syllabus_alignment=False,
                    suggested_repair=f"Fix structural defect: {err_msg}"
                )

        if not perform_semantic_ai_check:
            return QuestionValidationResult(
                valid=True,
                issues=[],
                severity="none",
                syllabus_alignment=True,
                ambiguity_assessment="Deterministic check passed (AI semantic audit skipped).",
            )

        # Layer 2: Semantic AI Validation via Execution Controller
        prompt = build_question_validation_prompt(
            subject_name=subject_name,
            unit_title=unit_title,
            topic_title=topic_title,
            question=candidate,
            question_emphasis=question_emphasis,
            custom_instruction=custom_instruction,
            expected_marks=blueprint.marks,
            expected_type=blueprint.question_type.value,
            slot_index=blueprint.slot_index,
            total_slots=total_slots,
        )

        from app.services.ai.router import AIRouter
        inferred_domain = AIRouter.infer_academic_domain(subject_name, unit_title, topic_title)
        exclude_list = [generator_model_id] if generator_model_id and generator_model_id != "mock-academic-engine" else []

        validation_context = context
        if validation_context is None:
            validation_context = AIOperationContext(
                operation_id=f"sem-val-{uuid.uuid4().hex[:8]}",
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                academic_domain=inferred_domain,
                subject_name=subject_name,
                unit_title=unit_title,
                topic_title=topic_title,
                output_token_budget=1024,
                max_calls=1,
                exclude_models=exclude_list,
            )
        else:
            # Clone context with QUESTION_VALIDATION task and unique child operation_id
            # while preserving parent cumulative call and token budget counters.
            validation_context = AIOperationContext(
                operation_id=f"{context.operation_id}-val-{blueprint.slot_index}-{uuid.uuid4().hex[:4]}",
                student_id=context.student_id,
                subject_id=context.subject_id,
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                academic_domain=inferred_domain,
                subject_name=subject_name,
                unit_title=unit_title,
                topic_title=topic_title,
                call_budget=context.call_budget,
                calls_made=context.calls_made,
                max_calls=context.max_calls,
                max_tokens=context.max_tokens,
                tokens_consumed=context.tokens_consumed,
                max_retries=context.max_retries,
                output_token_budget=min(context.output_token_budget, 1024),
                remaining_token_budget=context.remaining_token_budget,
                deadline=context.deadline,
                exclude_models=exclude_list,
            )

        try:
            can_ok, can_msg = validation_context.can_call()
            if not can_ok:
                raise RuntimeError(can_msg)

            val_result, meta = await AIExecutionController.execute_structured(
                context=validation_context,
                system_prompt=QUESTION_VALIDATION_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=QuestionValidationResult,
                session=session,
            )

            # Reconcile MCQ correct answer if validator derived an independent answer
            if candidate.options and candidate.correct_answer and val_result.independently_determined_answer:
                indep = val_result.independently_determined_answer.strip().lower()
                cand_ans = candidate.correct_answer.strip().lower()
                if indep != cand_ans and not any(indep == opt.strip().lower() for opt in candidate.options if opt.strip().lower() == cand_ans):
                    val_result.valid = False
                    val_result.severity = "critical"
                    val_result.issues.append(
                        f"Independent solver answer mismatch: expected '{cand_ans}', solver derived '{val_result.independently_determined_answer}'"
                    )

            return val_result

        except (AIRateLimitError, AIUnavailableError, ProviderNotConfiguredError):
            raise
        except Exception as exc:
            logger.warning(
                "Semantic AI validation call failed (%s). Failing closed to prevent unverified questions.",
                str(exc)
            )
            return QuestionValidationResult(
                valid=False,
                issues=[f"Required AI semantic validation failed: {str(exc)}"],
                severity="medium",
                syllabus_alignment=False,
                suggested_repair="Retry question validation when a qualified AI provider is available."
            )
        finally:
            if context is not None:
                context.calls_made = validation_context.calls_made
                context.tokens_consumed = validation_context.tokens_consumed
                context.remaining_token_budget = validation_context.remaining_token_budget

    @classmethod
    async def validate_batch(
        cls,
        items: List[Tuple[BlueprintItem, GeneratedQuestionItem]],
        subject_name: str,
        unit_title: str,
        context: Optional[AIOperationContext] = None,
        session: Optional[Session] = None,
        perform_semantic_ai_check: bool = True,
        generator_model_id: Optional[str] = None,
        question_emphasis: str = "balanced",
        custom_instruction: Optional[str] = None,
        total_slots: Optional[int] = None,
    ) -> Dict[int, QuestionValidationResult]:
        """Performs batched independent AI semantic validation for a unit batch in 1 structured call."""
        if not items:
            return {}
        if not perform_semantic_ai_check:
            return {
                b.slot_index: QuestionValidationResult(
                    valid=True,
                    issues=[],
                    severity="none",
                    syllabus_alignment=True,
                    ambiguity_assessment="Deterministic check passed (AI semantic audit skipped).",
                )
                for b, _ in items
            }

        prompt = build_batch_question_validation_prompt(
            subject_name=subject_name,
            unit_title=unit_title,
            items=items,
            question_emphasis=question_emphasis,
            custom_instruction=custom_instruction,
            total_slots=total_slots,
        )

        from app.services.ai.router import AIRouter
        inferred_domain = AIRouter.infer_academic_domain(subject_name, unit_title, "")
        exclude_list = [generator_model_id] if generator_model_id and generator_model_id != "mock-academic-engine" else []

        if context is None:
            validation_context = AIOperationContext(
                operation_id=f"sem-val-batch-{uuid.uuid4().hex[:8]}",
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                academic_domain=inferred_domain,
                subject_name=subject_name,
                unit_title=unit_title,
                output_token_budget=min(2200, 450 * len(items) + 300),
                max_calls=1,
                exclude_models=exclude_list,
            )
        else:
            validation_context = AIOperationContext(
                operation_id=f"{context.operation_id}-vbatch-{uuid.uuid4().hex[:4]}",
                student_id=context.student_id,
                subject_id=context.subject_id,
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                academic_domain=inferred_domain,
                subject_name=subject_name,
                unit_title=unit_title,
                call_budget=context.call_budget,
                calls_made=context.calls_made,
                max_calls=context.max_calls,
                max_tokens=context.max_tokens,
                tokens_consumed=context.tokens_consumed,
                max_retries=context.max_retries,
                output_token_budget=min(context.output_token_budget, 2200),
                remaining_token_budget=context.remaining_token_budget,
                deadline=context.deadline,
                exclude_models=exclude_list,
            )

        results_map: Dict[int, QuestionValidationResult] = {}
        try:
            can_ok, can_msg = validation_context.can_call()
            if not can_ok:
                raise RuntimeError(can_msg)

            batch_res, _ = await AIExecutionController.execute_structured(
                context=validation_context,
                system_prompt=QUESTION_VALIDATION_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=BatchQuestionValidationResult,
                session=session,
            )
            by_slot = {r.slot_index: r for r in (batch_res.results or [])}
            for b_item, candidate in items:
                item_res = by_slot.get(b_item.slot_index)
                if item_res is None:
                    results_map[b_item.slot_index] = QuestionValidationResult(
                        valid=False,
                        issues=[f"Batched semantic validation omitted slot {b_item.slot_index}."],
                        severity="medium",
                        syllabus_alignment=False,
                        suggested_repair="Regenerate or re-validate this slot.",
                    )
                    continue

                vr = QuestionValidationResult.model_validate(item_res.model_dump(exclude={"slot_index"}))
                if candidate.options and candidate.correct_answer and vr.independently_determined_answer:
                    indep = vr.independently_determined_answer.strip().lower()
                    cand_ans = candidate.correct_answer.strip().lower()
                    if indep != cand_ans and not any(indep == opt.strip().lower() for opt in candidate.options if opt.strip().lower() == cand_ans):
                        vr.valid = False
                        vr.severity = "critical"
                        vr.issues.append(
                            f"Independent solver answer mismatch: expected '{cand_ans}', solver derived '{vr.independently_determined_answer}'"
                        )
                results_map[b_item.slot_index] = vr
            return results_map

        except AIRateLimitError:
            raise
        except (AIRateLimitError, AIUnavailableError, ProviderNotConfiguredError):
            raise
        except Exception as exc:
            logger.warning(
                "Batched semantic AI validation failed (%s). Failing closed for batch slots.",
                str(exc),
            )
            return {
                b.slot_index: QuestionValidationResult(
                    valid=False,
                    issues=[f"Required AI semantic validation failed: {str(exc)}"],
                    severity="medium",
                    syllabus_alignment=False,
                    suggested_repair="Retry question validation when a qualified AI provider is available.",
                )
                for b, _ in items
            }
        finally:
            if context is not None:
                context.calls_made = validation_context.calls_made
                context.tokens_consumed = validation_context.tokens_consumed
                context.remaining_token_budget = validation_context.remaining_token_budget
