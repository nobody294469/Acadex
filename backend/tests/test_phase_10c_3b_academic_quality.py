"""Phase 10C.3B Regression Tests: Academic Contracts, Draft Detection, Visual KaTeX & Conservative Mapping."""

from __future__ import annotations

from app.models.subject import Topic, Unit
from app.schemas.visual_revision import (
    ComparisonTableBlock,
    FormulaBlock,
    VisualRevisionPage,
    VisualRevisionContent,
)
from app.services.academic_quality import detect_draft_or_consistency_issues
from app.services.pyq_mapping_service import align_question_to_syllabus, build_pyq_answer_prompts
from app.services.visual_revision_renderer import render_visual_revision_html


def test_numerical_contract_applied_selectively_and_draft_leakage_detected():
    sys_num, _ = build_pyq_answer_prompts(
        "DAA", "0/1 Knapsack Problem", "Solve 0/1 Knapsack W=8 using DP", 5.0, "numerical", "numerical", False
    )
    assert "Complete necessary tables" in sys_num
    assert "Never include draft thinking" in sys_num

    sys_comp, _ = build_pyq_answer_prompts(
        "DAA", "Kruskal's algorithm", "Differentiate Prim vs Kruskal", 5.0, "descriptive", "comparison", False
    )
    assert "Complete necessary tables" not in sys_comp
    assert "Never include draft thinking" in sys_comp

    bad_issues = detect_draft_or_consistency_issues(
        {"summary": "Knapsack", "full_answer": "Row 3 and Row 4 are filled similarly. Wait, let's check combinations."}
    )
    assert len(bad_issues) == 2

    clean_ref = {
        "summary": "0/1 Knapsack DP W=8 yields profit 12 with Items 1 and 4.",
        "full_answer": (
            "| i | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n"
            "| 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |\n"
            "| 1 | 0 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |\n"
            "| 2 | 0 | 2 | 2 | 4 | 6 | 6 | 6 | 6 | 6 |\n"
            "| 3 | 0 | 2 | 2 | 4 | 6 | 7 | 9 | 9 | 11 |\n"
            "| 4 | 0 | 2 | 2 | 4 | 6 | 7 | 9 | 10 | 12 |\n"
            "Optimal profit = 12, selected items = [1, 4], total weight = 8."
        ),
    }
    assert detect_draft_or_consistency_issues(clean_ref) == []


def test_conservative_method_aware_syllabus_mapping():
    u3 = Unit(id=374, subject_id=156, title="Unit -III : GREEDY Technique", order=3)
    u4 = Unit(id=375, subject_id=156, title="Unit IV: Dynamic Programming", order=4)
    t_greedy = Topic(id=826, unit_id=374, title="Greedy Method", order=1)
    t_greedy_knap = Topic(id=832, unit_id=374, title="Knapsack problem", order=7)
    t_dp_knap = Topic(id=837, unit_id=375, title="0/1 Knapsack Problem", order=4)
    units = [u3, u4]
    topics = [t_greedy, t_greedy_knap, t_dp_knap]

    q4b_text = (
        "B. A vegetable seller has to fetch the vegetables to the market in a sack with maximum capacity of 8 Kg. "
        "Items: 1, 2, 3, 4 | Weights Kg: 1, 3, 5, 7 | Profit Rs: 2, 4, 7, 10. "
        "Select the items which will fetch him maximum profit. Hence, use dynamic programming method."
    )
    status_dp, maps_dp = align_question_to_syllabus(q4b_text, units, topics)
    assert maps_dp and maps_dp[0]["topic_id"] == 837
    assert maps_dp[0]["unit_id"] == 375

    q3c_text = "A knapsack has capacity 50 kg. Find the maximum profit using the greedy approach."
    _, maps_gr = align_question_to_syllabus(q3c_text, units, topics)
    assert maps_gr and maps_gr[0]["unit_id"] == 374


def test_visual_revision_renderer_katex_titles_tables_currency_and_xss():
    content = VisualRevisionContent(
        title="Master's Theorem",
        subject_name="DAA",
        visual_format="formula_sheet",
        learning_objective="Apply Master Theorem.",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="Core $f(n)$ Page",
                blocks=[
                    FormulaBlock(
                        id="b1",
                        title="Critical Exponent ($\\log_b a$)",
                        expression="T(n) = aT(n/b) + \\Theta(n^d)",
                        example="Budget is $100 and profit is $12.50; <script>alert(1)</script>",
                    ),
                    ComparisonTableBlock(
                        id="b2",
                        title="Cases for $T(n)$",
                        headers=["Case", "Condition on $f(n)$"],
                        rows=[["Case 1", "$f(n) = O(n^{\\log_b a - \\epsilon})$"]],
                    ),
                ],
            )
        ],
    )
    html_doc = render_visual_revision_html(content)
    assert 'data-tex="\\log_b a"' in html_doc
    assert 'data-tex="f(n)"' in html_doc
    assert 'data-tex="f(n) = O(n^{\\log_b a - \\epsilon})"' in html_doc
    assert "$100" in html_doc and "$12.50" in html_doc
    assert "<script>alert(1)</script>" not in html_doc
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_doc
    assert "overflow-x:auto" in html_doc
