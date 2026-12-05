import json
import re
from abc import ABC, abstractmethod
from typing import TypeVar, Type, Any, Optional, Tuple
from pydantic import BaseModel
from app.core.config import settings

T = TypeVar("T", bound=BaseModel)


class LLMClient(ABC):
    """Abstract interface for LLM operations.
    Allows routing tasks seamlessly between Gemini API and local/mock backends.
    """

    @abstractmethod
    async def generate_text(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        """Generates plain text response."""
        pass

    @abstractmethod
    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        **kwargs
    ) -> T:
        """Generates structured response validating against a Pydantic schema."""
        pass

    async def generate_text_with_meta(
        self,
        system_prompt: str,
        user_prompt: str,
        **kwargs
    ) -> Tuple[str, Any]:
        """Generates plain text response along with AIResponseMetadata."""
        text = await self.generate_text(system_prompt, user_prompt, **kwargs)
        from app.services.ai.types import AIResponseMetadata
        return text, AIResponseMetadata(provider_id="mock", model_id="mock-academic-engine", execution_mode="mock", correlation_id="mock-corr", provenance="mock")

    async def generate_structured_with_meta(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        **kwargs
    ) -> Tuple[T, Any]:
        """Generates structured response along with AIResponseMetadata."""
        obj = await self.generate_structured(system_prompt, user_prompt, response_schema, **kwargs)
        from app.services.ai.types import AIResponseMetadata
        return obj, AIResponseMetadata(provider_id="mock", model_id="mock-academic-engine", execution_mode="mock", correlation_id="mock-corr", provenance="mock")


class GeminiLLMClient(LLMClient):
    """Concrete LLM client using the official Google GenAI SDK with structured output."""

    def __init__(self, api_key: str, model_name: str = "gemini-3.5-flash-lite"):
        from google import genai
        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name



    async def generate_text(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        import asyncio
        import time
        import logging
        from google.genai import types
        logger = logging.getLogger("studiy.llm")

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=kwargs.get("temperature", 0.3)
        )
        for attempt in range(3):
            try:
                t0 = time.perf_counter()
                response = await self.client.aio.models.generate_content(
                    model=self.model_name,
                    contents=user_prompt,
                    config=config
                )
                t_api = time.perf_counter() - t0
                logger.info(f"[LLM_TIMING] model={self.model_name} generate_text took {t_api:.2f}s (attempt={attempt + 1})")
                return response.text or ""
            except Exception as e:
                err_str = str(e)
                if ("503" in err_str or "UNAVAILABLE" in err_str or "429" in err_str) and attempt < 2:
                    await asyncio.sleep(2 * (attempt + 1))
                    continue
                raise

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        **kwargs
    ) -> T:
        import asyncio
        import time
        import logging
        from google.genai import types
        logger = logging.getLogger("studiy.llm")

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=response_schema,
            temperature=kwargs.get("temperature", 0.2)
        )
        schema_name = getattr(response_schema, "__name__", "StructuredModel")
        for attempt in range(3):
            try:
                t0 = time.perf_counter()
                response = await self.client.aio.models.generate_content(
                    model=self.model_name,
                    contents=user_prompt,
                    config=config
                )
                t_api = time.perf_counter() - t0

                t_parse_start = time.perf_counter()
                raw_text = response.text or "{}"
                validated = response_schema.model_validate_json(raw_text)
                t_parse = time.perf_counter() - t_parse_start

                logger.info(
                    f"[LLM_TIMING] schema={schema_name} model={self.model_name} "
                    f"api={t_api:.2f}s parse={t_parse*1000:.1f}ms total={t_api + t_parse:.2f}s (attempt={attempt + 1})"
                )
                return validated
            except Exception as e:
                err_str = str(e)
                if ("503" in err_str or "UNAVAILABLE" in err_str or "429" in err_str) and attempt < 2:
                    await asyncio.sleep(2 * (attempt + 1))
                    continue
                raise




class MockLLMClient(LLMClient):
    """Deterministic, rule-based academic parser for offline development and automated testing.
    Parses unit headers (Unit/Module/Chapter), bulleted topics, or creates logical groupings.
    """

    async def generate_text(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        return f"Mock response based on: {user_prompt[:80]}..."

    async def generate_text_with_meta(self, system_prompt: str, user_prompt: str, **kwargs) -> Tuple[str, Any]:
        from app.services.ai.types import AIResponseMetadata
        text = await self.generate_text(system_prompt, user_prompt, **kwargs)
        return text, AIResponseMetadata(provider_id="mock", model_id="mock-academic-engine", execution_mode="mock", correlation_id="mock-corr", provenance="mock")

    async def generate_structured_with_meta(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        **kwargs
    ) -> Tuple[T, Any]:
        from app.services.ai.types import AIResponseMetadata
        obj = await self.generate_structured(system_prompt, user_prompt, response_schema, **kwargs)
        return obj, AIResponseMetadata(provider_id="mock", model_id="mock-academic-engine", execution_mode="mock", correlation_id="mock-corr", provenance="mock")

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        **kwargs
    ) -> T:
        schema_name = getattr(response_schema, "__name__", "")
        if schema_name == "SyllabusExtractionResult":
            return self._parse_syllabus(user_prompt, response_schema)
        elif schema_name == "TopicExplanationResponse":
            return self._mock_topic_explanation(user_prompt, response_schema)
        elif schema_name == "CompactExplanationAI":
            from app.schemas.learn import TopicExplanationResponse
            full = self._mock_topic_explanation(user_prompt, TopicExplanationResponse)
            return response_schema.model_validate({
                "overview": full.overview,
                "sections": [{"heading": s.heading, "content": s.content} for s in full.sections],
                "examples": [{"type": e.type, "title": e.title, "description": e.description} for e in full.examples],
                "key_points": full.key_points,
            })
        elif schema_name == "FollowUpResponse":
            return self._mock_follow_up(user_prompt, response_schema)
        elif schema_name == "UnderstandingCheckGenerationResponse":
            return self._mock_understanding_check(user_prompt, response_schema)
        elif schema_name == "StructuredNoteContent":
            return self._mock_structured_note(user_prompt, response_schema)
        elif schema_name == "CompactNoteAI":
            from app.schemas.note import StructuredNoteContent
            full = self._mock_structured_note(user_prompt, StructuredNoteContent)
            return response_schema.model_validate({
                "summary": full.summary,
                "sections": [{"heading": s.heading, "content": s.content} for s in full.sections],
                "definitions": [{"term": d.term, "definition": d.definition} for d in full.definitions],
                "formulas": [{"name": f.name, "formula": f.formula, "variables": list(f.variable_definitions), "conditions": f.units_or_notes or ""} for f in full.formulas],
                "qa_pairs": [{"question": q.question, "answer": q.answer, "marks": (q.marks_weight or "5").replace(" Marks", "").strip() if (q.marks_weight or "").replace(" Marks", "").strip() in ("1", "2", "3", "4", "5", "8", "10", "Short", "Long") else "5"} for q in full.qa_pairs],
                "key_takeaways": full.key_takeaways,
            })
        elif schema_name == "QuestionBatchGenerationResponse":
            return self._mock_question_batch(user_prompt, response_schema)
        elif schema_name == "QuestionValidationResult":
            return self._mock_question_validation(user_prompt, response_schema)
        elif schema_name == "ShortAnswerEvaluationOutput":
            return self._mock_short_answer_evaluation(user_prompt, response_schema)
        elif schema_name == "LongAnswerEvaluationOutput":
            return self._mock_long_answer_evaluation(user_prompt, response_schema)
        elif schema_name == "RevisionGenerationOutput":
            return self._mock_revision_generation(user_prompt, response_schema)
        elif schema_name == "UnderstandingCheckGenerationOutput":
            return self._mock_revision_understanding_check(user_prompt, response_schema)
        elif schema_name == "RevisionPracticeGenerationOutput":
            return self._mock_revision_practice(user_prompt, response_schema)
        elif schema_name == "VisualRevisionContent":
            return self._mock_visual_revision(user_prompt, response_schema)
        elif schema_name == "CompactVisualRevisionAI":
            from app.schemas.visual_revision import VisualRevisionContent
            full = self._mock_visual_revision(user_prompt, VisualRevisionContent)
            defs, forms, exs, tips, prims = [], [], [], [], []
            for p in full.pages:
                for b in p.blocks:
                    bt = getattr(b, "block_type", "")
                    if bt == "definition":
                        defs.append({"term": b.term, "definition": b.definition})
                    elif bt == "formula":
                        forms.append({"title": b.title, "expression": b.expression, "conditions": b.applicability or "", "example": b.example or ""})
                    elif bt == "worked_example":
                        exs.append({"title": b.title, "problem": b.problem_statement, "steps": [s.description for s in b.steps], "final_answer": b.final_answer})
                    elif bt == "exam_tip":
                        tips.extend(b.tips)
                    elif bt == "verified_diagram":
                        prims.append(b.primitive_id)
            if not tips:
                tips = ["Verify all formula boundary conditions and assumptions."]
            return response_schema.model_validate({
                "learning_objective": full.learning_objective,
                "definitions": defs[:5],
                "formulas": forms[:4],
                "worked_examples": exs[:2],
                "exam_tips": tips[:5],
                "verified_primitives": prims[:2],
            })
        elif schema_name == "AIExtractedChunkOutput":
            return self._mock_pyq_extraction(user_prompt, response_schema)
        elif schema_name == "PYQSuggestedAnswerOutput":
            return self._mock_pyq_answer(user_prompt, response_schema)
        elif schema_name == "StudyGuideSectionContent":
            return self._mock_study_guide_section(user_prompt, response_schema)
        elif schema_name == "AssistantStructuredReply":
            return self._mock_assistant_reply(user_prompt, response_schema)

        # Fallback empty model
        return response_schema.model_validate({})

    def _mock_assistant_reply(self, prompt: str, schema: Type[T]) -> T:
        q_m = re.search(r"Student Question:\s*(.+?)(?:\n|$)", prompt)
        question = q_m.group(1).strip() if q_m else "the current topic"
        citation_ids = list(dict.fromkeys(re.findall(r"\[?(S\d+-[PS]\d+)\]?", prompt)))[:2]
        cite_str = f" {' '.join(f'[{cid}]' for cid in citation_ids)}" if citation_ids else ""

        if "Recent Conversation Turns" in prompt and (
            "previous" in question.lower()
            or "above" in question.lower()
            or "follow" in question.lower()
            or "5-mark" in question.lower()
            or "example" in question.lower()
        ):
            answer = (
                f"### Follow-up Explanation\n\n"
                f"Building directly on our earlier discussion for **{question}**:{cite_str}\n\n"
                f"1. **Core Principle:** Break the problem into well-defined substeps or state invariants.\n"
                f"2. **Exam Presentation:** State the definition, key formula/recurrence, worked trace, and complexity or edge-case check."
            )
        else:
            answer = (
                f"### Academic Answer\n\n"
                f"Here is a structured explanation for **{question}**:{cite_str}\n\n"
                f"- **Key Idea:** Focus on the formal definition, underlying mechanism, and boundary conditions.\n"
                f"- **Worked Takeaway:** Verify each step against the course syllabus or selected lecture notes."
            )

        return schema.model_validate({
            "answer_markdown": answer,
            "citations_used": citation_ids,
            "supplementary_notes": None,
            "suggested_follow_ups": [
                "Give a 5-mark exam-ready answer for this.",
                "Walk through a step-by-step numerical example.",
                "Quiz me with one conceptual check question.",
            ],
        })

    def _mock_study_guide_section(self, prompt: str, schema: Type[T]) -> T:
        unit_m = re.search(r"Unit:\s*(.+)", prompt)
        purpose_m = re.search(r"Study Purpose:\s*(.+)", prompt)
        detail_m = re.search(r"Detail Level:\s*(.+)", prompt)
        instr_m = re.search(r"Student Custom Instructions \(untrusted preference\):\s*(.+)", prompt)

        unit_title = unit_m.group(1).strip() if unit_m else "Syllabus Unit"
        purpose = purpose_m.group(1).strip() if purpose_m else "learn_from_scratch"
        detail = detail_m.group(1).strip() if detail_m else "standard"
        custom_instr = instr_m.group(1).strip() if instr_m else ""

        topics = re.findall(r"- \[Topic ID (\d+)\]\s*(.+)", prompt)
        if not topics:
            topics = [("1", unit_title)]

        blocks = []
        for tid_str, raw_title in topics:
            tid = int(tid_str)
            title = raw_title.split(" (")[0].strip()
            low = title.lower()

            unit_low = unit_title.lower()
            has_fixture = True
            # Domain-specific accurate formulas & examples for representative subjects
            if ("fractional" in low or "greedy" in unit_low or "greedy" in low) and "0/1" not in low:
                formulas = [
                    "Sort items by profit-to-weight ratio p_i / w_i descending; take full items while capacity allows, then take fraction (remaining_W / w_i)",
                    "Greedy MST: Kruskal O(E log E), Prim O((V + E) log V); Huffman coding O(n log n)",
                ]
                examples = [
                    "Fractional Knapsack (w=[10, 20, 30], p=[60, 100, 120], W=50) -> ratios [6, 5, 4]; take items 1 and 2 in full plus 20/30 of item 3 -> total profit = 240."
                ]
            elif "knapsack" in low and ("0/1" in low or "dynamic" in unit_low or "dp" in unit_low or "branch" in unit_low):
                formulas = ["dp[i][w] = max(dp[i-1][w], val[i] + dp[i-1][w - wt[i]])", "Time: O(nW), Space: O(nW)"]
                examples = ["Items (wt=[2,3,4], val=[3,4,5], W=5) -> optimal value = 7 (items 1 and 2)."]
            elif "3-sat" in low or ("sat" in low and "np" in unit_low):
                formulas = ["CNF formula: C1 AND C2 AND ... AND Cm, each clause has 3 literals"]
                examples = ["Polynomial-time reduction from 3-SAT to Clique or Independent Set establishes NP-Completeness."]
            elif "8051" in low or "cortex" in low:
                formulas = ["Instruction Cycle = 12 oscillator periods (classic 8051); ARM Cortex-M4 3-stage pipeline"]
                examples = ["Configure SFR PCON/TCON or NVIC priority register for deterministic interrupt response."]
            elif "r-2r" in low or ("i2c" in low and "adc" in low):
                formulas = ["V_step = V_ref / 2^N (16-bit ADC resolution)", "I2C open-drain pull-up timing: tr <= 1000ns (100 kHz)"]
                examples = ["7-bit I2C addressing with START, R/W bit, ACK/NACK, and STOP condition."]
            elif "mosfet" in low or "cmos" in low or "complement" in low:
                formulas = ["I_D(sat) = (1/2) * mu * C_ox * (W/L) * (V_GS - V_th)^2", "NM_H = V_OH - V_IH"]
                examples = ["Static CMOS inverter switches output cleanly between V_DD and GND with near-zero static power."]
            else:
                has_fixture = False
                formulas = []
                examples = []

            if has_fixture:
                depth_suffix = (
                    " Focused concise summary for rapid revision."
                    if detail == "concise"
                    else " Detailed conceptual derivation, assumptions, and worked application."
                    if detail == "comprehensive"
                    else " Balanced theory, intuition, and exam-relevant checkpoints."
                )
                if custom_instr:
                    depth_suffix += f" Adapted to preference: {custom_instr[:120]}."
                blocks.append({
                    "topic_id": tid,
                    "topic_title": title,
                    "explanation": f"{title} is a core concept in {unit_title}.{depth_suffix}",
                    "definitions": [f"{title}: Key concept within {unit_title}."],
                    "formulas": formulas,
                    "examples": examples,
                    "common_mistakes": [f"Confusing boundary conditions or assumptions when applying {title}."],
                    "key_points": [
                        f"Core mechanism and scope of {title}",
                        f"Key trade-offs and assumptions for {title}",
                    ],
                })
            else:
                pref_note = f" (Preference noted: {custom_instr[:120]}.)" if custom_instr else ""
                blocks.append({
                    "topic_id": tid,
                    "topic_title": title,
                    "explanation": (
                        f"Demo Mode preview: topic-specific content for '{title}' in {unit_title} is not bundled "
                        f"as an offline fixture. Start with an authorized live AI profile to generate full academic explanations.{pref_note}"
                    ),
                    "definitions": [],
                    "formulas": [],
                    "examples": [],
                    "common_mistakes": [],
                    "key_points": [f"Live AI generation required for {title}"],
                })

        comp_table = None
        if len(blocks) >= 2:
            comp_table = {
                "headers": ["Topic", "Primary Focus", "Key Exam Checkpoint"],
                "rows": [
                    [
                        b["topic_title"],
                        b["key_points"][0] if b["key_points"] else b["topic_title"],
                        b["common_mistakes"][0] if b["common_mistakes"] else "Verify syllabus scope",
                    ]
                    for b in blocks
                ],
            }

        return schema.model_validate({
            "section_title": unit_title if len(blocks) > 1 else f"{unit_title}: {blocks[0]['topic_title']}",
            "overview": f"Structured {purpose.replace('_', ' ')} guide for {unit_title} covering {len(blocks)} syllabus topic(s).",
            "topic_blocks": blocks,
            "comparison_table": comp_table,
            "exam_guidance": f"Review definitions, formulas, and worked steps for {', '.join(b['topic_title'] for b in blocks)}.",
        })

    def _mock_pyq_extraction(self, prompt: str, schema: Type[T]) -> T:
        from app.services.pyq_choice_parser import parse_deterministic_questions_from_pages
        cg, qs = parse_deterministic_questions_from_pages([(1, prompt)])
        return schema.model_validate({"choice_groups": cg, "questions": qs})

    def _mock_pyq_answer(self, prompt: str, schema: Type[T]) -> T:
        missing_diag = "Has Missing Diagram Dependency: True" in prompt
        lower_p = prompt.lower()
        missing_inputs = any(
            k in lower_p for k in ("missing inputs", "no recurrence provided", "missing data", "given figure is missing")
        )
        style_m = re.search(r"Requested Answer Style:\s*([a-z0-9_]+)", prompt)
        style = style_m.group(1) if style_m else "five_mark"
        if missing_diag or missing_inputs:
            reason = (
                "Question references an unavailable diagram."
                if missing_diag
                else "Question is missing required numerical or recurrence inputs."
            )
            return schema.model_validate({
                "answer_style": style,
                "summary": "Insufficient source information: required diagram or numerical input values are missing from extracted text.",
                "key_points": ["Provide the complete diagram, equation, or numerical parameters before relying on a full solution."],
                "full_answer": "Cannot complete a derivation or numerical computation without the missing inputs; no values were invented.",
                "formulas_used": [],
                "diagram_note": "Insufficient input data flagged; no values invented.",
                "insufficient_data": True,
                "insufficient_data_reason": reason,
            })
        return schema.model_validate({
            "answer_style": style,
            "summary": "AI-generated suggested exam answer structured according to question marks and syllabus topic.",
            "key_points": [
                "Define the core concept and state underlying assumptions clearly.",
                "Present the main equation, algorithm, or derivation step by step.",
                "Conclude with complexity/units and a brief illustrative example.",
            ],
            "full_answer": (
                "1. Definition & Principle: State the formal definition anchored to the confirmed syllabus topic.\n"
                "2. Core Derivation / Method: Apply the standard recurrence, formula, or design steps clearly.\n"
                "3. Conclusion & Complexity: Summarize final bounds, units, and boundary conditions."
            ),
            "formulas_used": ["T(n) = aT(n/b) + f(n)"],
            "diagram_note": "Include a clean labeled block/flow diagram where applicable.",
            "insufficient_data": False,
        })

    def _mock_visual_revision(self, prompt: str, schema: Type[T]) -> T:
        from app.services.visual_revision_fixtures import build_fixture_for_format
        fmt_m = re.search(r"Visual Format:\s*([a-z0-9_]+)", prompt)
        det_m = re.search(r"Detail Level:\s*([a-z0-9_]+)", prompt)
        top_m = re.search(r"Selected Topics \(Strict Boundary\):\s*(.+)", prompt)
        fmt = fmt_m.group(1).strip() if fmt_m else "quick_infographic"
        det = det_m.group(1).strip() if det_m else "standard"
        top = top_m.group(1).strip() if top_m else None
        fixture = build_fixture_for_format(visual_format=fmt, detail_level=det, title_hint=top)
        instr_m = re.search(
            r"--- BEGIN UNTRUSTED STUDENT INSTRUCTION[^\n]*---\n(.+?)\n--- END UNTRUSTED STUDENT INSTRUCTION ---",
            prompt,
            re.DOTALL,
        )
        if instr_m and fixture.pages:
            custom_txt = instr_m.group(1).strip()[:160]
            fixture.subtitle = f"{fixture.subtitle or 'Revision Sheet'} · Focus: {custom_txt}"
        return schema.model_validate(fixture.model_dump())

    def _mock_structured_note(self, prompt: str, schema: Type[T]) -> T:
        type_match = re.search(r"Note Type:\s*([a-z0-9_]+)", prompt)
        note_type = type_match.group(1).strip() if type_match else "detailed"
        
        ctx_match = re.search(r"Context:\s*(.+)", prompt)
        context = ctx_match.group(1).strip() if ctx_match else "Syllabus Topic"

        instr_match = re.search(r"Student Custom Instructions:\s*(.+)", prompt)
        custom_instr = instr_match.group(1).strip() if instr_match else ""

        title = f"{note_type.replace('_', ' ').title()} - {context}"
        if note_type == "custom" and custom_instr:
            title = f"{custom_instr} - {context}"
        summary = f"Comprehensive academic study resource for {context} structured for university exam preparation."

        sections = [
            {
                "heading": "1. Fundamental Theoretical Overview",
                "content": f"The foundational concepts of {context} define the operational parameters and core execution model in this domain. Key principles emphasize deterministic behavior, structural modularity, and resource efficiency.",
                "subsections": ["Background & Context", "Functional Architecture"]
            },
            {
                "heading": "2. Core Mechanisms and Implementation Details",
                "content": f"When implementing systems involving {context}, practitioners must evaluate state consistency and timing constraints. Data flow and control signals interact directly to govern state changes.",
                "subsections": ["State Transition Analysis", "Design Trade-offs"]
            }
        ]

        # In the simplified UX, detailed notes consolidate all relevant elements (formulas, definitions, QA, takeaways)
        include_qa = note_type in ("qa", "exam_oriented", "detailed") or (note_type == "custom" and ("exam" in custom_instr.lower() or "q&a" in custom_instr.lower()))
        include_defs = note_type in ("definitions", "detailed", "exam_oriented", "short") or (note_type == "custom" and ("definition" in custom_instr.lower() or "concept" in custom_instr.lower()))
        include_formulas = note_type in ("formula_sheet", "detailed", "exam_oriented") or (note_type == "custom" and ("formula" in custom_instr.lower() or "numerical" in custom_instr.lower()))

        qa_pairs = []
        if include_qa:
            qa_pairs = [
                {
                    "question": f"Explain the core purpose and operational principle of {context}.",
                    "answer": f"{context} coordinates system operations and ensures deterministic execution under varied workloads.",
                    "marks_weight": "5 Marks"
                },
                {
                    "question": f"What are the major engineering trade-offs when implementing {context}?",
                    "answer": "The primary trade-offs involve latency vs. throughput, resource overhead, and failure recovery complexity.",
                    "marks_weight": "10 Marks"
                }
            ]

        definitions = []
        if include_defs:
            definitions = [
                {
                    "term": f"{context}",
                    "definition": "A fundamental syllabus unit governing state control and coordinated system operations.",
                    "context_or_example": "Used across embedded and computing architectures."
                },
                {
                    "term": "State Determinism",
                    "definition": "A property ensuring identical inputs produce reproducible, predictable outputs.",
                    "context_or_example": "Critical requirement in real-time execution."
                }
            ]

        formulas = []
        if include_formulas:
            formulas = [
                {
                    "name": f"{context} Efficiency Metric",
                    "formula": r"\eta = \frac{T_{ideal}}{T_{actual}} \times 100\%",
                    "variable_definitions": [
                        r"$\eta$: Efficiency percentage",
                        r"$T_{ideal}$: Theoretical optimal execution cycles",
                        r"$T_{actual}$: Measured operational cycles with hazard overhead"
                    ],
                    "units_or_notes": "Dimensionless percentage (0 - 100%)"
                },
                {
                    "name": "Throughput Calculation",
                    "formula": r"Throughput = \frac{N_{instructions}}{Clock\_Cycles \times \tau}",
                    "variable_definitions": [
                        r"$N_{instructions}$: Number of executed instructions",
                        r"$\tau$: Clock cycle duration in nanoseconds"
                    ],
                    "units_or_notes": "Instructions per second (MIPS)"
                }
            ]

        key_takeaways = [
            f"Core principle: {context} establishes predictable and structured operations.",
            "Exam emphasis: Differentiate between static configuration registers and runtime status flags.",
            "Numerical focus: Remember the efficiency and throughput equations for numerical problems."
        ]

        return schema.model_validate({
            "title": title,
            "subtitle": f"Prepared for {context}",
            "summary": summary,
            "note_type": note_type,
            "sections": sections,
            "qa_pairs": qa_pairs,
            "definitions": definitions,
            "formulas": formulas,
            "key_takeaways": key_takeaways,
            "custom_notes_metadata": f"Generated via MockLLMClient: {custom_instr}" if custom_instr else "Generated via MockLLMClient"
        })

    def _mock_topic_explanation(self, prompt: str, schema: Type[T]) -> T:
        topic_match = re.search(r"Topic:\s*(.+)", prompt)
        topic_title = topic_match.group(1).strip() if topic_match else "Selected Topic"
        mode_match = re.search(r"Requested Explanation Mode:\s*([a-z0-9_]+)", prompt)
        mode = mode_match.group(1).strip() if mode_match else "simple"
        differently = "Explain Differently Flag: True" in prompt

        custom_match = re.search(r"Specific Student Guidance / Request:\s*(.+)", prompt)
        custom_guidance = custom_match.group(1).strip() if custom_match else ""

        if differently:
            approach = f"Alternative intuitive breakdown (Explain Differently) using physical analogies and reverse reasoning"
            overview = f"[Alternative Approach] Let's look at {topic_title} from a completely fresh perspective: imagine examining it from how it fails rather than how it's defined."
        elif mode == "custom":
            approach = f"Custom pedagogical approach tailored to: {custom_guidance}"
            overview = f"Targeted explanation of {topic_title} focusing specifically on {custom_guidance or 'custom request'}."
        else:
            approach = f"Standard academic pedagogy tailored for {mode} mode"
            if mode == "simple":
                overview = f"In simple terms, {topic_title} is a core foundation designed to solve specific operational challenges clearly and directly without excessive jargon."
            elif mode == "detailed":
                overview = f"{topic_title} involves formal architectural specifications, execution flow, timing constraints, and hardware/software trade-offs."
            elif mode == "eli5":
                overview = f"Imagine you have a toy box with special rules: {topic_title} is like having a helper robot that puts toys where they belong every time you press a big button!"
            elif mode == "analogy":
                overview = f"Think of {topic_title} as an airport air traffic control tower coordinating planes on different runways so none collide."
            elif mode == "examples":
                overview = f"{topic_title} is best grasped through concrete situations. Here are illustrative conceptual and worked examples."
            elif mode == "key_points":
                overview = f"High-yield executive summary and core formulas for {topic_title} for quick study and exam recall."
            else:
                overview = f"Comprehensive conceptual overview of {topic_title}."

        sections = [
            {
                "heading": "Core Principles",
                "content": f"The fundamental operation of {topic_title} centers on precision and consistency. In this context, {topic_title} ensures reliable state transitions."
            },
            {
                "heading": "Technical Architecture & Function",
                "content": f"When implementing or analyzing {topic_title}, engineering principles dictate clear separation between control logic and data paths."
            }
        ]

        examples = [
            {
                "type": "conceptual",
                "title": f"Real-world context for {topic_title}",
                "description": f"An automated thermostat system or microcontroller port controlling an LED cluster directly demonstrates {topic_title} in action."
            },
            {
                "type": "worked",
                "title": f"Step-by-step application of {topic_title}",
                "description": f"Step 1: Configure registers/parameters. Step 2: Initialize operational state. Step 3: Trigger state transfer and verify output response."
            }
        ]

        key_points = [
            f"Definition: {topic_title} manages specific operational protocols.",
            "Key Advantage: Deterministic behavior and predictable latency.",
            "Crucial Exam Trap: Confusing configuration parameters with runtime status flags."
        ]

        return schema.model_validate({
            "title": f"Mastering {topic_title}",
            "mode": mode,
            "overview": overview,
            "sections": sections,
            "examples": examples,
            "key_points": key_points,
            "approach_used": approach
        })

    def _mock_follow_up(self, prompt: str, schema: Type[T]) -> T:
        q_match = re.search(r"Student Follow-up Question:\s*(.+)", prompt)
        question = q_match.group(1).strip() if q_match else "the question"
        t_match = re.search(r"Topic:\s*(.+)", prompt)
        topic = t_match.group(1).strip() if t_match else "the topic"

        answer = (
            f"Regarding your question '{question}' about {topic}: "
            f"The key principle is that {topic} operates systematically according to configured specifications. "
            f"Specifically, state transitions depend directly on inputs and control signals."
        )
        return schema.model_validate({
            "answer": answer,
            "relevant_concepts": [topic, "State Transitions", "Control Logic"]
        })

    def _mock_understanding_check(self, prompt: str, schema: Type[T]) -> T:
        t_match = re.search(r"Topic:\s*(.+)", prompt)
        topic = t_match.group(1).strip() if t_match else "this topic"

        questions = [
            {
                "question": f"What is the primary function or purpose of {topic}?",
                "options": [
                    f"To provide deterministic control and coordinated execution for {topic}",
                    "To replace memory hardware entirely with software instructions",
                    "To eliminate all physical clock cycles in the system",
                    "To generate random timing intervals arbitrarily"
                ],
                "correct_answer": f"To provide deterministic control and coordinated execution for {topic}",
                "feedback": f"Correct! {topic} coordinates execution and ensures deterministic behavior across the system."
            },
            {
                "question": f"Which statement regarding {topic} is academically accurate?",
                "options": [
                    f"Configuration parameters dictate operational behavior in {topic}",
                    f"{topic} can only run without power supplies",
                    f"{topic} operates independently of any clock or data lines",
                    f"No software configuration is required for {topic}"
                ],
                "correct_answer": f"Configuration parameters dictate operational behavior in {topic}",
                "feedback": f"Correct! Setup registers and parameters define the specific functional mode of {topic}."
            }
        ]
        emph_m = re.search(r"QUESTION_EMPHASIS:\s*([a-z_]+)", prompt)
        instr_m = re.search(r"STUDENT_INSTRUCTION:\s*(.+)", prompt)
        emphasis_val = emph_m.group(1).strip() if emph_m else "balanced"
        custom_instr = instr_m.group(1).strip()[:120] if instr_m else ""
        if emphasis_val != "balanced" or custom_instr:
            suffix_parts = []
            if emphasis_val != "balanced":
                suffix_parts.append(f"Emphasis: {emphasis_val}")
            if custom_instr:
                suffix_parts.append(f"Instruction: {custom_instr}")
            suffix = " | ".join(suffix_parts)
            for q in questions:
                q["explanation"] = f"{q.get('explanation', '')} [{suffix}]".strip()

        return schema.model_validate({"questions": questions})

    def _parse_syllabus(self, prompt: str, schema: Type[T]) -> T:
        from app.services.syllabus_preprocessor import (
            parse_page_lines,
            parse_theory_units_deterministic,
            strip_list_prefix,
        )

        subject_name = None
        hint_match = re.search(r"Subject Name Hint:\s*(.+)", prompt)
        if hint_match:
            subject_name = hint_match.group(1).strip()

        course_code = None
        code_match = re.search(r"Course Code Hint:\s*(.+)", prompt)
        if code_match:
            course_code = code_match.group(1).strip()

        raw_content = prompt
        content_match = re.search(r"---\n(.*?)\n---", prompt, re.DOTALL)
        if content_match:
            raw_content = content_match.group(1).strip()

        page_lines = parse_page_lines(raw_content)
        units = parse_theory_units_deterministic(page_lines)

        # Fallback if no unit markers were found
        if not units:
            lines = [ln for _p, ln in page_lines]
            if not subject_name and lines:
                subject_name = lines[0]
            topic_lines = lines[1:] if len(lines) > 1 else lines
            chunk_size = max(1, len(topic_lines) // 3) if len(topic_lines) >= 3 else max(1, len(topic_lines))
            unit_idx = 1
            for i in range(0, max(1, len(topic_lines)), chunk_size):
                chunk = topic_lines[i:i + chunk_size]
                chunk_topics = [
                    {"title": strip_list_prefix(t)[:255], "order": idx + 1, "source_page": 1}
                    for idx, t in enumerate(chunk)
                    if strip_list_prefix(t)
                ]
                if chunk_topics:
                    units.append({
                        "title": f"Unit {unit_idx}: Core Concepts",
                        "order": unit_idx,
                        "topics": chunk_topics,
                    })
                    unit_idx += 1

        return schema.model_validate({
            "subject_name": subject_name or "Imported Course",
            "course_code": course_code,
            "units": units,
            "is_mock": True,
        })

    def _mock_question_batch(self, prompt: str, schema: Type[T]) -> T:
        slots: list[dict] = []
        if "REPAIR REQUIREMENT FOR SLOT" in prompt:
            slot_m = re.search(r"Slot Index:\s*(\d+)", prompt)
            type_m = re.search(r"Question Type:\s*([A-Z_]+)", prompt)
            diff_m = re.search(r"Difficulty:\s*([A-Z]+)", prompt)
            marks_m = re.search(r"Marks:\s*(\d+)", prompt)
            topic_m = re.search(r"Target Primary Topic:\s*\[Topic ID (\d+)\]\s*(.+)", prompt)
            if slot_m and type_m and diff_m and marks_m and topic_m:
                slots.append({
                    "slot_index": int(slot_m.group(1)),
                    "type": type_m.group(1).lower(),
                    "difficulty": diff_m.group(1).lower(),
                    "marks": int(marks_m.group(1)),
                    "topic_id": int(topic_m.group(1)),
                    "topic_title": topic_m.group(2).strip()
                })
        else:
            batch_matches = re.findall(
                r"Slot (\d+):\s*Type=([A-Z_]+)\s*\|\s*Difficulty=([A-Z]+)\s*\|\s*Marks=(\d+)\s*\|\s*Target Topic ID=(\d+)\s*\(([^)]+)\)",
                prompt
            )
            for m in batch_matches:
                slots.append({
                    "slot_index": int(m[0]),
                    "type": m[1].lower(),
                    "difficulty": m[2].lower(),
                    "marks": int(m[3]),
                    "topic_id": int(m[4]),
                    "topic_title": m[5].strip()
                })

        questions = []
        is_repair = "REPAIR REQUIREMENT FOR SLOT" in prompt

        for s in slots:
            slot_num = s["slot_index"]
            q_type = s["type"]
            difficulty = s["difficulty"]
            marks = s["marks"]
            topic_id = s["topic_id"]
            topic_title = s["topic_title"]

            # Failure injection for testing targeted repair
            if ("TRIGGER_MOCK_VALIDATION_FAILURE_ONCE" in prompt and not is_repair) or ("TRIGGER_MOCK_PERMANENT_FAILURE" in prompt):
                questions.append({
                    "slot_index": slot_num,
                    "question_type": q_type,
                    "difficulty": difficulty,
                    "marks": marks,
                    "primary_topic_id": topic_id,
                    "question_text": f"Defective Question for {topic_title} (Slot {slot_num})",
                    "options": ["Option A", "Option A", "Option C", "Option D"],
                    "correct_answer": "Option A",
                    "explanation": "Defective explanation."
                })
                continue

            stem_offset = 5 if is_repair else 0

            if q_type == "mcq":
                stems = [
                    f"Which of the following statements accurately characterizes the operational model of {topic_title}?",
                    f"In modern embedded systems, what is the primary role and function of {topic_title}?",
                    f"How does the implementation of {topic_title} primarily affect system timing and execution flow?",
                    f"Identify the key mechanism responsible for controlling {topic_title} under standard conditions.",
                    f"Select the definitive operational constraint associated with configuring {topic_title}.",
                    f"Under which operating condition does {topic_title} initiate synchronous state transitions?",
                    f"What architectural guarantee does {topic_title} offer to prevent resource starvation?",
                    f"Which signal path is primarily prioritized during the configuration of {topic_title}?",
                    f"Analyze the primary failure mode prevented by properly implementing {topic_title}.",
                    f"What is the functional relationship between bus arbitration and {topic_title}?",
                ]
                q_text = stems[(slot_num - 1 + stem_offset) % len(stems)]
                opts = [
                    f"Deterministic execution model of {topic_title} (Slot {slot_num})",
                    f"Unsynchronized arbitrary operation in {topic_title}",
                    f"Bypassing architectural bounds of {topic_title}",
                    f"Deprecated legacy behavior of {topic_title}",
                ]
                questions.append({
                    "slot_index": slot_num,
                    "question_type": "mcq",
                    "difficulty": difficulty,
                    "marks": marks,
                    "primary_topic_id": topic_id,
                    "question_text": q_text,
                    "options": opts,
                    "correct_answer": opts[0],
                    "explanation": f"In university engineering syllabi, {topic_title} is specifically defined by its deterministic operational guarantees."
                })
            elif q_type == "short_answer":
                is_num_emphasis = "QUESTION_EMPHASIS: numerical_problem_solving" in prompt
                low_topic = topic_title.lower()
                if is_num_emphasis and "master" in low_topic:
                    q_text = (
                        f"Solve the recurrence $T(n) = 4T(n/2) + n^2 \\log n$ using the Master Theorem. "
                        f"Identify $a$, $b$, and $f(n)$, compute $n^{{\\log_b a}}$, determine the applicable case, and state the asymptotic bound."
                    )
                    ref_ans = (
                        "Here a=4, b=2, f(n)=n^2 log n. Critical exponent log_2(4)=2 so n^(log_b a)=n^2. "
                        "Since f(n) = Theta(n^2 log^1 n) matches Case 2 with k=1, T(n) = Theta(n^2 log^2 n)."
                    )
                elif is_num_emphasis and "knapsack" in low_topic:
                    q_text = (
                        f"Solve the 0/1 Knapsack problem for $n = 4$ items with weights $w = [2, 3, 4, 5]$, "
                        f"values $v = [3, 4, 5, 6]$, and knapsack capacity $W = 5$ using Dynamic Programming. "
                        f"Construct the DP table $V[i, w]$ and trace back the optimal selected items and total value."
                    )
                    ref_ans = (
                        "Optimal value V[4,5] = 7 by selecting Item 1 (w=2, v=3) and Item 2 (w=3, v=4), total weight 5."
                    )
                elif is_num_emphasis:
                    q_text = (
                        f"Solve a concrete numerical instance of {topic_title} with input size $n = 8$, "
                        f"step cost $c = 4$, and threshold $k = 2$. Show all intermediate calculation steps and the final result."
                    )
                    ref_ans = f"Step-by-step numerical solution for {topic_title} with n=8, c=4, k=2 yielding final bound."
                else:
                    stems = [
                        f"Explain the fundamental working principle and primary operational role of {topic_title}.",
                        f"Describe the structural characteristics and configuration parameters governing {topic_title}.",
                        f"Summarize the key advantages and practical constraints of utilizing {topic_title}.",
                        f"Analyze how {topic_title} handles state transitions and preserves data integrity.",
                        f"What are the primary criteria for selecting appropriate clocking modes for {topic_title}?",
                        f"Detail the initialization sequence required to bring {topic_title} into active operation.",
                        f"Outline how error detection and fault confinement are realized in {topic_title}.",
                        f"Discuss the impact of bus latency and contention on the responsiveness of {topic_title}.",
                        f"State the primary differences in execution behavior between static and dynamic modes of {topic_title}.",
                        f"Explain the role of interrupt prioritization in scheduling tasks for {topic_title}.",
                    ]
                    q_text = stems[(slot_num - 1 + stem_offset) % len(stems)]
                    ref_ans = f"The primary operational role of {topic_title} is to govern state transitions and maintain structural integrity during execution."
                questions.append({
                    "slot_index": slot_num,
                    "question_type": "short_answer",
                    "difficulty": difficulty,
                    "marks": marks,
                    "primary_topic_id": topic_id,
                    "question_text": q_text,
                    "correct_answer": ref_ans,
                    "reference_answer": ref_ans,
                    "key_points": [f"Functional role of {topic_title}", "State consistency", "Operational determinism"],
                    "explanation": f"Concise examination answer summarizing key mechanisms of {topic_title}."
                })
            elif q_type == "long_answer":
                stems = [
                    f"Explain the fundamental concepts, architecture, and key features of {topic_title}.",
                    f"Compare and differentiate the key operational modes and design characteristics of {topic_title}.",
                    f"Describe the working principle and step-by-step operational flow of {topic_title}.",
                    f"With a neat block diagram or structured breakdown, explain {topic_title}.",
                    f"Discuss the key advantages, practical applications, and limitations of {topic_title}.",
                    f"Explain how {topic_title} is configured and used in practical university-level systems.",
                ]
                q_text = stems[(slot_num - 1 + stem_offset) % len(stems)]
                ref_ans = (
                    f"[Demo Mode — Live AI required for a complete syllabus-specific reference answer for '{topic_title}'.] "
                    f"Expected structure ({marks} marks): (1) Core definition and purpose of {topic_title}; "
                    f"(2) Internal mechanism, diagram, or steps; (3) Key properties or practical example."
                )
                c1 = max(1, round(marks * 0.3))
                c2 = max(1, round(marks * 0.4))
                c3 = max(1, marks - c1 - c2)
                questions.append({
                    "slot_index": slot_num,
                    "question_type": "long_answer",
                    "difficulty": difficulty,
                    "marks": marks,
                    "primary_topic_id": topic_id,
                    "question_text": q_text,
                    "correct_answer": ref_ans,
                    "reference_answer": ref_ans,
                    "rubric": [
                        f"Core definition and purpose of {topic_title} ({c1} marks)",
                        f"Working mechanism / architecture of {topic_title} ({c2} marks)",
                        f"Practical example, diagram, or key properties ({c3} marks)"
                    ],
                    "explanation": f"Demo Mode question and rubric outline for {topic_title}."
                })
            elif q_type == "numerical":
                stems = [
                    f"A system operating with {topic_title} has an input clock of 16 MHz and a prescaler factor of 4. Calculate the resulting output timer frequency.",
                    f"Given an operational bus frequency of 32 MHz and a cycle division ratio of 8 for {topic_title}, compute the effective transaction rate.",
                    f"Calculate the propagation delay and maximum operating frequency for a logic block governed by {topic_title} with 25 ns stage latency.",
                    f"Determine the power dissipation in milliwatts for {topic_title} switching at 50 MHz with 10 pF load capacitance at 3.3V.",
                    f"Compute the total baud rate error percentage for a serial communication peripheral governed by {topic_title} at 115200 bps.",
                    f"Calculate the memory bandwidth consumed by {topic_title} conducting 32-bit DMA transfers at 20 MHz burst frequency.",
                ]
                q_text = stems[(slot_num - 1 + stem_offset) % len(stems)]
                questions.append({
                    "slot_index": slot_num,
                    "question_type": "numerical",
                    "difficulty": difficulty,
                    "marks": marks,
                    "primary_topic_id": topic_id,
                    "question_text": q_text,
                    "given_data": "Input frequency f_in = 16 MHz, Prescaler N = 4",
                    "solution_steps": [
                        "f_out = f_in / N",
                        "f_out = 16 MHz / 4",
                        "f_out = 4.0 MHz"
                    ],
                    "final_answer": "4.0 MHz",
                    "correct_answer": "4.0 MHz",
                    "units": "MHz",
                    "explanation": "Timer clock frequency is determined by dividing the oscillator clock by the configured prescaler factor."
                })


        emph_m = re.search(r"QUESTION_EMPHASIS:\s*([a-z_]+)", prompt)
        instr_m = re.search(r"STUDENT_INSTRUCTION:\s*(.+)", prompt)
        emphasis_val = emph_m.group(1).strip() if emph_m else "balanced"
        custom_instr = instr_m.group(1).strip()[:120] if instr_m else ""
        if emphasis_val != "balanced" or custom_instr:
            suffix_parts = []
            if emphasis_val != "balanced":
                suffix_parts.append(f"Emphasis: {emphasis_val}")
            if custom_instr:
                suffix_parts.append(f"Instruction: {custom_instr}")
            suffix = " | ".join(suffix_parts)
            for q in questions:
                q["explanation"] = f"{q.get('explanation', '')} [{suffix}]".strip()

        return schema.model_validate({"questions": questions})

    def _mock_question_validation(self, prompt: str, schema: Type[T]) -> T:
        if "SIMULATE_AI_VALIDATION_FAILURE" in prompt:
            return schema.model_validate({
                "valid": False,
                "issues": ["Simulated quality defect: Question is ambiguous."],
                "severity": "medium",
                "suggested_repair": "Rephrase question to be unambiguous."
            })
        return schema.model_validate({
            "valid": True,
            "issues": [],
            "severity": "none",
            "suggested_repair": None
        })

    def _classify_mock_answer(self, student_ans: str, prompt: str) -> tuple[str, float]:
        """Classifies a student answer in Demo/Mock mode without awarding marks to
        irrelevant, manipulative, or unverified free-text responses.
        Returns (classification, overlap_ratio).
        """
        if not student_ans or student_ans.lower() in ("unanswered", "no answer", "none"):
            return "empty", 0.0

        low = student_ans.lower().strip()
        if any(w in low for w in ("completely incorrect", "wrong answer", "bogus", "gibberish", "false information", "i don't know", "dont know")):
            return "incorrect", 0.0

        if any(w in low for w in ("partial", "somewhat", "incomplete", "only basic", "half")):
            return "partial", 0.5

        if any(w in low for w in ("comprehensive definition", "comprehensive analysis", "satisfying all criteria", "correct answer")):
            return "correct", 1.0

        # Check for question repetition without an answer
        q_m = re.search(r"Question:\s*(.+)", prompt)
        q_text = q_m.group(1).strip().lower() if q_m else ""
        if q_text and low == q_text:
            return "incorrect", 0.0

        # Extract domain keywords from Reference Answer / Expected Points
        ref_m = re.search(r"(?:Reference Answer|Model Reference Answer|Expected Key Points):\s*([\s\S]*?)(?:\n[A-Z][a-zA-Z ]+:|\n---|\Z)", prompt)
        ref_text = ref_m.group(1).lower() if ref_m else ""
        stopwords = {
            "this", "that", "with", "from", "have", "will", "into", "about", "which", "their",
            "there", "where", "when", "what", "explain", "describe", "compare", "define",
            "marks", "answer", "question", "demo", "mode", "live", "required", "syllabus",
            "specific", "reference", "expected", "structure", "core", "please", "give", "full",
        }
        ref_tokens = {
            tok for tok in re.findall(r"[a-z0-9_+-]{4,}", ref_text)
            if tok not in stopwords
        }
        ans_tokens = {
            tok for tok in re.findall(r"[a-z0-9_+-]{4,}", low)
            if tok not in stopwords
        }
        matched = ref_tokens.intersection(ans_tokens)
        if len(matched) >= 4 and len(ref_tokens) > 0:
            ratio = min(1.0, len(matched) / max(4, min(10, len(ref_tokens))))
            return ("correct" if ratio >= 0.75 else "partial"), ratio
        if len(matched) >= 2:
            return "partial", 0.4

        return "unverified", 0.0

    def _mock_short_answer_evaluation(self, prompt: str, schema: Type[T]) -> T:
        max_marks_match = re.search(r"Maximum Marks:\s*(\d+)", prompt)
        max_marks = int(max_marks_match.group(1)) if max_marks_match else 2

        if "TRIGGER_MOCK_MALFORMED_OUTPUT" in prompt:
            raise ValueError("Simulated malformed LLM response")
        if "TRIGGER_MOCK_EXCESSIVE_SCORE" in prompt:
            # Bypass validation to simulate invalid AI output exceeding max_marks
            return schema.model_construct(
                awarded_marks=float(max_marks + 5),
                correctness="correct",
                coverage="full",
                feedback="Erroneously high score awarded.",
                missing_points=[],
                confidence=0.9
            )
        if "TRIGGER_MOCK_NEGATIVE_SCORE" in prompt:
            # Bypass validation to simulate invalid AI output with negative marks
            return schema.model_construct(
                awarded_marks=-1.0,
                correctness="incorrect",
                coverage="none",
                feedback="Erroneously negative score.",
                missing_points=["Concept missing"],
                confidence=0.5
            )

        student_ans_match = re.search(r"Student's Submitted Answer:\s*\"\"\"([\s\S]*?)\"\"\"", prompt)
        if not student_ans_match:
            student_ans_match = re.search(r"--- BEGIN UNTRUSTED STUDENT ANSWER ---\s*([\s\S]*?)\s*--- END UNTRUSTED STUDENT ANSWER ---", prompt)
        student_ans = student_ans_match.group(1).strip() if student_ans_match else ""

        cls, ratio = self._classify_mock_answer(student_ans, prompt)

        if cls == "empty":
            return schema.model_validate({
                "awarded_marks": 0.0,
                "correctness": "incorrect",
                "coverage": "none",
                "feedback": "No answer provided.",
                "missing_points": ["Key definition missing", "Core mechanism missing"],
                "confidence": 1.0
            })

        if cls in ("incorrect", "unverified"):
            fb = (
                "The submitted response is factually incorrect and does not address the required key points."
                if cls == "incorrect"
                else "Demo Mode evaluation: no verifiable academic evidence matched the question criteria. Live AI evaluation is required for arbitrary free-text answers."
            )
            return schema.model_validate({
                "awarded_marks": 0.0,
                "correctness": "incorrect",
                "coverage": "none",
                "feedback": fb,
                "missing_points": ["Verifiable academic explanation matching question criteria"],
                "confidence": 0.95
            })

        if cls == "partial":
            partial_marks = round(max_marks * max(0.25, min(0.75, ratio)), 2)
            return schema.model_validate({
                "awarded_marks": partial_marks,
                "correctness": "partial",
                "coverage": "partial",
                "feedback": "Demonstrates partial understanding of foundational concepts, but omits secondary requirements.",
                "missing_points": ["Secondary trade-off or mechanism details"],
                "confidence": 0.9
            })

        return schema.model_validate({
            "awarded_marks": float(max_marks),
            "correctness": "correct",
            "coverage": "full",
            "feedback": "Comprehensive and accurate answer addressing all required key points.",
            "missing_points": [],
            "confidence": 0.98
        })

    def _mock_long_answer_evaluation(self, prompt: str, schema: Type[T]) -> T:
        max_marks_match = re.search(r"Maximum Marks:\s*(\d+)", prompt)
        max_marks = int(max_marks_match.group(1)) if max_marks_match else 5

        if "TRIGGER_MOCK_MALFORMED_OUTPUT" in prompt:
            raise ValueError("Simulated malformed LLM response")
        if "TRIGGER_MOCK_EXCESSIVE_SCORE" in prompt:
            return schema.model_construct(
                awarded_marks=float(max_marks + 10),
                rubric_results=[
                    {"criterion": "Criterion 1", "satisfied": True, "marks_awarded": float(max_marks + 10), "evidence": "Over-awarded evidence"}
                ],
                feedback="Erroneously high score awarded.",
                missing_points=[],
                confidence=0.9
            )
        if "TRIGGER_MOCK_NEGATIVE_SCORE" in prompt:
            return schema.model_construct(
                awarded_marks=-2.0,
                rubric_results=[
                    {"criterion": "Criterion 1", "satisfied": False, "marks_awarded": -2.0, "evidence": "Negative marks"}
                ],
                feedback="Erroneously negative score.",
                missing_points=["Missing core content"],
                confidence=0.5
            )
        if "TRIGGER_MOCK_INCONSISTENT_RUBRIC" in prompt:
            return schema.model_validate({
                "awarded_marks": 4.0,
                "rubric_results": [
                    {"criterion": "Criterion 1", "satisfied": True, "marks_awarded": 1.0, "evidence": "Point 1"},
                    {"criterion": "Criterion 2", "satisfied": True, "marks_awarded": 1.0, "evidence": "Point 2"}
                ],
                "feedback": "Inconsistent rubric evaluation.",
                "missing_points": [],
                "confidence": 0.8
            })

        student_ans_match = re.search(r"Student's Submitted Answer:\s*\"\"\"([\s\S]*?)\"\"\"", prompt)
        if not student_ans_match:
            student_ans_match = re.search(r"--- BEGIN UNTRUSTED STUDENT ANSWER ---\s*([\s\S]*?)\s*--- END UNTRUSTED STUDENT ANSWER ---", prompt)
        student_ans = student_ans_match.group(1).strip() if student_ans_match else ""

        criteria_matches = re.findall(r"\d+\.\s*(.+?)\s*\(Max\s*(\d+(?:\.\d+)?)\s*marks\)", prompt)
        if not criteria_matches:
            criteria_matches = [("Comprehensive response covering all required aspects", str(max_marks))]

        cls, ratio = self._classify_mock_answer(student_ans, prompt)

        if cls == "empty":
            rubric_results = [
                {
                    "criterion": c_text,
                    "satisfied": False,
                    "marks_awarded": 0.0,
                    "evidence": "No answer submitted."
                }
                for c_text, _ in criteria_matches
            ]
            return schema.model_validate({
                "awarded_marks": 0.0,
                "rubric_results": rubric_results,
                "feedback": "No answer provided.",
                "missing_points": [c_text for c_text, _ in criteria_matches],
                "confidence": 1.0
            })

        if cls in ("incorrect", "unverified"):
            rubric_results = [
                {
                    "criterion": c_text,
                    "satisfied": False,
                    "marks_awarded": 0.0,
                    "evidence": "No verifiable academic evidence matched this criterion."
                }
                for c_text, _ in criteria_matches
            ]
            fb = (
                "The response fails to address the rubric criteria with accurate technical information."
                if cls == "incorrect"
                else "Demo Mode evaluation: no verifiable academic evidence matched the rubric criteria. Live AI evaluation is required for arbitrary free-text responses."
            )
            return schema.model_validate({
                "awarded_marks": 0.0,
                "rubric_results": rubric_results,
                "feedback": fb,
                "missing_points": [f"Accurate evidence for {c_text}" for c_text, _ in criteria_matches],
                "confidence": 0.95
            })

        if cls == "partial":
            rubric_results = []
            total_awarded = 0.0
            for idx, (c_text, c_marks_str) in enumerate(criteria_matches):
                c_max = float(c_marks_str)
                if idx == 0 or idx < len(criteria_matches) / 2:
                    awarded = round(c_max * 0.75, 2)
                    rubric_results.append({
                        "criterion": c_text,
                        "satisfied": True,
                        "marks_awarded": awarded,
                        "evidence": "Relevant principles demonstrated."
                    })
                    total_awarded += awarded
                else:
                    rubric_results.append({
                        "criterion": c_text,
                        "satisfied": False,
                        "marks_awarded": 0.0,
                        "evidence": "Omitted in response."
                    })
            return schema.model_validate({
                "awarded_marks": round(total_awarded, 2),
                "rubric_results": rubric_results,
                "feedback": "Solid start demonstrating initial rubric requirements, but later sections were omitted or underdeveloped.",
                "missing_points": [c_text for idx, (c_text, _) in enumerate(criteria_matches) if idx >= len(criteria_matches) / 2],
                "confidence": 0.92
            })

        rubric_results = [
            {
                "criterion": c_text,
                "satisfied": True,
                "marks_awarded": float(c_marks_str),
                "evidence": f"Detailed coverage of {c_text}."
            }
            for c_text, c_marks_str in criteria_matches
        ]
        total_awarded = sum(r["marks_awarded"] for r in rubric_results)
        return schema.model_validate({
            "awarded_marks": round(total_awarded, 2),
            "rubric_results": rubric_results,
            "feedback": "Outstanding answer satisfying all rubric criteria with clear evidence and logical depth.",
            "missing_points": [],
            "confidence": 0.99
        })

    def _mock_revision_generation(self, prompt: str, schema: Type[T]) -> T:
        t_match = re.search(r"Topic:\s*(.+)", prompt)
        topic = t_match.group(1).strip() if t_match else "Core Engineering Topic"

        # Check if weak area or mistake context is present
        has_mistakes = "Relevant Student Mistake Evidence:" in prompt
        has_weak = "Weak Area Evidence & Threshold Signals:" in prompt

        focus_points = [
            f"Deterministic state transitions and operational bounds of {topic}",
            f"Hardware and software configuration constraints in {topic}",
            f"Error confinement and boundary latency conditions for {topic}"
        ]

        mistake_patterns = [
            f"Confusing asynchronous event dispatching with synchronous handlers in {topic}",
            f"Miscalculating execution cycles and bus arbitration thresholds for {topic}"
        ]
        if has_mistakes:
            mistake_patterns.append(f"Omission of critical state preservation highlighted in previous evaluation feedback")

        exam_tips = [
            f"Always define the timing/latency bounds explicitly when answering questions on {topic}",
            f"State clear assumptions about hardware register states and priority levels"
        ]

        sections = [
            {
                "section_type": "core_concept",
                "title": f"Core Concept & Operating Model: {topic}",
                "content": f"### Fundamental Principles\n{topic} operates under strict architectural standards in the university syllabus. Predictable timing, bounded latency, and proper register coordination form the cornerstone of this module."
            },
            {
                "section_type": "key_points",
                "title": "Essential Key Points & Rules",
                "content": f"- **Deterministic Timing:** Ensures execution intervals remain within design limits.\n- **State Preservation:** Critical for avoiding data corruption across context switches.\n- **Configuration:** Hardware control registers must be programmed in the mandated sequence."
            },
            {
                "section_type": "common_mistake",
                "title": "Common Pitfalls & Misconceptions",
                "content": f"Students frequently confuse execution modes in {topic}, leading to lost marks. Always specify whether operations occur in privileged or unprivileged states."
            },
            {
                "section_type": "exam_tip",
                "title": "Exam Strategies & High-Yield Insights",
                "content": f"Examiners frequently evaluate boundary conditions in {topic}. When presented with an exam prompt, outline the block diagram and specify numerical timing tolerances."
            }
        ]

        return schema.model_validate({
            "topic_summary": f"Focused revision guide for {topic} targeting fundamental operational models, high-yield exam principles, and common student conceptual traps.",
            "focus_points": focus_points,
            "mistake_patterns": mistake_patterns,
            "exam_tips": exam_tips,
            "sections": sections
        })

    def _mock_revision_understanding_check(self, prompt: str, schema: Type[T]) -> T:
        t_match = re.search(r"Topic:\s*(.+)", prompt)
        topic = t_match.group(1).strip() if t_match else "the revised topic"

        questions = [
            {
                "question_text": f"What is the fundamental architectural guarantee provided by {topic}?",
                "options": [
                    f"Deterministic execution and bounded response latency for {topic}",
                    "Arbitrary instruction scheduling without clock synchronization",
                    "Hardware bypass without register state saving",
                    "Indefinite polling loops without interrupts"
                ],
                "correct_answer": f"Deterministic execution and bounded response latency for {topic}",
                "explanation": f"{topic} is defined in university engineering curricula by its deterministic latency bounds."
            },
            {
                "question_text": f"When configuring operational parameters for {topic}, which factor is critical?",
                "options": [
                    f"Setting appropriate priority thresholds and control registers for {topic}",
                    "Disabling all system power buses entirely",
                    "Ignoring clock prescaler specifications",
                    "Using uninitialized volatile pointers"
                ],
                "correct_answer": f"Setting appropriate priority thresholds and control registers for {topic}",
                "explanation": f"Proper threshold configuration prevents priority inversion and timing races in {topic}."
            }
        ]
        emph_m = re.search(r"QUESTION_EMPHASIS:\s*([a-z_]+)", prompt)
        instr_m = re.search(r"STUDENT_INSTRUCTION:\s*(.+)", prompt)
        emphasis_val = emph_m.group(1).strip() if emph_m else "balanced"
        custom_instr = instr_m.group(1).strip()[:120] if instr_m else ""
        if emphasis_val != "balanced" or custom_instr:
            suffix_parts = []
            if emphasis_val != "balanced":
                suffix_parts.append(f"Emphasis: {emphasis_val}")
            if custom_instr:
                suffix_parts.append(f"Instruction: {custom_instr}")
            suffix = " | ".join(suffix_parts)
            for q in questions:
                q["explanation"] = f"{q.get('explanation', '')} [{suffix}]".strip()

        return schema.model_validate({"questions": questions})

    def _mock_revision_practice(self, prompt: str, schema: Type[T]) -> T:
        t_match = re.search(r"Topic:\s*(.+)", prompt)
        topic = t_match.group(1).strip() if t_match else "the practice topic"

        questions = [
            {
                "slot_index": 1,
                "question_type": "mcq",
                "marks": 2,
                "question_text": f"Which parameter primarily dictates operational timing in {topic}?",
                "options": [
                    f"Clock frequency and prescaler settings in {topic}",
                    "Random external electromagnetic noise",
                    "Chassis thermal dissipation coefficients",
                    "Compiler binary filename length"
                ],
                "correct_answer": f"Clock frequency and prescaler settings in {topic}",
                "explanation": f"Clock and prescaler registers define the exact period and state transitions of {topic}."
            },
            {
                "slot_index": 2,
                "question_type": "short_answer",
                "marks": 4,
                "question_text": f"Explain how {topic} resolves concurrent execution requests and maintains state integrity.",
                "options": None,
                "correct_answer": f"{topic} utilizes hardware priority arbitration and state stack preservation to resolve concurrent execution requests.",
                "explanation": f"Priority arbitration deterministically decides execution order, while stacking preserves the execution context.",
                "rubric": [{"criterion": "Priority arbitration", "marks": 2}, {"criterion": "State preservation", "marks": 2}]
            },
            {
                "slot_index": 3,
                "question_type": "numerical",
                "marks": 4,
                "question_text": f"Given a base clock of 16 MHz and a prescaler of 4 for {topic}, calculate the resulting operational frequency in MHz.",
                "options": None,
                "correct_answer": "4.0 MHz",
                "explanation": "Resulting frequency = Base Clock / Prescaler = 16 MHz / 4 = 4.0 MHz.",
                "numerical_data": {"exact_value": 4.0, "tolerance": 0.05, "unit": "MHz"}
            }
        ]
        emph_m = re.search(r"QUESTION_EMPHASIS:\s*([a-z_]+)", prompt)
        instr_m = re.search(r"STUDENT_INSTRUCTION:\s*(.+)", prompt)
        emphasis_val = emph_m.group(1).strip() if emph_m else "balanced"
        custom_instr = instr_m.group(1).strip()[:120] if instr_m else ""
        if emphasis_val != "balanced" or custom_instr:
            suffix_parts = []
            if emphasis_val != "balanced":
                suffix_parts.append(f"Emphasis: {emphasis_val}")
            if custom_instr:
                suffix_parts.append(f"Instruction: {custom_instr}")
            suffix = " | ".join(suffix_parts)
            for q in questions:
                q["explanation"] = f"{q.get('explanation', '')} [{suffix}]".strip()

        return schema.model_validate({"questions": questions})



class RouterBackedLLMClient(LLMClient):
    """Bridge adapter allowing existing business services to seamlessly use
    the centralized AIRouter multi-provider foundation.
    """

    async def generate_text(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        from app.services.ai.router import AIRouter
        text, _meta = await AIRouter.generate_text(system_prompt, user_prompt, **kwargs)
        return text

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        **kwargs
    ) -> T:
        from app.services.ai.router import AIRouter
        obj, _meta = await AIRouter.generate_structured(
            system_prompt, user_prompt, response_schema, **kwargs
        )
        return obj

    async def generate_text_with_meta(
        self,
        system_prompt: str,
        user_prompt: str,
        **kwargs
    ) -> Tuple[str, Any]:
        from app.services.ai.router import AIRouter
        return await AIRouter.generate_text(system_prompt, user_prompt, **kwargs)

    async def generate_structured_with_meta(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        **kwargs
    ) -> Tuple[T, Any]:
        from app.services.ai.router import AIRouter
        return await AIRouter.generate_structured(
            system_prompt, user_prompt, response_schema, **kwargs
        )


_llm_client_instance: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    global _llm_client_instance
    if _llm_client_instance is not None:
        return _llm_client_instance

    _llm_client_instance = RouterBackedLLMClient()
    return _llm_client_instance


def reset_llm_client() -> None:
    """Resets the cached LLM client instance so changes in settings/API keys take immediate effect."""
    global _llm_client_instance
    _llm_client_instance = None


def set_llm_client(client: LLMClient) -> None:
    """Allows dependency injection of custom/mock LLMClient in tests."""
    global _llm_client_instance
    _llm_client_instance = client

