import { apiRequest } from "./client"

export interface TopicProgressItem {
  topic_id: number
  unit_id: number
  subject_id: number
  title: string
  order: number
  learning_status: string
  is_marked_studied: boolean
  marked_studied_at: string | null
  has_learning_session: boolean
  has_notes: boolean
  has_revision: boolean
  has_assessments: boolean
  total_evaluated_questions: number
  accuracy_percentage: number | null
  score_percentage: number | null
  mistake_count: number
  is_weak: boolean
  revised_since_weak_eval: boolean
  evidence_level?: "unassessed" | "insufficient_evidence" | "assessed" | string
  revision_due?: boolean
  revision_due_reason?: string | null
  improvement_status?: string
  last_revised_at: string | null
  last_activity_at: string | null
}

export interface UnitProgressSummary {
  unit_id: number
  subject_id: number
  title: string
  order: number
  total_topics: number
  studied_topics: number
  practiced_topics: number
  proficient_topics: number
  needs_revision_topics: number
  not_started_topics: number
  coverage_percentage: number
  has_assessments: boolean
  assessment_proficiency_percentage: number | null
  topics: TopicProgressItem[]
}

export interface SubjectProgressSummary {
  subject_id: number
  name: string
  description: string | null
  total_units: number
  total_topics: number
  studied_topics: number
  practiced_topics: number
  proficient_topics: number
  needs_revision_topics: number
  not_started_topics: number
  coverage_percentage: number
  has_assessments: boolean
  assessment_proficiency_percentage: number | null
  completed_tests_count: number
  weak_topics_count: number
  open_mistakes_count: number
  assessed_topics_count?: number
  unassessed_topics_count?: number
  topics_due_for_revision_count?: number
  incomplete_resources_count?: number
  last_activity_at: string | null
  units: UnitProgressSummary[]
  recommendations?: StudyRecommendationItem[]
}

export interface ContinueLearningItem {
  subject_id: number
  subject_name: string
  unit_id: number | null
  unit_title: string | null
  topic_id: number | null
  topic_title: string | null
  test_id: number | null
  attempt_id: number | null
  action_type: string
  target_tab: string
  label: string
  reason: string
  timestamp: string | null
}

export interface WeakTopicAlertItem {
  topic_id: number
  topic_title: string
  unit_id: number
  unit_title: string
  subject_id: number
  subject_name: string
  score_percentage: number
  accuracy_percentage: number
  mistake_count: number
  total_evaluated_questions: number
  weak_reasons: string[]
  revised_since_weak_eval: boolean
  recommended_action: string
}

export interface StudyRecommendationItem {
  recommendation_id: string
  priority: number
  category: string
  title: string
  reason: string
  subject_id: number | null
  subject_name: string | null
  unit_id: number | null
  topic_id: number | null
  test_id: number | null
  target_tab: string
  cta_label: string
  estimated_minutes: number
}

export interface RecentExamPoint {
  test_id: number
  attempt_id: number
  test_title: string
  subject_id: number
  subject_name: string
  difficulty: string
  percentage: number
  obtained_marks: number
  total_marks: number
  evaluated_at: string
}

export interface ExamAnalyticsSummary {
  total_completed_tests: number
  total_attempts: number
  average_percentage: number | null
  best_percentage: number | null
  latest_percentage: number | null
  score_trend: "improving" | "declining" | "stable" | "insufficient_data"
  recent_exams: RecentExamPoint[]
  difficulty_breakdown: Record<string, number>
  subject_averages: Record<string, number>
}

export interface ActivityTimelineItem {
  id: string
  activity_type: string
  title: string
  description: string | null
  subject_id: number | null
  subject_name: string | null
  unit_id: number | null
  topic_id: number | null
  entity_type: string | null
  entity_id: number | null
  source_origin: string
  timestamp: string
}

export interface PaginatedActivityResponse {
  items: ActivityTimelineItem[]
  total: number
  limit: number
  offset: number
  has_more: boolean
}

export interface DashboardOverviewResponse {
  student_name: string
  total_subjects: number
  total_topics: number
  studied_topics: number
  overall_coverage_percentage: number
  has_any_assessments: boolean
  overall_assessment_percentage: number | null
  total_completed_tests: number
  total_weak_topics: number
  continue_learning: ContinueLearningItem | null
  subjects: SubjectProgressSummary[]
  weak_topics: WeakTopicAlertItem[]
  recommendations: StudyRecommendationItem[]
  exam_analytics: ExamAnalyticsSummary
  recent_activity: ActivityTimelineItem[]
}

export async function fetchDashboardOverview(): Promise<DashboardOverviewResponse> {
  return apiRequest<DashboardOverviewResponse>("/dashboard/overview", { method: "GET" })
}

export async function fetchSubjectProgress(subjectId: number): Promise<SubjectProgressSummary> {
  return apiRequest<SubjectProgressSummary>(`/dashboard/subjects/${subjectId}/progress`, { method: "GET" })
}

export async function fetchStudentActivity(params?: {
  subjectId?: number
  limit?: number
  offset?: number
}): Promise<PaginatedActivityResponse> {
  const query = new URLSearchParams()
  if (params?.subjectId !== undefined) query.set("subject_id", String(params.subjectId))
  if (params?.limit !== undefined) query.set("limit", String(params.limit))
  if (params?.offset !== undefined) query.set("offset", String(params.offset))
  const qs = query.toString()
  return apiRequest<PaginatedActivityResponse>(`/dashboard/activity${qs ? `?${qs}` : ""}`, { method: "GET" })
}

export async function toggleTopicStudied(topicId: number, studied: boolean): Promise<{
  topic_id: number
  learning_status: string
  is_marked_studied: boolean
  marked_studied_at: string | null
}> {
  return apiRequest(`/dashboard/topics/${topicId}/studied`, {
    method: "POST",
    data: { studied },
  })
}
