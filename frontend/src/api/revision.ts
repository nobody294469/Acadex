import { apiRequest } from "./client"

export interface RevisionSection {
  id: number
  revision_session_id: number
  section_type: string
  title: string
  content: string
  order: number
}

export interface UnderstandingCheck {
  id: number
  question_text: string
  options: string[]
  is_answered: boolean
  student_answer?: string | null
  is_correct?: boolean | null
  correct_answer?: string | null
  explanation?: string | null
}

export interface UnderstandingCheckAnswerResponse {
  check_id: number
  student_answer: string
  is_correct: boolean
  correct_answer: string
  explanation: string
}

export interface PracticeQuestionStudent {
  id: number
  slot_index: number
  question_type: string
  marks: number
  question_text: string
  options?: string[] | null
}

export interface PracticeQuestionResult {
  id: number
  slot_index: number
  question_type: string
  marks: number
  question_text: string
  options?: string[] | null
  student_answer?: string | null
  correct_answer: string
  explanation: string
  awarded_marks: number
  max_marks: number
  outcome: string
  feedback?: string | null
}

export interface PracticeAttempt {
  id: number
  revision_session_id: number
  topic_id: number
  status: "in_progress" | "submitted"
  total_questions: number
  total_marks: number
  obtained_marks?: number | null
  percentage?: number | null
  questions: PracticeQuestionStudent[]
  results?: PracticeQuestionResult[] | null
}

export interface RevisionSession {
  id: number
  student_id: number
  subject_id: number
  unit_id: number
  topic_id: number

  subject_name?: string | null
  unit_title?: string | null
  topic_title?: string | null

  source_type: "topic" | "weak_area" | "mistake"
  source_mistake_id?: number | null
  source_weak_area: boolean
  status: "in_progress" | "completed"

  topic_summary?: string | null
  focus_points: string[]
  mistake_patterns: string[]
  exam_tips: string[]

  sections: RevisionSection[]
  understanding_checks: UnderstandingCheck[]
  practice_attempt?: PracticeAttempt | null

  started_at: string
  completed_at?: string | null
  provenance?: string | null
  provider?: string | null
  model?: string | null
  created_at: string
}

export interface RevisionListItem {
  id: number
  subject_id: number
  unit_id: number
  topic_id: number
  topic_title?: string | null
  unit_title?: string | null
  source_type: string
  source_weak_area: boolean
  status: string
  sections_count: number
  started_at: string
  completed_at?: string | null
}

export interface RevisionCreatePayload {
  topic_id: number
  source_type?: string
  source_mistake_id?: number | null
}

export async function createRevisionSession(
  subjectId: number,
  payload: RevisionCreatePayload
): Promise<RevisionSession> {
  return apiRequest<RevisionSession>(`/subjects/${subjectId}/revisions`, {
    method: "POST",
    data: payload,
  })
}

export async function listSubjectRevisions(
  subjectId: number
): Promise<RevisionListItem[]> {
  return apiRequest<RevisionListItem[]>(`/subjects/${subjectId}/revisions`)
}

export async function getRevisionSession(
  revisionId: number
): Promise<RevisionSession> {
  return apiRequest<RevisionSession>(`/revisions/${revisionId}`)
}

export async function generateRevisionContent(
  revisionId: number,
  regenerate = false
): Promise<RevisionSession> {
  const query = regenerate ? "?regenerate=true" : ""
  return apiRequest<RevisionSession>(`/revisions/${revisionId}/generate${query}`, {
    method: "POST",
  })
}

export async function generateUnderstandingChecks(
  revisionId: number
): Promise<UnderstandingCheck[]> {
  return apiRequest<UnderstandingCheck[]>(`/revisions/${revisionId}/understanding-check`, {
    method: "POST",
  })
}

export async function answerUnderstandingCheck(
  revisionId: number,
  checkId: number,
  studentAnswer: string
): Promise<UnderstandingCheckAnswerResponse> {
  return apiRequest<UnderstandingCheckAnswerResponse>(
    `/revisions/${revisionId}/understanding-check/${checkId}/answer`,
    {
      method: "POST",
      data: { student_answer: studentAnswer },
    }
  )
}

export async function generatePracticeQuestions(
  revisionId: number
): Promise<PracticeAttempt> {
  return apiRequest<PracticeAttempt>(`/revisions/${revisionId}/practice`, {
    method: "POST",
  })
}

export async function submitPractice(
  revisionId: number,
  answers: Record<string, string>
): Promise<PracticeAttempt> {
  return apiRequest<PracticeAttempt>(`/revisions/${revisionId}/practice/submit`, {
    method: "POST",
    data: { answers },
  })
}

export async function completeRevision(
  revisionId: number
): Promise<RevisionSession> {
  return apiRequest<RevisionSession>(`/revisions/${revisionId}/complete`, {
    method: "POST",
  })
}
