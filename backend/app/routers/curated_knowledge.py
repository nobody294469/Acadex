"""Read-only API router for the shared Curated Academic Knowledge Library."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.models.student import Student
from app.services.auth_service import get_current_student
from app.services.curated_knowledge_service import (
    check_card_sufficiency,
    evaluate_curated_answer_deterministic,
    get_curated_questions,
    get_topic_coverage_status,
    list_curated_cards,
    load_curated_library,
    match_curated_card,
    render_curated_note,
    render_curated_topic_explanation,
    render_curated_visual_revision,
)

router = APIRouter(prefix="/curated-knowledge", tags=["Curated Knowledge"])


class CuratedAnswerEvalRequest(BaseModel):
    student_answer: str = Field(..., min_length=1, max_length=4000)


@router.get("/topics")
def get_curated_topics(
    _student: Student = Depends(get_current_student),
):
    """List versioned, read-only curated knowledge topics (zero AI quota)."""
    return list_curated_cards()


@router.get("/coverage")
def check_curated_topic_coverage(
    topic_title: str = Query(..., min_length=1),
    subject_name: Optional[str] = Query(default=None),
    _student: Student = Depends(get_current_student),
):
    """Check honest pilot coverage status for a topic (zero AI quota)."""
    return get_topic_coverage_status(topic_title, subject_name=subject_name)


@router.get("/topics/{concept_id}")
def get_curated_topic_detail(
    concept_id: str,
    subject_name: Optional[str] = Query(default=None),
    unit_title: Optional[str] = Query(default="Curated Reference"),
    query_focus: Optional[str] = Query(default=None),
    reveal_answers: bool = Query(default=False),
    _student: Student = Depends(get_current_student),
):
    """Return master reference, compact card, deterministic Learn/Notes/Visual, and practice questions."""
    lookup = match_curated_card(None, subject_name=subject_name, concept_id=concept_id)
    if lookup.status == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=lookup.reason)
    if lookup.status != "matched" or not lookup.card:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=lookup.reason)

    card = lookup.card
    ver = lookup.pack_version or load_curated_library().get("schema_version", "1.1.0")
    subj = subject_name or (card.get("subject_aliases") or ["Engineering"])[0]
    sufficient, insuff_msg = check_card_sufficiency(card, query_focus)
    note = None if sufficient else insuff_msg

    return {
        "schema_version": ver,
        "pack_id": lookup.pack_id,
        "provenance": "curated_baseline",
        "concept_id": card["concept_id"],
        "sources": card.get("sources", []),
        "verification_status": card.get("verification_status"),
        "unresolved_claims": card.get("unresolved_claims", []),
        "reconciliations": lookup.reconciliations or [],
        "sufficient_for_query": sufficient,
        "insufficiency_notice": note,
        "master_reference_markdown": lookup.master_reference_markdown,
        "learn": render_curated_topic_explanation(
            card, subject_name=subj, schema_version=ver, insufficiency_note=note
        ).model_dump(),
        "note": render_curated_note(
            card, subject_name=subj, unit_title=unit_title or "Curated Reference", schema_version=ver, insufficiency_note=note
        ).model_dump(),
        "visual_revision": render_curated_visual_revision(
            card, subject_name=subj, schema_version=ver, insufficiency_note=note
        ).model_dump(),
        "questions": get_curated_questions(card["concept_id"], reveal_answers=reveal_answers),
    }


@router.get("/questions")
def list_curated_questions_endpoint(
    concept_id: Optional[str] = Query(default=None),
    reveal_answers: bool = Query(default=False),
    _student: Student = Depends(get_current_student),
):
    """List curated practice questions (explicitly non-PYQ, zero AI quota)."""
    qs = get_curated_questions(concept_id, reveal_answers=reveal_answers)
    return {"count": len(qs), "is_pyq": False, "questions": qs}


@router.post("/questions/{question_id}/evaluate")
def evaluate_curated_question(
    question_id: str,
    body: CuratedAnswerEvalRequest,
    _student: Student = Depends(get_current_student),
):
    """Deterministic zero-AI rubric evaluation for curated practice questions."""
    res = evaluate_curated_answer_deterministic(question_id, body.student_answer)
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Question '{question_id}' not found.")
    return res
