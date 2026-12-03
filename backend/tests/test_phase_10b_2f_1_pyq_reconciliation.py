"""Phase 10B.2F.1 Regression Tests: Hierarchical PYQ Identity, Granularity, Reconciliation & Recovery."""

from __future__ import annotations

import json
import pytest
from fastapi import HTTPException
from sqlmodel import Session

from app.models.pyq import PYQPaper, PYQQuestion
from app.models.student import Student
from app.models.subject import Subject, Topic, Unit
from app.services.pyq_analytics_service import PYQAnalyticsService
from app.services.pyq_mapping_service import build_pyq_extraction_prompts
from app.services.pyq_reconciliation import (
    canonical_question_identity,
    deduplicate_and_merge_candidates,
    format_canonical_identity,
    normalize_choice_rule_type,
    reconcile_extracted_persistence,
)
from app.services.pyq_service import PYQService


def _seed_daa_subject(session: Session, student_id: int = 1) -> Subject:
    student = session.get(Student, student_id)
    if not student:
        student = Student(id=student_id, full_name="Test Student", email=f"s{student_id}@example.com", hashed_password="x")
        session.add(student)
        session.commit()
    subj = Subject(student_id=student_id, name="Design and Analysis of Algorithms", code="MM1001B")
    session.add(subj)
    session.commit()
    session.refresh(subj)
    u3 = Unit(subject_id=subj.id, title="Unit -III : GREEDY Technique", order=3)
    u4 = Unit(subject_id=subj.id, title="Unit IV: Dynamic Programming", order=4)
    session.add(u3)
    session.add(u4)
    session.commit()
    session.refresh(u3)
    session.refresh(u4)
    for t_title, u_id, ord_i in [
        ("Minimum spanning tree", u3.id, 1),
        ("Prim's algorithm", u3.id, 2),
        ("Kruskal's algorithm", u3.id, 3),
        ("Greedy Method", u3.id, 4),
        ("Coin changing problem", u4.id, 1),
        ("0/1 Knapsack Problem", u4.id, 2),
    ]:
        session.add(Topic(unit_id=u_id, title=t_title, order=ord_i))
    session.commit()
    return subj


def test_canonical_identity_distinguishes_hierarchy_and_nested_labels():
    id_3a = canonical_question_identity("A", "3")
    id_4a = canonical_question_identity("A", "4")
    id_3b = canonical_question_identity("B", "3")
    id_4b = canonical_question_identity("B", "4")
    id_2bi = canonical_question_identity("Q. 2. (b)(i)")
    id_2bii = canonical_question_identity("Q. 2. (b)(ii)")

    assert id_3a != id_4a
    assert id_3b != id_4b
    assert id_2bi != id_2bii
    assert format_canonical_identity(id_3b) == "3.b"
    assert format_canonical_identity(id_4b) == "4.b"
    assert format_canonical_identity(id_2bi) == "2.b.i"
    assert format_canonical_identity(id_2bii) == "2.b.ii"


def test_dedup_preserves_q3_and_q4_subquestions_and_handles_duplicates_and_continuations():
    candidates = [
        {"question_number": "A", "parent_question_number": "3", "original_text": "Prim's MST on matrix W.", "marks": 5.0, "source_page": 1},
        {"question_number": "B", "parent_question_number": "3", "original_text": "Differentiate Prim vs Kruskal.", "marks": 5.0, "source_page": 1},
        # Cross-page continuation of Q3(C)
        {"question_number": "C", "parent_question_number": "3", "original_text": "A knapsack has a maximum capacity of 50 kg.", "marks": None, "source_page": 1},
        {"question_number": "C", "parent_question_number": "3", "original_text": "A knapsack has a maximum capacity of 50 kg. Find max profit using greedy approach.", "marks": 5.0, "source_page": 2},
        # Exact duplicate of Q4(A)
        {"question_number": "A", "parent_question_number": "4", "original_text": "Coin changing {1,3,4} for amount 6.", "marks": 5.0, "source_page": 2},
        {"question_number": "A", "parent_question_number": "4", "original_text": "Coin changing {1,3,4} for amount 6.", "marks": 5.0, "source_page": 2},
        {"question_number": "B", "parent_question_number": "4", "original_text": "Vegetable seller DP 0/1 Knapsack W=8.", "marks": 5.0, "source_page": 2},
    ]
    merged, diags, conflicts = deduplicate_and_merge_candidates(candidates)
    assert len(merged) == 5
    assert not conflicts
    assert any("Consolidated cross-page" in d for d in diags)
    assert any("Merged exact duplicate" in d for d in diags)
    q3c = next(q for q in merged if q["parent_question_number"] == "3" and q["question_number"] == "C")
    assert q3c["marks"] == 5.0
    assert "Find max profit" in q3c["original_text"]


def test_conflicting_duplicate_identity_flags_review_and_blocks_confirm(session: Session):
    subj = _seed_daa_subject(session, student_id=1)
    paper = PYQPaper(student_id=1, subject_id=subj.id, title="Conflict Paper", resource_type="previous_year_paper")
    session.add(paper)
    session.commit()
    session.refresh(paper)

    candidates = [
        {"question_number": "B", "parent_question_number": "3", "original_text": "Differentiate Prim and Kruskal.", "marks": 5.0},
        {"question_number": "B", "parent_question_number": "3", "original_text": "Solve 0/1 Knapsack with DP for W=8.", "marks": 5.0},
    ]
    merged, diags, conflicts = deduplicate_and_merge_candidates(candidates)
    assert len(merged) == 1
    assert len(conflicts) == 1
    rec = PYQService._persist_extracted_items(
        session, paper, [], merged, provenance="ai_live", dedup_diagnostics=diags, dedup_conflicts=conflicts
    )
    assert rec["status"] == "reconciliation_conflict"
    assert paper.extraction_completeness == "reconciliation_conflict"
    assert paper.review_status == "needs_review"
    with pytest.raises(HTTPException) as exc:
        PYQService.confirm_paper(session, paper.id, 1)
    assert exc.value.status_code == 409


def test_candidate_loss_triggers_reconciliation_failure():
    merged = [
        {"question_number": "A", "parent_question_number": "3", "original_text": "Q3A", "marks": 5.0},
        {"question_number": "B", "parent_question_number": "4", "original_text": "Q4B", "marks": 5.0},
    ]
    persisted = [
        PYQQuestion(paper_id=1, student_id=1, subject_id=1, question_number="A", parent_question_number="3", original_text="Q3A", normalized_text="q3a", text_fingerprint="x", marks=5.0)
    ]
    rec = reconcile_extracted_persistence(merged, persisted, [], [], [])
    assert rec["status"] == "reconciliation_failed"
    assert any("Reconciliation failure" in i for i in rec["issues"])


def test_extraction_prompt_and_unknown_marks_and_rule_normalization():
    sys_p, _ = build_pyq_extraction_prompts("DAA", "Q1(a) 1. A 2. B [4 marks]")
    assert "Do NOT split internal numbered instructions" in sys_p
    assert "Keep each independently answerable" in sys_p

    rule, req, off, ambig = normalize_choice_rule_type("select_n_from_m", "Solve any two out of three", 2, 3)
    assert rule == "attempt_k_of_n"
    assert req == 2 and off == 3 and ambig is False


def test_source_a_replay_source_b_exclusion_and_student_isolation(session: Session):
    subj = _seed_daa_subject(session, student_id=1)
    other_student = Student(id=2, full_name="Other", email="s2@example.com", hashed_password="x")
    session.add(other_student)
    session.commit()

    choice_groups = [
        {"group_label": "Q. 3", "instruction_text": "Solve any two questions out of three questions, 5 marks each", "rule_type": "select_n_from_m", "required_count": 2, "offered_count": 3, "marks_per_question": 5.0},
        {"group_label": "Q. 4", "instruction_text": "Solve following, two compulsory questions, 5 marks each", "rule_type": "all_compulsory", "required_count": 2, "offered_count": 2, "marks_per_question": 5.0},
    ]
    source_a_qs = [
        {"question_number": "A", "parent_question_number": "3", "original_text": "Apply Prim's algorithm from Vertex 1 on matrix W.", "marks": 5.0, "is_compulsory": False, "choice_group_label": "Q. 3"},
        {"question_number": "B", "parent_question_number": "3", "original_text": "Differentiate between Prim's algorithm and Kruskal's algorithm.", "marks": 5.0, "is_compulsory": False, "choice_group_label": "Q. 3"},
        {"question_number": "C", "parent_question_number": "3", "original_text": "Greedy Knapsack W=50.", "marks": 5.0, "is_compulsory": False, "choice_group_label": "Q. 3"},
        {"question_number": "A", "parent_question_number": "4", "original_text": "Coin Changing {1,3,4} amount 6.", "marks": 5.0, "is_compulsory": True, "choice_group_label": "Q. 4"},
        {"question_number": "B", "parent_question_number": "4", "original_text": "DP 0/1 Knapsack W=8 items 1..4.", "marks": 5.0, "is_compulsory": True, "choice_group_label": "Q. 4"},
    ]
    paper_a = PYQPaper(student_id=1, subject_id=subj.id, title="Source A Recovered", resource_type="previous_year_paper", exam_year=2026)
    session.add(paper_a)
    session.commit()
    session.refresh(paper_a)
    rec_a = PYQService._persist_extracted_items(session, paper_a, choice_groups, source_a_qs, provenance="ai_live", provider="gemini", model="gemini-3.5-flash-lite")
    assert rec_a["status"] == "complete"
    confirmed_a = PYQService.confirm_paper(session, paper_a.id, 1)
    assert len(confirmed_a.questions) == 5
    assert confirmed_a.total_offered_marks == 25.0
    assert confirmed_a.max_attainable_marks == 20.0
    assert confirmed_a.provenance == "ai_live"

    # Source B as other_practice with unknown marks preserved as None
    paper_b = PYQPaper(student_id=1, subject_id=subj.id, title="Source B Practice", resource_type="other_practice", course_branch="Computer", subject_code="CS 3205")
    session.add(paper_b)
    session.commit()
    session.refresh(paper_b)
    source_b_qs = [
        {"question_number": "Q. 1. (a)", "parent_question_number": "1", "original_text": "Two recurrences Big-O.", "marks": 4.0, "is_compulsory": True},
        {"question_number": "Q. 2. (b)(i)", "parent_question_number": "Q. 2. (b)", "original_text": "Define NP-completeness.", "marks": None, "is_compulsory": False},
    ]
    PYQService._persist_extracted_items(session, paper_b, [], source_b_qs, provenance="ai_live")
    confirmed_b = PYQService.confirm_paper(session, paper_b.id, 1)
    assert confirmed_b.questions[1].marks is None  # Unknown marks not fabricated

    analytics = PYQAnalyticsService.get_subject_analytics(session, subj.id, 1)
    assert analytics.confirmed_papers_count == 1
    assert analytics.confirmed_questions_count == 5
    assert analytics.total_offered_marks_known == 25.0
    assert analytics.total_attainable_marks_known == 20.0
    assert analytics.non_pyq_resources_count == 1

    # Student ownership & isolation enforced
    with pytest.raises(HTTPException) as exc:
        PYQService.get_paper_detail(session, paper_a.id, 2)
    assert exc.value.status_code == 403
