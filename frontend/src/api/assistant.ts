import { apiRequest } from "./client"
import { type GroundingMode, type SourceCitation } from "./studyMaterials"

export interface AssistantMessage {
  id: number
  conversation_id: number
  role: "user" | "assistant" | string
  content: string
  grounding_mode: GroundingMode | string
  citations: SourceCitation[]
  grounding_warnings: string[]
  follow_up_suggestions: string[]
  visual_analysis_used: boolean
  visual_locator_label: string | null
  provenance: string
  provider: string | null
  model: string | null
  status: string
  error_message: string | null
  created_at: string
}

export interface AssistantConversation {
  id: number
  subject_id: number
  unit_id: number | null
  topic_id: number | null
  title: string
  grounding_mode: GroundingMode | string
  selected_material_ids: number[]
  message_count: number
  created_at: string
  updated_at: string
}

export interface AssistantConversationDetail extends AssistantConversation {
  messages: AssistantMessage[]
}

export interface AssistantConversationCreatePayload {
  title?: string
  unit_id?: number | null
  topic_id?: number | null
  grounding_mode?: GroundingMode
  selected_material_ids?: number[]
}

export interface AssistantConversationUpdatePayload {
  title?: string
  unit_id?: number | null
  topic_id?: number | null
  clear_unit?: boolean
  clear_topic?: boolean
  grounding_mode?: GroundingMode
  selected_material_ids?: number[]
}

export interface AssistantAskPayload {
  message: string
  grounding_mode?: GroundingMode
  selected_material_ids?: number[]
  unit_id?: number | null
  topic_id?: number | null
  target_material_id?: number | null
  target_locator_number?: number | null
  include_visual_analysis?: boolean
}

export const assistantApi = {
  listConversations: (subjectId: number): Promise<AssistantConversation[]> =>
    apiRequest(`/subjects/${subjectId}/assistant/conversations`),

  createConversation: (
    subjectId: number,
    payload: AssistantConversationCreatePayload = {}
  ): Promise<AssistantConversation> =>
    apiRequest(`/subjects/${subjectId}/assistant/conversations`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getConversation: (conversationId: number): Promise<AssistantConversationDetail> =>
    apiRequest(`/assistant/conversations/${conversationId}`),

  updateConversation: (
    conversationId: number,
    payload: AssistantConversationUpdatePayload
  ): Promise<AssistantConversation> =>
    apiRequest(`/assistant/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteConversation: (conversationId: number): Promise<void> =>
    apiRequest(`/assistant/conversations/${conversationId}`, {
      method: "DELETE",
    }),

  askMessage: (
    conversationId: number,
    payload: AssistantAskPayload
  ): Promise<AssistantMessage> =>
    apiRequest(`/assistant/conversations/${conversationId}/messages`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
}
