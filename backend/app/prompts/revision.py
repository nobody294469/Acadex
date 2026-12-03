"""Prompts and Structured Schemas for Phase 5F Intelligent Revision Engine.
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class RevisionSectionOutput(BaseModel):
    section_type: str = Field(
        description="One of: core_concept, key_points, definitions, formulas, example, common_mistake, exam_tip"
    )
    title: str = Field(description="Clear, concise section title")
    content: str = Field(description="Markdown-formatted remediation content focused on what the student needs to fix")


class RevisionGenerationOutput(BaseModel):
    topic_summary: str = Field(
        description="A concise 2-3 sentence overview identifying the core concept and critical exam focus"
    )
    focus_points: List[str] = Field(
        description="Key high-yield concepts or areas that require special student attention"
    )
    mistake_patterns: List[str] = Field(
        description="Common conceptual traps, misconceptions, or student errors identified for this topic"
    )
    exam_tips: List[str] = Field(
        description="Practical guidelines on how examiners assess this topic and how to maximize marks"
    )
    sections: List[RevisionSectionOutput] = Field(
        description="Tailored structured sections appropriate to the topic nature (theoretical, numerical, or architectural)"
    )


class UnderstandingCheckItemOutput(BaseModel):
    question_text: str = Field(description="Direct conceptual multiple choice question testing understanding")
    options: List[str] = Field(description="Exactly 4 distinct options labeled or phrased cleanly")
    correct_answer: str = Field(description="The exact text of the correct option matching one of the options")
    explanation: str = Field(description="Clear explanation why this option is correct and others are incorrect")


class UnderstandingCheckGenerationOutput(BaseModel):
    questions: List[UnderstandingCheckItemOutput] = Field(
        description="2 to 3 quick multiple-choice comprehension questions to test understanding after revision"
    )


class RevisionPracticeItemOutput(BaseModel):
    slot_index: int = Field(description="1-based index (1, 2, or 3)")
    question_type: str = Field(description="mcq, short_answer, or numerical")
    marks: int = Field(description="Marks allocated (e.g. 2 for mcq, 4 for short answer/numerical)")
    question_text: str = Field(description="Topic-scoped exam-style practice problem")
    options: Optional[List[str]] = Field(default=None, description="Exactly 4 options if mcq, else null")
    correct_answer: str = Field(description="Definitive correct answer or reference solution")
    explanation: str = Field(description="Step-by-step reasoning or mathematical derivation")
    rubric: Optional[List[dict]] = Field(default=None, description="Rubric criteria for short answer")
    numerical_data: Optional[dict] = Field(default=None, description="Exact value and tolerance if numerical")


class RevisionPracticeGenerationOutput(BaseModel):
    questions: List[RevisionPracticeItemOutput] = Field(
        description="Exactly 3 practice questions targeted to this topic"
    )


def build_revision_content_system_prompt() -> str:
    return """You are an expert academic tutor and exam preparation specialist.
Your goal is to provide concise, targeted revision material that directly addresses student weak areas, misconceptions, and syllabus-anchored learning goals.

STRICT INSTRUCTIONS:
1. Stay strictly within the provided subject, unit, and topic syllabus scope.
2. Do NOT provide generic lengthy textbook descriptions. Revision must be fast, high-yield, and focused on: "Here is what you need to understand and fix."
3. If student mistakes or evaluator feedback are provided, address the specific conceptual gaps and missing points directly without fabricating errors.
4. Adapt the section structure to the topic:
   - Theoretical topics: Core Concept, Key Points, Common Mistakes, Exam Tips.
   - Mathematical / Numerical topics: Core Concept, Formulas, Worked Example, Common Mistakes, Exam Tips.
   - Systems / Architectural topics: Core Concept, Architecture/Flow, Common Pitfalls, Exam Tips.
5. All markdown formatting must be clean and readable."""


def build_revision_content_user_prompt(
    subject_name: str,
    unit_title: str,
    topic_title: str,
    source_type: str,
    weak_area_reasons: Optional[List[str]] = None,
    mistakes_context: Optional[List[dict]] = None
) -> str:
    lines = [
        f"Subject: {subject_name}",
        f"Unit: {unit_title}",
        f"Topic: {topic_title}",
        f"Revision Trigger: {source_type}",
    ]

    if weak_area_reasons:
        lines.append("\nWeak Area Evidence & Threshold Signals:")
        for r in weak_area_reasons:
            lines.append(f"- {r}")

    if mistakes_context and len(mistakes_context) > 0:
        lines.append("\nRelevant Student Mistake Evidence:")
        for idx, m in enumerate(mistakes_context, 1):
            q_text = m.get("question_text", "N/A")
            s_ans = m.get("student_answer") or "(Blank / Unanswered)"
            c_ans = m.get("correct_answer") or m.get("reference_answer") or "N/A"
            feedback = m.get("feedback") or "N/A"
            missing = m.get("missing_points") or []

            lines.append(f"\nMistake #{idx}:")
            lines.append(f"  Question: {q_text}")
            lines.append(f"  Student's Answer: {s_ans}")
            lines.append(f"  Expected: {c_ans}")
            lines.append(f"  Evaluator Feedback: {feedback}")
            if missing:
                lines.append(f"  Missed Concepts: {', '.join(missing)}")

    lines.append(
        "\nGenerate a comprehensive yet concise revision guide with topic summary, focus points, common mistake patterns, exam tips, and tailored sections."
    )
    return "\n".join(lines)


def build_understanding_check_system_prompt() -> str:
    return """You are an academic assessment specialist creating quick comprehension checks.
Generate 2 to 3 high-yield multiple-choice questions to verify that the student grasped the core principles of the revised topic.
Each question must have exactly 4 choices, one unequivocally correct answer, and an informative explanation."""


def build_understanding_check_user_prompt(
    subject_name: str,
    topic_title: str,
    focus_points: List[str]
) -> str:
    return f"""Subject: {subject_name}
Topic: {topic_title}
Key Focus Points Covered: {', '.join(focus_points) if focus_points else 'Fundamental topic principles'}

Generate 2-3 quick diagnostic multiple-choice comprehension check questions."""


def build_practice_questions_system_prompt() -> str:
    return """You are a senior university examiner creating targeted practice questions.
Generate exactly 3 practice questions (MCQ, Short Answer, or Numerical) specifically scoped to the provided topic.
Questions must be distinct, rigorous, and accompanied by correct answers, clear explanations, and grading rubrics."""


def build_practice_questions_user_prompt(
    subject_name: str,
    unit_title: str,
    topic_title: str,
    focus_points: List[str]
) -> str:
    return f"""Subject: {subject_name}
Unit: {unit_title}
Topic: {topic_title}
Focus Areas: {', '.join(focus_points) if focus_points else 'Core Syllabus Requirements'}

Generate exactly 3 topic-scoped practice questions (mix of MCQ and Short Answer, or Numerical if appropriate).
Slot 1: MCQ (2 marks)
Slot 2: Short Answer (4 marks)
Slot 3: Short Answer or Numerical (4 marks)"""
