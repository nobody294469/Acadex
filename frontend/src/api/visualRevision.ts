import { apiRequest } from "./client"
import type { GroundingMode, SourceCitation } from "./studyMaterials"
import { useAuthStore } from "@/stores/authStore"

export type VisualFormat =
  | "quick_infographic"
  | "handwritten_sheet"
  | "mind_map"
  | "flowchart"
  | "formula_sheet"
  | "comparison_sheet"
  | "solved_example"
  | "exam_ready_sheet"

export type DetailLevel = "last_minute" | "standard" | "comprehensive"
export type VisualTheme =
  | "academic_infographic"
  | "notebook_handwritten"
  | "minimal_exam"
  | "dark_study"
  | "monochrome_print"
export type PageSize = "a4_portrait" | "a4_landscape" | "digital_infographic" | "mobile_card"
export type ScopeType = "topic" | "unit" | "multi_topic" | "subject"
export type LayoutHint = "full" | "half" | "highlight" | "compact"
export type PageLayoutMode = "auto" | "single_column" | "two_column" | "infographic_grid"
export type VerifiedPrimitiveID =
  | "cmos_inverter"
  | "cmos_nand_2"
  | "cmos_nor_2"
  | "processor_memory_bus"
  | "cortex_m_interrupt_flow"
  | "binary_recursion_tree"

export interface FormulaVariable {
  symbol: string
  meaning: string
  unit?: string | null
}

export interface SequenceStep {
  step_number: number
  label: string
  detail: string
}

export interface WorkedStep {
  description: string
  expression?: string | null
  intermediate_result?: string | null
}

export interface DiagramNode {
  id: string
  label: string
  node_type: "start" | "process" | "decision" | "io" | "end" | "concept"
  description?: string | null
}

export interface DiagramEdge {
  source: string
  target: string
  label?: string | null
}

export interface MindMapBranch {
  id: string
  label: string
  description?: string | null
  subtopics: string[]
}

export interface TreeNode {
  id: string
  parent_id?: string | null
  label: string
  note?: string | null
}

export interface MistakePair {
  mistake: string
  correction: string
}

export type VisualBlock =
  | { block_type: "heading"; id: string; level: number; text: string }
  | { block_type: "text"; id: string; title?: string | null; content: string }
  | { block_type: "bullet_list"; id: string; title?: string | null; items: string[] }
  | { block_type: "definition"; id: string; term: string; definition: string; context?: string | null }
  | {
      block_type: "formula"
      id: string
      title: string
      expression: string
      variables: FormulaVariable[]
      assumptions: string[]
      applicability?: string | null
      example?: string | null
    }
  | { block_type: "comparison_table"; id: string; title: string; headers: string[]; rows: string[][] }
  | {
      block_type: "numerical_table"
      id: string
      title: string
      headers: string[]
      rows: string[][]
      units_note?: string | null
      highlight_last_row?: boolean
    }
  | { block_type: "step_sequence"; id: string; title: string; steps: SequenceStep[] }
  | {
      block_type: "worked_example"
      id: string
      title: string
      problem_statement: string
      given: string[]
      required: string
      method: string
      steps: WorkedStep[]
      final_answer: string
      exam_presentation_tip?: string | null
    }
  | { block_type: "flowchart"; id: string; title: string; direction: "TD" | "LR"; nodes: DiagramNode[]; edges: DiagramEdge[] }
  | { block_type: "mind_map"; id: string; title: string; center_label: string; branches: MindMapBranch[] }
  | { block_type: "tree_diagram"; id: string; title: string; nodes: TreeNode[] }
  | { block_type: "concept_relationship"; id: string; title: string; nodes: DiagramNode[]; edges: DiagramEdge[] }
  | { block_type: "key_takeaway"; id: string; title?: string | null; points: string[] }
  | { block_type: "exam_tip"; id: string; title?: string | null; tips: string[] }
  | { block_type: "common_mistake"; id: string; title?: string | null; mistakes: MistakePair[]; layout_hint?: LayoutHint | null }
  | { block_type: "warning"; id: string; title?: string | null; message: string; layout_hint?: LayoutHint | null }
  | {
      block_type: "verified_diagram"
      id: string
      primitive_id: VerifiedPrimitiveID
      title: string
      caption?: string | null
      params?: string[]
      layout_hint?: LayoutHint | null
    }

export interface VisualRevisionPage {
  page_number: number
  page_title: string
  layout_mode?: PageLayoutMode | null
  blocks: Array<VisualBlock & { layout_hint?: LayoutHint | null }>
}

export interface VisualRevisionContent {
  schema_version: string
  title: string
  subtitle?: string | null
  visual_format: VisualFormat
  detail_level: DetailLevel
  learning_objective: string
  pages: VisualRevisionPage[]
}

export interface VisualRevisionSummary {
  id: number
  subject_id: number
  unit_id?: number | null
  scope_type: string
  selected_topic_ids: number[]
  title: string
  visual_format: VisualFormat
  detail_level: DetailLevel
  theme: VisualTheme
  page_size: PageSize
  schema_version: string
  validation_status: string
  is_edited: boolean
  provenance: string
  provider?: string | null
  model?: string | null
  grounding_mode?: GroundingMode
  selected_material_ids?: number[]
  citations?: SourceCitation[]
  grounding_warnings?: string[]
  study_purpose?: string | null
  custom_instruction?: string | null
  recommendation_reason?: string | null
  pack_id?: string | null
  created_at: string
  updated_at: string
}

export interface VisualRevisionRead extends VisualRevisionSummary {
  content: VisualRevisionContent
  original_content?: VisualRevisionContent | null
  validation_report: Record<string, unknown>
  pack_sheet_ids?: number[]
  warnings?: string[]
}

export type StudyPurposeOption =
  | "learn_from_scratch"
  | "exam_prep"
  | "quick_revision"
  | "problem_solving"
  | "custom"

export interface VisualRevisionGenerateInput {
  subject_id: number
  scope_type: ScopeType
  unit_id?: number | null
  topic_ids: number[]
  visual_format: VisualFormat | "auto"
  detail_level: DetailLevel
  theme: VisualTheme
  page_size: PageSize
  study_purpose?: StudyPurposeOption | null
  custom_instruction?: string | null
  include_context?: string[]
  grounding_mode?: GroundingMode
  selected_material_ids?: number[] | null
}

export interface VisualFormatRecommendInput {
  subject_id: number
  scope_type: ScopeType
  unit_id?: number | null
  topic_ids: number[]
  study_purpose?: StudyPurposeOption | null
}

export interface VisualFormatRecommendResponse {
  recommended_format: VisualFormat
  reason: string
  scope_summary: string
}

export async function recommendVisualFormat(
  input: VisualFormatRecommendInput
): Promise<VisualFormatRecommendResponse> {
  return apiRequest<VisualFormatRecommendResponse>("/visual-revisions/recommend-format", {
    method: "POST",
    data: input,
  })
}

export async function generateVisualRevision(input: VisualRevisionGenerateInput): Promise<VisualRevisionRead> {
  return apiRequest<VisualRevisionRead>("/visual-revisions/generate", {
    method: "POST",
    data: input,
  })
}

export async function listSubjectVisualRevisions(subjectId: number): Promise<VisualRevisionSummary[]> {
  return apiRequest<VisualRevisionSummary[]>(`/visual-revisions/subject/${subjectId}`, { method: "GET" })
}

export async function getVisualRevision(revisionId: number): Promise<VisualRevisionRead> {
  return apiRequest<VisualRevisionRead>(`/visual-revisions/${revisionId}`, { method: "GET" })
}

export async function updateVisualRevision(
  revisionId: number,
  input: { title?: string; theme?: VisualTheme; page_size?: PageSize; content?: VisualRevisionContent }
): Promise<VisualRevisionRead> {
  return apiRequest<VisualRevisionRead>(`/visual-revisions/${revisionId}`, {
    method: "PUT",
    data: input,
  })
}

export async function duplicateVisualRevision(revisionId: number): Promise<VisualRevisionRead> {
  return apiRequest<VisualRevisionRead>(`/visual-revisions/${revisionId}/duplicate`, {
    method: "POST",
  })
}

export async function deleteVisualRevision(revisionId: number): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/visual-revisions/${revisionId}`, {
    method: "DELETE",
  })
}

export async function downloadVisualRevisionExport(revisionId: number, format: "png" | "pdf", filenameBase: string): Promise<void> {
  const token = useAuthStore.getState().token
  const baseUrl = import.meta.env.VITE_API_URL || "/api"
  const res = await fetch(`${baseUrl}/visual-revisions/${revisionId}/export?format=${format}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(errText || `Export failed with status ${res.status}`)
  }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = `${filenameBase.replace(/[^a-zA-Z0-9_-]+/g, "_")}.${format}`
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
