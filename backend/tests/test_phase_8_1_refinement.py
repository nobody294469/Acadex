from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.schemas.visual_revision import (
    DiagramEdge,
    DiagramNode,
    FlowchartBlock,
    NumericalTableBlock,
    VerifiedDiagramBlock,
    VisualRevisionContent,
    VisualRevisionPage,
    DefinitionBlock,
)
from app.services.visual_revision_fixtures import build_fixture_for_format
from app.services.visual_revision_renderer import render_visual_revision_html
from app.services.visual_revision_validator import validate_visual_revision_content


def test_flowchart_decision_branch_completeness_and_multiline_rendering():
    # Single-branch decision must fail validation
    single_branch = VisualRevisionContent(
        title="Incomplete Branching",
        visual_format="flowchart",
        learning_objective="Test decision branch completeness",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="P1",
                blocks=[
                    FlowchartBlock(
                        id="fc-bad",
                        title="Incomplete",
                        nodes=[
                            DiagramNode(id="n1", label="Start", node_type="start"),
                            DiagramNode(id="n2", label="Higher Priority Than Active Context?", node_type="decision"),
                            DiagramNode(id="n3", label="Execute ISR", node_type="end"),
                        ],
                        edges=[
                            DiagramEdge(source="n1", target="n2"),
                            DiagramEdge(source="n2", target="n3", label="Yes"),
                        ],
                    )
                ],
            )
        ],
    )
    st, rep = validate_visual_revision_content(single_branch)
    assert st == "invalid"
    assert rep["checks"]["decision_branches_valid"] is False

    # Valid Cortex-M interrupt flowchart renders diamond + Yes/No + full multiline text without "..."
    valid_fc = build_fixture_for_format("flowchart")
    st2, rep2 = validate_visual_revision_content(valid_fc)
    assert st2 in ("valid", "valid_with_warnings"), rep2
    html_out = render_visual_revision_html(valid_fc, "minimal_exam", "a4_portrait")
    assert "<polygon" in html_out
    assert "Hardware Stacks R0-R3" in html_out
    assert "xP..." not in html_out


def test_verified_primitives_and_invalid_primitive_rejection():
    for prim in ("cmos_inverter", "cmos_nand_2", "cmos_nor_2", "processor_memory_bus", "binary_recursion_tree"):
        doc = VisualRevisionContent(
            title=f"Primitive {prim}",
            visual_format="handwritten_sheet",
            learning_objective="Verify conceptual schematic primitive",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="P1",
                    blocks=[VerifiedDiagramBlock(id="vd-1", primitive_id=prim, title="Conceptual Diagram")],
                )
            ],
        )
        st, rep = validate_visual_revision_content(doc)
        assert st in ("valid", "valid_with_warnings"), rep
        assert rep["deterministic_academic_checks"]["verified_primitive"] == "passed"

    with pytest.raises(ValidationError):
        VerifiedDiagramBlock(id="vd-bad", primitive_id="arbitrary_spice_circuit", title="Invalid")


def test_deterministic_truth_table_and_knapsack_table_validation():
    # Wrong NAND row (1, 1 -> 1 instead of 0) must fail
    bad_truth = VisualRevisionContent(
        title="Bad Truth Table",
        visual_format="handwritten_sheet",
        learning_objective="Check truth table",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="P1",
                blocks=[
                    NumericalTableBlock(
                        id="tt-1",
                        title="2-Input NAND Truth Table",
                        headers=["A", "B", "NAND"],
                        rows=[["0", "0", "1"], ["0", "1", "1"], ["1", "0", "1"], ["1", "1", "1"]],
                    )
                ],
            )
        ],
    )
    st, rep = validate_visual_revision_content(bad_truth)
    assert st == "invalid"
    assert rep["deterministic_academic_checks"]["truth_table"] == "failed"

    # Wrong Knapsack DP cell (dp[2][5] = 99 instead of 7) must fail
    bad_knap = VisualRevisionContent(
        title="Bad Knapsack",
        visual_format="solved_example",
        learning_objective="Check DP table",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="P1",
                blocks=[
                    NumericalTableBlock(
                        id="kp-1",
                        title="0/1 Knapsack DP Table",
                        headers=["Item", "w=0", "w=1", "w=2", "w=3", "w=4", "w=5"],
                        rows=[
                            ["i=0", "0", "0", "0", "0", "0", "0"],
                            ["i=1 (2, 3)", "0", "0", "3", "3", "3", "3"],
                            ["i=2 (3, 4)", "0", "0", "3", "4", "4", "99"],
                        ],
                    )
                ],
            )
        ],
    )
    st2, rep2 = validate_visual_revision_content(bad_knap)
    assert st2 == "invalid"
    assert rep2["deterministic_academic_checks"]["knapsack_dp_table"] == "failed"

    # Valid Knapsack fixture passes deterministic check
    good_knap = build_fixture_for_format("solved_example")
    st3, rep3 = validate_visual_revision_content(good_knap)
    assert st3 in ("valid", "valid_with_warnings")
    assert rep3["deterministic_academic_checks"]["knapsack_dp_table"] == "passed"


def test_schema_1_0_backward_compatibility_without_layout_hints():
    legacy_payload = {
        "schema_version": "1.0",
        "title": "Legacy Saved Revision",
        "visual_format": "quick_infographic",
        "detail_level": "standard",
        "learning_objective": "Backward compatibility check",
        "pages": [
            {
                "page_number": 1,
                "page_title": "Legacy Page",
                "blocks": [
                    {
                        "block_type": "definition",
                        "id": "old-1",
                        "term": "Semaphore",
                        "definition": "Synchronization primitive using an integer counter.",
                    }
                ],
            }
        ],
    }
    parsed = VisualRevisionContent.model_validate(legacy_payload)
    assert parsed.pages[0].layout_mode == "auto"
    assert isinstance(parsed.pages[0].blocks[0], DefinitionBlock)
    html_out = render_visual_revision_html(parsed, "academic_infographic", "a4_portrait")
    assert "Semaphore" in html_out
