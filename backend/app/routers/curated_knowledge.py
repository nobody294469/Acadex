"""Read-only API router for the shared Curated Academic Knowledge Library."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.models.student import Student
from app.services.auth_service import get_current_student
from app.services.curated_knowledge_service import (
    check_card_sufficiency,
    get_curated_card_by_id,
    list_curated_cards,
    load_curated_library,
    match_curated_card,
    render_curated_note,
    render_curated_topic_explanation,
    render_curated_visual_revision,
)

router = APIRouter(prefix="/curated-knowledge", tags=["Curated Knowledge"])


@router.get("/topics")
def get_curated_topics(
    _student: Student = Depends(get_current_student),
):
    """List versioned, read-only curated knowledge topics (zero AI quota)."""
    return list_curated_cards()


@router.get("/topics/{concept_id}")
def get_curated_topic_detail(
    concept_id: str,
    subject_name: Optional[str] = Query(default=None),
    unit_title: Optional[str] = Query(default="Curated Reference"),
    query_focus: Optional[str] = Query(default=None),
    _student: Student = Depends(get_current_student),
):
    """Return raw curated card plus deterministic Learn, Notes, and Visual Revision renders."""
    lookup = match_curated_card(None, subject_name=subject_name, concept_id=concept_id)
    if lookup.status == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=lookup.reason)
    if lookup.status != "matched" or not lookup.card:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=lookup.reason)

    card = lookup.card
    ver = load_curated_library().get("schema_version", "1.1.0")
    subj = subject_name or (card.get("subject_aliases") or ["Engineering"])[0]
    sufficient, insuff_msg = check_card_sufficiency(card, query_focus)
    note = None if sufficient else insuff_msg

    return {
        "schema_version": ver,
        "provenance": "curated_baseline",
        "concept_id": card["concept_id"],
        "sources": card.get("sources", []),
        "verification_status": card.get("verification_status"),
        "sufficient_for_query": sufficient,
        "insufficiency_notice": note,
        "learn": render_curated_topic_explanation(
            card, subject_name=subj, schema_version=ver, insufficiency_note=note
        ).model_dump(),
        "note": render_curated_note(
            card, subject_name=subj, unit_title=unit_title or "Curated Reference", schema_version=ver, insufficiency_note=note
        ).model_dump(),
        "visual_revision": render_curated_visual_revision(
            card, subject_name=subj, schema_version=ver, insufficiency_note=note
        ).model_dump(),
    }
