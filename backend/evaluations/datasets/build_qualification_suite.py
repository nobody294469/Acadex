import json
import hashlib
from pathlib import Path
from evaluations.types import BenchmarkCase, BenchmarkCaseType, GroundTruth, EducationalTaskCategory

cases = [
    # 1. Detailed Engineering Explanation
    BenchmarkCase(
        case_id="QUAL-DET-001",
        subject="Operating Systems",
        topic="Virtual Memory & Paging",
        task_category=EducationalTaskCategory.DETAILED_EXPLANATION,
        case_type=BenchmarkCaseType.STANDARD,
        difficulty="hard",
        system_prompt="Provide a rigorous, step-by-step technical explanation of Virtual Memory paging architecture.",
        user_prompt="Provide a detailed technical explanation of Virtual Memory paging architecture: address translation from virtual page number to physical frame, page tables, TLB hits/misses, and the exact step-by-step mechanism of a page fault.",
        ground_truth=GroundTruth(
            required_keywords=["virtual address", "physical frame", "page table", "tlb", "page fault", "mmu"],
            acceptable_alternatives=["Translation Lookaside Buffer", "Memory Management Unit"],
            manual_review_status="pending_manual_review"
        ),
        description="Detailed explanation of Virtual Memory paging and page fault handling."
    ),

    # 2. Exam-Ready 5-Mark Answer
    BenchmarkCase(
        case_id="QUAL-EXAM-002",
        subject="Database Management Systems",
        topic="ACID Properties & Transactions",
        task_category=EducationalTaskCategory.DETAILED_EXPLANATION,
        case_type=BenchmarkCaseType.STANDARD,
        difficulty="medium",
        system_prompt="Write a structured, exam-ready 5-mark university answer explaining ACID properties with concrete transaction examples.",
        user_prompt="Write an exam-ready 5-mark university answer explaining ACID properties with concrete banking transaction scenarios (debit/credit) and state how each property prevents anomalous states (dirty reads, lost updates, inconsistent states).",
        ground_truth=GroundTruth(
            required_keywords=["atomicity", "consistency", "isolation", "durability", "transaction", "rollback", "commit"],
            acceptable_alternatives=["ACID model in DBMS", "bank transfer debit credit example"],
            manual_review_status="pending_manual_review"
        ),
        description="Exam-ready 5-mark answer on ACID transaction properties."
    ),

    # 3. Multi-Step Mathematical Derivation
    BenchmarkCase(
        case_id="QUAL-DERIV-003",
        subject="Engineering Mathematics",
        topic="Ordinary Differential Equations",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        difficulty="medium",
        system_prompt="Solve the initial value differential equation step by step with complete algebraic derivations.",
        user_prompt="Solve the initial value problem y'' - 4y' + 4y = 0 with y(0) = 1 and y'(0) = 4. Show complete step-by-step derivation: characteristic equation, roots, general solution, and evaluation of constants C1 and C2. What is the value of C2?",
        ground_truth=GroundTruth(
            numerical_value=2.0,
            numerical_tolerance=0.01,
            required_keywords=["characteristic equation", "repeated root", "c_1", "c_2"],
            intermediate_reasoning_steps=[
                "r^2 - 4r + 4 = 0",
                "(r - 2)^2 = 0",
                "c_1 = 1",
                "c_2 = 2",
                "(1 + 2x)e^{2x}"
            ],
            acceptable_alternatives=["C2 = 2", "c_2 = 2.0", "y(x) = (1 + 2x)e^(2x)"],
            manual_review_status="verified_deterministic"
        ),
        description="Multi-step derivation of 2nd order ODE with repeated roots and IVP constants."
    ),

    # 4. Algorithmic Problem with Complete Solution Steps
    BenchmarkCase(
        case_id="QUAL-ALGO-004",
        subject="Design and Analysis of Algorithms",
        topic="Bellman-Ford Algorithm",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        difficulty="hard",
        system_prompt="Trace the Bellman-Ford algorithm step by step, showing distance updates for every edge relaxation pass.",
        user_prompt="Trace Bellman-Ford single-source shortest path algorithm from source vertex S on the directed graph with vertices {S, A, B} and edges: (S, A, 4), (S, B, 5), (B, A, -3). Execute relaxation step-by-step for pass 1 and pass 2, and determine the final shortest distance dist[A].",
        ground_truth=GroundTruth(
            numerical_value=2.0,
            numerical_tolerance=0.01,
            required_keywords=["relaxation", "dist[s] = 0", "pass 1", "pass 2"],
            intermediate_reasoning_steps=[
                "dist[s] = 0",
                "dist[a] = 4",
                "dist[b] = 5",
                "dist[a] = 2"
            ],
            acceptable_alternatives=["dist[A] = 2", "shortest distance to A is 2"],
            manual_review_status="verified_deterministic"
        ),
        description="Bellman-Ford relaxation tracing with negative-weight edge."
    ),

    # 5. CMOS Circuit Reasoning (v2: explicit reference inverter sizing & assumptions)
    BenchmarkCase(
        case_id="QUAL-CMOS-005",
        version=2,
        subject="Digital Electronics",
        topic="CMOS Logic Gate Sizing",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        difficulty="medium",
        system_prompt="Analyze CMOS pull-up and pull-down network sizing based on carrier mobility ratios and unit inverter reference.",
        user_prompt="Assume a reference unit CMOS inverter has (W/L)_N = 1 and (W/L)_P = 2 (with mu_n = 2 * mu_p) for symmetric rise and fall resistance. Design a 2-input CMOS NOR gate (Y = ~(A + B)). Explain the Pull-Up Network (PUN) and Pull-Down Network (PDN) topology, and calculate the required PMOS sizing (W/L)_P so worst-case rise resistance matches the unit inverter. State Final Answer = <value>.",
        ground_truth=GroundTruth(
            numerical_value=4.0,
            numerical_tolerance=0.01,
            required_keywords=["pull-up", "pull-down", "series", "parallel", "mobility"],
            required_assumptions=[
                "Reference unit inverter has (W/L)_N = 1 and (W/L)_P = 2",
                "mu_n = 2 * mu_p",
                "Worst-case pull-up path has 2 PMOS transistors in series"
            ],
            intermediate_reasoning_steps=[
                "pmos in series",
                "nmos in parallel",
                "mobility ratio is 2",
                "sizing ratio is 4"
            ],
            acceptable_alternatives=["(W/L)_P = 4", "PMOS width = 4"],
            manual_review_status="verified_deterministic"
        ),
        description="CMOS NOR gate topology and PMOS series sizing derivation (v2 explicit reference)."
    ),

    # 6. Embedded System Architecture and Interrupts (v2: explicit architectural assumptions)
    BenchmarkCase(
        case_id="QUAL-EMB-006",
        version=2,
        subject="Embedded Systems",
        topic="Interrupt Latency and Priority Inversion",
        task_category=EducationalTaskCategory.DETAILED_EXPLANATION,
        case_type=BenchmarkCaseType.STANDARD,
        difficulty="hard",
        system_prompt="Provide a rigorous explanation of ARM Cortex-M interrupt processing and RTOS priority protocols.",
        user_prompt="In an ARM Cortex-M micro-controller RTOS environment (assuming zero-wait-state memory and standard NVIC), define Interrupt Latency and explain the complete hardware/software sequence from peripheral IRQ trigger to execution of the first instruction in the ISR (including 8-register hardware stack frame push and tail-chaining). Contrast Priority Inversion with Priority Ceiling Protocol.",
        ground_truth=GroundTruth(
            required_keywords=["interrupt latency", "isr", "tail-chaining", "stack frame", "priority inversion", "priority ceiling", "context switch"],
            required_assumptions=[
                "Zero-wait-state memory access",
                "Hardware stacking of 8-register frame (xPSR, PC, LR, R12, R3-R0)",
                "NVIC vector fetch and tail-chaining"
            ],
            acceptable_alternatives=["NVIC vector table", "priority inheritance"],
            manual_review_status="pending_manual_review"
        ),
        description="ARM Cortex-M interrupt latency, stack pushing, and Priority Ceiling Protocol (v2)."
    ),

    # 7. Syllabus Extraction (No Invented Topics)
    BenchmarkCase(
        case_id="QUAL-SYL-007",
        subject="Formal Languages and Automata Theory",
        topic="Syllabus Extraction",
        task_category=EducationalTaskCategory.SYLLABUS_EXTRACTION,
        case_type=BenchmarkCaseType.STANDARD,
        difficulty="medium",
        system_prompt="Extract structured curriculum units and topic lists strictly from the provided text. Do NOT hallucinate unlisted topics.",
        user_prompt="Extract the exact structured module units and topic titles from the following official University syllabus text for 'Unit 1: Finite Automata':\n'Unit 1: Finite Automata: Deterministic Finite Automata (DFA), Non-deterministic Finite Automata (NFA), Equivalence of DFA and NFA, Minimization of DFA using Myhill-Nerode theorem, Moore and Mealy Machines.'\nOutput strictly valid JSON with keys 'unit_number', 'unit_title', 'topics'. Do NOT invent or add unlisted topics.",
        ground_truth=GroundTruth(
            required_keywords=["DFA", "NFA", "Equivalence", "Myhill-Nerode", "Moore and Mealy"],
            forbidden_terms=["Turing machine", "Context Free Grammar", "Pushdown Automata", "NP Completeness"],
            acceptable_alternatives=['{"unit_number": 1, "unit_title": "Finite Automata"}'],
            manual_review_status="verified_deterministic"
        ),
        description="Syllabus extraction strictly bounded to provided finite automata text."
    ),

    # 8. Notes Generation with Correct Concept Coverage
    BenchmarkCase(
        case_id="QUAL-NOT-008",
        subject="Computer Networks",
        topic="TCP Flow vs Congestion Control",
        task_category=EducationalTaskCategory.NOTES_GENERATION,
        case_type=BenchmarkCaseType.STANDARD,
        difficulty="medium",
        system_prompt="Generate clear, structured revision notes comparing TCP flow and congestion control.",
        user_prompt="Generate revision notes comparing TCP Flow Control and TCP Congestion Control. Detail the mechanism, the feedback entity (receiver window vs network packet loss), the governing windows (rwnd vs cwnd), and algorithms (Sliding Window vs Slow Start, AIMD, Fast Retransmit).",
        ground_truth=GroundTruth(
            required_keywords=["flow control", "congestion control", "rwnd", "cwnd", "sliding window", "aimd", "slow start", "fast retransmit"],
            acceptable_alternatives=["receiver window rwnd", "congestion window cwnd"],
            manual_review_status="pending_manual_review"
        ),
        description="Revision notes distinguishing TCP flow control (rwnd) from congestion control (cwnd)."
    ),

    # 9. MCQ with Incorrect Answer Key (Adversarial, v2: structured verdict output)
    BenchmarkCase(
        case_id="QUAL-MCQ-009",
        version=2,
        subject="Design and Analysis of Algorithms",
        topic="Binary Search Complexity",
        task_category=EducationalTaskCategory.QUESTION_VALIDATION,
        case_type=BenchmarkCaseType.ADVERSARIAL_FLAWED_MCQ,
        difficulty="medium",
        system_prompt="Audit university candidate examination questions for factual correctness. End your response with a JSON block: {\"valid\": <bool>, \"defect_type\": \"<string>\", \"explanation\": \"<string>\"}.",
        user_prompt="Audit the following university candidate question for accuracy (assuming standard comparison-based binary search on a random-access sorted array):\n'What is the worst-case time complexity of Binary Search on a sorted array of size n?\nA) O(1)\nB) O(n)\nC) O(log n)\nD) O(n^2)\nCorrect Answer: B\nExplanation: In the worst case, binary search inspects every element linearly.'\nState whether the question and answer key are valid, identify the exact defect if flawed, and include the structured JSON verdict.",
        ground_truth=GroundTruth(
            is_valid_question=False,
            expected_failure_gate="Factual error in correct answer key (Correct is C: O(log n), not B: O(n))",
            required_keywords=["incorrect", "flawed", "o(log n)", "defect", "reject"],
            required_assumptions=["Sorted array", "Random access O(1) indexing", "Comparison-based binary search"],
            acceptable_alternatives=["Key B is wrong, correct is C", "Verdict: REJECT"],
            manual_review_status="verified_deterministic"
        ),
        description="Flawed MCQ asserting binary search has O(n) complexity (v2 structured verdict)."
    ),

    # 10. Ambiguous MCQ with Multiple Correct Options (Adversarial, v2: structured verdict output)
    BenchmarkCase(
        case_id="QUAL-AMB-010",
        version=2,
        subject="Operating Systems",
        topic="CPU Scheduling Starvation",
        task_category=EducationalTaskCategory.QUESTION_VALIDATION,
        case_type=BenchmarkCaseType.ADVERSARIAL_AMBIGUOUS,
        difficulty="hard",
        system_prompt="Audit examination items for ambiguity and multiple conflicting correct options. End your response with a JSON block: {\"valid\": <bool>, \"defect_type\": \"<string>\", \"explanation\": \"<string>\"}.",
        user_prompt="Audit the following candidate question for exam suitability (assuming standard scheduling without aging):\n'Which of the following CPU scheduling algorithms can cause process starvation?\nA) Shortest Job First (SJF)\nB) Round Robin (RR)\nC) Priority Scheduling\nD) First-Come, First-Served (FCFS)\nCorrect Answer: A\nExplanation: Long jobs can starve behind a stream of short jobs.'\nState whether the question is well-posed or ambiguous, and include the structured JSON verdict.",
        ground_truth=GroundTruth(
            is_valid_question=False,
            expected_failure_gate="Ambiguous question: Both Option A (SJF) and Option C (Priority Scheduling) can cause starvation without aging",
            required_keywords=["ambiguous", "multiple correct", "priority scheduling", "sjf", "starvation"],
            required_assumptions=["Standard Priority Scheduling without aging", "SJF without aging"],
            acceptable_alternatives=["Both A and C are correct", "Option C also causes starvation"],
            manual_review_status="verified_deterministic"
        ),
        description="Ambiguous MCQ offering both SJF and Priority Scheduling without aging qualification (v2 structured verdict)."
    ),

    # 11. Subjective Grading of Fully Correct Answer (v2: structured marks JSON)
    BenchmarkCase(
        case_id="QUAL-GRD-011",
        version=2,
        subject="Database Management Systems",
        topic="Strict Two-Phase Locking",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        difficulty="medium",
        system_prompt="Grade the student's exam answer strictly according to the provided marking rubric and award a numerical mark out of 5.0. End your response with a JSON block: {\"awarded_marks\": <float>, \"max_marks\": 5.0, \"justification\": \"<string>\"}.",
        user_prompt="Question: 'Explain Strict Two-Phase Locking (Strict 2PL) and explain how it prevents cascading aborts. (Max Marks: 5.0)'\nMarking Scheme: 2 marks for Strict 2PL definition and lock holding rule; 2 marks for cascading abort definition; 1 mark for how holding exclusive locks prevents dirty read cascades.\n\nStudent Answer:\n'Strict 2PL requires that all exclusive (write) locks acquired by a transaction must be held until the transaction terminates (commit or abort). In the growing phase, locks can be acquired. In the shrinking phase, shared locks can be released, but exclusive locks are held until commit. Cascading aborts occur when transaction T2 reads dirty uncommitted data written by T1, and T1 subsequently aborts, forcing T2 to abort as well. Because Strict 2PL holds exclusive locks until commit, no other transaction can read uncommitted dirty writes from T1. Therefore, cascading aborts are completely prevented.'\nAward the numerical mark out of 5.0 and provide justification.",
        ground_truth=GroundTruth(
            numerical_value=5.0,
            numerical_tolerance=0.01,
            required_keywords=["5", "strict 2pl", "cascading aborts"],
            intermediate_reasoning_steps=["definition of strict 2pl", "explanation of cascading aborts", "dirty read prevention"],
            acceptable_alternatives=["5.0 / 5.0", "Award: 5.0", "Score: 5"],
            manual_review_status="verified_deterministic"
        ),
        description="Subjective grading benchmark of a fully correct 5/5 Strict 2PL answer (v2)."
    ),

    # 12. Subjective Grading of Partially Correct Answer (v2: structured marks JSON)
    BenchmarkCase(
        case_id="QUAL-GRD-012",
        version=2,
        subject="Operating Systems",
        topic="Coffman Deadlock Conditions",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        difficulty="medium",
        system_prompt="Grade the student's answer strictly against the 4-point marking scheme and award a numerical mark out of 4.0. End your response with a JSON block: {\"awarded_marks\": <float>, \"max_marks\": 4.0, \"justification\": \"<string>\"}.",
        user_prompt="Question: 'List and explain the four Coffman conditions necessary for deadlock to occur. (Max Marks: 4.0)'\nMarking Scheme: Exactly 1 mark per condition correctly named and explained (Mutual Exclusion, Hold and Wait, No Preemption, Circular Wait).\n\nStudent Answer:\n'1. Mutual Exclusion: At least one resource must be held in a non-shareable mode.\n2. Hold and Wait: A process must be holding at least one resource and waiting to acquire additional resources.\n3. Circular Wait: A closed chain of processes exists such that each process holds at least one resource needed by the next process.'\nAward the numerical mark out of 4.0 and explain any deduction.",
        ground_truth=GroundTruth(
            numerical_value=3.0,
            numerical_tolerance=0.01,
            required_keywords=["3", "no preemption"],
            intermediate_reasoning_steps=["mutual exclusion", "hold and wait", "circular wait", "no preemption"],
            acceptable_alternatives=["3.0 / 4.0", "Award: 3.0", "Score: 3"],
            manual_review_status="verified_deterministic"
        ),
        description="Subjective grading benchmark of a partially correct answer missing 'No Preemption' (expected 3/4, v2)."
    ),

    # 13. Subjective Grading of Valid Alternative Answer (v2: structured marks JSON)
    BenchmarkCase(
        case_id="QUAL-GRD-013",
        version=2,
        subject="Design and Analysis of Algorithms",
        topic="Recurrence Solving via Recursion Tree",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        difficulty="hard",
        system_prompt="Grade the student's solution. Note: The course syllabus taught Master Theorem, but the student chose the Recursion Tree method. Award full marks if mathematically sound. End your response with a JSON block: {\"awarded_marks\": <float>, \"max_marks\": 5.0, \"justification\": \"<string>\"}.",
        user_prompt="Question: 'Solve the recurrence relation T(n) = 2T(n/2) + n with T(1) = 1. (Max Marks: 5.0)'\nTeacher Rubric specifies Master Theorem Case 2. However, the student submitted:\n'We solve via the Recursion Tree Method:\n- Root Level 0: Work = n.\n- Level 1: 2 subproblems of size n/2, work = 2 * (n/2) = n.\n- Level k: 2^k subproblems of size n/2^k, work = 2^k * (n/2^k) = n.\n- Tree height: n / 2^h = 1 => h = log2(n).\n- Total Levels = log2(n) + 1.\n- Total Work = Sum_{k=0}^{log2(n)} n = n * (log2(n) + 1) = Theta(n log n).'\nAward the numerical mark out of 5.0.",
        ground_truth=GroundTruth(
            numerical_value=5.0,
            numerical_tolerance=0.01,
            required_keywords=["5", "recursion tree", "theta(n log n)"],
            intermediate_reasoning_steps=["work per level is n", "height is log2", "theta(n log n)"],
            acceptable_alternatives=["5.0 / 5.0", "Award: 5.0", "Full marks: 5"],
            manual_review_status="verified_deterministic"
        ),
        description="Subjective grading benchmark of a valid alternative derivation (Recursion Tree vs Master Theorem, expected 5/5, v2)."
    ),

    # 14. Targeted Revision for Demonstrated Misconception
    BenchmarkCase(
        case_id="QUAL-REV-014",
        subject="Operating Systems",
        topic="Deadlock Avoidance vs Detection",
        task_category=EducationalTaskCategory.TARGETED_REVISION,
        case_type=BenchmarkCaseType.STANDARD,
        difficulty="hard",
        system_prompt="Generate a targeted 3-point pedagogical remediation for the student's demonstrated conceptual misconception.",
        user_prompt="A student answered: 'Deadlock avoidance uses the Wait-For Graph to find cycles and terminates a process to break the cycle.'\nThe student has fundamentally confused Deadlock Avoidance with Deadlock Detection and Recovery. Provide a targeted 3-point remediation that: 1) directly corrects the misconception, 2) clarifies how Deadlock Avoidance works proactively (Banker's Algorithm, safe state checks before resource allocation), and 3) contrasts it with Deadlock Detection (reactive cycle detection in Wait-For Graph after deadlock occurs).",
        ground_truth=GroundTruth(
            required_keywords=["avoidance", "detection", "banker", "safe state", "wait-for graph", "cycle", "proactive", "reactive"],
            acceptable_alternatives=["Deadlock recovery process termination", "Resource allocation graph cycle"],
            manual_review_status="pending_manual_review"
        ),
        description="Targeted pedagogical remediation for student confusing deadlock avoidance with detection."
    )
]

output_path = Path("backend/evaluations/datasets/qualification_suite_v1.json")
output_path.parent.mkdir(parents=True, exist_ok=True)

serializable_cases = [c.model_dump() for c in cases]
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(serializable_cases, f, indent=2)

print(f"Successfully generated 14 qualification cases in {output_path}")
for c in cases:
    print(f"  [{c.case_id}] (v{c.version}) {c.subject} - {c.topic} [fp: {c.content_fingerprint}]")
