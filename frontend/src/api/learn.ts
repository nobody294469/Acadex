import { apiRequest } from "./client"

export type ExplanationMode =
  | "simple"
  | "detailed"
  | "custom"
  | "eli5"
  | "analogy"
  | "examples"
  | "key_points"

export interface ExplanationSection {
  heading: string
  content: string
}

export interface ExplanationExample {
  type: "conceptual" | "worked"
  title: string
  description: string
}

export interface TopicExplanationResponse {
  title: string
  mode: string
  overview: string
  sections: ExplanationSection[]
  examples: ExplanationExample[]
  key_points: string[]
  approach_used: string
}

export interface LearningMessageRead {
  id: number
  role: "user" | "assistant"
  content: string
  created_at: string
}

export interface UnderstandingCheckQuestionRead {
  id: number
  question: string
  options: string[]
  answered: boolean
  student_answer?: string | null
  is_correct?: boolean | null
  feedback?: string | null
  correct_answer?: string | null
}

export interface LearningSessionDetailRead {
  session_id: number
  topic_id: number
  topic_title: string
  unit_title: string
  subject_name: string
  mode: string
  explanation?: TopicExplanationResponse | null
  messages: LearningMessageRead[]
  checks: UnderstandingCheckQuestionRead[]
  provenance?: string | null
  provider?: string | null
  model?: string | null
  created_at: string
  updated_at: string
}

export const learnApi = {
  getTopicSession: async (topicId: number, mode?: string): Promise<LearningSessionDetailRead> => {
    const url = mode ? `/topics/${topicId}/learn?mode=${mode}` : `/topics/${topicId}/learn`
    return apiRequest<LearningSessionDetailRead>(url, {
      method: "GET",
    })
  },

  explainTopic: async (
    topicId: number,
    mode: ExplanationMode = "simple",
    differently: boolean = false,
    customInstruction?: string
  ): Promise<LearningSessionDetailRead> => {
    return apiRequest<LearningSessionDetailRead>(`/topics/${topicId}/learn/explain`, {
      method: "POST",
      data: { mode, differently, custom_instruction: customInstruction },
    })
  },

  askFollowUp: async (topicId: number, question: string): Promise<LearningMessageRead> => {
    return apiRequest<LearningMessageRead>(`/topics/${topicId}/learn/follow-up`, {
      method: "POST",
      data: { question },
    })
  },

  generateUnderstandingChecks: async (
    topicId: number
  ): Promise<UnderstandingCheckQuestionRead[]> => {
    return apiRequest<UnderstandingCheckQuestionRead[]>(
      `/topics/${topicId}/learn/checks/generate`,
      { method: "POST" }
    )
  },

  answerUnderstandingCheck: async (
    topicId: number,
    checkId: number,
    selectedAnswer: string
  ): Promise<UnderstandingCheckQuestionRead> => {
    return apiRequest<UnderstandingCheckQuestionRead>(
      `/topics/${topicId}/learn/checks/${checkId}/answer`,
      {
        method: "POST",
        data: { selected_answer: selectedAnswer },
      }
    )
  },
}
