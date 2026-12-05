import { apiRequest } from "./client"

export interface CuratedQuestionItem {
  question_id: string
  concept_id: string
  type: string
  marks: number
  difficulty: string
  question: string
  origin: string
  is_pyq: boolean
  verification_status: string
}

export interface CuratedQuestionEvalResult {
  question_id: string
  concept_id: string
  evaluation_mode: "numeric_tolerance" | "rubric_self_check"
  is_authoritative: boolean
  awarded_marks: number | null
  max_marks: number
  matched_points: string[]
  missing_points: string[]
  advisory_note: string
  reference_answer?: string | null
  marking_rubric?: Array<{ criterion?: string; marks?: number }>
  provenance: string
  is_pyq: boolean
}

export const curatedKnowledgeApi = {
  listQuestions: (conceptId?: string) => {
    const qs = conceptId ? `?concept_id=${encodeURIComponent(conceptId)}` : ""
    return apiRequest<{ count: number; is_pyq: boolean; questions: CuratedQuestionItem[] }>(
      `/curated-knowledge/questions${qs}`,
    )
  },

  evaluateQuestion: (questionId: string, studentAnswer: string) =>
    apiRequest<CuratedQuestionEvalResult>(
      `/curated-knowledge/questions/${encodeURIComponent(questionId)}/evaluate`,
      {
        method: "POST",
        body: JSON.stringify({ student_answer: studentAnswer }),
      },
    ),
}
