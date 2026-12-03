import { apiRequest } from "./client"
import { useAuthStore } from "@/stores/authStore"

export interface PYQTopicMapping {
  id: number
  pyq_question_id: number
  unit_id: number | null
  unit_title: string | null
  topic_id: number | null
  topic_title: string | null
  is_primary: boolean
  mapping_status: string
  evidence_reason: string | null
  source: string
}

export interface PYQSuggestedAnswer {
  answer_style: string
  summary: string
  key_points: string[]
  full_answer: string
  formulas_used: string[]
  diagram_note?: string | null
  insufficient_data: boolean
  insufficient_data_reason?: string | null
}

export type ResourceType =
  | "previous_year_paper"
  | "teacher_question_bank"
  | "important_questions"
  | "model_paper"
  | "assignment"
  | "other_practice"

export interface PYQQuestion {
  id: number
  paper_id: number
  paper_title?: string | null
  resource_type: ResourceType | string
  teacher_or_source?: string | null
  exam_year?: number | null
  exam_session?: string | null
  subject_id: number
  choice_group_id?: number | null
  question_number: string
  parent_question_number?: string | null
  original_text: string
  marks?: number | null
  source_page?: number | null
  source_excerpt?: string | null
  question_type: string
  is_compulsory: boolean
  has_diagram_dependency: boolean
  missing_context_reason?: string | null
  is_out_of_syllabus: boolean
  extraction_confidence: string
  mapping_status: string
  student_confirmed: boolean
  mappings: PYQTopicMapping[]
  has_saved_answer: boolean
  suggested_answer?: PYQSuggestedAnswer | null
  answer_provenance?: string | null
  answer_provider?: string | null
  answer_model?: string | null
  answer_is_edited?: boolean
  answer_source_type?: string | null
  practice_attempts_count?: number
  duplicate_count: number
}

export interface PYQChoiceGroup {
  id: number
  paper_id: number
  group_label: string
  instruction_text?: string | null
  rule_type: string
  required_count?: number | null
  offered_count?: number | null
  marks_per_question?: number | null
  attainable_marks?: number | null
  is_ambiguous: boolean
}

export interface PYQPaperSummary {
  id: number
  subject_id: number
  title: string
  resource_type: ResourceType | string
  source_description?: string | null
  teacher_or_source?: string | null
  original_filename?: string | null
  source_type: string
  page_count: number
  exam_year?: number | null
  semester?: string | null
  exam_session?: string | null
  institution?: string | null
  course_branch?: string | null
  subject_code?: string | null
  max_attainable_marks?: number | null
  total_offered_marks?: number | null
  compulsory_marks?: number | null
  optional_marks?: number | null
  extraction_status: string
  extraction_completeness?: string | null
  extraction_gaps?: string[]
  review_status: string
  error_message?: string | null
  provenance: string
  question_count: number
  confirmed_question_count: number
  created_at: string
  updated_at: string
}

export interface PYQPaperDetail extends PYQPaperSummary {
  raw_text_excerpt?: string | null
  choice_groups: PYQChoiceGroup[]
  questions: PYQQuestion[]
}

export interface TopicFrequencyItem {
  topic_id: number
  topic_title: string
  unit_id: number
  unit_title: string
  occurrence_count: number
  distinct_paper_count: number
  total_confirmed_papers: number
  historical_paper_frequency_pct: number
  attributed_marks: number
}

export interface PYQAnalyticsResponse {
  subject_id: number
  confirmed_papers_count: number
  unconfirmed_papers_count: number
  confirmed_questions_count: number
  compulsory_questions_count: number
  optional_questions_count: number
  out_of_syllabus_count: number
  unmapped_count: number
  total_offered_marks_known: number
  total_attainable_marks_known: number
  unknown_marks_questions_count: number
  question_type_distribution: Record<string, number>
  marks_distribution: Record<string, number>
  year_question_counts: Record<string, number>
  topic_frequencies: TopicFrequencyItem[]
  unit_frequencies: { unit_id: number; unit_title: string; occurrence_count: number; distinct_paper_count: number; attributed_marks: number }[]
  repeated_questions: { fingerprint: string; representative_text: string; occurrence_count: number; paper_ids: number[]; exam_years: (number | null)[] }[]
  non_pyq_resources_count?: number
  non_pyq_questions_count?: number
  non_pyq_numerical_count?: number
  non_pyq_by_type?: Record<string, number>
  non_pyq_unit_coverage?: Record<string, number>
  methodology_note: string
}

export interface PYQRecommendationItem {
  topic_id: number
  topic_title: string
  unit_title: string
  historical_paper_count: number
  total_confirmed_papers: number
  historical_frequency_pct: number
  student_assessment_score?: number | null
  student_has_assessments: boolean
  category: string
  reason: string
  recommended_action: string
}

export async function uploadPYQPaperFile(formData: FormData): Promise<PYQPaperDetail> {
  const token = useAuthStore.getState().token
  const baseUrl = import.meta.env.VITE_API_URL || "/api"
  const res = await fetch(`${baseUrl}/pyqs/papers/upload`, {
    method: "POST",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: formData,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(typeof err.detail === "string" ? err.detail : JSON.stringify(err.detail))
  }
  return res.json()
}

export async function createPYQPaperFromText(payload: {
  subject_id: number
  title: string
  raw_text: string
  resource_type?: ResourceType
  source_description?: string
  teacher_or_source?: string
  exam_year?: number
  exam_session?: string
  institution?: string
}): Promise<PYQPaperDetail> {
  return apiRequest<PYQPaperDetail>("/pyqs/papers/text", { method: "POST", data: payload })
}

export async function listSubjectPYQPapers(subjectId: number): Promise<PYQPaperSummary[]> {
  return apiRequest<PYQPaperSummary[]>(`/pyqs/subject/${subjectId}/papers`, { method: "GET" })
}

export async function getPYQPaperDetail(paperId: number): Promise<PYQPaperDetail> {
  return apiRequest<PYQPaperDetail>(`/pyqs/papers/${paperId}`, { method: "GET" })
}

export async function deletePYQPaper(paperId: number): Promise<{ ok: boolean }> {
  return apiRequest<{ ok: boolean }>(`/pyqs/papers/${paperId}`, { method: "DELETE" })
}

export async function confirmPYQPaper(paperId: number): Promise<PYQPaperDetail> {
  return apiRequest<PYQPaperDetail>(`/pyqs/papers/${paperId}/confirm`, { method: "POST" })
}

export async function updatePYQQuestion(questionId: number, data: Partial<PYQQuestion>): Promise<PYQQuestion> {
  return apiRequest<PYQQuestion>(`/pyqs/questions/${questionId}`, { method: "PUT", data })
}

export async function updatePYQQuestionMappings(
  questionId: number,
  data: { is_out_of_syllabus: boolean; mappings: Array<{ unit_id?: number | null; topic_id?: number | null; is_primary: boolean; mapping_status: string }> }
): Promise<PYQQuestion> {
  return apiRequest<PYQQuestion>(`/pyqs/questions/${questionId}/mappings`, { method: "PUT", data })
}

export async function addPYQQuestion(
  paperId: number,
  data: {
    question_number: string
    original_text: string
    marks?: number
    question_type?: string
    has_diagram_dependency?: boolean
    missing_context_reason?: string
  }
): Promise<PYQQuestion> {
  return apiRequest<PYQQuestion>(`/pyqs/papers/${paperId}/questions`, { method: "POST", data })
}

export async function generatePYQSuggestedAnswer(
  questionId: number,
  answerStyle = "five_mark",
  regenerate = false,
  customInstruction?: string
): Promise<PYQQuestion> {
  return apiRequest<PYQQuestion>(`/pyqs/questions/${questionId}/answer`, {
    method: "POST",
    data: { answer_style: answerStyle, regenerate, custom_instruction: customInstruction || null },
  })
}

export async function planBulkPYQAnswers(payload: {
  subject_id: number
  question_ids: number[]
  answer_style?: string
  regenerate?: boolean
  custom_instruction?: string
}): Promise<{
  total_selected: number
  eligible_count: number
  reused_saved_count: number
  skipped_missing_context_count: number
  skipped_edited_count: number
  new_generation_count: number
  estimated_calls: number
  estimated_tokens: number
  warnings: string[]
}> {
  return apiRequest("/pyqs/answers/bulk-plan", { method: "POST", data: payload })
}

export async function executeBulkPYQAnswers(payload: {
  subject_id: number
  question_ids: number[]
  answer_style?: string
  regenerate?: boolean
  custom_instruction?: string
}): Promise<{
  status: string
  total_selected: number
  completed_count: number
  reused_count: number
  skipped_count: number
  failed_count: number
  remaining_question_ids: number[]
  warnings: string[]
}> {
  return apiRequest("/pyqs/answers/bulk-generate", { method: "POST", data: payload })
}

export async function fetchPYQAnalytics(subjectId: number): Promise<PYQAnalyticsResponse> {
  return apiRequest<PYQAnalyticsResponse>(`/pyqs/subject/${subjectId}/analytics`, { method: "GET" })
}

export async function fetchPYQRecommendations(subjectId: number): Promise<PYQRecommendationItem[]> {
  return apiRequest<PYQRecommendationItem[]>(`/pyqs/subject/${subjectId}/recommendations`, { method: "GET" })
}

export async function fetchPYQQuestionBank(subjectId: number, params?: {
  resourceType?: string
  paperId?: number
  unitId?: number
  topicId?: number
  marks?: number
  repeatedOnly?: boolean
  hasAnswer?: boolean
  missingContext?: boolean
  search?: string
}): Promise<{ items: PYQQuestion[]; total: number; has_more: boolean }> {
  const qs = new URLSearchParams()
  if (params?.resourceType) qs.set("resource_type", params.resourceType)
  if (params?.paperId) qs.set("paper_id", String(params.paperId))
  if (params?.unitId) qs.set("unit_id", String(params.unitId))
  if (params?.topicId) qs.set("topic_id", String(params.topicId))
  if (params?.marks) qs.set("marks", String(params.marks))
  if (params?.repeatedOnly) qs.set("repeated_only", "true")
  if (params?.hasAnswer !== undefined) qs.set("has_answer", String(params.hasAnswer))
  if (params?.missingContext !== undefined) qs.set("missing_context", String(params.missingContext))
  if (params?.search) qs.set("search", params.search)
  const q = qs.toString()
  return apiRequest(`/pyqs/subject/${subjectId}/bank${q ? `?${q}` : ""}`, { method: "GET" })
}

export async function createPYQPracticeTest(
  subjectId: number,
  questionIds: number[],
  title?: string,
  practiceMode: "source_questions" | "ai_generated_guided" = "source_questions",
  defaultMarksPerQuestion = 5
): Promise<{ test_id: number; title: string }> {
  return apiRequest("/pyqs/practice", {
    method: "POST",
    data: {
      subject_id: subjectId,
      question_ids: questionIds,
      title,
      practice_mode: practiceMode,
      default_marks_per_question: defaultMarksPerQuestion,
    },
  })
}
