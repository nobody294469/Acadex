from datetime import datetime
from typing import Annotated, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field

VisualFormat = Literal[
    "quick_infographic",
    "handwritten_sheet",
    "mind_map",
    "flowchart",
    "formula_sheet",
    "comparison_sheet",
    "solved_example",
    "exam_ready_sheet",
]

DetailLevel = Literal["last_minute", "standard", "comprehensive"]

VisualTheme = Literal[
    "academic_infographic",
    "notebook_handwritten",
    "minimal_exam",
    "dark_study",
    "monochrome_print",
]

PageSize = Literal["a4_portrait", "a4_landscape", "digital_infographic", "mobile_card"]
ScopeType = Literal["topic", "unit", "multi_topic", "subject"]
LayoutHint = Literal["full", "half", "highlight", "compact"]
PageLayoutMode = Literal["auto", "single_column", "two_column", "infographic_grid"]
VerifiedPrimitiveID = Literal[
    "cmos_inverter",
    "cmos_nand_2",
    "cmos_nor_2",
    "processor_memory_bus",
    "cortex_m_interrupt_flow",
    "binary_recursion_tree",
]


class FormulaVariable(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=40)
    meaning: str = Field(..., min_length=1, max_length=200)
    unit: Optional[str] = Field(default=None, max_length=40)


class SequenceStep(BaseModel):
    step_number: int = Field(..., ge=1, le=30)
    label: str = Field(..., min_length=1, max_length=120)
    detail: str = Field(..., min_length=1, max_length=500)


class WorkedStep(BaseModel):
    description: str = Field(..., min_length=1, max_length=300)
    expression: Optional[str] = Field(default=None, max_length=400)
    intermediate_result: Optional[str] = Field(default=None, max_length=200)


class DiagramNode(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    label: str = Field(..., min_length=1, max_length=120)
    node_type: Literal["start", "process", "decision", "io", "end", "concept"] = "process"
    description: Optional[str] = Field(default=None, max_length=200)


class DiagramEdge(BaseModel):
    source: str = Field(..., min_length=1, max_length=40)
    target: str = Field(..., min_length=1, max_length=40)
    label: Optional[str] = Field(default=None, max_length=60)


class MindMapBranch(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    label: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=200)
    subtopics: List[str] = Field(default_factory=list, max_length=8)


class TreeNode(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    parent_id: Optional[str] = Field(default=None, max_length=40)
    label: str = Field(..., min_length=1, max_length=100)
    note: Optional[str] = Field(default=None, max_length=160)


class MistakePair(BaseModel):
    mistake: str = Field(..., min_length=1, max_length=240)
    correction: str = Field(..., min_length=1, max_length=240)


# --- Discriminated Block Types ---

class HeadingBlock(BaseModel):
    block_type: Literal["heading"] = "heading"
    id: str = Field(..., min_length=1, max_length=60)
    level: int = Field(default=2, ge=1, le=3)
    text: str = Field(..., min_length=1, max_length=160)
    layout_hint: Optional[LayoutHint] = None


class TextBlock(BaseModel):
    block_type: Literal["text"] = "text"
    id: str = Field(..., min_length=1, max_length=60)
    title: Optional[str] = Field(default=None, max_length=120)
    content: str = Field(..., min_length=1, max_length=1500)
    layout_hint: Optional[LayoutHint] = None


class BulletListBlock(BaseModel):
    block_type: Literal["bullet_list"] = "bullet_list"
    id: str = Field(..., min_length=1, max_length=60)
    title: Optional[str] = Field(default=None, max_length=120)
    items: List[str] = Field(..., min_length=1, max_length=15)
    layout_hint: Optional[LayoutHint] = None


class DefinitionBlock(BaseModel):
    block_type: Literal["definition"] = "definition"
    id: str = Field(..., min_length=1, max_length=60)
    term: str = Field(..., min_length=1, max_length=120)
    definition: str = Field(..., min_length=1, max_length=600)
    context: Optional[str] = Field(default=None, max_length=240)
    layout_hint: Optional[LayoutHint] = None


class FormulaBlock(BaseModel):
    block_type: Literal["formula"] = "formula"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    expression: str = Field(..., min_length=1, max_length=500)
    variables: List[FormulaVariable] = Field(default_factory=list, max_length=12)
    assumptions: List[str] = Field(default_factory=list, max_length=8)
    applicability: Optional[str] = Field(default=None, max_length=240)
    example: Optional[str] = Field(default=None, max_length=300)
    layout_hint: Optional[LayoutHint] = None


class ComparisonTableBlock(BaseModel):
    block_type: Literal["comparison_table"] = "comparison_table"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    headers: List[str] = Field(..., min_length=2, max_length=8)
    rows: List[List[str]] = Field(..., min_length=1, max_length=20)
    layout_hint: Optional[LayoutHint] = None


class NumericalTableBlock(BaseModel):
    block_type: Literal["numerical_table"] = "numerical_table"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    headers: List[str] = Field(..., min_length=2, max_length=10)
    rows: List[List[str]] = Field(..., min_length=1, max_length=25)
    units_note: Optional[str] = Field(default=None, max_length=160)
    highlight_last_row: bool = False
    layout_hint: Optional[LayoutHint] = None


class StepSequenceBlock(BaseModel):
    block_type: Literal["step_sequence"] = "step_sequence"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    steps: List[SequenceStep] = Field(..., min_length=1, max_length=15)
    layout_hint: Optional[LayoutHint] = None


class WorkedExampleBlock(BaseModel):
    block_type: Literal["worked_example"] = "worked_example"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=140)
    problem_statement: str = Field(..., min_length=1, max_length=800)
    given: List[str] = Field(default_factory=list, max_length=10)
    required: str = Field(..., min_length=1, max_length=240)
    method: str = Field(..., min_length=1, max_length=240)
    steps: List[WorkedStep] = Field(..., min_length=1, max_length=12)
    final_answer: str = Field(..., min_length=1, max_length=240)
    exam_presentation_tip: Optional[str] = Field(default=None, max_length=240)
    layout_hint: Optional[LayoutHint] = None


class FlowchartBlock(BaseModel):
    block_type: Literal["flowchart"] = "flowchart"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    direction: Literal["TD", "LR"] = "TD"
    nodes: List[DiagramNode] = Field(..., min_length=2, max_length=20)
    edges: List[DiagramEdge] = Field(..., min_length=1, max_length=30)
    layout_hint: Optional[LayoutHint] = None


class MindMapBlock(BaseModel):
    block_type: Literal["mind_map"] = "mind_map"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    center_label: str = Field(..., min_length=1, max_length=100)
    branches: List[MindMapBranch] = Field(..., min_length=2, max_length=8)
    layout_hint: Optional[LayoutHint] = None


class TreeDiagramBlock(BaseModel):
    block_type: Literal["tree_diagram"] = "tree_diagram"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    nodes: List[TreeNode] = Field(..., min_length=2, max_length=20)
    layout_hint: Optional[LayoutHint] = None


class ConceptRelationshipBlock(BaseModel):
    block_type: Literal["concept_relationship"] = "concept_relationship"
    id: str = Field(..., min_length=1, max_length=60)
    title: str = Field(..., min_length=1, max_length=120)
    nodes: List[DiagramNode] = Field(..., min_length=2, max_length=15)
    edges: List[DiagramEdge] = Field(..., min_length=1, max_length=25)
    layout_hint: Optional[LayoutHint] = None


class KeyTakeawayBlock(BaseModel):
    block_type: Literal["key_takeaway"] = "key_takeaway"
    id: str = Field(..., min_length=1, max_length=60)
    title: Optional[str] = Field(default="Key Takeaways", max_length=120)
    points: List[str] = Field(..., min_length=1, max_length=10)
    layout_hint: Optional[LayoutHint] = None


class ExamTipBlock(BaseModel):
    block_type: Literal["exam_tip"] = "exam_tip"
    id: str = Field(..., min_length=1, max_length=60)
    title: Optional[str] = Field(default="Exam Tips", max_length=120)
    tips: List[str] = Field(..., min_length=1, max_length=10)
    layout_hint: Optional[LayoutHint] = None


class CommonMistakeBlock(BaseModel):
    block_type: Literal["common_mistake"] = "common_mistake"
    id: str = Field(..., min_length=1, max_length=60)
    title: Optional[str] = Field(default="Common Mistakes to Avoid", max_length=120)
    mistakes: List[MistakePair] = Field(..., min_length=1, max_length=10)
    layout_hint: Optional[LayoutHint] = None


class WarningBlock(BaseModel):
    block_type: Literal["warning"] = "warning"
    id: str = Field(..., min_length=1, max_length=60)
    title: Optional[str] = Field(default="Important Note", max_length=120)
    message: str = Field(..., min_length=1, max_length=400)
    layout_hint: Optional[LayoutHint] = None


class VerifiedDiagramBlock(BaseModel):
    block_type: Literal["verified_diagram"] = "verified_diagram"
    id: str = Field(..., min_length=1, max_length=60)
    primitive_id: VerifiedPrimitiveID
    title: str = Field(..., min_length=1, max_length=140)
    caption: Optional[str] = Field(default=None, max_length=300)
    params: List[str] = Field(default_factory=list)
    layout_hint: Optional[LayoutHint] = None


VisualBlock = Annotated[
    Union[
        HeadingBlock,
        TextBlock,
        BulletListBlock,
        DefinitionBlock,
        FormulaBlock,
        ComparisonTableBlock,
        NumericalTableBlock,
        StepSequenceBlock,
        WorkedExampleBlock,
        FlowchartBlock,
        MindMapBlock,
        TreeDiagramBlock,
        ConceptRelationshipBlock,
        KeyTakeawayBlock,
        ExamTipBlock,
        CommonMistakeBlock,
        WarningBlock,
        VerifiedDiagramBlock,
    ],
    Field(discriminator="block_type"),
]


class VisualRevisionPage(BaseModel):
    page_number: int = Field(..., ge=1, le=20)
    page_title: str = Field(..., min_length=1, max_length=140)
    layout_mode: Optional[PageLayoutMode] = "auto"
    blocks: List[VisualBlock] = Field(..., min_length=1, max_length=25)


class VisualRevisionContent(BaseModel):
    schema_version: str = Field(default="1.0", max_length=16)
    title: str = Field(..., min_length=1, max_length=160)
    subtitle: Optional[str] = Field(default=None, max_length=240)
    visual_format: VisualFormat
    detail_level: DetailLevel = "standard"
    learning_objective: str = Field(..., min_length=1, max_length=320)
    pages: List[VisualRevisionPage] = Field(..., min_length=1, max_length=12)


# --- API Request & Response Schemas ---

class VisualRevisionGenerateRequest(BaseModel):
    subject_id: int
    scope_type: ScopeType = "topic"
    unit_id: Optional[int] = None
    topic_ids: List[int] = Field(default_factory=list)
    visual_format: Union[VisualFormat, Literal["auto"]] = "auto"
    detail_level: DetailLevel = "standard"
    theme: VisualTheme = "academic_infographic"
    page_size: PageSize = "a4_portrait"
    study_purpose: Optional[
        Literal["learn_from_scratch", "exam_prep", "quick_revision", "problem_solving", "custom"]
    ] = None
    custom_instruction: Optional[str] = Field(default=None, max_length=500)
    include_context: List[Literal["syllabus", "learn", "notes", "mistakes", "weak_areas", "revision"]] = Field(
        default_factory=lambda: ["syllabus", "notes", "weak_areas"]
    )
    grounding_mode: Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"] = "syllabus_only"
    selected_material_ids: Optional[List[int]] = None


class VisualFormatRecommendRequest(BaseModel):
    subject_id: int
    scope_type: ScopeType = "topic"
    unit_id: Optional[int] = None
    topic_ids: List[int] = Field(default_factory=list)
    study_purpose: Optional[
        Literal["learn_from_scratch", "exam_prep", "quick_revision", "problem_solving", "custom"]
    ] = None


class VisualFormatRecommendResponse(BaseModel):
    recommended_format: VisualFormat
    reason: str
    scope_summary: str


class VisualRevisionUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    theme: Optional[VisualTheme] = None
    page_size: Optional[PageSize] = None
    content: Optional[VisualRevisionContent] = None


class VisualRevisionSummary(BaseModel):
    id: int
    subject_id: int
    unit_id: Optional[int] = None
    scope_type: str
    selected_topic_ids: List[int] = []
    title: str
    visual_format: str
    detail_level: str
    theme: str
    page_size: str
    schema_version: str
    validation_status: str
    is_edited: bool
    provenance: str
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = []
    citations: List[Dict[str, object]] = []
    grounding_warnings: List[str] = []
    study_purpose: Optional[str] = None
    custom_instruction: Optional[str] = None
    recommendation_reason: Optional[str] = None
    pack_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class VisualRevisionRead(VisualRevisionSummary):
    content: VisualRevisionContent
    original_content: Optional[VisualRevisionContent] = None
    validation_report: Dict[str, object] = {}
    pack_sheet_ids: List[int] = []
    warnings: List[str] = []
