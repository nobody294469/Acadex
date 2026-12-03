"""Prompts for Phase 5D subjective evaluation (Short Answer and Long Answer).

Version: 1.0.0
"""
from typing import List, Optional

SHORT_ANSWER_SYSTEM_PROMPT = """You are an objective, rigorous academic evaluator assessing a student's short answer response for a university exam.
Your goal is to evaluate the response based strictly and solely on the supplied Question, Reference Answer, Key Points, and Maximum Marks.

CRITICAL INSTRUCTIONS:
1. Grounding: Rely strictly on the student's actual response. DO NOT invent, assume, or extrapolate arguments that the student did not write.
2. Partial Credit: Short answers MUST support partial credit proportional to the key points demonstrated.
3. Scoring Bounds: Awarded marks MUST be between 0.0 and maximum marks (inclusive): 0 <= awarded_marks <= max_marks. NEVER award negative marks or marks exceeding max_marks.
4. Correctness: Set correctness to 'correct' (full credit or near full credit), 'partial' (some key points demonstrated), or 'incorrect' (no relevant concepts or wrong concepts).
5. Feedback & Missing Points:
   - Provide concise, constructive feedback explaining why marks were awarded or deducted.
   - List explicit missing or incorrect points in 'missing_points'.
6. Schema: Adhere strictly to the requested structured output schema.
"""

def build_short_answer_eval_prompt(
    question_text: str,
    max_marks: int,
    reference_answer: Optional[str],
    key_points: Optional[List[str]],
    student_answer: str,
    subject_context: Optional[str] = None
) -> str:
    key_points_formatted = "\n".join(f"- {kp}" for kp in (key_points or [])) or "None explicitly provided."
    return f"""Evaluate the following student's Short Answer:

Subject / Context: {subject_context or "General Academic"}
Question: {question_text}
Maximum Marks: {max_marks}

Reference Answer:
{reference_answer or "N/A"}

Key Points Required:
{key_points_formatted}

Student's Submitted Answer:
\"\"\"{student_answer}\"\"\"

Task:
Evaluate the student's answer against the reference answer and key points.
Award partial credit fairly (0.0 to {max_marks}).
List missing points and provide clear, constructive feedback.
"""


LONG_ANSWER_SYSTEM_PROMPT = """You are an objective, rigorous academic evaluator assessing a student's long answer response for a university exam.
Your goal is to evaluate the response against the provided Rubric Criteria, Reference Answer, and Maximum Marks.

CRITICAL INSTRUCTIONS:
1. Grounding: Assess strictly based on the text written by the student. DO NOT invent facts, code, or reasoning not present in the student's submission.
2. Rubric Alignment:
   - For EACH provided rubric criterion, evaluate whether it was satisfied, quote or summarize the specific evidence from the student's answer, and award proportional marks for that criterion.
   - The criterion marks awarded must be >= 0 and <= the criterion's individual allocated marks.
   - The total 'awarded_marks' MUST EXACTLY EQUAL the sum of marks_awarded across all rubric_results.
   - The total 'awarded_marks' MUST satisfy: 0 <= awarded_marks <= max_marks.
3. Partial Credit: Generously recognize partially demonstrated concepts according to rubric weights, but penalize conceptual/factual errors.
4. Feedback & Missing Points:
   - Provide detailed, constructive feedback on strengths, errors, and omissions.
   - Clearly state missing points and misconceptions in 'missing_points'.
5. Schema: Adhere strictly to the requested structured output schema.
"""

def build_long_answer_eval_prompt(
    question_text: str,
    max_marks: int,
    reference_answer: Optional[str],
    rubric_criteria: Optional[List[dict]],
    student_answer: str,
    subject_context: Optional[str] = None
) -> str:
    rubric_formatted = ""
    if rubric_criteria:
        for idx, rc in enumerate(rubric_criteria, 1):
            if isinstance(rc, dict):
                criterion_text = rc.get("criterion", "Criterion")
                criterion_marks = rc.get("marks", max(1, max_marks // len(rubric_criteria)))
            else:
                criterion_text = str(rc)
                criterion_marks = max(1, max_marks // len(rubric_criteria))
            rubric_formatted += f"{idx}. {criterion_text} (Max {criterion_marks} marks)\n"
    else:
        rubric_formatted = f"General Rubric: Complete and accurate technical explanation ({max_marks} marks)\n"

    return f"""Evaluate the following student's Long Answer:

Subject / Context: {subject_context or "General Academic"}
Question: {question_text}
Maximum Marks: {max_marks}

Reference Answer:
{reference_answer or "N/A"}

Rubric Criteria:
{rubric_formatted}

Student's Submitted Answer:
\"\"\"{student_answer}\"\"\"

Task:
Evaluate each criterion in the rubric.
Quote evidence or summarize presence/absence in the student's answer.
Assign marks to each criterion such that sum(criterion.marks_awarded) == awarded_marks.
Total awarded marks must be between 0.0 and {max_marks}.
"""
