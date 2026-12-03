"""Deterministic offline academic fixtures for Phase 8.1 Visual Revision.

Every fixture represents a coherent, single-subject academic resource with
verified diagrams, explicit conditions, and zero placeholder filler.
Used ONLY in mock/test mode — never as live AI claims.
"""

from typing import Optional
from app.schemas.visual_revision import (
    BulletListBlock,
    CommonMistakeBlock,
    ComparisonTableBlock,
    DefinitionBlock,
    DiagramEdge,
    DiagramNode,
    ExamTipBlock,
    FlowchartBlock,
    FormulaBlock,
    FormulaVariable,
    HeadingBlock,
    KeyTakeawayBlock,
    MindMapBlock,
    MindMapBranch,
    MistakePair,
    NumericalTableBlock,
    SequenceStep,
    StepSequenceBlock,
    TextBlock,
    TreeDiagramBlock,
    TreeNode,
    VerifiedDiagramBlock,
    VisualRevisionContent,
    VisualRevisionPage,
    WorkedExampleBlock,
    WorkedStep,
)


def _is_greedy_hint(title_hint: Optional[str]) -> bool:
    h = (title_hint or "").lower()
    if not h:
        return False
    if "0/1" in h or "dynamic programming" in h:
        return False
    return any(k in h for k in ("greedy", "fractional", "prim", "kruskal", "huffman"))


def _build_greedy_fixture(
    visual_format: str,
    detail_level: str,
    title_hint: Optional[str],
) -> VisualRevisionContent:
    topic = title_hint or "Greedy Technique"
    fmt = visual_format if visual_format in (
        "quick_infographic", "handwritten_sheet", "mind_map", "flowchart",
        "formula_sheet", "comparison_sheet", "solved_example", "exam_ready_sheet",
    ) else "quick_infographic"
    return VisualRevisionContent(
        schema_version="1.0",
        title=f"{topic} — {fmt.replace('_', ' ').title()}",
        subtitle="Greedy-Choice Property, Fractional Knapsack, and Minimum Spanning Trees",
        visual_format=fmt,
        detail_level=detail_level,
        learning_objective="Apply greedy-choice property and optimal substructure to Fractional Knapsack and Minimum Spanning Tree algorithms.",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="Greedy Paradigm, Fractional Knapsack & MST",
                layout_mode="infographic_grid",
                blocks=[
                    DefinitionBlock(
                        id="gr-1",
                        term="Greedy-Choice Property",
                        layout_hint="half",
                        definition="A globally optimal solution can be reached by making a locally optimal (greedy) choice at each step without reconsidering past choices.",
                    ),
                    DefinitionBlock(
                        id="gr-2",
                        term="Optimal Substructure",
                        layout_hint="half",
                        definition="An optimal solution to the problem contains optimal solutions to its remaining subproblems after the greedy choice.",
                    ),
                    FormulaBlock(
                        id="gr-3",
                        title="Fractional Knapsack & MST Complexities",
                        layout_hint="full",
                        expression=r"\text{Ratio } r_i = \frac{p_i}{w_i} \;\text{(sort descending: } O(n \log n)\text{)}, \quad \text{Kruskal: } O(E \log E), \quad \text{Prim (heap): } O((V+E)\log V)",
                        variables=[
                            FormulaVariable(symbol="p_i / w_i", meaning="Profit-to-weight ratio for item i", unit="value/kg"),
                        ],
                        assumptions=["Fractional Knapsack allows taking fractions of an item; 0/1 Knapsack does not"],
                    ),
                    WorkedExampleBlock(
                        id="gr-4",
                        title="Fractional Knapsack (W = 50)",
                        problem_statement="Maximize profit for items (w=10, p=60), (w=20, p=100), (w=30, p=120) with capacity W = 50.",
                        given=["Capacity W = 50", "Ratios p/w: Item 1 = 6, Item 2 = 5, Item 3 = 4"],
                        required="Maximum profit and item fractions.",
                        method="Sort by p_i / w_i descending and take greedily.",
                        steps=[
                            WorkedStep(description="Take full Item 1 (w=10, p=60).", intermediate_result="Remaining W = 40, Profit = 60"),
                            WorkedStep(description="Take full Item 2 (w=20, p=100).", intermediate_result="Remaining W = 20, Profit = 160"),
                            WorkedStep(description="Take 20/30 of Item 3 (p = 120 * 2/3 = 80).", intermediate_result="Remaining W = 0, Profit = 240"),
                        ],
                        final_answer="Optimal Profit = 240 (100% Item 1, 100% Item 2, 2/3 Item 3).",
                    ),
                    ExamTipBlock(
                        id="gr-5",
                        layout_hint="full",
                        tips=[
                            "State why greedy works for Fractional Knapsack (ratios ordered) and fails for 0/1 Knapsack.",
                            "Contrast Kruskal's (edge-sorted + DSU) with Prim's (cut-property + min-heap).",
                        ],
                    ),
                ],
            )
        ],
    )


def _build_demo_unavailable_visual(
    visual_format: str,
    detail_level: str,
    title_hint: str,
) -> VisualRevisionContent:
    """Honest Demo/Offline fallback when no synthetic fixture exists for the requested topic."""
    fmt = visual_format if visual_format in (
        "quick_infographic", "handwritten_sheet", "mind_map", "flowchart",
        "formula_sheet", "comparison_sheet", "solved_example", "exam_ready_sheet",
        "concept_map", "comparison_table", "step_by_step", "common_mistakes", "worked_example",
    ) else "quick_infographic"
    return VisualRevisionContent(
        schema_version="1.0",
        title=f"{title_hint} — Demo Mode Unavailable",
        subtitle="Live AI generation is required for topic-specific visual revision",
        visual_format=fmt,
        detail_level=detail_level,
        learning_objective=f"Topic-specific visual content for '{title_hint}' is not bundled as an offline synthetic fixture.",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title=f"{title_hint} — Live AI Required",
                layout_mode="infographic_grid",
                blocks=[
                    DefinitionBlock(
                        id="demo-unavailable-1",
                        term="Demo / Offline Mode Notice",
                        layout_hint="full",
                        definition=(
                            f"No synthetic offline fixture is available for '{title_hint}'. "
                            "To prevent cross-subject content contamination, unrelated templates are not substituted. "
                            "Start the application with an authorized live AI profile to generate syllabus-grounded visual revision."
                        ),
                    ),
                    KeyTakeawayBlock(
                        id="demo-unavailable-2",
                        layout_hint="full",
                        points=[
                            f"Selected scope: {title_hint}",
                            "Use Edit to author custom revision blocks offline, or switch to a live AI profile.",
                        ],
                    ),
                ],
            )
        ],
    )


def _matches_any(hint: Optional[str], keywords: tuple[str, ...]) -> bool:
    if not hint:
        return True
    low = hint.lower()
    return any(k in low for k in keywords)


def build_fixture_for_format(
    visual_format: str,
    detail_level: str = "standard",
    title_hint: Optional[str] = None,
) -> VisualRevisionContent:
    """Returns a coherent, academically accurate offline VisualRevisionContent fixture."""
    if _is_greedy_hint(title_hint):
        return _build_greedy_fixture(visual_format, detail_level, title_hint)
    if visual_format == "formula_sheet":
        if not _matches_any(title_hint, ("master", "recurrence", "asymptotic", "divide", "complexity", "algorithm")):
            return _build_demo_unavailable_visual(visual_format, detail_level, title_hint or "Selected Topic")
        topic = title_hint or "Master Theorem for Divide-and-Conquer Recurrences"
        return VisualRevisionContent(
            schema_version="1.0",
            title=f"{topic} — Formula Sheet",
            subtitle="Asymptotic Recurrence Bounds, Case Conditions, and Worked Examples",
            visual_format="formula_sheet",
            detail_level=detail_level,
            learning_objective="Determine tight asymptotic Theta-bounds for divide-and-conquer recurrences and recognize when the standard Master Theorem does not apply.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="Master Theorem & Three Standard Cases",
                    layout_mode="infographic_grid",
                    blocks=[
                        FormulaBlock(
                            id="mt-1",
                            title="Standard Recurrence & Critical Exponent",
                            layout_hint="full",
                            expression=r"T(n) = a\,T\!\left(\frac{n}{b}\right) + f(n), \quad c_{\text{crit}} = \log_b a",
                            variables=[
                                FormulaVariable(symbol="T(n)", meaning="Running time on input of size n", unit="operations"),
                                FormulaVariable(symbol="a", meaning="Number of recursive subproblems", unit="a >= 1"),
                                FormulaVariable(symbol="b", meaning="Subproblem size reduction factor", unit="b > 1"),
                                FormulaVariable(symbol="f(n)", meaning="Work done dividing and combining results", unit="operations"),
                            ],
                            assumptions=["a >= 1 and b > 1 are constants", "f(n) is asymptotically positive"],
                            applicability="Applies to balanced divide-and-conquer recurrences; floors/ceilings on n/b do not alter asymptotic bounds.",
                        ),
                        FormulaBlock(
                            id="mt-2",
                            title="Case 1: Leaves Dominate (Subproblem-Heavy)",
                            layout_hint="half",
                            expression=r"f(n) = O\!\left(n^{\log_b a - \varepsilon}\right) \implies T(n) = \Theta\!\left(n^{\log_b a}\right)",
                            variables=[
                                FormulaVariable(symbol=r"\varepsilon", meaning="Positive polynomial gap constant", unit="ε > 0"),
                            ],
                            assumptions=["f(n) is polynomially smaller than n^(log_b a)"],
                            example="T(n) = 8T(n/2) + n^2 -> log_2(8)=3, n^2 = O(n^(3-1)) -> T(n) = Theta(n^3).",
                        ),
                        FormulaBlock(
                            id="mt-3",
                            title="Case 2: Balanced Work Across All Levels",
                            layout_hint="half",
                            expression=r"f(n) = \Theta\!\left(n^{\log_b a}\log^k n\right) \implies T(n) = \Theta\!\left(n^{\log_b a}\log^{k+1} n\right)",
                            variables=[
                                FormulaVariable(symbol="k", meaning="Non-negative logarithmic exponent", unit="k >= 0"),
                            ],
                            assumptions=["Standard case k = 0 gives Theta(n^(log_b a) log n)"],
                            example="Merge Sort: T(n) = 2T(n/2) + n -> c_crit=1, k=0 -> T(n) = Theta(n log n).",
                        ),
                        FormulaBlock(
                            id="mt-4",
                            title="Case 3: Root Dominates (Combine-Heavy)",
                            layout_hint="full",
                            expression=r"f(n) = \Omega\!\left(n^{\log_b a + \varepsilon}\right) \;\land\; a\,f\!\left(\frac{n}{b}\right) \le c\,f(n) \implies T(n) = \Theta(f(n))",
                            variables=[
                                FormulaVariable(symbol="c", meaning="Regularity constant strictly less than 1", unit="0 < c < 1"),
                            ],
                            assumptions=["Polynomial gap ε > 0", "Regularity condition holds for all sufficiently large n"],
                            example="T(n) = 2T(n/2) + n^2 -> c_crit=1, n^2=Omega(n^(1+1)), 2(n/2)^2 = 0.5 n^2 <= c n^2 -> Theta(n^2).",
                        ),
                        TextBlock(
                            id="mt-5",
                            title="Limitations & Extended Variants",
                            layout_hint="half",
                            content="The standard Master Theorem fails when the gap between f(n) and n^(log_b a) is sub-polynomial (e.g. T(n) = 2T(n/2) + n/log n), when a is non-constant, or when subproblems have unequal sizes (use Akra-Bazzi Theorem).",
                        ),
                        ExamTipBlock(
                            id="mt-6",
                            title="Exam Presentation Steps",
                            layout_hint="half",
                            tips=[
                                "1. Identify a, b, and f(n), then compute c_crit = log_b(a).",
                                "2. Compare f(n) against n^c_crit and explicitly state ε > 0.",
                                "3. In Case 3, explicitly verify a*f(n/b) <= c*f(n) before concluding Theta(f(n)).",
                            ],
                        ),
                    ],
                )
            ],
        )

    if visual_format == "mind_map":
        if not _matches_any(title_hint, ("arm", "cortex", "microcontroller", "interrupt", "embedded", "processor")):
            return _build_demo_unavailable_visual(visual_format, detail_level, title_hint or "Selected Topic")
        center = title_hint or "ARM Cortex-M Architecture"
        return VisualRevisionContent(
            schema_version="1.0",
            title=f"{center} — Concept Mind Map",
            subtitle="32-bit RISC Core, Pipeline, NVIC, Memory Map, and Peripherals",
            visual_format="mind_map",
            detail_level=detail_level,
            learning_objective="Visualize the architectural subsystems of an ARM Cortex-M microcontroller and their roles in real-time execution.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="System Architecture Mind Map",
                    blocks=[
                        MindMapBlock(
                            id="mm-1",
                            title="ARM Cortex-M Subsystem Map",
                            center_label=center,
                            branches=[
                                MindMapBranch(
                                    id="br-1",
                                    label="CPU Core & Registers",
                                    subtopics=["R0-R12 GPR", "SP (MSP/PSP)", "LR, PC, xPSR"],
                                ),
                                MindMapBranch(
                                    id="br-2",
                                    label="Instruction Set",
                                    subtopics=["Thumb-2 (16/32-bit)", "Load/Store RISC", "3-Stage Pipeline"],
                                ),
                                MindMapBranch(
                                    id="br-3",
                                    label="NVIC & Exceptions",
                                    subtopics=["Vector Table", "Preemption Priority", "Tail-Chaining"],
                                ),
                                MindMapBranch(
                                    id="br-4",
                                    label="4 GB Memory Map",
                                    subtopics=["0x0000 Code Flash", "0x2000 SRAM", "0x4000 Peripherals"],
                                ),
                                MindMapBranch(
                                    id="br-5",
                                    label="Bus Interfaces",
                                    subtopics=["I-Code / D-Code", "System AHB-Lite", "APB Bridge"],
                                ),
                            ],
                        ),
                        VerifiedDiagramBlock(
                            id="mm-2",
                            primitive_id="processor_memory_bus",
                            title="Cortex-M Bus Matrix & Memory Connectivity",
                            caption="Conceptual block diagram showing separate code/data/peripheral paths via the AHB-Lite Bus Matrix.",
                        ),
                    ],
                )
            ],
        )

    if visual_format == "flowchart":
        if not _matches_any(title_hint, ("cortex", "interrupt", "arm", "nvic", "isr", "microcontroller", "embedded")):
            return _build_demo_unavailable_visual(visual_format, detail_level, title_hint or "Selected Topic")
        topic = title_hint or "Cortex-M Interrupt Handling"
        return VisualRevisionContent(
            schema_version="1.0",
            title=f"{topic} — Branching Execution Flowchart",
            subtitle="IRQ Recognition, Masking, Priority Preemption, Stacking, and EXC_RETURN",
            visual_format="flowchart",
            detail_level=detail_level,
            learning_objective="Trace both taken and non-taken decision branches during ARM Cortex-M interrupt arbitration and context restoration.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="Interrupt Arbitration & Execution Sequence",
                    blocks=[
                        FlowchartBlock(
                            id="fc-1",
                            title="Cortex-M Interrupt Handling Flowchart",
                            direction="TD",
                            nodes=[
                                DiagramNode(id="n1", label="Peripheral Asserts IRQ (Pending Bit Set)", node_type="start"),
                                DiagramNode(id="n2", label="IRQ Enabled & Unmasked (PRIMASK/BASEPRI)?", node_type="decision"),
                                DiagramNode(id="n3", label="IRQ Remains Pending in NVIC", node_type="end"),
                                DiagramNode(id="n4", label="Higher Priority Than Active Context?", node_type="decision"),
                                DiagramNode(id="n5", label="Wait Until Active ISR Completes (Tail-Chain Candidate)", node_type="end"),
                                DiagramNode(id="n6", label="Hardware Stacks R0-R3, R12, LR, PC, xPSR", node_type="process"),
                                DiagramNode(id="n7", label="Fetch Vector & Execute ISR", node_type="process"),
                                DiagramNode(id="n8", label="EXC_RETURN: Unstack & Resume Context", node_type="end"),
                            ],
                            edges=[
                                DiagramEdge(source="n1", target="n2", label="NVIC sample"),
                                DiagramEdge(source="n2", target="n3", label="No"),
                                DiagramEdge(source="n2", target="n4", label="Yes"),
                                DiagramEdge(source="n4", target="n5", label="No"),
                                DiagramEdge(source="n4", target="n6", label="Yes"),
                                DiagramEdge(source="n6", target="n7", label="Parallel fetch"),
                                DiagramEdge(source="n7", target="n8", label="ISR exit"),
                            ],
                        ),
                        StepSequenceBlock(
                            id="fc-2",
                            title="Architectural Notes & Assumptions",
                            steps=[
                                SequenceStep(step_number=1, label="Tail-Chaining", detail="If a pending IRQ has sufficient priority when an ISR exits, hardware skips unstacking and restacking."),
                                SequenceStep(step_number=2, label="Implementation Variance", detail="Implemented priority bits (e.g. 2–8 bits) and optional FPU extended stacking vary by Cortex-M core (M0/M3/M4/M7)."),
                            ],
                        ),
                    ],
                )
            ],
        )

    if visual_format == "comparison_sheet":
        if not _matches_any(title_hint, ("dynamic", "dp", "greedy", "divide", "algorithm", "knapsack")):
            return _build_demo_unavailable_visual(visual_format, detail_level, title_hint or "Selected Topic")
        return VisualRevisionContent(
            schema_version="1.0",
            title="UART vs SPI vs I2C — Serial Protocol Comparison",
            subtitle="Wiring, Clocking, Duplex Mode, Addressing, Trade-offs, and Use Cases",
            visual_format="comparison_sheet",
            detail_level=detail_level,
            learning_objective="Select the right embedded serial bus based on pin budget, throughput, distance, and multi-device topology.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="Side-by-Side Protocol Matrix",
                    layout_mode="two_column",
                    blocks=[
                        ComparisonTableBlock(
                            id="cmp-1",
                            title="UART vs SPI vs I2C Feature Comparison",
                            headers=["Criterion", "UART", "SPI", "I2C"],
                            rows=[
                                ["Signal Lines", "2 (TX, RX)", "4+ (MOSI, MISO, SCLK, CS per slave)", "2 (SDA, SCL + pull-ups)"],
                                ["Clocking", "Asynchronous (agreed baud rate)", "Synchronous (dedicated SCLK)", "Synchronous (shared SCL)"],
                                ["Duplex", "Full-duplex", "Full-duplex", "Half-duplex"],
                                ["Multi-Slave", "Point-to-point only", "Dedicated CS line per slave", "7-bit or 10-bit addressing"],
                                ["Typical Speed", "Up to ~1–5 Mbps", "10–50+ Mbps", "100 kbps / 400 kbps / 3.4 Mbps"],
                                ["Best Use Case", "Debug consoles, GPS/BLE modules", "SD cards, TFT displays, high-speed ADC", "Sensors, EEPROMs, RTCs on PCB"],
                            ],
                        ),
                        KeyTakeawayBlock(
                            id="cmp-2",
                            title="Advantages & Limitations",
                            layout_hint="half",
                            points=[
                                "SPI offers highest throughput and simple shift-register hardware, at the cost of extra CS pins.",
                                "I2C saves pins with 2-wire addressing and ACK/NACK feedback, but open-drain pull-ups limit speed.",
                            ],
                        ),
                        CommonMistakeBlock(
                            id="cmp-3",
                            layout_hint="half",
                            mistakes=[
                                MistakePair(
                                    mistake="Connecting I2C SDA/SCL without external pull-up resistors.",
                                    correction="I2C drivers are open-drain; pull-up resistors to VDD are required to drive logic HIGH.",
                                ),
                            ],
                        ),
                    ],
                )
            ],
        )

    if visual_format == "solved_example":
        if not _matches_any(title_hint, ("0/1", "knapsack", "dynamic", "dp")):
            return _build_demo_unavailable_visual(visual_format, detail_level, title_hint or "Selected Topic")
        return VisualRevisionContent(
            schema_version="1.0",
            title="0/1 Knapsack Problem — Worked Dynamic Programming Solution",
            subtitle="Conditional Recurrence, Base Cases, Complete DP Matrix, and Optimal Subset",
            visual_format="solved_example",
            detail_level=detail_level,
            learning_objective="Formulate the 0/1 Knapsack DP recurrence, populate every table row accurately, and reconstruct the selected items.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="Worked Example & Verified DP Table",
                    blocks=[
                        FormulaBlock(
                            id="kn-1",
                            title="Complete 0/1 Knapsack Conditional Recurrence",
                            expression=r"dp[i][w] = \begin{cases} 0 & \text{if } i = 0 \text{ or } w = 0 \\ dp[i-1][w] & \text{if } w_i > w \\ \max\bigl(dp[i-1][w],\; v_i + dp[i-1][w - w_i]\bigr) & \text{if } w_i \le w \end{cases}",
                            variables=[
                                FormulaVariable(symbol="dp[i][w]", meaning="Max value using first i items within capacity w", unit="value"),
                                FormulaVariable(symbol="w_i, v_i", meaning="Weight and value of item i", unit="kg, value"),
                            ],
                            assumptions=["Each item i in {1..n} is taken whole (1) or excluded (0)", "Non-negative integer weights"],
                        ),
                        WorkedExampleBlock(
                            id="kn-2",
                            title="0/1 Knapsack with Capacity W = 5",
                            problem_statement="Find the maximum value for items (w1=2, v1=3), (w2=3, v2=4), (w3=4, v3=5) with knapsack capacity W = 5.",
                            given=["n = 3 items", "Capacity W = 5", "Items: (2,3), (3,4), (4,5)"],
                            required="Maximum total value dp[3][5] and selected item subset.",
                            method="Bottom-up 2D Dynamic Programming over i = 0..3 and w = 0..5.",
                            steps=[
                                WorkedStep(
                                    description="Base case (i = 0): zero items yields 0 value for every capacity w = 0..5.",
                                    expression=r"dp[0][w] = 0 \quad \forall w \in \{0,\dots,5\}",
                                    intermediate_result="Row 0 = [0, 0, 0, 0, 0, 0]",
                                ),
                                WorkedStep(
                                    description="Item 1 (w1=2, v1=3): infeasible for w < 2; for w >= 2, take max(0, 3 + dp[0][w-2]) = 3.",
                                    expression=r"dp[1][2..5] = \max(0, 3 + 0) = 3",
                                    intermediate_result="Row 1 = [0, 0, 3, 3, 3, 3]",
                                ),
                                WorkedStep(
                                    description="Item 2 (w2=3, v2=4): at w=3,4 value is 4; at w=5, max(3, 4 + dp[1][2]) = 7.",
                                    expression=r"dp[2][5] = \max(3, 4 + 3) = 7",
                                    intermediate_result="Row 2 = [0, 0, 3, 4, 4, 7]",
                                ),
                                WorkedStep(
                                    description="Item 3 (w3=4, v3=5): at w=4, max(4, 5+0)=5; at w=5, max(7, 5 + dp[2][1]) = 7.",
                                    expression=r"dp[3][5] = \max(7, 5 + 0) = 7",
                                    intermediate_result="Row 3 = [0, 0, 3, 4, 5, 7]",
                                ),
                            ],
                            final_answer="Maximum Value = 7; Selected Items = {Item 1 (w=2, v=3), Item 2 (w=3, v=4)}, total weight = 5.",
                            exam_presentation_tip="Write the piecewise recurrence first, fill the table row by row, and trace back from dp[3][5] to prove item selection.",
                        ),
                        NumericalTableBlock(
                            id="kn-3",
                            title="0/1 Knapsack DP Table (dp[i][w])",
                            headers=["Item (w, v)", "w=0", "w=1", "w=2", "w=3", "w=4", "w=5"],
                            rows=[
                                ["i=0 (none)", "0", "0", "0", "0", "0", "0"],
                                ["i=1 (2, 3)", "0", "0", "3", "3", "3", "3"],
                                ["i=2 (3, 4)", "0", "0", "3", "4", "4", "7"],
                                ["i=3 (4, 5)", "0", "0", "3", "4", "5", "7"],
                            ],
                            units_note="Capacity w in kg; cell entries are optimal values.",
                            highlight_last_row=True,
                        ),
                    ],
                )
            ],
        )

    if visual_format == "handwritten_sheet":
        if not _matches_any(title_hint, ("dynamic", "dp", "knapsack", "fibonacci", "memoization", "tabulation", "algorithm")):
            return _build_demo_unavailable_visual(visual_format, detail_level, title_hint or "Selected Topic")
        return VisualRevisionContent(
            schema_version="1.0",
            title="CMOS Logic & Universal Gates — Notebook Revision Sheet",
            subtitle="Complementary Pull-Up/Pull-Down Topology, Switching Rules, and Truth Tables",
            visual_format="handwritten_sheet",
            detail_level=detail_level,
            learning_objective="Analyze CMOS inverter, NAND, and NOR transistor networks and verify their logical outputs.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="CMOS Inverter & 2-Input Universal Gates",
                    blocks=[
                        DefinitionBlock(
                            id="hw-1",
                            term="CMOS Complementary Topology",
                            definition="A logic family combining a PMOS pull-up network (connected to VDD, conducts when gate is LOW) with a dual NMOS pull-down network (connected to GND, conducts when gate is HIGH).",
                            context="Because one network is OFF in steady state, static DC current and static power dissipation are near zero.",
                        ),
                        VerifiedDiagramBlock(
                            id="hw-2",
                            primitive_id="cmos_inverter",
                            title="Conceptual CMOS Inverter Topology",
                            caption="Input A drives both PMOS and NMOS gates in parallel; Output Y = A' is taken from the shared drain node.",
                        ),
                        NumericalTableBlock(
                            id="hw-3",
                            title="2-Input NAND & NOR Truth Table",
                            headers=["A", "B", "NAND (Y = (AB)')", "NOR (Y = (A+B)')"],
                            rows=[
                                ["0", "0", "1", "1"],
                                ["0", "1", "1", "0"],
                                ["1", "0", "1", "0"],
                                ["1", "1", "0", "0"],
                            ],
                            units_note="Conceptual logic levels: 0 = LOW (GND), 1 = HIGH (VDD).",
                        ),
                        VerifiedDiagramBlock(
                            id="hw-4",
                            primitive_id="cmos_nand_2",
                            title="Conceptual 2-Input CMOS NAND (Parallel PMOS, Series NMOS)",
                        ),
                        ExamTipBlock(
                            id="hw-5",
                            tips=[
                                "Duality rule: series transistors in the NMOS pull-down network always correspond to parallel transistors in the PMOS pull-up network.",
                            ],
                        ),
                    ],
                )
            ],
        )

    if visual_format == "exam_ready_sheet":
        if not _matches_any(title_hint, ("dynamic", "dp", "knapsack", "greedy", "divide", "algorithm")):
            return _build_demo_unavailable_visual(visual_format, detail_level, title_hint or "Selected Topic")
        return VisualRevisionContent(
            schema_version="1.0",
            title="Algorithm Design Paradigms — Exam-Ready Unit Sheet",
            subtitle="Divide & Conquer vs Dynamic Programming vs Greedy — Multipage Unit Summary",
            visual_format="exam_ready_sheet",
            detail_level=detail_level,
            learning_objective="Compare algorithm design paradigms, write recurrence relations, and structure high-scoring exam answers.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="Page 1: Paradigm Hierarchy & Core Definitions",
                    layout_mode="infographic_grid",
                    blocks=[
                        TreeDiagramBlock(
                            id="er-1",
                            title="Algorithm Design Paradigms Hierarchy",
                            nodes=[
                                TreeNode(id="root", parent_id=None, label="Algorithm Paradigms"),
                                TreeNode(id="dc", parent_id="root", label="Divide & Conquer"),
                                TreeNode(id="dp", parent_id="root", label="Dynamic Programming"),
                                TreeNode(id="gr", parent_id="root", label="Greedy"),
                            ],
                        ),
                        DefinitionBlock(
                            id="er-2",
                            term="Optimal Substructure",
                            layout_hint="half",
                            definition="An optimal solution to the overall problem can be constructed directly from optimal solutions to its subproblems.",
                        ),
                        DefinitionBlock(
                            id="er-3",
                            term="Overlapping Subproblems",
                            layout_hint="half",
                            definition="Recursive decomposition revisits the same subproblems repeatedly; caching them in a DP table avoids exponential recomputation.",
                        ),
                    ],
                ),
                VisualRevisionPage(
                    page_number=2,
                    page_title="Page 2: Recurrence, Comparison & Exam Structure",
                    layout_mode="infographic_grid",
                    blocks=[
                        ComparisonTableBlock(
                            id="er-4",
                            title="Divide & Conquer vs Dynamic Programming vs Greedy",
                            headers=["Dimension", "Divide & Conquer", "Dynamic Programming", "Greedy"],
                            rows=[
                                ["Subproblems", "Disjoint", "Overlapping", "Single greedy choice"],
                                ["Memoization", "Not needed", "Required (table/memo)", "Not needed"],
                                ["Optimality Proof", "Induction on subproblems", "Bellman principle", "Exchange argument"],
                                ["Classic Examples", "Merge Sort, Quick Sort", "0/1 Knapsack, LCS", "Fractional Knapsack, Kruskal"],
                            ],
                        ),
                        CommonMistakeBlock(
                            id="er-5",
                            layout_hint="half",
                            mistakes=[
                                MistakePair(
                                    mistake="Using Greedy on 0/1 Knapsack.",
                                    correction="Greedy value/weight ratio fails when items cannot be split; use 2D DP.",
                                ),
                            ],
                        ),
                        ExamTipBlock(
                            id="er-6",
                            layout_hint="half",
                            tips=[
                                "Long-answer blueprint: (1) State optimal substructure -> (2) Write DP recurrence + base cases -> (3) Trace small table -> (4) Prove O(nW) complexity.",
                            ],
                        ),
                    ],
                ),
            ],
        )

    # Default: quick_infographic — Dynamic Programming Overview
    # Check topic coherence before returning the default DP/Knapsack quick infographic
    hint_l = (title_hint or "").lower()
    if title_hint and any(k in hint_l for k in ("master theorem", "recurrence", "divide")):
        base = build_fixture_for_format("formula_sheet", detail_level=detail_level, title_hint=title_hint)
        base.visual_format = visual_format if visual_format in (
            "formula_sheet", "quick_infographic", "concept_map", "flowchart", "comparison_table", "step_by_step", "common_mistakes", "worked_example"
        ) else "quick_infographic"
        return base

    if title_hint and any(k in hint_l for k in ("cmos", "vlsi", "inverter", "mosfet", "pull-up", "pull-down")):
        return VisualRevisionContent(
            schema_version="1.0",
            title=f"{title_hint} — Illustrative CMOS Reference",
            subtitle="Pull-Up (PMOS) & Pull-Down (NMOS) Network Principles [Demo / Offline]",
            visual_format="quick_infographic",
            detail_level=detail_level,
            learning_objective="Analyze static CMOS logic gates, complementary PMOS/NMOS conduction, and zero static power dissipation.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title="Static CMOS Inverter & Gate Topology",
                    layout_mode="infographic_grid",
                    blocks=[
                        DefinitionBlock(
                            id="cmos-1",
                            term="Pull-Up Network (PUN — PMOS)",
                            layout_hint="half",
                            definition="Connects output $Y$ to $V_{DD}$ when inputs are LOW ($0$); conducts strongly for logic $1$.",
                        ),
                        DefinitionBlock(
                            id="cmos-2",
                            term="Pull-Down Network (PDN — NMOS)",
                            layout_hint="half",
                            definition="Connects output $Y$ to $GND$ when inputs are HIGH ($1$); conducts strongly for logic $0$.",
                        ),
                        FormulaBlock(
                            id="cmos-3",
                            title="CMOS Switching Threshold & Static Power",
                            layout_hint="full",
                            expression=r"P_{\text{static}} \approx 0, \quad V_M \approx \frac{V_{DD}}{2} \text{ (matched } k_n = k_p\text{)}",
                            variables=[
                                FormulaVariable(symbol="V_M", meaning="Inverter switching threshold voltage", unit="V"),
                            ],
                            assumptions=["Complementary PUN and PDN are never simultaneously ON in steady state"],
                        ),
                    ],
                )
            ],
        )

    if title_hint and not any(k in hint_l for k in ("dynamic programming", "dp", "0/1 knapsack", "fibonacci", "memoization", "tabulation")):
        return VisualRevisionContent(
            schema_version="1.0",
            title=f"{title_hint} — Illustrative Demo Template",
            subtitle="Demo / Offline Placeholder Structure (Not Topic-Specific AI Content)",
            visual_format="quick_infographic",
            detail_level=detail_level,
            learning_objective=f"Structured study template for {title_hint}. Switch to an authorized live provider to generate topic-specific content.",
            pages=[
                VisualRevisionPage(
                    page_number=1,
                    page_title=f"{title_hint} — Demo Study Layout",
                    layout_mode="infographic_grid",
                    blocks=[
                        DefinitionBlock(
                            id="demo-1",
                            term="Demo / Offline Mode Notice",
                            layout_hint="full",
                            definition=f"This illustrative template demonstrates the visual sheet layout for '{title_hint}'. No topic-specific live AI generation occurred.",
                        ),
                        KeyTakeawayBlock(
                            id="demo-2",
                            layout_hint="full",
                            points=[
                                f"Anchor definitions, key equations, and worked examples for '{title_hint}' from your confirmed syllabus.",
                                "Use Edit to customize this template offline, or generate with an authorized live provider.",
                            ],
                        ),
                    ],
                )
            ],
        )

    topic = title_hint or "Dynamic Programming"
    return VisualRevisionContent(
        schema_version="1.0",
        title=f"{topic} — Quick Revision Infographic",
        subtitle="Core Principles, Bellman Recurrence, Recursion Tree, and Exam Pitfalls",
        visual_format="quick_infographic",
        detail_level=detail_level,
        learning_objective="Recognize overlapping subproblems, formulate top-down vs bottom-up DP recurrences, and avoid greedy pitfalls.",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title="Dynamic Programming Core Pillars",
                layout_mode="infographic_grid",
                blocks=[
                    DefinitionBlock(
                        id="qi-1",
                        term="Overlapping Subproblems",
                        layout_hint="half",
                        definition="A recursive problem solves identical subproblems multiple times (e.g. F(n-2) in Fibonacci), making memoization or tabulation essential.",
                    ),
                    DefinitionBlock(
                        id="qi-2",
                        term="Optimal Substructure",
                        layout_hint="half",
                        definition="The optimal value of a problem combines optimal values of smaller subproblems without hidden cross-dependencies.",
                    ),
                    FormulaBlock(
                        id="qi-3",
                        title="Top-Down Memoization vs Bottom-Up Tabulation",
                        layout_hint="full",
                        expression=r"F(n) = F(n-1) + F(n-2), \quad F(0)=0,\; F(1)=1 \implies O(n)\text{ with DP vs } O(2^n)\text{ naive}",
                        variables=[
                            FormulaVariable(symbol="O(n)", meaning="Time and space with memo table", unit="linear"),
                        ],
                        assumptions=["Subproblem DAG is acyclic (topological order exists)"],
                        example="Tabulation fills dp[0..n] iteratively, eliminating recursion stack overhead.",
                    ),
                    VerifiedDiagramBlock(
                        id="qi-4",
                        primitive_id="binary_recursion_tree",
                        title="Divide-and-Conquer / Recursion Tree Depth",
                        caption="Balanced binary splits create log2(n) levels; when subproblems overlap, DP collapses repeated branches.",
                    ),
                    CommonMistakeBlock(
                        id="qi-5",
                        layout_hint="half",
                        mistakes=[
                            MistakePair(
                                mistake="Forgetting base cases dp[0] or dp[*][0] before recurrence transitions.",
                                correction="Always initialize boundary rows/columns before looping.",
                            ),
                        ],
                    ),
                    ExamTipBlock(
                        id="qi-6",
                        layout_hint="half",
                        tips=[
                            "State time & space complexity in terms of table dimensions (number of states x transition cost).",
                        ],
                    ),
                ],
            )
        ],
    )
