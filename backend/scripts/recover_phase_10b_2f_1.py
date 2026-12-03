"""Phase 10B.2F.1 Offline Candidate Recovery & Controlled Replay (Zero AI Calls).

Preserves paper_id=54 and paper_id=55 as archived failed-acceptance evidence,
recovers raw candidates from ai_operations 651 and 652, replays them through
corrected hierarchical deduplication + reconciliation, applies explicitly logged
reviewer-assisted consolidation for split internal instructions, and verifies
Source A, Source B, and PYQAnalyticsService.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlmodel import Session, create_engine, select

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall
from app.models.pyq import PYQChoiceGroup, PYQPaper, PYQQuestion, PYQReviewRecord
from app.services.pyq_analytics_service import PYQAnalyticsService
from app.services.pyq_reconciliation import (
    canonical_question_identity,
    deduplicate_and_merge_candidates,
    format_canonical_identity,
)
from app.services.pyq_service import PYQService


SOURCE_A_Q3A_HEADER = (
    "A. Given an undirected graph with vertices V = {1,2,3,4,5,6} and weighted edges represented by the symmetric adjacency matrix W:\n"
    "W = [\n"
    "  [0, 2, 4, inf, inf, inf],\n"
    "  [2, 0, 1, 7, inf, inf],\n"
    "  [4, 1, 0, 3, 5, inf],\n"
    "  [inf, 7, 3, 0, 2, 6],\n"
    "  [inf, inf, 5, 2, 0, 3],\n"
    "  [inf, inf, inf, 6, 3, 0]\n"
    "]\n"
)

SOURCE_B_Q1A_HEADER = (
    "For the following two recurrences give best possible asymptotic upper bound on T(n) as a function of n. "
    "Express your answer using Big Oh asymptotic notation.\n"
)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_recovery() -> Dict[str, Any]:
    assert settings.AI_MODE == "mock", f"Expected AI_MODE=mock, got {settings.AI_MODE}"
    assert settings.AI_FREE_ONLY is True
    assert settings.GROQ_ENABLED is False
    assert settings.OPENROUTER_ENABLED is False

    engine = create_engine(f"sqlite:///{(BACKEND_DIR / 'study.db').as_posix()}")
    evidence_dir = REPO_ROOT / "docs" / "phase10b_2f_1_evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    with Session(engine) as session:
        op_a = session.get(AIOperation, 651)
        op_b = session.get(AIOperation, 652)
        call_a = session.get(AIProviderCall, 525)
        call_b = session.get(AIProviderCall, 526)
        orig_a = session.get(PYQPaper, 54)
        orig_b = session.get(PYQPaper, 55)
        assert op_a and op_b and call_a and call_b and orig_a and orig_b

        raw_a = json.loads(op_a.final_outcome)
        raw_b = json.loads(op_b.final_outcome)

        # Record raw candidate inventory with SHA-256 hashes (Task D)
        raw_inventory = {
            "source_a": {
                "paper_id": 54,
                "operation_id": op_a.operation_id,
                "provider_call_id": call_a.id,
                "provider": call_a.provider_id,
                "model": call_a.actual_model,
                "choice_groups": raw_a.get("choice_groups", []),
                "questions": [
                    {
                        **q,
                        "canonical_id": format_canonical_identity(
                            canonical_question_identity(
                                q["question_number"], q.get("parent_question_number"), q.get("choice_group_label")
                            )
                        ),
                        "text_sha256": _sha256(q["original_text"]),
                    }
                    for q in raw_a.get("questions", [])
                ],
            },
            "source_b": {
                "paper_id": 55,
                "operation_id": op_b.operation_id,
                "provider_call_id": call_b.id,
                "provider": call_b.provider_id,
                "model": call_b.actual_model,
                "choice_groups": raw_b.get("choice_groups", []),
                "questions": [
                    {
                        **q,
                        "canonical_id": format_canonical_identity(
                            canonical_question_identity(
                                q["question_number"], q.get("parent_question_number"), q.get("choice_group_label")
                            )
                        ),
                        "text_sha256": _sha256(q["original_text"]),
                    }
                    for q in raw_b.get("questions", [])
                ],
            },
        }
        (evidence_dir / "recovered_raw_candidates.json").write_text(
            json.dumps(raw_inventory, indent=2), encoding="utf-8"
        )

        # 1. Verify raw replay through corrected deduplicator preserves Q4(B) without any manual edit
        raw_merged_a, raw_diags_a, raw_conf_a = deduplicate_and_merge_candidates(raw_a["questions"])
        assert len(raw_merged_a) == 7, f"Expected all 7 raw candidates preserved, got {len(raw_merged_a)}"
        assert any(
            q.get("parent_question_number") == "4" and q.get("question_number") == "B"
            for q in raw_merged_a
        ), "Q4(B) must be preserved by canonical deduplication"

        # 2. Archive paper_id=54 and paper_id=55 so they do not contaminate confirmed analytics
        now = datetime.now(timezone.utc)
        for orig_p in (orig_a, orig_b):
            if orig_p.review_status != "archived_failed_acceptance":
                orig_p.review_status = "archived_failed_acceptance"
                orig_p.extraction_completeness = "failed_acceptance"
                orig_p.updated_at = now
                session.add(orig_p)
                for pq in session.exec(select(PYQQuestion).where(PYQQuestion.paper_id == orig_p.id)).all():
                    pq.student_confirmed = False
                    pq.updated_at = now
                    session.add(pq)
                session.add(
                    PYQReviewRecord(
                        paper_id=orig_p.id,
                        student_id=orig_p.student_id,
                        action="archived_failed_acceptance",
                        details_json=json.dumps(
                            {
                                "reason": "Phase 10B.2F.1 archived failed-acceptance extraction prior to clean replay.",
                                "original_operation_id": op_a.operation_id if orig_p.id == 54 else op_b.operation_id,
                            }
                        ),
                    )
                )
        session.commit()

        # 3. Clean up any prior Phase 10B.2F.1 replay papers if re-run idempotently
        existing_replays = session.exec(
            select(PYQPaper).where(
                PYQPaper.student_id == 111,
                PYQPaper.subject_id == 156,
                PYQPaper.title.like("%[10B.2F.1 Recovered]%"),
            )
        ).all()
        for ep in existing_replays:
            PYQService.delete_paper(session, ep.id, 111)

        # 4. Build reviewer-consolidated Source A candidates (preserving raw provenance separately)
        q3a_parts = [q for q in raw_merged_a if q.get("parent_question_number") == "3" and q["question_number"].startswith("A.")]
        q3a_consolidated = {
            "question_number": "A",
            "parent_question_number": "3",
            "original_text": SOURCE_A_Q3A_HEADER + "\n".join(p["original_text"] for p in q3a_parts),
            "marks": 5.0,
            "source_page": 1,
            "question_type": "subjective",
            "is_compulsory": False,
            "choice_group_label": "Q. 3",
            "has_diagram_dependency": False,
            "extraction_confidence": "high",
        }
        other_a = [
            q for q in raw_merged_a if not (q.get("parent_question_number") == "3" and q["question_number"].startswith("A."))
        ]
        consolidated_a_qs = [q3a_consolidated] + other_a
        merged_a, diags_a, conf_a = deduplicate_and_merge_candidates(consolidated_a_qs)
        assert len(merged_a) == 5 and not conf_a

        paper_a_rec = PYQPaper(
            student_id=111,
            subject_id=156,
            title="VIT Pune E&TC ESE Nov 2026 (MM1001A) — Q3 & Q4 Excerpt [10B.2F.1 Recovered]",
            resource_type="previous_year_paper",
            source_description=(
                "Recovered from AI operation 651 (paper_id=54) with reviewer-assisted consolidation of Q3(A) "
                "matrix + sub-instructions and full preservation of Q4(B)."
            ),
            teacher_or_source="VIT Pune ESE (27 Nov 2026)",
            source_type="pasted_text",
            page_count=2,
            exam_year=2026,
            semester="TY",
            exam_session="Nov 2026",
            institution="Vishwakarma Institute of Technology, Pune",
            course_branch="E and TC",
            subject_code="MM1001A",
            syllabus_version="MM1001A (60M max paper; 25M offered / 20M attainable excerpt)",
            exam_type="ESE",
            duration_mins=120,
            raw_text_excerpt=orig_a.raw_text_excerpt,
            file_hash=orig_a.file_hash,
        )
        session.add(paper_a_rec)
        session.commit()
        session.refresh(paper_a_rec)

        rec_a = PYQService._persist_extracted_items(
            session,
            paper_a_rec,
            raw_a["choice_groups"],
            merged_a,
            provenance="ai_live_recovered_reviewer_consolidated",
            provider=call_a.provider_id,
            model=call_a.actual_model,
            dedup_diagnostics=diags_a,
            dedup_conflicts=conf_a,
            extra_gaps=[
                "Reviewer-consolidated Q3(A) sub-instructions (A.1, A.2, A.3) and adjacency matrix W from approved transcription.",
                "Recovered Q4(B) from raw AI operation 651 (previously dropped by question_number-only dedup in paper_id=54).",
            ],
        )
        session.add(
            PYQReviewRecord(
                paper_id=paper_a_rec.id,
                student_id=111,
                action="recovered_and_consolidated",
                details_json=json.dumps(
                    {
                        "source_paper_id": 54,
                        "source_operation_id": op_a.operation_id,
                        "reconciliation": rec_a,
                    }
                ),
            )
        )
        session.commit()
        confirmed_a = PYQService.confirm_paper(session, paper_a_rec.id, 111)

        # 5. Build reviewer-consolidated Source B candidates (resource_type="other_practice")
        raw_merged_b, _, _ = deduplicate_and_merge_candidates(raw_b["questions"])
        q1a_parts = [q for q in raw_merged_b if q["question_number"].startswith("Q. 1. (a)")]
        q2bi_parts = [q for q in raw_merged_b if q["question_number"].startswith("Q. 2. (b)(i)")]
        consolidated_b_qs = [
            {
                "question_number": "Q. 1. (a)",
                "parent_question_number": "1",
                "original_text": SOURCE_B_Q1A_HEADER + "\n".join(p["original_text"] for p in q1a_parts),
                "marks": 4.0,
                "source_page": 1,
                "question_type": "descriptive",
                "is_compulsory": True,
                "has_diagram_dependency": False,
                "extraction_confidence": "high",
            },
            next(q for q in raw_merged_b if q["question_number"] == "Q. 2. (a)"),
            {
                "question_number": "Q. 2. (b)(i)",
                "parent_question_number": "Q. 2. (b)",
                "original_text": "\n".join(p["original_text"] for p in q2bi_parts),
                "marks": 5.0,
                "source_page": 1,
                "question_type": "descriptive",
                "is_compulsory": False,
                "choice_group_label": "Q. 2. (b)",
                "has_diagram_dependency": False,
                "extraction_confidence": "high",
            },
            next(q for q in raw_merged_b if q["question_number"] == "Q. 3. (a)"),
        ]
        merged_b, diags_b, conf_b = deduplicate_and_merge_candidates(consolidated_b_qs)
        paper_b_rec = PYQPaper(
            student_id=111,
            subject_id=156,
            title="VIT Pune Computer ESE Nov 2025 (CS 3205) — Cross-Branch Excerpt [10B.2F.1 Recovered]",
            resource_type="other_practice",
            source_description=(
                "Partial cross-branch Computer Engineering paper (Pages 1-2 of 3; Page 3 missing). "
                "Q.2(b)(ii) omitted from bounded excerpt; Q.2(b)(i) remains optional."
            ),
            teacher_or_source="VIT Pune ESE Computer (26 Nov 2025)",
            source_type="pasted_text",
            page_count=2,
            exam_year=2025,
            semester="TY",
            exam_session="Nov 2025",
            institution="Vishwakarma Institute of Technology, Pune",
            course_branch="Computer",
            subject_code="CS 3205",
            exam_type="ESE",
            duration_mins=120,
            raw_text_excerpt=orig_b.raw_text_excerpt,
            file_hash=orig_b.file_hash,
        )
        session.add(paper_b_rec)
        session.commit()
        session.refresh(paper_b_rec)

        rec_b = PYQService._persist_extracted_items(
            session,
            paper_b_rec,
            raw_b.get("choice_groups", []),
            merged_b,
            provenance="ai_live_recovered_reviewer_consolidated",
            provider=call_b.provider_id,
            model=call_b.actual_model,
            dedup_diagnostics=diags_b,
            dedup_conflicts=conf_b,
            extra_gaps=[
                "Partial source: Pages 1-2 of 3 (Page 3 missing); Q.2(b)(ii) omitted from approved bounded excerpt.",
                "Reviewer-consolidated Q.1(a) and Q.2(b)(i) split sub-items while preserving shared marks (4M and 5M).",
            ],
        )
        session.add(
            PYQReviewRecord(
                paper_id=paper_b_rec.id,
                student_id=111,
                action="recovered_and_consolidated",
                details_json=json.dumps(
                    {
                        "source_paper_id": 55,
                        "source_operation_id": op_b.operation_id,
                        "reconciliation": rec_b,
                    }
                ),
            )
        )
        session.commit()
        confirmed_b = PYQService.confirm_paper(session, paper_b_rec.id, 111)

        analytics = PYQAnalyticsService.get_subject_analytics(session, 156, 111).model_dump()
        recs = [r.model_dump() for r in PYQAnalyticsService.get_personalized_recommendations(session, 156, 111)]

        summary = {
            "recovered_paper_a": {
                "id": confirmed_a.id,
                "questions_count": len(confirmed_a.questions),
                "question_numbers": [
                    f"{q.parent_question_number or ''}:{q.question_number}" for q in confirmed_a.questions
                ],
                "total_offered_marks": confirmed_a.total_offered_marks,
                "max_attainable_marks": confirmed_a.max_attainable_marks,
                "compulsory_marks": confirmed_a.compulsory_marks,
                "optional_marks": confirmed_a.optional_marks,
                "reconciliation": rec_a,
            },
            "recovered_paper_b": {
                "id": confirmed_b.id,
                "questions_count": len(confirmed_b.questions),
                "question_numbers": [q.question_number for q in confirmed_b.questions],
                "resource_type": confirmed_b.resource_type,
                "reconciliation": rec_b,
            },
            "analytics": analytics,
            "recommendations_count": len(recs),
        }
        (evidence_dir / "replay_verification_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        print(json.dumps(summary, indent=2))
        return summary


if __name__ == "__main__":
    run_recovery()
