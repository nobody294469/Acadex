import { apiRequest } from "./client"
import type { GroundingMode, SourceCitation } from "./studyMaterials"

export type TestScope = "entire_syllabus" | "select_units" | "select_topics"
export type TestDifficulty = "easy" | "medium" | "hard"
export type QuestionType = "mcq" | "short_answer" | "long_answer" | "numerical"
export type QuestionEmphasis =
  | "balanced"
  | "conceptual"
  | "numerical_problem_solving"
  | "application"
  | "theory_descriptive"
export type TestStatus = "not_started" | "in_progress" | "paused" | "submitted" | "auto_submitted"

export interface QuestionTypeConfig {
  question_type: QuestionType
  question_count: number
  marks_per_question: number
}

export interface TestConfigureRequest {
  title?: string | null
  scope: TestScope
  selected_unit_ids: number[]
  selected_topic_ids?: number[]
  difficulty: TestDifficulty
  question_types: QuestionTypeConfig[]
  time_limit_mins: number
  question_emphasis?: QuestionEmphasis
  custom_instruction?: string | null
  grounding_mode?: GroundingMode
  selected_material_ids?: number[] | null
}

export interface TypeUnitAllocation {
  unit_id: number
  unit_title: string
  unit_order: number
  question_count: number
  marks: number
}

export interface QuestionTypeDistribution {
  question_type: QuestionType
  question_count: number
  marks_per_question: number
  total_marks: number
  unit_allocations: TypeUnitAllocation[]
}

export interface UnitTypeAllocation {
  question_type: QuestionType
  question_count: number
  marks_per_question: number
  marks: number
}

export interface UnitDistributionSummary {
  unit_id: number
  unit_title: string
  unit_order: number
  total_questions: number
  total_marks: number
  type_breakdown: UnitTypeAllocation[]
}

export interface PlannedTopicSlot {
  slot_index: number
  unit_id: number
  unit_title: string
  topic_id: number
  topic_title: string
  question_type: QuestionType
  difficulty: TestDifficulty
  marks: number
}

export interface TestDistributionPlan {
  total_questions: number
  total_marks: number
  eligible_unit_ids: number[]
  selected_topic_ids?: number[]
  by_question_type: QuestionTypeDistribution[]
  by_unit: UnitDistributionSummary[]
  planned_slots?: PlannedTopicSlot[]
  warnings?: string[]
}

export interface TestRead {
  id: number
  student_id: number
  subject_id: number
  title: string
  status: TestStatus | string
  generation_status: string
  scope: TestScope | string
  difficulty: TestDifficulty | string
  time_limit_mins: number
  total_questions: number
  total_marks: number
  grounding_mode?: GroundingMode
  selected_material_ids?: number[]
  citations?: SourceCitation[]
  grounding_warnings?: string[]
  question_emphasis?: QuestionEmphasis
  custom_instruction?: string | null
  customization_warnings?: string[]
  configuration: TestConfigureRequest
  distribution_plan: TestDistributionPlan
  created_at: string
  updated_at: string
}

export interface TestListItem {
  id: number
  subject_id: number
  title: string
  status: string
  generation_status: string
  scope: string
  difficulty: string
  time_limit_mins: number
  total_questions: number
  total_marks: number
  created_at: string
  is_archived?: boolean
  attempt_id?: number | null
  attempt_status?: string | null
  obtained_marks?: number | null
  percentage?: number | null
}

export interface TestHistoryItem {
  attempt_id: number
  test_id: number
  test_title: string
  subject_id: number
  difficulty: string
  scope: string
  status: string
  submission_mode: string
  total_questions: number
  total_marks: number
  time_limit_mins: number
  started_at: string
  submitted_at?: string | null
  time_taken_seconds?: number | null
  obtained_marks?: number | null
  percentage?: number | null
  evaluation_status: string
  correct_count?: number | null
  partial_count?: number | null
  incorrect_count?: number | null
}

export interface ExamQuestion {
  id: number
  slot_index: number
  question_type: QuestionType
  difficulty: TestDifficulty
  marks: number
  question_text: string
  options?: string[] | null
}

export interface ExamAttemptTiming {
  server_now: string
  status: string
  started_at: string
  paused_at?: string | null
  submitted_at?: string | null
  time_limit_seconds: number
  accumulated_paused_seconds: number
  remaining_seconds: number
}

export interface ExamAttemptDetail {
  id: number
  test_id: number
  test_title: string
  student_id: number
  status: string
  timing: ExamAttemptTiming
  total_questions: number
  answered_count: number
  questions: ExamQuestion[]
  answers: Record<number, string | null>
}

export interface AttemptAnswerRead {
  question_id: number
  answer_text?: string | null
  saved_at: string
}

export interface ExamSubmissionResponse {
  attempt_id: number
  test_id: number
  status: string
  submitted_at: string
  total_questions: number
  answered_questions: number
  message: string
}

export const testsApi = {
  previewDistribution: async (
    subjectId: number,
    payload: TestConfigureRequest
  ): Promise<TestDistributionPlan> => {
    return apiRequest<TestDistributionPlan>(`/subjects/${subjectId}/tests/preview`, {
      method: "POST",
      data: payload,
    })
  },

  createTest: async (
    subjectId: number,
    payload: TestConfigureRequest
  ): Promise<TestRead> => {
    return apiRequest<TestRead>(`/subjects/${subjectId}/tests`, {
      method: "POST",
      data: payload,
    })
  },

  listTests: async (subjectId: number): Promise<TestListItem[]> => {
    return apiRequest<TestListItem[]>(`/subjects/${subjectId}/tests`, {
      method: "GET",
    })
  },

  getTargetedPracticeTargets: async (subjectId: number): Promise<{
    subject_id: number
    weak_topic_ids: number[]
    weak_topics: { topic_id: number; title: string; unit_id: number; score_percentage: number | null; mistake_count: number }[]
    mistake_topic_ids: number[]
    mistake_topics: { topic_id: number; title: string; unit_id: number; mistake_count: number }[]
    unassessed_topic_ids: number[]
    unassessed_topics: { topic_id: number; title: string; unit_id: number }[]
    revision_due_topic_ids: number[]
    revision_due_topics: { topic_id: number; title: string; unit_id: number; revision_due_reason: string | null }[]
  }> => {
    return apiRequest(`/subjects/${subjectId}/practice/targets`, {
      method: "GET",
    })
  },

  listTestHistory: async (subjectId: number): Promise<TestHistoryItem[]> => {
    return apiRequest<TestHistoryItem[]>(`/subjects/${subjectId}/tests/history`, {
      method: "GET",
    })
  },

  getTest: async (testId: number): Promise<TestRead> => {
    return apiRequest<TestRead>(`/tests/${testId}`, {
      method: "GET",
    })
  },

  deleteTest: async (testId: number): Promise<{ ok: boolean; message: string; archived?: boolean }> => {
    return apiRequest<{ ok: boolean; message: string; archived?: boolean }>(`/tests/${testId}`, {
      method: "DELETE",
    })
  },

  generateQuestions: async (testId: number, forceRegenerate: boolean = false): Promise<any> => {
    return apiRequest(`/tests/${testId}/generate?force_regenerate=${forceRegenerate}`, {
      method: "POST",
    })
  },

  startOrResumeAttempt: async (testId: number): Promise<ExamAttemptDetail> => {
    return apiRequest<ExamAttemptDetail>(`/tests/${testId}/attempts`, {
      method: "POST",
    })
  },

  getAttempt: async (attemptId: number): Promise<ExamAttemptDetail> => {
    return apiRequest<ExamAttemptDetail>(`/attempts/${attemptId}`, {
      method: "GET",
    })
  },

  pauseAttempt: async (attemptId: number): Promise<ExamAttemptDetail> => {
    return apiRequest<ExamAttemptDetail>(`/attempts/${attemptId}/pause`, {
      method: "POST",
    })
  },

  resumeAttempt: async (attemptId: number): Promise<ExamAttemptDetail> => {
    return apiRequest<ExamAttemptDetail>(`/attempts/${attemptId}/resume`, {
      method: "POST",
    })
  },

  saveAnswer: async (
    attemptId: number,
    questionId: number,
    answerText: string | null
  ): Promise<AttemptAnswerRead> => {
    return apiRequest<AttemptAnswerRead>(`/attempts/${attemptId}/answers/${questionId}`, {
      method: "PUT",
      data: { answer_text: answerText },
    })
  },

  submitAttempt: async (attemptId: number): Promise<ExamSubmissionResponse> => {
    return apiRequest<ExamSubmissionResponse>(`/attempts/${attemptId}/submit`, {
      method: "POST",
    })
  },

  evaluateAttempt: async (attemptId: number): Promise<EvaluationResultRead> => {
    return apiRequest<EvaluationResultRead>(`/attempts/${attemptId}/evaluate`, {
      method: "POST",
    })
  },

  getAttemptResults: async (attemptId: number): Promise<EvaluationResultRead> => {
    return apiRequest<EvaluationResultRead>(`/attempts/${attemptId}/results`, {
      method: "GET",
    })
  },

  getAttemptEvaluations: async (attemptId: number): Promise<QuestionEvaluationItem[]> => {
    return apiRequest<QuestionEvaluationItem[]>(`/attempts/${attemptId}/evaluations`, {
      method: "GET",
    })
  },
}

export interface RubricCriterionResult {
  criterion: string
  satisfied: boolean
  marks_awarded: number
  evidence: string
}

export interface QuestionEvaluationItem {
  id?: number | null
  attempt_id: number
  question_id: number
  awarded_marks: number
  max_marks: number
  outcome: "correct" | "partial" | "incorrect" | "unanswered" | string
  evaluator_type: string
  student_answer?: string | null
  feedback?: string | null
  missing_points: string[]
  rubric_breakdown: RubricCriterionResult[]
  question_text: string
  question_type: QuestionType | string
  options?: string[] | null
  correct_answer?: string | null
  reference_answer?: string | null
  solution_steps?: string[] | null
  explanation?: string | null
  unit?: string | null
}

export interface EvaluationResultRead {
  id?: number | null
  attempt_id: number
  test_id: number
  test_title: string
  submission_status: string
  evaluation_status: "not_evaluated" | "evaluating" | "completed" | "failed" | string
  submitted_at?: string | null
  evaluated_at?: string | null
  total_marks: number
  obtained_marks: number
  percentage: number
  total_questions: number
  answered_questions: number
  question_evaluations: QuestionEvaluationItem[]
  error_message?: string | null
  provenance?: string | null
  provider?: string | null
  model?: string | null
}
