import re
from typing import List, Tuple, Set
from app.schemas.question import BlueprintItem, GeneratedQuestionItem
from app.schemas.test import QuestionType


class QuestionValidator:
    """Deterministic structural, content, and duplicate validator for AI-generated questions."""

    STOP_WORDS = {
        "the", "a", "an", "is", "are", "was", "were", "of", "and", "in", "to",
        "what", "which", "how", "for", "with", "that", "this", "by", "on", "from"
    }

    @classmethod
    def validate_blueprint_alignment(
        cls,
        candidate: GeneratedQuestionItem,
        blueprint: BlueprintItem,
        unit_topic_ids: Set[int]
    ) -> Tuple[bool, str]:
        """Ensures the generated question strictly satisfies the blueprint contract."""
        if candidate.question_type != blueprint.question_type:
            return False, f"Question type mismatch: expected {blueprint.question_type.value}, got {candidate.question_type.value}"

        if candidate.marks != blueprint.marks:
            return False, f"Marks mismatch: expected {blueprint.marks}, got {candidate.marks}"

        if candidate.difficulty != blueprint.difficulty:
            return False, f"Difficulty mismatch: expected {blueprint.difficulty.value}, got {candidate.difficulty.value}"

        if candidate.primary_topic_id not in unit_topic_ids:
            return False, f"Invalid primary topic ID {candidate.primary_topic_id}: does not belong to target unit {blueprint.unit_id}"

        if not candidate.question_text or len(candidate.question_text.strip()) < 5:
            return False, "Question text is empty or too short."

        return True, ""

    @classmethod
    def validate_content_integrity(cls, candidate: GeneratedQuestionItem) -> Tuple[bool, str]:
        """Type-specific deterministic content validation."""
        q_type = candidate.question_type

        if q_type == QuestionType.MCQ:
            if not candidate.options or len(candidate.options) != 4:
                return False, f"MCQ must have exactly 4 options, got {len(candidate.options) if candidate.options else 0}"

            clean_opts = [opt.strip() for opt in candidate.options if isinstance(opt, str) and opt.strip()]
            if len(clean_opts) != 4:
                return False, "MCQ options must all be non-empty strings."

            # Check distinct options (case-insensitive)
            lowered_opts = [opt.lower() for opt in clean_opts]
            if len(set(lowered_opts)) != 4:
                return False, "MCQ options contains duplicates; all 4 options must be distinct."

            if not candidate.correct_answer or not candidate.correct_answer.strip():
                return False, "MCQ must have a non-empty correct_answer."

            # Verify correct_answer matches exactly one option
            ans_clean = candidate.correct_answer.strip().lower()
            matching_count = sum(1 for opt in lowered_opts if opt == ans_clean)
            if matching_count == 0:
                return False, f"MCQ correct_answer '{candidate.correct_answer}' does not match any of the 4 options."
            if matching_count > 1:
                return False, "MCQ correct_answer matches multiple options; ambiguous question."

            if not candidate.explanation or len(candidate.explanation.strip()) < 5:
                return False, "MCQ must include an explanatory rationale."

        elif q_type == QuestionType.SHORT_ANSWER:
            ans = candidate.reference_answer or candidate.explanation or candidate.correct_answer
            if not ans or len(ans.strip()) < 10:
                return False, "Short answer question must provide a meaningful model reference_answer (>= 10 chars)."
            if "[mock placeholder]" in ans.lower():
                return False, "Short answer reference_answer contains placeholder text."

        elif q_type == QuestionType.LONG_ANSWER:
            ans = candidate.reference_answer or candidate.explanation or candidate.correct_answer
            if not ans or len(ans.strip()) < 20:
                return False, "Long answer question must provide a comprehensive reference_answer (>= 20 chars)."
            low_ans = ans.lower()
            if "[mock placeholder]" in low_ans or (
                "the structural model partitions responsibilities across functional stages" in low_ans
                and "control signaling ensures race-free synchronization" in low_ans
            ):
                return False, "Long answer reference_answer uses a generic banned template."
            if not candidate.rubric or len(candidate.rubric) < 2:
                return False, "Long answer question must provide at least 2 structured rubric evaluation points."
            import re as _re
            _mark_re = _re.compile(r"(?:\(|\[|—|-|:)\s*(\d+(?:\.\d+)?)\s*(?:marks?|pts?|points?)\s*(?:\)|\])?", _re.IGNORECASE)
            parsed_marks: List[float] = []
            for item in candidate.rubric:
                m = _mark_re.findall(str(item))
                if m:
                    parsed_marks.append(float(m[-1]))
            if len(parsed_marks) == len(candidate.rubric) and abs(sum(parsed_marks) - float(candidate.marks)) > 0.05:
                return False, (
                    f"Long answer rubric criterion maxima sum to {round(sum(parsed_marks), 2)}, "
                    f"which does not match allocated question marks ({candidate.marks})."
                )

        elif q_type == QuestionType.NUMERICAL:
            ans = candidate.correct_answer or candidate.final_answer
            if not ans or not str(ans).strip():
                return False, "Numerical question must specify a definitive final_answer or correct_answer."
            if not candidate.correct_answer and candidate.final_answer:
                candidate.correct_answer = str(candidate.final_answer).strip()
            if not candidate.solution_steps or len(candidate.solution_steps) == 0:
                return False, "Numerical question must provide step-by-step mathematical solution_steps."

        return True, ""

    @classmethod
    def check_duplicate(
        cls,
        candidate_text: str,
        existing_texts: List[str],
        threshold: float = 0.70
    ) -> Tuple[bool, str]:
        """Detects exact and near-duplicate questions using stemmed token-based Jaccard similarity."""
        cand_norm = cls._normalize_text(candidate_text)
        cand_tokens = cls._tokenize(candidate_text)

        if not cand_tokens:
            return False, ""

        for existing in existing_texts:
            exist_norm = cls._normalize_text(existing)
            if cand_norm == exist_norm:
                return True, "Exact duplicate question text detected."

            exist_tokens = cls._tokenize(existing)
            if not exist_tokens:
                continue

            intersection = cand_tokens.intersection(exist_tokens)
            union = cand_tokens.union(exist_tokens)

            if union:
                jaccard = len(intersection) / len(union)
                if jaccard >= threshold:
                    return True, f"Near-duplicate question detected (similarity {jaccard:.2f} >= threshold {threshold:.2f})."

        return False, ""

    @classmethod
    def validate_candidate(
        cls,
        candidate: GeneratedQuestionItem,
        blueprint: BlueprintItem,
        unit_topic_ids: Set[int],
        existing_texts: List[str]
    ) -> Tuple[bool, str]:
        """Runs full deterministic pipeline: blueprint alignment, content integrity, and duplicate check."""
        # 1. Blueprint alignment
        ok, err = cls.validate_blueprint_alignment(candidate, blueprint, unit_topic_ids)
        if not ok:
            return False, err

        # 2. Content integrity
        ok, err = cls.validate_content_integrity(candidate)
        if not ok:
            return False, err

        # 3. Duplicate detection
        is_dup, dup_err = cls.check_duplicate(candidate.question_text, existing_texts)
        if is_dup:
            return False, dup_err

        return True, ""

    @classmethod
    def _normalize_text(cls, text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r"[^\w\s]", "", text)
        return " ".join(text.split())

    @classmethod
    def _stem(cls, word: str) -> str:
        if word.endswith("sses") or word.endswith("shes") or word.endswith("ches"):
            return word[:-2]
        if word.endswith("ies") and len(word) > 4:
            return word[:-3] + "y"
        if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            return word[:-1]
        return word

    @classmethod
    def _tokenize(cls, text: str) -> Set[str]:
        norm = cls._normalize_text(text)
        tokens = norm.split()
        return {cls._stem(t) for t in tokens if t not in cls.STOP_WORDS and len(t) > 1}
