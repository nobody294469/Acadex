import { apiRequest } from "./client"
import type { GroundingMode, SourceCitation } from "./studyMaterials"
import { useAuthStore } from "@/stores/authStore"

const BASE_URL = import.meta.env.VITE_API_URL || "/api"

export type ScopeType = "single_topic" | "multi_topic" | "unit" | "subject"
export type MaterialType = "learn_guide" | "notes_guide"
export type StudyPurpose =
  | "learn_from_scratch"
  | "exam_prep"
  | "quick_revision"
  | "problem_solving"
  | "custom"
export type DetailLevel = "concise" | "standard" | "comprehensive"
export type ReuseStrategy = "reuse_compatible" | "generate_missing" | "regenerate_all"

export interface GenerationScopeInput {
  scope_type: ScopeType
  unit_id?: number | null
  topic_ids: number[]
  exclude_supplementary?: boolean
}

export interface StudyGuideCreateRequest {
  subject_id: number
  material_type: MaterialType
  scope: GenerationScopeInput
  study_purpose: StudyPurpose
  format_or_mode: string
  detail_level: DetailLevel
  study_time_minutes?: number | null
  custom_instruction?: string | null
  reuse_strategy: ReuseStrategy
  title?: string | null
  grounding_mode?: GroundingMode
  selected_material_ids?: number[] | null
}

export interface TopicContentBlock {
  topic_id: number
  topic_title: string
  explanation: string
  definitions: string[]
  formulas: string[]
  examples: string[]
  common_mistakes: string[]
  key_points: string[]
}

export interface ComparisonTable {
  headers: string[]
  rows: string[][]
}

export interface StudyGuideSectionContent {
  section_title: string
  overview: string
  topic_blocks: TopicContentBlock[]
  comparison_table?: ComparisonTable | null
  exam_guidance?: string | null
}

export interface PlannedSectionInfo {
  section_order: number
  unit_id: number
  unit_title: string
  title: string
  topic_ids: number[]
  topic_titles: string[]
  action: "reuse" | "generate"
  compatible_source_type?: string | null
  compatible_source_id?: number | null
}

export interface GenerationPreviewResponse {
  subject_id: number
  subject_name: string
  scope_type: ScopeType
  scope_summary: string
  units_count: number
  topics_count: number
  material_type: MaterialType
  study_purpose: StudyPurpose
  format_or_mode: string
  detail_level: DetailLevel
  time_adaptation_note: string
  reusable_sections_count: number
  new_generation_sections_count: number
  planned_sections: PlannedSectionInfo[]
  estimated_calls: number
  estimated_tokens: number
  may_pause_for_quota: boolean
  usage_allowance_summary: string
  warnings: string[]
}

export interface StudyGuideSectionRead {
  id: number
  guide_id: number
  unit_id?: number | null
  unit_title: string
  section_order: number
  title: string
  topic_ids: number[]
  topic_titles: string[]
  status: string
  content?: StudyGuideSectionContent | null
  source_note_id?: number | null
  source_learning_session_id?: number | null
  is_edited: boolean
  provenance: string
  provider?: string | null
  model?: string | null
  error_message?: string | null
  created_at: string
  updated_at: string
}

export interface GenerationJobRead {
  id: number
  guide_id: number
  status: string
  call_budget: number
  calls_used: number
  token_budget: number
  tokens_used: number
  reused_sections: number
  completed_sections: number
  total_sections: number
  cancel_requested: boolean
  error_message?: string | null
  created_at: string
  updated_at: string
}

export interface StudyGuideSummaryRead {
  id: number
  subject_id: number
  material_type: MaterialType
  title: string
  scope_type: ScopeType
  study_purpose: StudyPurpose
  format_or_mode: string
  detail_level: DetailLevel
  study_time_minutes?: number | null
  status: string
  total_sections: number
  completed_sections: number
  is_edited: boolean
  provenance: string
  provider?: string | null
  model?: string | null
  grounding_mode?: GroundingMode
  selected_material_ids?: number[]
  citations?: SourceCitation[]
  grounding_warnings?: string[]
  unit_ids?: number[]
  topic_ids?: number[]
  created_at: string
  updated_at: string
}

export interface StudyGuideDetailRead extends StudyGuideSummaryRead {
  scope_snapshot: Record<string, unknown>
  custom_instruction?: string | null
  sections: StudyGuideSectionRead[]
  latest_job?: GenerationJobRead | null
}

export interface StudyGuideMessageRead {
  id: number
  guide_id: number
  section_id?: number | null
  topic_id?: number | null
  role: string
  action_type?: string | null
  content: string
  provenance: string
  provider?: string | null
  model?: string | null
  created_at: string
}

export const studyGuidesApi = {
  previewPlan: (req: StudyGuideCreateRequest): Promise<GenerationPreviewResponse> =>
    apiRequest("/study-guides/preview", { method: "POST", data: req }),

  generateGuide: (req: StudyGuideCreateRequest): Promise<StudyGuideDetailRead> =>
    apiRequest("/study-guides/generate", { method: "POST", data: req }),

  listGuides: (subjectId: number, materialType?: MaterialType): Promise<StudyGuideSummaryRead[]> =>
    apiRequest(`/study-guides/subject/${subjectId}${materialType ? `?material_type=${materialType}` : ""}`, {
      method: "GET",
    }),

  getGuide: (guideId: number): Promise<StudyGuideDetailRead> =>
    apiRequest(`/study-guides/${guideId}`, { method: "GET" }),

  resumeGuide: (guideId: number): Promise<StudyGuideDetailRead> =>
    apiRequest(`/study-guides/${guideId}/resume`, { method: "POST" }),

  cancelGuide: (guideId: number): Promise<StudyGuideDetailRead> =>
    apiRequest(`/study-guides/${guideId}/cancel`, { method: "POST" }),

  updateSection: (
    guideId: number,
    sectionId: number,
    payload: { title?: string; content: StudyGuideSectionContent }
  ): Promise<StudyGuideSectionRead> =>
    apiRequest(`/study-guides/${guideId}/sections/${sectionId}`, { method: "PUT", data: payload }),

  regenerateSection: (guideId: number, sectionId: number): Promise<StudyGuideSectionRead> =>
    apiRequest(`/study-guides/${guideId}/sections/${sectionId}/regenerate`, { method: "POST" }),

  deleteGuide: (guideId: number): Promise<{ ok: boolean }> =>
    apiRequest(`/study-guides/${guideId}`, { method: "DELETE" }),

  listMessages: (guideId: number): Promise<StudyGuideMessageRead[]> =>
    apiRequest(`/study-guides/${guideId}/messages`, { method: "GET" }),

  askFollowUp: (
    guideId: number,
    payload: {
      section_id?: number | null
      topic_id?: number | null
      question: string
      action_type?: string
    }
  ): Promise<StudyGuideMessageRead> =>
    apiRequest(`/study-guides/${guideId}/follow-up`, { method: "POST", data: payload }),

  openPrintExport: async (guideId: number): Promise<void> => {
    const token = useAuthStore.getState().token
    const res = await fetch(`${BASE_URL}/study-guides/${guideId}/export-html`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) throw new Error("Unable to export study guide.")
    const html = await res.text()
    const blob = new Blob([html], { type: "text/html;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    window.open(url, "_blank", "noopener,noreferrer")
  },
}
