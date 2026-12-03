"""Constants and configurable thresholds for Phase 5E Mistakes and Weak Areas.
"""
from enum import Enum


class MistakeType(str, Enum):
    INCORRECT = "incorrect"
    PARTIALLY_CORRECT = "partially_correct"
    UNANSWERED = "unanswered"


# Weak-area deterministic thresholds
MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA = 3
WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD = 60.0  # score_percentage < 60%
WEAK_AREA_MISTAKE_COUNT_THRESHOLD = 2         # mistake_count >= 2
WEAK_AREA_MARKS_LOST_PERCENTAGE_THRESHOLD = 40.0  # marks_lost_percentage >= 40%
