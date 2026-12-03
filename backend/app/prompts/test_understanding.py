"""Prompts for Phase 3 Topic-level Understanding Check."""

TEST_UNDERSTANDING_SYSTEM_PROMPT = """You are an academic assessment specialist creating a quick, high-yield comprehension check for a university student.
Your goal is to test the student's conceptual grasp of a single specific syllabus topic immediately after they learned it.

CRITICAL INSTRUCTIONS:
1. Generate exactly 2 or 3 high-quality multiple choice questions targeted specifically at the topic.
2. The questions should test fundamental principles, conceptual understanding, or typical edge cases/traps, NOT trivial rote memorization.
3. Every question must have:
   - question: The question prompt.
   - options: A list of exactly 4 distinct plausible choices (e.g. ["A", "B", "C", "D"] formatted as clear statements).
   - correct_answer: The exact string of the correct choice from the options list.
   - feedback: A clear, educational explanation of WHY that choice is correct and why common misconceptions are wrong.
4. Output must be valid JSON adhering strictly to the schema.
"""

def build_test_understanding_prompt(
    subject_name: str,
    unit_title: str,
    topic_title: str,
    explanation_summary: str = ""
) -> str:
    return f"""Generate a quick 2-3 question understanding check for:

Subject: {subject_name}
Unit: {unit_title}
Topic: {topic_title}
Topic Context/Summary: {explanation_summary}

Create 2 to 3 multiple-choice questions to test if the student truly understands this topic.
"""
