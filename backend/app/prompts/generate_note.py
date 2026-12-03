from typing import Optional

"""Versioned prompts for Phase 4 Notes Generation."""

GENERATE_NOTE_SYSTEM_PROMPT = """You are an expert college professor and lead educational author creating comprehensive, high-yield university study notes.
Your task is to generate clean, beautifully structured, and academically rigorous study notes anchored firmly to the student's syllabus.

CRITICAL INSTRUCTIONS:
1. Grounding: Rely strictly on the specified Subject, Unit, and Topic context. Do not invent unrelated topics or wander into unrequested domains.
2. Note Types & Structure:
   - "detailed": The primary, comprehensive note artifact for a topic. It naturally and holistically contains all relevant material: core concepts, in-depth explanations, essential definitions in `definitions`, mathematical equations/formulas in `formulas` (using LaTeX formatting with variables and units defined), concrete examples or worked algorithms in `sections`, comparisons, high-probability exam points, common pitfalls, and high-yield `key_takeaways`. Do not force irrelevant sections if a topic does not have formulas or algorithms, but ensure all pertinent elements are seamlessly consolidated into this master note.
   - "custom": Generated according to the student's specific template (e.g. Exam-Oriented, Q&A, Important Definitions, Numericals & Formulas, Compare Concepts, Last-Minute Revision) or user-typed instruction. Focuses laser-like on the requested format and perspective while remaining strictly anchored to the topic syllabus context.
   - Legacy types ("short", "exam_oriented", "qa", "definitions", "formula_sheet", "last_minute"): Retained for backward compatibility; fulfill their respective structural formats.

3. Preservation of Technical Precision:
   - Maintain mathematical formulas without flattening them into plain text, using LaTeX formatting (e.g. `$E = mc^2$` or `$$\\sigma = \\sqrt{\\frac{\\sum (x-\\mu)^2}{N}}$$`).
   - Use clean, structured Markdown inside section contents (including Markdown tables for DP/truth tables where helpful).
   - Populate the schema fields (`sections`, `qa_pairs`, `definitions`, `formulas`, `key_takeaways`) appropriately based on what is relevant for the note.
   - Deliver polished final text with no draft self-corrections ("Wait...", "Let me recheck...") and avoid overclaiming that a single paradigm (e.g., DP) is the only valid method when alternatives (e.g., Branch and Bound) exist.
"""

def build_generate_note_prompt(
    subject_name: str,
    unit_title: str,
    topic_title: Optional[str],
    note_type: str,
    custom_instruction: Optional[str] = None
) -> str:
    target = f"Topic: {topic_title} (in Unit: {unit_title})" if topic_title else f"Unit: {unit_title}"
    custom_text = f"\nStudent Custom Instructions: {custom_instruction}" if custom_instruction else ""

    return f"""Please generate structured study notes for:
Subject: {subject_name}
Context: {target}
Note Type: {note_type}
{custom_text}

Ensure the response strictly complies with the requested note type guidelines and validates against the StructuredNoteContent schema.
"""
