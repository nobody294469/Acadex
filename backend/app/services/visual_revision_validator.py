"""Deterministic educational & security validator for Phase 8.1 visual revisions.

Separates:
1. Schema integrity (Pydantic)
2. Security & sanitization (rejects HTML/JS/script/event-handler payloads)
3. Table consistency & deterministic truth/DP table verification
4. Diagram structural validity & decision branch completeness
5. Mathematical notation checks (balanced braces, variable coverage)
"""

import re
from typing import Any, Dict, List, Tuple

from app.schemas.visual_revision import (
    ComparisonTableBlock,
    ConceptRelationshipBlock,
    FlowchartBlock,
    FormulaBlock,
    MindMapBlock,
    NumericalTableBlock,
    TreeDiagramBlock,
    VerifiedDiagramBlock,
    VisualRevisionContent,
    WorkedExampleBlock,
)

UNSAFE_PATTERNS = [
    re.compile(r"<\s*script", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
    re.compile(r"on\w+\s*=", re.IGNORECASE),
    re.compile(r"<\s*iframe", re.IGNORECASE),
    re.compile(r"<\s*object", re.IGNORECASE),
]

TRUSTED_PRIMITIVES = {
    "cmos_inverter",
    "cmos_nand_2",
    "cmos_nor_2",
    "processor_memory_bus",
    "cortex_m_interrupt_flow",
    "binary_recursion_tree",
}


def _has_unsafe_markup(text: str | None) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in UNSAFE_PATTERNS)


def _check_balanced_latex(expr: str) -> bool:
    depth = 0
    for ch in expr:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _verify_logic_truth_table(block: NumericalTableBlock) -> Tuple[str, List[str]]:
    """Deterministically verifies 2-input NAND/NOR truth tables when present."""
    headers_upper = [h.upper() for h in block.headers]
    if "A" not in headers_upper or "B" not in headers_upper:
        return "not_applicable", []
    idx_a = headers_upper.index("A")
    idx_b = headers_upper.index("B")
    nand_col = next((i for i, h in enumerate(headers_upper) if "NAND" in h), None)
    nor_col = next((i for i, h in enumerate(headers_upper) if "NOR" in h), None)
    if nand_col is None and nor_col is None:
        return "not_applicable", []

    errs: List[str] = []
    for r_idx, row in enumerate(block.rows):
        if len(row) != len(block.headers):
            continue
        a_s, b_s = row[idx_a].strip(), row[idx_b].strip()
        if a_s not in ("0", "1") or b_s not in ("0", "1"):
            continue
        a_val, b_val = int(a_s), int(b_s)
        if nand_col is not None and row[nand_col].strip() in ("0", "1"):
            expected = 0 if (a_val == 1 and b_val == 1) else 1
            if int(row[nand_col].strip()) != expected:
                errs.append(f"Truth table '{block.id}' row {r_idx + 1}: NAND({a_val},{b_val}) should be {expected}.")
        if nor_col is not None and row[nor_col].strip() in ("0", "1"):
            expected = 1 if (a_val == 0 and b_val == 0) else 0
            if int(row[nor_col].strip()) != expected:
                errs.append(f"Truth table '{block.id}' row {r_idx + 1}: NOR({a_val},{b_val}) should be {expected}.")
    return ("failed" if errs else "passed"), errs


def _verify_knapsack_dp_table(block: NumericalTableBlock) -> Tuple[str, List[str]]:
    """Deterministically verifies 0/1 Knapsack DP table rows formatted with (w, v)."""
    if "knapsack" not in block.title.lower():
        return "not_applicable", []
    w_cols: List[Tuple[int, int]] = []
    for c_idx, h in enumerate(block.headers):
        m = re.match(r"^\s*w\s*=\s*(\d+)\s*$", h, re.IGNORECASE)
        if m:
            w_cols.append((c_idx, int(m.group(1))))
    if not w_cols:
        return "not_applicable", []

    max_w = max(w for _, w in w_cols)
    dp = [0] * (max_w + 1)
    errs: List[str] = []

    for r_idx, row in enumerate(block.rows):
        if len(row) != len(block.headers):
            continue
        item_m = re.search(r"\((\d+)\s*,\s*(\d+)\)", row[0])
        if item_m:
            wi, vi = int(item_m.group(1)), int(item_m.group(2))
            next_dp = list(dp)
            for w in range(wi, max_w + 1):
                next_dp[w] = max(dp[w], vi + dp[w - wi])
            dp = next_dp
        for c_idx, cap in w_cols:
            cell_val = row[c_idx].strip()
            if cell_val.isdigit() and int(cell_val) != dp[cap]:
                errs.append(
                    f"Knapsack DP table '{block.id}' row {r_idx + 1}, w={cap}: got {cell_val}, expected {dp[cap]}."
                )
    return ("failed" if errs else "passed"), errs


def _check_scope_coherence(content: VisualRevisionContent, expected_scope_text: str) -> List[str]:
    """Detects cross-subject and cross-method contamination inside visual blocks,
    independent of outer title/subtitle metadata.
    """
    scope_low = expected_scope_text.lower()
    block_chunks: List[str] = []
    for page in content.pages:
        block_chunks.append(page.page_title or "")
        for block in page.blocks:
            block_chunks.append(block.model_dump_json())
    body_low = " ".join(block_chunks).lower()

    errors: List[str] = []
    is_hardware_scope = any(
        k in scope_low for k in ("lpc2148", "raspberry pi", "cortex", "8051", "microcontroller", "embedded", "gpio", "uart", "spi", "i2c", "cmos", "mosfet")
    )
    is_algo_scope = any(
        k in scope_low for k in ("master theorem", "recurrence", "asymptotic", "divide", "knapsack", "dynamic programming", "algorithm")
    )
    if is_hardware_scope and not is_algo_scope:
        algo_markers = ("master theorem", "c_crit", "log_b a", "overlapping subproblems", "bellman recurrence", "dp[i][w]", "0/1 knapsack")
        if any(m in body_low for m in algo_markers):
            errors.append(
                "Cross-subject contamination detected: algorithmic/recurrence content does not match the selected hardware/embedded scope."
            )

    if "greedy" in scope_low and not any(k in scope_low for k in ("0/1", "dynamic programming", "branch and bound")):
        if "dp[i][w]" in body_low or "bellman recurrence" in body_low:
            errors.append(
                "Cross-method contamination detected: Dynamic Programming recurrence found inside a Greedy-only scope."
            )

    return errors


def _check_technical_accuracy(content: VisualRevisionContent) -> Tuple[List[str], List[str]]:
    """Reusable technical accuracy checks for architecture/device claims, optional hardware
    features, numerical cycle/latency assertions, and register-level completeness.
    """
    errors: List[str] = []
    warnings: List[str] = []
    full_low = content.model_dump_json().lower()

    # 1. Impossible zero-cycle / zero-latency hardware interrupt claims
    if any(p in full_low for p in ("zero cycles", "0 cycles", "zero-cycle", "zero latency", "0 latency", "zero-latency")):
        if any(k in full_low for k in ("tail-chain", "tail chain", "interrupt", "nvic", "cortex-m", "exception")):
            errors.append(
                "Inaccurate interrupt timing claim: Cortex-M interrupt entry (~12 cycles) and tail-chaining (~6 cycles) are low-latency, never zero cycles or zero latency."
            )

    # 2. Optional hardware extension (MPU) falsely claimed mandatory / controlling privilege
    if any(p in full_low for p in ("mpu is built into every", "always includes an mpu", "privilege levels depend on the mpu")):
        errors.append(
            "Inaccurate ARMv7-M privilege/MPU claim: the MPU is optional, and Thread/Handler privilege is controlled by CONTROL.nPRIV."
        )

    # 3. Register-level GPIO completeness check (e.g. STM32 MODER/OTYPER specifying no pull-up/down without PUPDR)
    for page in content.pages:
        for block in page.blocks:
            if isinstance(block, WorkedExampleBlock):
                prob_low = (block.problem_statement or "").lower()
                steps_blob = " ".join(
                    f"{st.description} {st.expression or ''} {st.intermediate_result or ''}"
                    for st in block.steps
                ).lower()
                if ("no pull-up" in prob_low or "pull-down" in prob_low) and "moder" in steps_blob and "pupdr" not in steps_blob:
                    errors.append(
                        f"Incomplete GPIO register example '{block.id}': problem specifies pull-up/pull-down configuration, but PUPDR register is not configured."
                    )

    return errors, warnings


def validate_visual_revision_content(
    content: VisualRevisionContent,
    expected_scope_text: str | None = None,
) -> Tuple[str, Dict[str, Any]]:
    """Validates structured visual revision content deterministically."""
    errors: List[str] = []
    warnings: List[str] = []
    checks: Dict[str, bool] = {
        "schema_valid": True,
        "security_safe": True,
        "diagrams_valid": True,
        "decision_branches_valid": True,
        "tables_valid": True,
        "math_syntax_valid": True,
    }
    academic_checks: Dict[str, str] = {
        "truth_table": "not_applicable",
        "knapsack_dp_table": "not_applicable",
        "verified_primitive": "not_applicable",
    }

    seen_block_ids = set()
    page_titles = set()

    for top_str in (content.title, content.subtitle, content.learning_objective):
        if _has_unsafe_markup(top_str):
            checks["security_safe"] = False
            errors.append("Unsafe HTML/script markup detected in document header.")

    for page in content.pages:
        if page.page_title in page_titles:
            warnings.append(f"Duplicate page title '{page.page_title}'.")
        page_titles.add(page.page_title)
        if _has_unsafe_markup(page.page_title):
            checks["security_safe"] = False
            errors.append(f"Unsafe markup detected in page title '{page.page_title}'.")

        for block in page.blocks:
            if block.id in seen_block_ids:
                warnings.append(f"Duplicate block id '{block.id}'.")
            seen_block_ids.add(block.id)

            block_dump = block.model_dump_json()
            if _has_unsafe_markup(block_dump):
                checks["security_safe"] = False
                errors.append(f"Unsafe HTML/script markup detected in block '{block.id}'.")

            if isinstance(block, (ComparisonTableBlock, NumericalTableBlock)):
                col_count = len(block.headers)
                for r_idx, row in enumerate(block.rows):
                    if len(row) != col_count:
                        checks["tables_valid"] = False
                        errors.append(
                            f"Table '{block.id}' row {r_idx + 1} has {len(row)} cells, expected {col_count}."
                        )
                if isinstance(block, NumericalTableBlock):
                    tt_st, tt_errs = _verify_logic_truth_table(block)
                    if tt_st != "not_applicable":
                        academic_checks["truth_table"] = tt_st
                        errors.extend(tt_errs)
                    kp_st, kp_errs = _verify_knapsack_dp_table(block)
                    if kp_st != "not_applicable":
                        academic_checks["knapsack_dp_table"] = kp_st
                        errors.extend(kp_errs)

            elif isinstance(block, (FlowchartBlock, ConceptRelationshipBlock)):
                node_ids = [n.id for n in block.nodes]
                if len(node_ids) != len(set(node_ids)):
                    checks["diagrams_valid"] = False
                    errors.append(f"Diagram '{block.id}' contains duplicate node IDs.")
                node_set = set(node_ids)
                outgoing: Dict[str, int] = {nid: 0 for nid in node_ids}
                for edge in block.edges:
                    if edge.source not in node_set or edge.target not in node_set:
                        checks["diagrams_valid"] = False
                        errors.append(
                            f"Diagram '{block.id}' has edge '{edge.source} -> {edge.target}' referencing missing node."
                        )
                    else:
                        outgoing[edge.source] = outgoing.get(edge.source, 0) + 1

                if isinstance(block, FlowchartBlock):
                    for n in block.nodes:
                        if n.node_type == "decision" and outgoing.get(n.id, 0) < 2:
                            checks["decision_branches_valid"] = False
                            errors.append(
                                f"Flowchart '{block.id}' decision node '{n.id}' must have at least 2 outgoing branches (e.g. Yes/No)."
                            )

            elif isinstance(block, TreeDiagramBlock):
                node_ids = [n.id for n in block.nodes]
                if len(node_ids) != len(set(node_ids)):
                    checks["diagrams_valid"] = False
                    errors.append(f"Tree '{block.id}' contains duplicate node IDs.")
                node_set = set(node_ids)
                roots = [n for n in block.nodes if n.parent_id is None]
                if len(roots) != 1:
                    warnings.append(f"Tree '{block.id}' has {len(roots)} root nodes (expected 1).")
                for n in block.nodes:
                    if n.parent_id is not None and n.parent_id not in node_set:
                        checks["diagrams_valid"] = False
                        errors.append(f"Tree '{block.id}' node '{n.id}' references missing parent '{n.parent_id}'.")

            elif isinstance(block, MindMapBlock):
                branch_ids = [b.id for b in block.branches]
                if len(branch_ids) != len(set(branch_ids)):
                    checks["diagrams_valid"] = False
                    errors.append(f"Mind map '{block.id}' contains duplicate branch IDs.")

            elif isinstance(block, VerifiedDiagramBlock):
                if block.primitive_id not in TRUSTED_PRIMITIVES:
                    checks["diagrams_valid"] = False
                    academic_checks["verified_primitive"] = "failed"
                    errors.append(f"Unsupported verified diagram primitive '{block.primitive_id}'.")
                else:
                    academic_checks["verified_primitive"] = "passed"

            elif isinstance(block, FormulaBlock):
                if not _check_balanced_latex(block.expression):
                    checks["math_syntax_valid"] = False
                    errors.append(f"Formula '{block.id}' has unbalanced LaTeX braces.")
                if not block.variables:
                    warnings.append(f"Formula '{block.id}' has no variable definitions.")

            elif isinstance(block, WorkedExampleBlock):
                for s_idx, step in enumerate(block.steps):
                    if step.expression and not _check_balanced_latex(step.expression):
                        checks["math_syntax_valid"] = False
                        errors.append(
                            f"Worked example '{block.id}' step {s_idx + 1} has unbalanced LaTeX braces."
                        )

    if expected_scope_text:
        scope_errors = _check_scope_coherence(content, expected_scope_text)
        if scope_errors:
            checks["scope_coherent"] = False
            errors.extend(scope_errors)
        else:
            checks["scope_coherent"] = True

    tech_errors, tech_warnings = _check_technical_accuracy(content)
    if tech_errors:
        checks["technical_accuracy"] = False
        errors.extend(tech_errors)
    else:
        checks["technical_accuracy"] = True
    warnings.extend(tech_warnings)

    if errors:
        status = "invalid"
    elif warnings:
        status = "valid_with_warnings"
    else:
        status = "valid"

    has_deterministic_pass = any(v == "passed" for v in academic_checks.values())
    return status, {
        "status": status,
        "checks": checks,
        "deterministic_academic_checks": academic_checks,
        "semantic_review_status": "verified_deterministically" if (not errors and has_deterministic_pass) else "manual_review_pending",
        "errors": errors,
        "warnings": warnings,
        "manual_review_required": True,
        "note": "Schema, diagram, table, and supported deterministic academic checks passed; full factual review remains student/instructor responsibility.",
    }
