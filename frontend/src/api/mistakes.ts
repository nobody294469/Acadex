import { apiRequest } from "./client"

export type MistakeType = "incorrect" | "partially_correct" | "unanswered"

export interface MistakeListItem {
  id: number
  student_id: number
  subject_id: number
  test_id: number
  attempt_id: number
  question_id: number
  unit_id: number
  primary_topic_id: number
  unit_title?: string
  topic_title?: string
  test_title?: string
  question_text?: string
  question_type: string
  difficulty: string
  max_marks: number
  awarded_marks: number
  marks_lost: number
  outcome: string
  mistake_type: MistakeType
  feedback_snapshot?: string
  created_at: string
}

export interface MistakeDetail extends MistakeListItem {
  student_answer?: string
  correct_answer_snapshot?: string
  reference_answer_snapshot?: string
  explanation_snapshot?: string
  missing_points: string[]
  subject_name?: string
  updated_at: string
}

export interface WeakAreaTopicItem {
  topic_id: number
  topic_title: string
  unit_id: number
  unit_title: string
  total_questions_attempted: number
  total_questions_evaluated: number
  correct_count: number
  incorrect_count: number
  partial_count: number
  unanswered_count: number
  mistake_count: number
  total_marks_available: number
  total_marks_obtained: number
  total_marks_lost: number
  accuracy_percentage: number
  score_percentage: number
  marks_lost_percentage: number
  is_weak_area: boolean
  insufficient_evidence: boolean
  reasons: string[]
}

export interface SubjectWeakAreasResponse {
  subject_id: number
  subject_name: string
  total_topics_analyzed: number
  weak_areas_count: number
  insufficient_evidence_count: number
  topics: WeakAreaTopicItem[]
}

export interface MistakeFilterParams {
  unit_id?: number
  topic_id?: number
  mistake_type?: string
  question_type?: string
}

export async function fetchSubjectMistakes(
  subjectId: number,
  filters?: MistakeFilterParams
): Promise<MistakeListItem[]> {
  const params = new URLSearchParams()
  if (filters?.unit_id) params.append("unit_id", String(filters.unit_id))
  if (filters?.topic_id) params.append("topic_id", String(filters.topic_id))
  if (filters?.mistake_type) params.append("mistake_type", filters.mistake_type)
  if (filters?.question_type) params.append("question_type", filters.question_type)

  const qs = params.toString() ? `?${params.toString()}` : ""
  return apiRequest<MistakeListItem[]>(`/subjects/${subjectId}/mistakes${qs}`, {
    method: "GET",
  })
}

export async function fetchSubjectWeakAreas(
  subjectId: number
): Promise<SubjectWeakAreasResponse> {
  return apiRequest<SubjectWeakAreasResponse>(`/subjects/${subjectId}/weak-areas`, {
    method: "GET",
  })
}

export async function fetchMistakeDetail(
  mistakeId: number
): Promise<MistakeDetail> {
  return apiRequest<MistakeDetail>(`/mistakes/${mistakeId}`, {
    method: "GET",
  })
}

export async function syncAttemptMistakes(
  attemptId: number
): Promise<{ attempt_id: number; synced_mistakes_count: number; message: string }> {
  return apiRequest(`/attempts/${attemptId}/mistakes/sync`, {
    method: "POST",
  })
}

export interface MistakeBankTopicItem {
  topic_id: number
  topic_title: string
  unit_id: number
  unit_title: string
  mistake_count: number
  tests_count: number
  last_mistake_at: string
  mistakes: MistakeListItem[]
}

export interface MistakeBankResponse {
  subject_id: number
  total_mistakes: number
  total_topics_affected: number
  topics: MistakeBankTopicItem[]
}

export async function fetchMistakeBank(subjectId: number): Promise<MistakeBankResponse> {
  return apiRequest<MistakeBankResponse>(`/subjects/${subjectId}/mistakes/bank`, {
    method: "GET",
  })
}
