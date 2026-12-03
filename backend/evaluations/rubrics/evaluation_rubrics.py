"""Educational Evaluation Rubrics, Weightings, and Model Qualification Thresholds.
"""

from typing import Dict, Any
from app.services.ai.types import EducationalTaskCategory, ModelQualificationStatus


# Standard Rubric Weights
RUBRIC_WEIGHTS: Dict[str, float] = {
    "factual_accuracy": 0.30,
    "mathematical_reasoning": 0.25,
    "syllabus_adherence": 0.15,
    "teaching_clarity": 0.15,
    "structural_conformity": 0.10,
    "deterministic_consistency": 0.05,
}

# Minimum Pass Threshold by Task Category (Engineering Acceptance Criteria)
TASK_QUALIFICATION_THRESHOLDS: Dict[str, float] = {
    EducationalTaskCategory.SYLLABUS_EXTRACTION.value: 85.0,
    EducationalTaskCategory.SIMPLE_EXPLANATION.value: 85.0,
    EducationalTaskCategory.DETAILED_EXPLANATION.value: 90.0,
    EducationalTaskCategory.NOTES_GENERATION.value: 90.0,
    EducationalTaskCategory.QUESTION_GENERATION.value: 92.0,
    EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION.value: 95.0,
    EducationalTaskCategory.QUESTION_VALIDATION.value: 95.0,
    EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION.value: 95.0,
    # Remaining educational tasks
    EducationalTaskCategory.ALTERNATIVE_EXPLANATION.value: 85.0,
    EducationalTaskCategory.FOLLOW_UP_LEARNING.value: 85.0,
    EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION.value: 88.0,
    EducationalTaskCategory.TARGETED_REVISION.value: 88.0,
}

OVERALL_QUALIFICATION_THRESHOLD: float = 90.0


class EvaluationRubrics:
    """Calculates weighted qualification scores and determines qualification tier."""

    @classmethod
    def compute_composite_score(cls, dimension_scores: Dict[str, float]) -> float:
        """Computes weighted aggregate score percentage from rubric dimensions (0.0 to 100.0)."""
        total = 0.0
        for dim, weight in RUBRIC_WEIGHTS.items():
            val = dimension_scores.get(dim, 100.0)
            total += val * weight
        return round(total, 2)

    @classmethod
    def determine_qualification_status(
        cls,
        overall_score: float,
        critical_failures: int,
        task_scores: Dict[str, float]
    ) -> ModelQualificationStatus:
        """Determines model qualification status based on strict failure gates and task thresholds."""
        if critical_failures > 0:
            return ModelQualificationStatus.DISQUALIFIED

        if overall_score < 75.0:
            return ModelQualificationStatus.DISQUALIFIED

        if overall_score >= OVERALL_QUALIFICATION_THRESHOLD:
            # Check if any individual task falls critically below threshold
            all_tasks_met = all(
                score >= TASK_QUALIFICATION_THRESHOLDS.get(task, 80.0)
                for task, score in task_scores.items()
            )
            if all_tasks_met:
                return ModelQualificationStatus.QUALIFIED
            else:
                return ModelQualificationStatus.CONDITIONAL

        return ModelQualificationStatus.CONDITIONAL
