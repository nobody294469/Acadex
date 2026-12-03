"""Configurable boundaries and limits for Test Configuration & Distribution Engine (Phase 5A).
Centralizes all validation thresholds to eliminate magic numbers.
"""

# Time limit in minutes
MIN_TIME_LIMIT_MINS: int = 1
MAX_TIME_LIMIT_MINS: int = 360  # 6 hours

# Question counts per type
MIN_QUESTIONS_PER_TYPE: int = 1
MAX_QUESTIONS_PER_TYPE: int = 100

# Total questions across all types
MAX_TOTAL_QUESTIONS: int = 200

# Marks per question
MIN_MARKS_PER_QUESTION: int = 1
MAX_MARKS_PER_QUESTION: int = 100

# Total marks across entire test
MAX_TOTAL_MARKS: int = 1000
